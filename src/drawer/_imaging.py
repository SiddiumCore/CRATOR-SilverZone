"""Small image helpers shared by the drawer vision modules."""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

import cv2
import numpy as np


class DrawerError(ValueError):
    """A user-correctable problem reported by the drawer vision backend."""


def to_gray(image: np.ndarray) -> np.ndarray:
    """Return a uint8 single-channel image (BGR, BGRA or gray input)."""
    if image is None or not isinstance(image, np.ndarray) or image.size == 0:
        raise DrawerError("Empty image")
    if image.dtype != np.uint8:
        image = to_uint8(image)
    if image.ndim == 2:
        return image
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2GRAY)
    if image.shape[2] == 1:
        return image[:, :, 0]
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def to_bgr(image: np.ndarray) -> np.ndarray:
    if image.dtype != np.uint8:
        image = to_uint8(image)
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        return cv2.cvtColor(image, cv2.COLOR_BGRA2BGR)
    if image.shape[2] == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2BGR)
    return image


def to_uint8(image: np.ndarray) -> np.ndarray:
    """Scale any numeric image into uint8 (16-bit, float, ...)."""
    array = np.asarray(image)
    if array.dtype == np.uint8:
        return array
    if array.dtype == bool:
        return array.astype(np.uint8) * 255
    data = array.astype(np.float64)
    finite = np.isfinite(data)
    if not finite.all():
        data = np.where(finite, data, 0.0)
    if np.issubdtype(array.dtype, np.integer):
        top = float(data.max()) if data.size else 0.0
        if top <= 255:
            return data.astype(np.uint8)
        # 16-bit containers often hold 10/12-bit sensor data.
        for bits in (10, 12, 14, 16):
            if top < 2 ** bits:
                return np.clip(data * (255.0 / (2 ** bits - 1)), 0, 255).astype(np.uint8)
        return np.clip(data / top * 255.0, 0, 255).astype(np.uint8)
    low, high = float(data.min()), float(data.max())
    if 0.0 <= low and high <= 1.0:
        return np.clip(data * 255.0 + 0.5, 0, 255).astype(np.uint8)
    if high - low < 1e-9:
        return np.zeros(data.shape, np.uint8)
    return np.clip((data - low) / (high - low) * 255.0, 0, 255).astype(np.uint8)


def ink_lightness(image: np.ndarray) -> np.ndarray:
    """Lightness where any printed ink (black OR coloured) is dark.

    The darkest colour channel keeps pink/red/blue print dark even though it is
    light in a luminance conversion (pink rings are ~150-200 in gray but ~100 in
    the green channel).
    """
    if image.ndim == 2:
        return image if image.dtype == np.uint8 else to_uint8(image)
    if image.dtype != np.uint8:
        image = to_uint8(image)
    if image.shape[2] == 1:
        return image[:, :, 0]
    blue, green, red = cv2.split(image[:, :, :3] if image.shape[2] == 4 else image)
    return cv2.min(cv2.min(blue, green), red)


def odd(value: float, minimum: int = 3) -> int:
    value = max(int(round(value)), minimum)
    return value if value % 2 == 1 else value + 1


def normalize_background_u8(lightness: np.ndarray, kernel: int) -> np.ndarray:
    """uint8 variant of :func:`normalize_background` (faster, same scale)."""
    height, width = lightness.shape[:2]
    factor = max(1, int(kernel) // 12)
    if factor > 1 and min(height, width) // factor >= 8:
        small = cv2.resize(lightness, (max(1, width // factor), max(1, height // factor)), interpolation=cv2.INTER_AREA)
    else:
        factor = 1
        small = lightness
    k_small = odd(kernel / factor)
    background = cv2.dilate(small, cv2.getStructuringElement(cv2.MORPH_RECT, (k_small, k_small)))
    background = cv2.blur(background, (k_small, k_small))
    if factor > 1:
        background = cv2.resize(background, (width, height), interpolation=cv2.INTER_LINEAR)
    background = np.maximum(background, 16)
    normalized = cv2.divide(lightness, background, scale=255.0)
    return _equalize_paper(normalized)


def _equalize_paper(normalized: np.ndarray, tile: int = 96) -> np.ndarray:
    """Second pass: bring the local paper level to ~255 everywhere.

    The max-filter background is biased by bright speckles, leaving paper at
    245-252 in places; a robust local paper estimate (85th percentile of
    ~tile-sized blocks of a 4x downscaled copy, where thin print vanishes) is
    divided out, with the correction limited to 20%.
    """
    height, width = normalized.shape[:2]
    factor = 4
    if min(height, width) < 4 * factor:
        return normalized
    small = cv2.resize(normalized, (max(1, width // factor), max(1, height // factor)), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape
    t = max(4, tile // factor)
    ny, nx = max(1, sh // t), max(1, sw // t)
    cropped = small[: ny * t, : nx * t] if sh >= t and sw >= t else small
    if sh >= t and sw >= t:
        blocks = cropped.reshape(ny, t, nx, t).transpose(0, 2, 1, 3).reshape(ny, nx, t * t)
        level = np.percentile(blocks, 85, axis=2).astype(np.float32)
    else:
        level = np.full((1, 1), float(np.percentile(small, 85)), np.float32)
    level = np.clip(level, 204.0, 255.0)
    paper = cv2.resize(level, (width, height), interpolation=cv2.INTER_LINEAR)
    return cv2.divide(normalized.astype(np.float32), paper, scale=255.0).clip(0, 255).astype(np.uint8)


def normalize_background(lightness: np.ndarray, kernel: int) -> np.ndarray:
    """Flatten illumination: divide by a max-filter estimate of the paper.

    ``kernel`` must exceed the largest dark object that should stay dark (a
    filled bubble). Works on a downscaled copy so large kernels stay cheap.
    Returns float32 in 0..255 where paper is ~255.
    """
    height, width = lightness.shape[:2]
    factor = max(1, int(kernel) // 12)
    if factor > 1 and min(height, width) // factor >= 8:
        small = cv2.resize(
            lightness,
            (max(1, width // factor), max(1, height // factor)),
            interpolation=cv2.INTER_AREA,
        )
    else:
        factor = 1
        small = lightness
    k_small = odd(kernel / factor)
    element = cv2.getStructuringElement(cv2.MORPH_RECT, (k_small, k_small))
    background = cv2.dilate(small, element)
    background = cv2.blur(background, (k_small, k_small))
    if factor > 1:
        background = cv2.resize(background, (width, height), interpolation=cv2.INTER_LINEAR)
    background = np.maximum(background.astype(np.float32), 16.0)
    normalized = lightness.astype(np.float32) * (255.0 / background)
    return np.minimum(normalized, 255.0)


def clamp_rect(rect: Sequence[float], width: int, height: int) -> Tuple[int, int, int, int]:
    """Clamp [x, y, w, h] to the image; returns integer (x0, y0, x1, y1)."""
    x, y, w, h = (float(value) for value in rect)
    if w < 0:
        x, w = x + w, -w
    if h < 0:
        y, h = y + h, -h
    x0 = int(np.floor(max(0.0, min(x, width))))
    y0 = int(np.floor(max(0.0, min(y, height))))
    x1 = int(np.ceil(max(0.0, min(x + w, width))))
    y1 = int(np.ceil(max(0.0, min(y + h, height))))
    return x0, y0, x1, y1


def parse_rect(rect: Optional[Sequence[float]]) -> Optional[Tuple[float, float, float, float]]:
    if rect is None:
        return None
    if isinstance(rect, dict):
        rect = [rect.get("x", 0), rect.get("y", 0), rect.get("w", rect.get("width", 0)), rect.get("h", rect.get("height", 0))]
    if len(rect) != 4:
        raise DrawerError("Rectangle must be [x, y, w, h]")
    x, y, w, h = (float(value) for value in rect)
    if not all(np.isfinite([x, y, w, h])):
        raise DrawerError("Rectangle must contain finite numbers")
    if w < 0:
        x, w = x + w, -w
    if h < 0:
        y, h = y + h, -h
    return x, y, w, h
