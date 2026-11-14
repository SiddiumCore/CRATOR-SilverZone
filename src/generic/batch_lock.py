"""Locks on a batch held through its ``.crator.lock`` (an empty hidden file beside ``.crator``, not in it: the record
folder is swapped whole when the batch is processed again). Each lock is one byte of that file far past its end, so
reading or copying the file never meets it, and the system lets a lock go when its holder ends, also when it is
killed (ADR-056):

- ``FILES_AT``: the batch's result files (``finish.files_lock``: one writer at a time);
- ``SUMMARY_AT``: ``run.json`` (``runstore.summary_lock``: every writer reads, changes and writes it under the lock, so
  two writers never overwrite each other's change).

Across processes (a second CRATOR, the finish, a files job) by the system's lock on the byte; within one process by a
lock per batch and byte as well (on macOS a process's record locks do not exclude its own threads). A thread already
holding a lock (a writer inside a writer) goes on.

Looking whether a lock is held (``held_elsewhere``: the Results screen asks with every summary) never touches the lock
itself, so a writer that does not wait is never refused because someone looked: a holder also holds the byte after it
(its flag) for as long as it holds the lock; a look tries the flag only, and a holder taking its flag at that instant
tries again for a moment (only looks ever hold a flag they do not own, and only for a moment).
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Iterator, Optional, Tuple

LOCK_FILE = ".crator.lock"
FILES_AT = 0x7FFFFFF0
SUMMARY_AT = 0x7FFFFFE0

_held = threading.local()
_guard = threading.Lock()
_in_process: Dict[Tuple[str, int], threading.Lock] = {}
_holding: Dict[Tuple[str, int], int] = {}  # locks held by some thread of this process (looked at by held_elsewhere)
FLAG_WAIT = 5.0  # how long a holder tries for its flag while looks take it for a moment each


def flag_of(at: int) -> int:
    """The byte a holder of byte ``at`` holds as well, for looks (``held_elsewhere``) to try instead of ``at``."""
    return at + 1


class Busy(RuntimeError):
    """Another holder has the lock."""


def _held_keys() -> set:
    if not hasattr(_held, "keys"):
        _held.keys = set()
    return _held.keys


def lock_path(output_dir: Path) -> Path:
    return Path(output_dir) / LOCK_FILE


def _open(path: Path):
    new = not path.exists()
    handle = open(path, "a+b")
    if new and os.name == "nt":
        try:
            import ctypes

            ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2)  # hidden: not one of the batch's files
        except Exception:
            pass
    return handle


def try_lock(handle, at: int) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(at)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.lockf(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB, 1, at, 0)
        return True
    except OSError:
        return False


def unlock(handle, at: int) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(at)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.lockf(handle.fileno(), fcntl.LOCK_UN, 1, at, 0)
    except OSError:
        pass


def _process_lock(key: Tuple[str, int]) -> threading.Lock:
    with _guard:
        lock = _in_process.get(key)
        if lock is None:
            lock = _in_process[key] = threading.Lock()
        return lock


@contextlib.contextmanager
def hold(output_dir: Path, at: int, wait: float = 0.0, waiting: Optional[Callable[[], None]] = None,
         busy: Callable[[], BaseException] = lambda: Busy("busy")) -> Iterator[None]:
    """Hold byte ``at`` of the batch's lock file; ``busy()`` is raised when another holder keeps it past ``wait``
    seconds (``waiting()`` is called now and then meanwhile)."""
    path = lock_path(output_dir)
    key = (os.path.normcase(os.path.abspath(path)), at)
    if key in _held_keys():
        yield
        return
    deadline = time.monotonic() + max(0.0, wait)
    local = _process_lock(key)
    while not local.acquire(timeout=0.05):
        if time.monotonic() >= deadline:
            raise busy()
        if waiting is not None:
            waiting()
    try:
        handle = _open(path)
        try:
            while not try_lock(handle, at):
                if time.monotonic() >= deadline:
                    raise busy()
                if waiting is not None:
                    waiting()
                time.sleep(0.1)
            # The flag for looks: only a look can hold it now (whoever holds ``at`` holds it otherwise), for a moment.
            flagged = False
            flag_deadline = time.monotonic() + FLAG_WAIT
            while not flagged and time.monotonic() < flag_deadline:
                flagged = try_lock(handle, flag_of(at))
                if not flagged:
                    time.sleep(0.002)
            _held_keys().add(key)
            with _guard:
                _holding[key] = _holding.get(key, 0) + 1
            try:
                yield
            finally:
                with _guard:
                    _holding[key] -= 1
                    if not _holding[key]:
                        del _holding[key]
                _held_keys().discard(key)
                if flagged:
                    unlock(handle, flag_of(at))
                unlock(handle, at)
        finally:
            handle.close()
    finally:
        local.release()


def held_elsewhere(output_dir: Path, at: int) -> bool:
    """Whether someone holds byte ``at`` now (never makes the lock file). Never touches byte ``at`` or this process's
    lock for it: a writer that does not wait is not refused because of a look (the flag byte is looked at instead)."""
    path = lock_path(output_dir)
    key = (os.path.normcase(os.path.abspath(path)), at)
    with _guard:
        if _holding.get(key):
            return True  # a thread of this process holds it (a process's own record locks are not seen on macOS)
    if not path.exists():
        return False
    try:
        with open(path, "a+b") as handle:
            if try_lock(handle, flag_of(at)):
                unlock(handle, flag_of(at))
                return False
            return True
    except OSError:
        return False
