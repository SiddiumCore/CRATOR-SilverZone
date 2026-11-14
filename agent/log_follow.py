"""The last progress line of a log that grows, read as it grows (ADR-056).

Every status poll of the Process screen (every 0.7 s) read the handwriting reader's whole log and matched every line,
for the last one: the reader writes a line per sheet, so a poll cost 131 ms at 1,09,080 sheets (measured 14 November
2026) and grew all run long. ``LastMatch`` remembers how far it read each log and reads only what was added since
(with a little before it, so a line written in two parts is still found whole).
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

OVERLAP = 4096  # bytes read again before the new part: a line the last read cut in two


class LastMatch:
    """``last(path)``: the groups of the last match of ``pattern`` in the file, or None when it has none yet."""

    def __init__(self, pattern: "re.Pattern[str]") -> None:
        self.pattern = pattern
        self._lock = threading.Lock()
        # path -> (identity of the file, bytes read, last groups)
        self._seen: Dict[str, Tuple[Tuple[int, int], int, Optional[tuple]]] = {}

    def last(self, path: Path) -> Optional[tuple]:
        key = str(path)
        try:
            stat = os.stat(path)
        except OSError:
            with self._lock:
                self._seen.pop(key, None)
            return None
        identity = (getattr(stat, "st_ino", 0), getattr(stat, "st_ctime_ns", 0))
        with self._lock:
            known = self._seen.get(key)
        if known is not None and known[0] == identity and known[1] <= stat.st_size:
            start, groups = known[1], known[2]
        else:  # a new log (a new run writes it again): from the beginning
            start, groups = 0, None
        if start == stat.st_size and known is not None:
            return groups
        begin = max(0, start - OVERLAP)
        try:
            with open(path, "rb") as handle:
                handle.seek(begin)
                chunk = handle.read(stat.st_size - begin)
        except OSError:
            return groups
        found = None
        for found in self.pattern.finditer(chunk.decode("utf-8", errors="ignore")):
            pass
        if found is not None:
            groups = found.groups()
        with self._lock:
            self._seen[key] = (identity, begin + len(chunk), groups)
        return groups
