"""Where a batch's result files are (SilverZone; owner, 11 November 2026).

A batch processed since 11 November 2026 keeps one folder per file type in the output folder, shared by every
batch, so the CSV folder lists every batch (named after its bundles, ``src/generic/bundles.py``) done there:

    <output folder>/CSV/<batch>.csv
    <output folder>/Excel/<batch>.xlsx
    <output folder>/Access/<batch>.mdb
    <output folder>/Compressed Files/<bundle folder>/...   JPG copies of the scans (when chosen)
    <output folder>/Batches/<batch>/                         the batch's record: what the Results screen opens

Its record says so (``run.json`` ``"resultFiles": "shared"``). Every other batch (an older one, or one processed
by an older CRATOR) keeps its result files beside its record, ``<batch folder>/<batch folder name>.csv``, and is
read and written as before. The batch's name is its record folder's name in both cases (``export.result_stem``).

The Access database is a Jet 4 ``.mdb`` (Access 2002-2003) since 23 November 2026 (owner: "Our ERP wants mdb file for
Access and not accdb"). Its kind keeps the name ``accdb`` everywhere inside CRATOR (saved settings, the screens' calls);
only the file is ``.mdb``. A batch written before has an ``.accdb``: it is listed, opened and counted as the batch's Access
file until the batch's files are written again, which write the ``.mdb`` and remove that ``.accdb`` (``finish``).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SHARED = "shared"
BATCHES_FOLDER = "Batches"
COMPRESSED_FOLDER = "Compressed Files"
# The folder of each file type, in the output folder.
TYPE_FOLDERS = {"csv": "CSV", "xlsx": "Excel", "accdb": "Access"}
RESULT_KINDS = ("csv", "xlsx", "accdb")
# The extension each kind is written with: the Access kind is a Jet 4 ``.mdb`` (owner's ERP, 23 November 2026).
SUFFIXES = {"csv": ".csv", "xlsx": ".xlsx", "accdb": ".mdb"}
# The Access file of a batch written before 23 November 2026: listed, opened and replaced as the batch's own.
OLD_ACCESS_SUFFIX = ".accdb"


def is_shared(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> bool:
    """Whether the batch in ``output_dir`` (its record folder) keeps its files in the shared type folders."""
    if summary is None:
        from src.generic.runstore import read_summary

        try:
            summary = read_summary(Path(output_dir))
        except Exception:
            summary = {}
    return (summary or {}).get("resultFiles") == SHARED


def output_root(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> Path:
    """The folder holding the batch's files: the output folder for a shared batch, else its own folder."""
    output_dir = Path(output_dir)
    return output_dir.parent.parent if is_shared(output_dir, summary) else output_dir


def result_dir(output_dir: Path, kind: str, summary: Optional[Dict[str, Any]] = None) -> Path:
    """The folder the batch's ``kind`` files go to (``csv``, ``xlsx`` or ``accdb``)."""
    output_dir = Path(output_dir)
    if not is_shared(output_dir, summary):
        return output_dir
    return output_dir.parent.parent / TYPE_FOLDERS[str(kind).lower()]


def result_count(summary: Optional[Dict[str, Any]]) -> Optional[int]:
    """The total of sheets a shared batch's result files carry in their names (``run.json resultCount``; a record of
    the first builds of 14 November 2026 kept the whole name, ``resultName`` "E2_1928": its number is taken)."""
    summary = summary or {}
    count = summary.get("resultCount")
    if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        return count
    name = str(summary.get("resultName") or "")
    head, _, tail = name.rpartition("_")
    return int(tail) if head and tail.isdigit() else None


def result_name(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> str:
    """The name of the batch's result files: ``<this record folder's name>_<total sheets>`` for a shared batch
    processed since 14 November 2026 (owner: "a suffix of total sheets ... like E2_1928"), else the batch's name. Only
    the count is in the record: a batch folder copied or renamed in Explorer ("E2 - Copy") writes files of its own
    name, never the original batch's."""
    from src.generic.export import result_stem

    if summary is None:
        from src.generic.runstore import read_summary

        try:
            summary = read_summary(Path(output_dir))
        except Exception:
            summary = {}
    count = result_count(summary)
    if count is not None and is_shared(output_dir, summary):
        return name_with_total(result_stem(output_dir), count)
    return result_stem(output_dir)


def name_with_total(name: str, total: int) -> str:
    """``E2`` and 1,928 sheets -> ``E2_1928`` (a kept copy: ``E2 (2)_12``)."""
    return f"{name}_{int(total)}"


def suffix(kind: str) -> str:
    """The extension the batch's ``kind`` file is written with (``accdb`` -> ``.mdb``)."""
    return SUFFIXES[str(kind).lower()]


def result_path(output_dir: Path, kind: str, summary: Optional[Dict[str, Any]] = None) -> Path:
    """The batch's result file of ``kind``: ``CSV/<batch>_<total>.csv`` (shared) or ``<batch folder>/<batch>.csv``;
    the Access kind is ``Access/<batch>_<total>.mdb``."""
    return result_dir(output_dir, kind, summary) / f"{result_name(output_dir, summary)}{suffix(kind)}"


def old_access_path(access_path: Path) -> Path:
    """The ``.accdb`` an earlier CRATOR wrote where the batch's ``.mdb`` goes now (same folder, same name)."""
    return Path(access_path).with_suffix(OLD_ACCESS_SUFFIX)


def result_paths(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> Dict[str, Path]:
    """Where each of the batch's result files is (whether or not it exists)."""
    if summary is None:
        from src.generic.runstore import read_summary

        try:
            found = read_summary(Path(output_dir))
        except Exception:
            found = {}
        shared = is_shared(output_dir, found)
        summary = {"resultFiles": SHARED, "resultCount": result_count(found)} if shared else {}
    return {kind: result_path(output_dir, kind, summary) for kind in RESULT_KINDS}


def existing_result_paths(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> Dict[str, Path]:
    """The batch's result files that exist now, by kind. The Access kind: its ``.mdb``, else the ``.accdb`` of the
    same name an earlier CRATOR wrote (a batch not written again since 23 November 2026)."""
    found: Dict[str, Path] = {}
    for kind, path in result_paths(output_dir, summary).items():
        if path.is_file():
            found[kind] = path
        elif kind == "accdb" and old_access_path(path).is_file():
            found[kind] = old_access_path(path)
    return found


def present_kinds(output_dir: Path, summary: Optional[Dict[str, Any]] = None, exclude: Iterable[str] = ()) -> List[str]:
    """The result file types the batch has now (``csv``, ``xlsx``, ``accdb``: its ``.mdb`` or an older ``.accdb``),
    less ``exclude``."""
    skip = {str(kind).lower() for kind in exclude}
    return [kind for kind in existing_result_paths(output_dir, summary) if kind not in skip]


# ------------------------------------------------------------------ a new batch in an output folder


def batch_folder(root: Path, name: str) -> Path:
    """The record folder of the batch ``name`` in the output folder ``root``."""
    return Path(root) / BATCHES_FOLDER / name


def shared_paths(root: Path, name: str) -> Dict[str, Path]:
    """The result files a shared batch ``name`` gets in ``root``."""
    return {kind: Path(root) / TYPE_FOLDERS[kind] / f"{name}{SUFFIXES[kind]}" for kind in RESULT_KINDS}


def batch_files(root: Path, name: str) -> List[Path]:
    """The result files the batch ``name`` has in the output folder ``root``, whatever its count of sheets:
    ``CSV/<name>.csv`` (before 14 November 2026) or ``CSV/<name>_<count>.csv``, the same in Excel and Access (``.mdb``,
    or the ``.accdb`` of before 23 November 2026), and the Access warning beside them. ``E2`` never takes
    ``E2 (2)_12`` or ``E2_M3_500`` for its own."""
    import re

    pattern = re.compile(rf"^{re.escape(name)}(?:_\d+)?(?:\.(?:csv|xlsx|mdb|accdb)|_ACCESS_EXPORT_WARNING\.txt)$", re.IGNORECASE)
    found: List[Path] = []
    for folder in dict.fromkeys(TYPE_FOLDERS.values()):
        try:
            entries = list(os.scandir(Path(root) / folder))
        except OSError:
            continue
        found.extend(Path(entry.path) for entry in entries if pattern.match(entry.name) and entry.is_file())
    return sorted(found)


def record_names(output_dir: Path) -> List[str]:
    """The result files the batch's record itself names (case-folded file names): ``E2_1928.csv``, ``.xlsx``,
    ``.mdb`` (and the ``.accdb`` CRATOR wrote under that name before 23 November 2026) and the Access warning for a
    record with a count, the plain ``E2.*`` for one without; none without a record. Replace removes these and nothing
    else (owner's own ``E2_1.csv`` beside them stays)."""
    from src.generic.runstore import read_summary

    run = Path(output_dir) / ".crator" / "run.json"
    if not run.is_file():
        return []
    try:
        summary = read_summary(Path(output_dir))
    except Exception:
        return []
    stem = result_name(Path(output_dir), dict(summary, resultFiles=SHARED))
    return [name.casefold() for name in (*(f"{stem}{SUFFIXES[kind]}" for kind in RESULT_KINDS), f"{stem}{OLD_ACCESS_SUFFIX}",
                                         f"{stem}_ACCESS_EXPORT_WARNING.txt")]


def batch_taken(root: Path, name: str) -> bool:
    """Whether ``root`` already has the batch ``name``: its record folder, or a file named as its result files are
    (``E2.csv``, ``E2_<n>.csv``, in CSV, Excel or Access; also one the owner saved himself, so CRATOR asks before
    using the name). Replace then removes only the files the replaced record named (``record_names``); others are left
    where they are and named on screen."""
    if batch_folder(root, name).exists():
        return True
    return bool(batch_files(root, name))


def free_batch_name(root: Path, name: str) -> str:
    """``name``, or ``name (2)``, ``name (3)``...: the first that no record folder or result file has yet."""
    candidate, counter = name, 2
    while batch_taken(root, candidate):
        candidate = f"{name} ({counter})"
        counter += 1
    return candidate


def same_batch_or_copy(name: str, base: str) -> bool:
    """Whether ``name`` is ``base`` or a copy of it, ``base (2)``... (what a run may be saved as)."""
    if name == base:
        return True
    if not name.startswith(base + " (") or not name.endswith(")"):
        return False
    number = name[len(base) + 2:-1]
    return number.isdigit() and not number.startswith("0") and int(number) >= 2


def compressed_folder(root: Path) -> Path:
    return Path(root) / COMPRESSED_FOLDER


def _same_or_inside(path: Path, parent: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except (ValueError, OSError):
        return False


def copies_folder_problem(copies: Any, scans: Optional[Path] = None, output_root: Optional[Path] = None,
                          moved_to: Iterable[Optional[Path]] = ()) -> Optional[str]:
    """Why ``copies`` cannot hold the JPG copies of ``scans`` (the Process screen's "Save JPG copies in", ADR-067), or
    None. The chosen folder holds the bundle folders directly (``<copies>\\EBDL002\\...``), as ``Compressed Files`` does.
    Refused: not a full path; the scans folder, a folder inside it or a folder it is in (the copies would be read as
    scans next time, or the scans copied into themselves); one of CRATOR's own folders or a folder inside one (a
    batch's record, the Batches, CSV, Excel or Access folder of an output folder); the output folder itself (it holds
    the result folders); a Processed_files or Error_files folder, or a folder inside one (``moved_to``: the folders
    the scans are moved to; a moved scan and its copy would have the same name in the same place). A ``Compressed
    Files`` folder, of this output folder or another, is a good place."""
    text = str(copies or "").strip()
    if not text:
        return "Choose a folder for the JPG copies."
    folder = Path(text).expanduser()
    if not folder.is_absolute():
        return "Choose a full folder path for the JPG copies (for example D:\\JPG copies)."
    if scans is not None:
        if _same_or_inside(folder, scans):
            return ("The JPG copies cannot be saved in the scanned sheets folder or a folder inside it: they would be read "
                    "as scans next time. Choose another folder.")
        if _same_or_inside(scans, folder):
            return f"The scanned sheets folder is inside \u201c{folder.name or folder}\u201d: choose a folder for the JPG copies outside it."
    if output_root is not None and Path(output_root).is_absolute():
        try:
            same_root = Path(output_root).resolve() == folder.resolve()
        except OSError:
            same_root = False
        if same_root:
            return (f"\u201c{folder.name or folder}\u201d is the output folder: it holds the CSV, Excel, Access and Batches "
                    "folders. Choose a folder inside it, such as Compressed Files, or another folder.")
    for kept in moved_to:
        if kept is not None and _same_or_inside(folder, Path(kept)):
            return (f"\u201c{Path(kept).name}\u201d is where the scans are moved after reading: choose another folder for "
                    "the JPG copies.")
    for part in reversed([folder, *folder.parents]):
        name = part.name
        if not name or part.parent == part:
            continue
        lowered = name.lower()
        if lowered.startswith(".crator"):
            return f"\u201c{name}\u201d is CRATOR's own record of a batch: choose another folder for the JPG copies."
        if lowered in ("processed_files", "error_files"):
            return f"\u201c{name}\u201d is where scans are moved after reading: choose another folder for the JPG copies."
        if lowered in MADE_FOLDERS and lowered != COMPRESSED_FOLDER.lower() and (part.parent / BATCHES_FOLDER).is_dir():
            return f"\u201c{name}\u201d is a folder CRATOR makes for the result files: choose another folder for the JPG copies."
    return None


# The folders CRATOR makes inside an output folder (lower case: Windows names ignore case).
MADE_FOLDERS = {name.lower() for name in (BATCHES_FOLDER, COMPRESSED_FOLDER, *TYPE_FOLDERS.values())}


def output_folder_problem(root: Path) -> Optional[str]:
    """Why ``root`` cannot be an output folder, or None. It cannot be one of CRATOR's own folders: a batch's record
    (``.crator``) or its backup (``.crator.prev``, ``.crator.new``), or the Batches, CSV, Excel, Access or Compressed
    Files folder of an output folder, nor a folder inside them. (Owner, 11 November 2026: the folder window returned
    ``Output\\.crator.prev``, highlighted in its list, and the batch went into it.) The outermost such folder is named,
    with the folder to choose instead."""
    root = Path(root)
    for folder in reversed([root, *root.parents]):
        name = folder.name
        if not name or folder.parent == folder:
            continue
        above = folder.parent.name or str(folder.parent)
        if name.lower().startswith(".crator"):
            return (f"\u201c{name}\u201d is CRATOR's own record of a batch (or its backup), not an output folder. "
                    f"Choose the folder above it, \u201c{above}\u201d.")
        if name.lower() in MADE_FOLDERS and (folder.parent / BATCHES_FOLDER).is_dir():
            return (f"\u201c{name}\u201d is a folder CRATOR makes inside the output folder. "
                    f"Choose the folder above it, \u201c{above}\u201d.")
    return None


def normcase(path: Path) -> str:
    return os.path.normcase(str(Path(path).resolve()))
