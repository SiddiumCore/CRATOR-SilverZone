"""Fail-closed GitHub Release updater for packaged CRATOR installations."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import logging
import os
import re
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .version import APP_ID, APP_VERSION
from .update_policy import LAB_MESSAGE, UpdatePolicy
from src.licensing.config import site_base
from src.runtime_paths import is_packaged
from src.licensing.releases import (
    MAX_MANIFEST_BYTES, MAX_SIGNATURE_BYTES, ReleaseVerificationError, verify_release,
)
from src.licensing.update_entitlement import covered_until_text, paid_release_covered
from src.licensing.store import atomic_json, read_json
from src.licensing.integrity import safe_relative
from src.build_info import BUILD_ID, CHANNEL, TEST_RELEASES_BASE
from .update_files import (
    UpdateError, InstallationLock, atomic_metadata, installed_root, read_metadata, read_pointer,
)
from .update_processes import installation_pids, process_programs
from .versioned_update import InstallerRequired, apply_transaction, check_bootstrap, validate_manifest, verify_candidate
from .update_resources import (
    STAGING_PATTERN, cleanup_locked, create_staging, plain_path, preflight_resources, remove_work_directory,
    require_space,
)
from src.release_paths import check_target


# In-house edition: its own release feed, the private SiddiumCore/CRATOR-SilverZone repository (made public
# only while company PCs update), never the product feed, whose updates would replace this edition.
RELEASES_BASE = "https://github.com/SiddiumCore/CRATOR-SilverZone/releases/latest/download"
ASSET_NAME = "CRATOR.zip"
MAC_ASSET_NAME = "CRATOR-macOS-arm64.zip"
ALLOWED_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
EXPECTED_ROOTS = {"CRATOR.exe", "versions", "update-manifest.json"}
SEMVER = re.compile(r"^[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
MAX_ARCHIVE_ENTRIES = 25_000
MAX_EXPANDED_BYTES = 3 * 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 250
METADATA_TIMEOUT = 20
DOWNLOAD_TIMEOUT = 60
DOWNLOAD_DEADLINE = 15 * 60
TERMINAL_UPDATE_STATES = {"updated", "downloaded", "failed", "rolled_back"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def _write_update_status_best_effort(path: Path, payload: dict[str, Any]) -> None:
    """Status reporting must never prevent installation or rollback itself."""
    try:
        _write_json_atomic(path, payload)
    except OSError:
        pass


def _default_update_root() -> Path:
    from src.generic.library import local_data_dir

    return local_data_dir() / "updates"


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    asset_url: str
    asset_size: int
    sha256: str
    html_url: str
    date: str = "1970-01-01"
    min_version: str = "0.0.0"
    entitlement: str = "free"
    notes: str = ""
    asset_name: str = ""
    manifest_bytes: bytes = b""
    signature_bytes: bytes = b""


def parse_version(value: str) -> tuple[int, int, int]:
    match = SEMVER.fullmatch(str(value).strip())
    if not match:
        raise UpdateError(f"Release version is not strict semantic versioning: {value!r}")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def canonical_version(value: str) -> str:
    return ".".join(str(part) for part in parse_version(value))


VERIFICATION_MESSAGE = "The update could not be verified, so it was not installed."


class UpdateVerificationError(UpdateError):
    pass


class UpdateRejected(UpdateError):
    def __init__(self, state: str, message: str):
        self.state = state
        super().__init__(message)


def releases_base() -> str:
    if is_packaged() and CHANNEL == "test" and TEST_RELEASES_BASE:
        return TEST_RELEASES_BASE.rstrip("/")
    if not is_packaged():
        return os.environ.get("CRATOR_RELEASES_BASE", RELEASES_BASE).rstrip("/")
    return RELEASES_BASE


def _checked_https_url(value: str) -> str:
    try:
        parsed = urllib.parse.urlparse(value)
        port = parsed.port
    except ValueError as exc:
        raise UpdateVerificationError(VERIFICATION_MESSAGE) from exc
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise UpdateVerificationError(VERIFICATION_MESSAGE)
    local_feed = (not is_packaged() and os.environ.get("CRATOR_RELEASES_BASE")) or (
        is_packaged() and CHANNEL == "test" and TEST_RELEASES_BASE
    )
    if local_feed:
        base = urllib.parse.urlparse(releases_base())
        if parsed.scheme in ("http", "https") and (parsed.scheme, parsed.netloc) == (base.scheme, base.netloc):
            return value
    if parsed.scheme != "https" or port not in (None, 443) or (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise UpdateVerificationError(VERIFICATION_MESSAGE)
    return value


class _SafeReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, deadline: float):
        super().__init__()
        self.deadline = deadline

    def redirect_request(self, request, fp, code, msg, headers, newurl):
        # Reject before contacting the destination, not after following it.
        _checked_https_url(newurl)
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise UpdateError("The update download took too long. Try again later.")
        request.timeout = min(request.timeout, remaining)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def _open_release_url(request, timeout, deadline):
    _checked_https_url(request.full_url)
    opener = urllib.request.build_opener(_SafeReleaseRedirect(deadline))
    return opener.open(request, timeout=timeout)


def _request_bytes(url: str, limit: int) -> bytes:
    request = urllib.request.Request(_checked_https_url(url), headers={"User-Agent": f"CRATOR/{APP_VERSION}"})
    deadline = time.monotonic() + METADATA_TIMEOUT
    with _open_release_url(request, timeout=METADATA_TIMEOUT, deadline=deadline) as response:
        _checked_https_url(response.geturl())
        data = bytearray()
        while len(data) <= limit:
            chunk = _read_release_chunk(response, limit + 1 - len(data), deadline)
            if not chunk:
                break
            data.extend(chunk)
    if not data or len(data) > limit:
        raise UpdateVerificationError(VERIFICATION_MESSAGE)
    return bytes(data)


def _read_release_chunk(response, size: int, deadline: float) -> bytes:
    """Use one buffered read so a trickling body cannot evade the total deadline."""
    if time.monotonic() >= deadline:
        raise UpdateError("The update download took too long. Try again later.")
    chunk = response.read1(size)
    if time.monotonic() >= deadline:
        raise UpdateError("The update download took too long. Try again later.")
    return chunk


def discover_latest_release(asset_name: str = ASSET_NAME) -> ReleaseInfo:
    base = releases_base()
    raw = _request_bytes(base + "/release.json", MAX_MANIFEST_BYTES)
    signature = _request_bytes(base + "/release.json.sig", MAX_SIGNATURE_BYTES)
    try:
        payload = verify_release(raw, signature)
    except ReleaseVerificationError as exc:
        raise UpdateVerificationError(VERIFICATION_MESSAGE) from exc
    platform = "mac-arm64" if asset_name == MAC_ASSET_NAME else "win-x64"
    asset = next((item for item in payload["assets"] if item["platform"] == platform), None)
    return ReleaseInfo(
        version=payload["version"],
        tag="v" + payload["version"],
        asset_url=_checked_https_url(base + "/" + asset["name"]) if asset else "",
        asset_size=asset["size"] if asset else 0,
        sha256=asset["sha256"] if asset else "",
        html_url=base.removesuffix("/download"),
        date=payload["date"],
        min_version=payload["minVersion"],
        entitlement=payload["entitlement"],
        notes=payload["notes"],
        asset_name=asset["name"] if asset else "",
        manifest_bytes=raw,
        signature_bytes=signature,
    )


def download_verified(
    release: ReleaseInfo,
    destination: Path,
    progress_callback: Callable[[int, int], None] | None = None,
) -> None:
    request = urllib.request.Request(
        release.asset_url,
        headers={"Accept": "application/octet-stream", "User-Agent": f"CRATOR/{APP_VERSION}"},
    )
    digest = hashlib.sha256()
    size = 0
    deadline = time.monotonic() + DOWNLOAD_DEADLINE
    temporary = destination.with_suffix(".part")
    temporary.unlink(missing_ok=True)
    try:
        with _open_release_url(request, timeout=DOWNLOAD_TIMEOUT, deadline=deadline) as response, temporary.open("wb") as output:
            _checked_https_url(response.geturl())
            while True:
                chunk = _read_release_chunk(response, min(1024 * 1024, release.asset_size + 1 - size), deadline)
                if not chunk:
                    break
                size += len(chunk)
                if size > release.asset_size:
                    raise UpdateVerificationError(VERIFICATION_MESSAGE + " Downloaded release is larger than declared.")
                output.write(chunk)
                digest.update(chunk)
                if progress_callback is not None:
                    progress_callback(size, release.asset_size)
        if size != release.asset_size:
            raise UpdateVerificationError(VERIFICATION_MESSAGE + " Downloaded release size does not match.")
        if digest.hexdigest().lower() != release.sha256:
            raise UpdateVerificationError(VERIFICATION_MESSAGE + " Downloaded release SHA-256 does not match.")
        os.replace(temporary, destination)
    except http.client.IncompleteRead as exc:
        raise UpdateVerificationError(VERIFICATION_MESSAGE) from exc
    finally:
        temporary.unlink(missing_ok=True)


def safe_extract(archive: Path, destination: Path) -> None:
    # Validate the entire archive before writing any entry. The destination is always new.
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if not entries or len(entries) > MAX_ARCHIVE_ENTRIES:
            raise UpdateError("Release ZIP has an invalid number of entries")
        roots = set()
        seen = set()
        spelling = {}
        files = set()
        directories = set()
        expanded = 0
        for entry in entries:
            raw = entry.filename
            name = raw[:-1] if entry.is_dir() else raw
            if not safe_relative(name):
                raise UpdateError(f"Unsafe ZIP path: {raw}")
            try:
                check_target(destination / name, directory=entry.is_dir())
            except ValueError as exc:
                raise UpdateError(str(exc)) from exc
            parts = name.split("/")
            key = name.casefold()
            if key in seen:
                raise UpdateError("Duplicate ZIP path")
            seen.add(key)
            for length in range(1, len(parts) + 1):
                prefix = "/".join(parts[:length])
                folded = prefix.casefold()
                if folded in spelling and spelling[folded] != prefix:
                    raise UpdateError("Case-alias ZIP path")
                spelling[folded] = prefix
                if length < len(parts) and folded in files:
                    raise UpdateError("ZIP file is also a directory")
                if length < len(parts) or entry.is_dir():
                    directories.add(folded)
            if not entry.is_dir():
                if key in directories:
                    raise UpdateError("ZIP file is also a directory")
                files.add(key)
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise UpdateError("Links and special files are not allowed in releases")
            roots.add(parts[0])
            expanded += entry.file_size
            if expanded > MAX_EXPANDED_BYTES:
                raise UpdateError("Release expands beyond the configured safety limit")
            if entry.file_size and entry.compress_size == 0:
                raise UpdateError(f"Invalid compressed size for {raw}")
            if entry.compress_size and entry.file_size / entry.compress_size > MAX_COMPRESSION_RATIO:
                raise UpdateError(f"Suspicious compression ratio for {raw}")
        if roots != EXPECTED_ROOTS:
            raise UpdateError(f"Release roots must be exactly {sorted(EXPECTED_ROOTS)}")
        require_space(destination.parent, expanded)
        destination.mkdir(parents=True, exist_ok=False)
        package.extractall(destination)


def build_release_manifest(output_path: Path | str, *, version=APP_VERSION, build=BUILD_ID) -> Path:
    from src.licensing.integrity import hash_file

    path = Path(output_path)
    reference = f"versions/{version}-{build}"
    data = {
        "schemaVersion": 2, "appId": APP_ID, "platform": "win-x64", "version": version,
        "buildId": build, "layout": "versioned-nuitka", "payloadRoot": reference,
        "managedPaths": [reference], "seededPaths": [],
        "bootstrap": {"version": 1, "path": "CRATOR.exe", "sha256": hash_file(path.parent / "CRATOR.exe")},
        "integrityPath": reference + "/CRATOR_Files/integrity.json",
    }
    atomic_metadata(path, data)
    validate_manifest(path.parent, version)
    return path


def windows_layout_available():
    try:
        installed_root(Path(sys.executable).resolve().parent)
        return True
    except (OSError, UpdateError):
        return False


class UpdateManager:
    def __init__(
        self,
        active_work: Callable[[], bool],
        *,
        packaged: bool | None = None,
        status_path: Path | None = None,
        supported: bool = True,
        platform_name: str = "windows",
        install_mode: str = "automatic",
        licence_status: Callable[[], dict] | None = None,
        registry_reader: Callable[[], bool] | None = None,
        layout_probe: Callable[[], bool] = windows_layout_available,
    ) -> None:
        self._active_work = active_work
        self._layout_probe = layout_probe
        self._packaged = is_packaged() if packaged is None else packaged
        self._supported = bool(supported)
        self._platform_name = str(platform_name)
        self._install_mode = str(install_mode)
        self._asset_name = ASSET_NAME
        self._status_path = (status_path or (_default_update_root() / "status.json")).resolve()
        self._licence_status = licence_status or self._local_licence_status
        self._policy = UpdatePolicy(self._status_path.parent / "settings.json", registry_reader)
        self._seen_path = self._status_path.parent / "newest.json"
        self._newest_version: str | None = None
        # Long downloads and frequent browser status reads intentionally use
        # different locks so progress polling stays responsive.
        self._operation_lock = threading.Lock()
        self._status_lock = threading.RLock()
        self._latest: ReleaseInfo | None = None
        self._status: dict[str, Any] = {
            "state": "idle",
            "latestVersion": None,
            "updateAvailable": False,
            "message": "Ready to check for updates",
            "error": "",
            "assetSize": 0,
            "bytesDownloaded": 0,
            "downloadPercent": 0.0,
        }
        self._pending_install_usage = None
        self._load_persisted_status()

    def _load_persisted_status(self) -> None:
        try:
            persisted = json.loads(self._status_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(persisted, dict) and persisted.get("state") in TERMINAL_UPDATE_STATES:
            self._status.update(persisted)
            if not persisted.get("usageRecorded"):
                state = persisted["state"]
                if state == "downloaded":
                    # A Mac ZIP is a successful install only once this version
                    # is running after the user's manual replacement.
                    target = persisted.get("latestVersion")
                    state = "updated" if target == APP_VERSION else None
                self._pending_install_usage = state
                self._record_install_usage()

    def _record_install_usage(self):
        from src.licensing import metrics

        if not metrics.enabled() or self._pending_install_usage is None:
            return
        with self._status_lock:
            if self._pending_install_usage is None:
                return
            outcome = "ok" if self._pending_install_usage == "updated" else "failed"
            metrics.count("health.updateInstalls." + outcome)
            self._pending_install_usage = None
            self._status["usageRecorded"] = True
        self._persist_status_best_effort()

    def _status_snapshot_locked(self) -> dict[str, Any]:
        snapshot = dict(self._status)
        if self._latest is not None:
            snapshot["latestVersion"] = self._latest.version
            snapshot["notes"] = self._latest.notes
        snapshot.update(
            {
                "appId": APP_ID,
                "currentVersion": APP_VERSION,
                "busy": self._active_work(),
                "packaged": self._packaged,
                "supported": self._supported,
                "platform": self._platform_name,
                "installMode": self._install_mode,
                "assetName": self._asset_name,
            }
        )
        if self._latest is not None:
            snapshot["assetName"] = self._latest.asset_name or self._asset_name
            snapshot["releaseUrl"] = self._latest.html_url
            if snapshot.get("updateAvailable"):
                snapshot["downloadUrl"] = self._latest.asset_url
        snapshot["siteUrl"] = site_base()
        policy = self._policy.status()
        snapshot.update(policy)
        if policy["updatesDisabled"]:
            snapshot.update(state="managed", message=LAB_MESSAGE, updateAvailable=False)
            snapshot.pop("downloadUrl", None)
        return snapshot

    def _set_status(self, state: str, **values: Any) -> dict[str, Any]:
        with self._status_lock:
            self._status.update({"state": state, **values})
            return self._status_snapshot_locked()

    def _persist_status(self) -> None:
        with self._status_lock:
            _write_json_atomic(self._status_path, dict(self._status))

    def _persist_status_best_effort(self) -> None:
        try:
            self._persist_status()
        except OSError:
            pass

    def status(self) -> dict[str, Any]:
        self._record_install_usage()
        with self._status_lock:
            return self._status_snapshot_locked()

    @staticmethod
    def _local_licence_status() -> dict:
        from src.licensing.manager import LicenceManager

        manager = LicenceManager()
        manager.load_local()
        return manager.status()

    def save_settings(self, disabled: bool) -> dict:
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Wait for the current update to finish before changing this setting.")
        try:
            self._policy.save(disabled)
            self._latest = None
            return self._set_status("idle", message="Ready to check for updates", updateAvailable=False)
        except ValueError as exc:
            raise UpdateError(str(exc)) from exc
        finally:
            self._operation_lock.release()

    def _guard_updates(self) -> None:
        if self._policy.status()["updatesDisabled"]:
            raise UpdateRejected("managed", LAB_MESSAGE)

    def _remember_release(self, release: ReleaseInfo) -> bool:
        """Ignore damaged receipts while retaining verified history for this process."""
        try:
            record = read_json(self._seen_path, limit=2 * MAX_MANIFEST_BYTES)
            if record is None:
                raise ValueError("Missing or unreadable receipt")
            raw = base64.b64decode(record["manifest"], validate=True)
            payload = verify_release(raw, record["signature"].encode("ascii"))
            self._newest_version = max(self._newest_version or APP_VERSION, payload["version"], key=parse_version)
        except (KeyError, ValueError, TypeError, AttributeError):
            if self._seen_path.exists():  # no file yet is normal on a fresh install
                logging.getLogger(__name__).warning("Ignoring invalid update history: %s", self._seen_path)
        if self._newest_version and parse_version(release.version) < parse_version(self._newest_version):
            return False
        if parse_version(release.version) > parse_version(self._newest_version or APP_VERSION):
            self._newest_version = release.version
            if release.manifest_bytes:
                try:
                    atomic_json(self._seen_path, {
                        "manifest": base64.b64encode(release.manifest_bytes).decode("ascii"),
                        "signature": release.signature_bytes.decode("ascii"),
                    })
                except OSError:
                    logging.getLogger(__name__).warning("Could not save update history: %s", self._seen_path)
        return True

    def _eligibility(self, release: ReleaseInfo) -> tuple[str, str]:
        # A release that is not newer than this copy installs nothing, so it is "up to date"
        # even when a copy installed from the website is ahead of the feed (inspection U7).
        if (parse_version(release.version) <= parse_version(APP_VERSION)
                and release.version not in self._licence_status().get("blockedVersions", [])):
            return "current", "CRATOR is up to date"
        if not self._remember_release(release):
            return "stale", "This update is older than one CRATOR has already checked. Try again later."
        licence = self._licence_status()
        if release.version in licence.get("blockedVersions", []):
            return "blocked", "This version is paused by CRATOR."
        if parse_version(release.version) <= parse_version(APP_VERSION):
            return "current", "CRATOR is up to date"
        if parse_version(APP_VERSION) < parse_version(release.min_version):
            return "website_required", "Download the new version from the website."
        if not release.asset_url:
            return "no_asset", "This update is not available for this computer."
        if release.entitlement == "paid" and licence.get("state") != "dev" and licence.get("type") != "demo":
            if not paid_release_covered(release.date, licence.get("updatesUntil")):
                date = covered_until_text(licence.get("updatesUntil"))
                if date is None:
                    return "renewal_required", (
                        f"CRATOR {release.version} is available with an updates plan. "
                        "Your licence does not include paid updates."
                    )
                return "renewal_required", (
                    f"CRATOR {release.version} is available with an updates renewal. "
                    f"Your licence includes updates released until {date}."
                )
        if self._platform_name == "windows" and (not self._packaged or not self._layout_probe()):
            return "website_required", "Download the new version from the website."
        return "available", f"CRATOR {release.version} is ready to install."

    def _release_for_install(self) -> ReleaseInfo:
        self._guard_updates()
        # Re-read signed metadata and current rights at the moment of installation.
        release = discover_latest_release(self._asset_name)
        self._latest = release
        state, message = self._eligibility(release)
        if state != "available":
            raise UpdateRejected(state, message)
        return release

    def check(self) -> dict[str, Any]:
        from src.licensing import metrics
        if self._policy.status()["updatesDisabled"]:
            return self.status()
        if not self._supported:
            raise UpdateError("In-app updates are not available for this CRATOR platform build")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before checking for updates")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        with self._status_lock:
            previous_terminal = dict(self._status) if self._status.get("state") in TERMINAL_UPDATE_STATES else None
        self._set_status("checking", message="Checking for updates", error="", updateAvailable=False)
        self._latest = None
        try:
            self._guard_updates()
            release = discover_latest_release(self._asset_name)
            self._guard_updates()
            self._latest = release
            state, message = self._eligibility(release)
            result = self._set_status(
                state, latestVersion=release.version, updateAvailable=state == "available",
                checkedAt=utc_now(), message=message, error="",
            )
            self._persist_status_best_effort()
            metrics.count("health.updateChecks.ok")
            return result
        except (UpdateVerificationError, UpdateRejected) as exc:
            metrics.count("health.updateChecks.failed")
            state = exc.state if isinstance(exc, UpdateRejected) else "verification_failed"
            return self._set_status(state, message=str(exc), error="", updateAvailable=False)
        except Exception as exc:
            metrics.count("health.updateChecks.failed")
            metrics.fault(exc, self.check)
            if previous_terminal is not None:
                with self._status_lock:
                    self._status.clear()
                    self._status.update(previous_terminal)
            else:
                self._set_status("check_failed", checkedAt=utc_now(), message="Could not check for updates", error=str(exc))
            raise UpdateError(str(exc)) from exc
        finally:
            self._operation_lock.release()

    def prepare_and_launch(self, install_root: Path, host: str, port: int) -> dict[str, Any]:
        if self._policy.status()["updatesDisabled"]:
            return self.status()
        if not self._supported:
            raise UpdateError("In-app updates are not available for this CRATOR platform build")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before installing an update")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        staging: Path | None = None
        lock = None
        try:
            release = self._release_for_install()
            if not self._packaged:
                raise UpdateRejected("website_required", "Download the new version from the website.")
            try:
                install_root = installed_root(install_root)
            except (OSError, UpdateError) as exc:
                raise UpdateRejected("website_required", "Download the new version from the website.") from exc
            try:
                lock = InstallationLock(install_root)
            except PermissionError as exc:
                raise UpdateRejected("installer_required", "Ask your IT team to install this update.") from exc
            # Recovery uses the same lock and must precede a new transaction.
            from .update_files import recover_locked
            recover_locked(install_root)
            cleanup_locked(install_root, self._status_path.parent)
            old = read_pointer(install_root)
            update_base = self._status_path.parent
            preflight_resources(update_base / "s-00000000" / "pkg", install_root, release.asset_size)
            if not plain_path(update_base):
                raise UpdateError("Updater staging path is unsafe")
            staging = create_staging(update_base)
            package_root = staging / "pkg"
            archive = staging / ASSET_NAME
            self._set_status(
                "downloading",
                latestVersion=release.version,
                updateAvailable=True,
                message=f"Downloading CRATOR {release.version}",
                error="",
                assetSize=release.asset_size,
                bytesDownloaded=0,
                downloadPercent=0.0,
            )

            def report_progress(downloaded: int, total: int) -> None:
                self._guard_updates()
                self._set_status(
                    "downloading",
                    assetSize=total,
                    bytesDownloaded=downloaded,
                    downloadPercent=round(
                        min(100.0, downloaded / max(total, 1) * 100.0), 1
                    ),
                )

            download_verified(release, archive, report_progress)
            self._set_status(
                "validating",
                message="Verifying the downloaded update",
                bytesDownloaded=release.asset_size,
                downloadPercent=100.0,
            )
            safe_extract(archive, package_root)
            manifest = validate_manifest(package_root, release.version)
            try:
                verify_candidate(package_root / manifest["payloadRoot"], manifest)
            except (OSError, ValueError, UpdateError) as exc:
                raise UpdateVerificationError(VERIFICATION_MESSAGE) from exc
            try:
                archive.unlink()
            except OSError:
                pass  # Antivirus may still hold the new file; the staging cleanup removes it later.
            check_bootstrap(install_root, manifest)
            self._set_status(
                "ready",
                message="Download verified; preparing installation",
                bytesDownloaded=release.asset_size,
                downloadPercent=100.0,
            )
            process_ids = installation_pids(install_root, os.getpid())
            payload = {
                "installRoot": str(install_root.resolve()),
                "packageRoot": str(package_root.resolve()),
                "stagingRoot": str(staging.resolve()),
                "statusPath": str(self._status_path),
                "oldPid": os.getpid(),
                "processIds": sorted(process_ids),
                # Lets the helper tell a reused process id from a CRATOR process (inspection U6).
                "processPrograms": process_programs(process_ids),
                "oldVersion": APP_VERSION,
                "targetVersion": release.version,
                "host": host,
                "port": int(port),
            }
            payload_path = staging / "apply-update.json"
            if lock.handle is not None:
                payload["lockHandle"] = lock.handle
            atomic_metadata(payload_path, payload)
            # Run the existing trusted agent as helper, never the ZIP's bootstrap.
            helper = install_root / old["active"] / "CRATOR.exe"
            creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            result = self._set_status(
                "installing",
                message=f"Installing CRATOR {release.version} and restarting",
                error="",
            )
            self._persist_status()
            self._guard_updates()
            state, message = self._eligibility(release)
            if state != "available":
                raise UpdateRejected(state, message)
            if self._active_work():
                raise UpdateError("Finish or stop all work before installing an update")
            subprocess.Popen(
                [str(helper), "--apply-update", str(payload_path)],
                cwd=str(helper.parent),
                close_fds=True,
                creationflags=creation_flags,
                **lock.child_options(),
            )
            return {**result, "started": True, "targetVersion": release.version}
        except Exception as exc:
            from src.licensing import metrics

            metrics.count("health.updateInstalls.failed")
            metrics.fault(exc, self.prepare_and_launch)
            if staging is not None:
                remove_work_directory(staging, staging.parent)
            message = str(exc)
            state = exc.state if isinstance(exc, UpdateRejected) else (
                "verification_failed" if isinstance(exc, UpdateVerificationError) else (
                    "website_required" if isinstance(exc, InstallerRequired) else "failed"
                )
            )
            wording = VERIFICATION_MESSAGE if state == "verification_failed" else (
                message if state != "failed" else "Update could not be installed"
            )
            self._set_status(state, message=wording, error="" if state != "failed" else message, updateAvailable=False)
            if metrics.recorder and metrics.recorder.enabled():
                self._status["usageRecorded"] = True
            try:
                self._persist_status()
            except OSError:
                pass
            raise UpdateError(message) from exc
        finally:
            if lock is not None:
                lock.close()
            self._operation_lock.release()


class MacUpdateManager(UpdateManager):
    """Download and verify a macOS release without mutating a running app bundle.

    The current public Mac build is ad-hoc signed. Replacing a running ``.app``
    with the Windows file-level updater would break bundle signing, symlinks, and
    Gatekeeper expectations. This manager therefore provides a safe assisted
    update: it verifies the signed release asset, saves a versioned ZIP in Downloads,
    opens it with macOS, and leaves the known-good installed app untouched.
    """

    def __init__(
        self,
        active_work: Callable[[], bool],
        *,
        packaged: bool | None = None,
        status_path: Path | None = None,
        downloads_dir: Path | None = None,
        open_download: Callable[[Path], None] | None = None,
        licence_status: Callable[[], dict] | None = None,
        registry_reader: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(
            active_work,
            packaged=packaged,
            status_path=status_path,
            supported=True,
            platform_name="macos",
            install_mode="assisted",
            licence_status=licence_status,
            registry_reader=registry_reader,
        )
        self._asset_name = MAC_ASSET_NAME
        self._downloads_dir = (downloads_dir or (Path.home() / "Downloads")).resolve()
        self._open_download = open_download

    def prepare_and_launch(self, install_root: Path, host: str, port: int) -> dict[str, Any]:
        del install_root, host, port
        if self._policy.status()["updatesDisabled"]:
            return self.status()
        if not self._packaged:
            raise UpdateError("Update download is available only in the packaged CRATOR application")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before downloading an update")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        destination: Path | None = None
        try:
            release = self._release_for_install()
            self._downloads_dir.mkdir(parents=True, exist_ok=True)
            destination = self._downloads_dir / f"CRATOR-{release.version}-mac-arm64.zip"
            self._set_status(
                "downloading",
                latestVersion=release.version,
                updateAvailable=True,
                message=f"Downloading CRATOR {release.version} for macOS",
                error="",
                assetSize=release.asset_size,
                bytesDownloaded=0,
                downloadPercent=0.0,
            )

            def report_progress(downloaded: int, total: int) -> None:
                self._guard_updates()
                self._set_status(
                    "downloading",
                    assetSize=total,
                    bytesDownloaded=downloaded,
                    downloadPercent=round(
                        min(100.0, downloaded / max(total, 1) * 100.0), 1
                    ),
                )

            download_verified(release, destination, report_progress)
            self._guard_updates()
            state, message = self._eligibility(release)
            if state != "available":
                raise UpdateRejected(state, message)
            open_warning = ""
            archive_opened = True
            try:
                if self._open_download is not None:
                    self._open_download(destination)
                else:
                    from macos.platform import open_path

                    open_path(destination)
            except Exception as exc:
                archive_opened = False
                open_warning = f" Downloaded successfully, but macOS could not open it automatically: {exc}"

            result = self._set_status(
                "downloaded",
                latestVersion=release.version,
                updateAvailable=True,
                message=(
                    "The verified macOS ZIP is in Downloads. Quit CRATOR, open the ZIP, "
                    "and replace OMR CRATOR in Applications." + open_warning
                ),
                error="",
                assetSize=release.asset_size,
                bytesDownloaded=release.asset_size,
                downloadPercent=100.0,
                downloadPath=str(destination),
                archiveOpened=archive_opened,
            )
            # The verified archive is already safely published at this point.
            # A full/read-only update-state directory must not turn that success
            # into a false download failure in the UI.
            self._persist_status_best_effort()
            return {
                **result,
                "started": False,
                "targetVersion": release.version,
                "requiresManualInstall": True,
            }
        except Exception as exc:
            from src.licensing import metrics

            metrics.count("health.updateInstalls.failed")
            metrics.fault(exc, self.prepare_and_launch)
            message = str(exc)
            state = exc.state if isinstance(exc, UpdateRejected) else (
                "verification_failed" if isinstance(exc, UpdateVerificationError) else "failed"
            )
            wording = VERIFICATION_MESSAGE if state == "verification_failed" else message
            self._set_status(state, message=wording, error="" if state != "failed" else message, updateAvailable=False)
            if metrics.recorder and metrics.recorder.enabled():
                self._status["usageRecorded"] = True
            self._persist_status_best_effort()
            raise UpdateError(message) from exc
        finally:
            self._operation_lock.release()

def _pid_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            return ctypes.get_last_error() == 5  # Access denied is not proof of exit.
        try:
            return kernel.WaitForSingleObject(handle, 0) != 0
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _healthy(host: str, port: int, version: str, build: str, nonce: str, *, process=None, timeout=40) -> bool:
    deadline = time.monotonic() + timeout
    address = f"[{host}]" if host == "::1" else host
    url = f"http://{address}:{port}/health"
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            return False
        try:
            with open_loopback(url, timeout=1) as response:
                raw = response.read(8193)
                if len(raw) > 8192:
                    return False
                payload = json.loads(raw.decode("utf-8"))
                if isinstance(payload, dict) and all(payload.get(key) == expected for key, expected in {
                    "status": "ok", "appId": APP_ID, "version": version, "build": build,
                    "nonce": nonce, "integrity": "ok",
                }.items()):
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(0.75)
    return False


# Health checks of CRATOR on this computer never use a proxy. urllib takes the
# Windows proxy settings, whose "<local>" bypass covers only names without a dot,
# so 127.0.0.1 would be sent to a school's proxy and never answer (inspection
# 24 Oct 2026, U1). The feed and licence requests keep the normal proxy rules.
_LOOPBACK_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def open_loopback(url: str, timeout: float):
    """Open an address on this computer directly, never through a proxy."""
    return _LOOPBACK_OPENER.open(url, timeout=timeout)

def apply_staged_update(payload_path: Path | str, *, checkpoint=lambda phase: None) -> int:
    payload = read_metadata(Path(payload_path))
    install_root = Path(payload["installRoot"]).absolute()
    package_root = Path(payload["packageRoot"]).absolute()
    staging_root = Path(payload["stagingRoot"]).absolute()
    status_path = Path(payload["statusPath"]).absolute()
    if package_root.parent != staging_root or install_root == staging_root or install_root in staging_root.parents:
        raise UpdateError("Updater staging/install path relationship is unsafe")
    if staging_root in install_root.parents or not plain_path(staging_root) or not plain_path(package_root):
        raise UpdateError("Updater staging/install path relationship is unsafe")
    if not STAGING_PATTERN.fullmatch(staging_root.name):
        raise UpdateError("Updater staging folder name is invalid")  # It is deleted after the update.
    if status_path.parent != staging_root.parent:
        raise UpdateError("Updater status path is outside the update state directory")
    if payload["host"] not in {"127.0.0.1", "localhost", "::1"}:
        raise UpdateError("Updater health address is invalid")
    if type(payload["port"]) is not int or not 1 <= payload["port"] <= 65535:
        raise UpdateError("Updater health port is invalid")
    if type(payload["oldPid"]) is not int or payload["oldPid"] <= 0:
        raise UpdateError("Updater process identity is invalid")
    if not isinstance(payload.get("processIds", []), list) or any(
        type(pid) is not int or pid <= 0 for pid in payload.get("processIds", [])
    ):
        raise UpdateError("Updater process list is invalid")
    programs = payload.get("processPrograms", {})
    if not isinstance(programs, dict) or any(
        not isinstance(pid, str) or not pid.isdigit() or not isinstance(image, str) for pid, image in programs.items()
    ):
        raise UpdateError("Updater process list is invalid")
    canonical_version(payload["oldVersion"])
    canonical_version(payload["targetVersion"])

    def report(state, error):
        _write_update_status_best_effort(status_path, {
            "state": state, "currentVersion": payload["targetVersion"] if state == "updated" else payload["oldVersion"],
            "latestVersion": payload["targetVersion"], "updateAvailable": state != "updated",
            "message": {
                "updated": "CRATOR was updated successfully",
                "rolled_back": "The previous CRATOR was restored",
            }.get(state, "The update could not be installed. CRATOR was not changed."),  # inspection U3
            "error": error, "downloadPercent": 100.0,
        })

    reached = []

    def track(phase):
        reached.append(phase)
        checkpoint(phase)

    try:
        return apply_transaction(payload, healthy=_healthy, pid_exists=_pid_exists, report=report, checkpoint=track)
    except Exception as exc:
        report("failed", str(exc))
        if "prepared" not in reached:
            # Nothing was switched and the old agent has quit: start it again (inspection U3).
            from .versioned_update import restart_unchanged

            restart_unchanged(payload, pid_exists=_pid_exists)
        return 1
    finally:
        remove_work_directory(staging_root, status_path.parent)
