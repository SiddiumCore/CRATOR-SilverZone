"""Straightening steps a template lists under ``preProcessors``.

Each step takes the working page (grey, processing scale) and returns
``(page, transform, marker_centres)`` or None when it cannot do its job.
``transform`` is the 3x3 matrix from the incoming page to the outgoing one
(None for filters that do not move pixels). Steps keep no state between
sheets, so one template can serve many threads.

The step names are the ones template files use.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from src.engine.imaging import flatten_quad, scale_to, scale_to_height, scale_to_width, stretch_contrast
from src.engine.labels import TemplateError
from src.engine.settings import Settings
from src.log import logger

Outcome = Optional[Tuple[np.ndarray, Optional[np.ndarray], Optional[List[List[float]]]]]


class Step:
    OPTIONS: Tuple[str, ...] = ()
    REQUIRED: Tuple[str, ...] = ()

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        self.options = dict(options or {})
        self.folder = Path(folder)
        self.settings = settings

    def excluded_files(self) -> List[Path]:
        return []

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        raise NotImplementedError


class MarkerCrop(Step):
    """Find the four corner markers (copies of the template's marker image) and
    warp the page so their centres become its corners.

    Markers are looked for only in the corner regions: the top fifth and the
    bottom three tenths of the page, each split into a left and a right half,
    so filled bubbles in the middle are never taken for markers. The marker is
    tried at sizes from 100% down to 35% of its prepared size (sizes larger
    than a corner region are skipped), and the size whose best match in any
    corner scores highest is used; each corner's best position at that size
    is its marker. (Measured on 6,858 sheets, 7 October 2026: the same size
    and positions as searching the whole page, in less than half the time.)

    ``size_hint`` (inspection P1; validated 25 October 2026 on 8,115 sheets,
    Knowledge/CRATOR/06_Challenges/Reading Validation 2026-10-25.md): the size
    a batch's first clear sheet matches at, set by the runner. That size and
    its two neighbours are measured first, and it is kept only when it beats
    both neighbours and every corner clears the threshold by ``HINT_MARGIN``;
    otherwise the full search runs as above, reusing what was measured.

    ``repair`` (1 November 2026): when the frame found is refused or flagged, the
    reader asks for repairs one by one. A corner's best match can be a dark filled
    bubble in the last answer rows inside its corner region, beating the real marker
    (the owner's MBDL001 sheets: 12 of 2,727 with the built-in olympiad template, 62
    with a template drawn on one of them, whose processing height reaches further
    down). Each repair
    takes one corner as the suspect, puts it where the other three say it is (the
    marker centres form a near-parallelogram) and keeps the best match within
    ``REPAIR_REACH`` of that point when it is as marker-like as the other three:
    at least ``min_matching_threshold + HINT_MARGIN`` and ``REPAIR_SHARE`` of the
    weakest of them (measured on those sheets: real markers found there score
    0.44-0.66 and at least 0.71 of the weakest other corner; the bubbles they
    replace 0.44-0.68). The reader keeps a repair only when the frame check then
    accepts the straightened sheet and its print lines up with the template's
    picture (``src.generic.runner.straighten_checked``; repaired MBDL001 frames
    0.60-0.89 against 0.18-0.42 before the repair).
    """

    HINT_MARGIN = 0.10
    REPAIR_REACH = 0.05  # share of the page's larger side searched around a corner's predicted place
    REPAIR_SHARE = 0.6

    OPTIONS = (
        "relativePath",
        "sheetToMarkerWidthRatio",
        "min_matching_threshold",
        "max_matching_variation",
        "marker_rescale_range",
        "marker_rescale_steps",
        "apply_erode_subtract",
    )
    REQUIRED = ("relativePath",)

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        self.marker_path = self.folder / self.options.get("relativePath", "omr_marker.jpg")
        self.min_score = float(self.options.get("min_matching_threshold", 0.3))
        self.max_spread = float(self.options.get("max_matching_variation", 0.41))
        low, high = (int(value) for value in self.options.get("marker_rescale_range", (35, 100)))
        steps = int(self.options.get("marker_rescale_steps", 10))
        self.subtract_erosion = bool(self.options.get("apply_erode_subtract", True))
        marker = cv2.imread(str(self.marker_path), cv2.IMREAD_GRAYSCALE)
        if marker is None:
            raise TemplateError(f"The marker image {self.marker_path} is missing or unreadable")
        if "sheetToMarkerWidthRatio" in self.options:
            marker = scale_to_width(marker, settings.dimensions.processing_width / int(self.options["sheetToMarkerWidthRatio"]))
        marker = stretch_contrast(cv2.GaussianBlur(marker, (5, 5), 0))
        if self.subtract_erosion:
            marker -= cv2.erode(marker, kernel=np.ones((5, 5)), iterations=5)
        self.marker = marker
        # Sizes to try, largest first; each scaled copy is made once here.
        stride = (high - low) // steps
        self.sizes: List[Tuple[float, np.ndarray]] = []
        for percent in np.arange(high, low, -stride):
            factor = float(percent * 1 / 100)
            if factor:
                self.sizes.append((factor, scale_to_height(marker, int(marker.shape[0] * factor))))
        self.size_hint: Optional[float] = None  # set once before reading; read-only while threads read

    def excluded_files(self) -> List[Path]:
        return [self.marker_path]

    def search_image(self, page: np.ndarray) -> np.ndarray:
        """The page prepared for matching, with white separator lines between the corner regions."""
        if self.subtract_erosion:
            search = stretch_contrast(page)
        else:
            search = stretch_contrast(page - cv2.erode(page, kernel=np.ones((5, 5)), iterations=5))
        rows, cols = search.shape[:2]
        middle, top_end, bottom_start = cols // 2, rows // 5, rows * 7 // 10
        # White separators between the regions, so no match straddles two of them.
        search[:, middle : middle + 2] = 255
        search[top_end : top_end + 2, :] = 255
        search[bottom_start : bottom_start + 2, :] = 255
        return search

    @staticmethod
    def corner_regions(search: np.ndarray):
        """The four corner regions of a search image and their offsets (x, y)."""
        rows, cols = search.shape[:2]
        middle, top_end, bottom_start = cols // 2, rows // 5, rows * 7 // 10
        offsets = [(0, 0), (middle, 0), (0, bottom_start), (middle, bottom_start)]
        regions = [
            search[0:top_end, 0:middle],
            search[0:top_end, middle:cols],
            search[bottom_start:rows, 0:middle],
            search[bottom_start:rows, middle:cols],
        ]
        return regions, offsets

    def _match(self, regions, offsets, marker: np.ndarray):
        """``(best score, [(x, y, score)] per corner)`` of one marker size."""
        hits = []
        top = 0.0
        for region, offset in zip(regions, offsets):
            scores = cv2.matchTemplate(region, marker, cv2.TM_CCOEFF_NORMED)
            score = scores.max()
            row, col = np.argwhere(scores == score)[0]
            hits.append((int(col) + offset[0], int(row) + offset[1], float(score)))
            top = max(top, score)
        return top, hits

    def _finds_all(self, top, hits, margin: float = 0.0) -> bool:
        """Every corner matches (``apply``'s test; ``margin`` raises the threshold)."""
        return all(score >= self.min_score + margin and abs(top - score) < self.max_spread for _, _, score in hits)

    def best_size(self, page: np.ndarray, hint: Optional[float] = None, search: Optional[np.ndarray] = None):
        """``(factor, best score, [(x, y, score)] per corner, scaled marker)`` at the
        marker size matching best in any corner, or None when nothing matches.
        With ``hint`` (a factor of ``sizes``) that size is kept when it clearly finds
        all four markers and beats both neighbours (see the class docstring).
        ``search``: ``search_image(page)`` when the caller already made it."""
        regions, offsets = self.corner_regions(self.search_image(page) if search is None else search)
        room = min(region.shape[0] for region in regions), min(region.shape[1] for region in regions)
        measured: Dict[int, Any] = {}

        def pick(indexes):
            # The size whose best corner scores highest; the larger size wins a tie.
            chosen, chosen_score = None, 0.0
            for index in indexes:
                if index not in measured:
                    measured[index] = self._match(regions, offsets, self.sizes[index][1])
                top = measured[index][0]
                if chosen_score < top:
                    chosen_score, chosen = top, index
            return chosen

        def answer(index):
            factor, marker = self.sizes[index]
            top, hits = measured[index]
            return factor, top, hits, marker

        # Larger than a corner region: it cannot be a corner marker.
        usable = [index for index, (_, marker) in enumerate(self.sizes) if marker.shape[0] <= room[0] and marker.shape[1] <= room[1]]
        if hint is not None:
            at = next((index for index in usable if self.sizes[index][0] == hint), None)
            if at is not None and pick([index for index in usable if abs(index - at) <= 1]) == at:
                top, hits = measured[at]
                if self._finds_all(top, hits, self.HINT_MARGIN):
                    return answer(at)
        chosen = pick(usable)
        return None if chosen is None else answer(chosen)

    def clear_size(self, page: np.ndarray) -> Optional[float]:
        """The size this page clearly matches at (full search; every corner clears the threshold
        by ``HINT_MARGIN``), or None: what the runner learns as a batch's ``size_hint``."""
        found = self.best_size(page)
        if found is not None and self._finds_all(found[1], found[2], self.HINT_MARGIN):
            return found[0]
        return None

    def repairs(self, page: Optional[np.ndarray], found, search: Optional[np.ndarray] = None) -> List[List[Tuple[int, int, float]]]:
        """Other marker positions for a refused frame, best first (see the class docstring):
        each moves one corner to the best match near where the other three put it.
        ``search``: ``search_image(page)`` when the caller already made it (then ``page`` is not used)."""
        _, _, hits, marker = found
        if search is None:
            search = self.search_image(page)
        rows, cols = search.shape[:2]
        height, width = marker.shape[:2]
        reach = int(round(max(2 * max(height, width), self.REPAIR_REACH * max(rows, cols))))
        # Corners in corner_regions order: top-left, top-right, bottom-left, bottom-right.
        # A parallelogram's corners satisfy top-left + bottom-right = top-right + bottom-left.
        partners = {0: (1, 2, 3), 1: (0, 3, 2), 2: (0, 3, 1), 3: (1, 2, 0)}  # (plus, plus, minus)
        options = []
        for corner, (a, b, c) in partners.items():
            x = hits[a][0] + hits[b][0] - hits[c][0]
            y = hits[a][1] + hits[b][1] - hits[c][1]
            x0, y0 = max(0, x - reach), max(0, y - reach)
            x1, y1 = min(cols, x + reach + width), min(rows, y + reach + height)
            window = search[y0:y1, x0:x1]
            if window.shape[0] < height or window.shape[1] < width:
                continue
            scores = cv2.matchTemplate(window, marker, cv2.TM_CCOEFF_NORMED)
            score = float(scores.max())
            row, col = np.argwhere(scores == scores.max())[0]
            moved = (int(col) + x0, int(row) + y0, score)
            if abs(moved[0] - hits[corner][0]) <= width and abs(moved[1] - hits[corner][1]) <= height:
                continue  # the same place: nothing to repair at this corner
            weakest = min(hits[a][2], hits[b][2], hits[c][2])
            if score < max(self.min_score + self.HINT_MARGIN, self.REPAIR_SHARE * weakest):
                continue  # not as marker-like as the other three corners
            repaired = list(hits)
            repaired[corner] = moved
            if self._finds_all(max(hit[2] for hit in repaired), repaired):
                options.append((sum(hit[2] for hit in repaired), repaired))
        options.sort(key=lambda option: -option[0])
        return [repaired for _, repaired in options]

    def repair_options(self, memo: Optional[Dict[str, Any]]):
        """The repairs of the frame ``apply`` found for this sheet (kept in ``memo``), or None
        when ``apply`` has not searched this sheet yet."""
        if memo is None or memo.get("found") is None:
            return None
        if "options" not in memo:
            memo["options"] = self.repairs(None, memo["found"], memo["search"])
        return memo["options"]

    def apply(self, page: np.ndarray, source: object, repair: int = 0, memo: Optional[Dict[str, Any]] = None) -> Outcome:
        """``memo`` (one dict per sheet, ``SheetTemplate.straighten``): the first call keeps its
        marker search there and a repair (``repair`` 1, 2, ...) reuses it and the repairs found,
        instead of searching the same page again (2 November 2026: a refused sheet cost a second
        full search, about 54 ms, even with no repair to try). The same page gives the same search,
        so the frames are unchanged."""
        if memo is not None and "found" in memo:
            found = memo["found"]
        else:
            search = self.search_image(page)
            found = self.best_size(page, self.size_hint, search)
            if memo is not None:
                memo["found"], memo["search"] = found, search
        if found is None:
            logger.warning(f"{source}: the marker did not match at any size that fits a corner of the page (check sheetToMarkerWidthRatio)")
            return None
        if repair:
            options = self.repair_options(memo) if memo is not None else self.repairs(page, found)
            if repair > len(options):
                return None
            found = (found[0], max(hit[2] for hit in options[repair - 1]), options[repair - 1], found[3])
        _, best_score, best_hits, best_marker = found
        if best_score < self.min_score:
            logger.warning(f"{source}: marker matches are weak (best {best_score:.2f}); check the steps before this one")
        height, width = best_marker.shape[:2]
        centres = []
        for corner, (x, y, score) in enumerate(best_hits, start=1):
            if score < self.min_score or abs(best_score - score) >= self.max_spread:
                logger.error(f"{source}: no marker found in corner {corner} (score {score:.3f}, best {best_score:.3f})")
                return None
            # Outline each marker found on the working page (earlier CRATOR
            # versions did this too; the page pixels stay the same).
            cv2.rectangle(page, (x, y), (x + width, y + height), (150, 150, 150), 2)
            centres.append([x + width / 2, y + height / 2])
        warped, matrix = flatten_quad(page, np.array(centres))
        return warped, matrix, centres


def _cosine(a: np.ndarray, b: np.ndarray, corner: np.ndarray) -> float:
    ax, ay = float(a[0] - corner[0]), float(a[1] - corner[1])
    bx, by = float(b[0] - corner[0]), float(b[1] - corner[1])
    return (ax * bx + ay * by) / np.sqrt((ax * ax + ay * ay) * (bx * bx + by * by) + 1e-10)


class PageCrop(Step):
    """Find the paper's outline (a large four-cornered shape) and warp it upright.

    For scans and photos of a sheet on a darker background, without markers.
    """

    OPTIONS = ("morphKernel",)
    MIN_AREA = 80000  # page outlines smaller than this (in pixels) are ignored
    MAX_CORNER_COSINE = 0.35  # corners must be within about 70..110 degrees

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        self.kernel = tuple(int(value) for value in self.options.get("morphKernel", [10, 10]))

    def _outline(self, page: np.ndarray) -> Optional[np.ndarray]:
        image = stretch_contrast(page)
        _, image = cv2.threshold(image, 200, 255, cv2.THRESH_TRUNC)
        image = stretch_contrast(image)
        closed = cv2.morphologyEx(image, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, self.kernel))
        edges = cv2.Canny(closed, 185, 55)
        found = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        contours = found[0] if len(found) == 2 else found[1]
        hulls = sorted((cv2.convexHull(contour) for contour in contours), key=cv2.contourArea, reverse=True)[:5]
        for hull in hulls:
            if cv2.contourArea(hull) < self.MIN_AREA:
                continue
            shape = cv2.approxPolyDP(hull, epsilon=0.025 * cv2.arcLength(hull, True), closed=True)
            if len(shape) != 4:
                continue
            corners = shape.reshape(4, 2)
            worst = max(abs(_cosine(corners[i % 4], corners[i - 2], corners[i - 1])) for i in range(2, 5))
            if worst >= self.MAX_CORNER_COSINE:
                logger.warning("The page outline is not rectangular enough")
                continue
            return np.reshape(shape, (4, -1))
        return None

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        page = stretch_contrast(cv2.GaussianBlur(page, (3, 3), 0))
        outline = self._outline(page)
        if outline is None:
            logger.error(f"{source}: the paper's edges were not found")
            return None
        warped, matrix = flatten_quad(page, outline.astype("float32"))
        return warped, matrix, None


class FeatureAlign(Step):
    """Match distinctive points (ORB features) against a reference image of the
    blank sheet and warp the page onto it (perspective, or affine with "2d")."""

    OPTIONS = ("reference", "maxFeatures", "goodMatchPercent", "2d")
    REQUIRED = ("reference",)

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        self.reference_path = self.folder / self.options["reference"]
        reference = cv2.imread(str(self.reference_path), cv2.IMREAD_GRAYSCALE)
        if reference is None:
            raise TemplateError(f"The reference image {self.reference_path} is missing or unreadable")
        self.reference = scale_to(reference, settings.dimensions.processing_width, settings.dimensions.processing_height)
        self.features = int(self.options.get("maxFeatures", 500))
        self.keep = float(self.options.get("goodMatchPercent", 0.15))
        self.affine = bool(self.options.get("2d", False))
        self._local = threading.local()
        self.reference_points, self.reference_descriptors = self._detector().detectAndCompute(self.reference, None)

    def _detector(self):
        detector = getattr(self._local, "detector", None)
        if detector is None:  # OpenCV detectors are not shared between threads
            detector = self._local.detector = cv2.ORB_create(self.features)
        return detector

    def excluded_files(self) -> List[Path]:
        return [self.reference_path]

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        page = stretch_contrast(page)
        points, descriptors = self._detector().detectAndCompute(page, None)
        if descriptors is None or self.reference_descriptors is None:
            return None
        matcher = cv2.DescriptorMatcher_create(cv2.DESCRIPTOR_MATCHER_BRUTEFORCE_HAMMING)
        pairs = sorted(matcher.match(descriptors, self.reference_descriptors, None), key=lambda pair: pair.distance)
        pairs = pairs[: int(len(pairs) * self.keep)]
        if len(pairs) < 4:
            return None
        here = np.float32([points[pair.queryIdx].pt for pair in pairs])
        there = np.float32([self.reference_points[pair.trainIdx].pt for pair in pairs])
        height, width = self.reference.shape
        if self.affine:
            affine, _ = cv2.estimateAffine2D(here, there)
            if affine is None:
                return None
            return cv2.warpAffine(page, affine, (width, height)), np.vstack([affine, [0.0, 0.0, 1.0]]), None
        homography, _ = cv2.findHomography(here, there, cv2.RANSAC)
        if homography is None:
            return None
        return cv2.warpPerspective(page, homography, (width, height)), homography, None


class Blur(Step):
    """Gaussian blur (``kSize`` [w, h], ``sigmaX``)."""

    OPTIONS = ("kSize", "sigmaX")

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        self.size = tuple(int(value) for value in self.options.get("kSize", (3, 3)))
        self.sigma = int(self.options.get("sigmaX", 0))

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        return cv2.GaussianBlur(page, self.size, self.sigma), None, None


class Median(Step):
    """Median blur (``kSize``)."""

    OPTIONS = ("kSize",)

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        self.size = int(self.options.get("kSize", 5))

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        return cv2.medianBlur(page, self.size), None, None


class Levels(Step):
    """Map greys below ``low`` to black and above ``high`` to white (both 0..1),
    with an optional ``gamma`` curve in between."""

    OPTIONS = ("low", "high", "gamma")

    def __init__(self, options: Dict[str, Any], folder: Path, settings: Settings) -> None:
        super().__init__(options, folder, settings)
        low = int(255 * self.options.get("low", 0))
        high = int(255 * self.options.get("high", 1))
        exponent = 1.0 / self.options.get("gamma", 1.0)
        table = []
        for grey in range(256):
            if grey <= low:
                table.append(0)
            elif grey >= high:
                table.append(255)
            else:
                table.append(((grey - low) / (high - low)) ** exponent * 255)
        self.table = np.array(table).astype("uint8")

    def apply(self, page: np.ndarray, source: object) -> Outcome:
        return cv2.LUT(page, self.table), None, None


STEPS = {
    "CropOnMarkers": MarkerCrop,
    "CropPage": PageCrop,
    "FeatureBasedAlignment": FeatureAlign,
    "GaussianBlur": Blur,
    "MedianBlur": Median,
    "Levels": Levels,
}
