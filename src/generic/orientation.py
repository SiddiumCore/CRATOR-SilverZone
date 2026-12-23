"""Sheets scanned upside down (turned 180 degrees) are read as if scanned upright (ADR-063).

A template's corner markers are usually the same in every corner (concentric rings), so a sheet scanned upside down
straightens as well as an upright one, onto a page that is upside down; its bubbles, codes and boxes are then read in
the wrong places. Measured before this change (22 November 2026, 300 of the owner's sheets turned 180 degrees): every
one read, none refused, every answer and every barcode wrong.

After the marker frame is found (``runner.straighten_checked``), the straightened page is compared with the template's
picture (``reference.jpg``) as it is and turned: the share of the picture's print (ink) that lies within one pixel of
the page's ink (``scores``, the frame check's idea, at ``SIDE`` x ``SIDE``). A page whose print clearly lines up
turned (``clearly``) is the scan of a sheet turned 180 degrees: the scan itself is turned and straightened again, and
it is kept only when that page clearly lines up upright. So the sheet is read from exactly the pixels an upright
scan would give, and the turn is folded into the scan -> page matrix (``fold``): every later cut from the scan file
(handwriting, the printed check, Results, the AI batch, Evaluate) comes out upright, cut from the same pixels. The
scan file is never changed. A page neither clearly upright nor clearly turned is read as scanned, as before
(``orient`` scores kept in the sheet's record); a template without a usable picture is not tested at all. A frame the
checks refuse is tried turned when its page lines up better turned (``settle``).

"Not clear" is also the first sign of a sheet printed on another form: only such a page is asked for the template's
bubbles (``form_check``), so TURN_MARGIN and TURN_FLOOR decide which sheets that check looks at.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Sequence, Tuple

import cv2
import numpy as np

SIDE = 192  # page and picture are compared at SIDE x SIDE pixels
SIGMA = 2.5  # blur that the ink is measured against
INK = 12  # a pixel this much darker than its blurred surroundings is ink
BORDER = 4  # the picture's own edge is left out (as frame_check.prepare_reference)
MIN_PRINT = 200  # a picture with less print than this cannot tell the two ways apart: no test

# The rule. Measured on 22 November 2026 on every sheet of the owner's batches MBDL001, EBDL002 and EBDL004 (7,138
# sheets, one sheet design, his template "Final_Template"), each as scanned, turned 180 degrees losslessly and turned
# and saved again as JPEG at the scanner's quality: 21,349 straightened pages (21 sheets straighten neither way).
# The right way scored at least 0.502 (0.1 %: 0.528), the wrong way at most 0.365 (99.9 %: 0.333), and the right way
# beat the wrong way by at least 0.259 (median 0.524) on every page. Another sheet design read with that template
# (EBSR002, 150 sheets) scored 0.03 to 0.09 apart: "not clear", never turned. The built-in designer and olympiad
# pictures differ from themselves turned by 0.42 to 0.83. A sheet is turned only when the turned way wins by
# TURN_MARGIN and reaches TURN_FLOOR, and then again after it is turned (the upright way, on the new page): an upright
# sheet would have to beat everything measured by 0.41 twice. Rules from 0.05 / 0.30 to 0.20 / 0.45 made no wrong
# decision on those pages either.
TURN_MARGIN = 0.15
TURN_FLOOR = 0.40

_CROSS = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))

Prepared = Tuple[np.ndarray, np.ndarray]  # flat indices of the picture's print, as it is and turned


def ink(image: np.ndarray) -> np.ndarray:
    """Where the ink is, at SIDE x SIDE: averaged down by 3 (OpenCV's fast whole-factor path), then resized."""
    third = cv2.resize(image, None, fx=1 / 3, fy=1 / 3, interpolation=cv2.INTER_AREA)
    small = cv2.resize(third, (SIDE, SIDE), interpolation=cv2.INTER_LINEAR)
    return cv2.GaussianBlur(small.astype(np.float32), (0, 0), SIGMA) - small > INK


def prepare(picture: Optional[np.ndarray]) -> Optional[Prepared]:
    """The template picture's print (grey picture), as it is and turned; None when there is too little to compare."""
    if picture is None or picture.size == 0 or min(picture.shape[:2]) < 3 * SIDE // 4:
        return None
    mask = ink(picture)
    mask[:BORDER] = False
    mask[-BORDER:] = False
    mask[:, :BORDER] = False
    mask[:, -BORDER:] = False
    if np.count_nonzero(mask) < MIN_PRINT:
        return None
    return np.flatnonzero(mask), np.flatnonzero(np.ascontiguousarray(mask[::-1, ::-1]))


def scores(page: np.ndarray, prepared: Prepared) -> Tuple[float, float]:
    """``(upright, turned)``: the share of the picture's print within one pixel of the page's ink, the picture as it
    is and turned 180 degrees (a 3x3 cross dilation is "within one pixel" of the frame check's distance)."""
    near = (cv2.dilate(ink(page).view(np.uint8), _CROSS) > 0).ravel()
    upright, turned = prepared
    return np.count_nonzero(near[upright]) / len(upright), np.count_nonzero(near[turned]) / len(turned)


def clearly(right: float, wrong: float) -> bool:
    """``right`` wins clearly over ``wrong`` (``TURN_MARGIN``, ``TURN_FLOOR``)."""
    return right - wrong >= TURN_MARGIN and right >= TURN_FLOOR


def turn_matrix(width: int, height: int) -> np.ndarray:
    """Scan pixel (x, y) -> the same pixel of the scan turned 180 degrees (``cv2.rotate(ROTATE_180)``); its own inverse."""
    return np.array([[-1.0, 0.0, width - 1.0], [0.0, -1.0, height - 1.0], [0.0, 0.0, 1.0]], dtype=np.float64)


def fold(sheet: Any, width: int, height: int) -> Any:
    """A sheet straightened from the turned scan, made a sheet of the scan as it is: its matrix (scan -> page) and its
    marker centres take the turn; its page stays the upright page. Cuts made from the scan file with its page -> scan
    matrix are the pixels the turned scan gives (measured identical)."""
    turn = turn_matrix(width, height)
    sheet.matrix = np.asarray(sheet.matrix, dtype=np.float64) @ turn
    if sheet.marker_centres_original is not None:
        points = np.asarray(sheet.marker_centres_original, dtype=np.float64).reshape(-1, 2)
        sheet.marker_centres_original = (points * -1.0 + [width - 1.0, height - 1.0]).tolist()
    sheet.turned = True
    return sheet


def rounded(values: Sequence[float]) -> list:
    return [round(float(value), 3) for value in values]


def settle(found: Tuple[Any, str, str], image: np.ndarray, again: Callable[[np.ndarray], Tuple[Any, str, str]],
           prepared: Optional[Prepared], refused: Any = None) -> Tuple[Any, str, str]:
    """``found`` (sheet or None, frame action, detail) as straightened from ``image``; ``again(turned image)`` straightens
    the turned scan the same way; ``refused``: the frame found first when ``found`` has no sheet (refused by the checks).
    Returns what to read: ``found`` itself (upright, not clear, nothing found, or no picture), or the turned scan's,
    folded (``sheet.turned``), which is kept only when its page clearly lines up upright.

    A straightened page that is clearly upside down is straightened again from the turned scan. A refused frame is
    tried turned when its page lines up better turned than upright, however little: the frame check refuses an
    upside-down sheet whose frame is far from square (its print does not line up upright), and turned the same frame
    may pass (the owner's EBDL0040098 turned: 0.30 against 0.27). A batch read with a template that does not fit it
    (its pages no closer turned) is still searched once a sheet. A page that is not clear keeps its scores
    (``sheet.orient``)."""
    sheet = found[0]
    page = sheet.page if sheet is not None else getattr(refused, "page", None)
    if prepared is None or page is None:
        return found
    upright, turned = scores(page, prepared)
    if sheet is None:
        if turned <= upright:
            return found
    elif not clearly(turned, upright):
        if not clearly(upright, turned):
            sheet.orient = rounded((upright, turned))
        return found
    height, width = image.shape[:2]
    second = again(cv2.rotate(image, cv2.ROTATE_180))
    if second[0] is not None:
        upright2, turned2 = scores(second[0].page, prepared)
        if clearly(upright2, turned2):
            return (fold(second[0], width, height),) + tuple(second[1:])
    if sheet is not None:
        sheet.orient = rounded((upright, turned))
    return found
