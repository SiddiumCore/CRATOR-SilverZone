"""Reading the bubbles of a straightened page.

1. The page is scaled to the template's page size and its contrast stretched.
2. Every bubble gets its average darkness (0 black .. 255 white) and the share
   of dark pixels in its middle (the "centre ink"). Both come from integral
   images, so all bubbles of a block are measured at once.
3. Thresholds: a page-wide one from the largest jump between sorted bubble
   averages, and one per question from the largest jump among its own options
   (the page-wide one is used when the question's own jump is not convincing
   and its options look alike).
4. A bubble darker than its question's threshold is marked. When no option is
   that dark, deliberate centre ink counts (thin slashes, crosses, loops); with
   the template's Light marks level on, a still-blank question gets one more
   look relative to its own paper.

The ink looks exclude the printed ring when a block has clear outlines.
Darkness arithmetic and ink regions already inside the ring stay unchanged.
"""

from __future__ import annotations

from math import ceil, floor
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.imaging import scale_to, stretch_contrast

# The question's paper level for the Light marks look: this percentile of the
# pixels inside its bubbles (marks and printed rings are darker, so 90% is paper).
PAPER_PERCENTILE = 90
PAGE_THRESHOLD = {"white": 200, "black": 100}  # used when no clear jump exists
STROKE_DEFAULTS = {"DARK_PIXEL_THRESHOLD": 180, "MIN_INK_RATIO": 0.04, "MIN_CONTRAST": 0.03, "INNER_MARGIN_RATIO": 0.22}

RING_MIN_CANDIDATES = 4  # Fewer clean windows cannot reliably describe a block's print.
RING_MAX_CANDIDATES = 40  # Bound the work even for large grids.
RING_PAD_RATIO = 0.15  # Grow each window beyond the reading box on every side.
RING_PAD_PIXELS = 2  # Extra window padding for rounding and soft outlines.
RING_PROFILE_BAND = 0.18  # Half-width of the central strip, relative to the box.
RING_SEARCH_MIN = 0.2  # Ignore central option letters when finding side peaks.
RING_SEARCH_MIN_PIXELS = 2  # Keep peak searches off the centre of tiny boxes.
RING_SEARCH_MAX = 0.62  # Include outlines just outside tight reading boxes.
RING_MIN_PEAK = 12  # Each outline must stand this many grey levels above paper noise.
RING_STRONG_SHARE = 0.6  # A side's outline: the innermost point at least this share of the side's darkest one.
RING_INTERIOR_SHARE = 0.4  # Between the inner edges, away from the letter, nothing may be this dark (of the peaks).
RING_PEAK_CONTRAST = 1.8  # Side peaks must dominate the ink between their inner edges.
RING_MAX_OFFSET = 0.15  # Maximum centre displacement as a fraction of the box size.
RING_RADIUS_TOLERANCE = 0.15  # Reject pairs of profiles that do not describe a round ring (relative to the box).
RING_RADIUS_TOLERANCE_PIXELS = 1.0  # ...but never stricter than one pixel (peaks sit on whole pixels).
RING_CLEARANCE_RATIO = 0.08  # Leave soft outline pixels outside the clear-paper ellipse.
RING_CLEARANCE_PIXELS = 1.5  # Minimum clearance from the inner half-peak edge.
RING_MIN_RADIUS = 0.15  # Reject implausibly small clear-paper regions.


class RingInside(NamedTuple):
    """Clear-paper ellipse, in pixels relative to a reading box's centre."""

    dx: float
    dy: float
    rx: float
    ry: float


def _innermost_peak(segment: np.ndarray) -> Optional[int]:
    """Index, counted from the centre outward, of the first strong darkness peak in ``segment``.

    A bubble's own outline always lies nearer its centre than a neighbouring
    row's, which a large reading box on a dense grid can take in; the darkest
    point alone could be that neighbour.
    """
    if not segment.size:
        return None
    top = float(segment.max())
    if top < RING_MIN_PEAK:
        return None
    start = int(np.argmax(segment >= RING_STRONG_SHARE * top))
    falls = np.flatnonzero(np.diff(segment[start:]) <= 0)  # climb outward to that peak's top
    return start + (int(falls[0]) if falls.size else segment.size - 1 - start)


def _ring_profile(
    profile: np.ndarray, centre: float, length: int, other_radius: Optional[float] = None,
) -> Optional[Tuple[float, float, float]]:
    """Ring middle, peak radius and inner radius of one axis (no position loops)."""
    low = max(RING_SEARCH_MIN_PIXELS, round(RING_SEARCH_MIN * length))
    high = round(RING_SEARCH_MAX * length)
    if other_radius is not None:
        # A neighbouring row can enter the padded window. Only a peak close
        # enough to the other axis's radius and the allowed centre offset can
        # belong to this ring; the usual validation still applies below.
        high = min(high, other_radius / (1 - RING_RADIUS_TOLERANCE) + round(RING_MAX_OFFSET * length))
    left_start, left_stop = max(0, ceil(centre - high)), min(profile.size, floor(centre - low) + 1)
    right_start, right_stop = max(0, ceil(centre + low)), min(profile.size, floor(centre + high) + 1)
    if left_start >= left_stop or right_start >= right_stop:
        return None
    left = _innermost_peak(profile[left_start:left_stop][::-1])
    right = _innermost_peak(profile[right_start:right_stop])
    if left is None or right is None:
        return None
    a, b = left_stop - 1 - left, right_start + right
    pa, pb = float(profile[a]), float(profile[b])
    if min(pa, pb) < RING_MIN_PEAK:
        return None
    # First paper pixel walking inward; the boundary lies half a pixel back.
    inward_left = profile[a : int(centre) + 1] < pa / 2
    inward_right = profile[b : ceil(centre) - 1 : -1] < pb / 2
    left_edge, right_edge = int(np.argmax(inward_left)), int(np.argmax(inward_right))
    if not inward_left[left_edge] or not inward_right[right_edge]:
        return None
    edge_left = a + left_edge - 0.5
    edge_right = b - right_edge + 0.5
    inner = np.arange(floor(edge_left) + 1, ceil(edge_right))
    interior = profile[inner]
    if not interior.size or min(pa, pb) < RING_PEAK_CONTRAST * float(interior.mean()):
        return None
    # Clear paper inside: away from the printed letter and a pixel in from each
    # edge, no band as dark as an outline (an outline there means these peaks
    # belong to another ring).
    clear = interior[1:-1][np.abs(inner[1:-1] - centre) >= low]
    if clear.size and float(clear.max()) > RING_INTERIOR_SHARE * max(pa, pb):
        return None
    middle = (a + b) / 2
    if abs(middle - centre) > round(RING_MAX_OFFSET * length):
        return None
    radius = (b - a) / 2
    inside = (edge_right - edge_left) / 2 - max(RING_CLEARANCE_PIXELS, RING_CLEARANCE_RATIO * radius)
    if inside < RING_MIN_RADIUS * length:
        return None
    return middle - centre, radius, inside


def ring_inside(image: np.ndarray, bubbles: Sequence, averages: Sequence[float], size: Sequence[int]) -> Optional[RingInside]:
    """Find the clear paper inside this block's printed rings on this page.

    Average the lightest windows to suppress marks and scan noise. A missing
    or ambiguous outline leaves both ink looks using their original squares.
    """
    w, h = int(size[0]), int(size[1])
    pad = round(RING_PAD_RATIO * max(w, h)) + RING_PAD_PIXELS
    rows, cols = image.shape[:2]
    count = max(RING_MIN_CANDIDATES, min(RING_MAX_CANDIDATES, len(bubbles) // 2))
    candidates = [
        bubbles[i] for i in np.argsort(-np.asarray(averages))[:count]
        if bubbles[i].x >= pad and bubbles[i].y >= pad
        and bubbles[i].x + w + pad <= cols and bubbles[i].y + h + pad <= rows
    ]
    if len(candidates) < RING_MIN_CANDIDATES:
        return None
    windows = np.stack([image[b.y - pad : b.y + h + pad, b.x - pad : b.x + w + pad] for b in candidates])
    # OpenCV sums these small uint8 windows directly into a float32 mean,
    # avoiding numpy's conversion of every candidate window to float32.
    window = cv2.reduce(windows.reshape(len(candidates), -1), 0, cv2.REDUCE_AVG, dtype=cv2.CV_32F).reshape(
        h + 2 * pad, w + 2 * pad,
    )
    darkness = np.maximum(np.percentile(window, PAPER_PERCENTILE) - window, 0)
    cx, cy = pad + (w - 1) / 2, pad + (h - 1) / 2
    band_x, band_y = round(RING_PROFILE_BAND * w), round(RING_PROFILE_BAND * h)
    horizontal = darkness[ceil(cy - band_y) : int(cy + band_y) + 1].mean(axis=0)
    vertical = darkness[:, ceil(cx - band_x) : int(cx + band_x) + 1].mean(axis=1)
    axes = _ring_axes(horizontal, vertical, cx, cy, w, h)
    if axes is None:
        return None
    x, y = axes
    return RingInside(x[0], y[0], x[2], y[2])


def _ring_axes(horizontal: np.ndarray, vertical: np.ndarray, cx: float, cy: float, w: int, h: int):
    """Both axes of one round ring, or None.

    An axis that took a neighbouring outline (it disagrees with the other or
    fails its own checks) is searched once more within the other axis's
    radius; every check still applies to that second answer.
    """
    x = _ring_profile(horizontal, cx, w)
    y = _ring_profile(vertical, cy, h)

    def round_ring(x, y):
        # Radii in the box's own proportions: an oval box around an oval bubble is round here.
        rx, ry = x[1], y[1] * w / h
        return abs(rx - ry) <= max(RING_RADIUS_TOLERANCE * max(rx, ry), RING_RADIUS_TOLERANCE_PIXELS)

    if x is None and y is not None:
        x = _ring_profile(horizontal, cx, w, y[1] * w / h)
    elif y is None and x is not None:
        y = _ring_profile(vertical, cy, h, x[1] * h / w)
    elif x is not None and y is not None and not round_ring(x, y):
        if x[1] / w > y[1] / h:
            x = _ring_profile(horizontal, cx, w, y[1] * w / h)
        else:
            y = _ring_profile(vertical, cy, h, x[1] * h / w)
    if x is None or y is None or not round_ring(x, y):
        return None
    return x, y


def _ink_region_mask(size: Sequence[int], margin_ratio: float, ring: Optional[RingInside]) -> Optional[np.ndarray]:
    """Square intersected with the ellipse; None means use the original square."""
    if ring is None:
        return None
    w, h = int(size[0]), int(size[1])
    mx, my = max(1, round(w * margin_ratio)), max(1, round(h * margin_ratio))
    if w <= 2 * mx or h <= 2 * my:
        return None
    cx, cy = (w - 1) / 2 + ring.dx, (h - 1) / 2 + ring.dy
    corners_x = np.array([mx, w - mx - 1])
    corners_y = np.array([my, h - my - 1])
    if np.max(((corners_x - cx) / ring.rx) ** 2) + np.max(((corners_y - cy) / ring.ry) ** 2) <= 1:
        return None
    yy, xx = np.ogrid[:h, :w]
    mask = ((xx - cx) / ring.rx) ** 2 + ((yy - cy) / ring.ry) ** 2 <= 1
    mask[:my] = False
    mask[h - my :] = False
    mask[:, :mx] = False
    mask[:, w - mx :] = False
    return mask


def _box_sums(integral: np.ndarray, top: np.ndarray, left: np.ndarray, bottom: np.ndarray, right: np.ndarray) -> np.ndarray:
    return (
        integral[bottom, right].astype(np.int64)
        - integral[top, right]
        - integral[bottom, left]
        + integral[top, left]
    )


def _measure_block(page: np.ndarray, totals: np.ndarray, dark: np.ndarray, xs: np.ndarray, ys: np.ndarray, size: Sequence[int], margin_ratio: float):
    """Average darkness and centre-ink share of every bubble of one block."""
    rows, cols = page.shape[:2]
    width, height = int(size[0]), int(size[1])
    top = np.clip(ys, 0, rows)
    left = np.clip(xs, 0, cols)
    bottom = np.clip(ys + height, 0, rows)
    right = np.clip(xs + width, 0, cols)
    tall = bottom - top
    wide = right - left
    area = tall * wide
    sums = _box_sums(totals, top, left, bottom, right)
    averages = np.zeros(len(xs), dtype=np.float64)
    filled = area > 0
    # OpenCV's mean multiplies by the reciprocal of the pixel count.
    averages[filled] = sums[filled] * (1.0 / area[filled])
    # Centre ink: a margin of ``margin_ratio`` of the box (at least 1 pixel)
    # is left out on each side, so the printed ring does not count.
    ink = np.zeros(len(xs), dtype=np.float64)
    for index in range(len(xs)):
        h, w = int(tall[index]), int(wide[index])
        my = max(1, int(round(h * margin_ratio)))
        mx = max(1, int(round(w * margin_ratio)))
        if h <= 2 * my or w <= 2 * mx:
            continue
        y0, x0 = int(top[index]) + my, int(left[index]) + mx
        y1, x1 = int(bottom[index]) - my, int(right[index]) - mx
        count = int(dark[y1, x1]) - int(dark[y0, x1]) - int(dark[y1, x0]) + int(dark[y0, x0])
        ink[index] = count / ((y1 - y0) * (x1 - x0))
    return averages, ink


def page_threshold(values: Sequence[float], spread: int, settings) -> float:
    """Middle of the largest jump between values ``spread`` apart in sorted order
    (``spread`` 1 compares neighbours). Falls back to the paper default when no
    jump reaches MIN_JUMP."""
    params = settings.threshold_params
    ordered = sorted(values)
    half = (spread + 1) // 2
    best_jump = params.MIN_JUMP
    threshold = PAGE_THRESHOLD["white" if params.PAGE_TYPE_FOR_THRESHOLD == "white" else "black"]
    for i in range(half, len(ordered) - half):
        jump = ordered[i + half] - ordered[i - half]
        if jump > best_jump:
            best_jump = jump
            threshold = ordered[i - half] + jump / 2
    return threshold


def question_threshold(values: Sequence[float], page_value: float, uniform: bool, settings):
    """A question's own threshold: the middle of its largest jump between options.

    Questions with one or two options use the page threshold unless their
    options differ by at least MIN_GAP (then their mean). When the largest jump
    is not convincing (below MIN_JUMP + CONFIDENT_SURPLUS) and the options look
    alike (``uniform``), the page threshold is used instead.
    """
    params = settings.threshold_params
    ordered = sorted(values)
    if len(ordered) < 3:
        return page_value if np.max(ordered) - np.min(ordered) < params.MIN_GAP else np.mean(ordered)
    best_jump, threshold = params.MIN_JUMP, 255
    for i in range(1, len(ordered) - 1):
        jump = ordered[i + 1] - ordered[i - 1]
        if jump > best_jump:
            best_jump = jump
            threshold = ordered[i - 1] + jump / 2
    if best_jump < params.MIN_JUMP + params.CONFIDENT_SURPLUS and uniform:
        threshold = page_value
    return threshold


def ink_marks(shares: Sequence[float], min_share: float, min_contrast: float) -> List[bool]:
    """Options with deliberate centre ink: enough of it, and clearly more than the cleanest option."""
    if not len(shares):
        return []
    cleanest = min(shares)
    return [share >= min_share and share - cleanest >= min_contrast for share in shares]


def light_marks(crops: Sequence[np.ndarray], limits: Dict[str, float]) -> List[bool]:
    """The Light marks look at a question still blank after the darkness and centre-ink looks.

    Ink counts where a pixel is at least INK_DROP darker than the question's
    own paper (its 90th-percentile grey), closer to the ring than the centre-ink
    look. A mark must stand out from the cleanest option, and at most half the
    options may be marked (more means shading or print, not marks), so a
    question can gain an answer this way but never change one (ADR-019).
    """
    return _light_marks(crops, limits, None)


def _light_marks(crops: Sequence[np.ndarray], limits: Dict[str, float], mask: Optional[np.ndarray]) -> List[bool]:
    """The same Light marks arithmetic, optionally restricted to clear paper."""
    count = len(crops)
    if count < 2:
        return [False] * count
    centres = []
    for crop in crops:
        if mask is not None and crop.shape == mask.shape:
            centres.append(crop[mask])
            continue
        h, w = crop.shape[:2]
        my = max(1, int(round(h * limits["INNER_MARGIN_RATIO"])))
        mx = max(1, int(round(w * limits["INNER_MARGIN_RATIO"])))
        centres.append(crop[my : h - my, mx : w - mx])
    pixels = [centre.ravel() for centre in centres if centre.size]
    if not pixels:
        return [False] * count
    paper = float(np.percentile(np.concatenate(pixels), PAPER_PERCENTILE))
    darker_than = paper - limits["INK_DROP"]
    shares = [float(np.mean(centre < darker_than)) if centre.size else 0.0 for centre in centres]
    flags = ink_marks(shares, limits["MIN_INK_RATIO"], limits["MIN_CONTRAST"])
    marked = sum(1 for flag in flags if flag)
    return flags if 1 <= marked and marked * 2 <= count else [False] * count


def _light_limits(settings) -> Optional[Dict[str, float]]:
    section = settings.get("light_marks") or {}
    keys = ("INK_DROP", "MIN_INK_RATIO", "MIN_CONTRAST", "INNER_MARGIN_RATIO")
    if not section.get("enabled") or any(section.get(key) is None for key in keys):
        return None
    return {key: section[key] for key in keys}


def read_marks(template, page: np.ndarray, field_stats: Optional[Dict[str, tuple]] = None) -> Tuple[Dict[str, str], bool]:
    settings = template.settings
    stroke = dict(STROKE_DEFAULTS)
    stroke.update({key: value for key, value in (settings.get("stroke_params") or {}).items() if value is not None})
    dark_below = stroke["DARK_PIXEL_THRESHOLD"]
    min_share = stroke["MIN_INK_RATIO"]
    min_contrast = stroke["MIN_CONTRAST"]
    margin_ratio = stroke["INNER_MARGIN_RATIO"]
    light = _light_limits(settings)

    image = scale_to(page, template.page_size[0], template.page_size[1])
    if image.max() > image.min():
        image = stretch_contrast(image)
    totals = cv2.integral(image)
    dark = cv2.integral((image < dark_below).astype(np.uint8))

    # Measure every bubble, block by block, question by question.
    block_measurements = {}
    questions = []  # (block, row, averages, ink)
    for block in template.blocks:
        bubbles = [bubble for row in block.rows for bubble in row]
        xs = np.array([bubble.x for bubble in bubbles], dtype=np.int64)
        ys = np.array([bubble.y for bubble in bubbles], dtype=np.int64)
        averages, ink = _measure_block(image, totals, dark, xs, ys, block.bubble_size, margin_ratio)
        block_measurements[id(block)] = (bubbles, averages)
        start = 0
        for row in block.rows:
            end = start + len(row)
            questions.append((block, row, averages[start:end], ink[start:end]))
            start = end

    spreads = [round(np.std(averages), 2) for _, _, averages, _ in questions]
    uniform_below = page_threshold(spreads, 1, settings)
    page_value = page_threshold([value for _, _, averages, _ in questions for value in averages.tolist()], 4, settings)

    answers: Dict[str, str] = {}
    multi_marked = False
    rings = {}  # Local to this page: a block's outline is found only if an ink look is reached.
    masks = {}  # One mask per block and margin, shared by every question in that block.

    def region_mask(block, ratio):
        key = id(block)
        if key not in rings:
            bubbles, averages = block_measurements[key]
            rings[key] = ring_inside(image, bubbles, averages, block.bubble_size)
        mask_key = (key, ratio)
        if mask_key not in masks:
            masks[mask_key] = _ink_region_mask(block.bubble_size, ratio, rings[key])
        return masks[mask_key]

    for (block, row, averages, ink), spread in zip(questions, spreads):
        values = averages.tolist()
        threshold = question_threshold(values, page_value, spread < uniform_below, settings)
        dark_marks = [threshold > value for value in values]
        crops = None
        if any(dark_marks):
            marks = dark_marks
        else:
            ink = ink.tolist()
            mask = region_mask(block, margin_ratio)
            if mask is not None:
                width, height = (int(value) for value in block.bubble_size)
                crops = [image[b.y : b.y + height, b.x : b.x + width] for b in row]
                ink = [
                    float(np.mean(crop[mask] < dark_below)) if crop.shape == mask.shape else share
                    for crop, share in zip(crops, ink)
                ]
            marks = ink_marks(ink, min_share, min_contrast)
        used_ink = not any(dark_marks) and any(marks)
        used_light = False
        if light is not None and not any(marks):
            if crops is None:
                width, height = (int(value) for value in block.bubble_size)
                crops = [image[b.y : b.y + height, b.x : b.x + width] for b in row]
            found = _light_marks(crops, light, region_mask(block, light["INNER_MARGIN_RATIO"]))
            if any(found):
                marks, used_light = found, True
        label = row[0].label
        if field_stats is not None:
            margin = min(abs(threshold - value) for value in values) if values else 0.0
            field_stats[label] = (sum(1 for mark in marks if mark), round(float(margin), 1), used_ink, used_light)
        chosen = [bubble.value for bubble, mark in zip(row, marks) if mark]
        if chosen:
            answers[label] = "".join(chosen)
            multi_marked = multi_marked or len(chosen) > 1
        else:
            answers[label] = block.empty_value
    return answers, multi_marked
