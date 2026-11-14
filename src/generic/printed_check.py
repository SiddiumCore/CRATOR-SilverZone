"""Has a student written on the printed details of a sheet? (SilverZone; owner, 11 November 2026)

A handwriting zone can hold values that are printed on the sheet (``printed``): the student's name, class, section and
parent's name, each in its own box, which the offline reader reads (never AI). Students sometimes cross a printed
value out and write the right one beside, above or below it, in pen or pencil; a few sheets are not printed at all
and filled in by hand. Such a sheet gets 1 in the Correction column of the result files, for the team to check
(owner, 11 November 2026).

The offline reader's own flags cannot pick these sheets: bold print looks crossed out to it, a single letter reads
unclear, and on the owner's 4,411 sheets (EBDL002, EBDL004) every flag checked by eye was a false alarm. This
check looks at the ink instead:

* **pen or pencil**: grey (pencil) or coloured (blue, violet, green) strokes anywhere in the zone, away from the
  black print and not the sheet's red labels;
* **ink where nothing is printed**: dark strokes outside the value boxes and the print every sheet has (the
  template's own picture), or in a value's box after its printed text has ended, taller or thinner than its print,
  or a printed word struck through;
* **red ink on blank paper** (a teacher's red pen): red where the template's picture has no print at all, so the
  sheet's red labels never count (owner, 12 November 2026: "what if the teacher did some correction in red ink?").

Other zones inside the zone (a barcode, a serial number, a school's name) and areas left out (``ignore``) are not
looked at: their print changes from sheet to sheet.

Standard numpy / OpenCV only; the crop is the zone at one pixel per template unit (colour, as scanned).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

Rect = Sequence[float]

# Ink: the darkest channel below DARK_MAX is dark ink; grey from GREY_MIN to GREY_MAX with little colour is pencil.
DARK_MAX = 150
BLACK_MAX = 95  # print and black pen
GREY_MIN, GREY_MAX = 95, 190
GREY_SATURATION = 30
RED_EXCESS = 40  # red over green and blue: the sheet's own labels
PEN_SATURATION = 35
NEAR_PRINT = 2  # pixels around black print whose grey is the print's own edge, not pencil
# Small specks are not writing.
PEN_PIECE, PEN_TOTAL = 12, 20
DARK_PIECE, DARK_TOTAL = 25, 40
# The print every sheet has (the template's picture) is widened by this much: sheets sit a few pixels apart.
REFERENCE_GROW = 6
# Within a value's box, ink after a gap of this many pixels follows the printed text and is not part of it. Print's
# own words are at most 17 px apart on 99 % of the owner's 4,133 unmarked sheets (names; parents 14 px on 99.9 %);
# writing beside a name began 38 px after it (12 November 2026: 45 before).
GAP_AFTER_PRINT = 30
# The template's picture counts as print where it is darker than this (any colour): red ink elsewhere is writing.
PAPER_MIN = 200
# Words and lines of a value box: letters closer than WORD_GAP columns are one word, rows closer than LINE_GAP one line.
WORD_GAP, LINE_GAP = 8, 3
# A word taller than TALL_RATIO times the print's letters, or one whose strokes fill less than THIN_FILL of it, is
# handwriting (on the owner's sheets print is about 20 px tall and fills about half its rectangle; black-pen
# writing beside it 32-40 px and a quarter).
TALL_RATIO = 1.4
# Print's regular weight (a parent's name) fills 0.32-0.36 and a short initial ("S.") as little: only a wide word
# this thin is taken for handwriting.
THIN_FILL, THIN_MIN_WIDTH = 0.27, 60
# A printed word struck through: the stroke joins its letters, so the middle of the word (STRIKE_BAND of its height)
# has ink in every column for STRIKE_RUN times the print's height or more. Print's letters are a column or two apart:
# on the owner's 4,391 sheets its longest run was 1.8 times its height (a W, an M); struck words 2.3 to 8.9.
STRIKE_BAND = (0.3, 0.7)
STRIKE_RUN = 2.0
# A sheet's handwriting row says so when the check failed on it (its Correction is then blank: not checked).
CHECK_FAILED = "The printed details could not be checked on this sheet"


def _channels(image: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if image.ndim == 2:
        image = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    b, g, r = [channel.astype(np.int16) for channel in cv2.split(image[:, :, :3])]
    hi = np.maximum(np.maximum(r, g), b)
    lo = np.minimum(np.minimum(r, g), b)
    return b, g, r, hi - lo


def _pieces_total(mask: np.ndarray, smallest: int) -> int:
    """Pixels in connected pieces of ``smallest`` pixels or more."""
    if mask.size == 0 or min(mask.shape) == 0 or not mask.any():
        return 0
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(np.ascontiguousarray(mask, dtype=np.uint8), 8)
    areas = stats[1:, cv2.CC_STAT_AREA]
    return int(areas[areas >= smallest].sum())


def _box(rect: Rect, shape: Tuple[int, int]) -> Tuple[int, int, int, int]:
    """A rectangle ``[x, y, w, h]`` clipped to an image of ``shape`` (rows, columns): (x0, y0, x1, y1)."""
    x, y, w, h = [float(v) for v in rect]
    x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
    x1, y1 = min(shape[1], int(round(x + w))), min(shape[0], int(round(y + h)))
    return x0, y0, max(x0, x1), max(y0, y1)


def _without_ruling(ink: np.ndarray) -> np.ndarray:
    """``ink`` less long straight lines (a printed box's sides): they are not the value's text."""
    if ink.size == 0 or not ink.any():
        return ink
    rows, cols = ink.shape
    kept = ink.copy()
    count, labels, stats, _ = cv2.connectedComponentsWithStats(np.ascontiguousarray(ink, dtype=np.uint8), 8)
    for index in range(1, count):
        w, h = stats[index, cv2.CC_STAT_WIDTH], stats[index, cv2.CC_STAT_HEIGHT]
        if (h >= 0.7 * rows and w <= 6) or (w >= 0.7 * cols and h <= 6):
            kept[labels == index] = False
    return kept


def _runs(flags: np.ndarray, gap: int) -> List[Tuple[int, int]]:
    """(first, last) index of each run of True in ``flags``, runs closer than ``gap`` joined."""
    where = np.where(flags)[0]
    if where.size == 0:
        return []
    runs, start, previous = [], int(where[0]), int(where[0])
    for index in where[1:]:
        if index - previous >= gap:
            runs.append((start, previous))
            start = int(index)
        previous = int(index)
    runs.append((start, previous))
    return runs


def words(ink: np.ndarray) -> List[Tuple[int, int, int, int, float]]:
    """The words of a value box's ``ink`` (its printed box sides left out): ``(x0, x1, y0, y1, fill)`` for each,
    line by line (lines apart by LINE_GAP rows or more), words apart by WORD_GAP columns or more; ``fill``: the
    share of the word's rectangle that is ink (print is solid, handwriting thin)."""
    text = _without_ruling(ink)
    found = []
    for top, bottom in _runs(text.any(axis=1), LINE_GAP):
        line = text[top:bottom + 1]
        for left, right in _runs(line.any(axis=0), WORD_GAP):
            word = line[:, left:right + 1]
            rows = np.where(word.any(axis=1))[0]
            y0, y1 = top + int(rows[0]), top + int(rows[-1])
            area = (right - left + 1) * (y1 - y0 + 1)
            found.append((left, right, y0, y1, float(word.sum()) / area if area else 0.0))
    return found


def print_height(ink: np.ndarray) -> Optional[float]:
    """The height of a value's printed letters in ``ink`` (the template's picture of its box): the median height
    of its words; None without any."""
    heights = [y1 - y0 + 1 for _x0, _x1, y0, y1, _fill in words(ink) if y1 - y0 + 1 >= 6]
    return float(np.median(heights)) if heights else None


def struck_run(text: np.ndarray, x0: int, x1: int, y0: int, y1: int) -> int:
    """The longest run of columns of the word ``text[y0:y1 + 1, x0:x1 + 1]`` with ink in its middle band
    (STRIKE_BAND): a stroke across the word makes it as long as the word."""
    h = y1 - y0 + 1
    top, bottom = y0 + int(round(STRIKE_BAND[0] * h)), y0 + int(round(STRIKE_BAND[1] * h))
    runs = _runs(text[top:bottom + 1, x0:x1 + 1].any(axis=0), 2)
    return max((last - first + 1 for first, last in runs), default=0)


def not_print(ink: np.ndarray, printed_height: Optional[float] = None, gap: int = GAP_AFTER_PRINT) -> np.ndarray:
    """The part of a value box's ``ink`` that is not its printed text: a word much taller than the print
    (``printed_height``: from the template's picture; else the box's own shortest words), a thin word (handwriting:
    its strokes fill little of it), a word struck through (``struck_run``; measured against the print's height, else
    the box's usual word), and any word after a gap of ``gap`` columns or more on its line (the printed value runs
    from the left; its words are closer together)."""
    found = words(ink)
    out = np.zeros_like(ink, dtype=bool)
    if not found:
        return out
    tall = [y1 - y0 + 1 for _x0, _x1, y0, y1, _f in found if y1 - y0 + 1 >= 6]
    height = printed_height or (float(min(tall)) if tall else None)
    usual = printed_height or (float(np.median(tall)) if tall else None)
    text = _without_ruling(ink)
    previous_right: Dict[Tuple[int, int], int] = {}
    lines = _runs(text.any(axis=1), LINE_GAP)
    for x0, x1, y0, y1, fill in found:
        line = next(((top, bottom) for top, bottom in lines if top <= y0 <= bottom), (y0, y1))
        before = previous_right.get(line)
        previous_right[line] = x1
        h, w = y1 - y0 + 1, x1 - x0 + 1
        odd = False
        if before is not None and x0 - before > gap:
            odd = True
        elif height and h > TALL_RATIO * height + 2:
            odd = True
        elif w >= THIN_MIN_WIDTH and h >= 10 and fill < THIN_FILL:
            odd = True
        elif usual and h >= 6 and struck_run(text, x0, x1, y0, y1) >= STRIKE_RUN * usual:
            odd = True
        if odd:
            out[y0:y1 + 1, x0:x1 + 1] = text[y0:y1 + 1, x0:x1 + 1]
    return out


def template_part(reference: Optional[np.ndarray], shape: Tuple[int, int], value_rects: Sequence[Rect]) -> Optional[Dict[str, object]]:
    """What ``marks`` takes from the template's picture of a zone, the same for every sheet (ADR-059: computed once
    per zone instead of on every sheet): its print widened (``grown``), its blank paper (``paper``) and each value's
    printed letter height (``heights``, in ``value_rects`` order); None without a picture."""
    if reference is None or not reference.size:
        return None
    ref = reference if reference.ndim == 2 else cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
    if ref.shape != shape:
        ref = cv2.resize(ref, (shape[1], shape[0]), interpolation=cv2.INTER_AREA)
    printed = ref < DARK_MAX
    any_print = ref < PAPER_MIN
    if reference.ndim == 3:  # the template's own red labels are not print to keep
        rb, rg, rr, _ = _channels(reference if reference.shape[:2] == shape else cv2.resize(reference, (shape[1], shape[0])))
        ref_red = (rr - np.maximum(rg, rb)) > RED_EXCESS
        printed &= ~ref_red
        any_print = (np.maximum(np.maximum(rr, rg), rb) < PAPER_MIN) | ref_red
    grow = 2 * REFERENCE_GROW + 1
    kernel = np.ones((grow, grow), np.uint8)
    heights = []
    for rect in value_rects:
        x0, y0, x1, y1 = _box(rect, shape)
        heights.append(print_height(printed[y0:y1, x0:x1]))
    return {
        "grown": cv2.dilate(printed.astype(np.uint8), kernel) > 0,
        # Blank paper on every sheet: where the template's picture has no print of any colour, widened the same way.
        "paper": ~(cv2.dilate(any_print.astype(np.uint8), kernel) > 0),
        "heights": heights,
    }


def marks(
    crop: np.ndarray,
    value_rects: Sequence[Rect],
    ignore_rects: Sequence[Rect] = (),
    reference: Optional[np.ndarray] = None,
    prepared: Optional[Dict[str, object]] = None,
) -> Dict[str, object]:
    """Writing on a printed-details zone: ``{"pen": pixels, "dark": pixels, "marked": bool}``.

    ``crop``: the zone (colour, one pixel per template unit); ``value_rects``: the values' boxes and
    ``ignore_rects``: other zones (barcodes, other boxes) inside it, both relative to the crop; ``reference``:
    the same area of the template's own picture (grey or colour), whose print every sheet has. ``dark`` counts red
    ink on blank paper too. ``prepared``: ``template_part(reference, crop's shape, value_rects)`` made once by the
    caller (the reference is then not needed)."""
    b, g, r, saturation = _channels(crop)
    hi = np.maximum(np.maximum(r, g), b)
    red = (r - np.maximum(g, b)) > RED_EXCESS
    shape = hi.shape
    # Other zones and areas left out: their print changes from sheet to sheet (a school's name, whose thin strokes
    # scan grey like pencil; a barcode), so neither rule looks there.
    elsewhere = np.zeros(shape, dtype=bool)
    for rect in ignore_rects:
        x0, y0, x1, y1 = _box(rect, shape)
        elsewhere[y0:y1, x0:x1] = True
    black = (hi < BLACK_MAX) & (saturation < 40)
    near_print = cv2.dilate(black.astype(np.uint8), np.ones((2 * NEAR_PRINT + 1, 2 * NEAR_PRINT + 1), np.uint8)) > 0
    pencil = (hi >= GREY_MIN) & (hi < GREY_MAX) & (saturation < GREY_SATURATION) & ~near_print
    blue = ((b - r) > 30) & ((b - g) > 10) & (saturation > PEN_SATURATION) & ~red
    green = ((g - r) > 25) & ((g - b) > 10) & (saturation > PEN_SATURATION)
    pen = _pieces_total((pencil | blue | green) & ~elsewhere, PEN_PIECE)

    dark = (hi < DARK_MAX) & ~red
    expected = elsewhere.copy()
    for rect in value_rects:
        x0, y0, x1, y1 = _box(rect, shape)
        expected[y0:y1, x0:x1] = True
    part = prepared if prepared is not None else template_part(reference, shape, value_rects)
    paper = None
    if part is not None:
        expected |= part["grown"]
        paper = part["paper"]
    outside = dark & ~expected
    if paper is not None:
        # Red ink on blank paper is writing (a teacher's red pen), counted like dark ink; the sheet's red labels are
        # print, and so are a few pixels of a label the template's picture lacks (owner, 12 November 2026). Without
        # the template's picture the labels cannot be told from writing: red is not looked at.
        outside |= red & paper & ~elsewhere
    # In a value's box too, other zones and areas left out are not looked at (a value box drawn inside one, as the
    # owner's printed paper type: a speck beside its print made the print "after a gap"; 12 November 2026).
    looked = dark & ~elsewhere
    for k, rect in enumerate(value_rects):
        x0, y0, x1, y1 = _box(rect, shape)
        height = part["heights"][k] if part is not None else None
        outside[y0:y1, x0:x1] |= not_print(looked[y0:y1, x0:x1], height)
    written = _pieces_total(outside, DARK_PIECE)
    return {"pen": pen, "dark": written, "marked": pen >= PEN_TOTAL or written >= DARK_TOTAL}


# ----------------------------------------------------------------------------------- a printed label left out

_LABEL_START = re.compile(r"^\s*([^\s:;.,]{2,12})\s*[:;.,]\s*")


def without_label(value: str, label: str) -> str:
    """``value`` without the printed ``label`` it may start with ("Parent: TRIDEV MALKANI" -> "TRIDEV MALKANI"),
    as the offline reader reads it: the label's word may come back slightly wrong ("Paent:", "PaIt.")."""
    text = str(value or "").strip()
    word = re.sub(r"[\s:;.,]+$", "", str(label or "")).strip()
    if not text or not word:
        return text
    match = _LABEL_START.match(text)
    if match and SequenceMatcher(None, match.group(1).lower(), word.lower()).ratio() >= 0.6:
        return text[match.end():].strip()
    if text.lower().startswith(word.lower()):
        return text[len(word):].lstrip(" :;.,").strip()
    return text


def clean_printed(value: str, label: str = "") -> str:
    """A printed value as read offline: its label left out, no stray punctuation at the start."""
    text = without_label(value, label) if label else str(value or "").strip()
    return text.lstrip(" :;,.'\"-_|").strip()


def page_crop(image: np.ndarray, page_to_original: np.ndarray, rect: Rect) -> np.ndarray:
    """The template rectangle ``rect`` of a scan (``page_to_original``: template page -> scan) at one pixel per
    template unit, the size the check's limits were measured at; white outside the scan."""
    x, y, w, h = [float(v) for v in rect]
    width, height = max(2, int(round(w))), max(2, int(round(h)))
    shift = np.array([[w / width, 0.0, x], [0.0, h / height, y], [0.0, 0.0, 1.0]], dtype=np.float64)
    white = (255, 255, 255) if image.ndim == 3 else 255
    return cv2.warpPerspective(image, np.asarray(page_to_original, dtype=np.float64) @ shift, (width, height),
                               flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=white)


def value_rects_in(zone: Dict, origin: Tuple[float, float]) -> List[List[float]]:
    """The zone's value boxes relative to ``origin`` (the zone's top left)."""
    ox, oy = origin
    return [[output["rect"][0] - ox, output["rect"][1] - oy, output["rect"][2], output["rect"][3]]
            for output in zone.get("outputs") or [] if output.get("rect")]
