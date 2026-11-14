"""The handwriting reader's main loop helpers: sheets handed to the threads a bounded number at a time, and the
checkpoint written with one fsync for many rows (ADR-059).

**Checkpoint guarantee.** A sheet is counted as read (its ``CRATOR_CONTACT_PROGRESS`` line, so the number the Process
screen shows) only after the fsync that covers its row: every sheet reported as read survives a crash of the program
and a power cut, as before. A row is written and flushed to Windows at once; the fsync follows within
``FSYNC_SECONDS`` or ``FSYNC_ROWS`` rows, and only then is the sheet reported. A row written but not yet reported
survives a crash of the program (Windows has it) and may be lost in a power cut; that sheet is read again on
Continue, as any sheet not yet read. Measured before this: one fsync per sheet, 1,00,000 fsyncs a lakh.

**Flat memory.** The reading's rows are not kept: at the end ``write_in_order`` writes ``handwriting.jsonl`` in the
sheets' order from the checkpoint (before: every row in memory, ~5 KB a sheet, +0.5 GB a lakh).
"""

from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, Executor, Future, wait
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple, TypeVar

FSYNC_SECONDS = 0.5
FSYNC_ROWS = 64
REVOKED = "revoked"  # a checkpoint line {"crator": "revoked", "keys": [...]}: those sheets' earlier rows no longer count

T = TypeVar("T")


class CheckpointWriter:
    """Appends rows to the checkpoint; ``on_durable(row)`` is called for each row once it is fsynced (in order)."""

    def __init__(self, path: Path, on_durable: Callable[[Dict[str, Any]], None], seconds: float = FSYNC_SECONDS, rows: int = FSYNC_ROWS):
        self.path = Path(path)
        # Where this reading's rows begin (the file ends with a whole line: ``handwriting.end_partial_line``).
        self.start = self.path.stat().st_size if self.path.is_file() else 0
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

    def revoke(self, keys: Iterable[str]) -> None:
        """A line that takes back the rows of ``keys`` written before it (their sheets are read again): the reader's
        continue, the finish's partial keep and ``write_in_order`` drop them unless a later row comes. Fsynced now."""
        with self._lock:
            if self._closed.is_set():
                return
            self._handle.write(json.dumps({"crator": REVOKED, "keys": list(keys)}, ensure_ascii=False) + "\n")
            self._handle.flush()
            os.fsync(self._handle.fileno())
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


_REVOKED_FIRST = b'{"crator": "revoked"'


def revoked_keys(line: Any) -> Optional[List[str]]:
    """The keys a checkpoint line revokes (``CheckpointWriter.revoke``), or None when it is not such a line. ``line``:
    bytes, a str, or an already parsed object."""
    if isinstance(line, (bytes, bytearray)):
        if not bytes(line).startswith(_REVOKED_FIRST):
            return None
        try:
            line = json.loads(bytes(line).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
    elif isinstance(line, str):
        if not line.startswith(_REVOKED_FIRST.decode()):
            return None
        try:
            line = json.loads(line)
        except ValueError:
            return None
    if isinstance(line, dict) and line.get("crator") == REVOKED and isinstance(line.get("keys"), list):
        return [str(key) for key in line["keys"]]
    return None


class Revocation:
    """A card that gave a wrong answer (``hw_card.CardReader.wrong``): every sheet whose values came from it without
    their own batch checked is read again on the processor and its row replaced. ``note`` records such sheets as
    their readings come back; ``add`` writes a row, or holds it back once the card is known to be wrong;
    ``card_wrong`` revokes, in the checkpoint at once (fsynced), the rows of such sheets already written; ``again``
    gives the sheets to read again (held back and revoked). Thread-safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()  # taken before the writer's lock, never after it
        self._counted = threading.Lock()  # alone: the writer's fsync callback takes it under the writer's lock
        self.writer: Optional["CheckpointWriter"] = None
        self.wrong = False
        self._unchecked: set = set()
        self._written: List[Tuple[Any, str]] = []
        self._held: List[Any] = []
        self._revoked: set = set()  # keys whose new row must not count as one more sheet read

    def note(self, key: str, readings: Any) -> None:
        if getattr(readings, "card_unchecked", False):
            with self._lock:
                self._unchecked.add(key)

    def add(self, writer: "CheckpointWriter", item: Any, key: str, row: Dict[str, Any]) -> bool:
        """Write ``row`` (True), or hold it back to be read again (False)."""
        with self._lock:
            unchecked = key in self._unchecked
            if unchecked and self.wrong:
                self._held.append(item)
                return False
            writer.add(row)
            if unchecked:
                self._written.append((item, key))
            return True

    def card_wrong(self) -> None:
        # All under the lock: no row is written between the snapshot and the revoke line, and again() (so the re-reads)
        # waits until the line is on disk. The lock is taken before the writer's here as in add(); the writer's fsync
        # callback takes only _counted.
        with self._lock:
            if self.wrong:
                return
            self.wrong = True  # from now on add() holds such rows back: every row written before is in _written
            keys = [key for _item, key in self._written]
            with self._counted:
                self._revoked.update(keys)
            if self.writer is not None and keys:
                self.writer.revoke(keys)

    def counted_before(self, key: str) -> bool:
        """True once for a revoked sheet's new row: that sheet was already counted as read (the progress)."""
        with self._counted:
            if key in self._revoked:
                self._revoked.discard(key)
                return True
            return False

    def again(self) -> Tuple[List[Any], List[Any]]:
        """(held back, revoked): the sheets to read again on the processor."""
        with self._lock:
            if not self.wrong:
                return [], []
            return list(self._held), [item for item, _key in self._written]


_PATH_FIRST = b'{"path": '


def _row_path(body: bytes) -> str:
    """The ``path`` of a checkpoint row (rows begin with it; anything else is parsed whole)."""
    if body.startswith(_PATH_FIRST):
        value, _end = json.JSONDecoder().raw_decode(body[len(_PATH_FIRST):].decode("utf-8"))
        if isinstance(value, str):
            return value
    row = json.loads(body.decode("utf-8"))
    return str(row["path"]) if isinstance(row, dict) and row.get("path") else ""


def write_in_order(final_path: Path, keys: Iterable[str], kept: Dict[str, Dict[str, Any]], checkpoint: Path, start: int,
                   key_of: Callable[[str], str]) -> None:
    """``handwriting.jsonl`` in the sheets' order (``keys``) without holding a lakh of rows in memory (ADR-059): a row
    kept from before this reading (``kept``) as before, else the sheet's last row in the checkpoint after ``start``
    (this reading's), byte for byte as the checkpoint has it (both are ``json.dumps(row, ensure_ascii=False)``).
    A sheet with neither is left out, as before. Written to a temporary file and moved into place."""
    final_path = Path(final_path)
    index: Dict[str, Tuple[int, int]] = {}
    temp = final_path.with_suffix(".jsonl.tmp")
    with Path(checkpoint).open("rb") as handle:  # the writer created it
        handle.seek(start)
        offset = start
        for line in handle:
            body = line.rstrip(b"\r\n")
            if body:
                revoked = revoked_keys(body)
                if revoked is not None:
                    for key in revoked:
                        index.pop(key, None)
                    offset += len(line)
                    continue
                try:
                    path = _row_path(body)
                except (ValueError, KeyError, UnicodeDecodeError):
                    path = ""
                if path:
                    index[key_of(path)] = (offset, len(body))
            offset += len(line)
        with temp.open("wb") as out:
            for key in keys:
                row = kept.get(key)
                if row is not None:
                    out.write((json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8"))
                    continue
                where = index.get(key)
                if where is not None:
                    handle.seek(where[0])
                    out.write(handle.read(where[1]) + b"\n")
    os.replace(temp, final_path)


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
