"""Check unusual marker frames against the template's printed layout."""

from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.imaging import corners_in_order
from src.engine.sheet import Straightened

FRAME_ANGLE_LIMIT = 5.0  # Worst corner off square: correct scans <= 0.81 degrees, harsh synthetic <= 3.42.
FRAME_EDGE_LIMIT = 0.08  # Opposite-edge |log ratio|: correct scans <= 0.011, harsh synthetic <= 0.049.
PAGE_REFUSE_BELOW = 0.38  # Correct frames at any angle >= 0.447; real wrong frames have a gap at 0.360..0.406.
PAGE_FLAG_BELOW = 0.59  # Between real wrong frames past the gate (<= 0.541) and correct ones (>= 0.640).

REFUSAL_DETAIL = "the marks found in the corners do not line up the sheet with its template"
FLAG_DETAIL = ("the corner marks are far from square and the page only partly matches the template; "
               "check that the answers line up")
NO_REFERENCE_DETAIL = ("the corner marks are far from square and the template has no picture to compare; "
                       "check that the answers line up")


def frame_geometry(points: Sequence[Sequence[float]]) -> Tuple[float, float]:
    """Worst angle off square (degrees), and largest opposite-edge |log ratio|, in scan pixels."""
    pts = [(float(x), float(y)) for x, y in corners_in_order(np.asarray(points))]
    edges = [math.hypot(pts[(i + 1) % 4][0] - pts[i][0], pts[(i + 1) % 4][1] - pts[i][1])
             for i in range(4)]
    if min(edges) <= 1e-9:
        return 90.0, abs(math.log(1e-12))
    maxcos = 0.0
    for i in range(4):
        x, y = pts[i]
        px, py = pts[i - 1]
        nx, ny = pts[(i + 1) % 4]
        cosine = ((px - x) * (nx - x) + (py - y) * (ny - y)) / (edges[i - 1] * edges[i])
        maxcos = max(maxcos, min(1.0, abs(cosine)))
    return (math.degrees(math.asin(maxcos)),
            max(abs(math.log(edges[0] / edges[2])), abs(math.log(edges[3] / edges[1]))))


def _ink(image: np.ndarray) -> np.ndarray:
    small = cv2.resize(image, (384, 384), interpolation=cv2.INTER_AREA)
    return cv2.GaussianBlur(small.astype(np.float32), (0, 0), 5) - small > 12


def prepare_reference(image: Optional[np.ndarray]) -> Optional[np.ndarray]:
    """The reference's interior print; a blank or unreadable picture cannot refuse a sheet."""
    if image is None or image.size == 0:
        return None
    ink = _ink(image)
    ink[:8] = False
    ink[-8:] = False
    ink[:, :8] = False
    ink[:, -8:] = False
    return ink if np.count_nonzero(ink) >= 200 else None


def print_support_1(page: np.ndarray, reference_ink: np.ndarray) -> float:
    distance = cv2.distanceTransform((~_ink(page)).astype(np.uint8), cv2.DIST_L2, 3)
    return float(np.mean(distance[reference_ink] <= 1))


class LazyReference:
    """Prepare a template picture only when needed, once per reader (one per worker process), shared by its threads.

    Kept on the reader, not the process: the agent tests templates in-process, each time in a new folder.
    """

    def __init__(self, snapshot_dir: Path, source_dir: Path):
        self.paths = tuple(dict.fromkeys((Path(snapshot_dir).resolve() / "reference.jpg",
                                         Path(source_dir).resolve() / "reference.jpg")))
        self._lock = threading.Lock()
        self._loaded = False
        self._ink: Optional[np.ndarray] = None
        self._orientation = None
        self._bubbles_loaded = False
        self._bubbles = None

    def _picture(self) -> Optional[np.ndarray]:
        for path in self.paths:
            if path.is_file():
                image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
                if image is not None:
                    return image
        return None

    def get(self) -> Optional[np.ndarray]:
        with self._lock:
            if not self._loaded:
                image = self._picture()
                if image is not None:
                    self._ink = prepare_reference(image)
                    from src.generic.orientation import prepare

                    self._orientation = prepare(image)  # the upside-down test's print (ADR-063)
                self._loaded = True
            return self._ink

    def orientation(self):
        """The picture's print for the upside-down test (``orientation.prepare``), or None without a usable picture."""
        self.get()
        return self._orientation

    def bubbles(self, template):
        """The template's bubbles as the picture shows them (``form_check.prepare``), or None when it cannot say. The
        picture is opened again for the first sheet that needs this: most batches have none."""
        from src.generic.form_check import prepare

        with self._lock:
            if not self._bubbles_loaded:
                self._bubbles = prepare(self._picture(), template)
                self._bubbles_loaded = True
            return self._bubbles


def confirms(sheet: Straightened, reference: LazyReference) -> bool:
    """The page lines up with the template's print as well as a correct frame does: a repaired
    marker frame must (``MarkerCrop.repairs``). False without a template picture to compare."""
    ink = reference.get()
    return ink is not None and print_support_1(sheet.page, ink) >= PAGE_FLAG_BELOW


def check_frame(sheet: Straightened, reference: LazyReference) -> Tuple[str, str]:
    """Return (ok / flag / refuse, detail), after the existing marker-crop validity check."""
    if sheet.marker_centres_original is None:
        return "ok", ""
    angle, edge = frame_geometry(sheet.marker_centres_original)
    if angle <= FRAME_ANGLE_LIMIT and edge <= FRAME_EDGE_LIMIT:
        return "ok", ""
    ink = reference.get()
    if ink is None:
        return "flag", NO_REFERENCE_DETAIL
    score = print_support_1(sheet.page, ink)
    if score < PAGE_REFUSE_BELOW:
        return "refuse", REFUSAL_DETAIL
    if score < PAGE_FLAG_BELOW:
        return "flag", FLAG_DETAIL
    return "ok", ""
