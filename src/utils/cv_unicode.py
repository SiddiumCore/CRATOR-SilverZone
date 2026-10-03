"""Unicode-safe ``cv2.imread`` / ``cv2.imwrite`` on Windows.

OpenCV opens files through the narrow (ANSI code page) Windows API, so a path
containing characters outside that code page (Hindi, Cyrillic, CJK folder or
user names) fails silently: ``imread`` returns ``None`` and ``imwrite`` returns
``False``. ``install()`` replaces both functions process-wide with versions
that read/write through NumPy buffers for such paths. ASCII paths keep the
native fast path, so batch speed is unchanged.
"""

from __future__ import annotations

import os

import cv2
import numpy as np

_native_imread = cv2.imread
_native_imwrite = cv2.imwrite


def _native_ok(path: str) -> bool:
    return os.name != "nt" or path.isascii()


def imread(filename, flags=cv2.IMREAD_COLOR):
    path = os.fspath(filename)
    if _native_ok(path):
        return _native_imread(path, flags)
    try:
        data = np.fromfile(path, dtype=np.uint8)
    except OSError:
        return None
    if data.size == 0:
        return None
    return cv2.imdecode(data, flags)


def imwrite(filename, img, params=None):
    path = os.fspath(filename)
    if _native_ok(path):
        return _native_imwrite(path, img) if params is None else _native_imwrite(path, img, params)
    extension = os.path.splitext(path)[1] or ".png"
    ok, encoded = cv2.imencode(extension, img, [] if params is None else list(params))
    if not ok:
        return False
    try:
        encoded.tofile(path)
    except OSError:
        return False
    return True


def install() -> None:
    """Patch cv2 once per process (idempotent)."""
    if getattr(cv2.imread, "_crator_unicode", False):
        return
    imread._crator_unicode = True  # type: ignore[attr-defined]
    cv2.imread = imread
    cv2.imwrite = imwrite
