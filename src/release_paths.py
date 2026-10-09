"""Windows release path budgets shared by packaging and the updater."""

from pathlib import Path
import zipfile

MAX_PAYLOAD_FILE = 128
MAX_PAYLOAD_DIR = 116
MAX_INSTALL_ROOT = 130
MAX_WINDOWS_FILE = 259
MAX_WINDOWS_DIR = 247
PATH_MESSAGE = (
    "This folder's path is too long to install the update. "
    "Please reinstall CRATOR and keep the folder the installer suggests."
)


def path_length(value) -> int:
    # Win32 and the native launcher's wcslen count UTF-16 code units.
    return len(str(value).encode("utf-16-le")) // 2


def check_target(path: Path, *, directory=False) -> None:
    path = path.absolute()
    limit = MAX_WINDOWS_DIR if directory else MAX_WINDOWS_FILE
    if path_length(path) > limit or any(path_length(parent) > MAX_WINDOWS_DIR for parent in path.parents):
        raise ValueError(PATH_MESSAGE)


def check_root(path: Path) -> None:
    if path_length(path.absolute()) > MAX_INSTALL_ROOT:
        raise ValueError(PATH_MESSAGE)


def audit_zip_paths(archive: Path) -> dict:
    """Include implicit directories: release ZIPs usually contain only file entries."""
    files, directories = set(), set()
    with zipfile.ZipFile(archive) as package:
        for entry in package.infolist():
            name = entry.filename.rstrip("/")
            (directories if entry.is_dir() else files).add(name)
            parts = name.split("/")
            directories.update("/".join(parts[:count]) for count in range(1, len(parts)))
    longest_file = max(files, key=path_length, default="")
    longest_dir = max(directories, key=path_length, default="")
    failures = [f"file ({path_length(name)}): {name}" for name in sorted(files)
                if path_length(name) > MAX_PAYLOAD_FILE]
    failures += [f"directory ({path_length(name)}): {name}" for name in sorted(directories)
                 if path_length(name) > MAX_PAYLOAD_DIR]
    if failures:
        raise ValueError("Release ZIP paths exceed the Windows limits:\n" + "\n".join(failures))
    return {"longestFile": longest_file, "longestFileCharacters": path_length(longest_file),
            "longestDirectory": longest_dir, "longestDirectoryCharacters": path_length(longest_dir)}
