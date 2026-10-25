"""Bounded installation metadata and durable single-file replacements."""

import ctypes
import json
import os
import re
import time
import uuid
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from src.licensing.integrity import checked_path, is_link


class UpdateError(RuntimeError):
    pass


POINTER_PATTERN = re.compile(r"versions/[0-9A-Za-z][0-9A-Za-z._-]{0,79}")
JOURNAL_FIELDS = {"phase", "oldActive", "oldPrevious", "newActive", "version", "build", "nonce"}
PHASES = {"prepared", "waiting", "switched", "started", "committed", "rolled_back"}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def read_metadata(path: Path, limit=8192):
    if is_link(path):
        raise UpdateError("Unsafe installation metadata")
    with path.open("rb") as handle:
        raw = handle.read(limit + 1)
    if not raw or len(raw) > limit:
        raise UpdateError("Installation metadata is too large or empty")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, UnicodeError) as exc:
        raise UpdateError("Installation metadata is invalid") from exc


def atomic_metadata(path: Path, data):
    """Flush first, then replace on the same volume with Windows write-through."""
    if is_link(path.parent) or (path.exists() and is_link(path)):
        raise UpdateError("Unsafe installation metadata")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("xb") as handle:
            handle.write((json.dumps(data, ensure_ascii=True) + "\n").encode("ascii"))
            handle.flush()
            os.fsync(handle.fileno())
        deadline = time.monotonic() + 5
        while True:
            try:
                if os.name == "nt":
                    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                    kernel.MoveFileExW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
                    if not kernel.MoveFileExW(str(temporary), str(path), 0x1 | 0x8):
                        raise ctypes.WinError(ctypes.get_last_error())
                else:
                    os.replace(temporary, path)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
    finally:
        temporary.unlink(missing_ok=True)


def valid_reference(value):
    return isinstance(value, str) and POINTER_PATTERN.fullmatch(value) is not None and ".." not in value


def payload_path(root, reference):
    if not valid_reference(reference):
        raise UpdateError("The installed version pointer is invalid")
    try:
        folder = checked_path(root, reference)
        executable = checked_path(folder, "CRATOR.exe")
        if not folder.is_dir() or not executable.is_file():
            raise ValueError("Missing payload")
        return folder
    except (OSError, ValueError) as exc:
        raise UpdateError("The installed version is missing or unsafe") from exc


def validate_pointer(root, pointer):
    if not isinstance(pointer, dict) or set(pointer) != {"active", "previous"}:
        raise UpdateError("The installed version pointer is invalid")
    payload_path(root, pointer["active"])
    # The previous version is only a rollback target. A user, Disk Cleanup or an IT script may
    # delete its folder to free space, and the intact active version must still start, update
    # and be repaired by the installer (inspection U2, 24 Oct 2026). It stays a safe reference.
    previous = pointer["previous"]
    if not valid_reference(previous):
        raise UpdateError("The installed version pointer is invalid")
    current = Path(root)
    for part in PurePosixPath(previous).parts:
        current = current / part
        try:
            linked = is_link(current)
        except FileNotFoundError:
            break  # deleted: nothing below it can be a link
        except OSError as exc:
            raise UpdateError("The installed version is missing or unsafe") from exc
        if linked:
            raise UpdateError("The installed version is missing or unsafe")
    return pointer


def read_pointer(root):
    return validate_pointer(root, read_metadata(root / "current.json"))


def read_journal(root):
    journal = read_metadata(root / "update-state.json")
    if not isinstance(journal, dict) or set(journal) != JOURNAL_FIELDS:
        raise UpdateError("The update journal is invalid")
    if not all(isinstance(value, str) for value in journal.values()) or journal["phase"] not in PHASES:
        raise UpdateError("The update journal is invalid")
    if not all(valid_reference(journal[key]) for key in ("oldActive", "oldPrevious", "newActive")):
        raise UpdateError("The update journal has an unsafe pointer")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", journal["version"]):
        raise UpdateError("The update journal version is invalid")
    if not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]{0,79}", journal["build"]) or ".." in journal["build"]:
        raise UpdateError("The update journal build is invalid")
    if not re.fullmatch(r"[0-9a-f]{32}", journal["nonce"]):
        raise UpdateError("The update journal nonce is invalid")
    return journal


def installed_root(folder):
    folder = Path(folder).absolute()
    root = folder.parent.parent if folder.parent.name == "versions" else folder
    if is_link(root) or not (root / "CRATOR.exe").is_file():
        raise UpdateError("Download the new version from the website.")
    pointer = read_pointer(root)
    if folder.parent.name == "versions" and folder != root / pointer["active"]:
        raise UpdateError("Download the new version from the website.")
    return root


def dos_path(final_name: str) -> str:
    """A GetFinalPathNameByHandle result as an ordinary path.

    ``\\\\?\\C:\\...`` becomes ``C:\\...`` and ``\\\\?\\UNC\\server\\share\\...`` becomes
    ``\\\\server\\share\\...``, so an installation on a network share is recognised (inspection U9).
    """
    if final_name.startswith("\\\\?\\UNC\\"):
        return "\\\\" + final_name[len("\\\\?\\UNC\\"):]
    return final_name.removeprefix("\\\\?\\")


class InstallationLock:
    """The open, non-shared Windows handle is inherited by the update helper."""

    def __init__(self, root, inherited=None):
        self.handle = None
        self.file = None
        if is_link(root):
            raise UpdateError("Unsafe installation lock")
        if os.name == "nt":
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                          ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
            kernel.CreateFileW.restype = ctypes.c_void_p
            if inherited is not None:
                if type(inherited) is not int or not 0 < inherited < 2 ** 64:
                    raise UpdateError("The inherited installation lock is invalid")
                kernel.GetFinalPathNameByHandleW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                                           ctypes.c_uint32, ctypes.c_uint32]
                name = ctypes.create_unicode_buffer(32768)
                length = kernel.GetFinalPathNameByHandleW(inherited, name, len(name), 0)
                actual = dos_path(name.value)
                if not 0 < length < len(name) or Path(actual) != (root / "update.lock").absolute():
                    raise UpdateError("The inherited installation lock is invalid")
                self.handle = inherited
            else:
                path = root / "update.lock"
                if path.exists() and is_link(path):
                    raise UpdateError("Unsafe installation lock")
                self.handle = kernel.CreateFileW(str(path), 0xC0000000, 0, None, 4, 0x80, None)
                if self.handle == ctypes.c_void_p(-1).value:
                    self.handle = None
                    if ctypes.get_last_error() == 32:
                        raise UpdateError("Another update operation is already in progress")
                    raise ctypes.WinError(ctypes.get_last_error())
        else:
            import fcntl

            self.file = (root / "update.lock").open("a+b")
            try:
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                self.file.close()
                raise UpdateError("Another update operation is already in progress") from exc

    def child_options(self):
        if self.handle is None:
            return {}
        import subprocess

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.SetHandleInformation.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
        if not kernel.SetHandleInformation(self.handle, 1, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        startup = subprocess.STARTUPINFO()
        startup.lpAttributeList = {"handle_list": [self.handle]}
        return {"startupinfo": startup}

    def close(self):
        if self.handle is not None:
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel.CloseHandle(self.handle)
            self.handle = None
        if self.file is not None:
            self.file.close()
            self.file = None


@contextmanager
def installation_lock(root, inherited=None):
    lock = InstallationLock(root, inherited)
    try:
        yield lock
    finally:
        lock.close()


def recover_locked(root):
    if not (root / "update-state.json").exists():
        return False
    journal = read_journal(root)
    if journal["phase"] in {"committed", "rolled_back"}:
        return False
    old = validate_pointer(root, {"active": journal["oldActive"], "previous": journal["oldPrevious"]})
    atomic_metadata(root / "current.json", old)
    atomic_metadata(root / "update-state.json", {**journal, "phase": "rolled_back"})
    return True


def recover_installation(root):
    """Same recovery contract as the native launcher; a live updater owns recovery."""
    try:
        lock = InstallationLock(root)
    except UpdateError as exc:
        if str(exc) == "Another update operation is already in progress":
            return False
        raise
    try:
        return recover_locked(root)
    finally:
        lock.close()
