"""Grading in a separate process.

Big gradings (tens of thousands of students, report cards) are CPU-bound
Python; run in the agent process they compete for the GIL and slow every API
call. A spawned child keeps the agent responsive and can be stopped at once.
"""

from __future__ import annotations

import traceback
from typing import Any, Dict, List, Optional


def evaluation_worker(output_dir: str, config: Optional[Dict[str, Any]], formats: List[str], report: bool, student_reports: bool, queue, files_dir: Optional[str] = None) -> None:
    """Child-process entry: run the evaluation, report progress and the outcome on ``queue``.

    ``files_dir`` is the folder for the Excel/CSV/PDF files (None: the run folder).
    """
    try:
        from src.scoring.pipeline import run_evaluation
        from src.utils.power import keep_full_speed

        keep_full_speed()  # Windows: not throttled onto the efficiency cores (src/utils/power.py)
        outcome = run_evaluation(
            output_dir,
            config=config,
            formats=formats,
            report=report,
            student_reports=student_reports,
            progress=lambda message: queue.put(("progress", message)),
            files_dir=files_dir,
        )
        queue.put(("done", outcome))
    except BaseException as exc:  # report everything; the parent decides
        queue.put(("error", f"{exc.__class__.__name__}: {exc}"[:600], traceback.format_exc()[-2000:]))
