"""Generic-platform API: template library, quick tests, results review.

Mounted under ``/api`` by ``agent.app.create_app``. Everything here reads
templates through ``TemplateLibrary`` and runs through ``runstore`` so the
UI, exports and evaluation always agree.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from src.generic import runstore
from src.generic.fields import (
    BUBBLE_KINDS,
    KIND_PRESETS,
    TemplateModelError,
    compile_template,
    output_columns,
    question_columns,
    role_columns,
)
from src.generic.library import TemplateLibrary
from src.generic.review import encode_jpeg, marked_by_label, overlay_model, sheet_image, test_template_on_sheets
from src.generic.runner import discover_sheets
from src.generic.zones import SYMBOLOGY_LABELS

MAX_UPLOAD_BYTES = 80 * 1024 * 1024


def _error(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


class RunCache:
    """Parsed runs keyed by folder; refreshed when any layer file changes."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: Dict[str, Any] = {}

    @staticmethod
    def _signature(folder: Path):
        parts = []
        for name in ("run.json", "sheets.jsonl", "edits.json", "handwriting.jsonl"):
            path = folder / ".crator" / name
            try:
                stat = path.stat()
                parts.append((name, stat.st_mtime_ns, stat.st_size))
            except OSError:
                parts.append((name, 0, 0))
        return tuple(parts)

    def load(self, folder: Path):
        key = str(folder)
        signature = self._signature(folder)
        with self._lock:
            cached = self._entries.get(key)
            if cached and cached[0] == signature:
                return cached[1], cached[2], cached[3]
        summary, sheets = runstore.load_run(folder)
        try:
            document, meta = runstore.load_template_meta(folder)
        except Exception:
            document, meta = {}, None
        by_index = {sheet["i"]: sheet for sheet in sheets}
        bundle = {"sheets": sheets, "byIndex": by_index, "document": document, "meta": meta}
        with self._lock:
            self._entries[key] = (signature, summary, bundle, time.time())
            if len(self._entries) > 6:
                oldest = sorted(self._entries.items(), key=lambda item: item[1][3])[0][0]
                self._entries.pop(oldest, None)
        return summary, bundle, time.time()

    def invalidate(self, folder: Path) -> None:
        with self._lock:
            self._entries.pop(str(folder), None)


def build_api_router(ctx: SimpleNamespace) -> APIRouter:
    router = APIRouter(prefix="/api")
    library: TemplateLibrary = ctx.library
    registry = ctx.registry
    jobs = ctx.jobs
    cache = RunCache()

    # ------------------------------------------------------------------ helpers

    def known_run(folder: Optional[str]) -> Path:
        if not folder:
            raise _error(400, "No results folder was given.")
        path = Path(folder).expanduser()
        if not registry.is_known(path):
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
            document = library.load(template_id)
        except Exception as exc:
            raise _error(400, f"Template cannot be read: {exc}") from None
        return {"document": document, "summary": library.summary(template_id)}

    @router.get("/templates/{template_id}/thumbnail")
    def template_thumbnail(template_id: str):
        folder = template_or_404(template_id)
        path = folder / "thumbnail.jpg"
        if not path.is_file():
            try:
                from src.generic.thumbnails import render_thumbnail

                if folder.resolve().parent == library.user_root.resolve():
                    render_thumbnail(folder)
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

    @router.get("/templates/{template_id}/asset/{name}")
    def template_asset(template_id: str, name: str):
        folder = template_or_404(template_id)
        safe = Path(name).name
        path = folder / safe
        if safe != name or not path.is_file() or safe == "template.json":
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

    @router.post("/templates")
    async def save_template(request: Request):
        body = await json_body(request)
        try:
            summary = library.save(body.get("document"), body.get("id") or None)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        return {"ok": True, "template": summary}

    @router.post("/templates/{template_id}/duplicate")
    async def duplicate_template(template_id: str, request: Request):
        template_or_404(template_id)
        body = await json_body(request)
        try:
            summary = library.duplicate(template_id, body.get("name") or None)
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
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
    async def import_template(file: UploadFile = File(...)):
        data = await read_upload(file)
        try:
            summary = library.import_file(file.filename or "template.json", data)
        except (TemplateModelError, ValueError) as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"Template could not be imported: {exc}") from None
        return {"ok": True, "template": summary}

    @router.get("/templates/{template_id}/export")
    def export_template(template_id: str):
        template_or_404(template_id)
        data = library.export_zip(template_id)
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
        sheets = discover_sheets(folder)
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
                paths = discover_sheets(folder)[: max(1, min(12, int(body.get("count") or 5)))]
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
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        except SystemExit as exc:
            raise _error(400, f"Template could not be loaded: {exc}") from None
        return result

    @router.post("/templates/{template_id}/calibrate")
    async def save_calibration(template_id: str, request: Request):
        """Apply a calibration permanently. Built-ins are copied first (they are read-only)."""
        body = await json_body(request)
        template_or_404(template_id)
        calibration = {key: body.get(key) for key in ("dx", "dy", "lowConfidenceMargin") if body.get(key) is not None}
        if not calibration:
            raise _error(400, "Nothing to save: the calibration is empty.")
        try:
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
        document = calibrated(document, body.get("calibration"))
        paths = sample_paths(body)
        marker_bytes = marker_from(body)
        try:
            result = await run_in_threadpool(
                lambda: test_template_on_sheets(
                    document,
                    paths,
                    asset_dir=asset_dir,
                    marker_bytes=marker_bytes,
                    resource_config=ctx.resource_path("templates", "config.json"),
                    image_width=int(body.get("imageWidth") or 1100),
                )
            )
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        except SystemExit as exc:
            raise _error(400, f"Template could not be loaded (is the marker image missing?): {exc}") from None
        except Exception as exc:  # engine rejected the template (bad preprocessor, options...)
            raise _error(400, f"The engine could not use this template: {str(exc)[:300] or exc.__class__.__name__}") from None
        return result

    # ----------------------------------------------------------------- results

    def sheet_public(sheet: Dict[str, Any], columns: Optional[List[str]] = None) -> Dict[str, Any]:
        values = sheet.get("values") or {}
        return {
            "i": sheet["i"],
            "file": sheet.get("file"),
            "rel": sheet.get("rel"),
            "folder": sheet.get("folder"),
            "status": sheet.get("status"),
            "issues": sheet.get("issues", []),
            "edited": sheet.get("edited", []),
            "verified": sheet.get("verified", False),
            "values": values if columns is None else {column: values.get(column, "") for column in columns},
        }

    @router.get("/runs")
    def list_runs():
        return {"runs": registry.list()}

    @router.post("/runs/open")
    async def open_run(request: Request):
        body = await json_body(request)
        folder = body.get("dir")
        if body.get("pick"):
            try:
                folder = ctx.pick_folder("Open a CRATOR results folder")
            except Exception as exc:
                raise _error(500, f"Could not open the folder picker: {exc}") from None
            if not folder:
                raise _error(400, "No folder selected.")
        if not folder:
            raise _error(400, "No results folder was given.")
        path = Path(str(folder)).expanduser()
        if not runstore.has_run(path):
            raise _error(404, "That folder has no CRATOR results (.crator record). Choose the output folder of a CRATOR run.")
        registry.add(path)
        summary = runstore.read_summary(path)
        return {"ok": True, "dir": str(path.resolve()), "summary": summary}

    @router.get("/runs/peek")
    def peek_run(dir: str):
        """Counts only: does this output folder already hold results with reviewer work?

        Used before processing into a folder so the user can be warned that the
        previous results will be replaced. Reveals nothing beyond counts.
        """
        path = Path(dir).expanduser()
        if not path.is_absolute() or not runstore.has_run(path):
            return {"exists": False}
        edits = runstore.read_edits(path)
        corrected = sum(1 for entry in edits.values() if (entry.get("values") or {}))
        verified = sum(1 for entry in edits.values() if entry.get("verified"))
        try:
            total = int((runstore.read_summary(path).get("counts") or {}).get("total") or 0)
        except Exception:
            total = 0
        graded = (path / runstore.RUN_DIR_NAME / "evaluation.json").is_file()
        return {"exists": True, "sheets": total, "corrected": corrected, "verified": verified, "graded": graded}

    @router.post("/runs/forget")
    async def forget_run(request: Request):
        body = await json_body(request)
        if body.get("dir"):
            registry.remove(body["dir"])
        return {"ok": True}

    @router.get("/runs/summary")
    def run_summary(dir: str):
        folder = known_run(dir)
        summary, bundle, _ = cache.load(folder)
        sheets = bundle["sheets"]
        meta = bundle["meta"]
        status_counts = {"ok": 0, "review": 0, "error": 0}
        issue_counts: Dict[str, int] = {}
        for sheet in sheets:
            status_counts[sheet["status"]] = status_counts.get(sheet["status"], 0) + 1
            for item in sheet.get("issues", []):
                issue_counts[item.get("code", "")] = issue_counts.get(item.get("code", ""), 0) + 1
        runstore.write_current_counts(folder, sheets)  # the run list shows counts as they are now
        edited = sum(1 for sheet in sheets if sheet.get("edited") or sheet.get("verified"))
        stem = folder.name
        files = {kind: str(folder / f"{stem}.{kind}") for kind in ("csv", "xlsx", "accdb") if (folder / f"{stem}.{kind}").is_file()}
        evaluation = None
        result_path = folder / ".crator" / "evaluation_result.json"
        if result_path.is_file():
            evaluation = {"updated": result_path.stat().st_mtime}
        return {
            "dir": str(folder),
            "summary": summary,
            "statusCounts": status_counts,
            "issueCounts": issue_counts,
            "reviewedCount": edited,
            "pageDimensions": bundle["document"].get("pageDimensions") or summary.get("pageDimensions"),
            "overlay": overlay_model(meta),
            "questions": question_columns(meta) if meta else [],
            "identityColumns": role_columns(meta, "identity") if meta else [],
            "setColumns": role_columns(meta, "set") if meta else [],
            "infoColumns": role_columns(meta, "info") if meta else [],
            "handwritingZones": [zone for zone in (meta or {}).get("zones", []) if zone.get("kind") == "handwriting"],
            "files": files,
            "evaluation": evaluation,
        }

    @router.get("/runs/sheets")
    def run_sheets(dir: str, status: str = "", issue: str = "", q: str = "", offset: int = 0, limit: int = 200, columns: str = ""):
        folder = known_run(dir)
        summary, bundle, _ = cache.load(folder)
        sheets = bundle["sheets"]
        wanted_status = {item for item in status.split(",") if item}
        wanted_issue = {item for item in issue.split(",") if item}
        needle = q.strip().lower()
        # Search the file name, identity fields and code zones (barcode/QR/ICR
        # often carry the roll number on templates without an ID grid).
        identity = role_columns(bundle["meta"], "identity") if bundle["meta"] else []
        if bundle["meta"]:
            for zone in bundle["meta"].get("zones") or []:
                if zone.get("kind") in ("barcode", "qr", "icr") and zone.get("name") not in identity:
                    identity.append(zone.get("name"))
        selected = []
        for sheet in sheets:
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
        limit = max(1, min(2000, int(limit)))
        offset = max(0, int(offset))
        chosen_columns = [column for column in columns.split(",") if column] or None
        return {
            "total": len(selected),
            "offset": offset,
            "columns": summary.get("columns", []),
            "sheets": [sheet_public(sheet, chosen_columns) for sheet in selected[offset : offset + limit]],
        }

    @router.get("/runs/sheet")
    def run_sheet(dir: str, i: int):
        folder = known_run(dir)
        _summary, bundle, _ = cache.load(folder)
        sheet = bundle["byIndex"].get(int(i))
        if sheet is None:
            raise _error(404, "Sheet not found in this run.")
        payload = sheet_public(sheet)
        payload.update(
            {
                "path": sheet.get("path"),
                "marked": marked_by_label(sheet, bundle["meta"]),
                "stats": sheet.get("stats", {}),
                "zones": sheet.get("zones", {}),
                "light": sheet.get("light", []),
                "aligned": sheet.get("M") is not None,
                "hwError": sheet.get("hwError"),
            }
        )
        return payload

    @router.get("/runs/sheet/image")
    def run_sheet_image(dir: str, i: int, w: int = 1240, aligned: int = 1):
        folder = known_run(dir)
        summary, bundle, _ = cache.load(folder)
        sheet = bundle["byIndex"].get(int(i))
        if sheet is None:
            raise _error(404, "Sheet not found in this run.")
        page = bundle["document"].get("pageDimensions") or summary.get("pageDimensions")
        try:
            image = sheet_image(sheet, page, width=w, aligned=bool(aligned))
        except FileNotFoundError as exc:
            raise _error(404, str(exc)) from None
        response = Response(content=encode_jpeg(image, 86), media_type="image/jpeg")
        response.headers["Cache-Control"] = "private, max-age=600"
        return response

    @router.post("/runs/sheet/edit")
    async def edit_sheet(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        _summary, bundle, _ = cache.load(folder)
        sheet = bundle["byIndex"].get(int(body.get("i", -1)))
        if sheet is None:
            raise _error(404, "Sheet not found in this run.")
        values = body.get("values") or {}
        if not isinstance(values, dict):
            raise _error(400, "values must be an object of column -> value")
        try:
            updated = runstore.save_edit(folder, sheet.get("rel") or sheet["path"], values=values, verified=body.get("verified"))
        except KeyError as exc:
            raise _error(400, str(exc)) from None
        cache.invalidate(folder)
        return {"ok": True, "sheet": sheet_public(updated)}

    @router.post("/runs/export")
    async def export_run(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        formats = [str(item).lower() for item in body.get("formats") or ["csv", "xlsx"]]
        from src.generic.export import build_outputs

        try:
            written = build_outputs(folder, formats=formats)
        except PermissionError:
            raise _error(409, "A result file is open in another program (Excel?). Close it and try again.") from None
        return {"ok": True, "files": written}

    @router.post("/runs/open-path")
    async def open_run_path(request: Request):
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        target = folder
        which = str(body.get("which") or "folder")
        if which in ("csv", "xlsx", "accdb", "pdf"):
            names = {
                "pdf": [f"{folder.name}_Analysis.pdf"],
            }.get(which, [f"{folder.name}.{which}"])
            if body.get("file"):
                names = [Path(str(body["file"])).name]
            candidates = [folder / name for name in names]
            target = next((path for path in candidates if path.is_file()), None)
            if target is None:
                raise _error(404, "That file has not been created yet.")
        elif which == "sheet":
            _summary, bundle, _ = cache.load(folder)
            sheet = bundle["byIndex"].get(int(body.get("i", -1)))
            if sheet is None:
                raise _error(404, "Sheet not found.")
            target = Path(sheet["path"])
        try:
            ctx.open_path(target)
        except Exception as exc:
            raise _error(500, f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    @router.post("/runs/handwriting")
    async def run_handwriting(request: Request):
        """Read the handwriting zones (Gemini and offline) of an existing run (post-run enrichment)."""
        body = await json_body(request)
        folder = known_run(body.get("dir"))
        summary = runstore.read_summary(folder)
        template_path = folder / ".crator" / "template" / "template.json"
        from src.generic.fields import compile_template
        from src.generic.handwriting import gemini_zones, local_zones

        try:
            meta = compile_template(json.loads(template_path.read_text(encoding="utf-8-sig"))).get("crator") or {}
        except Exception:
            raise _error(400, "The template saved with this run could not be read.") from None
        if not gemini_zones(meta) and not local_zones(meta):
            raise _error(400, "This run's template has no handwriting zones.")
        api_key = ""
        if gemini_zones(meta):
            api_key, _source = ctx.gemini_key()
            if not api_key:
                raise _error(400, "No Gemini API key is configured.")
        if local_zones(meta):
            from src.generic.handwriting_local import available

            if not available():
                raise _error(400, "The offline handwriting reader is not installed (onnxruntime).")
        input_dir = Path(summary.get("inputDir") or "")
        if not input_dir.is_dir():
            raise _error(400, f"The original input folder is no longer available: {input_dir}")
        info_threads = max(1, min(16, int(body.get("infoThreads") or 8)))
        formats = [str(item).lower() for item in body.get("formats") or ["csv", "xlsx"]]
        command = ctx.worker_command() + [
            "-i", str(input_dir), "--outputDir", str(folder / ".crator"),
            "--template", str(template_path), "--handwritingOnly",
            "--infoThreads", str(info_threads),
            "--resourceConfig", str(ctx.resource_path("templates", "config.json")),
        ]

        def work(job):
            env = os.environ.copy()
            env["GEMINI_API_KEY"] = api_key
            log_path = folder / ".crator" / "handwriting.log"
            with log_path.open("wb") as log:
                process = subprocess.Popen(command, cwd=str(ctx.project_root), stdout=log, stderr=subprocess.STDOUT, env=env, **ctx.worker_popen_options)
                jobs.attach_process(job.id, process)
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
                return {"cancelled": True}
            if process.returncode != 0:
                raise RuntimeError("Handwriting extraction stopped with an error. See .crator/handwriting.log in the results folder.")
            cache.invalidate(folder)
            from src.generic.export import build_outputs

            return {"files": build_outputs(folder, formats=formats)}

        try:
            return jobs.start("handwriting", work, label=f"Handwriting for {folder.name}", key=f"hw:{folder}")
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None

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
            path = ctx.pick_folder(str(body.get("title") or "Select a folder"))
        except Exception as exc:
            raise _error(500, f"Could not open the folder picker: {exc}") from None
        if not path:
            raise _error(400, "No folder selected.")
        return {"path": path}

    router.cache = cache  # type: ignore[attr-defined]
    return router
