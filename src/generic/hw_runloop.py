"""The handwriting reader's main loop helpers: sheets handed to the threads a bounded number at a time, and the
checkpoint written with one fsync for many rows (ADR-059).

**Checkpoint guarantee.** A sheet is counted as read (its ``CRATOR_CONTACT_PROGRESS`` line, so the number the Process
screen shows) only after the fsync that covers its row: every sheet reported as read survives a crash of the program
and a power cut, as before. A row is written and flushed to Windows at once; the fsync follows within
``FSYNC_SECONDS`` or ``FSYNC_ROWS`` rows, and only then is the sheet reported. A row written but not yet reported
survives a crash of the program (Windows has it) and may be lost in a power cut; that sheet is read again on
Continue, as any sheet not yet read. Measured before this: one fsync per sheet, 1,00,000 fsyncs a lakh.
"""

from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Executor, Future, wait
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Tuple, TypeVar

FSYNC_SECONDS = 0.5
FSYNC_ROWS = 64

T = TypeVar("T")


class CheckpointWriter:
    """Appends rows to the checkpoint; ``on_durable(row)`` is called for each row once it is fsynced (in order)."""

    def __init__(self, path: Path, on_durable: Callable[[Dict[str, Any]], None], seconds: float = FSYNC_SECONDS, rows: int = FSYNC_ROWS):
        self.path = Path(path)
        self._on_durable = on_durable
        self._seconds = float(seconds)
        self._rows = int(rows)
        self._handle = self.path.open("a", encoding="utf-8")
        self._pending: List[Dict[str, Any]] = []
        self._since = time.monotonic()
        self._lock = threading.RLock()
        self._closed = threading.Event()
        self._timer = threading.Thread(target=self._tick, name="crator-checkpoint", daemon=True)
        self._timer.start()

    def add(self, row: Dict[str, Any]) -> None:
        with self._lock:
            if self._closed.is_set():
                raise RuntimeError("checkpoint closed")
            self._handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            self._handle.flush()
            if not self._pending:
                self._since = time.monotonic()
            self._pending.append(row)
            if len(self._pending) >= self._rows or time.monotonic() - self._since >= self._seconds:
                self._commit()

    def _commit(self) -> None:
        if not self._pending:
            return
        os.fsync(self._handle.fileno())
        rows, self._pending = self._pending, []
        for row in rows:
            self._on_durable(row)

    def _tick(self) -> None:
        while not self._closed.wait(self._seconds / 2):
            with self._lock:
                if self._pending and time.monotonic() - self._since >= self._seconds:
                    self._commit()

    def close(self) -> None:
        with self._lock:
            if self._closed.is_set():
                return
            try:
                self._commit()
            finally:
                self._closed.set()
                self._handle.close()
        self._timer.join(timeout=2.0)


def completed_in_window(executor: Executor, work: Callable[[T], Any], items: Iterable[T], window: int) -> Iterator[Tuple[T, Future]]:
    """``(item, future)`` as each finishes, with at most ``window`` submitted and not yet finished (the threads'
    queue holds a few sheets, not a lakh of waiting futures). Order of completion, like ``as_completed``."""
    window = max(1, int(window))
    source = iter(items)
    running: Dict[Future, T] = {}

    def fill() -> None:
        while len(running) < window:
            try:
                item = next(source)
            except StopIteration:
                return
            running[executor.submit(work, item)] = item

    fill()
    while running:
        done, _pending = wait(list(running), return_when=FIRST_COMPLETED)
        for future in done:
            yield running.pop(future), future
        fill()
