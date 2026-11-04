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
   look relative to its own paper. After Second mark handling, a still-blank
   one/two-option question can read a solid centre, always flagged for review.

The ink looks exclude the printed ring when a block has clear outlines.
Darkness arithmetic and ink regions already inside the ring stay unchanged.
"""

from __future__ import annotations

from functools import lru_cache
from math import ceil, floor
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.decide import PageDecider
from src.engine.imaging import scale_to, stretch_contrast

# The question's paper level for the Light marks look: this percentile of the
# pixels inside its bubbles (marks and printed rings are darker, so 90% is paper).
PAPER_PERCENTILE = 90
PAGE_THRESHOLD = {"white": 200, "black": 100}  # used when no clear jump exists
STROKE_DEFAULTS = {"DARK_PIXEL_THRESHOLD": 180, "MIN_INK_RATIO": 0.04, "MIN_CONTRAST": 0.03, "INNER_MARGIN_RATIO": 0.22}

# A blank one/two-option question has no clean option to compare with. Require
# solid ink: harsh synthetic fills reached 96.6%, bold print at most 94.2%.
CENTRE_SOLID_SHARE = 0.95
CENTRE_RADIUS_RATIO = 0.17
CENTRE_MIN_RADIUS = 6.25  # Smaller centres can be covered entirely by one bold glyph.
CENTRE_BOX_SCALE = 1.44
CENTRE_SHIFT_TOLERANCE = 3.0

# 60b2c3e, 24 synthetic scan/box/ring cells: lowest full/full ratio
# 0.703927; minus 0.03, rounded down to a hundredth.
KEEP_DARKEST_RATIO = 0.67
KEEP_DARKEST_BAND = 0.05
# Ignore needs evidence inside the ring, independent of exterior strokes.
# A majority of deep ink is a solid fill, including a filled annulus with a
# lighter centre. Light grey / erased fills remain eligible only when their
# interior darkness is clearly below the kept option's.
IGNORE_SOLID_PIXEL_DROP = 140
IGNORE_SOLID_SHARE = 0.60
IGNORE_SOLID_RIM_START = 0.85
IGNORE_SOLID_RIM_SHARE = 0.75
ALWAYS_DARK_DROP = 35
COLUMN_MIN_REFERENCES = 4
COLUMN_PIXEL_DROP = 35
COLUMN_PRINT_PAD = 3
COLUMN_MAX_PRINT_SHARE = 0.5
COLUMN_VARIATION_MULTIPLIER = 3
CROSS_OUTSIDE_PAD_RATIO = 0.20
CROSS_PRINT_PAD = 1
CROSS_WINDOW_PAD_RATIO = 0.25
CROSS_WINDOW_PAD_PIXELS = 2
CROSS_WINDOW_RADIUS = 1.6
CROSS_STROKE_RADIUS = 3.0
CROSS_CENTRE_OFFSET_RATIO = 0.30

# Reading inside the printed circle (owner, 4 November 2026). A drawer template's reading box is about 1.4x
# the printed circle (auto-detect's BOX_MARGIN; the owner's batches: the line at 0.30-0.32 of the box), so the
# circle is under half of the box and a full fill moves the box's mean by less than half of its darkness. With
# ``reading.DISC`` set (``build_tuning_config``: drawer templates), Flag if strong and Decide's standard reading
# measure each bubble on the disc of that share of the box around its centre, inside the printed line. Ignore
# it and Always flag keep the box (their rules are tuned to it), and so do the Decide policy, the ring search and
# the centre-ink and Light marks looks.
DISC_MARGIN_SCALE = 2.9  # distances on the disc are this much larger than on the box (owner's batches: 2.89-2.96);
# margins are reported divided by it, so Unclear-mark sensitivity keeps its meaning.
FAINT_BESIDE = 12.0  # Decide's standard reading: a bubble left unmarked this much darker (on the disc) than the
# page's clean bubbles holds a visible faint mark (erasure, smudge, dot): the question is flagged. Empty bubbles
# stay within 5 (90% of them); MBDL0010016's erased answers measure 13-17.
BLANK_ALIKE = 10.0  # a question read blank whose bubbles' box means differ by less than this is never unclear
# (every blank question flagged "unclear" on the owner's four batches differed by at most 8.6).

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
    outer_rx: Optional[float] = None
    outer_ry: Optional[float] = None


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
) -> Optional[Tuple[float, float, float, float]]:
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
    # Outer half-peak edges are kept separately from the clear-paper ellipse.
    outward_left = np.flatnonzero(profile[:a + 1][::-1] < pa / 2)
    outward_right = np.flatnonzero(profile[b:] < pb / 2)
    outer = radius + max(
        float(outward_left[0]) if outward_left.size else 1.0,
        float(outward_right[0]) if outward_right.size else 1.0,
    ) - 0.5
    return middle - centre, radius, inside, outer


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
    return RingInside(x[0], y[0], x[2], y[2], x[3], y[3])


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
    # The four corners are combined in the integral's own 32-bit type. On a page above about
    # 8.4 million pixels the running sum passes 2**31 and the stored corners wrap around; the
    # wrap-around cancels exactly in 32-bit arithmetic because one box sums to far less than
    # 2**31. Widening only one corner (as before) broke that, giving wrong averages low on
    # large imported pages (inspection E1, 24 Oct 2026). Pages below that size: identical sums.
    return (
        integral[bottom, right]
        - integral[top, right]
        - integral[bottom, left]
        + integral[top, left]
    ).astype(np.int64)


def _centre_mask(size: Sequence[int], ring: Optional[RingInside]) -> np.ndarray:
    """Printed-ring interior, or a conservative ellipse in the reading box."""
    w, h = map(int, size)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    if ring is None:
        rx, ry = max(CENTRE_MIN_RADIUS, w * CENTRE_RADIUS_RATIO), max(CENTRE_MIN_RADIUS, h * CENTRE_RADIUS_RATIO)
        # Allow three pixels on both axes and the same soft-edge clearance
        # as the ring finder. A small unknown ring cannot support a safe core.
        clearance = 2 ** 0.5 * CENTRE_SHIFT_TOLERANCE + RING_CLEARANCE_PIXELS
        if rx > w / (2 * CENTRE_BOX_SCALE) - clearance or ry > h / (2 * CENTRE_BOX_SCALE) - clearance:
            return np.zeros((h, w), dtype=bool)
    else:
        cx, cy, rx, ry = cx + ring.dx, cy + ring.dy, ring.rx, ring.ry
    if min(rx, ry) < CENTRE_MIN_RADIUS:
        return np.zeros((h, w), dtype=bool)
    yy, xx = np.ogrid[:h, :w]
    return ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1


def _centre_marks(crops: Sequence[np.ndarray], mask: np.ndarray, dark_below: float) -> List[bool]:
    """Only mostly ink counts; a clipped or empty centre declines."""
    return [
        bool(crop.shape == mask.shape and np.any(mask)
             and np.mean(crop[mask] < dark_below) >= CENTRE_SOLID_SHARE)
        for crop in crops
    ]


def _disc_mask(size: Sequence[int], share: float) -> np.ndarray:
    """The pixels of a box of ``size`` whose centres lie on the disc of ``share`` of the box around its centre."""
    width, height = int(size[0]), int(size[1])
    yy, xx = np.ogrid[:height, :width]
    return ((xx + 0.5 - width / 2) / (share * width)) ** 2 + ((yy + 0.5 - height / 2) / (share * height)) ** 2 <= 1


@lru_cache(maxsize=64)
def _disc_spans(width: int, height: int, share: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, int]:
    """The disc as rectangles of rows sharing one span (each row of a disc is one span): their first row,
    last row + 1, first column and last column + 1, and the disc's pixel count."""
    disc = _disc_mask((width, height), share)
    lines = np.flatnonzero(disc.any(axis=1))
    starts = disc[lines].argmax(axis=1)
    ends = width - disc[lines][:, ::-1].argmax(axis=1)
    if not len(lines):
        empty = np.zeros(0, dtype=np.int64)
        return empty, empty, empty, empty, 0
    breaks = np.flatnonzero((np.diff(starts) != 0) | (np.diff(ends) != 0) | (np.diff(lines) != 1)) + 1
    first = np.concatenate(([0], breaks))
    last = np.concatenate((breaks, [len(lines)]))
    return lines[first], lines[last - 1] + 1, starts[first], ends[first], int(np.count_nonzero(disc))


def _disc_means(totals: np.ndarray, xs: np.ndarray, ys: np.ndarray, size: Sequence[int], share: float,
                box_means: np.ndarray) -> np.ndarray:
    """Average darkness of every bubble on the disc of ``share`` of its box around the box's centre (DISC):
    the disc's rectangles summed from the page's integral image ``totals``. A box reaching past the page keeps
    its box mean."""
    width, height = int(size[0]), int(size[1])
    means = np.array(box_means, dtype=np.float64, copy=True)
    tops, bottoms, starts, ends, count = _disc_spans(width, height, float(share))
    if not len(tops) or not len(xs):
        return means
    rows, cols = totals.shape[0] - 1, totals.shape[1] - 1
    inside = (xs >= 0) & (ys >= 0) & (xs + width <= cols) & (ys + height <= rows)
    if inside.any():
        top = ys[inside][:, None] + tops[None, :]
        bottom = ys[inside][:, None] + bottoms[None, :]
        left = xs[inside][:, None] + starts[None, :]
        right = xs[inside][:, None] + ends[None, :]
        sums = (totals[bottom, right] - totals[top, right] - totals[bottom, left] + totals[top, left]).sum(axis=1)
        means[inside] = sums / float(count)
    return means


def _same_length_groups(values: Sequence[np.ndarray]) -> List[np.ndarray]:
    """``values`` as 2-D arrays of consecutive rows of the same length, in order (one numpy call per group)."""
    groups: List[np.ndarray] = []
    start = 0
    while start < len(values):
        end = start + 1
        while end < len(values) and len(values[end]) == len(values[start]):
            end += 1
        groups.append(np.vstack(values[start:end]))
        start = end
    return groups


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


def _light_marks(
    crops: Sequence[np.ndarray], limits: Dict[str, float], mask: Optional[np.ndarray],
    details: Optional[Dict] = None,
) -> List[bool]:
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
    if details is not None:
        details.update(shares=shares, rejected=marked * 2 > count)
    return flags if 1 <= marked and marked * 2 <= count else [False] * count


def _light_limits(settings) -> Optional[Dict[str, float]]:
    section = settings.get("light_marks") or {}
    keys = ("INK_DROP", "MIN_INK_RATIO", "MIN_CONTRAST", "INNER_MARGIN_RATIO")
    if not section.get("enabled") or any(section.get(key) is None for key in keys):
        return None
    return {key: section[key] for key in keys}


def _crossing_strokes(
    ink: np.ndarray, cx: float, cy: float, rx: float, ry: float, available: np.ndarray,
) -> bool:
    """Two distinct straight strokes continuing beyond opposite sides of a ring.

    Sample radial runs instead of averaging a thin pen line over a large
    collar. Broad ink at the same radius is an overfilled rim; one narrow
    outward arm is a pen tail. Neither supplies two opposing stroke pairs.
    ``ink`` already excludes nearby bubbles and the column's exterior print.
    """
    unit = min(rx, ry)
    angles = np.arange(180, dtype=np.float32) * (np.pi / 90)
    radii = np.arange(1 + CROSS_OUTSIDE_PAD_RATIO, CROSS_STROKE_RADIUS, 1 / unit, dtype=np.float32)
    x = (cx + np.cos(angles[:, None]) * rx * radii).astype(np.float32)
    y = (cy + np.sin(angles[:, None]) * ry * radii).astype(np.float32)
    rays = cv2.remap(ink.astype(np.uint8), x, y, cv2.INTER_NEAREST).astype(bool)
    # Remove the even rim before looking for narrow continuations. A generous
    # fill can extend six pixels past the print without becoming a cross.
    visible = cv2.remap(available.astype(np.uint8), x, y, cv2.INTER_NEAREST).astype(bool)
    # Excluding neighbours must not carve an even rim into apparent arms.
    shares = rays.sum(axis=0) / np.maximum(visible.sum(axis=0), 1)
    broad = np.flatnonzero(shares >= 0.70)
    start = int(broad[-1]) + 1 if broad.size else 0
    rays = rays[:, start:]
    needed = max(2, ceil(0.16 * unit))
    if rays.shape[1] < needed:
        return False
    # Permit one rounding/print-exclusion pixel at the ring's outer edge,
    # then require an uninterrupted outward run along the same direction.
    arms = np.all(rays[:, :needed], axis=1)
    if rays.shape[1] > needed:
        arms |= np.all(rays[:, 1:needed + 1], axis=1)
    # A hand-drawn line can pass through the fill without passing exactly
    # through its centre. Its two outward arms then occupy different radial
    # angles; the old +/-2 degree pairing missed even a 2 px offset X.
    tolerance = ceil(np.arctan(CROSS_CENTRE_OFFSET_RATIO / (1 + CROSS_OUTSIDE_PAD_RATIO)) * 180 / np.pi)
    opposite = np.zeros_like(arms)
    for offset in range(-tolerance, tolerance + 1):
        opposite |= np.roll(arms, 90 + offset)
    axes = np.flatnonzero((arms & opposite)[:90])
    if axes.size < 2:
        return False
    separation = np.abs(axes[:, None] - axes)
    separation = np.minimum(separation, 90 - separation)
    return bool(np.any(separation >= 13))  # At least 26 degrees between strokes.


def read_marks(
    template, page: np.ndarray, field_stats: Optional[Dict[str, tuple]] = None,
    second_mark_stats: Optional[Dict] = None, normal: Optional[Dict[str, Dict]] = None,
) -> Tuple[Dict[str, str], bool]:
    """``normal`` (Second mark "decide" only): receives ``{"answers": …, "stats": …}`` of the
    ordinary reading of every question, the one "Flag if strong" gives, beside the policy's
    answers returned as usual (the in-house "intelligence" toggle; owner, 1 November 2026)."""
    settings = template.settings
    stroke = dict(STROKE_DEFAULTS)
    stroke.update({key: value for key, value in (settings.get("stroke_params") or {}).items() if value is not None})
    dark_below = stroke["DARK_PIXEL_THRESHOLD"]
    min_share = stroke["MIN_INK_RATIO"]
    min_contrast = stroke["MIN_CONTRAST"]
    margin_ratio = stroke["INNER_MARGIN_RATIO"]
    light = _light_limits(settings)
    second = settings.get("second_mark") or {}
    mode = second.get("MODE", "strong")
    single_labels = set(second.get("SINGLE_LABELS") or []) if mode != "strong" else set()
    decide_details = second_mark_stats.get("decide") if second_mark_stats is not None else None

    image = scale_to(page, template.page_size[0], template.page_size[1])
    if image.max() > image.min():
        image = stretch_contrast(image)
    totals = cv2.integral(image)
    dark = cv2.integral((image < dark_below).astype(np.uint8))

    # Inside the printed circle (DISC_MARGIN_SCALE notes): Flag if strong and Decide's standard reading only.
    disc_share = (settings.get("reading") or {}).get("DISC") or None
    if mode not in ("strong", "decide"):
        disc_share = None

    # Measure every bubble, block by block, question by question.
    block_measurements = {}
    questions = []  # (block, row, averages, ink)
    read_values = []  # per question, what its darkness is read from: the disc's means, else the box's
    row_numbers = {}  # id(row) -> its index in the block
    for block in template.blocks:
        bubbles = [bubble for row in block.rows for bubble in row]
        xs = np.array([bubble.x for bubble in bubbles], dtype=np.int64)
        ys = np.array([bubble.y for bubble in bubbles], dtype=np.int64)
        averages, ink = _measure_block(image, totals, dark, xs, ys, block.bubble_size, margin_ratio)
        block_measurements[id(block)] = (bubbles, averages, ink)
        discs = _disc_means(totals, xs, ys, block.bubble_size, disc_share, averages) if disc_share else averages
        start = 0
        for index, row in enumerate(block.rows):
            end = start + len(row)
            questions.append((block, row, averages[start:end], ink[start:end]))
            read_values.append(discs[start:end])
            row_numbers[id(row)] = index
            start = end

    spreads = [round(np.std(averages), 2) for _, _, averages, _ in questions]
    uniform_below = page_threshold(spreads, 1, settings)
    page_value = page_threshold([value for _, _, averages, _ in questions for value in averages.tolist()], 4, settings)
    if disc_share:
        read_spreads = [round(float(spread), 2) for values in _same_length_groups(read_values)
                        for spread in np.std(values, axis=1)]
        read_uniform = page_threshold(read_spreads, 1, settings)
        read_page = page_threshold([value for values in read_values for value in values.tolist()], 4, settings)
        # The page's clean bubbles (most of them): what a faint mark is measured against.
        clean_level = float(np.median(np.concatenate(read_values))) if read_values else None
    else:
        read_spreads, read_uniform, read_page, clean_level = spreads, uniform_below, page_value, None

    answers: Dict[str, str] = {}
    multi_marked = False
    rings = {}  # Local to this page: a block's outline is found only if an ink look is reached.
    masks = {}  # One mask per block and margin, shared by every question in that block.
    columns = {}  # Lazy, page-local option references; never compare different printed letters.
    interior_references = {}  # Ignore-only pixel references, shared by multiple-mark rows.

    def ring_of(block):
        key = id(block)
        if key not in rings:
            bubbles, averages, _ = block_measurements[key]
            rings[key] = ring_inside(image, bubbles, averages, block.bubble_size)
        return rings[key]

    decider = PageDecider(image, totals, ring_of, ring_inside, block_measurements, decide_details) if mode == "decide" else None
    # Under Decide the ordinary path below is the "Flag if strong" reading (it differs only for
    # Ignore and Always flag), so one pass gives both readings.
    if decider is None:
        normal = None

    def region_mask(block, ratio):
        key = id(block)
        ring_of(block)
        mask_key = (key, ratio)
        if mask_key not in masks:
            masks[mask_key] = _ink_region_mask(block.bubble_size, ratio, rings[key])
        return masks[mask_key]

    def column_data(block):
        key = id(block)
        if key in columns:
            return columns[key]
        width, height = map(int, block.bubble_size)
        region_mask(block, margin_ratio)
        ring = rings[key]
        centre_mask = region_mask(block, margin_ratio)
        light_mask = region_mask(block, light["INNER_MARGIN_RATIO"]) if light is not None else None
        outside_ring = ring
        outside_source = "profile" if ring is not None else "box"
        outside_available = True
        spacings = [float(np.hypot(b.x - a.x, b.y - a.y))
                    for row in block.rows for a, b in zip(row, row[1:])]
        spacings.extend(float(np.hypot(b.x - a.x, b.y - a.y))
                        for first, second_row in zip(block.rows, block.rows[1:]) for a, b in zip(first, second_row))
        nearest = min((distance for distance in spacings if distance > 0), default=float("inf"))
        max_outer = nearest / 2
        if outside_ring is None:
            # Some imported templates read only the middle of a bubble. A
            # reading-box edge is not the printed ring's edge. Probe a wider
            # window for cancellation geometry without changing ink reading.
            bubbles = block_measurements[key][0]
            neighbour_span = min(nearest * 2, 3 * max(width, height)) if np.isfinite(nearest) else 0
            probe_w, probe_h = round(max(width * 1.8, neighbour_span)), round(max(height * 1.8, neighbour_span))
            offset_x, offset_y = round((probe_w - width) / 2), round((probe_h - height) / 2)
            probe_bubbles = [type(b)(b.x - offset_x, b.y - offset_y, b.label, b.value) for b in bubbles]
            probe_values = [float(image[max(0, b.y):b.y + probe_h, max(0, b.x):b.x + probe_w].mean()) for b in probe_bubbles]
            probe = ring_inside(image, probe_bubbles, probe_values, (probe_w, probe_h))
            if probe is not None and max(probe.outer_rx, probe.outer_ry) <= max_outer:
                outside_ring = RingInside(
                    probe.dx + (probe_w - width) / 2 - offset_x,
                    probe.dy + (probe_h - height) / 2 - offset_y,
                    probe.rx, probe.ry, probe.outer_rx, probe.outer_ry,
                )
                outside_source = "wide-profile"
            if outside_ring is None:
                # A bold glyph can defeat the axis profiles. The enclosing
                # outline in a clean-window median still describes the ring.
                # Inner letter loops, table cells and neighbouring outlines
                # fail the size, shape or centre checks below.
                clean_above = float(np.median(probe_values))
                safe = [i for i in np.argsort(probe_values)[::-1]
                        if probe_values[i] >= clean_above
                        and probe_bubbles[i].x >= 0 and probe_bubbles[i].y >= 0
                        and probe_bubbles[i].x + probe_w <= image.shape[1]
                        and probe_bubbles[i].y + probe_h <= image.shape[0]][:RING_MAX_CANDIDATES]
                if len(safe) >= RING_MIN_CANDIDATES:
                    windows = np.stack([image[b.y:b.y + probe_h, b.x:b.x + probe_w]
                                        for b in (probe_bubbles[i] for i in safe)])
                    window = np.median(windows, axis=0).astype(np.uint8)
                    print_range = int(window.max()) - int(window.min())
                    paper = float(np.percentile(window, PAPER_PERCENTILE))
                    darkness = np.maximum(paper - window.astype(np.float32), 0)
                    binary = cv2.morphologyEx((darkness >= RING_MIN_PEAK).astype(np.uint8), cv2.MORPH_CLOSE,
                                             np.ones((3, 3), np.uint8))
                    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
                    gy, gx = np.ogrid[:probe_h, :probe_w]
                    for contour in sorted(contours, key=cv2.contourArea, reverse=True):
                        bx, by, bw, bh = cv2.boundingRect(contour)
                        rx, ry = bw / 2, bh / 2
                        area_share = cv2.contourArea(contour) / (np.pi * rx * ry)
                        if min(rx, ry) < 0.35 * min(width, height) or max(rx, ry) > max_outer or not 0.7 <= area_share <= 1.2:
                            continue
                        px, py = bx + (bw - 1) / 2, by + (bh - 1) / 2
                        dx, dy = px - offset_x - (width - 1) / 2, py - offset_y - (height - 1) / 2
                        if abs(dx) > max(1, round(0.25 * width)) or abs(dy) > max(1, round(0.25 * height)):
                            continue
                        unit = min(rx, ry)
                        distance = np.sqrt(((gx - px) / rx) ** 2 + ((gy - py) / ry) ** 2) * unit
                        low, high = max(2, ceil(unit * 0.75)), ceil(unit * 1.05)
                        profile = [float(np.median(darkness[(distance >= r - 0.5) & (distance < r + 0.5)]))
                                   for r in range(low, high + 2)]
                        peak = int(np.argmax(profile[:-1]))
                        if profile[peak] < RING_MIN_PEAK:
                            continue
                        edge = peak + 1
                        while edge < len(profile) and profile[edge] >= profile[peak] / 2:
                            edge += 1
                        if edge == len(profile):
                            continue
                        factor = (low + edge - 0.5) / unit
                        outside_ring = RingInside(dx, dy, rx * factor - 2, ry * factor - 2, rx * factor, ry * factor)
                        outside_source = "outline"
                        break
                    # A box inside unresolved print cannot stand in for the
                    # ring. Keep the default choices just as for too few
                    # references. Plain, unprinted boxes retain their circle.
                    if outside_ring is None and print_range >= RING_MIN_PEAK:
                        outside_available = False
                else:
                    outside_available = False
        # Keep the small diagnostic collar, and include the outward strokes
        # in Ignore's window. Neighbouring bubbles are excluded below.
        pad = round(CROSS_WINDOW_PAD_RATIO * max(width, height)) + CROSS_WINDOW_PAD_PIXELS
        if outside_ring is not None:
            radius = CROSS_STROKE_RADIUS if mode == "ignore" else CROSS_WINDOW_RADIUS
            pad = max(pad, ceil(max(outside_ring.outer_rx * radius - width / 2,
                                   outside_ring.outer_ry * radius - height / 2)))
        yy, xx = np.ogrid[:height + 2 * pad, :width + 2 * pad]
        cx = pad + (width - 1) / 2 + (outside_ring.dx if outside_ring else 0)
        cy = pad + (height - 1) / 2 + (outside_ring.dy if outside_ring else 0)
        fallback_radius = min(width, height) / 2
        rx = outside_ring.outer_rx if outside_ring and outside_ring.outer_rx is not None else fallback_radius
        ry = outside_ring.outer_ry if outside_ring and outside_ring.outer_ry is not None else fallback_radius
        outside = ((xx - cx) / (rx * (1 + CROSS_OUTSIDE_PAD_RATIO))) ** 2 + ((yy - cy) / (ry * (1 + CROSS_OUTSIDE_PAD_RATIO))) ** 2 > 1
        outside &= ((xx - cx) / (rx * CROSS_WINDOW_RADIUS)) ** 2 + ((yy - cy) / (ry * CROSS_WINDOW_RADIUS)) ** 2 <= 1
        stroke_region = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 > (1 + CROSS_OUTSIDE_PAD_RATIO) ** 2
        stroke_region &= ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= CROSS_STROKE_RADIUS ** 2
        # Dense grids can put a neighbouring fill inside the 1.6-radius
        # collar. Leave that neighbour's bubble and normal overfill out.
        # Local spatial buckets bound the work, including irregular grids.
        radius = CROSS_STROKE_RADIUS if mode == "ignore" else CROSS_WINDOW_RADIUS
        reach = max(1, ceil(max(rx, ry) * (radius + 1 + CROSS_OUTSIDE_PAD_RATIO)))
        buckets = {}
        offsets = set()
        for row in block.rows:
            for b in row:
                cell = (b.x // reach, b.y // reach)
                for ax in range(cell[0] - 1, cell[0] + 2):
                    for ay in range(cell[1] - 1, cell[1] + 2):
                        for other in buckets.get((ax, ay), ()):
                            dx, dy = b.x - other.x, b.y - other.y
                            if abs(dx) <= reach and abs(dy) <= reach:
                                offsets.update(((dx, dy), (-dx, -dy)))
                buckets.setdefault(cell, []).append(b)
        for dx, dy in offsets:
            neighbour = ((xx - cx - dx) / (rx * (1 + CROSS_OUTSIDE_PAD_RATIO))) ** 2 + ((yy - cy - dy) / (ry * (1 + CROSS_OUTSIDE_PAD_RATIO))) ** 2 <= 1
            outside &= ~neighbour
            stroke_region &= ~neighbour
        if second_mark_stats is not None and "exterior_geometry" in second_mark_stats:
            second_mark_stats["exterior_geometry"].append({
                "block": block.name, "width": width, "height": height,
                "dx": cx - pad - (width - 1) / 2, "dy": cy - pad - (height - 1) / 2,
                "rx": rx, "ry": ry, "source": outside_source, "pixels": int(outside.sum()),
                "available": outside_available,
            })
        data = []
        def exterior_crop(b):
            left, top = b.x - pad, b.y - pad
            right, bottom = b.x + width + pad, b.y + height + pad
            crop = image[max(0, top):min(image.shape[0], bottom),
                         max(0, left):min(image.shape[1], right)]
            return cv2.copyMakeBorder(crop, max(0, -top), max(0, bottom - image.shape[0]),
                                      max(0, -left), max(0, right - image.shape[1]),
                                      cv2.BORDER_CONSTANT, value=255)

        for (candidate_block, candidate_row, candidate_values, candidate_ink), candidate_spread in zip(questions, spreads):
            if candidate_block is not block:
                continue
            candidate_crops = [image[b.y:b.y + height, b.x:b.x + width] for b in candidate_row]
            shares = [
                float(np.mean(crop[centre_mask] < dark_below)) if centre_mask is not None and crop.shape == centre_mask.shape else share
                for crop, share in zip(candidate_crops, candidate_ink)
            ]
            candidate_threshold = question_threshold(
                candidate_values, page_value, candidate_spread < uniform_below, settings,
            )
            dark_flags = np.asarray(candidate_values < candidate_threshold)
            # References must be clean in every look, even if the main reader
            # stopped at a fill and did not need its ink fallback.
            seen = dark_flags | np.asarray(ink_marks(shares, min_share, min_contrast))
            light_shares = [0.0] * len(candidate_row)
            if light is not None:
                details = {}
                _light_marks(candidate_crops, light, light_mask, details)
                light_shares = details.get("shares", light_shares)
                seen |= np.asarray(ink_marks(light_shares, light["MIN_INK_RATIO"], light["MIN_CONTRAST"]))
            outside_crops = [exterior_crop(b) for b in candidate_row]
            outside_shares = [
                float(np.mean(crop[outside] < dark_below)) if crop.shape == outside.shape and outside.any() else 0.0
                for crop in outside_crops
            ]
            pixels = [crop.ravel() for crop in candidate_crops if crop.size]
            paper = float(np.percentile(np.concatenate(pixels), PAPER_PERCENTILE)) if pixels else 255.0
            data.append((candidate_row, candidate_values, shares, light_shares, outside_shares, seen,
                         candidate_crops, paper, dark_flags, outside_available, outside_crops, outside_ring,
                         [None] * len(candidate_row)))
        if mode == "ignore" and outside.any():
            # Cancel the actual exterior print as well as its scalar share:
            # soft rims, row rules and nearby question numbers vary across a
            # scan. Their displaced pixels must not become cancellation ink.
            kernel = np.ones((2 * CROSS_PRINT_PAD + 1, 2 * CROSS_PRINT_PAD + 1), np.uint8)
            # Table rules can occur only at a block's first or last row. Two
            # unfilled options on that same row must show the long rule before
            # its pixels are excluded from any option's exterior measurement.
            rule_kernel = np.ones((1, max(3, round(2 * rx * CROSS_WINDOW_RADIUS))), np.uint8)
            row_rules = {}
            for entry in data:
                rules = [cv2.morphologyEx((entry[7] - crop.astype(np.float32) >= RING_MIN_PEAK).astype(np.uint8),
                                          cv2.MORPH_OPEN, rule_kernel).astype(bool)
                         for i, crop in enumerate(entry[10]) if not entry[8][i] and crop.shape == outside.shape]
                row_rules[id(entry[0])] = (np.sum(rules, axis=0) >= 2) if len(rules) >= 2 else np.zeros_like(outside)
            for index in range(max(len(entry[0]) for entry in data)):
                clean = [entry for entry in data if index < len(entry[0]) and not entry[8][index]
                         and entry[10][index].shape == outside.shape]
                if len(clean) < COLUMN_MIN_REFERENCES:
                    continue
                pattern = np.median(np.stack([np.maximum(entry[7] - entry[10][index].astype(np.float32), 0)
                                             for entry in clean]), axis=0)
                printed = cv2.dilate((pattern >= RING_MIN_PEAK).astype(np.uint8), kernel).astype(bool)
                clear = outside & ~printed
                for entry in data:
                    if index < len(entry[0]) and entry[10][index].shape == outside.shape:
                        entry[4][index] = float(np.count_nonzero((entry[10][index] < dark_below) & clear
                                                                & ~row_rules[id(entry[0])]) / outside.sum())
                        entry[12][index] = (printed, row_rules[id(entry[0])], stroke_region, cx, cy, rx, ry)
        columns[key] = data
        return data

    def column_reference(data, row, index, measure):
        # Centre glyphs and small internal strokes do not dirty the exterior.
        # Its reference excludes darkness fills; the median suppresses an
        # occasional exterior stroke. Centre looks still require every look
        # to agree that the reference is unmarked.
        flags = 8 if measure == 4 else 5
        if measure == 4 and not data[0][9]:
            return None
        clean = [entry[measure][index] for entry in data if entry[0] is not row and index < len(entry[0]) and not entry[flags][index]]
        if second_mark_stats is not None and measure in (1, 4):
            name = "checked" if len(clean) >= COLUMN_MIN_REFERENCES else "fewer_than_four"
            second_mark_stats[name] = second_mark_stats.get(name, 0) + 1
        return float(np.median(clean)) if len(clean) >= COLUMN_MIN_REFERENCES else None

    def ignore_interiors(block, data, own, candidates):
        """Print-subtracted darkness and solid coverage strictly inside the ring.

        Missing geometry or clean references cannot prove a weaker mark.
        Exterior ink never contributes to the choice or the solid-fill veto.
        """
        if not own[9]:
            return None
        width, height = map(int, block.bubble_size)
        ring = own[11]
        yy, xx = np.ogrid[:height, :width]
        cx = (width - 1) / 2 + (ring.dx if ring else 0)
        cy = (height - 1) / 2 + (ring.dy if ring else 0)
        rx = ring.rx if ring else max(1, width / 2 - RING_CLEARANCE_PIXELS)
        ry = ring.ry if ring else max(1, height / 2 - RING_CLEARANCE_PIXELS)
        distance = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        inside = distance <= 1
        rim = distance[inside] >= IGNORE_SOLID_RIM_START ** 2
        result = {}
        for index in candidates:
            clean = [entry for entry in data if entry[0] is not own[0]
                     and index < len(entry[0]) and not entry[8][index]
                     and entry[6][index].shape == inside.shape]
            crop = own[6][index]
            if len(clean) < COLUMN_MIN_REFERENCES or crop.shape != inside.shape or not inside.any():
                return None
            key = (id(block), index, tuple(id(entry[0]) for entry in clean))
            if key not in interior_references:
                interior_references[key] = np.median(np.stack([entry[6][index] for entry in clean]), axis=0)
            drop = np.maximum(interior_references[key][inside] - crop[inside].astype(np.float32), 0)
            deep = drop >= IGNORE_SOLID_PIXEL_DROP
            solid_share = float(np.mean(deep))
            rim_share = float(np.mean(deep[rim])) if rim.any() else 0.0
            solid = solid_share >= IGNORE_SOLID_SHARE or rim_share >= IGNORE_SOLID_RIM_SHARE
            result[index] = (float(drop.mean()), solid, solid_share, rim_share)
        return result

    def extra_column_ink(data, own, index, block, confirmation_ratio=None):
        """A shifted printed letter must not become extra ink.

        Confirm a scalar column difference against that column's printed
        picture, with an allowance for scan displacement and print strength.
        """
        ratio = margin_ratio if confirmation_ratio is None else confirmation_ratio
        # An unused ink look can label a bold printed glyph as a mark. For
        # print confirmation, use all windows without a darkness fill; the
        # median suppresses occasional faint marks without biasing the glyph.
        clean = [entry for entry in data if entry[0] is not own[0] and index < len(entry[0]) and not entry[8][index]]
        crop = own[6][index]
        printed_share = float(np.median([entry[2][index] for entry in clean]))
        if printed_share >= COLUMN_MAX_PRINT_SHARE:
            if second_mark_stats is not None:
                second_mark_stats["saturated_print"] = second_mark_stats.get("saturated_print", 0) + 1
            return False
        if any(entry[6][index].shape != crop.shape for entry in clean):
            return False
        pictures = np.stack([np.maximum(entry[7] - entry[6][index].astype(np.float32), 0) for entry in clean])
        # A printed digit varies in strength as well as position. Its upper
        # ink envelope must cancel too; clear centres use the robust median.
        pattern = (pictures.max(axis=0) if printed_share >= min_contrast else np.median(pictures, axis=0)).astype(np.float32)
        kernel = np.ones((2 * COLUMN_PRINT_PAD + 1, 2 * COLUMN_PRINT_PAD + 1), np.uint8)
        pattern = cv2.dilate(pattern, kernel)
        excess = own[7] - crop.astype(np.float32) - pattern >= COLUMN_PIXEL_DROP
        mask = region_mask(block, ratio)
        if mask is None:
            width, height = map(int, block.bubble_size)
            ring = rings[id(block)]
            if ring is None and data[0][11] is not None:
                measured = data[0][11]
                ring = RingInside(measured.dx, measured.dy, measured.outer_rx * 0.8, measured.outer_ry * 0.8)
            if ring is None:
                ring = RingInside(0, 0, width * (0.5 - ratio), height * (0.5 - ratio))
            yy, xx = np.ogrid[:height, :width]
            cx, cy = (width - 1) / 2 + ring.dx, (height - 1) / 2 + ring.dy
            mask = ((xx - cx) / ring.rx) ** 2 + ((yy - cy) / ring.ry) ** 2 <= 1
            mx, my = max(1, round(width * ratio)), max(1, round(height * ratio))
            mask[:my] = False
            mask[height - my:] = False
            mask[:, :mx] = False
            mask[:, width - mx:] = False
        if crop.shape != mask.shape or not mask.any():
            return False
        return float(np.mean(excess[mask])) >= min_contrast

    def column_variation(data, row, index, measure):
        clean = [entry[measure][index] for entry in data if entry[0] is not row and index < len(entry[0]) and not entry[5][index]]
        middle = np.median(clean)
        return COLUMN_VARIATION_MULTIPLIER * 1.4826 * float(np.median(np.abs(np.asarray(clean) - middle)))

    for (block, row, averages, ink), spread, values, read_spread in zip(questions, spreads, read_values, read_spreads):
        label = row[0].label
        applies = label in single_labels and len(row) > 1
        values = values.tolist()
        threshold = question_threshold(values, read_page, read_spread < read_uniform, settings)
        dark_marks = [threshold > value for value in values]
        crops = None
        light_details = {}
        unsure = False
        margin = min(abs(threshold - value) for value in values) if values else 0.0
        box_marks = dark_marks  # what the box's darkness marks (the same reading without the disc)
        if disc_share:
            margin /= DISC_MARGIN_SCALE
            box_values = averages.tolist()
            box_threshold = question_threshold(box_values, page_value, spread < uniform_below, settings)
            box_marks = [box_threshold > value for value in box_values]

        decide_row = decider is not None and label in single_labels
        decided = None
        if decide_row:
            # Decide: the ordinary darkness answer when the row is settled, else the
            # policy's answer (src/engine/decide.py). No flags, unless the answer holds a lighter
            # mark nearly as dark as the rules' answer or a cross (``PageDecider.added``, owner
            # 4 November 2026): the 9th value names them for the review message. A row the policy
            # cannot judge (no clean references) keeps the ordinary reading below.
            index = row_numbers[id(row)]
            added = None
            # The policy's "settled" test and its answer for a settled row are tuned to the box's darkness:
            # it keeps them (only the standard reading below reads the disc).
            if decider.settled(block, index, box_marks):
                decided = box_marks
            else:
                decided = decider.decide(block, index)
                if decided is not None:
                    lighter, crossed = decider.added()
                    if lighter or crossed:
                        added = {"lighter": "".join(row[c].value for c in lighter),
                                 "crossed": "".join(row[c].value for c in crossed)}
            if decided is not None:
                if field_stats is not None:
                    field_stats[label] = (sum(1 for mark in decided if mark), round(float(margin), 1),
                                          False, False, added is not None, False, True, False, added)
                picked = [bubble.value for bubble, mark in zip(row, decided) if mark]
                answers[label] = "".join(picked) if picked else block.empty_value
                multi_marked = multi_marked or len(picked) > 1
                if normal is None:
                    continue

        def row_crops():
            nonlocal crops
            if crops is None:
                width, height = (int(value) for value in block.bubble_size)
                crops = [image[b.y : b.y + height, b.x : b.x + width] for b in row]
            return crops

        def ink_look():
            """The centre-ink look (thin slashes, crosses and loops), used when the darkness finds no mark."""
            shares = ink.tolist()
            mask = region_mask(block, margin_ratio)
            if mask is not None:
                shares = [
                    float(np.mean(crop[mask] < dark_below)) if crop.shape == mask.shape else share
                    for crop, share in zip(row_crops(), shares)
                ]
            return ink_marks(shares, min_share, min_contrast)

        if any(dark_marks):
            marks = dark_marks
        else:
            marks = ink_look()
        if disc_share and any(dark_marks) and not any(box_marks):
            # What the box's reading would have concluded: its own darkness found nothing, so its centre-ink
            # look, then the Light marks look.
            box_marks = ink_look()
            if light is not None and not any(box_marks):
                box_marks = _light_marks(row_crops(), light, region_mask(block, light["INNER_MARGIN_RATIO"]), None)
        used_ink = not any(dark_marks) and any(marks)
        used_light = False
        if light is not None and not any(marks):
            found = _light_marks(
                row_crops(), light, region_mask(block, light["INNER_MARGIN_RATIO"]),
                light_details if applies and mode == "ignore" else None,
            )
            if any(found):
                marks, used_light = found, True
        # Ignore only resolves choices the default reader already marked.
        # A single answer retains its value, margin and flags even if its fill
        # spills outside the ring or has an attached pen stroke.
        if applies and mode == "ignore" and sum(marks) > 1:
            data = column_data(block)
            own = next(entry for entry in data if entry[0] is row)
            candidates = [index for index, marked in enumerate(marks) if marked]
            # The overriding fill veto covers the entire row, including an
            # option omitted by the default's whole-box threshold. Selection
            # still considers only the default candidates.
            interiors = ignore_interiors(block, data, own, range(len(row)))
            scores = [interiors[index][0] if interiors is not None and index in interiors else 0.0
                      for index in range(len(row))]
            strongest = max(candidates, key=lambda index: scores[index])
            ordered = sorted(scores[index] for index in candidates)
            ratio = ordered[-2] / ordered[-1] if ordered[-1] > 0 else 1.0
            solid_count = sum(value[1] for value in interiors.values()) if interiors is not None else 0
            # A faint printed glyph may be the default reader's only mark.
            # Second-mark uncertainty needs an actual leading mark above that
            # option's usual print, just as the exterior needs clean print.
            clean_leaders = [entry for entry in data if entry[0] is not row
                             and strongest < len(entry[0]) and not entry[8][strongest]]
            leader_confirmed = False
            if len(clean_leaders) >= COLUMN_MIN_REFERENCES:
                leader_confirmed = (
                    float(np.median([entry[1][strongest] for entry in clean_leaders])) - values[strongest] >= ALWAYS_DARK_DROP
                    or own[2][strongest] - float(np.median([entry[2][strongest] for entry in clean_leaders])) >= min_contrast
                )
                if light is not None:
                    leader_confirmed |= own[3][strongest] - float(np.median([entry[3][strongest] for entry in clean_leaders])) >= light["MIN_CONTRAST"]
            # Every default candidate is guarded. A missed cross or a cross on
            # a non-leading option must never bypass the independent fill veto.
            crossed = False
            enough_references = bool(leader_confirmed and interiors is not None)
            for index in candidates:
                reference_outside = column_reference(data, row, int(index), 4)
                geometry = own[12][index]
                enough_references = enough_references and reference_outside is not None and geometry is not None
                if reference_outside is not None and geometry is not None:
                    printed, rules, region, cx, cy, rx, ry = geometry
                    available = region & ~printed & ~rules
                    exterior_ink = (own[10][index] < dark_below) & available
                    crossed |= _crossing_strokes(exterior_ink, cx, cy, rx, ry, available)
                if second_mark_stats is not None and "outside_measurements" in second_mark_stats:
                    second_mark_stats["outside_measurements"].append(
                        (label, int(index), own[4][index], reference_outside, bool(index == strongest)),
                    )
            if second_mark_stats is not None and "ignore_ratios" in second_mark_stats:
                second_mark_stats["ignore_ratios"].append((label, float(ratio), bool(crossed)))
            if second_mark_stats is not None and "ignore_interiors" in second_mark_stats:
                second_mark_stats["ignore_interiors"].append({
                    "label": label, "options": {row[i].value: value for i, value in (interiors or {}).items()},
                    "solid_count": solid_count, "strongest": row[strongest].value,
                    "ratio": float(ratio), "crossed": bool(crossed), "references": bool(enough_references),
                })
            # This veto applies even if the crossing detector misses every arm.
            if solid_count < 2 and not crossed and enough_references and ratio < KEEP_DARKEST_RATIO:
                marks = [index == strongest for index in range(len(row))]
                unsure = ratio >= round(KEEP_DARKEST_RATIO - KEEP_DARKEST_BAND, 2)
                if not unsure and any(dark_marks):
                    margin = abs(threshold - values[strongest])
        elif applies and mode == "always" and sum(marks) == 1 and not used_light:
            remaining = [index for index, marked in enumerate(marks) if not marked]
            data = column_data(block)
            own = next(entry for entry in data if entry[0] is row)
            # On unlettered paper retain the remaining-options ink look: a
            # fill must not suppress a dot that this level reads by itself.
            # Each option still needs its own clean column and the printed
            # picture confirmation below. Printed centres use columns only.
            remaining_ink = ink_marks([own[2][i] for i in remaining], min_share, min_contrast)
            remaining_values = [values[i] for i in remaining]
            remaining_threshold = question_threshold(
                remaining_values, page_value, round(float(np.std(remaining_values)), 2) < uniform_below, settings,
            )
            remaining_dark = [value < remaining_threshold for value in remaining_values]
            remaining_light = ([False] * len(remaining) if light is None else _light_marks(
                [own[6][i] for i in remaining], light, region_mask(block, light["INNER_MARGIN_RATIO"]),
            ))
            found = []
            for position, index in enumerate(remaining):
                reference_dark = column_reference(data, row, index, 1)
                if reference_dark is None:
                    found.append(False)
                    continue
                reference_ink = column_reference(data, row, index, 2)
                marked = reference_dark - values[index] >= ALWAYS_DARK_DROP
                marked |= (own[2][index] >= min_share
                           and own[2][index] - reference_ink >= min_contrast + column_variation(data, row, index, 2))
                if light is not None:
                    reference_light = column_reference(data, row, index, 3)
                    marked |= (own[3][index] >= light["MIN_INK_RATIO"]
                               and own[3][index] - reference_light >= light["MIN_CONTRAST"] + column_variation(data, row, index, 3))
                print_free = reference_ink < 0.01 and (light is None or reference_light < 0.01)
                if print_free:
                    marked |= remaining_dark[position] or remaining_ink[position] or remaining_light[position]
                # Clear same-option references already confirm a mark on
                # letter-free paper. A dilated print picture can cover a
                # genuine edge stroke with the ring, losing standalone Light
                # marks sensitivity. Reserve that veto for printed centres.
                if marked and not print_free:
                    confirmed = extra_column_ink(data, own, index, block)
                    light_candidate = light is not None and (
                        own[3][index] >= light["MIN_INK_RATIO"]
                        and own[3][index] - reference_light >= light["MIN_CONTRAST"] + column_variation(data, row, index, 3)
                        or print_free and remaining_light[position]
                    )
                    if not confirmed and light_candidate:
                        confirmed = extra_column_ink(data, own, index, block, light["INNER_MARGIN_RATIO"])
                    marked = confirmed
                if second_mark_stats is not None and "always_measurements" in second_mark_stats:
                    second_mark_stats["always_measurements"].append({
                        "label": label, "option": row[index].value, "dark_drop": reference_dark - values[index],
                        "ink_share": own[2][index], "ink_contrast": own[2][index] - reference_ink,
                        "ink_variation": column_variation(data, row, index, 2), "confirmed": bool(marked),
                        "light_share": own[3][index],
                        "light_contrast": own[3][index] - reference_light if light is not None else None,
                        "light_variation": column_variation(data, row, index, 3) if light is not None else None,
                        "print_free": bool(print_free),
                    })
                found.append(bool(marked))
            if sum(found) > max(1, len(remaining) // 2):
                unsure = True
            else:
                for index, marked in zip(remaining, found):
                    marks[index] = marks[index] or marked
        used_centre = False
        if len(row) <= 2 and not any(marks):
            key = (id(block), "centre")
            if key not in masks:
                region_mask(block, margin_ratio)
                masks[key] = _centre_mask(block.bubble_size, rings[id(block)])
            marks = _centre_marks(row_crops(), masks[key], dark_below)
            used_centre = any(marks)
        if disc_share and any(box and not mark for box, mark in zip(box_marks, marks)):
            # The box counted a mark the disc does not (a loop or ring on the printed line, ink beside the circle):
            # never dropped silently, the question is unclear (4 November 2026).
            unsure = True
        if decide_row and normal is not None and clean_level is not None:
            # Decide's standard reading shows every visible mark (owner, 4 November 2026): a faint one
            # beside the answer, or in a question read blank, makes the question unclear.
            unsure = unsure or any(not mark and clean_level - value >= FAINT_BESIDE for mark, value in zip(marks, values))
        ordinary = (sum(1 for mark in marks if mark), round(float(margin), 1), used_ink, used_light, bool(unsure), used_centre)
        # A question read blank whose bubbles all look alike is never unclear (BLANK_ALIKE): the 8th value.
        alike = len(row) > 1 and not any(marks) and float(np.ptp(averages)) < BLANK_ALIKE
        chosen = [bubble.value for bubble, mark in zip(row, marks) if mark]
        if normal is not None:
            normal["answers"][label] = "".join(chosen) if chosen else block.empty_value
            normal["stats"][label] = ordinary + ((False, True) if alike else ())
        if decided is not None:
            continue  # the policy's answer stands for this question
        if field_stats is not None:
            # A row the policy cannot judge (Decide, no clean references: a one- or two-option field such as
            # Absent or a stream) is read the ordinary way and keeps its flags, so a faint or unclear mark there
            # is shown to a person in both readings (owner, 4 November 2026; before: no flags).
            field_stats[label] = ordinary + ((False, True) if alike else ())
        if chosen:
            answers[label] = "".join(chosen)
            multi_marked = multi_marked or len(chosen) > 1
        else:
            answers[label] = block.empty_value
    return answers, multi_marked
