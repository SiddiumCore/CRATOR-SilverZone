"""Seams for what another part of CRATOR adds to a run (ADR-056), kept tiny so that part only fills them in.

``skip_dir_for(scans_dir)``: the folders every listing of that scans folder leaves out (``sheet_list.list_sheets``'s
``skip_dir``), or None for none. The scans move (ADR-057) answers with its Processed_files / Error_files rule; until it
is part of this CRATOR, nothing is skipped and every listing is what it was.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

SkipDir = Callable[[Path], bool]


def skip_dir_for(scans_dir: object) -> Optional[SkipDir]:
    """The ``skip_dir`` predicate for listing ``scans_dir`` (None: every folder is listed)."""
    return None
