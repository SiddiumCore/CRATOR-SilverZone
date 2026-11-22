import os
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image

from src.utils.macos_metadata import (
    is_macos_metadata_file_name,
    is_macos_system_directory_name,
)


COMPRESSIBLE_EXTENSIONS = {".tif", ".tiff", ".jpg", ".jpeg"}
SKIPPED_FILENAMES = {"omr_marker.jpg"}


CompressionTask = Tuple[str, str]


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _destination_key(path: Path, dest_dir: Path) -> str:
    """Return a portable collision key for a destination path.

    Default macOS and Windows volumes compare names case-insensitively, and
    macOS also treats canonically equivalent Unicode spellings as the same
    name.  ``Path`` equality does neither, so reserve the normalized relative
    name explicitly before compressor workers are launched.
    """

    relative = path.relative_to(dest_dir)
    return unicodedata.normalize("NFC", relative.as_posix()).casefold()


def _reserve_destination_path(
    candidate: Path,
    dest_dir: Path,
    used_destination_keys: set[str],
) -> Path:
    """Reserve a unique destination among tasks in this compressor run."""

    destination = candidate
    destination_key = _destination_key(destination, dest_dir)
    counter = 2
    while destination_key in used_destination_keys:
        destination = candidate.with_name(
            f"{candidate.stem}_{counter}{candidate.suffix}"
        )
        destination_key = _destination_key(destination, dest_dir)
        counter += 1
    used_destination_keys.add(destination_key)
    return destination


def _walk(top: Path, onerror):
    """``os.walk(top)`` (top-down, not into linked folders) giving each folder's files as ``{name: DirEntry}``, so a
    file's kind is known without asking the disk again. Change the yielded folder names to choose and order the
    folders walked next, as with os.walk."""
    try:
        with os.scandir(top) as listing:
            entries = list(listing)
    except OSError as error:
        onerror(error)
        return
    dir_names: List[str] = []
    files: dict = {}
    links = set()
    for entry in entries:
        try:
            is_dir = entry.is_dir()
        except OSError:
            is_dir = False
        if is_dir:
            dir_names.append(entry.name)
            try:
                if entry.is_symlink():
                    links.add(entry.name)
            except OSError:
                pass
        else:
            files[entry.name] = entry
    yield top, dir_names, files
    for name in dir_names:
        if name not in links:
            yield from _walk(top / name, onerror)


def get_compression_tasks(
    source_dir: Path,
    dest_dir: Path,
    scan_errors: Optional[List[str]] = None,
    loose_into: Optional[str] = None,
    under: Optional[str] = None,
    skip_dir=None,
) -> List[CompressionTask]:
    """``(scan, JPG)`` pairs: each TIFF/JPEG under ``source_dir`` keeps its sub-folders under ``dest_dir``.
    SilverZone's Compressed Files (one folder per bundle; ``bundles.copies_layout``): ``under``, every copy goes
    under ``dest_dir/<under>`` (the scans folder is a bundle itself); ``loose_into``, the scans lying directly in
    ``source_dir`` go to ``dest_dir/<loose_into>``. ``skip_dir(path)``: folders left out (src/generic/sheet_list.py).

    The folder is walked once and a file is resolved only when it is a link (ADR-056): resolving every file of
    1,09,080 scans took longer than listing them a hundred times."""
    source_dir = Path(source_dir).resolve()
    dest_dir = Path(dest_dir).resolve()
    tasks: List[CompressionTask] = []
    used_destination_keys: set[str] = set()

    def on_walk_error(error: OSError) -> None:
        if scan_errors is not None:
            scan_errors.append(str(error))

    for root_path, dir_names, entries in _walk(source_dir, on_walk_error):
        kept_dirs = []
        for dir_name in dir_names:
            if is_macos_system_directory_name(dir_name):
                continue
            dir_path = root_path / dir_name
            try:
                resolved_dir = dir_path.resolve()
            except OSError as exc:
                if scan_errors is not None:
                    scan_errors.append(f"{dir_path}: {exc}")
                continue
            if _is_relative_to(resolved_dir, dest_dir):
                continue
            if skip_dir is not None and skip_dir(dir_path):
                continue
            kept_dirs.append(dir_name)
        dir_names[:] = sorted(
            kept_dirs, key=lambda name: (name.casefold(), name)
        )

        for file_name in sorted(
            entries, key=lambda name: (name.casefold(), name)
        ):
            if is_macos_metadata_file_name(file_name):
                continue
            source_file = root_path / file_name
            entry = entries[file_name]
            try:
                linked = entry.is_symlink()
                if linked:
                    source_file = source_file.resolve()
            except OSError as exc:
                if scan_errors is not None:
                    scan_errors.append(f"{source_file}: {exc}")
                continue

            try:
                is_file = source_file.is_file() if linked else entry.is_file(follow_symlinks=False)
            except OSError:
                is_file = False
            if not is_file:
                continue
            if source_file.name.lower() in SKIPPED_FILENAMES:
                continue
            if source_file.suffix.lower() not in COMPRESSIBLE_EXTENSIONS:
                continue
            if _is_relative_to(source_file, dest_dir):
                continue

            try:
                relative_path = source_file.relative_to(source_dir)
            except ValueError:
                if scan_errors is not None:
                    scan_errors.append(f"Skipped file outside input folder: {source_file}")
                continue
            parent = relative_path.parent
            if under:
                parent = Path(under) / parent
            elif loose_into and parent == Path("."):
                parent = Path(loose_into)
            dest_file = _reserve_destination_path(
                dest_dir / parent / f"{source_file.stem}.jpg",
                dest_dir,
                used_destination_keys,
            )
            tasks.append((str(source_file), str(dest_file)))

    return tasks


def compress_image_file(
    source_file: str,
    dest_file: str,
    cancel_event: Optional[threading.Event] = None,
    turn: bool = False,
) -> None:
    """The JPG copy of one scan. ``turn``: the copy of a sheet scanned upside down, turned 180 degrees so it is upright
    (ADR-063; the scan itself is never changed). The copy is written whole under a temporary name and put in place in
    one step (``patient_io.replace_patiently``: tried again while a reader holds the old copy), so a copy made again
    over an earlier one is never seen half written."""
    from src.generic.patient_io import replace_patiently

    source_path = Path(source_file)
    dest_path = Path(dest_file)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = dest_path.with_name(
        f".{dest_path.name}.{uuid.uuid4().hex}.tmp"
    )

    try:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("JPG compression was cancelled")

        with Image.open(source_path) as image:
            dpi = image.info.get("dpi", (200, 200))
            image.thumbnail((1440, 810))
            image = image.convert("RGB")
            if turn:
                image = image.transpose(Image.Transpose.ROTATE_180)
            image.save(
                temp_path,
                "JPEG",
                quality=50,
                dpi=dpi,
                subsampling="4:2:0",
                optimize=True,
            )

        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("JPG compression was cancelled")
        replace_patiently(temp_path, dest_path)
    finally:
        # A failed encoder or a stop arriving while the encoder is running must
        # never expose or retain a partial JPEG.  ``os.replace`` is atomic and
        # removes temp_path on success; this handles every other exit path.
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
