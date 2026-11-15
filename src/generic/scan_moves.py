"""Moving the scans of a processed batch out of the scans folder (SilverZone; owner, 14 November 2026; ADR-057).

The owner: "After the files are scanned in the input folder, a Processed_files folder in the input folder and shift
all the input files and folders into that, like cut it", and "Any file the CRATOR cannot process ... they should be
in a different folder ... Error_files". After a run that ended "done":

- every sheet whose engine status is ``error`` (``unreadable``, ``no_markers``, ``frame_check``: the picture could not
  be opened, the corner marks were not found, the sheet is not straight) goes to Error_files; every other sheet the
  run read (also one without a barcode) goes to Processed_files; each keeps the folder it was in;
- a folder all of whose sheets moved is "cut" whole: its other files go to Processed_files too and the emptied folder
  is removed. A folder that still holds a sheet that did not move, a scan CRATOR does not read (a PDF), a link, or a
  file that is new since the run started keeps its files. The scans folder itself is never removed.

These scans are often the owner's only copies, so: nothing is ever overwritten (a name already taken becomes
``name (2)``); a file moves only while it is the file that was read or planned (size and time; on another drive its
bytes, against the run's own sha256 or the file's own hash taken before the copy, and the copy hashed again after);
at every moment each file is in exactly one place a reader can find; the plan of every new place is written whole
(and flushed to disk) before the first file moves; the progress is appended as it goes, and recovery decides from
what is on disk, using the progress only to go faster. One process at a time works on a batch's move (an
operating-system lock, released by the system when its holder dies).

The record, in ``<batch>/.crator/moves/`` (``sheet_files`` reads it to find a scan):

- ``state.json``  what the screens show: waiting, moving, done, stopped, failed, off; counts; reasons.
- ``plan.jsonl``  header (scans folder, the two folders, the run it belongs to), then one line per sheet:
  ``{"i", "p": original path, "k": "p"|"e", "r": place below that folder, "s": fingerprint, "h": sha256}`` or
  ``{"i", "p", "keep": reason}``.
- ``extra-<n>.jsonl``  the other files of the folders cut whole, planned once the sheets are done.
- ``progress.jsonl``  ``{"i" | "x"+"n", "s": moved|copied|renamed|kept, ...}`` and ``{"d": folder, "s": "removed"}``.
"""

from __future__ import annotations

import errno
import hashlib
import itertools
import json
import os
import re
import shutil
import stat as stat_module
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from src.generic.sheet_files import (
    ERROR_NAME, MARKER, PLAN_FILE, PROCESSED_NAME, PROGRESS_FILE, READ_WAITS, REGISTRY, SKIPPED_NAMES, STATE_FILE,
    crator_folder_of, moves_folder, open_patiently, path_text_key, read_bytes_patiently, registry_lines, registry_path,
    scan_fingerprint, scans_key, skip_dir,
)

FORMAT = 1
PROCESSED, ERRORS = "p", "e"
# What a scan is (as ``runner.discover_sheets`` lists them): a folder holding one that did not move is not cut.
SHEET_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"})
# Scans in a format CRATOR does not read (a PDF of rescans, a camera picture, an archive of scans) keep their folder:
# moving them would hide work that was never done.
UNREAD_SCAN_SUFFIXES = frozenset({
    ".pdf", ".gif", ".jp2", ".j2k", ".jpx", ".heic", ".heif", ".dng", ".raw", ".cr2", ".nef", ".arw", ".psd", ".pbm",
    ".pgm", ".ppm", ".pnm", ".tga", ".xps", ".oxps", ".zip", ".7z", ".rar",
})
# Windows and macOS keep these up to date by themselves (thumbnails, folder settings): never new work.
SYSTEM_FILES = frozenset({"thumbs.db", "desktop.ini", ".ds_store", "ehthumbs.db", "ehthumbs_vista.db"})
# A file changed less than this before the run started counts as changed after it (clock and file-time steps).
RECENT_SLACK = 5.0
MAX_PATH = 259
# Windows makes a folder only up to 247 characters (a file in it then up to 259) without long paths.
MAX_DIR = 247
TEMP_SUFFIX = ".crator-part"
# The lock one writer of a batch's result files holds (finish.LOCK_FILE, ADR-056): it lies in a batch folder, never a
# scans folder; met there all the same, it is left alone and changes nothing about the folder.
FILES_LOCK = ".crator.lock"
CHUNK = 1024 * 1024
FLUSH_EVERY = 1000
FLUSH_SECONDS = 0.5
STATE_SECONDS = 0.5
RETRY_WAITS = (2.0, 10.0)
DEVICE_ERRORS_TO_STOP = 20
SPACE_MARGIN = 256 * 1024 * 1024
SAMPLES = 20

# Why a file stayed where it was (shown on screen as they are).
CHANGED = "changed since it was read"
NOT_FOUND = "not found"
OUTSIDE = "outside the scanned sheets folder (a link)"
TOO_LONG = "its new path would be too long for Windows"
IN_USE = "open in another program"
NO_PERMISSION = "no permission"
NOT_REMOVED = "could not be removed from the scanned sheets folder"
UNAVAILABLE = "drive not available"
COPY_DIFFERS = "the copy did not match"
# Reasons that can change (Try again may move the scan); the others are permanent (a link, a path too long, a scan
# changed or gone): no Try again is offered for them, nor a warning before every run of the folder.
RETRYABLE = frozenset({IN_USE, NO_PERMISSION, NOT_REMOVED, UNAVAILABLE, COPY_DIFFERS})
# A sheet whose record holds neither its size and time nor its bytes as read ("scan", "sha256": a file that could not
# be looked at when it was read, or a record older than 2.2.0): nothing proves that a file at its place is its scan, so
# it is never moved on its name (review of 15 November 2026). For good: no Try again.
NO_PROOF = "with no record of what it was when it was read (its size, time or contents)"
# Move now on a batch none of whose sheets has that proof: not offered, and refused, with what to do.
OLD_RECORD = ("The scans of this batch stay where they are: the CRATOR that read it kept no record of what each scan was "
              "(its size, time or contents), so nothing would prove that a file there is the scan that was read. To "
              "move them, process the batch again with this version.")
SCANS_GONE = ("The drive of the scanned sheets folder is not available: what moved stays moved, the rest stays in the "
              "scanned sheets folder.")
MOVED_LIST = "moved-files.txt"


class MoveStopped(Exception):
    """The move cannot go on now (drive gone, disk full, no permission at all); what moved stays moved."""


class _Deferred(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------------------------------------------- small tools


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat()


# On Windows a file that a reader holds open cannot be replaced, and a file cannot be opened at the instant it is
# replaced (or while another program holds it unshared): both are refused with PermissionError and pass in well under a
# millisecond when the other side is CRATOR's own (review of 15 November 2026). The waits before trying again (a
# reader: ``sheet_files.READ_WAITS``, about 0.2 s in all):
WRITE_WAITS = READ_WAITS + (0.25,) * 37  # a write that must go in: about 9.5 s in all, quickly at first
QUICK_WAITS = (0.001, 0.002)  # the mover's counts while it moves: never held up by a reader
MOVER_WAITS = READ_WAITS + (0.25,) * 20  # the mover reading its own record: about 5 s
LOOK_AGAIN = (0.005, 0.02)  # a state missing or damaged is looked at again before it is believed
LOCK_WAITS = (0.002, 0.005, 0.01, 0.02, 0.05)  # the mover taking the move's lock while a reader looks at it


def write_json(path: Path, payload: Any, patient: bool = True) -> bool:
    """Atomic and durable JSON: a temporary file of its own, flushed to disk, then a replace. After a power cut the
    file is the old one or the new one, never empty. A replace refused while a reader holds the file is tried again
    (``WRITE_WAITS``; PermissionError after them). ``patient=False`` (the mover's counts while it moves): tried again
    only for a few milliseconds, then left (False; the next counts go in half a second later), so that no reader
    ever holds the mover up."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with open(temp, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=1))
        handle.flush()
        os.fsync(handle.fileno())
    waits = WRITE_WAITS if patient else QUICK_WAITS
    for attempt in range(len(waits) + 1):
        try:
            os.replace(temp, path)
            return True
        except PermissionError:
            if attempt == len(waits):
                temp.unlink(missing_ok=True)
                if patient:
                    raise
                return False
            time.sleep(waits[attempt])
    return False


def write_lines_durably(path: Path, lines: Iterable[Dict[str, Any]]) -> None:
    """A JSON-lines file written whole and flushed to disk before it gets its name (a plan exists completely or not)."""
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for line in lines:
            handle.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def read_lines(path: Path, strict: bool = False, missing_ok: bool = True) -> List[Dict[str, Any]]:
    """A JSON-lines file's lines (a half-written last one left out). ``strict`` (the mover reading its own record): a
    file that cannot be read is an error (``MOVER_WAITS`` first), never read as empty; ``missing_ok=False``: nor a
    missing one."""
    rows: List[Dict[str, Any]] = []
    try:
        data = read_bytes_patiently(path, MOVER_WAITS) if strict else Path(path).read_bytes()
    except FileNotFoundError:
        if strict and not missing_ok:
            raise
        return rows
    except OSError:
        if strict:
            raise
        return rows
    for raw in data.splitlines():
        try:
            item = json.loads(raw)
        except ValueError:
            continue  # a half-written last line
        if isinstance(item, dict):
            rows.append(item)
    return rows


_FIELDS = {
    "i": re.compile(r'"i"\s*:\s*(\d+)'),
    "path": re.compile(r'"path"\s*:\s*"((?:[^"\\]|\\.)*)"'),
    "rel": re.compile(r'"rel"\s*:\s*"((?:[^"\\]|\\.)*)"'),
    "status": re.compile(r'"status"\s*:\s*"((?:[^"\\]|\\.)*)"'),
    "scan": re.compile(r'"scan"\s*:\s*"([0-9a-fA-F]+-[0-9a-fA-F]+)"'),
    "sha256": re.compile(r'"sha256"\s*:\s*"([0-9a-fA-F]{64})"'),
}


def plan_rows(record: Path) -> Iterable[Dict[str, Any]]:
    """The fields of each sheet the plan needs (number, path, rel, status, fingerprint, sha256), streamed from
    ``sheets.jsonl``: taken from the head of each line (they come first there), the line parsed whole only when one is
    missing. A record of 1 lakh sheets is 400 MB; this keeps one line at a time."""
    try:
        handle = Path(record).open("r", encoding="utf-8", errors="replace")
    except OSError:
        return
    with handle:
        for line in handle:
            if not line.strip():
                continue
            head = line[:4096]
            found = {key: pattern.search(head) for key, pattern in _FIELDS.items()}
            if all(found[key] for key in ("i", "path", "rel", "status")):
                row: Dict[str, Any] = {"i": int(found["i"].group(1))}
                for key in ("path", "rel", "status"):
                    row[key] = json.loads(f'"{found[key].group(1)}"')
                row["scan"] = found["scan"].group(1) if found["scan"] else ""
                row["sha256"] = found["sha256"].group(1) if found["sha256"] else ""
                yield row
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue  # a half-written last line
            if isinstance(item, dict):
                yield {key: item.get(key) for key in ("i", "path", "rel", "status", "scan", "sha256")}


def unlink_any(path: Path) -> None:
    """Remove a file, also a read-only one: its read-only attribute is cleared first, as Explorer's move does. When it
    still cannot be removed, the attribute is put back (the file stays as it was) and the error is raised."""
    try:
        os.unlink(path)
        return
    except PermissionError:
        try:
            mode = os.stat(path).st_mode
        except OSError:
            raise
        if mode & stat_module.S_IWRITE:
            raise
    os.chmod(path, mode | stat_module.S_IWRITE)
    try:
        os.unlink(path)
    except OSError:
        try:
            os.chmod(path, mode)
        except OSError:
            pass
        raise


def renamed_name(original: str, place: str) -> bool:
    """Whether a file is saved under another name than its own (``name (2)``)."""
    return os.path.basename(str(original)).casefold() != str(place).rpartition("/")[2].casefold()


def path_too_long(directory: Path, name: str) -> bool:
    """Whether Windows (without long paths) cannot make the folder or the file: a folder over 247 characters, a file
    over 259."""
    if os.name != "nt":
        return False
    return len(str(directory)) > MAX_DIR or len(str(directory / name)) > MAX_PATH


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint_of(stat: os.stat_result) -> str:
    return f"{stat.st_size:x}-{stat.st_mtime_ns:x}"


def size_of(fingerprint: Any) -> int:
    try:
        return int(str(fingerprint).split("-")[0], 16)
    except (ValueError, IndexError):
        return 0


def is_link(stat: os.stat_result) -> bool:
    attributes = getattr(stat, "st_file_attributes", 0)
    return stat_module.S_ISLNK(stat.st_mode) or bool(attributes & getattr(stat_module, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def free_name(folder: Path, name: str, taken: Set[str], look: bool = True) -> str:
    """``name``, else ``stem (2).ext``, ``stem (3).ext`` ...: the first not in ``taken`` (case-folded) nor, with
    ``look``, on disk. The name returned is added to ``taken``."""
    stem, suffix = os.path.splitext(name)
    candidate, counter = name, 2
    while candidate.casefold() in taken or (look and os.path.lexists(folder / candidate)):
        candidate = f"{stem} ({counter}){suffix}"
        counter += 1
    taken.add(candidate.casefold())
    return candidate


def rename_no_overwrite(source: Path, target: Path) -> None:
    """Rename without ever replacing a file (FileExistsError when ``target`` exists). Windows' rename never
    replaces; elsewhere a hard link (which fails on an existing name), then the old name is removed."""
    if os.name == "nt":
        os.rename(source, target)
        return
    os.link(source, target)
    os.unlink(source)


def same_drive(first: Path, second: Path) -> bool:
    """Whether two existing folders are on one volume (a rename moves between them, nothing is copied)."""
    return os.stat(first).st_dev == os.stat(second).st_dev


def free_space(folder: Path) -> int:
    return shutil.disk_usage(folder).free


def cross_device(error: OSError) -> bool:
    return getattr(error, "winerror", None) == 17 or error.errno == errno.EXDEV


def in_use(error: OSError) -> bool:
    return getattr(error, "winerror", None) in (32, 33)


def no_space(error: OSError) -> bool:
    return getattr(error, "winerror", None) in (39, 112) or error.errno == errno.ENOSPC


def no_permission(error: OSError) -> bool:
    return isinstance(error, PermissionError) or getattr(error, "winerror", None) in (5, 19)


def target_place(rel: str, prefix: Optional[str]) -> str:
    """The place below Processed_files / Error_files: the place below the scans folder, under the bundle's own name
    when the scans folder is a bundle itself (like Compressed Files, ``bundles.copies_layout``)."""
    parts = [part for part in str(rel).replace("\\", "/").split("/") if part not in ("", ".")]
    if prefix:
        parts.insert(0, prefix)
    return "/".join(parts)


def set_hidden(path: Path) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2)  # FILE_ATTRIBUTE_HIDDEN
    except Exception:
        pass


def mark_folder(root: Path, kind: str) -> None:
    """Make the folder and its marker (which keeps it out of every scans listing, also under a name of the user's
    choice), the marker before anything is moved into it."""
    root.mkdir(parents=True, exist_ok=True)
    marker = root / MARKER
    if marker.exists():
        return
    try:
        marker.write_text(json.dumps({"crator": "processed" if kind == PROCESSED else "errors"}), encoding="utf-8")
        set_hidden(marker)
    except OSError:
        pass


def epoch_of(text: Any) -> Optional[float]:
    try:
        return datetime.fromisoformat(str(text)).timestamp()
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------------- choices


def default_roots(scans: Path) -> Dict[str, Path]:
    return {PROCESSED: Path(scans) / PROCESSED_NAME, ERRORS: Path(scans) / ERROR_NAME}


def chosen_roots(scans: Path, processed: Optional[str], errors: Optional[str]) -> Dict[str, Path]:
    roots = default_roots(scans)
    if processed:
        roots[PROCESSED] = Path(processed)
    if errors:
        roots[ERRORS] = Path(errors)
    return roots


def inside(path: Path, parent: Path) -> bool:
    child, base = path_text_key(os.path.abspath(path)), path_text_key(os.path.abspath(parent))
    return child == base or child.startswith(base.rstrip("\\/") + os.sep)


def _real(path: Any) -> Path:
    """The folder as it resolves (a junction, a subst drive, another case), without needing it to exist."""
    try:
        return Path(os.path.realpath(os.path.abspath(path)))
    except (OSError, ValueError):
        return Path(os.path.abspath(path))


def location_problem(scans: Path, processed: Optional[str], errors: Optional[str], output_root: Optional[Path] = None) -> Optional[str]:
    """Why the scans cannot be moved to these folders (None when they can). Checked before a run starts."""
    from src.generic.result_files import output_folder_problem

    # Resolved, so the check before the run (the scans folder as the screen gave it) and the move (as the run
    # resolved it, run.json inputDir) answer the same for a junction, a subst drive or another case.
    scans = _real(scans)
    roots = chosen_roots(scans, processed, errors)
    names = {PROCESSED: "Processed_files folder", ERRORS: "Error_files folder"}
    resolved: Dict[str, Path] = {}
    for kind, root in roots.items():
        chosen = (processed if kind == PROCESSED else errors) or ""
        if chosen and not Path(chosen).is_absolute():
            return f"Choose the {names[kind]} again: a full path is needed."
        root = resolved[kind] = _real(root)
        if path_text_key(root) == path_text_key(scans):
            return f"The {names[kind]} cannot be the scanned sheets folder itself."
        if inside(scans, root):
            return f"The {names[kind]} cannot hold the scanned sheets folder."
        if inside(root, scans) and path_text_key(root.parent) != path_text_key(scans):
            return f"The {names[kind]} must be directly in the scanned sheets folder, or outside it."
        if any(part.lower().startswith(".crator") for part in root.parts):
            return f"The {names[kind]} cannot be inside a batch's record (.crator)."
        problem = output_folder_problem(root)
        if problem:
            return f"The {names[kind]}: {problem}"
        if output_root is not None and inside(_real(output_root), root):
            return f"The {names[kind]} cannot be the output folder or hold it."
        if chosen and inside(root, scans) and root.is_dir() and not (root / MARKER).exists() and root.name.casefold() not in SKIPPED_NAMES:
            try:
                holds = any(True for _ in os.scandir(root))
            except OSError:
                holds = True
            if holds:
                return f"“{root.name}” in the scanned sheets folder already holds files: choose an empty folder or a new one."
        anchor = root
        while not anchor.exists() and anchor.parent != anchor:
            anchor = anchor.parent
        if not anchor.exists():
            return f"The {names[kind]} is on a drive that is not available ({root.anchor or root})."
    if path_text_key(resolved[PROCESSED]) == path_text_key(resolved[ERRORS]):
        return "The Processed_files and Error_files folders must be two different folders."
    if inside(resolved[PROCESSED], resolved[ERRORS]) or inside(resolved[ERRORS], resolved[PROCESSED]):
        return "The Processed_files and Error_files folders cannot be one inside the other."
    return None


# ---------------------------------------------------------------------------------------------------- the lock


class MoveLock:
    """One process at a time moves a batch's scans: an operating-system lock on a byte of ``moves/lock``, released
    by the system when its holder ends (also a process killed while it dies)."""

    def __init__(self, folder: Path) -> None:
        self.path = Path(folder) / "lock"
        self.fd: Optional[int] = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT)
        try:
            if os.name == "nt":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            return False
        self.fd = fd
        return True

    def release(self) -> None:
        if self.fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt

                os.lseek(self.fd, 0, os.SEEK_SET)
                msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        os.close(self.fd)
        self.fd = None


def lock_state(output_dir: Path) -> Optional[bool]:
    """Whether some process is moving this batch's scans right now (it holds the move's lock); None when that cannot
    be told (the lock cannot be opened). A look takes the lock for an instant when nobody holds it (a mover starting
    then tries again: ``Mover.run``)."""
    lock = MoveLock(moves_folder(output_dir))
    if not lock.path.exists():
        return False
    try:
        if lock.acquire():
            lock.release()
            return False
    except OSError:
        return None
    return True


def locked(output_dir: Path) -> bool:
    """Whether some process is moving this batch's scans right now (False when that cannot be told)."""
    return lock_state(output_dir) is True


# ---------------------------------------------------------------------------------------------------- the journal


class Journal:
    """``progress.jsonl``: lines kept in memory and written in groups (every FLUSH_EVERY lines or FLUSH_SECONDS),
    flushed to disk; a line another step depends on is written at once (``now``)."""

    def __init__(self, path: Path, clock: Callable[[], float] = time.monotonic) -> None:
        self.path = Path(path)
        self.clock = clock
        self.buffer: List[str] = []
        self.handle = None
        self.last = clock()

    def _open(self) -> None:
        if self.handle is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.handle = open(self.path, "ab")
            if self.handle.tell() > 0:  # a crash may have left half a line: start on a line of its own
                with open(self.path, "rb") as reader:
                    reader.seek(-1, os.SEEK_END)
                    if reader.read(1) != b"\n":
                        self.handle.write(b"\n")

    def add(self, line: Dict[str, Any], now: bool = False) -> None:
        self.buffer.append(json.dumps(line, ensure_ascii=False, separators=(",", ":")))
        if now or len(self.buffer) >= FLUSH_EVERY or self.clock() - self.last >= FLUSH_SECONDS:
            self.flush()

    def flush(self) -> None:
        if not self.buffer:
            return
        self._open()
        self.handle.write(("\n".join(self.buffer) + "\n").encode("utf-8"))
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.buffer.clear()
        self.last = self.clock()

    def close(self) -> None:
        """Close WITHOUT writing what is still in memory (a crash loses it too; recovery does not need it)."""
        self.buffer.clear()
        if self.handle is not None:
            try:
                self.handle.close()
            except OSError:
                pass
            self.handle = None


# ---------------------------------------------------------------------------------------------------- requests


def request_move(output_dir: Path, scans: Path, processed: Optional[str], errors: Optional[str], run_created: str,
                 run_started: Optional[float] = None) -> Dict[str, Any]:
    """Ask for the move of a finished batch (written before the job starts; a crash before it means nothing moves).
    ``run_started``: when the run began (epoch seconds): files new since then are never taken for done work."""
    folder = moves_folder(output_dir)
    state = read_state(output_dir) or {}
    if state.get("unread") or (unfinished(state) and (folder / PLAN_FILE).exists()):
        # An earlier request of this batch is still going: it is finished first, as planned. A state that could not
        # be read now is never written over (the mover reads it when it can).
        return state
    roots = chosen_roots(Path(scans), processed, errors)
    state = {
        "format": FORMAT, "state": "waiting", "message": "", "scans": str(scans),
        "roots": {"processed": str(roots[PROCESSED]), "errors": str(roots[ERRORS])},
        "chosen": {"processed": processed or None, "errors": errors or None},
        "runCreated": run_created, "runStarted": run_started, "requested": now_text(),
    }
    write_json(folder / STATE_FILE, state)
    return state


def unprovable(output_dir: Path) -> bool:
    """Whether the batch's record holds no proof of any sheet's scan (no "scan", no "sha256" in any line: a record
    older than 2.2.0, or every file unreadable when it was read): Move now is then not offered and is refused
    (``OLD_RECORD``). Streamed, and ends at the first line with proof (at once for any record since 2.2.0). A record
    that cannot be read now raises OSError (never "it has proof")."""
    from src.generic.runstore import run_dir

    try:
        handle = open_patiently(run_dir(Path(output_dir)) / "sheets.jsonl", "r", encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return False
    seen = False
    with handle:
        for line in handle:
            if not line.strip():
                continue
            seen = True
            head = line[:4096]
            if _FIELDS["scan"].search(head) or _FIELDS["sha256"].search(head):
                return False
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and (row.get("scan") or row.get("sha256")):
                return False
    return seen


LOST_STATE = ("The record of this move was cut short (the computer stopped while the scans were moved). What moved "
              "stays moved; Try again goes on.")
UNREAD_STATE = ("The record of this move cannot be read just now (another program has it open); it is read again in a "
                "moment.")


def read_state_file(folder: Path, waits: Iterable[float] = READ_WAITS) -> Tuple[Optional[Dict[str, Any]], str]:
    """A move's ``state.json`` and how the read went: "read"; "missing"; "damaged" (a file that is not a state: what a
    power cut can leave on a drive that does not keep the order of writes); "unread" (it could not be opened now, the
    ``waits`` over). A state missing beside a plan, or damaged, is looked at again (``LOOK_AGAIN``) before it is
    believed; one missing with no plan (no move asked for: the usual answer) at once."""
    folder = Path(folder)
    how = "missing"
    for look in (*LOOK_AGAIN, None):
        try:
            data = read_bytes_patiently(folder / STATE_FILE, waits)
        except FileNotFoundError:
            how = "missing"
            if not (folder / PLAN_FILE).exists():
                return None, how
        except OSError:
            return None, "unread"
        else:
            try:
                value = json.loads(data.decode("utf-8"))
            except ValueError:
                value = None
            if isinstance(value, dict) and value.get("state"):
                return value, "read"
            how = "damaged"
        if look is not None:
            time.sleep(look)
    return None, how


def read_plan_header(folder: Path, waits: Iterable[float] = READ_WAITS) -> Tuple[Optional[Dict[str, Any]], str]:
    """The first line of a move's plan and how the read went ("read", "missing", "damaged", "unread")."""
    path = Path(folder) / PLAN_FILE
    waits = tuple(waits)
    for attempt in range(len(waits) + 1):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                line = handle.readline()
            break
        except FileNotFoundError:
            return None, "missing"
        except PermissionError:
            if attempt == len(waits):
                return None, "unread"
            time.sleep(waits[attempt])
        except OSError:
            return None, "unread"
    try:
        header = json.loads(line or "null")
    except ValueError:
        return None, "damaged"
    return (header, "read") if isinstance(header, dict) else (None, "damaged")


def _from_plan(header: Optional[Dict[str, Any]], **fields: Any) -> Dict[str, Any]:
    header = header or {}
    roots = header.get("roots") or {}
    return {"format": FORMAT, "scans": header.get("scans"),
            "roots": {"processed": roots.get(PROCESSED), "errors": roots.get(ERRORS)},
            "runCreated": header.get("runCreated"), **fields}


def lost_state(header: Dict[str, Any]) -> Dict[str, Any]:
    """A move whose plan is there and whose state was lost for good (a power cut): stopped part way, Try again."""
    return _from_plan(header, state="stopped", message=LOST_STATE, recovered=True)


def read_state(output_dir: Path) -> Optional[Dict[str, Any]]:
    """The move's state, for those who look at it (the screens, the checks before a run, CRATOR starting).

    What cannot be lost decides: a plan (written whole and flushed before anything moved) whose state is missing or
    damaged on disk (a power cut), looked at again, while no process is at the move (its lock is free), is a move cut
    short: "stopped" (``recovered``). A state that could not be read at this instant (on Windows a file being
    replaced, or held unshared by another program, cannot be opened) is never taken for that, nor is a lost one while
    a process is at the move: the answer is then "moving" when a process holds the move's lock, else "unread"
    (neither over nor going on). Both carry ``unread``: nothing is decided on them and nobody writes over them."""
    folder = moves_folder(output_dir)
    state, how = read_state_file(folder)
    if state is not None:
        return state
    header, plan = read_plan_header(folder)
    if how != "unread" and plan in ("missing", "damaged"):
        return None  # nothing planned: nothing moved (a request lost before its plan, as before)
    alive = lock_state(output_dir)
    if how == "unread" or plan != "read" or alive is not False:
        if alive:
            return _from_plan(header, state="moving", message="", unread=True)
        return _from_plan(header, state="unread", message=UNREAD_STATE, unread=True)
    return lost_state(header)


def end_cut_short(output_dir: Path, error: BaseException) -> Optional[Dict[str, Any]]:
    """A move job that ended by an error outside the mover's own handling: its state made final and truthful (stopped,
    or failed when nothing was planned), with the reason and Try again. None when even that cannot be written: the
    state then still says waiting/moving, which blocks nothing without a job or a lock at it (``FileMoves``)."""
    state = read_state(output_dir)
    if not state or state.get("unread") or not unfinished(state) or state.get("state") == "stopped":
        return state
    folder = moves_folder(output_dir)
    planned = (folder / PLAN_FILE).exists()
    words = describe_error(error)
    state = dict(state, state="stopped" if planned else "failed", finished=now_text(),
                 message=(f"The move stopped: {words}. What moved stays moved; Try again goes on." if planned
                          else f"The move could not be planned: {words}. Nothing was moved; Try again plans it again."))
    state.pop("recovered", None)
    try:
        write_json(folder / STATE_FILE, state)
    except Exception:
        return None
    return state

def plan_header(folder: Path) -> Optional[Dict[str, Any]]:
    """The first line of a move's plan (None without a plan, or when it cannot be read)."""
    return read_plan_header(folder)[0]


def describe_error(error: BaseException) -> str:
    """An unexpected error in plain words."""
    if isinstance(error, MemoryError):
        return "this computer ran out of memory"
    if isinstance(error, OSError):
        if no_space(error):
            return "a drive is full (the batch's record, Processed_files or Error_files)"
        text = error.strerror or str(error)
        return f"{text} ({error.filename})" if getattr(error, "filename", None) else text
    return str(error) or type(error).__name__


def unfinished(state: Optional[Dict[str, Any]]) -> bool:
    """A move asked for and not over: waiting, moving, or stopped part way (it resumes or is tried again)."""
    return bool(state) and state.get("state") in ("waiting", "moving", "stopped")


def retry(output_dir: Path) -> Optional[Dict[str, Any]]:
    """Another pass of a batch's move (Try again): every scan not moved yet is tried again."""
    folder = moves_folder(output_dir)
    state = read_state(output_dir)
    if not state:
        return None
    if state.get("state") == "off" or state.get("unread"):
        return state  # a state not read is never written over: the mover reads it when it can
    state.pop("recovered", None)
    state["state"] = "waiting"
    state["message"] = ""
    write_json(folder / STATE_FILE, state)
    return state


# ---------------------------------------------------------------------------------------------------- the mover


class Mover:
    """Plans (once) and carries out the move of one batch's scans; run it again to resume or to try again.

    ``stop``: set to stop between two files. ``rename``: the move of a scan to its new place (tests make it fail as
    another drive does). ``fault``: tests make a step fail or the process "die" there (``fault(point, path)``; points:
    plan, rename, copy, copy_renamed, copied, unlink, extra_plan, rmdir).
    """

    def __init__(self, output_dir: Path, *, stop: Optional[threading.Event] = None,
                 on_state: Optional[Callable[[Dict[str, Any]], None]] = None,
                 sleep: Optional[Callable[[float], bool]] = None, retry_waits: Iterable[float] = RETRY_WAITS,
                 rename: Callable[[Path, Path], None] = rename_no_overwrite,
                 fault: Callable[[str, Any], None] = lambda point, path: None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.output_dir = Path(output_dir)
        self.folder = moves_folder(output_dir)
        self.stop = stop or threading.Event()
        self.on_state = on_state
        self.sleep = sleep or (lambda seconds: self.stop.wait(seconds))
        self.retry_waits = tuple(retry_waits)
        self.rename = rename
        self.fault = fault
        self.clock = clock
        self.journal = Journal(self.folder / PROGRESS_FILE, clock)
        self.state: Dict[str, Any] = {}
        self._state_at = -1e9
        self.header: Dict[str, Any] = {}
        self.entries: List[Dict[str, Any]] = []
        self.roots: Dict[str, Path] = {}
        self.marked: Set[str] = set()
        self.made: Set[str] = set()  # destination folders made in this pass
        self.outcome: Dict[Any, str] = {}  # key -> moved | kept
        self.places: Dict[Any, str] = {}  # key -> place after a rename
        self.copied: Dict[Any, str] = {}  # key -> fingerprint of its copy
        self.temps: Dict[Any, str] = {}  # key -> path of a temporary copy this move made (the last one)
        self.temps_made: Set[str] = set()  # every temporary copy this move made, by its written-down path
        self.why: Dict[Any, str] = {}
        self.extra_places: Dict[Any, Tuple[str, str]] = {}  # other files planned: key -> (old place, new place)
        self.device_errors = 0
        self.attempts = 0
        self.successes = 0
        self.permission_failures = 0

    # ---------------------------------------------------------------- state

    def _save_state(self, force: bool = False) -> None:
        now = self.clock()
        if not force and now - self._state_at < STATE_SECONDS:
            return
        self._state_at = now
        self.state["updated"] = now_text()
        # The counts while moving never wait for a reader of the state (they go in with the next ones, half a second
        # later); a state the move depends on (moving, its end) waits for the reader to let go, and is written.
        write_json(self.folder / STATE_FILE, self.state, patient=force)
        if self.on_state is not None:
            try:
                self.on_state(dict(self.state))
            except Exception:
                pass

    def _finish(self, state: str, message: str = "") -> Dict[str, Any]:
        self.journal.flush()
        self._write_moved_list()
        self.state["state"] = state
        self.state["message"] = message
        self.state["finished"] = now_text()
        self._save_state(force=True)
        return dict(self.state)

    def _write_moved_list(self) -> None:
        """Every other file that went with its folder, and every scan saved under another name, listed in
        ``moves/moved-files.txt`` (the screens count them and open the list; owner's ruling: listed, not only counted)."""
        lines: List[str] = []
        for key, (original, place) in sorted(self.extra_places.items(), key=lambda item: item[0][1:]):
            if self.outcome.get(key) == "moved":
                new_place = self._target(self.roots.get(PROCESSED, Path(".")), self.places.get(key) or place)
                lines.append(f"{original}\t->\t{new_place}")
        renamed = [entry for entry in self._sheet_entries() if self.outcome.get(entry["i"]) == "moved"
                   and renamed_name(entry["p"], self._place(entry["i"], entry))]
        if not lines and not renamed:
            return
        text = []
        if lines:
            text += ["Other files moved with their folders (old place -> new place):", *lines, ""]
        if renamed:
            text.append("Scans saved under another name (the name was taken there):")
            text += [f"{entry['p']}\t->\t{self._target(self.roots.get(entry['k'], Path('.')), self._place(entry['i'], entry))}" for entry in renamed]
        try:
            # Whole or not at all (a temporary file, then a replace): one opening the list meanwhile reads the last one.
            temp = self.folder / f"{MOVED_LIST}.{os.getpid()}.tmp"
            temp.write_text("\n".join(text) + "\n", encoding="utf-8-sig")
            for attempt in range(len(WRITE_WAITS) + 1):
                try:
                    os.replace(temp, self.folder / MOVED_LIST)
                    break
                except PermissionError:
                    if attempt == len(WRITE_WAITS):
                        temp.unlink(missing_ok=True)
                        raise
                    time.sleep(WRITE_WAITS[attempt])
            self.state["listFile"] = str(self.folder / MOVED_LIST)
        except OSError:
            pass

    # ---------------------------------------------------------------- entry point

    def run(self) -> Dict[str, Any]:
        lock = MoveLock(self.folder)
        # A reader's look at the lock (``lock_state``) holds it for an instant: taken again after a few milliseconds
        # before another process is taken to be at the move.
        for wait in (*LOCK_WAITS, None):
            if lock.acquire():
                break
            if wait is None:
                return {"state": "busy", "message": "Another CRATOR is moving these scans."}
            time.sleep(wait)
        try:
            return self._run()
        finally:
            self.journal.close()
            lock.release()

    def _run(self) -> Dict[str, Any]:
        # Under the move's lock: nobody else is at it, so a state lost for good is a move cut short. One not read even
        # after a few seconds (another program holds it) decides nothing and is not written over: the move goes on
        # when it can be read (Try again, or the next start).
        state, how = read_state_file(self.folder, MOVER_WAITS)
        if state is None:
            header, plan = read_plan_header(self.folder, MOVER_WAITS)
            if how == "unread" or plan == "unread":
                return {"state": "unread", "message": UNREAD_STATE, "unread": True}
            if header is None:
                return {"state": "none"}
            state = lost_state(header)
        self.state = dict(state)
        if not unfinished(state):
            return dict(state)
        try:
            return self._carry_out()
        except Exception as error:
            # Whatever happened (a full or vanished drive for the record, no memory, state.json held by another
            # program): the move ends with a final state that says why and what to do; what moved stays moved.
            self.journal.close()
            planned = (self.folder / PLAN_FILE).exists()
            words = describe_error(error)
            try:
                self._clean_temps()
            except Exception:
                pass
            if planned:
                return self._finish("stopped", f"The move stopped: {words}. What moved stays moved; Try again goes on.")
            return self._finish("failed", f"The move could not be planned: {words}. Nothing was moved; Try again plans it again.")

    def _carry_out(self) -> Dict[str, Any]:
        state = self.state
        scans = Path(str(state.get("scans") or ""))
        within = crator_folder_of(scans) if str(scans) else None
        if within is not None:
            return self._finish("off", f"The scanned sheets folder is inside “{within.name}”, so its scans stay where they are.")
        if not (self.folder / PLAN_FILE).exists():
            problem = self._make_plan(scans)
            if problem:
                return self._finish("failed", problem)
        self._load()
        self.state["state"] = "moving"
        self.state.setdefault("started", now_text())
        self.state["message"] = ""
        self._save_state(force=True)
        try:
            if not scans.is_dir():
                raise MoveStopped(f"The scanned sheets folder is not available: {scans}")
            self._register(scans)
            self._check_space(self._sheet_entries())
            self._move_sheets()
            if not self.stop.is_set():
                self._move_folders(scans)
        except MoveStopped as stopped:
            self._clean_temps()
            self._count()
            return self._finish("stopped", str(stopped))
        self._clean_temps()
        self._count()
        if self.stop.is_set():
            return self._finish("stopped", "Stopped before every scan was moved; the rest are still in the scanned sheets folder.")
        return self._finish("done")

    def _register(self, scans: Path) -> None:
        """Before the first file moves: this move (its scans folder, batch and folders) on this computer's list of moves
        (``sheet_files.registry_lines``), so a batch that read the same scans finds them afterwards. Written durably; a
        list that cannot be written does not stop the move."""
        line = {"key": scans_key(scans), "scans": str(scans), "batch": str(self.output_dir),
                "processed": str(self.roots.get(PROCESSED) or ""), "errors": str(self.roots.get(ERRORS) or ""),
                "prefix": self.header.get("prefix")}
        try:
            for known in registry_lines(scans):
                if all(str(known.get(key) or "") == str(line[key] or "") for key in ("batch", "processed", "errors")):
                    return
            path = registry_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "ab") as handle:
                handle.write((json.dumps(dict(line, at=now_text()), ensure_ascii=False) + "\n").encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        except OSError:
            pass
    # ---------------------------------------------------------------- the plan

    def _make_plan(self, scans: Path) -> Optional[str]:
        """Every sheet's new place, decided once and written whole before anything moves. The record is streamed, only
        the fields the plan needs taken from each line (a record of 1 lakh sheets is 400 MB: never held in memory)."""
        from src.generic.runstore import read_summary, run_dir

        try:
            summary = read_summary(self.output_dir)
        except Exception:
            return "This batch's record could not be read, so nothing was moved."
        if self.state.get("runCreated") and str(summary.get("created") or "") != str(self.state.get("runCreated")):
            return "This batch was processed again since, so nothing was moved."
        record = run_dir(self.output_dir) / "sheets.jsonl"
        prefix, total = self._prefix(scans, record)
        if not total:
            return "This batch's record lists no sheets, so nothing was moved."
        given = self.state.get("roots") or {}
        roots = {PROCESSED: Path(str(given.get("processed"))), ERRORS: Path(str(given.get("errors")))}
        self.fault("plan", scans)
        header = {
            "format": FORMAT, "scans": str(scans), "roots": {kind: str(root) for kind, root in roots.items()},
            "prefix": prefix, "runCreated": summary.get("created"), "created": now_text(),
        }
        self.folder.mkdir(parents=True, exist_ok=True)
        write_lines_durably(self.folder / PLAN_FILE, itertools.chain([header], self._plan_lines(scans, record, roots, prefix)))
        return None

    def _plan_lines(self, scans: Path, record: Path, roots: Dict[str, Path], prefix: Optional[str]) -> Iterable[Dict[str, Any]]:
        taken: Dict[Tuple[str, str], Set[str]] = {}
        scans_key = path_text_key(scans).rstrip("\\/") + os.sep
        # A sheet reached through a link (a junction to another folder) is not moved: it is not in this folder.
        real_scans = path_text_key(os.path.realpath(scans)).rstrip("\\/") + os.sep
        real_folders: Dict[str, bool] = {}
        for number, row in enumerate(plan_rows(record)):
            original = str(row.get("path") or "")
            line: Dict[str, Any] = {"i": int(row.get("i", number)), "p": original}
            rel = str(row.get("rel") or "")
            parent = os.path.dirname(original)
            if parent not in real_folders:
                real = path_text_key(os.path.realpath(parent)).rstrip("\\/") + os.sep
                real_folders[parent] = real.startswith(real_scans)
            if (not original or not path_text_key(original).startswith(scans_key) or not real_folders[parent] or not rel
                    or ".." in rel.replace("\\", "/").split("/")):
                line["keep"] = OUTSIDE
                yield line
                continue
            if not row.get("scan") and not row.get("sha256"):
                line["keep"] = NO_PROOF  # nothing to recognise its scan by: never moved on its name
                yield line
                continue
            kind = ERRORS if row.get("status") == "error" else PROCESSED
            place = target_place(rel, prefix)
            folder, _, name = place.rpartition("/")
            directory = roots[kind] / Path(*folder.split("/")) if folder else roots[kind]
            if path_too_long(directory, name):
                line["keep"] = TOO_LONG
                yield line
                continue
            names = taken.get((kind, folder))
            if names is None:
                names = taken[(kind, folder)] = set()
                try:
                    names.update(entry.name.casefold() for entry in os.scandir(directory))
                except OSError:
                    pass
            name = free_name(directory, name, names, look=False)
            if path_too_long(directory, name):
                line["keep"] = TOO_LONG
                yield line
                continue
            line.update(k=kind, r=f"{folder}/{name}" if folder else name, s=str(row.get("scan") or ""), h=str(row.get("sha256") or ""))
            yield line

    @staticmethod
    def _prefix(scans: Path, record: Path) -> Tuple[Optional[str], int]:
        """The bundle's name when the scans folder is a bundle itself (its sheets then keep it below the folders), and
        the number of sheets: ``bundles.plan_batch``'s decision, from the record's paths streamed."""
        folders: Dict[str, int] = {}
        loose = total = 0
        base = os.path.join(str(scans), "")
        for row in plan_rows(record):
            text = str(row.get("path") or "")
            total += 1
            if not text.startswith(base):
                continue
            parts = text[len(base):].split(os.sep, 1)
            if len(parts) > 1:
                folders[parts[0]] = folders.get(parts[0], 0) + 1
            else:
                loose += 1
        if not total:
            return None, 0
        try:
            from src.generic.bundles import _plan

            plan = _plan(scans, folders, loose, sum(folders.values()) + loose)
        except Exception:
            return None, total
        if plan.bundles and plan.bundles[0][0] == "" and scans.name:
            return scans.name, total
        return None, total
    def _load(self) -> None:
        # A plan or progress that cannot be read (held by another program) stops the move with the reason, never
        # reads as empty (an empty plan would end the move "done" with nothing moved).
        lines = read_lines(self.folder / PLAN_FILE, strict=True, missing_ok=False)
        self.header = lines[0] if lines else {}
        self.roots = {kind: Path(path) for kind, path in (self.header.get("roots") or {}).items()}
        self.entries = [line for line in lines[1:] if "i" in line]
        for item in read_lines(self.folder / PROGRESS_FILE, strict=True):
            key = ("x", item.get("x"), item.get("n")) if "n" in item else item.get("i")
            if key is None:
                continue
            status = item.get("s")
            if status == "renamed":
                self.places[key] = str(item.get("r"))
            elif status == "copied":
                self.copied[key] = str(item.get("f") or "")
            elif status == "temp":
                self.temps[key] = str(item.get("t") or "")
                self.temps_made.add(self.temps[key])
            elif status in ("moved", "kept"):
                self.outcome[key] = status
                if status == "kept":
                    self.why[key] = str(item.get("w") or "")
                else:
                    self.why.pop(key, None)

    def _sheet_entries(self) -> List[Dict[str, Any]]:
        return [entry for entry in self.entries if "r" in entry]

    def _place(self, key: Any, entry: Dict[str, Any]) -> str:
        return self.places.get(key) or str(entry["r"])

    @staticmethod
    def _target(root: Path, place: str) -> Path:
        return root / Path(*place.split("/"))

    # ---------------------------------------------------------------- before moving

    def _root_ready(self, kind: str) -> Path:
        root = self.roots[kind]
        if kind not in self.marked:
            try:
                mark_folder(root, kind)
            except OSError as error:
                raise MoveStopped(f"The folder {root} could not be made: {error.strerror or error}")
            self.marked.add(kind)
        return root

    def _check_space(self, entries: List[Dict[str, Any]]) -> None:
        """Before the first copy to another drive: room for every file still to go there (else nothing more moves)."""
        scans = Path(str(self.header.get("scans") or self.state.get("scans")))
        for kind, root in self.roots.items():
            anchor = root
            while not anchor.exists() and anchor.parent != anchor:
                anchor = anchor.parent
            try:
                if same_drive(scans, anchor):
                    continue
                free = free_space(anchor)
            except OSError:
                continue
            need = sum(size_of(entry.get("s")) for entry in entries
                       if entry.get("k") == kind and self.outcome.get(entry["i"]) != "moved" and os.path.lexists(entry["p"]))
            if need and need + SPACE_MARGIN > free:
                raise MoveStopped(
                    f"Not enough space on {anchor.anchor or anchor}: the scans need {need / 1e9:.1f} GB and "
                    f"{free / 1e9:.1f} GB is free. Nothing more was moved.")

    # ---------------------------------------------------------------- moving one file

    def _record(self, key: Any, status: str, now: bool = False, **fields: Any) -> None:
        line: Dict[str, Any] = {"x": key[1], "n": key[2]} if isinstance(key, tuple) else {"i": key}
        line["s"] = status
        line.update(fields)
        self.journal.add(line, now=now)
        if status in ("moved", "kept"):
            self.outcome[key] = status
            if status == "kept":
                self.why[key] = str(fields.get("w") or "")
            else:
                self.why.pop(key, None)

    def _rename_place(self, key: Any, root: Path, place: str) -> Tuple[str, Path]:
        folder, _, name = place.rpartition("/")
        directory = self._target(root, folder) if folder else root
        new = free_name(directory, name, set())
        new_place = f"{folder}/{new}" if folder else new
        # On disk BEFORE the rename that uses it: a reader must never take another file for this scan.
        self._record(key, "renamed", now=True, r=new_place)
        self.places[key] = new_place
        return new_place, directory / new

    def _scans_gone(self) -> bool:
        """Whether the scanned sheets folder itself is gone (its drive went away): a missing scan then says nothing."""
        scans = str(self.header.get("scans") or self.state.get("scans") or "")
        return bool(scans) and not os.path.isdir(scans)

    def _arrived(self, key: Any, target: Path, fingerprint: str, sha: Optional[str]) -> bool:
        """The file is gone from its old place and something is at its new one: is that it (a crash can lose the
        progress line)? Only for counting and finding: nothing is removed on this answer, so the progress line or
        the size and time may answer; else its bytes."""
        if key in self.copied:
            return True
        if fingerprint and scan_fingerprint(target) == fingerprint:
            return True
        try:
            return bool(sha) and sha256_file(target) == sha
        except OSError:
            return False

    def _move_one(self, key: Any, kind: str, source: Path, place: str, fingerprint: str, sha: Optional[str]) -> None:
        """Move one file, or leave it with its reason. Raises ``_Deferred`` (open, no permission: tried again later)
        or ``MoveStopped``."""
        if not fingerprint and not sha:
            # Nothing to recognise it by (a plan made before such lines were kept from the start): never on its name.
            self._record(key, "kept", w=NO_PROOF)
            return
        root = self._root_ready(kind)
        target = self._target(root, place)
        source_there = os.path.lexists(source)
        if os.path.lexists(target):
            if not source_there:
                if self._arrived(key, target, fingerprint, sha):
                    self._record(key, "moved")
                    self.successes += 1
                elif self._scans_gone():
                    raise MoveStopped(SCANS_GONE)
                else:
                    self._record(key, "kept", w=NOT_FOUND)
                return
            # Both are there: a copy made before its file was removed (a crash), a true duplicate, or another file that
            # took the name since the plan. Size, time and the progress file are not proof: the bytes of both are
            # compared now. The file leaves its old place only when it still holds the bytes that were read (the run's
            # sha256) and the new place holds them too (``_remove_source``). A file whose bytes are not those that were
            # read (rescanned or edited since, even with the same size and time) stays, as the path below leaves a
            # changed scan, and the file at the new place is left as it is. Other bytes at the new place are somebody
            # else's file, left alone, and this file gets a free name like any taken one.
            try:
                seen = scan_fingerprint(source)
                found = sha256_file(target)
                current = sha256_file(source)
            except OSError as error:
                self._os_error(key, error)
                return
            if (current != sha) if sha else bool(fingerprint) and seen != fingerprint:
                self._record(key, "kept", w=CHANGED)
                return
            if found == current:
                if key not in self.copied:
                    stamp = scan_fingerprint(target)
                    self._record(key, "copied", now=True, f=stamp)
                    self.copied[key] = stamp
                # Removed only while it is still the file hashed just now (its size and time then, checked again).
                self._remove_source(key, source, target, seen, None, made_here=False)
                return
            place, target = self._rename_place(key, root, place)
        if not source_there:
            if self._scans_gone():
                raise MoveStopped(SCANS_GONE)
            self._record(key, "kept", w=NOT_FOUND)
            return
        try:
            stat = os.lstat(source)
        except OSError as error:
            self._os_error(key, error)
            return
        if is_link(stat):
            self._record(key, "kept", w=OUTSIDE)
            return
        if fingerprint and fingerprint_of(stat) != fingerprint:
            self._record(key, "kept", w=CHANGED)
            return
        if not fingerprint and sha:
            try:
                if sha256_file(source) != sha:
                    self._record(key, "kept", w=CHANGED)
                    return
            except OSError as error:
                self._os_error(key, error)
                return
        self.attempts += 1
        for _attempt in range(100):
            try:
                folder_key = str(target.parent)
                if folder_key not in self.made:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    self.made.add(folder_key)
                self.fault("rename", source)
                self.rename(source, target)
            except FileExistsError:
                place, target = self._rename_place(key, root, place)
                continue
            except OSError as error:
                if cross_device(error):
                    self._copy(key, source, root, place, fingerprint, sha)
                    return
                if isinstance(error, FileNotFoundError) and str(target.parent) in self.made and not target.parent.exists():
                    self.made.discard(str(target.parent))  # the folder was removed meanwhile: made again
                    continue
                self._os_error(key, error)
                return
            self._record(key, "moved")
            self.successes += 1
            self.device_errors = 0
            return
        self._record(key, "kept", w=NOT_REMOVED)  # no free name could be had (only a race could do that)

    def _copy(self, key: Any, source: Path, root: Path, place: str, fingerprint: str, sha: Optional[str]) -> None:
        """Another drive: copy beside the target under a temporary name, check it, give it its name, then remove the
        file. Checked against the run's sha256 (a sheet) or the file's own, taken before the copy (another file);
        the finished copy is read and hashed again."""
        target = self._target(root, place)
        temp = target.with_name(target.name + TEMP_SUFFIX)
        created = False
        try:
            if os.path.lexists(temp):
                if self.temps.get(key) == str(temp):
                    os.unlink(temp)  # a partial copy this move made (its line says so) before it was cut short
                else:
                    temp = self._free_temp(target)  # not this move's: left alone
            expected = sha or sha256_file(source)
            digest = hashlib.sha256()
            with open(source, "rb") as reader, open(temp, "xb") as writer:
                created = True
                # Made by this move (exclusively, so nothing was there): said at once, so that a later pass removes
                # only a leftover it can prove is its own (``_clean_temps``).
                self._record(key, "temp", now=True, t=str(temp))
                self.temps[key] = str(temp)
                self.temps_made.add(str(temp))
                while True:
                    chunk = reader.read(CHUNK)
                    if not chunk:
                        break
                    self.fault("copy", source)
                    digest.update(chunk)
                    writer.write(chunk)
                writer.flush()
                os.fsync(writer.fileno())
            if digest.hexdigest() != expected:
                os.unlink(temp)
                self._record(key, "kept", w=CHANGED)
                return
            if sha256_file(temp) != expected:
                os.unlink(temp)
                self._record(key, "kept", w=COPY_DIFFERS)
                return
            shutil.copystat(source, temp)
            named = False
            for _attempt in range(100):
                try:
                    rename_no_overwrite(temp, target)
                    named = True
                    break
                except FileExistsError:
                    place, target = self._rename_place(key, root, place)
            if not named:
                # Every free name was taken at once (only a race could do that): the copy goes, the file stays.
                unlink_any(temp)
                self._record(key, "kept", w=NOT_REMOVED)
                return
            self.fault("copy_renamed", target)
            copied = scan_fingerprint(target)
            self._record(key, "copied", now=True, f=copied)
            self.copied[key] = copied
        except OSError as error:
            try:
                if created and os.path.lexists(temp):
                    os.unlink(temp)  # the temporary copy made in this call (opened exclusively above)
            except OSError:
                pass
            if no_space(error):
                raise MoveStopped("The drive of the Processed_files or Error_files folder is full; the rest stays in the scanned sheets folder.")
            self._os_error(key, error)
            return
        self.fault("copied", target)
        self._remove_source(key, source, target, fingerprint, sha, made_here=True)

    def _clean_temps(self) -> None:
        """At the end of a pass no copy is being made: a temporary copy this move made (each was created exclusively and
        its path written down at once) and that is still there is a leftover of a copy cut short. Only those go;
        a file of that kind of name this move did not make is never touched."""
        for path in self.temps_made:
            try:
                if path and path.endswith(TEMP_SUFFIX) and os.path.lexists(path):
                    os.unlink(path)
            except OSError:
                pass

    def _free_temp(self, target: Path) -> Path:
        counter = 1
        while True:
            candidate = target.with_name(f"{target.name}.{counter}{TEMP_SUFFIX}")
            if not os.path.lexists(candidate):
                return candidate
            counter += 1

    def _remove_source(self, key: Any, source: Path, target: Path, fingerprint: str, sha: Optional[str], made_here: bool) -> None:
        """The bytes at ``target`` were found to be this file's in this pass (the copy checked twice, or the same
        sha256): remove the file at its old place, unless it changed since it was read, planned or hashed (``fingerprint``
        then differs): then it stays, as any changed scan stays (CHANGED), and a copy made in this very call goes, as if
        nothing was moved. ``made_here``: the target is the copy this very call made; only then is it removed again
        when the old file cannot be (so that the file is in one place)."""
        try:
            if fingerprint:
                changed = scan_fingerprint(source) not in ("", fingerprint)
            else:
                changed = bool(sha) and sha256_file(source) != sha  # an older record without a fingerprint: the bytes decide
            if changed:
                self._drop_own_copy(target, made_here)
                self._record(key, "kept", w=CHANGED)
                return
            self.fault("unlink", source)
            unlink_any(source)  # a read-only scan too, as Explorer's move does (its copy keeps the attribute)
        except FileNotFoundError:
            pass
        except OSError as error:
            self._drop_own_copy(target, made_here)  # the file stays at its old place only
            # A target this call did not make stays too (it holds the same bytes; nothing is lost either way).
            self._record(key, "kept", w=IN_USE if in_use(error) else NOT_REMOVED)
            return
        self._record(key, "moved")
        self.successes += 1
        self.device_errors = 0

    @staticmethod
    def _drop_own_copy(target: Path, made_here: bool) -> None:
        """Remove the checked copy made in this very call (never a file that was at the target before it)."""
        if not made_here:
            return
        try:
            unlink_any(target)  # read-only when the scan was (copystat): the attribute is cleared first
        except OSError:
            pass

    def _os_error(self, key: Any, error: OSError) -> None:
        if in_use(error):
            raise _Deferred(IN_USE)
        if no_permission(error):
            self.permission_failures += 1
            raise _Deferred(NO_PERMISSION)
        if no_space(error):
            raise MoveStopped("The drive of the Processed_files or Error_files folder is full; the rest stays in the scanned sheets folder.")
        self.device_errors += 1
        if self.device_errors >= DEVICE_ERRORS_TO_STOP:
            raise MoveStopped("A drive (of the scanned sheets, Processed_files or Error_files) is not available: what moved "
                              "stays moved, the rest stays in the scanned sheets folder.")
        self._record(key, "kept", w=NOT_FOUND if isinstance(error, FileNotFoundError) else UNAVAILABLE)

    def _carry(self, items: List[Tuple[Any, Callable[[], None]]]) -> None:
        """Run the moves, then twice more for those open in another program or refused (after a short wait)."""
        deferred: List[Tuple[Any, Callable[[], None], str]] = []
        for key, move in items:
            if self.stop.is_set():
                return
            try:
                move()
            except _Deferred as later:
                deferred.append((key, move, later.reason))
            if self.attempts >= 20 and self.successes == 0 and self.permission_failures >= self.attempts:
                raise MoveStopped("The scanned sheets folder cannot be changed (it is read-only, or CRATOR has no "
                                  "permission there), so nothing was moved.")
            self._count_progress()
        for wait in self.retry_waits:
            if not deferred or self.stop.is_set():
                break
            if self.sleep(wait):
                return
            again, deferred = deferred, []
            for key, move, _reason in again:
                try:
                    move()
                except _Deferred as later:
                    deferred.append((key, move, later.reason))
        for key, _move, reason in deferred:
            self._record(key, "kept", w=reason)

    # ---------------------------------------------------------------- sheets

    def _move_sheets(self) -> None:
        items = []
        for entry in self._sheet_entries():
            key = entry["i"]
            if self.outcome.get(key) == "moved":
                continue  # never touched again (a file put back at its old place is a new file)

            def move(entry=entry, key=key) -> None:
                self._move_one(key, entry["k"], Path(entry["p"]), self._place(key, entry), str(entry.get("s") or ""), str(entry.get("h") or "") or None)

            items.append((key, move))
        self._carry(items)

    # ---------------------------------------------------------------- folders cut whole

    def _move_folders(self, scans: Path) -> None:
        """The other files of every folder whose sheets all moved go to Processed_files, then the emptied folders
        are removed (never the scans folder itself). Planned whole before the first such file moves."""
        plans = sorted(self.folder.glob("extra-*.jsonl"), key=lambda path: int(path.stem.split("-")[1]))
        listed: Set[str] = set()
        for plan in plans:
            listed.update(path_text_key(line["p"]) for line in read_lines(plan, strict=True)[1:] if "n" in line)
            self._carry_extra(plan)
            if self.stop.is_set():
                return
        cut, files, empty = self._folders_to_cut(scans)
        files = [(path, fingerprint) for path, fingerprint in files if path_text_key(path) not in listed]
        if not files and not empty and not self._removable(cut, scans):
            return
        number = 1 + max([int(path.stem.split("-")[1]) for path in plans] or [0])
        prefix = self.header.get("prefix")
        root = self.roots[PROCESSED]
        lines: List[Dict[str, Any]] = [{"format": FORMAT, "cut": [str(folder) for folder in cut], "empty": [str(folder) for folder in empty]}]
        taken: Dict[str, Set[str]] = {}
        for n, (path, fingerprint) in enumerate(files):
            place = target_place(os.path.relpath(path, scans).replace("\\", "/"), prefix)
            folder, _, name = place.rpartition("/")
            directory = self._target(root, folder) if folder else root
            names = taken.get(folder)
            if names is None:
                names = taken[folder] = set()
                try:
                    names.update(entry.name.casefold() for entry in os.scandir(directory))
                except OSError:
                    pass
            name = free_name(directory, name, names, look=False)
            if path_too_long(directory, name):
                lines.append({"n": n, "p": str(path), "keep": TOO_LONG})  # stays (and so does its folder)
                continue
            lines.append({"n": n, "p": str(path), "r": f"{folder}/{name}" if folder else name, "s": fingerprint})
        self.fault("extra_plan", scans)
        plan = self.folder / f"extra-{number}.jsonl"
        write_lines_durably(plan, lines)
        self._carry_extra(plan)

    @staticmethod
    def _removable(cut: List[Path], scans: Path) -> bool:
        return any(path_text_key(folder) != path_text_key(scans) and folder.is_dir() for folder in cut)

    def _carry_extra(self, plan: Path) -> None:
        lines = read_lines(plan, strict=True)
        if not lines:
            return
        number = int(plan.stem.split("-")[1])
        scans = Path(str(self.header.get("scans")))
        entries = [line for line in lines[1:] if "n" in line]
        for line in entries:
            if "r" in line:
                self.extra_places[("x", number, line["n"])] = (str(line["p"]), str(line["r"]))
        self._check_space([{"k": PROCESSED, "i": ("x", number, line["n"]), "s": line.get("s"), "p": line["p"]} for line in entries])
        items = []
        for line in entries:
            key = ("x", number, line["n"])
            if self.outcome.get(key) == "moved":
                continue
            if "keep" in line:
                if self.outcome.get(key) != "kept":
                    self._record(key, "kept", w=line["keep"])
                continue

            def move(line=line, key=key) -> None:
                self._move_one(key, PROCESSED, Path(line["p"]), self._place(key, line), str(line.get("s") or ""), None)

            items.append((key, move))
        self._carry(items)
        if self.stop.is_set():
            return
        prefix = self.header.get("prefix")
        for folder in lines[0].get("empty") or []:
            rel = os.path.relpath(folder, scans).replace("\\", "/")
            try:
                self._target(self._root_ready(PROCESSED), target_place(rel, prefix)).mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        for folder in lines[0].get("cut") or []:
            self._remove_tree(Path(folder), scans)

    def _remove_tree(self, folder: Path, scans: Path) -> None:
        """Remove the emptied folders of a cut folder, deepest first; a folder that still holds anything stays
        (``os.rmdir`` never removes a file)."""
        if not folder.is_dir():
            return
        found: List[Path] = []
        scans_key = path_text_key(scans)
        for current, directories, _files in os.walk(folder):
            here = Path(current)
            directories[:] = [name for name in directories
                              if not skip_dir(name, here / name) and not name.lower().startswith(".crator")]
            found.extend(here / name for name in directories)
        if path_text_key(folder) != scans_key:
            found.append(folder)
        for directory in sorted(found, key=lambda path: len(path.parts), reverse=True):
            try:
                self.fault("rmdir", directory)
                os.rmdir(directory)
            except OSError:
                continue
            self.journal.add({"d": os.path.relpath(directory, scans).replace("\\", "/"), "s": "removed"})
            self.state["foldersRemoved"] = int(self.state.get("foldersRemoved") or 0) + 1

    def _folders_to_cut(self, scans: Path) -> Tuple[List[Path], List[Tuple[Path, str]], List[Path]]:
        """The folders to cut whole (the outermost of those whose every sheet moved and that hold nothing new or
        unread), their other files with their fingerprints, and their empty folders."""
        scans_key = path_text_key(scans)
        moved_from: Set[str] = set()
        for entry in self._sheet_entries():
            if self.outcome.get(entry["i"]) != "moved":
                continue
            parent = Path(entry["p"]).parent
            while True:
                key = path_text_key(parent)
                if key in moved_from or not (key == scans_key or key.startswith(scans_key.rstrip("\\/") + os.sep)):
                    break
                moved_from.add(key)
                if key == scans_key or parent.parent == parent:
                    break
                parent = parent.parent
        if not moved_from:
            return [], [], []
        started = self.state.get("runStarted") or epoch_of(self.header.get("runCreated"))
        since = float(started) - RECENT_SLACK if started else None
        blocked: Set[str] = set()
        others: Dict[str, List[Tuple[Path, str]]] = {}
        folders: Dict[str, Path] = {}
        empty: Set[str] = set()

        def block(folder: Path) -> None:
            while True:
                key = path_text_key(folder)
                if key in blocked:
                    return
                blocked.add(key)
                if key == scans_key or folder.parent == folder:
                    return
                folder = folder.parent

        def broken(error: OSError) -> None:
            name = getattr(error, "filename", None)
            block(Path(name).parent if name else scans)

        for current, directories, names in os.walk(scans, onerror=broken):
            here = Path(current)
            here_key = path_text_key(here)
            folders[here_key] = here
            kept: List[str] = []
            for name in directories:
                full = here / name
                if skip_dir(name, full):
                    if here_key != scans_key:
                        block(here)  # moved scans of an earlier run lie in this folder: it cannot be cut whole
                    continue
                if name.lower().startswith(".crator"):
                    block(here)
                    continue
                try:
                    if is_link(os.lstat(full)):
                        block(here)
                        continue
                except OSError:
                    block(here)
                    continue
                kept.append(name)
            directories[:] = kept
            if not kept and not names and here_key != scans_key:
                empty.add(here_key)
            for name in names:
                if name.lower() == FILES_LOCK:
                    continue  # CRATOR's own lock of a batch's result files: never a scan, moved, nor a reason to keep
                full = here / name
                suffix = os.path.splitext(name)[1].lower()
                try:
                    stat = os.lstat(full)
                except OSError:
                    block(here)
                    continue
                if is_link(stat) or suffix in SHEET_SUFFIXES or suffix in UNREAD_SCAN_SUFFIXES or name.endswith(TEMP_SUFFIX):
                    block(here)  # a sheet that did not move, a scan not read, a link, a copy being made
                    continue
                if since is not None and name.lower() not in SYSTEM_FILES and stat.st_mtime >= since:
                    block(here)  # new since the run started: not part of this batch's work
                    continue
                others.setdefault(here_key, []).append((full, fingerprint_of(stat)))
        done = {key for key in moved_from if key not in blocked}

        def below(key: str, base: str) -> bool:
            return key == base or key.startswith(base.rstrip("\\/") + os.sep)

        cut: List[Path] = []
        files: List[Tuple[Path, str]] = []
        if scans_key in done:
            # The scans folder itself stays. Its files go, and every folder in it that held something (a sheet that
            # moved, another file); a folder that was empty from the start (made for the next bundle) stays.
            files.extend(others.get(scans_key, []))
            for key, folder in folders.items():
                if path_text_key(folder.parent) != scans_key or key in blocked:
                    continue
                if key in moved_from or any(below(other, key) for other in others):
                    cut.append(folder)
        else:
            for key in sorted(done, key=len):
                folder = folders.get(key)
                if folder is not None and path_text_key(folder.parent) not in done:
                    cut.append(folder)
        empties: List[Path] = []
        for folder in cut:
            base = path_text_key(folder)
            for key, items in others.items():
                if below(key, base):
                    files.extend(items)
            empties.extend(folders[key] for key in empty if below(key, base))
        return cut, files, empties

    # ---------------------------------------------------------------- counts

    def _count_progress(self) -> None:
        if self.clock() - self._state_at >= STATE_SECONDS:
            self._count()
            self._save_state()

    def _count(self) -> None:
        sheets = self._sheet_entries()
        moved = {PROCESSED: 0, ERRORS: 0}
        reasons: Dict[str, int] = {}
        samples: List[Dict[str, str]] = []

        def keep(path: str, reason: str) -> None:
            reasons[reason] = reasons.get(reason, 0) + 1
            if len(samples) < SAMPLES:
                samples.append({"file": os.path.basename(path), "why": reason})

        left = 0
        for entry in sheets:
            status = self.outcome.get(entry["i"])
            if status == "moved":
                moved[entry["k"]] += 1
                continue
            left += 1
            if status == "kept":
                keep(entry["p"], self.why.get(entry["i"]) or "")
        for entry in self.entries:
            if "keep" in entry:
                left += 1
                keep(entry["p"], entry["keep"])
        other_moved = sum(1 for key, status in self.outcome.items() if isinstance(key, tuple) and status == "moved")
        other_kept = sum(1 for key, status in self.outcome.items() if isinstance(key, tuple) and status == "kept")
        # Every file saved under another name ("name (2)"): numbered when planned (the name was taken already) or
        # while moving (taken meanwhile).
        renamed = sum(1 for entry in sheets if self.outcome.get(entry["i"]) == "moved"
                      and renamed_name(entry["p"], self._place(entry["i"], entry)))
        renamed += sum(1 for key, (original, place) in self.extra_places.items()
                       if self.outcome.get(key) == "moved" and renamed_name(original, self.places.get(key) or place))
        self.state.update(
            total=len(self.entries), moved={"processed": moved[PROCESSED], "errors": moved[ERRORS]}, left=left,
            keptReasons=reasons, keptSamples=samples, renamed=renamed,
            retryable=sum(count for reason, count in reasons.items() if reason in RETRYABLE),
            otherFiles={"moved": other_moved, "kept": other_kept},
        )
