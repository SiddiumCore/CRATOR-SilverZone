"""Template thumbnails and overlay renderings (chooser cards, previews)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

import cv2
import numpy as np

from src.engine.template_documents import read_template
from src.generic.fields import compile_template, field_values

THUMB_WIDTH = 520
ZONE_COLORS = {
    "barcode": (40, 120, 220),
    "qr": (150, 70, 200),
    "icr": (20, 150, 110),
    "handwriting": (20, 150, 110),
    "image": (120, 120, 120),
}
FIELD_COLOR = (200, 90, 30)


def _bubble_centres(field: Dict[str, Any]):
    ox, oy = field["origin"]
    bw, bh = field["bubble"]
    rows_axis = field["axis"] == "rows"
    values = field_values(field)
    for index, column in enumerate(values):
        for position in range(len(column)):
            if rows_axis:
                x = ox + position * field["colGap"]
                y = oy + index * field["rowGap"]
            else:
                x = ox + index * field["colGap"]
                y = oy + position * field["rowGap"]
            yield x + bw / 2.0, y + bh / 2.0, min(bw, bh) / 2.0


def draw_overlay(
    canvas: np.ndarray,
    document: Dict[str, Any],
    scale: float,
    schematic: bool = False,
) -> np.ndarray:
    meta = document.get("crator") or {}
    thickness = max(1, int(round(2 * scale * 2)))
    for field in meta.get("fields", []):
        for cx, cy, radius in _bubble_centres(field):
            centre = (int(round(cx * scale)), int(round(cy * scale)))
            r = max(1, int(round(radius * scale)))
            if schematic:
                cv2.circle(canvas, centre, r, (150, 150, 150), max(1, thickness // 2), cv2.LINE_AA)
            else:
                cv2.circle(canvas, centre, r, FIELD_COLOR, max(1, thickness // 2), cv2.LINE_AA)
    for zone in meta.get("zones", []):
        x, y, w, h = zone["rect"]
        color = ZONE_COLORS.get(zone["kind"], (120, 120, 120))
        p1 = (int(x * scale), int(y * scale))
        p2 = (int((x + w) * scale), int((y + h) * scale))
        overlay = canvas.copy()
        cv2.rectangle(overlay, p1, p2, color, -1)
        cv2.addWeighted(overlay, 0.12, canvas, 0.88, 0, canvas)
        cv2.rectangle(canvas, p1, p2, color, thickness, cv2.LINE_AA)
    return canvas


def render_schematic(document: Dict[str, Any], width: int = THUMB_WIDTH) -> np.ndarray:
    page_width, page_height = document["pageDimensions"]
    scale = width / float(page_width)
    height = max(1, int(round(page_height * scale)))
    canvas = np.full((height, width, 3), 255, dtype=np.uint8)
    marker = max(3, int(round(width * 0.03)))
    for x, y in ((0, 0), (width - marker, 0), (0, height - marker), (width - marker, height - marker)):
        cv2.rectangle(canvas, (x, y), (x + marker, y + marker), (40, 40, 40), -1)
    return draw_overlay(canvas, document, scale, schematic=True)


def render_reference_overlay(document: Dict[str, Any], reference: np.ndarray, width: int = THUMB_WIDTH) -> np.ndarray:
    page_width, page_height = document["pageDimensions"]
    height = max(1, int(round(page_height * width / float(page_width))))
    if reference.ndim == 2:
        reference = cv2.cvtColor(reference, cv2.COLOR_GRAY2BGR)
    canvas = cv2.resize(reference, (width, height), interpolation=cv2.INTER_AREA)
    return draw_overlay(canvas, document, width / float(page_width))


def render_thumbnail(folder: Path, width: int = THUMB_WIDTH) -> Path:
    folder = Path(folder)
    document = compile_template(read_template(folder))
    reference_path = folder / "reference.jpg"
    image = None
    if reference_path.is_file():
        reference = cv2.imread(str(reference_path), cv2.IMREAD_COLOR)
        if reference is not None:
            image = render_reference_overlay(document, reference, width)
    if image is None and (document.get("crator") or {}).get("design"):
        try:
            from src.design.render import render_page_png

            # As printed: no "LOGO" box, and the template's own logo files (inspection D9).
            image = render_page_png(document, width=width, placeholders=False, asset_dir=folder)
        except Exception:
            image = None
    if image is None:
        image = render_schematic(document, width)
    target = folder / "thumbnail.jpg"
    cv2.imwrite(str(target), image, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    return target
