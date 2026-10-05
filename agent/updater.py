"""Fail-closed GitHub Release updater for packaged CRATOR installations."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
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


REPOSITORY = "SiddiumCore/OMR"
ASSET_NAME = "CRATOR.zip"
MAC_ASSET_NAME = "CRATOR-macOS-arm64.zip"
LATEST_RELEASE_API = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
ALLOWED_HOSTS = {
    "api.github.com",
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
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "CRATOR" / "updates"
    return Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "CRATOR" / "updates"


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag: str
    asset_url: str
    asset_size: int
    sha256: str
    html_url: str


def parse_version(value: str) -> tuple[int, int, int]:
    match = SEMVER.fullmatch(str(value).strip())
    if not match:
        raise UpdateError(f"Release version is not strict semantic versioning: {value!r}")
    return tuple(int(part) for part in match.groups())  # type: ignore[return-value]


def canonical_version(value: str) -> str:
    return ".".join(str(part) for part in parse_version(value))


def _checked_https_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ALLOWED_HOSTS:
        raise UpdateError("Updater refused a non-GitHub or non-HTTPS URL")
    return value


def _request_json(url: str, timeout: int = 20) -> dict[str, Any]:
    request = urllib.request.Request(
        _checked_https_url(url),
        headers={"Accept": "application/vnd.github+json", "User-Agent": f"CRATOR/{APP_VERSION}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            _checked_https_url(response.geturl())
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, urllib.error.URLError, json.JSONDecodeError) as exc:
        raise UpdateError(f"Could not read the GitHub release feed: {exc}") from exc
    if not isinstance(payload, dict):
        raise UpdateError("GitHub release response was not an object")
    return payload


def discover_latest_release(asset_name: str = ASSET_NAME) -> ReleaseInfo:
    payload = _request_json(LATEST_RELEASE_API)
    if payload.get("draft") or payload.get("prerelease"):
        raise UpdateError("GitHub's latest release is not a stable published release")
    tag = str(payload.get("tag_name", ""))
    version = canonical_version(tag)
    matches = [asset for asset in payload.get("assets", []) if asset.get("name") == asset_name]
    if len(matches) != 1:
        raise UpdateError(f"Release must contain exactly one asset named {asset_name}")
    asset = matches[0]
    digest = str(asset.get("digest", ""))
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise UpdateError(f"GitHub did not report a valid SHA-256 digest for {asset_name}")
    size = int(asset.get("size", 0))
    if size <= 0:
        raise UpdateError("GitHub reported an invalid release asset size")
    return ReleaseInfo(
        version=version,
        tag=tag,
        asset_url=_checked_https_url(str(asset.get("browser_download_url", ""))),
        asset_size=size,
        sha256=digest.split(":", 1)[1].lower(),
        html_url=_checked_https_url(str(payload.get("html_url", ""))),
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
    temporary = destination.with_suffix(".part")
    temporary.unlink(missing_ok=True)
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            _checked_https_url(response.geturl())
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                digest.update(chunk)
                size += len(chunk)
                if size > release.asset_size:
                    raise UpdateError("Downloaded release is larger than GitHub declared")
                if progress_callback is not None:
                    progress_callback(size, release.asset_size)
        if size != release.asset_size:
            raise UpdateError("Downloaded release size does not match GitHub")
        if digest.hexdigest().lower() != release.sha256:
            raise UpdateError("Downloaded release SHA-256 does not match GitHub")
        os.replace(temporary, destination)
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
    ) -> None:
        self._active_work = active_work
        self._packaged = bool(getattr(__import__("sys"), "frozen", False)) if packaged is None else packaged
        self._supported = bool(supported)
        self._platform_name = str(platform_name)
        self._install_mode = str(install_mode)
        self._asset_name = ASSET_NAME
        self._status_path = (status_path or (_default_update_root() / "status.json")).resolve()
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
            snapshot["updateAvailable"] = (
                parse_version(self._latest.version) > parse_version(APP_VERSION)
            )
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
            snapshot["downloadUrl"] = self._latest.asset_url
            snapshot["releaseUrl"] = self._latest.html_url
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

    def check(self) -> dict[str, Any]:
        if not self._supported:
            raise UpdateError(
                "In-app updates are not available for this CRATOR platform build"
            )
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before checking for updates")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        with self._status_lock:
            previous_terminal = (
                dict(self._status)
                if self._status.get("state") in TERMINAL_UPDATE_STATES
                else None
            )
            previous_latest = self._latest
        self._set_status("checking", message="Checking GitHub Releases", error="")
        try:
            self._latest = discover_latest_release()
            available = parse_version(self._latest.version) > parse_version(APP_VERSION)
            result = self._set_status(
                "available" if available else "current",
                latestVersion=self._latest.version,
                updateAvailable=available,
                checkedAt=utc_now(),
                message=(
                    f"Version {self._latest.version} is available"
                    if available
                    else "CRATOR is up to date"
                ),
                error="",
            )
            self._persist_status_best_effort()
            return result
        except Exception as exc:
            message = str(exc)
            if previous_terminal is not None:
                with self._status_lock:
                    self._status.clear()
                    self._status.update(previous_terminal)
                    self._latest = previous_latest
            else:
                self._set_status(
                    "check_failed",
                    checkedAt=utc_now(),
                    message="Could not check for updates",
                    error=message,
                )
            # Do not replace a persisted terminal result when the background
            # refresh triggered by UI acknowledgement cannot reach GitHub.
            # A later successful check durably supersedes that result.
            raise UpdateError(message) from exc
        finally:
            self._operation_lock.release()

    def prepare_and_launch(self, install_root: Path, host: str, port: int) -> dict[str, Any]:
        if not self._supported:
            raise UpdateError(
                "In-app updates are not available for this CRATOR platform build"
            )
        if not self._packaged:
            raise UpdateError("In-app installation is available only in the packaged CRATOR application")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before installing an update")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        staging: Path | None = None
        try:
            release = self._latest or discover_latest_release()
            self._latest = release
            if parse_version(release.version) <= parse_version(APP_VERSION):
                raise UpdateError("No newer stable CRATOR release is available")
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
            self._set_status("failed", message="Update could not be installed", error=message)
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
    update: it verifies the GitHub asset, saves a versioned ZIP in Downloads,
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
    ) -> None:
        super().__init__(
            active_work,
            packaged=packaged,
            status_path=status_path,
            supported=True,
            platform_name="macos",
            install_mode="assisted",
        )
        self._asset_name = MAC_ASSET_NAME
        self._downloads_dir = (downloads_dir or (Path.home() / "Downloads")).resolve()
        self._open_download = open_download

    def check(self) -> dict[str, Any]:
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before checking for updates")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        with self._status_lock:
            previous_terminal = (
                dict(self._status)
                if self._status.get("state") in TERMINAL_UPDATE_STATES
                else None
            )
            previous_latest = self._latest
        self._set_status("checking", message="Checking GitHub Releases", error="")
        try:
            self._latest = discover_latest_release(self._asset_name)
            available = parse_version(self._latest.version) > parse_version(APP_VERSION)
            result = self._set_status(
                "available" if available else "current",
                latestVersion=self._latest.version,
                updateAvailable=available,
                checkedAt=utc_now(),
                message=(
                    f"Version {self._latest.version} is available for Apple silicon"
                    if available
                    else "CRATOR is up to date"
                ),
                error="",
            )
            self._persist_status_best_effort()
            return result
        except Exception as exc:
            message = str(exc)
            if previous_terminal is not None:
                with self._status_lock:
                    self._status.clear()
                    self._status.update(previous_terminal)
                    self._latest = previous_latest
            else:
                self._set_status(
                    "check_failed",
                    checkedAt=utc_now(),
                    message="Could not check for updates",
                    error=message,
                )
            # Preserve any terminal result on disk until a successful check
            # acknowledges it with a durable current/available state.
            raise UpdateError(message) from exc
        finally:
            self._operation_lock.release()

    def prepare_and_launch(self, install_root: Path, host: str, port: int) -> dict[str, Any]:
        del install_root, host, port
        if not self._packaged:
            raise UpdateError("Update download is available only in the packaged CRATOR application")
        if self._active_work():
            raise UpdateError("Finish or stop all sheet processing, handwriting reading and JPG work before downloading an update")
        if not self._operation_lock.acquire(blocking=False):
            raise UpdateError("Another update operation is already in progress")
        destination: Path | None = None
        try:
            release = self._latest or discover_latest_release(self._asset_name)
            self._latest = release
            if parse_version(release.version) <= parse_version(APP_VERSION):
                raise UpdateError("No newer stable CRATOR release is available")

            self._downloads_dir.mkdir(parents=True, exist_ok=True)
            destination = self._downloads_dir / f"CRATOR-macOS-{release.version}-arm64.zip"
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
                self._set_status(
                    "downloading",
                    assetSize=total,
                    bytesDownloaded=downloaded,
                    downloadPercent=round(
                        min(100.0, downloaded / max(total, 1) * 100.0), 1
                    ),
                )

            download_verified(release, destination, report_progress)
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
            self._set_status("failed", message="Update could not be downloaded", error=message)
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
