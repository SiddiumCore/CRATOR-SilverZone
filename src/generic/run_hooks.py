"""Seams for what another part of CRATOR adds to a run (ADR-056), kept tiny so that part only fills them in.

``skip_dir_for(scans_dir)``: the folders every listing of that scans folder leaves out (``sheet_list.list_sheets``'s
``skip_dir``), or None for none. The scans move (ADR-057) answers with its rule: a folder named Processed_files or
Error_files (any case, at any depth) or holding the move's marker file, where an earlier batch's scans were moved.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

SkipDir = Callable[[Path], bool]


def skip_dir_for(scans_dir: object) -> Optional[SkipDir]:
    """The ``skip_dir`` predicate for listing ``scans_dir``: no look at the disk per file, one look for the marker per
    folder (``sheet_files.skip_rule``). The same answer for the folder resolved (the run's listing) and as the screen
    gave it (the JPG walk, the plan, Test samples)."""
    from src.generic.sheet_files import skip_rule

    return skip_rule(root=scans_dir)
