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

All arithmetic follows the same order as earlier CRATOR versions, so a sheet
gives exactly the same answers and statistics.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.imaging import scale_to, stretch_contrast

# The question's paper level for the Light marks look: this percentile of the
# pixels inside its bubbles (marks and printed rings are darker, so 90% is paper).
PAPER_PERCENTILE = 90
PAGE_THRESHOLD = {"white": 200, "black": 100}  # used when no clear jump exists
STROKE_DEFAULTS = {"DARK_PIXEL_THRESHOLD": 180, "MIN_INK_RATIO": 0.04, "MIN_CONTRAST": 0.03, "INNER_MARGIN_RATIO": 0.22}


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
    count = len(crops)
    if count < 2:
        return [False] * count
    centres = []
    for crop in crops:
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
    questions = []  # (block, row, averages, ink)
    for block in template.blocks:
        bubbles = [bubble for row in block.rows for bubble in row]
        xs = np.array([bubble.x for bubble in bubbles], dtype=np.int64)
        ys = np.array([bubble.y for bubble in bubbles], dtype=np.int64)
        averages, ink = _measure_block(image, totals, dark, xs, ys, block.bubble_size, margin_ratio)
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
    for (block, row, averages, ink), spread in zip(questions, spreads):
        values = averages.tolist()
        threshold = question_threshold(values, page_value, spread < uniform_below, settings)
        dark_marks = [threshold > value for value in values]
        marks = dark_marks if any(dark_marks) else ink_marks(ink.tolist(), min_share, min_contrast)
        used_ink = not any(dark_marks) and any(marks)
        used_light = False
        if light is not None and not any(marks):
            width, height = (int(value) for value in block.bubble_size)
            found = light_marks([image[b.y : b.y + height, b.x : b.x + width] for b in row], light)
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
