"""Offline free-text handwriting reader (PP-OCR text-line recogniser on onnxruntime).

Runs in its OWN process (like the Gemini extractor), never inside the bubble
workers: one text line costs ~10-25 ms on one core, i.e. far more than a whole
OMR sheet. The caller hands over gray crops of handwriting zones (cut from the
original scan) plus a charset per crop and gets text back.

Pipeline per crop:
    locate printed box / underline / guide lines (ignored as ink), drop border
    fragments and dust, blank test
      -> tight crop to the handwriting (borders far from it are cropped away),
         split stacked lines (read top to bottom, joined with a space)
      -> resize to 48 px height, normalise like PaddleOCR, pad, batch by width
      -> CTC decoding restricted to the field's charset (look-alike classes are
         merged, e.g. "O" counts as "0" in a digits field)
      -> field post-fixes (e-mail domain repair, digit cleanup)

Model: the official PaddlePaddle ONNX export of PP-OCRv6_small_rec (Apache-2.0),
stored with its character dictionary in ``models/ppocr/`` (see MODELS.md).
Use one ``LocalTextReader`` per process (one onnxruntime session, 1 thread);
scale with a process pool.
"""

from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.generic.name_hint import HINTED_CHARSET, HintedOutputs, keeps_doubts, letter_doubts, row_doubts

MODEL_NAME = "PP-OCRv6_small_rec"  # overridden by CRATOR_HW_MODEL
LOW_CONFIDENCE = 0.90
# Characters left out of a field's confidence: whether there is a gap between
# words (or a dot after an initial) says nothing about whether the letters were
# read. On a 1,289-sheet EBSR batch, 59 of 88 "unclear" names were flagged only
# for such a character while every letter scored 0.94 or more; the 29 left are
# misreads, shifted or crossed-out names.
SEPARATORS = {"name": frozenset(" .'-,"), "text": frozenset(" .'-,")}
_SPACE_ONLY = frozenset(" ")
# An empty printed box in a zone drawn taller than it (empty_box): the ink it may hold, in page
# pixels. Owner's MBDL001 batch, 1 November 2026, 9,650 boxes with such a box (box_interior_ink):
# two in three blank boxes hold no more (dust); every box with writing or a stray pen mark more,
# the least a single 17-pixel stroke (hence the speck limit as well as the total).
EMPTY_BOX_INK = 20
EMPTY_BOX_SPECK = 10
# A faint scanner streak inside an empty printed box (box_interior_ink): a piece at most STREAK_WIDTH page px
# wide and at least 3 times as tall, whose column is also at least STREAK_DARKER grey levels darker than the
# paper beside it above and below the box (a streak runs down the whole page; a written "1" stands on clean
# paper). Owner's MBDL001, 8 November 2026: such streaks, broken into pieces of 13-25 px by the threshold,
# left 684 blank e-mail and WhatsApp boxes "unclear" (all 684 looked at: none holds writing).
STREAK_WIDTH = 2
STREAK_DARKER = 4.0
# A lone dash (lone_dash): lower than this share of the box, at least this many page px long, at most this steep,
# its middle at most this share of its length off a straight line. A dash means "none": read as "-", without a flag.
DASH_HEIGHT = 0.45
DASH_LENGTH = 8
DASH_CLEAR = 5  # page px between a dash and a printed box's top or bottom line
DASH_SLOPE = 0.5
DASH_RISE = 0.25
DASH = "-"
REC_HEIGHT = 48
MIN_WIDTH = 160
MAX_WIDTH = 1600
# A batch read without some of its lines (ADR-061) moves the others' outputs by at most 8.5e-6 (measured on 300
# production batches); a line within SKIP_EPS of a decision has its batch read again whole, as production reads it.
SKIP_EPS = 1e-3

# Cross-out detector thresholds, calibrated on the owner's 43-batch external
# transcription set (see tests/test_ai_unsure.py).  Keep these explicit: this
# is a deterministic review flag, not another learned model.
CROSS_LINE_WIDTH = 0.995      # a nearly straight stroke across the writing
CROSS_LINE_WEIGHTED = 0.98    # discounts strokes away from its middle band
CROSS_DENSE_SHORT = 0.91      # densest 25% x 45% patch of a short value
CROSS_DENSE_MEDIUM = 0.83
CROSS_DENSE_LONG = 0.72

_LOWER = "abcdefghijklmnopqrstuvwxyz"
_UPPER = _LOWER.upper()
_DIGITS = "0123456789"
CHARSETS = ("text", "name", "digits", "mobile", "email", "alnum", HINTED_CHARSET)  # "mobile" is read as "digits" (its form is checked: value_checks)
# HINTED_CHARSET: an e-mail value that takes a hint (src/generic/name_hint.py, ADR-062), read as "email" and keeping its
# lines' doubtful letters; the template never names it (fields.LOCAL_TEXT_CHARSETS), the reader gives it to such values.

# Look-alikes folded into an allowed class (probability mass is summed).
_DIGIT_ALIASES = {
    "0": "OoDQ", "1": "Il|i!", "2": "Zz", "5": "Ss$", "6": "bG", "7": "T", "8": "B", "9": "gq",
}
KNOWN_DOMAINS = (
    "gmail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "hotmail.com", "outlook.com", "live.com",
    "rediffmail.com", "icloud.com", "protonmail.com", "aol.com", "msn.com", "ymail.com", "zoho.com",
)


def default_model_dir() -> Path:
    from src.generic.model_assets import models_root
    from src.runtime_paths import is_packaged

    if is_packaged():
        return models_root() / "ppocr"
    override = os.environ.get("CRATOR_HW_MODEL_DIR")
    if override:
        return Path(override)
    here = Path(__file__).resolve().parent / "models" / "ppocr"
    if here.is_dir():
        return here
    import sys

    frozen = getattr(sys, "_MEIPASS", None)
    if frozen and (Path(frozen) / "src" / "generic" / "models" / "ppocr").is_dir():
        return Path(frozen) / "src" / "generic" / "models" / "ppocr"
    return here


def _model_paths(model_dir: Optional[os.PathLike] = None) -> Tuple[Path, Path]:
    folder = Path(model_dir) if model_dir else default_model_dir()
    name = os.environ.get("CRATOR_HW_MODEL", MODEL_NAME)
    from src.runtime_paths import is_packaged

    if is_packaged():
        name = MODEL_NAME
    return folder / f"{name}.onnx", folder / f"{name}.dict.txt"


def available(model_dir: Optional[os.PathLike] = None) -> bool:
    """True when onnxruntime imports and the model + dictionary are present."""
    try:
        import onnxruntime  # noqa: F401
    except Exception:
        return False
    onnx_path, dict_path = _model_paths(model_dir)
    from src.generic.model_assets import model_present

    return model_present(onnx_path) and dict_path.is_file()


# ---------------------------------------------------------------------------
# Crop cleaning
# ---------------------------------------------------------------------------


def _levels(gray: np.ndarray) -> Tuple[float, float]:
    sample = gray[::2, ::2] if gray.size > 20000 else gray
    cum = np.cumsum(np.bincount(sample.ravel(), minlength=256))
    total = int(cum[-1])
    paper = float(np.searchsorted(cum, max(1, int(0.85 * total))))
    dark = float(np.searchsorted(cum, max(1, int(0.005 * total))))
    return paper, dark


def _box_sides(sens: np.ndarray, hl: np.ndarray) -> np.ndarray:
    """Upright sides of a printed box that is shorter than the zone.

    A zone drawn taller than its printed box, to take in the tails of g and y
    (owner, 1 November 2026), holds the box's sides only between the box's top
    and bottom lines: too short for the 85 %-of-the-zone test below, so a blank
    box read as "ink, no text" and was flagged unclear. The box: two horizontal
    lines that each run over 80 % of the zone's width and start and end at the
    same places (a handwritten bar, as in a written "III", does not). Its sides:
    a straight upright run over 85 % of the way from the one line to the other
    at either end of them, nowhere else.
    """
    width = sens.shape[1]
    sides = np.zeros_like(sens)
    rows = np.flatnonzero(hl.any(axis=1))
    if rows.size < 2:
        return sides
    breaks = np.flatnonzero(np.diff(rows) > 2)
    lines = []
    for first, last in zip(np.concatenate(([rows[0]], rows[breaks + 1])), np.concatenate((rows[breaks], [rows[-1]]))):
        cols = np.flatnonzero(hl[first:last + 1].any(axis=0))
        if cols[-1] - cols[0] + 1 >= 0.8 * width:
            lines.append((int(first), int(last), int(cols[0]), int(cols[-1])))
    reach = max(6, int(0.02 * width))
    for (top, _, left_a, right_a), (_, bottom, left_b, right_b) in zip(lines, lines[1:]):
        span = bottom - top + 1
        if span < 12 or abs(left_a - left_b) > reach or abs(right_a - right_b) > reach:
            continue  # a double rule, or two lines that are not one box's top and bottom
        ends = np.zeros(width, bool)
        ends[max(0, min(left_a, left_b) - 4):max(left_a, left_b) + 5] = True
        ends[max(0, min(right_a, right_b) - 4):max(right_a, right_b) + 5] = True
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(10, int(0.85 * span))))
        # Rows outside the band count as paper: a stroke standing on the bottom line must itself
        # reach 85 % of the way up (the default border would count them as ink).
        run = cv2.morphologyEx(sens[top:bottom + 1], cv2.MORPH_OPEN, kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
        run[:, ~ends] = 0
        sides[top:bottom + 1] |= run
    return sides


def empty_box(gray: np.ndarray, scale: float = 1.0) -> bool:
    """A zone drawn taller than its printed box, the box itself empty: at most EMPTY_BOX_INK page
    pixels of ink inside it, none in a speck above EMPTY_BOX_SPECK (the caller has read no text)."""
    inner = box_interior_ink(gray, scale)
    area = max(0.1, float(scale)) ** 2
    return inner is not None and inner["total"] <= EMPTY_BOX_INK * area and inner["largest"] <= EMPTY_BOX_SPECK * area


def _streak_piece(gray: np.ndarray, outside: np.ndarray, left: int, width: int, height: int, thin: int) -> bool:
    """A thin upright piece of ink in a box is a scanner streak when its column is darker than the paper
    beside it outside the box too (``outside``: the zone's rows above and below the printed box)."""
    if width > thin or height < 3 * width or outside.shape[0] < 6:
        return False
    W = gray.shape[1]
    lo, hi = max(0, left - 1), min(W, left + width + 1)
    column = float(np.median(outside[:, lo:hi].min(axis=1)))  # its darkest column, row by row
    beside = outside[:, max(0, lo - 12):max(0, lo - 4)] if lo >= 8 else outside[:, min(W, hi + 4):min(W, hi + 12)]
    if beside.size == 0:
        return False
    return float(np.median(beside)) - column >= STREAK_DARKER


def box_interior_ink(gray: np.ndarray, scale: float = 1.0) -> Optional[Dict[str, int]]:
    """Ink inside a printed box shorter than the zone: ``{"total", "largest"}`` in pixels, or None
    when the zone shows no such box. Measured finer than the reader's own threshold (which dark
    printed lines push down), so faint pencil the reader cannot read still counts; the printed
    lines, their halo and scanner streaks are left out (full-height ones, and thin upright pieces
    whose column is darker outside the box too: ``_streak_piece``). ``scale``: crop pixels per page
    pixel."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape[:2]
    if H < 8 or W < 8:
        return None
    paper, dark = _levels(gray)
    contrast = paper - dark
    if contrast < 40:
        return None
    sens = (gray < paper - max(20.0, 0.25 * contrast)).astype(np.uint8)
    hl = cv2.morphologyEx(sens, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, int(0.5 * W)), 1)))
    vl = cv2.morphologyEx(sens, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, int(0.85 * H)))))
    sides = _box_sides(sens, hl)
    if not sides.any():
        return None
    rows = np.flatnonzero(sides.any(axis=1))
    cols = np.flatnonzero(sides.any(axis=0))
    left, right = cols[cols < W // 2], cols[cols >= W // 2]
    x0 = int(left.max()) + 1 if left.size else 0
    x1 = int(right.min()) if right.size else W
    fine = (gray < paper - max(15.0, 0.15 * contrast)).astype(np.uint8)
    streaks = cv2.morphologyEx(fine, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, int(0.85 * H)))))
    printed = cv2.dilate(hl | vl | sides | streaks, np.ones((5, 5), np.uint8))
    top, bottom = int(rows[0]), int(rows[-1]) + 1
    inside = (fine & (1 - printed))[top:bottom, x0:x1]
    if inside.size == 0:
        return {"total": 0, "largest": 0}
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(inside, connectivity=8)
    outside = np.concatenate([gray[:max(0, top - 2)], gray[bottom + 2:]], axis=0).astype(np.float32)
    thin = max(1, int(round(STREAK_WIDTH * max(0.1, float(scale)))))
    areas = [
        int(area) for x, _y, w, h, area in stats[1:count]
        if not _streak_piece(gray, outside, x0 + int(x), int(w), int(h), thin)
    ]
    return {"total": int(sum(areas)), "largest": max(areas) if areas else 0}


def _nothing_else(gray: np.ndarray, piece: np.ndarray, found: Dict[str, Any], sides: np.ndarray, top: int, bottom: int, size: float) -> bool:
    """No ink in the box but ``piece``: at the finer threshold (as ``box_interior_ink``), printed lines,
    their halo, scanner streaks and the piece itself left out, at most an empty box's dust remains."""
    H = found["height"]
    paper, dark = _levels(gray)
    contrast = paper - dark
    fine = (gray < paper - max(15.0, 0.15 * contrast)).astype(np.uint8)
    W = found["width"]
    lines = cv2.morphologyEx(fine, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, int(0.5 * W)), 1)))
    # Scanner streaks and printed rules cross the whole zone; a written 1 standing from a small box's top
    # line to its bottom line does not, and is writing (a class box "10" is not a dash).
    streaks = cv2.morphologyEx(fine, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, H - 3))))
    printed = cv2.dilate(found["hl"] | lines | streaks | sides | piece.astype(np.uint8), np.ones((5, 5), np.uint8))
    rest = (fine & (1 - printed))[top:bottom, 2:W - 2]
    count, _labels, stats, _ = cv2.connectedComponentsWithStats(rest, connectivity=8)
    areas = stats[1:count, 4]
    area = size ** 2
    return int(areas.sum()) <= EMPTY_BOX_INK * area and (int(areas.max()) if areas.size else 0) <= EMPTY_BOX_SPECK * area


def _ink_analysis(gray: np.ndarray) -> Optional[Dict[str, Any]]:
    """The thresholded ink and components shared by cleaning and cross-out detection."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape[:2]
    if H < 8 or W < 8:
        return None
    paper, dark = _levels(gray)
    contrast = paper - dark
    if contrast < 40:
        return None
    sens = (gray < paper - max(20.0, 0.25 * contrast)).astype(np.uint8)
    hl = cv2.morphologyEx(sens, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(25, int(0.5 * W)), 1)))
    vl = cv2.morphologyEx(sens, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, int(0.85 * H)))))
    printed_lines = cv2.dilate(hl | vl, np.ones((3, 3), np.uint8))
    candidates = gray[(sens & (1 - printed_lines)).astype(bool)]
    if candidates.size < 20:
        return None
    cum = np.cumsum(np.bincount(candidates, minlength=256))
    ink_dark = float(np.searchsorted(cum, max(1, int(0.02 * cum[-1]))))
    if paper - ink_dark < 40:
        return None
    raw_ink = (gray < paper - max(30.0, 0.45 * (paper - ink_dark))).astype(np.uint8)
    ink = raw_ink & (1 - printed_lines)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if count <= 1:
        return None
    st = stats[1:]
    x, y, w, h, area = st[:, 0], st[:, 1], st[:, 2], st[:, 3], st[:, 4]
    min_area = max(8, int(0.0005 * H * W))
    edge = (x <= 1) | (y <= 1) | (x + w >= W - 1) | (y + h >= H - 1)
    sliver = ((w <= 4) & (h >= 0.4 * H)) | ((h <= 4) & (w >= 0.2 * W))
    good = (area >= min_area) & ~(edge & (sliver | (area < 3 * min_area)))
    if not good.any():
        return None
    tall = float(np.percentile(h[good], 75))
    good &= (h >= 0.25 * tall) | (area >= 4 * min_area)
    if not good.any() or int(area[good].sum()) < max(30, 0.002 * H * W):
        return None
    return {
        "gray": gray, "height": H, "width": W, "raw": raw_ink, "ink": ink,
        "labels": labels, "count": count, "x": x, "y": y, "w": w, "h": h,
        "area": area, "good": good, "sens": sens, "hl": hl,
    }


def lone_dash(gray: np.ndarray, scale: float = 1.0, _analysis: Optional[Dict[str, Any]] = None) -> bool:
    """The box holds one short horizontal stroke and nothing else: a dash, written or printed for "none"
    (owner, 1 November 2026: a section printed as "-" was read as "=", "-", "I" or "1" and flagged unclear;
    a WhatsApp box with a hand-drawn dash as "_" or "1").

    One piece of ink (a printed box's own sides left out), clear of the zone's edges and inside the
    printed box when the zone shows one, at least DASH_LENGTH page px long, that is a single stroke:
    one run of ink in almost every column, of even thickness (no letter stems), longer than it is
    thick, lying flat (its middle within DASH_RISE of the length from a straight line, at most
    DASH_SLOPE steep), lower than DASH_HEIGHT of the box (a capital I or V is as tall as the writing).
    And nothing else: at the finer threshold of ``box_interior_ink`` the rest of the box holds no more
    than an empty box may (faint writing beside a stroke is writing, not a dash).
    """
    gray = np.asarray(gray)
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    found = _analysis if _analysis is not None else _ink_analysis(gray)
    if found is None:
        return False
    labels, good, area = found["labels"], found["good"], found["area"]
    H, W = found["height"], found["width"]
    pieces = list(np.flatnonzero(good))
    sides = _box_sides(found["sens"], found["hl"])
    top, bottom = 0, H
    if sides.any():
        near = cv2.dilate(sides, np.ones((3, 3), np.uint8)).astype(bool)
        on_side = np.bincount(labels[near], minlength=found["count"])[1:]
        pieces = [i for i in pieces if on_side[i] < 0.9 * area[i]]
        rows = np.flatnonzero(sides.any(axis=1))
        top, bottom = int(rows[0]), int(rows[-1]) + 1
    if len(pieces) != 1:
        return False
    i = pieces[0]
    x, y, w, h = (int(found[key][i]) for key in ("x", "y", "w", "h"))
    size = max(0.1, float(scale))
    clear = int(round(DASH_CLEAR * size)) if sides.any() else 0
    if x <= 2 or y <= 2 or x + w >= W - 2 or y + h >= H - 2 or y < top + clear or y + h > bottom - clear:
        # Cut by the zone's edge, outside the printed box, or touching its top or bottom line (the loop of
        # a g or y from the line above, cut off by the line): not a dash written in the box.
        return False
    if h > DASH_HEIGHT * (bottom - top) or w < DASH_LENGTH * size:
        return False
    stroke = labels[y:y + h, x:x + w] == i + 1
    columns = stroke.any(axis=0)
    starts = (np.diff(stroke.astype(np.int8), axis=0, prepend=0) == 1).sum(axis=0)
    if (starts[columns] == 1).mean() < 0.95:
        return False  # two runs in a column: a loop or a curve doubling back (o, c, e, a)
    lengths = stroke.sum(axis=0)[columns].astype(float)
    thickness = float(np.median(lengths))
    trim = len(lengths) // 10
    body = lengths[trim:len(lengths) - trim] if len(lengths) - 2 * trim >= 3 else lengths
    if columns.sum() < 1.5 * thickness or body.max() > 2.0 * body.min() + 2:
        # Not longer than thick, or of uneven thickness away from its tapered ends: stems and
        # joins (m, n, u, h: runs of 3 and 10 px side by side), not one even stroke.
        return False
    rows = np.arange(h, dtype=float)[:, None]
    middles = (stroke * rows).sum(axis=0)[columns] / lengths
    xs = np.flatnonzero(columns).astype(float)
    slope, offset = np.polyfit(xs, middles, 1) if len(xs) > 1 else (0.0, float(middles[0]))
    rise = float(np.abs(middles - (slope * xs + offset)).max())
    if abs(slope) > DASH_SLOPE or rise > max(3.0, DASH_RISE * w):
        return False
    return _nothing_else(gray, labels == i + 1, found, sides, top, bottom, size)


def _only_box_sides(found: Dict[str, Any]) -> bool:
    """Every piece of ink is a side of a printed box shorter than the zone (``_box_sides``): nothing written.
    Owner's MBDL001, 8 November 2026: the WhatsApp zone holds its box's right side and nothing else on a blank
    sheet; that side, 2 px wide, passed the strike test as a line across 100 % of the ink's width, and 212
    blank boxes were flagged "crossed out"."""
    good = np.flatnonzero(found["good"])
    if not good.size or (found["w"][good] > 6).any():
        return False  # a side is a thin upright piece: anything wider is writing
    sides = _box_sides(found["sens"], found["hl"])
    if not sides.any():
        return False
    near = cv2.dilate(sides, np.ones((3, 3), np.uint8)).astype(bool)
    on_side = np.bincount(found["labels"][near], minlength=found["count"])[1:]
    return all(on_side[i] >= 0.9 * found["area"][i] for i in good)


def crossed_out(gray: np.ndarray, _analysis: Optional[Dict[str, Any]] = None) -> bool:
    """Flag a long middle strike or an unusually dense overwritten patch.

    Printed borders and guide lines are separated with the same masks used by
    ``clean_crop``.  A strike is then sought in the original ink (because a
    real horizontal strike resembles a printed line); density is measured only
    inside the surviving writing bounds.
    """
    found = _analysis if _analysis is not None else _ink_analysis(np.asarray(gray))
    if found is None or _only_box_sides(found):
        return False
    x, y, w, h, good = (found[key] for key in ("x", "y", "w", "h", "good"))
    x0, y0 = int(x[good].min()), int(y[good].min())
    x1, y1 = int((x + w)[good].max()), int((y + h)[good].max())
    box_w, box_h = max(1, x1 - x0), max(1, y1 - y0)
    box = found["raw"][y0:y1, x0:x1]
    if box.size == 0:
        return False

    straight = cv2.morphologyEx(
        box, cv2.MORPH_OPEN,
        cv2.getStructuringElement(cv2.MORPH_RECT, (max(12, int(0.55 * box_w)), 1)),
    )
    line_count, _line_labels, line_stats, _ = cv2.connectedComponentsWithStats(straight, connectivity=8)
    for _lx, ly, lw, lh, _area in line_stats[1:line_count]:
        centre = abs((float(ly) + float(lh) / 2.0) - box_h / 2.0) / box_h
        width = float(lw) / box_w
        weighted = width * max(0.0, 1.0 - centre / 0.5)
        if centre <= 0.40 and width >= CROSS_LINE_WIDTH and weighted >= CROSS_LINE_WEIGHTED:
            return True

    edges = cv2.Canny((box * 255).astype(np.uint8), 50, 150)
    segments = cv2.HoughLinesP(
        edges, 1, np.pi / 180,
        threshold=max(8, int(0.10 * box_w)),
        minLineLength=max(10, int(0.22 * box_w)),
        maxLineGap=max(2, int(0.035 * box_w)),
    )
    if segments is not None:
        for xa, ya, xb, yb in segments[:, 0]:
            dx, dy = abs(float(xb - xa)), abs(float(yb - ya))
            angle = math.degrees(math.atan2(dy, max(dx, 1e-6)))
            centre = abs((float(ya + yb) / 2.0) - box_h / 2.0) / box_h
            width = dx / box_w
            weighted = width * max(0.0, 1.0 - centre / 0.5)
            if angle <= 45 and centre <= 0.40 and width >= CROSS_LINE_WIDTH and weighted >= CROSS_LINE_WEIGHTED:
                return True

    # A correction scribbled over a value has a much denser local patch than
    # ordinary strokes. Longer values legitimately contain more ink, so their
    # threshold is slightly lower; compact boxes keep the strictest threshold.
    ink_aspect = box_w / box_h
    patch = cv2.boxFilter(
        box.astype(np.float32), -1,
        (max(5, int(0.25 * box_w)), max(3, int(0.45 * box_h))),
        normalize=True,
    )
    density = float(patch.max())
    return bool(
        (ink_aspect >= 2.5 and density >= CROSS_DENSE_SHORT)
        or (ink_aspect >= 3.0 and density >= CROSS_DENSE_MEDIUM)
        or (ink_aspect >= 8.0 and density >= CROSS_DENSE_LONG)
    )


def clean_crop(gray: np.ndarray, _analysis: Optional[Dict[str, Any]] = None) -> Tuple[List[np.ndarray], bool]:
    """Find the handwriting inside a zone crop: blank test, tight crop, line split.

    Printed box borders / underlines are detected (long straight runs) and
    ignored when locating the ink, so they neither count as writing nor widen
    the crop; borders far from the writing are cropped away. Lines touching the
    writing are NOT erased: measured on the real olympiad sheet fields and on 300
    synthetic fields, erasing them cuts strokes that touch the border (the bar
    of a 7, a capital K) and raised CER from 0.4-4 % to 6-10 %.

    Returns ``(line_images, has_ink)``: gray uint8 crops of the original pixels.
    """
    found = _analysis if _analysis is not None else _ink_analysis(np.asarray(gray))
    if found is None:
        return [], False
    gray, H, W = found["gray"], found["height"], found["width"]
    labels, count = found["labels"], found["count"]
    x, y, w, h, area, good = (found[key] for key in ("x", "y", "w", "h", "area", "good"))
    x0, y0 = int(x[good].min()), int(y[good].min())
    x1, y1 = int((x + w)[good].max()), int((y + h)[good].max())
    med_h = float(np.median(h[good]))
    lut = np.zeros(count, np.uint8)
    lut[np.flatnonzero(good) + 1] = 1
    rows = lut[labels[y0:y1, x0:x1]].sum(axis=1)
    segments = _split_rows(rows, med_h)
    out = []
    for a, b in segments:
        ya, yb = y0 + a, y0 + b
        band = lut[labels[ya:yb, x0:x1]].sum(axis=0)
        nz = np.flatnonzero(band)
        if nz.size == 0:
            continue
        xa, xb = x0 + int(nz[0]), x0 + int(nz[-1]) + 1
        pad_y = max(6, int(0.35 * (yb - ya)))
        pad_x = max(6, int(0.6 * min(med_h, yb - ya)))
        cy0, cy1 = max(0, ya - pad_y), min(H, yb + pad_y)
        cx0, cx1 = max(0, xa - pad_x), min(W, xb + pad_x)
        if len(segments) == 1 and (cy1 - cy0) >= 0.85 * H and (cx1 - cx0) >= 0.85 * W:
            out.append(gray)  # the writing fills the zone: keep it as it is
        else:
            out.append(gray[cy0:cy1, cx0:cx1])
    return out, bool(out)


def _split_rows(rows: np.ndarray, med_h: float) -> List[Tuple[int, int]]:
    """Split a text block into stacked lines at empty row gaps (only for clear cases)."""
    n = len(rows)
    if n < 1.8 * max(med_h, 8):
        return [(0, n)]
    empty = rows <= max(0, 0.02 * rows.max())
    segs: List[Tuple[int, int]] = []
    start = None
    for i, e in enumerate(empty.tolist() + [True]):
        if not e and start is None:
            start = i
        elif e and start is not None:
            segs.append((start, i))
            start = None
    segs = [sg for sg in segs if sg[1] - sg[0] >= 0.3 * med_h]  # dots / accents stay with a line
    if len(segs) < 2:
        return [(0, n)]
    tallest = max(b - a for a, b in segs)
    gaps = [segs[i + 1][0] - segs[i][1] for i in range(len(segs) - 1)]
    # every part must look like a text line of its own, separated by a real gap
    if min(b - a for a, b in segs) < 0.5 * tallest or min(gaps) < 0.15 * tallest or n < 1.7 * tallest:
        return [(0, n)]
    return segs


# ---------------------------------------------------------------------------
# Charset-restricted CTC decoding
# ---------------------------------------------------------------------------


def _charset_table(vocab: Sequence[str], charset: str) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """(vocab indices, output group per index, output chars) for a charset; group 0 = CTC blank."""
    if charset in ("digits", "mobile"):
        outputs = list(_DIGITS) + ["+"]
        alias = {c: c for c in outputs}
        for target, sources in _DIGIT_ALIASES.items():
            for s in sources:
                alias[s] = target
    elif charset in ("email", HINTED_CHARSET):
        outputs = list(_LOWER + _DIGITS + "@._-+")
        alias = {c: c for c in outputs}
        for u, low in zip(_UPPER, _LOWER):
            alias[u] = low
        alias[","] = "."
    elif charset == "name":
        outputs = list(_LOWER + _UPPER + " .'-")
        alias = {c: c for c in outputs}
    elif charset == "alnum":
        outputs = list(_LOWER + _UPPER + _DIGITS)
        alias = {c: c for c in outputs}
    else:  # free text: printable ASCII
        outputs = [chr(c) for c in range(32, 127)]
        alias = {c: c for c in outputs}
    pos = {c: i + 1 for i, c in enumerate(outputs)}
    idx = [0]
    grp = [0]
    for i, ch in enumerate(vocab):
        if i == 0:
            continue
        target = alias.get(ch)
        if target is not None:
            idx.append(i)
            grp.append(pos[target])
    order = np.argsort(grp, kind="stable")
    if charset == HINTED_CHARSET:
        outputs = HintedOutputs(outputs)  # the same table; its lines keep their doubtful letters (decode_merged)
    return np.asarray(idx)[order], np.asarray(grp)[order], outputs


def merge_groups(probs: np.ndarray, table) -> np.ndarray:
    """(T, groups): each charset group's probability, its look-alikes' mass summed (``probs``: (T, C) of one line)."""
    idx, grp, _outputs = table
    starts = np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]])
    return np.add.reduceat(probs[:, idx], starts, axis=1)


def ctc_decode(probs: np.ndarray, table) -> Tuple[str, List[float]]:
    """Greedy CTC over charset groups. ``probs``: (T, C) softmax output of one line."""
    return decode_merged(merge_groups(probs, table), table)


def decode_merged(merged: np.ndarray, table) -> Tuple[str, List[float]]:
    """Greedy CTC on ``merge_groups``'s output: the text and each character's probability."""
    _idx, grp, outputs = table
    group_ids = grp[np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]])]
    best = merged.argmax(axis=1)
    best_p = merged[np.arange(len(best)), best]
    chars: List[str] = []
    char_p: List[float] = []
    prev = -1
    for k, p in zip(best.tolist(), best_p.tolist()):
        g = int(group_ids[k])
        if g != 0 and g != prev:
            chars.append(outputs[g - 1])
            char_p.append(p)
        elif g != 0 and g == prev:
            char_p[-1] = max(char_p[-1], p)
        prev = g
    if keeps_doubts(outputs):  # the line of an e-mail value that takes a hint also keeps its doubtful letters (ADR-062)
        return "".join(chars), letter_doubts(merged, best, group_ids, outputs, char_p)
    return "".join(chars), char_p


def near_decision(merged: np.ndarray, char_probs: Sequence[float], eps: float) -> bool:
    """True when a decision of this line lies within ``eps``: the two best groups of a frame (which character, or
    none, the frame reads) or a character's probability against LOW_CONFIDENCE (unclear or not). A line read on
    another device whose probabilities differ by less than eps / 2 decides exactly as here everywhere else
    (src/generic/hw_card.py, ADR-059). Written so that a value that is not a number counts as near (read again)."""
    if not np.isfinite(merged).all():
        return True
    if merged.shape[1] > 1:
        two = np.partition(merged, merged.shape[1] - 2, axis=1)[:, -2:]
        if not (float((two[:, 1] - two[:, 0]).min(initial=np.inf)) >= eps):
            return True
    if not (getattr(char_probs, "doubt_margin", np.inf) >= eps):  # an e-mail line's doubtful letters (ADR-062)
        return True
    return any(not (abs(p - LOW_CONFIDENCE) >= eps) for p in char_probs)


# ---------------------------------------------------------------------------
# Field post-fixes
# ---------------------------------------------------------------------------


def _edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def fix_email(text: str) -> str:
    t = text.replace(" ", "").strip(".-_")
    t = re.sub(r"\(om$", "com", t)
    t = re.sub(r"\.{2,}", ".", t)
    if t.count("@") > 1:  # keep the last @ (the domain separator)
        head, _, dom = t.rpartition("@")
        t = head.replace("@", "") + "@" + dom
    if "@" not in t:
        # "...98gmail.com" / "...98agmail.com": find a known domain at the end
        for d in KNOWN_DOMAINS:
            base = d.split(".")[0]
            k = t.rfind(base)
            if k > 0:
                local = t[:k]
                if local.endswith("a") and len(local) > 2 and _edit_distance(t[k:], d) <= 2:
                    local = local[:-1]  # an "@" read as "a"
                t = local + "@" + t[k:]
                break
    if "@" in t:
        local, _, dom = t.partition("@")
        dom = dom.strip(".")
        if dom and "." not in dom:
            for tld in ("com", "in", "org", "net", "co"):
                if dom.endswith(tld) and len(dom) > len(tld):
                    dom = dom[: -len(tld)] + "." + tld
                    break
        best, best_d = None, 99
        for d in KNOWN_DOMAINS:
            dist = _edit_distance(dom, d)
            if dist < best_d:
                best, best_d = d, dist
        if best is not None and best_d <= max(1, len(best) // 4):
            dom = best
        t = local + "@" + dom
    return t


def fix_digits(text: str) -> str:
    t = re.sub(r"[^0-9+]", "", text)
    if "+" in t[1:]:
        t = t[:1] + t[1:].replace("+", "")
    return t


def postfix(text: str, charset: str) -> str:
    if charset in ("email", HINTED_CHARSET):
        return fix_email(text)
    if charset in ("digits", "mobile"):
        return fix_digits(text)
    if charset == "alnum":
        return text.replace(" ", "")
    t = re.sub(r"\s+", " ", text).strip()
    if charset == "name":
        t = t.strip(".'- ")
    return t


# ---------------------------------------------------------------------------
# Reader
# ---------------------------------------------------------------------------


class LocalTextReader:
    """One onnxruntime session (1 intra-op thread); use one reader per process."""

    def __init__(self, session, vocab: List[str]) -> None:
        self.session = session
        self.vocab = vocab
        self.input_name = session.get_inputs()[0].name
        self._tables: Dict[str, Any] = {}
        self.skip_rereads = 0  # batches read again whole by read_groups_skipping's guard

    @classmethod
    def load(cls, model_dir: Optional[os.PathLike] = None) -> "LocalTextReader":
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.log_severity_level = 3
        session = ort.InferenceSession(model_source(model_dir), options, providers=["CPUExecutionProvider"])
        return cls(session, vocabulary(session.get_outputs()[0].shape[-1], model_dir))

    def _table(self, charset: str):
        table = self._tables.get(charset)
        if table is None:
            table = _charset_table(self.vocab, charset)
            self._tables[charset] = table
        return table

    @staticmethod
    def _prepare(line: np.ndarray) -> np.ndarray:
        return normalise(resize_line(line))

    def recognise_lines(self, lines: Sequence[np.ndarray], charsets: Sequence[str]) -> List[Tuple[str, List[float]]]:
        """Batch text lines by width (one onnxruntime run per width bucket, ``batch_plan``)."""
        resized = [resize_line(line) for line in lines]
        decoded = self.read_groups(dict(enumerate(resized)), batch_plan([r.shape[1] for r in resized]), dict(enumerate(charsets)))
        return [decoded.get(i, ("", [])) for i in range(len(resized))]

    def read_groups(self, lines: Dict[int, np.ndarray], groups: Sequence[Tuple[int, Sequence[int]]], charsets: Dict[int, str]) -> Dict[int, Tuple[str, List[float]]]:
        """Each ``(padded width, line numbers)`` batch exactly as production runs it (``resize_line``'s lines, zero
        padding, the model, ``ctc_decode``): ``{line number: (text, character probabilities)}``."""
        decoded: Dict[int, Tuple[str, List[float]]] = {}
        for width, group in groups:
            batch = np.zeros((len(group), 3, REC_HEIGHT, width), np.float32)  # pad value 0 = PaddleOCR's
            for j, i in enumerate(group):
                img = normalise(lines[i])
                batch[j, :, :, : img.shape[1]] = img[None]
            probs = self.session.run(None, {self.input_name: batch})[0]
            for j, i in enumerate(group):
                decoded[i] = ctc_decode(probs[j], self._table(charsets[i]))
        return decoded

    def read(self, crops: Sequence[np.ndarray], charsets: Sequence[str], scales: Optional[Sequence[float]] = None,
             quiet: Optional[Sequence[bool]] = None, skip: Optional[Sequence[bool]] = None) -> List[Dict[str, Any]]:
        """Read handwriting crops. ``charsets[i]`` in text|name|digits|mobile|email|alnum, or HINTED_CHARSET (an e-mail
        value that takes a hint: its row also holds ``doubts``).

        ``scales[i]``: crop pixels per page pixel (the scan's resolution against the template's),
        which sizes the ink an empty printed box may hold (``empty_box``); 1 when not given.
        ``quiet[i]``: the caller keeps only this value's text (printed details: their unclear and crossed-out flags
        are dropped, handwriting.py), so the cross-out and empty-box tests, which change only those flags, are
        skipped for it. The text is the same either way.
        ``skip[i]``: crop i is not read by the model (ADR-061); its row is a blank placeholder (``"skipped": True``)
        and every other crop reads exactly as without it (``read_groups_skipping``).
        """
        prep, jobs = _analyse(crops, charsets, scales, quiet, eager_empty=False, skip=skip)
        if not prep.get("skip_lines"):
            decoded = self.recognise_lines([line for _i, line in jobs], [prep["charsets"][i] for i, _line in jobs]) if jobs else []
            return assemble_rows(prep, decoded, crops, scales)
        # ADR-061: the lines of skipped crops stay in the plan (every batch as production makes it) but are not read.
        resized = {k: resize_line(line) for k, (_i, line) in enumerate(jobs)}
        groups = batch_plan([resized[k].shape[1] for k in range(len(jobs))])
        found = self.read_groups_skipping(resized, groups, {k: prep["charsets"][i] for k, (i, _line) in enumerate(jobs)},
                                          set(prep["skip_lines"]))
        return assemble_rows(prep, [found.get(k, ("", [])) for k in range(len(jobs))], crops, scales)

    def read_groups_skipping(self, lines: Dict[int, np.ndarray], groups: Sequence[Tuple[int, Sequence[int]]],
                             charsets: Dict[int, str], skipped: set, eps: float = SKIP_EPS) -> Dict[int, Tuple[str, List[float]]]:
        """Production's batches (``groups``) read without their ``skipped`` lines, each at its own padded width (a
        line's reading depends on it). A smaller batch moves a line's output in the last digits (measured: at most
        8.5e-6); a batch that lost lines and holds a line within ``eps`` of a decision (``near_decision``) is read
        again whole, exactly as production reads it, so every decision is production's (ADR-061)."""
        decoded: Dict[int, Tuple[str, List[float]]] = {}
        for width, group in groups:
            members = [i for i in group if i not in skipped]
            if not members:
                continue
            if len(members) == len(group):
                decoded.update(self.read_groups(lines, [(width, group)], charsets))
                continue
            batch = np.zeros((len(members), 3, REC_HEIGHT, width), np.float32)
            for j, i in enumerate(members):
                img = normalise(lines[i])
                batch[j, :, :, : img.shape[1]] = img[None]
            probs = self.session.run(None, {self.input_name: batch})[0]
            found: Dict[int, Tuple[str, List[float]]] = {}
            near = False
            for j, i in enumerate(members):
                table = self._table(charsets[i])
                merged = merge_groups(probs[j], table)
                found[i] = decode_merged(merged, table)
                near = near or near_decision(merged, found[i][1], eps)
            if near:
                self.skip_rereads += 1
                whole = self.read_groups(lines, [(width, group)], charsets)
                found = {i: whole[i] for i in members}
            decoded.update(found)
        return decoded


def model_source(model_dir: Optional[os.PathLike] = None):
    """The recogniser for onnxruntime: its file's path, or its bytes when the file ships encrypted."""
    onnx_path, _dict_path = _model_paths(model_dir)
    from src.generic.model_assets import encrypted_path, load_model_bytes

    if encrypted_path(onnx_path).is_file():
        return load_model_bytes(onnx_path, relative_name="ppocr/" + onnx_path.name)
    return str(onnx_path)


def vocabulary(classes: Any = None, model_dir: Optional[os.PathLike] = None) -> List[str]:
    """The model's classes: CTC blank, the dictionary, space (sized to ``classes`` when the model says)."""
    _onnx_path, dict_path = _model_paths(model_dir)
    chars = dict_path.read_text(encoding="utf-8").split("\n")
    if chars and chars[-1] == "":
        chars = chars[:-1]
    vocab = ["<blank>"] + chars + [" "]
    if isinstance(classes, int) and classes != len(vocab):
        vocab = (vocab + ["<unk>"] * classes)[:classes]
    return vocab


def card_columns(vocab: Sequence[str]) -> List[int]:
    """The model's output columns any charset reads (96 of 18,710): all the graphics card has to send back."""
    return sorted({int(i) for charset in CHARSETS for i in _charset_table(vocab, charset)[0]})


def resize_line(line: np.ndarray) -> np.ndarray:
    """A text line at the recogniser's height (uint8, as cut)."""
    h, w = line.shape[:2]
    new_w = int(min(MAX_WIDTH, max(8, math.ceil(REC_HEIGHT * w / max(1, h)))))
    interp = cv2.INTER_AREA if h > REC_HEIGHT else cv2.INTER_CUBIC
    return cv2.resize(line, (new_w, REC_HEIGHT), interpolation=interp)


def normalise(resized: np.ndarray) -> np.ndarray:
    """PaddleOCR's normalisation: (x/255 - 0.5) / 0.5."""
    return resized.astype(np.float32) * (2.0 / 255.0) - 1.0


def batch_plan(widths: Sequence[int]) -> List[Tuple[int, List[int]]]:
    """How production batches one sheet's lines: by width, while the padding stays under ~30 % and the batch small;
    ``(padded width, line numbers)``. Each line's result depends on its batch's padded width, so a reading on any
    device keeps this width (src/generic/hw_card.py)."""
    order = sorted(range(len(widths)), key=lambda i: widths[i])
    groups: List[Tuple[int, List[int]]] = []
    k = 0
    while k < len(order):
        group = [order[k]]
        base = widths[order[k]]
        k += 1
        while k < len(order) and len(group) < 8 and widths[order[k]] <= max(MIN_WIDTH, base) * 1.3:
            group.append(order[k])
            k += 1
        width = max(MIN_WIDTH, max(widths[i] for i in group))
        groups.append((int(math.ceil(width / 32.0) * 32), group))
    return groups


def _analyse(crops: Sequence[np.ndarray], charsets: Sequence[str], scales: Optional[Sequence[float]], quiet: Optional[Sequence[bool]],
             eager_empty: bool, skip: Optional[Sequence[bool]] = None) -> Tuple[Dict[str, Any], List[Tuple[int, np.ndarray]]]:
    """Everything a sheet's reading needs before the recogniser: per crop whether it holds ink, a dash, a strike
    (one ink analysis shared by the three tests), and its text lines in reading order.

    ``skip[i]``: crop i is not read by the model (ADR-061: a value set "Do not read", or one answered by the caller).
    It is analysed exactly as before, so that its lines, and with them every batch of the sheet, are as production
    makes them (a line's reading depends on its batch's padded width); only the tests that change nothing but its own
    flags (crossed out, empty box) are left out. Its lines are listed in ``skip_lines``."""
    charsets = [c if c in CHARSETS else "text" for c in charsets]
    meta: List[Dict[str, Any]] = []
    jobs: List[Tuple[int, np.ndarray]] = []
    for i, crop in enumerate(crops):
        array = np.asarray(crop)
        scale = scales[i] if scales else 1.0
        skipped = bool(skip[i]) if skip else False
        still = (bool(quiet[i]) if quiet else False) or skipped
        found = _ink_analysis(array)
        lines, has_ink = clean_crop(array, found)
        dash = has_ink and lone_dash(array, scale, found)
        crossed = crossed_out(array, found) if has_ink and not dash and not still else False
        empty = None
        if eager_empty and has_ink and not dash and not still:
            empty = bool(empty_box(array, scale))
        meta.append({"inked": bool(has_ink), "dash": bool(dash), "crossed": bool(crossed), "empty": empty, "quiet": still})
        if skipped:
            meta[-1]["skipped"] = True
        if dash:
            continue  # a dash needs no reading
        for line in lines:
            jobs.append((i, line))
    prep: Dict[str, Any] = {"crops": meta, "charsets": charsets, "owners": [i for i, _line in jobs]}
    if skip and any(skip):
        prep["skip_lines"] = [k for k, (i, _line) in enumerate(jobs) if meta[i].get("skipped")]
    return prep, jobs


def analyse_crops(crops: Sequence[np.ndarray], charsets: Sequence[str], scales: Optional[Sequence[float]] = None,
                  quiet: Optional[Sequence[bool]] = None, eager_empty: bool = True,
                  skip: Optional[Sequence[bool]] = None) -> Dict[str, Any]:
    """A sheet made ready for a recogniser elsewhere (the graphics card): ``_analyse``'s answers, the lines at the
    recogniser's height (``lines``, uint8) and production's batches of them (``groups``, made with every line,
    skipped ones too). ``eager_empty``: the empty-box test made now for every box that may need it (the crops do not
    travel)."""
    prep, jobs = _analyse(crops, charsets, scales, quiet, eager_empty, skip)
    prep["lines"] = [resize_line(line) for _i, line in jobs]
    prep["groups"] = batch_plan([line.shape[1] for line in prep["lines"]])
    return prep


def assemble_rows(prep: Dict[str, Any], decoded: Sequence[Tuple[str, List[float]]], crops: Optional[Sequence[np.ndarray]] = None,
                  scales: Optional[Sequence[float]] = None) -> List[Dict[str, Any]]:
    """The rows ``LocalTextReader.read`` returns, from ``_analyse``'s answers and each line's decoded text."""
    charsets, meta = prep["charsets"], prep["crops"]
    texts: List[List[str]] = [[] for _ in meta]
    probs: List[List[float]] = [[] for _ in meta]
    for i, (text, p) in zip(prep["owners"], decoded):
        if text.strip():
            texts[i].append(text.strip())
            skip = SEPARATORS.get(charsets[i], _SPACE_ONLY)
            probs[i].extend(prob for ch, prob in zip(text, p) if ch not in skip)
    out = []
    for i, cs in enumerate(charsets):
        if meta[i].get("skipped"):
            # Not read by the model (ADR-061): the caller gives its value; never unclear, never crossed out.
            out.append({"text": "", "conf": 1.0, "low": False, "blank": True, "crossed": False, "skipped": True})
            continue
        if meta[i]["dash"]:
            out.append({"text": DASH, "conf": 1.0, "low": False, "blank": False, "crossed": False})
            continue
        inked, crossed = meta[i]["inked"], meta[i]["crossed"]
        raw = " ".join(texts[i])
        if inked and not raw and not meta[i]["quiet"]:
            empty = meta[i]["empty"]
            if empty is None:
                empty = empty_box(np.asarray(crops[i]), scales[i] if scales else 1.0)
            if empty:
                inked = crossed = False  # the "ink" was the box's own sides: blank, not unclear
        text = postfix(raw, cs)
        conf = float(min(probs[i])) if probs[i] else (0.0 if inked else 1.0)
        out.append(
            {
                "text": text,
                "conf": round(conf, 4),
                "low": bool(crossed or conf < LOW_CONFIDENCE or (inked and not text)),
                "blank": not inked,
                "crossed": crossed,
            }
        )
    for i, row in enumerate(out):  # the doubtful letters of an e-mail box that takes a hint (src/generic/name_hint.py, ADR-062)
        if meta[i].get("skipped"):
            continue  # a value the model does not read (a value marked not to be read: no lines, no doubts)
        if charsets[i] == HINTED_CHARSET and not meta[i]["dash"]:
            found = row_doubts((text.strip(), p) for owner, (text, p) in zip(prep["owners"], decoded) if owner == i and text.strip())
            if found:
                row["doubts"] = found
    return out
