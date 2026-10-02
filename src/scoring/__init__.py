"""CRATOR evaluation: answer keys, marking, ranking, item analysis and reports.

Evaluation runs after OMR reading has finished, on the run record written by
the engine (``src.generic.runstore``), so reading speed is unaffected.

Light modules (config, engine) are imported eagerly; the Excel/PDF writers and
key I/O are loaded on first use so ``import src.scoring`` stays fast and never
pulls in reportlab or matplotlib.
"""

from __future__ import annotations

import importlib
from typing import Any

from src.scoring.config import (
    AnswerKey,
    AnswerSyntaxError,
    EvaluationConfigError,
    default_config,
    normalize_config,
    parse_answer,
    scheme_summary,
    validate_config,
)
from src.scoring.engine import VERDICTS, evaluate, ranked_students

_LAZY = {
    "key_template_xlsx": "src.scoring.keys",
    "import_key": "src.scoring.keys",
    "key_from_sheet": "src.scoring.keys",
    "KeyImportError": "src.scoring.keys",
    "write_results_xlsx": "src.scoring.excel_results",
    "write_analysis_pdf": "src.scoring.report_pdf",
    "write_student_reports_pdf": "src.scoring.report_pdf",
    "run_evaluation": "src.scoring.pipeline",
    "save_config": "src.scoring.pipeline",
    "load_config": "src.scoring.pipeline",
}

__all__ = [
    "AnswerKey",
    "AnswerSyntaxError",
    "EvaluationConfigError",
    "VERDICTS",
    "default_config",
    "evaluate",
    "normalize_config",
    "parse_answer",
    "ranked_students",
    "scheme_summary",
    "validate_config",
    *_LAZY,
]


def __getattr__(name: str) -> Any:
    module_name = _LAZY.get(name)
    if module_name is None:
        raise AttributeError(f"module 'src.scoring' has no attribute '{name}'")
    value = getattr(importlib.import_module(module_name), name)
    globals()[name] = value
    return value
