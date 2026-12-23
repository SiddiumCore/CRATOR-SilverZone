"""A sheet printed on another form becomes an error sheet instead of being read with wrong answers (owner, 22 December
2026).

Forms of one family carry the same corner marks, so a sheet of another form straightens well and its frame is square.
The frame check (``frame_check.check_frame``) compares the print only when the frame is far from square, so such a
sheet was read where the template has its bubbles and the page has other print, and its answers were exported. The
owner's 22 batches (23,651 sheets) held one: DBDL0050217.

``check_form`` looks only at a page that the upside-down test (``orientation.settle``) called "not clear"
(``sheet.orient``): the print of the template's picture lies on the page's ink hardly better than it does turned upside
down. That is worked out for every sheet already, so a usual sheet costs nothing more. A faint, half covered or heavily
written page of the right form can be "not clear" too, so the page is then asked for the template's bubbles: the median
picture of one bubble box over every bubble of the template (``median_box``), beside the same from the template's
picture. A median is not moved by the marked bubbles, by handwriting or by a stain. The sheet is an error only when

* the page has print of its own, about as much as the picture (``PRINT_ENOUGH``; less is a faint copy),
* something is printed in the places of the bubbles (``BOX_SHOWS``, ``MEDIAN_SHOWS``; nothing there is a pale scan or a
  blank area), and
* it does not look like the template's bubbles (``BUBBLES_ALIKE``).

It then takes the frame check's "flag" way: status error, its answers kept in the record and left blank in the result
files, the scan with the error sheets. A new edition of the form with another heading or colour keeps its bubbles and
is read as before. Nothing is said without good evidence: a template with no corner marker step, no usable picture or
hardly any bubbles, or whose picture does not itself show the template's bubbles (``PICTURE_ALIKE``: a wrong picture
would make a whole batch errors).

Not found this way: a form that differs from the template only in where one block of answers is printed, or by a few
pixels (its print is as like the picture as a folded sheet's), and a form that is blank where the template has bubbles.
"""

from __future__ import annotations

from typing import Any, NamedTuple, Optional, Tuple

import cv2
import numpy as np

from src.generic import orientation

CELL = 20  # one bubble box is looked at with CELL x CELL points
COARSE = 5  # what a single box shows is judged in COARSE x COARSE parts: the grain of a scan averages out
WIDEN = 0.15  # the box is taken this much of its size wider on each side, so the bubble's outline is inside
SHIFT = 2  # points: the bubbles may sit this far off, about an eighth of a bubble (they are still read properly)
SMOOTH_FROM = 900  # an image at least this wide is averaged 3 x 3 first (finer than the points)
MIN_BUBBLES = 20  # a median over fewer boxes says too little

# The limits, measured on 22 December 2026.
# Right sheets: the 23,651 sheets of the owner's 22 batches and about 9,000 readings of other forms with their own
# templates. The upside-down test is clear on every one that is read, but DBDL0050217 (print 0.85, a box shows 10.9,
# alike 0.29), so nothing more is asked of the others. Of 28,120 damaged copies of 740 of them (faint, dark, blurred,
# over-exposed, grainy, black and white, covered, folded, skewed, drawn over) 18,239 are still read as before: 1,063 of
# those are asked, and none becomes an error. 255 copies whose answers the damage changed do.
# Other forms: 3,319 readings of real sheets with the template of another form (2,238 with the owner's template, 1,081 of
# his sheets with the other form's). All are asked, 3,297 become errors; the other 22 show too little in those places.
# More pairs, 23 December 2026 (a sample of 25 folders under eight wrong templates, 6,451 readings): 5,878 become errors,
# 83 to 100 % by template. 563 show too little there and 10 line up well enough by chance; both are read as before. No
# limit tells those from a pale black-and-white copy of the right form; the look before a run (form_look.py) warns.
PRINT_ENOUGH = 0.5  # the page's ink / the picture's: other forms at least 0.585
BOX_SHOWS = 2.5  # contrast in a single box, grey levels: pale sheets of the right form (bubbles vanished) at most 1.72
MEDIAN_SHOWS = 1.0  # the same of the median box: those pale sheets at most 0.75
BUBBLES_ALIKE = 0.50  # other forms at most 0.475; right sheets whose boxes show anything at least 0.88
PICTURE_ALIKE = 0.90  # two halves of the picture's own bubbles: right pictures at least 0.96, wrong ones at most 0.81
BLANK = 0.5  # a median box with less contrast than this (grey levels) is alike to nothing

OTHER_FORM_DETAIL = ("the print on this sheet does not match the template, so it is probably another form and the answers "
                     "read from it are wrong; type them from the scan, or process the sheet with its own form's template")


class Bubbles(NamedTuple):
    """A template's bubble boxes (x, y, w, h in template pixels), its page size, and the picture's median box."""

    boxes: np.ndarray
    page: Tuple[int, int]
    cell: np.ndarray


def median_box(image: np.ndarray, boxes: np.ndarray, page: Tuple[int, int]) -> Tuple[np.ndarray, float]:
    """The median picture (CELL x CELL) of ``boxes`` on ``image``, which shows the whole template page at any size, and
    how much a single box shows: the contrast inside a box (grey levels, in COARSE x COARSE parts), median over them."""
    height, width = image.shape[:2]
    if width >= SMOOTH_FROM:
        image = cv2.blur(image, (3, 3))
    steps = (np.arange(CELL) + 0.5) / CELL
    across = (boxes[:, 0:1] + boxes[:, 2:3] * steps[None]) * (width / page[0]) - 0.5
    down = (boxes[:, 1:2] + boxes[:, 3:4] * steps[None]) * (height / page[1]) - 0.5
    parts = []
    for start in range(0, len(boxes), 1600):  # one tall strip of boxes; cv2.remap takes at most 32,767 rows
        x, y = across[start:start + 1600], down[start:start + 1600]
        rows = len(x) * CELL
        map_x = np.repeat(x[:, None, :], CELL, axis=1).reshape(rows, CELL).astype(np.float32)
        map_y = np.repeat(y[:, :, None], CELL, axis=2).reshape(rows, CELL).astype(np.float32)
        parts.append(cv2.remap(image, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    seen = np.concatenate(parts).reshape(len(boxes), CELL, CELL)
    size = CELL // COARSE
    coarse = seen.astype(np.float32).reshape(len(boxes), COARSE, size, COARSE, size).mean(axis=(2, 4))
    return np.median(seen, axis=0).astype(np.float32), float(np.median(coarse.std(axis=(1, 2))))


def likeness(first: np.ndarray, second: np.ndarray, shift: int = 0) -> float:
    """How alike two median boxes are: 1 the same, 0 nothing in common (or one is blank). Brightness and contrast do not
    count; the best of the places up to ``shift`` points away each way is taken."""
    if min(float(first.std()), float(second.std())) < BLANK:
        return 0.0
    best = 0.0
    for down in range(-shift, shift + 1):
        for across in range(-shift, shift + 1):
            one = first[max(0, down):CELL + min(0, down), max(0, across):CELL + min(0, across)]
            two = second[max(0, -down):CELL + min(0, -down), max(0, -across):CELL + min(0, -across)]
            one, two = one - one.mean(), two - two.mean()
            power = float((one * one).sum() * (two * two).sum())
            if power > 1e-6:
                best = max(best, float((one * two).sum()) / power ** 0.5)
    return best


def prepare(picture: Optional[np.ndarray], template: Any) -> Optional[Bubbles]:
    """The template's bubbles as its (grey) picture shows them; None when it cannot say where they are.

    The picture must show the same box for two halves of the template's fields (every other field): a picture of
    another form, or one that is not laid on the template, shows a different mixture of print for each."""
    if picture is None or picture.size == 0:
        return None
    boxes, half = [], []
    fields = 0
    for block in template.blocks:
        width, height = block.bubble_size
        for row in block.rows:
            for bubble in row:
                boxes.append((bubble.x - WIDEN * width, bubble.y - WIDEN * height,
                              (1 + 2 * WIDEN) * width, (1 + 2 * WIDEN) * height))
                half.append(fields % 2)
            fields += 1
    if len(boxes) < MIN_BUBBLES or fields < 2:
        return None
    places, side = np.asarray(boxes, dtype=np.float64), np.asarray(half)
    page = (int(template.page_size[0]), int(template.page_size[1]))
    if likeness(*(median_box(picture, places[side == which], page)[0] for which in (0, 1))) < PICTURE_ALIKE:
        return None
    return Bubbles(places, page, median_box(picture, places, page)[0])


def check_form(sheet: Any, reference: Any, template: Any) -> Tuple[str, str]:
    """``("ok" or "flag", detail)`` for a sheet whose marker frame passed the frame check (``frame_check``).

    ``reference``: the reader's ``LazyReference``, which keeps the picture's bubbles once they are needed."""
    prepared = reference.orientation() if sheet.orient is not None else None
    if prepared is None:
        return "ok", ""
    edge = orientation.BORDER
    own = np.count_nonzero(orientation.ink(sheet.page)[edge:-edge, edge:-edge])
    if own < PRINT_ENOUGH * len(prepared[0]):
        return "ok", ""
    bubbles = reference.bubbles(template)
    if bubbles is None:
        return "ok", ""
    box, shows = median_box(sheet.page, bubbles.boxes, bubbles.page)
    if shows < BOX_SHOWS and float(box.std()) < MEDIAN_SHOWS:
        return "ok", ""
    if likeness(box, bubbles.cell, SHIFT) >= BUBBLES_ALIKE:
        return "ok", ""
    return "flag", OTHER_FORM_DETAIL
