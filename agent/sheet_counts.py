"""The number of sheets in a scans folder, counted in the background for the Process screen (ADR-056).

The batch's name needs only the folders directly in the scans folder (bundles.plan_batch_quick), so Start is enabled at
once; the number of sheets is counted meanwhile, one count per folder at a time, and the screen asks how far it got
("counting sheets: 34,000"). A count is reused for COUNT_KEPT seconds; after that the folder is counted again.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

COUNT_KEPT = 30.0  # seconds a finished count answers for its folder


class _Count:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.found = 0
        self.sheets: Optional[int] = None
        self.error: Optional[str] = None
        self.ended: Optional[float] = None

    def run(self) -> None:
        from src.generic.run_hooks import skip_dir_for
        from src.generic.sheet_list import list_sheets

        def seen(count: int) -> None:
            self.found = count

        try:
            self.sheets = len(list_sheets(self.folder, skip_dir=skip_dir_for(self.folder), progress=seen))
            self.found = self.sheets
        except OSError as exc:
            self.error = f"The scans folder could not be read: {exc}"
        finally:
            self.ended = time.monotonic()

    def answer(self) -> Dict[str, Any]:
        if self.error:
            return {"state": "error", "found": self.found, "sheets": None, "error": self.error}
        if self.sheets is None:
            return {"state": "counting", "found": self.found, "sheets": None}
        return {"state": "done", "found": self.sheets, "sheets": self.sheets}


class SheetCounts:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: Dict[str, _Count] = {}

    def get(self, folder: Path) -> Dict[str, Any]:
        """How far the count of ``folder`` got; starts one when there is none (or the last one is old)."""
        key = os.path.normcase(os.path.abspath(str(folder)))
        with self._lock:
            count = self._counts.get(key)
            if count is None or (count.ended is not None and time.monotonic() - count.ended > COUNT_KEPT):
                count = self._counts[key] = _Count(Path(folder))
                threading.Thread(target=count.run, name="crator-sheet-count", daemon=True).start()
            for other in [k for k, c in self._counts.items() if c.ended is not None and time.monotonic() - c.ended > 10 * COUNT_KEPT]:
                self._counts.pop(other, None)
            return count.answer()

    def forget(self, folder: Path) -> None:
        """Drop the counts of ``folder``, of folders in it and of folders holding it, however each was spelled (a
        junction, another case): its contents changed (the scans moved out of it, ADR-057), so the next ask counts again."""

        def real(path: object) -> str:
            try:
                return os.path.normcase(os.path.realpath(os.path.abspath(str(path))))
            except (OSError, ValueError):
                return os.path.normcase(os.path.abspath(str(path)))

        def related(one: str, other: str) -> bool:
            return one == other or one.startswith(other.rstrip("\\/") + os.sep) or other.startswith(one.rstrip("\\/") + os.sep)

        changed = real(folder)
        with self._lock:
            for key in [key for key, count in self._counts.items() if related(real(count.folder), changed)]:
                self._counts.pop(key, None)
