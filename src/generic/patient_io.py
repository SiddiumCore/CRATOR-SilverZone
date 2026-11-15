"""Files one part of CRATOR replaces while another reads them (review of 15 November 2026).

On Windows a file cannot be opened at the instant it is replaced, nor while another program holds it unshared; and a
file that a reader holds open cannot be replaced (Python's own open does not share deleting). Both are refused with
PermissionError and pass in well under a millisecond when the other side is CRATOR's own. A reader tries again after
each of ``READ_WAITS`` (about 0.2 s in all), a writer after each of ``WRITE_WAITS`` (about 9.5 s), then the
PermissionError is raised: what could not be read is never taken for "missing" or "empty", and a write is never lost
without a word. The same waits as the move's own readers and writers (ADR-057), here for the writers of result files,
which never import the move's modules (review 1, F10). Standard library only.
"""

from __future__ import annotations

import os
import time
from typing import Any, Iterable, Optional

READ_WAITS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)
WRITE_WAITS = READ_WAITS + (0.25,) * 37


def open_patiently(path: Any, mode: str = "rb", waits: Optional[Iterable[float]] = None, **options: Any):
    """``open``, tried again after each wait while it is refused. FileNotFoundError and any other error at once."""
    waits = tuple(READ_WAITS if waits is None else waits)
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


def replace_patiently(source: Any, target: Any, waits: Optional[Iterable[float]] = None) -> None:
    """``os.replace``, tried again after each wait while a reader holds ``target`` (or a file of a folder being
    renamed); PermissionError after the waits. The caller removes its temporary file."""
    waits = tuple(WRITE_WAITS if waits is None else waits)
    for attempt in range(len(waits) + 1):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])
