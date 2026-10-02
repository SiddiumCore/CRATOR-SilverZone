"""Boxed-character ICR: one handwritten character per printed box (comb fields).

Runs inside the sheet worker threads, so everything here is cheap:

    zone rect (page px) --warp_page_rect--> native-resolution crop of the comb
      -> locate the printed box borders (vertical / horizontal line projection),
         falling back to equal division where a border is not visible
      -> erase the border-line pixels, re-bridge strokes that cross a border
      -> per cell: keep ink components that mostly lie inside the cell (so a
         digit written over its box edge stays whole while the neighbour's ink
         and border remnants are dropped), blank test, MNIST-style 28x28
         normalisation (white ink on black, tight bbox, aspect kept, longest
         side 20 px, centre of mass at the centre)
      -> ONE batched cv2.dnn forward per zone (tiny CNN, ~0.1 ms/char)

The models (``models/icr_{digits,letters,alnum}.onnx``) are trained by
``src/tools/train_icr.py`` on glyphs produced by exactly this code path
(``extract_glyphs``), so training and inference preprocessing are identical.

Thread model: ``cv2.dnn.Net`` is not thread-safe, so each worker thread owns
its own ``BoxedIcr`` (the runner keeps it in ``threading.local``) and every
instance lazily reads its own nets. No locks are taken on the hot path.
"""

from __future__ import annotations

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
CELL_MAX_PX = 64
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
    above = profile >= threshold
    if not above.any():
        return []
    edges = np.flatnonzero(np.diff(np.concatenate(([0], above.view(np.int8), [0]))))
    runs = []
    for start, stop in zip(edges[::2], edges[1::2]):
        seg = profile[start:stop]
        weights = seg - threshold + 1e-3
        centre = float(start + (weights * np.arange(stop - start)).sum() / weights.sum())
        runs.append((centre, (stop - start) / 2.0, float(seg.max())))
    return runs


def _levels(gray: np.ndarray) -> Tuple[float, float]:
    """(paper level, darkest-ink level) of a crop."""
    sample = gray[::2, ::2] if gray.size > 6000 else gray
    paper = float(np.percentile(sample, 90))
    dark = float(np.percentile(sample, 1.0))
    return paper, dark


class CombLayout:
    """Located cells plus the cleaned ink mask they are read from.

    ``cells``: (ix0, iy0, ix1, iy1, ex0, ey0, ex1, ey1, sides) per box, the
    interior (inside the borders) and the extended region searched for ink;
    ``sides`` bitmask = borders located (1 left, 2 right, 4 top, 8 bottom).
    """

    __slots__ = ("cells", "paper", "ink_threshold", "line_level", "found", "mask", "band")

    def __init__(self, cells, paper, ink_threshold, line_level, found, mask, band):
        self.cells: List[Tuple[int, ...]] = cells
        self.paper = paper
        self.ink_threshold = ink_threshold
        self.line_level = line_level
        self.found = found
        self.mask = mask  # uint8 0/1 ink mask with border lines erased and crossings bridged
        self.band = band  # uint8 0/1 border-line bands that were erased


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
    line_mask = (gray < paper - max(18.0, 0.22 * contrast)).astype(np.uint8)

    # -- vertical borders -----------------------------------------------------
    kv = max(5, int(round(0.30 * box_h)))
    vmask = cv2.dilate(line_mask, np.ones((1, 3), np.uint8))
    vmask = cv2.morphologyEx(vmask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, kv)))
    yb0 = int(max(0, ny0 - 0.2 * box_h))
    yb1 = int(min(H, ny1 + 0.2 * box_h))
    vprof = vmask[yb0:yb1].sum(axis=0, dtype=np.float32) / box_h
    lines = _runs(vprof, 0.55)
    if lines:
        # Printed borders run the full box height; handwriting strokes (the stem
        # of a 1/4/7) are shorter, so keep runs close to the strongest borders.
        strong = float(np.percentile([r[2] for r in lines], 90))
        cut = min(0.9, max(0.55, 0.85 * strong))
        lines = [r for r in lines if r[2] >= cut and r[1] <= max(3.0, 0.22 * pitch)]

    # -- horizontal borders (computed once, sampled per cell) -------------------
    kh = max(5, int(round(0.30 * min(pitch, box_h * 1.2))))
    hmask = cv2.dilate(line_mask, np.ones((3, 1), np.uint8))
    hmask = cv2.morphologyEx(hmask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (kh, 1)))

    cells_x = _cells_from_lines(lines, n, nx0, pitch)
    found = sum(1 for c in cells_x if c[4] == 3)
    tops: List[Optional[Tuple[float, float]]] = []
    bottoms: List[Optional[Tuple[float, float]]] = []
    tol = 0.32 * box_h
    for cx0, cx1, _, _, _ in cells_x:
        width = cx1 - cx0
        a = int(max(0, round(cx0 + 0.15 * width)))
        b = int(min(W, round(cx1 - 0.15 * width)))
        t_run = b_run = None
        if b - a >= 3:
            rruns = _runs(hmask[:, a:b].mean(axis=1, dtype=np.float32), 0.5)
            near_t = [r for r in rruns if abs(r[0] - ny0) <= tol]
            near_b = [r for r in rruns if abs(r[0] - ny1) <= tol]
            if near_t:
                r = min(near_t, key=lambda q: abs(q[0] - ny0))
                t_run = (r[0], r[1])
            if near_b:
                r = min(near_b, key=lambda q: abs(q[0] - ny1))
                b_run = (r[0], r[1])
        tops.append(t_run)
        bottoms.append(b_run)
    centres_x = [0.5 * (c[0] + c[1]) for c in cells_x]
    top_lines = _consensus(tops, centres_x, box_h)
    bottom_lines = _consensus(bottoms, centres_x, box_h)

    ink_threshold = paper - max(35.0, 0.45 * contrast)
    ink = (gray < ink_threshold).astype(np.uint8)

    # -- erase located border lines, then re-bridge strokes that cross them -----
    vband = np.zeros_like(ink)
    hband = np.zeros_like(ink)
    hws = [c[2] for c in cells_x if c[4] & 1] + [c[3] for c in cells_x if c[4] & 2]
    vhw = float(np.median(hws)) if hws else 1.5
    thw = [r[1] for r in top_lines + bottom_lines if r is not None]
    hhw = float(np.median(thw)) if thw else 1.5
    span_top = min([r[0] for r in top_lines if r is not None] or [ny0]) - hhw - 2
    span_bot = max([r[0] for r in bottom_lines if r is not None] or [ny1]) + hhw + 2
    for idx, (cx0, cx1, _, _, located) in enumerate(cells_x):
        for bit, xc in ((1, cx0), (2, cx1)):
            if located & bit:
                a = int(max(0, np.floor(xc - vhw - 2)))
                b = int(min(W, np.ceil(xc + vhw + 2) + 1))
                vband[int(max(0, span_top)) : int(min(H, span_bot)), a:b] = 1
        for line in (top_lines[idx], bottom_lines[idx]):
            if line is not None:
                a = int(max(0, np.floor(line[0] - hhw - 2)))
                b = int(min(H, np.ceil(line[0] + hhw + 2) + 1))
                hband[a:b, int(max(0, cx0 - vhw - 2)) : int(min(W, cx1 + vhw + 3))] = 1
    band = vband | hband
    line_level = dark
    clean = ink & (1 - band)
    if band.any():
        # Inside the border bands keep only pixels clearly darker than the
        # printed line itself: ink written over a light/coloured border stays,
        # a black border (same tone as the ink) is erased completely.
        band_px = gray[band.astype(bool) & line_mask.astype(bool)]
        if band_px.size >= 20:
            line_level = float(np.percentile(band_px, 30))
            separation = line_level - dark
            if separation > 40.0:
                over = (gray < line_level - 0.6 * separation).astype(np.uint8)
                clean = clean | (over & band)
        # Re-join strokes that cross a top/bottom border (tall characters
        # overshooting the box). Left/right borders are not bridged: what lies
        # beyond them belongs to the neighbour box or a printed separator.
        if hband.any():
            kv_b = int(2 * np.ceil(hhw + 2) + 3)
            bridged = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, np.ones((kv_b, 1), np.uint8))
            clean = clean | (bridged & hband)

    # -- cell rectangles -----------------------------------------------------------
    cells: List[Tuple[int, ...]] = []
    for idx, (cx0, cx1, lhw, rhw, located) in enumerate(cells_x):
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
        r = [int(np.floor(ix0)), int(np.floor(iy0)), int(np.ceil(ix1)), int(np.ceil(iy1)),
             int(np.floor(ex0)), int(np.floor(ey0)), int(np.ceil(ex1)), int(np.ceil(ey1))]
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
    return CombLayout(cells, paper, ink_threshold, line_level, found, clean, band)


def _consensus(runs, xs, box_h: float) -> List[Optional[Tuple[float, float]]]:
    """Comb-wide agreement on a top or bottom border: (centre, half width) per cell.

    A cell whose own run disagrees with the line fitted through the others
    (e.g. the bar of a 7 merged with the border) takes the fitted value.
    """
    n = len(runs)
    located = [(xs[i], r[0], r[1]) for i, r in enumerate(runs) if r is not None]
    if not located:
        return [None] * n
    med_c = float(np.median([q[1] for q in located]))
    med_h = float(np.median([q[2] for q in located]))
    inl = [q for q in located if abs(q[1] - med_c) <= 0.12 * box_h and q[2] <= 1.6 * med_h + 1.0]
    if len(inl) >= 3:
        slope, icpt = np.polyfit([q[0] for q in inl], [q[1] for q in inl], 1)
    elif inl:
        slope, icpt = 0.0, float(np.median([q[1] for q in inl]))
    else:
        slope, icpt = 0.0, med_c
    hw = float(np.median([q[2] for q in inl])) if inl else med_h
    out: List[Optional[Tuple[float, float]]] = []
    for i in range(n):
        expected = float(slope * xs[i] + icpt)
        r = runs[i]
        if r is not None and abs(r[0] - expected) <= 0.06 * box_h + 1.0 and r[1] <= 1.6 * hw + 1.0:
            out.append((r[0], r[1]))
        else:
            out.append((expected, hw))
    return out


def _cells_from_lines(lines, n: int, nx0: float, pitch: float):
    """Turn border lines into ``n`` cells: [(x0, x1, left_half_w, right_half_w, flags)].

    flags bit0 = left border seen, bit1 = right border seen.
    """
    nominal = [(nx0 + k * pitch, nx0 + (k + 1) * pitch) for k in range(n)]
    if len(lines) < 2:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    xs = [r[0] for r in lines]
    intervals = [(lines[i], lines[i + 1]) for i in range(len(lines) - 1)]
    widths = np.array([xs[i + 1] - xs[i] for i in range(len(xs) - 1)], dtype=np.float64)
    candidates = widths[(widths >= 0.45 * pitch) & (widths <= 1.35 * pitch)]
    if candidates.size == 0:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]
    best_w, best_count, best_err = 0.0, -1, 1e9
    for c in candidates:
        count = int(np.sum((widths >= 0.82 * c) & (widths <= 1.18 * c)))
        err = abs(c - pitch)
        if count > best_count or (count == best_count and err < best_err):
            best_w, best_count, best_err = float(c), count, err
    sel = widths[(widths >= 0.82 * best_w) & (widths <= 1.18 * best_w)]
    cell_w = float(np.median(sel))
    detected = [
        (left[0], right[0], left[1], right[1])
        for (left, right), wdt in zip(intervals, widths)
        if 0.8 * cell_w <= wdt <= 1.22 * cell_w
    ]
    if not detected:
        return [(a, b, 0.0, 0.0, 0) for a, b in nominal]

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
    inside = np.bincount(labels[ry0:ry1, rx0:rx1].ravel(), minlength=count)
    min_area = max(3.0, 0.0025 * cell_area)
    keep: List[int] = []
    for i in range(1, count):
        x, y, cw, ch, area = (int(v) for v in stats[i])
        ins = int(inside[i])
        if ins < min_area * 0.5 or ins < 0.35 * area:
            continue  # mostly outside this box: neighbour's ink, label text, border remnant
        if area < min_area:
            continue
        # Part inside the interior, relative to the interior.
        bx0, bx1 = max(x, rx0), min(x + cw, rx1)
        by0, by1 = max(y, ry0), min(y + ch, ry1)
        bw, bh = bx1 - bx0, by1 - by0
        near_l, near_r = bx0 - rx0 <= 0.2 * iw, rx1 - bx1 <= 0.2 * iw
        near_t, near_b = by0 - ry0 <= 0.2 * ih, ry1 - by1 <= 0.2 * ih
        # Border remnant (a border the segmenter did not locate): thin, long,
        # hugging a side. Stricter where the border was located (it is erased).
        thin_x = bw <= max(2, (0.1 if sides & 3 == 3 else 0.16) * iw)
        thin_y = bh <= max(2, (0.1 if sides & 12 == 12 else 0.16) * ih)
        if thin_x and (near_l or near_r) and bh >= 0.7 * ih and (bx0 - rx0 <= 1 or rx1 - bx1 <= 1 or not sides & 3):
            continue
        if thin_y and (near_t or near_b) and bw >= 0.7 * iw and (by0 - ry0 <= 1 or ry1 - by1 <= 1 or not sides & 12):
            continue
        # Guide line across the whole cell.
        if bw >= 0.92 * iw and bh <= max(2, 0.1 * ih):
            continue
        if bh >= 0.92 * ih and bw <= max(2, 0.08 * iw) and (near_l or near_r):
            continue
        keep.append(i)
    if not keep:
        return None, 0.0
    areas = stats[keep, cv2.CC_STAT_AREA].astype(np.float64)
    main = float(areas.max())
    keep = [k for k, a in zip(keep, areas) if a >= max(min_area, 0.06 * main)]
    sel = stats[keep]
    x0 = int(sel[:, 0].min())
    y0 = int(sel[:, 1].min())
    x1 = int((sel[:, 0] + sel[:, 2]).max())
    y1 = int((sel[:, 1] + sel[:, 3]).max())
    ratio = float(sum(min(int(inside[k]), int(stats[k, cv2.CC_STAT_AREA])) for k in keep)) / cell_area
    extent = max(x1 - x0, y1 - y0)
    if ratio < BLANK_INK_RATIO or extent < BLANK_EXTENT * min(iw, ih):
        return None, ratio
    lut = np.zeros(count, np.uint8)
    lut[keep] = 1
    kept = lut[labels[y0:y1, x0:x1]]
    sub = gray[ey0 + y0 : ey0 + y1, ex0 + x0 : ex0 + x1].astype(np.float32)
    ink_px = sub[kept.astype(bool)]
    ink_level = float(np.percentile(ink_px, 10)) if ink_px.size else float(layout.ink_threshold)
    span = max(25.0, layout.paper - ink_level)
    soft = np.clip((layout.paper - sub) * (1.0 / span), 0.0, 1.0)
    halo = cv2.dilate(kept, np.ones((3, 3), np.uint8)) & (1 - layout.band[ey0 + y0 : ey0 + y1, ex0 + x0 : ex0 + x1])
    soft *= (kept | halo).astype(np.float32)
    gh, gw = soft.shape
    s = GLYPH_BOX / float(max(gh, gw))
    nw, nh = max(1, int(round(gw * s))), max(1, int(round(gh * s)))
    small = cv2.resize(soft, (nw, nh), interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_LINEAR)
    total = float(small.sum())
    if total <= 1e-6:
        return None, ratio
    cy = float((small.sum(axis=1) * np.arange(nh)).sum() / total)
    cx = float((small.sum(axis=0) * np.arange(nw)).sum() / total)
    oy = min(max(int(round(GLYPH_SIZE / 2.0 - 0.5 - cy)), 0), GLYPH_SIZE - nh)
    ox = min(max(int(round(GLYPH_SIZE / 2.0 - 0.5 - cx)), 0), GLYPH_SIZE - nw)
    glyph = np.zeros((GLYPH_SIZE, GLYPH_SIZE), np.uint8)
    glyph[oy : oy + nh, ox : ox + nw] = np.clip(small * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return glyph, ratio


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
