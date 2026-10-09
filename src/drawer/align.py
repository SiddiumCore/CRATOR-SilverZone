"""Align an uploaded sheet into the OMR engine's template coordinate frame.

The "markers" and "page" modes run the REAL engine (``src.engine.SheetTemplate``
and its ``straighten``) on a temporary template folder, so
coordinates drawn on the returned reference are exactly the coordinates the
batch runner reads at run time.

align_document(image_bgr, mode="markers"|"page"|"none", marker_image=None,
               marker_ratio=None, page_width=1240, page_height=None,
               processing=None) ->
    {"reference": BGR page image (pageDimensions sized),
     "pageDimensions": [W, H],
     "processing": {"width", "height"}   -> store as crator.processing,
     "markerRatio": float | None          -> CropOnMarkers sheetToMarkerWidthRatio,
     "marker_image": uint8 gray | None    -> save as omr_marker.jpg,
     "centres": [[x, y] x4] | []          marker centres (original px, TL TR BR BL),
     "page_to_original": [9 floats]       page px -> original scan px,
     "preProcessors": [...]               ready for template.json,
     "mode": str, "warnings": [str]}
"""

from __future__ import annotations

import math
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.template_documents import write_template
from src.drawer._imaging import DrawerError, to_bgr, to_gray
from src.drawer.markers import CORNERS, find_corner_markers, quad_is_plausible

DEFAULT_PROCESSING_WIDTH = 666
MARKER_FILE = "omr_marker.jpg"
_ENGINE_LOCK = threading.Lock()


class AlignmentError(DrawerError):
    """The sheet could not be aligned (markers / page edges not found)."""


def processing_size(image_shape: Sequence[int], width: int = DEFAULT_PROCESSING_WIDTH) -> Tuple[int, int]:
    """Engine processing size keeping the scan's aspect ratio."""
    height_px, width_px = int(image_shape[0]), int(image_shape[1])
    return int(width), int(round(width * height_px / float(width_px)))


ENGINE_MATCH_SCALES = (0.5, 0.58, 0.42)


def engine_marker_crop(gray: np.ndarray, box: Sequence[float], match_scale: float = 0.5, tight: float = 1.12) -> Tuple[np.ndarray, int]:
    """Marker image + integer sheetToMarkerWidthRatio for CropOnMarkers.

    The image is a tight crop of the printed mark, exactly centred on it
    (sub-pixel), so the engine's matched-window centre is the mark centre.

    CropOnMarkers resizes the marker image to processing_width / int(ratio)
    and searches template scales 1.00 -> 0.40. If that template is about the
    real size, its smaller scales match any smaller dark blob (side dots,
    bullets) better than the mark itself. The ratio is therefore chosen so
    the real mark is matched at ``match_scale`` (~0.5): blobs below ~0.8x the
    mark cannot be matched, perspective changes of +/-20% still are. This is
    how the production olympiad sheet marker behaves (ratio 18 -> template ~2.3x
    the printed target). Padding the crop with paper instead does NOT work:
    the engine's erode-subtract turns a wide margin into a dark frame.
    """
    x, y, w, h = (float(v) for v in box)
    cx, cy = x + w / 2.0, y + h / 2.0
    side = max(w, h) * tight
    size = max(8, int(round(side)))
    crop = cv2.getRectSubPix(to_gray(gray), (size, size), (cx, cy))
    width = gray.shape[1]
    ratio = max(2, int(round(width * match_scale / float(size))))
    return np.ascontiguousarray(crop), ratio


def _tuning_config(processing: Tuple[int, int]):
    from src.engine.settings import default_settings

    config = default_settings()
    config.dimensions.processing_width = int(processing[0])
    config.dimensions.processing_height = int(processing[1])
    return config


def _run_engine(
    gray: np.ndarray,
    pre_processors: List[Dict[str, Any]],
    processing: Tuple[int, int],
    page_dimensions: Sequence[int],
    marker_image: Optional[np.ndarray] = None,
) -> Tuple[Optional[np.ndarray], Dict[str, Any], Optional[List[List[float]]]]:
    """The engine's straightening through a temporary template folder: (page, context, marker centres)."""
    from src.engine import SheetTemplate

    folder = Path(tempfile.mkdtemp(prefix="crator_drawer_"))
    try:
        document = {
            "pageDimensions": [int(page_dimensions[0]), int(page_dimensions[1])],
            "bubbleDimensions": [10, 10],
            "fieldBlocks": {},
            "preProcessors": pre_processors,
        }
        template_path = write_template(folder, document, protect=False, indent=None, ensure_ascii=True)
        if marker_image is not None:
            ok, encoded = cv2.imencode(".jpg", marker_image, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
            if not ok:
                raise AlignmentError("Could not encode the marker image")
            (folder / MARKER_FILE).write_bytes(encoded.tobytes())
        config = _tuning_config(processing)
        with _ENGINE_LOCK:
            template = SheetTemplate(template_path, config)
        straightened = template.straighten(gray, "drawer-upload")
        if straightened is None:
            return None, {}, None
        context: Dict[str, Any] = {
            "matrix": straightened.matrix,
            "aligned_shape": straightened.shape,
            "source_shape": straightened.source_shape,
        }
        return straightened.page, context, straightened.marker_centres
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _finish(
    color: np.ndarray,
    aligned: np.ndarray,
    context: Dict[str, Any],
    page_width: int,
    page_height: Optional[int],
) -> Tuple[np.ndarray, List[int], np.ndarray]:
    from src.generic import geometry

    aligned_h, aligned_w = context["aligned_shape"]
    if page_height is None:
        page_height = int(round(page_width * aligned_h / float(aligned_w)))
    page = [int(page_width), int(page_height)]
    to_page = geometry.original_to_page(context["matrix"], context["aligned_shape"], page)
    page_to_original = geometry.invert(to_page)
    if page_to_original is None:
        raise AlignmentError("Alignment produced a degenerate transform")
    reference = geometry.aligned_page_image(color, page_to_original, page)
    return reference, page, page_to_original


def _validate_crop(aligned: np.ndarray, page: Sequence[int], centres: Optional[Sequence[Sequence[float]]]) -> Optional[str]:
    """Same acceptance rule as the batch runner's generic_crop_is_valid."""
    height, width = aligned.shape[:2]
    if height < 64 or width < 64:
        return "The aligned page is too small"
    expected = float(page[1]) / float(page[0])
    actual = float(height) / float(width)
    if not (expected * 0.7 <= actual <= expected * 1.43):
        return "The marker rectangle has the wrong shape for this page size"
    if centres is not None and len(centres) == 4 and not quad_is_plausible(_order_quad(centres)):
        return "The four markers do not form a plausible page rectangle"
    if float(np.std(aligned)) < 10.0:
        return "The aligned page is blank"
    return None


def _order_quad(points: Sequence[Sequence[float]]) -> List[List[float]]:
    pts = np.asarray(points, dtype=np.float64).reshape(4, 2)
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).reshape(-1)
    return [pts[np.argmin(s)].tolist(), pts[np.argmin(d)].tolist(), pts[np.argmax(s)].tolist(), pts[np.argmax(d)].tolist()]


def align_document(
    image_bgr: np.ndarray,
    mode: str = "markers",
    marker_image: Optional[np.ndarray] = None,
    marker_ratio: Optional[float] = None,
    page_width: int = 1240,
    page_height: Optional[int] = None,
    processing: Optional[Sequence[int]] = None,
) -> Dict[str, Any]:
    """Align ``image_bgr`` (see module docstring for the return schema).

    ``processing`` defaults to (666, round(666 * scan_h / scan_w)); pass the
    exact size of an existing template (e.g. the olympiad sheet's (666, 820)) to
    reproduce its frame. ``page_height`` defaults to the aligned frame's
    aspect at ``page_width``.
    """
    if image_bgr is None or not isinstance(image_bgr, np.ndarray) or image_bgr.size == 0:
        raise AlignmentError("No image to align")
    if mode not in ("markers", "page", "none", "page+markers"):
        raise AlignmentError(f"Unknown alignment mode '{mode}'")
    page_width = int(page_width)
    if page_width < 100:
        raise AlignmentError("Page width must be at least 100 px")
    color = to_bgr(image_bgr)
    gray = to_gray(color)
    height, width = gray.shape[:2]
    if min(height, width) < 64:
        raise AlignmentError("The image is too small to align")
    proc = tuple(int(v) for v in processing) if processing else processing_size(gray.shape)
    if proc[0] < 64 or proc[1] < 64:
        raise AlignmentError("Processing size is too small")
    warnings: List[str] = []
    placeholder_page = [page_width, int(page_height or round(page_width * height / float(width)))]

    if mode == "none":
        aligned, context, _ = _run_engine(gray, [], proc, placeholder_page)
        if aligned is None:
            raise AlignmentError("The image could not be processed")
        reference, page, p2o = _finish(color, aligned, context, page_width, page_height or placeholder_page[1])
        return _result(reference, page, proc, None, None, [], p2o, [], mode, warnings)

    if mode == "page":
        pre = [{"name": "CropPage", "options": {"morphKernel": [10, 10]}}]
        aligned, context, _ = _run_engine(gray, pre, proc, placeholder_page)
        if aligned is None:
            raise AlignmentError(
                "The page edges were not found. Photograph the sheet on a darker, plain background "
                "with all four edges visible, or use marker / no alignment."
            )
        reference, page, p2o = _finish(color, aligned, context, page_width, page_height)
        problem = _validate_crop(aligned, page, None)
        if problem:
            raise AlignmentError(problem)
        return _result(reference, page, proc, None, None, [], p2o, pre, mode, warnings)

    if mode == "page+markers":
        return _align_page_then_markers(color, gray, proc, page_width, page_height, marker_image, warnings)

    # --- markers ---------------------------------------------------------
    from src.engine.imaging import scaling_matrix as resize_matrix
    from src.generic import geometry

    from_proc = np.linalg.inv(resize_matrix(width, height, proc[0], proc[1]))

    def engine_try(marker: np.ndarray, ratio_value: float):
        pre = [{"name": "CropOnMarkers", "options": {"relativePath": MARKER_FILE, "sheetToMarkerWidthRatio": ratio_value}}]
        aligned, context, engine_centres = _run_engine(gray, pre, proc, placeholder_page, marker)
        if aligned is None or "matrix" not in context or not engine_centres:
            return None
        quad = geometry.map_points(from_proc, engine_centres)  # engine quad order TL, TR, BL, BR
        ordered = [quad[0], quad[1], quad[3], quad[2]]
        centres = [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in ordered]
        return pre, aligned, context, centres

    def mismatched(found: List[List[float]], expected: Sequence[Sequence[float]], size: float) -> List[str]:
        tolerance = max(4.0, 0.35 * size)
        return [
            name for name, a, b in zip(CORNERS, found, expected)
            if math.hypot(a[0] - b[0], a[1] - b[1]) > tolerance
        ]

    attempt = None
    marker: Optional[np.ndarray] = None
    ratio_value: float = 0.0
    if marker_image is None:
        detection = find_corner_markers(gray)
        if not detection["found"]:
            raise AlignmentError(
                "Could not find four corner markers (" + (detection.get("message") or "no candidates") + "). "
                "For a phone photo choose 'Photo with markers'; for a sheet without corner marks choose 'Page edges' "
                "or 'Already aligned'. A straighter scan also helps."
            )
        sizes = [max(b[2], b[3]) for b in detection["boxes"]]
        order = list(np.argsort(sizes))
        rep = int(order[len(order) // 2])
        last_bad: List[str] = []
        # The engine must re-find the SAME four marks; retry with other
        # template scales / corners before giving up.
        for match_scale in ENGINE_MATCH_SCALES:
            for corner_index in [rep] + [i for i in order if i != rep][:1]:
                marker, ratio = engine_marker_crop(gray, detection["boxes"][corner_index], match_scale)
                ratio_value = float(ratio)
                result = engine_try(marker, ratio_value)
                if result is None:
                    last_bad = list(CORNERS)
                    continue
                bad = mismatched(result[3], detection["centres"], detection["size_px"])
                if not bad:
                    attempt = result
                    break
                last_bad = bad
            if attempt is not None:
                break
        if attempt is None:
            raise AlignmentError(
                "Corner markers were found, but the OMR engine finds a different mark at corner(s) "
                + ", ".join(last_bad) + ". The scan may be too rotated or skewed: rescan it straighter, "
                "or choose 'Photo with markers' for a photo, or 'Page edges'."
            )
    else:
        marker = to_gray(marker_image)
        if marker_ratio is None:
            detection = find_corner_markers(gray, marker)
            if not detection["found"]:
                raise AlignmentError(
                    "The marker image was not found in all four corners ("
                    + (detection.get("message") or "weak match") + ")."
                )
            # Same scale-safety as above: the real mark is matched at ~0.5 of
            # the engine template size, so smaller dark blobs cannot win.
            last_bad = []
            for match_scale in ENGINE_MATCH_SCALES + (0.7, 1.0):
                ratio_value = round(width * match_scale / float(detection["size_px"]), 2)
                result = engine_try(marker, ratio_value)
                if result is None:
                    last_bad = list(CORNERS)
                    continue
                bad = mismatched(result[3], detection["centres"], detection["size_px"])
                if not bad:
                    attempt = result
                    break
                last_bad = bad
            if attempt is None:
                raise AlignmentError(
                    "The OMR engine re-finds a different mark at corner(s) " + ", ".join(last_bad)
                    + " with this marker image."
                )
        else:
            ratio_value = float(marker_ratio)
            if ratio_value <= 1.0:
                raise AlignmentError("sheetToMarkerWidthRatio must be greater than 1")
            attempt = engine_try(marker, ratio_value)
            if attempt is None:
                raise AlignmentError(
                    "The OMR engine could not find all four markers with this marker image. Markers must lie in "
                    "the top 20% / bottom 30% of the left and right halves of the sheet."
                )
    pre, aligned, context, centres = attempt
    reference, page, p2o = _finish(color, aligned, context, page_width, page_height)
    problem = _validate_crop(aligned, page, centres or None)
    if problem:
        raise AlignmentError(problem)
    return _result(reference, page, proc, ratio_value, marker, centres, p2o, pre, mode, warnings)


def _align_page_then_markers(
    color: np.ndarray,
    gray: np.ndarray,
    proc: Tuple[int, int],
    page_width: int,
    page_height: Optional[int],
    marker_image: Optional[np.ndarray],
    warnings: List[str],
) -> Dict[str, Any]:
    """CropPage, then CropOnMarkers on the cropped page (photos of a sheet on
    a background, where the markers are not in CropOnMarkers' search bands of
    the full photo). Both pre-processors run in the engine at run time."""
    from src.generic import geometry

    page_pre = [{"name": "CropPage", "options": {"morphKernel": [10, 10]}}]
    placeholder = [page_width, int(page_height or round(page_width * 1.414))]
    cropped, context, _ = _run_engine(gray, page_pre, proc, placeholder)
    if cropped is None or "matrix" not in context:
        raise AlignmentError("The page edges were not found, so markers cannot be searched inside the page.")
    to_cropped = np.asarray(context["matrix"], dtype=np.float64)  # original -> cropped page (engine px)
    ch, cw = cropped.shape[:2]
    # High-resolution view of the cropped page for marker detection.
    native = max(1.0, float(np.linalg.norm(geometry.map_points(np.linalg.inv(to_cropped), [[cw, 0]])[0]
                                           - geometry.map_points(np.linalg.inv(to_cropped), [[0, 0]])[0])) / cw)
    factor = float(min(native, 1800.0 / max(cw, ch)))
    factor = max(factor, 1.0)
    scale = np.diag([factor, factor, 1.0])
    hi_size = (int(round(cw * factor)), int(round(ch * factor)))
    hi = cv2.warpPerspective(gray, scale @ to_cropped, hi_size, flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    detection = find_corner_markers(hi, marker_image) if marker_image is not None else find_corner_markers(hi)
    if not detection["found"]:
        raise AlignmentError("Corner markers were not found inside the page (" + (detection.get("message") or "") + ").")
    expected = [[x / factor, y / factor] for x, y in detection["centres"]]  # cropped-page px
    size_cropped = detection["size_px"] / factor
    attempt = None
    last_bad: List[str] = list(CORNERS)
    for match_scale in ENGINE_MATCH_SCALES:
        if marker_image is None:
            sizes = [max(b[2], b[3]) for b in detection["boxes"]]
            rep = int(np.argsort(sizes)[len(sizes) // 2])
            marker, _ = engine_marker_crop(hi, detection["boxes"][rep], match_scale)
        else:
            marker = to_gray(marker_image)
        # CropOnMarkers sizes the template as processing_width / ratio, but
        # searches the (smaller) cropped page image.
        crop_in_cropped = (marker.shape[1] / factor) if marker_image is None else size_cropped
        ratio = round(proc[0] * match_scale / crop_in_cropped, 2)
        pre = page_pre + [{"name": "CropOnMarkers", "options": {"relativePath": MARKER_FILE, "sheetToMarkerWidthRatio": ratio}}]
        aligned, ctx, engine_centres = _run_engine(gray, pre, proc, placeholder, marker)
        if aligned is None or not engine_centres:
            continue
        found = [engine_centres[0], engine_centres[1], engine_centres[3], engine_centres[2]]
        tolerance = max(3.0, 0.35 * size_cropped)
        bad = [n for n, a, b in zip(CORNERS, found, expected) if math.hypot(a[0] - b[0], a[1] - b[1]) > tolerance]
        if not bad:
            attempt = (pre, aligned, ctx, found, marker, ratio)
            break
        last_bad = bad
    if attempt is None:
        raise AlignmentError("The OMR engine re-finds a different mark inside the page at corner(s) " + ", ".join(last_bad) + ".")
    pre, aligned, ctx, found, marker, ratio = attempt
    reference, page, p2o = _finish(color, aligned, ctx, page_width, page_height)
    problem = _validate_crop(aligned, page, found)
    if problem:
        raise AlignmentError(problem)
    original_centres = geometry.map_points(np.linalg.inv(to_cropped), found)
    centres = [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in original_centres]
    return _result(reference, page, proc, ratio, marker, centres, p2o, pre, "page+markers", warnings)


def _result(
    reference: np.ndarray,
    page: Sequence[int],
    proc: Sequence[int],
    ratio: Optional[float],
    marker: Optional[np.ndarray],
    centres: List[List[float]],
    p2o: np.ndarray,
    pre: List[Dict[str, Any]],
    mode: str,
    warnings: List[str],
) -> Dict[str, Any]:
    from src.generic import geometry

    return {
        "reference": reference,
        "pageDimensions": [int(page[0]), int(page[1])],
        "processing": {"width": int(proc[0]), "height": int(proc[1])},
        "markerRatio": ratio,
        "marker_image": marker,
        "centres": centres,
        "page_to_original": geometry.matrix_to_list(p2o),
        "preProcessors": pre,
        "mode": mode,
        "warnings": warnings,
    }
