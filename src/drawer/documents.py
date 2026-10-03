"""Load uploaded answer-sheet documents (images, multi-page TIFF, PDF).

``load_document(data, filename)`` returns one dict per page::

    {"image": BGR uint8 ndarray, "index": 0-based page number,
     "dpi": float or None, "width": int, "height": int, "pages": total pages}

Handles EXIF orientation, alpha (composited on white), CMYK, palette, 16-bit
and float images, grayscale, multi-frame TIFF/WebP and PDF (rendered with
pypdfium2 at 200 dpi). Rejects files over 80 MB and pages over 80 megapixels.
"""

from __future__ import annotations

import io
import os
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from src.drawer._imaging import DrawerError, normalize_background_u8, to_gray, to_uint8

MAX_BYTES = 80 * 1024 * 1024
MAX_PIXELS = 80_000_000
PDF_DPI = 200
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff", ".jfif", ".gif"}


class DocumentError(DrawerError):
    """The uploaded file cannot be used (type, size, corruption)."""


def _sniff(data: bytes, filename: str) -> str:
    head = data[:16]
    if head.startswith(b"%PDF"):
        return "pdf"
    ext = os.path.splitext(str(filename or ""))[1].lower()
    if ext == ".pdf":
        # Some PDFs have leading garbage before %PDF.
        if b"%PDF" in data[:1024]:
            return "pdf"
        raise DocumentError("The file is named .pdf but is not a valid PDF")
    return "image"


def _check_pixels(width: int, height: int, what: str = "Page") -> None:
    if width <= 0 or height <= 0:
        raise DocumentError(f"{what} has no pixels")
    if width * height > MAX_PIXELS:
        raise DocumentError(
            f"{what} is {width} x {height} px ({width * height / 1e6:.0f} megapixels); "
            f"the limit is {MAX_PIXELS / 1e6:.0f} megapixels. Scan at a lower resolution (200-300 dpi)."
        )


def _pil_frame_to_bgr(frame: Any) -> np.ndarray:
    """Convert one Pillow frame (any mode) to BGR uint8."""
    from PIL import Image

    mode = frame.mode
    if mode in ("RGBA", "LA", "PA") or (mode == "P" and "transparency" in frame.info):
        rgba = frame.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        background.alpha_composite(rgba)
        rgb = np.asarray(background.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    if mode == "1":
        gray = np.asarray(frame.convert("L"))
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if mode in ("I;16", "I;16B", "I;16L", "I;16N", "I", "F"):
        array = np.asarray(frame)
        gray = to_uint8(array)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    if mode == "L":
        return cv2.cvtColor(np.asarray(frame), cv2.COLOR_GRAY2BGR)
    if mode == "RGB":
        return cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR)
    # CMYK, YCbCr, LAB, HSV, P, ...
    rgb = np.asarray(frame.convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def _dpi_of(info: Dict[str, Any]) -> Optional[float]:
    dpi = info.get("dpi")
    try:
        if isinstance(dpi, (tuple, list)) and dpi:
            value = float(dpi[0])
        elif dpi is not None:
            value = float(dpi)
        else:
            return None
    except (TypeError, ValueError):
        return None
    if not np.isfinite(value) or value < 20 or value > 5000:
        return None
    return round(value, 2)


def _load_image_pil(data: bytes, max_pages: int) -> List[Dict[str, Any]]:
    from PIL import Image, ImageOps, ImageSequence

    previous = Image.MAX_IMAGE_PIXELS
    # Our own (lower) limit is enforced below before decoding pixel data;
    # disable Pillow's bomb warning so large but legal scans load quietly.
    Image.MAX_IMAGE_PIXELS = None
    try:
        image = Image.open(io.BytesIO(data))
        _check_pixels(*image.size)
        total = int(getattr(image, "n_frames", 1) or 1)
        pages: List[Dict[str, Any]] = []
        for index, frame in enumerate(ImageSequence.Iterator(image)):
            if index >= max_pages:
                break
            _check_pixels(*frame.size, what=f"Page {index + 1}")
            frame.load()
            info = dict(frame.info)
            try:
                frame = ImageOps.exif_transpose(frame)
            except Exception:
                pass
            bgr = _pil_frame_to_bgr(frame)
            pages.append({"image": np.ascontiguousarray(bgr), "index": index, "dpi": _dpi_of(info), "pages": total})
        return pages
    finally:
        Image.MAX_IMAGE_PIXELS = previous


def _load_image_cv(data: bytes, max_pages: int) -> List[Dict[str, Any]]:
    buffer = np.frombuffer(data, dtype=np.uint8)
    ok, frames = cv2.imdecodemulti(buffer, cv2.IMREAD_UNCHANGED)
    if not ok or not frames:
        single = cv2.imdecode(buffer, cv2.IMREAD_UNCHANGED)
        if single is None:
            return []
        frames = [single]
    pages = []
    for index, frame in enumerate(frames[:max_pages]):
        _check_pixels(frame.shape[1], frame.shape[0], what=f"Page {index + 1}")
        frame = to_uint8(frame)
        if frame.ndim == 2:
            bgr = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
        elif frame.shape[2] == 4:
            alpha = frame[:, :, 3:4].astype(np.float32) / 255.0
            bgr = (frame[:, :, :3].astype(np.float32) * alpha + 255.0 * (1 - alpha)).astype(np.uint8)
        else:
            bgr = frame[:, :, :3]
        pages.append({"image": np.ascontiguousarray(bgr), "index": index, "dpi": None, "pages": len(frames)})
    return pages


def _load_pdf(data: bytes, max_pages: int) -> List[Dict[str, Any]]:
    from src.utils.pdfium_lock import PDFIUM_LOCK

    with PDFIUM_LOCK:  # PDFium is not thread-safe
        return _load_pdf_locked(data, max_pages)


def _load_pdf_locked(data: bytes, max_pages: int) -> List[Dict[str, Any]]:
    try:
        import pypdfium2 as pdfium
    except Exception as exc:  # pragma: no cover
        raise DocumentError("PDF support is not installed (pypdfium2)") from exc
    try:
        pdf = pdfium.PdfDocument(data)
    except Exception as exc:
        message = str(exc).lower()
        if "password" in message:
            raise DocumentError("The PDF is password protected") from exc
        raise DocumentError("The PDF could not be opened (damaged or not a PDF)") from exc
    pages: List[Dict[str, Any]] = []
    try:
        total = len(pdf)
        if total == 0:
            raise DocumentError("The PDF has no pages")
        for index in range(min(total, max_pages)):
            page = pdf[index]
            try:
                width_pt, height_pt = page.get_size()
                dpi = float(PDF_DPI)
                width_px = width_pt / 72.0 * dpi
                height_px = height_pt / 72.0 * dpi
                if width_px * height_px > MAX_PIXELS:
                    # Oversized page (posters, A0): render at the largest dpi
                    # that fits the pixel limit instead of refusing it.
                    dpi = dpi * (MAX_PIXELS / (width_px * height_px)) ** 0.5 * 0.999
                bitmap = page.render(scale=dpi / 72.0, fill_color=(255, 255, 255, 255))
                pil = bitmap.to_pil()
                bgr = _pil_frame_to_bgr(pil)
                pages.append({"image": np.ascontiguousarray(bgr), "index": index, "dpi": round(dpi, 2), "pages": total})
            finally:
                page.close()
    finally:
        pdf.close()
    return pages


def looks_sideways(image: np.ndarray) -> bool:
    """True for a landscape page whose text runs up or down: a portrait sheet
    scanned turned by 90 degrees.

    Letters of a text line sit side by side (similar height, gaps smaller than
    half a letter); on a turned page they sit on top of each other. Only a
    clear majority of stacked neighbours counts, so landscape sheets, bubble
    grids and tables do not trigger it.
    """
    height, width = image.shape[:2]
    if width <= 1.1 * height:
        return False
    gray = to_gray(image)
    scale = 1200.0 / max(height, width)
    small = cv2.resize(gray, (max(1, int(round(width * scale))), max(1, int(round(height * scale)))), interpolation=cv2.INTER_AREA)
    ink = (normalize_background_u8(small, 31) < 150).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    x, y, w, h, area = (stats[1:, i].astype(np.float32) for i in range(5))
    letters = (np.maximum(w, h) >= 5) & (np.maximum(w, h) <= 30) & (area >= 8)
    x, y, w, h = x[letters], y[letters], w[letters], h[letters]
    if len(x) > 3000:
        pick = np.random.default_rng(0).choice(len(x), 3000, replace=False)
        x, y, w, h = x[pick], y[pick], w[pick], h[pick]
    x1, y1 = x + w, y + h

    def neighbours(part: slice, across0, across1, along0, along1, size) -> int:
        """Pairs that overlap across the line and nearly touch along it."""
        overlap = np.minimum(across1[part, None], across1[None, :]) - np.maximum(across0[part, None], across0[None, :])
        gap = np.maximum(along0[part, None], along0[None, :]) - np.minimum(along1[part, None], along1[None, :])
        low = np.minimum(size[part, None], size[None, :])
        high = np.maximum(size[part, None], size[None, :])
        return int(np.sum((overlap >= 0.7 * low) & (gap >= 0) & (gap <= 0.45 * high) & (low >= 0.6 * high)))

    side_by_side = stacked = 0
    for start in range(0, len(x), 400):  # chunks keep the pair matrices small
        part = slice(start, start + 400)
        side_by_side += neighbours(part, y, y1, x, x1, h)
        stacked += neighbours(part, x, x1, y, y1, w)
    # Every pair is counted twice (a->b and b->a).
    return stacked >= 80 and stacked >= 2 * side_by_side


def load_document(data: bytes, filename: str = "", max_pages: int = 20) -> List[Dict[str, Any]]:
    """Decode an uploaded file into BGR page images.

    Raises DocumentError with a user-facing message for unsupported, damaged,
    empty or oversized files.
    """
    if data is None:
        raise DocumentError("No file data")
    if isinstance(data, (bytearray, memoryview)):
        data = bytes(data)
    if not isinstance(data, bytes):
        raise DocumentError("File data must be bytes")
    if len(data) == 0:
        raise DocumentError("The file is empty")
    if len(data) > MAX_BYTES:
        raise DocumentError(
            f"The file is {len(data) / 1048576:.1f} MB; the limit is {MAX_BYTES // 1048576} MB"
        )
    max_pages = max(1, int(max_pages))
    kind = _sniff(data, filename)
    if kind == "pdf":
        pages = _load_pdf(data, max_pages)
    else:
        pages = []
        pil_error: Optional[Exception] = None
        try:
            pages = _load_image_pil(data, max_pages)
        except DocumentError:
            raise
        except Exception as exc:  # Pillow could not decode: try OpenCV
            pil_error = exc
        if not pages:
            pages = _load_image_cv(data, max_pages)
        if not pages:
            ext = os.path.splitext(str(filename or ""))[1].lower()
            hint = "" if not ext or ext in IMAGE_EXTENSIONS else f" ('{ext}' is not a supported type)"
            raise DocumentError(
                "The file could not be read as an image or PDF" + hint
                + ". Supported: JPG, PNG, BMP, WEBP, TIFF, PDF."
            ) from pil_error
    for page in pages:
        page["height"], page["width"] = (int(v) for v in page["image"].shape[:2])
    return pages
