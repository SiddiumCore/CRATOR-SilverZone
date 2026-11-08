"""Compile a design document into the OMR template that reads its printed sheets.

Coordinate rules
----------------
* The template frame is the rectangle between the four marker centres
  (``model.marker_frame``). CropOnMarkers warps the matched centres onto the
  corners of the aligned image, which the core then resizes to
  ``pageDimensions``.
* ``pageDimensions = [round(frame_w_mm * K), round(frame_h_mm * K)]`` with
  K = 6.5 px/mm. The per-axis scales are
  ``kx = (pageW - pageW / alignedW) / frame_w_mm`` (same for y), where
  ``alignedW = int(frame_w_mm * processing_w / page_w_mm)`` is the width of the
  engine's aligned image. The ``- pageW / alignedW`` term (1-2 px) cancels the
  engine's marker-centre half-pixel offset + resize pixel-centre convention,
  measured residual: mean < 0.3 px, max < 2 px on distorted scans.
* A bubble of diameter d centred at (cx, cy) mm becomes a ``round(d * K)``
  pixel square centred on ``((cx - x0) * kx, (cy - y0) * ky)``; gaps stay
  floats (``pitch * kx``, ``row * ky``).
* ``crator.processing.width = clamp(ceil(14 * page_w / d_min), 666, 1100)``
  so the smallest bubble is >= ~14 px after the engine's first resize;
  ``height = round(width * page_h / page_w)``.
* CropOnMarkers ``sheetToMarkerWidthRatio = page_w / marker_size`` so the
  marker template is resized to the printed marker size.
"""

from __future__ import annotations

import copy
import math
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.engine.template_documents import write_template
from src.design.layout import layout_design
from src.design.model import DesignError, lint, marker_frame, normalize_design, page_size

K = 6.5  # template pixels per millimetre
BASE_PROCESSING_WIDTH = 666
MAX_PROCESSING_WIDTH = 1100
MIN_BUBBLE_PROCESSING_PX = 14.0
MARKER_FILE = "omr_marker.jpg"
MARKER_RADII = (1.0, 0.79, 0.575, 0.375, 0.19)  # alternating black / white, outermost black

_ID_CLEAN = re.compile(r"[^A-Za-z0-9_]")


# ---------------------------------------------------------------------------
# Marker image
# ---------------------------------------------------------------------------


def marker_image(size_px: int = 160, supersample: int = 8) -> np.ndarray:
    """Concentric target (black R, white 0.79R, black 0.575R, white 0.375R, black 0.19R).

    Anti-aliased by supersampling; the outer black disk touches the image edges,
    exactly like the printed marker fills its ``markers.size`` square.
    """
    size_px = int(size_px)
    n = size_px * supersample
    coords = (np.arange(n, dtype=np.float64) + 0.5) / supersample - size_px / 2.0
    xx, yy = np.meshgrid(coords, coords)
    radius = np.hypot(xx, yy) / (size_px / 2.0)
    image = np.full((n, n), 255.0)
    for index, limit in enumerate(MARKER_RADII):
        image[radius <= limit] = 0.0 if index % 2 == 0 else 255.0
    image = image.reshape(size_px, supersample, size_px, supersample).mean(axis=(1, 3))
    return np.clip(np.round(image), 0, 255).astype(np.uint8)


def write_marker(path: Path, size_px: int = 160) -> Path:
    import cv2

    path = Path(path)
    cv2.imwrite(str(path), marker_image(size_px), [int(cv2.IMWRITE_JPEG_QUALITY), 97])
    return path


# ---------------------------------------------------------------------------
# Frame / processing
# ---------------------------------------------------------------------------


def template_frame(design: Dict[str, Any], processing: Optional[Tuple[int, int]] = None) -> Dict[str, float]:
    """Marker frame in mm, template pixel size and the mm -> template px scales.

    The engine's CropOnMarkers takes a marker centre as ``pt + w / 2`` (half a
    processing pixel past the true centre) and the aligned image is resized to
    ``pageDimensions`` with pixel-centre mapping. Together, the TRUE marker
    centres land on template coordinates ``0`` and ``page - page / aligned``
    (aligned = frame size in processing pixels). The scales below include that
    deterministic ~1-2 px correction so bubbles are centred to sub-pixel accuracy
    across the whole sheet.
    """
    x0, y0, x1, y1 = marker_frame(design)
    width_px = int(round((x1 - x0) * K))
    height_px = int(round((y1 - y0) * K))
    page_w, page_h = page_size(design)
    proc_w, proc_h = processing or processing_size(design)
    aligned_w = max(1, int((x1 - x0) * proc_w / page_w))
    aligned_h = max(1, int((y1 - y0) * proc_h / page_h))
    return {
        "x0": x0, "y0": y0, "x1": x1, "y1": y1,
        "width": width_px, "height": height_px,
        "kx": (width_px - width_px / float(aligned_w)) / (x1 - x0),
        "ky": (height_px - height_px / float(aligned_h)) / (y1 - y0),
        "processing": [proc_w, proc_h],
    }


def processing_size(design: Dict[str, Any], smallest_bubble: Optional[float] = None) -> Tuple[int, int]:
    page_w, page_h = page_size(design)
    if smallest_bubble is None:
        sizes = [float(el["bubble"]) for el in design["elements"] if "bubble" in el]
        smallest_bubble = min(sizes) if sizes else None
    width = BASE_PROCESSING_WIDTH
    if smallest_bubble:
        needed = int(math.ceil(MIN_BUBBLE_PROCESSING_PX * page_w / float(smallest_bubble)))
        width = max(BASE_PROCESSING_WIDTH, min(MAX_PROCESSING_WIDTH, needed))
    height = int(round(width * page_h / page_w))
    return width, height


def mm_to_px(frame: Dict[str, float], x: float, y: float) -> Tuple[float, float]:
    return (x - frame["x0"]) * frame["kx"], (y - frame["y0"]) * frame["ky"]


# ---------------------------------------------------------------------------
# Compile
# ---------------------------------------------------------------------------


def _clean_id(text: str, used: set) -> str:
    base = _ID_CLEAN.sub("_", str(text or ""))
    base = base.strip("_") or "e"
    if not base[0].isalpha():
        base = f"e_{base}"
    base = base[:40]
    candidate = base
    index = 2
    while candidate in used:
        candidate = f"{base[:36]}_{index}"
        index += 1
    used.add(candidate)
    return candidate


def _field_to_template(field: Dict[str, Any], element_id: str, frame: Dict[str, float], used: set, single: bool) -> Dict[str, Any]:
    d = float(field["d"])
    size = max(4, int(round(d * K)))
    cx, cy = mm_to_px(frame, field["cx0"], field["cy0"])
    field_id = _clean_id(element_id if single else f"{element_id}_{field['key']}", used)
    result: Dict[str, Any] = {
        "id": field_id,
        "kind": field["kind"],
        "name": field["name"],
        "origin": [int(round(cx - size / 2.0)), int(round(cy - size / 2.0))],
        "bubble": [size, size],
        "rows": int(field["rows"]),
        "cols": int(field["cols"]),
        "rowGap": round(float(field["rowPitch"]) * frame["ky"], 3),
        "colGap": round(float(field["colPitch"]) * frame["kx"], 3),
        "axis": field["axis"],
        "values": copy.deepcopy(field["values"]),
        "multi": bool(field["multi"]),
        "role": field["role"],
        "required": bool(field.get("required", False)),
        "emptyValue": "",
        "join": copy.deepcopy(field["join"]),
        "pattern": None,
    }
    if field["join"] is None:
        result["labels"] = copy.deepcopy(field["labels"])
    return result


def _zone_to_template(zone: Dict[str, Any], element_id: str, frame: Dict[str, float], used: set) -> Dict[str, Any]:
    x, y, w, h = zone["rect"]
    px0, py0 = mm_to_px(frame, x, y)
    px1, py1 = mm_to_px(frame, x + w, y + h)
    px0, py0 = max(0, int(math.floor(px0))), max(0, int(math.floor(py0)))
    px1 = min(frame["width"], int(math.ceil(px1)))
    py1 = min(frame["height"], int(math.ceil(py1)))
    result: Dict[str, Any] = {
        "id": _clean_id(element_id, used),
        "kind": zone["kind"],
        "name": zone["name"],
        "rect": [px0, py0, max(2, px1 - px0), max(2, py1 - py0)],
        "required": bool(zone.get("required", zone["kind"] in ("barcode", "qr"))),
    }
    if zone["kind"] == "barcode":
        result["symbology"] = zone.get("symbology", "any")
    elif zone["kind"] == "icr":
        result["boxes"] = int(zone["boxes"])
        result["charset"] = zone["charset"]
    elif zone["kind"] == "handwriting":
        result["engine"] = zone.get("engine", "gemini")
        result["outputs"] = copy.deepcopy(zone["outputs"])
        charset = zone.get("charset", "text")
        # An offline box always has its kind of text; a box set to AI only a chosen one (it sets how
        # Offline only reads it, and the form check).
        if result["engine"] == "local" or charset != "text":
            result["charset"] = charset
        if zone.get("check") is True:
            result["check"] = True
    return result


def compile_design(
    design: Dict[str, Any],
    name: Optional[str] = None,
    description: Optional[str] = None,
    template_id: Optional[str] = None,
    reference: Optional[str] = None,
    strict: bool = False,
) -> Dict[str, Any]:
    """Return a complete engine template document for ``design``.

    The result passes ``src.generic.fields.compile_template`` (it *is* its
    output) and loads with ``src.engine.SheetTemplate`` once ``omr_marker.jpg``
    sits next to it (see ``write_template_folder``). Raises ``DesignError``
    when the design cannot produce a valid template; with ``strict=True`` any
    lint error also raises.
    """
    from src.generic.fields import TemplateModelError, compile_template

    normalized = normalize_design(design)
    if strict:
        errors = [issue for issue in lint(normalized) if issue["level"] == "error"]
        if errors:
            raise DesignError("; ".join(issue["message"] for issue in errors[:5]))
    lay = layout_design(normalized, normalized=True)
    diameters = [field["d"] for item in lay["elements"] for field in item.fields]
    proc_w, proc_h = processing_size(normalized, min(diameters) if diameters else None)
    frame = template_frame(normalized, (proc_w, proc_h))
    page_w, page_h = page_size(normalized)
    markers = normalized["markers"]

    used: set = set()
    info_fields: List[Dict[str, Any]] = []
    question_fields: List[Dict[str, Any]] = []
    zones: List[Dict[str, Any]] = []
    info_columns: List[str] = []
    question_columns: List[str] = []
    zone_columns: List[str] = []
    for item in lay["elements"]:
        el = item.element
        single = len(item.fields) == 1
        for field in item.fields:
            compiled = _field_to_template(field, el["id"], frame, used, single)
            if field["role"] == "question":
                question_fields.append(compiled)
                question_columns.extend(field["columns"])
            else:
                info_fields.append(compiled)
                info_columns.extend(field["columns"])
        for zone in item.zones:
            zones.append(_zone_to_template(zone, el["id"], frame, used))
            zone_columns.extend([zone["name"]] if zone["kind"] != "handwriting" else [o["name"] for o in zone["outputs"]])

    title = name or normalized.get("name") or "Designed answer sheet"
    crator: Dict[str, Any] = {
        "schema": 2,
        "name": str(title)[:120],
        "description": str(description if description is not None else normalized.get("description", ""))[:2000],
        "source": "designer",
        "validation": "standard",
        "processing": {"width": proc_w, "height": proc_h},
        "fields": info_fields + question_fields,
        "zones": zones,
        "columns": info_columns + question_columns + zone_columns,
        "design": normalized,
    }
    if template_id:
        crator["id"] = template_id
    if reference:
        crator["reference"] = reference
    first = (info_fields + question_fields)[0]["bubble"] if (info_fields or question_fields) else [32, 32]
    document = {
        "pageDimensions": [frame["width"], frame["height"]],
        "bubbleDimensions": list(first),
        "preProcessors": [
            {
                "name": "CropOnMarkers",
                "options": {
                    "relativePath": MARKER_FILE,
                    "sheetToMarkerWidthRatio": round(page_w / float(markers["size"]), 4),
                },
            }
        ],
        "fieldBlocks": {},
        "emptyValue": "",
        "crator": crator,
    }
    try:
        return compile_template(document)
    except TemplateModelError as exc:
        raise DesignError(f"The design cannot be read back: {exc}") from None


def write_template_folder(
    document_or_design: Dict[str, Any],
    folder: Path,
    asset_dir: Optional[Path] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
) -> Path:
    """Write ``template.json`` + ``omr_marker.jpg`` (+ referenced image assets).

    Accepts a compiled template document or a raw design. Writes atomically.
    Returns the template.json path.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if "crator" in document_or_design:
        document = document_or_design
    else:
        document = compile_design(document_or_design, name=name, description=description)
    target = write_template(folder, document, ensure_ascii=True)
    write_marker(folder / MARKER_FILE)
    if asset_dir is not None:
        design = (document.get("crator") or {}).get("design") or {}
        for el in design.get("elements", []):
            if el.get("type") == "image" and el.get("asset"):
                source = Path(asset_dir) / Path(el["asset"]).name
                if source.is_file() and source.resolve() != (folder / source.name).resolve():
                    shutil.copy2(source, folder / source.name)
    return target
