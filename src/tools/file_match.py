from pathlib import Path
from typing import Any, Dict, List

from src.utils.macos_metadata import (
    is_macos_metadata_file_name,
    is_macos_system_directory_name,
)


IMAGE_JPG_EXTENSIONS = {".jpg", ".jpeg"}
IMAGE_TIF_EXTENSIONS = {".tif", ".tiff"}


def analyze_folder_file_match(directory: Path) -> Dict[str, Any]:
    directory = Path(directory)
    if not directory.exists() or not directory.is_dir():
        raise ValueError(f"Input folder does not exist: {directory}")

    subfolders = sorted(
        [
            path
            for path in directory.iterdir()
            if path.is_dir() and not is_macos_system_directory_name(path.name)
        ],
        key=lambda path: (path.name.casefold(), path.name),
    )
    mismatches: List[Dict[str, Any]] = []
    nested_folders: List[Dict[str, Any]] = []
    folders_with_tif: List[Dict[str, Any]] = []
    folder_rows: List[Dict[str, Any]] = []
    permission_errors: List[str] = []
    total_tif = 0
    total_jpg = 0
    total_files = 0

    for subfolder in subfolders:
        prefix = subfolder.name[:7]
        mismatch_count = 0
        tif_count = 0
        jpg_count = 0
        nested_names: List[str] = []

        try:
            children = sorted(
                subfolder.iterdir(),
                key=lambda path: (path.name.casefold(), path.name),
            )
        except PermissionError:
            permission_errors.append(str(subfolder))
            continue

        for child in children:
            if child.is_dir():
                if not is_macos_system_directory_name(child.name):
                    nested_names.append(child.name)
                continue
            if not child.is_file():
                continue
            if is_macos_metadata_file_name(child.name):
                continue

            total_files += 1
            if not child.name.startswith(prefix):
                mismatch_count += 1

            suffix = child.suffix.lower()
            if suffix in IMAGE_TIF_EXTENSIONS:
                tif_count += 1
            elif suffix in IMAGE_JPG_EXTENSIONS:
                jpg_count += 1

        total_tif += tif_count
        total_jpg += jpg_count

        if mismatch_count > 0:
            mismatches.append(
                {
                    "folder": subfolder.name,
                    "mismatchCount": mismatch_count,
                    "expectedPrefix": prefix,
                }
            )
        if nested_names:
            nested_folders.append({"folder": subfolder.name, "nestedFolders": nested_names})
        if tif_count > 0:
            folders_with_tif.append(
                {"folder": subfolder.name, "tifCount": tif_count, "jpgCount": jpg_count}
            )

        folder_rows.append(
            {
                "folder": subfolder.name,
                "expectedPrefix": prefix,
                "mismatchCount": mismatch_count,
                "nestedCount": len(nested_names),
                "tifCount": tif_count,
                "jpgCount": jpg_count,
            }
        )

    ok = bool(subfolders) and not mismatches and not nested_folders and not permission_errors
    if not subfolders:
        remark = "No subfolders were found in the selected folder."
    elif ok:
        remark = "All folder and file names look good."
    else:
        remark = "Needs attention."
    return {
        "ok": ok,
        "remark": remark,
        "inputPath": str(directory),
        "folderCount": len(subfolders),
        "fileCount": total_files,
        "totalTif": total_tif,
        "totalJpg": total_jpg,
        "mismatches": mismatches,
        "nestedFolders": nested_folders,
        "foldersWithTif": folders_with_tif,
        "folderRows": folder_rows,
        "permissionErrors": permission_errors,
    }
