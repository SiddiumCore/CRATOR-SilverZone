"""The agent's Results indexes (src/generic/results_index.py, ADR-056 stage 2): one per batch, kept current, built in the
background with progress.

``use(folder)`` gives a current index while holding the batch's lock (one SQLite connection a batch; the requests of
the Results screen run one at a time per batch). What the record's files say decides what happens first:

- current: nothing;
- edits.json or run.json changed (another tab or PC, the Column order, a name): folded in at once;
- handwriting.jsonl written again (a reading from Results, a Google batch part, the run's finish): folded in for the
  sheets whose row changed, in the background; a request waits up to a second for it, then answers ``Preparing``;
- missing, damaged, from another schema, a batch processed again, the Intelligence switch, the template: built again
  in the background into a new file, which becomes the index only when it is complete (a build stopped half-way never
  reads as complete). Requests answer ``Preparing`` with the numbers meanwhile.

A build started for a screen is stopped when nobody has asked about it for a while (the screen was left) or when the
screen says so (``cancel``). The index files are named by a hash of the batch's folder; a forgotten batch's goes, and
the oldest go past about 3 GB. When this computer's disk cannot hold one (full, read-only), the index is kept in memory
for as long as the agent runs, and Results says so once.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from src.generic import results_index as ri

IDLE_CANCEL_S = 45.0  # a build for a screen nobody looks at any more stops
WAIT_S = 1.0  # a request waits this long for a short update before it shows the progress
DISK_RETRY_S = 600.0  # after the disk failed, the memory copy is used this long before the disk is tried again

log = logging.getLogger(__name__)


class Preparing(Exception):
    def __init__(self, progress: Dict[str, Any]) -> None:
        super().__init__("The list is being prepared.")
        self.progress = progress


class Failed(Exception):
    """The list could not be prepared from this record (said, not tried again until the record changes)."""


class _Task:
    def __init__(self, kind: str, why: str, for_screen: bool) -> None:
        self.kind = kind
        self.why = why
        self.for_screen = for_screen
        self.done = 0
        self.total = 0
        self.started = time.monotonic()
        self.asked = time.monotonic()
        self.cancel = threading.Event()
        self.finished = threading.Event()
        self.error: Optional[str] = None
        self.thread: Optional[threading.Thread] = None

    def progress(self) -> Dict[str, Any]:
        return {"kind": self.kind, "why": self.why, "done": self.done, "total": self.total,
                "seconds": round(time.monotonic() - self.started, 1)}


class _Entry:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.lock = threading.RLock()
        self.index: Optional[ri.Index] = None
        self.path: Optional[Path] = None  # the file in use (None: memory)
        self.task: Optional[_Task] = None
        self.memory = False
        self.note: Optional[str] = None
        self.force = False
        self.failed: Optional[str] = None
        self.failed_signature: Any = None


class Indexes:
    def __init__(self, root: Optional[Path] = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._entries: Dict[str, _Entry] = {}
        self._disk_failed_at = 0.0
        self._disk_reason: Optional[str] = None

    @property
    def root(self) -> Path:
        return self._root or ri.index_root()

    # ------------------------------------------------------------------ files
    def _key(self, folder: Path) -> str:
        return ri.batch_key(folder)

    def _files(self, folder: Path):
        try:
            return sorted(self.root.glob(f"{self._key(folder)}.*.sqlite"), key=lambda path: path.name, reverse=True)
        except OSError:
            return []

    def _entry(self, folder: Path) -> _Entry:
        key = os.path.normcase(str(folder))
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                entry = self._entries[key] = _Entry(folder)
            return entry

    def _open_existing(self, entry: _Entry) -> None:
        """The newest complete index file of the batch, if any (older ones are let go)."""
        for path in self._files(entry.folder):
            try:
                conn = ri.connect(path)
                index = ri.Index(entry.folder, conn)
                if index.meta("schema") == ri.SCHEMA and index.meta("complete") and index.meta("batch") == os.path.normcase(str(entry.folder)):
                    entry.index, entry.path, entry.memory = index, path, False
                    try:
                        os.utime(path)  # recently used: the last to go when the folder is pruned
                    except OSError:
                        pass
                    self._drop_older(entry.folder, keep=path)
                    return
                conn.close()
            except sqlite3.DatabaseError:
                pass
            self._unlink(path)

    def _drop_older(self, folder: Path, keep: Optional[Path]) -> None:
        for path in self._files(folder):
            if keep is None or path != keep:
                self._unlink(path)

    @staticmethod
    def _unlink(path: Path) -> None:
        for item in (path, path.with_name(path.name + "-journal")):
            try:
                item.unlink()
            except OSError:
                pass

    def _close(self, entry: _Entry) -> None:
        if entry.index is not None:
            try:
                entry.index.conn.close()
            except Exception:
                pass
        entry.index = None
        entry.path = None

    # ------------------------------------------------------------------ use
    @contextlib.contextmanager
    def use(self, folder: Path, why: str = "open", wait: float = WAIT_S) -> Iterator[ri.Index]:
        """A current index of the batch, the batch's lock held while the caller uses it. Raises ``Preparing`` when the
        list is being prepared and not ready within ``wait`` seconds of the start of that work (a correction waits
        longer: it is not lost while a reading is folded in)."""
        folder = Path(folder)
        entry = self._entry(folder)
        for _attempt in range(4):
            task = entry.task
            if task is not None and not task.finished.is_set():
                task.asked = time.monotonic()
                left = wait - (time.monotonic() - task.started)
                if left <= 0 or not task.finished.wait(left):
                    raise Preparing(task.progress())
            with entry.lock:
                if entry.task is not None and entry.task.finished.is_set():
                    finished, entry.task = entry.task, None
                    if finished.error:
                        entry.failed, entry.failed_signature = finished.error, ri.record_signature(folder)
                if entry.task is not None:
                    continue
                if entry.index is None and not entry.memory:
                    self._open_existing(entry)
                state = "rebuild" if entry.index is None or entry.force else entry.index.check()
                if state == "current":
                    try:
                        yield entry.index
                        return
                    except ri.Stale:
                        # A line read by its offset was not the one expected: the record changed under the index.
                        entry.force = entry.index.check() == "current"
                        raise
                if state == "edits":
                    entry.index.fold_in_edits()
                    continue
                if state == "run":
                    entry.index.note_run_json()
                    continue
                if entry.failed and entry.failed_signature == ri.record_signature(folder):
                    raise Failed(f"The list of this batch could not be prepared: {entry.failed}")
                entry.failed = None
                if state == "handwriting":
                    self._start(entry, "handwriting", why, for_screen=False)
                    continue
                self._start(entry, "build", why, for_screen=why != "after-run")
        raise Preparing(entry.task.progress() if entry.task else {"kind": "build", "why": why, "done": 0, "total": 0, "seconds": 0})

    def progress(self, folder: Path) -> Optional[Dict[str, Any]]:
        entry = self._entry(Path(folder))
        task = entry.task
        if task is None or task.finished.is_set():
            return None
        task.asked = time.monotonic()
        return task.progress()

    def note(self, folder: Path) -> Optional[str]:
        entry = self._entry(Path(folder))
        return entry.note

    def cancel(self, folder: Path) -> None:
        entry = self._entry(Path(folder))
        task = entry.task
        if task is not None and task.for_screen:
            task.cancel.set()

    def drop(self, folder: Path) -> None:
        """A batch forgotten or processed again: its index goes."""
        entry = self._entry(Path(folder))
        task = entry.task
        if task is not None:
            task.cancel.set()
        with entry.lock:
            self._close(entry)
            entry.memory = False
            entry.force = False
            self._drop_older(Path(folder), keep=None)

    def prebuild(self, folder: Path) -> None:
        """Right after a run's record is in place: the old index goes and a new one is built, so Results opens at once."""
        self.drop(folder)
        entry = self._entry(Path(folder))
        with entry.lock:
            if entry.task is None:
                self._start(entry, "build", "after-run", for_screen=False)

    # ------------------------------------------------------------------ work in the background
    def _start(self, entry: _Entry, kind: str, why: str, for_screen: bool) -> None:
        task = _Task(kind, why, for_screen)
        task.total = 0
        entry.task = task

        def report(done: int, total: int) -> None:
            task.done, task.total = done, total

        def stop() -> bool:
            if task.cancel.is_set():
                return True
            return task.for_screen and time.monotonic() - task.asked > IDLE_CANCEL_S

        def work() -> None:
            try:
                if kind == "handwriting":
                    with entry.lock:
                        index = entry.index
                    if index is None:
                        return
                    path = entry.path
                    other = ri.Index(entry.folder, ri.connect(path) if path is not None else index.conn)
                    try:
                        other.fold_in_handwriting(report)
                    finally:
                        if path is not None:
                            other.conn.close()
                else:
                    self._build(entry, task, report, stop)
            except ri.Cancelled:
                task.error = None
            except Exception as exc:  # never a crash or an endless rebuild: said once, the memory copy used
                log.exception("The Results index could not be built")
                task.error = str(exc)[:300]
            finally:
                task.finished.set()

        task.thread = threading.Thread(target=work, name=f"crator-results-index-{kind}", daemon=True)
        task.thread.start()

    def _build(self, entry: _Entry, task: _Task, report, stop) -> None:
        folder = entry.folder
        on_disk = time.monotonic() - self._disk_failed_at > DISK_RETRY_S or not self._disk_failed_at
        if on_disk:
            temp = None
            try:
                self.root.mkdir(parents=True, exist_ok=True)
                stamp = f"{time.time_ns():020d}"
                temp = self.root / f"{self._key(folder)}.{stamp}.building"
                ri.build(folder, temp, report, stop)
                final = self.root / f"{self._key(folder)}.{stamp}.sqlite"
                os.replace(temp, final)
                with entry.lock:
                    self._close(entry)
                    entry.index, entry.path, entry.memory, entry.force, entry.note = ri.Index(folder, ri.connect(final)), final, False, False, None
                    self._drop_older(folder, keep=final)
                ri.prune(self.root, keep=[final])
                return
            except ri.Cancelled:
                if temp is not None:
                    self._unlink(temp)
                raise
            except (sqlite3.OperationalError, OSError) as exc:
                if temp is not None:
                    self._unlink(temp)
                self._disk_failed_at = time.monotonic()
                self._disk_reason = str(exc)[:200]
        conn = ri.connect(":memory:")
        ri.build(folder, conn, report, stop)
        with entry.lock:
            self._close(entry)
            entry.index, entry.path, entry.memory, entry.force = ri.Index(folder, conn), None, True, False
            entry.note = ("Results could not keep this batch's list on this computer's disk "
                          f"({self._disk_reason or 'the disk is full or read-only'}): it is kept in memory while CRATOR runs.")
