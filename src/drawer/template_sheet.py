"""Another picture of a saved template's sheet (owner, 10 November 2026: "There should be an option to change
the reference sheet for a template, like i imported a template but now i want another sheet that template
should display over").

The new scan is straightened exactly as a batch straightens every sheet (``runner.straighten_checked`` with
the template's own pre-processors, marker image, processing size and page size), so the fields sit on it
where they sit on every processed sheet. Nothing about how sheets are read is taken from it; the template's
fields, settings and marker image stay as they are.

The picture is also what processing compares an unusual sheet with (``frame_check``: a marker frame far from
square is accepted, flagged or refused by how well its print lines up with the picture, and a repaired frame
must line up with it). So the new sheet is compared with the template's current picture the same way
(``match``), and a template without a picture gets those checks once it has one.

sheet_in_template(image_bgr, template_dir) ->
    {"reference": BGR page image (pageDimensions sized)   -> reference.jpg,
     "full": BGR image of the scan around the frame         -> reference_full.jpg,
     "rect": [x, y, w, h] page px covered by "full"         -> crator.referenceFull.rect,
     "pageDimensions": [W, H],
     "frame": "ok" | "flag",                                 the frame check, as in a batch
     "match": {"score": float | None, "level": "good" | "low" | "poor" | "none"}}
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

import numpy as np

from src.drawer._imaging import DrawerError, to_bgr, to_gray
from src.drawer.align import _ENGINE_LOCK, AlignmentError


def match_level(score) -> str:
    """How the new sheet's print lines up with the current picture, in the frame check's own terms."""
    from src.generic.frame_check import PAGE_FLAG_BELOW, PAGE_REFUSE_BELOW

    if score is None:
        return "none"
    if score >= PAGE_FLAG_BELOW:
        return "good"
    return "low" if score >= PAGE_REFUSE_BELOW else "poor"


def sheet_in_template(image_bgr: np.ndarray, template_dir: Path) -> Dict[str, Any]:
    from src.engine import SheetTemplate
    from src.engine.template_documents import read_template, template_file
    from src.generic import geometry
    from src.generic.fields import ZONE_MARGIN
    from src.generic.frame_check import LazyReference, print_support_1
    from src.generic.runner import build_tuning_config, straighten_checked

    if image_bgr is None or not isinstance(image_bgr, np.ndarray) or image_bgr.size == 0:
        raise AlignmentError("No image to use")
    folder = Path(template_dir)
    document = read_template(folder)
    page = [int(document["pageDimensions"][0]), int(document["pageDimensions"][1])]
    meta = document.get("crator") or {}
    uses_markers = any(p.get("name") == "CropOnMarkers" for p in document.get("preProcessors") or [])
    config = build_tuning_config(folder, document)
    with _ENGINE_LOCK:
        template = SheetTemplate(template_file(folder), config)
    color = to_bgr(image_bgr)
    gray = to_gray(color)
    if min(gray.shape[:2]) < 64:
        raise AlignmentError("The image is too small to use")
    # The current picture: what the frame check compares with, and what the new sheet is measured against.
    current = LazyReference(folder, folder)
    try:
        straightened, frame, detail = straighten_checked(
            template, gray, "reference sheet", uses_markers=uses_markers,
            legacy=meta.get("validation") == "legacy", page_dimensions=page, reference=current,
        )
    except DrawerError:
        raise
    except Exception as exc:
        raise AlignmentError(f"This template could not line up the sheet ({exc}).") from None
    if straightened is None:
        reason = f" ({detail})" if detail else ""
        raise AlignmentError(
            "This template could not line up the sheet" + reason + ". Use a scan of the same sheet design, "
            "upright, with its corner marks (or its page edges) clearly visible."
        )
    page_matrix = geometry.original_to_page(straightened.matrix, straightened.shape, page)
    page_to_original = geometry.invert(page_matrix)
    if page_to_original is None:
        raise AlignmentError("Lining up the sheet gave no usable result.")
    reference = geometry.aligned_page_image(color, page_to_original, page)
    full, rect = geometry.full_page_image(color, page_to_original, page, ZONE_MARGIN)
    ink = current.get()
    score = round(float(print_support_1(straightened.page, ink)), 3) if ink is not None else None
    return {
        "reference": reference,
        "full": full,
        "rect": [int(v) for v in rect],
        "pageDimensions": page,
        "frame": frame,
        "match": {"score": score, "level": match_level(score)},
    }
