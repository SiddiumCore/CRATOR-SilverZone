"""Narrowly identify filesystem metadata created by macOS.

The predicates in this module intentionally do not reject every dot-prefixed
name.  Users can legitimately keep images in hidden folders or give an image a
hidden name, so only known macOS metadata names are ignored.
"""

from __future__ import annotations


_MACOS_SYSTEM_DIRECTORY_NAMES = frozenset(
    name.casefold()
    for name in (
        ".AppleDB",
        ".AppleDesktop",
        ".AppleDouble",
        ".DocumentRevisions-V100",
        ".MobileBackups",
        ".Spotlight-V100",
        ".TemporaryItems",
        ".Trash",
        ".Trashes",
        ".fseventsd",
        ".vol",
        "__MACOSX",
    )
)

_MACOS_METADATA_FILE_NAMES = frozenset(
    name.casefold()
    for name in (
        ".DS_Store",
        ".VolumeIcon.icns",
        ".com.apple.timemachine.donotpresent",
        ".metadata_never_index",
        ".metadata_never_index_unless_rootfs",
        "Icon\r",
    )
)


def is_macos_metadata_file_name(name: str) -> bool:
    """Return whether *name* is Finder metadata or an AppleDouble sidecar."""

    return name.casefold() in _MACOS_METADATA_FILE_NAMES or name.startswith("._")


def is_macos_system_directory_name(name: str) -> bool:
    """Return whether *name* is a known macOS-managed metadata directory."""

    return name.casefold() in _MACOS_SYSTEM_DIRECTORY_NAMES
