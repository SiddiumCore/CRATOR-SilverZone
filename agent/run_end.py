"""The one call at the very end of a run (ADR-056), for work that starts after it (the scans move, ADR-057).

The watcher of a sheet run calls ``after_run`` last: after the finish process exited (and, when it ended well, the batch
is registered), whatever the outcome. What answers it is set with ``set_after_run``; without anything set it does
nothing. It never holds up the result files or the Results screen: it is called after both, and an error in it is
logged, never raised.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Callable, Dict, Optional

AfterRun = Callable[..., Any]
_hook: Optional[AfterRun] = None


def set_after_run(hook: Optional[AfterRun]) -> None:
    """``hook(batch_dir, run_id, scans_dir, choice, outcome, wait_for)``; None removes it."""
    global _hook
    _hook = hook


def after_run(batch_dir: Path, run_id: Optional[str], scans_dir: Path, choice: Optional[Dict[str, Any]], outcome: str,
              wait_for: Optional[Callable[[], bool]] = None) -> Any:
    """``outcome``: the run's final state ("done", "stopped", "error"; "done" only when the finish process exited 0).
    ``choice``: what the run was asked to do afterwards (None: nothing). ``wait_for()``: True once the run's other readers
    of the scans (its JPG copies) are done."""
    if _hook is None:
        return None
    try:
        return _hook(Path(batch_dir), run_id, Path(scans_dir), choice, outcome, wait_for)
    except Exception:
        logging.getLogger(__name__).exception("The work after the run could not start")
        return None
