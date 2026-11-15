"""Files one part of CRATOR replaces while another reads them (review of 15 November 2026).

On Windows a file cannot be opened at the instant it is replaced, nor while another program holds it unshared; and a
file that a reader holds open cannot be replaced (Python's own open does not share deleting). Both are refused with
PermissionError and pass in well under a millisecond when the other side is CRATOR's own. A reader tries again after
each of its waits, a writer after each of ``WRITE_WAITS`` (about 9.5 s), then the PermissionError is raised: what could
not be read is never taken for "missing" or "empty", and a write is never lost without a word. The same waits as the
move's own readers and writers (ADR-057), here for the writers of result files, which never import the move's modules
(review 1, F10). Standard library only.

How long a reader waits depends on who is waiting for it (coordinator, 15 November 2026): a screen's request gives up
after about 0.2 s with "try again in a moment" (``READ_WAITS``); work nobody watches (the finish, the run's watcher, a
files job, an AI batch's loop, the Results list's build, a worker process) rather waits about 10 s than fails a step
the owner then has to do again (``BACKGROUND_WAITS``). Such work says so with ``background()`` (its thread) or
``set_background_process()`` (a worker process); ``read_waits()`` answers for the reader.

Never a long wait while holding a lock a screen's request can need (WP-A's review, item 6): code holding such a lock
says so with ``holding()``, and its reads and replaces then wait about 1.4 s at most (``LOCKED_WAITS``; a screen's own
read keeps its 0.2 s). Background work that must be patient lets the lock go, waits and takes it again
(``retried``), for about 10 s in all.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from typing import Any, Iterable, Iterator, Optional, Tuple

READ_WAITS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)
BACKGROUND_WAITS = READ_WAITS + (0.25,) * 39  # about 10 s
WRITE_WAITS = READ_WAITS + (0.25,) * 37  # about 9.5 s
LOCKED_WAITS = READ_WAITS + (0.25,) * 5  # about 1.4 s: holding a lock a screen's request can need

_local = threading.local()
_process_background = False


def in_background_work() -> bool:
    return bool(_process_background or getattr(_local, "background", 0))


def read_waits() -> Tuple[float, ...]:
    """The waits of a read made now: ``READ_WAITS`` for a screen's request; in background work ``BACKGROUND_WAITS``,
    or ``LOCKED_WAITS`` while it holds a lock a request can need."""
    if not in_background_work():
        return READ_WAITS
    return LOCKED_WAITS if getattr(_local, "holding", 0) else BACKGROUND_WAITS


def write_waits() -> Tuple[float, ...]:
    """The waits of a replace made now: ``LOCKED_WAITS`` while holding a lock a request can need, else ``WRITE_WAITS``."""
    return LOCKED_WAITS if getattr(_local, "holding", 0) else WRITE_WAITS


@contextlib.contextmanager
def holding() -> Iterator[None]:
    """This thread holds a lock a screen's request can need: its reads and replaces never wait long meanwhile."""
    _local.holding = getattr(_local, "holding", 0) + 1
    try:
        yield
    finally:
        _local.holding -= 1


class HoldingLock:
    """A re-entrant lock a screen's request can need: while a thread holds it, its reads and replaces never wait long
    (``holding``), whatever work the thread does (a template import in a job, a save in a request)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()

    def __enter__(self) -> "HoldingLock":
        self._lock.acquire()
        _local.holding = getattr(_local, "holding", 0) + 1
        return self

    def __exit__(self, *exc: Any) -> bool:
        _local.holding -= 1
        self._lock.release()
        return False


def retried(action: Any, *args: Any, seconds: float = 10.0) -> Any:
    """``action(*args)``; in background work, one refused (PermissionError) after its short waits under its lock is
    tried again with the lock let go between tries (``action`` takes it itself), for about ``seconds`` in all. A
    screen's request: once (its "try again in a moment" is the user's)."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return action(*args)
        except PermissionError:
            if not in_background_work() or time.monotonic() > deadline:
                raise
            time.sleep(0.25)


@contextlib.contextmanager
def background() -> Iterator[None]:
    """The reads this thread makes meanwhile belong to work nobody watches: they wait ``BACKGROUND_WAITS``."""
    _local.background = getattr(_local, "background", 0) + 1
    try:
        yield
    finally:
        _local.background -= 1


def in_background(function: Any, *args: Any, **kwargs: Any) -> Any:
    """``function(*args, **kwargs)`` as background work (a thread's target, a pool's task)."""
    with background():
        return function(*args, **kwargs)


def set_background_process() -> None:
    """Every read of this process belongs to work nobody watches (a worker process: the reader, the finish)."""
    global _process_background
    _process_background = True


def open_patiently(path: Any, mode: str = "rb", waits: Optional[Iterable[float]] = None, **options: Any):
    """``open``, tried again after each wait while it is refused. FileNotFoundError and any other error at once."""
    waits = tuple(read_waits() if waits is None else waits)
    for attempt in range(len(waits) + 1):
        try:
            return open(path, mode, **options)
        except PermissionError:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])
    raise AssertionError("unreachable")


def read_bytes_patiently(path: Any, waits: Optional[Iterable[float]] = None) -> bytes:
    with open_patiently(path, "rb", waits) as handle:
        return handle.read()


def file_digest_hex(path: Any) -> str:
    """A short digest of a file's bytes (16 hex digits), read patiently: which file a writer started from. A missing
    file is the digest of no bytes (no rows either way); held past the waits: PermissionError."""
    import hashlib

    hasher = hashlib.blake2b(digest_size=8)
    try:
        handle = open_patiently(path, "rb")
    except FileNotFoundError:
        return hasher.hexdigest()
    with handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(block)
    return hasher.hexdigest()


def replace_patiently(source: Any, target: Any, waits: Optional[Iterable[float]] = None) -> None:
    """``os.replace``, tried again after each wait while a reader holds ``target`` (or a file of a folder being
    renamed); PermissionError after the waits. The caller removes its temporary file."""
    waits = tuple(write_waits() if waits is None else waits)
    for attempt in range(len(waits) + 1):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])
