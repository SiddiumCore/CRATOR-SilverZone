"""Boxed-character ICR: one handwritten character per printed box (comb fields).

Runs inside the sheet worker threads, so everything here is cheap:

    zone rect (page px) --warp_page_rect--> native-resolution crop of the comb
      -> locate the printed box borders (vertical / horizontal line projection;
         full-height continuity separates borders from handwritten strokes;
         contiguous combs, separated boxes, dashes between groups), falling
         back to equal division / interpolation where a border is not visible
      -> erase the border-line pixels (ink darker than a light / coloured
         border survives), re-bridge strokes crossing a top/bottom border
      -> per cell: keep ink components that mostly lie inside the cell, drop
         border / guide-line remnants and pieces of the NEIGHBOUR's character
         that cross a shared border, re-attach pieces of this cell's character
         beyond its border; blank test; MNIST-style 28x28 normalisation (white
         ink on black, tight bbox, aspect kept, longest side 20 px, centre of
         mass at the centre)
      -> ONE batched cv2.dnn forward per zone (tiny CNN, ~0.14 ms/char)

The models (``models/icr_{digits,letters,alnum}.onnx``) are trained by
``src/tools/train_icr.py`` on glyphs produced by exactly this code path
(``extract_glyphs``), so training and inference preprocessing are identical.

Thread model: ``cv2.dnn.Net`` is not thread-safe, so each worker thread owns
its own ``BoxedIcr`` (the runner keeps it in ``threading.local``) and every
instance lazily reads its own nets. No locks are taken on the hot path.
"""

from __future__ import annotations

import calendar
import datetime
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.generic.geometry import map_points, warp_page_rect

DIGITS = "0123456789"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CLASSES: Dict[str, str] = {"digits": DIGITS, "letters": LETTERS, "alnum": DIGITS + LETTERS}
MODEL_FILES: Dict[str, str] = {
    "digits": "icr_digits.onnx",
    "digits_b": "icr_digits_b.onnx",
    "letters": "icr_letters.onnx",
    "alnum": "icr_alnum.onnx",
    "class": "icr_class.onnx",
}
# Digits are read by two independently trained models (see MODELS.md): their
# averaged probabilities give the reading, and a box where they disagree is
# unsure. Two models trained on different data rarely make the same mistake.
DIGIT_ENSEMBLE = ("digits", "digits_b")
# The class reader reads one box as a whole: 1-12 written as 4, 04, 4th, IV, iv, 4A, 4-B.
CLASS_VALUES = tuple(str(value) for value in range(1, 13))
# A character whose top-1 probability is below its threshold is "unsure" and
# its zone goes to review. The models answer about 0.955 for a clear glyph
# (trained with label smoothing 0.05). Set by measurement (tools/bench_icr.py:
# synthetic combs with known values; and the dates of a real batch of 1,289
# sheets, where digits read at 0.85-0.90 disagreed with the exam date 6.6 % of
# the time and at 0.90-0.94 2.1 %): a lower threshold would let through wrong
# values that are flagged today, so it stays at 0.90 ...
LOW_CONFIDENCE = 0.90
# Digits in a zone whose Expected value is "Every box filled" (each box holds
# exactly one digit): with the two-model ensemble a digit is unsure when the
# models disagree or their averaged top probability is below DIGIT_CONFIDENCE.
# Measured on 126 hand-labelled real mobile numbers (a 1,289-sheet batch;
# labels kept out of the repository) after the segmentation fixes: flagged
# 46 % at 0.90, 34 % at 0.85, 29 % at 0.80, 18 % at 0.70, never a wrong value
# let through; on the synthetic benchmark (tools/bench_icr.py) 0.85 lets
# through exactly as many wrong values as the old single-model 0.90 rule and
# lower thresholds 1.5-4 times as many, so 0.85 (the owner chose "strict":
# no silent errors added). Other zones keep LOW_CONFIDENCE.
DIGIT_CONFIDENCE = 0.85
# The class reader (one model, closed set 1-12): a reading below this is unsure.
# On 140 hand-labelled real class boxes it read 97 % right; at 0.70 it flagged
# 8 % and let no wrong value through.
CLASS_CONFIDENCE = 0.70
# ... except a 1 in a date zone. Handwritten 1s vary (flag, base, slant) and
# the model hesitates over them, but a read 1 was right 99.8 % of the time at
# 0.75-0.90 and 98.6 % below 0.75 (730 such 1s in those dates), and a misread 1
# almost always makes an impossible date (month 17, day 71, year 2075), which
# the date check flags anyway.
DATE_DIGIT_THRESHOLDS: Dict[str, float] = {"1": 0.60}
ALTERNATIVE_MIN = 0.05  # a second reading this likely is named in the review reason ("7 or 1")
DATE_FORMATS: Dict[str, Tuple[str, str, str]] = {"date-dmy": ("d", "m", "y"), "date-mdy": ("m", "d", "y"), "date-ymd": ("y", "m", "d")}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
EARLIEST_YEAR = 1900
# Faint strokes (_with_faint_strokes): pixels this much darker than their local
# background (a share of the paper-to-ink contrast, at least WEAK_INK_MIN grey
# levels) are ink when they touch ink. It helps where the ink is well darker than
# the paper (contrast above about 90 grey levels: a stroke partly lighter than
# the rest); for a very pale pen or pencil the ink threshold already reaches as
# far. 0 turns it off.
WEAK_INK_FRACTION = 0.30
WEAK_INK_MIN = 40.0
# Ink on the printed borders (_ink_on_borders): darker than the border's own tone
# at that offset by this share of the paper-to-ink contrast (at least
# BORDER_INK_MIN grey levels). 0 turns it off.
BORDER_INK_FRACTION = 0.25
BORDER_INK_MIN = 30.0
BORDER_LINE_RUN = 0.85  # a straight run this long (share of the box) on a band is printed line
GLYPH_SIZE = 28
GLYPH_BOX = 20
# Comb crops are scaled so one box is at most this many pixels tall: plenty of
# stroke detail for a 28x28 classifier while keeping per-zone work bounded.
CELL_MAX_PX = 40
# Blank test: a cell is blank when its kept ink covers less than this fraction
# of the cell, or the ink's extent is tiny compared with the cell.
BLANK_INK_RATIO = 0.012
BLANK_EXTENT = 0.22


def default_model_dir() -> Path:
    from src.generic.model_assets import models_root
    from src.runtime_paths import is_packaged

    if is_packaged():
        return models_root()
    override = os.environ.get("CRATOR_ICR_MODEL_DIR")
    if override:
        return Path(override)
    here = Path(__file__).resolve().parent / "models"
    if here.is_dir():
        return here
    frozen = getattr(sys, "_MEIPASS", None)  # PyInstaller bundle
    if frozen:
        candidate = Path(frozen) / "src" / "generic" / "models"
        if candidate.is_dir():
            return candidate
    return here


_MODEL_BYTES: Dict[str, np.ndarray] = {}  # file contents only (immutable); nets stay per instance


def _model_buffer(path: Path) -> np.ndarray:
    key = str(path)
    data = _MODEL_BYTES.get(key)
    if data is None:
        from src.generic.model_assets import load_model_bytes

        data = np.frombuffer(load_model_bytes(path, relative_name=path.name), dtype=np.uint8)
        _MODEL_BYTES[key] = data  # benign race: at worst two threads read the file once each
    return data


# ---------------------------------------------------------------------------
# Geometry: zone crop
# ---------------------------------------------------------------------------


def crop_comb(
    image: np.ndarray,
    page_to_original: np.ndarray,
    rect: Sequence[float],
    boxes: int,
) -> Tuple[np.ndarray, Tuple[float, float, float, float]]:
    """Cut the comb (plus a margin so its outer borders are visible) from the original.

    Returns ``(gray_crop, (x0, y0, x1, y1))``: the nominal comb rectangle in
    crop pixels. The rect is NOT clipped to the page frame, so combs printed
    just outside the marker frame still read.
    """
    x, y, w, h = (float(v) for v in rect)
    boxes = max(1, int(boxes))
    pad = max(3.0, 0.3 * min(h, w / boxes))
    px, py, pw, ph = x - pad, y - pad, w + 2 * pad, h + 2 * pad
    corners = map_points(page_to_original, [[px, py], [px + pw, py], [px, py + ph]])
    # Output size warp_page_rect would choose (native density, never below page px) ...
    out_w = max(float(np.linalg.norm(corners[1] - corners[0])), pw)
    out_h = max(float(np.linalg.norm(corners[2] - corners[0])), ph)
    # ... capped so one box is at most CELL_MAX_PX tall.
    box_px = h * out_h / ph
    factor = min(1.0, CELL_MAX_PX / max(1.0, box_px))
    max_side = max(16, int(round(max(out_w, out_h) * factor)))
    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    crop = warp_page_rect(image, page_to_original, (px, py, pw, ph), max_side=max_side)
    sx = crop.shape[1] / pw
    sy = crop.shape[0] / ph
    return crop, (pad * sx, pad * sy, (pad + w) * sx, (pad + h) * sy)


# ---------------------------------------------------------------------------
# Segmentation
# ---------------------------------------------------------------------------


def _runs(profile: np.ndarray, threshold: float) -> List[Tuple[float, float, float]]:
    """(centre, half_width, peak) of every run where ``profile >= threshold``."""
    if profile.size == 0 or float(profile.max()) < threshold:
        return []
    above = profile >= threshold
    edges = np.flatnonzero(np.diff(np.concatenate(([0], above.view(np.int8), [0]))))
    starts, stops = edges[::2], edges[1::2]
    weights = np.where(above, profile - threshold + 1e-3, 0.0)
    sw = np.add.reduceat(weights, starts)
    swi = np.add.reduceat(weights * np.arange(profile.size), starts)
    peaks = np.maximum.reduceat(profile, starts)
    return list(zip((swi / sw).tolist(), ((stops - starts) / 2.0).tolist(), peaks.tolist()))


def _nearest_runs(prof: np.ndarray, target: float, threshold: float, tol: float) -> List[Optional[Tuple[float, float]]]:
    """Per row of ``prof`` (cells x positions): (centre, half_width) of the run >= threshold nearest ``target``."""
    C, R = prof.shape
    on = prof >= threshold
    if not on.any():
        return [None] * C
    pos = np.arange(R)
    prev_on = np.zeros_like(on)
    prev_on[:, 1:] = on[:, :-1]
    next_on = np.zeros_like(on)
    next_on[:, :-1] = on[:, 1:]
    st = np.maximum.accumulate(np.where(on & ~prev_on, pos, -1), axis=1)
    en = np.minimum.accumulate(np.where(on & ~next_on, pos, R)[:, ::-1], axis=1)[:, ::-1]
    centre = 0.5 * (st + en)
    dist = np.where(on, np.abs(centre - target), np.inf)
    best = dist.argmin(axis=1)
    rows = np.arange(C)
    out: List[Optional[Tuple[float, float]]] = []
    for c, b, d in zip(rows.tolist(), best.tolist(), dist[rows, best].tolist()):
        out.append((float(centre[c, b]), float(en[c, b] - st[c, b] + 1) / 2.0) if d <= tol else None)
    return out


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    m = len(ordered) // 2
    return float(ordered[m]) if len(ordered) % 2 else 0.5 * float(ordered[m - 1] + ordered[m])


def _percentiles_u8(values: np.ndarray, qs: Sequence[float]) -> List[float]:
    """Percentiles of uint8 data via a 256-bin histogram (much cheaper than np.percentile)."""
    cum = np.cumsum(np.bincount(values.ravel(), minlength=256))
    total = int(cum[-1])
    return [float(np.searchsorted(cum, max(1, int(math.ceil(q / 100.0 * total))))) for q in qs]


def _ink_on_borders(gray, band, cells_x, top_lines, bottom_lines, vhw: float, hhw: float, span_top: float, span_bot: float,
                    margin: float) -> np.ndarray:
    """Ink written over the printed borders (uint8 0/1, inside ``band`` only).

    A border band covers the line and its blur; a stroke lying on it (the base
    of a 2 along the bottom border, the side of a 0 against the left one) is
    as dark as the printed line in its core but much darker than the line's
    pale edges. Each band row (column, for left/right borders) is compared with
    that line's own tone at that offset: the 70th percentile along the line,
    which a stroke covering part of it does not move.
    """
    H, W = gray.shape[:2]
    expected = np.full(gray.shape, 255.0, np.float32)
    for idx, (cx0, cx1, _l, _r, located) in enumerate(cells_x):
        c0, c1 = int(max(0, math.floor(cx0 - vhw - 1))), int(min(W, math.ceil(cx1 + vhw + 2)))
        if c1 - c0 < 3:
            continue
        for line in (top_lines[idx], bottom_lines[idx]):
            if line is None:
                continue
            a, b = int(max(0, math.floor(line[0] - hhw - 1))), int(min(H, math.ceil(line[0] + hhw + 1) + 1))
            if b > a:
                tone = np.percentile(gray[a:b, c0:c1], 70, axis=1).astype(np.float32)
                expected[a:b, c0:c1] = np.minimum(expected[a:b, c0:c1], tone[:, None])
        r0, r1 = int(max(0, span_top)), int(min(H, span_bot))
        if r1 - r0 < 3:
            continue
        for bit, xc in ((1, cx0), (2, cx1)):
            if located & bit:
                a, b = int(max(0, math.floor(xc - vhw - 1))), int(min(W, math.ceil(xc + vhw + 1) + 1))
                if b > a:
                    tone = np.percentile(gray[r0:r1, a:b], 70, axis=0).astype(np.float32)
                    expected[r0:r1, a:b] = np.minimum(expected[r0:r1, a:b], tone[None, :])
    return cv2.bitwise_and((gray.astype(np.float32) < expected - margin).astype(np.uint8), band)


def _with_faint_strokes(gray: np.ndarray, clean: np.ndarray, band: np.ndarray, margin: float, stroke_max: int) -> np.ndarray:
    """``clean`` plus the faint parts of its strokes (hysteresis thresholding).

    A stroke that is partly lighter than the rest (pen pressure, a stroke
    written over a shaded box) has parts between the ink threshold and the
    paper: thresholded alone, the tail of a "2" vanishes and it reads "7", an
    "0" breaks open. Those parts are added when they are darker than their
    LOCAL background by ``margin`` (a grey black-hat over ``stroke_max`` px,
    wider than any pen stroke) and connected to ink. Judged against the local
    background, the shading of a box or a tinted comb is never ink: it is not
    darker than itself; a faint speck that touches no ink joins nothing.
    """
    k = max(5, int(stroke_max) | 1)
    darker = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    weak = cv2.subtract(_below(cv2.bitwise_not(darker), 255.0 - margin), band)
    count, labels = cv2.connectedComponents(weak, connectivity=8)
    if count <= 1:
        return clean
    keep = np.zeros(count, np.uint8)
    keep[np.unique(labels[clean.view(bool)])] = 1
    keep[0] = 0
    return cv2.bitwise_or(clean, keep[labels])


def _below(gray: np.ndarray, level: float) -> np.ndarray:
    """uint8 0/1 mask of ``gray < level`` (cv2.threshold: fast and releases the GIL)."""
    t = math.ceil(level) - 1  # gray < level  <=>  gray <= ceil(level) - 1 for integer gray
    if t < 0:
        return np.zeros(gray.shape, np.uint8)
    return cv2.threshold(gray, float(min(t, 255)), 1, cv2.THRESH_BINARY_INV)[1]


def _levels(gray: np.ndarray) -> Tuple[float, float]:
    """(paper level, darkest-ink level) of a crop."""
    sample = gray[::2, ::2] if gray.size > 6000 else gray
    paper, dark = _percentiles_u8(sample, (90.0, 1.0))
    return paper, dark


class CombLayout:
    """Located cells plus the cleaned ink mask they are read from.

    ``cells``: (ix0, iy0, ix1, iy1, ex0, ey0, ex1, ey1, sides) per box, the
    interior (inside the borders) and the extended region searched for ink;
    ``sides`` bitmask = borders located (1 left, 2 right, 4 top, 8 bottom).
    """

    __slots__ = ("cells", "paper", "ink_level", "ink_threshold", "line_level", "found", "mask", "band", "vband")

    def __init__(self, cells, paper, ink_level, ink_threshold, line_level, found, mask, band, vband=None):
        self.cells: List[Tuple[int, ...]] = cells
        self.paper = paper
        self.ink_level = ink_level
        self.ink_threshold = ink_threshold
        self.line_level = line_level
        self.found = found
        self.mask = mask  # uint8 0/1 ink mask with border lines erased and crossings bridged
        self.band = band  # uint8 0/1 border-line bands that were erased
        self.vband = band if vband is None else vband  # the vertical (left/right border) part of ``band``


def segment_comb(gray: np.ndarray, boxes: int, nominal: Sequence[float]) -> CombLayout:
    """Locate ``boxes`` character cells inside ``gray``.

    ``nominal`` = (x0, y0, x1, y1) of the comb as drawn in the template.
    Printed borders refine it: contiguous combs, separated boxes (gaps, dashes
    between groups) and missing/faint borders are handled; a cell whose borders
    cannot be seen falls back to equal division / interpolation.
    """
    H, W = gray.shape[:2]
    n = max(1, int(boxes))
    nx0, ny0, nx1, ny1 = (float(v) for v in nominal)
    pitch = max(2.0, (nx1 - nx0) / n)
    box_h = max(4.0, ny1 - ny0)
    paper, dark = _levels(gray)
    contrast = max(1.0, paper - dark)
    # sensitive enough for light (coloured) printed borders next to dark ink
    line_mask = _below(gray, paper - min(30.0, max(18.0, 0.22 * contrast)))

    # -- vertical borders -----------------------------------------------------
    kv = max(5, int(round(0.30 * box_h)))
    vmask = cv2.dilate(line_mask, np.ones((1, 3), np.uint8))
    vmask = cv2.morphologyEx(vmask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, kv)))
    yb0 = int(max(0, ny0 - 0.2 * box_h))
    yb1 = int(min(H, ny1 + 0.2 * box_h))
    lines = _border_lines(gray, line_mask, vmask, (yb0, yb1), (ny0, ny1), box_h, pitch, kv, paper)

    # -- horizontal borders (computed once, sampled per cell) -------------------
    kh = max(5, int(round(0.30 * min(pitch, box_h * 1.2))))
    hmask = cv2.dilate(line_mask, np.ones((3, 1), np.uint8))
    hmask = cv2.morphologyEx(hmask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (kh, 1)))

    cells_x = _cells_from_lines(lines, n, nx0, pitch)
    found = sum(1 for c in cells_x if c[4] == 3)
    tops: List[Optional[Tuple[float, float]]] = []
    bottoms: List[Optional[Tuple[float, float]]] = []
    tol = 0.32 * box_h
    hcum = np.cumsum(hmask, axis=1, dtype=np.int32)
    bands_y = []
    for yc in (ny0, ny1):
        r0 = int(max(0, math.floor(yc - tol - 4)))
        r1 = int(min(H, math.ceil(yc + tol + 4)))
        bands_y.append((r0, r1, yc))
    # A printed top/bottom border runs from the left border to the right one;
    # a handwritten stroke (the base of a 2, the bar of a 7) does not.
    a_cols = np.array([int(max(0, round(c[0] + 0.06 * (c[1] - c[0])))) for c in cells_x])
    b_cols = np.array([int(min(W, round(c[1] - 0.06 * (c[1] - c[0])))) for c in cells_x])
    valid = (b_cols - a_cols) >= 3
    a_safe = np.clip(a_cols, 0, W - 1)
    b_safe = np.clip(b_cols, 1, W)
    results = []
    for r0, r1, yc in bands_y:
        if r1 - r0 < 2 or not valid.any():
            results.append([None] * len(cells_x))
            continue
        block = hcum[r0:r1]
        left = np.where(a_safe > 0, block[:, np.maximum(a_safe - 1, 0)], 0)
        prof = ((block[:, b_safe - 1] - left) / np.maximum(1, b_safe - a_safe)).T  # cells x rows
        prof[~valid] = 0
        near = _nearest_runs(prof, yc - r0, 0.85, tol)
        results.append([None if f is None else (f[0] + r0, f[1]) for f in near])
    tops, bottoms = results[0], results[1]
    centres_x = [0.5 * (c[0] + c[1]) for c in cells_x]
    top_lines = _consensus(tops, centres_x, box_h)
    bottom_lines = _consensus(bottoms, centres_x, box_h)

    # -- erase located border lines, then re-bridge strokes that cross them -----
    vband = np.zeros_like(line_mask)
    hband = np.zeros_like(line_mask)
    hws = [c[2] for c in cells_x if c[4] & 1] + [c[3] for c in cells_x if c[4] & 2]
    vhw = min(_median(hws) if hws else 1.5, max(1.5, 0.09 * pitch))
    thw = [r[1] for r in top_lines + bottom_lines if r is not None]
    hhw = min(_median(thw) if thw else 1.5, max(1.5, 0.09 * box_h))
    span_top = min([r[0] for r in top_lines if r is not None] or [ny0]) - hhw - 2
    span_bot = max([r[0] for r in bottom_lines if r is not None] or [ny1]) + hhw + 2
    for idx, (cx0, cx1, _, _, located) in enumerate(cells_x):
        for bit, xc in ((1, cx0), (2, cx1)):
            if located & bit:
                # the measured run already includes the 1-px dilation: +1 px safety only
                a = int(max(0, math.floor(xc - vhw - 1)))
                b = int(min(W, math.ceil(xc + vhw + 1) + 1))
                vband[int(max(0, span_top)) : int(min(H, span_bot)), a:b] = 1
        for line in (top_lines[idx], bottom_lines[idx]):
            if line is not None:
                a = int(max(0, math.floor(line[0] - hhw - 1)))
                b = int(min(H, math.ceil(line[0] + hhw + 1) + 1))
                hband[a:b, int(max(0, cx0 - vhw - 1)) : int(min(W, cx1 + vhw + 2))] = 1
    band = cv2.bitwise_or(vband, hband)
    # Ink tone from the dark pixels outside the border bands: black printed
    # borders must not make lighter (blue / pencil) ink look like background.
    ink_dark = dark
    if band.any():
        outside = gray[cv2.subtract(line_mask, band).view(bool)]
        if outside.size >= 30:
            ink_dark = max(dark, _percentiles_u8(outside, (2.0,))[0])
    ink_threshold = paper - max(35.0, 0.45 * max(1.0, paper - ink_dark))
    ink = _below(gray, ink_threshold)
    line_level = dark
    clean = cv2.subtract(ink, band)  # ink outside the border bands (0/1 saturating)
    if BORDER_INK_FRACTION > 0 and band.any():
        on_lines = _ink_on_borders(gray, band, cells_x, top_lines, bottom_lines, vhw, hhw, span_top, span_bot,
                                   max(BORDER_INK_MIN, BORDER_INK_FRACTION * max(1.0, paper - ink_dark)))
        # ... but not a piece of printed line (two blurred borders merging into a
        # darker one, a slightly tilted or mislocated border): straight runs along
        # the band are line, a stroke crossing or lying on it is shorter.
        lv_o, lh_o = max(5, int(BORDER_LINE_RUN * box_h)), max(5, int(BORDER_LINE_RUN * pitch))
        on_lines = cv2.subtract(on_lines, cv2.bitwise_or(cv2.morphologyEx(on_lines, cv2.MORPH_OPEN, np.ones((lv_o, 1), np.uint8)),
                                                         cv2.morphologyEx(on_lines, cv2.MORPH_OPEN, np.ones((1, lh_o), np.uint8))))
        clean = cv2.bitwise_or(clean, on_lines)
    if WEAK_INK_FRACTION > 0:
        clean = _with_faint_strokes(gray, clean, band, max(WEAK_INK_MIN, WEAK_INK_FRACTION * max(1.0, paper - ink_dark)),
                                    int(round(0.35 * min(box_h, pitch))))
    if band.any():
        # Inside the border bands keep only pixels clearly darker than the
        # printed line itself: ink written over a light/coloured border stays,
        # a black border (same tone as the ink) is erased completely.
        band_px = gray[cv2.bitwise_and(band, line_mask).view(bool)]
        if band_px.size >= 20:
            line_level = _percentiles_u8(band_px, (30.0,))[0]
            separation = line_level - dark
            if separation > 40.0:
                over = cv2.bitwise_and(_below(gray, line_level - 0.5 * separation), band)
                # ... but not where two blurred borders merge into a darker line.
                lv = max(5, int(0.85 * box_h))
                lh = max(5, int(0.85 * pitch))
                over_lines = cv2.bitwise_or(
                    cv2.morphologyEx(over, cv2.MORPH_OPEN, np.ones((lv, 1), np.uint8)),
                    cv2.morphologyEx(over, cv2.MORPH_OPEN, np.ones((1, lh), np.uint8)),
                )
                clean = cv2.bitwise_or(clean, cv2.subtract(over, over_lines))
        # Re-join strokes that cross a top/bottom border (tall characters
        # overshooting the box). Left/right borders are not bridged: what lies
        # beyond them belongs to the neighbour box or a printed separator.
        if hband.any():
            kv_b = int(2 * math.ceil(hhw + 1) + 3)
            bridged = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, np.ones((kv_b, 1), np.uint8))
            clean = cv2.bitwise_or(clean, cv2.bitwise_and(bridged, hband))

    # -- cell rectangles -----------------------------------------------------------
    cells: List[Tuple[int, ...]] = []
    for idx, (cx0, cx1, _lhw, _rhw, located) in enumerate(cells_x):
        width = max(2.0, cx1 - cx0)
        tl, bl = top_lines[idx], bottom_lines[idx]
        flags = located & 3
        top = ny0 if tl is None else tl[0]
        bottom = ny1 if bl is None else bl[0]
        if tl is not None:
            flags |= 4
        if bl is not None:
            flags |= 8
        hgt = max(2.0, bottom - top)
        m_x = max(1.0, 0.05 * width)
        m_y = max(1.0, 0.05 * hgt)
        ix0 = cx0 + (vhw + m_x if flags & 1 else 0.07 * width)
        ix1 = cx1 - (vhw + m_x if flags & 2 else 0.07 * width)
        iy0 = top + (hhw + m_y if flags & 4 else 0.07 * hgt)
        iy1 = bottom - (hhw + m_y if flags & 8 else 0.07 * hgt)
        ex0, ex1 = cx0 - 0.18 * width, cx1 + 0.18 * width
        ey0, ey1 = top - 0.3 * hgt, bottom + 0.3 * hgt
        r = [int(math.floor(ix0)), int(math.floor(iy0)), int(math.ceil(ix1)), int(math.ceil(iy1)),
             int(math.floor(ex0)), int(math.floor(ey0)), int(math.ceil(ex1)), int(math.ceil(ey1))]
        r[0], r[4] = max(0, r[0]), max(0, r[4])
        r[1], r[5] = max(0, r[1]), max(0, r[5])
        r[2], r[6] = min(W, r[2]), min(W, r[6])
        r[3], r[7] = min(H, r[3]), min(H, r[7])
        if r[2] - r[0] < 3 or r[3] - r[1] < 3:  # degenerate: nominal slot
            r[0], r[2] = int(max(0, cx0)), int(min(W, max(cx0 + 3, cx1)))
            r[1], r[3] = int(max(0, ny0)), int(min(H, max(ny0 + 3, ny1)))
        r[4], r[5] = min(r[4], r[0]), min(r[5], r[1])
        r[6], r[7] = max(r[6], r[2]), max(r[7], r[3])
        cells.append(tuple(r) + (flags,))
    return CombLayout(cells, paper, ink_dark, ink_threshold, line_level, found, clean, band, vband)


def _border_lines(gray, line_mask, vmask, band_rows, comb_rows, box_h: float, pitch: float, kv: int, paper: float):
    """Printed left/right box borders in a comb crop: [(centre, half_width, peak)]."""
    yb0, yb1 = band_rows
    band = vmask[yb0:yb1]
    lines = _runs(band.sum(axis=0, dtype=np.float32) / box_h, 0.55)
    if not lines:
        return []
    # Separated boxes with a narrow gap: the right border of one box and the
    # left border of the next merge into one wide run once dilated.
    lines = _split_double_borders(lines, gray, line_mask[yb0:yb1], comb_rows, kv, box_h, pitch, paper)
    # Printed borders run the full box height, continuously from the top
    # border to the bottom one; handwriting strokes (the stem of a 1/4/7) are
    # shorter or broken, so measure the longest unbroken vertical run.
    start, end, longest = _spans(band, lines, box_h)
    # Printed borders of one comb share a thickness; a heavy or slanted stroke
    # gives a much wider run. The reference thickness comes from the
    # full-height runs (the borders), not from short handwriting strokes,
    # which are thinner and would make every printed border look "heavy".
    tall = [i for i in range(len(lines)) if longest[i] >= 0.78]
    widths = sorted(lines[i][1] for i in tall) if len(tall) >= 2 else sorted(r[1] for r in lines)
    thin = widths[len(widths) // 4]
    keep = [i for i, r in enumerate(lines) if r[1] <= max(3.0, 0.22 * pitch) and r[1] <= 1.8 * thin + 1.0]
    # ... and all start at the top border and end at the bottom one: a stroke
    # running past the box (the stem of a 6 or a 7 beside a border) does not.
    cand = [i for i in keep if longest[i] >= 0.78]
    if len(cand) >= 3:
        top = _median([start[i] for i in cand])
        bottom = _median([end[i] for i in cand])
        lim = 0.12 * box_h + 1.0
        keep = [i for i in keep if longest[i] < 0.78 or (abs(start[i] - top) <= lim and abs(end[i] - bottom) <= lim)]
    if not keep:
        return []
    # borders of one comb are all about equally continuous (full height)
    cut = max(0.78, 0.88 * max(longest[i] for i in keep))
    return [lines[i] for i in keep if longest[i] >= cut]


def _spans(band: np.ndarray, lines, box_h: float):
    """Per line: (first row, last row, length in box heights) of the longest
    unbroken vertical run in its +-1 px core."""
    if not lines:
        return [], [], []
    W = band.shape[1]
    centres = np.clip(np.round([r[0] for r in lines]).astype(np.int64), 1, W - 2)
    cores = np.maximum(np.maximum(band[:, centres - 1], band[:, centres]), band[:, centres + 1])
    idx = np.arange(cores.shape[0])[:, None]
    last_off = np.maximum.accumulate(np.where(cores == 0, idx, -1), axis=0)
    run = idx - last_off  # length of the unbroken run ending at each row
    end = run.argmax(axis=0)
    length = run[end, np.arange(run.shape[1])]
    start = end - length + 1
    return start.tolist(), end.tolist(), (length / box_h).tolist()


def _split_double_borders(lines, gray, raw_band: np.ndarray, comb_rows, kv: int, box_h: float, pitch: float, paper: float):
    """Split runs that are two printed borders a few pixels apart.

    Boxes printed with a narrow gap (e.g. 4 px between the boxes of a date
    group) give two parallel borders that merge into one wide run once the
    line mask is dilated; the thickness test would then drop both and the
    boxes would not be located. Such a run is split at its two darkest
    columns when the paper shows between them (column lightness taken over
    the box interior rows, where handwriting crosses only a few rows), both
    lines start and end where the printed box does (within 10 % of the box
    height) and the comb's double borders share one spacing. A handwriting
    stroke beside a border (the stem of a 6 or a 7) starts or ends elsewhere.
    """
    wide = [i for i, r in enumerate(lines) if r[1] >= 2.5]
    if not wide:
        return lines
    ny0, ny1 = comb_rows
    r0 = int(max(0, round(ny0 + 0.25 * box_h)))
    r1 = int(min(gray.shape[0], round(ny1 - 0.25 * box_h)))
    if r1 - r0 < 3:
        return lines
    raw = cv2.morphologyEx(raw_band, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, kv)))
    tol = max(2.0, 0.1 * box_h)
    splits = {}
    for i in wide:
        centre, half, peak = lines[i]
        a = int(max(1, math.floor(centre - half)))
        b = int(min(gray.shape[1] - 1, math.ceil(centre + half) + 1))
        if b - a < 5:
            continue
        cols = np.sort(gray[r0:r1, a:b], axis=0)[int(0.75 * (r1 - r0 - 1))].astype(np.float32)
        minima = [k for k in range(1, cols.size - 1) if cols[k] <= cols[k - 1] and cols[k] <= cols[k + 1]]
        if len(minima) < 2:
            continue
        m1, m2 = sorted(sorted(minima, key=lambda k: cols[k])[:2])
        if m2 - m1 < 3 or (m2 - m1) > 0.4 * pitch:
            continue
        ridge = float(cols[m1 : m2 + 1].max())
        valley = max(float(cols[m1]), float(cols[m2]))
        if ridge - valley < max(6.0, 0.25 * (paper - min(float(cols[m1]), float(cols[m2])))):
            continue
        mid = m1 + int(np.argmax(cols[m1 : m2 + 1]))
        ends = []
        for m in (m1, m2):
            rows = np.flatnonzero(raw[:, max(0, a + m - 1) : a + m + 2].any(axis=1))
            if rows.size == 0:
                break
            ends.append((int(rows[0]), int(rows[-1])))
        if len(ends) == 2 and abs(ends[0][0] - ends[1][0]) <= tol and abs(ends[0][1] - ends[1][1]) <= tol:
            left_half = max(1.0, (a + mid - (centre - half)) / 2.0)
            right_half = max(1.0, ((centre + half) - (a + mid)) / 2.0)
            splits[i] = [(float(a + m1), left_half, peak), (float(a + m2), right_half, peak)]
    if len(splits) >= 2:  # the double borders of one comb are all equally far apart
        gaps = {i: q[1][0] - q[0][0] for i, q in splits.items()}
        med = _median(list(gaps.values()))
        splits = {i: q for i, q in splits.items() if abs(gaps[i] - med) <= max(1.5, 0.25 * med)}
    out = []
    for i, run in enumerate(lines):
        out.extend(splits.get(i, [run]))
    return out


def _consensus(runs, xs, box_h: float) -> List[Optional[Tuple[float, float]]]:
    """Comb-wide agreement on a top or bottom border: (centre, half width) per cell.

    A cell whose own run disagrees with the line fitted through the others
    (e.g. the bar of a 7 merged with the border) takes the fitted value.
    """
    n = len(runs)
    located = [(xs[i], r[0], r[1]) for i, r in enumerate(runs) if r is not None]
    if len(located) < max(1, (n + 1) // 2):  # a printed border spans the comb, not one cell
        return [None] * n
    med_c = _median([q[1] for q in located])
    med_h = _median([q[2] for q in located])
    inl = [q for q in located if abs(q[1] - med_c) <= 0.12 * box_h and q[2] <= 1.6 * med_h + 1.0]
    if len(inl) >= 3:
        mx = sum(q[0] for q in inl) / len(inl)
        my = sum(q[1] for q in inl) / len(inl)
        sxx = sum((q[0] - mx) ** 2 for q in inl)
        slope = sum((q[0] - mx) * (q[1] - my) for q in inl) / sxx if sxx > 1e-9 else 0.0
        icpt = my - slope * mx
    elif inl:
        slope, icpt = 0.0, _median([q[1] for q in inl])
    else:
        slope, icpt = 0.0, med_c
    hw = _median([q[2] for q in inl]) if inl else med_h
    out: List[Optional[Tuple[float, float]]] = []
    for i in range(n):
        expected = float(slope * xs[i] + icpt)
        r = runs[i]
        if r is not None and abs(r[0] - expected) <= 0.06 * box_h + 1.0 and r[1] <= 1.6 * hw + 1.0:
            out.append((r[0], r[1]))
        else:
            out.append((expected, hw))
    return out


def _schedule_cells(xs: Sequence[float], width: float, tol: float) -> List[Tuple[int, int]]:
    """Max set of non-overlapping line pairs (i, j) whose spacing is ``width`` +- tol.

    Weighted interval scheduling over the sorted line positions; neighbouring
    cells may share a border line (contiguous comb). Ties prefer the pairs
    closest to ``width``.
    """
    L = len(xs)
    # score of the best selection ending at or before line idx; a pair that
    # encloses other lines is worth less (a real box rarely contains a
    # full-height line; a pitch-wide pair of separated boxes always does)
    best = [0.0] * L
    back: List[Optional[Tuple[int, int]]] = [None] * L
    for j in range(L):
        cur, arg = (best[j - 1] if j else 0.0), None
        for i in range(j - 1, -1, -1):
            d = xs[j] - xs[i]
            if d > (1 + tol) * width:
                break
            if d >= (1 - tol) * width:
                cand = best[i] + 1.0 - 0.6 * (j - i - 1) - 0.3 * abs(d - width) / width
                if cand > cur + 1e-9:
                    cur, arg = cand, (i, j)
        best[j] = cur
        back[j] = arg
    cells: List[Tuple[int, int]] = []
    j = L - 1
    while j >= 0:
        pair = back[j]
        if pair is None:
            j -= 1
        else:
            cells.append(pair)
            j = pair[0]  # a contiguous neighbour may end on this cell's left border
    return cells[::-1]


def _cells_from_lines(lines, n: int, nx0: float, pitch: float):
    """Turn border lines into ``n`` cells: [(x0, x1, left_half_w, right_half_w, flags)].

    flags bit0 = left border seen, bit1 = right border seen.
    """
    nominal = [(nx0 + k * pitch, nx0 + (k + 1) * pitch) for k in range(n)]
    if len(lines) < 2:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    xs = [r[0] for r in lines]
    L = len(xs)
    # Fast paths: a clean contiguous comb (n+1 equally spaced borders) or n
    # clean separated boxes (2n borders, equal widths) need no search.
    if L == n + 1:
        d = [xs[i + 1] - xs[i] for i in range(n)]
        md = _median(d)
        if abs(md - pitch) <= 0.15 * pitch and all(abs(v - md) <= 0.12 * md for v in d):
            return [(xs[i], xs[i + 1], lines[i][1], lines[i + 1][1], 3) for i in range(n)]
    if L == 2 * n and n > 1:
        wds = [xs[2 * i + 1] - xs[2 * i] for i in range(n)]
        gaps = [xs[2 * i + 2] - xs[2 * i + 1] for i in range(n - 1)]
        mw = _median(wds)
        if (
            0.45 * pitch <= mw <= 1.05 * pitch
            and all(abs(v - mw) <= 0.12 * mw for v in wds)
            and all(0 < g < 0.8 * mw for g in gaps)
            and abs(xs[-1] - xs[0] - n * pitch) <= 0.12 * n * pitch
        ):
            return [(xs[2 * i], xs[2 * i + 1], lines[2 * i][1], lines[2 * i + 1][1], 3) for i in range(n)]
    # Candidate box widths: distances between lines up to two apart (one
    # spurious stroke "line" may sit between two real borders).
    cand = sorted(
        (
            xs[j] - xs[i]
            for i in range(L)
            for j in range(i + 1, min(L, i + 4))
            if 0.45 * pitch <= xs[j] - xs[i] <= 1.35 * pitch
        ),
        key=lambda w: abs(w - pitch),  # the nominal pitch first: a clean comb exits early
    )
    if not cand:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    widths_tried: List[float] = []
    best = None
    for c in cand:
        if any(abs(c - w) <= 0.05 * w for w in widths_tried):
            continue
        if best is not None and best[3]:
            break  # every box found, none enclosing a line, extent matches the template
        widths_tried.append(c)
        cells = _schedule_cells(xs, c, 0.16)
        if not cells:
            continue
        cw = float(np.median([xs[j] - xs[i] for i, j in cells]))
        lo, hi = nx0 - 0.4 * pitch, nx0 + (n + 0.4) * pitch
        cells = [(i, j) for i, j in _schedule_cells(xs, cw, 0.18) if lo <= 0.5 * (xs[i] + xs[j]) <= hi]
        if not cells:
            continue
        err = sum(abs(xs[j] - xs[i] - cw) for i, j in cells) / len(cells)
        enclosed = sum(j - i - 1 for i, j in cells)
        # where the cells sit relative to the template's comb (both ends)
        span = abs(xs[cells[0][0]] - nx0) / pitch
        span_r = abs(xs[cells[-1][1]] - (nx0 + n * pitch)) / pitch
        # More boxes than the template has means the "lines" include strokes
        # (half-boxes); a box enclosing a full-height line is suspicious too.
        score = (
            min(len(cells), n) - 1.0 * max(0, len(cells) - n) - 0.45 * enclosed
            - 0.3 * min(span, span_r) - 0.5 * err / cw
        )
        if len(cells) == n:  # all boxes found: their extent should match the template's comb width
            extent = xs[cells[-1][1]] - xs[cells[0][0]]
            score -= 3.0 * abs(extent - n * pitch) / (n * pitch)
        if best is None or score > best[0]:
            best = (score, cw, cells, len(cells) == n and enclosed == 0 and score >= n - 0.3)
    if best is None:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    cell_w = best[1]
    detected = [(lines[i][0], lines[j][0], lines[i][1], lines[j][1]) for i, j in best[2]]

    # Order-preserving assignment of detected cells to the n slots (edit-distance DP).
    centres = [0.5 * (d[0] + d[1]) for d in detected]
    slots = [0.5 * (a + b) for a, b in nominal]
    m = len(detected)
    skip_cell, skip_slot = 0.65, 0.5
    cost = np.full((m + 1, n + 1), 1e18)
    move = np.zeros((m + 1, n + 1), np.int8)
    cost[0, :] = np.arange(n + 1) * skip_slot
    cost[:, 0] = np.arange(m + 1) * skip_cell
    move[0, 1:] = 2
    move[1:, 0] = 1
    for i in range(1, m + 1):
        for k in range(1, n + 1):
            match = cost[i - 1, k - 1] + min(2.0, abs(centres[i - 1] - slots[k - 1]) / pitch)
            drop = cost[i - 1, k] + skip_cell
            empty = cost[i, k - 1] + skip_slot
            if match <= drop and match <= empty:
                cost[i, k], move[i, k] = match, 0
            elif drop <= empty:
                cost[i, k], move[i, k] = drop, 1
            else:
                cost[i, k], move[i, k] = empty, 2
    assigned: List[Optional[int]] = [None] * n
    i, k = m, n
    while i > 0 or k > 0:
        mv = move[i, k]
        if i > 0 and k > 0 and mv == 0:
            assigned[k - 1] = i - 1
            i, k = i - 1, k - 1
        elif i > 0 and (k == 0 or mv == 1):
            i -= 1
        else:
            k -= 1

    known = [k for k in range(n) if assigned[k] is not None]
    if not known:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    if len(known) >= 2:
        steps = [
            (centres[assigned[b]] - centres[assigned[a]]) / (b - a)  # type: ignore[index]
            for a, b in zip(known, known[1:])
        ]
        step = float(np.median(steps))
    elif n > 1:
        # one located box: assume the comb spans the template rect (works for
        # contiguous combs and for separated boxes with gaps)
        step = max(cell_w, (n * pitch - cell_w) / (n - 1))
    else:
        step = pitch
    half_hw = float(np.median([d[2] for d in detected] + [d[3] for d in detected]))
    out = []
    for k in range(n):
        j = assigned[k]
        if j is not None:
            d = detected[j]
            out.append((d[0], d[1], d[2], d[3], 3))
            continue
        left = [q for q in known if q < k]
        right = [q for q in known if q > k]
        if left and right:
            a, b = left[-1], right[0]
            ca, cb = centres[assigned[a]], centres[assigned[b]]  # type: ignore[index]
            centre = ca + (cb - ca) * (k - a) / (b - a)
        elif left:
            centre = centres[assigned[left[-1]]] + step * (k - left[-1])  # type: ignore[index]
        else:
            centre = centres[assigned[right[0]]] - step * (right[0] - k)  # type: ignore[index]
        # Reuse a printed border that sits where this cell should start / end.
        x0, x1, flags, lhw, rhw = centre - cell_w / 2, centre + cell_w / 2, 0, half_hw, half_hw
        for line in lines:
            if abs(line[0] - x0) <= 0.15 * cell_w:
                x0, lhw, flags = line[0], line[1], flags | 1
            if abs(line[0] - x1) <= 0.15 * cell_w:
                x1, rhw, flags = line[0], line[1], flags | 2
        out.append((x0, x1, lhw, rhw, flags))
    return out


# ---------------------------------------------------------------------------
# Cell -> 28x28 glyph
# ---------------------------------------------------------------------------


def cell_to_glyph(gray: np.ndarray, layout: CombLayout, cell: Sequence[int]) -> Tuple[Optional[np.ndarray], float]:
    """Normalise one located cell to an MNIST-style glyph.

    Returns ``(glyph_28x28_uint8 or None if blank, ink_ratio)``.
    """
    soft, ratio = cell_ink(gray, layout, cell)
    if soft is None:
        return None, ratio
    gh, gw = soft.shape
    s = GLYPH_BOX / float(max(gh, gw))
    nw, nh = max(1, int(round(gw * s))), max(1, int(round(gh * s)))
    small = cv2.resize(soft, (nw, nh), interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR)
    cols = small.sum(axis=0, dtype=np.float32)
    total = float(cols.sum())
    if total <= 1e-6:
        return None, ratio
    cx = float(cols @ np.arange(nw, dtype=np.float32)) / total
    cy = float(small.sum(axis=1, dtype=np.float32) @ np.arange(nh, dtype=np.float32)) / total
    oy = min(max(int(round(GLYPH_SIZE / 2.0 - 0.5 - cy)), 0), GLYPH_SIZE - nh)
    ox = min(max(int(round(GLYPH_SIZE / 2.0 - 0.5 - cx)), 0), GLYPH_SIZE - nw)
    glyph = np.zeros((GLYPH_SIZE, GLYPH_SIZE), np.uint8)
    glyph[oy : oy + nh, ox : ox + nw] = small
    return glyph, ratio


TOKEN_SIZE = (32, 64)  # height, width of a whole-box token (class reader input)


def token_image(soft: np.ndarray) -> np.ndarray:
    """A cell's cleaned ink (cell_ink) as the class reader's input: aspect kept,
    fitted in 28 x 60 and centred in a 32 x 64 image (uint8, ink bright)."""
    h, w = TOKEN_SIZE
    gh, gw = soft.shape
    s = min((h - 4) / float(gh), (w - 4) / float(gw))
    nw, nh = max(1, int(round(gw * s))), max(1, int(round(gh * s)))
    small = cv2.resize(soft, (nw, nh), interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR)
    out = np.zeros((h, w), np.uint8)
    oy, ox = (h - nh) // 2, (w - nw) // 2
    out[oy : oy + nh, ox : ox + nw] = small
    return out


def cell_ink(gray: np.ndarray, layout: CombLayout, cell: Sequence[int]) -> Tuple[Optional[np.ndarray], float]:
    """The handwriting of one located cell, cleaned (borders, neighbours' strokes,
    label text and specks removed): ``(ink crop uint8, paper 0 to ink 255, or None
    if blank; ink_ratio)``.
    """
    ix0, iy0, ix1, iy1, ex0, ey0, ex1, ey1, sides = (int(v) for v in cell)
    iw, ih = ix1 - ix0, iy1 - iy0
    if iw < 3 or ih < 3:
        return None, 0.0
    mask = layout.mask[ey0:ey1, ex0:ex1]
    cell_area = float(iw * ih)
    rx0, ry0, rx1, ry1 = ix0 - ex0, iy0 - ey0, ix1 - ex0, iy1 - ey0  # interior in region coords
    if int(mask[ry0:ry1, rx0:rx1].sum()) < max(4, 0.004 * cell_area):
        return None, 0.0
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count <= 1:
        return None, 0.0
    # Few components per cell: plain Python on .tolist() beats numpy on tiny arrays.
    inside = np.bincount(labels[ry0:ry1, rx0:rx1].ravel(), minlength=count).tolist()
    rows = stats.tolist()
    min_area = max(3.0, 0.0025 * cell_area)
    region_w = mask.shape[1]
    thin_lim_x = max(2.0, (0.1 if sides & 3 == 3 else 0.16) * iw)
    thin_lim_y = max(2.0, (0.1 if sides & 12 == 12 else 0.16) * ih)
    keep: List[int] = []
    for i in range(1, count):
        x, y, cw, ch, area = rows[i]
        ins = inside[i]
        # mostly outside this box (neighbour's ink, label text, border remnant) or a speck
        if ins < 0.5 * min_area or ins < 0.35 * area or area < min_area:
            continue
        # the part inside the interior, relative to the interior
        bx0, bx1 = max(x, rx0), min(x + cw, rx1)
        by0, by1 = max(y, ry0), min(y + ch, ry1)
        bw, bh = bx1 - bx0, by1 - by0
        gap_l, gap_r, gap_t, gap_b = bx0 - rx0, rx1 - bx1, by0 - ry0, ry1 - by1
        near_lr = gap_l <= 0.2 * iw or gap_r <= 0.2 * iw
        near_tb = gap_t <= 0.2 * ih or gap_b <= 0.2 * ih
        # border remnant (a border the segmenter did not locate): thin, long,
        # hugging a side; stricter where the border was located (it is erased)
        if bw <= thin_lim_x and near_lr and bh >= 0.7 * ih and (gap_l <= 1 or gap_r <= 1 or not sides & 3):
            continue
        if bh <= thin_lim_y and near_tb and bw >= 0.7 * iw and (gap_t <= 1 or gap_b <= 1 or not sides & 12):
            continue
        # guide line across the whole cell
        if bw >= 0.92 * iw and bh <= max(2.0, 0.1 * ih):
            continue
        if bh >= 0.92 * ih and bw <= max(2.0, 0.08 * iw) and near_lr:
            continue
        # a stroke running off the search region sideways continues into the
        # neighbour box: unless much of it lies in this box it is the neighbour's
        if (x <= 0 or x + cw >= region_w) and ins < 0.1 * cell_area:
            continue
        if sides & 3 and area < 0.12 * cell_area and cw <= 0.6 * iw and _is_spill(layout, cell, rows[i], labels, i):
            continue
        keep.append(i)
    if not keep:
        return None, 0.0
    main = max(rows[i][4] for i in keep)
    keep = [i for i in keep if rows[i][4] >= max(min_area, 0.06 * main)]
    x0 = min(rows[i][0] for i in keep)
    y0 = min(rows[i][1] for i in keep)
    x1 = max(rows[i][0] + rows[i][2] for i in keep)
    y1 = max(rows[i][1] + rows[i][3] for i in keep)
    ratio = float(sum(min(inside[i], rows[i][4]) for i in keep)) / cell_area
    extent = max(x1 - x0, y1 - y0)
    if ratio < BLANK_INK_RATIO or extent < BLANK_EXTENT * min(iw, ih):
        return None, ratio
    bridge = None
    if sides & 3 and len(keep) < count - 1:  # some component left over: maybe a piece beyond the border
        sat, bridge = _satellites(layout, cell, rows, keep, min_area, region_w)
        if sat:
            keep = keep + sat
            x0 = min(x0, min(rows[i][0] for i in sat))
            y0 = min(y0, min(rows[i][1] for i in sat))
            x1 = max(x1, max(rows[i][0] + rows[i][2] for i in sat))
            y1 = max(y1, max(rows[i][1] + rows[i][3] for i in sat))
        else:
            bridge = None
    lut = np.zeros(count, np.uint8)
    lut[keep] = 1
    kept = lut[labels[y0:y1, x0:x1]]
    if bridge is not None:  # close the erased border gap between a stroke and its continuation
        vb = layout.vband[ey0 + y0 : ey0 + y1, ex0 + x0 : ex0 + x1]
        closed = cv2.morphologyEx(kept, cv2.MORPH_CLOSE, np.ones((1, bridge), np.uint8))
        kept = cv2.bitwise_or(kept, cv2.bitwise_and(closed, vb))
    sub = gray[ey0 + y0 : ey0 + y1, ex0 + x0 : ex0 + x1]
    # ink intensity (paper -> 0, the comb's ink core -> 255), kept components only
    gain = 255.0 / max(25.0, layout.paper - layout.ink_level)
    soft = cv2.addWeighted(sub, -gain, sub, 0.0, layout.paper * gain)
    soft = cv2.bitwise_and(soft, soft, mask=kept)
    return soft, ratio


def _satellites(layout: CombLayout, cell, rows, keep: List[int], min_area: float, region_w: int):
    """Pieces of THIS box's character beyond an erased left/right border.

    A stroke that overshoots a black border is cut in two when the border is
    erased; the outer piece is small, ends at the band, does not run on into
    the neighbour box, and faces a kept stroke across the band. Returns
    (component ids, closing width for the band gap).
    """
    ix0, iy0, ix1, iy1, ex0, ey0, ex1, ey1, sides = (int(v) for v in cell)
    iw = ix1 - ix0
    rx0, rx1 = ix0 - ex0, ix1 - ex0
    vb_cols = layout.vband[iy0:iy1, ex0:ex1].any(axis=0)
    out: List[int] = []
    widest = 0
    main = max(rows[i][4] for i in keep)
    kept_set = set(keep)
    for left in (True, False):
        if (left and not sides & 1) or (not left and not sides & 2):
            continue
        cols = np.flatnonzero(vb_cols[:rx0] if left else vb_cols[rx1:])
        if cols.size == 0:
            continue
        b0, b1 = (int(cols[0]), int(cols[-1]) + 1) if left else (rx1 + int(cols[0]), rx1 + int(cols[-1]) + 1)
        inner = [i for i in keep if (rows[i][0] <= b1 + 1 if left else rows[i][0] + rows[i][2] >= b0 - 1)]
        if not inner:
            continue
        for i in range(1, len(rows)):
            if i in kept_set:
                continue
            x, y, cw, ch, area = rows[i]
            if area < min_area or area > 0.6 * main or cw > 0.4 * iw:
                continue
            if left and (x + cw < b0 - 1 or x + cw > b0 + 1 or x <= 0):
                continue
            if not left and (x > b1 + 1 or x < b1 - 1 or x + cw >= region_w):
                continue
            if any(min(y + ch, rows[k][1] + rows[k][3]) - max(y, rows[k][1]) >= 1 for k in inner):
                out.append(i)
                widest = max(widest, b1 - b0)
    return out, widest + 3


def _is_spill(layout: CombLayout, cell, row, labels: Optional[np.ndarray] = None, label: int = 0) -> bool:
    """A piece of a NEIGHBOUR's character crossing a shared left/right border.

    Once the border is erased such a piece is a separate component inside this
    box: small, glued to the erased border, and the stroke continues on the far
    side of the border, in the rows where the piece meets the border. A
    character of this box does not continue there. Only the band glued to the
    piece is crossed: between separated boxes the paper of the gap ends it, so
    the neighbour's own character beyond the gap is not taken for a
    continuation (a thin 1 written against the border stays in its box).
    """
    ix0, iy0, ix1, iy1, ex0, ey0, ex1, ey1, sides = (int(v) for v in cell)
    x, y, cw, ch = row[0], row[1], row[2], row[3]
    rx0, rx1 = ix0 - ex0, ix1 - ex0
    reach = max(12, int(0.4 * (ix1 - ix0)))
    r0, r1 = ey0 + y, ey0 + y + ch
    for left in (True, False):
        if (left and not sides & 1) or (not left and not sides & 2):
            continue
        if (left and x > rx0 + 2) or (not left and x + cw < rx1 - 2):
            continue
        edge = ex0 + (x if left else x + cw)
        # walk across the erased band towards the neighbour
        lo = max(0, edge - reach)
        run = (layout.vband[r0:r1, lo:edge] if left else layout.vband[r0:r1, edge : edge + reach]).any(axis=0)
        nz = np.flatnonzero(run)
        if nz.size == 0:
            continue
        breaks = np.flatnonzero(np.diff(nz) > 1)
        if left:
            first = int(nz[breaks[-1] + 1]) if breaks.size else int(nz[0])  # the band block next to the piece
            if (edge - lo) - 1 - int(nz[-1]) > 2:
                continue  # the piece does not reach the band
            outer = lo + first  # first band column on the neighbour's side
            cols = slice(max(0, outer - 3), outer)
        else:
            last = int(nz[breaks[0]]) if breaks.size else int(nz[-1])
            if int(nz[0]) > 2:
                continue
            outer = edge + last + 1
            cols = slice(outer, outer + 3)
        rows = slice(r0, r1)
        if labels is not None:
            # the rows where the piece meets the border (its two outermost columns)
            c0 = x if left else max(x, x + cw - 2)
            edge_cols = labels[y : y + ch, c0 : c0 + 2] == label
            touch = np.flatnonzero(edge_cols.any(axis=1))
            if touch.size:
                rows = slice(max(0, r0 + int(touch[0]) - 1), r0 + int(touch[-1]) + 2)
        beyond = layout.mask[rows, cols]
        if beyond.size and beyond.any():
            return True
    return False


def extract_glyphs(gray: np.ndarray, boxes: int, nominal: Sequence[float]):
    """Segment a comb crop and normalise every cell. Returns (glyphs, ratios, layout)."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    layout = segment_comb(gray, boxes, nominal)
    glyphs: List[Optional[np.ndarray]] = []
    ratios: List[float] = []
    for cell in layout.cells:
        glyph, ratio = cell_to_glyph(gray, layout, cell)
        glyphs.append(glyph)
        ratios.append(ratio)
    return glyphs, ratios, layout


# ---------------------------------------------------------------------------
# Classification + result
# ---------------------------------------------------------------------------


def _softmax(logits: np.ndarray) -> np.ndarray:
    z = logits - logits.max(axis=1, keepdims=True)
    np.exp(z, out=z)
    z /= z.sum(axis=1, keepdims=True)
    return z


def char_threshold(char: str, charset: str, value_format: Optional[str] = None) -> float:
    """Top-1 probability below which a read character is unsure (see DIGIT_CONFIDENCE, LOW_CONFIDENCE)."""
    if charset == "digits":
        if value_format in DATE_FORMATS:
            return DATE_DIGIT_THRESHOLDS.get(char, LOW_CONFIDENCE)
        if value_format == "full":
            return DIGIT_CONFIDENCE
    return LOW_CONFIDENCE


def date_problem(text: str, value_format: str, today: Optional[datetime.date] = None) -> str:
    """'' when ``text`` (one digit per box) is a real calendar date in the zone's order, else what is wrong.

    8 boxes = 4-digit year (EARLIEST_YEAR up to next year: a later year is a
    misread, e.g. 2025 read as 2075); 6 boxes = 2-digit year (any year).
    """
    order = DATE_FORMATS[value_format]
    if not text.isdigit() or len(text) not in (6, 8):
        return "not a date"
    year_digits = len(text) - 4
    parts: Dict[str, str] = {}
    at = 0
    for part in order:
        size = year_digits if part == "y" else 2
        parts[part] = text[at : at + size]
        at += size
    day, month, year = int(parts["d"]), int(parts["m"]), int(parts["y"])
    if year_digits == 2:
        year += 2000  # only for the leap-year test; a 2-digit year is never out of range
    else:
        latest = (today or datetime.date.today()).year + 1
        if year < EARLIEST_YEAR:
            return f"year {parts['y']} is before {EARLIEST_YEAR}"
        if year > latest:
            return f"year {parts['y']} is in the future"
    if not 1 <= month <= 12:
        return f"month {parts['m']}"
    if day < 1:
        return f"day {parts['d']}"
    if day > calendar.monthrange(year, month)[1]:
        if month == 2 and day == 29:
            return f"29 February {parts['y'] if year_digits == 4 else chr(39) + parts['y']} is not in a leap year"
        return f"day {parts['d']} in {MONTHS[month - 1]}"
    return ""


def _boxes(items: Sequence[str]) -> str:
    """'box 4' / 'boxes 4, 7'."""
    return ("box " if len(items) == 1 else "boxes ") + ", ".join(items)


def compose_result(
    probs: Optional[np.ndarray], glyph_present: Sequence[bool], charset: str, value_format: Optional[str] = None,
    disagree: Optional[Sequence[bool]] = None,
) -> Dict[str, Any]:
    """Zone result from per-cell class probabilities (rows for non-blank cells only).

    Leading/trailing blank boxes are trimmed; an internal blank becomes "?" for
    digits (and marks the zone low) or " " for letters/alnum. A date zone keeps
    every box ("?" for each blank one).

    ``why`` lists the review reasons as [issue code, detail]: "icr_low" (unsure
    characters by box, with the second reading when it is likely: "box 7 is 7
    or 1"), "incomplete" (a blank box inside the value; in a "full" zone, fewer
    filled boxes than boxes) and "icr_date" (a date zone that is not a real
    date, or has a blank box). ``disagree``: per read box (rows of ``probs``),
    the ensemble's models read different characters: that box is unsure too. ``low`` (unsure characters or a blank box
    inside) is kept for callers that only need a yes/no.
    """
    classes = CLASSES[charset]
    present = list(glyph_present)
    if not any(present):
        return {"v": "", "low": False, "conf": 1.0, "chars": [], "blank": True, "why": []}
    dated = value_format in DATE_FORMATS
    first = present.index(True)
    last = len(present) - 1 - present[::-1].index(True)
    filler = "?" if charset == "digits" else " "
    chars: List[Dict[str, Any]] = []
    unsure: List[Tuple[int, str, str]] = []  # (box, read, second reading or "")
    empty: List[str] = []
    row = 0
    for k, has in enumerate(present):
        if has:
            p = probs[row]  # type: ignore[index]
            row += 1
            j = int(p.argmax())
            top = round(float(p[j]), 4)  # judged as shown ("p"), as before
            chars.append({"c": classes[j], "p": top})
            if top < char_threshold(classes[j], charset, value_format) or (disagree is not None and disagree[row - 1]):
                rest = np.array(p, dtype=np.float64)
                rest[j] = -1.0
                alt = int(rest.argmax())
                unsure.append((k + 1, classes[j], classes[alt] if rest[alt] >= ALTERNATIVE_MIN else ""))
        elif dated or first < k < last:
            chars.append({"c": filler, "p": 0.0 if filler == "?" else 1.0})
            if filler == "?":
                empty.append(str(k + 1))
    text = "".join(c["c"] for c in chars)
    conf = min(c["p"] for c in chars)
    why: List[List[str]] = []
    if unsure:
        # "box 7 is 7 or 1; boxes 3, 9 unsure": where to look on the scan and what else it may be
        named = [f"box {box} is {read} or {alt}" for box, read, alt in unsure if alt]
        plain = [str(box) for box, _, alt in unsure if not alt]
        why.append(["icr_low", "; ".join(named + ([_boxes(plain) + " unsure"] if plain else []))])
    if dated:
        problem = _boxes(empty) + " empty" if empty else date_problem(text, value_format)  # type: ignore[arg-type]
        if problem:
            why.append(["icr_date", problem])
    elif value_format == "full" and not all(present):
        why.append(["incomplete", f"{sum(present)} of {len(present)} boxes filled"])
    elif empty:
        why.append(["incomplete", _boxes(empty) + " empty"])
    return {"v": text, "low": bool(unsure or empty), "conf": round(float(conf), 4), "chars": chars, "blank": False, "why": why}


class BoxedIcr:
    """Per-thread boxed-character reader. Construction is free; nets load on first use."""

    def __init__(self, model_dir: Optional[os.PathLike] = None) -> None:
        self.model_dir = Path(model_dir) if model_dir else default_model_dir()
        self._nets: Dict[str, Any] = {}

    @classmethod
    def load(cls, model_dir: Optional[os.PathLike] = None) -> "BoxedIcr":
        reader = cls(model_dir)
        from src.generic.model_assets import encrypted_path

        if any(encrypted_path(reader.model_dir / name).is_file() for name in MODEL_FILES.values()):
            for name in MODEL_FILES.values():
                _model_buffer(reader.model_dir / name)
        return reader

    @staticmethod
    def available(model_dir: Optional[os.PathLike] = None) -> bool:
        folder = Path(model_dir) if model_dir else default_model_dir()
        from src.generic.model_assets import model_present

        return all(model_present(folder / name) for name in MODEL_FILES.values())

    def _net(self, charset: str):
        net = self._nets.get(charset)
        if net is None:
            net = cv2.dnn.readNetFromONNX(_model_buffer(self.model_dir / MODEL_FILES[charset]))
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            self._nets[charset] = net
        return net

    def _forward(self, model: str, blob: np.ndarray, count: int) -> np.ndarray:
        net = self._net(model)
        net.setInput(blob)
        return _softmax(np.asarray(net.forward(), dtype=np.float32).reshape(count, -1))

    def classify(self, glyphs: Sequence[np.ndarray], charset: str) -> np.ndarray:
        """Softmax probabilities for a batch of 28x28 uint8 glyphs (digits: the ensemble's average)."""
        return self.classify_votes(glyphs, charset)[0]

    def classify_votes(self, glyphs: Sequence[np.ndarray], charset: str) -> Tuple[np.ndarray, List[bool]]:
        """``(probabilities, disagree)``: digits are read by both ensemble models (their
        average; ``disagree[i]``: they read glyph i as different digits); letters and
        letters+digits by one model (``disagree`` all False)."""
        if len(glyphs) == 0:
            return np.zeros((0, len(CLASSES[charset])), np.float32), []
        blob = np.stack(glyphs).astype(np.float32)[:, None] * np.float32(1.0 / 255.0)
        if charset != "digits":
            return self._forward(charset, blob, len(glyphs)), [False] * len(glyphs)
        votes = [self._forward(model, blob, len(glyphs)) for model in DIGIT_ENSEMBLE]
        tops = np.stack([v.argmax(axis=1) for v in votes])
        disagree = (tops != tops[0]).any(axis=0).tolist()
        return np.mean(votes, axis=0).astype(np.float32), disagree

    def classify_tokens(self, tokens: Sequence[np.ndarray]) -> np.ndarray:
        """Class-reader probabilities (one per value of CLASS_VALUES) for 32x64 token images (token_image)."""
        if len(tokens) == 0:
            return np.zeros((0, len(CLASS_VALUES)), np.float32)
        blob = np.stack(tokens).astype(np.float32)[:, None] * np.float32(1.0 / 255.0)
        return self._forward("class", blob, len(tokens))

    def read_class(self, gray: np.ndarray, nominal: Sequence[float]) -> Dict[str, Any]:
        """A one-box "class" zone read as a whole: "4", "04", "4th", "IV", "iv", "4A" -> "4"."""
        layout = segment_comb(gray, 1, nominal)
        soft, _ratio = cell_ink(gray, layout, layout.cells[0])
        if soft is None:
            return {"v": "", "low": False, "conf": 1.0, "chars": [], "blank": True, "why": []}
        p = self.classify_tokens([token_image(soft)])[0]
        order = np.argsort(p)[::-1]
        value, top = CLASS_VALUES[int(order[0])], round(float(p[order[0]]), 4)
        why: List[List[str]] = []
        if top < CLASS_CONFIDENCE:
            alt = CLASS_VALUES[int(order[1])] if float(p[order[1]]) >= ALTERNATIVE_MIN else ""
            why.append(["icr_low", f"class {value} or {alt}" if alt else f"class {value} unsure"])
        return {"v": value, "low": bool(why), "conf": top, "chars": [{"c": value, "p": top}], "blank": False, "why": why}

    def read_crop(
        self, gray: np.ndarray, boxes: int, nominal: Sequence[float], charset: str = "digits", value_format: Optional[str] = None
    ) -> Dict[str, Any]:
        """Read a comb from an already-cut crop (``nominal`` = comb rect in crop px).

        ``value_format``: the zone's expected value ("full", "date-dmy", ...; see
        src/generic/fields.py), checked after reading.
        """
        if charset not in CLASSES:
            charset = "digits"
        if value_format == "class":
            if boxes == 1:
                return self.read_class(gray, nominal)
            value_format = None  # a class is one box (the editor says so): read as any value
        if value_format in DATE_FORMATS and (charset != "digits" or boxes not in (6, 8)):
            value_format = None  # a date needs digits in 8 or 6 boxes (the editor says so): read as any value
        elif value_format not in DATE_FORMATS and value_format != "full":
            value_format = None  # absent or unknown: any value
        glyphs, _, _ = extract_glyphs(gray, boxes, nominal)
        present = [g is not None for g in glyphs]
        batch = [g for g in glyphs if g is not None]
        probs, disagree = self.classify_votes(batch, charset) if batch else (None, None)
        return compose_result(probs, present, charset, value_format, disagree)

    def read_zone(self, image: np.ndarray, page_to_original: np.ndarray, zone: Dict[str, Any], page_dimensions: Sequence[int]) -> Dict[str, Any]:
        """Read an ``icr`` zone (rect in template page px) from the original scan."""
        try:
            boxes = max(1, int(zone.get("boxes", 1) or 1))
            charset = str(zone.get("charset") or "digits")
            gray, nominal = crop_comb(image, page_to_original, zone["rect"], boxes)
            return self.read_crop(gray, boxes, nominal, charset, zone.get("format"))
        except Exception as exc:  # one odd zone must never fail the sheet
            return {"v": "", "low": True, "conf": 0.0, "chars": [], "blank": False, "why": [["icr_low", "could not be read"]], "error": str(exc)[:160]}
