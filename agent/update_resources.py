"""Disk budgets and bounded cleanup of abandoned update work."""

import ctypes
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
import time

from src.licensing.integrity import is_link, payload_files
from src.release_paths import check_root, check_target
from .update_files import InstallationLock, UpdateError, read_pointer, recover_locked

STAGING_PATTERN = re.compile(r"(?:\d+\.\d+\.\d+-[0-9a-f]{32}|s-[0-9a-f]{8})")
INCOMING_PATTERN = re.compile(r"(?:in-|incoming-).+")
# Leave 64 MiB for metadata, filesystem allocation overhead and concurrent small writes.
# This is headroom, not a guarantee against other applications filling the disk later.
SPACE_MARGIN = 64 * 1024 * 1024
STAGING_PATH_MESSAGE = (
    "This update can't be unpacked because CRATOR's data folder path is too long. "
    "Download the new version from the website instead."
)


def existing_parent(path):
    path = Path(path).absolute()
    while not path.exists():
        if path.parent == path:
            raise UpdateError("The update drive is unavailable. Check that the drive is connected and try again.")
        path = path.parent
    return path


def same_volume(first, second):
    return existing_parent(first).stat().st_dev == existing_parent(second).stat().st_dev


def require_space(path, byte_count):
    location = existing_parent(path)
    free = shutil.disk_usage(location).free
    needed = byte_count + SPACE_MARGIN
    if free < needed:
        drive = location.drive or location.anchor
        gb = 1024 ** 3  # Windows Explorer's "GB", so the numbers match what the user sees.
        raise UpdateError(
            f"There isn't enough free space on drive {drive} to install this update. "
            f"It needs about {needed / gb:.1f} GB and {free / gb:.1f} GB is free. "
            "Free up some space and try again."
        )


def preflight_resources(package_root, install_root, asset_size):
    try:
        check_root(install_root)
    except ValueError as exc:
        raise UpdateError(str(exc)) from exc
    try:
        check_root(package_root)
    except ValueError as exc:
        # Reinstalling would not shorten the user's data folder; the website installer still works.
        raise UpdateError(STAGING_PATH_MESSAGE) from exc
    unpacked = 2 * asset_size
    if same_volume(package_root, install_root):
        # ZIP + extraction coexist; during copy only extraction + incoming coexist.
        require_space(package_root, max(asset_size + unpacked, 2 * unpacked))
    else:
        require_space(package_root, asset_size + unpacked)
        require_space(install_root, unpacked)


def check_copy_resources(candidate, incoming):
    total = 0
    try:
        check_root(incoming.parent.parent)
        check_target(incoming, directory=True)
        for source in payload_files(candidate):
            target = incoming / source.relative_to(candidate)
            check_target(target)
            total += source.stat().st_size
        # Include empty directories as well as the implicit parents of files.
        for source in candidate.rglob("*"):
            if source.is_dir():
                check_target(incoming / source.relative_to(candidate), directory=True)
    except ValueError as exc:
        raise UpdateError(str(exc)) from exc
    require_space(incoming.parent, total)


def plain_path(path):
    """Reject any reparse point in the path before resolving or descending into it."""
    path = Path(path).absolute()
    for part in (path, *path.parents):
        try:
            if is_link(part):
                return False
        except FileNotFoundError:
            continue
    return True


def remove_work_directory(path, parent):
    """Delete only an immediate real child, skipping all links and junctions."""
    path, parent = Path(path).absolute(), Path(parent).absolute()
    try:
        if path.parent != parent or not plain_path(path) or not path.is_dir():
            return False
        if path.resolve().parent != parent.resolve():
            return False
    except OSError:
        return False

    def remove(folder):
        if not plain_path(folder):
            return False
        complete = True
        with os.scandir(folder) as entries:
            for entry in entries:
                child = Path(entry.path)
                if is_link(child):
                    complete = False
                elif entry.is_dir(follow_symlinks=False):
                    complete = remove(child) and complete
                else:
                    child.unlink()
        if complete:
            folder.rmdir()
        return complete

    try:
        return remove(path)
    except OSError:
        return False  # Locked files can be retried at the next start/update.


def create_staging(base):
    while True:
        staging = base / ("s-" + secrets.token_hex(4))
        try:
            staging.mkdir(parents=True, exist_ok=False)
            return staging
        except FileExistsError:
            continue


def cleanup_locked(install_root, update_base=None, roaming_base=None):
    """Caller owns InstallationLock, so no live helper/staging can be swept."""
    from src.generic.library import local_data_dir, user_data_dir

    pointer = read_pointer(install_root)
    for base in {Path(update_base or local_data_dir() / "updates"),
                 Path(roaming_base or user_data_dir() / "updates")}:
        try:
            if not plain_path(base) or not base.is_dir():
                continue
            folders = list(base.iterdir())
        except OSError:
            continue
        for path in folders:
            if STAGING_PATTERN.fullmatch(path.name):
                remove_work_directory(path, base)
    versions = install_root / "versions"
    keep = {reference.split("/")[1].casefold() for reference in pointer.values()}
    try:
        folders = list(versions.iterdir()) if plain_path(versions) else []
    except OSError:
        return  # Cleanup is best effort; it must never stop an update or start-up.
    for path in folders:
        if path.name.casefold() not in keep and INCOMING_PATTERN.fullmatch(path.name):
            remove_work_directory(path, versions)


def below_normal_priority():
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentThread.restype = ctypes.c_void_p
        kernel.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
        if not kernel.SetThreadPriority(kernel.GetCurrentThread(), -1):  # THREAD_PRIORITY_BELOW_NORMAL
            raise ctypes.WinError(ctypes.get_last_error())


def start_cleanup(install_root, *, update_base=None, roaming_base=None):
    """One daemon task per agent start; the installation lock never waits."""
    def work():
        started = time.perf_counter()
        lock = None
        try:
            below_normal_priority()
            lock = InstallationLock(install_root)
            recover_locked(install_root)
            cleanup_locked(install_root, update_base, roaming_base)
        except (OSError, UpdateError):
            pass  # Busy/read-only/legacy installs are skipped without affecting startup.
        finally:
            if lock is not None:
                lock.close()
            logging.getLogger(__name__).info("Update cleanup finished in %.3f ms", (time.perf_counter() - started) * 1000)

    thread = threading.Thread(target=work, name="crator-update-cleanup", daemon=True)
    thread.start()
    return thread
