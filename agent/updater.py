"""Fail-closed GitHub Release updater for packaged CRATOR installations."""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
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
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from .version import APP_ID, APP_VERSION
from .update_policy import LAB_MESSAGE, UpdatePolicy
from src.licensing.config import site_base
from src.licensing.releases import (
    MAX_MANIFEST_BYTES, MAX_SIGNATURE_BYTES, ReleaseVerificationError, verify_release,
)
from src.licensing.update_entitlement import covered_until_text, paid_release_covered
from src.licensing.store import atomic_json, read_json


RELEASES_BASE = "https://github.com/SiddiumCore/CRATOR-releases/releases/latest/download"
ASSET_NAME = "CRATOR.zip"
MAC_ASSET_NAME = "CRATOR-macOS-arm64.zip"
ALLOWED_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
MANAGED_PATHS = (
    "CRATOR.exe",
    "CRATOR_Files/CRATORRunner.exe",
    "CRATOR_Files/ui",
    "CRATOR_Files/templates",
    "update-manifest.json",
)
SEEDED_PATHS = ("CRATOR_Files/gemini_config.json",)
EXPECTED_ROOTS = {"CRATOR.exe", "CRATOR_Files", "update-manifest.json"}
SEMVER = re.compile(r"^[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
MAX_ARCHIVE_ENTRIES = 25_000
MAX_EXPANDED_BYTES = 3 * 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 250
METADATA_TIMEOUT = 20
DOWNLOAD_TIMEOUT = 60
DOWNLOAD_DEADLINE = 15 * 60
TERMINAL_UPDATE_STATES = {"updated", "downloaded", "failed", "rolled_back"}


class UpdateError(RuntimeError):
    pass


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
    from src.generic.library import user_data_dir

    return user_data_dir() / "updates"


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
    if not getattr(sys, "frozen", False):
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
    if not getattr(sys, "frozen", False) and os.environ.get("CRATOR_RELEASES_BASE"):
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


class _ResponseDeadline:
    """Bound header parsing too: socket idle timeouts alone allow endlessly trickled headers."""

    def __init__(self, *args, deadline: float, **kwargs):
        super().__init__(*args, **kwargs)
        self.deadline = deadline

    def getresponse(self):
        expired = threading.Event()
        connection = self.sock

        def stop_reading():
            expired.set()
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(max(0, self.deadline - time.monotonic()), stop_reading)
        timer.daemon = True
        timer.start()
        try:
            response = super().getresponse()
            if expired.is_set():
                response.close()
                raise UpdateError("The update download took too long. Try again later.")
            return response
        except (OSError, http.client.HTTPException) as exc:
            if expired.is_set():
                raise UpdateError("The update download took too long. Try again later.") from exc
            raise
        finally:
            timer.cancel()


class _ReleaseHTTPConnection(_ResponseDeadline, http.client.HTTPConnection):
    pass


class _ReleaseHTTPSConnection(_ResponseDeadline, http.client.HTTPSConnection):
    pass


class _ReleaseHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, deadline: float):
        super().__init__()
        self.deadline = deadline

    def http_open(self, request):
        return self.do_open(lambda host, **kwargs: _ReleaseHTTPConnection(host, deadline=self.deadline, **kwargs), request)


class _ReleaseHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, deadline: float):
        super().__init__()
        self.deadline = deadline

    def https_open(self, request):
        return self.do_open(lambda host, **kwargs: _ReleaseHTTPSConnection(host, deadline=self.deadline, **kwargs), request)


def _open_release_url(request, timeout):
    _checked_https_url(request.full_url)
    deadline = time.monotonic() + timeout
    opener = urllib.request.build_opener(
        _SafeReleaseRedirect(deadline), _ReleaseHTTPHandler(deadline), _ReleaseHTTPSHandler(deadline),
    )
    return opener.open(request, timeout=timeout)


def _request_bytes(url: str, limit: int) -> bytes:
    request = urllib.request.Request(_checked_https_url(url), headers={"User-Agent": f"CRATOR/{APP_VERSION}"})
    deadline = time.monotonic() + METADATA_TIMEOUT
    with _open_release_url(request, timeout=METADATA_TIMEOUT) as response:
        _checked_https_url(response.geturl())
        data = bytearray()
        while len(data) <= limit:
            chunk = _read_release_chunk(response, limit + 1 - len(data), deadline, METADATA_TIMEOUT)
            if not chunk:
                break
            data.extend(chunk)
    if not data or len(data) > limit:
        raise UpdateVerificationError(VERIFICATION_MESSAGE)
    return bytes(data)


def _read_release_chunk(response, size: int, deadline: float, idle_timeout: float) -> bytes:
    """One socket read, bounded by both idle time and the whole operation's deadline."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise UpdateError("The update download took too long. Try again later.")
    # HTTPResponse.read(size) can wait indefinitely when a peer keeps dripping bytes.
    # read1 performs at most one buffered socket read, allowing deadline checks.
    stream = getattr(response, "fp", None)
    raw = getattr(stream, "raw", None)
    connection = getattr(raw, "_sock", None)
    if connection is not None:
        connection.settimeout(min(idle_timeout, remaining))
    chunk = response.read1(size)
    if time.monotonic() > deadline:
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
        with _open_release_url(request, timeout=DOWNLOAD_TIMEOUT) as response, temporary.open("wb") as output:
            _checked_https_url(response.geturl())
            while True:
                chunk = _read_release_chunk(response, min(1024 * 1024, release.asset_size + 1 - size), deadline, DOWNLOAD_TIMEOUT)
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
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        entries = package.infolist()
        if not entries or len(entries) > MAX_ARCHIVE_ENTRIES:
            raise UpdateError("Release ZIP has an invalid number of entries")
        roots: set[str] = set()
        expanded = 0
        for entry in entries:
            raw = entry.filename.replace("\\", "/")
            path = PurePosixPath(raw)
            if not raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
                raise UpdateError(f"Unsafe absolute ZIP path: {raw}")
            if any(part in {"", ".", ".."} for part in path.parts):
                raise UpdateError(f"Unsafe ZIP path: {raw}")
            mode = entry.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise UpdateError(f"Symbolic links are not allowed in releases: {raw}")
            roots.add(path.parts[0])
            expanded += entry.file_size
            if expanded > MAX_EXPANDED_BYTES:
                raise UpdateError("Release expands beyond the configured safety limit")
            if entry.file_size and entry.compress_size == 0:
                raise UpdateError(f"Invalid compressed size for {raw}")
            if entry.compress_size and entry.file_size / entry.compress_size > MAX_COMPRESSION_RATIO:
                raise UpdateError(f"Suspicious compression ratio for {raw}")
        if roots != EXPECTED_ROOTS:
            raise UpdateError(f"Release roots must be exactly {sorted(EXPECTED_ROOTS)}")
        package.extractall(destination)


def validate_manifest(package_root: Path, expected_version: str) -> dict[str, Any]:
    manifest_path = package_root / "update-manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UpdateError(f"Release update-manifest.json is missing or invalid: {exc}") from exc
    if manifest.get("appId") != APP_ID:
        raise UpdateError("Release manifest belongs to a different application")
    if canonical_version(str(manifest.get("version", ""))) != expected_version:
        raise UpdateError("Release tag and package manifest version do not match")
    if tuple(manifest.get("managedPaths", [])) != MANAGED_PATHS:
        raise UpdateError("Release managed-path contract is invalid")
    if tuple(manifest.get("seededPaths", [])) != SEEDED_PATHS:
        raise UpdateError("Release seeded-path contract is invalid")
    for relative in MANAGED_PATHS:
        if not (package_root / Path(relative)).exists():
            raise UpdateError(f"Release is missing managed path: {relative}")
    if not (package_root / "CRATOR_Files" / "gemini_config.json").is_file():
        raise UpdateError("Release is missing the fresh-install Gemini config seed")
    return manifest


def build_release_manifest(output_path: Path | str) -> Path:
    path = Path(output_path)
    payload = {
        "appId": APP_ID,
        "version": APP_VERSION,
        "managedPaths": list(MANAGED_PATHS),
        "seededPaths": list(SEEDED_PATHS),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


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
    ) -> None:
        self._active_work = active_work
        self._packaged = bool(getattr(__import__("sys"), "frozen", False)) if packaged is None else packaged
        self._supported = bool(supported)
        self._platform_name = str(platform_name)
        self._install_mode = str(install_mode)
        self._asset_name = ASSET_NAME
        self._status_path = (status_path or (_default_update_root() / "status.json")).resolve()
        self._licence_status = licence_status or self._local_licence_status
        self._policy = UpdatePolicy(self._status_path.parent / "settings.json", registry_reader)
        self._seen_path = self._status_path.parent / "newest.json"
        self._seen_backup = self._status_path.parent / "newest.backup.json"
        self._newest_record: dict | None = None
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
        self._load_persisted_status()

    def _load_persisted_status(self) -> None:
        try:
            persisted = json.loads(self._status_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(persisted, dict) and persisted.get("state") in TERMINAL_UPDATE_STATES:
            self._status.update(persisted)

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
        """Keep two authenticated receipts and an in-memory floor; repair one damaged copy."""
        records = [self._newest_record] if self._newest_record else []
        for path in (self._seen_path, self._seen_backup):
            record = read_json(path, limit=2 * MAX_MANIFEST_BYTES)
            if record is None:
                continue
            try:
                raw = base64.b64decode(record["manifest"], validate=True)
                signature = record["signature"].encode("ascii")
                payload = verify_release(raw, signature)
                records.append({**record, "version": payload["version"]})
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
        if records:
            newest = max(records, key=lambda item: parse_version(item["version"]))
        else:
            # Upgrade the old version-only format, but never let it override signed history.
            newest = read_json(self._seen_path)
            if self._seen_path.exists() or self._seen_backup.exists():
                try:
                    if not newest or set(newest) != {"version"}:
                        raise ValueError("No intact update history")
                    parse_version(newest["version"])
                except (ValueError, UpdateError, TypeError):
                    raise UpdateVerificationError(VERIFICATION_MESSAGE) from None
        if newest and parse_version(release.version) < parse_version(newest["version"]):
            self._newest_record = newest
            if "manifest" in newest:
                atomic_json(self._seen_backup, newest)
                atomic_json(self._seen_path, newest)
            return False
        if release.manifest_bytes:
            newest = {
                "version": release.version,
                "manifest": base64.b64encode(release.manifest_bytes).decode("ascii"),
                "signature": release.signature_bytes.decode("ascii"),
            }
            # Publish the redundant receipt first so a crash cannot lose a newly observed floor.
            atomic_json(self._seen_backup, newest)
        else:
            newest = {"version": release.version}
        self._newest_record = newest
        atomic_json(self._seen_path, newest)
        return True

    def _eligibility(self, release: ReleaseInfo) -> tuple[str, str]:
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
            return result
        except (UpdateVerificationError, UpdateRejected) as exc:
            state = exc.state if isinstance(exc, UpdateRejected) else "verification_failed"
            return self._set_status(state, message=str(exc), error="", updateAvailable=False)
        except Exception as exc:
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
        if not self._packaged:
            raise UpdateError("In-app installation is available only in the packaged CRATOR application")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before installing an update")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        staging: Path | None = None
        try:
            release = self._release_for_install()
            update_base = self._status_path.parent
            staging = update_base / f"{release.version}-{uuid.uuid4().hex}"
            package_root = staging / "package"
            staging.mkdir(parents=True, exist_ok=False)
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
            validate_manifest(package_root, release.version)
            self._set_status(
                "ready",
                message="Download verified; preparing installation",
                bytesDownloaded=release.asset_size,
                downloadPercent=100.0,
            )
            payload = {
                "installRoot": str(install_root.resolve()),
                "packageRoot": str(package_root.resolve()),
                "stagingRoot": str(staging.resolve()),
                "statusPath": str(self._status_path),
                "oldPid": os.getpid(),
                "oldVersion": APP_VERSION,
                "targetVersion": release.version,
                "host": host,
                "port": int(port),
            }
            payload_path = staging / "apply-update.json"
            payload_path.write_text(json.dumps(payload), encoding="utf-8")
            helper = package_root / "CRATOR.exe"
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
                cwd=str(package_root),
                close_fds=True,
                creationflags=creation_flags,
            )
            return {**result, "started": True, "targetVersion": release.version}
        except Exception as exc:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
            message = str(exc)
            state = exc.state if isinstance(exc, UpdateRejected) else (
                "verification_failed" if isinstance(exc, UpdateVerificationError) else "failed"
            )
            wording = VERIFICATION_MESSAGE if state == "verification_failed" else (
                message if state != "failed" else "Update could not be installed"
            )
            self._set_status(state, message=wording, error="" if state != "failed" else message, updateAvailable=False)
            try:
                self._persist_status()
            except OSError:
                pass
            raise UpdateError(message) from exc
        finally:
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
                    "The verified macOS ZIP is in Downloads. Quit CRATOR, extract the ZIP, "
                    "and replace CRATOR.app in Applications." + open_warning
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
            message = str(exc)
            state = exc.state if isinstance(exc, UpdateRejected) else (
                "verification_failed" if isinstance(exc, UpdateVerificationError) else "failed"
            )
            wording = VERIFICATION_MESSAGE if state == "verification_failed" else message
            self._set_status(state, message=wording, error="" if state != "failed" else message, updateAvailable=False)
            self._persist_status_best_effort()
            raise UpdateError(message) from exc
        finally:
            self._operation_lock.release()

def _pid_exists(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x100000, False, pid)
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _wait_for_exit(pid: int, timeout: float = 45) -> None:
    deadline = time.monotonic() + timeout
    while _pid_exists(pid):
        if time.monotonic() >= deadline:
            raise UpdateError("The old CRATOR process did not exit in time")
        time.sleep(0.25)


def _remove_retry(path: Path, timeout: float = 25) -> None:
    deadline = time.monotonic() + timeout
    while path.exists():
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink()
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.5)


def _copy_item(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, target)
    else:
        shutil.copy2(source, target)


def _healthy(host: str, port: int, version: str, timeout: float = 40) -> bool:
    deadline = time.monotonic() + timeout
    url = f"http://{host}:{port}/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                payload = json.loads(response.read().decode("utf-8"))
                if payload.get("status") == "ok" and payload.get("appId") == APP_ID and payload.get("version") == version:
                    return True
        except Exception:
            pass
        time.sleep(0.75)
    return False


def apply_staged_update(payload_path: Path | str) -> int:
    payload = json.loads(Path(payload_path).read_text(encoding="utf-8"))
    install_root = Path(payload["installRoot"]).resolve()
    package_root = Path(payload["packageRoot"]).resolve()
    staging_root = Path(payload["stagingRoot"]).resolve()
    status_path = Path(payload.get("statusPath") or (staging_root.parent / "status.json")).resolve()
    old_pid = int(payload["oldPid"])
    old_version = canonical_version(payload.get("oldVersion") or APP_VERSION)
    target_version = canonical_version(payload["targetVersion"])
    host = str(payload["host"])
    port = int(payload["port"])
    validate_manifest(package_root, target_version)
    if package_root.parent != staging_root or install_root == staging_root or install_root in staging_root.parents:
        raise UpdateError("Updater staging/install path relationship is unsafe")
    if status_path.parent != staging_root.parent:
        raise UpdateError("Updater status path is outside the update state directory")
    backup_root = staging_root / "backup"
    backup_root.mkdir(parents=True, exist_ok=True)
    _wait_for_exit(old_pid)
    installed: list[Path] = []
    backed_up: list[tuple[Path, Path]] = []
    new_process: Any = None
    try:
        _write_update_status_best_effort(status_path, {
            "state": "installing",
            "latestVersion": target_version,
            "updateAvailable": True,
            "message": f"Installing CRATOR {target_version} and restarting",
            "error": "",
        })
        for relative in MANAGED_PATHS:
            target = install_root / Path(relative)
            backup = backup_root / Path(relative)
            if target.exists():
                _copy_item(target, backup)
                backed_up.append((target, backup))
            _remove_retry(target)
            _copy_item(package_root / Path(relative), target)
            installed.append(target)
        installed_exe = install_root / "CRATOR.exe"
        new_process = subprocess.Popen([str(installed_exe), "--updated-from", old_version], cwd=str(install_root), close_fds=True)
        if not _healthy(host, port, target_version):
            raise UpdateError("Updated CRATOR failed its exact version health check")
        _write_update_status_best_effort(status_path, {
            "state": "updated",
            "currentVersion": target_version,
            "latestVersion": target_version,
            "updateAvailable": False,
            "message": f"CRATOR {target_version} was installed successfully",
            "error": "",
            "updatedAt": utc_now(),
            "downloadPercent": 100.0,
        })
        return 0
    except Exception as exc:
        if new_process and hasattr(new_process, "poll") and new_process.poll() is None:
            try:
                new_process.terminate()
                new_process.wait(timeout=8)
            except Exception:
                try:
                    new_process.kill()
                except Exception:
                    pass
        for target in reversed(installed):
            try:
                _remove_retry(target)
            except OSError:
                pass
        for target, backup in backed_up:
            if backup.exists():
                _copy_item(backup, target)
        old_exe = install_root / "CRATOR.exe"
        _write_update_status_best_effort(status_path, {
            "state": "rolled_back",
            "currentVersion": old_version,
            "latestVersion": target_version,
            "updateAvailable": True,
            "message": "The previous working CRATOR version was restored",
            "error": str(exc),
            "rolledBackAt": utc_now(),
        })
        if old_exe.exists():
            subprocess.Popen([str(old_exe), "--update-rollback"], cwd=str(install_root), close_fds=True)
        return 1
