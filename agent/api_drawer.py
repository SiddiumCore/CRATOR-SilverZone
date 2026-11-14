"""Template drawer API: upload a sheet, align it, and turn drawn boxes into fields.

Drafts live in ``<user data>/drafts/<id>/`` until the template is saved:

    meta.json          name + page sizes
    page_<n>.png       uploaded pages (lossless, original resolution)
    reference.jpg      aligned page in template coordinates (after /align)
    reference_full.jpg the whole scan in template coordinates around the frame
                       (page-px rectangle ``referenceRect`` in align.json)
    omr_marker.jpg     marker image (marker alignment only)
    align.json         last alignment result (page size, processing, ratio)

Vision calls read the aligned reference of either a draft or a saved
template, so the same endpoints serve new and existing templates. Bubble
fields come from the frame (reference.jpg); zones (codes, write-in boxes)
may lie outside it and are found and snapped on reference_full.jpg.
"""

from __future__ import annotations

from src.licensing import metrics

import json
import re
import shutil
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from starlette.concurrency import run_in_threadpool

from src.generic.fields import ZONE_MARGIN, TemplateModelError
from src.generic.library import user_data_dir

DRAFT_ID = re.compile(r"^[0-9a-f]{32}$")
MAX_UPLOAD = 80 * 1024 * 1024
DRAFT_MAX_AGE_SECONDS = 3 * 24 * 3600
REFERENCE_FULL = "reference_full.jpg"


def _error(status: int, message: str) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


def drafts_root() -> Path:
    return user_data_dir() / "drafts"


def cleanup_old_drafts() -> None:
    root = drafts_root()
    if not root.is_dir():
        return
    now = time.time()
    for child in root.iterdir():
        try:
            if child.is_dir() and DRAFT_ID.match(child.name) and now - child.stat().st_mtime > DRAFT_MAX_AGE_SECONDS:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


def build_drawer_router(ctx: SimpleNamespace) -> APIRouter:
    router = APIRouter(prefix="/api/drawer")
    library = ctx.library
    image_cache: Dict[str, Tuple[Tuple[int, int], np.ndarray]] = {}
    cache_lock = threading.Lock()
    cleanup_old_drafts()

    def draft_dir(draft_id: str) -> Path:
        if not DRAFT_ID.match(str(draft_id or "")):
            raise _error(400, "Invalid draft id")
        folder = drafts_root() / draft_id
        if not folder.is_dir():
            raise _error(404, "This draft has expired. Upload the sheet again.")
        return folder

    def page_path(folder: Path, index: int) -> Path:
        path = folder / f"page_{int(index)}.png"
        if not path.is_file():
            raise _error(404, "Page not found")
        return path

    async def json_body(request: Request) -> Dict[str, Any]:
        try:
            body = await request.json()
        except Exception:
            raise _error(400, "Request body must be JSON.") from None
        if not isinstance(body, dict):
            raise _error(400, "Request body must be a JSON object.")
        return body

    def cached_image(path: Path) -> Optional[np.ndarray]:
        """Colour image (BGR) of a reference file, cached until it changes."""
        stat = path.stat()
        key = str(path)
        signature = (stat.st_mtime_ns, stat.st_size)
        with cache_lock:
            cached = image_cache.get(key)
            if cached and cached[0] == signature:
                return cached[1]
        # Colour matters: drop-out (pink) print is found on the darkest
        # colour channel, and coloured write-in boxes are told from the pen.
        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None:
            return None
        with cache_lock:
            if len(image_cache) > 8:
                image_cache.clear()
            image_cache[key] = (signature, image)
        return image

    def template_folder(body: Dict[str, Any]) -> Path:
        try:
            return library.folder(str(body["templateId"]))
        except (FileNotFoundError, TemplateModelError):
            raise _error(404, "Template not found") from None

    def reference_image(body: Dict[str, Any]) -> np.ndarray:
        """The aligned frame (reference.jpg) of the draft or template."""
        if body.get("draftId"):
            path = draft_dir(str(body["draftId"])) / "reference.jpg"
            if not path.is_file():
                raise _error(400, "Align the sheet before drawing on it.")
        elif body.get("templateId"):
            path = template_folder(body) / "reference.jpg"
            if not path.is_file():
                raise _error(400, "This template has no reference image to detect bubbles on.")
        else:
            raise _error(400, "No draft or template was given.")
        image = cached_image(path)
        if image is None:
            raise _error(500, "The reference image could not be read.")
        return image

    def full_reference(body: Dict[str, Any]) -> Tuple[Optional[np.ndarray], Optional[list]]:
        """The whole scan around the frame (reference_full.jpg) and the page-px
        rectangle it covers, when the draft or template has one."""
        rect = None
        if body.get("draftId"):
            folder = draft_dir(str(body["draftId"]))
            try:
                rect = json.loads((folder / "align.json").read_text(encoding="utf-8")).get("referenceRect")
            except (OSError, ValueError):
                rect = None
        elif body.get("templateId"):
            folder = template_folder(body)
            try:
                full = (library.load(str(body["templateId"])).get("crator") or {}).get("referenceFull") or {}
                rect = full.get("rect") if full.get("file") == REFERENCE_FULL else None
            except Exception:
                rect = None
        else:
            return None, None
        path = folder / REFERENCE_FULL
        if not rect or len(rect) != 4 or not path.is_file():
            return None, None
        image = cached_image(path)
        if image is None:
            return None, None
        return image, [int(round(float(v))) for v in rect]

    def original_scan(body: Dict[str, Any]) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
        """The draft's full-resolution page and its page->original transform, when known."""
        if not body.get("draftId"):
            return None, None
        folder = draft_dir(str(body["draftId"]))
        try:
            summary = json.loads((folder / "align.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, None
        values = summary.get("pageToOriginal")
        if not values or len(values) != 9:
            return None, None
        original = cv2.imread(str(folder / f"page_{int(summary.get('page') or 0)}.png"), cv2.IMREAD_GRAYSCALE)
        if original is None:
            return None, None
        return original, np.array(values, dtype=np.float64).reshape(3, 3)

    def parse_rect(value: Any) -> list:
        if not isinstance(value, (list, tuple)) or len(value) != 4:
            raise _error(400, "rect must be [x, y, width, height]")
        try:
            rect = [float(item) for item in value]
        except (TypeError, ValueError):
            raise _error(400, "rect must contain numbers") from None
        if rect[2] < 2 or rect[3] < 2:
            raise _error(400, "The box is too small")
        return rect

    # ---------------------------------------------------------- printed values read once (ADR-061)

    @router.post("/read-once")
    async def read_once(request: Request):
        """For each printed value (``values``: name, rect, charset), whether it can be read once and reused: names
        never, a print too small only as a line of words; the reason the drawer shows under the tick."""
        from src.generic.print_reuse import admission_of

        body = await json_body(request)
        page = reference_image(body)
        values = body.get("values") if isinstance(body.get("values"), list) else []
        return {"values": await run_in_threadpool(lambda: admission_of(page, values[:64]))}

    # ---------------------------------------------------------- capabilities

    @router.get("/capabilities")
    def capabilities():
        """What the editor may offer: new handwriting zones are read offline
        (no paid requests) when this computer has the offline reader."""
        from src.generic.handwriting_local import available

        return {"offlineHandwriting": bool(available())}

    # ------------------------------------------------------------- documents

    @router.post("/document")
    async def upload_document(file: UploadFile = File(...)):
        from src.drawer import DocumentError, load_document
        from src.drawer.documents import looks_sideways

        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise _error(413, "File is too large (limit 80 MB).")
        if not data:
            raise _error(400, "The file is empty.")
        try:
            pages = await run_in_threadpool(load_document, data, file.filename or "sheet")
        except DocumentError as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"The file could not be opened: {exc}") from None
        if not pages:
            raise _error(400, "No pages were found in the file.")
        warnings = []
        total = int(pages[0].get("pages") or len(pages))
        if total > len(pages):
            warnings.append(f"This file has {total} pages; only pages 1-{len(pages)} were loaded.")
        sideways = await run_in_threadpool(lambda: [page["index"] + 1 for page in pages if looks_sideways(page["image"])])
        # A portrait sheet scanned turned by 90 degrees aligns badly or sideways.
        if sideways and len(pages) == 1:
            warnings.append("The sheet looks turned on its side. Rotate the scan upright and upload it again.")
        elif len(sideways) == 1:
            warnings.append(f"Page {sideways[0]} looks turned on its side. Rotate it upright and upload the file again.")
        elif sideways:
            warnings.append(f"Pages {', '.join(str(n) for n in sideways)} look turned on their side. Rotate them upright and upload the file again.")
        draft_id = uuid.uuid4().hex
        folder = drafts_root() / draft_id
        folder.mkdir(parents=True, exist_ok=True)
        info = []
        for page in pages:
            image = page["image"]
            cv2.imwrite(str(folder / f"page_{page['index']}.png"), image, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
            info.append({"index": int(page["index"]), "width": int(image.shape[1]), "height": int(image.shape[0])})
        name = Path(file.filename or "Sheet").stem[:80] or "Sheet"
        (folder / "meta.json").write_text(json.dumps({"name": name, "pages": info}), encoding="utf-8")
        return {"draftId": draft_id, "name": name, "pages": info, "warnings": warnings}

    @router.get("/{draft_id}/page/{index}")
    def draft_page(draft_id: str, index: int, w: int = 900):
        image = cv2.imread(str(page_path(draft_dir(draft_id), index)), cv2.IMREAD_COLOR)
        if image is None:
            raise _error(500, "Page image could not be read")
        width = max(100, min(2400, int(w)))
        if image.shape[1] > width:
            height = int(round(image.shape[0] * width / float(image.shape[1])))
            image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return Response(content=encoded.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @router.get("/{draft_id}/reference")
    def draft_reference(draft_id: str):
        path = draft_dir(draft_id) / "reference.jpg"
        if not path.is_file():
            raise _error(404, "Not aligned yet")
        return FileResponse(str(path), media_type="image/jpeg", headers={"Cache-Control": "no-cache"})

    @router.get("/{draft_id}/reference-full")
    def draft_reference_full(draft_id: str, v: Optional[str] = None):
        """The whole scan around the marker frame (``referenceRect`` of /align)."""
        path = draft_dir(draft_id) / REFERENCE_FULL
        if not path.is_file():
            raise _error(404, "Not aligned yet")
        return FileResponse(str(path), media_type="image/jpeg", headers={"Cache-Control": "no-cache"})

    @router.post("/{draft_id}/align")
    async def align(draft_id: str, request: Request):
        from src.drawer import AlignmentError, DrawerError, align_document, find_corner_markers, marker_from_rect, synthetic_marker

        body = await json_body(request)
        folder = draft_dir(draft_id)
        index = int(body.get("page") or 0)
        mode = str(body.get("mode") or "markers")
        if mode not in ("markers", "page", "none", "page+markers"):
            raise _error(400, "mode must be markers, page, page+markers or none")
        image = cv2.imread(str(page_path(folder, index)), cv2.IMREAD_COLOR)
        if image is None:
            raise _error(500, "Page image could not be read")
        version = int(time.time() * 1000)
        marker_rect = parse_rect(body["markerRect"]) if mode in ("markers", "page+markers") and body.get("markerRect") else None

        def run_alignment():
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            if marker_rect is not None:
                return align_document(image, mode=mode, marker_image=marker_from_rect(gray, marker_rect)["marker_crop"])
            result = align_document(image, mode=mode)
            if mode in ("markers", "page+markers"):
                # Prefer a clean marker of the detected style over a crop of this
                # one scan: it matches other scans of the same sheet reliably.
                # align_document verifies the engine finds the same four marks.
                found = find_corner_markers(gray)
                clean = synthetic_marker(found.get("style")) if found.get("found") else None
                if clean is not None:
                    try:
                        return align_document(image, mode=mode, marker_image=clean)
                    except (AlignmentError, DrawerError):
                        pass
                # Falling back to a marker cut from this one scan: it may not
                # match other scans of the sheet, so say so clearly.
                result.setdefault("warnings", []).append(
                    "The corner marks were found, but CRATOR could only use a copy cut from this scan to recognise them. "
                    "A template built on it may misread other sheets. For a phone photo choose 'Photo with markers'; "
                    "otherwise upload a flatter, straighter scan, and always test the template on a few sheets."
                )
            return result

        try:
            result = await run_in_threadpool(run_alignment)
        except (AlignmentError, DrawerError) as exc:
            for stale in ("reference.jpg", REFERENCE_FULL, "align.json", "omr_marker.jpg"):
                (folder / stale).unlink(missing_ok=True)
            return {"found": False, "message": str(exc), "pageDimensions": [0, 0], "processing": {"width": 0, "height": 0}, "markerRatio": None, "version": version, "referenceRect": None}
        cv2.imwrite(str(folder / "reference.jpg"), result["reference"], [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        # The whole scan around the frame, for zones printed outside the
        # markers (one page px per image px; the frame part is reference.jpg).
        reference_rect = None
        if result.get("page_to_original"):
            from src.generic.geometry import full_page_image

            p2o = np.array(result["page_to_original"], dtype=np.float64).reshape(3, 3)
            full, reference_rect = await run_in_threadpool(
                lambda: full_page_image(image, p2o, result["pageDimensions"], ZONE_MARGIN)
            )
            cv2.imwrite(str(folder / REFERENCE_FULL), full, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        else:
            (folder / REFERENCE_FULL).unlink(missing_ok=True)
        if result.get("marker_image") is not None:
            cv2.imwrite(str(folder / "omr_marker.jpg"), result["marker_image"], [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        else:
            (folder / "omr_marker.jpg").unlink(missing_ok=True)
        summary = {
            "page": index,
            "mode": mode,
            "pageDimensions": [int(v) for v in result["pageDimensions"]],
            "processing": {"width": int(result["processing"]["width"]), "height": int(result["processing"]["height"])},
            "markerRatio": result.get("markerRatio"),
            "preProcessors": result.get("preProcessors") or [],
            "warnings": result.get("warnings") or [],
            # Page -> original scan (3x3, row-major): lets zone snapping decode
            # barcodes from the full-resolution scan instead of the reference.
            "pageToOriginal": [float(v) for v in result.get("page_to_original") or []] or None,
            # Page-px rectangle [x, y, w, h] covered by reference_full.jpg.
            "referenceRect": reference_rect,
        }
        (folder / "align.json").write_text(json.dumps(summary), encoding="utf-8")
        return {
            "found": True,
            "message": "; ".join(summary["warnings"]) or None,
            "pageDimensions": summary["pageDimensions"],
            "processing": summary["processing"],
            "markerRatio": summary["markerRatio"],
            "preProcessors": summary["preProcessors"],
            "centres": result.get("centres") or [],
            "version": version,
            "referenceRect": reference_rect,
        }

    # ------------------------------------------------------------ vision

    @router.post("/propose")
    async def propose(request: Request):
        from src.drawer import DrawerError, NoBubblesFound, propose_field

        body = await json_body(request)
        page = reference_image(body)
        rect = parse_rect(body.get("rect"))
        try:
            field = await run_in_threadpool(
                lambda: propose_field(page, rect, kind=body.get("kind") or None, start_label=int(body.get("startLabel") or 1))
            )
        except NoBubblesFound as exc:
            raise _error(422, str(exc)) from None
        except DrawerError as exc:
            raise _error(400, str(exc)) from None
        field.pop("printed", None)
        field.pop("missing", None)
        field.pop("residual_px", None)
        return field

    @router.post("/autodetect")
    async def autodetect(request: Request):
        from src.drawer import autodetect_page

        body = await json_body(request)
        page = reference_image(body)
        full, full_rect = full_reference(body)
        result = await run_in_threadpool(
            lambda: autodetect_page(
                page,
                start_label=int(body.get("startLabel") or 1),
                zone_image=full,
                zone_origin=(full_rect[0], full_rect[1]) if full_rect else (0, 0),
            )
        )
        for field in result.get("fields", []):
            for key in ("printed", "missing", "residual_px"):
                field.pop(key, None)
        return result

    @router.post("/snap")
    async def snap(request: Request):
        from src.drawer import DrawerError, snap_zone

        body = await json_body(request)
        # Zones may lie outside the marker frame: snap on the whole scan
        # around it when there is one, else on the frame.
        image, image_rect = full_reference(body)
        if image is None:
            image, image_rect = reference_image(body), [0, 0]
        rect = parse_rect(body.get("rect"))
        kind = str(body.get("kind") or "")
        original, page_to_original = original_scan(body)
        try:
            result = await run_in_threadpool(
                lambda: snap_zone(image, rect, kind, original=original, page_to_original=page_to_original,
                                  symbology=body.get("symbology") or None, origin=(image_rect[0], image_rect[1]))
            )
        except DrawerError as exc:
            raise _error(400, str(exc)) from None
        found = bool(result.get("ok", True))
        message = None
        if not found:
            message = ("No write-in boxes found here." if kind == "icr" else "No code found here.") + " The zone was kept as drawn."
        return {
            "rect": [int(round(v)) for v in (result.get("rect") or rect)],
            "value": result.get("value"),
            "boxes": result.get("boxes"),
            "found": found,
            "message": message,
        }

    # -------------------------------------------------------------- save

    @router.post("/save")
    async def save(request: Request):
        body = await json_body(request)
        folder = draft_dir(str(body.get("draftId") or ""))
        document = body.get("document")
        if not isinstance(document, dict):
            raise _error(400, "No template was given.")
        assets = {name: folder / name for name in ("reference.jpg", REFERENCE_FULL, "omr_marker.jpg") if (folder / name).is_file()}
        # The alignment record is authoritative for how sheets are aligned: the
        # engine was verified against exactly these settings and marker image.
        try:
            aligned = json.loads((folder / "align.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            aligned = None
        if aligned:
            document = dict(document)
            document["preProcessors"] = aligned.get("preProcessors") or []
            document["pageDimensions"] = aligned.get("pageDimensions") or document.get("pageDimensions")
            meta = dict(document.get("crator") or {})
            meta["processing"] = aligned.get("processing") or meta.get("processing")
            # The view of the scan around the frame travels with the template
            # (the editor shows zones outside the markers on it).
            if aligned.get("referenceRect") and REFERENCE_FULL in assets:
                meta["referenceFull"] = {"file": REFERENCE_FULL, "rect": [int(v) for v in aligned["referenceRect"]]}
            else:
                meta.pop("referenceFull", None)
                assets.pop(REFERENCE_FULL, None)
            document["crator"] = meta
        else:
            assets.pop(REFERENCE_FULL, None)
            if isinstance(document.get("crator"), dict) and "referenceFull" in document["crator"]:
                document = dict(document, crator={k: v for k, v in document["crator"].items() if k != "referenceFull"})
        try:
            summary = await run_in_threadpool(lambda: library.save(document, None, assets=assets))
        except TemplateModelError as exc:
            raise _error(400, str(exc)) from None
        shutil.rmtree(folder, ignore_errors=True)
        metrics.count("use.templates.created")
        return {"ok": True, "template": summary}

    # ------------------------------------------------------ template sheet

    @router.post("/template-sheet")
    async def template_sheet(templateId: str = Form(...), file: UploadFile = File(...)):
        """Another picture of a saved template's sheet (owner, 10 November 2026), lined up exactly as a batch
        lines up every sheet (``src.drawer.template_sheet``). It waits in a draft folder until the template
        is saved with it (POST /api/templates ``sheet``); leaving the drawer without saving keeps the old one.
        """
        from src.drawer import DocumentError, DrawerError, load_document
        from src.drawer.template_sheet import sheet_in_template
        from src.engine.template_documents import TemplateLocked

        template_id = str(templateId or "")
        folder = template_folder({"templateId": template_id})
        if folder.resolve().parent != library.user_root.resolve():
            raise _error(400, "Built-in templates are read-only. To change this one, use Copy and edit on the Templates screen.")
        try:
            document = library.load(template_id)
        except TemplateLocked:
            raise _error(400, "This template is locked, so its sheet cannot be changed.") from None
        except Exception as exc:
            raise _error(400, f"Template cannot be read: {exc}") from None
        if (document.get("crator") or {}).get("design"):
            raise _error(400, "A designed template shows its design. Change it in the designer.")
        data = await file.read(MAX_UPLOAD + 1)
        if len(data) > MAX_UPLOAD:
            raise _error(413, "File is too large (limit 80 MB).")
        if not data:
            raise _error(400, "The file is empty.")
        try:
            pages = await run_in_threadpool(load_document, data, file.filename or "sheet", 1)
        except DocumentError as exc:
            raise _error(400, str(exc)) from None
        except Exception as exc:
            raise _error(400, f"The file could not be opened: {exc}") from None
        if not pages:
            raise _error(400, "No pages were found in the file.")
        try:
            result = await run_in_threadpool(sheet_in_template, pages[0]["image"], folder)
        except DrawerError as exc:
            raise _error(400, str(exc)) from None
        except TemplateLocked:
            raise _error(400, "This template is locked, so its sheet cannot be changed.") from None
        sheet_id = uuid.uuid4().hex
        stage = drafts_root() / sheet_id
        stage.mkdir(parents=True, exist_ok=True)
        try:
            for name, image in (("reference.jpg", result["reference"]), (REFERENCE_FULL, result["full"])):
                if not cv2.imwrite(str(stage / name), image, [int(cv2.IMWRITE_JPEG_QUALITY), 90]):
                    raise OSError(f"{name} could not be written")
            info = {"templateId": template_id, "rect": result["rect"], "pageDimensions": result["pageDimensions"],
                    "frame": result["frame"], "match": result["match"], "file": file.filename or ""}
            (stage / SHEET_INFO).write_text(json.dumps(info), encoding="utf-8")
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
        warnings = []
        total = int(pages[0].get("pages") or 1)
        if total > 1:
            warnings.append(f"This file has {total} pages; page 1 is used.")
        if result["frame"] == "flag":
            warnings.append("Its corner marks are far from square. If the fields do not sit on the bubbles, use a straighter scan.")
        return {
            "sheetId": sheet_id,
            "version": int(time.time() * 1000),
            "referenceRect": result["rect"],
            "match": result["match"],
            "warnings": warnings,
        }

    router.draft_dir = draft_dir  # type: ignore[attr-defined]
    return router


SHEET_INFO = "sheet.json"


def staged_sheet(sheet_id: str, template_id: str) -> Tuple[Dict[str, Path], list]:
    """The new picture waiting for ``template_id`` (POST /api/drawer/template-sheet): its files as template
    assets and the page-px rectangle of reference_full.jpg. Refused when it is gone or for another template."""
    if not DRAFT_ID.match(str(sheet_id or "")):
        raise _error(400, "Invalid sheet id")
    folder = drafts_root() / str(sheet_id)
    try:
        info = json.loads((folder / SHEET_INFO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise _error(404, "The new sheet has expired. Choose it again.") from None
    if not isinstance(info, dict) or info.get("templateId") != template_id:
        raise _error(400, "The new sheet belongs to another template.")
    assets = {name: folder / name for name in ("reference.jpg", REFERENCE_FULL)}
    rect = info.get("rect")
    if not all(path.is_file() for path in assets.values()) or not (isinstance(rect, list) and len(rect) == 4):
        raise _error(404, "The new sheet has expired. Choose it again.")
    return assets, [int(v) for v in rect]


def forget_sheet(sheet_id: str) -> None:
    if DRAFT_ID.match(str(sheet_id or "")):
        shutil.rmtree(drafts_root() / str(sheet_id), ignore_errors=True)
