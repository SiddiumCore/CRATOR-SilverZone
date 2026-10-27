"""Template calibration on a few sample sheets.

Scanners and printers shift a sheet's content by a few pixels relative to its
corner markers. Calibration moves every bubble field and code zone of a
template by one ``(dx, dy)`` offset (template page pixels) and can tune the
Unclear-mark sensitivity and the Light marks level.

``auto_calibrate`` finds the offset geometrically: it draws a disc at every
expected bubble position and cross-correlates that mask with the darkness of
the aligned sample pages, so the boxes centre on the filled marks. One FFT
correlation per page scores every candidate offset at once (about a second for
five sheets). Offsets under 2 px or worth less than 3% are reported as
"already aligned": marks are never perfectly centred, so tiny offsets are noise.
"""

from __future__ import annotations

import copy
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from src.engine.template_documents import read_template
from src.generic.fields import DEFAULT_SECOND_MARK, LIGHT_MARK_LEVELS, SECOND_MARK_VALUES

MAX_OFFSET = 40


def _shift_rect(rect: Sequence[float], dx: float, dy: float) -> List[float]:
    x, y, w, h = [float(v) for v in rect]
    return [x + dx, y + dy, w, h]


def apply_calibration(document: Dict[str, Any], calibration: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """A copy of ``document`` with the calibration applied (offset, Unclear-mark sensitivity, Light marks)."""
    if not calibration:
        return document
    dx = int(round(float(calibration.get("dx") or 0)))
    dy = int(round(float(calibration.get("dy") or 0)))
    if abs(dx) > MAX_OFFSET or abs(dy) > MAX_OFFSET:
        raise ValueError(f"Calibration offsets are limited to ±{MAX_OFFSET} px")
    result = copy.deepcopy(document)
    meta = result.get("crator") or {}
    if dx or dy:
        for field in meta.get("fields") or []:
            origin = field.get("origin")
            if isinstance(origin, (list, tuple)) and len(origin) == 2:
                field["origin"] = [round(float(origin[0]) + dx), round(float(origin[1]) + dy)]
        for zone in meta.get("zones") or []:
            if isinstance(zone.get("rect"), (list, tuple)) and len(zone["rect"]) == 4:
                zone["rect"] = _shift_rect(zone["rect"], dx, dy)
        # Legacy templates keep their original engine field blocks.
        for block in (result.get("fieldBlocks") or {}).values():
            origin = block.get("origin")
            if isinstance(origin, (list, tuple)) and len(origin) == 2:
                block["origin"] = [round(float(origin[0]) + dx), round(float(origin[1]) + dy)]
    margin = calibration.get("lowConfidenceMargin")
    if margin is not None:
        review = dict(meta.get("review") or {})
        review["lowConfidenceMargin"] = max(0.0, min(80.0, float(margin)))
        meta["review"] = review
    level = calibration.get("lightMarks")
    if level is not None:
        if level not in LIGHT_MARK_LEVELS:
            raise ValueError("Light marks must be standard, sensitive or very-sensitive")
        review = dict(meta.get("review") or {})
        if level == "standard":
            review.pop("lightMarks", None)
        else:
            review["lightMarks"] = level
        meta["review"] = review
    mode = calibration.get("secondMark")
    if mode is not None:
        if mode not in SECOND_MARK_VALUES:
            raise ValueError("Second mark must be decide, ignore, strong or always")
        review = dict(meta.get("review") or {})
        if mode == DEFAULT_SECOND_MARK:
            review.pop("secondMark", None)
        else:
            review["secondMark"] = mode
        meta["review"] = review
    result["crator"] = meta
    return result


def auto_calibrate(
    document: Dict[str, Any],
    sheet_paths: Sequence[Path],
    asset_dir: Optional[Path] = None,
    marker_bytes: Optional[bytes] = None,
    resource_config: Optional[Path] = None,
    radius: int = 12,
) -> Dict[str, Any]:
    """Best ``(dx, dy)`` within ``±radius`` px for these sample sheets.

    Returns ``{"dx", "dy", "score", "baseline", "gain", "sheets"}``; ``gain`` is
    the relative improvement in mark clarity over no offset.
    """
    import cv2

    from src.generic.review import _write_temp_template
    from src.generic.runner import build_tuning_config
    from src.engine import SheetTemplate

    radius = max(2, min(MAX_OFFSET, int(radius)))
    paths = [Path(path) for path in sheet_paths if Path(path).is_file()][:12]
    if not paths:
        raise ValueError("Pick 1-12 sample sheets to calibrate with.")
    with tempfile.TemporaryDirectory(prefix="crator_calibrate_") as temp_name:
        temp = Path(temp_name)
        template_path = _write_temp_template(document, asset_dir, temp, marker_bytes)
        compiled = read_template(template_path)
        config = build_tuning_config(template_path.parent, compiled, resource_config)
        template = SheetTemplate(template_path, config)
        if not template.blocks:
            raise ValueError("This template has no bubble fields to calibrate.")
        from src.generic.geometry import aligned_page_image, invert, original_to_page

        width, height = int(template.page_size[0]), int(template.page_size[1])
        pages: List[np.ndarray] = []
        for path in paths:
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                continue
            straightened = template.straighten(image, path)
            if straightened is None:
                continue
            page = None
            # Full-resolution page straight from the scan: printed bubble
            # outlines are visible here, unlike at processing resolution.
            page_to_original = invert(original_to_page(straightened.matrix, straightened.page.shape, (width, height)))
            if page_to_original is not None:
                page = aligned_page_image(image, page_to_original, (width, height))
            if page is None:
                page = cv2.resize(straightened.page, (width, height), interpolation=cv2.INTER_AREA)
            pages.append(page)
        if not pages:
            raise ValueError("None of the sample sheets could be aligned, so the offset cannot be measured.")

        # Disc at every expected bubble (box centre, inscribed circle): the
        # matched filter for filled marks. Unmarked positions add nothing, and
        # the search radius stays below half the bubble pitch so a neighbouring
        # bubble cannot win. (Printed outlines and nearby print such as option
        # letters were tried as edge features; they bias the peak.)
        mask = np.zeros((height, width), np.float32)
        pitch = None
        for block in template.blocks:
            box_w, box_h = block.bubble_size
            disc = max(3, int(round(min(box_w, box_h) * 0.40)))
            centres = []
            for strip in block.rows:
                for bubble in strip:
                    centre = (int(round(bubble.x + box_w / 2.0)), int(round(bubble.y + box_h / 2.0)))
                    centres.append(centre)
                    cv2.circle(mask, centre, disc, 1.0, -1, lineType=cv2.LINE_AA)
            for a, b in zip(centres, centres[1:]):
                gap = max(abs(a[0] - b[0]), abs(a[1] - b[1]))
                if gap > 0:
                    pitch = gap if pitch is None else min(pitch, gap)
        if float(mask.sum()) <= 0:
            raise ValueError("This template has no bubble fields to calibrate.")
        if pitch:
            radius = max(2, min(radius, int(pitch * 0.45)))

        # Correlate at half resolution (4x less work); the peak is refined to
        # sub-pixel precision below, so full-resolution offsets stay exact to ~1 px.
        scale = 2
        small_size = (width // scale, height // scale)
        small_mask = cv2.resize(mask, small_size, interpolation=cv2.INTER_AREA)
        small_radius = max(1, (radius + scale - 1) // scale)
        surface = None
        for page in pages:
            # Darkness above the local paper level (removes shading and tint).
            ink = 255.0 - cv2.resize(page, small_size, interpolation=cv2.INTER_AREA).astype(np.float32)
            ink -= cv2.GaussianBlur(ink, (0, 0), 20)
            np.maximum(ink, 0, out=ink)
            padded = cv2.copyMakeBorder(ink, small_radius, small_radius, small_radius, small_radius, cv2.BORDER_CONSTANT, value=0)
            response = cv2.matchTemplate(padded, small_mask, cv2.TM_CCORR)
            response /= max(1e-6, float(response.max()))
            surface = response if surface is None else surface + response
        surface /= len(pages)
        peak_y, peak_x = np.unravel_index(int(np.argmax(surface)), surface.shape)

        def refine(values: np.ndarray, index: int) -> float:
            if 0 < index < len(values) - 1:
                left, mid, right = float(values[index - 1]), float(values[index]), float(values[index + 1])
                denominator = left - 2 * mid + right
                if abs(denominator) > 1e-9:
                    return index + max(-0.5, min(0.5, 0.5 * (left - right) / denominator))
            return float(index)

        sub_x = refine(surface[peak_y, :], int(peak_x))
        sub_y = refine(surface[:, peak_x], int(peak_y))
        dx = int(round((sub_x - small_radius) * scale))
        dy = int(round((sub_y - small_radius) * scale))
        best_score = float(surface[peak_y, peak_x])
        baseline = float(surface[small_radius, small_radius])
        gain = (best_score - baseline) / baseline if baseline > 0 else 0.0
        # Sharpness: how far the peak stands above the typical off-target value.
        sharpness = (best_score - float(np.median(surface))) / max(1e-6, best_score)
        on_edge = int(peak_x) in (0, surface.shape[1] - 1) or int(peak_y) in (0, surface.shape[0] - 1)
        # Only suggest a change that is clearly worth it: marks are rarely
        # centred perfectly, so tiny offsets are noise, not miscalibration.
        significant = max(abs(dx), abs(dy)) >= 2 and gain >= 0.03 and sharpness >= 0.05
        if not significant:
            dx, dy = 0, 0
        return {
            "dx": dx,
            "dy": dy,
            "score": round(best_score, 4),
            "baseline": round(baseline, 4),
            "gain": round(gain if significant else 0.0, 4),
            "sharpness": round(sharpness, 3),
            "sheets": len(pages),
            "aligned": not significant,
            "atLimit": bool(on_edge and significant),
        }
