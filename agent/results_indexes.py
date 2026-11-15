"""The agent's Results indexes (src/generic/results_index.py, ADR-056 stage 2): one per batch, kept current, built in the
background with progress.

``use(folder)`` gives a current index while holding the batch's lock (one SQLite connection a batch; the requests of
the Results screen run one at a time per batch). What the record's files say decides what happens first:

- current: nothing (edits.json's bytes are compared with their digest on the batch's first look and at most every
  minute, so a file rewritten with the same size and time by another PC is seen);
- edits.json or run.json changed (another tab or PC, the Column order, a name): folded in at once, or in the background
  when many sheets changed (a bulk action of another PC);
- handwriting.jsonl written again (a reading from Results, a Google batch part, the run's finish): folded in for the
  sheets whose row changed, in the background;
- missing, damaged, from another schema, a batch processed again, the Intelligence switch, the template: built again
  in the background into a new file, which is put on the disk and becomes the index only when it is complete (a build
  stopped half-way never reads as complete).

While work runs in the background a list read waits a second (then it answers ``Preparing`` with the numbers, and the
screen shows them). A correction, a bulk action or its Undo made while a reading or a bulk action is folded in is not
held up by it (``for_change``): it is written to edits.json at once, read from the list as last committed (the index is
in WAL mode: a reader is never blocked by the update) and from the record, and the list folds it in after the work.
Other work (a build) is waited for as long as it goes on (``ACTION_WAIT_S``), and so is Export selected.
``Preparing`` is never an answer that something was done: the agent answers it as an error with its own code (app.py),
so no caller can take it for success.

Locks (``src/generic/batch_lock.py``'s written order: RUN, then FILES, then SUMMARY): the index's own lock of a batch
(``_Entry.lock``, in this agent) comes after RUN (the run's watcher builds the batch's list while it holds RUN) and no
lock of that file is asked for while it is held: a request holding it takes only ``runstore._EDIT_LOCK`` (which takes
nothing after it), and the note that the result files do not show a correction (under SUMMARY) is taken after the index
is let go. SQLite's own locks on the index file are local to it.

Any SQLite error while the index is used says what to do: a damaged file (anything but a busy or full disk) is dropped
and built again with the usual progress, once; a second failure in a row, a full or read-only disk of this computer,
keeps the batch's list in memory while the agent runs and Results says so once. A record that cannot be read (a network
folder or USB drive gone) is said as that, and is tried again when it changes. A build started for a screen is stopped
when nobody has asked about it for a while (the screen was left) or when the screen says so (``cancel``). The index
files are named by a hash of the batch's folder; a forgotten batch's go, leftovers of a stopped CRATOR (half-built files,
journals) and the indexes of batches that no longer exist go when the agent first uses the folder, and the oldest go past
about 3 GB, every file counted.
"""

from __future__ import annotations

import contextlib
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, Optional

from src.generic import results_index as ri

IDLE_CANCEL_S = 45.0  # a build for a screen nobody looks at any more stops
WAIT_S = 1.0  # a list read waits this long for background work before it shows the progress
ACTION_WAIT_S = 900.0  # an action of the user waits this long for background work (it goes on: a build at 10 lakh sheets)
PLACES_WAIT_S = 30.0  # a correction beside a reading being folded in waits for the reading's rows to be found (2-3 s at 1 lakh)
MEMORY_BUDGET = 512 * 1024 ** 2  # lists kept in memory (a full or unwritable disk) at most, in all
MEMORY_PER_SHEET = 3500  # bytes a sheet's row takes in a list kept in memory (3,341 measured at 1,09,080 sheets)
DISK_RETRY_S = 600.0  # after the disk failed, the memory copy is used this long before the disk is tried again
STALE_BUILDING_S = 600.0  # a half-built file nobody has written for this long is a leftover (where open files can go)

log = logging.getLogger(__name__)


class Preparing(Exception):
    def __init__(self, progress: Dict[str, Any]) -> None:
        super().__init__("The list of this batch is being prepared. Try again in a moment.")
        self.progress = progress


class Failed(Exception):
    """The list could not be prepared from this record (said, not tried again until the record changes)."""


class _TooBig(Exception):
    """A list that cannot be kept on this computer's disk and is too big to keep in memory."""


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
        self.momentary = False  # its error was a file held for a moment (PermissionError): never kept as the batch's
        self.record_error = False
        self.thread: Optional[threading.Thread] = None
        self.handwriting: Optional[ri.OffsetHandwriting] = None  # a reading being folded in: its rows' new places
        self.places_ready = threading.Event()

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
        self.damaged = 0  # damaged-file failures in a row (a request that works sets it back to 0)
        self.verify = False  # compare edits.json's bytes on the next look (the screen opened the batch)
        self.memory_bytes = 0  # about how much its list takes, kept in memory
        self.used_at = time.monotonic()


def _momentary(exc: BaseException) -> bool:
    """A record file held for a moment (refused, PermissionError) rather than a record that is not there: the next
    request builds again, never "Is its drive or network folder connected?" until a record file changes."""
    return isinstance(exc, PermissionError) or isinstance(getattr(exc, "__cause__", None), PermissionError)


def _message_of(exc: BaseException) -> str:
    return str(exc)[:200] or type(exc).__name__


def disk_words(exc: BaseException) -> str:
    """What happened to this computer's disk, in the app's words (never SQLite's)."""
    text = str(exc).lower()
    if "full" in text or "no space" in text or getattr(exc, "errno", None) == 28:
        return "this computer's disk is full"
    if isinstance(exc, (PermissionError, FileExistsError, NotADirectoryError)) or any(word in text for word in ("readonly", "read-only", "unable to open", "access is denied", "permission")):
        return "the folder that keeps it on this computer cannot be written"
    if "i/o" in text:
        return "this computer's disk reported an error"
    return "this computer's disk could not hold it"


class Change:
    """What ``for_change`` gives: the index, and whether the change is written beside work in the background (then
    ``places``: a reading's new rows, or None)."""

    def __init__(self, index: ri.Index, beside: bool, places: Optional[ri.OffsetHandwriting]) -> None:
        self.index = index
        self.beside = beside
        self.places = places


class Indexes:
    def __init__(self, root: Optional[Path] = None) -> None:
        # The folder is named once, when the agent starts (its data folder then), never again later: work still going
        # after the agent's settings changed (a test's environment put back) never writes anywhere else.
        self._root = Path(root) if root is not None else ri.index_root()
        self._lock = threading.Lock()
        self._entries: Dict[str, _Entry] = {}
        self._disk_failed_at = 0.0
        self._disk_reason: Optional[str] = None
        self._cleaned = False
        self._closed = False  # the agent is closing (close): no work is started any more
        self._building: set = set()  # half-built files of this agent's own builds

    @property
    def root(self) -> Path:
        return self._root

    def close(self, wait: float = 20.0) -> None:
        """The agent is closing: no work starts from now on, the work going is stopped (its half-built files go) and
        waited for, and the open indexes are closed. An index is never built after its agent has gone."""
        with self._lock:
            self._closed = True
            entries = list(self._entries.values())
        tasks = [entry.task for entry in entries if entry.task is not None and not entry.task.finished.is_set()]
        for task in tasks:
            task.cancel.set()
        deadline = time.monotonic() + max(0.0, wait)
        for task in tasks:
            thread = getattr(task, "thread", None)
            if thread is not None:
                thread.join(max(0.0, deadline - time.monotonic()))
        for entry in entries:
            with entry.lock:
                self._close(entry)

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

    def _in_use(self) -> set:
        with self._lock:
            used = {os.path.normcase(str(entry.path)) for entry in self._entries.values() if entry.path is not None}
            used |= {os.path.normcase(str(path)) for path in self._building}
        return used

    def clean(self) -> None:
        """Once per agent: what a stopped CRATOR left (half-built files, journals of indexes that are gone), the
        indexes of batches that no longer exist (their folder's drive is there, their record is not), then the size
        cap. A file another program holds open is left (Windows refuses)."""
        with self._lock:
            if self._cleaned:
                return
            self._cleaned = True
        root = self.root
        try:
            files = [path for path in root.iterdir() if path.is_file()]
        except OSError:
            return
        used = self._in_use()
        now = time.time()
        for path in files:
            if os.path.normcase(str(path)) in used:
                continue
            if path.name.endswith(".building"):
                try:
                    old = now - path.stat().st_mtime > STALE_BUILDING_S
                except OSError:
                    continue
                if os.name == "nt" or old:  # on Windows a build of another agent is open: its file cannot go
                    ri._unlink(path)
        ri.prune(root, keep=[Path(item) for item in self._in_use()])
        indexes = [path for path in files if path.name.endswith(".sqlite") and os.path.normcase(str(path)) not in used]
        # Whether a batch still exists can take a network folder's time-out: looked at in the background.
        threading.Thread(target=self._drop_vanished, args=(indexes,), name="crator-results-index-clean", daemon=True).start()

    def _drop_vanished(self, indexes) -> None:
        for path in indexes:
            if os.path.normcase(str(path)) in self._in_use():
                continue
            if self._vanished(path):
                for item in ri.index_files(path):
                    ri._unlink(item)

    @staticmethod
    def _vanished(path: Path) -> bool:
        """Whether this index's batch is gone: its folder's drive or share answers and its record is not there."""
        try:
            conn = sqlite3.connect(str(path), timeout=1)  # its meta only
            try:
                batch = ri._meta_get(conn, "batch")
            finally:
                conn.close()
        except sqlite3.Error:
            return False  # not readable now: the size cap or a later look decides
        if not batch:
            return False
        anchor = Path(batch).anchor
        if not anchor or not os.path.exists(anchor):
            return False  # a USB drive or a network folder not there now: kept
        from src.generic.runstore import has_run

        return not has_run(Path(batch))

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
        """Every file of the batch but ``keep`` (older indexes, their journals, half-built files of stopped builds)."""
        try:
            found = list(self.root.glob(f"{self._key(folder)}.*"))
        except OSError:
            return
        held = {os.path.normcase(str(path)) for path in self._building}
        if keep is not None:
            held |= {os.path.normcase(str(item)) for item in ri.index_files(keep)}
        for path in found:
            if os.path.normcase(str(path)) not in held:
                ri._unlink(path)

    @staticmethod
    def _unlink(path: Path) -> None:
        for item in ri.index_files(path):
            ri._unlink(item)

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
    def use(self, folder: Path, why: str = "open", wait: float = WAIT_S, verify: bool = False,
            base_only: bool = False) -> Iterator[ri.Index]:
        """A current index of the batch, the batch's lock held while the caller uses it. Raises ``Preparing`` when the
        list is being prepared and not ready in time: a list read (``wait`` up to ``WAIT_S``) waits that long from the
        start of that work, an action (a longer ``wait``) that long from now, as long as work goes on. ``verify``: the
        screen opened the batch (edits.json's bytes are compared with the digest now). ``base_only``: the caller reads
        only sheets' record lines (``base_row``: the scan, its place, how it was straightened), which a reading or a
        correction being folded in never changes: while such work runs on this computer's disk the list as last
        committed answers at once (WAL), never "preparing" (a picture asked the moment a reading ended was refused and
        the screen kept a broken picture: WINDOW2, item 3)."""
        folder = Path(folder)
        entry = self._entry(folder)
        entry.used_at = time.monotonic()
        self.clean()
        if verify:
            entry.verify = True
        asked_at = time.monotonic()
        for _attempt in range(8):
            task = entry.task
            if base_only and task is not None and not task.finished.is_set() and task.kind in ("handwriting", "edits"):
                with entry.lock:
                    if (entry.task is task and not task.finished.is_set() and entry.index is not None
                            and entry.path is not None and not entry.force):
                        yield entry.index  # the fold writes through its own connection: this one reads the last commit
                        return
            if task is not None and not task.finished.is_set():
                self._wait_for(task, asked_at, wait)
            with entry.lock:
                if entry.task is not None and entry.task.finished.is_set():
                    finished, entry.task = entry.task, None
                    if finished.error:
                        entry.failed = finished.error
                        entry.failed_signature = None if finished.momentary else ri.record_signature(folder)
                if entry.task is not None:
                    continue
                try:
                    state = self._state(entry)
                    if state == "edits":
                        changed, edits, stat, digest = entry.index.pending_edits()
                        if len(changed) > ri.SYNC_LIMIT:
                            self._start(entry, "edits", why, for_screen=False)
                            continue
                        if changed:
                            entry.index.refresh(changed, edits)
                        entry.index.adopt_edits(stat, digest)
                        continue
                    if state == "run":
                        entry.index.note_run_json()
                        continue
                except ri.Stale:
                    entry.force = True
                    continue
                except sqlite3.DatabaseError as exc:
                    if not self._after_failure(entry, exc):
                        raise
                    continue
                except (OSError, ri.RecordUnreadable) as exc:
                    if _momentary(exc):  # held for a moment: "Preparing", asked again by the screen
                        raise Preparing(self._progress(entry, why)) from exc
                    raise Failed(self._record_words(exc)) from exc
                if state == "current":
                    try:
                        yield entry.index
                    except ri.Saved as saved:
                        self._after_failure(entry, saved.cause)
                        raise
                    except ri.Stale:
                        # A line read by its offset was not the one expected: the record changed under the index.
                        entry.force = entry.index is not None and entry.index.check() == "current"
                        raise
                    except sqlite3.DatabaseError as exc:
                        if not self._after_failure(entry, exc):
                            raise
                        raise Preparing(self._progress(entry, why)) from exc
                    entry.damaged = 0
                    return
                if entry.failed and entry.failed_signature == ri.record_signature(folder):
                    raise Failed(entry.failed)
                entry.failed = None
                if state == "handwriting":
                    self._start(entry, "handwriting", why, for_screen=False)
                    continue
                self._start(entry, "build", why, for_screen=why != "after-run")
        raise Preparing(self._progress(entry, why))

    @contextlib.contextmanager
    def for_change(self, folder: Path, why: str = "change", wait: Optional[float] = None) -> Iterator[Change]:
        """An index to make a correction, a bulk action or its Undo with. While a reading or a bulk action is folded in
        on this computer's disk, the change is written beside that work (``Change.beside``): from the list as last
        committed (WAL: never blocked by the update) and the record, the reading's rows by their new places; the list
        folds it in after the work. Otherwise as ``use`` (a build is waited for while it goes on)."""
        folder = Path(folder)
        entry = self._entry(folder)
        self.clean()
        task = entry.task
        if task is not None and not task.finished.is_set() and task.kind in ("handwriting", "edits") and entry.path is not None:
            if task.kind == "edits" or task.places_ready.wait(PLACES_WAIT_S):
                with entry.lock:
                    if entry.task is task and not task.finished.is_set() and entry.index is not None and entry.path is not None:
                        yield Change(entry.index, True, task.handwriting if task.kind == "handwriting" else None)
                        return
        with self.use(folder, why, ACTION_WAIT_S if wait is None else wait) as index:
            yield Change(index, False, None)

    def _state(self, entry: _Entry) -> str:
        if entry.index is None and not entry.memory:
            self._open_existing(entry)
        if entry.index is None or entry.force:
            return "rebuild"
        if entry.verify:
            entry.verify = False
            entry.index._content_checked = None
        return entry.index.check()

    def _wait_for(self, task: _Task, asked_at: float, wait: float) -> None:
        """Wait for background work: a list read until ``wait`` after the work started, an action until ``wait`` after
        it was asked; the work is told someone waits (a build for a screen is not stopped meanwhile)."""
        deadline = (task.started if wait <= WAIT_S else asked_at) + wait
        while not task.finished.is_set():
            task.asked = time.monotonic()
            left = deadline - time.monotonic()
            if left <= 0:
                raise Preparing(task.progress())
            task.finished.wait(min(0.5, left))

    @staticmethod
    def _progress(entry: _Entry, why: str) -> Dict[str, Any]:
        task = entry.task
        return task.progress() if task else {"kind": "build", "why": why, "done": 0, "total": 0, "seconds": 0}

    @staticmethod
    def _record_words(exc: BaseException) -> str:
        return (f"The record of this batch could not be read ({_message_of(exc)}). Is its drive or network folder "
                "connected? Results tries again when it can be read.")

    def _after_failure(self, entry: _Entry, exc: BaseException) -> bool:
        """What an error of the index means for the batch: True when the list is being prepared again (a damaged file
        built again, a full or read-only disk kept in memory), False when the error stands (busy, the record)."""
        if isinstance(exc, ri.Stale):
            entry.force = entry.index is not None and entry.index.check() == "current"
            return False
        if not isinstance(exc, sqlite3.DatabaseError):
            if isinstance(exc, (OSError, ri.RecordUnreadable)):
                return False
            entry.force = True  # anything else: the index is not trusted, built again
            return False
        kind = ri.db_error_kind(exc)
        if kind == "busy":
            return False
        with entry.lock:
            path = entry.path
            self._close(entry)
            if path is not None:
                self._unlink(path)
            entry.force = False
            if kind == "damaged":
                entry.damaged += 1
                log.warning("The Results index of a batch was damaged (%s): built again", exc)
            if kind == "disk" or entry.damaged >= 2:
                reason = disk_words(exc) if kind == "disk" else "the copy on this computer's disk was found damaged twice in a row"
                self._disk_failed_at = time.monotonic()
                self._disk_reason = reason
                entry.memory = False
            if entry.task is None or entry.task.finished.is_set():
                entry.task = None
                self._start(entry, "build", "damaged" if kind == "damaged" else "disk", for_screen=False)
        return True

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
        """A batch forgotten or processed again: its index goes (with its journal and any half-built file)."""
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
            if entry.task is None or entry.task.finished.is_set():
                entry.task = None
                self._start(entry, "build", "after-run", for_screen=False)

    def fold_in_later(self, folder: Path, why: str = "bulk") -> None:
        """edits.json was written with many sheets changed: the list is updated in the background, with its progress."""
        entry = self._entry(Path(folder))
        with entry.lock:
            if entry.task is None or entry.task.finished.is_set():
                entry.task = None
                if entry.index is not None:
                    self._start(entry, "edits", why, for_screen=False)

    # ------------------------------------------------------------------ work in the background
    def _start(self, entry: _Entry, kind: str, why: str, for_screen: bool) -> None:
        task = _Task(kind, why, for_screen)
        task.total = 0
        entry.task = task
        if self._closed:  # the agent is closing: nothing is built or written any more
            task.error = "CRATOR is closing."
            task.finished.set()
            return

        def report(done: int, total: int) -> None:
            task.done, task.total = done, total

        def stop() -> bool:
            if task.cancel.is_set():
                return True
            return task.for_screen and time.monotonic() - task.asked > IDLE_CANCEL_S

        def work() -> None:
            try:
                if kind in ("handwriting", "edits"):
                    self._fold(entry, task, report)
                else:
                    self._build(entry, task, report, stop)
            except ri.Cancelled:
                task.error = None
            except _TooBig as exc:
                task.error = str(exc)
            except ri.Stale:  # the record changed under the update: the index is built again
                entry.force = True
            except (OSError, ri.RecordUnreadable) as exc:
                log.warning("The record of a batch could not be read for its Results list: %s", exc)
                task.error = self._record_words(exc)
                task.momentary = _momentary(exc)
            except sqlite3.DatabaseError as exc:
                # The index file failed under the update: built again once, then kept in memory (never a loop).
                log.warning("The Results index failed while it was updated: %s", exc)
                if not self._after_failure(entry, exc):
                    task.error = f"The list of this batch could not be prepared: {_message_of(exc)}"
            except Exception as exc:  # never a crash or an endless rebuild: said once
                log.exception("The Results index could not be built")
                task.error = f"The list of this batch could not be prepared: {_message_of(exc)}"
                entry.force = True
            finally:
                task.finished.set()

        from src.generic.patient_io import in_background

        # A build or a fold-in nobody waits on read by read: a record file held a moment is waited for (about 10 s).
        task.thread = threading.Thread(target=in_background, args=(work,), name=f"crator-results-index-{kind}", daemon=True)
        task.thread.start()

    def _fold(self, entry: _Entry, task: _Task, report: Callable[[int, int], None]) -> None:
        with entry.lock:
            index = entry.index
            path = entry.path
        if index is None:
            return

        def found(handwriting: ri.OffsetHandwriting) -> None:
            task.handwriting = handwriting
            task.places_ready.set()

        other = ri.Index(entry.folder, ri.connect(path) if path is not None else index.conn)
        try:
            if task.kind == "handwriting":
                other.fold_in_handwriting(report, on_places=found)
            else:
                other.fold_in_edits(report)
            if path is not None:
                try:
                    other.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # a big update's WAL file cut back
                except sqlite3.Error:
                    pass
        finally:
            task.places_ready.set()
            if path is not None:
                other.conn.close()
        index._content_checked = other._content_checked

    def _build(self, entry: _Entry, task: _Task, report, stop) -> None:
        folder = entry.folder
        on_disk = time.monotonic() - self._disk_failed_at > DISK_RETRY_S or not self._disk_failed_at
        if on_disk:
            temp = None
            try:
                self.root.mkdir(parents=True, exist_ok=True)
                stamp = f"{time.time_ns():020d}"
                temp = self.root / f"{self._key(folder)}.{stamp}.building"
                self._building.add(temp)
                ri.build(folder, temp, report, stop)  # RecordUnreadable: the record, never this disk
                final = self.root / f"{self._key(folder)}.{stamp}.sqlite"
                ri.make_durable(temp)  # on the disk before it is the index (a power cut never leaves half of it)
                os.replace(temp, final)
                with entry.lock:
                    self._close(entry)
                    entry.index, entry.path, entry.memory, entry.force, entry.note = ri.Index(folder, ri.connect(final)), final, False, False, None
                    self._drop_older(folder, keep=final)
                ri.prune(self.root, keep=[Path(item) for item in self._in_use()] + [final])
                return
            except (ri.Cancelled, ri.RecordUnreadable):
                if temp is not None:
                    self._unlink(temp)
                raise
            except (sqlite3.DatabaseError, OSError) as exc:
                if temp is not None:
                    self._unlink(temp)
                if isinstance(exc, sqlite3.DatabaseError) and ri.db_error_kind(exc) == "busy":
                    raise
                log.warning("The Results index could not be kept on this computer's disk: %s", exc)
                self._disk_failed_at = time.monotonic()
                self._disk_reason = disk_words(exc)
            finally:
                if temp is not None:
                    self._building.discard(temp)
        need = self._memory_need(folder)
        self._make_room(entry, need)
        if self._memory_used(entry) + need > MEMORY_BUDGET:
            raise _TooBig(f"Results cannot show this batch's list now: {self._disk_reason or 'this computer could not keep it on its disk'}, "
                          f"and it is too big to keep in memory (about {need // 1024 ** 2:,} MB). Make room on this computer's disk "
                          "(the folder of CRATOR's local data), then open the batch again. The result files are not affected.")
        conn = ri.connect(":memory:")
        ri.build(folder, conn, report, stop)
        with entry.lock:
            self._close(entry)
            entry.index, entry.path, entry.memory, entry.force = ri.Index(folder, conn), None, True, False
            entry.memory_bytes = need
            entry.note = (f"Results could not keep this batch's list on this computer's disk ({self._disk_reason or 'it could not hold it'}): "
                          f"it is kept in memory while CRATOR runs (about {max(1, need // 1024 ** 2):,} MB).")

    @staticmethod
    def _memory_need(folder: Path) -> int:
        """About how much a batch's list takes in memory, from its number of sheets (``MEMORY_PER_SHEET``)."""
        try:
            count = int((ri.read_summary(folder).get("counts") or {}).get("total") or 0)
        except (OSError, ValueError):
            count = 0
        if not count:
            try:
                count = (ri.run_dir(folder) / "sheets.jsonl").stat().st_size // 3000 + 1
            except OSError:
                count = 0
        return count * MEMORY_PER_SHEET

    def _memory_used(self, but: Optional[_Entry] = None) -> int:
        with self._lock:
            return sum(entry.memory_bytes for entry in self._entries.values() if entry.memory and entry.index is not None and entry is not but)

    def _make_room(self, entry: _Entry, need: int) -> None:
        """Lists of other batches kept in memory are let go (the least recently used first) until this one fits; a
        batch let go is prepared again when it is opened."""
        with self._lock:
            others = [item for item in self._entries.values() if item is not entry and item.memory and item.index is not None]
        for other in sorted(others, key=lambda item: item.used_at):
            if self._memory_used(entry) + need <= MEMORY_BUDGET:
                return
            if other.lock.acquire(blocking=False):
                try:
                    if other.task is None or other.task.finished.is_set():
                        self._close(other)
                        other.memory = False
                        other.memory_bytes = 0
                finally:
                    other.lock.release()
