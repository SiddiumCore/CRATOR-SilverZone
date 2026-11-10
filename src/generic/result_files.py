"""Where a batch's result files are (SilverZone; owner, 11 November 2026).

A batch processed since 11 November 2026 keeps one folder per file type in the output folder, shared by every
batch, so the CSV folder lists every batch (named after its bundles, ``src/generic/bundles.py``) done there:

    <output folder>/CSV/<batch>.csv
    <output folder>/Excel/<batch>.xlsx
    <output folder>/Access/<batch>.accdb
    <output folder>/Compressed Files/<bundle folder>/...   JPG copies of the scans (when chosen)
    <output folder>/Batches/<batch>/                         the batch's record: what the Results screen opens

Its record says so (``run.json`` ``"resultFiles": "shared"``). Every other batch (an older one, or one processed
by an older CRATOR) keeps its result files beside its record, ``<batch folder>/<batch folder name>.csv``, and is
read and written as before. The batch's name is its record folder's name in both cases (``export.result_stem``).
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


def result_path(output_dir: Path, kind: str, summary: Optional[Dict[str, Any]] = None) -> Path:
    """The batch's result file of ``kind``: ``CSV/<batch>.csv`` (shared) or ``<batch folder>/<batch>.csv``."""
    from src.generic.export import result_stem

    return result_dir(output_dir, kind, summary) / f"{result_stem(output_dir)}.{str(kind).lower()}"


def result_paths(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> Dict[str, Path]:
    """Where each of the batch's result files is (whether or not it exists)."""
    if summary is None:
        shared = is_shared(output_dir)
        summary = {"resultFiles": SHARED} if shared else {}
    return {kind: result_path(output_dir, kind, summary) for kind in RESULT_KINDS}


def present_kinds(output_dir: Path, summary: Optional[Dict[str, Any]] = None, exclude: Iterable[str] = ()) -> List[str]:
    """The result file types the batch has now (``csv``, ``xlsx``, ``accdb``), less ``exclude``."""
    skip = {str(kind).lower() for kind in exclude}
    return [kind for kind, path in result_paths(output_dir, summary).items() if kind not in skip and path.is_file()]


# ------------------------------------------------------------------ a new batch in an output folder


def batch_folder(root: Path, name: str) -> Path:
    """The record folder of the batch ``name`` in the output folder ``root``."""
    return Path(root) / BATCHES_FOLDER / name


def shared_paths(root: Path, name: str) -> Dict[str, Path]:
    """The result files a shared batch ``name`` gets in ``root``."""
    return {kind: Path(root) / TYPE_FOLDERS[kind] / f"{name}.{kind}" for kind in RESULT_KINDS}


def batch_taken(root: Path, name: str) -> bool:
    """Whether ``root`` already has the batch ``name``: its record folder or any of its result files."""
    if batch_folder(root, name).exists():
        return True
    return any(path.exists() for path in shared_paths(root, name).values())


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
