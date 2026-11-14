"""Evaluation API: answer keys, marking settings, scoring jobs and results.

All routes take a results folder (``dir``) that must already be known to the
run registry, exactly like the review routes in ``agent.api``. Scoring runs as
a background job; its full result is cached in memory so the dashboard can page
through students without re-reading ``evaluation_result.json``.
"""

from __future__ import annotations

from src.licensing import metrics
from agent.usage_events import exported

import contextlib
import hashlib
import json
import re
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, registered_codec
from src.generic import runstore

SUMMARY_FILE = "evaluation_summary.json"
MAX_KEY_BYTES = 20 * 1024 * 1024
# Files of the last grading that /open may open, with the extensions they must have.
OPENABLE_FILES = {"xlsx": (".xlsx",), "csv": (".csv",), "pdf": (".pdf",), "studentPdf": (".pdf",)}
# Folders of the last grading that /open may open, with the ending their name must have.
OPENABLE_FOLDERS = {"checked": " Checked sheets"}


def _error(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def _attachment(filename: str, fallback: str, disposition: str = "attachment") -> str:
    """Content-Disposition for a download whose name may hold any characters (a Hindi folder name).

    Header values must be Latin-1: an ASCII ``filename`` (non-ASCII characters
    dropped, ``fallback`` when nothing is left) plus the real name as
    ``filename*`` (RFC 6266), which browsers prefer. ``disposition``:
    ``attachment`` (save) or ``inline`` (show; saved under that name).
    """
    ascii_name = " ".join("".join(ch for ch in filename if 32 <= ord(ch) < 127 and ch not in '"\\').split()).strip(" -.")
    return f"{disposition}; filename=\"{ascii_name or fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


class ResultCache:
    """Parsed evaluation results keyed by folder, refreshed when the file changes."""

    def __init__(self, size: int = 2) -> None:
        self._lock = threading.Lock()
        self._entries: Dict[str, Any] = {}
        self._size = size

    def load(self, folder: Path) -> Optional[Dict[str, Any]]:
        from src.scoring.pipeline import RESULT_FILE

        path = runstore.run_dir(folder) / RESULT_FILE
        try:
            stat = path.stat()
        except OSError:
            return None
        key = str(folder)
        signature = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            cached = self._entries.get(key)
            if cached and cached[0] == signature:
                return cached[1]
        with path.open("r", encoding="utf-8") as handle:
            result = json.load(handle)
        ranked = sorted(
            result.get("students") or [],
            key=lambda s: (s.get("rank") is None, s.get("rank") if s.get("rank") is not None else 0, s.get("index", 0)),
        )
        result["_ranked"] = ranked
        with self._lock:
            self._entries.pop(key, None)
            self._entries[key] = (signature, result)
            while len(self._entries) > self._size:
                self._entries.pop(next(iter(self._entries)))
        return result


def _student_public(student: Dict[str, Any], columns: List[str]) -> Dict[str, Any]:
    values = student.get("values") or {}
    return {
        "index": student.get("index"),
        "file": student.get("file"),
        "id": student.get("id"),
        "status": student.get("status"),
        "rank": student.get("rank"),
        "groupRank": student.get("groupRank"),
        "group": student.get("group"),
        "set": student.get("set") or student.get("setValue"),
        "values": {column: values.get(column, "") for column in columns},
        "total": student.get("total"),
        "max": student.get("max"),
        "percent": student.get("percent"),
        "percentile": student.get("percentile"),
        "grade": student.get("grade"),
        "pass": student.get("pass"),
        "flags": student.get("flags") or [],
        "excluded": student.get("excluded"),
        "sections": {
            name: {k: body.get(k) for k in ("marks", "max", "correct", "wrong", "blank", "partial", "percent", "multi", "invalid")}
            for name, body in (student.get("sections") or {}).items()
        },
    }


def ctx_allows_processes() -> bool:
    """Grading runs in a child process unless CRATOR_EVAL_INPROCESS=1 (diagnostics)."""
    import os

    return os.environ.get("CRATOR_EVAL_INPROCESS", "").strip() not in ("1", "true", "yes")


def build_eval_router(ctx: SimpleNamespace) -> APIRouter:
    router = APIRouter(prefix="/api/eval")
    registry = ctx.registry
    jobs = ctx.jobs
    results = ResultCache()
    run_cache = ctx.run_cache

    @contextlib.contextmanager
    def batch_sheets(folder: Path):
        """The batch's sheets from its Results index (ADR-056 stage 2): a whole sheet by position, the rest light."""
        from src.generic.results_index import IndexSheets

        with ctx.results_indexes.use(folder) as index:
            yield IndexSheets(index)

    def known_run(folder: Optional[str]) -> Path:
        if not folder:
            raise _error(400, "No results folder was given.")
        path = Path(folder).expanduser()
        if not registry.is_known(path):
            raise _error(403, "This results folder is not known to CRATOR. Open it from the Results screen first.")
        if not runstore.has_run(path):
            raise _error(404, "No CRATOR results were found in this folder.")
        return path.resolve()

    async def json_body(request: Request) -> Dict[str, Any]:
        try:
            body = await request.json()
        except Exception:
            raise _error(400, "Request body must be JSON.") from None
        if not isinstance(body, dict):
            raise _error(400, "Request body must be a JSON object.")
        return body

    def template_info(folder: Path):
        from src.scoring.pipeline import _template

        meta, questions_meta, warnings = _template(folder)
        return meta, questions_meta, warnings

    def read_summary_file(folder: Path) -> Optional[Dict[str, Any]]:
        path = runstore.run_dir(folder) / SUMMARY_FILE
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    # ------------------------------------------------------------------ context

    @router.get("/context")
    def context(dir: str):
        """Everything the Evaluate screen needs to start: questions, columns, config."""
        from src.generic.fields import output_columns, role_columns, set_values
        from src.scoring.config import EvaluationConfigError, default_config
        from src.scoring.pipeline import load_config

        folder = known_run(dir)
        summary = runstore.read_summary(folder)
        meta, questions_meta, warnings = template_info(folder)
        saved = True
        try:
            config = load_config(folder, warnings=warnings)
        except EvaluationConfigError as exc:
            warnings.append(str(exc))
            config = None
        if config is None:
            saved = False
            config = default_config(meta, name=summary.get("templateName") or folder.name)
        # The untouched defaults, for the UI's "Use defaults" buttons (student
        # columns and the set field depend on the template).
        try:
            defaults = config if not saved else default_config(meta, name=summary.get("templateName") or folder.name)
        except EvaluationConfigError:
            defaults = None
        columns = output_columns(meta) if meta else list(summary.get("columns") or [])
        set_fields = []
        for field in (meta or {}).get("fields") or []:
            if field.get("role") == "set":
                # What the sheet reads: A, B ... or AA, BB ... for a joined paper type.
                set_fields.append({"column": (role_columns({"fields": [field], "zones": []}, "set") or [field.get("name")])[0],
                                   "values": set_values(field)})
        last = read_summary_file(folder)
        return {
            "dir": str(folder),
            "name": folder.name,
            "templateName": summary.get("templateName"),
            "sheets": summary.get("total") or summary.get("counts", {}).get("total"),
            "questions": questions_meta,
            "columns": columns,
            "setFields": set_fields,
            "config": config,
            "defaults": defaults,
            "saved": saved,
            "warnings": list(dict.fromkeys(warnings)),
            "last": last,
            # In-house: the batch's Intelligence switch, which grading follows (None: one reading only).
            "intelligence": runstore.intelligence_on(summary) if summary.get("intelligenceColumns") else None,
        }

    @router.post("/validate")
    async def validate(request: Request):
        from src.scoring.config import EvaluationConfigError, normalize_config

        body = await json_body(request)
        folder = known_run(body.get("dir"))
        _meta, questions_meta, warnings = template_info(folder)
        try:
            normalized = normalize_config(body.get("config") or {}, questions_meta, warnings)
        except EvaluationConfigError as exc:
            return {"ok": False, "error": str(exc), "warnings": warnings}
        return {"ok": True, "config": normalized, "warnings": list(dict.fromkeys(warnings))}

    @router.post("/config")
    async def save(request: Request):
        from src.scoring.config import EvaluationConfigError
        from src.scoring.pipeline import save_config

        body = await json_body(request)
        folder = known_run(body.get("dir"))
        warnings: List[str] = []
        try:
            normalized = save_config(folder, body.get("config") or {}, warnings)
        except EvaluationConfigError as exc:
            raise _error(400, str(exc)) from None
        return {"ok": True, "config": normalized, "warnings": list(dict.fromkeys(warnings))}

    # --------------------------------------------------------------------- keys

    def key_template_response(folder: Path, questions_meta, wanted: Optional[List[str]], config: Optional[Dict[str, Any]]) -> Response:
        """The answer-key template workbook (filled from ``config`` when given) as a download."""
        from src.scoring.keys import key_template_xlsx

        with tempfile.TemporaryDirectory(prefix="crator_key_") as temp:
            path = key_template_xlsx(Path(temp) / "answer_key.xlsx", questions_meta, sets=wanted, config=config)
            data = path.read_bytes()
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": _attachment(f"{folder.name} - answer key.xlsx", "answer key.xlsx")},
        )

    @router.get("/key-template")
    def key_template(dir: str, sets: str = "", filled: int = 1):
        """The template filled with the saved key."""
        from src.scoring.config import EvaluationConfigError
        from src.scoring.pipeline import load_config

        folder = known_run(dir)
        _meta, questions_meta, _warnings = template_info(folder)
        if not questions_meta:
            raise _error(400, "This template has no question columns.")
        config = None
        if filled:
            try:
                config = load_config(folder, warnings=[])
            except EvaluationConfigError:
                config = None
        wanted = [item.strip() for item in sets.split(",") if item.strip()] or None
        return key_template_response(folder, questions_meta, wanted, config)

    @router.post("/key-template")
    async def key_template_from_screen(request: Request):
        """The template filled with the key as it is on screen (saved or not)."""
        from src.scoring.config import EvaluationConfigError, normalize_config

        body = await json_body(request)
        folder = known_run(body.get("dir"))
        _meta, questions_meta, _warnings = template_info(folder)
        if not questions_meta:
            raise _error(400, "This template has no question columns.")
        config = None
        if body.get("config") is not None:
            try:
                config = normalize_config(body["config"], questions_meta, [])
            except EvaluationConfigError as exc:
                raise _error(400, str(exc)) from None
        sets = body.get("sets") or []
        if isinstance(sets, str):
            sets = sets.split(",")
        wanted = [str(item).strip() for item in sets if str(item).strip()] if isinstance(sets, list) else []
        return key_template_response(folder, questions_meta, wanted or None, config)

    @router.post("/key-import")
    async def key_import(dir: str = Form(...), file: UploadFile = File(...)):
        from src.scoring.keys import KeyImportError, import_key

        folder = known_run(dir)
        data = await file.read(MAX_KEY_BYTES + 1)
        if not data:
            raise _error(400, "The uploaded file is empty.")
        if len(data) > MAX_KEY_BYTES:
            raise _error(413, "The answer key file is too large.")
        _meta, questions_meta, _warnings = template_info(folder)
        try:
            # Parsing a workbook can take a while: off the event loop (inspection A1).
            imported = await run_in_threadpool(
                import_key, data, filename=file.filename or "key.xlsx", questions_meta=questions_meta
            )
        except KeyImportError as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"The answer key could not be read: {exc}") from None
        return imported

    @router.post("/key-from-sheet")
    async def key_from_master(request: Request):
        from src.scoring.keys import key_from_sheet

        body = await json_body(request)
        folder = known_run(body.get("dir"))
        sheet = None
        with ctx.results_indexes.use(folder) as index:
            if body.get("i") is not None:
                number = int(body["i"])
                sheet = index.full_sheet(number) if index.has(number) else None
            elif body.get("file"):
                wanted = str(body["file"]).strip().lower()
                found = index.conn.execute("SELECT i FROM sheets WHERE lower(file)=? ORDER BY i LIMIT 1", (wanted,)).fetchone()
                sheet = index.full_sheet(found[0]) if found else None
        if sheet is None:
            raise _error(404, "That sheet is not in this run.")
        _meta, questions_meta, _warnings = template_info(folder)
        result = key_from_sheet(sheet["values"], questions_meta)
        result["file"] = sheet.get("file")
        result["i"] = sheet.get("i")
        return result

    # ------------------------------------------------------------------ scoring

    @router.post("/run")
    async def run(request: Request):
        from agent.licence import require_batch

        require_batch(request)
        from src.scoring.config import EvaluationConfigError
        from src.scoring.pipeline import OutputFolderError, remove_temp_files, resolve_files_dir, run_evaluation, save_config

        body = await json_body(request)
        folder = known_run(body.get("dir"))
        require_batch(request, folder)
        # An empty list is a choice (no workbook, no CSV); only a request without "formats" means Excel.
        formats = [str(item).lower() for item in (body["formats"] if isinstance(body.get("formats"), list) else ["xlsx"])]
        report = bool(body.get("report", True))
        student_reports = bool(body.get("studentReports", False))
        # One image per student with the marking drawn on the scan (checked_sheets.py).
        checked_sheets = bool(body.get("checkedSheets", False))
        checked_width = body.get("checkedSheetsWidth")
        if checked_width is not None:
            from src.scoring.checked_sheets import WIDTH_LIMITS

            if isinstance(checked_width, bool) or not isinstance(checked_width, int) or not WIDTH_LIMITS[0] <= checked_width <= WIDTH_LIMITS[1]:
                raise _error(400, f"The width of the checked sheets must be a whole number of pixels from {WIDTH_LIMITS[0]} to {WIDTH_LIMITS[1]}.")
        # Where the Excel/CSV/PDF files go (None: this results folder). The
        # evaluation record always stays in the run's .crator folder.
        chosen = body.get("outputDir")
        if chosen is not None and not isinstance(chosen, str):
            raise _error(400, "The folder for the result files must be a folder path.")
        try:
            files_dir = resolve_files_dir(folder, chosen)
        except OutputFolderError as exc:
            raise _error(400, str(exc)) from None
        config = body.get("config")
        warnings: List[str] = []
        if config is not None:
            try:
                config = save_config(folder, config, warnings)
            except EvaluationConfigError as exc:
                raise _error(400, str(exc)) from None

        def run_in_child(job, progress) -> Optional[Dict[str, Any]]:
            """Grade in a spawned process; None when it cannot start (caller runs inline)."""
            import multiprocessing
            import queue as queue_module

            from agent.eval_worker import evaluation_worker

            context = multiprocessing.get_context("spawn")
            messages = context.Queue()
            try:
                process = context.Process(
                    target=evaluation_worker,
                    args=(str(folder), config, formats, report, student_reports, messages),
                    kwargs={"files_dir": str(files_dir) if files_dir else None,
                            "checked_sheets": checked_sheets, "checked_width": checked_width,
                            "codec": registered_codec()},
                    daemon=True,
                    name="crator-grading",
                )
                process.start()
            except Exception:
                return None
            outcome: Optional[Dict[str, Any]] = None
            failure: Optional[str] = None
            try:
                while True:
                    if job.cancelled:
                        process.terminate()
                        process.join(5)
                        return {"cancelled": True}
                    try:
                        message = messages.get(timeout=0.25)
                    except queue_module.Empty:
                        if not process.is_alive():
                            # A child that sent "done" and exited between two waits: its last
                            # messages can still be in the queue (inspection S4).
                            try:
                                message = messages.get(timeout=1.0)
                            except queue_module.Empty:
                                break
                        else:
                            continue
                    kind = message[0]
                    if kind == "progress":
                        progress(message[1])
                    elif kind == "done":
                        outcome = message[1]
                        break
                    elif kind == "error":
                        failure = message[1]
                        break
            finally:
                process.join(10)
                if process.is_alive():
                    process.terminate()
                    process.join(5)
                if outcome is None:
                    # Stopped (or died) before it finished: a file it was writing
                    # must not stay beside the Excel/PDF files as "<name>.tmp-<pid>".
                    remove_temp_files(folder, files_dir, process.pid)
            if failure:
                raise RuntimeError(failure)
            if outcome is None:
                raise RuntimeError("Grading stopped unexpectedly (the grading process exited).")
            return outcome

        def work(job):
            require_batch(request, folder)
            from src.scoring.pipeline import CHECKED_STAGE

            steps = ["Loading results", "Scoring answer sheets", "Writing Excel results", "Writing analysis report",
                     "Writing student report cards", CHECKED_STAGE, "Saving evaluation record"]

            def progress(message: str) -> None:
                # Progress in hundredths of a step; drawing checked sheets reports
                # "<stage>: 120 of 400" and fills its step as the images are written.
                stage, _, detail = message.partition(": ")
                index = steps.index(stage) if stage in steps else 0
                share = 0.0
                counted = re.fullmatch(r"([\d,]+) of ([\d,]+)", detail.strip()) if detail else None
                if counted:
                    done, total = (int(part.replace(",", "")) for part in counted.groups())
                    share = min(1.0, done / total) if total else 0.0
                job.progress(int(round((index + share) * 100)), len(steps) * 100, message)

            outcome = run_in_child(job, progress) if ctx_allows_processes() else None
            if outcome is None:  # child processes unavailable: run here (cancel between steps)
                def progress_inline(message: str) -> None:
                    job.check()
                    progress(message)

                from agent.eval_worker import checked_sheet_workers

                outcome = run_evaluation(folder, config=config, formats=formats, report=report,
                                         student_reports=student_reports, progress=progress_inline,
                                         files_dir=files_dir, checked_sheets=checked_sheets,
                                         checked_workers=checked_sheet_workers() if checked_sheets else None,
                                         checked_width=checked_width)
            if outcome.get("cancelled"):
                return {"cancelled": True}
            outcome["warnings"] = list(dict.fromkeys(warnings + list(outcome.get("warnings") or [])))
            record = {
                "summary": outcome["summary"],
                "paths": outcome["paths"],
                "warnings": outcome["warnings"],
                "evaluatedAt": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
                # The folder chosen for the files (None: this results folder);
                # the Evaluate screen offers it again next time.
                "outputDir": str(files_dir) if files_dir else None,
            }
            path = runstore.run_dir(folder) / SUMMARY_FILE
            temp = path.with_suffix(".json.tmp")
            temp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            temp.replace(path)
            metrics.count("use.evaluations")
            exported([kind for kind in ("xlsx", "csv", "pdf") if outcome["paths"].get(kind)])
            if outcome["paths"].get("studentPdf"):
                exported(["pdf"])
            if checked_sheets:
                exported(["images"])
            return record

        try:
            return jobs.start("evaluate", work, label=f"Grading {folder.name}", key=f"eval:{folder}")
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None

    @router.get("/job")
    def running_job(dir: str):
        """The grading job currently running for this folder (so the UI can re-attach)."""
        folder = known_run(dir)
        key = f"eval:{folder}"
        active = [job for job in jobs.list("evaluate") if job.get("key") == key and job["state"] in ("queued", "running")]
        return {"job": active[-1] if active else None}

    @router.post("/open")
    async def open_output(request: Request):
        """Open a file written by the last grading, or the folder the files are in.

        The request names which file (``xlsx``, ``csv``, ``pdf``, ``studentPdf``),
        folder (``checked``: the checked sheets) or ``folder``, never a path:
        only paths recorded in this run's evaluation_summary.json are opened.
        """
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        which = str(body.get("which") or "")
        if which != "folder" and which not in OPENABLE_FILES and which not in OPENABLE_FOLDERS:
            raise _error(400, "Unknown file to open.")
        record = read_summary_file(folder)
        if not record:
            raise _error(404, "This run has not been graded yet.")
        if which == "folder":
            # The folder chosen for the files, or this results folder (older
            # records did not store it: their files are always here).
            target = Path(str(record.get("outputDir") or folder))
            if not target.is_absolute() or not target.is_dir():
                raise _error(404, "The folder with the result files no longer exists.")
        elif which in OPENABLE_FOLDERS:
            recorded = (record.get("paths") or {}).get(which)
            if not recorded:
                raise _error(404, "The last grading did not write that folder.")
            target = Path(str(recorded))
            if not target.is_absolute() or not target.name.endswith(OPENABLE_FOLDERS[which]):
                raise _error(400, "That folder cannot be opened from here.")
            if not target.is_dir():
                raise _error(404, "That folder is no longer there. Grade again to write it.")
        else:
            recorded = (record.get("paths") or {}).get(which)
            if not recorded:
                raise _error(404, "The last grading did not write that file.")
            target = Path(str(recorded))
            if not target.is_absolute() or target.suffix.lower() not in OPENABLE_FILES[which]:
                raise _error(400, "That file cannot be opened from here.")
            if not target.is_file():
                raise _error(404, "That file is no longer there. Grade again to write it.")
        try:
            ctx.open_path(target)
        except Exception as exc:
            raise _error(500, f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    # ------------------------------------------------------------------ results

    @router.get("/result")
    def result(dir: str):
        """Dashboard data: summary, sections, items and grades (no per-student rows)."""
        folder = known_run(dir)
        data = results.load(folder)
        if data is None:
            raise _error(404, "This run has not been graded yet.")
        config = data.get("config") or {}
        return {
            "summary": data.get("summary"),
            "sections": data.get("sections"),
            "items": data.get("items"),
            "grades": data.get("grades"),
            "warnings": data.get("warnings") or [],
            "meta": data.get("meta"),
            "studentColumns": config.get("studentColumns") or [],
            "groupBy": (config.get("ranking") or {}).get("groupBy"),
            "last": read_summary_file(folder),
        }

    @router.get("/students")
    def students(dir: str, offset: int = 0, limit: int = 100, q: str = "", filter: str = "", sort: str = "rank"):
        folder = known_run(dir)
        data = results.load(folder)
        if data is None:
            raise _error(404, "This run has not been graded yet.")
        config = data.get("config") or {}
        columns = list(config.get("studentColumns") or [])
        rows = data["_ranked"]
        needle = q.strip().lower()
        if needle:
            rows = [s for s in rows if needle in str(s.get("file", "")).lower()
                    or any(needle in str((s.get("values") or {}).get(c, "")).lower() for c in columns)]
        if filter == "pass":
            rows = [s for s in rows if s.get("pass") is True]
        elif filter == "fail":
            rows = [s for s in rows if s.get("pass") is False]
        elif filter == "flagged":
            rows = [s for s in rows if s.get("flags")]
        if sort == "file":
            rows = sorted(rows, key=lambda s: str(s.get("file", "")).lower())
        elif sort == "-total":
            rows = sorted(rows, key=lambda s: -(s.get("total") or 0))
        offset = max(0, int(offset))
        limit = max(1, min(1000, int(limit)))
        return {
            "total": len(rows),
            "offset": offset,
            "columns": columns,
            "sections": [section["name"] for section in data.get("sections") or []],
            "students": [_student_public(s, columns) for s in rows[offset:offset + limit]],
        }

    @router.get("/student")
    def student(dir: str, index: int):
        """One student's per-question responses and verdicts (for the detail drawer)."""
        folder = known_run(dir)
        data = results.load(folder)
        if data is None:
            raise _error(404, "This run has not been graded yet.")
        match = next((s for s in data.get("students") or [] if s.get("index") == index), None)
        if match is None:
            raise _error(404, "Student not found.")
        config = data.get("config") or {}
        payload = _student_public(match, list(config.get("studentColumns") or []))
        payload["questions"] = match.get("questions") or {}
        payload["z"] = match.get("z")
        return payload

    # Geometry, fonts and label masks of the batches drawn lately (render_student keys them).
    checked_cache: Dict[str, Any] = {}
    checked_lock = threading.Lock()

    @router.get("/checked-sheet")
    def checked_sheet(request: Request, dir: str, index: int, download: int = 0):
        """One student's checked sheet (JPG), drawn now from the last grading.

        Works whether or not grading wrote the checked-sheets folder. The ETag
        follows the grading record and the run record, so the browser keeps an
        image until either changes.
        """
        from src.scoring.checked_sheets import DRAWING_VERSION, CheckedSheetError, render_student
        from src.scoring.pipeline import RESULT_FILE

        folder = known_run(dir)
        data = results.load(folder)
        if data is None:
            raise _error(404, "This run has not been graded yet.")
        stamps = []
        for path in (runstore.run_dir(folder) / RESULT_FILE, *(runstore.run_dir(folder) / name for name in run_cache.FILES)):
            try:
                stat = path.stat()
                stamps.append(f"{stat.st_mtime_ns:x}-{stat.st_size:x}")
            except OSError:
                stamps.append("0")
        signature = f"sheet-{DRAWING_VERSION}|{folder}|{int(index)}|{'|'.join(stamps)}".encode("utf-8")
        from src.licensing.runtime import demo_mark_active

        if demo_mark_active():
            signature += b"|demo"
        etag = '"' + hashlib.sha1(signature).hexdigest()[:24] + '"'
        headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        try:
            with checked_lock, batch_sheets(folder) as sheets:
                image, filename = render_student(folder, data, int(index), sheets=sheets, renderer_cache=checked_cache)
        except CheckedSheetError as exc:
            raise _error(exc.status, str(exc)) from None
        except FileNotFoundError as exc:
            raise _error(404, str(exc)) from None
        headers["Content-Disposition"] = _attachment(filename, "checked sheet.jpg", "attachment" if download else "inline")
        if download:
            from agent.usage_events import exported

            exported(["images"])
        return Response(content=image, media_type="image/jpeg", headers=headers)

    @router.get("/checked-header-preview")
    def checked_header_preview(request: Request, dir: str, columns: str = "[]", width: Optional[str] = None):
        """The header strip of a checked sheet with these student details, as PNG
        (Grades & ranking > Student details shows it while the order is changed).

        ``columns``: a JSON list of column names, in order (empty: the template's
        suggestion, as on the sheets). Drawn by the checked-sheet painter itself
        for the run's first student (src/scoring/checked_sheets.header_preview):
        with the last grading's scores, else example scores marked as such. The
        ETag follows the columns, the width, the grading record, the settings,
        the template and the run record. ``X-Preview-File`` names the student's
        scan; ``X-Preview-Example`` is 1 when the scores are an example;
        ``X-Preview-Title`` is the detail the title comes from (a later one when
        the first is empty on that sheet).
        """
        from src.scoring.checked_sheets import DRAWING_VERSION, WIDTH_LIMITS, CheckedSheetError, header_preview
        from src.scoring.config import EvaluationConfigError, default_config
        from src.scoring.pipeline import CONFIG_FILE, RESULT_FILE, load_config

        folder = known_run(dir)
        try:
            wanted = json.loads(columns)
        except (TypeError, ValueError):
            raise _error(400, "'columns' must be a JSON list of column names.") from None
        if not isinstance(wanted, list) or len(wanted) > 50 or not all(isinstance(item, str) and len(item) <= 200 for item in wanted):
            raise _error(400, "'columns' must be a JSON list of column names.")
        wanted = list(dict.fromkeys(item.strip() for item in wanted if item.strip()))
        size: Optional[int] = None
        if width not in (None, ""):
            try:
                size = int(str(width))
            except ValueError:
                size = -1
            if not WIDTH_LIMITS[0] <= size <= WIDTH_LIMITS[1]:
                raise _error(400, f"The width must be a whole number between {WIDTH_LIMITS[0]} and {WIDTH_LIMITS[1]} pixels.")
        base = runstore.run_dir(folder)
        stamps = []
        for path in (base / RESULT_FILE, base / CONFIG_FILE, base / "template" / PLAIN_NAME, base / "template" / LOCKED_NAME, *(base / name for name in run_cache.FILES)):
            try:
                stat = path.stat()
                stamps.append(f"{stat.st_mtime_ns:x}-{stat.st_size:x}")
            except OSError:
                stamps.append("0")
        signature = f"header-{DRAWING_VERSION}|{folder}|{json.dumps(wanted)}|{size}|{'|'.join(stamps)}".encode("utf-8")
        etag = '"' + hashlib.sha1(signature).hexdigest()[:24] + '"'
        headers = {"ETag": etag, "Cache-Control": "private, no-cache",
                   "Access-Control-Expose-Headers": "ETag, X-Preview-File, X-Preview-Example, X-Preview-Title"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        data = results.load(folder)
        config = None
        if data is None:  # not graded yet: the saved settings (exam name, sections, grades) for the example
            meta, _questions_meta, warnings = template_info(folder)
            try:
                config = load_config(folder, warnings=warnings)
            except EvaluationConfigError:
                config = None
            if config is None:
                config = default_config(meta, name=runstore.read_summary(folder).get("templateName") or folder.name)
        try:
            with checked_lock, batch_sheets(folder) as sheets:
                preview = header_preview(folder, wanted, sheets=sheets, result=data, config=config,
                                         width=size, renderer_cache=checked_cache)
        except CheckedSheetError as exc:
            raise _error(exc.status, str(exc)) from None
        except FileNotFoundError as exc:
            raise _error(404, str(exc)) from None
        headers["X-Preview-File"] = quote(preview["file"], safe="")
        headers["X-Preview-Example"] = "1" if preview["example"] else "0"
        headers["X-Preview-Title"] = quote(preview["title_column"], safe="")
        return Response(content=preview["png"], media_type="image/png", headers=headers)

    router.results = results  # type: ignore[attr-defined]
    return router
