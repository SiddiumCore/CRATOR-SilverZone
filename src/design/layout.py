"""Geometry of every printed mark, in millimetres (origin top-left of the page).

This module is the single source of truth shared by:

* ``model.element_bounds`` / ``model.lint``  (bounds, spacing, read areas)
* ``compile``                                 (bubble fields and zones -> template)
* ``render``                                  (what is drawn where)
* the round-trip tests                        (where a student fills a bubble)

Each element is laid out into an ``ElementLayout`` holding static drawing
primitives (plain dicts), bubbles, bubble-field specs, zone specs and the
variable (per-page) items: placeholder text, barcodes, QR codes, prefills.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src.design.model import (
    BUBBLE_TYPES,
    DEFAULT_THEME,
    DIGITS,
    LETTERS,
    MCQ_TYPES,
    ZONE_TYPES,
    DesignError,
    date_columns,
    marker_centres,
    marker_frame,
    normalize_design,
    page_size,
)

PT = 25.4 / 72.0  # millimetres per point
CAP = 0.718  # Helvetica cap height (em)

TITLE_H = 5.0  # title band height
TITLE_SIZE = 7.2  # pt
PAD_X = 2.2  # frame side padding
PAD_TOP = 1.6
PAD_BOTTOM = 1.8
WRITE_H = 6.4  # write-in box height
WRITE_GAP = 1.4
RING_PT = 0.7  # bubble outline width in points
LABEL_TINT = 0.30  # accent tint of letters inside bubbles (stays lighter than grey 180 when scanned)

PLACEHOLDER = re.compile(r"\{([^{}]+)\}")

FONT_FAMILIES = {
    "Helvetica": ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"),
    "Times-Roman": ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"),
    "Courier": ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"),
}


# ---------------------------------------------------------------------------
# Colours and text metrics
# ---------------------------------------------------------------------------


def _rgb(hex_color: str) -> Tuple[int, int, int]:
    text = hex_color.lstrip("#")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def _hex(rgb: Sequence[float]) -> str:
    return "#" + "".join(f"{int(round(max(0, min(255, v)))):02X}" for v in rgb)


def tint(hex_color: str, amount: float) -> str:
    """Blend ``hex_color`` over white: amount 1 = colour, 0 = white."""
    r, g, b = _rgb(hex_color)
    return _hex([255 - amount * (255 - r), 255 - amount * (255 - g), 255 - amount * (255 - b)])


def luminance(hex_color: str) -> float:
    r, g, b = _rgb(hex_color)
    return 0.299 * r + 0.587 * g + 0.114 * b


def font_names(theme: Dict[str, Any]) -> Tuple[str, str, str, str]:
    return FONT_FAMILIES.get(theme.get("font", "Helvetica"), FONT_FAMILIES["Helvetica"])


def pick_font(theme: Dict[str, Any], bold: bool = False, italic: bool = False) -> str:
    regular, bold_font, italic_font, both = font_names(theme)
    if bold and italic:
        return both
    if bold:
        return bold_font
    if italic:
        return italic_font
    return regular


_WIDTH_CACHE: Dict[Tuple[str, str, float], float] = {}


def text_width(text: str, font: str, size: float) -> float:
    """Width in mm of ``text`` at ``size`` pt."""
    key = (text, font, size)
    cached = _WIDTH_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        from reportlab.pdfbase.pdfmetrics import stringWidth

        from src.design.fonts import safe_text

        shown, used_font = safe_text(text, font)
        width = stringWidth(shown, used_font, size) * PT
    except Exception:
        width = len(text) * size * 0.56 * PT
    if len(_WIDTH_CACHE) < 50000:
        _WIDTH_CACHE[key] = width
    return width


def cap_height(size: float) -> float:
    return size * CAP * PT


def wrap_text(text: str, font: str, size: float, width: float) -> List[str]:
    """Greedy word wrap to ``width`` mm (long words are split)."""
    lines: List[str] = []
    for paragraph in str(text).split("\n"):
        words = paragraph.split(" ")
        current = ""
        for word in words:
            candidate = word if not current else current + " " + word
            if text_width(candidate, font, size) <= width or not current and text_width(word, font, size) <= width:
                current = candidate
                continue
            if current:
                lines.append(current)
            # split very long words
            while text_width(word, font, size) > width and len(word) > 1:
                cut = len(word)
                while cut > 1 and text_width(word[:cut], font, size) > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        lines.append(current)
    return lines


class Palette:
    def __init__(self, theme: Dict[str, Any]) -> None:
        self.theme = theme
        self.ink = theme["ink"]
        self.accent = theme["accent"]
        self.muted = tint(self.ink, 0.62)
        self.line = tint(self.ink, 0.32)
        self.band = tint(self.accent, 0.09)
        self.zebra = tint(self.accent, 0.045)
        self.writebox = tint(self.ink, 0.55)
        self.guide = tint(self.ink, 0.30)
        self.label = tint(self.accent, LABEL_TINT)
        self.separator = tint(self.accent, 0.55)


# ---------------------------------------------------------------------------
# Element layout container
# ---------------------------------------------------------------------------


class ElementLayout:
    def __init__(self, element: Dict[str, Any]) -> None:
        self.element = element
        self.bounds: Tuple[float, float, float, float] = (element["x"], element["y"], 0.0, 0.0)
        self.shapes: List[Dict[str, Any]] = []
        self.bubbles: List[Dict[str, Any]] = []
        self.fields: List[Dict[str, Any]] = []
        self.zones: List[Dict[str, Any]] = []
        self.variable: List[Dict[str, Any]] = []
        self.columns: List[str] = []
        self.question_count = 0
        self._spacings: List[Tuple[str, float]] = []

    @property
    def reads(self) -> bool:
        return bool(self.fields or self.zones)

    def spacings(self) -> List[Tuple[str, float]]:
        return list(self._spacings)

    def read_rects(self) -> List[Tuple[float, float, float, float]]:
        rects = []
        if self.bubbles:
            x0 = min(b["cx"] - b["d"] / 2 for b in self.bubbles)
            y0 = min(b["cy"] - b["d"] / 2 for b in self.bubbles)
            x1 = max(b["cx"] + b["d"] / 2 for b in self.bubbles)
            y1 = max(b["cy"] + b["d"] / 2 for b in self.bubbles)
            rects.append((x0, y0, x1 - x0, y1 - y0))
        rects.extend(tuple(zone["rect"]) for zone in self.zones)
        return rects

    # -- primitive helpers ---------------------------------------------------

    def rect(self, x, y, w, h, stroke=None, fill=None, lw=0.25, r=0.0, dash=None, corners="all"):
        self.shapes.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "stroke": stroke, "fill": fill,
                            "lw": lw, "r": r, "dash": dash, "corners": corners})

    def line(self, x1, y1, x2, y2, color, lw=0.25, dash=None):
        self.shapes.append({"t": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "lw": lw,
                            "dash": dash})

    def circle(self, cx, cy, r, stroke=None, fill=None, lw=0.25):
        self.shapes.append({"t": "circle", "cx": cx, "cy": cy, "r": r, "stroke": stroke, "fill": fill, "lw": lw})

    def text(self, x, y, s, font, size, color, align="left"):
        if s:
            self.shapes.append({"t": "text", "x": x, "y": y, "s": s, "font": font, "size": size, "color": color,
                                "align": align})

    def bubble(self, cx, cy, d, label=""):
        item = {"t": "bubble", "cx": cx, "cy": cy, "d": d, "label": label}
        self.shapes.append(item)
        self.bubbles.append(item)


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------


class Ctx:
    def __init__(self, theme: Dict[str, Any]) -> None:
        self.theme = {**DEFAULT_THEME, **(theme or {})}
        self.pal = Palette(self.theme)
        self.regular = pick_font(self.theme)
        self.bold = pick_font(self.theme, bold=True)
        self.inside_labels = self.theme.get("bubbleLabels", "inside") == "inside"


def _panel(lay: ElementLayout, ctx: Ctx, content_w: float, content_h: float, frame: Optional[bool] = None) -> Tuple[float, float]:
    """Frame + title band around a content box. Returns the content origin."""
    el = lay.element
    x, y = el["x"], el["y"]
    frame = el.get("frame", False) if frame is None else frame
    title = el.get("title") or ""
    pad = PAD_X if frame else 0.0
    band = TITLE_H if title else 0.0
    top_pad = PAD_TOP if frame else (0.6 if title else 0.0)
    bottom_pad = PAD_BOTTOM if frame else 0.0
    min_inner = (text_width(title, ctx.bold, TITLE_SIZE) + 2 * 2.2 - 2 * pad) if title else 0.0
    inner_w = max(content_w, min_inner)
    width = inner_w + 2 * pad
    height = band + top_pad + content_h + bottom_pad
    pal = ctx.pal
    if frame:
        if title:
            lay.rect(x, y, width, band, fill=pal.band, lw=0, r=1.6, corners="top")
        lay.rect(x, y, width, height, stroke=pal.line, lw=0.3, r=1.6)
        if title:
            lay.line(x, y + band, x + width, y + band, pal.line, lw=0.2)
    if title:
        tx = x + (2.2 if frame else 0.0)
        lay.text(tx, y + band / 2 + cap_height(TITLE_SIZE) / 2, title, ctx.bold, TITLE_SIZE, pal.accent)
    lay.bounds = (x, y, width, height)
    return x + pad + (inner_w - content_w) / 2.0, y + band + top_pad


def _label_size(d: float, label: str, font: str) -> float:
    size = d * 1.30
    width = text_width(label, font, size)
    limit = d * 0.62
    if width > limit and width > 0:
        size *= limit / width
    return size


def _numbers_size(row: float) -> float:
    return max(6.0, min(9.0, row * 1.18))


# ---------------------------------------------------------------------------
# Element layouts
# ---------------------------------------------------------------------------


def _layout_mcq(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    pal = ctx.pal
    d, p, r = el["bubble"], el["pitch"], el["row"]
    options = el["options"]
    m = len(options)
    total = el["questions"]
    start = el["start"]
    per_block = el["rowsPerBlock"] or int(math.ceil(total / float(el["columns"])))
    blocks = int(math.ceil(total / float(per_block)))
    across = min(el["columns"], blocks)
    block_rows = int(math.ceil(blocks / float(across)))
    gap = el["blockGap"]
    vgap = max(3.0, gap * 0.6)
    num_size = _numbers_size(r)
    last = start + total - 1
    nw = max(4.6, text_width(str(last), ctx.bold, num_size) + 2.6) if el["numbering"] else 0.0
    label_size = max(6.0, min(8.0, r * 1.05))
    lw = (el["labelWidth"] or 70.0) if el["rowLabels"] else 0.0
    head_size = max(5.6, min(7.0, p * 1.0))
    header_lines: List[List[str]] = []
    header_h = 0.0
    if el["header"]:
        if el["optionHeaders"]:
            header_lines = [wrap_text(h, ctx.bold, 5.6, p - 0.5) for h in el["optionHeaders"]]
            header_h = max(len(lines) for lines in header_lines) * 5.6 * PT * 1.15 + 1.8
        else:
            header_h = 4.2
    block_w = nw + lw + m * p
    block_h = header_h + per_block * r
    content_w = across * block_w + (across - 1) * gap
    content_h = block_rows * block_h + (block_rows - 1) * vgap
    ox, oy = _panel(lay, ctx, content_w, content_h)
    show = ctx.inside_labels and all(len(o) <= 2 for o in options)
    for b in range(blocks):
        col, brow = b % across, b // across
        bx = ox + col * (block_w + gap)
        by = oy + brow * (block_h + vgap)
        first = start + b * per_block
        rows = min(per_block, total - b * per_block)
        gx = bx + nw + lw  # first bubble column left edge
        if el["header"]:
            if header_lines:
                lead = 5.6 * PT * 1.15
                for k, lines in enumerate(header_lines):
                    cx = gx + p / 2 + k * p
                    top = by + header_h - 1.2 - (len(lines) - 1) * lead
                    for li, text in enumerate(lines):
                        lay.text(cx, top + li * lead, text, ctx.bold, 5.6, pal.muted, "center")
            else:
                for k, opt in enumerate(options):
                    lay.text(gx + p / 2 + k * p, by + header_h - 1.15, opt, ctx.bold, head_size, pal.muted, "center")
        if el["zebra"]:
            for g5 in range(0, rows, 5):
                if (g5 // 5) % 2 == 1:
                    lay.rect(bx, by + header_h + g5 * r, block_w, min(5, rows - g5) * r, fill=pal.zebra, lw=0)
        for j in range(rows):
            q = first + j
            cy = by + header_h + r / 2 + j * r
            if el["numbering"]:
                lay.text(bx + nw - 1.6, cy + cap_height(num_size) / 2, str(q), ctx.bold, num_size, pal.accent, "right")
            if el["rowLabels"]:
                index = q - start
                label = el["rowLabels"][index] if index < len(el["rowLabels"]) else ""
                if label:
                    lines = wrap_text(label, ctx.regular, label_size, lw - 2.0)
                    lead = label_size * PT * 1.12
                    if len(lines) > 2:
                        lines = lines[:2]
                        lines[1] = lines[1][:-1] + "…" if len(lines[1]) > 1 else lines[1]
                    top = cy + cap_height(label_size) / 2 - (len(lines) - 1) * lead / 2
                    for li, text in enumerate(lines):
                        lay.text(bx + nw + 0.4, top + li * lead, text, ctx.regular, label_size, pal.ink)
            for k, opt in enumerate(options):
                lay.bubble(gx + p / 2 + k * p, cy, d, opt if show else "")
        lay.fields.append({
            "key": f"b{b + 1}",
            "kind": el["type"],
            "axis": "rows",
            "rows": rows,
            "cols": m,
            "cx0": gx + p / 2,
            "cy0": by + header_h + r / 2,
            "d": d,
            "rowPitch": r,
            "colPitch": p,
            "values": list(options),
            "labels": {"prefix": el["prefix"], "start": first},
            "columns": [f"{el['prefix']}{first + j}" for j in range(rows)],
            "join": None,
            "multi": el["multi"],
            "role": el["role"],
            "required": el.get("required", False),
            "name": f"Questions {first}-{first + rows - 1}" if rows > 1 else f"Question {first}",
        })
        lay.columns.extend(f"{el['prefix']}{first + j}" for j in range(rows))
    if m > 1:
        lay._spacings.append(("Option pitch", p))
    if per_block > 1:
        lay._spacings.append(("Row pitch", r))
    lay.question_count = total if el["role"] == "question" else 0


def _layout_matrix(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    pal = ctx.pal
    d, p, r = el["bubble"], el["pitch"], el["row"]
    row_labels, col_labels = el["rows"], el["cols"]
    nr, nc = len(row_labels), len(col_labels)
    total, start = el["questions"], el["start"]
    across = min(el["columns"], total)
    block_rows = int(math.ceil(total / float(across)))
    gap = el["blockGap"]
    vgap = max(3.0, gap * 0.6)
    size = _numbers_size(r)
    head_size = max(5.6, min(7.0, p * 1.0))
    last_label = f"{el['prefix']}{start + total - 1}"
    lw = max(5.0, max(text_width(lab, ctx.bold, size) for lab in row_labels) + 3.0,
             text_width(last_label, ctx.bold, size) + 1.2 - p * 0.0)
    header_h = 4.6
    block_w = lw + nc * p
    block_h = header_h + nr * r
    content_w = across * block_w + (across - 1) * gap
    content_h = block_rows * block_h + (block_rows - 1) * vgap
    ox, oy = _panel(lay, ctx, content_w, content_h)
    show = ctx.inside_labels and all(len(c) <= 2 for c in col_labels)
    for qi in range(total):
        col, brow = qi % across, qi // across
        bx = ox + col * (block_w + gap)
        by = oy + brow * (block_h + vgap)
        number = start + qi
        label = f"{el['prefix']}{number}"
        lay.text(bx + 0.3, by + header_h - 1.15, label, ctx.bold, size, pal.accent)
        gx = bx + lw
        for k, name in enumerate(col_labels):
            lay.text(gx + p / 2 + k * p, by + header_h - 1.15, name, ctx.bold, head_size, pal.muted, "center")
        lay.line(bx, by + header_h, bx + block_w, by + header_h, pal.line, lw=0.2)
        for i, row_name in enumerate(row_labels):
            cy = by + header_h + r / 2 + i * r
            lay.text(bx + (lw - 1.2) / 2, cy + cap_height(size) / 2, row_name, ctx.bold, size, pal.ink, "center")
            for k, name in enumerate(col_labels):
                lay.bubble(gx + p / 2 + k * p, cy, d, name if show else "")
        columns = [f"{label}{row_name}" for row_name in row_labels]
        lay.fields.append({
            "key": f"q{number}",
            "kind": "matrix",
            "axis": "rows",
            "rows": nr,
            "cols": nc,
            "cx0": gx + p / 2,
            "cy0": by + header_h + r / 2,
            "d": d,
            "rowPitch": r,
            "colPitch": p,
            "values": list(col_labels),
            "labels": columns,
            "columns": columns,
            "join": None,
            "multi": True,
            "role": el["role"],
            "required": el.get("required", False),
            "name": f"Matrix {label}",
        })
        lay.columns.extend(columns)
    if nc > 1:
        lay._spacings.append(("Column pitch", p))
    if nr > 1:
        lay._spacings.append(("Row pitch", r))
    lay.question_count = total if el["role"] == "question" else 0


def _write_boxes(lay: ElementLayout, ctx: Ctx, x0: float, y: float, p: float, count: int) -> List[Tuple[float, float, float, float]]:
    boxes = []
    inset = min(0.45, p * 0.08)
    for i in range(count):
        bx = x0 + i * p + inset
        lay.rect(bx, y, p - 2 * inset, WRITE_H, stroke=ctx.pal.writebox, fill="#FFFFFF", lw=0.25, r=0.4)
        boxes.append((bx, y, p - 2 * inset, WRITE_H))
    return boxes


def _digit_grid(
    lay: ElementLayout,
    ctx: Ctx,
    ox: float,
    oy: float,
    values: List[List[str]],
    d: float,
    p: float,
    r: float,
    write_in: bool,
) -> Tuple[List[Dict[str, Tuple[float, float, float]]], List[Tuple[float, float, float, float]], float, float]:
    """Columns of bubbles (one column per position). Returns positions, write boxes, cx0, cy0."""
    boxes: List[Tuple[float, float, float, float]] = []
    if write_in:
        boxes = _write_boxes(lay, ctx, ox, oy, p, len(values))
    top = oy + (WRITE_H + WRITE_GAP if write_in else 0.0)
    positions: List[Dict[str, Tuple[float, float, float]]] = []
    for i, column in enumerate(values):
        cx = ox + p / 2 + i * p
        mapping = {}
        for j, value in enumerate(column):
            cy = top + r / 2 + j * r
            lay.bubble(cx, cy, d, value)
            mapping[value] = (cx, cy, d)
        positions.append(mapping)
    return positions, boxes, ox + p / 2, top + r / 2


def _layout_numeric(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    pal = ctx.pal
    d, p, r = el["bubble"], el["pitch"], el["row"]
    sign, before, after = el["sign"], el["before"], el["after"]
    values: List[List[str]] = ([["+", "-"]] if sign else []) + [list(DIGITS) for _ in range(before + after)]
    ncols = len(values)
    total, start = el["questions"], el["start"]
    across = min(el["columns"], total)
    block_rows = int(math.ceil(total / float(across)))
    gap = el["blockGap"]
    vgap = max(3.0, gap * 0.6)
    label_h = 4.4 if total > 1 else 0.0
    write_h = WRITE_H + WRITE_GAP if el["writeIn"] else 0.0
    rows = max(len(column) for column in values)
    block_w = ncols * p
    block_h = label_h + write_h + rows * r
    content_w = across * block_w + (across - 1) * gap
    content_h = block_rows * block_h + (block_rows - 1) * vgap
    ox, oy = _panel(lay, ctx, content_w, content_h)
    size = _numbers_size(r)
    decimal_index = (1 if sign else 0) + before
    for qi in range(total):
        col, brow = qi % across, qi // across
        bx = ox + col * (block_w + gap)
        by = oy + brow * (block_h + vgap)
        number = start + qi
        column_name = el["name"] if total == 1 else f"{el['prefix']}{number}"
        if label_h:
            lay.text(bx + block_w / 2, by + 3.2, f"{el['prefix']}{number}", ctx.bold, size, pal.accent, "center")
        positions, boxes, cx0, cy0 = _digit_grid(lay, ctx, bx, by + label_h, values, d, p, r, el["writeIn"])
        if after > 0 and decimal_index > 0:
            xd = bx + decimal_index * p
            if el["writeIn"]:
                lay.circle(xd, by + label_h + WRITE_H - 1.0, 0.55, fill=pal.ink, lw=0)
            top = by + label_h + write_h
            lay.line(xd, top + 0.3, xd, by + block_h - 0.3, pal.separator, lw=0.3, dash=[0.8, 0.8])
        join: Dict[str, Any] = {"column": column_name}
        if after > 0:
            join["literals"] = {str(decimal_index): "."}
        lay.fields.append({
            "key": f"q{number}" if total > 1 else "v",
            "kind": "numeric",
            "axis": "cols",
            "rows": rows,
            "cols": ncols,
            "cx0": cx0,
            "cy0": cy0,
            "d": d,
            "rowPitch": r,
            "colPitch": p,
            "values": values,
            "labels": None,
            "columns": [column_name],
            "join": join,
            "multi": False,
            "role": el["role"],
            "required": el.get("required", False),
            "name": column_name,
            "positions": positions,
        })
        lay.columns.append(column_name)
    lay._spacings += [("Column pitch", p), ("Row pitch", r)]
    lay.question_count = total if el["role"] == "question" else 0


def _layout_grid(lay: ElementLayout, ctx: Ctx) -> None:
    """id / alpha / date: columns of bubbles joined into one value."""
    el = lay.element
    pal = ctx.pal
    kind = el["type"]
    d, p, r = el["bubble"], el["pitch"], el["row"]
    segments: List[Tuple[str, int, int]] = []
    literals: Dict[str, str] = {}
    if kind == "id":
        values = [list(DIGITS) for _ in range(el["digits"])]
    elif kind == "alpha":
        values = [list(LETTERS) for _ in range(el["letters"])]
    else:
        values, segments = date_columns(el["format"], el)
        if el["separator"]:
            for token, first, length in segments[1:]:
                literals[str(first)] = el["separator"]
    ncols = len(values)
    rows = max(len(column) for column in values)
    seg_h = 3.8 if segments else 0.0
    write_h = WRITE_H + WRITE_GAP if el["writeIn"] else 0.0
    content_w = ncols * p
    content_h = seg_h + write_h + rows * r
    ox, oy = _panel(lay, ctx, content_w, content_h)
    if segments:
        for index, (token, first, length) in enumerate(segments):
            cx = ox + (first + length / 2.0) * p
            lay.text(cx, oy + 2.7, token, ctx.bold, 6.2, pal.muted, "center")
            if index > 0:
                xs = ox + first * p
                lay.line(xs, oy + 0.4, xs, oy + content_h, pal.separator, lw=0.3)
    positions, boxes, cx0, cy0 = _digit_grid(lay, ctx, ox, oy + seg_h, values, d, p, r, el["writeIn"])
    join: Dict[str, Any] = {"column": el["name"]}
    if kind == "alpha":
        join["blank"] = " "
    if literals:
        join["literals"] = literals
    lay.fields.append({
        "key": "v",
        "kind": kind,
        "axis": "cols",
        "rows": rows,
        "cols": ncols,
        "cx0": cx0,
        "cy0": cy0,
        "d": d,
        "rowPitch": r,
        "colPitch": p,
        "values": values if kind == "date" else values[0],
        "labels": None,
        "columns": [el["name"]],
        "join": join,
        "multi": False,
        "role": el["role"],
        "required": el.get("required", False),
        "name": el["name"],
        "positions": positions,
    })
    lay.columns.append(el["name"])
    if el.get("prefill"):
        lay.variable.append({
            "t": "prefill",
            "kind": kind,
            "column": el["prefill"]["column"],
            "align": el["prefill"]["align"],
            "positions": positions,
            "boxes": boxes,
            "format": el.get("format"),
            "element": el["id"],
        })
    if ncols > 1:
        lay._spacings.append(("Column pitch", p))
    lay._spacings.append(("Row pitch", r))


def _layout_choice(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    pal = ctx.pal
    d, p, r = el["bubble"], el["pitch"], el["row"]
    options = el["options"]
    m = len(options)
    mode = el["labels"]
    short = all(len(o) <= 2 for o in options)
    if mode == "auto":
        mode = "inside" if (short and ctx.inside_labels) else "beside"
    size = 7.5
    tw = max(text_width(o, ctx.regular, size) for o in options) if mode == "beside" else 0.0
    beside = mode == "beside"
    inside = mode == "inside"
    positions: Dict[str, Tuple[float, float, float]] = {}
    if el["orientation"] == "horizontal":
        cell = max(p, d + 1.3 + tw + 3.2) if beside else p
        last = (d + 0.4 + 1.3 + tw) if beside else p
        content_w = (m - 1) * cell + last
        content_h = max(r, d + 1.0)
        ox, oy = _panel(lay, ctx, content_w, content_h)
        cy = oy + content_h / 2
        for k, option in enumerate(options):
            cx = ox + (d / 2 + 0.2 if beside else p / 2) + k * cell
            lay.bubble(cx, cy, d, option if inside else "")
            if beside:
                lay.text(cx + d / 2 + 1.3, cy + cap_height(size) / 2, option, ctx.regular, size, pal.ink)
            positions[option] = (cx, cy, d)
        first = positions[options[0]]
        field = {"axis": "rows", "rows": 1, "cols": m, "cx0": first[0], "cy0": first[1],
                 "rowPitch": r, "colPitch": cell}
        if m > 1:
            lay._spacings.append(("Option pitch", cell))
    else:
        pitch = max(r, d + 1.5)
        content_w = (d + 0.4 + 1.3 + tw) if beside else max(p, d + 0.4)
        content_h = m * pitch
        ox, oy = _panel(lay, ctx, content_w, content_h)
        for i, option in enumerate(options):
            cx = ox + (d / 2 + 0.2 if beside else content_w / 2)
            cy = oy + pitch / 2 + i * pitch
            lay.bubble(cx, cy, d, option if inside else "")
            if beside:
                lay.text(cx + d / 2 + 1.3, cy + cap_height(size) / 2, option, ctx.regular, size, pal.ink)
            positions[option] = (cx, cy, d)
        first = positions[options[0]]
        field = {"axis": "cols", "rows": m, "cols": 1, "cx0": first[0], "cy0": first[1],
                 "rowPitch": pitch, "colPitch": p}
        if m > 1:
            lay._spacings.append(("Option pitch", pitch))
    lay.fields.append({
        "key": "v",
        "kind": "choice",
        **field,
        "d": d,
        "values": list(options),
        "labels": [el["name"]],
        "columns": [el["name"]],
        "join": None,
        "multi": False,
        "role": el["role"],
        "required": el.get("required", False),
        "name": el["name"],
        "positions": [positions],
    })
    lay.columns.append(el["name"])
    if el.get("prefill"):
        lay.variable.append({"t": "prefill", "kind": "choice", "column": el["prefill"]["column"],
                             "align": "left", "positions": [positions], "boxes": [], "element": el["id"]})


def _layout_barcode(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    _panel(lay, ctx, el["w"], el["h"], frame=False)
    x, y = el["x"], el["y"] + (TITLE_H + 0.6 if el["title"] else 0.0)
    item = {"t": "barcode", "x": x, "y": y, "w": el["w"], "h": el["h"], "quiet": el["quiet"],
            "symbology": el["symbology"], "source": el["source"], "humanReadable": el["humanReadable"],
            "element": el["id"], "name": el["name"]}
    if el["source"]["type"] == "static":
        lay.shapes.append(item)
    else:
        lay.variable.append(item)
    lay.zones.append({"key": "z", "kind": "barcode", "name": el["name"], "rect": (x, y, el["w"], el["h"]),
                      "symbology": el["symbology"], "required": el.get("required", True)})
    lay.columns.append(el["name"])


def _layout_qr(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    outer = el["size"] + 2 * el["quiet"]
    _panel(lay, ctx, outer, outer, frame=False)
    x, y = el["x"], el["y"] + (TITLE_H + 0.6 if el["title"] else 0.0)
    item = {"t": "qr", "x": x + el["quiet"], "y": y + el["quiet"], "size": el["size"], "level": el["level"],
            "source": el["source"], "element": el["id"], "name": el["name"]}
    if el["source"]["type"] == "static":
        lay.shapes.append(item)
    else:
        lay.variable.append(item)
    lay.zones.append({"key": "z", "kind": "qr", "name": el["name"], "rect": (x, y, outer, outer),
                      "required": el.get("required", True)})
    lay.columns.append(el["name"])


def _layout_icr(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    n, b, g = el["boxes"], el["box"], el["gap"]
    width = n * b + (n - 1) * g
    _panel(lay, ctx, width, b, frame=False)
    x, y = el["x"], el["y"] + (TITLE_H + 0.6 if el["title"] else 0.0)
    for i in range(n):
        lay.rect(x + i * (b + g), y, b, b, stroke=tint(ctx.pal.accent, 0.7), fill="#FFFFFF", lw=0.3, r=0.3)
    lay.zones.append({"key": "z", "kind": "icr", "name": el["name"], "rect": (x, y, width, b),
                      "boxes": n, "charset": el["charset"], "required": el.get("required", False)})
    lay.columns.append(el["name"])


def _layout_handwriting(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    _panel(lay, ctx, el["w"], el["h"], frame=False)
    x, y = el["x"], el["y"] + (TITLE_H + 0.6 if el["title"] else 0.0)
    w, h = el["w"], el["h"]
    lay.rect(x, y, w, h, stroke=ctx.pal.line, fill="#FFFFFF", lw=0.3, r=1.2)
    lines = el["lines"]
    if lines:
        spacing = h / lines
        for i in range(lines):
            base = y + spacing * (i + 0.78)
            lay.line(x + 2.5, base, x + w - 2.5, base, ctx.pal.guide, lw=0.2, dash=[0.6, 0.9])
    lay.zones.append({"key": "z", "kind": "handwriting", "name": el["name"], "rect": (x, y, w, h),
                      "engine": el["engine"], "charset": el.get("charset", "text"), "check": el.get("check") is True,
                      "outputs": [{"name": el["name"], "hint": el["hint"]}]})
    lay.columns.append(el["name"])


def _layout_box_capture(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    pal = ctx.pal
    _panel(lay, ctx, el["w"], el["h"], frame=False)
    x, y = el["x"], el["y"] + (TITLE_H + 0.6 if el["title"] else 0.0)
    w, h = el["w"], el["h"]
    size = 6.5
    if el["type"] == "photo":
        lay.rect(x, y, w, h, stroke=pal.line, fill="#FFFFFF", lw=0.3, r=0.8, dash=[1.4, 1.0])
        if el["caption"]:
            lines = wrap_text(el["caption"], ctx.regular, size, w - 4)
            lead = size * PT * 1.2
            top = y + h / 2 - (len(lines) - 1) * lead / 2 + cap_height(size) / 2
            for i, text in enumerate(lines):
                lay.text(x + w / 2, top + i * lead, text, ctx.regular, size, pal.muted, "center")
    else:
        lay.rect(x, y, w, h, stroke=pal.line, fill="#FFFFFF", lw=0.3, r=1.2)
        base = y + h - (5.0 if el["caption"] else 3.0)
        lay.line(x + 3, base, x + w - 3, base, pal.guide, lw=0.25, dash=[0.6, 0.9])
        if el["caption"]:
            lay.text(x + w / 2, base + 3.2, el["caption"], ctx.regular, size, pal.muted, "center")
    if el["capture"]:
        lay.zones.append({"key": "z", "kind": "image", "name": el["name"], "rect": (x, y, w, h),
                          "required": False})
        lay.columns.append(el["name"])


def text_block(
    x: float, y: float, w: float, h: float, text: str, font: str, size: float, color: str,
    align: str = "left", valign: str = "middle", leading: float = 1.2, wrap: bool = True,
) -> List[Dict[str, Any]]:
    """Text primitives for a (multi-line) text box."""
    lines = wrap_text(text, font, size, w) if wrap else str(text).split("\n")
    lead = size * PT * leading
    block = cap_height(size) + (len(lines) - 1) * lead
    if valign == "top":
        top = y + cap_height(size) + 0.3
    elif valign == "bottom":
        top = y + h - block + cap_height(size) - 0.3
    else:
        top = y + (h - block) / 2 + cap_height(size)
    ax = {"left": x, "center": x + w / 2, "right": x + w}[align]
    return [{"t": "text", "x": ax, "y": top + i * lead, "s": line, "font": font, "size": size, "color": color,
             "align": align} for i, line in enumerate(lines) if line]


def _layout_text(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    ox, oy = _panel(lay, ctx, el["w"], el["h"], frame=False)
    font = pick_font(ctx.theme, el["bold"], el["italic"])
    color = el["color"] or ctx.pal.ink
    params = {"x": ox, "y": oy, "w": el["w"], "h": el["h"], "font": font, "size": el["fontSize"],
              "color": color, "align": el["align"], "valign": el["valign"]}
    if PLACEHOLDER.search(el["text"]):
        lay.variable.append({"t": "vtext", "template": el["text"], **params, "element": el["id"]})
    else:
        lay.shapes.extend(text_block(text=el["text"], **params))


def _layout_instructions(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    ox, oy = _panel(lay, ctx, el["w"], el["h"], frame=False)
    pal = ctx.pal
    size = el["fontSize"]
    color = el["color"] or pal.ink
    pad = 0.0
    if el["fill"]:
        lay.rect(ox, oy, el["w"], el["h"], fill=el["fill"], lw=0, r=1.2)
        pad = 2.0
    lead = size * PT * 1.28
    y = oy + pad + cap_height(size) + 0.2
    bullet_w = text_width("• ", ctx.regular, size) + 0.4
    guide_h = 8.0 if el.get("markingGuide") else 0.0
    bottom = oy + el["h"] - pad - guide_h + 0.01
    if guide_h:
        _marking_guide(lay, ctx, ox + pad, oy + el["h"] - pad - guide_h, el["w"] - 2 * pad, guide_h)
    for paragraph in el["text"].split("\n"):
        stripped = paragraph.strip()
        if not stripped:
            y += lead * 0.5
            continue
        bullet = el.get("bullets", True)
        for marker in ("- ", "* ", "• "):
            if stripped.startswith(marker):
                stripped = stripped[len(marker):]
                bullet = True
        # The indent follows this paragraph's bullet: a "- " line in a box without bullets used to
        # print its bullet over the first letter (inspection D8, 24 Oct 2026).
        indent = bullet_w if bullet else 0.0
        lines = wrap_text(stripped, ctx.regular, size, el["w"] - 2 * pad - indent)
        for index, text in enumerate(lines):
            if y > bottom:
                break
            if index == 0 and bullet:
                lay.text(ox + pad, y, "•", ctx.bold, size, pal.accent)
            lay.text(ox + pad + (indent if bullet or indent else 0.0), y, text, ctx.regular, size, color)
            y += lead
        y += lead * 0.18


def _marking_guide(lay: ElementLayout, ctx: Ctx, x: float, y: float, w: float, h: float) -> None:
    """'Correct' / 'Wrong' marking examples on one line."""
    pal = ctx.pal
    d = min(4.2, h - 3.0)
    size = 6.6
    cy = y + h / 2 + 0.3
    base = cy + cap_height(size) / 2
    lay.line(x, y + 0.6, x + w, y + 0.6, pal.line, lw=0.2)
    cursor = x
    lay.text(cursor, base, "CORRECT", ctx.bold, size, pal.ink)
    cursor += text_width("CORRECT", ctx.bold, size) + 1.6 + d / 2
    lay.circle(cursor, cy, d / 2, stroke=ctx.pal.ink, fill="#000000", lw=0.25)
    cursor += d / 2 + 4.0
    lay.text(cursor, base, "WRONG", ctx.bold, size, pal.ink)
    cursor += text_width("WRONG", ctx.bold, size) + 1.6 + d / 2
    stroke = "#000000"
    r = d / 2
    for kind in ("tick", "cross", "dot", "half"):
        if cursor + r > x + w:
            break
        lay.circle(cursor, cy, r, stroke=pal.ink, fill="#FFFFFF", lw=0.25)
        if kind == "tick":
            lay.line(cursor - r * 0.5, cy, cursor - r * 0.1, cy + r * 0.45, stroke, lw=0.35)
            lay.line(cursor - r * 0.1, cy + r * 0.45, cursor + r * 0.6, cy - r * 0.5, stroke, lw=0.35)
        elif kind == "cross":
            lay.line(cursor - r * 0.5, cy - r * 0.5, cursor + r * 0.5, cy + r * 0.5, stroke, lw=0.35)
            lay.line(cursor - r * 0.5, cy + r * 0.5, cursor + r * 0.5, cy - r * 0.5, stroke, lw=0.35)
        elif kind == "dot":
            lay.circle(cursor, cy, r * 0.28, fill=stroke, lw=0)
        else:
            lay.shapes.append({"t": "wedge", "cx": cursor, "cy": cy, "r": r * 0.92, "start": 90, "extent": 180,
                               "fill": stroke})
        cursor += d + 1.8


def _layout_image(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    ox, oy = _panel(lay, ctx, el["w"], el["h"], frame=False)
    lay.shapes.append({"t": "image", "x": ox, "y": oy, "w": el["w"], "h": el["h"], "asset": el["asset"],
                       "placeholder": ctx.pal.line, "font": ctx.bold})


def _layout_line(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    color = el["color"] or ctx.pal.line
    lay.line(el["x"], el["y"], el["x2"], el["y2"], color, lw=el["width"], dash=[1.2, 1.0] if el["dash"] else None)
    half = el["width"] / 2
    x0, x1 = sorted((el["x"], el["x2"]))
    y0, y1 = sorted((el["y"], el["y2"]))
    lay.bounds = (x0 - half, y0 - half, x1 - x0 + 2 * half, y1 - y0 + 2 * half)


def _layout_box(lay: ElementLayout, ctx: Ctx) -> None:
    el = lay.element
    ox, oy = _panel(lay, ctx, el["w"], el["h"], frame=False)
    stroke = (el["color"] or ctx.pal.line) if el["strokeWidth"] > 0 else None
    lay.rect(ox, oy, el["w"], el["h"], stroke=stroke, fill=el["fill"], lw=el["strokeWidth"], r=el["radius"],
             dash=[1.2, 1.0] if el["dash"] else None)


_LAYOUTS = {
    "mcq": _layout_mcq,
    "truefalse": _layout_mcq,
    "integer": _layout_mcq,
    "matrix": _layout_matrix,
    "numeric": _layout_numeric,
    "id": _layout_grid,
    "alpha": _layout_grid,
    "date": _layout_grid,
    "choice": _layout_choice,
    "barcode": _layout_barcode,
    "qr": _layout_qr,
    "icr": _layout_icr,
    "handwriting": _layout_handwriting,
    "signature": _layout_box_capture,
    "photo": _layout_box_capture,
    "text": _layout_text,
    "instructions": _layout_instructions,
    "image": _layout_image,
    "line": _layout_line,
    "box": _layout_box,
}


def layout_element(el: Dict[str, Any], theme: Optional[Dict[str, Any]] = None, ctx: Optional[Ctx] = None) -> ElementLayout:
    """Lay out one NORMALISED element."""
    ctx = ctx or Ctx(theme or DEFAULT_THEME)
    lay = ElementLayout(el)
    _LAYOUTS[el["type"]](lay, ctx)
    return lay


def layout_design(design: Dict[str, Any], normalized: bool = False) -> Dict[str, Any]:
    """Lay out a whole design. Returns page/frame/markers and one ElementLayout per element."""
    design = design if normalized else normalize_design(design)
    ctx = Ctx(design["theme"])
    elements = [layout_element(el, ctx=ctx) for el in design["elements"]]
    return {
        "design": design,
        "page": page_size(design),
        "frame": marker_frame(design),
        "markers": marker_centres(design),
        "markerSize": float(design["markers"]["size"]),
        "ctx": ctx,
        "elements": elements,
    }


def layout_json(design: Dict[str, Any]) -> Dict[str, Any]:
    """JSON-friendly geometry for live previews in the UI (all mm)."""
    lay = layout_design(design)
    ctx = lay["ctx"]
    pal = ctx.pal
    out = {
        "page": {"width": lay["page"][0], "height": lay["page"][1]},
        "frame": list(lay["frame"]),
        "markers": [{"cx": cx, "cy": cy, "size": lay["markerSize"]} for cx, cy in lay["markers"]],
        "palette": {"ink": pal.ink, "accent": pal.accent, "label": pal.label, "line": pal.line, "muted": pal.muted},
        "elements": [],
    }
    for item in lay["elements"]:
        shapes = []
        for shape in item.shapes:
            if shape["t"] in ("barcode", "qr"):
                continue
            if shape["t"] == "bubble" and shape.get("label"):
                shape = dict(shape, ls=_label_size(shape["d"], shape["label"], ctx.regular))
            shapes.append(shape)
        # Placeholder text ({Column}, {page}, ...) is drawn as written so the editor shows it.
        for var in item.variable:
            if var["t"] == "vtext":
                shapes.extend(text_block(var["x"], var["y"], var["w"], var["h"], var["template"], var["font"],
                                         var["size"], var["color"], var["align"], var["valign"]))
        out["elements"].append({
            "id": item.element["id"],
            "type": item.element["type"],
            "bounds": list(item.bounds),
            "columns": list(item.columns),
            "bubbles": [{"cx": b["cx"], "cy": b["cy"], "d": b["d"], "label": b["label"]} for b in item.bubbles],
            "zones": [{"kind": z["kind"], "name": z["name"], "rect": list(z["rect"])} for z in item.zones],
            "shapes": shapes,
            "prefill": [var["column"] for var in item.variable if var["t"] == "prefill"],
        })
    return out


def bubble_map(design: Dict[str, Any]) -> Dict[str, Any]:
    """Printed bubble centres per output column (used by tests and print previews).

    ``{column: {"joined": False, "values": {value: (cx, cy, d)}}}`` for single
    answers, ``{column: {"joined": True, "positions": [{value: (cx, cy, d)}, ...],
    "literals": {...}}}`` for id/alpha/date/numeric grids. All in mm.
    """
    lay = layout_design(design)
    result: Dict[str, Any] = {}
    for item in lay["elements"]:
        for field in item.fields:
            if field["join"] is not None:
                result[field["columns"][0]] = {
                    "joined": True,
                    "positions": field["positions"],
                    "literals": dict(field["join"].get("literals") or {}),
                    "kind": field["kind"],
                }
                continue
            if field.get("positions") is not None and field["kind"] == "choice":
                result[field["columns"][0]] = {"joined": False, "values": dict(field["positions"][0])}
                continue
            values = field["values"]
            for index, column in enumerate(field["columns"]):
                mapping = {}
                for k, value in enumerate(values):
                    if field["axis"] == "rows":
                        cx = field["cx0"] + k * field["colPitch"]
                        cy = field["cy0"] + index * field["rowPitch"]
                    else:
                        cx = field["cx0"] + index * field["colPitch"]
                        cy = field["cy0"] + k * field["rowPitch"]
                    mapping[value] = (cx, cy, field["d"])
                result[column] = {"joined": False, "values": mapping}
    return result
