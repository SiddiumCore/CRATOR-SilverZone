"""Where a processed sheet's scan is now (SilverZone; owner, 14 November 2026; ADR-057).

After a run, CRATOR moves the scans it read out of the scans folder: the sheets it read to ``Processed_files``, the
sheets it could not read to ``Error_files`` (``src/generic/scan_moves.py``). The batch's record is never rewritten:
``sheets.jsonl`` keeps each sheet's original place (``path``, ``rel``, ``file``, ``folder``), which stays its key in
the handwriting rows, the checkpoints and the Google-batch manifests, and is what the result files' File Path and
Folder columns show (owner's decision). The move keeps its own record in ``<batch>/.crator/moves/`` (the plan, written
before anything moves, and an append-only progress file), and this module answers, from it, where each scan is now.

Every code path that OPENS a scan of a processed batch asks ``Locations.path``; code that compares a scan with the
one that was read asks ``Locations.fingerprint``. Nothing that writes result files may import this module (a test
checks it), so the new place can never reach the File Path column.

Light on purpose (standard library only): ``runner.discover_sheets`` imports ``skip_dir`` from here.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, Tuple, Union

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


class Locations:
    """Where each scan of one batch is now. Without a move plan every sheet is where it was read."""

    def __init__(self, output_dir: PathLike) -> None:
        self.folder = moves_folder(output_dir)
        self._lock = threading.Lock()
        self._plan_stamp: Optional[Tuple[int, int]] = None
        self._roots: Dict[str, Path] = {}
        # exact path text and its key -> plan index; plan index -> [original, kind, relative place, scan, copied fp]
        self._by_text: Dict[str, int] = {}
        self._by_key: Dict[str, int] = {}
        self._entries: Dict[int, list] = {}
        self._progress_read = 0
        self._progress_identity: Optional[Tuple[int, int]] = None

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
        if self._entries:
            self._load_progress()

    def _load_plan(self, plan: Path, stamp: Optional[Tuple[int, int]]) -> None:
        self._plan_stamp = stamp
        self._roots, self._by_text, self._by_key, self._entries = {}, {}, {}, {}
        self._progress_read, self._progress_identity = 0, None
        if stamp is None:
            return
        try:
            with plan.open("r", encoding="utf-8") as handle:
                header = json.loads(handle.readline() or "{}")
                self._roots = {kind: Path(root) for kind, root in (header.get("roots") or {}).items()}
                for line in handle:
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    if "r" not in item or "p" not in item:
                        continue  # a sheet kept where it is from the start
                    index = int(item["i"])
                    self._entries[index] = [str(item["p"]), str(item["k"]), str(item["r"]), str(item.get("s") or ""), None]
                    self._by_text[str(item["p"])] = index
                    self._by_key[path_text_key(item["p"])] = index
        except (OSError, ValueError):
            self._entries = {}

    def _load_progress(self) -> None:
        """Read what was added to the progress file since the last look (renamed places, copied fingerprints)."""
        path = self.folder / PROGRESS_FILE
        try:
            stat = path.stat()
        except OSError:
            return
        identity = (getattr(stat, "st_ino", 0), stat.st_ctime_ns)
        if identity != self._progress_identity or stat.st_size < self._progress_read:
            self._progress_identity, self._progress_read = identity, 0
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
            entry = self._entries.get(item.get("i")) if "i" in item else None
            if entry is None:
                continue
            if item.get("s") == "renamed" and item.get("r"):
                entry[2] = str(item["r"])
            elif item.get("s") == "copied" and item.get("f"):
                entry[4] = str(item["f"])
        self._progress_read += end

    def _entry(self, sheet: Any) -> Optional[list]:
        if isinstance(sheet, dict):
            text = str(sheet.get("path") or "")
        else:
            text = os.fspath(sheet) if sheet is not None else ""
        with self._lock:
            self._refresh()
            if not self._entries:
                return None
            index = self._by_text.get(text)
            if index is None:
                index = self._by_key.get(path_text_key(text)) if text else None
            return list(self._entries[index]) if index is not None else None

    def _target(self, entry: list) -> Path:
        return self._roots.get(entry[1], Path(entry[0]).parent) / Path(*entry[2].split("/"))

    # ----------------------------------------------------------------- answers

    def has_moves(self) -> bool:
        with self._lock:
            self._refresh()
            return bool(self._entries)

    def path(self, sheet: Any) -> Path:
        """Where the scan of ``sheet`` (a record row or its ``path``) is now: its new place once moved, else where
        it was read. Safe while a move runs: the new place, the old one, then the new one again (a rename between
        the first two looks is seen by the third)."""
        original = Path(str(sheet.get("path") or "")) if isinstance(sheet, dict) else Path(os.fspath(sheet))
        entry = self._entry(sheet)
        if entry is None:
            return original
        target = self._target(entry)
        if target.exists():
            return target
        if original.exists():
            return original
        return target if target.exists() else original

    def fingerprint(self, sheet: Any) -> str:
        """The scan's fingerprint as the run would see it: a copy on another drive (which can keep coarser times)
        answers the fingerprint the scan had when it was read, while its file is the checked copy."""
        entry = self._entry(sheet)
        current = self.path(sheet)
        found = scan_fingerprint(current)
        if entry is not None and entry[4] and found == entry[4] and current == self._target(entry):
            return entry[3] or found
        return found

    def moved_to(self, sheet: Any) -> Optional[Path]:
        """The planned new place of a sheet, or None when it is not to move."""
        entry = self._entry(sheet)
        return self._target(entry) if entry is not None else None


_CACHE: Dict[str, Locations] = {}
_CACHE_LOCK = threading.Lock()


def locations(output_dir: PathLike) -> Locations:
    """The batch's ``Locations`` (one per batch and process; it reloads itself when the move record changes)."""
    key = path_text_key(os.path.abspath(os.fspath(output_dir)))
    with _CACHE_LOCK:
        found = _CACHE.get(key)
        if found is None:
            found = _CACHE[key] = Locations(output_dir)
            while len(_CACHE) > 16:
                _CACHE.pop(next(iter(_CACHE)))
        return found


def current_path(output_dir: PathLike, sheet: Any) -> Path:
    return locations(output_dir).path(sheet)


def read_scan(output_dir: PathLike, sheet: Any, flags: Optional[int] = None):
    """``cv2.imread`` of the scan where it is now, looked up again once if it moved between the look and the open
    (None when it cannot be read)."""
    import cv2

    flags = cv2.IMREAD_COLOR if flags is None else flags
    where = locations(output_dir)
    image = None
    for _attempt in range(2):
        image = cv2.imread(str(where.path(sheet)), flags)
        if image is not None:
            break
    return image


def moved_scans_found(output_dir: PathLike, sample: int = 40) -> bool:
    """Whether scans the batch's move planned can be found where they are now (up to ``sample`` of them, spread over
    the plan): with the scans folder gone, the check before reading a processed batch's handwriting again. No row of
    the record is read (the plan is, once per process and change: about a second for 1 lakh sheets)."""
    where = locations(output_dir)
    with where._lock:
        where._refresh()
        originals = [entry[0] for entry in where._entries.values()]
    if not originals:
        return False
    step = max(1, len(originals) // max(1, sample))
    return any(where.path(text).is_file() for text in originals[::step][:sample + 1])
