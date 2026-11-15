"""One-call evaluation of a finished CRATOR run.

``run_evaluation(output_dir)`` loads the run record (with handwriting results
and reviewer edits applied), the template and the saved evaluation config,
scores every sheet and writes the requested outputs next to the normal
results (or in another folder, ``files_dir``)::

    <output>/<folder>_Results.xlsx          (and/or _Results.csv)
    <output>/<folder>_Analysis.pdf          when report=True
    <output>/<folder>_Student_Reports.pdf   when student_reports=True
    <output>/<folder> Checked sheets/       when checked_sheets=True (one JPG per student)
    <output>/.crator/evaluation_result.json the full result dict (always in the run folder)

The config lives at ``<output>/.crator/evaluation.json``
(:func:`save_config` / :func:`load_config`). A grading process that is stopped
mid-write leaves a ``.tmp-<pid>`` file (or checked-sheets folder):
:func:`remove_temp_files` removes it.
"""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import time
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
CHECKED_STAGE = "Drawing checked sheets"  # progress messages: "<stage>" then "<stage>: 120 of 400"

PathLike = Union[str, Path]


class OutputFolderError(ValueError):
    """The folder chosen for the result files cannot be used (message for people)."""


def resolve_files_dir(output_dir: PathLike, files_dir: Optional[PathLike]) -> Optional[Path]:
    """Check (and create) the folder chosen for the result files.

    Returns None when the files go to the run folder itself (nothing chosen,
    or the run folder chosen). The folder must be a full path outside any
    ``.crator`` folder (CRATOR's own records); a missing folder is created
    when the folder that would contain it exists.
    """
    if files_dir is None or not str(files_dir).strip():
        return None
    path = Path(str(files_dir).strip()).expanduser()
    if not path.is_absolute():
        raise OutputFolderError("Choose a full folder path for the result files (for example D:\\Results).")

    def inside_records(candidate: Path) -> bool:
        return any(part.lower() == ".crator" for part in candidate.parts)

    if inside_records(path):
        raise OutputFolderError("Result files cannot be saved inside a .crator folder (CRATOR's own records). Choose another folder.")
    path = path.resolve()
    if inside_records(path):
        raise OutputFolderError("Result files cannot be saved inside a .crator folder (CRATOR's own records). Choose another folder.")
    if path == Path(output_dir).resolve():
        return None
    if path.exists() and not path.is_dir():
        raise OutputFolderError(f"{path} is a file, not a folder. Choose a folder for the result files.")
    if not path.exists():
        if not path.parent.is_dir():
            raise OutputFolderError(f"The folder {path} cannot be created because {path.parent} does not exist.")
        try:
            path.mkdir()
        except OSError as exc:
            raise OutputFolderError(f"The folder {path} could not be created: {exc.strerror or exc}") from None
    try:
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError:
        raise OutputFolderError(f"CRATOR cannot write to {path}. Choose another folder.") from None
    return path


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
    try:
        with temp.open("w", encoding="utf-8") as handle:
            if compact:
                json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
            else:
                json.dump(payload, handle, ensure_ascii=False, indent=1)
        from src.generic.patient_io import replace_patiently

        replace_patiently(temp, path)  # refused while Evaluate's screen reads the grading record: tried again
    except BaseException:
        _discard(temp)
        raise


def _discard(temp: Path) -> None:
    """Remove a half-written temporary file (a failure to do so must not hide the real error)."""
    try:
        temp.unlink(missing_ok=True)
    except OSError:
        pass


# Every file a grading writes is built as "<name>.tmp-<pid>" beside it and moved
# into place when complete (Excel and PDF: "<stem>.tmp-<pid>.<ext>", see
# excel_results and report_pdf). A grading process that is stopped mid-write
# leaves that file behind: these find it again.
_STALE_TEMP_SECONDS = 3600  # no single file takes this long to write


def temp_file_paths(output_dir: PathLike, files_dir: Optional[PathLike], pid: int) -> List[Path]:
    """The temporary files grading process ``pid`` may have left (``files_dir``: None = the run folder)."""
    output_dir = Path(output_dir)
    target = Path(files_dir) if files_dir else output_dir
    stem = result_stem(output_dir)
    return [
        target / f"{stem}_Results.tmp-{pid}.xlsx",
        target / f"{stem}_Results.csv.tmp-{pid}",
        target / f"{stem}_Analysis.tmp-{pid}.pdf",
        target / f"{stem}_Student_Reports.tmp-{pid}.pdf",
        run_dir(output_dir) / f"{RESULT_FILE}.tmp-{pid}",
    ]


def remove_temp_files(output_dir: PathLike, files_dir: Optional[PathLike], pid: int, wait: float = 5.0) -> List[Path]:
    """Delete the temporary files of a grading process that was stopped; returns the files removed.

    Only the exact names :func:`temp_file_paths` lists are touched, never the
    result files themselves. A process that was just terminated can hold its
    file for a moment, so a locked file is tried again for up to ``wait`` seconds.
    The checked-sheets folder it was building is deleted too, and a previous
    checked-sheets folder it had moved aside to swap the new one in is put back.
    """
    from src.scoring.checked_sheets import cleanup as cleanup_checked

    target = Path(files_dir) if files_dir else Path(output_dir)
    removed: List[Path] = cleanup_checked(target, result_stem(Path(output_dir)), pid, wait=wait)
    pending = [path for path in temp_file_paths(output_dir, files_dir, pid) if path.exists()]
    deadline = time.monotonic() + wait
    while pending:
        locked = []
        for path in pending:
            try:
                path.unlink()
                removed.append(path)
            except FileNotFoundError:
                pass
            except OSError:
                locked.append(path)
        if not locked or time.monotonic() >= deadline:
            break
        pending = locked
        time.sleep(0.2)
    return removed


def _remove_stale_temp_files(output_dir: Path, target_dir: Path) -> None:
    """Temporary files (and checked-sheets folders) an earlier grading left when it was killed mid-write (older than an hour)."""
    stem = re.escape(result_stem(output_dir))
    places = (
        (target_dir, re.compile(rf"{stem}_(?:Results\.tmp-\d+\.xlsx|Results\.csv\.tmp-\d+|Analysis\.tmp-\d+\.pdf|Student_Reports\.tmp-\d+\.pdf)")),
        (run_dir(output_dir), re.compile(rf"{re.escape(RESULT_FILE)}\.tmp-\d+")),
    )
    now = time.time()
    for folder, pattern in places:
        try:
            with os.scandir(folder) as listing:
                entries = list(listing)
        except OSError:
            continue
        for entry in entries:
            if not pattern.fullmatch(entry.name):
                continue
            try:
                if entry.is_file(follow_symlinks=False) and now - entry.stat().st_mtime > _STALE_TEMP_SECONDS:
                    os.unlink(entry.path)
            except OSError:
                pass
    from src.scoring.checked_sheets import remove_stale

    remove_stale(target_dir, result_stem(output_dir), _STALE_TEMP_SECONDS)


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
              "Percentile", "Grade", "Result", "Flags",
              # Added at the end so every earlier column keeps its position for imports (inspection S1).
              "Multiple marks", "Invalid"]
    temp = path.with_name(f"{path.name}.tmp-{os.getpid()}")
    try:
        with temp.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            for student in ranked_students(result):
                body = student.get("sections") or {}
                totals = {key: sum(int((body.get(name) or {}).get(key, 0)) for name in sections)
                          for key in ("correct", "wrong", "blank", "multi", "invalid")}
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
                    totals["multi"], totals["invalid"],
                ])
        os.replace(temp, path)
    except BaseException:
        _discard(temp)
        raise
    return path


def run_evaluation(
    output_dir: PathLike,
    config: Optional[Mapping[str, Any]] = None,
    formats: Sequence[str] = ("xlsx",),
    report: bool = False,
    student_reports: bool = False,
    progress: Optional[Callable[[str], None]] = None,
    files_dir: Optional[PathLike] = None,
    checked_sheets: bool = False,
    checked_workers: Optional[int] = None,
    checked_width: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate a finished run and write its result files.

    ``config`` defaults to the saved config, then to :func:`default_config`.
    ``formats`` may contain ``"xlsx"`` and/or ``"csv"``. PDF problems do not
    fail the evaluation: they are reported in ``warnings``. The Excel, CSV and
    PDF files go to ``files_dir`` (checked by :func:`resolve_files_dir`;
    default: the run folder); the evaluation record stays in the run's
    ``.crator`` folder.

    ``checked_sheets``: also write ``<stem> Checked sheets/`` there, one JPG
    per student (src/scoring/checked_sheets.py), drawn by ``checked_workers``
    processes (default: one per logical processor but one) at
    ``checked_width`` pixels (default: from the scans). Its problems are
    warnings too.

    Returns ``{"paths": {...}, "summary": result["summary"], "warnings": [...]}``.
    """
    output_dir = Path(output_dir)
    from src.licensing.runtime import require_evaluation

    require_evaluation(output_dir)
    target_dir = resolve_files_dir(output_dir, files_dir) or output_dir
    _remove_stale_temp_files(output_dir, target_dir)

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
    if run_summary.get("intelligenceColumns"):
        # In-house: which reading these grades used (the batch's Intelligence switch at grading time).
        from src.generic.runstore import intelligence_on

        result["meta"]["intelligence"] = intelligence_on(run_summary)

    stem = result_stem(output_dir)
    paths: Dict[str, Optional[str]] = {}
    wanted = [str(item).lower() for item in formats]
    unknown = [item for item in wanted if item not in SUPPORTED_FORMATS]
    if unknown:
        warnings.append(f"Unknown result format(s) ignored: {', '.join(unknown)}")
    if "xlsx" in wanted:
        stage("Writing Excel results")
        from src.scoring.excel_results import write_results_xlsx

        paths["xlsx"] = str(write_results_xlsx(target_dir / f"{stem}_Results.xlsx", result, run_info))
    if "csv" in wanted:
        paths["csv"] = str(write_results_csv(target_dir / f"{stem}_Results.csv", result))
    if report:
        stage("Writing analysis report")
        try:
            from src.scoring.report_pdf import write_analysis_pdf

            paths["pdf"] = str(write_analysis_pdf(target_dir / f"{stem}_Analysis.pdf", result, run_info))
        except Exception as exc:  # the workbook is the primary output
            paths["pdf"] = None
            warnings.append(f"The analysis PDF could not be written: {exc}")
    if student_reports:
        stage("Writing student report cards")
        try:
            from src.scoring.report_pdf import write_student_reports_pdf

            paths["studentPdf"] = str(
                write_student_reports_pdf(target_dir / f"{stem}_Student_Reports.pdf", result, run_info)
            )
        except Exception as exc:
            paths["studentPdf"] = None
            warnings.append(f"The student report cards could not be written: {exc}")
    if checked_sheets:
        stage(CHECKED_STAGE)
        last_report = [0.0]

        stopped: List[BaseException] = []

        def drawn(done: int, total: int) -> None:
            now = time.monotonic()
            if done >= total or now - last_report[0] >= 0.25:
                last_report[0] = now
                try:
                    stage(f"{CHECKED_STAGE}: {done:,} of {total:,}")
                except BaseException as exc:  # the caller stopped the grading
                    stopped.append(exc)
                    raise

        try:
            from src.scoring.checked_sheets import write_checked_sheets

            workers = checked_workers or max(1, (os.cpu_count() or 2) - 1)
            checked = write_checked_sheets(output_dir, result, sheets, target_dir, stem, workers=workers,
                                           width=checked_width, progress=drawn,
                                           stamp=result["meta"]["evaluatedAt"])
            paths["checked"] = checked["dir"]
            warnings.extend(checked["warnings"])
        except Exception as exc:  # the workbook is the primary output
            if stopped:
                # A stop raised by the progress callback is the caller's, not a drawing problem:
                # it ends the grading instead of becoming a warning (inspection S3, 24 Oct 2026).
                raise
            paths["checked"] = None
            warnings.append(f"The checked sheets could not be written: {exc}")
    stage("Saving evaluation record")
    result_path = run_dir(output_dir) / RESULT_FILE
    _write_json_atomic(result_path, result, compact=True)
    paths["result"] = str(result_path)
    all_warnings = list(dict.fromkeys(warnings + list(result.get("warnings") or [])))
    return {"paths": paths, "summary": result["summary"], "warnings": all_warnings}
