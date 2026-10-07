"""Small image helpers for CRATOR's sheet engine.

Everything works on single-channel 8-bit images. Sizes are given as
(width, height), as OpenCV expects them.
"""

from __future__ import annotations

from typing import Sequence, Tuple

import cv2
import numpy as np


def scale_to(image: np.ndarray, width: float, height: float) -> np.ndarray:
    """Resize to exactly ``width`` x ``height`` (fractions are cut off)."""
    return cv2.resize(image, (int(width), int(height)))


def scale_to_width(image: np.ndarray, width: float) -> np.ndarray:
    """Resize to ``width``, keeping the aspect ratio (the height is cut to whole pixels)."""
    rows, cols = image.shape[:2]
    return cv2.resize(image, (int(width), int(rows * width / cols)))


def scale_to_height(image: np.ndarray, height: float) -> np.ndarray:
    """Resize to ``height``, keeping the aspect ratio (the width is cut to whole pixels)."""
    rows, cols = image.shape[:2]
    return cv2.resize(image, (int(cols * height / rows), int(height)))


def stretch_contrast(image: np.ndarray) -> np.ndarray:
    """Spread the darkest..lightest pixel range over 0..255."""
    return cv2.normalize(image, None, 0, 255, cv2.NORM_MINMAX)


def scaling_matrix(source_width: float, source_height: float, target_width: float, target_height: float) -> np.ndarray:
    """3x3 matrix taking source pixels to target pixels the way cv2.resize maps pixel centres."""
    fx = float(target_width) / float(source_width)
    fy = float(target_height) / float(source_height)
    return np.array([[fx, 0.0, 0.5 * (fx - 1.0)], [0.0, fy, 0.5 * (fy - 1.0)], [0.0, 0.0, 1.0]], dtype=np.float64)


def corners_in_order(points: np.ndarray) -> np.ndarray:
    """Four points as top-left, top-right, bottom-right, bottom-left (float32).

    Top-left has the smallest x + y and bottom-right the largest; top-right
    has the smallest y - x and bottom-left the largest.
    """
    points = np.asarray(points)
    totals = points.sum(axis=1)
    slopes = np.diff(points, axis=1)
    ordered = np.zeros((4, 2), dtype="float32")
    ordered[0] = points[np.argmin(totals)]
    ordered[1] = points[np.argmin(slopes)]
    ordered[2] = points[np.argmax(totals)]
    ordered[3] = points[np.argmax(slopes)]
    return ordered


def _edge(a: np.ndarray, b: np.ndarray) -> float:
    return np.sqrt(((a[0] - b[0]) ** 2) + ((a[1] - b[1]) ** 2))


def flatten_quad(image: np.ndarray, points: Sequence[Sequence[float]]) -> Tuple[np.ndarray, np.ndarray]:
    """Warp the quadrilateral ``points`` to an upright rectangle.

    The rectangle is as wide as the longer of the top and bottom edges and as
    tall as the longer side edge. Returns ``(warped, matrix)``; the matrix
    maps input pixels to warped pixels.
    """
    tl, tr, br, bl = corner = corners_in_order(np.asarray(points))
    width = max(int(_edge(br, bl)), int(_edge(tr, tl)))
    height = max(int(_edge(tr, br)), int(_edge(tl, bl)))
    target = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32")
    matrix = cv2.getPerspectiveTransform(corner, target)
    return cv2.warpPerspective(image, matrix, (width, height)), matrix
