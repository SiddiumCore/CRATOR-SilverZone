"""Sheet designer + printing API.

Designer routes work on an unsaved design document (all lengths in mm, see
``src.design.model``). Saving compiles it into a normal library template, so a
designed sheet runs, reviews and grades like any other.

Printing works on saved templates that carry a design: an optional CSV/XLSX
data list (one page per row, times copies) or N blank pages with serial
numbers. PDFs are written in a background job.
"""

from __future__ import annotations

from src.licensing import metrics
from agent.usage_events import exported

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from src.generic.fields import TemplateModelError
from src.generic.library import user_data_dir

MAX_ASSET_BYTES = 12 * 1024 * 1024
MAX_DATA_BYTES = 40 * 1024 * 1024
IMAGE_SUFFIXES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
DATA_ID = re.compile(r"^[a-f0-9]{32}$")


def _error(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def _png(image) -> bytes:
    import cv2

    ok, encoded = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise _error(500, "The preview could not be encoded.")
    return encoded.tobytes()


def _safe_filename(text: str, fallback: str = "sheet") -> str:
    cleaned = "".join(ch if ch not in '<>:"/\\|?*' and ord(ch) >= 32 else "_" for ch in str(text)).strip(" .")
    return cleaned[:100] or fallback


def _inline_disposition(filename: str, fallback: str) -> str:
    """Header values must be Latin-1: an ASCII ``filename`` plus the real name as ``filename*`` (a Hindi sheet name)."""
    from urllib.parse import quote

    ascii_name = " ".join("".join(ch for ch in filename if 32 <= ord(ch) < 127 and ch not in '"\\').split()).strip(" -.")
    return f"inline; filename=\"{ascii_name or fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"


def build_design_router(ctx: SimpleNamespace) -> APIRouter:
    router = APIRouter(prefix="/api")
    library = ctx.library
    jobs = ctx.jobs
    produced_lock = threading.Lock()
    produced: Dict[str, float] = {}

    def assets_dir() -> Path:
        folder = user_data_dir() / "design_assets"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def data_dir() -> Path:
        folder = user_data_dir() / "print_data"
        folder.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - 7 * 86400
        for item in folder.glob("*.json"):
            try:
                if item.stat().st_mtime < cutoff:
                    item.unlink()
            except OSError:
                pass
        return folder

    async def json_body(request: Request) -> Dict[str, Any]:
        try:
            body = await request.json()
        except Exception:
            raise _error(400, "Request body must be JSON.") from None
        if not isinstance(body, dict):
            raise _error(400, "Request body must be a JSON object.")
        return body

    def design_from(body: Dict[str, Any]) -> Dict[str, Any]:
        design = body.get("design")
        if not isinstance(design, dict):
            raise _error(400, "A design document is required.")
        return design

    def template_folder(template_id: str) -> Path:
        try:
            return library.folder(str(template_id or ""))
        except FileNotFoundError:
            raise _error(404, f"Template '{template_id}' was not found.") from None
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None

    def designed_template(template_id: str) -> Tuple[Dict[str, Any], Path]:
        folder = template_folder(template_id)
        document = library.load(template_id)
        if not (document.get("crator") or {}).get("design"):
            raise _error(
                400,
                "This template was drawn on a scanned sheet, so CRATOR has no printable artwork for it. "
                "Print your original sheet, or design a printable one in the Designer.",
            )
        return document, folder

    def sync_template_assets(document: Dict[str, Any], folder: Path) -> None:
        """Copy a template's logo/image files into the shared designer asset folder."""
        target = assets_dir()
        for element in ((document.get("crator") or {}).get("design") or {}).get("elements") or []:
            if element.get("type") == "image" and element.get("asset"):
                name = Path(str(element["asset"])).name
                source = folder / name
                if source.is_file() and not (target / name).is_file():
                    shutil.copyfile(source, target / name)

    def load_rows(data_id: Optional[str]) -> Tuple[Optional[List[Dict[str, str]]], List[str]]:
        if not data_id:
            return None, []
        if not DATA_ID.match(str(data_id)):
            raise _error(400, "Invalid data list id.")
        path = data_dir() / f"{data_id}.json"
        if not path.is_file():
            raise _error(404, "The data list has expired. Upload it again.")
        payload = json.loads(path.read_text(encoding="utf-8"))
        from src.design.print_jobs import DataRows

        # With each row's number in the file, so the print check names the rows as the file has
        # them (inspection D11; a list uploaded before keeps plain positions).
        return DataRows(payload.get("rows") or [], payload.get("lines")), payload.get("columns") or []

    def serial_from(body: Dict[str, Any]) -> Any:
        serial = body.get("serial")
        if serial in (None, "", {}):
            return None
        if isinstance(serial, dict):
            clean: Dict[str, Any] = {}
            if "prefix" in serial:
                clean["prefix"] = str(serial.get("prefix") or "")[:24]
            for key in ("start", "digits", "step"):
                if serial.get(key) not in (None, ""):
                    try:
                        clean[key] = int(serial[key])
                    except (TypeError, ValueError):
                        raise _error(400, f"Serial {key} must be a whole number.") from None
            return clean or None
        try:
            return int(serial)
        except (TypeError, ValueError):
            raise _error(400, "Serial start must be a whole number.") from None

    def copies_from(body: Dict[str, Any]) -> int:
        raw = body.get("copies", 1)
        try:
            copies = int(1 if raw in (None, "") else raw)
        except (TypeError, ValueError):
            raise _error(400, "Copies must be a whole number.") from None
        if copies < 1 or copies > 100000:
            raise _error(400, "Copies must be between 1 and 100000.")
        return copies

    # ------------------------------------------------------------------ designer

    @router.get("/design/schema")
    def schema():
        from src.design.model import schema as design_schema

        return design_schema()

    @router.get("/design/presets")
    def presets():
        from src.design.presets import list_presets

        return {"presets": list_presets()}

    @router.get("/design/start")
    def start(templateId: str = "", preset: str = ""):
        """A design to open in the editor: a template's design, a preset, or a blank page."""
        from src.design.model import normalize_design

        if templateId:
            folder = template_folder(templateId)
            document = library.load(templateId)
            meta = document.get("crator") or {}
            if not meta.get("design"):
                raise _error(400, "This template was not made in the Designer, so it has no editable layout.")
            sync_template_assets(document, folder)
            builtin = bool(meta.get("builtin"))
            return {
                "design": meta["design"],
                "name": meta.get("name") or templateId,
                "description": meta.get("description") or "",
                # Built-ins are read-only: saving creates a copy.
                "templateId": None if builtin else templateId,
                "sourceId": templateId,
                "builtin": builtin,
            }
        if preset:
            from src.design.presets import list_presets, preset as preset_design

            known = {item["id"]: item for item in list_presets()}
            if preset not in known:
                raise _error(404, f"Unknown starter '{preset}'.")
            design = preset_design(preset)
            return {"design": design, "name": known[preset]["name"], "description": known[preset].get("description", ""),
                    "templateId": None, "sourceId": preset, "builtin": False}
        design = normalize_design({"name": "Untitled sheet", "elements": []})
        return {"design": design, "name": "Untitled sheet", "description": "", "templateId": None, "sourceId": None, "builtin": False}

    @router.post("/design/layout")
    async def layout(request: Request):
        """Geometry (mm) + lint for the live canvas. Never raises for bad designs."""
        from src.design.layout import layout_json
        from src.design.model import DesignError, lint

        body = await json_body(request)
        design = design_from(body)
        try:
            return {"ok": True, "layout": layout_json(design), "lint": lint(design)}
        except DesignError as exc:
            return {"ok": False, "error": str(exc), "lint": lint(design)}
        except Exception as exc:
            return {"ok": False, "error": f"The design could not be laid out: {exc}", "lint": []}

    @router.post("/design/preview")
    async def preview(request: Request):
        from src.design.model import DesignError
        from src.design.render import render_page_png

        body = await json_body(request)
        design = design_from(body)
        width = max(200, min(2400, int(body.get("width") or 900)))
        try:
            # The exact preview shows what prints: no "LOGO" box where an image has no picture.
            image = await run_in_threadpool(lambda: render_page_png(design, width=width, asset_dir=assets_dir(), placeholders=False))
        except DesignError as exc:
            raise _error(400, str(exc)) from None
        return Response(content=_png(image), media_type="image/png", headers={"Cache-Control": "no-store"})

    @router.post("/design/pdf")
    async def preview_pdf(request: Request):
        from src.design.model import DesignError
        from src.design.render import render_pdf_bytes

        body = await json_body(request)
        design = design_from(body)
        try:
            data = await run_in_threadpool(lambda: render_pdf_bytes(design, asset_dir=assets_dir(), preview=True, placeholders=False))
        except DesignError as exc:
            raise _error(400, str(exc)) from None
        name = _safe_filename(body.get("name") or design.get("name") or "sheet")
        return Response(content=data, media_type="application/pdf",
                        headers={"Content-Disposition": _inline_disposition(f"{name}.pdf", "sheet.pdf"), "Cache-Control": "no-store"})

    @router.post("/design/save")
    async def save(request: Request):
        """Compile the design into a library template (new, or update a user template)."""
        import cv2

        from src.design.compile import compile_design, write_marker
        from src.design.model import DesignError, lint
        from src.design.render import render_reference

        body = await json_body(request)
        design = design_from(body)
        name = str(body.get("name") or design.get("name") or "Designed sheet").strip()[:120] or "Designed sheet"
        description = str(body.get("description") or "")[:2000]
        errors = [item for item in lint(design) if item["level"] == "error"]
        if errors:
            raise _error(400, "Fix these first: " + "; ".join(item["message"] for item in errors[:4]))
        template_id = body.get("templateId") or None
        if template_id:
            try:
                if library.is_builtin(template_id):
                    template_id = None
            except (FileNotFoundError, TemplateModelError):
                template_id = None
        def build_and_save() -> Dict[str, Any]:
            document = compile_design(dict(design, name=name), name=name, description=description)
            if template_id:
                # Reading settings (Unclear-mark sensitivity, Light marks) are set while
                # testing, not in the design: saving the design keeps them. So do the place of
                # CRATOR's own result columns and the columns' titles saved on the Results screen.
                try:
                    previous = library.load(template_id).get("crator") or {}
                except (FileNotFoundError, TemplateModelError):
                    previous = {}
                review = previous.get("review")
                if isinstance(review, dict):
                    document["crator"]["review"] = dict(review)
                if previous.get("resultLayout"):
                    document["crator"]["resultLayout"] = list(previous["resultLayout"])
                if previous.get("resultTitles"):
                    document["crator"]["resultTitles"] = dict(previous["resultTitles"])
                if previous.get("resultHidden"):
                    document["crator"]["resultHidden"] = dict(previous["resultHidden"])  # and the columns left out
            with tempfile.TemporaryDirectory(prefix="crator_design_") as temp_name:
                temp = Path(temp_name)
                assets: Dict[str, Path] = {"omr_marker.jpg": write_marker(temp / "omr_marker.jpg")}
                try:
                    reference = render_reference(document, asset_dir=assets_dir())
                    cv2.imwrite(str(temp / "reference.jpg"), reference, [cv2.IMWRITE_JPEG_QUALITY, 88])
                    assets["reference.jpg"] = temp / "reference.jpg"
                except Exception:
                    pass
                for element in (document["crator"].get("design") or {}).get("elements") or []:
                    if element.get("type") == "image" and element.get("asset"):
                        source = assets_dir() / Path(str(element["asset"])).name
                        if source.is_file():
                            assets[source.name] = source
                return library.save(document, template_id, assets=assets)

        try:
            summary = await run_in_threadpool(build_and_save)
        except (DesignError, TemplateModelError) as exc:
            raise _error(400, str(exc)) from None
        metrics.count("use.templates.edited" if template_id else "use.templates.created")
        metrics.count("use.sheetsDesigned")
        return {"ok": True, "template": summary}

    @router.post("/design/asset")
    async def upload_asset(file: UploadFile = File(...)):
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in IMAGE_SUFFIXES:
            raise _error(400, "Use a PNG, JPG or WEBP image.")
        data = await file.read(MAX_ASSET_BYTES + 1)
        if not data:
            raise _error(400, "The image is empty.")
        if len(data) > MAX_ASSET_BYTES:
            raise _error(413, "The image is too large (limit 12 MB).")
        import cv2
        import numpy as np

        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise _error(400, "That file is not a readable image.")
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(file.filename or "image").stem).strip("-")[:40] or "image"
        digest = hashlib.sha1(data).hexdigest()[:8]
        name = f"{stem}-{digest}{suffix}"
        target = assets_dir() / name
        if not target.is_file():
            target.write_bytes(data)
        height, width = image.shape[:2]
        return {"asset": name, "width": int(width), "height": int(height)}

    @router.get("/design/asset/{name}")
    def get_asset(name: str):
        safe = Path(name).name
        path = assets_dir() / safe
        if safe != name or path.suffix.lower() not in IMAGE_SUFFIXES or not path.is_file():
            raise _error(404, "Image not found")
        response = FileResponse(str(path), media_type=IMAGE_SUFFIXES[path.suffix.lower()])
        response.headers["Cache-Control"] = "private, max-age=3600"
        return response

    # ------------------------------------------------------------------ printing

    @router.post("/print/data")
    async def upload_data(file: UploadFile = File(...)):
        from src.design.print_jobs import load_rows as read_rows

        data = await file.read(MAX_DATA_BYTES + 1)
        if not data:
            raise _error(400, "The data file is empty.")
        if len(data) > MAX_DATA_BYTES:
            raise _error(413, "The data file is too large (limit 40 MB).")
        try:
            # A CSV/XLSX of up to 40 MB: parsed off the event loop (inspection D2).
            columns, rows = await run_in_threadpool(read_rows, data, filename=file.filename or "data.csv")
        except ValueError as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"The data file could not be read: {exc}") from None
        if not columns:
            raise _error(400, "The data file has no header row.")
        if not rows:
            raise _error(400, "The data file has a header but no rows.")
        data_id = uuid.uuid4().hex
        payload = {"filename": file.filename, "columns": columns, "rows": rows, "lines": getattr(rows, "lines", None)}
        (data_dir() / f"{data_id}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return {"dataId": data_id, "filename": file.filename, "columns": columns, "count": len(rows), "sample": rows[:8]}

    @router.get("/print/row")
    def data_row(dataId: str, index: int):
        """One row of an uploaded data list (the preview shows rows beyond the sample)."""
        rows, _columns = load_rows(dataId)
        if not rows or index < 0 or index >= len(rows):
            raise _error(404, "No such row in the data list.")
        return {"index": index, "row": rows[index]}

    @router.post("/print/plan")
    async def plan(request: Request):
        from src.design.print_jobs import plan_print

        body = await json_body(request)
        document, _folder = designed_template(body.get("templateId"))
        rows, columns = load_rows(body.get("dataId"))
        copies, serial = copies_from(body), serial_from(body)
        # Checking every row's codes takes seconds on a long list: off the event loop (inspection D2).
        result = await run_in_threadpool(
            lambda: plan_print(document, rows=rows, copies=copies, serial=serial, columns=columns or None)
        )
        result["rows"] = len(rows) if rows else 0
        result["serialSources"] = serial_sources(document)
        return result

    def serial_sources(document: Dict[str, Any]) -> List[Dict[str, Any]]:
        out = []
        for element in ((document.get("crator") or {}).get("design") or {}).get("elements") or []:
            source = element.get("source") or {}
            if element.get("type") in ("barcode", "qr") and source.get("type") == "serial":
                out.append({"element": element.get("id"), "name": element.get("name"), "type": element.get("type"),
                            "prefix": source.get("prefix", ""), "start": source.get("start", 1),
                            "digits": source.get("digits", 6), "step": source.get("step", 1)})
            elif element.get("type") in ("barcode", "qr") and source.get("type") == "column":
                out.append({"element": element.get("id"), "name": element.get("name"), "type": element.get("type"),
                            "column": source.get("column")})
        return out

    @router.post("/print/preview")
    async def print_preview(request: Request):
        from src.design.render import page_plan, render_page_png

        body = await json_body(request)
        document, folder = designed_template(body.get("templateId"))
        rows, _columns = load_rows(body.get("dataId"))
        copies = copies_from(body)
        pages = page_plan(rows, copies)
        page = max(0, min(len(pages) - 1, int(body.get("page") or 0)))
        row, copy = pages[page]
        width = max(200, min(2000, int(body.get("width") or 820)))
        serial = serial_from(body)
        # Blank sheets preview exactly as they print (codes and fields fed from a list stay empty);
        # a list that is not uploaded yet shows sample values where its data will go.
        sample = row is None and not body.get("blank")
        image = await run_in_threadpool(
            lambda: render_page_png(document, width=width, row=row, asset_dir=folder, preview=sample,
                                    page_index=page, serial=serial, total_pages=len(pages), placeholders=False,
                                    copy_index=copy)  # {copy} as printed (inspection D7)
        )
        return Response(content=_png(image), media_type="image/png", headers={"Cache-Control": "no-store"})

    @router.post("/print/start")
    async def print_start(request: Request):
        from src.design.print_jobs import PrintJob

        body = await json_body(request)
        template_id = body.get("templateId")
        document, folder = designed_template(template_id)
        rows, _columns = load_rows(body.get("dataId"))
        copies = copies_from(body)
        serial = serial_from(body)
        output_dir = Path(str(body.get("outputDir") or "")).expanduser() if body.get("outputDir") else Path.home() / "Downloads" / "CRATOR-Print"
        if not output_dir.is_absolute():
            raise _error(400, "Choose an output folder.")
        name = (document.get("crator") or {}).get("name") or template_id
        # Plan errors (missing data columns, invalid or too-long codes) block printing.
        from src.design.print_jobs import plan_print

        plan = await run_in_threadpool(
            lambda: plan_print(document, rows=rows, copies=copies, serial=serial, columns=_columns or None)
        )
        errors = [item["message"] for item in plan["warnings"] if item["level"] == "error"]
        if errors:
            raise _error(400, "Fix these before printing: " + "; ".join(errors[:4]))
        stamp = datetime.now().strftime("%Y-%m-%d %H%M")
        filename = _safe_filename(body.get("fileName") or f"{name} {stamp}")
        if filename.lower().endswith(".pdf"):
            filename = filename[:-4]
        # Never overwrite an earlier print silently: "name.pdf", "name (2).pdf", ...
        out_path = output_dir / f"{filename}.pdf"
        counter = 2
        while out_path.exists():
            out_path = output_dir / f"{filename} ({counter}).pdf"
            counter += 1

        def work(job):
            print_job = PrintJob(document, out_path, rows=rows, copies=copies, serial=serial, asset_dir=folder, title=name)
            print_job.start()
            while not print_job.wait(0.25):
                status = print_job.status()
                job.progress(status["done"], status["total"], f"Page {status['done']} of {status['total']}")
                if job.cancelled:
                    print_job.cancel()
            status = print_job.status()
            if status["state"] == "cancelled" or job.cancelled:
                return {"cancelled": True}
            if status["state"] != "done":
                raise RuntimeError(status.get("error") or "The PDF could not be written.")
            with produced_lock:
                produced[str(out_path.resolve())] = time.time()
            metrics.count("use.sheetsPrinted", status["total"])
            exported(["pdf"])
            return {"path": str(out_path), "pages": status["total"], "seconds": status["seconds"], "problems": status["problems"]}

        try:
            return jobs.start("print", work, label=f"Printing {name}", key=f"print:{out_path}")
        except RuntimeError as exc:
            raise _error(409, str(exc)) from None

    @router.post("/print/open")
    async def print_open(request: Request):
        body = await json_body(request)
        path = Path(str(body.get("path") or "")).expanduser()
        try:
            resolved = str(path.resolve())
        except OSError:
            raise _error(404, "File not found.") from None
        with produced_lock:
            allowed = resolved in produced
        if not allowed or not path.is_file():
            raise _error(404, "That file was not produced by this CRATOR session.")
        target = path.parent if body.get("folder") else path
        try:
            ctx.open_path(target)
        except Exception as exc:
            raise _error(500, f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    return router
