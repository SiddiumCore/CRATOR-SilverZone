"""Review/test helpers: aligned sheet images, overlay geometry, quick template tests.

The review screen never re-runs OMR: each sheet record carries the 3x3
page->original transform, so the aligned page is re-rendered on demand from
the original scan (sharp, any zoom level) and overlays are drawn from the
template geometry.
"""

from __future__ import annotations

import base64
import json
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import cv2
import numpy as np

from src.generic import geometry
from src.generic.fields import compile_template, engine_labels, field_values, join_column, light_marks_level, zone_columns


def encode_jpeg(image: np.ndarray, quality: int = 85) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Could not encode image")
    return encoded.tobytes()


def view_extent(meta: Optional[Dict[str, Any]], page_dimensions: Sequence[int], pad: float = 16.0) -> List[int]:
    """Page-px rectangle a review shows: the marker frame plus every zone.

    Zones are cut from the original scan and may lie outside the frame (contact
    boxes below the bottom markers); the review must show them to be checked.
    Never beyond fields.ZONE_MARGIN of the page on any side.
    """
    from src.generic.fields import ZONE_MARGIN

    width, height = float(page_dimensions[0]), float(page_dimensions[1])
    x0, y0, x1, y1 = 0.0, 0.0, width, height
    for zone in (meta or {}).get("zones") or []:
        rects = [zone.get("rect")] + [output.get("rect") for output in zone.get("outputs") or [] if isinstance(output, dict)]
        for rect in rects:
            if not rect or len(rect) != 4:
                continue
            left, top = float(rect[0]), float(rect[1])
            right, bottom = left + float(rect[2]), top + float(rect[3])
            # Grow only on a side where the zone really lies outside the frame.
            if left < 0:
                x0 = min(x0, left - pad)
            if top < 0:
                y0 = min(y0, top - pad)
            if right > width:
                x1 = max(x1, right + pad)
            if bottom > height:
                y1 = max(y1, bottom + pad)
    mx, my = ZONE_MARGIN * width, ZONE_MARGIN * height
    x0, y0 = int(np.floor(max(x0, -mx))), int(np.floor(max(y0, -my)))
    x1, y1 = int(np.ceil(min(x1, width + mx))), int(np.ceil(min(y1, height + my)))
    return [x0, y0, x1 - x0, y1 - y0]


def sheet_image(record: Dict[str, Any], page_dimensions: Sequence[int], width: int = 1240, aligned: bool = True, extent: Optional[Sequence[float]] = None) -> np.ndarray:
    """Aligned page (template frame, or ``extent`` around it) for a sheet, or the original if unaligned."""
    image = cv2.imread(str(record["path"]), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Sheet image is missing or unreadable: {record['path']}")
    width = max(200, min(4000, int(width)))
    matrix = geometry.matrix_from_list(record.get("M"))
    if aligned and matrix is not None:
        if extent is not None and [int(v) for v in extent] != [0, 0, int(page_dimensions[0]), int(page_dimensions[1])]:
            return geometry.aligned_region_image(image, matrix, extent, width=width)
        return geometry.aligned_page_image(image, matrix, page_dimensions, width=width)
    height = max(1, int(round(image.shape[0] * width / float(image.shape[1]))))
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)


def overlay_model(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Bubble rectangles per engine label plus zone rectangles (page pixels)."""
    if not meta:
        return {"fields": [], "zones": []}
    fields = []
    for field in meta.get("fields", []):
        labels = engine_labels(field)
        values = field_values(field)
        joined = field.get("join") is not None
        column = join_column(field) if joined else None
        ox, oy = field["origin"]
        bw, bh = field["bubble"]
        rows_axis = field["axis"] == "rows"
        items = []
        for index, (label, options) in enumerate(zip(labels, values)):
            bubbles = []
            for position, value in enumerate(options):
                if rows_axis:
                    x = ox + position * field["colGap"]
                    y = oy + index * field["rowGap"]
                else:
                    x = ox + index * field["colGap"]
                    y = oy + position * field["rowGap"]
                bubbles.append({"value": value, "x": round(x, 2), "y": round(y, 2)})
            items.append({"label": label, "column": column or label, "bubbles": bubbles})
        x0 = ox
        y0 = oy
        x1 = ox + field["colGap"] * (field["cols"] - 1) + bw
        y1 = oy + field["rowGap"] * (field["rows"] - 1) + bh
        fields.append(
            {
                "id": field["id"],
                "name": field["name"],
                "kind": field["kind"],
                "role": field.get("role"),
                "multi": bool(field.get("multi")),
                "joined": joined,
                "column": column,
                "bubble": [bw, bh],
                "rect": [x0, y0, x1 - x0, y1 - y0],
                "items": items,
            }
        )
    zones = [
        {"id": zone["id"], "kind": zone["kind"], "name": zone["name"], "rect": zone["rect"], "columns": zone_columns(zone)}
        for zone in meta.get("zones", [])
    ]
    return {"fields": fields, "zones": zones}


def marked_by_label(record: Dict[str, Any], meta: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Engine label -> marked value string (as read, before reviewer edits)."""
    marked: Dict[str, str] = {}
    raw = record.get("raw") or {}
    values = record.get("values") or {}
    for field in (meta or {}).get("fields", []):
        for label in engine_labels(field):
            if label in raw:
                marked[label] = str(raw[label])
            elif label in values:
                marked[label] = str(values[label])
    return marked


# ---------------------------------------------------------------------------
# Quick test of a (possibly unsaved) template on a few sheets
# ---------------------------------------------------------------------------


def _write_temp_template(document: Dict[str, Any], asset_dir: Optional[Path], temp_dir: Path, marker_bytes: Optional[bytes]) -> Path:
    compiled = compile_template(document)
    if asset_dir and Path(asset_dir).is_dir():
        for item in Path(asset_dir).iterdir():
            if item.is_file() and item.name != "template.json" and item.stat().st_size <= 25 * 1024 * 1024:
                shutil.copy2(item, temp_dir / item.name)
    if marker_bytes:
        (temp_dir / "omr_marker.jpg").write_bytes(marker_bytes)
    path = temp_dir / "template.json"
    path.write_text(json.dumps(compiled, ensure_ascii=False), encoding="utf-8")
    return path


_TEST_READER: Any = None
_TEST_READER_LOCK = threading.Lock()


def _read_offline_handwriting(records: List[Dict[str, Any]], meta: Optional[Dict[str, Any]]) -> None:
    """Fill offline handwriting values into test records (the batch run reads
    them in the handwriting process; a test of a few sheets reads them here)."""
    from src.generic.handwriting import local_zones

    zones = local_zones(meta)
    if not zones:
        return
    from src.generic import handwriting_local
    from src.generic.assemble import issue, sheet_status
    from src.generic.fields import local_text_targets, quiet_columns

    if not handwriting_local.available():
        return
    global _TEST_READER
    targets = [target for zone in zones for target in local_text_targets(zone)]
    quiet = quiet_columns(meta)
    with _TEST_READER_LOCK:
        if _TEST_READER is None:
            _TEST_READER = handwriting_local.LocalTextReader.load()
        for record in records:
            matrix = geometry.matrix_from_list(record.get("M"))
            image = cv2.imread(str(record["path"]), cv2.IMREAD_GRAYSCALE) if matrix is not None else None
            if image is None:
                continue
            crops = [geometry.warp_page_rect(image, matrix, rect, max_side=1600) for _, rect, _ in targets]
            results = _TEST_READER.read(crops, [target[2] for target in targets])
            values = record.setdefault("values", {})
            issues = record.setdefault("issues", [])
            for (name, _, _), result in zip(targets, results):
                values[name] = str(result.get("text") or "")
                if result.get("low") and name not in quiet:
                    issues.append(issue(name, "icr_low"))
            if record.get("status") != "error":
                record["status"] = sheet_status(issues)


def test_template_on_sheets(
    document: Dict[str, Any],
    sheet_paths: Sequence[Path],
    asset_dir: Optional[Path] = None,
    marker_bytes: Optional[bytes] = None,
    resource_config: Optional[Path] = None,
    image_width: int = 1100,
    include_images: bool = True,
) -> Dict[str, Any]:
    """Read up to a handful of sheets in-process; returns records + images.

    Used by the Test tab: the operator sees exactly what the batch run will
    read (same SheetProcessor code path) before processing thousands.
    """
    from concurrent.futures import ThreadPoolExecutor

    from src.generic.runner import SheetProcessor

    paths = [Path(path) for path in sheet_paths][:12]
    with tempfile.TemporaryDirectory(prefix="crator_test_") as temp_name:
        temp_dir = Path(temp_name)
        template_path = _write_temp_template(document, asset_dir, temp_dir, marker_bytes)
        base = paths[0].parent if paths else temp_dir
        processor = SheetProcessor(
            str(template_path),
            str(temp_dir),
            str(resource_config) if resource_config else None,
            str(base),
            str(temp_dir / "out"),
            True,
            True,
            False,
            True,
        )
        with ThreadPoolExecutor(max_workers=min(6, max(1, len(paths)))) as executor:
            records = list(executor.map(lambda item: processor.process(item[0], item[1]), enumerate(paths)))
        compiled = json.loads(template_path.read_text(encoding="utf-8"))
    meta = compiled.get("crator")
    page = compiled["pageDimensions"]
    _read_offline_handwriting(records, meta)
    extent = view_extent(meta, page)
    # Same detail per page pixel when the view reaches past the frame.
    extent_width = int(round(image_width * extent[2] / float(page[0])))
    results = []
    for record in records:
        entry = {
            "file": record["file"],
            "path": record["path"],
            "status": record["status"],
            "issues": record.get("issues", []),
            "values": record.get("values", {}),
            "marked": marked_by_label(record, meta),
            "stats": record.get("stats", {}),
            "zones": record.get("zones", {}),
            "timing": record.get("t", {}),
            "aligned": record.get("M") is not None,
        }
        if include_images:
            try:
                image = sheet_image(record, page, width=extent_width, aligned=True, extent=extent)
                entry["image"] = "data:image/jpeg;base64," + base64.b64encode(encode_jpeg(image, 82)).decode("ascii")
                entry["imageSize"] = [int(image.shape[1]), int(image.shape[0])]
            except Exception as exc:
                entry["imageError"] = str(exc)[:200]
        results.append(entry)
    return {
        "pageDimensions": page,
        "extent": extent,
        "columns": processor.columns,
        "overlay": overlay_model(meta),
        "lowConfidenceMargin": float(((meta or {}).get("review") or {}).get("lowConfidenceMargin", 8.0)),
        "lightMarks": light_marks_level(meta),
        "sheets": results,
    }
