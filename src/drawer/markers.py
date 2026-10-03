"""Corner-marker detection for the drawer.

find_corner_markers(gray, marker_image=None) ->
    {"found": bool,
     "centres": [[x, y] x4] in ORIGINAL pixels, order TL, TR, BR, BL,
     "boxes": [[x, y, w, h] x4] marker bounding boxes (original pixels),
     "size_px": float  typical marker width (original pixels),
     "style": "template" | "square" | "circle" | "concentric",
     "confidence": float 0..1,
     "marker_crop": uint8 gray crop of one marker (padded) or None,
     "engine_ok": bool  every marker lies inside the regions CropOnMarkers
                         searches (top 20% / bottom 30% of each half),
     "message": str}

With ``marker_image`` the marker is located by multi-scale template matching
in each corner region. Without it the most marker-like dark blobs near the
four corners are chosen (solid squares, solid circles, concentric targets)
such that the four are alike in size and style and form a plausible page
quadrilateral.
"""

from __future__ import annotations

import itertools
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.drawer._imaging import DrawerError, clamp_rect, normalize_background, odd, parse_rect, to_gray

CORNERS = ("TL", "TR", "BR", "BL")


def sheet_to_marker_ratio(page_width_px: float, marker_width_px: float) -> float:
    """Scan width / marker image width (CropOnMarkers ``sheetToMarkerWidthRatio``)."""
    if not marker_width_px or marker_width_px <= 0:
        raise DrawerError("Marker width must be positive")
    return round(float(page_width_px) / float(marker_width_px), 3)


def _engine_region_ok(x: float, y: float, width: int, height: int, corner: str) -> bool:
    """Mirror CropOnMarkers' quadrant search windows (top 20%, bottom 30%)."""
    mid = width // 2
    top_h = height // 5
    bottom_start = height * 7 // 10
    in_left = x < mid
    if corner in ("TL", "TR"):
        if y >= top_h:
            return False
    elif y < bottom_start:
        return False
    return in_left if corner in ("TL", "BL") else not in_left


def quad_is_plausible(centres: Sequence[Sequence[float]]) -> bool:
    """Corner angles within 62..118 degrees (same rule as the batch runner)."""
    pts = np.asarray(centres, dtype=np.float64).reshape(4, 2)
    for index in range(4):
        prev_pt, pt, next_pt = pts[index - 1], pts[index], pts[(index + 1) % 4]
        a, b = prev_pt - pt, next_pt - pt
        norms = float(np.linalg.norm(a) * np.linalg.norm(b))
        if norms <= 1e-6:
            return False
        cosine = float(np.dot(a, b)) / norms
        if abs(cosine) > math.cos(math.radians(62)):
            return False
    # Convex and non-self-intersecting.
    cross = []
    for index in range(4):
        a = pts[(index + 1) % 4] - pts[index]
        b = pts[(index + 2) % 4] - pts[(index + 1) % 4]
        cross.append(a[0] * b[1] - a[1] * b[0])
    return all(c > 0 for c in cross) or all(c < 0 for c in cross)


def _crop_marker(gray: np.ndarray, box: Sequence[float], pad_fraction: float = 0.15) -> np.ndarray:
    x, y, w, h = (float(v) for v in box)
    pad = pad_fraction * max(w, h)
    height, width = gray.shape[:2]
    x0, y0, x1, y1 = clamp_rect((x - pad, y - pad, w + 2 * pad, h + 2 * pad), width, height)
    return np.ascontiguousarray(gray[y0:y1, x0:x1])


def _empty(message: str) -> Dict[str, Any]:
    return {
        "found": False, "centres": [], "boxes": [], "size_px": 0.0, "style": "",
        "confidence": 0.0, "marker_crop": None, "engine_ok": False, "message": message,
    }


# ---------------------------------------------------------------------------
# Template matching
# ---------------------------------------------------------------------------


def _corner_windows(width: int, height: int, fx: float = 0.5, fy: float = 0.36) -> Dict[str, Tuple[int, int, int, int]]:
    wx, wy = int(round(width * fx)), int(round(height * fy))
    return {
        "TL": (0, 0, wx, wy),
        "TR": (width - wx, 0, width, wy),
        "BR": (width - wx, height - wy, width, height),
        "BL": (0, height - wy, wx, height),
    }


def _match_peak(result: np.ndarray) -> Tuple[float, float, float]:
    """Max of a matchTemplate result with sub-pixel (quadratic) refinement."""
    _, max_val, _, max_loc = cv2.minMaxLoc(result)
    x, y = max_loc
    dx = dy = 0.0
    if 0 < x < result.shape[1] - 1:
        l, c, r = result[y, x - 1], result[y, x], result[y, x + 1]
        den = l - 2 * c + r
        if abs(den) > 1e-9:
            dx = float(np.clip(0.5 * (l - r) / den, -0.5, 0.5))
    if 0 < y < result.shape[0] - 1:
        t, c, b = result[y - 1, x], result[y, x], result[y + 1, x]
        den = t - 2 * c + b
        if abs(den) > 1e-9:
            dy = float(np.clip(0.5 * (t - b) / den, -0.5, 0.5))
    return float(max_val), x + dx, y + dy


def _template_search(gray: np.ndarray, marker: np.ndarray) -> Dict[str, Any]:
    height, width = gray.shape[:2]
    marker = to_gray(marker)
    mh, mw = marker.shape[:2]
    if mh < 4 or mw < 4:
        return _empty("Marker image is too small")
    aspect = mh / float(mw)

    def search(image: np.ndarray, widths: Sequence[float]) -> Tuple[float, float, Dict[str, Tuple[float, float, float]]]:
        ih, iw = image.shape[:2]
        windows = _corner_windows(iw, ih)
        best = (-1.0, 0.0, {})
        for tw in widths:
            tw_i = int(round(tw))
            th_i = int(round(tw * aspect))
            if tw_i < 5 or th_i < 5:
                continue
            templ = cv2.resize(marker, (tw_i, th_i), interpolation=cv2.INTER_AREA if tw_i < mw else cv2.INTER_LINEAR)
            templ = cv2.GaussianBlur(templ, (3, 3), 0)
            if float(templ.std()) < 1.0:
                continue
            peaks = {}
            for corner, (x0, y0, x1, y1) in windows.items():
                roi = image[y0:y1, x0:x1]
                if roi.shape[0] <= th_i or roi.shape[1] <= tw_i:
                    peaks = {}
                    break
                res = cv2.matchTemplate(roi, templ, cv2.TM_CCOEFF_NORMED)
                val, px, py = _match_peak(res)
                peaks[corner] = (val, x0 + px + tw_i / 2.0, y0 + py + th_i / 2.0)
            if len(peaks) != 4:
                continue
            score = float(np.mean([p[0] for p in peaks.values()])) - 0.5 * float(np.std([p[0] for p in peaks.values()]))
            if score > best[0]:
                best = (score, float(tw_i), peaks)
        return best

    # Coarse: ~450 px wide, marker 1%..16% of the width.
    coarse_scale = min(1.0, 450.0 / width)
    coarse = cv2.resize(gray, (max(8, int(round(width * coarse_scale))), max(8, int(round(height * coarse_scale)))), interpolation=cv2.INTER_AREA)
    coarse = cv2.GaussianBlur(coarse, (3, 3), 0)
    cw = coarse.shape[1]
    widths = []
    value = max(6.0, 0.01 * cw)
    while value <= 0.16 * cw:
        widths.append(value)
        value *= 1.08
    score, best_w, peaks = search(coarse, widths)
    if not peaks:
        return _empty("Marker not found near the corners")
    # Fine: ~1000 px wide around the coarse scale.
    fine_scale = min(1.0, 1000.0 / width)
    fine = cv2.resize(gray, (max(8, int(round(width * fine_scale))), max(8, int(round(height * fine_scale)))), interpolation=cv2.INTER_AREA)
    fine = cv2.GaussianBlur(fine, (3, 3), 0)
    centre_w = best_w * fine_scale / coarse_scale
    fine_widths = [centre_w * (1.0 + 0.02 * k) for k in range(-5, 6)]
    score_f, best_wf, peaks_f = search(fine, fine_widths)
    if peaks_f:
        score, peaks, scale, tw = score_f, peaks_f, fine_scale, best_wf
    else:
        scale, tw = coarse_scale, best_w
    marker_w_full = tw / scale
    centres = {}
    vals = {}
    # Full-resolution local refinement.
    templ_full = cv2.resize(marker, (max(5, int(round(marker_w_full))), max(5, int(round(marker_w_full * aspect)))),
                            interpolation=cv2.INTER_AREA if marker_w_full < mw else cv2.INTER_LINEAR)
    th_f, tw_f = templ_full.shape[:2]
    for corner, (val, px, py) in peaks.items():
        cx, cy = px / scale, py / scale
        r = 0.6 * max(tw_f, th_f) + 4
        x0, y0, x1, y1 = clamp_rect((cx - tw_f / 2 - r, cy - th_f / 2 - r, tw_f + 2 * r, th_f + 2 * r), width, height)
        roi = gray[y0:y1, x0:x1]
        if roi.shape[0] > th_f and roi.shape[1] > tw_f and min(tw_f, th_f) >= 5:
            res = cv2.matchTemplate(cv2.GaussianBlur(roi, (3, 3), 0), cv2.GaussianBlur(templ_full, (3, 3), 0), cv2.TM_CCOEFF_NORMED)
            v2, qx, qy = _match_peak(res)
            if v2 >= val - 0.1:
                cx, cy, val = x0 + qx + tw_f / 2.0, y0 + qy + th_f / 2.0, max(val, v2)
        centres[corner] = [float(cx), float(cy)]
        vals[corner] = float(val)
    ordered = [centres[c] for c in CORNERS]
    confidence = float(np.mean([vals[c] for c in CORNERS]))
    found = min(vals.values()) >= 0.45 and quad_is_plausible(ordered)
    boxes = [[c[0] - tw_f / 2.0, c[1] - th_f / 2.0, float(tw_f), float(th_f)] for c in ordered]
    best_corner = max(CORNERS, key=lambda c: vals[c])
    crop = _crop_marker(gray, boxes[CORNERS.index(best_corner)], 0.0)
    engine_ok = all(_engine_region_ok(c[0], c[1], width, height, name) for c, name in zip(ordered, CORNERS))
    message = "" if found else (
        "Marker match too weak in corner " + min(vals, key=vals.get) if min(vals.values()) < 0.45 else "Markers do not form a page rectangle"
    )
    return {
        "found": bool(found),
        "centres": [[round(c[0], 2), round(c[1], 2)] for c in ordered],
        "boxes": [[round(v, 2) for v in b] for b in boxes],
        "size_px": round(float(marker_w_full), 2),
        "style": "template",
        "confidence": round(confidence, 3),
        "scores": {c: round(vals[c], 3) for c in CORNERS},
        "marker_crop": crop,
        "engine_ok": bool(engine_ok),
        "message": message,
    }


# ---------------------------------------------------------------------------
# Generic marker detection
# ---------------------------------------------------------------------------


def _blob_candidates(binary: np.ndarray, min_side: float, max_side: float) -> List[Dict[str, Any]]:
    contours, hierarchy = cv2.findContours(binary, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return []
    hierarchy = hierarchy[0]
    depth = np.zeros(len(contours), dtype=np.int32)
    for index in range(len(contours)):
        parent, d = hierarchy[index][3], 0
        while parent >= 0 and d < 64:
            d += 1
            parent = hierarchy[parent][3]
        depth[index] = d
    out = []
    for index, contour in enumerate(contours):
        # Even depth = ink boundary (0: top level, 2: ink inside a frame's
        # hole, e.g. markers inside a printed page border). Odd = holes.
        if depth[index] % 2 == 1:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        if min(w, h) < min_side or max(w, h) > max_side:
            continue
        aspect = w / float(h)
        if not 0.6 <= aspect <= 1.67:
            continue
        area = float(cv2.contourArea(contour))
        if area < 0.3 * w * h:
            continue
        perimeter = float(cv2.arcLength(contour, True))
        circularity = 4.0 * math.pi * area / max(perimeter * perimeter, 1e-6)
        hull_area = float(cv2.contourArea(cv2.convexHull(contour)))
        solidity = area / max(hull_area, 1e-6)
        if solidity < 0.85:
            continue
        mask = np.zeros((h, w), np.uint8)
        cv2.drawContours(mask, [contour - [x, y]], -1, 1, -1)
        inside = binary[y : y + h, x : x + w] > 0
        fill = float((inside & (mask > 0)).sum()) / max(float(mask.sum()), 1.0)
        moments = cv2.moments(contour)
        if moments["m00"] <= 0:
            continue
        cx, cy = moments["m10"] / moments["m00"], moments["m01"] / moments["m00"]
        extent = area / float(w * h)
        # Concentric: a centred hole containing a centred ink child.
        concentric = False
        child = hierarchy[index][2]
        while child >= 0:
            cxh, cyh, cwh, chh = cv2.boundingRect(contours[child])
            if cwh * chh > 0.15 * w * h and abs(cxh + cwh / 2 - cx) < 0.12 * w and abs(cyh + chh / 2 - cy) < 0.12 * h:
                grand = hierarchy[child][2]
                while grand >= 0:
                    gx, gy, gw, gh = cv2.boundingRect(contours[grand])
                    if abs(gx + gw / 2 - cx) < 0.12 * w and abs(gy + gh / 2 - cy) < 0.12 * h and gw * gh > 0.01 * w * h:
                        concentric = True
                        break
                    grand = hierarchy[grand][0]
            if concentric:
                break
            child = hierarchy[child][0]
        style = None
        quality = 0.0
        if concentric and circularity > 0.7:
            style, quality = "concentric", min(1.0, 0.6 + 0.5 * (circularity - 0.7) / 0.2)
        elif fill >= 0.85:
            approx = cv2.approxPolyDP(contour, 0.04 * perimeter, True)
            if len(approx) == 4 and extent >= 0.82:
                style, quality = "square", min(1.0, 0.5 + 0.5 * (extent - 0.82) / 0.15) * min(1.0, fill)
            elif circularity >= 0.78 and 0.68 <= extent <= 0.86:
                style, quality = "circle", min(1.0, 0.5 + 0.5 * (circularity - 0.78) / 0.15) * min(1.0, fill)
        if style is None:
            continue
        aspect_pen = abs(math.log(aspect))
        quality *= max(0.2, 1.0 - aspect_pen)
        out.append({
            "cx": float(cx), "cy": float(cy), "box": [float(x), float(y), float(w), float(h)],
            "size": math.sqrt(w * h), "style": style, "quality": float(quality),
        })
    return out


def _dedupe_markers(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge detections across thresholds; a target beats its own inner dot."""
    candidates = sorted(candidates, key=lambda c: (-c["size"], -c["quality"]))
    unique: List[Dict[str, Any]] = []
    for cand in candidates:
        duplicate = False
        for u in unique:
            dist = math.hypot(cand["cx"] - u["cx"], cand["cy"] - u["cy"])
            if dist > 0.4 * max(cand["size"], u["size"]):
                continue
            if cand["size"] < 0.7 * u["size"]:
                # Nested inside a larger blob (inner dot / ring of a target).
                duplicate = True
                break
            if dist <= 0.4 * min(cand["size"], u["size"]):
                if cand["quality"] > u["quality"] + 0.05 and cand["size"] > 0.8 * u["size"]:
                    u.update(cand)
                duplicate = True
                break
        if not duplicate:
            unique.append(dict(cand))
    return unique


def _patch(gray: np.ndarray, cand: Dict[str, Any], scale: float) -> Optional[np.ndarray]:
    x, y, w, h = cand["box"]
    pad = 0.15 * max(w, h)
    height, width = gray.shape[:2]
    x0, y0, x1, y1 = clamp_rect((x - pad, y - pad, w + 2 * pad, h + 2 * pad), width, height)
    roi = gray[y0:y1, x0:x1]
    if roi.size == 0:
        return None
    patch = cv2.resize(roi, (24, 24), interpolation=cv2.INTER_AREA).astype(np.float64)
    patch -= patch.mean()
    norm = np.linalg.norm(patch)
    return patch / norm if norm > 1e-6 else None


def _generic_search(gray: np.ndarray, engine_regions: bool) -> Dict[str, Any]:
    height, width = gray.shape[:2]
    # Concentric targets have ~2-3 px rings on typical photos; keep enough
    # resolution for their structure to survive.
    scale = min(1.0, 1800.0 / max(width, height))
    small = cv2.resize(gray, (max(8, int(round(width * scale))), max(8, int(round(height * scale)))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    norm = normalize_background(small, odd(0.2 * max(sw, sh)))
    norm8 = np.clip(norm, 0, 255).astype(np.uint8)
    min_side = max(5.0, 0.006 * min(sw, sh))
    max_side = 0.12 * min(sw, sh)
    candidates: List[Dict[str, Any]] = []
    otsu, _ = cv2.threshold(norm8, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    for thr in sorted({int(min(otsu, 200)), 100, 150, 200}):
        _, binary = cv2.threshold(norm8, thr, 255, cv2.THRESH_BINARY_INV)
        candidates.extend(_blob_candidates(binary, min_side, max_side))
    unique = _dedupe_markers(candidates)
    corner_pts = {"TL": (0.0, 0.0), "TR": (sw, 0.0), "BR": (sw, sh), "BL": (0.0, sh)}
    diag = math.hypot(sw, sh)
    per_corner: Dict[str, List[Tuple[float, float, Dict[str, Any]]]] = {}
    for corner in CORNERS:
        options = []
        for cand in unique:
            if engine_regions:
                if not _engine_region_ok(cand["cx"], cand["cy"], sw, sh, corner):
                    continue
            else:
                left = cand["cx"] < 0.4 * sw
                right = cand["cx"] > 0.6 * sw
                top = cand["cy"] < 0.35 * sh
                bottom = cand["cy"] > 0.65 * sh
                ok = {"TL": left and top, "TR": right and top, "BR": right and bottom, "BL": left and bottom}[corner]
                if not ok:
                    continue
            px, py = corner_pts[corner]
            dist = math.hypot(cand["cx"] - px, cand["cy"] - py) / diag
            options.append((cand["quality"] - 1.5 * dist, dist, cand))
        options.sort(key=lambda o: -o[0])
        per_corner[corner] = options[:7]
    if any(not per_corner[c] for c in CORNERS):
        missing = [c for c in CORNERS if not per_corner[c]]
        return _empty("No marker-like blob near corner(s) " + ", ".join(missing))
    # Pairwise appearance similarity of all shortlisted candidates.
    pool: List[Dict[str, Any]] = []
    for corner in CORNERS:
        for _, _, cand in per_corner[corner]:
            if all(cand is not p for p in pool):
                pool.append(cand)
    patches = [_patch(norm8, c, 1.0) for c in pool]
    sim = np.zeros((len(pool), len(pool)))
    for i in range(len(pool)):
        for j in range(i + 1, len(pool)):
            if patches[i] is not None and patches[j] is not None:
                sim[i, j] = sim[j, i] = float(np.sum(patches[i] * patches[j]))
    index_of = {id(c): k for k, c in enumerate(pool)}
    best = None
    for combo in itertools.product(*(per_corner[c] for c in CORNERS)):
        cands = [o[2] for o in combo]
        if len({id(c) for c in cands}) < 4:
            continue
        sizes = np.array([c["size"] for c in cands])
        disp = float(np.std(np.log(sizes)))
        styles = [c["style"] for c in cands]
        mismatch = len(styles) - max(styles.count(s) for s in set(styles))
        pts = [[c["cx"], c["cy"]] for c in cands]
        if not quad_is_plausible(pts):
            continue
        area = 0.5 * abs(sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4)))
        area_frac = area / float(sw * sh)
        if area_frac < 0.25:
            continue
        ids = [index_of[id(c)] for c in cands]
        pair_sim = float(np.mean([sim[a, b] for a, b in itertools.combinations(ids, 2)]))
        distinct = sum(0.3 for s in styles if s == "concentric")
        score = (
            sum(c["quality"] for c in cands)
            + distinct
            - 2.0 * sum(o[1] for o in combo)
            - 4.0 * disp
            - 0.8 * mismatch
            + 2.0 * area_frac
            + 1.0 * pair_sim
        )
        if best is None or score > best[0]:
            best = (score, cands, disp, mismatch)
    if best is None:
        return _empty("Marker candidates do not form a page rectangle")
    _, cands, disp, mismatch = best
    if disp > 0.25:
        return _empty("Corner blobs differ too much in size to be markers")
    # Refine at full resolution: centroid of the blob.
    centres, boxes = [], []
    for cand in cands:
        bx, by, bw, bh = (v / scale for v in cand["box"])
        pad = 0.35 * max(bw, bh) + 3
        x0, y0, x1, y1 = clamp_rect((bx - pad, by - pad, bw + 2 * pad, bh + 2 * pad), width, height)
        roi = gray[y0:y1, x0:x1]
        _, binary = cv2.threshold(roi, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        n, labels, stats, cents = cv2.connectedComponentsWithStats(binary, connectivity=8)
        refined = None
        if n > 1:
            target = np.array([bx + bw / 2 - x0, by + bh / 2 - y0])
            best_i, best_d = None, None
            for i in range(1, n):
                w_i, h_i = stats[i, 2], stats[i, 3]
                if w_i < 0.6 * bw or h_i < 0.6 * bh or w_i > 1.5 * bw or h_i > 1.5 * bh:
                    continue
                d = float(np.hypot(*(np.array([stats[i, 0] + w_i / 2, stats[i, 1] + h_i / 2]) - target)))
                if best_d is None or d < best_d:
                    best_i, best_d = i, d
            if best_i is not None:
                sx, sy, sw_i, sh_i = (int(v) for v in stats[best_i, :4])
                refined = ([x0 + sx + sw_i / 2.0, y0 + sy + sh_i / 2.0], [float(x0 + sx), float(y0 + sy), float(sw_i), float(sh_i)])
        if refined is None:
            refined = ([bx + bw / 2.0, by + bh / 2.0], [bx, by, bw, bh])
        centres.append(refined[0])
        boxes.append(refined[1])
    sizes = [math.sqrt(b[2] * b[3]) for b in boxes]
    rep = int(np.argsort(sizes)[len(sizes) // 2])
    crop = _crop_marker(gray, boxes[rep], 0.15)
    styles = [c["style"] for c in cands]
    style = max(set(styles), key=styles.count)
    confidence = float(np.mean([c["quality"] for c in cands])) * max(0.0, 1.0 - 2.0 * disp) * (1.0 - 0.15 * mismatch)
    engine_ok = all(_engine_region_ok(c[0], c[1], width, height, name) for c, name in zip(centres, CORNERS))
    return {
        "found": True,
        "centres": [[round(c[0], 2), round(c[1], 2)] for c in centres],
        "boxes": [[round(v, 2) for v in b] for b in boxes],
        "size_px": round(float(np.median([b[2] for b in boxes])), 2),
        "style": style,
        "confidence": round(confidence, 3),
        "marker_crop": crop,
        "engine_ok": bool(engine_ok),
        "message": "",
    }


def find_corner_markers(
    gray: np.ndarray,
    marker_image: Optional[np.ndarray] = None,
    engine_regions: bool = True,
) -> Dict[str, Any]:
    """Locate the four corner markers (see module docstring for the schema).

    ``engine_regions`` (generic mode) restricts candidates to the windows the
    runtime CropOnMarkers searches, so a template built from them works at
    run time.
    """
    image = to_gray(gray)
    if min(image.shape[:2]) < 32:
        return _empty("Image is too small")
    if marker_image is not None:
        return _template_search(image, marker_image)
    return _generic_search(image, engine_regions)


def synthetic_marker(style: str, size_px: int = 160) -> Optional[np.ndarray]:
    """A clean marker image for a detected marker style (None for unknown styles).

    A crop taken from one scan carries that scan's blur, tint and scale; used as
    the engine's matching template it can lock onto the wrong marks on other
    scans (the Silverzone Input_2 photo misaligned with a crop from Input_1,
    while a clean target read both perfectly). The shape is drawn edge to edge,
    like the printed mark fills its square, so the engine's erode/subtract step
    sees no paper frame.
    """
    style = str(style or "").lower()
    if style == "concentric":
        from src.design.compile import marker_image

        return marker_image(size_px)
    size = int(size_px)
    if style == "circle":
        supersample = 8
        n = size * supersample
        image = np.full((n, n), 255, np.uint8)
        cv2.circle(image, (n // 2, n // 2), n // 2, 0, -1)
        return cv2.resize(image, (size, size), interpolation=cv2.INTER_AREA)
    if style == "square":
        return np.zeros((size, size), np.uint8)
    return None


def marker_from_rect(gray: np.ndarray, rect: Sequence[float], pad_fraction: float = 0.15) -> Dict[str, Any]:
    """Tighten a user box drawn around one marker to the dark blob inside.

    Returns {"marker_crop": padded gray crop, "box": [x, y, w, h], "centre": [x, y]}.
    """
    image = to_gray(gray)
    height, width = image.shape[:2]
    rect_t = parse_rect(rect)
    if rect_t is None:
        raise DrawerError("Draw a box around one marker")
    x0, y0, x1, y1 = clamp_rect(rect_t, width, height)
    if x1 - x0 < 4 or y1 - y0 < 4:
        raise DrawerError("Marker box is too small")
    roi = image[y0:y1, x0:x1]
    blur = cv2.GaussianBlur(roi, (3, 3), 0)
    _, binary = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    # Merge the rings of a concentric target into one blob.
    k = odd(max(3, 0.04 * min(roi.shape)))
    merged = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        raise DrawerError("No dark marker inside the box")
    rh, rw = roi.shape[:2]
    centre = np.array([rw / 2.0, rh / 2.0])
    diag = math.hypot(rw, rh)
    best, best_score = None, -1.0
    for contour in contours:
        area = float(cv2.contourArea(contour))
        if area < 9:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        touches = x <= 0 or y <= 0 or x + w >= rw or y + h >= rh
        dist = float(np.hypot(x + w / 2.0 - centre[0], y + h / 2.0 - centre[1])) / diag
        score = area * (1.0 - dist) * (0.4 if touches else 1.0)
        if score > best_score:
            best, best_score = (x, y, w, h), score
    if best is None:
        raise DrawerError("No dark marker inside the box")
    x, y, w, h = best
    box = [float(x0 + x), float(y0 + y), float(w), float(h)]
    crop = _crop_marker(image, box, pad_fraction)
    return {
        "marker_crop": crop,
        "box": [round(v, 2) for v in box],
        "centre": [round(box[0] + w / 2.0, 2), round(box[1] + h / 2.0, 2)],
    }
