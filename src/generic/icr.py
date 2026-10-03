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
    "letters": "icr_letters.onnx",
    "alnum": "icr_alnum.onnx",
}
LOW_CONFIDENCE = 0.90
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
        data = np.fromfile(str(path), dtype=np.uint8)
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
    vprof = vmask[yb0:yb1].sum(axis=0, dtype=np.float32) / box_h
    lines = _runs(vprof, 0.55)
    if lines:
        # Printed borders run the full box height, continuously from the top
        # border to the bottom one; handwriting strokes (the stem of a 1/4/7)
        # are shorter or broken, so measure the longest unbroken vertical run.
        thin = sorted(r[1] for r in lines)[len(lines) // 4]
        # printed borders of one comb share a thickness; a heavy or slanted
        # stroke gives a much wider run
        lines = [r for r in lines if r[1] <= max(3.0, 0.22 * pitch) and r[1] <= 1.8 * thin + 1.0]
        if lines:
            band = vmask[yb0:yb1]
            centres = np.clip(np.round([r[0] for r in lines]).astype(np.int64), 1, W - 2)
            cores = np.maximum(np.maximum(band[:, centres - 1], band[:, centres]), band[:, centres + 1])
            idx = np.arange(cores.shape[0])[:, None]
            last_off = np.maximum.accumulate(np.where(cores == 0, idx, -1), axis=0)
            longest = (idx - last_off).max(axis=0) / box_h  # longest unbroken run in each core
            # borders of one comb are all about equally continuous (full height)
            cut = max(0.78, 0.88 * float(longest.max()))
            lines = [r for r, cont in zip(lines, longest.tolist()) if cont >= cut]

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
        if sides & 3 and area < 0.12 * cell_area and cw <= 0.6 * iw and _is_spill(layout, cell, rows[i]):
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


def _is_spill(layout: CombLayout, cell, row) -> bool:
    """A piece of a NEIGHBOUR's character crossing a shared left/right border.

    Once the border is erased such a piece is a separate component inside this
    box: small, glued to the erased border, and the stroke continues on the far
    side of the border. A character of this box does not continue there.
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
        if left:
            outer = lo + int(nz[0])  # first band column on the neighbour's side
            beyond = layout.mask[r0:r1, max(0, outer - 3) : outer]
        else:
            outer = edge + int(nz[-1]) + 1
            beyond = layout.mask[r0:r1, outer : outer + 3]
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


def compose_result(probs: Optional[np.ndarray], glyph_present: Sequence[bool], charset: str) -> Dict[str, Any]:
    """Zone result from per-cell class probabilities (rows for non-blank cells only).

    Leading/trailing blank boxes are trimmed; an internal blank becomes "?" for
    digits (and marks the zone low) or " " for letters/alnum.
    """
    classes = CLASSES[charset]
    present = list(glyph_present)
    if not any(present):
        return {"v": "", "low": False, "conf": 1.0, "chars": [], "blank": True}
    first = present.index(True)
    last = len(present) - 1 - present[::-1].index(True)
    filler = "?" if charset == "digits" else " "
    chars: List[Dict[str, Any]] = []
    row = 0
    for k, has in enumerate(present):
        if has:
            p = probs[row]  # type: ignore[index]
            j = int(p.argmax())
            chars.append({"c": classes[j], "p": round(float(p[j]), 4)})
            row += 1
        elif first < k < last:
            chars.append({"c": filler, "p": 0.0 if filler == "?" else 1.0})
    text = "".join(c["c"] for c in chars)
    conf = min(c["p"] for c in chars)
    low = bool(any(c["p"] < LOW_CONFIDENCE for c in chars))
    return {"v": text, "low": low, "conf": round(float(conf), 4), "chars": chars, "blank": False}


class BoxedIcr:
    """Per-thread boxed-character reader. Construction is free; nets load on first use."""

    def __init__(self, model_dir: Optional[os.PathLike] = None) -> None:
        self.model_dir = Path(model_dir) if model_dir else default_model_dir()
        self._nets: Dict[str, Any] = {}

    @classmethod
    def load(cls, model_dir: Optional[os.PathLike] = None) -> "BoxedIcr":
        return cls(model_dir)

    @staticmethod
    def available(model_dir: Optional[os.PathLike] = None) -> bool:
        folder = Path(model_dir) if model_dir else default_model_dir()
        return all((folder / name).is_file() for name in MODEL_FILES.values())

    def _net(self, charset: str):
        net = self._nets.get(charset)
        if net is None:
            net = cv2.dnn.readNetFromONNX(_model_buffer(self.model_dir / MODEL_FILES[charset]))
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            self._nets[charset] = net
        return net

    def classify(self, glyphs: Sequence[np.ndarray], charset: str) -> np.ndarray:
        """Softmax probabilities for a batch of 28x28 uint8 glyphs (one forward)."""
        if len(glyphs) == 0:
            return np.zeros((0, len(CLASSES[charset])), np.float32)
        blob = np.stack(glyphs).astype(np.float32)[:, None] * np.float32(1.0 / 255.0)
        net = self._net(charset)
        net.setInput(blob)
        return _softmax(np.asarray(net.forward(), dtype=np.float32).reshape(len(glyphs), -1))

    def read_crop(self, gray: np.ndarray, boxes: int, nominal: Sequence[float], charset: str = "digits") -> Dict[str, Any]:
        """Read a comb from an already-cut crop (``nominal`` = comb rect in crop px)."""
        if charset not in CLASSES:
            charset = "digits"
        glyphs, _, _ = extract_glyphs(gray, boxes, nominal)
        present = [g is not None for g in glyphs]
        batch = [g for g in glyphs if g is not None]
        probs = self.classify(batch, charset) if batch else None
        return compose_result(probs, present, charset)

    def read_zone(self, image: np.ndarray, page_to_original: np.ndarray, zone: Dict[str, Any], page_dimensions: Sequence[int]) -> Dict[str, Any]:
        """Read an ``icr`` zone (rect in template page px) from the original scan."""
        try:
            boxes = max(1, int(zone.get("boxes", 1) or 1))
            charset = str(zone.get("charset") or "digits")
            gray, nominal = crop_comb(image, page_to_original, zone["rect"], boxes)
            return self.read_crop(gray, boxes, nominal, charset)
        except Exception as exc:  # one odd zone must never fail the sheet
            return {"v": "", "low": True, "conf": 0.0, "chars": [], "blank": False, "error": str(exc)[:160]}
