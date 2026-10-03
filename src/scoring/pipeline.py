"""One-call evaluation of a finished CRATOR run.

``run_evaluation(output_dir)`` loads the run record (with handwriting results
and reviewer edits applied), the template and the saved evaluation config,
scores every sheet and writes the requested outputs next to the normal
results::

    <output>/<folder>_Results.xlsx          (and/or _Results.csv)
    <output>/<folder>_Analysis.pdf          when report=True
    <output>/<folder>_Student_Reports.pdf   when student_reports=True
    <output>/.crator/evaluation_result.json the full result dict

The config lives at ``<output>/.crator/evaluation.json``
(:func:`save_config` / :func:`load_config`).
"""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from src.generic.export import result_stem
from src.generic.runstore import load_run, load_template_meta, run_dir
from src.scoring.config import default_config, normalize_config
from src.scoring.engine import evaluate, ranked_students

CONFIG_FILE = "evaluation.json"
RESULT_FILE = "evaluation_result.json"
SUPPORTED_FORMATS = ("xlsx", "csv")

PathLike = Union[str, Path]


def _template(output_dir: Path) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """``(meta, questions_meta, warnings)`` for the run's template."""
    from src.generic.fields import TemplateModelError, import_legacy, question_columns

    try:
        document, meta = load_template_meta(output_dir)
    except (OSError, json.JSONDecodeError) as exc:
        return None, [], [f"The run's template could not be read ({exc.__class__.__name__}); options are not checked"]
    try:
        if meta is None:
            meta = import_legacy(document).get("crator")
        return meta, question_columns(meta) if meta else [], []
    except (TemplateModelError, KeyError, TypeError, ValueError) as exc:
        return meta, [], [f"The run's template could not be interpreted ({exc}); options are not checked"]


def _write_json_atomic(path: Path, payload: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    with temp.open("w", encoding="utf-8") as handle:
        if compact:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(payload, handle, ensure_ascii=False, indent=1)
    os.replace(temp, path)


def config_path(output_dir: PathLike) -> Path:
    return run_dir(Path(output_dir)) / CONFIG_FILE


def load_config(output_dir: PathLike, warnings: Optional[List[str]] = None) -> Optional[Dict[str, Any]]:
    """The saved, normalised config of a run, or None when none was saved.

    Raises :class:`~src.scoring.config.EvaluationConfigError` for an unusable
    file; recoverable problems are appended to ``warnings``.
    """
    path = config_path(output_dir)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        from src.scoring.config import EvaluationConfigError

        raise EvaluationConfigError(f"The saved evaluation settings are damaged: {exc}") from None
    _meta, questions_meta, template_warnings = _template(Path(output_dir))
    if warnings is not None:
        warnings.extend(template_warnings)
    return normalize_config(raw, questions_meta, warnings)


def save_config(output_dir: PathLike, config: Mapping[str, Any], warnings: Optional[List[str]] = None) -> Dict[str, Any]:
    """Validate, normalise and save a config; returns the normalised config."""
    output_dir = Path(output_dir)
    if not run_dir(output_dir).is_dir():
        from src.generic.runstore import RunNotFound

        raise RunNotFound(f"No CRATOR results were found in {output_dir}")
    _meta, questions_meta, template_warnings = _template(output_dir)
    if warnings is not None:
        warnings.extend(template_warnings)
    normalized = normalize_config(config, questions_meta, warnings)
    _write_json_atomic(config_path(output_dir), normalized)
    return normalized


def write_results_csv(path: Path, result: Mapping[str, Any]) -> Path:
    """Flat results table (one row per student, ranked) as UTF-8 CSV for Excel."""
    from src.scoring.excel_results import STUDENT_FLAG_TEXT

    config = result["config"]
    sections = [section["name"] for section in result.get("sections") or []]
    student_columns = list(config.get("studentColumns") or [])
    group_by = config["ranking"].get("groupBy")
    header = ["Rank", *(["Group", "Group Rank"] if group_by else []), *student_columns, "File", "Set",
              *[f"{name} Marks" for name in sections], "Correct", "Wrong", "Blank", "Total", "Max", "Percent",
              "Percentile", "Grade", "Result", "Flags"]
    temp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    with temp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for student in ranked_students(result):
            body = student.get("sections") or {}
            totals = {key: sum(int((body.get(name) or {}).get(key, 0)) for name in sections)
                      for key in ("correct", "wrong", "blank")}
            writer.writerow([
                student.get("rank") if student.get("rank") is not None else "",
                *([student.get("group") or "", student.get("groupRank") or ""] if group_by else []),
                *[student["values"].get(name, "") for name in student_columns],
                student.get("file", ""),
                student.get("set") or student.get("setValue") or "",
                *[(body.get(name) or {}).get("marks", "") for name in sections],
                totals["correct"], totals["wrong"], totals["blank"],
                student.get("total", ""), student.get("max", ""), student.get("percent", ""),
                "" if student.get("percentile") is None else student["percentile"],
                student.get("grade") or "",
                "" if student.get("pass") is None else ("Pass" if student["pass"] else "Fail"),
                "; ".join(STUDENT_FLAG_TEXT.get(flag, flag) for flag in student.get("flags") or []),
            ])
    os.replace(temp, path)
    return path


def run_evaluation(
    output_dir: PathLike,
    config: Optional[Mapping[str, Any]] = None,
    formats: Sequence[str] = ("xlsx",),
    report: bool = False,
    student_reports: bool = False,
    progress: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Evaluate a finished run and write its result files.

    ``config`` defaults to the saved config, then to :func:`default_config`.
    ``formats`` may contain ``"xlsx"`` and/or ``"csv"``. PDF problems do not
    fail the evaluation: they are reported in ``warnings``.

    Returns ``{"paths": {...}, "summary": result["summary"], "warnings": [...]}``.
    """
    output_dir = Path(output_dir)

    def stage(message: str) -> None:
        if progress:
            progress(message)

    stage("Loading results")
    run_summary, sheets = load_run(output_dir)
    meta, questions_meta, warnings = _template(output_dir)
    if config is None:
        config = load_config(output_dir, warnings=[])
    if config is None:
        config = default_config(meta)
        warnings.append("No evaluation settings were saved for this run; default settings were used")
    stage("Scoring answer sheets")
    result = evaluate(sheets, config, questions_meta)
    now = datetime.now()
    run_info = dict(run_summary)
    run_info["evaluatedAt"] = now.strftime("%d %b %Y, %H:%M")
    result["meta"] = {
        "evaluatedAt": datetime.now(timezone.utc).isoformat(),
        "templateName": run_summary.get("templateName"),
        "outputDir": str(output_dir),
    }

    stem = result_stem(output_dir)
    paths: Dict[str, Optional[str]] = {}
    wanted = [str(item).lower() for item in formats]
    unknown = [item for item in wanted if item not in SUPPORTED_FORMATS]
    if unknown:
        warnings.append(f"Unknown result format(s) ignored: {', '.join(unknown)}")
    if "xlsx" in wanted:
        stage("Writing Excel results")
        from src.scoring.excel_results import write_results_xlsx

        paths["xlsx"] = str(write_results_xlsx(output_dir / f"{stem}_Results.xlsx", result, run_info))
    if "csv" in wanted:
        paths["csv"] = str(write_results_csv(output_dir / f"{stem}_Results.csv", result))
    if report:
        stage("Writing analysis report")
        try:
            from src.scoring.report_pdf import write_analysis_pdf

            paths["pdf"] = str(write_analysis_pdf(output_dir / f"{stem}_Analysis.pdf", result, run_info))
        except Exception as exc:  # the workbook is the primary output
            paths["pdf"] = None
            warnings.append(f"The analysis PDF could not be written: {exc}")
    if student_reports:
        stage("Writing student report cards")
        try:
            from src.scoring.report_pdf import write_student_reports_pdf

            paths["studentPdf"] = str(
                write_student_reports_pdf(output_dir / f"{stem}_Student_Reports.pdf", result, run_info)
            )
        except Exception as exc:
            paths["studentPdf"] = None
            warnings.append(f"The student report cards could not be written: {exc}")
    stage("Saving evaluation record")
    result_path = run_dir(output_dir) / RESULT_FILE
    _write_json_atomic(result_path, result, compact=True)
    paths["result"] = str(result_path)
    all_warnings = list(dict.fromkeys(warnings + list(result.get("warnings") or [])))
    return {"paths": paths, "summary": result["summary"], "warnings": all_warnings}
