"""Map template-page coordinates back onto the original full-resolution scan.

The OMR core reads bubbles on a small, marker-aligned working image. Barcodes,
QR codes and handwriting need the original pixels, so the runner keeps the
composed 3x3 transform (original -> template page) and warps only the small
zone rectangles it needs straight from the original image.
"""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.imaging import scaling_matrix as resize_matrix


def original_to_page(
    context_matrix: np.ndarray,
    aligned_shape: Sequence[int],
    page_dimensions: Sequence[int],
) -> np.ndarray:
    """Compose original->aligned with the aligned->page resize the core applies."""
    aligned_height, aligned_width = int(aligned_shape[0]), int(aligned_shape[1])
    page_width, page_height = int(page_dimensions[0]), int(page_dimensions[1])
    return resize_matrix(aligned_width, aligned_height, page_width, page_height) @ np.asarray(
        context_matrix, dtype=np.float64
    )


def invert(matrix: np.ndarray) -> Optional[np.ndarray]:
    try:
        inverse = np.linalg.inv(np.asarray(matrix, dtype=np.float64))
    except np.linalg.LinAlgError:
        return None
    if not np.all(np.isfinite(inverse)):
        return None
    return inverse


def map_points(matrix: np.ndarray, points: Sequence[Sequence[float]]) -> np.ndarray:
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    homogeneous = np.hstack([pts, np.ones((pts.shape[0], 1))]) @ np.asarray(matrix).T
    return homogeneous[:, :2] / homogeneous[:, 2:3]


def padded_rect(
    rect: Sequence[float],
    page_dimensions: Sequence[int],
    pad_fraction: float = 0.0,
    pad_min: float = 0.0,
) -> Tuple[float, float, float, float]:
    x, y, w, h = (float(value) for value in rect)
    pad_x = max(pad_min, w * pad_fraction)
    pad_y = max(pad_min, h * pad_fraction)
    page_width, page_height = float(page_dimensions[0]), float(page_dimensions[1])
    # A zone may lie partly outside the marker frame (fields.ZONE_MARGIN); the
    # padding stays within the zone's own reach instead of the frame.
    lo_x, lo_y = min(0.0, x), min(0.0, y)
    hi_x, hi_y = max(page_width, x + w), max(page_height, y + h)
    x0 = max(lo_x, x - pad_x)
    y0 = max(lo_y, y - pad_y)
    x1 = min(hi_x, x + w + pad_x)
    y1 = min(hi_y, y + h + pad_y)
    return x0, y0, max(1.0, x1 - x0), max(1.0, y1 - y0)


def warp_page_rect(
    original: np.ndarray,
    page_to_original: np.ndarray,
    rect: Sequence[float],
    max_side: int = 2000,
    min_scale: float = 1.0,
) -> np.ndarray:
    """Cut a page-space rectangle out of the original image at native resolution.

    The output keeps roughly the original pixel density of that region (never
    upscaled below ``min_scale`` page pixels per output pixel ratio, capped at
    ``max_side``), so barcodes stay sharp and ICR sees real stroke detail.
    """
    x, y, w, h = (float(value) for value in rect)
    corners = map_points(page_to_original, [[x, y], [x + w, y], [x, y + h]])
    native_width = float(np.linalg.norm(corners[1] - corners[0]))
    native_height = float(np.linalg.norm(corners[2] - corners[0]))
    out_width = max(int(round(max(native_width, w * min_scale))), 2)
    out_height = max(int(round(max(native_height, h * min_scale))), 2)
    longest = max(out_width, out_height)
    if longest > max_side:
        factor = max_side / float(longest)
        out_width = max(2, int(round(out_width * factor)))
        out_height = max(2, int(round(out_height * factor)))
    output_to_page = np.array(
        [[w / out_width, 0.0, x], [0.0, h / out_height, y], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    output_to_original = np.asarray(page_to_original, dtype=np.float64) @ output_to_page
    return cv2.warpPerspective(
        original,
        output_to_original,
        (out_width, out_height),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )


def aligned_page_image(
    original: np.ndarray,
    page_to_original: np.ndarray,
    page_dimensions: Sequence[int],
    width: Optional[int] = None,
) -> np.ndarray:
    """Render the whole template page from the original scan (review views)."""
    page_width, page_height = int(page_dimensions[0]), int(page_dimensions[1])
    out_width = int(width or page_width)
    out_height = max(1, int(round(page_height * out_width / float(page_width))))
    output_to_page = np.array(
        [[page_width / out_width, 0.0, 0.0], [0.0, page_height / out_height, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    return cv2.warpPerspective(
        original,
        np.asarray(page_to_original, dtype=np.float64) @ output_to_page,
        (out_width, out_height),
        flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=255,
    )


def aligned_region_image(
    original: np.ndarray,
    page_to_original: np.ndarray,
    rect: Sequence[float],
    width: Optional[int] = None,
) -> np.ndarray:
    """Render the page-px rectangle ``rect`` (which may extend past the marker
    frame) from the original scan at ``width`` pixels (review of zones outside the frame)."""
    x, y, w, h = (float(value) for value in rect)
    out_width = max(1, int(width or round(w)))
    out_height = max(1, int(round(h * out_width / max(w, 1.0))))
    output_to_page = np.array([[w / out_width, 0.0, x], [0.0, h / out_height, y], [0.0, 0.0, 1.0]], dtype=np.float64)
    return cv2.warpPerspective(
        original,
        np.asarray(page_to_original, dtype=np.float64) @ output_to_page,
        (out_width, out_height),
        flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255) if original.ndim == 3 else 255,
    )


def full_page_image(
    original: np.ndarray,
    page_to_original: np.ndarray,
    page_dimensions: Sequence[int],
    margin: float,
) -> Tuple[np.ndarray, list]:
    """The whole scan in page coordinates, around the marker frame.

    Returns (image, [x, y, w, h]): the page-px rectangle the image covers (one
    image px per page px) is the scan's extent clipped to the frame grown by
    ``margin`` of the page size on every side. ``x``/``y`` are whole pixels, so
    image[y0 - y, x0 - x] is exactly the pixel aligned_page_image(...)[y0, x0]
    renders for the frame (same sampling); outside the scan it is white.
    """
    page_width, page_height = int(page_dimensions[0]), int(page_dimensions[1])
    height, width = original.shape[:2]
    inverse = invert(page_to_original)
    if inverse is None:
        raise ValueError("Degenerate page transform")
    corners = map_points(inverse, [[0, 0], [width, 0], [width, height], [0, height]])
    mx, my = margin * page_width, margin * page_height
    x0 = int(np.floor(max(-mx, float(corners[:, 0].min()))))
    y0 = int(np.floor(max(-my, float(corners[:, 1].min()))))
    x1 = int(np.ceil(min(page_width + mx, float(corners[:, 0].max()))))
    y1 = int(np.ceil(min(page_height + my, float(corners[:, 1].max()))))
    # Never smaller than the frame itself.
    x0, y0 = min(x0, 0), min(y0, 0)
    x1, y1 = max(x1, page_width), max(y1, page_height)
    output_to_page = np.array([[1.0, 0.0, float(x0)], [0.0, 1.0, float(y0)], [0.0, 0.0, 1.0]], dtype=np.float64)
    image = cv2.warpPerspective(
        original,
        np.asarray(page_to_original, dtype=np.float64) @ output_to_page,
        (x1 - x0, y1 - y0),
        flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255) if original.ndim == 3 else 255,
    )
    return image, [x0, y0, x1 - x0, y1 - y0]


def matrix_to_list(matrix: Optional[np.ndarray], digits: Optional[int] = 9) -> Optional[list]:
    """``digits=None`` keeps every float exactly (JSON round-trips it), so boxes cut
    with the saved matrix are the very boxes cut with the original."""
    if matrix is None:
        return None
    if digits is None:
        return [float(value) for value in np.asarray(matrix).reshape(-1)]
    return [round(float(value), digits) for value in np.asarray(matrix).reshape(-1)]


def matrix_from_list(values: Optional[Sequence[float]]) -> Optional[np.ndarray]:
    if not values or len(values) != 9:
        return None
    return np.asarray(values, dtype=np.float64).reshape(3, 3)
