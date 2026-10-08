"""Grading in a separate process.

Big gradings (tens of thousands of students, report cards) are CPU-bound
Python; run in the agent process they compete for the GIL and slow every API
call. A spawned child keeps the agent responsive and can be stopped at once.
"""

from __future__ import annotations

import traceback
from typing import Any, Dict, List, Optional

from src.engine.template_documents import TemplateCodec, register_codec


def checked_sheet_workers() -> int:
    """Processes that draw checked sheets: every logical processor but the system's (agent/cpu_budget.py)."""
    from agent.cpu_budget import calculate_cpu_budget

    return calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).max_omr_threads


def evaluation_worker(output_dir: str, config: Optional[Dict[str, Any]], formats: List[str], report: bool, student_reports: bool, queue, files_dir: Optional[str] = None,
                      checked_sheets: bool = False, checked_width: Optional[int] = None,
                      codec: Optional[TemplateCodec] = None) -> None:
    """Child-process entry: run the evaluation, report progress and the outcome on ``queue``.

    ``files_dir`` is the folder for the Excel/CSV/PDF files (None: the run folder).
    ``checked_sheets``: also draw one checked image per student, on all cores.
    """
    try:
        from src.build_info import licensing_enforced

        if licensing_enforced():
            from src.licensing.client import LicenceError
            from src.licensing.manager import LicenceManager

            manager = LicenceManager()
            manager.load_local()
            allowed, reason = manager.can_scan()
            if not allowed:
                raise LicenceError(reason or "unlicensed")
        if codec is not None:
            register_codec(codec)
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
            checked_sheets=checked_sheets,
            checked_workers=checked_sheet_workers() if checked_sheets else None,
            checked_width=checked_width,
        )
        queue.put(("done", outcome))
    except BaseException as exc:  # report everything; the parent decides
        queue.put(("error", f"{exc.__class__.__name__}: {exc}"[:600], traceback.format_exc()[-2000:]))
