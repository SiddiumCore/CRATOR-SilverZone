"""The sheets of a scans folder, listed once per run (ADR-056).

``list_sheets`` is the one listing every reader of a scans folder uses (``runner.discover_sheets`` returns it): the same
sheets in the same order as before, without opening every file. The listing used to resolve the full path of each file
(``Path.resolve()``: about 160-200 microseconds a sheet, 22 seconds for 1,09,080 sheets, measured 14 November 2026) only
to compare it with the template's excluded files, which are hardly ever in a scans folder; now a file is resolved only
when its name is the name of an excluded file, the one way it can be one of them.

The agent lists a scans folder once when a run starts and hands the list to the bubble reader, the handwriting reader and
the JPG copies (``write_sheet_list`` / ``read_sheet_list``; ``main.py --sheetList``), instead of each listing it again.

``skip_dir(path) -> bool`` leaves a folder (and everything in it) out of every listing: where earlier runs put the scans
they read (Processed_files / Error_files, ADR-057). Without it, every folder is listed, as before.

``top_level`` is the quick look the batch's name needs (its bundle folders and any sheet lying directly in the scans
folder): one listing of one folder, so the Process screen names the batch at once, whatever the number of sheets.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Optional, Sequence, Tuple

from src.utils.macos_metadata import is_macos_metadata_file_name, is_macos_system_directory_name

# The scan types a run reads (runner.IMAGE_SUFFIXES; tests/test_sheet_list.py keeps the two equal).
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
RUN_DIR_NAME = ".crator"  # a batch's record (runner.RUN_DIR_NAME): never listed
MARKER_NAME = "omr_marker.jpg"  # the marker picture a scans folder may hold: never a sheet

SkipDir = Callable[[Path], bool]


class ListingStopped(Exception):
    """The listing was stopped (``stop()`` answered True): nothing was decided."""


def suffix_of(name: str) -> str:
    """A file name's extension exactly as ``Path(name).suffix`` gives it (the last dot, not a leading one)."""
    index = name.rfind(".")
    return name[index:] if 0 < index < len(name) - 1 else ""


def is_sheet_name(name: str) -> bool:
    """Whether a file of this name is read as a sheet (before the template's excluded files)."""
    if is_macos_metadata_file_name(name) or name.lower() == MARKER_NAME:
        return False
    return suffix_of(name).lower() in IMAGE_SUFFIXES


def listed_folder(name: str, path: Path, skip_dir: Optional[SkipDir]) -> bool:
    """Whether a folder inside the scans folder is listed: not macOS metadata, not a batch's record, not skipped."""
    if is_macos_system_directory_name(name) or name.startswith(RUN_DIR_NAME):
        return False
    return not (skip_dir is not None and skip_dir(path))


class _Excluded:
    """The template's excluded files, resolved once; a sheet is resolved only when its name is one of theirs."""

    def __init__(self, exclude: Iterable[object]) -> None:
        self.paths = {os.path.normcase(str(Path(item).resolve())) for item in exclude}
        self.names = {os.path.normcase(os.path.basename(path)) for path in self.paths}

    def __contains__(self, path: Path) -> bool:
        if not self.names or os.path.normcase(path.name) not in self.names:
            return False
        return os.path.normcase(str(path.resolve())) in self.paths


def list_sheets(
    input_dir: object,
    exclude: Sequence[object] = (),
    skip_dir: Optional[SkipDir] = None,
    progress: Optional[Callable[[int], None]] = None,
    stop: Optional[Callable[[], bool]] = None,
) -> List[Path]:
    """Every sheet under ``input_dir``: image files (``IMAGE_SUFFIXES``, any case) in it and its folders, without macOS
    metadata, ``omr_marker.jpg``, a batch's record folders (``.crator...``), the folders ``skip_dir`` skips and the
    template's ``exclude``d files; sorted by their place in the folder, ignoring case.

    ``progress(found)`` is told the number found so far after each folder; ``stop()`` is asked after each folder and
    ends the listing with ``ListingStopped`` when it answers True."""
    input_dir = Path(input_dir)
    base = str(input_dir)
    excluded = _Excluded(exclude)
    found: List[Tuple[Tuple[str, ...], Path]] = []
    for root, directories, files in os.walk(input_dir):
        if stop is not None and stop():
            raise ListingStopped()
        here = Path(root)
        child = getattr(here, "_make_child_relpath", None) or here.joinpath  # as Path.iterdir makes them
        directories[:] = sorted(name for name in directories if listed_folder(name, here / name, skip_dir))
        relative = tuple(part.lower() for part in root[len(base):].split(os.sep) if part)
        for name in sorted(files):
            if not is_sheet_name(name):
                continue
            path = child(name)
            if path in excluded:
                continue
            found.append((relative + (name.lower(),), path))
        if progress is not None:
            progress(len(found))
    found.sort(key=lambda item: item[0])
    return [path for _key, path in found]


def folder_entries(folder: object, skip_dir: Optional[SkipDir] = None, stop: Optional[Callable[[], bool]] = None) -> List[Tuple[str, bool]]:
    """What ``list_sheets`` takes from one folder, in its order: ``(name, is a folder)`` of its sheets and the folders it
    goes into. One listing; empty when the folder cannot be read. ``ListingStopped`` when ``stop()`` answers True."""
    here = Path(folder)
    found: List[Tuple[str, bool]] = []
    try:
        with os.scandir(here) as entries:
            for number, entry in enumerate(entries):
                if stop is not None and number % 500 == 0 and stop():
                    raise ListingStopped()
                try:
                    is_dir = entry.is_dir()
                    linked = is_dir and entry.is_symlink()
                except OSError:
                    continue
                if is_dir:
                    if not linked and listed_folder(entry.name, here / entry.name, skip_dir):
                        found.append((entry.name, True))
                elif is_sheet_name(entry.name):
                    found.append((entry.name, False))
    except OSError:
        return []
    return sorted(found, key=lambda item: (item[0].lower(), item[0]))


def sheets_in_order(
    input_dir: object,
    exclude: Sequence[object] = (),
    skip_dir: Optional[SkipDir] = None,
    stop: Optional[Callable[[], bool]] = None,
    entries: Optional[Sequence[Tuple[str, bool]]] = None,
) -> Iterator[Path]:
    """The sheets of ``list_sheets``, in its order, one at a time: a folder is listed only when its turn comes, so the
    first sheets of a big (or slow) scans folder are known without listing all of it. ``entries``: what is in
    ``input_dir`` (``folder_entries``), when that is known already."""
    here = Path(input_dir)
    excluded = exclude if isinstance(exclude, _Excluded) else _Excluded(exclude)
    for name, is_dir in folder_entries(here, skip_dir, stop) if entries is None else entries:
        if is_dir:
            yield from sheets_in_order(here / name, excluded, skip_dir, stop)  # type: ignore[arg-type]
        elif here / name not in excluded:
            yield here / name


def changed(path: object) -> Optional[int]:
    """When a file, or the list of what is in a folder, was last changed; None when it is not there."""
    try:
        return os.stat(path).st_mtime_ns  # type: ignore[arg-type]
    except OSError:
        return None


def has_sheet(folder: object, skip_dir: Optional[SkipDir] = None) -> bool:
    """Whether ``list_sheets(folder)`` would find at least one sheet (before excluded files): the look ends at the first
    one, so it costs one folder listing when the folder holds sheets."""
    pending = [Path(folder)]
    while pending:
        current = pending.pop(0)
        folders = []
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)  # os.walk does not go into a linked folder either
                    except OSError:
                        continue
                    if is_dir:
                        folders.append(entry.name)
                    elif is_sheet_name(entry.name):
                        return True
        except OSError:
            continue  # a folder this account cannot read is left out, as os.walk (list_sheets) leaves it out
        pending.extend(current / name for name in sorted(folders) if listed_folder(name, current / name, skip_dir))
    return False


def drop_excluded(sheets: Iterable[Path], exclude: Sequence[object] = ()) -> List[Path]:
    """``sheets`` without the template's excluded files (a list made before the template was known)."""
    excluded = _Excluded(exclude)
    return [path for path in (item if isinstance(item, Path) else Path(item) for item in sheets) if path not in excluded]


def top_level(input_dir: object, skip_dir: Optional[SkipDir] = None) -> Tuple[List[str], int]:
    """``(folders, loose)``: the folders directly in ``input_dir`` that are listed (sorted as ``list_sheets`` walks
    them) and the number of sheets lying directly in it. One listing of one folder. ``OSError`` when ``input_dir``
    itself cannot be read (a folder in it that cannot be read is named here and left out by ``has_sheet``)."""
    input_dir = Path(input_dir)
    folders: List[str] = []
    loose = 0
    with os.scandir(input_dir) as entries:
        for entry in entries:
            try:
                is_dir = entry.is_dir(follow_symlinks=False)  # os.walk does not go into a linked folder either
            except OSError:
                continue
            if is_dir:
                if listed_folder(entry.name, Path(entry.path), skip_dir):
                    folders.append(entry.name)
            elif is_sheet_name(entry.name):
                loose += 1
    return sorted(folders), loose


# ------------------------------------------------------------------ the list handed to the readers

LIST_HEADER = "# CRATOR sheet list 1"


def write_sheet_list(path: Path, sheets: Sequence[Path]) -> Path:
    """Write the sheets, one full path a line (UTF-8), atomically."""
    path = Path(path)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(LIST_HEADER + "\n")
        for sheet in sheets:
            handle.write(str(sheet) + "\n")
    os.replace(temp, path)
    return path


def read_sheet_list(path: Path) -> List[Path]:
    """The sheets ``write_sheet_list`` wrote, in its order."""
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    if not lines or lines[0] != LIST_HEADER:
        raise ValueError(f"{path} is not a CRATOR sheet list")
    # Each folder's Path is made once and its sheets joined to it: the same Paths as Path(line), made in a tenth of
    # the time (1.3 s for 1,09,080 lines otherwise, on the way to the first sheet).
    folders: dict = {}
    sheets = []
    for line in lines[1:]:
        if not line:
            continue
        folder, _sep, name = line.rpartition(os.sep)
        child = folders.get(folder, False)
        if child is False:
            parent = Path(folder) if folder else None
            # Only a folder written exactly as its Path writes it (C:\Scans, not C: or a\..\b) is joined to.
            usable = parent is not None and bool(parent.root) and str(parent) == folder
            child = folders[folder] = (getattr(parent, "_make_child_relpath", None) or parent.joinpath) if usable else None
        sheets.append(child(name) if child is not None and name else Path(line))
    return sheets
