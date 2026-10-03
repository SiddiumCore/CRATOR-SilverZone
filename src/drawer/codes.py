"""Barcode / QR discovery and zone snapping for the drawer.

zxing-cpp is always called with EXPLICIT format lists. Its family groups
(Code39, AllLinear, AllReadable) also try pharmacy re-interpretations, e.g. a
plain Code 39 "001F04" decodes as Code 32 "A000046084"; results reported in
such formats are discarded as a second line of defence.
"""

from __future__ import annotations

import math
import secrets
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.drawer._imaging import DrawerError, clamp_rect, ink_lightness, normalize_background, odd, parse_rect, to_gray

try:  # pragma: no cover - import guard
    import zxingcpp

    _ZXING = True
except Exception:  # pragma: no cover
    zxingcpp = None  # type: ignore[assignment]
    _ZXING = False

LINEAR = ("Code39Std", "Code128", "Code93", "Codabar", "EAN13", "EAN8", "UPCA", "UPCE", "ITF")
MATRIX = ("QRCode", "MicroQRCode", "DataMatrix", "PDF417", "Aztec")
QR_NAMES = ("QRCode", "MicroQRCode", "RMQRCode")
SYMBOLOGY_FORMATS = {
    "any": LINEAR + MATRIX,
    "linear": LINEAR,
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
# Result format name -> CRATOR zone symbology.
SYMBOLOGY_OF = {
    "Code39": "code39", "Code39Std": "code39", "Code39Ext": "code39ext", "Code128": "code128",
    "Code93": "code93", "Codabar": "codabar", "EAN13": "ean13", "EAN8": "ean8", "UPCA": "upca",
    "UPCE": "upce", "ITF": "itf", "DataMatrix": "datamatrix", "PDF417": "pdf417", "Aztec": "aztec",
    "QRCode": "qr", "MicroQRCode": "qr", "RMQRCode": "qr",
}
_REJECTED_FORMATS = {"Code32", "PZN"}
ZONE_KINDS = ("barcode", "qr", "icr", "handwriting", "image")


def zxing_available() -> bool:
    return _ZXING


def _formats(names: Sequence[str]):
    values = []
    for name in names:
        value = getattr(zxingcpp.BarcodeFormat, name, None)
        if value is not None:
            values.append(value)
    return tuple(values)


def _format_name(result: Any) -> str:
    fmt = getattr(result, "format", None)
    name = getattr(fmt, "name", None)
    if name:
        return str(name)
    return str(fmt).split(".")[-1].replace(" ", "")


def read_codes(gray: np.ndarray, names: Sequence[str], try_rotate: bool = True,
               try_downscale: bool = True) -> List[Dict[str, Any]]:
    """Decode with explicit formats; returns [{"text","format","quad"}] (quad: 4x2 float)."""
    if not _ZXING or gray is None or gray.size == 0:
        return []
    kwargs = {"formats": _formats(names), "try_rotate": try_rotate, "try_downscale": try_downscale}
    try:
        results = zxingcpp.read_barcodes(np.ascontiguousarray(gray), **kwargs)
    except TypeError:  # older bindings without tuple formats
        fmt = None
        for value in _formats(names):
            fmt = value if fmt is None else fmt | value
        kwargs["formats"] = fmt
        try:
            results = zxingcpp.read_barcodes(np.ascontiguousarray(gray), **kwargs)
        except Exception:
            return []
    except Exception:
        return []
    found = []
    for result in results:
        text = str(getattr(result, "text", "") or "").strip()
        name = _format_name(result)
        if not text or name in _REJECTED_FORMATS or getattr(result, "valid", True) is False:
            continue
        pos = result.position
        quad = np.array(
            [[pos.top_left.x, pos.top_left.y], [pos.top_right.x, pos.top_right.y],
             [pos.bottom_right.x, pos.bottom_right.y], [pos.bottom_left.x, pos.bottom_left.y]],
            dtype=np.float64,
        )
        found.append({"text": text, "format": name, "quad": quad})
    return found


def _symbol_extent(gray: np.ndarray, quad: np.ndarray, linear: bool) -> np.ndarray:
    """Grow a (possibly line-thin) zxing quad to the full printed symbol."""
    x0, y0 = quad.min(axis=0)
    x1, y1 = quad.max(axis=0)
    if not linear:
        return np.array([x0, y0, x1, y1])
    height, width = gray.shape[:2]
    # Bars: strong horizontal gradient, weak vertical gradient.
    bar_h = max(y1 - y0, 4.0)
    ya = int(max(0, y0 - 2.5 * max(bar_h, 0.25 * (x1 - x0))))
    yb = int(min(height, y1 + 2.5 * max(bar_h, 0.25 * (x1 - x0))))
    xa, xb = int(max(0, x0)), int(min(width, x1 + 1))
    if xb - xa < 8 or yb - ya < 4:
        return np.array([x0, y0, x1, y1])
    roi = gray[ya:yb, xa:xb].astype(np.float32)
    gx = np.abs(cv2.Sobel(roi, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(roi, cv2.CV_32F, 0, 1, ksize=3))
    rows = (gx - gy).mean(axis=1)
    ref_lo = int(max(0, y0 - ya))
    ref_hi = int(min(len(rows), y1 - ya + 1))
    if ref_hi <= ref_lo:
        return np.array([x0, y0, x1, y1])
    ref = float(np.median(rows[ref_lo:ref_hi]))
    if ref <= 0:
        return np.array([x0, y0, x1, y1])
    top = ref_lo
    while top > 0 and rows[top - 1] > 0.35 * ref:
        top -= 1
    bottom = ref_hi - 1
    while bottom < len(rows) - 1 and rows[bottom + 1] > 0.35 * ref:
        bottom += 1
    return np.array([x0, ya + top, x1, ya + bottom + 1])


def _pad_symbol(box: np.ndarray, linear: bool, width: int, height: int) -> List[int]:
    x0, y0, x1, y1 = (float(v) for v in box)
    w, h = x1 - x0, y1 - y0
    pad_x = max(6.0, 0.06 * w) if linear else max(4.0, 0.08 * w)
    pad_y = max(4.0, 0.08 * h)
    rx0 = max(0.0, x0 - pad_x)
    ry0 = max(0.0, y0 - pad_y)
    rx1 = min(float(width), x1 + pad_x)
    ry1 = min(float(height), y1 + pad_y)
    return [int(math.floor(rx0)), int(math.floor(ry0)), int(math.ceil(rx1 - math.floor(rx0))), int(math.ceil(ry1 - math.floor(ry0)))]


def _reading_order(rects: List[List[int]]) -> List[int]:
    """Top-to-bottom rows of zones (vertical overlap), left-to-right inside a row."""
    order = sorted(range(len(rects)), key=lambda i: rects[i][1])
    rows: List[List[int]] = []
    for i in order:
        x, y, w, h = rects[i]
        for row in rows:
            ry0 = min(rects[j][1] for j in row)
            ry1 = max(rects[j][1] + rects[j][3] for j in row)
            overlap = min(y + h, ry1) - max(y, ry0)
            if overlap > 0.5 * min(h, ry1 - ry0):
                row.append(i)
                break
        else:
            rows.append([i])
    result: List[int] = []
    for row in rows:
        result.extend(sorted(row, key=lambda i: rects[i][0]))
    return result


def find_codes(image: np.ndarray) -> List[Dict[str, Any]]:
    """Every barcode / QR code on the page as CRATOR zones (reading order)."""
    gray = to_gray(image)
    height, width = gray.shape[:2]
    # Codes on an aligned page are small relative to it: no downscale pass.
    found = read_codes(gray, LINEAR + MATRIX, try_downscale=max(height, width) > 2400)
    if not found and max(height, width) < 1400:
        up = cv2.resize(gray, (width * 2, height * 2), interpolation=cv2.INTER_CUBIC)
        found = read_codes(up, LINEAR + MATRIX)
        for item in found:
            item["quad"] = item["quad"] / 2.0
    zones: List[Dict[str, Any]] = []
    rects: List[List[int]] = []
    for item in found:
        linear = item["format"] not in ("QRCode", "MicroQRCode", "RMQRCode", "DataMatrix", "PDF417", "Aztec")
        extent = _symbol_extent(gray, item["quad"], linear)
        rect = _pad_symbol(extent, linear, width, height)
        duplicate = False
        for k, other in enumerate(rects):
            ix = min(rect[0] + rect[2], other[0] + other[2]) - max(rect[0], other[0])
            iy = min(rect[1] + rect[3], other[1] + other[3]) - max(rect[1], other[1])
            if ix > 0 and iy > 0 and ix * iy > 0.5 * min(rect[2] * rect[3], other[2] * other[3]):
                duplicate = True
                break
        if duplicate:
            continue
        is_qr = item["format"] in QR_NAMES
        zone: Dict[str, Any] = {
            "id": f"z_{secrets.token_hex(3)}",
            "kind": "qr" if is_qr else "barcode",
            "rect": rect,
            "value": item["text"],
            "format": item["format"],
        }
        if not is_qr:
            zone["symbology"] = SYMBOLOGY_OF.get(item["format"], "any")
        zones.append(zone)
        rects.append(rect)
    ordered = [zones[i] for i in _reading_order(rects)]
    counters = {"barcode": 0, "qr": 0}
    for zone in ordered:
        counters[zone["kind"]] += 1
        zone["name"] = f"{zone['kind']}_{counters[zone['kind']]}"
    # Keep dict key order friendly: id, kind, name, rect, ...
    return [
        {"id": z["id"], "kind": z["kind"], "name": z["name"], "rect": z["rect"],
         **{k: v for k, v in z.items() if k not in ("id", "kind", "name", "rect")}}
        for z in ordered
    ]


# ---------------------------------------------------------------------------
# Zone snapping
# ---------------------------------------------------------------------------


def _localize_linear(gray: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
    """Gradient-based 1D barcode localisation (no decode)."""
    if gray.size == 0:
        return None
    g = gray.astype(np.float32)
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    grad = np.clip(gx - gy, 0, None)
    k = odd(max(3, min(gray.shape) / 12))
    grad = cv2.blur(grad, (k, k))
    if grad.max() <= 0:
        return None
    grad8 = cv2.normalize(grad, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, mask = cv2.threshold(grad8, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    kx = odd(max(5, gray.shape[1] / 20))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (kx, 3)))
    mask = cv2.erode(mask, None, iterations=2)
    mask = cv2.dilate(mask, None, iterations=2)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return None
    best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    x, y, w, h = (int(v) for v in stats[best, :4])
    return x, y, w, h


def _localize_matrix(gray: np.ndarray) -> Optional[Tuple[int, int, int, int]]:
    """Dense dark-module region (QR / DataMatrix) localisation (no decode)."""
    if gray.size == 0:
        return None
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    k = odd(max(3, min(gray.shape) / 15))
    closed = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)
    if n <= 1:
        return None
    best, best_score = None, 0.0
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in stats[i])
        if w < 8 or h < 8:
            continue
        squareness = min(w, h) / float(max(w, h))
        density = float(binary[y : y + h, x : x + w].mean()) / 255.0
        score = area * squareness * (1.0 if 0.25 < density < 0.8 else 0.3)
        if score > best_score:
            best, best_score = (x, y, w, h), score
    return best


def _snap_code(
    gray: np.ndarray,
    rect: Tuple[float, float, float, float],
    kind: str,
    symbology: Optional[str],
    original: Optional[np.ndarray],
    page_to_original: Optional[np.ndarray],
) -> Dict[str, Any]:
    height, width = gray.shape[:2]
    x, y, w, h = rect
    pad = max(12.0, 0.15 * max(w, h))
    crop_rect = clamp_rect((x - pad, y - pad, w + 2 * pad, h + 2 * pad), width, height)
    cx0, cy0, cx1, cy1 = crop_rect
    names = QR_NAMES if kind == "qr" else SYMBOLOGY_FORMATS.get(str(symbology or "any").lower(), SYMBOLOGY_FORMATS["any"])
    attempts: List[Tuple[np.ndarray, np.ndarray]] = []  # (image, crop->page 3x3)
    if original is not None and page_to_original is not None:
        from src.generic.geometry import warp_page_rect

        rect_page = (cx0, cy0, cx1 - cx0, cy1 - cy0)
        crop = warp_page_rect(original, np.asarray(page_to_original, dtype=np.float64), rect_page, max_side=1800)
        crop_g = to_gray(crop)
        out_h, out_w = crop_g.shape[:2]
        to_page = np.array([[rect_page[2] / out_w, 0, cx0], [0, rect_page[3] / out_h, cy0], [0, 0, 1]], dtype=np.float64)
        attempts.append((crop_g, to_page))
    crop_g = np.ascontiguousarray(gray[cy0:cy1, cx0:cx1])
    to_page = np.array([[1.0, 0, cx0], [0, 1.0, cy0], [0, 0, 1]], dtype=np.float64)
    attempts.append((crop_g, to_page))
    if max(crop_g.shape) < 900:
        up = cv2.resize(crop_g, (crop_g.shape[1] * 2, crop_g.shape[0] * 2), interpolation=cv2.INTER_CUBIC)
        attempts.append((up, to_page @ np.diag([0.5, 0.5, 1.0])))
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(crop_g)
    attempts.append((clahe, to_page))
    found: List[Dict[str, Any]] = []
    for img, matrix in attempts:
        results = read_codes(img, names)
        if results:
            for item in results:
                pts = np.hstack([item["quad"], np.ones((4, 1))]) @ matrix.T
                item["quad"] = pts[:, :2] / pts[:, 2:3]
            found = results
            break
    rcx, rcy = x + w / 2.0, y + h / 2.0
    if found:
        best = min(found, key=lambda it: math.hypot(it["quad"][:, 0].mean() - rcx, it["quad"][:, 1].mean() - rcy))
        linear = best["format"] not in ("QRCode", "MicroQRCode", "RMQRCode", "DataMatrix", "PDF417", "Aztec")
        extent = _symbol_extent(gray, best["quad"], linear)
        tight = _pad_symbol(extent, linear, width, height)
        out = {"rect": tight, "value": best["text"], "format": best["format"], "ok": True}
        if kind != "qr":
            out["symbology"] = SYMBOLOGY_OF.get(best["format"], "any")
        return out
    # Not decodable: still tighten to the printed symbol when one is visible.
    region = gray[cy0:cy1, cx0:cx1]
    located = _localize_matrix(region) if kind == "qr" else _localize_linear(region)
    if located is not None:
        lx, ly, lw, lh = located
        box = np.array([cx0 + lx, cy0 + ly, cx0 + lx + lw, cy0 + ly + lh], dtype=np.float64)
        tight = _pad_symbol(box, kind != "qr", width, height)
    else:
        bx0, by0, bx1, by1 = clamp_rect(rect, width, height)
        tight = [bx0, by0, bx1 - bx0, by1 - by0]
    out = {"rect": tight, "value": "", "format": "", "ok": False}
    if kind != "qr":
        out["symbology"] = str(symbology or "any")
    return out


def _snap_icr(gray: np.ndarray, rect: Tuple[float, float, float, float]) -> Dict[str, Any]:
    """Find the row of write-in boxes inside ``rect``."""
    height, width = gray.shape[:2]
    x, y, w, h = rect
    pad = max(6.0, 0.08 * min(w, h))
    x0, y0, x1, y1 = clamp_rect((x - pad, y - pad, w + 2 * pad, h + 2 * pad), width, height)
    region = gray[y0:y1, x0:x1]
    if region.size == 0:
        raise DrawerError("Rectangle is outside the page")
    light = ink_lightness(region) if region.ndim == 3 else region
    kernel = odd(max(25, 0.6 * max(region.shape[:2])))
    norm = normalize_background(light, kernel)
    smooth = cv2.GaussianBlur(norm, (0, 0), 0.8)
    from src.drawer._detect import paper_stats

    paper, noise = paper_stats(smooth)
    ink = (smooth < paper - max(30.0, 6.0 * noise)).astype(np.uint8)
    rh, rw = ink.shape
    # Keep long straight strokes only (box borders), drop handwriting.
    lv = max(6, int(0.45 * min(h, rh)))
    lh = max(6, int(0.3 * min(h, rh)))
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, lv)))
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (lh, 1)))
    lines = cv2.dilate(cv2.bitwise_or(vertical, horizontal), np.ones((3, 3), np.uint8))
    cells: List[Tuple[int, int, int, int]] = []
    contours, hierarchy = cv2.findContours(lines, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is not None:
        for contour, info in zip(contours, hierarchy[0]):
            if info[3] < 0:
                continue  # outer boundary; holes have a parent
            bx, by, bw, bh = cv2.boundingRect(contour)
            if bw < 5 or bh < 5:
                continue
            area = cv2.contourArea(contour)
            if area < 0.7 * bw * bh:
                continue
            cells.append((bx, by, bw, bh))
    chosen: List[Tuple[int, int, int, int]] = []
    if cells:
        # Dominant row of similar cells.
        hs = np.array([c[3] for c in cells], dtype=np.float64)
        ws = np.array([c[2] for c in cells], dtype=np.float64)
        cys = np.array([c[1] + c[3] / 2.0 for c in cells])
        best = None
        for i in range(len(cells)):
            same = (np.abs(hs - hs[i]) < 0.25 * hs[i]) & (np.abs(cys - cys[i]) < 0.35 * hs[i]) & (np.abs(ws - ws[i]) < 0.45 * ws[i] + 2)
            score = same.sum() * hs[i]
            if best is None or score > best[0]:
                best = (score, same)
        chosen = [cells[i] for i in np.flatnonzero(best[1])]
        chosen.sort(key=lambda c: c[0])
    if len(chosen) < 1:
        # Comb boxes (open top) -> vertical separators.
        profile = vertical.sum(axis=0).astype(np.float64)
        if profile.max() > 0:
            peaks = np.flatnonzero(profile > 0.5 * profile.max())
            groups: List[List[int]] = []
            for p in peaks:
                if groups and p - groups[-1][-1] <= 2:
                    groups[-1].append(int(p))
                else:
                    groups.append([int(p)])
            xs = [int(np.mean(g)) for g in groups]
            if len(xs) >= 2:
                rows_any = np.flatnonzero(vertical.any(axis=1))
                top, bottom = int(rows_any.min()), int(rows_any.max())
                chosen = [(xs[k], top, xs[k + 1] - xs[k], bottom - top + 1) for k in range(len(xs) - 1)]
    if not chosen:
        bx0, by0, bx1, by1 = clamp_rect(rect, width, height)
        return {"rect": [bx0, by0, bx1 - bx0, by1 - by0], "boxes": 0, "cells": [], "ok": False}
    lx0 = min(c[0] for c in chosen) - 2
    ly0 = min(c[1] for c in chosen) - 2
    lx1 = max(c[0] + c[2] for c in chosen) + 2
    ly1 = max(c[1] + c[3] for c in chosen) + 2
    tight = clamp_rect((x0 + lx0, y0 + ly0, lx1 - lx0, ly1 - ly0), width, height)
    return {
        "rect": [tight[0], tight[1], tight[2] - tight[0], tight[3] - tight[1]],
        "boxes": len(chosen),
        "cells": [[int(x0 + c[0]), int(y0 + c[1]), int(c[2]), int(c[3])] for c in chosen],
        "ok": True,
    }


def snap_zone(
    gray: np.ndarray,
    rect: Sequence[float],
    kind: str,
    original: Optional[np.ndarray] = None,
    page_to_original: Optional[Sequence[float]] = None,
    symbology: Optional[str] = None,
) -> Dict[str, Any]:
    """Tighten a user-drawn zone rectangle and read what it can.

    barcode / qr: {"rect" (tight, quiet zone kept), "value", "format",
    "symbology" (barcode only), "ok"}; decoding uses explicit formats only.
    Pass ``original`` + ``page_to_original`` (9 floats or 3x3, from
    align_document) to decode from the full-resolution scan.
    icr: {"rect" (tight around the boxes), "boxes" (count), "cells", "ok"}.
    handwriting / image: {"rect"} clamped to the page.
    """
    if kind not in ZONE_KINDS:
        raise DrawerError(f"Unknown zone kind '{kind}'")
    image = gray
    if image is None or image.size == 0:
        raise DrawerError("Empty image")
    height, width = image.shape[:2]
    rect_t = parse_rect(rect)
    if rect_t is None:
        raise DrawerError("Draw a rectangle for the zone")
    bx0, by0, bx1, by1 = clamp_rect(rect_t, width, height)
    if bx1 - bx0 < 2 or by1 - by0 < 2:
        raise DrawerError("Zone rectangle is outside the page or too small")
    clamped = (float(bx0), float(by0), float(bx1 - bx0), float(by1 - by0))
    if kind in ("barcode", "qr"):
        matrix = None
        if page_to_original is not None:
            matrix = np.asarray(page_to_original, dtype=np.float64).reshape(3, 3)
        return _snap_code(to_gray(image), clamped, kind, symbology, original, matrix)
    if kind == "icr":
        return _snap_icr(image, clamped)
    return {"rect": [bx0, by0, bx1 - bx0, by1 - by0]}
