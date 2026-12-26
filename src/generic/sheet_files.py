"""Where a processed sheet's scan is now (SilverZone; owner, 14 November 2026; ADR-057).

After a run, CRATOR moves the scans it read out of the scans folder: the sheets it read to ``Processed_files``, the
sheets it could not read to ``Error_files`` (``src/generic/scan_moves.py``). The batch's record is never rewritten:
``sheets.jsonl`` keeps each sheet's original place (``path``, ``rel``, ``file``, ``folder``), which stays its key in
the handwriting rows, the checkpoints and the Google-batch manifests, and is what the result files' File Path and
Folder columns show (owner's decision). The move keeps its own record in ``<batch>/.crator/moves/`` (the plan, written
before anything moves, and an append-only progress file), and this module answers, from it, where each scan is now.

Every code path that OPENS a scan of a processed batch asks ``Locations.locate`` (or ``find``), which answers only the
sheet's own scan: a place its move says it moved it to, or a file with its recorded fingerprint (or bytes), there or
where another batch's move of the same scans put it (``registry_lines``); else None, "not available", never another
file of the same name (review 1, F1/F7). Code that compares a scan with the one that was read asks
``Locations.fingerprint``. Nothing that writes result files may import this module (a test checks it, review 1 F10),
so the new place can never reach the File Path column.

Light on purpose (standard library only): ``runner.discover_sheets`` imports ``skip_dir`` from here.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from array import array
from bisect import bisect_left
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

# The folders the moved scans go to by default, inside the scans folder. A folder of these names (any case, at any
# depth) or holding ``MARKER`` is never listed as scans (owner: "If the Processed_files folder is in the input folder
# then ignore everything in it").
PROCESSED_NAME = "Processed_files"
ERROR_NAME = "Error_files"
SKIPPED_NAMES = frozenset(name.casefold() for name in (PROCESSED_NAME, ERROR_NAME))
# Written into every folder the scans are moved to (also one the user chose under another name).
MARKER = ".crator-folder"

MOVES_DIR = "moves"
PLAN_FILE = "plan.jsonl"
PROGRESS_FILE = "progress.jsonl"
STATE_FILE = "state.json"
# In the local data folder: every move out of a scans folder, its batch and its two folders (`registry_lines`).
REGISTRY = "scan_moves.jsonl"
# Below a batch's moves folder: the place answered for a scan that is not available (never made, so never a file).
NOT_AVAILABLE = "not available"
SCAN_NOT_AVAILABLE = ("The scan of this sheet is not available: it is neither where it was read nor where it was moved to "
                      "(it may have been removed, renamed or changed since it was read).")

PathLike = Union[str, os.PathLike]


def skip_dir(name: str, path: PathLike) -> bool:
    """Whether a folder met while listing a scans folder holds moved scans and is left out."""
    if str(name).casefold() in SKIPPED_NAMES:
        return True
    try:
        return os.path.isfile(os.path.join(os.fspath(path), MARKER))
    except (OSError, ValueError):
        return False


def _folded(path: PathLike) -> str:
    return path_text_key(os.path.abspath(os.fspath(path))).casefold()


def skip_rule(places: Iterable[PathLike] = (), root: Optional[PathLike] = None) -> "Callable[[PathLike], bool]":
    """``skip_dir(path) -> bool`` for a listing of the scans folder ``root`` (``run_hooks.skip_dir_for``, ADR-056's one
    listing): a folder named Processed_files / Error_files, one holding the marker, or one of ``places`` is left out.

    The same answer whichever way the scans folder is spelled: the run lists it resolved, the JPG walk, the plan and
    Test samples as the screen gave it (a junction, another case, a subst drive). Names and the marker do not depend on
    the spelling; the places are compared as resolved, case-folded paths below ``root``, both worked out once here.
    Cheap: no look at the disk for a name or a place; one ``isfile`` of the marker per folder, never per file."""
    wanted = [place for place in places if place]
    roots: set = set()
    if root is not None:
        roots = {_folded(root), _folded(os.path.realpath(os.fspath(root)))}
    absolute: set = set()
    below: set = set()
    for place in wanted:
        for form in {_folded(place), _folded(os.path.realpath(os.fspath(place)))}:
            absolute.add(form)
            for base in roots:
                if form.startswith(base.rstrip("\\/") + os.sep):
                    below.add(form[len(base.rstrip("\\/")) + 1:])

    def skip(path: PathLike) -> bool:
        text = os.fspath(path)
        if absolute:
            key = _folded(text)
            if key in absolute:
                return True
            for base in roots:
                if below and key.startswith(base.rstrip("\\/") + os.sep) and key[len(base.rstrip("\\/")) + 1:] in below:
                    return True
        return skip_dir(os.path.basename(text.rstrip("\\/")), text)

    return skip


def crator_folder_of(folder: PathLike) -> Optional[Path]:
    """The Processed_files / Error_files folder (by name or marker) that ``folder`` is, or lies in; else None.
    A scans folder chosen there is read, and nothing of it is moved."""
    current = Path(os.path.abspath(os.fspath(folder)))
    for candidate in (current, *current.parents):
        if candidate.name and skip_dir(candidate.name, candidate):
            return candidate
    # Spelled another way (a junction, a subst drive): the folder as it resolves.
    try:
        real = Path(os.path.realpath(os.fspath(current)))
    except (OSError, ValueError):
        return None
    if path_text_key(real) != path_text_key(current):
        for candidate in (real, *real.parents):
            if candidate.name and skip_dir(candidate.name, candidate):
                return candidate
    return None


def scan_fingerprint(path: PathLike) -> str:
    """Size and modification time of a file ("" when it cannot be read); the same text as
    ``runner.scan_fingerprint`` (kept here so this module stays light)."""
    try:
        stat = os.stat(path)
    except (OSError, ValueError):
        return ""
    return f"{stat.st_size:x}-{stat.st_mtime_ns:x}"


def path_text_key(path: PathLike) -> str:
    """A sheet path as a lookup key without touching the disk (case and separators of Windows)."""
    return os.path.normcase(os.path.normpath(os.fspath(path)))


def moves_folder(output_dir: PathLike) -> Path:
    """``<batch>/.crator/moves``: the move record of a batch (``output_dir`` is the batch folder)."""
    return Path(output_dir) / ".crator" / MOVES_DIR


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


# On Windows a file cannot be opened at the instant it is replaced, nor while another program holds it unshared
# (PermissionError; CRATOR's own replaces pass in well under a millisecond): a reader tries again after each wait
# (review of 15 November 2026), and what it could not read is never kept as if it had been read.
READ_WAITS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)


def open_patiently(path: PathLike, mode: str = "rb", waits: Iterable[float] = READ_WAITS, **options: Any):
    """``open``, tried again after each wait while it is refused (PermissionError). FileNotFoundError and any other
    error at once; PermissionError once the waits are over."""
    waits = tuple(waits)
    for attempt in range(len(waits) + 1):
        try:
            return open(path, mode, **options)
        except PermissionError:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])
    raise AssertionError("unreachable")


def read_bytes_patiently(path: PathLike, waits: Iterable[float] = READ_WAITS) -> bytes:
    with open_patiently(path, "rb", waits) as handle:
        return handle.read()


UNREAD = object()  # a file that is there and could not be read at this instant


def read_json_now(path: PathLike) -> Any:
    """``read_json``, except that a file that is there and cannot be read now (``READ_WAITS`` over) is ``UNREAD``."""
    try:
        data = read_bytes_patiently(path)
    except FileNotFoundError:
        return None
    except OSError:
        return UNREAD
    try:
        value = json.loads(data.decode("utf-8"))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


class _Keys:
    """Sorted 64-bit hashes of path keys with a number each: a compact lookup for 1 lakh paths (about 12 bytes a path,
    no string kept). Two different paths with one hash would answer for each other: about 1 in 10^9 at 1 lakh."""

    def __init__(self, pairs: List[Tuple[int, int]]) -> None:
        pairs.sort()
        self.hashes = array("q", (pair[0] for pair in pairs))
        self.values = array("i", (pair[1] for pair in pairs))

    def get(self, text: str) -> Optional[int]:
        wanted = hash(path_text_key(text))
        at = bisect_left(self.hashes, wanted)
        if at < len(self.hashes) and self.hashes[at] == wanted:
            return self.values[at]
        return None


def _pair(text: Any) -> Optional[Tuple[int, int]]:
    """``"size-mtime"`` (hex, as ``scan_fingerprint`` writes it) as two numbers; None when there is none."""
    try:
        size, _, mtime = str(text or "").partition("-")
        return (int(size, 16), int(mtime, 16)) if size and mtime else None
    except ValueError:
        return None


def _stat_pair(path: PathLike) -> Optional[Tuple[int, int]]:
    try:
        stat = os.stat(path)
    except (OSError, ValueError):
        return None
    return (stat.st_size, stat.st_mtime_ns) if not _is_dir(stat) else None


def _sha256(path: PathLike) -> str:
    import hashlib

    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    except OSError:
        return ""
    return digest.hexdigest()


def _is_dir(stat: os.stat_result) -> bool:
    import stat as stat_module

    return stat_module.S_ISDIR(stat.st_mode)


# What a batch's move says of a sheet: moved; kept where it was; kept because it was not there (it had left already).
MOVED, KEPT, GONE = 1, 2, 3
GONE_REASON = "not found"  # scan_moves.NOT_FOUND

_PATH_FIELD = re.compile(r'"path"\s*:\s*"((?:[^"\\]|\\.)*)"')
_SCAN_FIELD = re.compile(r'"scan"\s*:\s*"([0-9a-fA-F]+-[0-9a-fA-F]+)"')
_REL_FIELD = re.compile(r'"rel"\s*:\s*"((?:[^"\\]|\\.)*)"')


def record_fields(line: str) -> Optional[Tuple[str, str, str]]:
    """``(path, rel, scan)`` of one ``sheets.jsonl`` line, without parsing the whole line (a sheet's line is 3-4 KB;
    these fields come first)."""
    head = line[:4096]
    found = _PATH_FIELD.search(head)
    if not found:
        try:
            row = json.loads(line)
        except ValueError:
            return None
        return (str(row.get("path") or ""), str(row.get("rel") or ""), str(row.get("scan") or "")) if isinstance(row, dict) else None
    path = json.loads(f'"{found.group(1)}"')
    rel = _REL_FIELD.search(head)
    scan = _SCAN_FIELD.search(head)
    return path, json.loads(f'"{rel.group(1)}"') if rel else "", scan.group(1) if scan else ""


def record_rows(output_dir: PathLike, every: int = 1, strict: bool = False) -> Iterable[Tuple[str, str, str]]:
    """``(path, rel, scan)`` of the batch's sheets (every ``every``-th one), streamed from ``sheets.jsonl``.
    ``strict``: a record that is there and cannot be read now raises (OSError), never reads as empty."""
    path = Path(output_dir) / ".crator" / "sheets.jsonl"
    try:
        handle = open_patiently(path, "r", encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return
    except OSError:
        if strict:
            raise
        return
    with handle:
        for number, line in enumerate(handle):
            if number % every:
                continue
            fields = record_fields(line)
            if fields and fields[0]:
                yield fields


# ------------------------------------------------------------------ where moves out of a scans folder went


def registry_path() -> Path:
    """``<local data>/scan_moves.jsonl``: one line per move out of a scans folder (the folder, its batch, its two
    folders), written durably before the first file moves, so a batch that read the same scans finds them after another
    batch moved them (ADR-057). On this computer, beside the agent's other lists; nothing is written into the scans
    folder."""
    from src.generic.library import local_data_dir

    return local_data_dir() / REGISTRY


def scans_key(scans: PathLike) -> str:
    """A scans folder as the registry knows it: resolved, case-folded."""
    try:
        real = os.path.realpath(os.path.abspath(os.fspath(scans)))
    except (OSError, ValueError):
        real = os.path.abspath(os.fspath(scans))
    return path_text_key(real).casefold()


def registry_lines(scans: PathLike, strict: bool = False) -> List[Dict[str, Any]]:
    """The moves out of ``scans`` (however it is spelled), oldest first. ``strict``: a list that is there and cannot
    be read now raises (OSError), never reads as empty."""
    lines: List[Dict[str, Any]] = []
    try:
        data = read_bytes_patiently(registry_path())
    except FileNotFoundError:
        return lines
    except (OSError, ValueError):
        if strict:
            raise
        return lines
    wanted = scans_key(scans)
    for raw in data.splitlines():
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get("key") == wanted:
            lines.append(item)
    return lines

def batch_scans_folder(output_dir: PathLike) -> Optional[Path]:
    """The scans folder a batch read (its ``run.json`` ``inputDir``)."""
    summary = read_json(Path(output_dir) / ".crator" / "run.json") or {}
    text = str(summary.get("inputDir") or "")
    return Path(text) if text else None


class Locations:
    """Where each scan of one batch is now, and only ever that scan.

    A place is answered for a sheet only when that sheet is proven to be there: its move's progress says it was moved
    there, or the file there has the sheet's own fingerprint (size and time, as the run recorded it; for a copy on
    another drive, the fingerprint recorded for the copy). Otherwise its original place, when the file there is the
    sheet's; otherwise the places other moves out of the same scans folder put it (``registry_lines``), again only a
    file with the sheet's fingerprint; otherwise None: not available, never some other file.

    Compact (one batch of 1 lakh sheets: about 30 MB, measured in ADR-057): hashes of the original paths, the places,
    and the fingerprints as numbers."""

    def __init__(self, output_dir: PathLike) -> None:
        self.output_dir = Path(output_dir)
        self.folder = moves_folder(output_dir)
        self._lock = threading.RLock()
        self._plan_stamp: Optional[Tuple[int, int]] = None
        self.plan_unread = False  # the plan is there and could not be read at the last look
        self._roots: Dict[str, Path] = {}
        self._keys: Optional[_Keys] = None
        self._by_number: Optional[Dict[int, int]] = None  # record number -> plan position (None: the same)
        self._kinds = bytearray()
        self._places: List[str] = []
        self._sizes = array("q")
        self._times = array("q")
        self._proof = bytearray()
        self._copies: Dict[int, Tuple[int, int]] = {}
        self._originals_sample: List[str] = []
        self._progress_read = 0
        self._progress_identity: Optional[Tuple[int, int]] = None
        self._record: Optional[Tuple[_Keys, array, array]] = None  # the record's fingerprints (read when needed)
        self._record_stamp: Optional[Tuple[int, int]] = None

    # ----------------------------------------------------------------- loading

    @staticmethod
    def _stamp(path: Path) -> Optional[Tuple[int, int]]:
        try:
            stat = path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def _refresh(self) -> None:
        plan = self.folder / PLAN_FILE
        stamp = self._stamp(plan)
        if stamp != self._plan_stamp:
            self._load_plan(plan, stamp)
        if self._places:
            self._load_progress()

    def _load_plan(self, plan: Path, stamp: Optional[Tuple[int, int]]) -> None:
        self._plan_stamp = stamp
        self.plan_unread = False
        self._roots, self._keys, self._by_number = {}, None, None
        self._kinds, self._places, self._sizes, self._times = bytearray(), [], array("q"), array("q")
        self._proof, self._copies, self._originals_sample = bytearray(), {}, []
        self._progress_read, self._progress_identity = 0, None
        if stamp is None:
            return
        pairs: List[Tuple[int, int]] = []
        numbers: Dict[int, int] = {}
        same = True
        try:
            handle = open_patiently(plan, "r", encoding="utf-8")
        except OSError:
            # Not read now (held by another program): not kept as "no plan" either; read again at the next look.
            self._plan_stamp, self.plan_unread = None, True
            return
        try:
            with handle:
                header = json.loads(handle.readline() or "{}")
                self._roots = {kind: Path(root) for kind, root in (header.get("roots") or {}).items()}
                for line in handle:
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    if "r" not in item or "p" not in item:
                        continue  # a sheet kept where it is from the start
                    position = len(self._places)
                    number = int(item["i"])
                    numbers[number] = position
                    same = same and number == position
                    pairs.append((hash(path_text_key(item["p"])), position))
                    self._kinds.append(ord(str(item["k"])[:1] or "p"))
                    self._places.append(sys.intern(str(item["r"])) if len(str(item["r"])) < 24 else str(item["r"]))
                    found = _pair(item.get("s"))
                    self._sizes.append(found[0] if found else -1)
                    self._times.append(found[1] if found else -1)
                    if position % 2500 == 0:
                        self._originals_sample.append(str(item["p"]))
        except (OSError, ValueError) as error:
            pairs = []
            self._kinds, self._places, self._sizes, self._times = bytearray(), [], array("q"), array("q")
            if isinstance(error, OSError):
                self._plan_stamp, self.plan_unread = None, True  # read again at the next look
        self._proof = bytearray(len(self._places))
        self._keys = _Keys(pairs)
        self._by_number = None if same else numbers

    def _position_of_number(self, number: Any) -> Optional[int]:
        try:
            number = int(number)
        except (TypeError, ValueError):
            return None
        if self._by_number is not None:
            return self._by_number.get(number)
        return number if 0 <= number < len(self._places) else None

    def _load_progress(self) -> None:
        """Read what was added to the progress file since the last look (places, copies, moved, kept)."""
        path = self.folder / PROGRESS_FILE
        try:
            stat = path.stat()
        except OSError:
            return
        identity = (getattr(stat, "st_ino", 0), stat.st_ctime_ns)
        if identity != self._progress_identity or stat.st_size < self._progress_read:
            self._progress_identity, self._progress_read = identity, 0
            self._proof = bytearray(len(self._places))
            self._copies = {}
        if stat.st_size == self._progress_read:
            return
        try:
            with path.open("rb") as handle:
                handle.seek(self._progress_read)
                data = handle.read()
        except OSError:
            return
        end = data.rfind(b"\n") + 1  # a half-written last line is read next time
        for raw in data[:end].splitlines():
            try:
                item = json.loads(raw)
            except ValueError:
                continue
            if "i" not in item or "n" in item:
                continue
            position = self._position_of_number(item.get("i"))
            if position is None:
                continue
            status = item.get("s")
            if status == "renamed" and item.get("r"):
                self._places[position] = str(item["r"])
            elif status == "copied":
                found = _pair(item.get("f"))
                if found:
                    self._copies[position] = found
            elif status == "moved":
                self._proof[position] = MOVED
            elif status == "kept":
                self._proof[position] = GONE if item.get("w") == GONE_REASON else KEPT
        self._progress_read += end

    def _record_fingerprint(self, text: str) -> Optional[Tuple[int, int]]:
        """The sheet's fingerprint as the run recorded it (``sheets.jsonl`` ``scan``), read once when a caller gave
        only the path."""
        stamp = self._stamp(self.output_dir / ".crator" / "sheets.jsonl")
        if self._record is None or stamp != self._record_stamp:
            pairs: List[Tuple[int, int]] = []
            sizes, times = array("q"), array("q")
            try:
                for path, _rel, scan in record_rows(self.output_dir, strict=True):
                    found = _pair(scan)
                    pairs.append((hash(path_text_key(path)), len(sizes)))
                    sizes.append(found[0] if found else -1)
                    times.append(found[1] if found else -1)
            except OSError:
                return None  # the record not read now: nothing to recognise it by, and nothing kept
            self._record, self._record_stamp = (_Keys(pairs), sizes, times), stamp
        keys, sizes, times = self._record
        number = keys.get(text)
        if number is None or sizes[number] < 0:
            return None
        return sizes[number], times[number]

    # ----------------------------------------------------------------- answers

    def has_moves(self) -> bool:
        with self._lock:
            self._refresh()
            return bool(self._places)

    def _target(self, position: int) -> Path:
        kind = chr(self._kinds[position])
        original_root = self._roots.get(kind)
        return (original_root or Path(".")) / Path(*self._places[position].split("/"))

    def moved_away(self, original: PathLike) -> bool:
        """Whether this batch's move took the scan read at ``original`` away from there."""
        with self._lock:
            self._refresh()
            position = self._keys.get(os.fspath(original)) if self._keys is not None else None
            return position is not None and self._proof[position] == MOVED

    def _left_elsewhere(self, text: str) -> bool:
        """Whether another batch's move (one that read the same scans) took the scan read at ``text`` away. When the
        batch's record or the list of moves cannot be read at this instant, it may have: only a file with the sheet's
        own fingerprint is then taken for it (``find``), never another file at its place."""
        scans = self._scans()
        if scans is UNREAD:
            return True
        if scans is None:
            return False
        lines = self._registry(scans)
        if lines is UNREAD:
            return True
        own = path_text_key(self.output_dir)
        for line in lines:
            batch = str(line.get("batch") or "")
            if batch and path_text_key(batch) != own:
                try:
                    if locations(batch).moved_away(text):
                        return True
                except Exception:
                    continue
        return False

    def planned_place(self, original: PathLike) -> Optional[Path]:
        """Where this batch's move put (or puts) the scan read at ``original``; None when it is not in its plan."""
        with self._lock:
            self._refresh()
            position = self._keys.get(os.fspath(original)) if self._keys is not None else None
            return self._target(position) if position is not None else None

    def find(self, sheet: Any) -> Optional[Tuple[Path, str]]:
        """``(the file of the scan, the fingerprint to compare with the record)`` or None when it is not available.

        A NEW place is answered only for the sheet proven to be there: this batch's move says it moved it there, or the
        file has the sheet's own recorded fingerprint (size and time; for a copy on another drive, the one recorded for
        the copy) or its very bytes (sha256, when the caller gives the record row). Otherwise its ORIGINAL place, as it
        is (a scan changed in place is read as it is now, as before) - unless the sheet is known to have left it (this
        batch's move or another batch's moved it, or it was already gone): then only a file with its fingerprint there
        is it, never a scan of the same name put there since. Otherwise the places other moves out of the same scans
        folder put it (``_elsewhere``, again by fingerprint). Otherwise None: never some other file. The fingerprint
        answered is the one the scan had when it was read when the file is proven to be it, else the file's own."""
        if isinstance(sheet, dict):
            text = str(sheet.get("path") or "")
            given = _pair(sheet.get("scan"))
            rel = str(sheet.get("rel") or "")
            sha = str(sheet.get("sha256") or "")
        else:
            text = os.fspath(sheet) if sheet is not None else ""
            given, rel, sha = None, "", ""
        if not text:
            return None
        original = Path(text)
        position = None
        planned = None
        with self._lock:
            self._refresh()
            if self._keys is not None:
                position = self._keys.get(text)
            if position is not None:
                target = self._target(position)
                proof = self._proof[position]
                copy = self._copies.get(position)
                planned = (self._sizes[position], self._times[position]) if self._sizes[position] >= 0 else None
        known: List[Optional[Tuple[int, int]]] = [given or planned]
        looked = [known[0] is not None]

        def recorded() -> Optional[Tuple[int, int]]:
            if not looked[0]:
                looked[0] = True
                known[0] = self._record_fingerprint(text)  # a caller that gave only the path: the record says it
            return known[0]

        def as_read() -> str:
            value = recorded()
            return "" if value is None else f"{value[0]:x}-{value[1]:x}"

        def own(path: Path, found: Optional[Tuple[int, int]]) -> bool:
            if found is None:
                return False
            value = recorded()
            if found == value:
                return True
            return bool(sha) and value is not None and found[0] == value[0] and _sha256(path) == sha  # touched, same bytes

        def actual(found: Tuple[int, int]) -> str:
            return f"{found[0]:x}-{found[1]:x}"

        if position is not None:
            # The new place, the old one, then the new one again: a rename between the first two looks is seen.
            for attempt in range(2):
                here = _stat_pair(target)
                if here is not None and (own(target, here) or (copy is not None and here == copy)):
                    return target, as_read()
                if here is not None and proof == MOVED:
                    return target, actual(here)  # moved there by this move, and changed since
                if attempt == 0:
                    there = _stat_pair(original)
                    if own(original, there):
                        return original, as_read()
                    if there is not None and proof not in (MOVED, GONE) and not self._left_elsewhere(text):
                        return original, actual(there)  # not moved: the file at its place, as it is now
        else:
            there = _stat_pair(original)
            if there is not None:
                if there == given:
                    # At its place with the very fingerprint the caller's record row gives: both answers below are this
                    # one, whatever other batches' moves say, so none is asked (ADR-074: with more than CACHED_BATCHES
                    # of them, asking read whole plans again for every sheet).
                    return original, as_read()
                if not self._left_elsewhere(text):
                    return original, actual(there)  # where the run read it, as it is now (as before any move)
                if own(original, there):
                    return original, as_read()
        if recorded() is None:
            return None  # nothing to recognise it by: never some other file
        elsewhere = self._elsewhere(text, rel, recorded())
        return (elsewhere, as_read()) if elsewhere is not None else None

    def _elsewhere(self, text: str, rel: str, recorded: Tuple[int, int]) -> Optional[Path]:
        """The scan, moved out of its scans folder by another batch's move (a batch that read the same scans): the
        places those moves put it, then the same place below each folder they used; only a file with this sheet's
        own fingerprint."""
        scans = self._scans()
        if scans is None or scans is UNREAD:
            return None
        if not rel:
            try:
                rel = os.path.relpath(text, scans)
            except ValueError:
                return None
            if rel.startswith(".."):
                return None
        own = path_text_key(self.output_dir)
        roots: List[Tuple[str, Optional[str]]] = []
        lines = self._registry(scans)
        for line in ([] if lines is UNREAD else lines):
            batch = str(line.get("batch") or "")
            if batch and path_text_key(batch) != own:
                try:
                    place = locations(batch).planned_place(text)
                except Exception:
                    place = None
                if place is not None and _stat_pair(place) == recorded:
                    return place
            for kind in ("processed", "errors"):
                if line.get(kind):
                    roots.append((str(line[kind]), line.get("prefix")))
        roots += [(str(scans / PROCESSED_NAME), None), (str(scans / ERROR_NAME), None)]
        parts = [part for part in rel.replace("\\", "/").split("/") if part not in ("", ".")]
        seen = set()
        for root, prefix in roots:
            for chosen_prefix in ({prefix, scans.name} if prefix else {None, scans.name}):
                place = Path(root).joinpath(*([chosen_prefix] if chosen_prefix else []), *parts)
                key = path_text_key(place)
                if key in seen:
                    continue
                seen.add(key)
                if _stat_pair(place) == recorded:
                    return place
        return None

    def _scans(self) -> Any:
        """The scans folder the batch read (its record's ``inputDir``), read again only when the record changed;
        ``UNREAD`` when the record could not be read at this instant (not kept: read again at the next look)."""
        path = self.output_dir / ".crator" / "run.json"
        stamp = self._stamp(path)
        cached = getattr(self, "_scans_cache", None)
        if cached is None or cached[0] != stamp:
            summary = read_json_now(path)
            if summary is UNREAD:
                return UNREAD
            text = str((summary or {}).get("inputDir") or "")
            cached = self._scans_cache = (stamp, Path(text) if text else None)
        return cached[1]

    def _registry(self, scans: Path) -> Any:
        """``registry_lines`` of the scans folder, read again only when it changed; ``UNREAD`` when it could not be
        read at this instant (not kept)."""
        stamp = self._stamp(registry_path())
        cached = getattr(self, "_registry_cache", None)
        if cached is None or cached[0] != stamp:
            try:
                lines = registry_lines(scans, strict=True) if stamp is not None else []
            except OSError:
                return UNREAD
            cached = self._registry_cache = (stamp, lines)
        return cached[1]

    def locate(self, sheet: Any) -> Optional[Path]:
        """The file of the sheet's scan now, or None when it is not available (see the class)."""
        found = self.find(sheet)
        return found[0] if found is not None else None

    def path(self, sheet: Any) -> Path:
        """``locate``, for callers that open a path: a place that is never a file when the scan is not available
        (``<batch>/.crator/moves/not available/<name>``), so it is never some other file."""
        found = self.locate(sheet)
        if found is not None:
            return found
        name = os.path.basename(str(sheet.get("path") if isinstance(sheet, dict) else os.fspath(sheet)) or "scan")
        return self.folder / NOT_AVAILABLE / name

    def fingerprint(self, sheet: Any) -> str:
        """The scan's fingerprint as the run would see it ("" when it is not available)."""
        found = self.find(sheet)
        return found[1] if found is not None else ""

    def moved_to(self, sheet: Any) -> Optional[Path]:
        """The planned new place of a sheet, or None when it is not to move."""
        text = str(sheet.get("path") or "") if isinstance(sheet, dict) else os.fspath(sheet)
        return self.planned_place(text)

    def originals_sample(self) -> List[str]:
        with self._lock:
            self._refresh()
            return list(self._originals_sample)


_CACHE: Dict[str, Locations] = {}
_CACHE_LOCK = threading.Lock()
CACHED_BATCHES = 4
_keeping = 0  # how many ``every_batch_kept`` are open (under _CACHE_LOCK)


def _let_go() -> None:
    """Only the ``CACHED_BATCHES`` most recent are kept, unless ``every_batch_kept`` is open (under _CACHE_LOCK)."""
    while not _keeping and len(_CACHE) > CACHED_BATCHES:
        _CACHE.pop(next(iter(_CACHE)))


def locations(output_dir: PathLike) -> Locations:
    """The batch's ``Locations`` (a few per process, the most recent; each reloads itself when the move record
    changes)."""
    key = path_text_key(os.path.abspath(os.fspath(output_dir)))
    with _CACHE_LOCK:
        found = _CACHE.pop(key, None)
        if found is None:
            found = Locations(output_dir)
        _CACHE[key] = found
        _let_go()
        return found


@contextmanager
def every_batch_kept():
    """While work on every sheet of a batch lasts (``with``, or as a decorator), no batch's ``Locations`` is let go
    (ADR-074). A scan that is gone, changed or moved by another batch asks every batch that moved scans out of the same
    folder: with more of them than ``CACHED_BATCHES``, each question read a whole plan again (100,000 lines, about half a
    second), for every sheet, in every thread. Kept, each plan is read once, about 30 MB a lakh of sheets until the work
    ends; then only the ``CACHED_BATCHES`` most recent stay, as always in the agent."""
    global _keeping
    with _CACHE_LOCK:
        _keeping += 1
    try:
        yield
    finally:
        with _CACHE_LOCK:
            _keeping -= 1
            _let_go()


def current_path(output_dir: PathLike, sheet: Any) -> Path:
    return locations(output_dir).path(sheet)


def locate_scan(output_dir: PathLike, sheet: Any) -> Optional[Path]:
    """Where the sheet's scan is now, or None when it is not available."""
    return locations(output_dir).locate(sheet)


def read_scan(output_dir: PathLike, sheet: Any, flags: Optional[int] = None):
    """``cv2.imread`` of the scan where it is now, looked up again once if it moved between the look and the open
    (None when it cannot be read or is not available)."""
    import cv2

    flags = cv2.IMREAD_COLOR if flags is None else flags
    where = locations(output_dir)
    image = None
    for _attempt in range(2):
        found = where.locate(sheet)
        if found is None:
            return None
        image = cv2.imread(str(found), flags)
        if image is not None:
            break
    return image


def moved_scans_found(output_dir: PathLike, sample: int = 40) -> bool:
    """Whether scans the batch's move planned can be found where they are now (up to ``sample`` of them)."""
    where = locations(output_dir)
    originals = where.originals_sample()
    return any(where.locate(text) is not None for text in originals[:sample])


def batch_scans_found(output_dir: PathLike, sample: int = 40) -> bool:
    """Whether the batch's scans can be found, where they were read or wherever a move put them (a sample of the
    record's sheets, each recognised by its own fingerprint): the check before reading a batch's handwriting again."""
    summary = read_json(Path(output_dir) / ".crator" / "run.json") or {}
    total = int(((summary.get("counts") or {}).get("total")) or 0)
    every = max(1, total // max(1, sample)) if total else 1
    where = locations(output_dir)
    for number, (path, rel, scan) in enumerate(record_rows(output_dir, every)):
        if number > sample:
            break
        if where.locate({"path": path, "rel": rel, "scan": scan}) is not None:
            return True
    return False


def moved_with(output_dir: PathLike, sample: int = 10, strict: bool = False) -> Optional[str]:
    """The name of another batch whose move took this batch's scans (both read the same scans), else None.
    ``strict``: when the batch's record or the list of moves cannot be read now, OSError (never "none": Move now is
    offered and allowed only on what was read)."""
    if strict:
        summary = read_json_now(Path(output_dir) / ".crator" / "run.json")
        if summary is UNREAD:
            raise PermissionError(f"{Path(output_dir).name}: its record cannot be read just now")
        text = str((summary or {}).get("inputDir") or "")
        scans = Path(text) if text else None
    else:
        scans = batch_scans_folder(output_dir)
    if scans is None:
        return None
    own = path_text_key(output_dir)
    others = [str(line.get("batch")) for line in registry_lines(scans, strict=strict) if line.get("batch") and path_text_key(str(line.get("batch"))) != own]
    if not others:
        return None
    rows = []
    for number, row in enumerate(record_rows(output_dir, strict=strict)):
        rows.append(row)
        if number >= sample:
            break
    for batch in dict.fromkeys(others):
        where = locations(batch)
        for path, _rel, scan in rows:
            place = where.planned_place(path)
            if place is not None and _stat_pair(place) == _pair(scan) and not os.path.exists(path):
                return Path(batch).name
        if strict and where.plan_unread:
            raise PermissionError(f"{Path(batch).name}: the plan of its move cannot be read just now")
    return None
