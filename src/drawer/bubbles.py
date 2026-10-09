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
is the printed bubble grown symmetrically by a margin of up to 22% of its
size into blank paper: never reaching a neighbouring bubble (pitch - 1) and
never covering printed labels that repeat along a row/column. This matches
production templates (the olympiad sheet: printed rings ~33 px, reading box 47 px)
and tolerates a few pixels of residual misalignment on phone photos.
``box="tight"`` returns the printed size; a number is an explicit scale.
``printed`` (measured outline size) is always reported too.

Robustness
----------
* Ring outlines are told apart from printed glyphs and label boxes by
  annulus structure (centred hole), constant stroke width, outline shape and
  a rings-first size consensus; filled marks must match the rings' shape.
* Missing edge rows/columns (outlines merged with a printed line, too faint
  to close) are recovered by template correlation with the confirmed
  bubbles (grid completion inside the user's rectangle).
* Sheets without usable outlines (washed-out boxes, "[A]" brackets) fall
  back to a lattice of the printed option glyphs plus filled marks.
* Outlines printed in drop-out ink (light pink rings 4-15 levels below the
  paper even on the darkest colour channel) are below the thresholds or
  broken by them. A matched filter with the page's own confirmed rings (a
  thin synthetic ring when a rectangle holds none) integrates the whole
  outline and recovers them (see "Faint printed outlines").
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
from src.drawer._grid import cluster_1d, fit_lattice
from src.drawer._imaging import DrawerError, clamp_rect, odd, parse_rect

LETTERS = [chr(code) for code in range(ord("A"), ord("Z") + 1)]
DIGITS = [str(digit) for digit in range(10)]
MATRIX_VALUES = ["P", "Q", "R", "S", "T"]

# Reading-box margin around the printed bubble, as a fraction of its size
# (0.22 -> box ~1.44x the printed outline when the paper around it is blank).
BOX_MARGIN = 0.22


class NoBubblesFound(DrawerError):
    """No bubble grid could be found inside the rectangle."""


# ---------------------------------------------------------------------------
# Detection
# ---------------------------------------------------------------------------


class _Detection:
    """Candidates plus the flattened region they were measured on."""

    def __init__(self, cands: List[Candidate], fill: np.ndarray, norm: np.ndarray, offset: Tuple[int, int],
                 paper: float = 255.0):
        self.cands = cands
        self.fill = fill
        self.norm = norm  # flattened, lightly smoothed uint8 region
        self.offset = offset
        self.paper = paper
        self._ink: Optional[np.ndarray] = None
        self._float: Optional[np.ndarray] = None  # norm as float32 (template matching)
        # Page mode: per printed ring look, its template correlation map.
        self.ring_maps: Optional[List[Dict[str, Any]]] = None


def _extract(image: np.ndarray, rect: Optional[Tuple[float, float, float, float]], page_mode: bool) -> _Detection:
    height, width = image.shape[:2]
    page_max = float(max(width, height))
    if rect is not None:
        x0, y0, x1, y1 = clamp_rect(rect, width, height)
        if x1 - x0 < 4 or y1 - y0 < 4:
            raise DrawerError("Rectangle is outside the page or too small")
        lim = float(min(x1 - x0, y1 - y0))
        # A bubble is never larger than the rectangle, nor than ~1/8 of the
        # page (small pages from cropped samples still allow big bubbles).
        max_size = max(10.0, min(lim * 1.05, max(0.12 * page_max, 60.0)))
        pad = min(0.55 * max_size, 0.3 * lim) + 4.0
        region = clamp_rect((x0 - pad, y0 - pad, (x1 - x0) + 2 * pad, (y1 - y0) + 2 * pad), width, height)
        kernel = odd(max(25.0, 1.25 * max_size))
        min_size = 5.0
        dense = True
    else:
        region = (0, 0, width, height)
        max_size = max(16.0, 0.17 * min(width, height))
        kernel = odd(max(25.0, 1.2 * max_size))
        min_size = max(5.0, 0.0035 * min(width, height))
        dense = False
    cands, norm, offset, paper = _detect.extract_candidates(image, region, min_size, max_size, kernel, dense)
    fill = _detect.fill_scores(norm, offset, cands, paper)
    return _Detection(cands, fill, norm, offset, paper)


def _weights(cands: Sequence[Candidate]) -> np.ndarray:
    factor = {"ring": 1.0, "solid": 0.35, "hough": 0.5}
    return np.array([max(c.quality, 0.02) ** 1.5 * factor.get(c.kind, 0.5) for c in cands])


def _consensus(
    cands: List[Candidate],
    fill: np.ndarray,
    rect: Optional[Tuple[float, float, float, float]] = None,
) -> Tuple[List[int], Optional[Tuple[float, float]]]:
    """Pick the dominant bubble outline; reject letters, digits, label boxes.

    Rings first: the reference size/shape comes from the largest consistent
    set of clean ring outlines (similar size, aspect, hole ratio, constant
    stroke). Filled blobs are admitted only when they match that reference.
    Only when there are no ring outlines at all (every bubble filled) do the
    solid blobs decide.
    """
    n = len(cands)
    if n == 0:
        return [], None
    w = np.array([c.w for c in cands])
    h = np.array([c.h for c in cands])
    size = np.sqrt(w * h)
    log_size = np.log(size)
    log_aspect = np.log(w / h)
    is_solid = np.array([c.kind == "solid" for c in cands])
    hole = np.array([c.hole_ratio for c in cands])
    uniform = np.array([c.uniformity for c in cands])
    clean_ring = (~is_solid) & (uniform >= 0.45)
    pool = clean_ring if clean_ring.any() else np.ones(n, dtype=bool)
    weight = _weights(cands) * np.sqrt(size / np.median(size))
    weight = np.where(pool, weight, 0.0)
    diff = log_size[None, :] - log_size[:, None]  # log(s_j / s_i)
    compat = (
        (np.abs(diff) < 0.16)
        & (np.abs(log_aspect[None, :] - log_aspect[:, None]) < 0.25)
        & np.where(clean_ring[None, :] & clean_ring[:, None], np.abs(hole[None, :] - hole[:, None]) < 0.22, True)
    )
    support = compat.astype(np.float64) @ weight
    support = np.where(pool, support, -1.0)
    if rect is not None and n > 1:
        rx, ry, rw, rh = rect
        rcx, rcy = rx + rw / 2.0, ry + rh / 2.0
        half_diag = 0.5 * math.hypot(rw, rh)
        cx = np.array([c.cx for c in cands])
        cy = np.array([c.cy for c in cands])
        factors = np.ones(n)
        for i in range(n):
            if not pool[i]:
                continue
            members = compat[i] & pool
            mw = weight[members] + 1e-9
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
        support = np.where(support > 0, support * factors, support)
    best = int(np.argmax(support))
    members = [i for i in np.flatnonzero(compat[best]) if pool[i]]
    ref_w = float(np.median(w[members]))
    ref_h = float(np.median(h[members]))
    ref_rings = [i for i in members if not is_solid[i]]
    ref_hole = float(np.median(hole[ref_rings])) if ref_rings else None
    keep: List[int] = []
    for i in range(n):
        lw, lh = math.log(w[i] / ref_w), math.log(h[i] / ref_h)
        if cands[i].kind == "solid":
            ok = -0.2 < lw < 0.42 and -0.2 < lh < 0.42 and cands[i].quality >= 0.3
            if not ok and fill[i] >= 0.6 and cands[i].quality >= 0.5 and abs(log_aspect[i]) < 0.15:
                # A dark round fill inside a faint printed outline is the
                # pen mark alone, often smaller than the outline.
                ok = -0.3 < lw < 0.42 and -0.3 < lh < 0.42
        else:
            ok = abs(lw) < 0.2 and abs(lh) < 0.2
            if ok and cands[i].kind == "ring":
                # Constant-stroke outline required. (The hole ratio itself is
                # not used here: crossed / hashed bubbles have small holes.)
                ok = cands[i].uniformity >= 0.3
        if ok:
            keep.append(i)
    # Shape consistency with the dominant outlines: a square write-in box or
    # a filled square label ("Q") near round bubbles, round letters near
    # square bubbles. A filled bubble keeps the outline's shape (extent).
    ring_keep = [i for i in keep if cands[i].kind == "ring"]
    if len(ring_keep) >= 2:
        med_extent = float(np.median([cands[i].extent for i in ring_keep]))
        med_circ = float(np.median([cands[i].circularity for i in ring_keep]))
        filtered = []
        for i in keep:
            c = cands[i]
            if c.kind == "ring":
                ok = abs(c.extent - med_extent) <= 0.12 and c.circularity >= med_circ - 0.22
            elif c.kind == "solid":
                ok = abs(c.extent - med_extent) <= 0.13 or (len(ring_keep) < 3 and abs(c.extent - med_extent) <= 0.16)
            else:
                ok = True
            if ok:
                filtered.append(i)
        keep = filtered
    if any(cands[i].kind != "solid" for i in keep):
        # Printed letters (a 'C' or 'D' closed by a faint threshold) are solid
        # blobs too; a filled bubble is round or dark.
        keep = [i for i in keep if not (cands[i].kind == "solid" and cands[i].circularity < 0.75 and fill[i] < 0.6)]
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


# ---------------------------------------------------------------------------
# Faint printed outlines
# ---------------------------------------------------------------------------
#
# Sheets printed in drop-out colours leave unfilled bubbles as light pink
# rings only 4-15 levels below the paper, even on the darkest colour channel:
# below the first threshold, or broken into arcs by it. Normalised template
# correlation integrates the whole outline (a few hundred pixels), so these
# rings stand far above the paper noise (correlation 0.6-0.97 against ~0.05
# on blank paper and printed boxes; text matches that high are dark and fail
# the darkness test). A match only counts where the thresholds found nothing
# and the outline really is faint: strong print the thresholds rejected was
# rejected for its shape.

FAINT_NCC = 0.60  # correlation with the ring template
FAINT_DARKNESS = (3.0, 28.0)  # outline darkness below the local paper (levels)
RING_MATCH = 0.8  # an outline this similar to the page's rings is one of them
SIBLING_NCC = 0.40  # weaker match accepted on a lattice node a sibling block confirms
_SYNTHETIC_SHAPE = {"circularity": 0.95, "solidity": 0.97, "extent": 0.79, "hole_ratio": 0.55, "uniformity": 1.0}


def _clean_ring(det: _Detection, i: int) -> bool:
    """An unfilled printed outline (constant stroke, centred hole)."""
    c = det.cands[i]
    return c.kind == "ring" and det.fill[i] < 0.3 and c.uniformity >= 0.6 and c.hole_ratio >= 0.45


def _ring_shape(cands: Sequence[Candidate]) -> Dict[str, float]:
    return {key: float(np.median([getattr(c, key) for c in cands]))
            for key in ("circularity", "solidity", "extent", "hole_ratio", "uniformity")}


def _ring_template(det: _Detection, idx: Sequence[int], w: float, h: float) -> Tuple[np.ndarray, int, int]:
    """Median look of confirmed rings, with a margin of paper around them."""
    hw, hh = int(round(0.75 * w)), int(round(0.75 * h))
    patches = [
        cv2.getRectSubPix(det.norm, (2 * hw + 1, 2 * hh + 1), (det.cands[i].cx - det.offset[0], det.cands[i].cy - det.offset[1]))
        for i in idx
    ]
    return np.median(np.stack(patches).astype(np.float32), axis=0), hw, hh


def _synthetic_ring(d: float) -> Tuple[np.ndarray, int, int]:
    """A thin printed ring of outer diameter ``d`` on paper."""
    hw = int(round(0.75 * d))
    yy, xx = np.mgrid[0 : 2 * hw + 1, 0 : 2 * hw + 1].astype(np.float32) - hw
    stroke = max(1.5, 0.08 * d)
    radius = np.hypot(xx, yy)
    ring = np.clip(1.0 - np.abs(radius - (d / 2.0 - stroke / 2.0)) / (stroke / 2.0 + 0.5), 0.0, 1.0)
    return cv2.GaussianBlur((255.0 - 60.0 * ring).astype(np.float32), (0, 0), 0.8), hw, hw


def _stroke_mask(template: np.ndarray) -> Optional[np.ndarray]:
    """Outline pixels of a template (None when it shows no outline)."""
    paper = float(np.percentile(template, 75))
    depth = paper - float(template.min())
    stroke = template < paper - 0.5 * depth
    if depth < 6.0 or int(stroke.sum()) < 8:
        return None
    return stroke


def _ring_ncc(det: _Detection, template: np.ndarray) -> Optional[np.ndarray]:
    if det._float is None:
        det._float = det.norm.astype(np.float32)
    if template.shape[0] >= det._float.shape[0] or template.shape[1] >= det._float.shape[1]:
        return None
    return cv2.matchTemplate(det._float, template, cv2.TM_CCOEFF_NORMED)


def _faint_matches(
    det: _Detection,
    ncc: np.ndarray,
    stroke: np.ndarray,
    half: Tuple[int, int],
    size: Tuple[float, float],
    shape: Dict[str, float],
    rect: Optional[Tuple[float, float, float, float]] = None,
    exclude: Sequence[Candidate] = (),
) -> List[Candidate]:
    """Faint rings: template matches where no candidate exists yet."""
    hw, hh = half
    w, h = size
    th, tw = stroke.shape
    k = (int(0.8 * w) | 1, int(0.8 * h) | 1)
    peaks = (ncc >= FAINT_NCC) & (ncc >= cv2.dilate(ncc, np.ones((k[1], k[0]), np.uint8)))
    ys, xs = np.nonzero(peaks)
    if len(xs) == 0:
        return []
    centres = np.array([[c.cx, c.cy] for c in list(det.cands) + list(exclude)]) if det.cands or exclude else np.zeros((0, 2))
    limit = 0.5 * min(w, h)
    found: List[Candidate] = []
    for y, x in sorted(zip(ys.tolist(), xs.tolist()), key=lambda p: -float(ncc[p[0], p[1]])):
        dx = dy = 0.0  # sub-pixel peak
        if 0 < x < ncc.shape[1] - 1:
            a, b, c = float(ncc[y, x - 1]), float(ncc[y, x]), float(ncc[y, x + 1])
            dx = float(np.clip(0.5 * (a - c) / (a - 2 * b + c), -0.5, 0.5)) if a - 2 * b + c < 0 else 0.0
        if 0 < y < ncc.shape[0] - 1:
            a, b, c = float(ncc[y - 1, x]), float(ncc[y, x]), float(ncc[y + 1, x])
            dy = float(np.clip(0.5 * (a - c) / (a - 2 * b + c), -0.5, 0.5)) if a - 2 * b + c < 0 else 0.0
        cx, cy = x + dx + hw + det.offset[0], y + dy + hh + det.offset[1]
        if rect is not None and not (rect[0] <= cx <= rect[0] + rect[2] and rect[1] <= cy <= rect[1] + rect[3]):
            continue
        if len(centres) and bool((np.hypot(centres[:, 0] - cx, centres[:, 1] - cy) < limit).any()):
            continue
        if any(math.hypot(f.cx - cx, f.cy - cy) < limit for f in found):
            continue
        patch = det._float[y : y + th, x : x + tw]
        darkness = float(np.median(patch[~stroke])) - float(patch[stroke].mean())
        if not (FAINT_DARKNESS[0] <= darkness <= FAINT_DARKNESS[1]):
            continue
        found.append(
            Candidate(
                cx=float(cx), cy=float(cy), w=float(w), h=float(h), kind="ring", quality=float(min(1.0, ncc[y, x])),
                circularity=shape["circularity"], solidity=shape["solidity"], extent=shape["extent"],
                hole_ratio=shape["hole_ratio"], level=-2, x0=int(round(cx - w / 2.0)), y0=int(round(cy - h / 2.0)),
                uniformity=shape["uniformity"],
            )
        )
    return found


def _page_ring_maps(det: _Detection, blocks: Sequence[Tuple[Dict[str, Any], List[int]]]) -> List[Dict[str, Any]]:
    """Template correlation maps of the page's printed ring looks (from confirmed blocks)."""
    looks: List[List[Any]] = []  # [w, h, ring indices]
    for _, members in blocks:
        rings = [i for i in members if _clean_ring(det, i)]
        if len(rings) < 3:
            continue
        w = float(np.median([det.cands[i].w for i in rings]))
        h = float(np.median([det.cands[i].h for i in rings]))
        for look in looks:
            if abs(math.log(w / look[0])) < 0.1 and abs(math.log(h / look[1])) < 0.1:
                look[2].extend(rings)
                break
        else:
            looks.append([w, h, list(rings)])
    maps: List[Dict[str, Any]] = []
    for w, h, rings in looks:
        template, hw, hh = _ring_template(det, rings, w, h)
        stroke = _stroke_mask(template)
        ncc = _ring_ncc(det, template) if stroke is not None else None
        if ncc is None:
            continue
        maps.append({"w": w, "h": h, "half": (hw, hh), "ncc": ncc, "stroke": stroke,
                     "shape": _ring_shape([det.cands[i] for i in rings])})
    det.ring_maps = maps
    return maps


def _page_faint_rings(det: _Detection) -> List[Candidate]:
    found: List[Candidate] = []
    for m in det.ring_maps or []:
        found += _faint_matches(det, m["ncc"], m["stroke"], m["half"], (m["w"], m["h"]), m["shape"], exclude=found)
    return found


def _ring_match(det: _Detection, cand: Candidate) -> float:
    """Best page-template correlation near a candidate (0 without maps)."""
    best = 0.0
    for m in det.ring_maps or []:
        if abs(math.log(cand.w / m["w"])) > 0.25 or abs(math.log(cand.h / m["h"])) > 0.25:
            continue
        hw, hh = m["half"]
        x = int(round(cand.cx - det.offset[0])) - hw
        y = int(round(cand.cy - det.offset[1])) - hh
        ncc = m["ncc"]
        xa, xb, ya, yb = max(0, x - 2), min(ncc.shape[1], x + 3), max(0, y - 2), min(ncc.shape[0], y + 3)
        if xb > xa and yb > ya:
            best = max(best, float(ncc[ya:yb, xa:xb].max()))
    return best


def _rect_faint_rings(
    det: _Detection, image: np.ndarray, rect: Tuple[float, float, float, float], inside: Sequence[int], keep: Sequence[int]
) -> List[Candidate]:
    """Faint rings inside a user rectangle: the rectangle's own rings are the
    template; without any, thin synthetic rings at the size of the filled
    marks (or over the plausible size range)."""
    clean = [i for i in keep if _clean_ring(det, i)]
    found: List[Candidate] = []
    if clean:
        w = float(np.median([det.cands[i].w for i in clean]))
        h = float(np.median([det.cands[i].h for i in clean]))
        rings = [i for i in clean if abs(math.log(det.cands[i].w / w)) < 0.15 and abs(math.log(det.cands[i].h / h)) < 0.15]
        if rings:
            template, hw, hh = _ring_template(det, rings, w, h)
            stroke = _stroke_mask(template)
            ncc = _ring_ncc(det, template) if stroke is not None else None
            if ncc is not None:
                found = _faint_matches(det, ncc, stroke, (hw, hh), (w, h), _ring_shape([det.cands[i] for i in rings]), rect)
    else:
        fills = [det.cands[i] for i in inside if det.cands[i].kind == "solid" and det.fill[i] >= 0.6
                 and abs(math.log(det.cands[i].w / det.cands[i].h)) < 0.2]
        if fills:
            size = float(np.median([c.size for c in fills]))
            d, top, step = 0.85 * size, 1.3 * size, 1.06
        else:
            d, top, step = 10.0, min(float(min(rect[2], rect[3])), max(0.12 * float(max(image.shape[:2])), 60.0)), 1.12
        score = 0.0
        d = max(8.0, d)
        while d <= top:
            template, hw, hh = _synthetic_ring(d)
            stroke = _stroke_mask(template)
            ncc = _ring_ncc(det, template) if stroke is not None else None
            if ncc is not None:
                matches = _faint_matches(det, ncc, stroke, (hw, hh), (d, d), _SYNTHETIC_SHAPE, rect)
                total = sum(c.quality for c in matches)
                if matches and total > 1.05 * score:
                    found, score = matches, total
            d *= step
    return found if len(clean) + len(found) >= 2 else []


def _detect_in_rect(image: np.ndarray, rect: Tuple[float, float, float, float]) -> Tuple[_Detection, List[int], Optional[Tuple[float, float]]]:
    det = _extract(image, rect, page_mode=False)
    rx, ry, rw, rh = rect

    def evaluate(d: _Detection) -> Tuple[List[int], List[int], Optional[Tuple[float, float]]]:
        inside = [
            i for i, c in enumerate(d.cands)
            if rx <= c.cx <= rx + rw and ry <= c.cy <= ry + rh and c.quality >= 0.2
        ]
        sub = [d.cands[i] for i in inside]
        keep_local, ref = _consensus(sub, d.fill[inside], rect)
        return inside, [inside[i] for i in keep_local], ref

    inside, keep, ref = evaluate(det)
    faint = _rect_faint_rings(det, image, rect, inside, keep)
    if faint:
        merged = det.cands + faint
        fill = _detect.fill_scores(det.norm, det.offset, merged, det.paper)
        det = _Detection(merged, fill, det.norm, det.offset, det.paper)
        inside, keep, ref = evaluate(det)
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
            fill = _detect.fill_scores(det.norm, det.offset, merged, det.paper)
            det = _Detection(merged, fill, det.norm, det.offset, det.paper)
            inside, keep, ref = evaluate(det)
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
            # The outline's dark core lies near the radius (~0.5x size); only
            # search there so nearby print (box lines, labels) is ignored.
            start = int(0.3 * approx)
            stop = min(len(seg) - 1, int(math.ceil(0.62 * approx)) + 1)
            if start >= stop:
                return None
            k = start + int(np.argmin(seg[start:stop]))
            dark = float(seg[k])
            if paper - dark < 8:
                return None
            level = (paper + dark) / 2.0
            limit = min(len(seg) - 1, k + int(math.ceil(0.2 * approx)) + 1)
            for j in range(k, limit):
                if seg[j + 1] >= level:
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


def _ink_mask(det: _Detection) -> np.ndarray:
    if det._ink is None:
        det._ink = (det.norm < det.paper - 40.0).astype(np.uint8)
    return det._ink


def _clear_margin(
    mask: np.ndarray,
    offset: Tuple[int, int],
    centres: np.ndarray,
    rows: int,
    cols: int,
    pw: float,
    ph: float,
    k_max: float,
) -> float:
    """Largest symmetric margin (<= k_max px) whose border stays on blank paper.

    Printed structure (labels, numbers, box lines) repeats along a whole
    column/row of bubbles while student marks do not, so each side's ink is
    summarised by the median across the repeating direction.
    """
    if k_max <= 0 or len(centres) == 0:
        return 0.0
    # Work on the block's own neighbourhood only.
    reach_x = pw / 2.0 + k_max + 3
    reach_y = ph / 2.0 + k_max + 3
    full_h, full_w = mask.shape
    cx0 = int(max(0, math.floor(centres[:, 0].min() - offset[0] - reach_x)))
    cy0 = int(max(0, math.floor(centres[:, 1].min() - offset[1] - reach_y)))
    cx1 = int(min(full_w, math.ceil(centres[:, 0].max() - offset[0] + reach_x) + 1))
    cy1 = int(min(full_h, math.ceil(centres[:, 1].max() - offset[1] + reach_y) + 1))
    if cx1 <= cx0 or cy1 <= cy0:
        return 0.0
    mask = mask[cy0:cy1, cx0:cx1]
    offset = (offset[0] + cx0, offset[1] + cy0)
    height, width = mask.shape
    # Cumulative sums along each axis: a 1-px strip sum is two lookups.
    col_cum = np.vstack([np.zeros((1, width), np.int32), np.cumsum(mask, axis=0, dtype=np.int32)])
    row_cum = np.hstack([np.zeros((height, 1), np.int32), np.cumsum(mask, axis=1, dtype=np.int32)])
    gx = centres[:, 0].reshape(rows, cols) - offset[0]
    gy = centres[:, 1].reshape(rows, cols) - offset[1]

    def vertical(xs: np.ndarray, ya: np.ndarray, yb: np.ndarray) -> np.ndarray:
        inside = (xs >= 0) & (xs < width)
        xi = np.clip(xs, 0, width - 1)
        ya = np.clip(ya, 0, height)
        yb = np.clip(yb, 0, height)
        sums = col_cum[yb, xi] - col_cum[ya, xi]
        return np.where(inside, sums / np.maximum(yb - ya, 1), 1.0)

    def horizontal(ys: np.ndarray, xa: np.ndarray, xb: np.ndarray) -> np.ndarray:
        inside = (ys >= 0) & (ys < height)
        yi = np.clip(ys, 0, height - 1)
        xa = np.clip(xa, 0, width)
        xb = np.clip(xb, 0, width)
        sums = row_cum[yi, xb] - row_cum[yi, xa]
        return np.where(inside, sums / np.maximum(xb - xa, 1), 1.0)

    best_k = k_max
    for k in range(2, int(math.ceil(k_max)) + 1):
        hw = pw / 2.0 + k
        hh = ph / 2.0 + k
        ya = np.round(gy - hh).astype(int)
        yb = np.round(gy + hh).astype(int) + 1
        xa = np.round(gx - hw).astype(int)
        xb = np.round(gx + hw).astype(int) + 1
        left = vertical(np.round(gx - hw).astype(int), ya, yb)
        right = vertical(np.round(gx + hw).astype(int), ya, yb)
        top = horizontal(np.round(gy - hh).astype(int), xa, xb)
        bottom = horizontal(np.round(gy + hh).astype(int), xa, xb)
        blocked = (
            np.median(left, axis=0).max() > 0.12
            or np.median(right, axis=0).max() > 0.12
            or np.median(top, axis=1).max() > 0.12
            or np.median(bottom, axis=1).max() > 0.12
        )
        if blocked:
            best_k = min(best_k, float(k - 2))  # one pixel of safety margin
            break
    return max(0.0, best_k)


def _margin_limit(pw: float, ph: float, px: Optional[float], py: Optional[float]) -> float:
    """Geometric cap of the reading-box margin (px per side)."""
    k = BOX_MARGIN * min(pw, ph)
    if px:
        k = min(k, (px - 1.0 - pw) / 2.0)
    if py:
        k = min(k, (py - 1.0 - ph) / 2.0)
    return max(0.0, k)


def _engine_box(
    pw: float,
    ph: float,
    px: Optional[float],
    py: Optional[float],
    box: Union[str, float],
    clear: Optional[float] = None,
) -> Tuple[int, int]:
    """Engine reading box from the printed size (see module docstring)."""
    if isinstance(box, (int, float)) and not isinstance(box, bool):
        scale = max(0.2, float(box))
        return max(2, int(round(pw * scale))), max(2, int(round(ph * scale)))
    if box == "tight":
        return max(2, int(round(pw))), max(2, int(round(ph)))
    k = _margin_limit(pw, ph, px, py)
    if clear is not None:
        k = min(k, clear)
    return max(2, int(round(pw + 2.0 * k))), max(2, int(round(ph + 2.0 * k)))


def _fit(
    det: _Detection,
    keep: Sequence[int],
    rect: Optional[Tuple[float, float, float, float]],
    rows: Optional[int],
    cols: Optional[int],
    box: Union[str, float],
    use_image: bool = True,
    printed_override: Optional[Tuple[float, float]] = None,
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
    if printed_override is not None:
        # Glyph lattices: the cell (not the small glyph) sets the scale.
        size_w, size_h = max(size_w, printed_override[0]), max(size_h, printed_override[1])
    lattice = fit_lattice(cx, cy, weights, size_w, size_h, rect, rows, cols)
    if lattice is None:
        return None
    n_rows, n_cols = lattice["rows"], lattice["cols"]
    px, py = lattice["px"], lattice["py"]
    inlier = lattice["inlier"]
    # Printed size: sub-pixel from averaged profiles of clean outlines.
    clean = [i for i in rings if inlier[i]]
    pw, ph = size_w, size_h
    if printed_override is not None:
        pw, ph = printed_override
    elif use_image and clean:
        pts = np.array([[cx[i], cy[i]] for i in clean])
        pw, ph = _measure_printed(det.norm, det.offset, pts, size_w, size_h)
    x0_l, y0_l = lattice["x0"], lattice["y0"]
    row_idx = lattice["row"].copy()
    col_idx = lattice["col"].copy()
    if use_image and rect is not None and rows is None and cols is None and (px or py) and printed_override is None:
        template_points = [(cx[i], cy[i]) for i in clean]
        x0_l, y0_l, n_rows, n_cols, add_top, add_left = _complete_grid(
            det, rect, x0_l, y0_l, px, py, n_rows, n_cols, pw, ph, template_points
        )
        row_idx = np.where(inlier, row_idx + add_top, -1)
        col_idx = np.where(inlier, col_idx + add_left, -1)
    lattice = dict(lattice, x0=x0_l, y0=y0_l, row=row_idx, col=col_idx)
    centres = np.array(
        [[x0_l + c * (px or 0.0), y0_l + r * (py or 0.0)] for r in range(n_rows) for c in range(n_cols)]
    )
    clear = None
    if use_image and box == "auto":
        k_max = _margin_limit(pw, ph, px, py)
        clear = _clear_margin(_ink_mask(det), det.offset, centres, n_rows, n_cols, pw, ph, k_max)
    bw, bh = _engine_box(pw, ph, px, py, box, clear)
    origin = [int(round(x0_l - bw / 2.0)), int(round(y0_l - bh / 2.0))]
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


def _cell_patch(norm: np.ndarray, offset: Tuple[int, int], cx: float, cy: float, half_w: float, half_h: float,
                size: int = 20) -> Optional[np.ndarray]:
    height, width = norm.shape
    x, y = cx - offset[0], cy - offset[1]
    xa, xb = int(round(x - half_w)), int(round(x + half_w)) + 1
    ya, yb = int(round(y - half_h)), int(round(y + half_h)) + 1
    if xa < 0 or ya < 0 or xb > width or yb > height or xb - xa < 4 or yb - ya < 4:
        return None
    patch = cv2.resize(norm[ya:yb, xa:xb], (size, size), interpolation=cv2.INTER_AREA).astype(np.float64)
    patch -= patch.mean()
    n = np.linalg.norm(patch)
    return patch / n if n > 1e-6 else None


def _complete_grid(
    det: _Detection,
    rect: Tuple[float, float, float, float],
    x0: float, y0: float, px: Optional[float], py: Optional[float],
    n_rows: int, n_cols: int, pw: float, ph: float,
    template_points: Sequence[Tuple[float, float]],
) -> Tuple[float, float, int, int, int, int]:
    """Extend the lattice by edge rows/columns that look like its bubbles.

    Outlines touching a printed line (box borders) or too faint to close are
    missed by the component analysis; when the predicted cells of an edge
    line inside the rectangle match the appearance of the confirmed bubbles
    (normalised correlation with their mean patch), the line is added.
    Returns (x0, y0, rows, cols, added_top, added_left).
    """
    half_w, half_h = 0.65 * pw, 0.65 * ph
    patches = [p for p in (_cell_patch(det.norm, det.offset, x, y, half_w, half_h) for x, y in template_points)
               if p is not None]
    if len(patches) < 3:
        return x0, y0, n_rows, n_cols, 0, 0
    template = np.mean(np.stack(patches), axis=0)
    template /= np.linalg.norm(template) + 1e-9
    own = [float(np.sum(p * template)) for p in patches]
    # Real (degraded) bubbles score ~0.5-0.9 against the template, paper,
    # letters and label digits ~0-0.3.
    accept = max(0.45, min(0.55, float(np.median(own)) - 0.3))
    rx, ry, rw, rh = rect
    added_top = added_left = 0

    def line_score(points: List[Tuple[float, float]]) -> Optional[float]:
        if not points or any(not (rx <= x <= rx + rw and ry <= y <= ry + rh) for x, y in points):
            return None
        scores = []
        for x, y in points:
            p = _cell_patch(det.norm, det.offset, x, y, half_w, half_h)
            scores.append(-1.0 if p is None else float(np.sum(p * template)))
        scores = np.array(scores)
        if np.median(scores) >= accept and np.mean(scores >= accept - 0.1) >= 0.6:
            return float(np.median(scores))
        return None

    for _ in range(4):
        changed = False
        if py:
            top = [(x0 + c * (px or 0.0), y0 - py) for c in range(n_cols)]
            bottom = [(x0 + c * (px or 0.0), y0 + n_rows * py) for c in range(n_cols)]
            if line_score(bottom) is not None:
                n_rows += 1
                changed = True
            elif line_score(top) is not None:
                y0 -= py
                n_rows += 1
                added_top += 1
                changed = True
        if px:
            left = [(x0 - px, y0 + r * (py or 0.0)) for r in range(n_rows)]
            right = [(x0 + n_cols * px, y0 + r * (py or 0.0)) for r in range(n_rows)]
            if line_score(right) is not None:
                n_cols += 1
                changed = True
            elif line_score(left) is not None:
                x0 -= px
                n_cols += 1
                added_left += 1
                changed = True
        if not changed:
            break
    return x0, y0, n_rows, n_cols, added_top, added_left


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
        context = kernel // 2 + 2
        bx0, by0 = max(0, region[0] - context), max(0, region[1] - context)
        bx1, by1 = min(width, region[2] + context), min(height, region[3] + context)
        flat = _detect.flatten(image[by0:by1, bx0:bx1], kernel)
        raw = np.ascontiguousarray(flat[region[1] - by0 : region[3] - by0, region[0] - bx0 : region[2] - bx0])
        norm = cv2.GaussianBlur(raw, (0, 0), 0.9)
        paper, _ = _detect.paper_stats(raw)
        det = _Detection(cands, fill, norm, (region[0], region[1]), paper)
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
    stack = np.stack([patches[k].reshape(-1) for k in keys])
    sims = stack @ stack.T
    r_idx = np.array([k[0] for k in keys])
    c_idx = np.array([k[1] for k in keys])
    upper = np.triu(np.ones_like(sims, dtype=bool), 1)
    same_row = sims[upper & (r_idx[:, None] == r_idx[None, :])]
    same_col = sims[upper & (c_idx[:, None] == c_idx[None, :]) & (r_idx[:, None] != r_idx[None, :])]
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


def _ring_evidence(det: _Detection, idx: Sequence[int]) -> int:
    """Number of genuine thin printed outlines (not letters with holes)."""
    count = 0
    for i in idx:
        c = det.cands[i]
        if c.kind == "ring" and c.uniformity >= 0.6 and c.hole_ratio >= 0.45 and c.circularity >= 0.75:
            count += 1
    return count


def _glyph_patch(norm: np.ndarray, cand: Candidate, offset: Tuple[int, int]) -> Optional[np.ndarray]:
    height, width = norm.shape
    x, y = cand.cx - offset[0], cand.cy - offset[1]
    xa, xb = int(round(x - cand.w / 2)), int(round(x + cand.w / 2)) + 1
    ya, yb = int(round(y - cand.h / 2)), int(round(y + cand.h / 2)) + 1
    if xa < 0 or ya < 0 or xb > width or yb > height or xb - xa < 3 or yb - ya < 3:
        return None
    patch = cv2.resize(norm[ya:yb, xa:xb], (12, 12), interpolation=cv2.INTER_AREA).astype(np.float64)
    patch -= patch.mean()
    n = np.linalg.norm(patch)
    return patch / n if n > 1e-6 else None


def _glyph_fallback(
    det: _Detection,
    rect: Tuple[float, float, float, float],
    rows: Optional[int],
    cols: Optional[int],
    box: Union[str, float],
) -> Optional[Tuple[Dict[str, Any], _Detection]]:
    """Grid from printed option glyphs + filled marks.

    For sheets whose bubble outlines are invisible (washed-out boxes around
    letters) or not closed (bracket "[A]" bubbles): each cell still carries a
    printed glyph (merged with its brackets by a small horizontal closing)
    or a filled mark. Label columns/rows (question numbers) are dropped
    because, unlike option glyphs, they do not repeat along the lattice line.
    """
    norm, offset, paper = det.norm, det.offset, det.paper
    rx, ry, rw, rh = rect
    for depth in (45.0, 25.0):  # normal print first, then faint grey print
        result = _glyph_lattice(det, rect, rows, cols, box, depth)
        if result is not None:
            return result
    return None


def _glyph_lattice(
    det: _Detection,
    rect: Tuple[float, float, float, float],
    rows: Optional[int],
    cols: Optional[int],
    box: Union[str, float],
    depth: float,
) -> Optional[Tuple[Dict[str, Any], _Detection]]:
    norm, offset, paper = det.norm, det.offset, det.paper
    rx, ry, rw, rh = rect
    ink = (norm < paper - depth).astype(np.uint8)
    n, labels, stats, cents = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n <= 2:
        return None
    hs = stats[1:, cv2.CC_STAT_HEIGHT].astype(np.float64)
    ws = stats[1:, cv2.CC_STAT_WIDTH].astype(np.float64)
    plausible = (hs >= 6) & (hs <= 0.6 * min(rw, rh)) & (ws >= 2)
    if plausible.sum() < 3:
        return None
    glyph_h = float(np.median(hs[plausible]))
    # Merge a letter with its brackets / box remnants (1-3 px away).
    k = max(3, int(round(0.4 * glyph_h)))
    merged = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    n, labels, stats, cents = cv2.connectedComponentsWithStats(merged, connectivity=8)
    blobs: List[Candidate] = []
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in stats[i])
        cx, cy = x + w / 2.0 + offset[0], y + h / 2.0 + offset[1]
        if not (rx <= cx <= rx + rw and ry <= cy <= ry + rh):
            continue
        if h < 6 or h > 0.6 * min(rw, rh) or w > 3.2 * h or w < 0.25 * h or area < 0.12 * w * h:
            continue
        blobs.append(Candidate(cx=cx, cy=cy, w=float(w), h=float(h), kind="glyph", quality=0.6, circularity=0.0,
                               solidity=0.0, extent=area / float(w * h), hole_ratio=0.0, level=0, x0=x + offset[0],
                               y0=y + offset[1]))
    # Filled marks (solid blobs from the main detector) are handled
    # separately: they hide their glyph and show the real cell size.
    filled = [
        det.cands[i] for i in range(len(det.cands))
        if det.cands[i].kind == "solid" and det.fill[i] >= 0.5
        and rx <= det.cands[i].cx <= rx + rw and ry <= det.cands[i].cy <= ry + rh
    ]
    blobs = [b for b in blobs if not any(abs(b.cx - m.cx) < 0.5 * m.w and abs(b.cy - m.cy) < 0.5 * m.h and b.h > 0.6 * m.h
                                         for m in filled)]
    if len(blobs) < 1:
        return None
    # Dominant glyph size.
    heights = np.array([b.h for b in blobs])
    log_h = np.log(heights)
    support = (np.abs(log_h[:, None] - log_h[None, :]) < 0.22).sum(axis=1)
    ref_h = float(np.median(heights[np.abs(log_h - log_h[int(np.argmax(support))]) < 0.22]))
    glyphs = [b for b in blobs if abs(math.log(b.h / ref_h)) < 0.3]
    ref_w = float(np.median([b.w for b in glyphs]))
    marks = [
        det.cands[i] for i in range(len(det.cands))
        if det.cands[i].kind == "solid" and det.fill[i] >= 0.5
        and rx <= det.cands[i].cx <= rx + rw and ry <= det.cands[i].cy <= ry + rh
        and det.cands[i].h >= 1.15 * ref_h and det.cands[i].h <= 4.0 * ref_h
    ]
    # A filled mark hides its glyph: drop glyph blobs inside marks.
    glyphs = [g for g in glyphs if not any(abs(g.cx - m.cx) < m.w / 2 and abs(g.cy - m.cy) < m.h / 2 for m in marks)]
    cands = glyphs + marks
    if len(cands) < 2 or not glyphs:
        return None
    fill = np.array([0.0] * len(glyphs) + [1.0] * len(marks))
    gdet = _Detection(cands, fill, norm, offset, paper)
    size_w, size_h = ref_w, ref_h
    if marks:
        size_w = max(size_w, 0.8 * float(np.median([m.w for m in marks])))
        size_h = max(size_h, 0.8 * float(np.median([m.h for m in marks])))
    cx = np.array([c.cx for c in cands])
    cy = np.array([c.cy for c in cands])
    weights = np.array([1.0] * len(glyphs) + [0.6] * len(marks))
    lattice = fit_lattice(cx, cy, weights, max(size_w, 0.8 * size_h), size_h, rect, rows, cols)
    if lattice is None or lattice["rows"] * lattice["cols"] < 2:
        return None
    # Drop edge label lines whose glyphs do not repeat (question numbers).
    patches = {i: _glyph_patch(norm, cands[i], offset) for i in range(len(glyphs)) if lattice["inlier"][i]}
    def coherence(line_axis: str, index: int) -> Optional[float]:
        key = lattice["col"] if line_axis == "col" else lattice["row"]
        members = [patches[i] for i in patches if patches[i] is not None and key[i] == index]
        if len(members) < 3:
            return None
        stack = np.stack([m.reshape(-1) for m in members])
        sims = stack @ stack.T
        return float((sims.sum() - len(members)) / (len(members) * (len(members) - 1)))
    inlier = lattice["inlier"].copy()
    for axis_name, count in (("col", lattice["cols"]), ("row", lattice["rows"])):
        if count < 3:
            continue
        scores = [coherence(axis_name, i) for i in range(count)]
        known = [s for s in scores if s is not None]
        if len(known) < 3:
            continue
        typical = float(np.median(known))
        key = lattice["col"] if axis_name == "col" else lattice["row"]
        for edge in (0, count - 1):
            if scores[edge] is not None and typical > 0.5 and scores[edge] < typical - 0.3:
                inlier &= key != edge
    keep = [i for i in range(len(cands)) if inlier[i]]
    if len(keep) < 2:
        return None
    # Engine box: filled marks show the real cell size; otherwise the glyph
    # blob (letter + its brackets) is the printed bubble.
    used_marks = [cands[i] for i in keep if cands[i].kind == "solid"]
    if used_marks:
        printed = (float(np.median([m.w for m in used_marks])), float(np.median([m.h for m in used_marks])))
    else:
        printed = (size_w, size_h)
    fit = _fit(gdet, keep, rect, rows, cols, box, use_image=False, printed_override=printed)
    if fit is None:
        return None
    return fit, gdet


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
    fit = _fit(det, keep, rect_t, rows, cols, box) if keep else None
    used = det
    evidence = _ring_evidence(det, fit["_inlier"]) if fit is not None else 0
    weak = fit is None or evidence == 0 or (len(fit["_inlier"]) >= 3 and evidence < 0.5 * len(fit["_inlier"]))
    if weak:
        # No genuine printed outlines: try the glyph lattice (letters in
        # washed-out boxes or brackets, plus filled marks).
        glyph = _glyph_fallback(det, rect_t, rows, cols, box)
        if glyph is not None:
            gfit, gdet = glyph
            g_cells = len(gfit["_inlier"])
            n_cells = len(fit["_inlier"]) if fit is not None else 0
            if fit is None or (g_cells > n_cells and gfit["rows"] * gfit["cols"] > fit["rows"] * fit["cols"]):
                fit, used = gfit, gdet
    if fit is None:
        raise NoBubblesFound("No bubbles found inside the rectangle")
    field = _build_field(fit, kind, int(start_label), used)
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


def _text_context(det: _Detection, idx: Sequence[int]) -> float:
    """Median ink fraction right next to each member (left/right strips of
    0.35x its width, other members blanked). Letters inside words score high
    (neighbouring letters are closer than that); bubbles score ~0."""
    mask = _ink_mask(det)
    height, width = mask.shape
    boxes = []
    for i in idx:
        c = det.cands[i]
        boxes.append((c.cx - det.offset[0], c.cy - det.offset[1], c.w, c.h))
    values = []
    for k, (x, y, w, h) in enumerate(boxes):
        gap = max(2.0, 0.35 * w)
        ya, yb = int(round(y - 0.35 * h)), int(round(y + 0.35 * h)) + 1
        strips = []
        for xa, xb in ((x - w / 2 - gap, x - w / 2 - 1), (x + w / 2 + 1, x + w / 2 + gap)):
            xa_i, xb_i = int(round(xa)), int(round(xb)) + 1
            if xa_i < 0 or xb_i > width or ya < 0 or yb > height or xb_i <= xa_i:
                continue
            region = mask[ya:yb, xa_i:xb_i].astype(np.float32).copy()
            for j, (ox, oy, ow, oh) in enumerate(boxes):
                if j == k:
                    continue
                bx0 = int(round(ox - ow / 2 - 2)) - xa_i
                bx1 = int(round(ox + ow / 2 + 2)) - xa_i
                by0 = int(round(oy - oh / 2 - 2)) - ya
                by1 = int(round(oy + oh / 2 + 2)) - ya
                if bx1 > 0 and by1 > 0 and bx0 < region.shape[1] and by0 < region.shape[0]:
                    region[max(0, by0) : by1, max(0, bx0) : bx1] = 0
            strips.append(float(region.mean()))
        if strips:
            values.append(float(np.mean(strips)))
    return float(np.median(values)) if values else 0.0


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


def _is_outline(c: Candidate) -> bool:
    return c.kind == "ring" and c.uniformity >= 0.6 and c.hole_ratio >= 0.45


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
        # Printed labels between two blocks (question numbers in the gap)
        # fill it with a line off the pitch on both sides that holds no
        # bubble outline: the blocks separate there and the line goes alone.
        for k in range(1, len(centres) - 1):
            if (abs(gaps[k - 1] - med) > 0.08 * med and abs(gaps[k] - med) > 0.08 * med
                    and not any(_is_outline(det.cands[group[i]]) for i in members[k])):
                left = [group[i] for m in members[:k] for i in m]
                right = [group[i] for m in members[k + 1 :] for i in m]
                line = [group[i] for i in members[k]]
                return _split_group(det, left, depth + 1) + _split_group(det, right, depth + 1) + [line]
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


def _drop_non_bubble_blocks(
    det: _Detection, blocks: List[Tuple[Dict[str, Any], List[int]]]
) -> List[Tuple[Dict[str, Any], List[int]]]:
    """Drop regular blocks that are not bubble fields, judged against the page.

    * Write-in boxes (one row of square outlines above roll-number, name or
      numeric-answer columns) on a sheet whose bubbles are round.
    * Marking examples printed in the instructions (a tick, a cross, a dot in
      a circle) and round letters of a text line: every outline of a small
      block holds ink but none is filled, while real answer bubbles are as
      blank as the page's blankest bubble block unless marked.
    """
    extents = [det.cands[i].extent for _, members in blocks for i in members if det.cands[i].kind == "ring"]
    round_page = bool(extents) and float(np.median(extents)) < 0.85
    big = [float(np.median(det.fill[members])) for _, members in blocks if len(members) >= 8]
    blank = min(big) if big else 0.0
    kept = []
    for fit, members in blocks:
        rings = [det.cands[i].extent for i in members if det.cands[i].kind == "ring"]
        if round_page and min(fit["rows"], fit["cols"]) == 1 and rings and float(np.median(rings)) >= 0.9:
            continue
        fills = det.fill[members]
        if len(members) < 8 and bool(np.all((fills >= blank + 0.1) & (fills < 0.45))):
            continue
        kept.append((fit, members))
    return kept


def _attach_sign_columns(
    det: _Detection, blocks: List[Tuple[Dict[str, Any], List[int]]], weak: List[List[int]]
) -> None:
    """Numeric answers with a +/- column: put the sign bubbles back on their grid.

    The sign column (two bubbles at the top, left of a 10-row digit grid) is
    split off as a sparse edge line. The grid gains that column and is marked
    ``_sign``; the two bubbles leave ``weak``.
    """
    for k, (fit, members) in enumerate(blocks):
        px, py = fit["colGap"], fit["rowGap"]
        if fit["rows"] != 10 or not px or not py:
            continue
        x0, y0 = fit["centres"][0]
        size = math.sqrt(fit["printed"][0] * fit["printed"][1])
        for part in weak:
            if len(part) != 2:
                continue
            pair = sorted(part, key=lambda i: det.cands[i].cy)
            if all(
                abs(det.cands[i].cx - (x0 - px)) < 0.25 * px
                and abs(det.cands[i].cy - (y0 + r * py)) < 0.25 * py
                and abs(math.log(det.cands[i].size / size)) < 0.25
                for r, i in enumerate(pair)
            ):
                cols = fit["cols"]
                centres = []
                for r in range(fit["rows"]):
                    line = fit["centres"][r * cols : (r + 1) * cols]
                    centres += [[round(line[0][0] - px, 2), line[0][1]]] + line
                fit = dict(
                    fit,
                    cols=cols + 1,
                    origin=[int(round(x0 - px - fit["bubble"][0] / 2.0)), fit["origin"][1]],
                    centres=centres,
                    missing=[[r, c + 1] for r, c in fit["missing"]] + [[r, 0] for r in range(2, fit["rows"])],
                    _inlier=fit["_inlier"] + pair,
                    _cells=[(r, c + 1, i) for r, c, i in fit["_cells"]] + [(r, 0, i) for r, i in enumerate(pair)],
                    _sign=True,
                )
                blocks[k] = (fit, members + pair)
                weak.remove(part)
                break


def _trim_glyph_lines(
    det: _Detection, fit: Dict[str, Any], members: List[int], box: Union[str, float]
) -> Tuple[Optional[Dict[str, Any]], List[int]]:
    """Drop edge rows/columns held only by unfilled solid blobs.

    A printed header letter ('C' above option C) closed by a faint threshold
    is a solid blob of bubble size sitting on the lattice; a real bubble line
    always shows an outline or a filled mark.
    """
    for _ in range(4):
        drop = set()
        for axis, count in ((0, fit["rows"]), (1, fit["cols"])):
            if count < 3:
                continue
            for edge in (0, count - 1):
                line = [idx for r, c, idx in fit["_cells"] if (r if axis == 0 else c) == edge]
                if line and all(det.cands[idx].kind == "solid" and det.fill[idx] < 0.3 for idx in line):
                    drop.update(line)
        if not drop:
            return fit, members
        members = [i for i in members if i not in drop]
        if len(members) < 3:
            return None, members
        fit = _fit(det, members, None, None, None, box)
        if fit is None:
            return None, members
    return fit, members


def _look_matches(a: Sequence[float], b: Sequence[float], tol: float = 0.25) -> bool:
    """Printed bubble looks [w, h] of similar size and aspect."""
    size = 0.5 * (math.log(a[0] * a[1]) - math.log(b[0] * b[1]))
    aspect = math.log(a[0] / a[1]) - math.log(b[0] / b[1])
    return abs(size) < tol and abs(aspect) < tol


def _drop_odd_tiny_blocks(blocks: List[Tuple[Dict[str, Any], List[int]]]) -> List[Tuple[Dict[str, Any], List[int]]]:
    """Two or three glyphs of a word ("OO" in SCHOOL, the "008" of a class
    number) can form a tiny regular block; real small fields share the look
    of the page's big blocks."""
    looks = [fit["printed"] for fit, members in blocks if len(members) >= 8]
    if not looks:
        return blocks
    return [(fit, members) for fit, members in blocks
            if fit["rows"] * fit["cols"] > 3 or any(_look_matches(fit["printed"], look) for look in looks)]


def _block_box(fit: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x, y = fit["origin"]
    bw, bh = fit["bubble"]
    return (float(x), float(y), x + (fit["colGap"] or 0) * (fit["cols"] - 1) + bw, y + (fit["rowGap"] or 0) * (fit["rows"] - 1) + bh)


def _cell_evidence(det: _Detection, x: float, y: float, pw: float, ph: float) -> Union[int, Candidate, None]:
    """What marks a predicted bubble position: an existing candidate of the
    bubble's size (its index), a faint outline or a dark fill (a new
    candidate), or nothing."""
    near = 0.3 * min(pw, ph)
    for i, c in enumerate(det.cands):
        if (abs(c.cx - x) < near and abs(c.cy - y) < near and c.kind in ("ring", "solid", "hough")
                and abs(math.log(c.w / pw)) < 0.25 and abs(math.log(c.h / ph)) < 0.25):
            return i
    probe = Candidate(cx=x, cy=y, w=pw, h=ph, kind="ring", quality=0.6, circularity=_SYNTHETIC_SHAPE["circularity"],
                      solidity=_SYNTHETIC_SHAPE["solidity"], extent=_SYNTHETIC_SHAPE["extent"],
                      hole_ratio=_SYNTHETIC_SHAPE["hole_ratio"], level=-3, x0=int(round(x - pw / 2.0)), y0=int(round(y - ph / 2.0)))
    if _ring_match(det, probe) >= SIBLING_NCC:
        return probe
    if _detect.fill_scores(det.norm, det.offset, [probe], det.paper)[0] >= 0.45:
        return probe
    return None


def _harmonise_siblings(
    det: _Detection, blocks: List[Tuple[Dict[str, Any], List[int]]], box: Union[str, float]
) -> List[Tuple[Dict[str, Any], List[int]]]:
    """Blocks printed side by side share their rows (stacked blocks their columns).

    A block that stops one line short of its siblings (a row crossed by a pen
    stroke, a nearly invisible ring) gains that line when the sibling's
    lattice predicts it and at least one of its cells shows a bubble there.
    """
    for k in range(len(blocks)):
        for axis in ("rows", "cols"):
            for _ in range(3):
                fit, members = blocks[k]
                pitch = fit["rowGap"] if axis == "rows" else fit["colGap"]
                if not pitch:
                    break
                ax = 1 if axis == "rows" else 0
                start = fit["centres"][0][ax]
                count = fit[axis]
                want_lo, want_hi = 0, count - 1
                box_k = _block_box(fit)
                for j, (other, _) in enumerate(blocks):
                    o_pitch = other["rowGap"] if axis == "rows" else other["colGap"]
                    if j == k or not o_pitch or abs(o_pitch - pitch) > 0.03 * pitch:
                        continue
                    if not _look_matches(other["printed"], fit["printed"], 0.1):
                        continue
                    box_o = _block_box(other)
                    if axis == "rows" and not (box_o[0] >= box_k[2] or box_o[2] <= box_k[0]):
                        continue  # siblings for rows sit side by side
                    if axis == "cols" and not (box_o[1] >= box_k[3] or box_o[3] <= box_k[1]):
                        continue  # ... for columns one above the other
                    offset = (other["centres"][0][ax] - start) / pitch
                    if abs(offset - round(offset)) > 0.15:
                        continue
                    lo = int(round(offset))
                    hi = lo + other[axis] - 1
                    if hi < 0 or lo > count - 1:
                        continue  # no shared line: not the same band of blocks
                    want_lo, want_hi = min(want_lo, lo), max(want_hi, hi)
                if want_lo == 0 and want_hi == count - 1:
                    break
                pw, ph = fit["printed"]
                across = (fit["colGap"] if axis == "rows" else fit["rowGap"]) or 0.0
                n_across = fit["cols"] if axis == "rows" else fit["rows"]
                x0, y0 = fit["centres"][0]
                grown = False
                for line in ([count] if want_hi > count - 1 else []) + ([-1] if want_lo < 0 else []):
                    if axis == "rows":
                        cells = [(x0 + m * across, y0 + line * pitch) for m in range(n_across)]
                    else:
                        cells = [(x0 + line * pitch, y0 + m * across) for m in range(n_across)]
                    if any(bx0 <= cx <= bx1 and by0 <= cy <= by1
                           for j, (other, _) in enumerate(blocks) if j != k
                           for bx0, by0, bx1, by1 in [_block_box(other)] for cx, cy in cells):
                        continue
                    evidence = [_cell_evidence(det, cx, cy, pw, ph) for cx, cy in cells]
                    if all(e is None for e in evidence):
                        continue
                    added = list(members)
                    for e in evidence:
                        if isinstance(e, Candidate):
                            det.cands.append(e)
                            det.fill = np.append(det.fill, _detect.fill_scores(det.norm, det.offset, [e], det.paper))
                            e = len(det.cands) - 1
                        if e is not None and e not in added:
                            added.append(e)
                    refit = _fit(det, added, None, None, None, box)
                    if refit is None or refit[axis] != count + 1:
                        continue
                    blocks[k] = (refit, added)
                    grown = True
                    break
                if not grown:
                    break
    return blocks


def _reading_bands(boxes: List[Tuple[float, float, float, float]], sizes: Optional[Sequence[float]] = None) -> List[int]:
    """Order boxes column-major: blocks left-to-right, top-to-bottom inside a
    band; blocks starting on the same line (tops within half a bubble, see
    ``sizes``) read left to right."""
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
        ordered = sorted(members, key=lambda i: boxes[i][1])
        if sizes is None:
            result.extend(ordered)
            continue
        lines: List[List[int]] = []
        for i in ordered:
            if lines and boxes[i][1] - boxes[lines[-1][0]][1] < 0.5 * min(sizes[i], sizes[lines[-1][0]]):
                lines[-1].append(i)
            else:
                lines.append([i])
        for line in lines:
            result.extend(sorted(line, key=lambda i: boxes[i][0]))
    return result


def _field_box(f: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x, y = f["origin"]
    return (float(x), float(y), x + f["colGap"] * (f["cols"] - 1) + f["bubble"][0], y + f["rowGap"] * (f["rows"] - 1) + f["bubble"][1])


def _combs_off_fields(zones: List[Dict[str, Any]], boxes: Sequence[Tuple[float, float, float, float]]) -> List[Dict[str, Any]]:
    """Square bubbles in a row look like write-in boxes: a comb proposal on
    a bubble field is that field."""
    kept = []
    for zone in zones:
        if zone["kind"] == "icr":
            zx, zy, zw, zh = zone["rect"]
            if any(min(zx + zw, x1) - max(zx, x0) > 0 and min(zy + zh, y1) - max(zy, y0) > 0 for x0, y0, x1, y1 in boxes):
                continue
        kept.append(zone)
    count = 0
    for zone in kept:
        if zone["kind"] == "icr":
            count += 1
            zone["name"] = f"icr_{count}"
    return kept


def _strong_blocks(
    det: _Detection, box: Union[str, float]
) -> Tuple[List[int], List[List[int]], List[Tuple[Dict[str, Any], List[int]]], List[List[int]]]:
    """Regular multi-bubble blocks of the page: (base, groups, strong, weak)."""
    base = [i for i, c in enumerate(det.cands) if c.quality >= 0.4 and (c.kind != "ring" or c.uniformity >= 0.3)]
    groups = _group_candidates(det, base)
    strong: List[Tuple[Dict[str, Any], List[int]]] = []
    weak: List[List[int]] = []
    for group in groups:
        for part in _split_group(det, group):
            if len(part) < 3:
                weak.append(part)
                continue
            keep_local, _ = _consensus([det.cands[i] for i in part], det.fill[part])
            members = [part[i] for i in keep_local]
            if len(members) < 3:
                if members:
                    weak.append(members)
                continue
            outline = [i for i in members if det.cands[i].kind != "solid"]
            if len(outline) < max(2, 0.3 * len(members)):
                continue  # mostly solid blobs: logos, bullets, bold text
            if _coherence(det, members) < 0.55:
                continue  # letters / digits of a text line look different
            fit = _fit(det, members, None, None, None, box)
            if fit is None:
                continue
            fit, members = _trim_glyph_lines(det, fit, members, box)
            if fit is None:
                continue
            n_cells = fit["rows"] * fit["cols"]
            if len(fit["_inlier"]) < max(3, 0.35 * n_cells):
                continue
            pitch_ref = [p for p in (fit["rowGap"], fit["colGap"]) if p]
            if pitch_ref and max(pitch_ref) > 4.2 * max(fit["printed"]):
                continue
            if fit["residual_px"] > 0.12 * min(pitch_ref or [max(fit["printed"]) * 1.5]):
                continue  # not a regular lattice
            if len(members) < 8 and _text_context(det, members) > 0.08:
                continue  # round letters inside words (O, o, 0 ...)
            strong.append((fit, members))
    strong = _drop_non_bubble_blocks(det, strong)
    strong = _drop_odd_tiny_blocks(strong)
    _attach_sign_columns(det, strong, weak)
    return base, groups, strong, weak


def autodetect_page(
    gray: np.ndarray,
    box: Union[str, float] = "auto",
    start_label: int = 1,
    read_codes: bool = True,
    zone_image: Optional[np.ndarray] = None,
    zone_origin: Sequence[float] = (0.0, 0.0),
) -> Dict[str, Any]:
    """Detect every bubble block, barcode/QR code and write-in comb on an aligned page.

    Returns {"fields": [field proposals, see propose_field], "zones": [barcode/
    QR/icr zones], "stats": {"bubbles", "groups", "fields", "zones", "ms"}}.
    MCQ-like blocks are numbered consecutively in exam reading order (blocks
    left-to-right, top-to-bottom within a column band).

    Zones are searched on ``zone_image`` when given: a larger view of the
    sheet whose top-left pixel is page point ``zone_origin`` (one image px per
    page px), e.g. the whole scan around the marker frame; zone rectangles
    are returned in page px and may lie outside the frame. Bubble fields
    always come from ``gray`` (the frame).
    """
    started = time.perf_counter()
    image = _as_image(gray)
    height, width = image.shape[:2]
    det = _extract(image, None, page_mode=True)
    base, groups, strong, weak = _strong_blocks(det, box)
    # Outlines too faint for the thresholds (drop-out ink), recovered with
    # the look of the rings found so far. The blocks are rebuilt only when a
    # recovered ring lies outside every block found (a missed field or a
    # fragmented one); rings inside them only fill known lattices.
    _page_ring_maps(det, strong)
    faint = _page_faint_rings(det)
    if faint:
        det.cands = det.cands + faint
        det.fill = np.concatenate([det.fill, _detect.fill_scores(det.norm, det.offset, faint, det.paper)])
        boxes_found = [_block_box(fit) for fit, _ in strong]
        if any(not any(x0 <= c.cx <= x1 and y0 <= c.cy <= y1 for x0, y0, x1, y1 in boxes_found) for c in faint):
            base, groups, strong, weak = _strong_blocks(det, box)
    strong = _harmonise_siblings(det, strong, box)
    # Dominant bubble sizes/shapes on this page (from regular multi-bubble
    # blocks). One- and two-bubble fields are only trusted when they match.
    dominant: List[Tuple[float, float, float]] = []  # (w, h, ring extent)
    for fit, members in strong:
        rings = [det.cands[i] for i in members if det.cands[i].kind == "ring"]
        if not rings:
            continue
        w_med = float(np.median([c.w for c in rings]))
        h_med = float(np.median([c.h for c in rings]))
        e_med = float(np.median([c.extent for c in rings]))
        if not any(abs(math.log(w_med / d[0])) < 0.1 and abs(math.log(h_med / d[1])) < 0.1 for d in dominant):
            dominant.append((w_med, h_med, e_med))
    blocks: List[Tuple[Dict[str, Any], List[int]]] = list(strong)

    def covered(i: int) -> bool:
        c = det.cands[i]
        for fit, _ in blocks:
            x, y = fit["origin"]
            bw, bh = fit["bubble"]
            x1 = x + (fit["colGap"] or 0) * (fit["cols"] - 1) + bw
            y1 = y + (fit["rowGap"] or 0) * (fit["rows"] - 1) + bh
            if x - 2 <= c.cx <= x1 + 2 and y - 2 <= c.cy <= y1 + 2:
                return True
        return False

    if dominant:
        for part in weak:
            part = [i for i in part if not covered(i)]
            if not part or _text_context(det, part) > 0.08:
                continue
            members = []
            for i in part:
                c = det.cands[i]
                if c.quality < 0.6:
                    continue
                for dw, dh, de in dominant:
                    size_ok = abs(math.log(c.w / dw)) < 0.15 and abs(math.log(c.h / dh)) < 0.15
                    if c.kind == "ring":
                        shape_ok = abs(c.extent - de) <= 0.08 and c.uniformity >= 0.6 and c.circularity >= 0.8
                        # A ring touched by a stray mark (or measured on a
                        # faint threshold) still looks like the page's rings.
                        shape_ok = shape_ok or (size_ok and _ring_match(det, c) >= RING_MATCH)
                    else:
                        shape_ok = abs(c.extent - de) <= 0.12 and c.circularity >= 0.75
                    if size_ok and shape_ok:
                        members.append(i)
                        break
            if not members:
                continue
            if not any(det.cands[i].kind == "ring" for i in members):
                continue  # a lone filled blob is too ambiguous
            fit = _fit(det, members, None, None, None, box)
            if fit is None:
                continue
            blocks.append((fit, members))
    # The printed "how to mark" example (✓ ⊗ ⊙ ◐ beside a filled circle) looks like one row of
    # bubbles, but every circle in it is partly inked. A real row always has clearly empty
    # (fill ≈ 0) or clearly filled (≈ 1) bubbles, so such a row is not proposed: as a question
    # it would also take a number and shift every block after it (designer quick-test sheet:
    # "Question 18" between Q1-17 and Q18-34).
    def marking_example(fit: Dict[str, Any], members: List[int]) -> bool:
        if min(fit["rows"], fit["cols"]) != 1 or len(members) < 3:
            return False
        return all(0.1 <= float(det.fill[i]) <= 0.8 for i in members)

    blocks = [(fit, members) for fit, members in blocks if not marking_example(fit, members)]
    # Build proposals; number question-type blocks in reading order.
    boxes = []
    for fit, _ in blocks:
        x, y = fit["origin"]
        bw, bh = fit["bubble"]
        x1 = x + (fit["colGap"] or 0) * (fit["cols"] - 1) + bw
        y1 = y + (fit["rowGap"] or 0) * (fit["rows"] - 1) + bh
        boxes.append((float(x), float(y), float(x1), float(y1)))
    order = _reading_bands(boxes, [float(fit["bubble"][1]) for fit, _ in blocks])
    fields: List[Dict[str, Any]] = []
    next_label = int(start_label)
    name_counts: Dict[str, int] = {}
    for i in order:
        fit, members = blocks[i]
        field = _build_field(fit, "numeric" if fit.get("_sign") else None, next_label, det)
        if fit.get("_sign"):
            field["values"] = [["+", "-"]] + [list(DIGITS) for _ in range(fit["cols"] - 1)]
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
        from src.drawer.codes import find_zones

        field_boxes = [_field_box(f) for f in fields]
        if zone_image is not None:
            zones = find_zones(_as_image(zone_image), zone_origin, field_boxes)
        else:
            zones = find_zones(image, avoid=field_boxes)
        zones = _combs_off_fields(zones, field_boxes)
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
