"""Generic-platform API: template library, quick tests, results review.

Mounted under ``/api`` by ``agent.app.create_app``. Everything here reads
templates through ``TemplateLibrary`` and runs through ``runstore`` so the
UI, exports and evaluation always agree.
"""

from __future__ import annotations

from src.licensing import metrics
from agent.usage_events import exported, handwriting_counts
from agent.folder_window import FolderWindowOpen
from agent.api_drawer import forget_sheet, staged_sheet
from agent.form_looks import UNKNOWN as FORM_UNKNOWN, FormLooks
from agent.sheet_counts import SheetCounts
from src.generic.finish import files_behind, finish_state
from src.generic import results_index as ri
from agent.results_indexes import ACTION_WAIT_S, Indexes

import base64
import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, TemplateLocked, read_template, template_file
from src.generic import runstore
from src.generic.fields import (
    BUBBLE_KINDS,
    DEFAULT_LOW_CONFIDENCE_MARGIN,
    KIND_PRESETS,
    TemplateModelError,
    compile_template,
    light_marks_level,
    second_mark,
    output_columns,
    question_columns,
    role_columns,
)
from src.generic.library import TemplateChanged, TemplateExists, TemplateLibrary
from agent.template_saves import template_changed, template_exists
from src.generic.result_files import existing_result_paths, output_root, present_kinds, result_dir, result_paths
from src.generic.review import encode_jpeg, marked_by_label, overlay_model, sheet_image, test_template_on_sheets, view_extent
from src.generic.runner import discover_sheets
from src.generic.zones import SYMBOLOGY_LABELS
from src.utils.ai_rate import clamp_at_once

MAX_UPLOAD_BYTES = 80 * 1024 * 1024


def _error(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def put_kept_answers_in_place(record: Path, result_path: Path) -> None:
    """The reader could not put AI's answers into handwriting.jsonl (Results held it past the waits): it kept them whole
    under their own name (src/generic/handwriting.py). Put in place now (tried again, about 9.5 s); else the job says
    exactly where they are and what to do. Any other failure of the reader: as before."""
    try:
        kept = str(json.loads(result_path.read_text(encoding="utf-8")).get("keptAnswers") or "")
    except (OSError, ValueError, AttributeError):
        kept = ""
    if not kept or not (Path(record) / kept).is_file():
        raise RuntimeError("Handwriting extraction stopped with an error. See .crator/handwriting.log in the results folder.")
    from src.generic.finish import FILES_WRITER_WAIT

    put_kept_in(Path(record), Path(record) / kept, "AI's answers were read and are", wait=FILES_WRITER_WAIT)  # a job's thread


def merge_waiting(log_text: str) -> str:
    """The words of a Read with AI's merge waiting for the batch's files lock while that is the worker's last stage
    (src/generic/handwriting.py), else ""."""
    parts = log_text.rsplit("CRATOR_STAGE ", 1)
    line = parts[1].split("\n", 1)[0].strip() if len(parts) == 2 else ""
    words = line.split("message=", 1)[1] if "message=" in line else ""
    return words if words.startswith("Waiting: the result files") else ""


def keep_merging(record: Path) -> None:
    """A Read with AI whose merge ended before its answers went in (stopped, died, or left behind by a closed agent while
    it waited for the batch's files lock; src/generic/handwriting.py): its answers, whole under "<kept answers
    file>.merging", become that kept answers file, put in by the guarded path (or refused with its words). Only when no
    merge holds the batch's merge lock (batch_lock.MERGE_AT: a live merge holds it from before its .merging file exists
    until that is in or kept; the system lets it go when the merge's process ends): tried without waiting, holding
    nothing else, so a live merge's file is never touched."""
    from src.generic import batch_lock

    found = sorted(Path(record).glob(KEPT_ANSWERS + ".merging"))
    if not found:
        return
    try:
        with batch_lock.hold(Path(record).parent, batch_lock.MERGE_AT, wait=0.0):
            for merging in found:
                try:
                    merging.replace(merging.with_suffix(""))
                except FileNotFoundError:
                    pass  # its merge put it in (or kept it) after it was looked for
                except OSError:
                    logging.getLogger(__name__).warning("AI's answers in %s could not be renamed; rename it without "
                                                        ".merging", merging, exc_info=True)
    except batch_lock.Busy:
        return  # a merge is running: its file is its own


def kept_base(kept: Path) -> str:
    """The digest of the handwriting.jsonl a kept answers file's rows replace (the last part of its name), or ""."""
    base = Path(kept).name[:-len(".jsonl")].rsplit("-", 1)[-1] if Path(kept).name.endswith(".jsonl") else ""
    return base if len(base) == 16 and all(char in "0123456789abcdef" for char in base) else ""


def put_kept_in(record: Path, kept: Path, said: str, wait: float = 0.0) -> None:
    """``kept`` (a Read with AI's answers that could not go in) replaces handwriting.jsonl only while it is the very file
    those answers were merged into (its digest, in the name): never over rows written since, such as the run's
    handwriting a Save result files put in (WP-A's re-check, point 2). The check and the replace under the batch's files
    lock (Save result files writes handwriting.jsonl under it), waited for ``wait`` seconds; nothing else is held here.
    Else, held, or the files being written past the wait: ``RuntimeError`` with words."""
    from src.generic.finish import FilesBusy, files_lock
    from src.generic.handwriting import FINAL_FILE
    from src.generic.patient_io import file_digest_hex, replace_patiently

    final = Path(record) / FINAL_FILE
    try:
        with files_lock(Path(record).parent, wait=wait):
            try:
                now: Optional[str] = file_digest_hex(final)  # a missing file: the digest of no bytes
            except OSError:
                now = None
            if now is not None and kept_base(kept) != now:
                why = ("the batch's handwriting was written again since that reading began (for example Save result files "
                       "putting the run's handwriting in)" if kept_base(kept) else
                       "it is not known which handwriting they were merged into")
                raise RuntimeError(
                    f"{said} saved in the batch's .crator folder as {kept.name}, but {why}, so they are not put over it: "
                    f"that could drop what was written since. No handwriting of this batch is read until this is settled. "
                    f"To read the unsure boxes with AI again (paid again), rename {kept.name} to {kept.name}.superseded.")
            try:
                if now is None:
                    raise PermissionError(13, "held", str(final))
                replace_patiently(kept, final)
            except OSError:
                raise RuntimeError(
                    f"{said} saved in the batch's .crator folder as {kept.name}, but another program keeps {FINAL_FILE} "
                    f"there open, so they are not in the results yet and nothing is read with AI until they are. Close "
                    "that program and try again. Do not read with AI again: these answers are already paid for.") from None
    except FilesBusy:
        raise RuntimeError(
            f"{said} saved in the batch's .crator folder as {kept.name}, but the result files of this batch are being "
            "written just now, so they are not in the results yet and no handwriting of this batch is read until they "
            "are. Try again when the result files are written. Do not read with AI again: these answers are already "
            "paid for.") from None


KEPT_ANSWERS = "handwriting.ai-answers-*.jsonl"  # src/generic/handwriting.py: a Read with AI merge that could not go in


def put_kept_answers_first(folder: Path) -> None:
    """Before any handwriting or AI reading of the batch starts (WP-A's review, M4: the owner pays for these): AI's
    answers a Read with AI could not put into handwriting.jsonl are put in place first, so nothing is read, or paid
    for, again. The newest file is the whole record as that merge left it; older ones are kept as ``.superseded`` and
    never put in again. Not possible just now: ``RuntimeError`` with the same words as the job's (the reading is
    refused)."""
    from src.generic.finish import handwriting_read_again, note_files_behind

    record = Path(folder) / ".crator"
    keep_merging(record)  # answers of a merge that ended before they went in: adopted first, never paid for again
    found = sorted(record.glob(KEPT_ANSWERS))
    if not found:
        return
    newest = found[-1]
    for older in found[:-1]:
        # A newer kept answers file holds every answer of an older one: the older ones go at once, never one refusal
        # each (WP-A's re-check of 0c27c16).
        try:
            older.rename(older.with_name(older.name + ".superseded"))
        except OSError:
            pass
    # A request's (or the run's watcher's, holding the batch's run lock: the order RUN, FILES) look: the files lock is
    # not waited for; a files write going on is said.
    put_kept_in(record, newest, "AI's answers of an earlier Read with AI are")
    note_files_behind(folder, "the unsure handwriting read with AI")  # the files do not show them yet (review F1)
    handwriting_read_again(folder)  # these answers are the batch's reading now (review F2)


def put_back(source: Path, target: Path, folder: Path, what: str) -> bool:
    """A file set aside before a reading, put back after it failed or was cancelled: a put-back refused while Results
    reads the file is tried again (about 9.5 s); one that still fails is logged and the file set aside kept beside it
    to put back by hand. Returns whether it was put back."""
    from src.generic.patient_io import replace_patiently

    try:
        replace_patiently(source, target)
        return True
    except OSError:
        logging.getLogger(__name__).warning("The %s of %s could not be put back; the earlier one is kept as %s", what, folder,
                                            Path(source).name, exc_info=True)
        return False


LIST_BUSY = "The list of batches is being written just now: try again in a moment."
RECORD_BUSY = "This batch's record is being written just now: try again in a moment."
COLUMNS_BUSY = ("This batch's template or record could not be read just now (another program has it open): the column "
                "order was not saved. Save it again in a moment.")
CORRECTIONS_BUSY = ("This batch's corrections cannot be read or written just now (another program has edits.json open): "
                    "nothing was {}. Try again in a moment.")


CACHED_SHEETS = 250_000


class RunCache:
    """Parsed runs keyed by folder; refreshed when any layer file changes."""

    FILES = ("run.json", "sheets.jsonl", "edits.json", "handwriting.jsonl", "template/" + PLAIN_NAME, "template/" + LOCKED_NAME)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: Dict[str, Any] = {}

    @classmethod
    def _signature(cls, folder: Path):
        parts = []
        for name in cls.FILES:
            path = folder / ".crator" / name
            try:
                stat = path.stat()
                parts.append((name, stat.st_mtime_ns, stat.st_size))
            except OSError:
                parts.append((name, 0, 0))
        return tuple(parts)

    signature = _signature

    def _store(self, key: str, signature, summary, bundle) -> None:
        with self._lock:
            self._entries[key] = (signature, summary, bundle, time.time())
            # At most 6 batches, and no more sheets than about two big batches (a parsed sheet is ~25 KB; ADR-056).
            while len(self._entries) > 6 or (len(self._entries) > 1 and sum(len(item[2]["sheets"]) for item in self._entries.values()) > CACHED_SHEETS):
                oldest = sorted(self._entries.items(), key=lambda item: item[1][3])[0][0]
                self._entries.pop(oldest, None)

    def load(self, folder: Path):
        key = str(folder)
        with self._loading(key):  # one load of a batch at a time: a second request waits and reuses it (ADR-056)
            return self._load(folder, key)

    def _loading(self, key: str) -> threading.Lock:
        with self._lock:
            locks = self.__dict__.setdefault("_load_locks", {})
            return locks.setdefault(key, threading.Lock())

    def _load(self, folder: Path, key: str):
        signature = self._signature(folder)
        with self._lock:
            cached = self._entries.get(key)
            if cached and cached[0] == signature:
                return cached[1], cached[2], cached[3]
            # A batch that changed is let go before it is read again (ADR-056).
            self._entries.pop(key, None)
        summary, sheets = runstore.load_run(folder)
        try:
            document, meta = runstore.load_template_meta(folder)
        except TemplateLocked:
            raise
        except Exception:
            document, meta = {}, None
        by_index = {sheet["i"]: sheet for sheet in sheets}
        bundle = {"sheets": sheets, "byIndex": by_index, "document": document, "meta": meta}
        self._store(key, signature, summary, bundle)
        return summary, bundle, time.time()

    def prime(self, folder: Path, summary, sheets, before_signature, edits_stat) -> None:
        """Keep a run that an edit just reloaded, so the next read needs no reload.

        ``before_signature`` is ``signature()`` taken before the edit; only its
        edits.json part is replaced, by the stat taken right after the write
        (inside the edit lock). If any other layer changed meanwhile, the stored
        signature no longer matches the files and the next read reloads.
        """
        key = str(folder)
        edits_part = ("edits.json", *edits_stat) if edits_stat else ("edits.json", 0, 0)
        signature = tuple(edits_part if part[0] == "edits.json" else part for part in before_signature)
        with self._lock:
            cached = self._entries.get(key)
        carried: Dict[str, Any] = {}
        if cached and self._same_layers(cached[0], signature):
            document, meta = cached[2]["document"], cached[2]["meta"]
            # The handwriting state comes from the engine and handwriting layers
            # (and the checkpoint, checked on use) only: an edit leaves it as it was.
            if "handwriting" in cached[2] and self._same_layers(cached[0], signature):
                carried["handwriting"] = cached[2]["handwriting"]
        else:
            try:
                document, meta = runstore.load_template_meta(folder)
            except TemplateLocked:
                raise
            except Exception:
                document, meta = {}, None
        bundle = {"sheets": sheets, "byIndex": {sheet["i"]: sheet for sheet in sheets}, "document": document, "meta": meta, **carried}
        self._store(key, signature, summary, bundle)

    @staticmethod
    def _same_layers(first, second) -> bool:
        """Two signatures agree on every file except edits.json."""
        return [part for part in first if part[0] != "edits.json"] == [part for part in second if part[0] != "edits.json"]

    def invalidate(self, folder: Path) -> None:
        with self._lock:
            self._entries.pop(str(folder), None)


def status_stats(sheets: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Counts the review screen shows (status chips, issue filters, edited).

    ``issueCounts`` counts sheets, like the filtered list: a sheet with two
    multiple-mark questions is one sheet under "Multiple marks".
    """
    status_counts = {"ok": 0, "review": 0, "error": 0}
    issue_counts: Dict[str, int] = {}
    reviewed = 0
    for sheet in sheets:
        status_counts[sheet["status"]] = status_counts.get(sheet["status"], 0) + 1
        for code in {item.get("code", "") for item in sheet.get("issues", [])}:
            issue_counts[code] = issue_counts.get(code, 0) + 1
        if sheet.get("edited") or sheet.get("verified"):
            reviewed += 1
    return {"statusCounts": status_counts, "issueCounts": issue_counts, "reviewedCount": reviewed}


def select_sheets(bundle: Dict[str, Any], status: str = "", issue: str = "", q: str = "") -> List[Dict[str, Any]]:
    """Sheets matching a review filter (status list, issue codes, search text), in run order."""
    wanted_status = {item for item in str(status or "").split(",") if item}
    wanted_issue = {item for item in str(issue or "").split(",") if item}
    needle = str(q or "").strip().lower()
    # Search the file name, identity fields and code zones (barcode/QR/ICR
    # often carry the roll number on templates without an ID grid).
    identity = role_columns(bundle["meta"], "identity") if bundle["meta"] else []
    if bundle["meta"]:
        for zone in bundle["meta"].get("zones") or []:
            if zone.get("kind") in ("barcode", "qr", "icr") and zone.get("name") not in identity:
                identity.append(zone.get("name"))
    selected = []
    for sheet in bundle["sheets"]:
        if wanted_status and sheet.get("status") not in wanted_status:
            continue
        if wanted_issue and not any(item.get("code") in wanted_issue for item in sheet.get("issues", [])):
            if not ("edited" in wanted_issue and (sheet.get("edited") or sheet.get("verified"))):
                continue
        if needle:
            haystack = [str(sheet.get("file", "")).lower()] + [str(sheet["values"].get(column, "")).lower() for column in identity]
            if not any(needle in item for item in haystack):
                continue
        selected.append(sheet)
    return selected


def build_api_router(ctx: SimpleNamespace) -> APIRouter:
    router = APIRouter(prefix="/api")
    library: TemplateLibrary = ctx.library
    try:
        library.repair()  # an import's Replace stopped half-way when CRATOR stopped (ADR-058, review finding F5)
    except Exception:
        pass
    registry = ctx.registry
    jobs = ctx.jobs
    cache = RunCache()  # Evaluate's previews still read the whole batch (ADR-056 stage 2 moves them to the index)
    # The Results screen's answers come from the batch's index (src/generic/results_index.py, ADR-056 stage 2).
    indexes: Indexes = getattr(ctx, "results_indexes", None) or Indexes()

    # ------------------------------------------------------------------ helpers

    # ------------------------------------------------------------ Google batches

    def scans_reachable(folder: Path) -> bool:
        """Whether a processed batch's scans can be found: a sample of its sheets, each recognised by its own
        fingerprint where it was read or wherever a move put it (also another batch's move of the same scans). A
        scans folder still there counts (each sheet then says where it is, or that it is not available); the record
        is streamed for the sample, never loaded."""
        from src.generic.sheet_files import batch_scans_found

        summary = runstore.read_summary(folder)
        return Path(str(summary.get("inputDir") or "")).is_dir() or batch_scans_found(folder)

    def handwriting_running(folder: Path) -> bool:
        key = f"hw:{Path(folder).resolve()}"
        return any(job.get("key") == key and job["state"] in ("queued", "running") for job in jobs.list("handwriting"))

    def batch_outputs(folder: Path, formats: List[str], waiting: Optional[Callable[[], None]] = None) -> Dict[str, Any]:
        """A Google batch's result files once AI's answers are in: another writer of the files is waited for (review F1)."""
        from agent.finish_jobs import WAIT_FOR_FILES
        from src.generic.export import build_outputs

        chosen = [str(kind).lower() for kind in formats or ["csv", "xlsx"]]
        present = present_kinds(folder, exclude=chosen)
        return build_outputs(folder, formats=chosen + present, keep_locked=True, wait=WAIT_FOR_FILES, waiting=waiting)

    from agent.ai_batches import AiBatches, BatchBusy
    from src.generic.library import local_data_dir

    ai_batches = getattr(ctx, "ai_batches", None) or AiBatches(
        key=ctx.gemini_key,
        worker_command=ctx.worker_command,
        project_root=Path(ctx.project_root),
        resource_config=lambda: ctx.resource_path("templates", "config.json"),
        popen_options=dict(getattr(ctx, "worker_popen_options", {}) or {}),
        terminate=ctx.terminate_tree,
        progress_pattern=ctx.contact_progress_pattern,
        build_outputs=batch_outputs,
        on_written=exported,
        registry=registry,
        invalidate=lambda folder: cache.invalidate(Path(folder)),
        handwriting_busy=handwriting_running,
        index_path=local_data_dir() / "ai_batches.json",
        count=lambda name, value: metrics.count(name, value),
    )

    def known_run(folder: Optional[str]) -> Path:
        if not folder:
            raise _error(400, "No results folder was given.")
        path = Path(folder).expanduser()
        try:
            known = registry.is_known(path)
        except PermissionError:  # the list held at that instant: momentary (the screens ask again), never "not known"
            raise _error(503, LIST_BUSY) from None
        if not known:
            raise _error(403, "This results folder is not known to CRATOR. Open it from the Results screen first.")
        if not runstore.has_run(path):
            raise _error(404, "No CRATOR results were found in this folder.")
        return path.resolve()

    def template_or_404(template_id: str) -> Path:
        try:
            return library.folder(template_id)
        except FileNotFoundError:
            raise _error(404, f"Template '{template_id}' was not found.") from None
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None

    def file_response(path: Path, media_type: str) -> FileResponse:
        response = FileResponse(str(path), media_type=media_type)
        response.headers["Cache-Control"] = "no-cache"
        return response

    async def json_body(request: Request) -> Dict[str, Any]:
        try:
            body = await request.json()
        except Exception:
            raise _error(400, "Request body must be JSON.") from None
        if not isinstance(body, dict):
            raise _error(400, "Request body must be a JSON object.")
        return body

    async def read_upload(upload: UploadFile) -> bytes:
        data = await upload.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise _error(413, "File is too large (limit 80 MB).")
        if not data:
            raise _error(400, "The uploaded file is empty.")
        return data

    # ------------------------------------------------------------- reference data

    @router.get("/meta")
    def meta_info():
        return {
            "bubbleKinds": list(BUBBLE_KINDS),
            "kindPresets": KIND_PRESETS,
            "symbologies": SYMBOLOGY_LABELS,
            "userTemplatesDir": str(library.user_root),
            "platform": ctx.platform_name,
        }

    # ---------------------------------------------------------------- templates

    @router.get("/templates")
    def list_templates():
        return {"templates": library.list()}

    @router.get("/templates/{template_id}")
    def get_template(template_id: str):
        template_or_404(template_id)
        try:
            # One read: the revision is of the very bytes the document comes from (review finding F3).
            document, summary = library.load_with_summary(template_id)
        except TemplateLocked:
            raise
        except Exception as exc:
            raise _error(400, f"Template cannot be read: {exc}") from None
        return {"document": document, "summary": summary}

    @router.get("/templates/{template_id}/thumbnail")
    def template_thumbnail(template_id: str):
        folder = template_or_404(template_id)
        path = folder / "thumbnail.jpg"
        if not path.is_file():
            try:
                from src.generic.thumbnails import render_thumbnail

                if folder.resolve().parent == library.user_root.resolve():
                    render_thumbnail(folder)
            except TemplateLocked:
                raise
            except Exception:
                pass
        if not path.is_file():
            raise _error(404, "No thumbnail")
        return file_response(path, "image/jpeg")

    @router.get("/templates/{template_id}/reference")
    def template_reference(template_id: str):
        folder = template_or_404(template_id)
        path = folder / "reference.jpg"
        if not path.is_file():
            raise _error(404, "This template has no reference image.")
        return file_response(path, "image/jpeg")

    @router.get("/templates/{template_id}/reference-full")
    def template_reference_full(template_id: str):
        """The whole scan around the marker frame (crator.referenceFull.rect);
        404 for templates without one (the editor then shows reference.jpg)."""
        folder = template_or_404(template_id)
        path = folder / "reference_full.jpg"
        if not path.is_file():
            raise _error(404, "This template has no full reference image.")
        return file_response(path, "image/jpeg")

    @router.get("/templates/{template_id}/asset/{name}")
    def template_asset(template_id: str, name: str):
        folder = template_or_404(template_id)
        safe = Path(name).name
        path = folder / safe
        if safe != name or not path.is_file() or safe in (PLAIN_NAME, LOCKED_NAME):
            raise _error(404, "Asset not found")
        media = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".pdf": "application/pdf"}.get(path.suffix.lower(), "application/octet-stream")
        return file_response(path, media)

    @router.post("/templates/validate")
    async def validate_template(request: Request):
        body = await json_body(request)
        document = body.get("document")
        try:
            compiled = compile_template(document)
            meta = compiled["crator"]
            return {
                "ok": True,
                "columns": output_columns(meta),
                "questions": len(question_columns(meta)),
                "identity": role_columns(meta, "identity"),
                "pageDimensions": compiled["pageDimensions"],
            }
        except TemplateModelError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:
            return {"ok": False, "error": f"Template is invalid: {exc}"}

    def with_its_picture(document: Any, template_id: str, sheet: Optional[str]):
        """The template's picture of the whole scan (``crator.referenceFull``) is the one on disk, or the new
        sheet's (``sheet``, POST /api/drawer/template-sheet): never the editor's copy, which an undo or a save
        made before the new sheet could hold (its rectangle placed with the other picture would be off)."""
        if not isinstance(document, dict) or not isinstance(document.get("crator"), dict):
            if sheet:
                raise _error(400, "No template was given.")
            return document, None
        meta = dict(document["crator"])
        assets = None
        if sheet:
            assets, rect = staged_sheet(sheet, template_id)
            meta["referenceFull"] = {"file": "reference_full.jpg", "rect": rect}
        else:
            try:
                current = (library.load(template_id).get("crator") or {}).get("referenceFull")
            except FileNotFoundError:
                return document, None  # not saved before: as given
            except TemplateLocked:
                raise
            except OSError:
                # Not readable just now (another program has it open): never the editor's copy of the picture's place,
                # which may be out of date, saved instead.
                raise _error(409, "The template could not be read just now (another program has it open): save again in a moment.") from None
            except Exception:
                return document, None  # unreadable now: the save reports what is wrong
            if current:
                meta["referenceFull"] = current
            else:
                meta.pop("referenceFull", None)
        return dict(document, crator=meta), assets

    @router.post("/templates")
    async def save_template(request: Request):
        body = await json_body(request)
        template_id = str(body.get("id") or "") or None
        sheet = str(body.get("sheet") or "") or None
        if sheet and not template_id:
            raise _error(400, "A new sheet is saved with its template.")
        document, assets = body.get("document"), None
        if template_id:
            document, assets = with_its_picture(document, template_id, sheet)
        # The drawer sends the revision it read: a template saved elsewhere since is not overwritten (template_saves).
        base = str(body.get("baseRevision") or "") or None
        try:
            # Compile, engine check and thumbnail: off the event loop (inspection A1).
            summary = await run_in_threadpool(lambda: library.save(document, template_id, assets, base_revision=base))
        except TemplateChanged as exc:
            return template_changed(exc)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        if sheet:
            forget_sheet(sheet)
        metrics.count("use.templates.edited" if template_id else "use.templates.created")
        return {"ok": True, "template": summary}

    @router.post("/templates/{template_id}/duplicate")
    async def duplicate_template(template_id: str, request: Request):
        template_or_404(template_id)
        body = await json_body(request)
        try:
            summary = await run_in_threadpool(library.duplicate, template_id, body.get("name") or None)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        metrics.count("use.templates.created")
        return {"ok": True, "template": summary}

    @router.delete("/templates/{template_id}")
    def delete_template(template_id: str):
        template_or_404(template_id)
        try:
            library.delete(template_id)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        return {"ok": True}

    @router.post("/templates/import")
    async def import_template(file: UploadFile = File(...), onExisting: str = Form(default="keep"), replaceId: Optional[str] = Form(default=None)):
        """``onExisting``: keep (a new template, as always), ask (409 ``template_exists`` when the name is taken) or
        replace (in place of ``replaceId``, its id kept, the previous version in template-backups)."""
        data = await read_upload(file)
        try:
            summary = await run_in_threadpool(library.import_file, file.filename or "template.json", data, onExisting, replaceId)
        except TemplateExists as exc:
            return template_exists(exc)
        except TemplateLocked:
            raise
        except (TemplateModelError, ValueError) as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"Template could not be imported: {exc}") from None
        metrics.count("use.templates.created")
        return {"ok": True, "template": summary}

    @router.get("/templates/{template_id}/export")
    def export_template(template_id: str):
        template_or_404(template_id)
        try:
            data = library.export_zip(template_id)
        except TemplateLocked as exc:
            raise _error(400, str(exc)) from None
        return Response(
            content=data,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{template_id}.crator-template.zip"'},
        )

    @router.post("/templates/{template_id}/assets")
    async def upload_template_asset(template_id: str, name: str = Form(...), file: UploadFile = File(...)):
        template_or_404(template_id)
        data = await read_upload(file)
        try:
            path = library.save_asset(template_id, name, data)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        return {"ok": True, "name": path.name}

    @router.post("/templates/open-user-folder")
    def open_user_templates_folder():
        library.user_root.mkdir(parents=True, exist_ok=True)
        try:
            ctx.open_path(library.user_root)
        except Exception as exc:
            raise _error(500, f"Could not open the folder: {exc}") from None
        return {"ok": True, "path": str(library.user_root)}

    # ------------------------------------------------------- quick template tests

    @router.post("/files/sample")
    async def sample_files(request: Request):
        body = await json_body(request)
        folder = Path(str(body.get("inputDir") or "")).expanduser()
        if not folder.is_dir():
            raise _error(400, "Choose an input folder with sheet images first.")
        count = max(1, min(12, int(body.get("count") or 5)))
        from src.generic.run_hooks import skip_dir_for

        sheets = discover_sheets(folder, skip_dir=skip_dir_for(folder))
        if not sheets:
            raise _error(400, "No sheet images were found in that folder.")
        if body.get("spread") and len(sheets) > count:
            step = len(sheets) / float(count)
            chosen = [sheets[int(index * step)] for index in range(count)]
        else:
            chosen = sheets[:count]
        return {"total": len(sheets), "paths": [str(path) for path in chosen]}

    def calibrated(document: Dict[str, Any], calibration: Any) -> Dict[str, Any]:
        if not calibration:
            return document
        if not isinstance(calibration, dict):
            raise _error(400, "calibration must be an object")
        from src.generic.calibrate import apply_calibration

        try:
            return apply_calibration(document, calibration)
        except (TypeError, ValueError) as exc:
            raise _error(400, str(exc)) from None

    def sample_paths(body: Dict[str, Any]) -> List[Path]:
        paths = [Path(str(item)) for item in body.get("paths") or []]
        if not paths and body.get("inputDir"):
            folder = Path(str(body["inputDir"])).expanduser()
            if folder.is_dir():
                from src.generic.run_hooks import skip_dir_for

                paths = discover_sheets(folder, skip_dir=skip_dir_for(folder))[: max(1, min(12, int(body.get("count") or 5)))]
        paths = [path for path in paths if path.is_file()][:12]
        if not paths:
            raise _error(400, "Pick 1-12 sample sheets to test with.")
        return paths

    def marker_from(body: Dict[str, Any]) -> Optional[bytes]:
        if not body.get("markerData"):
            return None
        try:
            return base64.b64decode(str(body["markerData"]).split(",")[-1])
        except Exception:
            raise _error(400, "Marker image data is invalid.") from None

    @router.post("/templates/calibrate/auto")
    async def auto_calibrate_template(request: Request):
        """Find the box offset that centres the template on the sample sheets' marks."""
        from src.generic.calibrate import auto_calibrate

        body = await json_body(request)
        template_id = str(body.get("templateId") or "")
        if not template_id:
            raise _error(400, "Choose a template to calibrate.")
        asset_dir = template_or_404(template_id)
        document = calibrated(library.load(template_id), body.get("calibration"))
        paths = sample_paths(body)
        try:
            result = await run_in_threadpool(
                auto_calibrate, document, paths, asset_dir, None, ctx.resource_path("templates", "config.json"), int(body.get("radius") or 14)
            )
        except ValueError as exc:  # includes the engine's TemplateError
            raise _error(400, str(exc)) from None
        return result

    @router.post("/templates/{template_id}/calibrate")
    async def save_calibration(template_id: str, request: Request):
        """Apply a calibration permanently. Built-ins are copied first (they are read-only)."""
        body = await json_body(request)
        template_or_404(template_id)
        keys = ("dx", "dy", "lowConfidenceMargin", "lightMarks", "secondMark")
        calibration = {key: body.get(key) for key in keys if body.get(key) is not None}
        if not calibration:
            raise _error(400, "Nothing to save: the calibration is empty.")
        try:
            # Checked first, so a bad value never leaves a calibrated copy of a built-in behind.
            calibrated(library.load(template_id), calibration)
            target = template_id
            if library.is_builtin(template_id):
                source = library.load(template_id)
                base = str(body.get("name") or f"{source['crator'].get('name') or template_id} (calibrated)")
                taken = {str(item.get("name") or "").lower() for item in library.list()}
                name, counter = base, 2
                while name.lower() in taken:
                    name = f"{base} {counter}"
                    counter += 1
                target = library.duplicate(template_id, name)["id"]
            document = calibrated(library.load(target), calibration)
            summary = library.save(document, target)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        metrics.count("use.templates.created" if target != template_id else "use.templates.edited")
        return {"ok": True, "template": summary, "copied": target != template_id}

    @router.post("/templates/test")
    async def test_template(request: Request):
        body = await json_body(request)
        document = body.get("document")
        asset_dir = None
        if body.get("draftId"):
            from agent.api_drawer import DRAFT_ID, drafts_root

            draft_id = str(body["draftId"])
            if not DRAFT_ID.match(draft_id) or not (drafts_root() / draft_id).is_dir():
                raise _error(404, "This draft has expired. Upload the sheet again.")
            asset_dir = drafts_root() / draft_id
        elif body.get("templateId"):
            asset_dir = template_or_404(str(body["templateId"]))
            if document is None:
                document = library.load(str(body["templateId"]))
        if not isinstance(document, dict):
            raise _error(400, "No template was given to test.")
        saved = document
        document = calibrated(document, body.get("calibration"))
        paths = sample_paths(body)
        marker_bytes = marker_from(body)
        # Handwriting as the Process screen's choice reads it: "template" (each box as
        # set in the template; the boxes set to AI with AI when a key is set up), "local"
        # (Offline only) or "off". A caller that does not say gets offline; "ai" (older
        # clients) is read as "template".
        from src.generic.handwriting_plan import normalize_choice

        try:
            hw_engine = normalize_choice(str(body.get("handwritingEngine") or "local"))
        except ValueError:
            raise _error(400, "handwritingEngine must be template, local or off.") from None
        api_key = ctx.gemini_key()[0] if hw_engine == "template" else ""
        offset = (0, 0)
        if isinstance(body.get("calibration"), dict):
            try:
                offset = (int(round(float(body["calibration"].get("dx") or 0))), int(round(float(body["calibration"].get("dy") or 0))))
            except (TypeError, ValueError):
                offset = (0, 0)  # calibrated() has refused it already
        try:
            result = await run_in_threadpool(
                lambda: test_template_on_sheets(
                    document,
                    paths,
                    asset_dir=asset_dir,
                    marker_bytes=marker_bytes,
                    resource_config=ctx.resource_path("templates", "config.json"),
                    image_width=int(body.get("imageWidth") or 1100),
                    handwriting_engine=hw_engine,
                    api_key=api_key,
                    calibration_offset=offset,
                )
            )
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:  # engine rejected the template (bad preprocessor, options...)
            raise _error(400, f"The engine could not use this template: {str(exc)[:300] or exc.__class__.__name__}") from None
        # The sheets are read with the calibration; the test window compares it
        # with what the template has saved, so these report the saved values
        # (the posted document is not validated: anything odd reads as the default).
        crator = saved.get("crator") if isinstance(saved.get("crator"), dict) else {}
        review = crator.get("review") if isinstance(crator.get("review"), dict) else {}
        try:
            result["lowConfidenceMargin"] = float(review.get("lowConfidenceMargin", DEFAULT_LOW_CONFIDENCE_MARGIN))
        except (TypeError, ValueError):
            result["lowConfidenceMargin"] = DEFAULT_LOW_CONFIDENCE_MARGIN
        result["lightMarks"] = light_marks_level(crator)
        result["secondMark"] = second_mark(crator)
        return result

    # ----------------------------------------------------------------- results

    sheet_public = ri.sheet_public

    handwriting_states: Dict[str, Any] = {}

    def handwriting_state(folder: Path, index: ri.Index, summary: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """What Results needs for handwriting reading and the boxed-fields AI pass.

        Worked out from the index, and kept until the record or the checkpoint of a reading changes (a read that
        stopped part-way only wrote that); the unsure boxes are the index's count of each sheet's.
        """
        def with_unsure(state: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
            if state is None:
                return None
            boxes, sheets = index.unsure()
            if not boxes:
                return state
            result = dict(state)
            result["unsureBoxes"] = boxes
            result["unsureSheets"] = sheets
            return result

        try:
            stat = (folder / ".crator" / runstore.HANDWRITING_CHECKPOINT).stat()
            mark = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            mark = None
        # The engine statuses and handwriting rows only: a correction or a name leaves the reading's progress as it was.
        stored = index.meta("signature") or {}
        signature = json.dumps([stored.get("sheets.jsonl"), stored.get("handwriting.jsonl")])
        cached = handwriting_states.get(str(folder))
        if cached is not None and cached[0] == (mark, signature):
            return with_unsure(cached[1])
        from src.generic.handwriting_plan import ai_boxes, ai_unsure_zones, plan_zones, readers_summary, recorded_engine, zone_name

        meta = index.batch().meta
        state = None
        summary = summary if isinstance(summary, dict) else {}
        if ai_unsure_zones(meta):
            # The reader a reading started from Results uses by default (handwriting_plan.
            # recorded_engine): each box as set in the template after a run read that way
            # (and for runs from before the choice), offline after Offline only, Off, or a
            # run without an AI key. ``zones`` is 0 when that reader can read no box (boxes
            # that hold several values need AI).
            engine = recorded_engine(summary)
            gemini, offline, _skipped = plan_zones(meta, engine)
            readers = readers_summary(meta)
            record = summary.get("handwriting") if isinstance(summary.get("handwriting"), dict) else {}
            progress = ri.handwriting_progress(index)
            state = {
                "zones": len(gemini) + len(offline),
                "engines": [name for name, zones in (("local", offline), ("gemini", gemini)) if zones],
                "read": progress["sheets"] > 0,
                # The default reader: "local" (offline) or "template" (each box as set in the template).
                "reader": engine,
                # The boxes set to AI in the template (read with AI by "template" when a key is set up).
                "aiBoxes": [zone_name(zone) for zone in ai_boxes(meta)],
                # Every handwriting box of the template, those the offline reader can read, and those only AI can read.
                "total": readers["zones"],
                "offline": readers["offline"],
                "aiOnly": readers["aiOnly"],
                # What processing (or the last reading started here) chose: "template" / "local" /
                # "off" ("ai" for runs of round 4; None before the choice existed).
                "choice": record.get("choice"),
                # Boxes that reading left blank because only AI can read them (several values in one box).
                "skipped": [item.get("name") for item in record.get("skipped") or [] if isinstance(item, dict)],
                **progress,
            }
        handwriting_states[str(folder)] = ((mark, signature), state)
        return with_unsure(state)

    def light_summary(folder: Path) -> Dict[str, Any]:
        """The summary ``load_run`` gives (run.json with the template's answer, handwriting and printed columns),
        without reading a sheet."""
        try:
            return dict(ri.Batch(folder).summary)
        except PermissionError:  # a record file held at that instant: momentary, asked again
            raise _error(503, RECORD_BUSY) from None

    @router.get("/runs")
    def list_runs():
        try:
            return {"runs": registry.list()}
        except PermissionError:
            raise _error(503, LIST_BUSY) from None

    @router.post("/runs/open")
    async def open_run(request: Request):
        body = await json_body(request)
        folder = body.get("dir")
        if body.get("pick"):
            try:
                # Off the event loop: the folder window stays open while the user looks, and a waiting
                # loop answered nothing else meanwhile (a second click then opened a second window).
                folder = await run_in_threadpool(ctx.pick_folder, "Open a CRATOR results folder")
            except FolderWindowOpen as exc:
                raise _error(409, str(exc)) from None
            except Exception as exc:
                raise _error(500, f"Could not open the folder picker: {exc}") from None
            if not folder:
                raise _error(400, "No folder selected.")
        if not folder:
            raise _error(400, "No results folder was given.")
        path = Path(str(folder)).expanduser()
        if not runstore.has_run(path):
            raise _error(404, "That folder has no CRATOR results (.crator record). Choose the output folder of a CRATOR run.")
        try:
            registry.add(path)
        except PermissionError:  # the list of batches held at that instant (WP-A's review, L6)
            raise _error(503, LIST_BUSY) from None
        try:
            summary = runstore.read_summary(path)
        except PermissionError:
            raise _error(503, RECORD_BUSY) from None
        return {"ok": True, "dir": str(path.resolve()), "summary": summary}

    @router.get("/runs/peek")
    def peek_run(dir: str):
        """Does this output folder already hold results, and which (sheet count, the scans folder they
        came from, when), with reviewer work? Used before processing into a folder: the Process screen
        warns that they would be replaced and offers ``suggestion``, a new folder beside it (owner,
        1 November 2026: two bundles processed into one folder replaced the first one's files).
        """
        path = Path(dir).expanduser()
        if not path.is_absolute() or not runstore.has_run(path):
            return {"exists": False}
        return folder_results(path)

    def folder_results(path: Path, suggestion: Optional[Path] = None) -> Dict[str, Any]:
        """``/runs/peek``'s answer for a folder that holds a batch's record."""
        try:
            edits = runstore.read_edits(path)
        except PermissionError:
            raise _error(409, "This batch's corrections cannot be read just now (another program has edits.json open): "
                              "try again in a moment.") from None
        corrected = sum(1 for entry in edits.values() if (entry.get("values") or {}))
        verified = sum(1 for entry in edits.values() if entry.get("verified"))
        try:
            summary = runstore.read_summary(path)
        except Exception:
            summary = {}
        try:
            total = int((summary.get("counts") or {}).get("total") or 0)
        except Exception:
            total = 0
        graded = (path / runstore.RUN_DIR_NAME / "evaluation.json").is_file()
        if suggestion is None:
            from src.generic.run_folders import next_free_folder

            try:
                suggestion = next_free_folder(path)
            except OSError:
                suggestion = None
        return {
            "exists": True, "sheets": total, "corrected": corrected, "verified": verified, "graded": graded,
            "inputDir": str(summary.get("inputDir") or ""), "created": summary.get("created") or summary.get("finished"),
            "templateName": summary.get("templateName") or "", "suggestion": str(suggestion) if suggestion else None,
        }

    @router.get("/batches/plan")
    async def plan_batch_files(input: str, output: Optional[str] = None, move: int = 0, processed: Optional[str] = None, errors: Optional[str] = None,
                               copies: Optional[str] = None):
        """``plan_batch``'s answer (below) and, for the scans read going to Processed_files / Error_files (ADR-057):
        ``scansBusy`` (an earlier batch's scans are being moved out: Start waits), ``scansLeft`` (some could not be
        moved), ``movesOff`` (the folder is inside Processed_files / Error_files), ``moveProblem`` (with ``move=1``:
        why the chosen folders cannot be used), ``processedDir`` / ``errorDir``. The result files' name (E2_1928) is
        the batch's name and the count of GET /batches/count (``result_files.name_with_total``)."""
        answer = await plan_batch_names(input, output)
        from agent.file_moves import choice_problem
        from src.generic.scan_moves import chosen_roots
        from src.generic.sheet_files import crator_folder_of

        scans = Path(input).expanduser()
        if scans.is_absolute() and scans.is_dir():
            moves = getattr(ctx, "file_moves", None)
            if moves is not None:
                answer["scansBusy"] = moves.busy_scans(scans)
                answer["scansLeft"] = moves.left_behind(scans)
            inside = crator_folder_of(scans)
            answer["movesOff"] = f"This folder is inside “{inside.name}”: its scans are read, and stay where they are." if inside else None
            roots = chosen_roots(scans, processed or None, errors or None)
            answer["processedDir"], answer["errorDir"] = str(roots["p"]), str(roots["e"])
            if move:
                root = Path(output).expanduser() if output else None
                answer["moveProblem"] = choice_problem(scans, {"on": True, "processed": processed or None, "errors": errors or None},
                                                       root if root is not None and root.is_absolute() else None)
            if copies and copies.strip():
                # "Save JPG copies in" (ADR-067): where the copies go, and why that folder cannot hold them (Start waits).
                from src.generic.result_files import copies_folder_problem

                root = Path(output).expanduser() if output else None
                answer["compressDir"] = copies.strip()
                answer["copiesProblem"] = copies_folder_problem(
                    copies, scans, root if root is not None and root.is_absolute() else None,
                    list(roots.values()) if move else [])
        return answer

    async def plan_batch_names(input: str, output: Optional[str] = None):
        """The batch a scans folder makes in an output folder (SilverZone, 11 November 2026): its name after its
        bundles (``src/generic/bundles.py``) or the ``problem`` that stops it, where its record goes (``dir``),
        and, when that batch is already there, what it holds (``existing``, as ``/runs/peek``) with ``suggestion``,
        the record folder of a copy ("E2_E4 (2)") that no record or result file has yet, and its ``suggestionName``.
        ``outputProblem``: why the output folder cannot be one (one of CRATOR's own folders), or None."""
        from src.generic.bundles import plan_batch_quick
        from src.generic.result_files import (
            BATCHES_FOLDER, batch_folder, batch_taken, compressed_folder, free_batch_name, output_folder_problem,
        )
        from src.generic.run_hooks import skip_dir_for

        scans = Path(input).expanduser()
        if not scans.is_absolute() or not scans.is_dir():
            return {"name": None, "problem": "The scans folder was not found. Choose it again.", "bundles": [], "sheets": 0}
        # Named from its bundle folders without listing every sheet ("sheets": None; GET /batches/count counts them, ADR-056).
        plan = await run_in_threadpool(plan_batch_quick, scans, skip_dir_for(scans))
        answer: Dict[str, Any] = plan.as_dict()
        root = Path(output).expanduser() if output else None
        if root is None or not root.is_absolute():
            return answer
        answer["outputProblem"] = output_folder_problem(root)
        if answer["outputProblem"]:
            return answer
        answer["compressDir"] = str(compressed_folder(root))
        answer["batchesDir"] = str(root / BATCHES_FOLDER)
        if not plan.name:
            return answer
        folder = batch_folder(root, plan.name)
        answer["dir"] = str(folder)
        if batch_taken(root, plan.name):
            copy = free_batch_name(root, plan.name)
            if runstore.has_run(folder):
                existing = folder_results(folder, batch_folder(root, copy))
            else:
                existing = {"exists": True, "sheets": 0, "filesOnly": True, "suggestion": str(batch_folder(root, copy))}
            existing["suggestionName"] = copy
            answer["existing"] = existing
        return answer

    sheet_counts = SheetCounts()
    router.sheet_counts = sheet_counts  # type: ignore[attr-defined]  # the scans move drops a folder's count (ADR-057)

    @router.get("/batches/count")
    def count_batch_sheets(input: str):
        """How many sheets the scans folder holds: ``{state: counting|done|error, found, sheets}``, counted in the
        background (agent/sheet_counts.py, ADR-056); ask again while it is counting."""
        scans = Path(input).expanduser()
        if not scans.is_absolute() or not scans.is_dir():
            return {"state": "error", "found": 0, "sheets": None, "error": "The scans folder was not found. Choose it again."}
        return sheet_counts.get(scans)

    form_looks = FormLooks(lambda: ctx.resource_path("templates", "config.json"))
    router.form_looks = form_looks  # type: ignore[attr-defined]  # a run that starts ends them; a scans move drops them

    @router.get("/batches/form")
    def look_at_forms(input: str, template: str):
        """Do the first sheets of the scans folder look like the template? Looked at in the background, exactly as the run
        would (agent/form_looks.py): ``{state: looking}``, ask again; or ``{state: done, verdict: fits|other|some|unknown,
        looked, errors, noMarks, folders, named, naming}`` (src/generic/form_look.look). Only advice: Start never waits."""
        template_or_404(template)
        scans = Path(input).expanduser()
        moves = getattr(ctx, "file_moves", None)
        if not scans.is_absolute() or not scans.is_dir() or (moves is not None and moves.busy_scans(scans)):
            return dict(FORM_UNKNOWN, state="done")

        def others():
            """The templates these sheets may belong to, the user's own before the built-in ones."""
            fit = [item for item in library.list() if item["id"] != template and not item.get("problem")
                   and item.get("usesMarkers") and item.get("hasReference")]
            fit.sort(key=lambda item: bool(item["builtin"]))
            return [(item["id"], item["name"], library.template_path(item["id"]), bool(item["builtin"])) for item in fit]

        return form_looks.get(scans, template, library.template_path(template), others, library.user_root)

    @router.post("/runs/forget")
    async def forget_run(request: Request):
        body = await json_body(request)
        if body.get("dir"):
            registry.remove(body["dir"])
            try:
                indexes.drop(Path(str(body["dir"])).expanduser().resolve())  # its list on this computer goes too
            except OSError:
                pass
        return {"ok": True}

    def result_columns(summary: Dict[str, Any]) -> List[Dict[str, Any]]:
        """The result files' columns in order, as the Column order dialog lists them: ``{"name", "title",
        "fixed"}``: ``name`` the column's own name (CRATOR's: its usual title), ``title`` the one the files
        use, ``fixed`` the key of one of CRATOR's own columns ("file", "error", ...) or None."""
        from src.generic import result_layout
        from src.generic.export import file_layout

        titles = result_layout.clean_titles(summary.get("resultTitles"))
        hidden = result_layout.clean_hidden(summary.get("resultHidden"))  # left out of the files, still listed
        checked = set(summary.get("handwritingColumns") or [])  # an unsure value is listed in Handwriting To Check
        return [
            {"name": result_layout.FIXED[key] if key else str(item), "title": result_layout.title(item, titles), "fixed": key,
             **({"hidden": True} if result_layout.is_hidden(item, hidden) else {}),
             **({"toCheck": True} if not key and item in checked else {})}
            for item in file_layout(summary)
            for key in [result_layout.fixed_key(item)]
        ]

    def ai_done(summary: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """``ai_resend.answers_in`` with its words (ADR-071); None when AI has no answer in the run."""
        from src.generic.ai_resend import answers_in, done_words

        done = answers_in(summary)
        return {**done, "words": done_words(done)} if done else None

    def summary_answer(folder: Path, summary: Dict[str, Any], batch: Any) -> Dict[str, Any]:
        """The parts of the summary that read no sheet."""
        meta = batch.meta
        # The Access file: the batch's .mdb, or the .accdb of a batch not written again since 23 November 2026.
        files = {kind: str(path) for kind, path in existing_result_paths(folder, summary).items()}
        evaluation = None
        result_path = folder / ".crator" / "evaluation_result.json"
        if result_path.is_file():
            evaluation = {"updated": result_path.stat().st_mtime}
        seal_status = {}
        demo = summary.get("demo")
        if isinstance(demo, dict):
            from src.licensing.store import read_json

            failure = read_json(folder / ".crator/seal.failed.json") or {}
            failed = bool(failure) and all(failure.get(field) == demo.get(field) for field in ("runId", "ticketId"))
            seal_status = {
                "sealPending": not failed and not (folder / ".crator/seal.json").is_file(),
                "sealFailure": failure.get("code") if failed else None,
            }
        page = batch.document.get("pageDimensions") or summary.get("pageDimensions")
        try:
            ai_state, ai_unread = ai_batches.state(folder), False
        except BatchBusy:  # its state not read just now and never shown: the batch opens, the screen asks again
            ai_state, ai_unread = None, True
        return {
            "dir": str(folder),
            "summary": summary,
            "pageDimensions": page,
            "aiBatchUnread": ai_unread,
            # What the review shows: the frame plus zones outside it (contact boxes below the markers).
            "viewExtent": view_extent(meta, page),
            "overlay": overlay_model(meta),
            "questions": question_columns(meta) if meta else [],
            "identityColumns": role_columns(meta, "identity") if meta else [],
            "setColumns": role_columns(meta, "set") if meta else [],
            "infoColumns": role_columns(meta, "info") if meta else [],
            "handwritingZones": [zone for zone in (meta or {}).get("zones", []) if zone.get("kind") == "handwriting"],
            # Its Google batch (AI at half price): waiting, finished, or None.
            "aiBatch": ai_state,
            # What AI already read in this run, when and at what cost (ADR-071): Results says so, and asks before a re-send.
            "aiDone": ai_done(summary),
            # Every column of the result files in order, CRATOR's own among the template's (Column order).
            "resultColumns": result_columns(summary),
            "files": files,
            # How the batch's result files were last written (src/generic/finish.py): a failed or interrupted finish names its step.
            "finish": finish_state(folder),
            # What the result files do not show yet (a change made while they could not be written; review F1).
            "filesBehind": files_behind(folder),
            "evaluation": evaluation,
            **seal_status,
        }

    def list_state(index: ri.Index) -> Dict[str, Any]:
        """The counts and the index's version, sent with every answer that shows sheets: the screen shows a list and
        its counts from one version (ADR-056)."""
        return {**index.stats(), "version": index.version}

    @router.get("/runs/summary")
    def run_summary(dir: str):
        folder = known_run(dir)
        try:
            with indexes.use(folder, verify=True) as index:  # opening the batch: edits.json's bytes compared (F6)
                batch = index.batch()
                summary = dict(batch.summary)
                state = list_state(index)
                runstore.write_counts(folder, index.counts(state))  # the run list shows counts as they are now
                answer = summary_answer(folder, summary, batch)
                answer.update(state)
                answer["total"] = index.total()
                # Every column's longest value in the batch and, per kind of status cell, the sheet with the most
                # issues: the screen keeps column widths steady whichever rows are fetched (C3).
                answer["widths"] = index.meta("widths") or {}
                answer["sizers"] = [sheet_public(index.final(i)) for i, _size in (index.meta("sizers") or {}).values() if index.has(i)]
                answer["handwriting"] = handwriting_state(folder, index, summary)
                answer["indexNote"] = indexes.note(folder)
                return answer
        except Exception as exc:
            preparing = getattr(exc, "progress", None)
            if preparing is None:
                raise
        # The list is being prepared: everything that reads no sheet, and how far the list got.
        try:
            batch = ri.Batch(folder)
        except PermissionError:  # a record file held at that instant: momentary, asked again
            raise _error(503, RECORD_BUSY) from None
        summary = dict(batch.summary)
        answer = summary_answer(folder, summary, batch)
        answer.update({"preparing": preparing, "statusCounts": None, "issueCounts": None, "reviewedCount": None,
                       "handwriting": None, "version": None, "indexNote": indexes.note(folder)})
        return answer

    @router.get("/runs/index")
    def run_index_progress(dir: str):
        """How far a batch's list got while it is prepared (null: ready)."""
        folder = known_run(dir)
        return {"preparing": indexes.progress(folder)}

    @router.post("/runs/index/cancel")
    async def run_index_cancel(request: Request):
        """The screen that waited for a batch's list was left: a build started for it stops (nothing half-built stays)."""
        body = await json_body(request)
        indexes.cancel(known_run(body.get("dir")))
        return {"ok": True}

    def filter_args(status: str = "", issue: str = "", q: str = "") -> Dict[str, str]:
        return {"status": status or "", "issue": issue or "", "q": q or ""}

    @router.get("/runs/sheets")
    def run_sheets(dir: str, status: str = "", issue: str = "", q: str = "", offset: int = 0, limit: int = 200, columns: str = ""):
        folder = known_run(dir)
        limit = max(1, min(2000, int(limit)))
        offset = max(0, int(offset))
        chosen_columns = [column for column in columns.split(",") if column] or None
        with indexes.use(folder) as index:
            where = filter_args(status, issue, q)
            return {
                "total": index.count(**where),
                "offset": offset,
                "columns": index.batch().summary.get("columns", []),
                "sheets": [sheet_public(sheet, chosen_columns) for sheet in index.page(**where, offset=offset, limit=limit)],
                **list_state(index),
            }

    @router.get("/runs/sheets/ids")
    def run_sheet_ids(dir: str, status: str = "", issue: str = "", q: str = "", offset: int = 0, limit: int = -1, version: Optional[int] = None):
        """The sheet numbers of a list in its order (all of them, or a part): a selection of every sheet of the list is
        these numbers as they are at the click; a Shift-click range is a part of them. ``version``: the list the user saw;
        when the list is another one now, nothing is answered (409 list_changed), never other sheets."""
        folder = known_run(dir)
        with indexes.use(folder) as index:
            if version is not None and int(version) != index.version:
                raise ri.ListChanged("The list changed while you were selecting: select the sheets again.")
            where = filter_args(status, issue, q)
            return {"total": index.count(**where), "offset": max(0, int(offset)),
                    "items": index.ids(**where, offset=max(0, int(offset)), limit=int(limit)), "version": index.version}

    @router.post("/runs/sheets/match")
    async def run_sheet_match(request: Request):
        """Which of the selected sheets are still in the list (the rest leave the selection, as a reload did)."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        items = [int(item) for item in body.get("items") or [] if isinstance(item, int) and not isinstance(item, bool)]
        with indexes.use(folder) as index:
            where = filter_args(body.get("status") or "", body.get("issue") or "", body.get("q") or "")
            return {"items": index.matching(items, **where), "version": index.version}

    @router.get("/runs/sheets/position")
    def run_sheet_position(dir: str, i: int, status: str = "", issue: str = "", q: str = ""):
        """Where a sheet is in the list ("n of m"; -1: not in it)."""
        folder = known_run(dir)
        with indexes.use(folder) as index:
            where = filter_args(status, issue, q)
            return {"position": index.position(int(i), **where), "total": index.count(**where), "version": index.version}

    @router.get("/runs/sheet")
    def run_sheet(dir: str, i: int):
        folder = known_run(dir)
        with indexes.use(folder) as index:
            if not index.has(int(i)):
                raise _error(404, "Sheet not found in this run.")
            sheet = index.full_sheet(int(i))
            meta = index.batch().meta
        payload = sheet_public(sheet)
        payload.update(
            {
                "path": sheet.get("path"),
                "marked": marked_by_label(sheet, meta),
                "stats": sheet.get("stats", {}),
                "zones": sheet.get("zones", {}),
                "light": sheet.get("light", []),
                "aligned": sheet.get("M") is not None,
                "turned": bool(sheet.get("turned")),  # scanned upside down: read and shown upright (ADR-063)
                "hwError": sheet.get("hwError"),
                "aiRead": sheet.get("aiRead") or {},  # each value AI gave that was laid over tidied or settled (ADR-062)
            }
        )
        return payload

    @router.get("/runs/sheet/image")
    def run_sheet_image(dir: str, i: int, w: int = 1240, aligned: int = 1, extent: int = 0):
        folder = known_run(dir)
        # Only the sheet's record line: answered while a reading or a correction is folded in (never "preparing").
        with indexes.use(folder, base_only=True) as index:
            if not index.has(int(i)):
                raise _error(404, "Sheet not found in this run.")
            sheet = index.base_row(int(i))  # its scan, where it was read, its fingerprint, how it was straightened
            batch = index.batch()
        page = batch.document.get("pageDimensions") or batch.summary.get("pageDimensions")
        from src.generic.sheet_files import SCAN_NOT_AVAILABLE, locate_scan

        # The picture where it is now (Processed_files / Error_files after a move); the record keeps where it was read.
        # Only this sheet's own scan is ever shown (its fingerprint), never another file at its place (ADR-057).
        scan = locate_scan(folder, sheet)
        if scan is None:
            raise _error(404, SCAN_NOT_AVAILABLE)
        located = dict(sheet, path=str(scan))
        try:
            image = sheet_image(located, page, width=w, aligned=bool(aligned), extent=view_extent(batch.meta, page) if extent else None)
        except FileNotFoundError as exc:
            raise _error(404, str(exc)) from None
        response = Response(content=encode_jpeg(image, 86), media_type="image/jpeg")
        response.headers["Cache-Control"] = "private, max-age=600"
        return response

    def key_error_text(exc: KeyError) -> str:
        return str(exc.args[0]) if exc.args else str(exc)

    def check_values(values: Any) -> Dict[str, Any]:
        if not isinstance(values, dict):
            raise _error(400, "values must be an object of column -> value")
        for value in values.values():
            if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int, float))):
                raise _error(400, "Each value must be text.")
        return values

    def sheet_number(value: Any) -> int:
        if isinstance(value, bool):
            raise ValueError("not a sheet number")
        return int(value)

    def corrections_while_written(folder: Path) -> None:
        """A correction saved while the batch's result files are being written (the run's finish, a files job) may not be
        in them: noted, so Results says the files do not show it until they are saved again (review F1)."""
        from src.generic.finish import files_busy, note_files_behind

        if files_busy(folder):
            note_files_behind(folder, "corrections made while the result files were being written")

    @router.post("/runs/sheet/edit")
    async def edit_sheet(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        try:
            index_number = sheet_number(body.get("i", -1))
        except (TypeError, ValueError):
            raise _error(400, "i must be a sheet number.") from None
        values = check_values(body.get("values") or {})
        verified = body.get("verified")
        if verified is not None and not isinstance(verified, bool):
            raise _error(400, "verified must be true or false.")

        def work() -> Dict[str, Any]:
            shown: Dict[str, Any] = {}
            try:
                # Beside a reading or a bulk action being folded in, written at once (folded in after); a build is waited for.
                with indexes.for_change(folder) as change:
                    index = change.index
                    if not index.has(index_number):
                        raise _error(404, "Sheet not found in this run.")
                    shown = index.final(index_number).get("values") or {}
                    if change.beside:
                        ri.edit_beside(index, index_number, values, verified, change.places)
                        return {"sheet": None, "listChanged": True, "corrections": sum(value != shown.get(column) for column, value in values.items())}
                    result = ri.edit(index, index_number, values, verified)
                    state = list_state(index)
                    runstore.write_counts(folder, index.counts(state))  # keeps the run list (and the sidebar badge) current
                    corrections = sum(value != shown.get(column) for column, value in values.items())
                    return {"sheet": sheet_public(result["sheet"]), "corrections": corrections, **state}
            except ri.Saved:
                # It IS in edits.json; the list is folded in or built again: saved, the screen reads the sheet again.
                return {"sheet": None, "listChanged": True, "corrections": sum(value != shown.get(column) for column, value in values.items())}

        try:
            result = await run_in_threadpool(work)
        except KeyError as exc:
            raise _error(400, key_error_text(exc)) from None
        except PermissionError:
            raise _error(409, CORRECTIONS_BUSY.format("saved")) from None
        # After the index's lock is let go (run.json's lock is taken for the note: batch_lock's order).
        await run_in_threadpool(corrections_while_written, folder)
        metrics.count("use.reviewCorrections", result.pop("corrections"))
        # Counts ride along so the review screen needs no summary reload per edit.
        return {"ok": True, **result}

    # ------------------------------------------------- several sheets at once

    undo_log: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    undo_lock = threading.Lock()
    UNDO_KEEP = 20

    def remember_undo(folder: Path, action: str, result: Dict[str, Any], columns: List[str]) -> str:
        """Keep what a bulk action replaced and what it wrote (Undo leaves newer corrections alone)."""
        token = secrets.token_urlsafe(12)
        packed = ri._pack({"before": result["before"], "after": result["after"]})  # small in memory at any size
        with undo_lock:
            undo_log[token] = {"dir": str(folder), "action": action, "packed": packed, "columns": columns}
            while len(undo_log) > UNDO_KEEP:
                undo_log.popitem(last=False)
        return token

    def take_undo(folder: Path, token: str) -> Optional[Dict[str, Any]]:
        with undo_lock:
            record = undo_log.get(token)
            if record is None or record["dir"] != str(folder):
                return None
            undo_log.pop(token)
        return {**{key: value for key, value in record.items() if key != "packed"}, **ri._unpack(record["packed"]), "stored": record}

    def selected_sheets(body: Dict[str, Any], index: ri.Index) -> List[int]:
        """The sheets a bulk request names: ``items`` (sheet numbers) or ``filter`` (status/issue/q)."""
        items = body.get("items")
        selection_filter = body.get("filter")
        if items is not None:
            if not isinstance(items, list):
                raise _error(400, "items must be a list of sheet numbers.")
            try:
                indices = list(dict.fromkeys(sheet_number(item) for item in items))
            except (TypeError, ValueError):
                raise _error(400, "items must be a list of sheet numbers.") from None
            missing = index.missing(indices)
            if missing:
                raise _error(404, f"{missing} of the selected sheets {'is' if missing == 1 else 'are'} not in these results. Reload the results and try again.")
            chosen = indices
        elif isinstance(selection_filter, dict):
            chosen = index.ids(**filter_args(selection_filter.get("status") or "", selection_filter.get("issue") or "", selection_filter.get("q") or ""))
        else:
            raise _error(400, "Select at least one sheet.")
        if not chosen:
            raise _error(400, "No sheets match the selection.")
        return chosen

    @router.post("/runs/sheets/bulk")
    async def bulk_sheets(request: Request):
        """Verify, unverify, set a value on, or revert many sheets: one write of edits.json.

        Body: ``{dir, action, items: [i, ...] | filter: {status, issue, q}, values?}``
        or ``{dir, action: "undo", undo: <token from an earlier answer>}``.
        """
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        action = str(body.get("action") or "").strip().lower()
        if action not in (*runstore.BULK_ACTIONS, "undo"):
            raise _error(400, "Unknown action. Use verify, unverify, set, revert or undo.")
        values: Dict[str, Any] = {}
        if action == "set":
            values = check_values(body.get("values"))
            if not values:
                raise _error(400, "Choose a column and a value to set.")
        record = None
        if action == "undo":
            record = take_undo(folder, str(body.get("undo") or ""))
            if record is None:
                raise _error(410, "This change can no longer be undone.")

        def work() -> Dict[str, Any]:
            try:
                # Beside a reading or a bulk action being folded in, written at once (folded in after); a build is waited
                # for while it goes on (never answered "done" without it).
                with indexes.for_change(folder) as change:
                    index = change.index
                    if change.beside:
                        result = (ri.undo_beside(index, record, change.places) if record is not None
                                  else ri.bulk_beside(index, selected_sheets(body, index), action, values or None, change.places))
                    elif record is not None:
                        result = ri.undo(index, record)
                    else:
                        result = ri.bulk(index, selected_sheets(body, index), action, values or None)
                    if result.get("deferred"):  # many sheets: written; the list is updated in the background
                        return {**result, "state": {"listChanged": True}}
                    state = list_state(index)
                    runstore.write_counts(folder, index.counts(state))
                    return {**result, "state": state}
            except ri.Saved as saved:  # written, the list not updated with it: saved; folded in or built again
                return {**saved.result, "state": {"listChanged": True}}

        try:
            result = await run_in_threadpool(work)
        except (KeyError, ValueError) as exc:
            if record is not None:  # the undo did not happen: keep it available
                with undo_lock:
                    undo_log[str(body.get("undo"))] = record["stored"]
            raise _error(400, key_error_text(exc) if isinstance(exc, KeyError) else str(exc)) from None
        except PermissionError:
            if record is not None:  # nothing was changed: the undo stays available
                with undo_lock:
                    undo_log[str(body.get("undo"))] = record["stored"]
            raise _error(409, CORRECTIONS_BUSY.format("changed")) from None
        except BaseException:
            if record is not None:
                with undo_lock:
                    undo_log[str(body.get("undo"))] = record["stored"]
            raise
        await run_in_threadpool(corrections_while_written, folder)  # after the index's lock is let go (batch_lock's order)
        if result.get("deferred"):
            indexes.fold_in_later(folder)  # the list follows in the background, with its progress
        metrics.count("use.reviewCorrections", int(result["changed"]))
        token = remember_undo(folder, action, result, list(values)) if action != "undo" and result["changed"] else None
        return {
            "ok": True,
            "action": action,
            "matched": result["matched"],
            "changed": result["changed"],
            "undo": token,
            **result["state"],
        }

    @router.get("/runs/sheets/files")
    def run_sheet_files(dir: str, status: str = "", issue: str = "", q: str = ""):
        """File names of every sheet matching a filter (copying a large selection)."""
        folder = known_run(dir)
        with indexes.use(folder) as index:
            chosen = index.ids(**filter_args(status, issue, q))
            return {"total": len(chosen), "items": chosen, "files": index.files(chosen)}

    @router.post("/runs/sheets/names")
    async def run_sheet_names(request: Request):
        """File names of chosen sheets (copying a selection made of sheet numbers)."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        items = [int(item) for item in body.get("items") or [] if isinstance(item, int) and not isinstance(item, bool)]
        with indexes.use(folder) as index:
            return {"items": items, "files": index.files(items)}

    @router.post("/runs/export-selected")
    async def export_selected_sheets(request: Request):
        """CSV + Excel of the selected sheets only, saved in the results folder under a new name."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))

        def chosen() -> Any:
            with indexes.use(folder, wait=ACTION_WAIT_S) as index:  # waits for work on the list while it goes on
                return sorted(set(selected_sheets(body, index))), index.total()  # run order, like the full results

        wanted, total = await run_in_threadpool(chosen)
        ordered = wanted
        from src.generic.export import export_selected_stream

        try:
            # The chosen sheets one at a time (ADR-056 stage 2): never the whole selection in the agent.
            written = await run_in_threadpool(export_selected_stream, folder, wanted, total)
        except PermissionError:
            raise _error(409, "The results folder cannot be written to (is a file open in Excel?). Close it and try again.") from None
        except OSError as exc:
            raise _error(500, f"The selected sheets could not be exported: {exc}") from None
        exported(["csv", "xlsx"])
        return {"ok": True, "count": len(ordered), "files": {"csv": written["csv"], "xlsx": written["xlsx"]}, "name": written["name"]}

    def output_notes(written: Dict[str, Any]) -> Dict[str, Any]:
        """The Access problem of a result-file rebuild, worded like the finished-run panel."""
        reason = written.get("accessWarning")
        if reason and any(code in reason for code in ("[WinError 5]", "[WinError 32]", "[Errno 13]")):
            # The new database could not replace the old one (open in Access, or
            # read-only): say so instead of the system message with two paths.
            reason = "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again."
        return {"accessWarning": reason or None, "warnings": [f"Access database was not created: {reason}"] if reason else []}

    def start_files_job(folder: Path, formats: List[str], label: str = "", wait: bool = False) -> Dict[str, Any]:
        """Write the batch's result files again as a job with progress (agent/finish_jobs.py): Save result files, and
        any change that rewrites them (Column order, ADR-058). The job's result: ``files`` and the notes. ``wait``: after
        a change the record already holds (review F1): never refused for another writer, the job waits for it."""
        from agent.finish_jobs import start_finish_job

        def done(written: Dict[str, Any]) -> Dict[str, Any]:
            cache.invalidate(folder)
            exported(written)
            return {"files": written, **output_notes(written), "fileWarnings": written.get("fileWarnings") or []}

        try:
            return start_finish_job(ctx, jobs, folder, formats, done=done, label=label, wait=wait)
        except RuntimeError:  # the run's finish, another job or another window is writing them (finish.files_lock)
            from src.generic.finish import BUSY_WORDS

            raise _error(409, BUSY_WORDS) from None

    ANOTHER_FILES_JOB = ("The result files are being written by another job now, which may not show this change. When it "
                         "ends, Results says what the files do not show; click Save result files then.")

    def files_after_change(folder: Path, formats: List[str], job: Any = None) -> Dict[str, Any]:
        """The batch's result files written after a change its record already holds (the Intelligence switch, a column
        order, a handwriting reading; review F1): another writer of the files is waited for (the job says so), and
        files that still cannot be written never make the change look failed: the answer says why (``filesNotWritten``)
        and Results keeps saying what the files do not show (``finish.note_files_behind``, noted before the change)."""
        from agent.finish_jobs import WAIT_FOR_FILES
        from src.generic.export import build_outputs
        from src.generic.finish import failure_words

        said: List[bool] = []

        def waiting() -> None:
            if job is not None and not said:
                said.append(True)
                job.message("Waiting: the result files of this batch are being written (the run's finish, Save result "
                            "files or another CRATOR window); they are written again after that")

        try:
            # keep_locked: a file another program holds keeps its contents and is named (fileWarnings), the rest written.
            written = build_outputs(folder, formats=formats, keep_locked=True, wait=WAIT_FOR_FILES, waiting=waiting)
        except Exception as exc:  # never the change's failure: it is kept, and the files can be saved later
            reason = failure_words(exc) if isinstance(exc, OSError) else (str(exc).strip() or exc.__class__.__name__)
            return {"files": None, "filesNotWritten": f"The result files were not written: {reason} Click Save result files to write them."}
        exported(written)
        return {"files": written, **output_notes(written), "fileWarnings": written.get("fileWarnings") or []}

    router.results_indexes = indexes  # the run's watcher builds a batch's list as soon as its record is in place
    router.start_files_job = start_files_job  # type: ignore[attr-defined]  # Column order (ADR-058) starts it too

    @router.post("/runs/export")
    async def export_run(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        formats = [str(item).lower() for item in body.get("formats") or ["csv", "xlsx"]]
        from src.generic.export import build_outputs

        if body.get("background"):
            # A job with progress (agent/finish_jobs.py, ADR-056): GET /api/jobs/{id} until it is done.
            return {"ok": True, "job": start_files_job(folder, formats)}
        try:
            # Writing the result files takes seconds on a big run: off the event loop (inspection A1).
            written = await run_in_threadpool(build_outputs, folder, formats=formats)
        except PermissionError:
            raise _error(409, "A result file is open in another program (Excel?). Close it and try again.") from None
        exported(written)
        return {"ok": True, "files": written, **output_notes(written)}

    @router.post("/runs/intelligence")
    async def set_run_intelligence(request: Request):
        """The Results screen's Intelligence switch (in-house; owner, 1 November 2026): whether the
        review, the status, grading and the result files use the policy's answers ("Decide") or the
        ordinary reading. The batch's result files are written again in that reading (owner,
        4 November 2026); one open in another program keeps its contents and is named in the reply."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        from src.generic.finish import note_files_behind

        try:
            on = runstore.set_intelligence(folder, bool(body.get("on")))
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        # Noted at once (review F1): until files that show the switch are written, Results says they do not.
        note_files_behind(folder, f"the Intelligence switch (now {'on' if on else 'off'})")
        cache.invalidate(folder)
        present = present_kinds(folder) or ["csv"]
        if body.get("background"):
            # The files in the reading chosen are written by a job with progress (agent/finish_jobs.py, ADR-056); it
            # waits for another writer of the files instead of failing a switch that is made (review F1).
            job = start_files_job(folder, present, wait=True)
            return {"ok": True, "on": on, "job": job, **({} if job else {"files": None, "filesNotWritten": ANOTHER_FILES_JOB})}
        # Also writes the run list counts as the screen shows them.
        files = await run_in_threadpool(files_after_change, folder, present)
        return {"ok": True, "on": on, **files}

    @router.post("/runs/export-readings")
    async def export_run_readings(request: Request):
        """Results, "Save readings" (in-house; owner, 4 November 2026): the whole batch in the readings
        and file types ticked, as new files beside the result files (``export.export_readings``)."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        readings = [str(item) for item in body.get("readings") or []]
        formats = [str(item).lower() for item in body.get("formats") or []]
        from src.generic.export import export_readings

        try:
            written = await run_in_threadpool(export_readings, folder, readings, formats)
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        except PermissionError:
            raise _error(409, "The results folder cannot be written to (is a file open in Excel?). Close it and try again.") from None
        except OSError as exc:
            raise _error(500, f"The readings could not be saved: {exc}") from None
        exported([kind for kind in ("csv", "xlsx") if kind in formats])
        return {"ok": True, **written}

    @router.post("/runs/columns")
    async def order_run_columns(request: Request):
        """Save the order of a batch's result columns (Results, "Column order"; owner, 1 November 2026):
        the batch's result files are written again in that order. ``template: true`` also makes it the
        order of the batch's template (``crator.columns``), so the next batches use it too.

        ``layout`` (10 November 2026: "reorder the file path column or the error column"): every column of
        the result files in order, each template column by name and each of CRATOR's own (File, Error,
        Status, Review Notes, Folder, File Path, Handwriting To Check) as ``{"fixed": key}``
        (``src/generic/result_layout.py``); kept for the batch (``resultLayout``) and, with ``template``,
        for the template. Without it, ``columns`` orders the template's columns only, as before.
        ``titles`` (with ``layout``): the columns' titles in the result files, ``{"columns": {name: title},
        "fixed": {key: title}}`` ("all the output columns are reorganisable and also renamable"). Saved into
        the template, the order also arranges its Layers list the same way ("parity between the results and
        the layers")."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        from src.generic.export import build_outputs
        from src.generic.fields import layers_for_columns, output_columns
        from src.generic.result_layout import for_template, hidden_for, titles_for
        from src.generic.runstore import ColumnOrderError, set_column_order, set_result_layout

        layout = body.get("layout")
        if layout is not None:
            if not isinstance(layout, list) or not all(isinstance(item, (str, dict)) for item in layout):
                raise _error(400, "layout must be a list of column names and {\"fixed\": key} items.")
            try:
                # ``hidden``: the columns left out of the files ({"columns": [...], "fixed": [...]}; owner, 14 November 2026).
                layout = set_result_layout(folder, layout, body.get("titles"), body.get("hidden"))
            except ColumnOrderError as exc:
                raise _error(400, str(exc)) from None
            except PermissionError:  # the batch's template or run.json held at that instant: nothing was saved
                raise _error(409, COLUMNS_BUSY) from None
            ordered = [item for item in layout if isinstance(item, str)]
        else:
            columns = body.get("columns")
            if not isinstance(columns, list) or not all(isinstance(column, str) for column in columns):
                raise _error(400, "columns must be a list of column names.")
            try:
                ordered = set_column_order(folder, columns)
            except ColumnOrderError as exc:
                raise _error(400, str(exc)) from None
            except PermissionError:
                raise _error(409, COLUMNS_BUSY) from None
        from src.generic.finish import note_files_behind

        note_files_behind(folder, "the new column order")  # until files in that order are written (review F1)
        cache.invalidate(folder)
        template: Dict[str, Any] = {"saved": False}
        if body.get("template"):
            template_id = str(runstore.read_summary(folder).get("templateId") or "")
            try:
                if not template_id:
                    raise FileNotFoundError(template_id)
                document, loaded = library.load_with_summary(template_id)
                meta = document["crator"]
                if meta.get("builtin"):
                    template = {"saved": False, "reason": "Built-in templates are read-only: the order was saved for this batch only."}
                else:
                    # The template's own columns in the new order; columns added to it since keep their place after them.
                    natural = output_columns(meta)
                    known = set(natural)
                    order = [column for column in ordered if column in known]
                    order += [column for column in natural if column not in set(order)]
                    document["crator"] = dict(meta, columns=order)
                    # The Layers list in the same order, so the drawer shows what the files list.
                    arranged = layers_for_columns(document["crator"], order)
                    if arranged:
                        document["crator"]["layerOrder"] = arranged
                    if layout is not None:
                        # Where CRATOR's own columns go, and the titles, for the template's next batches.
                        kept = for_template(layout, natural)
                        if kept:
                            document["crator"]["resultLayout"] = kept
                        else:
                            document["crator"].pop("resultLayout", None)
                        titles = titles_for(runstore.read_summary(folder).get("resultTitles"), natural)
                        if titles:
                            document["crator"]["resultTitles"] = titles
                        else:
                            document["crator"].pop("resultTitles", None)
                        hidden = hidden_for(runstore.read_summary(folder).get("resultHidden"), natural)
                        if hidden:
                            document["crator"]["resultHidden"] = hidden
                        else:
                            document["crator"].pop("resultHidden", None)
                    library.save(document, template_id, base_revision=loaded["revision"])  # never over a save made meanwhile
                    template = {"saved": True, "name": meta.get("name") or template_id}
            except FileNotFoundError:
                template = {"saved": False, "reason": "The template of this batch no longer exists: the order was saved for this batch only."}
            except TemplateChanged:
                template = {"saved": False, "reason": "The template was saved somewhere else at the same moment: the order was saved for "
                            "this batch only. Save the order again to put it in the template too."}
            except TemplateLocked:
                raise
            except Exception as exc:
                template = {"saved": False, "reason": f"The template could not be saved: {exc}"}
        present = present_kinds(folder) or ["csv"]
        if body.get("background"):
            # The files in the new order are written by a job with progress (agent/finish_jobs.py, ADR-056); it waits
            # for another writer of the files instead of failing an order that is saved (review F1).
            job = start_files_job(folder, present, f"Result files of {folder.name} in the new column order", wait=True)
            return {"ok": True, "columns": ordered, "template": template, "job": job,
                    **({} if job else {"files": None, "filesNotWritten": ANOTHER_FILES_JOB})}
        files = await run_in_threadpool(files_after_change, folder, present)
        return {"ok": True, "columns": ordered, "template": template, **files}

    @router.get("/runs/template-columns")
    def run_template_columns(dir: str):
        """The batch's result columns as its template arranges them now, and whether that differs from the batch's
        (Column order, **Use the template's order**; src/generic/template_order.py). Reads only."""
        from src.generic.template_order import rows_key, template_rows

        folder = known_run(dir)
        summary = light_summary(folder)
        current = result_columns(summary)
        template_id = str(summary.get("templateId") or "")
        try:
            if not template_id:
                raise FileNotFoundError(template_id)
            meta = library.load(template_id)["crator"]
        except FileNotFoundError:
            return {"template": None, "reason": "The template of this batch no longer exists.", "rows": [], "differs": False}
        except TemplateLocked:
            raise
        except Exception as exc:
            return {"template": None, "reason": f"The template of this batch cannot be read: {exc}", "rows": [], "differs": False}
        rows = template_rows(meta, summary.get("columns") or [], [row["fixed"] for row in current if row["fixed"]],
                             summary.get("handwritingColumns") or [])
        return {"template": {"id": template_id, "name": meta.get("name") or template_id}, "rows": rows,
                "differs": rows_key(rows) != rows_key(current)}

    @router.post("/runs/open-path")
    async def open_run_path(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        # A shared batch (SilverZone): the output folder, which holds its CSV, Excel and Access folders.
        target = output_root(folder)
        which = str(body.get("which") or "folder")
        if which in ("csv", "xlsx", "accdb", "pdf"):
            names = {
                "pdf": [f"{folder.name}_Analysis.pdf"],
            }.get(which, [result_paths(folder)[which].name])  # E2_1928.xlsx: the name result_files gives it
            if which == "accdb":  # E2_1928.mdb, else the E2_1928.accdb of a batch not written again since 23 Nov 2026
                names.append(Path(names[0]).with_suffix(".accdb").name)
            if body.get("file"):
                names = [Path(str(body["file"])).name]
            where = folder if which == "pdf" else result_dir(folder, which)
            candidates = [where / name for name in names]
            target = next((path for path in candidates if path.is_file()), None)
            if target is None:
                raise _error(404, "That file has not been created yet.")
        elif which == "sheet":
            with indexes.use(folder, base_only=True) as index:  # its record line only (as the picture)
                number = int(body.get("i", -1))
                if not index.has(number):
                    raise _error(404, "Sheet not found.")
                sheet = index.base_row(number)
            from src.generic.sheet_files import SCAN_NOT_AVAILABLE, locate_scan

            target = locate_scan(folder, sheet)  # where its scan is now: this sheet's own, never another file
            if target is None:
                raise _error(404, SCAN_NOT_AVAILABLE)
        try:
            ctx.open_path(target)
        except Exception as exc:
            raise _error(500, f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    @router.post("/runs/handwriting")
    async def run_handwriting(request: Request):
        """Read the handwriting zones (AI and offline) of an existing run (post-run enrichment).

        ``engine``: ``template`` (each box as set in the template: the boxes set
        to AI with AI, the boxes set to Offline offline) or ``local`` (everything
        offline); ``ai`` (older clients) is read as ``template``, never as "every
        box with AI". Without it, the run's own reader is kept (a run read offline
        is retried and continued offline; see ``handwriting_plan.recorded_engine``).

        Sheets already read without an error are skipped (the worker resumes
        from handwriting.checkpoint.jsonl). ``again: true`` reads every sheet:
        the checkpoint is moved aside (and handwriting.jsonl copied aside)
        first and both are put back if the job fails or is cancelled;
        handwriting.jsonl is only replaced when the job finishes, and a sheet
        whose new reading failed keeps the values it had (``kept`` in the result).
        """
        from agent.licence import require_batch

        require_batch(request)
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        require_batch(request, folder, handwriting=True)
        try:
            waiting = ai_batches.is_active(folder)
        except BatchBusy as exc:  # its state not read just now: never a reading at full price on that
            raise _error(409, str(exc)) from None
        if waiting:
            raise _error(409, "This batch is waiting for AI's answers from Google: read its handwriting when they are in, or cancel the AI batch.")
        # Off the event loop: the start may wait for the batch's list (its index) while it is being built (ADR-060).
        return await run_in_threadpool(start_handwriting, folder, body, True)

    def start_handwriting(folder: Path, body: Dict[str, Any], guard: bool = False) -> Dict[str, Any]:
        """Start reading an existing run's handwriting as POST /runs/handwriting describes (``body``
        without ``dir``); the agent also calls it after a batch read offline whose unsure boxes are
        to be sent to AI automatically (the Process screen's choice, owner, 1 November 2026).
        ``guard`` (POST /runs/handwriting, ADR-071): a reading that would ask AI again about sheets that already have its
        answers (the unsure sheets at once, or every sheet read again with AI) is refused unless ``resend`` is true."""
        again = body.get("again", False)
        if not isinstance(again, bool):
            raise _error(400, "again must be true or false.")
        resend = body.get("resend", False)
        if not isinstance(resend, bool):
            raise _error(400, "resend must be true or false.")
        try:
            put_kept_answers_first(folder)  # paid answers a Read with AI could not put in: in first, never read again
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None
        summary = runstore.read_summary(folder)
        template_folder = folder / ".crator" / "template"
        from src.generic.fields import compile_template
        from src.generic.handwriting import AI_UNSURE_RESULT_FILE, CHECKPOINT_FILE, FINAL_FILE, keep_earlier_values, read_rows
        from src.generic.handwriting_plan import ai_unsure_zones, handwriting_zones, normalize_engine, plan_zones, record_in_summary, recorded_engine, run_record, unsure_columns

        try:
            template_path = template_file(template_folder)
            meta = compile_template(read_template(template_path)).get("crator") or {}
        except TemplateLocked:
            raise
        except Exception:
            raise _error(400, "The template saved with this run could not be read.") from None
        requested = body.get("engine")
        if requested in (None, ""):
            requested = None
            engine = recorded_engine(summary)
        elif str(requested).strip().lower() == "ai-unsure":
            engine = "ai-unsure"
        else:
            try:
                engine = normalize_engine(str(requested))
            except ValueError:
                raise _error(400, "engine must be template, local or ai-unsure.") from None
            if engine in ("ai-batch", "ai-batch-checks"):
                raise _error(400, "engine must be template, local or ai-unsure (a Google batch is POST /runs/ai-batch).")
        ai_unsure = engine == "ai-unsure"
        if not (ai_unsure_zones(meta) if ai_unsure else handwriting_zones(meta)):
            raise _error(400, "This run's template has no handwriting zones.")
        if ai_unsure and again:
            raise _error(400, "ai-unsure reads only the boxes that are currently flagged; again must be false.")
        # A reader chosen here becomes the run's reader (run.json), so Retry and Continue
        # finish the same reading and the screen describes what the columns hold.
        chosen = engine
        previous = summary.get("handwriting") if isinstance(summary.get("handwriting"), dict) else {}
        remember = not ai_unsure and requested is not None and (previous.get("choice"), previous.get("engine")) != (chosen, engine)
        ai_zones, offline_zones, _skipped = plan_zones(meta, engine)
        if not ai_zones and not offline_zones:
            raise _error(400, "No handwriting box of this run can be read offline: each holds several values, which only AI can read.")
        api_key = ""
        if ai_zones:
            api_key, _source = ctx.gemini_key()
            if not api_key:
                raise _error(400, "No AI key is set up on this computer. Set up AI in Settings, or read the handwriting offline.")
        if guard and ai_zones and (ai_unsure or again) and not resend:
            refuse_resend(folder, "unsure" if ai_unsure else "template", summary)  # ADR-071: never a silent second payment
        if ai_unsure:
            # From the batch's index, stopping at the first unsure box (ADR-056 stage 2: never the whole batch here).
            with indexes.use(folder, wait=ACTION_WAIT_S) as index:  # waits for a list being built while that goes on (ADR-060)
                flagged = index.any_sheet(lambda sheet: unsure_columns(sheet, ai_zones))
            if not flagged:
                raise _error(400, "This batch has no unsure or crossed-out handwriting boxes to read with AI.")
        if offline_zones:
            from src.generic.handwriting_local import available

            if not available():
                raise _error(400, "The offline handwriting reader is not installed (onnxruntime).")
        input_dir = Path(summary.get("inputDir") or "")
        # The batch's own sheets are read, wherever they are now (moved to Processed_files, or the scans folder gone).
        if not scans_reachable(folder):
            raise _error(400, f"The scans of this batch are no longer where they were read or moved to: {input_dir}")
        info_threads = clamp_at_once(body.get("infoThreads"))
        formats = [str(item).lower() for item in body.get("formats") or ["csv", "xlsx"]]
        command = ctx.worker_command() + [
            "-i", str(input_dir), "--outputDir", str(folder / ".crator"),
            "--template", str(template_path), "--handwritingOnly",
            "--hwEngine", engine,
            "--infoThreads", str(info_threads),
            "--resourceConfig", str(ctx.resource_path("templates", "config.json")),
            # How each sheet was straightened when the batch was processed: reused
            # for every scan unchanged since, so the sheets are not straightened again.
            "--hwRecord", str(folder / ".crator" / "sheets.jsonl"),
            # ADR-059: offline handwriting on the graphics card unless Settings turned it off.
            "--hwDevice", "off" if str(body.get("handwritingDevice") or "").lower() == "off" else "auto",
        ]

        record = folder / ".crator"
        if ai_unsure:
            result_path = record / AI_UNSURE_RESULT_FILE

            def work_unsure(job):
                env = os.environ.copy()
                env["GEMINI_API_KEY"] = api_key
                log_path = record / "handwriting.log"
                result_path.unlink(missing_ok=True)
                with log_path.open("wb") as log:
                    process = subprocess.Popen(command, cwd=str(ctx.project_root), stdout=log, stderr=subprocess.STDOUT, env=env, **ctx.worker_popen_options)
                    jobs.attach_process(job.id, process, terminate=ctx.terminate_tree)
                    while process.poll() is None:
                        time.sleep(0.5)
                        text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
                        matches = ctx.contact_progress_pattern.findall(text)
                        if matches:
                            last = matches[-1]
                            job.progress(int(last[0]), int(last[1]), f"{last[2]} failed")
                        if merge_waiting(text):  # its answers wait for a writer of the batch's result files: said
                            job.message(merge_waiting(text))
                        if job.cancelled:
                            ctx.terminate_tree(process)
                            break
                if job.cancelled:
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        pass
                    keep_merging(record)  # stopped while its merge waited for the files lock: kept, put in first next time
                    return {"cancelled": True}
                if process.returncode != 0:
                    keep_merging(record)
                    put_kept_answers_in_place(record, result_path)
                from src.generic.finish import handwriting_read_again, note_files_behind

                note_files_behind(folder, "the unsure handwriting read with AI")  # until the files show it (review F1)
                unrecorded = handwriting_read_again(folder)  # the run's handwriting is this reading's now (review F2)
                try:
                    reading = json.loads(result_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    reading = {"sheetsRead": 0, "boxesReplaced": 0, "failed": 0}
                metrics.count("use.readWithAiBoxes", int(reading.get("boxesRead") or reading.get("boxesReplaced") or 0))
                updated = dict(previous)
                updated["aiUnsure"] = {
                    "sheetsRead": int(reading.get("sheetsRead") or 0),
                    "boxesReplaced": int(reading.get("boxesReplaced") or 0),
                    "when": reading.get("when"),
                }
                record_in_summary(folder, updated)
                cache.invalidate(folder)
                # The reading is saved: the files follow, waiting for another writer; never a failed reading (review F1).
                present = present_kinds(folder, exclude=formats)
                files = files_after_change(folder, formats + present, job)
                if unrecorded:  # the reading is in; that it replaced the run's could not be recorded: said
                    files["fileWarnings"] = list(files.get("fileWarnings") or []) + [unrecorded]
                return {**files, "kept": 0, "aiUnsure": reading}

            try:
                return jobs.start("handwriting", work_unsure, label=f"Handwriting for {folder.name}", key=f"hw:{folder}")
            except RuntimeError as exc:
                raise _error(409, str(exc)) from None

        checkpoint = record / CHECKPOINT_FILE
        set_aside = record / f"{CHECKPOINT_FILE}.previous"
        final_aside = record / f"{FINAL_FILE}.previous"

        def prepare_checkpoint() -> bool:
            """Returns whether an earlier checkpoint was moved aside (``again``)."""
            if again:
                # The values read before: a sheet whose new reading fails keeps them.
                if (record / FINAL_FILE).is_file():
                    shutil.copyfile(record / FINAL_FILE, final_aside)
                if checkpoint.is_file():
                    try:
                        os.replace(checkpoint, set_aside)
                    except OSError:
                        final_aside.unlink(missing_ok=True)
                        raise
                    return True
                return False
            if not checkpoint.is_file() and (record / FINAL_FILE).is_file():
                # Handwriting read while processing keeps its checkpoint in a
                # working folder: start from the rows already read, so only the
                # sheets not read yet (or that failed) are read now.
                shutil.copyfile(record / FINAL_FILE, checkpoint)
            return False

        def restore_checkpoint(moved: bool) -> None:
            """``again`` failed or was cancelled: the checkpoint and handwriting.jsonl are as they were before. A put-back
            refused while Results reads the file is tried again (about 9.5 s); one that still fails is logged, the
            earlier file kept beside it (``.previous``) to put back by hand."""
            if not again:
                return
            if moved:
                put_back(set_aside, checkpoint, folder, "handwriting checkpoint")
            else:
                try:
                    checkpoint.unlink(missing_ok=True)
                except OSError:
                    pass
            if final_aside.is_file():
                put_back(final_aside, record / FINAL_FILE, folder, "handwriting")

        def work(job):
            if getattr(ctx, "graphics_check", None) is not None:
                ctx.graphics_check.stop_for_run()  # a graphics card check under way gives the card to this reading (ADR-059 item 36)
            env = os.environ.copy()
            env["GEMINI_API_KEY"] = api_key
            log_path = record / "handwriting.log"
            moved = prepare_checkpoint()
            if remember and not again:
                # A reading that stops part-way keeps what it read: Continue uses this reader.
                record_in_summary(folder, run_record(meta, chosen, engine))
            try:
                with log_path.open("wb") as log:
                    process = subprocess.Popen(command, cwd=str(ctx.project_root), stdout=log, stderr=subprocess.STDOUT, env=env, **ctx.worker_popen_options)
                    # Cancel stops the worker's offline-reader processes too (not only the worker).
                    jobs.attach_process(job.id, process, terminate=ctx.terminate_tree)
                    while process.poll() is None:
                        time.sleep(0.5)
                        text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
                        matches = ctx.contact_progress_pattern.findall(text)
                        if matches:
                            last = matches[-1]
                            job.progress(int(last[0]), int(last[1]), f"{last[2]} failed")
                        if job.cancelled:
                            ctx.terminate_tree(process)
                            break
                if job.cancelled:
                    try:
                        process.wait(timeout=15)  # it must not write the checkpoint after it is put back
                    except subprocess.TimeoutExpired:
                        pass
            except BaseException:
                restore_checkpoint(moved)
                raise
            if process.returncode != 0:
                # Stopped before the end: handwriting.jsonl was not replaced.
                restore_checkpoint(moved)
                if job.cancelled:
                    return {"cancelled": True}
                raise RuntimeError("Handwriting extraction stopped with an error. See .crator/handwriting.log in the results folder.")
            from src.generic.finish import handwriting_read_again, note_files_behind

            note_files_behind(folder, "the handwriting read again" if again else "the handwriting read")  # review F1
            unrecorded = handwriting_read_again(folder)  # what the run's finish could not keep is read now (review F2)
            kept = 0
            if again:
                # Checkpoint rows first: a sheet's row in handwriting.jsonl (what
                # the results showed) wins over an earlier attempt.
                try:
                    kept = keep_earlier_values(record, read_rows(set_aside) + read_rows(final_aside))
                except Exception:
                    restore_checkpoint(moved)  # as before the pass: nothing is lost
                    raise
                final_aside.unlink(missing_ok=True)
            if moved:
                set_aside.unlink(missing_ok=True)
            if job.cancelled:
                return {"cancelled": True}
            if remember and again:
                # Every sheet was read with this reader (a stopped "again" is put back as it was),
                # unless it read none (no internet for AI: every sheet kept its earlier values).
                fresh = sum(1 for row in read_rows(record / FINAL_FILE) if not str(row.get("error") or "").strip()) - kept
                if fresh > 0:
                    record_in_summary(folder, run_record(meta, chosen, engine))
            from src.generic.hw_card import record_device

            record_device(folder)  # ADR-059: run.json says what read the handwriting (graphics card or processor)
            from src.generic.print_reuse import record_read_once

            record_read_once(folder)  # ADR-061: what this reading read once
            cache.invalidate(folder)
            # Every result file the batch already has is rebuilt too (as "Save
            # result files" does), so none is left without the handwriting. The reading is saved: the files wait for
            # another writer and never make it look failed (review F1).
            present = present_kinds(folder, exclude=formats)
            files = files_after_change(folder, formats + present, job)
            if unrecorded:  # the reading is in; that it replaced the run's could not be recorded: said
                files["fileWarnings"] = list(files.get("fileWarnings") or []) + [unrecorded]
            handwriting_counts(record)
            return {**files, "kept": kept}

        try:
            return jobs.start("handwriting", work, label=f"Handwriting for {folder.name}", key=f"hw:{folder}")
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None

    @router.post("/runs/ai-batch")
    async def start_ai_batch(request: Request):
        """Send a processed batch's handwriting to AI in a Google batch (half price; owner, 9 November
        2026): every sheet's values of the boxes set to AI, and the flagged values of the others.
        The answers arrive later; the agent checks every two minutes (``agent/ai_batches.py``)."""
        from agent.licence import require_batch

        require_batch(request)
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        require_batch(request, folder, handwriting=True)
        for name in ("resend", "failed"):
            if not isinstance(body.get(name, False), bool):
                raise _error(400, f"{name} must be true or false.")
        if body.get("failed"):
            # ADR-071: only the sheets the run's finished batch could not read (they have no AI answer), read at once.
            return await run_in_threadpool(begin_ai_batch, folder, body.get("formats"), body.get("infoThreads"), "results", "failed")
        if not body.get("resend"):
            await run_in_threadpool(refuse_resend, folder, "batch")  # ADR-071: never a silent second payment
        # Off the event loop: the start may wait for the batch's list (its index) while it is being built (ADR-060).
        return await run_in_threadpool(begin_ai_batch, folder, body.get("formats"), body.get("infoThreads"), "results")

    def resend_plan(folder: Path, what: str, summary: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """What a send of ``what`` (``ai_resend.WHAT``) would ask AI now (ADR-071): ``already``, what AI already read in the
        run (None: nothing), ``sheets`` (counted as the send counts them; error sheets never), ``windows`` (a Google batch:
        the correction windows the earlier batch checked), the estimated ``costUsd`` and ``costInr`` (rounded up)."""
        from src.generic import ai_batch
        from src.generic.ai_correction import ai_window
        from src.generic.fields import compile_template
        from src.generic.handwriting_plan import ai_unsure_zones, batch_columns

        summary = runstore.read_summary(folder) if summary is None else summary
        done = ai_done(summary)
        try:
            meta = compile_template(read_template(template_file(folder / ".crator" / "template"))).get("crator") or {}
        except TemplateLocked:
            raise
        except Exception:
            raise _error(400, "The template saved with this run could not be read.") from None
        earlier = (done or {}).get("batch") or {}
        windows = values = 0
        with indexes.use(folder, wait=ACTION_WAIT_S) as index:
            if what == "batch":
                zones = ai_unsure_zones(meta)
                sheets = index.count_sheets(lambda sheet: bool(batch_columns(sheet, zones))) if zones else 0
                if ai_window(meta) is not None:  # not in the index: as many as the earlier batch checked
                    windows, values = int(earlier.get("windows") or 0), int(earlier.get("values") or 0)
                usd = ai_batch.estimate_usd(sheets + windows + values, batch=True)
            elif what == "unsure":
                sheets = index.unsure()[1]
                usd = ai_batch.estimate_usd(sheets, batch=False)
            else:  # every sheet that was read, once (the dialog's "up to N AI requests")
                counts = index.counts()
                sheets = max(0, int(counts.get("total") or 0) - int(counts.get("error") or 0))
                usd = ai_batch.estimate_usd(sheets, batch=False)
        return {"what": what, "already": done, "sheets": sheets, "windows": windows, "costUsd": round(usd, 4),
                "costInr": ai_batch.about_rupees(usd)}

    def refuse_resend(folder: Path, what: str, summary: Optional[Dict[str, Any]] = None) -> None:
        """409 when the run already has AI's answers and the request does not say ``resend: true`` (ADR-071): a stale screen
        or a script never pays twice by accident. The words say why, how many sheets and about what cost."""
        from src.generic.ai_resend import answers_in, refusal

        summary = runstore.read_summary(folder) if summary is None else summary
        done = answers_in(summary)
        if not done:
            return
        plan = resend_plan(folder, what, summary)
        raise _error(409, refusal(done, plan["sheets"], plan["costInr"], plan["windows"], what))

    @router.get("/runs/ai-resend")
    def ai_resend(dir: str, what: str = "batch"):
        """What a send to AI would ask again, before the screen asks (ADR-071). Reads only: never sends anything."""
        from src.generic.ai_resend import WHAT

        folder = known_run(dir)
        if what not in WHAT:
            raise _error(400, f"what must be one of {', '.join(WHAT)}.")
        return resend_plan(folder, what)

    def begin_ai_batch(folder: Path, formats: Any, info_threads: Any, origin: str, mode: str = "batch") -> Dict[str, Any]:
        """Start a Google batch for a processed run (POST /runs/ai-batch, and the Process screen's
        "Google batch" choice when a batch is done); raises an HTTP error when it cannot start. ``mode`` "now" (ADR-068,
        the Process screen after a run read with AI while reading): only the correction windows, read at once. ``mode``
        "failed" (ADR-071, Results): only the sheets the run's finished batch could not read, at once."""
        from src.generic.fields import compile_template
        from src.generic.handwriting_plan import ai_unsure_zones, batch_columns

        try:
            put_kept_answers_first(folder)  # paid answers a Read with AI could not put in: in first, never sent again
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None
        try:
            meta = compile_template(read_template(template_file(folder / ".crator" / "template"))).get("crator") or {}
        except TemplateLocked:
            raise
        except Exception:
            raise _error(400, "The template saved with this run could not be read.") from None
        zones = ai_unsure_zones(meta)
        from src.generic.handwriting_plan import corrections_only

        windows_only = corrections_only(meta)  # ADR-070: no box; only the windows the check flags go to AI
        if mode == "now":
            from src.generic.ai_correction import ai_window

            if ai_window(meta) is None:
                raise _error(400, "This run's template has no correction window checked with AI.")
        elif not zones and not windows_only:
            raise _error(400, "This run's template has no handwriting zones.")
        api_key, _source = ctx.gemini_key()
        if not api_key:
            raise _error(400, "No AI key is set up on this computer. Set up AI in Settings first.")
        summary = runstore.read_summary(folder)
        if not scans_reachable(folder):
            raise _error(400, f"The scans of this batch are no longer where they were read or moved to: {summary.get('inputDir')}")
        if mode == "batch" and not windows_only:  # the windows flagged are known to the packing (none: "nothing to send")
            # From the index, stopping at the first (ADR-056 stage 2); waits for a list being built while that goes on: right
            # after a run the list is built (45 s at 1 lakh here, minutes on a slow PC) and the Google batch must not give up
            # (ADR-060).
            with indexes.use(folder, wait=ACTION_WAIT_S) as index:
                askable = index.any_sheet(lambda sheet: batch_columns(sheet, zones))
            if not askable:
                raise _error(400, "No sheet of this batch has a handwriting value to read with AI.")
        chosen = [str(item).lower() for item in formats or ["csv", "xlsx"] if str(item).lower() in ("csv", "xlsx", "accdb")] or ["csv", "xlsx"]
        try:
            state = ai_batches.start(folder, chosen, clamp_at_once(info_threads), origin, mode=mode, windows_only=windows_only)
        except BatchBusy as exc:
            raise _error(409, str(exc)) from None
        return {"batch": state}

    def ai_batch_shown(folder: Path) -> Optional[Dict[str, Any]]:
        """The AI batch's state for a screen (the last one shown while its file cannot be read; none yet: 409)."""
        try:
            return ai_batches.state(folder)
        except BatchBusy as exc:
            raise _error(409, str(exc)) from None

    @router.get("/runs/ai-batch")
    def ai_batch_state(dir: str):
        folder = known_run(dir)
        return {"batch": ai_batch_shown(folder)}

    @router.post("/runs/ai-batch/check")
    async def ai_batch_check(request: Request):
        """Check now: one run's batch (``dir``) or every waiting batch (no ``dir``)."""
        body = await json_body(request)
        folder = known_run(body.get("dir")) if body.get("dir") else None
        started = ai_batches.check(folder)
        return {"checking": started, "batch": ai_batch_shown(folder) if folder is not None else None}

    @router.post("/runs/ai-batch/cancel")
    async def ai_batch_cancel(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        try:
            return {"batch": ai_batches.cancel(folder)}
        except BatchBusy as exc:
            raise _error(409, str(exc)) from None

    @router.get("/ai-batches")
    def ai_batches_waiting():
        """The runs whose Google batch is not finished, with their state (the Results list follows them)."""
        items = []
        for folder in ai_batches.waiting_runs():
            try:
                state = ai_batches.state(folder)
            except BatchBusy:
                continue  # not read just now and never shown: in the next answer
            if state is not None:
                items.append({"dir": str(folder), "batch": state})
        return {"batches": items}

    @router.post("/runs/label")
    async def run_label(request: Request):
        """Name a batch on the Results screen (stored in run.json; the folder keeps its name)."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        try:
            label = runstore.set_label(folder, body.get("label"))
        except OSError as exc:
            raise _error(500, f"The name could not be saved: {exc}") from None
        cache.invalidate(folder)
        return {"ok": True, "label": label}

    @router.get("/runs/handwriting/job")
    def running_handwriting_job(dir: str):
        """The handwriting reading running for this folder (so the review screen can re-attach), or null."""
        folder = known_run(dir)
        key = f"hw:{folder}"
        active = [job for job in jobs.list("handwriting") if job.get("key") == key and job["state"] in ("queued", "running")]
        return {"job": active[-1] if active else None}

    # --------------------------------------------------------------------- jobs

    @router.get("/jobs/{job_id}")
    def job_status(job_id: str):
        try:
            return jobs.get(job_id)
        except KeyError:
            raise _error(404, "Job not found") from None

    @router.post("/jobs/{job_id}/cancel")
    def job_cancel(job_id: str):
        try:
            return jobs.cancel(job_id)
        except KeyError:
            raise _error(404, "Job not found") from None

    @router.post("/pick/folder")
    async def pick_folder(request: Request):
        body = await json_body(request)
        try:
            # Off the event loop (see open_run): the agent keeps answering while the folder window is open,
            # and a second request is refused at once instead of waiting to open a second window.
            path = await run_in_threadpool(ctx.pick_folder, str(body.get("title") or "Select a folder"))
        except FolderWindowOpen as exc:
            raise _error(409, str(exc)) from None
        except Exception as exc:
            raise _error(500, f"Could not open the folder picker: {exc}") from None
        if not path:
            raise _error(400, "No folder selected.")
        return {"path": path}

    router.cache = cache  # type: ignore[attr-defined]
    router.start_handwriting = start_handwriting  # type: ignore[attr-defined]  (after a batch: app.start_run)
    router.ai_batches = ai_batches  # type: ignore[attr-defined]  (started and stopped with the agent)
    router.begin_ai_batch = begin_ai_batch  # type: ignore[attr-defined]  (after a batch: app.start_run)
    return router
