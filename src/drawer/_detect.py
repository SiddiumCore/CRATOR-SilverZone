"""Low-level bubble candidate detection.

Pipeline (all on the darkest-colour-channel "ink lightness" so pink/red print
is as visible as black print):

1. Illumination flattening (max-filter background division).
2. Several global thresholds on the flattened image (faint grey print, normal
   print, dark pencil) -> binary ink masks.
3. Connected components on ink (8-connected) and on paper (4-connected). Paper
   components that do not touch the border are holes; each hole is assigned to
   its enclosing ink component, so ring outlines (outer ring + inner hole),
   solid fills and rings with printed letters inside are all recognised with
   vectorised numpy statistics.
4. Survivors get a contour analysis (circularity, convexity) and a quality
   score; detections from different thresholds are merged by NMS and glyphs
   nested inside a ring are suppressed.
5. A HoughCircles fallback recovers rings broken into arcs (faint scans).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.drawer._imaging import ink_lightness, normalize_background_u8, odd


@dataclass
class Candidate:
    cx: float
    cy: float
    w: float
    h: float
    kind: str  # "ring" | "solid" | "hough" | "glyph" (glyph-lattice fallback)
    quality: float
    circularity: float
    solidity: float
    extent: float
    hole_ratio: float
    level: int
    x0: int
    y0: int
    uniformity: float = 1.0  # stroke-width uniformity of an outline (1 = annulus)

    @property
    def size(self) -> float:
        return math.sqrt(max(self.w, 1.0) * max(self.h, 1.0))


def _clip01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def flatten(image: np.ndarray, kernel: int) -> np.ndarray:
    """Illumination-flattened ink lightness (uint8, paper ~255)."""
    return normalize_background_u8(ink_lightness(image), kernel)


def paper_stats(normalized: np.ndarray) -> Tuple[float, float]:
    """Paper level and paper-texture noise of a flattened image.

    Only locally flat pixels (5x5 range below 10 levels) are used, so print
    edges and anti-aliasing do not inflate the noise estimate. Noise comes
    from first differences of neighbouring flat pixels, which ignores slow
    tint changes (pink panels, shading) that widen the histogram.
    """
    sample = normalized
    if sample.size > 160_000:
        # Row subsampling keeps horizontally neighbouring pixels together.
        step = int(math.ceil(sample.size / 160_000))
        sample = np.ascontiguousarray(sample[::step, :])
    if sample.dtype != np.uint8:
        sample = np.clip(sample + 0.5, 0, 255).astype(np.uint8)
    element = np.ones((5, 5), np.uint8)
    local_range = cv2.subtract(cv2.dilate(sample, element), cv2.erode(sample, element))
    flat_mask = local_range < 10
    flat = sample[flat_mask]
    if flat.size < 64:
        flat = sample.reshape(-1)
        flat_mask = np.ones_like(sample, dtype=bool)
    hist = np.bincount(flat, minlength=256).astype(np.float64)
    hist = np.convolve(hist, np.array([1.0, 2.0, 1.0]) / 4.0, mode="same")
    peak = int(np.argmax(hist))
    # Pixels clipped at 255 by the normalisation carry no noise information.
    unclipped = flat_mask & (sample < 255)
    both = unclipped[:, 1:] & unclipped[:, :-1]
    diffs = np.abs(sample[:, 1:].astype(np.int16) - sample[:, :-1].astype(np.int16))[both]
    if diffs.size < 64:
        return float(peak), 2.5
    # Gaussian noise: E|x1 - x2| = 2 sigma / sqrt(pi) = 1.128 sigma.
    noise = float(np.mean(np.minimum(diffs, 12))) / 1.128
    return float(peak), max(1.0, noise)


def threshold_levels(paper: float, noise: float, dense: bool = True) -> List[float]:
    """Darkness thresholds (below paper) tried for candidate extraction.

    The first levels sit just outside the paper noise so faint grey or pink
    outlines (16 levels below paper on photos) still close into rings; shape
    filters reject the noise blobs such a low threshold also produces. Darker
    levels separate filled marks from neighbouring print.
    """
    first = max(9.0, 3.5 * noise)
    if dense:
        deltas = [first, first + 6.0, max(first + 15.0, 27.0), 55.0, 115.0]
    else:
        deltas = [first, max(first + 12.0, 24.0), 70.0]
    levels = []
    for delta in deltas:
        if delta < paper - 10.0 and (not levels or paper - delta < levels[-1] - 5.0):
            levels.append(paper - delta)
    return levels


def _first_pixels(labels: np.ndarray, condition: np.ndarray, count: int) -> np.ndarray:
    """Flat index of the first (raster order) pixel of each label meeting ``condition``."""
    flat_labels = labels.reshape(-1)
    flat_cond = condition.reshape(-1)
    idx = np.flatnonzero(flat_cond)
    first = np.full(count, -1, dtype=np.int64)
    if idx.size == 0:
        return first
    labs = flat_labels[idx]
    unique, positions = np.unique(labs, return_index=True)
    first[unique] = idx[positions]
    return first


def _analyse_level(
    smooth_u8: np.ndarray,
    threshold: float,
    level: int,
    min_size: float,
    max_size: float,
    cache: Dict[Tuple[int, int, int, int, bool], Optional[Candidate]],
) -> List[Candidate]:
    height, width = smooth_u8.shape
    # binary = 1 where smooth < threshold
    _, binary = cv2.threshold(smooth_u8, int(math.ceil(threshold)) - 1, 1, cv2.THRESH_BINARY_INV)
    n_ink, ink_labels, ink_stats, ink_centroids = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n_ink <= 1:
        return []
    xs, ys = ink_stats[:, 0], ink_stats[:, 1]
    ws, hs, areas = ink_stats[:, 2], ink_stats[:, 3], ink_stats[:, 4]
    big = np.maximum(ws, hs)
    small = np.minimum(ws, hs)
    keep = (
        (small >= min_size)
        & (big <= max_size)
        & (small >= 0.42 * big)
        & (areas >= 0.06 * ws * hs)
    )
    keep[0] = False
    if not keep.any():
        return []

    # Holes: paper components (4-connected) not touching the border.
    paper = binary ^ 1
    n_paper, paper_labels, paper_stats_, paper_centroids = cv2.connectedComponentsWithStats(paper, connectivity=4)
    px, py = paper_stats_[:, 0], paper_stats_[:, 1]
    pw, ph, parea = paper_stats_[:, 2], paper_stats_[:, 3], paper_stats_[:, 4]
    # cv2 labels the zero pixels (ink) as 0; paper components start at 1.
    is_hole = (px > 0) & (py > 0) & (px + pw < width) & (py + ph < height)
    is_hole[0] = False
    hole_parent = np.full(n_paper, -1, dtype=np.int64)
    if is_hole.any():
        # The pixel above the first (topmost) pixel of a hole is its enclosing ink.
        cond = np.zeros_like(paper)
        np.bitwise_and(paper[1:, :], binary[:-1, :], out=cond[1:, :])
        first = _first_pixels(paper_labels, cond, n_paper)
        valid = is_hole & (first >= width)
        hole_parent[valid] = ink_labels.reshape(-1)[first[valid] - width]
    hole_sum = np.zeros(n_ink, dtype=np.float64)
    hole_max = np.zeros(n_ink, dtype=np.float64)
    hole_mx = np.zeros(n_ink, dtype=np.float64)
    hole_my = np.zeros(n_ink, dtype=np.float64)
    holes = np.flatnonzero(hole_parent > 0)
    if holes.size:
        parents = hole_parent[holes]
        hole_area = parea[holes].astype(np.float64)
        np.add.at(hole_sum, parents, hole_area)
        np.maximum.at(hole_max, parents, hole_area)
        np.add.at(hole_mx, parents, hole_area * paper_centroids[holes, 0])
        np.add.at(hole_my, parents, hole_area * paper_centroids[holes, 1])

    filled = areas + hole_sum
    extent = filled / np.maximum(ws * hs, 1)
    hole_ratio = hole_sum / np.maximum(filled, 1)
    ink_extent = areas / np.maximum(ws * hs, 1)
    ring_like = keep & (hole_ratio >= 0.18) & (extent >= 0.5)
    solid_like = keep & (hole_ratio < 0.18) & (extent >= 0.55) & (ink_extent >= 0.5)
    # The (area-weighted) hole centre must coincide with the outline centre.
    # Using all holes keeps crossed/hashed bubbles (hole split in pieces).
    if ring_like.any():
        ids = np.flatnonzero(ring_like)
        hcx = hole_mx[ids] / np.maximum(hole_sum[ids], 1)
        hcy = hole_my[ids] / np.maximum(hole_sum[ids], 1)
        bcx = xs[ids] + ws[ids] / 2.0
        bcy = ys[ids] + hs[ids] / 2.0
        off = np.hypot(hcx - bcx, hcy - bcy) / np.maximum(np.sqrt(ws[ids] * hs[ids]), 1)
        # Rings have one dominant hole; letters such as B/8/g have two small.
        frac = hole_max[ids] / np.maximum(hole_sum[ids], 1)
        bad = (off > 0.2) | ((frac < 0.5) & (hole_ratio[ids] < 0.35))
        ring_like[ids[bad]] = False
    survivors = np.flatnonzero(ring_like | solid_like)
    candidates: List[Candidate] = []
    for label in survivors:
        x, y, w, h = int(xs[label]), int(ys[label]), int(ws[label]), int(hs[label])
        # Same component (within a pixel or two) already analysed at an
        # earlier threshold: NMS would merge it anyway.
        key = ((2 * x + w) // 4, (2 * y + h) // 4, w // 3, h // 3, bool(ring_like[label]))
        if key in cache:
            continue
        cache[key] = None
        crop = (ink_labels[y : y + h, x : x + w] == label).astype(np.uint8)
        contours, _ = cv2.findContours(crop, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        if not contours:
            continue
        contour = max(contours, key=cv2.contourArea)
        area = float(cv2.contourArea(contour))
        if area < 4:
            continue
        perimeter = float(cv2.arcLength(contour, True))
        # The 8-connected chain overestimates the true perimeter by ~5-8%.
        circularity = 4.0 * math.pi * area / max(perimeter * perimeter, 1e-6) * 1.08
        hull = cv2.convexHull(contour)
        solidity = area / max(float(cv2.contourArea(hull)), 1e-6)
        moments = cv2.moments(contour)
        if moments["m00"] <= 0:
            continue
        cx = x + moments["m10"] / moments["m00"]
        cy = y + moments["m01"] / moments["m00"]
        kind = "ring" if ring_like[label] else "solid"
        aspect = w / float(h)
        aspect_term = _clip01(1.0 - (max(aspect, 1.0 / aspect) - 1.25) / 1.0)
        shape_term = _clip01((min(circularity, 1.0) - 0.55) / 0.33)
        solid_term = _clip01((solidity - 0.82) / 0.13)
        uniformity = 1.0
        if kind == "ring":
            hr = float(hole_ratio[label])
            ring_term = _clip01((hr - 0.18) / 0.27) if hr < 0.92 else 0.6
            uniformity = stroke_uniformity(crop)
            quality = 0.35 * shape_term + 0.25 * solid_term + 0.25 * ring_term + 0.15 * aspect_term
            # Printed bubble outlines are annuli of constant stroke width;
            # glyphs (0, 6, 9, D, O) and filled label boxes ("Q") are not.
            quality *= 0.35 + 0.65 * uniformity
        else:
            quality = 0.45 * shape_term + 0.35 * solid_term + 0.2 * aspect_term
            quality *= 0.85  # solids are more often text/logos than rings are
        if circularity < 0.5 or solidity < 0.78:
            continue
        # Geometric extent of the OUTER contour (circle ~0.785, square ~1):
        # independent of whether inner letters split or open the hole.
        # (+ half the perimeter: contourArea runs through pixel centres.)
        outline_extent = min(1.0, (area + 0.5 * perimeter) / float(max(w * h, 1)))
        candidates.append(
            Candidate(
                cx=float(cx), cy=float(cy), w=float(w), h=float(h), kind=kind,
                quality=float(quality), circularity=float(min(circularity, 1.2)),
                solidity=float(solidity), extent=float(outline_extent),
                hole_ratio=float(hole_ratio[label]), level=level, x0=x, y0=y,
                uniformity=float(uniformity),
            )
        )
    return candidates


def stroke_uniformity(mask: np.ndarray) -> float:
    """1.0 for a constant-width stroke (annulus), towards 0 for blobs of
    varying thickness. Uses the distance-transform values on the stroke's
    medial ridge (coefficient of variation)."""
    if mask.size == 0 or mask.max() == 0:
        return 0.0
    padded = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    dist = cv2.distanceTransform(padded, cv2.DIST_L2, 3)
    ridge = (dist > 0) & (dist >= cv2.dilate(dist, np.ones((3, 3), np.uint8)) - 1e-6)
    values = dist[ridge]
    if values.size < 6:
        return 0.5
    mean = float(values.mean())
    if mean <= 1e-6:
        return 0.0
    cv = float(values.std()) / mean
    return _clip01(1.0 - (cv - 0.3) / 0.5)


def _nms(candidates: List[Candidate]) -> List[Candidate]:
    """Merge detections of the same object from different thresholds."""
    if not candidates:
        return []
    order = sorted(range(len(candidates)), key=lambda i: -candidates[i].quality)
    kept: List[Candidate] = []
    cx = np.array([c.cx for c in candidates])
    cy = np.array([c.cy for c in candidates])
    size = np.array([c.size for c in candidates])
    suppressed = np.zeros(len(candidates), dtype=bool)
    for i in order:
        if suppressed[i]:
            continue
        kept.append(candidates[i])
        dist = np.hypot(cx - cx[i], cy - cy[i])
        ratio = size / size[i]
        same = (dist < 0.3 * np.minimum(size, size[i])) & (ratio > 0.7) & (ratio < 1.43)
        suppressed |= same
    return kept


def _suppress_nested(candidates: List[Candidate]) -> List[Candidate]:
    """Drop glyphs printed inside a ring (and rings inside a larger ring)."""
    if len(candidates) < 2:
        return candidates
    cx = np.array([c.cx for c in candidates])
    cy = np.array([c.cy for c in candidates])
    w = np.array([c.w for c in candidates])
    h = np.array([c.h for c in candidates])
    quality = np.array([c.quality for c in candidates])
    drop = np.zeros(len(candidates), dtype=bool)
    order = np.argsort(-(w * h))
    for i in order:
        if drop[i]:
            continue
        inside = (
            (np.abs(cx - cx[i]) < 0.32 * w[i])
            & (np.abs(cy - cy[i]) < 0.32 * h[i])
            & (w * h < 0.6 * w[i] * h[i])
            & (w * h > 0.0)
        )
        inside[i] = False
        if not inside.any():
            continue
        # A big container is only a bubble if it is ring-like; then the inner
        # thing is its printed letter. Otherwise keep both (decided later).
        if candidates[i].kind == "ring" and quality[i] >= 0.35:
            drop |= inside
    return [c for c, d in zip(candidates, drop) if not d]


def hough_candidates(
    normalized: np.ndarray, min_size: float, max_size: float, offset: Tuple[int, int]
) -> List[Candidate]:
    """Fallback for rings broken into arcs (very faint print)."""
    image = np.clip(normalized, 0, 255).astype(np.uint8)
    image = cv2.GaussianBlur(image, (0, 0), max(0.8, min_size / 12.0))
    min_r = max(3, int(min_size / 2.0))
    max_r = max(min_r + 2, int(max_size / 2.0))
    found = cv2.HoughCircles(
        image,
        cv2.HOUGH_GRADIENT_ALT,
        dp=1.5,
        minDist=max(4.0, 1.6 * min_r),
        param1=120,
        param2=0.75,
        minRadius=min_r,
        maxRadius=max_r,
    )
    result: List[Candidate] = []
    if found is None:
        return result
    for x, y, r in found.reshape(-1, 3):
        d = 2.0 * float(r)
        result.append(
            Candidate(
                cx=float(x) + offset[0], cy=float(y) + offset[1], w=d, h=d, kind="hough",
                quality=0.45, circularity=1.0, solidity=1.0, extent=0.785, hole_ratio=0.5,
                level=-1, x0=int(x - r) + offset[0], y0=int(y - r) + offset[1],
            )
        )
    return result


def extract_candidates(
    image: np.ndarray,
    region: Tuple[int, int, int, int],
    min_size: float,
    max_size: float,
    kernel: int,
    dense: bool = True,
) -> Tuple[List[Candidate], np.ndarray, Tuple[int, int], float]:
    """Candidates inside ``region`` (x0, y0, x1, y1) of ``image``.

    Returns (candidates in image coordinates, flattened + lightly smoothed
    region (uint8), region offset, paper level).
    """
    height, width = image.shape[:2]
    x0, y0, x1, y1 = region
    # The max-filter background needs half a kernel of context.
    context = kernel // 2 + 2
    bx0, by0 = max(0, x0 - context), max(0, y0 - context)
    bx1, by1 = min(width, x1 + context), min(height, y1 + context)
    flat_big = flatten(image[by0:by1, bx0:bx1], kernel)
    normalized = np.ascontiguousarray(flat_big[y0 - by0 : y1 - by0, x0 - bx0 : x1 - bx0])
    # Light smoothing halves paper noise and bridges 1-px gaps in thin rings
    # while keeping 2-3 px strokes almost as dark.
    sigma = 0.6 if min_size < 10 else 0.9
    smooth = cv2.GaussianBlur(normalized, (0, 0), sigma)
    paper, raw_noise = paper_stats(normalized)
    # The light blur removes roughly half of the (pixel-level) paper noise.
    levels = threshold_levels(paper, 0.55 * raw_noise, dense)
    candidates: List[Candidate] = []
    # (Running levels in threads was measured slower: GIL contention.)
    shared: Dict[Tuple[int, int, int, int, bool], Optional[Candidate]] = {}
    results = [_analyse_level(smooth, levels[i], i, min_size, max_size, shared) for i in range(len(levels))]
    for found in results:
        for cand in found:
            cand.cx += x0
            cand.cy += y0
            cand.x0 += x0
            cand.y0 += y0
        candidates.extend(found)
    merged = _suppress_nested(_nms(candidates))
    return merged, smooth, (x0, y0), float(paper)


def fill_scores(normalized: np.ndarray, offset: Tuple[int, int], cands: Sequence[Candidate], paper: float = 255.0) -> np.ndarray:
    """Darkness of each bubble's interior (0 = paper, 1 = solid ink)."""
    height, width = normalized.shape
    scores = np.zeros(len(cands))
    for i, cand in enumerate(cands):
        rx, ry = 0.28 * cand.w, 0.28 * cand.h
        x = cand.cx - offset[0]
        y = cand.cy - offset[1]
        xa, xb = int(max(0, round(x - rx))), int(min(width, round(x + rx) + 1))
        ya, yb = int(max(0, round(y - ry))), int(min(height, round(y + ry) + 1))
        if xb <= xa or yb <= ya:
            continue
        inner = normalized[ya:yb, xa:xb]
        dark = np.mean(inner < paper - 0.45 * max(paper - 40.0, 40.0))
        scores[i] = float(dark)
    return scores
