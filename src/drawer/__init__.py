"""CRATOR template drawer: vision backend.

Turn an uploaded answer sheet into an aligned reference page and turn rough
user rectangles into exact, engine-compatible bubble grids and zones.

    from src.drawer import load_document, align_document, propose_field
"""

from src.drawer._imaging import DrawerError
from src.drawer.align import AlignmentError, align_document
from src.drawer.bubbles import (
    NoBubblesFound,
    autodetect_page,
    detect_bubbles,
    fit_grid,
    propose_field,
    snap_zone,
)
from src.drawer.documents import DocumentError, load_document
from src.drawer.markers import find_corner_markers, marker_from_rect, sheet_to_marker_ratio, synthetic_marker

__all__ = [
    "AlignmentError",
    "DocumentError",
    "DrawerError",
    "NoBubblesFound",
    "align_document",
    "autodetect_page",
    "detect_bubbles",
    "find_corner_markers",
    "fit_grid",
    "load_document",
    "marker_from_rect",
    "propose_field",
    "sheet_to_marker_ratio",
    "snap_zone",
    "synthetic_marker",
]
