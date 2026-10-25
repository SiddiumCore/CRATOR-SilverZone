"""Vector PDF rendering of designed sheets (reportlab) + raster previews (pypdfium2).

Everything that is identical on every page (markers, frames, bubbles, labels,
static text, logos, static codes) is drawn ONCE into a PDF Form XObject and
placed on each page with ``doForm``. Only per-page content is drawn per page:
placeholder text, barcodes / QR codes from data or serial numbers and
prefilled (pre-shaded) bubbles. 2,000 pages of a 100-question sheet render in
a few seconds and the file stays small.
"""

from __future__ import annotations

import calendar
import io
import os
import re
import time
import unicodedata
from pathlib import Path
from collections import abc as _abc
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np

from src.design import symbols
from src.design.fonts import safe_text
from src.design.layout import (
    CAP,
    PLACEHOLDER,
    PT,
    RING_PT,
    _label_size,
    cap_height,
    layout_design,
    text_block,
    text_width,
)
from src.design.model import DesignError, normalize_design, page_size

MM = 72.0 / 25.4  # points per millimetre
FORM_NAME = "CratorStatic"
BAR_WIDTH_REDUCTION = 0.12  # fraction of a module removed from every bar (print gain / scanner blur compensation)
FILL_RATIO = 0.43  # radius of a prefilled (pre-shaded) mark relative to the bubble diameter
BUILTIN_PLACEHOLDERS = ("serial", "page", "pages", "copy")


class PrintCancelled(Exception):
    """Raised inside render_pdf when ``cancel()`` returns True."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def design_of(obj: Dict[str, Any]) -> Dict[str, Any]:
    """Normalised design from a design dict or a compiled template document."""
    if not isinstance(obj, dict):
        raise DesignError("Expected a design or a template document")
    if "crator" in obj:
        design = (obj.get("crator") or {}).get("design")
        if not design:
            raise DesignError("This template has no designer layout to print")
        return normalize_design(design)
    return normalize_design(obj)


class PagePlan(_abc.Sequence):
    """Every printed page as ``(row, copy)``, in print order (each row's copies together).

    Computed on demand: ``rows x copies`` is never built in memory, so a long data list
    with many copies costs nothing to plan, preview or count (inspection D3, 24 Oct 2026).
    """

    __slots__ = ("_rows", "_copies")

    def __init__(self, rows: Optional[Sequence[Dict[str, Any]]], copies: int) -> None:
        self._rows = rows if rows else None
        self._copies = copies

    def __len__(self) -> int:
        return (len(self._rows) if self._rows else 1) * self._copies

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        index = int(index)
        total = len(self)
        if index < 0:
            index += total
        if not 0 <= index < total:
            raise IndexError("page index out of range")
        row = self._rows[index // self._copies] if self._rows else None
        return (row, index % self._copies)

    def __iter__(self):
        for row in self._rows if self._rows else (None,):
            for copy in range(self._copies):
                yield (row, copy)

    def __eq__(self, other):
        if isinstance(other, (PagePlan, list, tuple)):
            return len(self) == len(other) and all(a == b for a, b in zip(self, other))
        return NotImplemented

    __hash__ = None


def page_plan(rows: Optional[Sequence[Dict[str, Any]]], copies: int) -> PagePlan:
    return PagePlan(rows, max(1, int(copies or 1)))


def serial_value(source: Dict[str, Any], page_index: int, serial: Any = None) -> str:
    prefix, start, digits, step = source.get("prefix", ""), source.get("start", 1), source.get("digits", 6), source.get("step", 1)
    if isinstance(serial, dict):
        prefix = serial.get("prefix", prefix)
        start = int(serial.get("start", start))
        digits = int(serial.get("digits", digits))
        step = int(serial.get("step", step))
    elif serial is not None:
        start = int(serial)
    return f"{prefix}{str(int(start) + page_index * int(step)).zfill(int(digits))}"


def _row_get(row: Optional[Dict[str, Any]], column: str) -> Optional[str]:
    if row is None:
        return None
    if column in row:
        value = row[column]
        return "" if value is None else str(value).strip()
    lowered = column.strip().lower()
    for key, value in row.items():
        if str(key).strip().lower() == lowered:
            return "" if value is None else str(value).strip()
    return None


def sample_value(item: Dict[str, Any]) -> str:
    source = item["source"]
    if source["type"] == "static":
        return source["value"]
    if source["type"] == "serial":
        return serial_value(source, 0)
    if item.get("t") == "barcode" and item.get("symbology") == "ean13":
        return "590123412345"
    return "00000000"


def code_value(item: Dict[str, Any], row: Optional[Dict[str, Any]], page_index: int, serial: Any, preview: bool) -> str:
    source = item["source"]
    if source["type"] == "static":
        return source["value"]
    if source["type"] == "serial":
        return serial_value(source, page_index, serial)
    value = _row_get(row, source["column"])
    if value is None or value == "":
        return sample_value(item) if (preview and row is None) else ""
    return value


# ---------------------------------------------------------------------------
# Prefill value normalisation
# ---------------------------------------------------------------------------

_DATE_PATTERNS = [
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T].*)?$"), ("Y", "M", "D")),
    (re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$"), ("D", "M", "Y")),
    (re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2})$"), ("D", "M", "Y")),
]


def date_digits(value: str, fmt: str) -> Optional[str]:
    """Digits for ``fmt`` (e.g. DDMMYYYY) from '15/08/2010', '2010-08-15' or raw digits.

    None when the value is not a date in a known layout or not a real calendar
    date (31/02, 29/02 outside a leap year, month 13...).
    """
    fields = _date_fields(value, fmt)
    if fields is None:
        return None
    digits, day, month, year = fields
    return digits if _real_date(day, month, year) else None


def _real_date(day: Optional[int], month: Optional[int], year: Optional[int]) -> bool:
    """True for a day that exists (a sheet without a year accepts 29/02)."""
    if month is not None and not 1 <= month <= 12:
        return False
    if day is None:
        return True
    if month is None:
        return 1 <= day <= 31
    return 1 <= day <= calendar.monthrange(year if year else 2000, month)[1]


def _date_fields(value: str, fmt: str) -> Optional[Tuple[str, Optional[int], Optional[int], Optional[int]]]:
    """(digits for ``fmt``, day, month, full year) read from a date value, unchecked; None when unreadable."""
    text = str(value or "").strip()
    if not text:
        return None
    parts: Optional[Dict[str, str]] = None
    for pattern, order in _DATE_PATTERNS:
        match = pattern.match(text)
        if match:
            parts = dict(zip(order, match.groups()))
            break
    tokens = re.findall(r"D+|M+|Y+", fmt.upper())
    if parts is None:
        # raw digits already in the sheet's layout, e.g. 07032009 for DDMMYYYY
        if not re.fullmatch(r"\d+", text) or len(text) != len(fmt):
            return None
        parts, position = {}, 0
        for token in tokens:
            parts[token[0]] = text[position: position + len(token)]
            position += len(token)
    out = ""
    for token in tokens:
        piece = parts.get(token[0], "")
        if token[0] == "Y" and len(token) == 2:
            piece = piece[-2:]
        elif token[0] == "Y" and len(token) == 4 and len(piece) == 2:
            piece = ("20" if int(piece) < 50 else "19") + piece
        out += piece.zfill(len(token))[-len(token):]
    day = int(parts["D"]) if parts.get("D") else None
    month = int(parts["M"]) if parts.get("M") else None
    year = None
    if parts.get("Y"):
        raw = parts["Y"]
        year = int(raw) if len(raw) == 4 else (2000 if int(raw) < 50 else 1900) + int(raw[-2:])
    return out, day, month, year


def prefill_chars(item: Dict[str, Any], value: str) -> Tuple[Optional[List[Optional[str]]], Optional[str]]:
    """Characters per grid position (None = blank) or (None, problem)."""
    kind = item["kind"]
    positions = item["positions"]
    count = len(positions)
    text = str(value or "").strip()
    if not text:
        return [None] * count, None
    if kind == "choice":
        options = positions[0]
        for option in options:
            if option.lower() == text.lower():
                return [option], None
        return None, f"'{text}' is not one of the options"
    if kind == "date":
        fmt = item.get("format") or "DDMMYYYY"
        digits = date_digits(text, fmt)
        if digits is None:
            if _date_fields(text, fmt) is not None:
                return None, f"'{text}' is not a real date (check the day and month)"
            return None, f"'{text}' is not a date in the {item.get('format')} layout"
        chars: List[Optional[str]] = list(digits)
    elif kind == "id":
        cleaned = re.sub(r"\s", "", text)
        if not cleaned.isdigit():
            return None, f"'{text}' contains characters other than digits"
        chars = list(cleaned)
    else:  # alpha
        cleaned = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").upper()
        cleaned = re.sub(r"[^A-Z ]", "", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        chars = [None if ch == " " else ch for ch in cleaned]
    if len(chars) > count:
        return None, f"'{text}' has {len(chars)} characters but the grid has {count}"
    align = item.get("align", "left")
    if align == "pad" and kind == "id":
        chars = ["0"] * (count - len(chars)) + chars
    elif align == "right":
        chars = [None] * (count - len(chars)) + chars
    else:
        chars = chars + [None] * (count - len(chars))
    for index, ch in enumerate(chars):
        if ch is not None and ch not in positions[index]:
            return None, f"'{text}': '{ch}' cannot be marked in position {index + 1}"
    return chars, None


# ---------------------------------------------------------------------------
# Fonts / Unicode
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Painter
# ---------------------------------------------------------------------------


def _rgb(hex_color: str) -> Tuple[float, float, float]:
    text = hex_color.lstrip("#")
    return int(text[0:2], 16) / 255.0, int(text[2:4], 16) / 255.0, int(text[4:6], 16) / 255.0


class Painter:
    def __init__(self, canvas, design: Dict[str, Any], lay: Dict[str, Any], asset_dir: Optional[Path],
                 placeholders: bool = False):
        self.c = canvas
        self.design = design
        self.lay = lay
        self.page_w, self.page_h = lay["page"]
        self.asset_dir = Path(asset_dir) if asset_dir else None
        self.ctx = lay["ctx"]
        self.ink = design["theme"]["ink"]
        # Dashed "LOGO" boxes for images without a picture: previews only, never on printed sheets.
        self.placeholders = placeholders
        self._image_cache: Dict[str, Any] = {}

    # coordinate helpers
    def X(self, x: float) -> float:
        return x * MM

    def Y(self, y: float) -> float:
        return (self.page_h - y) * MM

    def fill(self, hex_color: Optional[str]) -> None:
        if hex_color:
            self.c.setFillColorRGB(*_rgb(hex_color))

    def stroke(self, hex_color: Optional[str]) -> None:
        if hex_color:
            self.c.setStrokeColorRGB(*_rgb(hex_color))

    def dash(self, pattern: Optional[Sequence[float]]) -> None:
        self.c.setDash([v * MM for v in pattern] if pattern else [])

    # primitives
    def draw_shape(self, shape: Dict[str, Any]) -> None:
        kind = shape["t"]
        c = self.c
        if kind == "rect":
            stroke = 1 if shape.get("stroke") and shape.get("lw", 0) > 0 else 0
            fill = 1 if shape.get("fill") else 0
            if not stroke and not fill:
                return
            self.stroke(shape.get("stroke"))
            self.fill(shape.get("fill"))
            c.setLineWidth(shape.get("lw", 0.25) * MM)
            self.dash(shape.get("dash"))
            x, y, w, h, r = shape["x"], shape["y"], shape["w"], shape["h"], shape.get("r", 0)
            r = min(r, w / 2, h / 2)
            if shape.get("corners") == "top" and r > 0:
                c.roundRect(self.X(x), self.Y(y + h), w * MM, h * MM, r * MM, stroke=0, fill=fill)
                c.rect(self.X(x), self.Y(y + h), w * MM, min(h, max(r, h / 2)) * MM, stroke=0, fill=fill)
            elif r > 0:
                c.roundRect(self.X(x), self.Y(y + h), w * MM, h * MM, r * MM, stroke=stroke, fill=fill)
            else:
                c.rect(self.X(x), self.Y(y + h), w * MM, h * MM, stroke=stroke, fill=fill)
            if shape.get("dash"):
                self.dash(None)
        elif kind == "line":
            self.stroke(shape["color"])
            c.setLineWidth(shape.get("lw", 0.25) * MM)
            self.dash(shape.get("dash"))
            c.line(self.X(shape["x1"]), self.Y(shape["y1"]), self.X(shape["x2"]), self.Y(shape["y2"]))
            if shape.get("dash"):
                self.dash(None)
        elif kind == "circle":
            stroke = 1 if shape.get("stroke") and shape.get("lw", 0) > 0 else 0
            fill = 1 if shape.get("fill") else 0
            self.stroke(shape.get("stroke"))
            self.fill(shape.get("fill"))
            c.setLineWidth(shape.get("lw", 0.25) * MM)
            c.circle(self.X(shape["cx"]), self.Y(shape["cy"]), shape["r"] * MM, stroke=stroke, fill=fill)
        elif kind == "wedge":
            self.fill(shape["fill"])
            r = shape["r"] * MM
            cx, cy = self.X(shape["cx"]), self.Y(shape["cy"])
            c.wedge(cx - r, cy - r, cx + r, cy + r, shape["start"], shape["extent"], stroke=0, fill=1)
        elif kind == "text":
            self.draw_text(shape)
        elif kind == "bubble":
            self.draw_bubble(shape)
        elif kind == "image":
            self.draw_image(shape)
        elif kind == "barcode":
            self.draw_barcode(shape, shape["source"].get("value", ""))
        elif kind == "qr":
            self.draw_qr(shape, shape["source"].get("value", ""))

    def draw_text(self, shape: Dict[str, Any]) -> None:
        text, font = safe_text(shape["s"], shape["font"])
        size = shape["size"]
        self.fill(shape["color"])
        self.c.setFont(font, size)
        x, y = self.X(shape["x"]), self.Y(shape["y"])
        align = shape.get("align", "left")
        if align == "center":
            self.c.drawCentredString(x, y, text)
        elif align == "right":
            self.c.drawRightString(x, y, text)
        else:
            self.c.drawString(x, y, text)

    def draw_bubble(self, shape: Dict[str, Any]) -> None:
        c = self.c
        pal = self.ctx.pal
        d = shape["d"]
        cx, cy = self.X(shape["cx"]), self.Y(shape["cy"])
        c.setLineWidth(RING_PT if d >= 3.2 else RING_PT * 0.85)
        self.stroke(self.ink)
        c.setFillGray(1)
        c.circle(cx, cy, d / 2 * MM, stroke=1, fill=1)
        label = shape.get("label")
        if label:
            size = _label_size(d, label, self.ctx.regular)
            text, font = safe_text(label, self.ctx.regular)
            self.fill(pal.label)
            c.setFont(font, size)
            c.drawCentredString(cx, cy - cap_height(size) / 2 * MM, text)

    def draw_image(self, shape: Dict[str, Any]) -> None:
        c = self.c
        x, y, w, h = shape["x"], shape["y"], shape["w"], shape["h"]
        path = None
        if self.asset_dir and shape.get("asset"):
            candidate = self.asset_dir / Path(shape["asset"]).name
            if candidate.is_file():
                path = candidate
        if path is not None:
            try:
                from reportlab.lib.utils import ImageReader

                key = str(path)
                reader = self._image_cache.get(key)
                if reader is None:
                    reader = ImageReader(str(path))
                    self._image_cache[key] = reader
                c.drawImage(reader, self.X(x), self.Y(y + h), w * MM, h * MM, preserveAspectRatio=True,
                            anchor="c", mask="auto")
                return
            except Exception:
                pass
        if not self.placeholders:
            return  # no picture: nothing prints there
        # Placeholder: dashed box with "LOGO".
        self.stroke(shape.get("placeholder") or "#9CA3AF")
        c.setLineWidth(0.3 * MM)
        self.dash([1.2, 1.0])
        c.roundRect(self.X(x), self.Y(y + h), w * MM, h * MM, 1.2 * MM, stroke=1, fill=0)
        self.dash(None)
        size = max(5.0, min(10.0, h * 0.35 / (CAP * PT)))
        self.fill(shape.get("placeholder") or "#9CA3AF")
        c.setFont(shape.get("font") or "Helvetica-Bold", size)
        c.drawCentredString(self.X(x + w / 2), self.Y(y + h / 2 + cap_height(size) / 2), "LOGO")

    def draw_markers(self) -> None:
        from src.design.compile import MARKER_RADII

        c = self.c
        radius = self.lay["markerSize"] / 2.0
        for cx, cy in self.lay["markers"]:
            for index, factor in enumerate(MARKER_RADII):
                c.setFillGray(0 if index % 2 == 0 else 1)
                c.circle(self.X(cx), self.Y(cy), radius * factor * MM, stroke=0, fill=1)

    def draw_barcode(self, item: Dict[str, Any], value: str) -> None:
        if not value:
            return
        symbology = item["symbology"]
        try:
            bars, total = symbols.barcode_bars(symbology, value)
        except symbols.SymbolError:
            return
        c = self.c
        x, y, w, h = item["x"], item["y"], item["w"], item["h"]
        human = item.get("humanReadable", True)
        bar_h = h - (symbols.HR_TEXT_H if human else 0.0)
        module = symbols.fit_module(symbology, total, w, item.get("quiet", 3.0))
        if module <= 0:
            return
        width = total * module
        x0 = x + (w - width) / 2.0
        guard_ext = 1.6 if (symbology == "ean13" and human) else 0.0
        c.setFillGray(0)
        reduction = min(BAR_WIDTH_REDUCTION * module, 0.05)  # compensates ink spread / scanner blur
        rects = []
        for start, length, guard in bars:
            extra = guard_ext if guard else 0.0
            rects.append((x0 + start * module + reduction / 2, y, length * module - reduction, bar_h + extra))
        self.fill_rects(rects)
        if human:
            shown = symbols.expected_text(symbology, value)
            font = "Helvetica"
            size = 7.0
            if symbology == "ean13":
                size = min(7.5, 6 * module / (0.6 * PT) * 0.95)
                base = y + h - 0.45
                c.setFont(font, size)
                c.drawRightString(self.X(x0 - 0.6), self.Y(base), shown[0])
                c.drawCentredString(self.X(x0 + 24 * module), self.Y(base), shown[1:7])
                c.drawCentredString(self.X(x0 + 71 * module), self.Y(base), shown[7:])
                return
            text, font = safe_text(shown, font)
            measured = text_width(text, font, size)
            if measured > width and measured > 0:
                size = max(4.0, size * width / measured)
            c.setFont(font, size)
            c.drawCentredString(self.X(x + w / 2.0), self.Y(y + h - 0.55), text)

    def draw_qr(self, item: Dict[str, Any], value: str) -> None:
        if not value:
            return
        try:
            matrix = symbols.qr_matrix(value, item.get("level", "M"))
        except Exception:
            return
        c = self.c
        count = len(matrix)
        module = item["size"] / float(count)
        x, y = item["x"], item["y"]
        c.setFillGray(0)
        seam = 0.02  # tiny overlap so anti-aliased renderers show no hairline gaps between rows
        rects = []
        for r, row in enumerate(matrix):
            for start, length in symbols.run_lengths(row):
                rects.append((x + start * module, y + r * module, length * module, module + seam))
        self.fill_rects(rects)

    def fill_rects(self, rects: Sequence[Tuple[float, float, float, float]]) -> None:
        """Fill many (x, y_top, w, h) mm rectangles with the current fill colour as ONE path."""
        if not rects:
            return
        c = self.c
        code = getattr(c, "_code", None)
        if not isinstance(code, list):  # pragma: no cover - reportlab internals changed
            for x, y, w, h in rects:
                c.rect(self.X(x), self.Y(y + h), w * MM, h * MM, stroke=0, fill=1)
            return
        page_h = self.page_h
        parts = [
            f"{x * MM:.3f} {(page_h - y - h) * MM:.3f} {w * MM:.3f} {h * MM:.3f} re"
            for x, y, w, h in rects
        ]
        parts.append("f")
        code.append("\n".join(parts))

    def draw_prefill(self, item: Dict[str, Any], row: Optional[Dict[str, Any]]) -> Optional[str]:
        value = _row_get(row, item["column"])
        if not value:
            return None
        chars, problem = prefill_chars(item, value)
        if chars is None:
            return problem
        c = self.c
        c.setFillGray(0.08)
        boxes = item.get("boxes") or []
        for index, ch in enumerate(chars):
            if ch is None:
                continue
            cx, cy, d = item["positions"][index][ch]
            c.circle(self.X(cx), self.Y(cy), d * FILL_RATIO * MM, stroke=0, fill=1)
        if boxes:
            self.fill(self.ink)
            for index, ch in enumerate(chars):
                if ch is None or index >= len(boxes):
                    continue
                bx, by, bw, bh = boxes[index]
                size = min(bh * 0.62 / (CAP * PT), 12.0)
                c.setFont(self.ctx.bold, size)
                c.drawCentredString(self.X(bx + bw / 2), self.Y(by + bh / 2 + cap_height(size) / 2), ch)
        return None

    def draw_vtext(self, item: Dict[str, Any], values: Dict[str, str], keep_missing: bool) -> None:
        def replace(match):
            key = match.group(1)
            if key in values:
                return values[key]
            lowered = key.strip().lower()
            for name, value in values.items():
                if name.strip().lower() == lowered:
                    return value
            return match.group(0) if keep_missing else ""

        text = PLACEHOLDER.sub(replace, item["template"])
        for shape in text_block(item["x"], item["y"], item["w"], item["h"], text, item["font"], item["size"],
                                item["color"], item["align"], item["valign"]):
            self.draw_text(shape)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def render_pdf(
    document_or_design: Dict[str, Any],
    out_path_or_buffer: Union[str, os.PathLike, io.IOBase],
    rows: Optional[Sequence[Dict[str, Any]]] = None,
    copies: int = 1,
    serial: Any = None,
    progress: Optional[Callable[[int, int], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
    asset_dir: Optional[Union[str, os.PathLike]] = None,
    preview: bool = False,
    title: Optional[str] = None,
    page_offset: int = 0,
    total_pages: Optional[int] = None,
    placeholders: Optional[bool] = None,
    copy_offset: int = 0,
) -> Dict[str, Any]:
    """Render the sheet to a vector PDF.

    * ``rows``    mail-merge data (list of dicts, all strings). One page per row
                  (times ``copies``). Without rows: ``copies`` blank pages.
    * ``serial``  overrides serial sources: an int start number or a dict with
                  any of ``prefix``, ``start``, ``digits``, ``step``. Serials
                  advance by one step per page.
    * ``progress(done, total)`` is called while rendering; ``cancel()`` is
      polled every page and aborts with ``PrintCancelled``.
    * ``preview`` draws sample barcodes/QR codes and keeps ``{placeholders}``
      when there is no data row.
    * ``page_offset`` / ``total_pages`` render a slice of a larger job (print
      preview of page N): serials, ``{page}`` and ``{pages}`` follow the job;
      ``copy_offset`` is the copy that page is (``{copy}``, inspection D7).
    * ``placeholders`` draws a dashed "LOGO" box where an image element has no
      picture (default: same as ``preview``). Without it nothing is drawn there,
      as on a printed sheet.

    Returns ``{"pages", "seconds", "problems"}``.
    """
    from reportlab.pdfgen import canvas as rl_canvas

    started = time.perf_counter()
    design = design_of(document_or_design)
    if asset_dir is None and isinstance(document_or_design, dict) and document_or_design.get("_asset_dir"):
        asset_dir = document_or_design["_asset_dir"]
    lay = layout_design(design, normalized=True)
    page_w, page_h = lay["page"]
    plan = page_plan(rows, copies)
    total = len(plan)
    canvas = rl_canvas.Canvas(out_path_or_buffer, pagesize=(page_w * MM, page_h * MM), pageCompression=1)
    canvas.setTitle(title or design.get("name") or "CRATOR answer sheet")
    canvas.setAuthor("CRATOR")
    canvas.setCreator("CRATOR sheet designer")
    painter = Painter(canvas, design, lay, Path(asset_dir) if asset_dir else None,
                      placeholders=preview if placeholders is None else placeholders)

    canvas.beginForm(FORM_NAME, 0, 0, page_w * MM, page_h * MM)
    for item in lay["elements"]:
        for shape in item.shapes:
            painter.draw_shape(shape)
    painter.draw_markers()
    canvas.endForm()

    variable = [(item.element, var) for item in lay["elements"] for var in item.variable]
    first_serial = None
    for _el, var in variable:
        if var.get("source", {}).get("type") == "serial":
            first_serial = var["source"]
            break
    problems: List[Dict[str, Any]] = []
    step = max(1, total // 200)
    for local_index, (row, copy) in enumerate(plan):
        if cancel is not None and cancel():
            raise PrintCancelled()
        page_index = page_offset + local_index
        canvas.doForm(FORM_NAME)
        builtins = {
            "page": str(page_index + 1),
            "pages": str(total_pages or total),
            "copy": str(copy + 1 + copy_offset),
            "serial": serial_value(first_serial or {"digits": 6}, page_index, serial),
        }
        for el, var in variable:
            kind = var["t"]
            if kind == "barcode":
                painter.draw_barcode(var, code_value(var, row, page_index, serial, preview))
            elif kind == "qr":
                painter.draw_qr(var, code_value(var, row, page_index, serial, preview))
            elif kind == "prefill":
                problem = painter.draw_prefill(var, row)
                if problem and len(problems) < 200:
                    problems.append({"page": page_index + 1, "element": el["id"], "message": problem})
            elif kind == "vtext":
                values = dict(builtins)
                if row:
                    values.update({str(k): "" if v is None else str(v) for k, v in row.items()})
                painter.draw_vtext(var, values, keep_missing=preview and row is None)
        canvas.showPage()
        if progress is not None and ((local_index + 1) % step == 0 or local_index + 1 == total):
            progress(local_index + 1, total)
    canvas.save()
    return {"pages": total, "seconds": round(time.perf_counter() - started, 3), "problems": problems}


def rasterize(pdf: Union[bytes, str, os.PathLike], dpi: float = 200.0, grayscale: bool = True,
              pages: Optional[Iterable[int]] = None) -> List[np.ndarray]:
    """Render PDF pages to numpy images (gray uint8 or BGR uint8)."""
    import pypdfium2 as pdfium

    from src.utils.pdfium_lock import PDFIUM_LOCK

    source = pdf if isinstance(pdf, (bytes, bytearray)) else str(pdf)
    with PDFIUM_LOCK:  # PDFium is not thread-safe (concurrent previews crashed the agent)
        document = pdfium.PdfDocument(source)
        try:
            indices = list(pages) if pages is not None else list(range(len(document)))
            images = []
            for index in indices:
                page = document[index]
                bitmap = page.render(scale=dpi / 72.0, grayscale=grayscale)
                array = bitmap.to_numpy().copy()
                if not grayscale and array.ndim == 3 and array.shape[2] == 4:
                    array = array[:, :, :3].copy()
                images.append(array)
                page.close()
            return images
        finally:
            document.close()


def render_pdf_bytes(document_or_design: Dict[str, Any], **kwargs) -> bytes:
    buffer = io.BytesIO()
    render_pdf(document_or_design, buffer, **kwargs)
    return buffer.getvalue()


def render_page_png(
    document: Dict[str, Any],
    width: int = 520,
    row: Optional[Dict[str, Any]] = None,
    asset_dir: Optional[Union[str, os.PathLike]] = None,
    preview: bool = True,
    page_index: int = 0,
    serial: Any = None,
    total_pages: Optional[int] = None,
    placeholders: Optional[bool] = None,
    copy_index: int = 0,
) -> np.ndarray:
    """One page rendered to a BGR numpy image ``width`` pixels wide.

    ``page_index`` / ``serial`` / ``total_pages`` / ``copy_index`` show page N of a print job.
    ``placeholders`` as in ``render_pdf`` (default: same as ``preview``).
    """
    design = design_of(document)
    page_w, _page_h = page_size(design)
    data = render_pdf_bytes(design, rows=[row] if row else None, copies=1, asset_dir=asset_dir, preview=preview,
                            serial=serial, page_offset=page_index, total_pages=total_pages, placeholders=placeholders,
                            copy_offset=copy_index)
    dpi = width / (page_w / 25.4)
    image = rasterize(data, dpi=dpi, grayscale=False, pages=[0])[0]
    if image.shape[1] != width:
        import cv2

        height = int(round(image.shape[0] * width / float(image.shape[1])))
        image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
    return image


def render_reference(document: Dict[str, Any], asset_dir: Optional[Union[str, os.PathLike]] = None,
                     row: Optional[Dict[str, Any]] = None) -> np.ndarray:
    """The page cropped to the marker-centre frame and resized to pageDimensions (BGR).

    This is the 'aligned sheet' the review / drawer UI shows under overlays.
    """
    import cv2

    from src.design.compile import template_frame

    design = design_of(document)
    frame = template_frame(design)
    page_w, page_h = page_size(design)
    dpi = 2.2 * frame["kx"] * 25.4  # oversample, then area-resize
    # As the printed sheet looks: no "LOGO" box where an image has no picture.
    data = render_pdf_bytes(design, rows=[row] if row else None, asset_dir=asset_dir, preview=True, placeholders=False)
    image = rasterize(data, dpi=dpi, grayscale=False, pages=[0])[0]
    scale_x = image.shape[1] / page_w
    scale_y = image.shape[0] / page_h
    out_w, out_h = int(frame["width"]), int(frame["height"])
    x0, x1 = int(round(frame["x0"] * scale_x)), int(round(frame["x1"] * scale_x))
    y0, y1 = int(round(frame["y0"] * scale_y)), int(round(frame["y1"] * scale_y))
    crop = image[y0:y1, x0:x1]
    return cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_AREA)
