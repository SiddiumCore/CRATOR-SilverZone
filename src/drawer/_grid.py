"""Robust bubble-grid fitting (pitch inference, least squares, hints)."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


def cluster_1d(values: np.ndarray, weights: np.ndarray, tol: float) -> Tuple[np.ndarray, List[np.ndarray]]:
    """Greedy clustering of sorted 1-D values (gap to running mean > tol splits)."""
    order = np.argsort(values)
    clusters: List[List[int]] = []
    current: List[int] = []
    mean = 0.0
    wsum = 0.0
    for index in order:
        value = float(values[index])
        weight = float(max(weights[index], 1e-6))
        if current and value - mean > tol:
            clusters.append(current)
            current, mean, wsum = [], 0.0, 0.0
        current.append(int(index))
        mean = (mean * wsum + value * weight) / (wsum + weight)
        wsum += weight
    if current:
        clusters.append(current)
    members = [np.asarray(c, dtype=np.int64) for c in clusters]
    centres = np.array(
        [float(np.average(values[m], weights=np.maximum(weights[m], 1e-6))) for m in members]
    )
    return centres, members


def _phase_fit(centres: np.ndarray, weights: np.ndarray, pitch: float) -> Tuple[float, np.ndarray, np.ndarray]:
    """Best offset for a lattice of ``pitch``; returns (offset, index, residual)."""
    angles = 2.0 * math.pi * (centres / pitch)
    s = float(np.sum(weights * np.sin(angles)))
    c = float(np.sum(weights * np.cos(angles)))
    phase = math.atan2(s, c) / (2.0 * math.pi) * pitch
    index = np.round((centres - phase) / pitch)
    residual = centres - phase - index * pitch
    return phase, index, residual


def infer_pitch(
    centres: np.ndarray,
    weights: np.ndarray,
    size: float,
    max_ratio: float = 4.2,
    min_ratio: float = 0.85,
    hint_count: Optional[int] = None,
) -> Optional[float]:
    """Uniform pitch explaining cluster centres, tolerating gaps and extras.

    Candidate pitches are pairwise distances divided by small integers; each is
    scored by inlier weight minus a penalty for lattice positions with no
    cluster (prevents choosing a sub-multiple of the true pitch).
    """
    n = len(centres)
    if n < 2:
        return None
    order = np.argsort(centres)
    c = centres[order]
    w = weights[order]
    lo, hi = min_ratio * size, max_ratio * size
    cands = set()
    for i in range(n):
        for j in range(i + 1, min(n, i + 3)):
            d = c[j] - c[i]
            for k in range(1, 5):
                p = d / k
                if lo <= p <= hi:
                    cands.add(round(p * 2.0) / 2.0)  # 0.5 px bins; refined below
    if not cands:
        return None
    w_mean = float(np.mean(w))
    best: Optional[Tuple[float, float]] = None
    for p in sorted(cands):
        _, index, residual = _phase_fit(c, w, p)
        tol = min(0.22 * p, 0.42 * size)
        inlier = np.abs(residual) < tol
        if inlier.sum() < 2:
            continue
        used = np.unique(index[inlier])
        span = int(used.max() - used.min() + 1)
        missing = span - len(used)
        score = float(np.sum(w[inlier])) - 0.45 * missing * w_mean - 0.25 * float(np.sum(w[~inlier]))
        # Mild preference for tight residuals.
        score -= 0.5 * w_mean * float(np.mean(np.abs(residual[inlier]))) / tol
        if hint_count is not None and hint_count > 1 and span > hint_count:
            score -= (span - hint_count) * w_mean
        if best is None or score > best[0] + 1e-9:
            best = (score, p)
    if best is None:
        return None
    pitch = best[1]
    # Least-squares refinement on inliers.
    for _ in range(2):
        phase, index, residual = _phase_fit(c, w, pitch)
        inlier = np.abs(residual) < min(0.22 * pitch, 0.42 * size)
        if inlier.sum() < 2 or len(np.unique(index[inlier])) < 2:
            break
        a = np.vstack([np.ones(int(inlier.sum())), index[inlier]]).T
        sw = np.sqrt(w[inlier])
        sol, *_ = np.linalg.lstsq(a * sw[:, None], c[inlier] * sw, rcond=None)
        if sol[1] <= 0:
            break
        pitch = float(sol[1])
    return pitch


def _weighted_lsq(index: np.ndarray, values: np.ndarray, weights: np.ndarray, pitch: Optional[float]) -> Tuple[float, Optional[float]]:
    """value = a + index * pitch (pitch refit when >= 2 distinct indices)."""
    sw = np.sqrt(np.maximum(weights, 1e-6))
    if pitch is not None and len(np.unique(index)) >= 2:
        a = np.vstack([np.ones(len(index)), index]).T
        sol, *_ = np.linalg.lstsq(a * sw[:, None], values * sw, rcond=None)
        return float(sol[0]), float(sol[1])
    if pitch is None:
        return float(np.average(values, weights=weights)), None
    return float(np.average(values - index * pitch, weights=weights)), pitch


def fit_lattice(
    cx: np.ndarray,
    cy: np.ndarray,
    weights: np.ndarray,
    size_w: float,
    size_h: float,
    rect: Optional[Tuple[float, float, float, float]] = None,
    rows: Optional[int] = None,
    cols: Optional[int] = None,
    pitch_hint: Optional[Tuple[Optional[float], Optional[float]]] = None,
) -> Optional[Dict[str, Any]]:
    """Fit an axis-aligned lattice to bubble centres.

    Returns dict with x0, y0 (first centre), px, py (None when one column/row),
    rows, cols, assignment arrays (r, c per bubble; -1 for outliers), residuals.
    """
    n = len(cx)
    if n == 0:
        return None
    xs_c, x_members = cluster_1d(cx, weights, 0.35 * size_w)
    ys_c, y_members = cluster_1d(cy, weights, 0.35 * size_h)
    x_w = np.array([weights[m].sum() for m in x_members])
    y_w = np.array([weights[m].sum() for m in y_members])
    px = infer_pitch(xs_c, x_w, size_w, hint_count=cols)
    py = infer_pitch(ys_c, y_w, size_h, hint_count=rows)
    if pitch_hint is not None:
        if px is None and pitch_hint[0]:
            px = pitch_hint[0]
        if py is None and pitch_hint[1]:
            py = pitch_hint[1]

    def assign(values: np.ndarray, pitch: Optional[float], size: float, centres: np.ndarray, cw: np.ndarray):
        if pitch is None:
            # Single line: everything near the dominant cluster.
            main = float(centres[int(np.argmax(cw))])
            index = np.zeros(len(values))
            residual = values - main
            ok = np.abs(residual) < 0.4 * size
            return main, index, residual, ok
        phase, idx_c, _ = _phase_fit(centres, cw, pitch)
        index = np.round((values - phase) / pitch)
        residual = values - phase - index * pitch
        ok = np.abs(residual) < min(0.3 * pitch, 0.45 * size)
        return phase, index, residual, ok

    x_phase, ci, rx, okx = assign(cx, px, size_w, xs_c, x_w)
    y_phase, ri, ry, oky = assign(cy, py, size_h, ys_c, y_w)
    inlier = okx & oky
    if inlier.sum() == 0:
        return None

    # Keep the strongest run of contiguous occupied lattice lines. A whole
    # empty column/row inside a grid is implausible; such a gap means the
    # rectangle reached into a neighbouring block (or a label column).
    def main_run(index: np.ndarray, ok: np.ndarray, pitch: Optional[float], want: Optional[int], centre: Optional[float],
                 values: np.ndarray) -> np.ndarray:
        if pitch is None:
            return ok
        used = np.unique(index[ok]).astype(int)
        if len(used) <= 1:
            return ok
        max_gap = 2 if (want is not None and want > len(used)) else 1
        runs: List[List[int]] = [[used[0]]]
        for value in used[1:]:
            if value - runs[-1][-1] <= max_gap:
                runs[-1].append(value)
            else:
                runs.append([value])
        if len(runs) == 1:
            return ok

        def score(run: List[int]) -> Tuple[float, float]:
            sel = ok & (index >= run[0]) & (index <= run[-1])
            weight = float(weights[sel].sum())
            closeness = 0.0
            if centre is not None and sel.any():
                closeness = -abs(float(np.mean(values[sel])) - centre)
            return weight, closeness

        best_run = max(runs, key=score)
        return ok & (index >= best_run[0]) & (index <= best_run[-1])

    rcx = rect[0] + rect[2] / 2.0 if rect else None
    rcy = rect[1] + rect[3] / 2.0 if rect else None
    inlier = main_run(ci, inlier, px, cols, rcx, cx) & main_run(ri, inlier, py, rows, rcy, cy)
    if inlier.sum() == 0:
        return None
    ci_in = ci[inlier]
    ri_in = ri[inlier]
    c_min, c_max = int(ci_in.min()), int(ci_in.max())
    r_min, r_max = int(ri_in.min()), int(ri_in.max())

    # Honour explicit counts.
    def apply_hint(lo: int, hi: int, want: Optional[int], index: np.ndarray, pitch: Optional[float],
                   phase: float, rect_lo: Optional[float], rect_hi: Optional[float], size: float):
        if want is None or want < 1:
            return lo, hi
        have = hi - lo + 1
        if have == want:
            return lo, hi
        if have > want:
            best = None
            for start in range(lo, hi - want + 2):
                sel = inlier & (index >= start) & (index < start + want)
                score = float(weights[sel].sum())
                if best is None or score > best[0]:
                    best = (score, start)
            return best[1], best[1] + want - 1
        # Need more lines than detected: extend towards free room in rect.
        extra = want - have
        if pitch is None:
            return lo, lo + want - 1
        room_lo = room_hi = 0.0
        if rect_lo is not None:
            first = phase + lo * pitch
            last = phase + hi * pitch
            room_lo = (first - size / 2.0) - rect_lo
            room_hi = rect_hi - (last + size / 2.0)
        add_lo = 0
        for _ in range(extra):
            if room_lo > room_hi:
                add_lo += 1
                room_lo -= pitch
            else:
                room_hi -= pitch
        return lo - add_lo, hi + (extra - add_lo)

    rx0 = rect[0] if rect else None
    rx1 = rect[0] + rect[2] if rect else None
    ry0 = rect[1] if rect else None
    ry1 = rect[1] + rect[3] if rect else None
    c_min, c_max = apply_hint(c_min, c_max, cols, ci, px, x_phase, rx0, rx1, size_w)
    r_min, r_max = apply_hint(r_min, r_max, rows, ri, py, y_phase, ry0, ry1, size_h)
    inlier = inlier & (ci >= c_min) & (ci <= c_max) & (ri >= r_min) & (ri <= r_max)
    if inlier.sum() == 0:
        return None
    n_cols = c_max - c_min + 1
    n_rows = r_max - r_min + 1
    if (px is None and n_cols > 1) or (py is None and n_rows > 1):
        # Count hint without a measurable pitch: spread over the rectangle.
        if px is None and n_cols > 1:
            px = (rect[2] - size_w) / (n_cols - 1) if rect else 1.4 * size_w
        if py is None and n_rows > 1:
            py = (rect[3] - size_h) / (n_rows - 1) if rect else 1.4 * size_h

    # Least-squares refinement of origin and pitch on all inliers.
    w_in = weights[inlier]
    ax, px_fit = _weighted_lsq(ci[inlier] - c_min, cx[inlier], w_in, px)
    ay, py_fit = _weighted_lsq(ri[inlier] - r_min, cy[inlier], w_in, py)
    if px_fit is not None and n_cols > 1:
        px = px_fit
    if py_fit is not None and n_rows > 1:
        py = py_fit
    col = np.where(inlier, ci - c_min, -1).astype(int)
    row = np.where(inlier, ri - r_min, -1).astype(int)
    pred_x = ax + np.maximum(col, 0) * (px or 0.0)
    pred_y = ay + np.maximum(row, 0) * (py or 0.0)
    res = np.hypot(cx - pred_x, cy - pred_y)
    return {
        "x0": ax,
        "y0": ay,
        "px": px if n_cols > 1 else None,
        "py": py if n_rows > 1 else None,
        "px_any": px,
        "py_any": py,
        "rows": n_rows,
        "cols": n_cols,
        "row": row,
        "col": col,
        "inlier": inlier,
        "residual": res,
    }
