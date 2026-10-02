"""Bubble detection, grid fitting and CRATOR field proposals for the drawer.

All coordinates are pixels of the image passed in (normally the aligned
template page, ``pageDimensions`` sized). Functions accept a gray image or a
BGR image; BGR is preferred because coloured (pink/red) print is detected on
the darkest colour channel, where it is as dark as black print.

Public API
----------
detect_bubbles(gray, rect=None) -> [{"cx","cy","w","h","filled","score","kind"}]
fit_grid(bubbles, rect=None, rows=None, cols=None, gray=None, box="auto")
propose_field(gray, rect, kind=None, start_label=1, rows=None, cols=None)
autodetect_page(gray) -> {"fields", "zones", "stats"}
snap_zone(gray, rect, kind) -> {"rect", ...}

Bubble box convention
---------------------
``bubble`` is the engine reading box (the OMR core averages the pixels of a
``bubble``-sized box at every grid position). By default (``box="auto"``) it
is the printed bubble grown symmetrically into the surrounding blank paper:
up to 1.5x the printed size, never reaching a neighbouring bubble (pitch - 1)
and never covering nearby printed labels. This matches production templates
(Silverzone: printed rings ~32 px, reading box 47 px) and tolerates a few
pixels of residual misalignment on phone photos. ``box="tight"`` returns the
printed size; a number is used as an explicit scale. ``printed`` is always
reported too.
"""

from __future__ import annotations

import math
import secrets
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np

from src.drawer import _detect
from src.drawer._detect import Candidate
from src.drawer._grid import cluster_1d, fit_lattice, infer_pitch
from src.drawer._imaging import DrawerError, clamp_rect, odd, parse_rect

LETTERS = [chr(code) for code in range(ord("A"), ord("Z") + 1)]
DIGITS = [str(digit) for digit in range(10)]
MATRIX_VALUES = ["P", "Q", "R", "S", "T"]

BOX_MAX_SCALE = 1.5


class NoBubblesFound(DrawerError):
    """No bubble grid could be found inside the rectangle."""


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


class _Detection:
    """Candidates plus the flattened region they were measured on."""

    def __init__(self, cands: List[Candidate], fill: np.ndarray, norm: np.ndarray, offset: Tuple[int, int]):
        self.cands = cands
        self.fill = fill
        self.norm = norm
        self.offset = offset


def _extract(image: np.ndarray, rect: Optional[Tuple[float, float, float, float]], page_mode: bool) -> _Detection:
    height, width = image.shape[:2]
    if rect is not None:
        x0, y0, x1, y1 = clamp_rect(rect, width, height)
        if x1 - x0 < 4 or y1 - y0 < 4:
            raise DrawerError("Rectangle is outside the page or too small")
        lim = float(min(x1 - x0, y1 - y0))
        max_size = max(10.0, min(lim * 1.05, 0.3 * max(width, height)))
        pad = min(0.55 * max_size, 0.1 * max(width, height)) + 4.0
        region = clamp_rect((x0 - pad, y0 - pad, (x1 - x0) + 2 * pad, (y1 - y0) + 2 * pad), width, height)
        kernel = odd(max(25.0, 1.3 * max_size))
        min_size = 5.0
        dense = True
    else:
        region = (0, 0, width, height)
        max_size = max(16.0, 0.17 * min(width, height))
        kernel = odd(max(25.0, 1.2 * max_size))
        min_size = max(5.0, 0.0035 * min(width, height))
        dense = False
    cands, norm, offset = _detect.extract_candidates(image, region, min_size, max_size, kernel, dense)
    fill = _detect.fill_scores(norm, offset, cands)
    return _Detection(cands, fill, norm, offset)


def _weights(cands: Sequence[Candidate]) -> np.ndarray:
    factor = {"ring": 1.0, "solid": 0.55, "hough": 0.5}
    return np.array([max(c.quality, 0.02) ** 1.5 * factor.get(c.kind, 0.5) for c in cands])


def _consensus(
    cands: List[Candidate],
    fill: np.ndarray,
    rect: Optional[Tuple[float, float, float, float]] = None,
) -> Tuple[List[int], Optional[Tuple[float, float]]]:
    """Pick the dominant bubble size/shape; reject letters, boxes, numbers."""
    n = len(cands)
    if n == 0:
        return [], None
    w = np.array([c.w for c in cands])
    h = np.array([c.h for c in cands])
    size = np.sqrt(w * h)
    log_size = np.log(size)
    log_aspect = np.log(w / h)
    is_solid = np.array([c.kind == "solid" for c in cands])
    weight = _weights(cands) * np.sqrt(size / np.median(size))
    diff = log_size[None, :] - log_size[:, None]  # log(s_j / s_i)
    compat = np.where(
        is_solid[None, :],
        (diff > -0.18) & (diff < 0.36),
        np.abs(diff) < 0.16,
    ) & (np.abs(log_aspect[None, :] - log_aspect[:, None]) < 0.25)
    support = compat.astype(np.float64) @ weight
    if rect is not None and n > 1:
        rx, ry, rw, rh = rect
        rcx, rcy = rx + rw / 2.0, ry + rh / 2.0
        half_diag = 0.5 * math.hypot(rw, rh)
        cx = np.array([c.cx for c in cands])
        cy = np.array([c.cy for c in cands])
        factors = np.zeros(n)
        for i in range(n):
            members = compat[i]
            mw = weight[members]
            mx = float(np.average(cx[members], weights=mw))
            my = float(np.average(cy[members], weights=mw))
            ext_x0 = float((cx[members] - w[members] / 2).min())
            ext_x1 = float((cx[members] + w[members] / 2).max())
            ext_y0 = float((cy[members] - h[members] / 2).min())
            ext_y1 = float((cy[members] + h[members] / 2).max())
            ox = max(0.0, min(ext_x1, rx + rw) - max(ext_x0, rx))
            oy = max(0.0, min(ext_y1, ry + rh) - max(ext_y0, ry))
            coverage = ox * oy / max(rw * rh, 1.0)
            centrality = math.hypot(mx - rcx, my - rcy) / max(half_diag, 1.0)
            factors[i] = (0.4 + coverage) * max(0.1, 1.2 - centrality)
        support = support * factors
    best = int(np.argmax(support))
    members = np.flatnonzero(compat[best])
    rings = [i for i in members if cands[i].kind != "solid"]
    ref_set = rings if len(rings) >= max(1, 0.25 * len(members)) else list(members)
    ref_w = float(np.median(w[ref_set]))
    ref_h = float(np.median(h[ref_set]))
    keep: List[int] = []
    for i in range(n):
        lw, lh = math.log(w[i] / ref_w), math.log(h[i] / ref_h)
        if cands[i].kind == "solid":
            ok = -0.2 < lw < 0.42 and -0.2 < lh < 0.42 and cands[i].quality >= 0.3
        else:
            ok = abs(lw) < 0.2 and abs(lh) < 0.2
        if ok:
            keep.append(i)
    # Shape consistency among outlines (a square write-in box near round
    # bubbles, or round letters near square bubbles).
    ring_keep = [i for i in keep if cands[i].kind == "ring"]
    if len(ring_keep) >= 3:
        med_extent = float(np.median([cands[i].extent for i in ring_keep]))
        med_circ = float(np.median([cands[i].circularity for i in ring_keep]))
        keep = [
            i for i in keep
            if cands[i].kind != "ring"
            or (abs(cands[i].extent - med_extent) <= 0.12 and cands[i].circularity >= med_circ - 0.22)
        ]
    return keep, (ref_w, ref_h)


def _to_dicts(cands: Sequence[Candidate], fill: np.ndarray, idx: Sequence[int]) -> List[Dict[str, Any]]:
    out = []
    for i in idx:
        c = cands[i]
        out.append(
            {
                "cx": round(float(c.cx), 2),
                "cy": round(float(c.cy), 2),
                "w": round(float(c.w), 2),
                "h": round(float(c.h), 2),
                "filled": bool(fill[i] >= 0.45 or (c.kind == "solid" and fill[i] >= 0.3)),
                "score": round(float(c.quality), 3),
                "kind": c.kind,
            }
        )
    out.sort(key=lambda b: (round(b["cy"]), b["cx"]))
    return out


def _detect_in_rect(image: np.ndarray, rect: Tuple[float, float, float, float]) -> Tuple[_Detection, List[int], Optional[Tuple[float, float]]]:
    det = _extract(image, rect, page_mode=False)
    rx, ry, rw, rh = rect
    inside = [
        i for i, c in enumerate(det.cands)
        if rx <= c.cx <= rx + rw and ry <= c.cy <= ry + rh and c.quality >= 0.2
    ]
    sub = [det.cands[i] for i in inside]
    keep_local, ref = _consensus(sub, det.fill[inside], rect)
    keep = [inside[i] for i in keep_local]
    good = [i for i in keep if det.cands[i].quality >= 0.45]
    if len(good) < 2:
        # Fallback: Hough circles for outlines broken into arcs.
        lim = float(min(rw, rh))
        min_size = 6.0 if ref is None else 0.75 * min(ref)
        max_size = lim * 1.05 if ref is None else 1.3 * max(ref)
        extra = _detect.hough_candidates(det.norm, min_size, max(max_size, min_size + 4), det.offset)
        extra = [c for c in extra if rx <= c.cx <= rx + rw and ry <= c.cy <= ry + rh]
        if extra:
            merged = det.cands + extra
            merged = _detect._nms(merged)
            fill = _detect.fill_scores(det.norm, det.offset, merged)
            det = _Detection(merged, fill, det.norm, det.offset)
            inside = [
                i for i, c in enumerate(det.cands)
                if rx <= c.cx <= rx + rw and ry <= c.cy <= ry + rh and c.quality >= 0.2
            ]
            sub = [det.cands[i] for i in inside]
            keep_local, ref = _consensus(sub, det.fill[inside], rect)
            keep = [inside[i] for i in keep_local]
    return det, keep, ref


def detect_bubbles(gray: np.ndarray, rect: Optional[Sequence[float]] = None) -> List[Dict[str, Any]]:
    """Detect printed bubble outlines (and filled bubbles).

    With ``rect`` ([x, y, w, h]) only bubbles whose centre lies inside it are
    returned and a size consensus removes letters, numbers and boxes. Without
    ``rect`` every plausible bubble on the page is returned (no consensus;
    ``autodetect_page`` groups them).

    Each bubble: {"cx", "cy", "w", "h", "filled", "score", "kind"} where kind is
    "ring" (outline), "solid" (filled blob) or "hough" (fallback circle).
    """
    image = _as_image(gray)
    rect_t = parse_rect(rect)
    if rect_t is not None:
        det, keep, _ = _detect_in_rect(image, rect_t)
        return _to_dicts(det.cands, det.fill, keep)
    det = _extract(image, None, page_mode=True)
    keep = [i for i, c in enumerate(det.cands) if c.quality >= 0.45]
    return _to_dicts(det.cands, det.fill, keep)


def _as_image(gray: np.ndarray) -> np.ndarray:
    if gray is None or not isinstance(gray, np.ndarray) or gray.size == 0:
        raise DrawerError("Empty image")
    if gray.dtype != np.uint8:
        from src.drawer._imaging import to_uint8

        gray = to_uint8(gray)
    if gray.ndim == 3 and gray.shape[2] == 4:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGRA2BGR)
    return gray


# ---------------------------------------------------------------------------
# Grid fitting
# ---------------------------------------------------------------------------


def _measure_printed(norm: np.ndarray, offset: Tuple[int, int], centres: np.ndarray,
                     approx_w: float, approx_h: float) -> Tuple[float, float]:
    """Sub-pixel outer diameter of printed outlines from averaged profiles."""
    if len(centres) == 0:
        return approx_w, approx_h
    height, width = norm.shape

    def axis_size(horizontal: bool, approx: float) -> Optional[float]:
        half = int(math.ceil(0.85 * approx)) + 2
        profiles = []
        for cx, cy in centres:
            x = cx - offset[0]
            y = cy - offset[1]
            if horizontal:
                yi = int(round(y))
                xa, xb = int(round(x)) - half, int(round(x)) + half + 1
                if yi - 1 < 0 or yi + 2 > height or xa < 0 or xb > width:
                    continue
                prof = norm[yi - 1 : yi + 2, xa:xb].mean(axis=0)
                frac = x - round(x)
            else:
                xi = int(round(x))
                ya, yb = int(round(y)) - half, int(round(y)) + half + 1
                if xi - 1 < 0 or xi + 2 > width or ya < 0 or yb > height:
                    continue
                prof = norm[ya:yb, xi - 1 : xi + 2].mean(axis=1)
                frac = y - round(y)
            # Resample so the bubble centre sits exactly in the middle.
            grid = np.arange(len(prof), dtype=np.float64)
            prof = np.interp(grid + frac, grid, prof)
            profiles.append(prof)
        if len(profiles) < 1:
            return None
        prof = np.median(np.vstack(profiles), axis=0)
        mid = len(prof) // 2
        paper = float(np.percentile(prof, 95))

        def edge(direction: int) -> Optional[float]:
            seg = prof[mid::direction] if direction > 0 else prof[mid::-1]
            # darkest point of the outline on this side (outer half of radius)
            start = int(0.25 * approx)
            if start >= len(seg) - 2:
                return None
            k = start + int(np.argmin(seg[start:]))
            dark = float(seg[k])
            if paper - dark < 8:
                return None
            level = (paper + dark) / 2.0
            for j in range(k, len(seg) - 1):
                if seg[j] <= level < seg[j + 1] or seg[j + 1] >= level:
                    a, b = seg[j], seg[j + 1]
                    t = 0.0 if b == a else (level - a) / (b - a)
                    return j + min(max(t, 0.0), 1.0)
            return None

        right = edge(1)
        left = edge(-1)
        if right is None or left is None:
            return None
        return float(right + left)

    sw = axis_size(True, approx_w)
    sh = axis_size(False, approx_h)
    out_w = sw if sw is not None and 0.75 * approx_w <= sw <= 1.25 * approx_w else approx_w
    out_h = sh if sh is not None and 0.75 * approx_h <= sh <= 1.25 * approx_h else approx_h
    return out_w, out_h


def _ink_mask(norm: np.ndarray) -> np.ndarray:
    paper, _ = _detect.paper_stats(norm)
    return (norm < paper - 40.0).astype(np.uint8)


def _clear_scale(
    mask: np.ndarray,
    offset: Tuple[int, int],
    centres: np.ndarray,
    rows: int,
    cols: int,
    pw: float,
    ph: float,
    s_max: float,
) -> float:
    """Largest box scale (<= s_max) whose border stays on blank paper."""
    if s_max <= 1.0 or len(centres) == 0:
        return 1.0
    height, width = mask.shape
    max_k = int(math.floor((s_max * min(pw, ph) - min(pw, ph)) / 2.0))
    if max_k <= 0:
        return 1.0
    grid = centres.reshape(rows, cols, 2)
    best_k = max_k
    for k in range(2, max_k + 1):
        hw = pw / 2.0 + k
        hh = ph / 2.0 + k
        blocked = False
        side_vals = {}
        for side in ("left", "right", "top", "bottom"):
            vals = np.zeros((rows, cols))
            for r in range(rows):
                for c in range(cols):
                    x, y = grid[r, c, 0] - offset[0], grid[r, c, 1] - offset[1]
                    if side in ("left", "right"):
                        xi = int(round(x - hw if side == "left" else x + hw))
                        ya, yb = int(round(y - hh)), int(round(y + hh)) + 1
                        if xi < 0 or xi >= width:
                            vals[r, c] = 1.0
                            continue
                        strip = mask[max(0, ya) : min(height, yb), xi]
                    else:
                        yi = int(round(y - hh if side == "top" else y + hh))
                        xa, xb = int(round(x - hw)), int(round(x + hw)) + 1
                        if yi < 0 or yi >= height:
                            vals[r, c] = 1.0
                            continue
                        strip = mask[yi, max(0, xa) : min(width, xb)]
                    vals[r, c] = float(strip.mean()) if strip.size else 1.0
            side_vals[side] = vals
        # Printed structure repeats along a whole column/row; student marks
        # do not. Use medians across the repeating direction.
        if np.median(side_vals["left"], axis=0).max() > 0.12:
            blocked = True
        if np.median(side_vals["right"], axis=0).max() > 0.12:
            blocked = True
        if np.median(side_vals["top"], axis=1).max() > 0.12:
            blocked = True
        if np.median(side_vals["bottom"], axis=1).max() > 0.12:
            blocked = True
        if blocked:
            best_k = k - 2  # one pixel of safety margin
            break
    best_k = max(0, best_k)
    return 1.0 + 2.0 * best_k / min(pw, ph)


def _engine_box(
    pw: float,
    ph: float,
    px: Optional[float],
    py: Optional[float],
    box: Union[str, float],
    clear: Optional[float] = None,
) -> Tuple[int, int]:
    if isinstance(box, (int, float)) and not isinstance(box, bool):
        scale = float(box)
    elif box == "tight":
        scale = 1.0
    else:
        scale = BOX_MAX_SCALE
        if px:
            scale = min(scale, (px - 1.0) / pw)
        if py:
            scale = min(scale, (py - 1.0) / ph)
        if clear is not None:
            scale = min(scale, clear)
        scale = max(1.0, scale)
    return max(2, int(round(pw * scale))), max(2, int(round(ph * scale)))


def _fit(
    det: _Detection,
    keep: Sequence[int],
    rect: Optional[Tuple[float, float, float, float]],
    rows: Optional[int],
    cols: Optional[int],
    box: Union[str, float],
    use_image: bool = True,
) -> Optional[Dict[str, Any]]:
    cands = [det.cands[i] for i in keep]
    if not cands:
        return None
    fill = det.fill[list(keep)]
    cx = np.array([c.cx for c in cands])
    cy = np.array([c.cy for c in cands])
    weights = _weights(cands)
    rings = [i for i, c in enumerate(cands) if c.kind != "solid" and fill[i] < 0.45]
    ref = rings if len(rings) >= 1 else list(range(len(cands)))
    size_w = float(np.median([cands[i].w for i in ref]))
    size_h = float(np.median([cands[i].h for i in ref]))
    lattice = fit_lattice(cx, cy, weights, size_w, size_h, rect, rows, cols)
    if lattice is None:
        return None
    n_rows, n_cols = lattice["rows"], lattice["cols"]
    px, py = lattice["px"], lattice["py"]
    inlier = lattice["inlier"]
    # Printed size: sub-pixel from averaged profiles of clean outlines.
    clean = [i for i in rings if inlier[i]]
    pw, ph = size_w, size_h
    if use_image and clean:
        pts = np.array([[cx[i], cy[i]] for i in clean])
        pw, ph = _measure_printed(det.norm, det.offset, pts, size_w, size_h)
    centres = np.array(
        [[lattice["x0"] + c * (px or 0.0), lattice["y0"] + r * (py or 0.0)] for r in range(n_rows) for c in range(n_cols)]
    )
    clear = None
    if use_image and box == "auto":
        s_max = BOX_MAX_SCALE
        if px:
            s_max = min(s_max, (px - 1.0) / pw)
        if py:
            s_max = min(s_max, (py - 1.0) / ph)
        clear = _clear_scale(_ink_mask(det.norm), det.offset, centres, n_rows, n_cols, pw, ph, s_max)
    bw, bh = _engine_box(pw, ph, px, py, box, clear)
    origin = [int(round(lattice["x0"] - bw / 2.0)), int(round(lattice["y0"] - bh / 2.0))]
    occupied = set()
    for i in np.flatnonzero(inlier):
        occupied.add((int(lattice["row"][i]), int(lattice["col"][i])))
    missing = [[r, c] for r in range(n_rows) for c in range(n_cols) if (r, c) not in occupied]
    res = lattice["residual"][inlier]
    rms = float(np.sqrt(np.mean(res ** 2))) if res.size else 0.0
    coverage = len(occupied) / float(n_rows * n_cols)
    inlier_frac = float(inlier.sum()) / float(len(cands))
    pitch_ref = min([p for p in (px, py) if p] or [max(pw, ph) * 1.5])
    precision = max(0.0, 1.0 - rms / (0.12 * pitch_ref))
    confidence = 0.5 * coverage + 0.25 * inlier_frac + 0.25 * precision
    if len(occupied) == 1 and n_rows * n_cols == 1:
        confidence = min(confidence, 0.5 + 0.5 * float(cands[int(np.flatnonzero(inlier)[0])].quality))
    row_gap = round(float(py), 3) if py else None
    col_gap = round(float(px), 3) if px else None
    return {
        "origin": origin,
        "bubble": [bw, bh],
        "printed": [round(pw, 2), round(ph, 2)],
        "rows": int(n_rows),
        "cols": int(n_cols),
        "rowGap": row_gap,
        "colGap": col_gap,
        "confidence": round(float(min(1.0, max(0.0, confidence))), 3),
        "residual_px": round(rms, 3),
        "missing": missing,
        "centres": [[round(float(x), 2), round(float(y), 2)] for x, y in centres],
        "_inlier": [keep[i] for i in np.flatnonzero(inlier)],
        "_cells": [(int(lattice["row"][i]), int(lattice["col"][i]), keep[i]) for i in np.flatnonzero(inlier)],
    }


def _public_fit(fit: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in fit.items() if not k.startswith("_")}


def fit_grid(
    bubbles: Sequence[Dict[str, Any]],
    rect: Optional[Sequence[float]] = None,
    rows: Optional[int] = None,
    cols: Optional[int] = None,
    gray: Optional[np.ndarray] = None,
    box: Union[str, float] = "auto",
) -> Dict[str, Any]:
    """Fit a uniform engine grid to detected bubbles.

    Returns {"origin": [x, y] (int, top-left of the first bubble box),
    "bubble": [w, h] (int engine box), "printed": [w, h] (measured outline),
    "rows", "cols", "rowGap", "colGap" (centre pitch, 3 decimals; None when
    there is a single row/column), "confidence" (0..1), "residual_px" (RMS of
    bubble centres to the grid), "missing" ([[row, col], ...] grid positions
    without a detected bubble), "centres" (fitted centres, row-major)}.

    ``gray`` (optional, the page the bubbles came from) enables sub-pixel
    printed-size measurement and the blank-paper check of the ``auto`` box.
    """
    rect_t = parse_rect(rect)
    if not bubbles:
        raise NoBubblesFound("No bubbles to fit")
    cands = []
    for b in bubbles:
        kind = b.get("kind") or ("solid" if b.get("filled") else "ring")
        cands.append(
            Candidate(
                cx=float(b["cx"]), cy=float(b["cy"]), w=float(b["w"]), h=float(b["h"]), kind=kind,
                quality=float(b.get("score", 0.8)), circularity=1.0, solidity=1.0, extent=0.785,
                hole_ratio=0.0 if kind == "solid" else 0.5, level=0, x0=0, y0=0,
            )
        )
    fill = np.array([1.0 if b.get("filled") else 0.0 for b in bubbles])
    if gray is not None:
        image = _as_image(gray)
        height, width = image.shape[:2]
        xs = [c.cx for c in cands]
        ys = [c.cy for c in cands]
        margin = 2.0 * max(max(c.w for c in cands), max(c.h for c in cands)) + 8
        region = clamp_rect((min(xs) - margin, min(ys) - margin, max(xs) - min(xs) + 2 * margin,
                             max(ys) - min(ys) + 2 * margin), width, height)
        kernel = odd(max(25.0, 1.3 * margin))
        bx0, by0 = max(0, region[0] - kernel), max(0, region[1] - kernel)
        bx1, by1 = min(width, region[2] + kernel), min(height, region[3] + kernel)
        flat = _detect.flatten(image[by0:by1, bx0:bx1], kernel)
        norm = cv2.GaussianBlur(
            np.ascontiguousarray(flat[region[1] - by0 : region[3] - by0, region[0] - bx0 : region[2] - bx0]), (0, 0), 0.9
        )
        det = _Detection(cands, fill, norm, (region[0], region[1]))
        fit = _fit(det, list(range(len(cands))), rect_t, rows, cols, box, use_image=True)
    else:
        det = _Detection(cands, fill, np.zeros((1, 1), np.float32), (0, 0))
        fit = _fit(det, list(range(len(cands))), rect_t, rows, cols, box, use_image=False)
    if fit is None:
        raise NoBubblesFound("Bubbles do not form a grid")
    return _public_fit(fit)


# ---------------------------------------------------------------------------
# Kind inference and proposals
# ---------------------------------------------------------------------------


def _glyph_axis(det: _Detection, fit: Dict[str, Any]) -> Optional[str]:
    """Which way printed glyphs inside bubbles repeat.

    ID grids print the digit of each ROW in every column (0 0 0 / 1 1 1), MCQ
    grids print the letter of each COLUMN in every row (A B C D). Returns
    "cols" (glyphs constant along rows -> values run down columns), "rows" or
    None (no glyphs / undecided).
    """
    rows, cols = fit["rows"], fit["cols"]
    if rows < 2 or cols < 2:
        return None
    pw, ph = fit["printed"]
    patches: Dict[Tuple[int, int], np.ndarray] = {}
    height, width = det.norm.shape
    for r, c, idx in fit["_cells"]:
        if det.fill[idx] >= 0.3:
            continue
        cand = det.cands[idx]
        x = cand.cx - det.offset[0]
        y = cand.cy - det.offset[1]
        rx, ry = 0.3 * pw, 0.3 * ph
        xa, xb = int(round(x - rx)), int(round(x + rx)) + 1
        ya, yb = int(round(y - ry)), int(round(y + ry)) + 1
        if xa < 0 or ya < 0 or xb > width or yb > height or xb - xa < 4 or yb - ya < 4:
            continue
        patch = cv2.resize(det.norm[ya:yb, xa:xb], (12, 12), interpolation=cv2.INTER_AREA).astype(np.float64)
        if patch.std() < 6.0:
            continue
        patch = patch - patch.mean()
        patches[(r, c)] = patch / (np.linalg.norm(patch) + 1e-9)
    if len(patches) < max(4, 0.4 * rows * cols):
        return None
    keys = list(patches)
    same_row, same_col = [], []
    for a in range(len(keys)):
        for b in range(a + 1, len(keys)):
            (r1, c1), (r2, c2) = keys[a], keys[b]
            sim = float(np.sum(patches[keys[a]] * patches[keys[b]]))
            if r1 == r2:
                same_row.append(sim)
            elif c1 == c2:
                same_col.append(sim)
    if len(same_row) < 2 or len(same_col) < 2:
        return None
    row_sim, col_sim = float(np.mean(same_row)), float(np.mean(same_col))
    if row_sim - col_sim > 0.15:
        return "cols"
    if col_sim - row_sim > 0.15:
        return "rows"
    return None


def _letters(n: int) -> List[str]:
    if n <= 26:
        return LETTERS[:n]
    return [str(i + 1) for i in range(n)]


def infer_kind(rows: int, cols: int, glyph_axis: Optional[str] = None) -> Tuple[str, str, List[str]]:
    """(kind, axis, values) for a rows x cols grid."""
    if rows * cols == 1:
        return "choice", "cols", ["1"]
    if glyph_axis == "cols":
        # Glyphs repeat along rows: each column is one field, values down.
        if rows == 10:
            return "id", "cols", list(DIGITS)
        if rows in (26, 27):
            return "alpha", "cols", ([" "] + LETTERS) if rows == 27 else list(LETTERS)
        if cols == 1 and rows <= 8:
            return "choice", "cols", _letters(rows)
        return "grid", "cols", _letters(rows)
    if glyph_axis == "rows" and cols in (4, 5):
        return "mcq", "rows", _letters(cols)
    if cols in (4, 5) and rows >= 1:
        return "mcq", "rows", _letters(cols)
    if rows in (26, 27):
        return "alpha", "cols", ([" "] + LETTERS) if rows == 27 else list(LETTERS)
    if rows == 10:
        return "id", "cols", list(DIGITS)
    if cols == 10:
        return "integer", "rows", list(DIGITS)
    if cols == 1 and rows <= 8:
        return "choice", "cols", _letters(rows)
    if rows == 1 and cols <= 3:
        return "choice", "rows", _letters(cols)
    if cols == 2:
        return "truefalse", "rows", ["T", "F"]
    if cols in (3, 6, 7, 8):
        return "mcq", "rows", _letters(cols)
    if rows == 1:
        return "choice", "rows", _letters(cols)
    if cols > rows:
        return "grid", "rows", _letters(cols)
    return "grid", "cols", _letters(rows)


def _kind_from_override(kind: str, rows: int, cols: int) -> Tuple[str, List[str]]:
    from src.generic.fields import BUBBLE_KINDS, KIND_PRESETS

    if kind not in BUBBLE_KINDS:
        raise DrawerError(f"Unknown field kind '{kind}'")
    preset = KIND_PRESETS[kind]
    axis = preset["axis"]
    if kind == "choice":
        axis = "cols" if cols == 1 or (rows > cols) else "rows"
    options = cols if axis == "rows" else rows
    if kind == "mcq" or kind == "grid" or kind == "choice":
        values = ["1"] if rows * cols == 1 else _letters(options)
    elif kind == "truefalse":
        values = ["T", "F"][:options] if options >= 2 else ["T"]
    elif kind == "matrix":
        values = MATRIX_VALUES[:options] if options <= 5 else _letters(options)
    elif kind in ("integer", "numeric", "id", "date"):
        values = DIGITS[:options] if options <= 10 else [str(i) for i in range(options)]
    elif kind == "alpha":
        values = ([" "] + LETTERS) if options == 27 else _letters(options)
    else:
        values = _letters(options)
    return axis, values


def _new_id(prefix: str = "f") -> str:
    return f"{prefix}_{secrets.token_hex(3)}"


def _build_field(
    fit: Dict[str, Any],
    kind: Optional[str],
    start_label: int,
    det: Optional[_Detection],
    name: Optional[str] = None,
) -> Dict[str, Any]:
    from src.generic.fields import KIND_PRESETS

    rows, cols = fit["rows"], fit["cols"]
    if kind:
        axis, values = _kind_from_override(kind, rows, cols)
        chosen = kind
    else:
        glyph = _glyph_axis(det, fit) if det is not None and "_cells" in fit else None
        chosen, axis, values = infer_kind(rows, cols, glyph)
    preset = KIND_PRESETS[chosen]
    row_gap = fit["rowGap"]
    col_gap = fit["colGap"]
    bw, bh = fit["bubble"]
    if row_gap is None:
        row_gap = col_gap if col_gap else round(1.4 * bh, 3)
    if col_gap is None:
        col_gap = row_gap if row_gap else round(1.4 * bw, 3)
    count = rows if axis == "rows" else cols
    field: Dict[str, Any] = {
        "id": _new_id("f"),
        "kind": chosen,
        "origin": [int(fit["origin"][0]), int(fit["origin"][1])],
        "bubble": [int(bw), int(bh)],
        "rows": int(rows),
        "cols": int(cols),
        "rowGap": float(round(row_gap, 3)),
        "colGap": float(round(col_gap, 3)),
        "axis": axis,
        "values": values,
        "role": preset.get("role", "info"),
        "multi": bool(preset.get("multi", False)),
    }
    if chosen in ("mcq", "truefalse", "integer", "matrix") or (chosen == "grid" and axis == "rows" and count > 1):
        end = start_label + count - 1
        field["name"] = name or (f"Questions {start_label}-{end}" if count > 1 else f"Question {start_label}")
        field["labels"] = {"prefix": "Q", "start": int(start_label), "step": 1, "pad": 0}
    else:
        default_names = {"id": "ID", "numeric": "Number", "alpha": "Name", "date": "Date", "choice": "Choice", "grid": "Grid"}
        field["name"] = name or default_names.get(chosen, chosen.title())
        if "join" in preset:
            field["join"] = dict(preset["join"])
            field["labels"] = {"prefix": "Q", "start": 1, "step": 1, "pad": 0}
        elif count == 1:
            field["labels"] = [field["name"]]
        else:
            field["labels"] = [f"{field['name']}_{i + 1}" for i in range(count)]
    field["confidence"] = fit["confidence"]
    field["printed"] = fit["printed"]
    field["residual_px"] = fit["residual_px"]
    field["missing"] = fit["missing"]
    if det is not None and "_inlier" in fit:
        field["detected"] = [
            [round(float(det.cands[i].cx), 1), round(float(det.cands[i].cy), 1)] for i in fit["_inlier"]
        ]
    else:
        field["detected"] = []
    return field


def _clip_field_to_page(field: Dict[str, Any], width: int, height: int) -> None:
    """Shrink the reading box (keeping centres) so the field fits the page."""
    for _ in range(64):
        x, y = field["origin"]
        bw, bh = field["bubble"]
        x1 = x + field["colGap"] * (field["cols"] - 1) + bw
        y1 = y + field["rowGap"] * (field["rows"] - 1) + bh
        if x >= 0 and y >= 0 and x1 < width and y1 < height:
            return
        if bw <= 4 or bh <= 4:
            break
        field["bubble"] = [bw - 2, bh - 2]
        field["origin"] = [x + 1, y + 1]
    x, y = field["origin"]
    field["origin"] = [max(0, x), max(0, y)]


def propose_field(
    gray: np.ndarray,
    rect: Sequence[float],
    kind: Optional[str] = None,
    start_label: int = 1,
    rows: Optional[int] = None,
    cols: Optional[int] = None,
    box: Union[str, float] = "auto",
) -> Dict[str, Any]:
    """Turn a rough user rectangle into an exact CRATOR bubble field.

    Returns a field dict (see ``src.generic.fields``): id, name, kind, origin,
    bubble, rows, cols, rowGap, colGap, axis, values, labels, role, multi (+
    join for id/alpha kinds) and extra keys for the UI: confidence (0..1),
    detected ([[x, y], ...] detected bubble centres), printed ([w, h] printed
    outline size), residual_px, missing ([[row, col], ...]).
    Raises NoBubblesFound when nothing bubble-like is inside the rectangle.
    """
    image = _as_image(gray)
    rect_t = parse_rect(rect)
    if rect_t is None or rect_t[2] < 4 or rect_t[3] < 4:
        raise DrawerError("Draw a rectangle around the bubbles")
    det, keep, _ = _detect_in_rect(image, rect_t)
    if not keep:
        raise NoBubblesFound("No bubbles found inside the rectangle")
    fit = _fit(det, keep, rect_t, rows, cols, box)
    if fit is None:
        raise NoBubblesFound("The bubbles inside the rectangle do not form a grid")
    field = _build_field(fit, kind, int(start_label), det)
    _clip_field_to_page(field, image.shape[1], image.shape[0])
    return field


# ---------------------------------------------------------------------------
# Page autodetection
# ---------------------------------------------------------------------------


def _coherence(det: _Detection, idx: Sequence[int]) -> float:
    """Median correlation of members' appearance with the group's median look."""
    patches = []
    height, width = det.norm.shape
    for i in idx:
        c = det.cands[i]
        if det.fill[i] >= 0.45:
            continue
        x, y = c.cx - det.offset[0], c.cy - det.offset[1]
        rx, ry = 0.6 * c.w, 0.6 * c.h
        xa, xb = int(round(x - rx)), int(round(x + rx)) + 1
        ya, yb = int(round(y - ry)), int(round(y + ry)) + 1
        if xa < 0 or ya < 0 or xb > width or yb > height:
            continue
        patch = cv2.resize(det.norm[ya:yb, xa:xb], (16, 16), interpolation=cv2.INTER_AREA).astype(np.float64)
        patch -= patch.mean()
        norm = np.linalg.norm(patch)
        if norm < 1e-6:
            continue
        patches.append(patch / norm)
    if len(patches) < 2:
        return 1.0
    stack = np.stack(patches)
    median = np.median(stack, axis=0)
    median /= np.linalg.norm(median) + 1e-9
    corr = stack.reshape(len(patches), -1) @ median.reshape(-1)
    return float(np.median(corr))


def _group_candidates(det: _Detection, idx: List[int]) -> List[List[int]]:
    """Connected groups of similar-size bubbles in row/column adjacency."""
    if not idx:
        return []
    cands = [det.cands[i] for i in idx]
    n = len(cands)
    cx = np.array([c.cx for c in cands])
    cy = np.array([c.cy for c in cands])
    w = np.array([c.w for c in cands])
    h = np.array([c.h for c in cands])
    size = np.sqrt(w * h)
    is_solid = np.array([c.kind == "solid" for c in cands])
    dx = np.abs(cx[:, None] - cx[None, :])
    dy = np.abs(cy[:, None] - cy[None, :])
    dist = np.hypot(dx, dy)
    ratio = size[:, None] / size[None, :]
    both_outline = (~is_solid[:, None]) & (~is_solid[None, :])
    similar = np.where(both_outline, (ratio > 0.83) & (ratio < 1.2), (ratio > 0.7) & (ratio < 1.43))
    s_min = np.minimum(size[:, None], size[None, :])
    aligned = (dx < 0.35 * s_min) | (dy < 0.35 * s_min)
    np.fill_diagonal(dist, np.inf)
    candidate_links = similar & aligned & (dist > 0.8 * s_min) & (dist < 4.2 * s_min)
    # Nearest aligned neighbour distance per bubble = its local pitch.
    nn = np.where(candidate_links, dist, np.inf).min(axis=1)
    thr = 1.6 * np.minimum(nn[:, None], nn[None, :])
    links = candidate_links & (dist <= thr)
    parent = list(range(n))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    ii, jj = np.nonzero(np.triu(links, 1))
    for a, b in zip(ii.tolist(), jj.tolist()):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    groups: Dict[int, List[int]] = {}
    for a in range(n):
        groups.setdefault(find(a), []).append(idx[a])
    return list(groups.values())


def _split_group(det: _Detection, group: List[int], depth: int = 0) -> List[List[int]]:
    """Split a group where the column/row spacing jumps or occupancy drops."""
    if len(group) < 4 or depth > 6:
        return [group]
    cands = [det.cands[i] for i in group]
    cx = np.array([c.cx for c in cands])
    cy = np.array([c.cy for c in cands])
    weights = _weights(cands)
    size = float(np.median([math.sqrt(c.w * c.h) for c in cands]))
    for values, axis in ((cx, "x"), (cy, "y")):
        centres, members = cluster_1d(values, weights, 0.35 * size)
        if len(centres) < 3:
            continue
        gaps = np.diff(centres)
        med = float(np.median(gaps))
        # Large gap -> separate blocks.
        big = np.flatnonzero(gaps > 1.45 * med)
        if big.size:
            cut = int(big[0])
            left = [group[i] for m in members[: cut + 1] for i in m]
            right = [group[i] for m in members[cut + 1 :] for i in m]
            return _split_group(det, left, depth + 1) + _split_group(det, right, depth + 1)
        # Pitch change between neighbouring lines (e.g. a 2-option column
        # next to a 10-digit roll grid) -> split at the first odd gap.
        odd_gap = np.flatnonzero(np.abs(gaps - med) > 0.12 * med)
        counts = np.array([len(m) for m in members])
        if odd_gap.size and (odd_gap[0] == 0 or odd_gap[-1] == len(gaps) - 1):
            cut = int(odd_gap[0]) if odd_gap[0] == 0 else int(odd_gap[-1])
            side = members[: cut + 1] if cut == 0 else members[cut + 1 :]
            side_count = sum(len(m) for m in side)
            rest_avg = float(np.mean([len(m) for m in (members[1:] if cut == 0 else members[: cut + 1])]))
            per_line = side_count / max(1, len(side))
            if per_line < 0.7 * rest_avg:
                left = [group[i] for m in members[: cut + 1] for i in m]
                right = [group[i] for m in members[cut + 1 :] for i in m]
                return _split_group(det, left, depth + 1) + _split_group(det, right, depth + 1)
        # Sparse edge line (much lower occupancy than the rest).
        med_count = float(np.median(counts))
        for edge_index in (0, len(members) - 1):
            if counts[edge_index] < 0.5 * med_count and med_count >= 3:
                edge = [group[i] for i in members[edge_index]]
                rest = [group[i] for k, m in enumerate(members) if k != edge_index for i in m]
                edge_gap = gaps[0] if edge_index == 0 else gaps[-1]
                if abs(edge_gap - med) > 0.06 * med or counts[edge_index] <= 2:
                    return _split_group(det, rest, depth + 1) + _split_group(det, edge, depth + 1)
    return [group]


def _reading_bands(boxes: List[Tuple[float, float, float, float]]) -> List[int]:
    """Order boxes column-major: blocks left-to-right, top-to-bottom inside a band."""
    n = len(boxes)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: boxes[i][0])
    bands: List[List[int]] = []
    band_x1: List[float] = []
    for i in order:
        x0, y0, x1, y1 = boxes[i]
        placed = False
        for b, members in enumerate(bands):
            bx0 = min(boxes[m][0] for m in members)
            bx1 = band_x1[b]
            overlap = min(x1, bx1) - max(x0, bx0)
            if overlap > 0.5 * min(x1 - x0, bx1 - bx0):
                members.append(i)
                band_x1[b] = max(bx1, x1)
                placed = True
                break
        if not placed:
            bands.append([i])
            band_x1.append(x1)
    result: List[int] = []
    for members in sorted(bands, key=lambda m: min(boxes[i][0] for i in m)):
        result.extend(sorted(members, key=lambda i: boxes[i][1]))
    return result


def autodetect_page(
    gray: np.ndarray,
    box: Union[str, float] = "auto",
    start_label: int = 1,
    read_codes: bool = True,
) -> Dict[str, Any]:
    """Detect every bubble block and barcode/QR code on an aligned page.

    Returns {"fields": [field proposals, see propose_field], "zones": [barcode/
    QR zones], "stats": {"bubbles", "groups", "fields", "zones", "ms"}}.
    MCQ-like blocks are numbered consecutively in exam reading order (blocks
    left-to-right, top-to-bottom within a column band).
    """
    started = time.perf_counter()
    image = _as_image(gray)
    height, width = image.shape[:2]
    det = _extract(image, None, page_mode=True)
    base = [i for i, c in enumerate(det.cands) if c.quality >= 0.4]
    groups = _group_candidates(det, base)
    blocks: List[Tuple[Dict[str, Any], List[int]]] = []
    for group in groups:
        for part in _split_group(det, group):
            if len(part) < 2:
                c = det.cands[part[0]]
                # A lone bubble must be a very clean outline.
                if not (c.kind == "ring" and c.quality >= 0.75 and c.circularity >= 0.85):
                    continue
            keep_local, _ = _consensus([det.cands[i] for i in part], det.fill[part])
            members = [part[i] for i in keep_local]
            if not members:
                continue
            outline = [i for i in members if det.cands[i].kind != "solid"]
            if len(members) >= 2 and len(outline) < max(1, 0.3 * len(members)):
                continue  # all solid blobs: logos, bullets, text
            if len(members) >= 3 and _coherence(det, members) < 0.55:
                continue
            fit = _fit(det, members, None, None, None, box)
            if fit is None:
                continue
            n_cells = fit["rows"] * fit["cols"]
            if n_cells > 1 and len(fit["_inlier"]) < max(2, 0.35 * n_cells):
                continue
            pitch_ref = [p for p in (fit["rowGap"], fit["colGap"]) if p]
            if pitch_ref and max(pitch_ref) > 4.2 * max(fit["printed"]):
                continue
            blocks.append((fit, members))
    # Build proposals; number question-type blocks in reading order.
    boxes = []
    for fit, _ in blocks:
        x, y = fit["origin"]
        bw, bh = fit["bubble"]
        x1 = x + (fit["colGap"] or 0) * (fit["cols"] - 1) + bw
        y1 = y + (fit["rowGap"] or 0) * (fit["rows"] - 1) + bh
        boxes.append((float(x), float(y), float(x1), float(y1)))
    order = _reading_bands(boxes)
    fields: List[Dict[str, Any]] = []
    next_label = int(start_label)
    name_counts: Dict[str, int] = {}
    for i in order:
        fit, members = blocks[i]
        field = _build_field(fit, None, next_label, det)
        if field.get("labels") and isinstance(field["labels"], dict) and "join" not in field:
            count = field["rows"] if field["axis"] == "rows" else field["cols"]
            next_label += count
        else:
            base_name = field["name"]
            name_counts[base_name] = name_counts.get(base_name, 0) + 1
            if name_counts[base_name] > 1:
                field["name"] = f"{base_name} {name_counts[base_name]}"
                if isinstance(field.get("labels"), list):
                    count = len(field["labels"])
                    field["labels"] = [field["name"]] if count == 1 else [f"{field['name']}_{k + 1}" for k in range(count)]
        _clip_field_to_page(field, width, height)
        fields.append(field)
    zones: List[Dict[str, Any]] = []
    if read_codes:
        from src.drawer.codes import find_codes

        zones = find_codes(image)
    elapsed = (time.perf_counter() - started) * 1000.0
    return {
        "fields": fields,
        "zones": zones,
        "stats": {
            "bubbles": int(sum(len(f["detected"]) for f in fields)),
            "candidates": len(base),
            "groups": len(groups),
            "fields": len(fields),
            "zones": len(zones),
            "ms": round(elapsed, 1),
        },
    }


def snap_zone(gray: np.ndarray, rect: Sequence[float], kind: str, **kwargs: Any) -> Dict[str, Any]:
    """See ``src.drawer.codes.snap_zone``."""
    from src.drawer.codes import snap_zone as _snap

    return _snap(gray, rect, kind, **kwargs)
