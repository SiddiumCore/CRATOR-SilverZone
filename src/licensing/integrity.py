"""Read-only verification of a signed inventory relative to one active payload."""

import hashlib
import os
import re
import stat
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .releases import ReleaseVerificationError, verify_signed_manifest, version_tuple

INTEGRITY_PATH = "CRATOR_Files/integrity.json"
MAX_BYTES = 16 * 1024 * 1024
MAX_FILES = 100000
CODE_SUFFIXES = {".exe", ".dll", ".pyd", ".so", ".dylib"}  # unlisted code; .so/.dylib on a Mac (FINDINGS F6)


@dataclass(frozen=True)
class IntegrityResult:
    ok: bool
    reason: str

    @property
    def state(self):
        return "ok" if self.ok else "tampered"


def safe_relative(value: str) -> bool:
    if not isinstance(value, str) or not value or len(value) > 1024:
        return False
    parts = value.split("/")
    devices = {"con", "prn", "aux", "nul", "conin$", "conout$"} | {
        prefix + suffix for prefix in ("com", "lpt") for suffix in "123456789\u00b9\u00b2\u00b3"
    }
    return all(
        part not in ("", ".", "..") and not part.endswith((".", " "))
        and not re.search(r'[\x00-\x1f\x7f<>:"\\|?*\ud800-\udfff]', part)
        and part.split(".")[0].rstrip(" ").casefold() not in devices
        for part in parts
    )


def validate_inventory(data, *, version=None, build=None):
    if not isinstance(data, dict) or set(data) != {"v", "kid", "version", "build", "files"}:
        raise ValueError("bad_manifest")
    if type(data["v"]) is not int or data["v"] != 1:
        raise ValueError("bad_manifest")
    if not isinstance(data["kid"], str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", data["kid"]):
        raise ValueError("bad_manifest")
    version_tuple(data["version"])
    if not isinstance(data["build"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", data["build"]):
        raise ValueError("bad_manifest")
    if (version is not None and data["version"] != version) or (build is not None and data["build"] != build):
        raise ValueError("build_mismatch")
    entries = data["files"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_FILES:
        raise ValueError("bad_manifest")
    seen = set()
    paths = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"path", "size", "sha256"}:
            raise ValueError("bad_manifest")
        path = entry["path"]
        if not safe_relative(path) or path.casefold() in seen:
            raise ValueError("bad_manifest")
        if path.casefold() in {INTEGRITY_PATH.casefold(), (INTEGRITY_PATH + ".sig").casefold()}:
            raise ValueError("bad_manifest")
        seen.add(path.casefold())
        paths.append(path)
        if type(entry["size"]) is not int or entry["size"] < 0:
            raise ValueError("bad_manifest")
        if not isinstance(entry["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ValueError("bad_manifest")
    if paths != sorted(paths):
        raise ValueError("bad_manifest")
    return data


def is_link(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)


def checked_path(root: Path, relative: str) -> Path:
    current = root
    if is_link(current):
        raise ValueError("unsafe_path")
    for part in PurePosixPath(relative).parts:
        current = current / part
        if is_link(current):
            raise ValueError("unsafe_path")
    return current


def payload_files(root: Path):
    if is_link(root):
        raise ValueError("unsafe_path")
    def failed(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=failed, followlinks=False):
        for name in dirs + files:
            path = Path(folder) / name
            if is_link(path):
                raise ValueError("unsafe_path")
        for name in files:
            yield Path(folder) / name


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_inventory(root: Path, *, version=None, build=None):
    path = checked_path(root, INTEGRITY_PATH)
    signature = checked_path(root, INTEGRITY_PATH + ".sig")
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    with signature.open("rb") as handle:
        sig = handle.read(129)
    data = verify_signed_manifest(raw, sig, max_bytes=MAX_BYTES)
    return validate_inventory(data, version=version, build=build)


def _verify_entry(root, entry):
    path = checked_path(root, entry["path"])
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        return IntegrityResult(False, "missing_file")
    if info.st_size != entry["size"]:
        return IntegrityResult(False, "size_mismatch")
    if hash_file(path) != entry["sha256"]:
        return IntegrityResult(False, "hash_mismatch")
    return IntegrityResult(True, "ok")


def _failure(error):
    if isinstance(error, ReleaseVerificationError):
        return IntegrityResult(False, "bad_signature")
    if isinstance(error, FileNotFoundError):
        return IntegrityResult(False, "missing_file")
    if isinstance(error, ValueError):
        reason = str(error)
        return IntegrityResult(False, reason if reason in {"bad_manifest", "build_mismatch", "unsafe_path"} else "bad_manifest")
    return IntegrityResult(False, "io_error")


def verify_payload(root, *, version=None, build=None) -> IntegrityResult:
    try:
        root = Path(root).absolute()
        data = read_inventory(root, version=version, build=build)
        # Each entry still checks its entire path and hashes its actual bytes on every call.
        # Bound parallel I/O; do not cache a previous success or trust file timestamps.
        with ThreadPoolExecutor(max_workers=4, initializer=below_normal_priority) as pool:
            results = pool.map(lambda entry: _verify_entry(root, entry), data["files"])
            for result in results:
                if not result.ok:
                    return result
        listed = {entry["path"] for entry in data["files"]}
        for path in payload_files(root):
            if path.suffix.lower() in CODE_SUFFIXES and path.relative_to(root).as_posix() not in listed:
                return IntegrityResult(False, "extra_code")
        return IntegrityResult(True, "ok")
    except (OSError, ValueError) as error:
        return _failure(error)


def verify_runner(root, executable, *, version=None, build=None) -> IntegrityResult:
    """Authenticate the actual runner before parsing arguments or opening input."""
    try:
        root = Path(root).absolute()
        actual = Path(executable).absolute()
        # Nuitka uses Windows short directory names for sys.executable. Normalize aliases
        # for inventory lookup, then reject links in the original chain before hashing.
        relative = actual.resolve().relative_to(root.resolve()).as_posix()
        data = read_inventory(root, version=version, build=build)
        entry = next((item for item in data["files"] if item["path"].casefold() == relative.casefold()), None)
        if entry is None:
            return IntegrityResult(False, "runner_unlisted")
        if any(is_link(path) for path in (actual, *actual.parents)):
            raise ValueError("unsafe_path")
        return _verify_entry(root, {**entry, "path": relative})
    except (OSError, ValueError) as error:
        return _failure(error)


def below_normal_priority():
    if os.name == "nt":
        try:
            import ctypes

            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentThread.restype = ctypes.c_void_p
            kernel.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
            kernel.SetThreadPriority(kernel.GetCurrentThread(), -1)
        except (OSError, AttributeError):
            pass


class IntegrityCheck:
    def __init__(self, root, *, enabled, version=None, build=None, verify=verify_payload, timeout=60, retry_pause=2.0):
        self.root, self.enabled = root, enabled
        self.version, self.build, self.verify = version, build, verify
        self.timeout, self.retry_pause = timeout, retry_pause
        self.result = None
        self.done = threading.Event()
        self._lock = threading.Lock()
        self._thread = None
        if not enabled:
            self.result = IntegrityResult(True, "disabled")
            self.done.set()

    @property
    def state(self):
        return self.result.state if self.result else "pending"

    def start(self):
        with self._lock:
            if self.enabled and self._thread is None:
                self._thread = threading.Thread(target=self._run, name="crator-integrity", daemon=True)
                self._thread.start()

    def _run(self, attempts=3):
        below_normal_priority()
        result = None
        try:
            for attempt in range(attempts):
                try:
                    result = self.verify(self.root, version=self.version, build=self.build)
                except Exception:
                    result = IntegrityResult(False, "io_error")
                # A read error can be an antivirus or backup tool holding a file for a moment:
                # retry before calling the copy damaged. Real changes fail every time.
                if result.reason != "io_error" or attempt == attempts - 1:
                    break
                threading.Event().wait(self.retry_pause)
        finally:
            # Published once the retries have decided: during a retry pause the banner said
            # "changed or damaged" for a copy that was fine (inspection Lc4, 24 Oct 2026).
            self.result = result if result is not None else IntegrityResult(False, "io_error")
            self.done.set()

    def require_ok(self):
        from .client import LicenceError

        self.start()
        if not self.done.wait(self.timeout):
            raise LicenceError("licence_integrity_checking")
        if not self.result.ok:
            raise LicenceError("licence_tampered")
