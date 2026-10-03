"""Barcode / QR and write-in comb discovery, and zone snapping, for the drawer.

Zones may lie outside the marker frame: the functions accept a view of the
whole scan around it (``origin`` = page point of its top-left pixel).
Write-in boxes printed in a drop-out colour are told from the pen that
fills them by colour (``_print_ink``).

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
        for item in results:
            pts = np.hstack([item["quad"], np.ones((4, 1))]) @ matrix.T
            item["quad"] = pts[:, :2] / pts[:, 2:3]
        # Only a code centred in the drawn zone counts: a neighbour caught in
        # the margin must not pull the zone over to it.
        results = [it for it in results if x <= it["quad"][:, 0].mean() <= x + w and y <= it["quad"][:, 1].mean() <= y + h]
        if results:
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
    # Nothing decoded: keep the zone as drawn. (Blank sheets have no code
    # here at all; "tightening" to text or paper texture only moves the zone.)
    bx0, by0, bx1, by1 = clamp_rect(rect, width, height)
    out = {"rect": [bx0, by0, bx1 - bx0, by1 - by0], "value": "", "format": "", "ok": False}
    if kind != "qr":
        out["symbology"] = str(symbology or "any")
    return out


Cell = Tuple[int, int, int, int]


def _comb_cells(ink: np.ndarray, lv: int, lh: int) -> Tuple[List[Cell], np.ndarray, np.ndarray]:
    """Closed write-in cells: holes of the long straight strokes (box borders).

    Returns (cells [x, y, w, h], vertical strokes, dilated border mask).
    """
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, lv)))
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (lh, 1)))
    lines = cv2.dilate(cv2.bitwise_or(vertical, horizontal), np.ones((3, 3), np.uint8))
    cells: List[Cell] = []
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
    return cells, vertical, lines


def _dominant_row(cells: List[Cell]) -> Tuple[List[Cell], List[Cell]]:
    """The dominant row of similar cells, and every cell (any width) in that row."""
    hs = np.array([c[3] for c in cells], dtype=np.float64)
    ws = np.array([c[2] for c in cells], dtype=np.float64)
    cys = np.array([c[1] + c[3] / 2.0 for c in cells])
    best = None
    for i in range(len(cells)):
        same = (np.abs(hs - hs[i]) < 0.25 * hs[i]) & (np.abs(cys - cys[i]) < 0.35 * hs[i]) & (np.abs(ws - ws[i]) < 0.45 * ws[i] + 2)
        score = same.sum() * hs[i]
        if best is None or score > best[0]:
            best = (score, same)
    chosen = sorted((cells[i] for i in np.flatnonzero(best[1])), key=lambda c: c[0])
    ref_h = float(np.median([c[3] for c in chosen]))
    ref_cy = float(np.median([c[1] + c[3] / 2.0 for c in chosen]))
    row = [c for c in cells if abs(c[3] - ref_h) < 0.25 * ref_h and abs(c[1] + c[3] / 2.0 - ref_cy) < 0.35 * ref_h]
    return chosen, sorted(row, key=lambda c: c[0])


def _grow_over_border(lines: np.ndarray, box: Cell, limit: int) -> Cell:
    """Push each side of ``box`` (x0, y0, x1, y1) out across the printed border line.

    A side whose run of line pixels is much longer than the others (a header
    bar or table rule joined to the box) only moves by the usual border width.
    """
    x0, y0, x1, y1 = box
    rh, rw = lines.shape

    def run(strip) -> int:
        for steps in range(limit):
            pixels = strip(steps)
            if pixels is None or pixels.mean() <= 0.25:
                return steps
        return limit

    left = run(lambda k: lines[y0:y1, x0 - 1 - k] if x0 - 1 - k >= 0 else None)
    right = run(lambda k: lines[y0:y1, x1 + k] if x1 + k < rw else None)
    top = run(lambda k: lines[y0 - 1 - k, x0:x1] if y0 - 1 - k >= 0 else None)
    bottom = run(lambda k: lines[y1 + k, x0:x1] if y1 + k < rh else None)
    cap = int(np.median([left, right, top, bottom]))
    return x0 - min(left, cap), y0 - min(top, cap), x1 + min(right, cap), y1 + min(bottom, cap)


_BRIDGE = 9  # px of printed border a crossing pen stroke may hide


def _print_ink(image: np.ndarray, ink: np.ndarray, stroke: int) -> np.ndarray:
    """Keep only ink of the printed lines' colour when that colour is distinct.

    Write-in boxes are often printed in a drop-out colour (pink) and filled
    with a dark pen: the digits touch and cross the borders and split the
    boxes. Long horizontal strokes are box borders (handwriting rarely draws
    them); when most of them share one hue, ink of other colours (blue/black
    pen, pencil) is not part of the boxes. Black print returns ``ink`` as is.
    """
    if image.ndim != 3 or image.shape[2] < 3:
        return ink
    borders = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(6, stroke), 1)))
    on = borders > 0
    total = int(on.sum())
    if total < 60:
        return ink
    # Colour of the ink pixels only (borders are among them).
    ys, xs = np.nonzero(ink)
    pixels = np.ascontiguousarray(image[ys, xs, :3]).reshape(-1, 1, 3)
    hsv = cv2.cvtColor(pixels, cv2.COLOR_BGR2HSV).reshape(-1, 3)
    chroma = (pixels.max(axis=2).astype(np.int16) - pixels.min(axis=2).astype(np.int16)).reshape(-1)
    hue, value = hsv[:, 0], hsv[:, 2]  # hue 0..179
    border = on[ys, xs]
    border_hue, border_chroma = hue[border], chroma[border]
    coloured = border_chroma >= 25
    if int(coloured.sum()) < 0.5 * total:
        return ink  # black or grey print
    counts = np.bincount(border_hue[coloured] // 5, minlength=36).astype(np.float64)
    peak = int(np.argmax(counts + np.roll(counts, 1) + np.roll(counts, -1))) * 5 + 2

    def far(values: np.ndarray) -> np.ndarray:
        diff = np.abs(values.astype(np.int16) - peak)
        return np.minimum(diff, 180 - diff) > 13  # ~26 degrees of hue

    match = coloured & ~far(border_hue)
    if int(match.sum()) < 0.5 * total:
        return ink  # the long strokes are not of one colour
    level = max(15.0, 0.35 * float(np.median(border_chroma[match])))
    # Drop-out print is light; a dark pen of a similar hue (violet) is not.
    bright = 0.6 * float(np.median(value[border][match]))
    selected = (~far(hue)) & (chroma >= level) & (value >= bright)
    same = np.zeros_like(ink)
    same[ys[selected], xs[selected]] = 1
    # Anti-aliased border edges are paler: keep ink right next to the colour.
    kept = cv2.bitwise_and(ink, cv2.dilate(same, np.ones((3, 3), np.uint8)))
    # A pen stroke crossing a border hid a few pixels of it: bridge them.
    k = _BRIDGE
    return cv2.bitwise_or(cv2.morphologyEx(kept, cv2.MORPH_CLOSE, np.ones((k, 1), np.uint8)),
                          cv2.morphologyEx(kept, cv2.MORPH_CLOSE, np.ones((1, k), np.uint8)))


def _boxes_from_borders(vertical: np.ndarray, lines: np.ndarray, chosen: List[Cell]) -> Optional[List[Cell]]:
    """Comb boxes from the printed borders.

    Handwriting touching the borders splits a box's hole into pieces (and the
    bars of a 2, 3 or 5 split it across), so holes undercount small boxes
    filled with digits. Printed vertical borders run unbroken from the top
    border to the bottom one and repeat at the box pitch; tall pen strokes
    may look like borders too. The boxes are the longest sequence of
    border-to-border spans one pitch wide closed by a top and a bottom border
    (a span may skip pen strokes; a gap between groups has no top/bottom
    border and counts for nothing).
    """
    top = min(c[1] for c in chosen)
    bottom = max(c[1] + c[3] for c in chosen)
    height = bottom - top
    if height < 6:
        return None
    widths = sorted(c[2] for c in chosen)
    ref = float(np.median(widths[len(widths) // 2 :]))
    lo, hi = ref + 2.0, 1.6 * ref + 8.0
    ya, yb = max(0, top - 4), min(vertical.shape[0], bottom + 4)
    band = vertical[ya:yb] > 0
    if band.size == 0:
        return None
    idx = np.arange(band.shape[0])[:, None]
    run = (idx - np.maximum.accumulate(np.where(band, -1, idx), axis=0)).max(axis=0)
    columns = np.flatnonzero(run >= 0.85 * height)
    xs: List[float] = []
    group: List[int] = []
    for col in columns.tolist() + [None]:
        if col is not None and (not group or col - group[-1] <= 2):
            group.append(col)
            continue
        if group:
            xs.append(float(np.mean(group)))
        group = [col] if col is not None else []
    if len(xs) < 3:
        return None
    spans = [b - a for i, a in enumerate(xs) for b in xs[i + 1 : i + 3] if lo <= b - a <= hi]
    if not spans:
        return None
    pitch = float(np.median(spans))
    tol = 0.15 * pitch
    above = lines[max(0, top - 5) : max(0, top), :].any(axis=0)
    below = lines[bottom : min(lines.shape[0], bottom + 5), :].any(axis=0)

    def is_box(a: float, b: float) -> bool:
        if abs((b - a) - pitch) > tol:
            return False
        x0, x1 = int(round(a)) + 3, int(round(b)) - 3
        if x1 <= x0 or above.size == 0 or below.size == 0:
            return False
        return float(above[x0:x1].mean()) >= 0.7 and float(below[x0:x1].mean()) >= 0.7

    n = len(xs)
    best = [0] * n  # most boxes in a sequence of spans ending at border i
    back = [-1] * n
    for i in range(1, n):
        for j in range(i):
            score = best[j] + (1 if is_box(xs[j], xs[i]) else 0)
            if score > best[i]:
                best[i], back[i] = score, j
    end = int(np.argmax(best))
    boxes: List[Cell] = []
    while end > 0 and back[end] >= 0:
        start = back[end]
        if best[end] > best[start]:
            a, b = xs[start], xs[end]
            boxes.append((int(round(a)) + 2, top, max(1, int(round(b - a)) - 3), height))
        end = start
    return sorted(boxes) or None


def _snap_icr(gray: np.ndarray, rect: Tuple[float, float, float, float]) -> Dict[str, Any]:
    """Find the row of write-in boxes inside ``rect``."""
    height, width = gray.shape[:2]
    x, y, w, h = rect
    # Room for the whole printed border when the zone was drawn inside it.
    pad = max(10.0, 0.15 * min(w, h))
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
    ink = _print_ink(region, ink, lh)
    cells, vertical, lines = _comb_cells(ink, lv, lh)
    chosen: List[Cell] = []
    if cells:
        chosen, row = _dominant_row(cells)
        if len(row) > len(chosen):
            # Pieces of different widths in the row: a handwritten stroke that
            # touches both borders (a 't', a '1') splits a box. Printed borders
            # run the full box height, so look again for lines that long only.
            box_h = float(np.median([c[3] for c in chosen]))
            retry, _, retry_lines = _comb_cells(ink, max(lv, int(0.9 * box_h)), lh)
            again = _dominant_row(retry)[0] if retry else []
            if again and again[0][0] <= row[0][0] + 3 and max(c[0] + c[2] for c in again) >= max(c[0] + c[2] for c in row) - 3:
                chosen, lines = again, retry_lines
            elif len(chosen) == 1:
                # A single box (no comb to compare with): the pieces right
                # next to it are the same box, split by a long stroke.
                gap = max(6.0, 0.3 * box_h)
                lo = hi = row.index(chosen[0])
                while lo > 0 and row[lo][0] - (row[lo - 1][0] + row[lo - 1][2]) <= gap:
                    lo -= 1
                while hi < len(row) - 1 and row[hi + 1][0] - (row[hi][0] + row[hi][2]) <= gap:
                    hi += 1
                piece = row[lo : hi + 1]
                bx0, by0 = min(c[0] for c in piece), min(c[1] for c in piece)
                bx1, by1 = max(c[0] + c[2] for c in piece), max(c[1] + c[3] for c in piece)
                chosen = [(bx0, by0, bx1 - bx0, by1 - by0)]
        if len(chosen) >= 2:
            recount = _boxes_from_borders(vertical, lines, chosen)
            if recount is not None and len(recount) > len(chosen):
                chosen = recount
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
    # Cells are the holes inside the borders: the zone reaches out over the
    # printed border lines, so it never cuts into a box (one large write-in
    # box stays as large as printed).
    inner = (min(c[0] for c in chosen), min(c[1] for c in chosen),
             max(c[0] + c[2] for c in chosen), max(c[1] + c[3] for c in chosen))
    limit = max(4, int(round(0.25 * min(np.median([c[2] for c in chosen]), np.median([c[3] for c in chosen])))))
    lx0, ly0, lx1, ly1 = _grow_over_border(lines, inner, limit)
    tight = clamp_rect((x0 + lx0, y0 + ly0, lx1 - lx0, ly1 - ly0), width, height)
    return {
        "rect": [tight[0], tight[1], tight[2] - tight[0], tight[3] - tight[1]],
        "boxes": len(chosen),
        "cells": [[int(x0 + c[0]), int(y0 + c[1]), int(c[2]), int(c[3])] for c in chosen],
        "ok": True,
    }


def _comb_rows(cells: List[Cell]) -> List[List[Cell]]:
    """Chains of equally tall cells on one line, left to right.

    Widths are not compared: handwriting touching the borders splits a box
    into narrower pieces (``_snap_icr`` sorts that out). Neighbouring boxes
    may be separated by a gap or a printed dash (DD-MM-YYYY groups).
    """
    rows: List[List[Cell]] = []
    used = set()
    for i in sorted(range(len(cells)), key=lambda k: (cells[k][1], cells[k][0])):
        if i in used:
            continue
        h = cells[i][3]
        cy = cells[i][1] + h / 2.0
        same = sorted((j for j in range(len(cells)) if j not in used
                       and abs(cells[j][1] + cells[j][3] / 2.0 - cy) < 0.35 * h and abs(cells[j][3] - h) < 0.25 * h),
                      key=lambda j: cells[j][0])
        chain: List[int] = []
        for j in same + [None]:
            if j is not None and (not chain or cells[j][0] - (cells[chain[-1]][0] + cells[chain[-1]][2]) <= max(6.0, 1.25 * h)):
                chain.append(j)
                continue
            if len(chain) >= 2:
                rows.append([cells[k] for k in chain])
                used.update(chain)
            chain = [j] if j is not None else []
        used.add(i)
    return rows


Comb = Tuple[List[int], int, float]  # (rect, boxes, median cell width / height)


def _comb_segments(image: np.ndarray, snapped: Dict[str, Any]) -> List[Comb]:
    """Split a snapped comb where boxes are farther apart than usual with no
    printed separator between them: DD-MM-YYYY groups are joined by dashes,
    two neighbouring combs (five numeric answers side by side, a name comb
    next to a roll-number comb) by blank paper."""
    if not snapped["ok"] or not snapped["cells"]:
        return []
    cells = sorted(snapped["cells"])
    rx, ry, rw, rh = snapped["rect"]
    left = cells[0][0] - rx
    right = rx + rw - (cells[-1][0] + cells[-1][2])
    groups: List[List[List[int]]] = [[cells[0]]]
    if len(cells) > 1:
        gaps = [cells[k + 1][0] - (cells[k][0] + cells[k][2]) for k in range(len(cells) - 1)]
        usual = float(np.percentile(gaps, 25))
        height, width = image.shape[:2]
        ox0, oy0 = max(0, rx), max(0, ry)
        crop = image[oy0 : min(height, ry + rh), ox0 : min(width, rx + rw)]
        light = ink_lightness(crop) if crop.ndim == 3 else crop
        paper = float(np.percentile(light, 90)) if light.size else 255.0
        for k, gap in enumerate(gaps):
            nxt = cells[k + 1]
            if gap > max(1.6 * usual, usual + 6):
                # Middle third of the box height, clear of both borders.
                gx0, gx1 = cells[k][0] + cells[k][2] + 4 - ox0, nxt[0] - 4 - ox0
                cy0 = int(nxt[1] + nxt[3] / 3.0) - oy0
                cy1 = int(nxt[1] + 2.0 * nxt[3] / 3.0) - oy0
                band = light[max(0, cy0) : max(0, cy1), max(0, gx0) : max(0, gx1)]
                if band.size == 0 or float((band < paper - 40).mean()) < 0.05:
                    groups.append([nxt])
                    continue
            groups[-1].append(nxt)
    out: List[Comb] = []
    for group in groups:
        gx0 = group[0][0] - left
        gx1 = group[-1][0] + group[-1][2] + right
        shape = float(np.median([c[2] / max(1.0, c[3]) for c in group]))
        out.append(([int(gx0), int(ry), int(gx1 - gx0), int(rh)], len(group), shape))
    return out


def _one_ink(image: np.ndarray, rect: Sequence[int]) -> bool:
    """Printed boxes: the vertical borders are the ink of the horizontal ones.

    Letters written in a single write-in line (a pencil 'P' or 'R' joining
    the box's top and bottom lines) close cells too, but their stems are not
    of the print's colour. Black print always passes.
    """
    x, y, w, h = (int(v) for v in rect)
    height, width = image.shape[:2]
    roi = image[max(0, y) : min(height, y + h), max(0, x) : min(width, x + w)]
    if image.ndim != 3 or roi.size == 0 or min(roi.shape[:2]) < 6:
        return True
    light = roi.min(axis=2)
    ink = (light < float(np.percentile(light, 95)) - 40).astype(np.uint8)
    rh = roi.shape[0]
    vertical = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((max(5, int(0.6 * rh)), 1), np.uint8)) > 0
    horizontal = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, max(5, int(0.6 * rh))), np.uint8)) > 0
    if int(vertical.sum()) < 10 or int(horizontal.sum()) < 10:
        return True
    chroma = roi[:, :, :3].max(axis=2).astype(np.int16) - roi[:, :, :3].min(axis=2).astype(np.int16)
    across = float((chroma[horizontal] >= 20).mean())  # coloured share of the horizontal borders
    if across < 0.3:
        return True  # black / grey print
    return float((chroma[vertical] >= 20).mean()) >= 0.5 * across


def find_combs(image: np.ndarray, avoid: Sequence[Sequence[float]] = ()) -> List[Dict[str, Any]]:
    """Rows of three or more write-in boxes (ICR combs) as CRATOR icr zones.

    The page's closed rectangular cells of box size are chained into rows;
    each row is then snapped exactly like a drawn zone ("Detect boxes"), so a
    proposal carries the same rectangle and box count. Single boxes (a class
    box, name and e-mail lines) are left to the user. Rows overlapping an
    ``avoid`` rectangle [x0, y0, x1, y1] (bubble fields; square bubbles look
    like boxes) are skipped.
    """
    height, width = image.shape[:2]
    if min(height, width) < 32:
        return []
    from src.drawer._detect import paper_stats

    light = ink_lightness(image) if image.ndim == 3 else image
    unit = float(max(height, width))
    norm = normalize_background(light, odd(max(25.0, 0.04 * unit)))
    smooth = cv2.GaussianBlur(norm, (0, 0), 0.8)
    paper, noise = paper_stats(smooth)
    ink = (smooth < paper - max(30.0, 6.0 * noise)).astype(np.uint8)
    # The page's print colour drops the pen strokes filling coloured combs.
    ink = _print_ink(image, ink, max(6, int(0.012 * unit)))
    min_box, max_box = max(8.0, 0.008 * unit), 0.06 * unit
    avoid_rects = [[a[0], a[1], a[2] - a[0], a[3] - a[1]] for a in avoid]
    cells: List[Cell] = []
    taken = np.zeros((0, 4), np.float64)  # x0, y0, x1, y1 of the cells so far
    # Box borders are straight strokes as long as the box; handwriting in a
    # box is shorter. Several stroke lengths cover small and large boxes.
    for fraction in (0.0045, 0.009, 0.016):
        stroke = max(6, int(fraction * unit))
        found_cells, _, _ = _comb_cells(ink, stroke, stroke)
        for c in found_cells:
            if not (max(min_box, stroke) <= c[3] <= max_box and 0.5 * min_box <= c[2] <= max_box and 0.4 <= c[2] / c[3] <= 2.5):
                continue
            if any(_overlaps(c, a) for a in avoid_rects):
                continue
            if len(taken):
                ix = np.minimum(taken[:, 2], c[0] + c[2]) - np.maximum(taken[:, 0], c[0])
                iy = np.minimum(taken[:, 3], c[1] + c[3]) - np.maximum(taken[:, 1], c[1])
                if bool(np.any((iy > 0) & (ix > 0.5 * np.minimum(taken[:, 2] - taken[:, 0], c[2])))):
                    continue  # the same cell at another stroke length
            cells.append(c)
            taken = np.vstack([taken, [c[0], c[1], c[0] + c[2], c[1] + c[3]]])

    def snap(rect: Sequence[float]) -> List[Comb]:
        return _comb_segments(image, _snap_icr(image, (float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3]))))

    found: List[Comb] = []
    for row in _comb_rows(cells):
        x0 = min(c[0] for c in row)
        y0 = min(c[1] for c in row)
        x1 = max(c[0] + c[2] for c in row)
        y1 = max(c[1] + c[3] for c in row)
        if any(_overlaps([x0, y0, x1 - x0, y1 - y0], a) for a in avoid_rects):
            continue
        for comb in snap([x0, y0, x1 - x0, y1 - y0]):
            if comb[1] >= 2 and not any(_overlaps(comb[0], other[0]) for other in found):
                found.append(comb)
    # Groups of one comb (DD-MM-YYYY) may come apart: neighbours on one line
    # join when the joint rectangle snaps to one comb with as many boxes.
    merged = True
    while merged:
        merged = False
        for a in range(len(found)):
            for b in range(len(found)):
                (ra, na, _), (rb, nb, _) = found[a], found[b]
                if a == b or ra[0] > rb[0]:
                    continue
                gap = rb[0] - (ra[0] + ra[2])
                if not (-2 <= gap <= 1.2 * max(ra[3], rb[3]) and abs(ra[3] - rb[3]) <= 0.25 * max(ra[3], rb[3])
                        and abs((ra[1] + ra[3] / 2.0) - (rb[1] + rb[3] / 2.0)) <= 0.3 * max(ra[3], rb[3])):
                    continue
                ux0, uy0 = min(ra[0], rb[0]), min(ra[1], rb[1])
                ux1, uy1 = max(ra[0] + ra[2], rb[0] + rb[2]), max(ra[1] + ra[3], rb[1] + rb[3])
                joint = snap([ux0, uy0, ux1 - ux0, uy1 - uy0])
                if len(joint) == 1 and joint[0][1] >= na + nb:
                    found = [f for k, f in enumerate(found) if k not in (a, b)] + joint
                    merged = True
                    break
            if merged:
                break
    # A comb found in part (boxes the page-wide pass missed) grows along its
    # line while snapping a wider rectangle finds more boxes of the same comb.
    grown: List[Comb] = []
    for rect, boxes, shape in found:
        for _ in range(4):
            reach = 1.5 * rect[3]
            wider = [c for c in snap([rect[0] - reach, rect[1], rect[2] + 2 * reach, rect[3]]) if _overlaps(c[0], rect)]
            if len(wider) != 1:
                break
            more = wider[0][1] > boxes or (wider[0][1] == boxes and wider[0][0][2] > 1.2 * rect[2])
            if not more or any(_overlaps(wider[0][0], a) for a in avoid_rects):
                break
            rect, boxes, shape = wider[0]
        grown.append((rect, boxes, shape))
    grown.sort(key=lambda item: -item[1])
    kept: List[Tuple[List[int], int]] = []
    for rect, boxes, shape in grown:
        # Pieces of boxes split by handwriting are much narrower than tall.
        if boxes >= 3 and shape >= 0.5 and not any(_overlaps(rect, other) for other, _ in kept) and _one_ink(image, rect):
            kept.append((rect, boxes))
    zones = [{"id": f"z_{secrets.token_hex(3)}", "kind": "icr", "rect": rect, "boxes": boxes, "charset": "digits"}
             for rect, boxes in kept]
    ordered = [zones[i] for i in _reading_order([z["rect"] for z in zones])]
    return [{"id": z["id"], "kind": "icr", "name": f"icr_{k + 1}", "rect": z["rect"], "boxes": z["boxes"], "charset": z["charset"]}
            for k, z in enumerate(ordered)]


def find_zones(image: np.ndarray, origin: Sequence[float] = (0.0, 0.0),
               avoid: Sequence[Sequence[float]] = ()) -> List[Dict[str, Any]]:
    """Barcode/QR zones (find_codes) then write-in combs (find_combs).

    ``image`` may be a view larger than the marker frame whose top-left pixel
    is page point ``origin`` (one image px per page px); rectangles are
    returned in page px. ``avoid``: page rectangles [x0, y0, x1, y1] of bubble
    fields, where no comb is proposed.
    """
    ox, oy = int(round(float(origin[0]))), int(round(float(origin[1])))
    codes = find_codes(image)
    local_avoid = [[a[0] - ox, a[1] - oy, a[2] - ox, a[3] - oy] for a in avoid]
    combs = [z for z in find_combs(image, local_avoid) if not any(_overlaps(z["rect"], c["rect"]) for c in codes)]
    zones = codes + combs
    for zone in zones:
        x, y, w, h = zone["rect"]
        zone["rect"] = [int(x) + ox, int(y) + oy, int(w), int(h)]
    return zones


def _overlaps(a: Sequence[float], b: Sequence[float]) -> bool:
    return min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > 0 and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 0


def snap_zone(
    gray: np.ndarray,
    rect: Sequence[float],
    kind: str,
    original: Optional[np.ndarray] = None,
    page_to_original: Optional[Sequence[float]] = None,
    symbology: Optional[str] = None,
    origin: Sequence[float] = (0.0, 0.0),
) -> Dict[str, Any]:
    """Tighten a user-drawn zone rectangle and read what it can.

    barcode / qr: {"rect" (tight, quiet zone kept; as drawn when nothing is
    decoded), "value", "format", "symbology" (barcode only), "ok"}; decoding
    uses explicit formats only and only a code centred in the zone counts.
    Pass ``original`` + ``page_to_original`` (9 floats or 3x3, from
    align_document) to decode from the full-resolution scan.
    icr: {"rect" (around the boxes, printed borders included), "boxes"
    (count), "cells", "ok"}.
    handwriting / image: {"rect"} clamped to the image.

    ``gray`` may be a view of the sheet larger than the marker frame (zones
    may lie outside it) whose top-left pixel is page point ``origin`` (one
    image px per page px). ``rect`` and every returned rectangle are page px.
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
    ox, oy = int(round(float(origin[0]))), int(round(float(origin[1])))
    local = (rect_t[0] - ox, rect_t[1] - oy, rect_t[2], rect_t[3])
    bx0, by0, bx1, by1 = clamp_rect(local, width, height)
    if bx1 - bx0 < 2 or by1 - by0 < 2:
        raise DrawerError("Zone rectangle is outside the page or too small")
    clamped = (float(bx0), float(by0), float(bx1 - bx0), float(by1 - by0))
    if kind in ("barcode", "qr"):
        matrix = None
        if page_to_original is not None:
            matrix = np.asarray(page_to_original, dtype=np.float64).reshape(3, 3)
            if ox or oy:  # the code reader works in image px
                matrix = matrix @ np.array([[1.0, 0.0, ox], [0.0, 1.0, oy], [0.0, 0.0, 1.0]])
        result = _snap_code(to_gray(image), clamped, kind, symbology, original, matrix)
    elif kind == "icr":
        result = _snap_icr(image, clamped)
        result["cells"] = [[c[0] + ox, c[1] + oy, c[2], c[3]] for c in result.get("cells") or []]
    else:
        result = {"rect": [bx0, by0, bx1 - bx0, by1 - by0]}
    x, y, w, h = result["rect"]
    result["rect"] = [int(x) + ox, int(y) + oy, int(w), int(h)]
    return result
