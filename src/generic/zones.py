"""Barcode / QR decoding for user-drawn zones.

Zones are cut from the original scan (see ``geometry.warp_page_rect``), so the
decoder sees a small, sharp crop instead of the whole page. zxing-cpp is the
reader (fast, releases the GIL, every common 1D/2D symbology). pyzbar is used
only if zxing-cpp cannot be imported.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional, Sequence

import cv2
import numpy as np

from src.generic.geometry import padded_rect, warp_page_rect

try:  # pragma: no cover - import guard exercised by packaging tests
    import zxingcpp

    _ZXING_AVAILABLE = True
except Exception:  # pragma: no cover
    zxingcpp = None  # type: ignore[assignment]
    _ZXING_AVAILABLE = False

_PYZBAR_LOCK = threading.Lock()
_PYZBAR_DECODE = None
_PYZBAR_LOADED = False


def _pyzbar_decode():
    global _PYZBAR_DECODE, _PYZBAR_LOADED
    if not _PYZBAR_LOADED:
        _PYZBAR_LOADED = True
        try:
            import barcode_utils  # noqa: F401  (configures the macOS zbar lookup)
            from pyzbar.pyzbar import decode

            _PYZBAR_DECODE = decode
        except Exception:
            _PYZBAR_DECODE = None
    return _PYZBAR_DECODE


# Explicit format lists. zxing-cpp's family groups (Code39, AllLinear,
# AllReadable) also try pharmacy re-interpretations: a plain Code 39 "001F04"
# decodes as Code 32 "A000046084". Never use those groups for "any".
_LINEAR = ("Code39Std", "Code128", "Code93", "Codabar", "EAN13", "EAN8", "UPCA", "UPCE", "ITF")
_MATRIX = ("QRCode", "MicroQRCode", "DataMatrix", "PDF417", "Aztec")
SYMBOLOGIES = {
    "any": _LINEAR + _MATRIX,
    "linear": _LINEAR,
    "code128": ("Code128",),
    "code39": ("Code39Std",),
    "code39ext": ("Code39Ext",),
    "code93": ("Code93",),
    "codabar": ("Codabar",),
    "ean13": ("EAN13",),
    "ean8": ("EAN8",),
    "upca": ("UPCA",),
    "upce": ("UPCE",),
    "itf": ("ITF",),
    "datamatrix": ("DataMatrix",),
    "pdf417": ("PDF417",),
    "aztec": ("Aztec",),
}
QR_FORMATS = ("QRCode", "MicroQRCode", "RMQRCode")
SYMBOLOGY_LABELS = {
    "any": "Any common barcode",
    "linear": "Any 1D barcode",
    "code128": "Code 128",
    "code39": "Code 39",
    "code39ext": "Code 39 Extended",
    "code93": "Code 93",
    "codabar": "Codabar",
    "ean13": "EAN-13",
    "ean8": "EAN-8",
    "upca": "UPC-A",
    "upce": "UPC-E",
    "itf": "Interleaved 2 of 5",
    "datamatrix": "Data Matrix",
    "pdf417": "PDF417",
    "aztec": "Aztec",
}


_FORMAT_CACHE: Dict[Any, Any] = {}


def _formats_for(zone: Dict[str, Any]):
    if not _ZXING_AVAILABLE:
        return None
    key = "qr" if zone["kind"] == "qr" else str(zone.get("symbology") or "any").lower()
    if key not in _FORMAT_CACHE:
        _FORMAT_CACHE[key] = _build_formats(QR_FORMATS if key == "qr" else SYMBOLOGIES.get(key, SYMBOLOGIES["any"]))
    return _FORMAT_CACHE[key]


def _build_formats(names):
    formats = []
    for name in names:
        value = getattr(zxingcpp, name, None)
        if value is None:
            value = getattr(zxingcpp.BarcodeFormat, name, None)
        if value is None:
            continue
        formats.append(value)
    if not formats:
        return None
    try:
        zxingcpp.read_barcodes(np.zeros((8, 8), dtype=np.uint8), formats=tuple(formats))
        return tuple(formats)
    except TypeError:  # older zxing-cpp: combine with |
        combined = formats[0]
        for value in formats[1:]:
            combined = combined | value
        return combined


def _zxing_read(crop: np.ndarray, formats, binarizer: Optional[str] = None) -> List[Dict[str, str]]:
    if not _ZXING_AVAILABLE:
        return []
    kwargs: Dict[str, Any] = {"try_rotate": True, "try_downscale": True}
    if formats is not None:
        kwargs["formats"] = formats
    if binarizer:
        kwargs["binarizer"] = getattr(zxingcpp.Binarizer, binarizer)
    try:
        results = zxingcpp.read_barcodes(crop, **kwargs)
    except Exception:
        return []
    decoded = []
    for result in results:
        text = str(getattr(result, "text", "") or "").strip()
        if not text:
            continue
        decoded.append({"text": text, "format": str(getattr(result, "format", "")).split(".")[-1]})
    return decoded


_PYZBAR_SYMBOLS = {
    "code128": {"CODE128"},
    "code39": {"CODE39"},
    "code39ext": {"CODE39"},
    "code93": {"CODE93"},
    "codabar": {"CODABAR"},
    "ean13": {"EAN13"},
    "ean8": {"EAN8"},
    "upca": {"UPCA"},
    "upce": {"UPCE"},
    "itf": {"I25"},
    "pdf417": {"PDF417"},
}


def _pyzbar_read(crop: np.ndarray, zone: Dict[str, Any]) -> List[Dict[str, str]]:
    decode = _pyzbar_decode()
    if decode is None:
        return []
    with _PYZBAR_LOCK:
        try:
            results = decode(np.ascontiguousarray(crop))
        except Exception:
            return []
    if zone["kind"] == "qr":
        allowed = {"QRCODE"}
    else:
        symbology = str(zone.get("symbology") or "any").lower()
        allowed = _PYZBAR_SYMBOLS.get(symbology)
    decoded = []
    for result in results:
        kind = str(getattr(result, "type", ""))
        if kind == "DATABAR" or kind == "DATABAR_EXP":
            continue
        if allowed is not None and kind not in allowed:
            continue
        text = result.data.decode("utf-8", errors="replace").strip()
        if text:
            decoded.append({"text": text, "format": kind})
    return decoded


def _has_ink(crop: np.ndarray) -> bool:
    """Cheap emptiness test: a printed code always has a lot of dark pixels."""
    if crop.size == 0:
        return False
    sample = crop[:: max(1, crop.shape[0] // 64), :: max(1, crop.shape[1] // 128)]
    # Relative to the local paper tone, so faint grey or coloured prints count.
    background = float(np.median(sample))
    return float(np.mean(sample < background - 45)) >= 0.02


def decode_zone_crop(crop: np.ndarray, zone: Dict[str, Any]) -> Dict[str, Any]:
    """Decode one zone crop; returns {"v", "fmt", "ok"}.

    zxing-cpp with explicit formats, then one retry on a 2x cubic upscale
    (recovers most soft/small codes) and, for 2D symbols, a global-histogram
    binarizer pass. Measured: pyzbar recovers nothing zxing-cpp misses, so it
    is not used here (it also serialises behind a lock).
    """
    if crop.ndim == 3:
        crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    if not _has_ink(crop):
        return {"v": "", "fmt": "", "ok": False}
    formats = _formats_for(zone)
    found = _zxing_read(crop, formats)
    height, width = crop.shape[:2]
    if not found and max(height, width) < 1000:
        upscaled = cv2.resize(crop, (width * 2, height * 2), interpolation=cv2.INTER_CUBIC)
        found = _zxing_read(upscaled, formats)
    if not found and (zone["kind"] == "qr" or str(zone.get("symbology") or "any") in ("any", "datamatrix", "pdf417", "aztec")):
        found = _zxing_read(crop, formats, binarizer="GlobalHistogram")
    if not found and not _ZXING_AVAILABLE:
        found = _pyzbar_read(crop, zone)
    if not found:
        return {"v": "", "fmt": "", "ok": False}
    texts = []
    for item in found:
        if item["text"] not in texts:
            texts.append(item["text"])
    return {"v": " | ".join(texts), "fmt": found[0]["format"], "ok": True}


def read_code_zone(
    original: np.ndarray,
    page_to_original: np.ndarray,
    zone: Dict[str, Any],
    page_dimensions: Sequence[int],
) -> Dict[str, Any]:
    rect = padded_rect(zone["rect"], page_dimensions, pad_fraction=0.08, pad_min=6.0)
    crop = warp_page_rect(original, page_to_original, rect, max_side=1800)
    return decode_zone_crop(crop, zone)


def crop_zone(
    original: np.ndarray,
    page_to_original: np.ndarray,
    zone: Dict[str, Any],
    page_dimensions: Sequence[int],
    pad: float = 0.0,
    max_side: int = 1600,
) -> np.ndarray:
    rect = padded_rect(zone["rect"], page_dimensions, pad_fraction=pad)
    return warp_page_rect(original, page_to_original, rect, max_side=max_side)


def zxing_available() -> bool:
    return _ZXING_AVAILABLE
