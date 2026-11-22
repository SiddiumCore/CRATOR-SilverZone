"""A run's sheet records, written as they are read (ADR-056).

The runner used to keep every record in memory until the last sheet was read (22 KB of Python objects a sheet: 2.5 GB
for 1,09,080 sheets, measured 14 November 2026) and write ``sheets.jsonl`` once at the end. Now each record is written
to ``sheets.partial.jsonl`` in the run's staging folder as soon as it comes back, in the order the readers finish; only
where each one is (offset and length) stays in memory. At the end the records are copied into ``sheets.jsonl`` in sheet
order: the same lines, byte for byte, as before. A stopped or failed run commits nothing (its staging folder is not
swapped in), as before; a stopped run leaves nothing either: the agent removes its staging folder, the partial file
with it (ADR-056 item 4; the task master's ruling, review F11).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

PARTIAL_NAME = "sheets.partial.jsonl"


def record_line(record: Dict[str, Any]) -> bytes:
    """One record as ``sheets.jsonl`` holds it (runner.GenericRun._run wrote exactly this)."""
    return (json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


class RecordSink:
    """``add`` each record as it is read; ``write_ordered`` the final ``sheets.jsonl``. ``counts`` are the status counts
    run.json reports (with both readings: the policy's status, as the batch opens with Intelligence on)."""

    def __init__(self, run_dir: Path, intelligence: bool = False) -> None:
        self.path = Path(run_dir) / PARTIAL_NAME
        self.intelligence = bool(intelligence)
        self._handle = self.path.open("wb")
        self._where: Dict[int, Tuple[int, int, str]] = {}  # i -> (offset, length, counted status)
        self.counts: Dict[str, int] = {"ok": 0, "review": 0, "error": 0}
        self._oriented: Dict[int, str] = {}  # i -> "turned" or "unsure" (ADR-063): only those sheets

    def __len__(self) -> int:
        return len(self._where)

    def __contains__(self, index: int) -> bool:
        return index in self._where

    def status_of(self, record: Dict[str, Any]) -> str:
        status = record["status"]
        if self.intelligence:
            status = (record.get("ai") or {}).get("status") or status
        return status

    def add(self, record: Dict[str, Any]) -> None:
        line = record_line(record)
        offset = self._handle.tell()
        self._handle.write(line)
        self._handle.flush()
        index = int(record["i"])
        previous = self._where.get(index)
        if previous is not None:  # read again (a dropped sheet): the later record counts, as before
            self.counts[previous[2]] -= 1
        status = self.status_of(record)
        self._where[index] = (offset, len(line), status)
        self.counts[status] = self.counts.get(status, 0) + 1
        oriented = "turned" if record.get("turned") else ("unsure" if record.get("orient") is not None else None)
        if oriented:
            self._oriented[index] = oriented
        else:
            self._oriented.pop(index, None)

    def orientation_counts(self) -> Tuple[int, int]:
        """``(turned, unsure)``: sheets read upright from a scan turned 180 degrees, and sheets the upside-down test
        could not decide (ADR-063)."""
        values = list(self._oriented.values())
        return values.count("turned"), values.count("unsure")

    def read(self, index: int) -> Optional[Dict[str, Any]]:
        """The record of sheet ``index`` as written (None when it has none yet)."""
        where = self._where.get(index)
        if where is None:
            return None
        self._handle.flush()
        with self.path.open("rb") as handle:
            handle.seek(where[0])
            return json.loads(handle.read(where[1]).decode("utf-8"))

    def write_ordered(self, target: Path) -> int:
        """Copy the records into ``target`` in sheet order; returns how many."""
        self._handle.flush()
        target = Path(target)
        with self.path.open("rb") as source, target.open("wb") as out:
            for index in sorted(self._where):
                offset, length, _status = self._where[index]
                source.seek(offset)
                out.write(source.read(length))
        return len(self._where)

    def close(self, remove: bool = False) -> None:
        try:
            self._handle.close()
        except OSError:
            pass
        if remove:
            try:
                os.remove(self.path)
            except OSError:
                pass
