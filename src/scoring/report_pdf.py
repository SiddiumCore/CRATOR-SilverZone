"""PDF reports of an evaluation (reportlab platypus + matplotlib charts).

* :func:`write_analysis_pdf` -- multi-page A4 test analysis: cover with KPI
  tiles and score distribution, percentage bands and grades, section
  performance, merit list, questions to review, item analysis (difficulty vs
  discrimination scatter and table), answer-choice small multiples, reliability,
  marking scheme and the full results table.
* :func:`write_student_reports_pdf` -- one report card per student.

matplotlib is imported lazily inside the chart helpers and always through the
Agg canvas (``matplotlib.figure.Figure`` + ``FigureCanvasAgg``), never through
pyplot, so importing this module never loads matplotlib and report generation
never touches a GUI backend. Charts that repeat per question or per student
are drawn as reportlab vector drawings, which is much faster and stays sharp.

Fonts are reportlab's built-in Helvetica family. Characters outside
Windows-1252 (Devanagari, CJK, ...) render as boxes but never fail; pass
``options={"fontPath": ".../NotoSans-Regular.ttf", "fontBoldPath": ...}`` to
embed a Unicode TrueType font (reportlab does not shape complex scripts, so
Indic conjuncts may still look simplified).
"""

from __future__ import annotations

import io
import logging
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union
from xml.sax.saxutils import escape

import numpy as np
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from src.scoring.config import scheme_summary
from src.scoring.engine import ranked_students

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

HEX = {
    "accent": "#2563EB",
    "accent_dark": "#1E40AF",
    "accent_soft": "#DBEAFE",
    "accent_tint": "#EFF6FF",
    "ink": "#111827",
    "text": "#374151",
    "muted": "#6B7280",
    "faint": "#9CA3AF",
    "line": "#E5E7EB",
    "soft": "#F3F4F6",
    "panel": "#F8FAFC",
    "bar": "#CBD5E1",
    "good": "#15803D",
    "good_soft": "#DCFCE7",
    "bad": "#B91C1C",
    "bad_soft": "#FEE2E2",
    "warn": "#B45309",
    "warn_soft": "#FEF3C7",
    "median": "#F59E0B",
}
C = {name: colors.HexColor(value) for name, value in HEX.items()}

PAGE_W, PAGE_H = A4
MARGIN_X = 16 * mm
MARGIN_TOP = 22 * mm
MARGIN_BOTTOM = 18 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X

DEFAULT_OPTIONS: Dict[str, Any] = {
    "topN": 25,
    "fullResults": True,
    "itemTable": True,
    "optionGrid": True,
    "title": None,
    "fontPath": None,
    "fontBoldPath": None,
}

VERDICT_FILL = {
    "correct": HEX["good_soft"],
    "wrong": HEX["bad_soft"],
    "invalid": HEX["bad_soft"],
    "multi": HEX["warn_soft"],
    "partial": HEX["accent_soft"],
    "bonus": HEX["accent_soft"],
    "blank": HEX["soft"],
    "dropped": "#FFFFFF",
    "ignored": "#FFFFFF",
}
VERDICT_LABEL = {
    "correct": "Correct", "wrong": "Wrong", "invalid": "Invalid", "multi": "Multiple", "partial": "Partial",
    "bonus": "Bonus", "blank": "Blank", "dropped": "Not scored", "ignored": "Ignored",
}
FLAG_CHIP = {
    "possible_miskey": ("Miskey?", "bad"),
    "negative_discrimination": ("Neg. D", "bad"),
    "low_discrimination": ("Low D", "warn"),
    "too_hard": ("Hard", "warn"),
    "too_easy": ("Easy", "warn"),
    "nonfunctional_distractor": ("Weak distractor", "neutral"),
    "dropped": ("Dropped", "neutral"),
    "bonus": ("Bonus", "neutral"),
    "unkeyed": ("No key", "neutral"),
}


class _Fonts:
    regular = "Helvetica"
    bold = "Helvetica-Bold"


def _setup_fonts(options: Mapping[str, Any]) -> None:
    """Use an optional TrueType font (for non-Latin names); otherwise Helvetica."""
    _Fonts.regular, _Fonts.bold = "Helvetica", "Helvetica-Bold"
    regular = options.get("fontPath")
    if not regular:
        return
    from reportlab.pdfbase.ttfonts import TTFont

    try:
        pdfmetrics.registerFont(TTFont("CratorSans", str(regular)))
        bold = options.get("fontBoldPath") or regular
        pdfmetrics.registerFont(TTFont("CratorSans-Bold", str(bold)))
        _Fonts.regular, _Fonts.bold = "CratorSans", "CratorSans-Bold"
    except Exception:  # unreadable font: keep the built-in fonts
        logging.getLogger(__name__).warning("Could not load report font %s; using Helvetica", regular)


def _styles() -> Dict[str, ParagraphStyle]:
    regular, bold = _Fonts.regular, _Fonts.bold
    return {
        "eyebrow": ParagraphStyle("eyebrow", fontName=bold, fontSize=8, leading=10, textColor=C["accent"],
                                  spaceAfter=6),
        "title": ParagraphStyle("title", fontName=bold, fontSize=26, leading=31, textColor=C["ink"], spaceAfter=6),
        "subtitle": ParagraphStyle("subtitle", fontName=regular, fontSize=10.5, leading=14, textColor=C["muted"]),
        "h2": ParagraphStyle("h2", fontName=bold, fontSize=15, leading=19, textColor=C["ink"], spaceBefore=4,
                             spaceAfter=2),
        "h3": ParagraphStyle("h3", fontName=bold, fontSize=10.5, leading=14, textColor=C["ink"], spaceBefore=8,
                             spaceAfter=4),
        "lead": ParagraphStyle("lead", fontName=regular, fontSize=9, leading=13, textColor=C["muted"],
                               spaceAfter=8),
        "body": ParagraphStyle("body", fontName=regular, fontSize=9.2, leading=13.5, textColor=C["text"]),
        "bullet": ParagraphStyle("bullet", fontName=regular, fontSize=9.2, leading=13.5, textColor=C["text"],
                                 leftIndent=10, bulletIndent=0, spaceAfter=3),
        "small": ParagraphStyle("small", fontName=regular, fontSize=7.6, leading=10, textColor=C["muted"]),
        "cell": ParagraphStyle("cell", fontName=regular, fontSize=7.4, leading=9.5, textColor=C["text"]),
        "cell_bold": ParagraphStyle("cell_bold", fontName=bold, fontSize=7.6, leading=9.5, textColor=C["ink"]),
        "metric": ParagraphStyle("metric", fontName=bold, fontSize=9.5, leading=12, textColor=C["ink"]),
        "empty": ParagraphStyle("empty", fontName=regular, fontSize=11, leading=16, textColor=C["muted"]),
    }


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _fmt(value: Any, digits: int = 2, dash: str = "–") -> str:
    """Compact number text: integers without decimals, others to ``digits``."""
    if value is None:
        return dash
    if isinstance(value, str):
        return value
    number = float(value)
    if not math.isfinite(number):
        return dash
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return f"{number:.{digits}f}"


def _fmt_pct(value: Any, digits: int = 1) -> str:
    return "–" if value is None else f"{float(value):.{digits}f}%"


def _fmt_share(value: Any) -> str:
    return "–" if value is None else f"{100 * float(value):.0f}%"


def _fmt_stat(value: Any, digits: int = 2) -> str:
    """Fixed-decimal statistic (0.45, -0.12); never prints '-0.00'."""
    if value is None:
        return "–"
    text = f"{float(value):.{digits}f}"
    return text[1:] if text.startswith("-") and float(text) == 0 else text


def _fmt_pctl(value: Any) -> str:
    return "–" if value is None else f"{float(value):.2f}"


def _plural(count: int, one: str, many: str) -> str:
    return one if count == 1 else many


def _fmt_count_share(count: int, share: float) -> str:
    if 0 < share < 0.01:
        return f"{count}  (<1%)"
    return f"{count}  ({100 * share:.0f}%)"


def _fit(text: Any, width: float, font: Optional[str] = None, size: float = 7.4) -> str:
    """Truncate ``text`` with an ellipsis so it fits ``width`` points."""
    font = font or _Fonts.regular
    text = "" if text is None else str(text).replace("\n", " ")
    if pdfmetrics.stringWidth(text, font, size) <= width:
        return text
    ellipsis = "…"
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if pdfmetrics.stringWidth(text[:middle] + ellipsis, font, size) <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + ellipsis


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(text, style)


def _e(text: Any) -> str:
    return escape("" if text is None else str(text))


def _chip(text: str, tone: str) -> str:
    fill, ink = {
        "bad": (HEX["bad_soft"], HEX["bad"]),
        "warn": (HEX["warn_soft"], HEX["warn"]),
        "good": (HEX["good_soft"], HEX["good"]),
        "accent": (HEX["accent_soft"], HEX["accent_dark"]),
    }.get(tone, (HEX["soft"], HEX["text"]))
    return f'<font backColor="{fill}" color="{ink}">&nbsp;{_e(text)}&nbsp;</font>'


def _display_columns(result: Mapping[str, Any], limit: int) -> List[str]:
    """Student columns worth showing: configured order, only columns with values."""
    columns = list(result["config"].get("studentColumns") or [])
    students = result.get("students") or []
    sample = students[:2000]
    useful = [column for column in columns if any(str(student["values"].get(column, "")).strip() for student in sample)]
    return useful[:limit]


def _table_style(header_rows: int = 1, zebra: bool = True, size: float = 7.4, rows: int = 0) -> List[tuple]:
    style = [
        ("FONT", (0, 0), (-1, -1), _Fonts.regular, size),
        ("TEXTCOLOR", (0, 0), (-1, -1), C["text"]),
        ("FONT", (0, 0), (-1, header_rows - 1), _Fonts.bold, size - 0.2),
        ("TEXTCOLOR", (0, 0), (-1, header_rows - 1), C["muted"]),
        ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.9, C["ink"]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if zebra and rows > header_rows:
        style.append(("ROWBACKGROUNDS", (0, header_rows), (-1, -1), [colors.white, C["panel"]]))
    if rows > header_rows:
        style.append(("LINEBELOW", (0, header_rows), (-1, -1), 0.25, C["line"]))
    return style


def _styled_table(header: List[str], rows: List[List[Any]], widths: List[float], extra: Callable[[int, int], List[tuple]],
                  align_right_from: Optional[int], size: float, start: int = 0) -> Table:
    data = [header] + rows
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = _table_style(1, True, size, len(data))
    if align_right_from is not None and align_right_from < len(header):
        style.append(("ALIGN", (align_right_from, 0), (-1, -1), "RIGHT"))
    style.extend(extra(start, len(rows)))
    table.setStyle(TableStyle(style))
    return table


def _paged_table(header: List[str], rows: List[List[Any]], widths: List[float], extra: Callable[[int, int], List[tuple]],
                 align_right_from: Optional[int], size: float, first_page_space: float) -> List[Flowable]:
    """A long single-line table as exactly page-sized tables (linear time).

    Rows must be single-line plain strings (they are truncated by the
    callers), so every row has the same height. The first chunk fills
    ``first_page_space`` points; later chunks fill a whole frame. This avoids
    reportlab re-splitting one huge table page after page (quadratic time)
    while keeping one header per page.
    """
    if not rows:
        return []
    probe = _styled_table(header, rows[:2] if len(rows) > 1 else rows * 2, widths, lambda *_: [], None, size)
    _width, two = probe.wrap(CONTENT_W, PAGE_H)
    one = _styled_table(header, rows[:1], widths, lambda *_: [], None, size).wrap(CONTENT_W, PAGE_H)[1]
    row_height = max(1.0, two - one)
    header_height = one - row_height
    frame_height = PAGE_H - MARGIN_TOP - MARGIN_BOTTOM
    first = max(1, int((first_page_space - header_height) // row_height) - 1)
    per_page = max(1, int((frame_height - header_height) // row_height) - 1)
    flowables: List[Flowable] = []
    start = 0
    size_now = first
    while start < len(rows):
        part = rows[start:start + size_now]
        flowables.append(_styled_table(header, part, widths, extra, align_right_from, size, start))
        start += len(part)
        size_now = per_page
    return flowables


# ---------------------------------------------------------------------------
# Flowables and page decoration
# ---------------------------------------------------------------------------


class _Gap(CondPageBreak):
    """Space before a section, or a page break when less than ``need`` points remain.

    Unlike ``Spacer`` + ``CondPageBreak`` it adds nothing at the top of a page.
    """

    def __init__(self, gap: float, need: float) -> None:
        super().__init__(need)
        self.gap = gap

    def wrap(self, avail_width: float, avail_height: float) -> Tuple[float, float]:
        if avail_height < self.height:
            return super().wrap(avail_width, avail_height)
        frame = self._doctemplateAttr("frame")
        if frame is not None and getattr(frame, "_atTop", 0):
            return avail_width, 0
        return avail_width, min(self.gap, avail_height)


class SectionTitle(Flowable):
    """Section heading with a short accent bar and an optional lead line."""

    def __init__(self, title: str, lead: str = "", width: float = CONTENT_W) -> None:
        super().__init__()
        self.title = title
        self.lead = lead
        self.width = width
        self.height = 36 if lead else 26

    def wrap(self, avail_width: float, avail_height: float) -> Tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        canvas = self.canv
        top = self.height
        canvas.setFillColor(C["accent"])
        canvas.roundRect(0, top - 16, 3.2, 14, 1.2, stroke=0, fill=1)
        canvas.setFillColor(C["ink"])
        canvas.setFont(_Fonts.bold, 14.5)
        canvas.drawString(10, top - 14, self.title)
        if self.lead:
            canvas.setFillColor(C["muted"])
            canvas.setFont(_Fonts.regular, 8.6)
            canvas.drawString(10, top - 27, _fit(self.lead, self.width - 12, _Fonts.regular, 8.6))


class KpiTile(Flowable):
    """A rounded KPI tile: small label, large value, muted caption."""

    def __init__(self, label: str, value: str, caption: str = "", width: float = 120, height: float = 64,
                 tone: str = "default") -> None:
        super().__init__()
        self.label, self.value, self.caption = label, value, caption
        self.width, self.height, self.tone = width, height, tone

    def wrap(self, avail_width: float, avail_height: float) -> Tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        canvas = self.canv
        w, h = self.width, self.height
        canvas.setFillColor(C["panel"])
        canvas.setStrokeColor(C["line"])
        canvas.setLineWidth(0.6)
        canvas.roundRect(0, 0, w, h, 6, stroke=1, fill=1)
        if self.tone == "accent":
            canvas.setFillColor(C["accent"])
            canvas.roundRect(0, h - 3, w, 3, 1.5, stroke=0, fill=1)
        canvas.setFillColor(C["muted"])
        canvas.setFont(_Fonts.bold, 6.8)
        canvas.drawString(10, h - 16, _fit(self.label.upper(), w - 20, _Fonts.bold, 6.8))
        # A long value (a score such as "15.50 / 30.50" on a narrow tile) is set
        # smaller until it fits: a number must never be cut short ("15.50 / 3…").
        natural = pdfmetrics.stringWidth(self.value, _Fonts.bold, 19)
        size = 19 if natural <= w - 20 else max(8.0, min(14.0, 19 * (w - 20) / natural))
        canvas.setFillColor(C["ink"])
        canvas.setFont(_Fonts.bold, size)
        canvas.drawString(10, h - 40, _fit(self.value, w - 20, _Fonts.bold, size))
        if self.caption:
            canvas.setFillColor(C["muted"])
            canvas.setFont(_Fonts.regular, 7.2)
            canvas.drawString(10, 9, _fit(self.caption, w - 20, _Fonts.regular, 7.2))


def _tile_grid(tiles: Sequence[Tuple[str, str, str]], columns: int = 4, height: float = 64,
               accent_first: bool = True) -> Table:
    gap = 8
    width = (CONTENT_W - gap * (columns - 1)) / columns
    cells = [KpiTile(label, value, caption, width, height, "accent" if (accent_first and index == 0) else "default")
             for index, (label, value, caption) in enumerate(tiles)]
    rows = [cells[index:index + columns] for index in range(0, len(cells), columns)]
    for row in rows:
        row.extend([""] * (columns - len(row)))
    widths = []
    data = []
    for row in rows:
        line = []
        for index, cell in enumerate(row):
            line.append(cell)
            if index < columns - 1:
                line.append("")
        data.append(line)
    widths = [width if index % 2 == 0 else gap for index in range(columns * 2 - 1)]
    table = Table(data, colWidths=widths, rowHeights=[height + gap] * len(data), hAlign="LEFT")
    table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), gap),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return table


class _ReportCanvas(rl_canvas.Canvas):
    """Canvas that defers pages so the footer can say "Page x of y"."""

    def __init__(self, *args: Any, footer_left: str = "", **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._pages: List[Dict[str, Any]] = []
        self._footer_left = footer_left

    def showPage(self) -> None:  # noqa: N802 (reportlab API)
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total: int) -> None:
        self.saveState()
        self.setFont(_Fonts.regular, 7.2)
        self.setFillColor(C["faint"])
        self.drawString(MARGIN_X, 10 * mm, self._footer_left)
        self.drawRightString(PAGE_W - MARGIN_X, 10 * mm, f"Page {self._pageNumber} of {total}")
        from src.licensing.runtime import demo_mark_active

        if demo_mark_active():
            self.setFont(_Fonts.regular, 7)
            self.drawCentredString(PAGE_W / 2, 10 * mm, "CRATOR DEMO")
        self.restoreState()


def _canvas_maker(footer_left: str) -> Callable[..., _ReportCanvas]:
    def make(*args: Any, **kwargs: Any) -> _ReportCanvas:
        return _ReportCanvas(*args, footer_left=footer_left, **kwargs)

    return make


def _decorate(header_left: str, header_right: str) -> Callable[[Any, Any], None]:
    def draw(canvas: Any, _doc: Any) -> None:
        canvas.saveState()
        y = PAGE_H - 13 * mm
        canvas.setFont(_Fonts.bold, 7.8)
        canvas.setFillColor(C["ink"])
        canvas.drawString(MARGIN_X, y, _fit(header_left, CONTENT_W * 0.65, _Fonts.bold, 7.8))
        canvas.setFont(_Fonts.regular, 7.6)
        canvas.setFillColor(C["muted"])
        canvas.drawRightString(PAGE_W - MARGIN_X, y, _fit(header_right, CONTENT_W * 0.33, _Fonts.regular, 7.6))
        canvas.setStrokeColor(C["line"])
        canvas.setLineWidth(0.6)
        canvas.line(MARGIN_X, y - 5, PAGE_W - MARGIN_X, y - 5)
        canvas.restoreState()

    return draw


def _decorate_cover(canvas: Any, _doc: Any) -> None:
    canvas.saveState()
    canvas.setFillColor(C["accent"])
    canvas.rect(0, PAGE_H - 5, PAGE_W, 5, stroke=0, fill=1)
    canvas.restoreState()


def _document(path: Path, title: str, header_left: str, header_right: str, cover: bool = True) -> BaseDocTemplate:
    frame = Frame(MARGIN_X, MARGIN_BOTTOM, CONTENT_W, PAGE_H - MARGIN_TOP - MARGIN_BOTTOM,
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="body")
    cover_frame = Frame(MARGIN_X, MARGIN_BOTTOM, CONTENT_W, PAGE_H - 18 * mm - MARGIN_BOTTOM,
                        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="cover")
    doc = BaseDocTemplate(str(path), pagesize=A4, title=title, author="CRATOR", subject="Evaluation report",
                          leftMargin=MARGIN_X, rightMargin=MARGIN_X, topMargin=MARGIN_TOP,
                          bottomMargin=MARGIN_BOTTOM)
    templates = [
        PageTemplate(id="cover", frames=[cover_frame], onPage=_decorate_cover),
        PageTemplate(id="body", frames=[frame], onPage=_decorate(header_left, header_right)),
    ]
    doc.addPageTemplates(templates if cover else templates[::-1])  # the first template starts the document
    return doc


# ---------------------------------------------------------------------------
# matplotlib charts (lazy import, Agg canvas only)
# ---------------------------------------------------------------------------

_MPL_STYLE = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "font.size": 7.6,
    "axes.edgecolor": "#D1D5DB",
    "axes.linewidth": 0.8,
    "axes.labelcolor": "#4B5563",
    "axes.labelsize": 7.6,
    "axes.titlesize": 8.6,
    "axes.titleweight": "bold",
    "axes.titlecolor": "#111827",
    "axes.titlelocation": "left",
    "axes.titlepad": 8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": "#EEF0F3",
    "grid.linewidth": 0.7,
    "xtick.color": "#6B7280",
    "ytick.color": "#6B7280",
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "xtick.major.size": 0,
    "ytick.major.size": 0,
    "legend.frameon": False,
    "legend.fontsize": 7,
}


class _Charts:
    """Lazily imported matplotlib pieces plus a figure-to-flowable helper."""

    def __init__(self, dpi: int = 200) -> None:
        import matplotlib
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        from matplotlib.ticker import MaxNLocator, PercentFormatter

        logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
        self.matplotlib = matplotlib
        self.Figure = Figure
        self.Canvas = FigureCanvasAgg
        self.MaxNLocator = MaxNLocator
        self.PercentFormatter = PercentFormatter
        self.dpi = dpi

    def figure(self, width_pt: float, height_pt: float) -> Any:
        with self.matplotlib.rc_context(_MPL_STYLE):
            figure = self.Figure(figsize=(width_pt / 72.0, height_pt / 72.0), dpi=self.dpi)
            self.Canvas(figure)
        return figure

    def style(self) -> Any:
        return self.matplotlib.rc_context(_MPL_STYLE)

    def image(self, figure: Any, width_pt: float) -> Image:
        buffer = io.BytesIO()
        with self.matplotlib.rc_context(_MPL_STYLE):
            figure.savefig(buffer, format="png", dpi=self.dpi, facecolor="white")
        width_in, height_in = figure.get_size_inches()
        buffer.seek(0)
        return Image(buffer, width=width_pt, height=width_pt * height_in / width_in)


def _histogram_chart(charts: _Charts, result: Mapping[str, Any], width: float, height: float) -> Optional[Image]:
    summary = result["summary"]
    histogram = summary.get("histogram") or {}
    edges, counts = histogram.get("edges") or [], histogram.get("counts") or []
    if not counts:
        return None
    stats = summary["stats"]
    with charts.style():
        figure = charts.figure(width, height)
        axes = figure.add_axes([0.07, 0.17, 0.91, 0.72])
        lefts = edges[:-1]
        widths = [edges[index + 1] - edges[index] for index in range(len(counts))]
        axes.bar(lefts, counts, width=[w * 0.9 for w in widths], align="edge", color=HEX["accent"], alpha=0.88,
                 linewidth=0, zorder=2)
        top = max(counts) or 1
        axes.set_ylim(0, top * 1.22)
        axes.yaxis.set_major_locator(charts.MaxNLocator(integer=True, nbins=5))
        mean, median = stats.get("mean"), stats.get("median")
        if mean is not None:
            axes.axvline(mean, color=HEX["ink"], linestyle=(0, (4, 3)), linewidth=1.1, zorder=3)
        if median is not None:
            axes.axvline(median, color=HEX["median"], linestyle=(0, (1.2, 2)), linewidth=1.8, zorder=3)
        handles = []
        from matplotlib.lines import Line2D

        if mean is not None:
            handles.append(Line2D([0], [0], color=HEX["ink"], linestyle=(0, (4, 3)), linewidth=1.1,
                                  label=f"Mean {_fmt(mean)}"))
        if median is not None:
            handles.append(Line2D([0], [0], color=HEX["median"], linestyle=(0, (1.2, 2)), linewidth=1.8,
                                  label=f"Median {_fmt(median)}"))
        if handles:
            axes.legend(handles=handles, loc="upper left", ncol=2, handlelength=2.4, borderaxespad=0.2)
        axes.set_xlabel(f"Total marks (maximum {_fmt(summary.get('maxMarks'))})")
        axes.set_ylabel("Students")
        axes.grid(axis="x", visible=False)
        if len(counts) == 1:  # everyone has the same total
            center = (edges[0] + edges[1]) / 2
            span = max(2.0, abs(float(summary.get("maxMarks") or 0)) * 0.08)
            axes.set_xlim(center - span, center + span)
            axes.set_xticks([center])
            axes.set_xticklabels([_fmt(center)])
        else:
            axes.set_xlim(edges[0] - widths[0] * 0.3, edges[-1] + widths[-1] * 0.2)
    return charts.image(figure, width)


def bands_below_pass(bands: Sequence[Mapping[str, Any]], pass_percent: Optional[float]) -> List[bool]:
    """Which percentage bands lie wholly below the pass mark (the chart's "Below pass mark" colour).

    A band holds percentages from its min up to (not including) its max; the last band also holds
    100. A band that contains the pass mark also holds students who passed, so it is not coloured
    as below it (inspection S6, 24 Oct 2026: 30-40 was "below" a 33% pass mark).
    """
    if pass_percent is None:
        return [False] * len(bands)
    last = len(bands) - 1
    return [band["max"] < pass_percent - 1e-9 if index == last else band["max"] <= pass_percent + 1e-9
            for index, band in enumerate(bands)]


def _bands_chart(charts: _Charts, result: Mapping[str, Any], width: float, height: float) -> Image:
    summary = result["summary"]
    bands = summary.get("percentBands") or []
    labels = [band["label"].replace("-", "–") for band in bands]
    counts = [band["count"] for band in bands]
    pass_percent = summary["pass"].get("percent") if summary["pass"].get("enabled") else None
    with charts.style():
        figure = charts.figure(width, height)
        axes = figure.add_axes([0.1, 0.2, 0.86, 0.66])
        colors_list = ["#93C5FD" if below else HEX["accent"] for below in bands_below_pass(bands, pass_percent)]
        bars = axes.bar(range(len(counts)), counts, color=colors_list, width=0.72, linewidth=0, zorder=2)
        top = max(counts) if counts and max(counts) else 1
        axes.set_ylim(0, top * 1.22)
        for bar, count in zip(bars, counts):
            if count:
                axes.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + top * 0.03, str(count),
                          ha="center", va="bottom", fontsize=6.6, color=HEX["text"])
        axes.set_xticks(range(len(labels)))
        axes.set_xticklabels(labels, fontsize=6.4)
        axes.yaxis.set_major_locator(charts.MaxNLocator(integer=True, nbins=4))
        axes.grid(axis="x", visible=False)
        axes.set_xlabel("Percent of maximum marks")
        axes.set_ylabel("Students")
        axes.set_title("Students by percentage band")
        if pass_percent is not None:
            from matplotlib.patches import Patch

            axes.legend(handles=[Patch(color="#93C5FD", label=f"Below pass mark ({_fmt(pass_percent)}%)")],
                        loc="upper left", borderaxespad=0.1)
    return charts.image(figure, width)


def _grades_chart(charts: _Charts, result: Mapping[str, Any], width: float, height: float) -> Optional[Image]:
    grades = result.get("grades") or {}
    bands = grades.get("bands") or []
    if not bands:
        return None
    names = [band["grade"] for band in bands]
    counts = [grades["counts"].get(name, 0) for name in names]
    shares = [grades["shares"].get(name) or 0 for name in names]
    with charts.style():
        figure = charts.figure(width, height)
        axes = figure.add_axes([0.14, 0.2, 0.78, 0.66])
        positions = list(range(len(names)))[::-1]
        axes.barh(positions, counts, color=HEX["accent"], height=0.62, linewidth=0, zorder=2)
        top = max(counts) if counts and max(counts) else 1
        axes.set_xlim(0, top * 1.35)
        for position, count, share in zip(positions, counts, shares):
            axes.text(count + top * 0.03, position, _fmt_count_share(count, share), va="center", fontsize=6.6,
                      color=HEX["text"])
        axes.set_yticks(positions)
        axes.set_yticklabels(names, fontsize=7.2, fontweight="bold", color=HEX["ink"])
        axes.grid(axis="y", visible=False)
        axes.xaxis.set_major_locator(charts.MaxNLocator(integer=True, nbins=4))
        axes.set_xlabel("Students")
        axes.set_title("Grade distribution")
    return charts.image(figure, width)


def _section_percents(result: Mapping[str, Any]) -> Dict[str, List[float]]:
    names = [section["name"] for section in result.get("sections") or []]
    values: Dict[str, List[float]] = {name: [] for name in names}
    for student in result.get("students") or []:
        if student.get("rank") is None:
            continue
        for name in names:
            body = student["sections"].get(name)
            if body and body.get("percent") is not None:
                values[name].append(float(body["percent"]))
    return values


def _sections_chart(charts: _Charts, result: Mapping[str, Any], width: float, height: float) -> Optional[Image]:
    sections = result.get("sections") or []
    if len(sections) < 2:
        return None
    names = [section["name"] for section in sections]
    means = [section.get("meanPercent") or 0 for section in sections]
    percents = _section_percents(result)
    with charts.style():
        figure = charts.figure(width, height)
        left = figure.add_axes([0.13, 0.17, 0.36, 0.7])
        right = figure.add_axes([0.6, 0.17, 0.37, 0.7])
        positions = list(range(len(names)))[::-1]
        left.barh(positions, means, color=HEX["accent"], height=0.58, linewidth=0, zorder=2)
        for position, mean in zip(positions, means):
            left.text(mean + 1.5, position, f"{mean:.1f}%", va="center", fontsize=6.8, color=HEX["text"])
        left.set_xlim(0, 112)
        left.set_yticks(positions)
        left.set_yticklabels([_fit(name, 60, "Helvetica", 7) for name in names], fontsize=7, color=HEX["ink"])
        left.grid(axis="y", visible=False)
        left.set_xlabel("Average score (% of section maximum)")
        left.set_title("Section averages")
        data = [percents[name] or [0.0] for name in names][::-1]
        for position, values in enumerate(data):
            _draw_box(right, position, values)
        right.set_ylim(-0.6, len(names) - 0.4)
        right.set_yticks(list(range(len(names))))
        right.set_yticklabels([_fit(name, 46, "Helvetica", 7) for name in names][::-1], fontsize=7, color=HEX["ink"])
        right.set_xlim(-3, 103)
        right.grid(axis="y", visible=False)
        right.set_xlabel("Score spread (% of section maximum)")
        right.set_title("Score spread by section")
    return charts.image(figure, width)


def _draw_box(axes: Any, position: float, values: Sequence[float], half: float = 0.25) -> None:
    """A horizontal Tukey box plot drawn from primitives.

    ``Axes.boxplot`` reads every rcParam, and reading the auto ``backend``
    entry makes matplotlib import pyplot and select a GUI backend globally;
    drawing the box directly keeps report generation on the Agg canvas.
    """
    from matplotlib.patches import Rectangle

    data = np.asarray(values, dtype=float)
    q1, median, q3 = (float(value) for value in np.percentile(data, [25, 50, 75]))
    spread = q3 - q1
    inside = data[(data >= q1 - 1.5 * spread) & (data <= q3 + 1.5 * spread)]
    low, high = (float(inside.min()), float(inside.max())) if inside.size else (q1, q3)
    outliers = data[(data < low) | (data > high)]
    line = {"color": HEX["faint"], "linewidth": 0.9, "solid_capstyle": "butt"}
    axes.plot([low, q1], [position, position], **line)
    axes.plot([q3, high], [position, position], **line)
    axes.plot([low, low], [position - half / 2, position + half / 2], **line)
    axes.plot([high, high], [position - half / 2, position + half / 2], **line)
    axes.add_patch(Rectangle((q1, position - half), max(spread, 0.4), 2 * half, facecolor=HEX["accent_soft"],
                             edgecolor=HEX["accent"], linewidth=0.9, zorder=2))
    axes.plot([median, median], [position - half, position + half], color=HEX["median"], linewidth=1.5, zorder=3)
    if outliers.size:
        axes.scatter(outliers, [position] * outliers.size, s=4, color=HEX["faint"], alpha=0.6, linewidths=0,
                     zorder=2)


def _scatter_chart(charts: _Charts, result: Mapping[str, Any], width: float, height: float) -> Optional[Image]:
    items = [item for item in result.get("items") or [] if item.get("p") is not None and item.get("D") is not None]
    if not items:
        return None
    with charts.style():
        figure = charts.figure(width, height)
        axes = figure.add_axes([0.08, 0.14, 0.66, 0.78])
        lows = min(item["D"] for item in items)
        highs = max(item["D"] for item in items)
        y_low = max(-1.0, min(-0.25, lows - 0.08))
        y_high = min(1.0, max(0.8, highs + 0.08))
        axes.axhspan(y_low, 0, color="#FEF2F2", zorder=0, linewidth=0)
        axes.fill_between([0.3, 0.9], 0.2, y_high, color="#ECFDF5", zorder=0, linewidth=0)
        for x_value in (0.3, 0.9):
            axes.axvline(x_value, color="#D1D5DB", linestyle=(0, (3, 3)), linewidth=0.8, zorder=1)
        axes.axhline(0.2, color="#D1D5DB", linestyle=(0, (3, 3)), linewidth=0.8, zorder=1)
        axes.axhline(0, color="#9CA3AF", linewidth=0.8, zorder=1)
        groups = {"bad": [], "warn": [], "good": []}
        for item in items:
            flags = set(item.get("flags") or [])
            if flags & {"possible_miskey", "negative_discrimination"}:
                groups["bad"].append(item)
            elif flags & {"low_discrimination", "too_easy", "too_hard"}:
                groups["warn"].append(item)
            else:
                groups["good"].append(item)
        style = {"good": (HEX["accent"], "Working well"), "warn": ("#F59E0B", "Easy, hard or weak"),
                 "bad": (HEX["bad"], "Negative D / miskey?")}
        for name in ("good", "warn", "bad"):
            points = groups[name]
            if points:
                axes.scatter([item["p"] for item in points], [item["D"] for item in points], s=16,
                             color=style[name][0], alpha=0.9, edgecolors="white", linewidths=0.5, zorder=3,
                             label=f"{style[name][1]} ({len(points)})")
        axes.set_xlim(-0.02, 1.02)
        axes.set_ylim(y_low, y_high)
        labelled = groups["bad"] + sorted(groups["warn"], key=lambda item: item["D"])
        _label_points(figure, axes, labelled[:24])
        axes.set_xlabel("Difficulty p (share answering correctly)  →  easier")
        axes.set_ylabel("Discrimination D (upper − lower 27%)")
        axes.legend(loc="upper left", bbox_to_anchor=(1.03, 1.0), borderaxespad=0, handletextpad=0.3,
                    fontsize=6.5, markerscale=0.9)
        figure.text(0.765, 0.56, "Green area: good items\n(p 0.30–0.90, D ≥ 0.20)\n\nRed area: stronger\n"
                    "students did worse", fontsize=6.4, color=HEX["muted"], va="top", linespacing=1.4)
    return charts.image(figure, width)


def _label_points(figure: Any, axes: Any, items: Sequence[Mapping[str, Any]]) -> None:
    """Annotate points with question names, skipping labels that would overlap."""
    figure.canvas.draw()  # establishes the data -> pixel transform
    placed: List[Tuple[float, float, float, float]] = []
    point_px = [axes.transData.transform((item["p"], item["D"])) for item in items]
    scale = figure.dpi / 72.0
    char_w, text_h = 3.3 * scale, 6.5 * scale
    offsets = [(4, 3), (4, -9), (-4, 3), (-4, -9), (6, -3)]
    for item, (x_px, y_px) in zip(items, point_px):
        label = str(item["question"])
        width = char_w * len(label)
        for dx, dy in offsets:
            left = x_px + dx * scale - (width if dx < 0 else 0)
            bottom = y_px + dy * scale
            box = (left, bottom, left + width, bottom + text_h)
            if all(box[2] < other[0] or box[0] > other[2] or box[3] < other[1] or box[1] > other[3]
                   for other in placed):
                placed.append(box)
                axes.annotate(label, (item["p"], item["D"]), xytext=(dx, dy), textcoords="offset points",
                              ha="right" if dx < 0 else "left", fontsize=5.8, color=HEX["text"], zorder=4)
                break


# ---------------------------------------------------------------------------
# Vector mini charts (fast; many per page)
# ---------------------------------------------------------------------------


def _option_drawing(item: Mapping[str, Any], width: float, height: float) -> Drawing:
    drawing = Drawing(width, height)
    drawing.add(Rect(0, 0, width, height, rx=4, ry=4, fillColor=C["panel"], strokeColor=C["line"],
                     strokeWidth=0.5))
    flagged = bool(set(item.get("flags") or []) & {"possible_miskey", "negative_discrimination"})
    title_color = C["bad"] if flagged else C["ink"]
    drawing.add(String(6, height - 11, _fit(item["question"], width * 0.45, _Fonts.bold, 7.4),
                       fontName=_Fonts.bold, fontSize=7.4, fillColor=title_color))
    meta = f"p {_fmt_stat(item.get('p'))}  D {_fmt_stat(item.get('D'))}"
    drawing.add(String(width - 6, height - 11, meta, fontName=_Fonts.regular, fontSize=6, fillColor=C["muted"],
                       textAnchor="end"))
    key_options = set(item.get("keyOptions") or [])
    if item.get("kind") == "numeric" or (not item.get("options") and item.get("p") is not None):
        p_value = item.get("p") or 0.0
        blank, invalid = item.get("blank") or 0.0, item.get("invalid") or 0.0
        bars = [("Right", p_value, "key"), ("Wrong", max(0.0, 1 - p_value - blank - invalid), "other"),
                ("Blank", blank, "muted"), ("Invalid", invalid, "muted")]
    else:
        bars = [(option, share or 0.0, "key" if option in key_options else "other")
                for option, share in (item.get("options") or {}).items()]
        bars.append(("—", item.get("blank") or 0.0, "muted"))
        bars.append(("2+", item.get("multi") or 0.0, "muted"))
    plot_bottom, plot_top = 13, height - 20
    plot_height = plot_top - plot_bottom
    count = max(1, len(bars))
    slot = (width - 10) / count
    bar_width = min(16, slot * 0.66)
    fills = {"key": C["accent"], "other": C["bar"], "muted": C["line"]}
    drawing.add(Line(5, plot_bottom, width - 5, plot_bottom, strokeColor=C["faint"], strokeWidth=0.4))
    for index, (label, share, tone) in enumerate(bars):
        x_center = 5 + slot * (index + 0.5)
        bar_height = max(0.0, min(1.0, float(share))) * plot_height
        if bar_height > 0:
            drawing.add(Rect(x_center - bar_width / 2, plot_bottom, bar_width, bar_height, fillColor=fills[tone],
                             strokeColor=None))
        if share >= 0.005:
            drawing.add(String(x_center, plot_bottom + bar_height + 1.5, f"{100 * share:.0f}",
                               fontName=_Fonts.regular, fontSize=5.2, fillColor=C["muted"], textAnchor="middle"))
        drawing.add(String(x_center, 4.5, _fit(label, slot, _Fonts.bold, 5.8), fontName=_Fonts.bold, fontSize=5.8,
                           fillColor=C["accent_dark"] if tone == "key" else C["muted"], textAnchor="middle"))
    return drawing


def _section_bars_drawing(sections: Sequence[Tuple[str, float, Optional[float]]], width: float) -> Drawing:
    """Horizontal bars: student percent vs class mean percent per section."""
    row_height = 17
    label_width = min(130.0, width * 0.32)
    height = row_height * len(sections) + 18
    drawing = Drawing(width, height)
    plot_left = label_width + 8
    plot_width = width - plot_left - 40
    for index, (name, student, mean) in enumerate(sections):
        y = height - 14 - (index + 1) * row_height + 5
        drawing.add(String(0, y + 3, _fit(name, label_width, _Fonts.regular, 7.6), fontName=_Fonts.regular,
                           fontSize=7.6, fillColor=C["text"]))
        drawing.add(Rect(plot_left, y, plot_width, 9, fillColor=C["soft"], strokeColor=None))
        value = max(0.0, min(100.0, student or 0.0))
        drawing.add(Rect(plot_left, y, plot_width * value / 100.0, 9, fillColor=C["accent"], strokeColor=None))
        if mean is not None:
            x = plot_left + plot_width * max(0.0, min(100.0, mean)) / 100.0
            drawing.add(Line(x, y - 2.5, x, y + 11.5, strokeColor=C["ink"], strokeWidth=1.2))
        drawing.add(String(plot_left + plot_width + 6, y + 2, f"{student:.0f}%" if student is not None else "–",
                           fontName=_Fonts.bold, fontSize=7.6, fillColor=C["ink"]))
    legend_y = height - 9
    drawing.add(Rect(plot_left, legend_y, 9, 6, fillColor=C["accent"], strokeColor=None))
    drawing.add(String(plot_left + 12, legend_y, "Student", fontName=_Fonts.regular, fontSize=6.6,
                       fillColor=C["muted"]))
    drawing.add(Line(plot_left + 52, legend_y - 1, plot_left + 52, legend_y + 7, strokeColor=C["ink"],
                     strokeWidth=1.2))
    drawing.add(String(plot_left + 56, legend_y, "Class average", fontName=_Fonts.regular, fontSize=6.6,
                       fillColor=C["muted"]))
    return drawing


# ---------------------------------------------------------------------------
# Analysis report sections
# ---------------------------------------------------------------------------


def _reliability_label(value: Optional[float]) -> Tuple[str, str]:
    if value is None:
        return "n/a", "neutral"
    if value >= 0.9:
        return "Excellent", "good"
    if value >= 0.8:
        return "Good", "good"
    if value >= 0.7:
        return "Acceptable", "accent"
    if value >= 0.6:
        return "Questionable", "warn"
    return "Low", "bad"


def _percent_of_total(result: Mapping[str, Any], total: Any) -> Optional[float]:
    """The percent of the ranked students with this total (the highest or lowest).

    Each student's percent is of their own set's maximum, so it is read from
    the students rather than worked out from the reference maximum (a set with
    an unkeyed question has a lower maximum). None when those students' percents
    differ (several sets with different maxima share the total).
    """
    if total is None:
        return None
    percents = {round(float(student["percent"]), 4) for student in result.get("students") or []
                if student.get("rank") is not None and student.get("percent") is not None
                and abs(float(student.get("total") or 0) - float(total)) < 1e-6}
    return percents.pop() if len(percents) == 1 else None


def _cover(result: Mapping[str, Any], run_summary: Mapping[str, Any], styles: Dict[str, ParagraphStyle],
           charts: Optional[_Charts], title: str, generated: str) -> List[Flowable]:
    summary = result["summary"]
    stats = summary["stats"]
    counts = summary["counts"]
    reliability = summary["reliability"]
    max_marks = summary.get("maxMarks")
    story: List[Flowable] = [
        Spacer(1, 6 * mm),
        _p("EVALUATION REPORT", styles["eyebrow"]),
        _p(_e(title), styles["title"]),
    ]
    parts = [run_summary.get("templateName"), generated,
             f"{summary.get('scoredQuestions', 0)} questions scored", f"maximum {_fmt(max_marks)} marks"]
    story.append(_p(_e("  ·  ".join(str(part) for part in parts if part)), styles["subtitle"]))
    story.append(Spacer(1, 8 * mm))
    evaluated = counts["evaluated"]
    if not evaluated:
        story.append(_p("No evaluated answer sheets", styles["h2"]))
        reasons = []
        if counts["sheets"] == 0:
            reasons.append("The run contains no answer sheets.")
        if counts["unknownSet"]:
            n = counts["unknownSet"]
            reasons.append(f"{n} sheet{'' if n == 1 else 's'} {'has' if n == 1 else 'have'} an unknown question-paper set; "
                           "set a default set or correct the set values.")
        if counts["absent"] or counts["excluded"]:
            n = counts["absent"] + counts["excluded"]
            reasons.append(f"{n} sheet{'' if n == 1 else 's'} could not be read by OMR.")
        if not reasons:
            reasons.append("Add an answer key and evaluate again.")
        for reason in reasons:
            story.append(_p(_e(reason), styles["empty"]))
        return story
    reliability_value = reliability.get("alpha") if reliability.get("alpha") is not None else reliability.get("kr20")
    pass_info = summary["pass"]
    mean_pct = stats.get("meanPercent")
    tiles = [
        ("Students", f"{evaluated:,}", f"{counts['sheets']:,} sheets in run"),
        ("Mean", _fmt(stats.get("mean")), f"{_fmt_pct(mean_pct)} of {_fmt(max_marks)}"),
        ("Median", _fmt(stats.get("median")), f"{_fmt_pct(stats.get('medianPercent'))}"),
        ("Std. deviation", _fmt(stats.get("sd")), "population"),
        ("Highest", _fmt(stats.get("max")), _fmt_pct(_percent_of_total(result, stats.get("max")))),
        ("Lowest", _fmt(stats.get("min")), _fmt_pct(_percent_of_total(result, stats.get("min")))),
        ("Pass rate", _fmt_pct(pass_info.get("rate")) if pass_info["enabled"] else "–",
         f"{pass_info['count']:,} passed" if pass_info["enabled"] else "no pass mark set"),
        ("Reliability", _fmt_stat(reliability_value) if reliability_value is not None else "n/a",
         ("Cronbach's alpha · " if reliability.get("alpha") is not None else "KR-20 · ")
         + _reliability_label(reliability_value)[0] if reliability_value is not None else "needs 2+ students"),
    ]
    story.append(_tile_grid(tiles))
    story.append(Spacer(1, 4 * mm))
    story.append(SectionTitle("Score distribution", "How many students scored each total, with mean and median"))
    if charts is not None:
        image = _histogram_chart(charts, result, CONTENT_W, 205)
        if image is not None:
            story.append(image)
    story.append(Spacer(1, 3 * mm))
    story.append(SectionTitle("At a glance"))
    for sentence in _insights(result):
        story.append(_p(sentence, styles["bullet"]))
    return story


def _insights(result: Mapping[str, Any]) -> List[str]:
    summary = result["summary"]
    stats = summary["stats"]
    counts = summary["counts"]
    items = result.get("items") or []
    bullet = "•&nbsp;&nbsp;"
    evaluated = counts["evaluated"]
    lines = [
        f"{bullet}<b>{evaluated:,}</b> {_plural(evaluated, 'student was', 'students were')} evaluated. The average was "
        f"<b>{_fmt(stats['mean'])}</b> of {_fmt(summary['maxMarks'])} marks (<b>{_fmt_pct(stats.get('meanPercent'))}</b>)"
        + (f"; half the students scored {_fmt(stats['median'])} or more." if evaluated > 1 else "."),
    ]
    if stats["min"] == stats["max"]:
        lines.append(f"{bullet}Every student scored <b>{_fmt(stats['min'])}</b>, so spread, discrimination and "
                     "reliability cannot be measured.")
    else:
        lines.append(f"{bullet}Scores ranged from <b>{_fmt(stats['min'])}</b> to <b>{_fmt(stats['max'])}</b>; the middle "
                     f"half of the class scored between {_fmt(stats['q1'])} and {_fmt(stats['q3'])}.")
    if summary["pass"]["enabled"] and summary["pass"]["rate"] is not None:
        passed = summary["pass"]["count"]
        lines.append(f"{bullet}<b>{passed:,}</b> {_plural(passed, 'student', 'students')} passed "
                     f"(<b>{_fmt_pct(summary['pass']['rate'])}</b>); {summary['pass']['failCount']:,} did not.")
    sections = result.get("sections") or []
    if len(sections) > 1:
        ranked = sorted((section for section in sections if section.get("meanPercent") is not None),
                        key=lambda section: section["meanPercent"])
        if ranked:
            lines.append(f"{bullet}Strongest section: <b>{_e(ranked[-1]['name'])}</b> "
                         f"({_fmt_pct(ranked[-1]['meanPercent'])} average); weakest: <b>{_e(ranked[0]['name'])}</b> "
                         f"({_fmt_pct(ranked[0]['meanPercent'])}).")
    review = [item for item in items if set(item.get("flags") or []) & {"possible_miskey", "negative_discrimination"}]
    hardest = sorted((item for item in items if item.get("p") is not None), key=lambda item: item["p"])[:3]
    if review:
        names = ", ".join(_e(item["question"]) for item in review[:8])
        lines.append(f"{bullet}<b>{len(review)}</b> question(s) may have a wrong key or misleading wording: {names}. "
                     "See <i>Questions to review</i>.")
    if hardest:
        names = ", ".join(f"{_e(item['question'])} ({_fmt_share(item['p'])})" for item in hardest)
        lines.append(f"{bullet}Hardest questions (share answering correctly): {names}.")
    if counts["unknownSet"] or counts["absent"] or counts["excluded"] or counts["review"]:
        parts = []
        if counts["unknownSet"]:
            parts.append(f"{counts['unknownSet']} with an unknown set")
        if counts["absent"] or counts["excluded"]:
            parts.append(f"{counts['absent'] + counts['excluded']} unreadable")
        if counts["review"]:
            parts.append(f"{counts['review']} still flagged for OMR review (included)")
        lines.append(f"{bullet}Sheets not in the statistics or needing attention: {', '.join(parts)}.")
    return lines


def _stats_table(result: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> Table:
    summary = result["summary"]
    stats = summary["stats"]
    ci = stats.get("ci95")
    modes = stats.get("modes") or []
    left = [
        ("Students evaluated", f"{summary['counts']['evaluated']:,}"),
        ("Maximum marks", _fmt(summary.get("maxMarks"))),
        ("Mean", f"{_fmt(stats.get('mean'))}  ({_fmt_pct(stats.get('meanPercent'))})"),
        ("Median", _fmt(stats.get("median"))),
        ("Mode", ", ".join(_fmt(value) for value in modes[:4]) + (" …" if len(modes) > 4 else "") if modes else "none"),
        ("Standard deviation", _fmt(stats.get("sd"))),
        ("Variance", _fmt(stats.get("variance"))),
        ("95% CI of the mean", f"{_fmt(ci[0])} to {_fmt(ci[1])}" if ci else "–"),
    ]
    right = [
        ("Lowest", _fmt(stats.get("min"))),
        ("Highest", _fmt(stats.get("max"))),
        ("Range", _fmt(stats.get("range"))),
        ("Lower quartile (Q1)", _fmt(stats.get("q1"))),
        ("Upper quartile (Q3)", _fmt(stats.get("q3"))),
        ("Interquartile range", _fmt(stats.get("iqr"))),
        ("Skewness", _fmt_stat(stats.get("skewness"))),
        ("Excess kurtosis", _fmt_stat(stats.get("kurtosis"))),
    ]
    data = [[label_a, value_a, "", label_b, value_b] for (label_a, value_a), (label_b, value_b) in zip(left, right)]
    half = (CONTENT_W - 16) / 2
    table = Table(data, colWidths=[half * 0.58, half * 0.42, 16, half * 0.58, half * 0.42], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), _Fonts.regular, 8.2),
        ("TEXTCOLOR", (0, 0), (-1, -1), C["muted"]),
        ("FONT", (1, 0), (1, -1), _Fonts.bold, 8.4),
        ("FONT", (4, 0), (4, -1), _Fonts.bold, 8.4),
        ("TEXTCOLOR", (1, 0), (1, -1), C["ink"]),
        ("TEXTCOLOR", (4, 0), (4, -1), C["ink"]),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("ALIGN", (4, 0), (4, -1), "RIGHT"),
        ("LINEBELOW", (0, 0), (1, -1), 0.3, C["line"]),
        ("LINEBELOW", (3, 0), (4, -1), 0.3, C["line"]),
        ("TOPPADDING", (0, 0), (-1, -1), 3.4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.4),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]))
    return table


def _reliability_block(result: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> List[Flowable]:
    reliability = result["summary"]["reliability"]
    sem = reliability.get("sem")
    rows = []
    entries = [
        ("KR-20", reliability.get("kr20"),
         "How consistently the right/wrong pattern of the questions measures one ability (0 to 1; 0.70 or more is "
         "acceptable for a class test, 0.80 or more is good)."),
        ("Cronbach's alpha", reliability.get("alpha"),
         "The same consistency computed on the marks themselves, so partial credit and negative marking count."),
    ]
    for name, value, sentence in entries:
        label, tone = _reliability_label(value)
        rows.append([_p(f"<b>{name}</b>", styles["cell"]),
                     _p(f"<font size=10><b>{_fmt_stat(value)}</b></font>" if value is not None else "n/a", styles["cell"]),
                     _p(_chip(label, tone), styles["cell"]), _p(_e(sentence), styles["cell"])])
    sem_text = ("A student's true score is likely within about ±{0} marks of the reported total "
                "(±{1} for 95% confidence).").format(_fmt(sem), _fmt(2 * sem)) if sem is not None else (
        "Needs at least two students with different scores and two scored questions.")
    rows.append([_p("<b>Standard error of measurement</b>", styles["cell"]),
                 _p(f"<font size=10><b>{_fmt(sem)}</b></font>" if sem is not None else "n/a", styles["cell"]),
                 _p("marks" if sem is not None else "", styles["small"]), _p(_e(sem_text), styles["cell"])])
    table = Table(rows, colWidths=[96, 46, 66, CONTENT_W - 208], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.3, C["line"]),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
    ]))
    return [table]


def _section_table(result: Mapping[str, Any]) -> Table:
    header = ["Section", "Questions", "Max", "Mean", "Median", "SD", "Lowest", "Highest", "Mean %"]
    rows = [[_fit(section["name"], 120, size=7.4), str(section["count"]), _fmt(section["maxMarks"]), _fmt(section["mean"]),
             _fmt(section["median"]), _fmt(section["sd"]), _fmt(section["min"]), _fmt(section["max"]),
             _fmt_pct(section["meanPercent"])] for section in result.get("sections") or []]
    widths = [CONTENT_W - 8 * 48, *([48] * 8)]
    table = Table([header] + rows, colWidths=widths, hAlign="LEFT")
    style = _table_style(1, True, 7.6, len(rows) + 1)
    style.append(("ALIGN", (1, 0), (-1, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    return table


def _merit_table(result: Mapping[str, Any], top: int) -> List[Flowable]:
    students = [student for student in ranked_students(result) if student.get("rank") is not None][:top]
    if not students:
        return []
    display = _display_columns(result, 3)
    multi_set = len(result["config"].get("sets") or {}) > 1
    has_grade = bool(result["config"]["grading"]["bands"])
    has_pass = result["summary"]["pass"]["enabled"]
    fixed = [("Rank", 34), *([("Set", 30)] if multi_set else []), ("Total", 42), ("Percent", 46), ("Percentile", 52),
             *([("Grade", 38)] if has_grade else []), *([("Result", 40)] if has_pass else [])]
    name_cols = display or ["File"]
    free = CONTENT_W - sum(width for _title, width in fixed)
    name_width = free / len(name_cols)
    header = ["Rank", *name_cols, *[title for title, _w in fixed[1:]]]
    widths = [34, *([name_width] * len(name_cols)), *[width for _t, width in fixed[1:]]]
    rows = []
    for student in students:
        names = [student["values"].get(column, "") for column in display] if display else [student.get("file", "")]
        row = [_fmt(student["rank"]), *[_fit(value, name_width - 8) for value in names]]
        if multi_set:
            row.append(student.get("set") or "")
        row += [_fmt(student["total"]), _fmt_pct(student["percent"]), _fmt_pctl(student["percentile"])]
        if has_grade:
            row.append(student.get("grade") or "–")
        if has_pass:
            row.append("Pass" if student.get("pass") else "Fail")
        rows.append(row)
    table = Table([header] + rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = _table_style(1, True, 7.6, len(rows) + 1)
    style.append(("ALIGN", (1 + len(name_cols), 0), (-1, -1), "RIGHT"))
    style.append(("FONT", (1 + len(name_cols) + (1 if multi_set else 0), 1),
                  (1 + len(name_cols) + (1 if multi_set else 0), -1), _Fonts.bold, 7.6))
    for index in range(min(3, len(rows))):
        style.append(("TEXTCOLOR", (0, index + 1), (0, index + 1), C["accent"]))
        style.append(("FONT", (0, index + 1), (0, index + 1), _Fonts.bold, 7.6))
    table.setStyle(TableStyle(style))
    return [table]


def _review_list(result: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> List[Flowable]:
    items = result.get("items") or []
    groups: List[Tuple[str, str, List[str]]] = []
    miskey = []
    for item in items:
        if "possible_miskey" not in (item.get("flags") or []):
            continue
        options = item.get("options") or {}
        key_share = sum(options.get(option) or 0 for option in item.get("keyOptions") or [])
        suspects = item.get("miskeyOptions") or []
        rival = max(suspects, key=lambda option: options.get(option) or 0) if suspects else ""
        rival_share = options.get(rival) or 0
        distractor_r = (item.get("distractors") or {}).get(rival)
        key_r = item.get("keyPbis")
        reasons = []
        if rival_share > key_share:
            reasons.append(f"{_e(rival)} was chosen by more students ({_fmt_share(rival_share)} vs "
                           f"{_fmt_share(key_share)} for the key)")
        if distractor_r is not None and distractor_r > 0 and (key_r is None or distractor_r > key_r):
            reasons.append(f"students who chose {_e(rival)} scored higher on the rest of the test "
                           f"(r {_fmt_stat(distractor_r)} vs {_fmt_stat(key_r)} for the key)")
        miskey.append(f"<b>{_e(item['question'])}</b> (key {_e(item['key'])}): " + "; ".join(reasons) + ".")
    if miskey:
        groups.append(("Possible miskeys", "Check the answer key for these questions first.", miskey))
    negative = [f"<b>{_e(item['question'])}</b>: D {_fmt_stat(item['D'])}, p {_fmt_stat(item['p'])}"
                for item in items if "negative_discrimination" in (item.get("flags") or [])]
    if negative:
        groups.append(("Negative discrimination", "Stronger students did worse than weaker ones: look for ambiguous "
                       "wording, two defensible answers or a wrong key.", negative))
    hard = [f"<b>{_e(item['question'])}</b> ({_fmt_share(item['p'])})" for item in items
            if "too_hard" in (item.get("flags") or [])]
    if hard:
        groups.append(("Too hard (p < 0.30)", "Fewer than 30% answered correctly.", [", ".join(hard)]))
    easy = [f"<b>{_e(item['question'])}</b> ({_fmt_share(item['p'])})" for item in items
            if "too_easy" in (item.get("flags") or [])]
    if easy:
        groups.append(("Too easy (p > 0.90)", "More than 90% answered correctly; these add little information.",
                       [", ".join(easy)]))
    low = [f"<b>{_e(item['question'])}</b> (D {_fmt_stat(item['D'])})" for item in items
           if "low_discrimination" in (item.get("flags") or [])]
    if low:
        groups.append(("Low discrimination (D < 0.20)", "These barely separate stronger from weaker students.",
                       [", ".join(low)]))
    if not groups:
        return [_p("No question needs attention: every scored item has a sensible difficulty and discrimination.",
                   styles["body"])]
    story: List[Flowable] = []
    for title, lead, lines in groups:
        block: List[Flowable] = [_p(_e(title), styles["h3"]), _p(_e(lead), styles["small"]), Spacer(1, 2)]
        for line in lines[:40]:
            block.append(_p("•&nbsp;&nbsp;" + line, styles["bullet"]))
        if len(lines) > 40:
            block.append(_p(f"… and {len(lines) - 40} more (see the item analysis table).", styles["small"]))
        story.append(KeepTogether(block[:4]))
        story.extend(block[4:])
    return story


def _item_table(result: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> List[Flowable]:
    items = result.get("items") or []
    if not items:
        return []
    options: List[str] = []
    for item in items:
        for option in item.get("options") or {}:
            if option not in options:
                options.append(option)
    options = options[:6]
    header = ["Q", "Key", "p", "D", "r pb", *options, "Blank", "Multi", "Flags"]
    fixed = [44, 36, 30, 30, 30, *([27] * len(options)), 30, 28]
    widths = fixed + [CONTENT_W - sum(fixed)]
    flag_style = ParagraphStyle("flags", parent=styles["cell"], fontSize=6.6, leading=9.2)
    rows: List[List[Any]] = []
    for item in items:
        chips = []
        for flag in item.get("flags") or []:
            text, tone = FLAG_CHIP.get(flag, (flag, "neutral"))
            if flag == "nonfunctional_distractor" and item.get("nonfunctional"):
                text = f"Weak {','.join(item['nonfunctional'])}"
            chips.append(_chip(text, tone))
        shares = item.get("options") or {}
        rows.append([
            _fit(item["question"], 40, size=7.2), _fit(item.get("key") or "–", 32, size=7.2),
            _fmt_stat(item.get("p")), _fmt_stat(item.get("D")), _fmt_stat(item.get("pbis")),
            *[_fmt_share(shares.get(option)) if option in shares else "" for option in options],
            _fmt_share(item.get("blank")), _fmt_share(item.get("multi")),
            Paragraph(" ".join(chips), flag_style) if chips else "",
        ])

    def extra(start: int, count: int) -> List[tuple]:
        commands: List[tuple] = [("ALIGN", (len(header) - 1, 0), (-1, -1), "LEFT"),
                                 ("FONT", (0, 1), (0, -1), _Fonts.bold, 7.2),
                                 ("TEXTCOLOR", (0, 1), (0, -1), C["ink"])]
        for offset in range(count):
            item = items[start + offset]
            row = offset + 1
            flags = set(item.get("flags") or [])
            if item.get("p") is not None and flags & {"too_easy", "too_hard"}:
                commands.append(("TEXTCOLOR", (2, row), (2, row), C["warn"]))
            if item.get("D") is not None:
                tone = "bad" if item["D"] < 0 else ("warn" if item["D"] < 0.2 else "good")
                commands.append(("TEXTCOLOR", (3, row), (3, row), C[tone]))
                commands.append(("FONT", (3, row), (3, row), _Fonts.bold, 7.2))
            for position, option in enumerate(options):
                if option in (item.get("keyOptions") or []):
                    column = 5 + position
                    commands.append(("BACKGROUND", (column, row), (column, row), C["accent_soft"]))
                    commands.append(("TEXTCOLOR", (column, row), (column, row), C["accent_dark"]))
                    commands.append(("FONT", (column, row), (column, row), _Fonts.bold, 7.2))
        return commands

    # One table split by reportlab: item rows can wrap (flag chips), and the
    # number of questions is small enough for the split cost not to matter.
    return [_styled_table(header, rows, widths, extra, 2, 7.2)]


def _option_grid(result: Mapping[str, Any]) -> List[Flowable]:
    items = [item for item in result.get("items") or [] if item.get("n")]
    if not items:
        return []
    columns = 5
    gap = 6
    cell_width = (CONTENT_W - gap * (columns - 1)) / columns
    cell_height = 74
    flowables: List[Flowable] = []
    per_table = columns * 8
    for start in range(0, len(items), per_table):
        chunk = items[start:start + per_table]
        drawings = [_option_drawing(item, cell_width, cell_height) for item in chunk]
        rows = [drawings[index:index + columns] for index in range(0, len(drawings), columns)]
        data = []
        for row in rows:
            line: List[Any] = []
            for index in range(columns):
                line.append(row[index] if index < len(row) else "")
                if index < columns - 1:
                    line.append("")
            data.append(line)
        widths = [cell_width if index % 2 == 0 else gap for index in range(columns * 2 - 1)]
        table = Table(data, colWidths=widths, rowHeights=[cell_height + gap] * len(data), hAlign="LEFT")
        table.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                   ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), gap),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        flowables.append(table)
    return flowables


def _full_results(result: Mapping[str, Any]) -> List[Flowable]:
    students = ranked_students(result)
    if not students:
        return []
    display = _display_columns(result, 2)
    sections = [section["name"] for section in result.get("sections") or []]
    show_sections = 1 < len(sections) <= 6
    multi_set = len(result["config"].get("sets") or {}) > 1
    has_grade = bool(result["config"]["grading"]["bands"])
    has_pass = result["summary"]["pass"]["enabled"]
    tail = [("Total", 38), ("%", 38), ("Pctl", 40), *([("Grade", 32)] if has_grade else []),
            *([("Result", 36)] if has_pass else [])]
    section_cols = []
    if show_sections:
        for name in sections:
            width = min(64.0, max(36.0, pdfmetrics.stringWidth(name, _Fonts.bold, 6.8) + 10))
            section_cols.append((_fit(name, width - 8, _Fonts.bold, 6.8), width))
    lead = [("Rank", 30), *([("Set", 26)] if multi_set else [])]
    name_cols = display or ["File"]
    free = CONTENT_W - sum(w for _t, w in lead + section_cols + tail)
    name_width = max(60.0, free / len(name_cols))
    header = [lead[0][0], *name_cols, *[t for t, _w in lead[1:]], *[t for t, _w in section_cols], *[t for t, _w in tail]]
    widths = [lead[0][1], *([name_width] * len(name_cols)), *[w for _t, w in lead[1:]],
              *[w for _t, w in section_cols], *[w for _t, w in tail]]
    rows: List[List[Any]] = []
    for student in students:
        names = [student["values"].get(column, "") for column in display] if display else [student.get("file", "")]
        row: List[Any] = [_fmt(student.get("rank")) if student.get("rank") is not None else "–",
                          *[_fit(value, name_width - 8, size=7) for value in names]]
        if multi_set:
            row.append(student.get("set") or student.get("setValue") or "")
        if show_sections:
            row += [_fmt((student["sections"].get(name) or {}).get("marks")) for name in sections]
        if student.get("rank") is None:
            flag = "Absent" if "absent" in student.get("flags", []) else "Unknown set"
            row += [flag, "", "", *([""] if has_grade else []), *([""] if has_pass else [])]
        else:
            percent = student.get("percent")
            row += [_fmt(student.get("total")), "–" if percent is None else f"{float(percent):.1f}",
                    _fmt_pctl(student.get("percentile"))]
            if has_grade:
                row.append(student.get("grade") or "–")
            if has_pass:
                row.append("Pass" if student.get("pass") else "Fail")
        rows.append(row)
    first_number = 1 + len(name_cols)
    total_col = len(header) - len(tail)
    result_col = len(header) - 1 if has_pass else None

    def extra(start: int, count: int) -> List[tuple]:
        commands: List[tuple] = [("FONT", (total_col, 1), (total_col, -1), _Fonts.bold, 7)]
        if result_col is not None:
            for offset in range(count):
                if rows[start + offset][result_col] == "Fail":
                    commands.append(("TEXTCOLOR", (result_col, offset + 1), (result_col, offset + 1), C["bad"]))
        return commands

    title_space = SectionTitle("x", "y").height + 2
    return _paged_table(header, rows, widths, extra, first_number, 7,
                        PAGE_H - MARGIN_TOP - MARGIN_BOTTOM - title_space)


def _scheme_block(result: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> List[Flowable]:
    rows = [[_p(f"<b>{_e(label)}</b>", styles["cell"]), _p(_e(text), styles["cell"])]
            for label, text in scheme_summary(result["config"])]
    table = Table(rows, colWidths=[130, CONTENT_W - 130], hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, C["line"]),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                               ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
    story: List[Flowable] = [table]
    warnings = result.get("warnings") or []
    if warnings:
        story.append(Spacer(1, 4 * mm))
        story.append(_p("Notes from the evaluation", styles["h3"]))
        for message in warnings[:30]:
            story.append(_p("•&nbsp;&nbsp;" + _e(message), styles["small"]))
    return story


def _atomic_build(path: Path, build: Callable[[Path], None]) -> Path:
    """Build into a temporary file and move it into place.

    ASCII85 wrapping of compressed streams is switched off for the build: it
    only makes files bigger and, without reportlab's optional C accelerator,
    costs noticeable time on long reports.
    """
    from reportlab import rl_config

    path = Path(path)
    temp = path.with_name(f"{path.stem}.tmp-{os.getpid()}.pdf")
    previous_a85 = rl_config.useA85
    try:
        rl_config.useA85 = 0
        build(temp)
        os.replace(temp, path)
    except BaseException:
        try:
            temp.unlink()
        except OSError:
            pass
        raise
    finally:
        rl_config.useA85 = previous_a85
    return path


def write_analysis_pdf(
    path: Union[str, Path],
    result: Mapping[str, Any],
    run_summary: Optional[Mapping[str, Any]] = None,
    options: Optional[Mapping[str, Any]] = None,
) -> Path:
    """Write the multi-page A4 test analysis report and return its path.

    ``options``: ``topN`` (merit list size, 25), ``fullResults`` (append every
    student, True), ``itemTable`` / ``optionGrid`` (True), ``title`` (defaults
    to the evaluation name), ``fontPath`` / ``fontBoldPath`` (optional TTF).
    """
    run_summary = run_summary or {}
    opts = {**DEFAULT_OPTIONS, **(options or {})}
    _setup_fonts(opts)
    styles = _styles()
    summary = result["summary"]
    title = str(opts.get("title") or summary.get("name") or "Evaluation")
    generated = str(run_summary.get("evaluatedAt") or datetime.now().strftime("%d %b %Y, %H:%M"))
    template = str(run_summary.get("templateName") or "")
    evaluated = summary["counts"]["evaluated"]
    charts = _Charts() if evaluated else None

    story: List[Flowable] = _cover(result, run_summary, styles, charts, title, generated)
    if evaluated:
        story += [NextPageTemplate("body"), PageBreak()]
        story.append(SectionTitle("Results overview", "Percentage bands, grades and descriptive statistics"))
        bands = _bands_chart(charts, result, CONTENT_W if not result["grades"]["bands"] else CONTENT_W * 0.56, 170)
        grades = _grades_chart(charts, result, CONTENT_W * 0.42, 170)
        if grades is not None:
            pair = Table([[bands, grades]], colWidths=[CONTENT_W * 0.57, CONTENT_W * 0.43], hAlign="LEFT")
            pair.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                      ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(pair)
        else:
            story.append(bands)
        story += [Spacer(1, 4 * mm), _p("Test statistics", styles["h3"]), _stats_table(result, styles),
                  Spacer(1, 5 * mm), _p("Reliability", styles["h3"]), *_reliability_block(result, styles)]

        sections_chart = _sections_chart(charts, result, CONTENT_W, 180)
        if sections_chart is not None:
            story += [_Gap(6 * mm, 105 * mm),
                      SectionTitle("Section performance", "Average and spread of section scores (percent of each section's maximum)"),
                      sections_chart, Spacer(1, 3 * mm), _section_table(result)]

        merit = _merit_table(result, int(opts.get("topN") or 25))
        if merit:
            top = min(int(opts.get("topN") or 25), evaluated)
            story += [_Gap(8 * mm, 90 * mm),
                      SectionTitle("Merit list", f"Top {top} students by rank"), *merit]

        story += [_Gap(8 * mm, 60 * mm),
                  SectionTitle("Questions to review", "Items whose statistics suggest a key, wording or difficulty problem"),
                  *_review_list(result, styles)]

        scatter = _scatter_chart(charts, result, CONTENT_W, 245)
        if scatter is not None or opts.get("itemTable"):
            story += [_Gap(8 * mm, 130 * mm if scatter is not None else 50 * mm),
                      SectionTitle("Item analysis",
                                   "Difficulty p, discrimination D (upper vs lower 27%), corrected point-biserial and answer shares")]
            if scatter is not None:
                story += [scatter, Spacer(1, 4 * mm)]
            if opts.get("itemTable"):
                story.append(CondPageBreak(45 * mm))  # never start the table with an orphaned row or two
                story += _item_table(result, styles)
                story.append(Spacer(1, 2 * mm))
                story.append(_p("Option columns show the share choosing each single option; the key is highlighted. "
                                "r pb is the correlation of the item with the rest of the test.", styles["small"]))
        if opts.get("optionGrid"):
            grid = _option_grid(result)
            if grid:
                story += [PageBreak(), SectionTitle("Answer choices by question",
                                                    "Share of students choosing each option (key in blue, — blank, 2+ multiple marks)"),
                          *grid]
        story += [_Gap(8 * mm, 70 * mm), SectionTitle("Marking scheme"),
                  *_scheme_block(result, styles)]
        if opts.get("fullResults"):
            full = _full_results(result)
            if full:
                story += [PageBreak(), SectionTitle("Appendix: all results", "Every student in rank order"), *full]

    header_left = title + (f"  ·  {template}" if template else "")
    footer = f"Generated {generated} with CRATOR"

    def build(target: Path) -> None:
        doc = _document(target, title, header_left, "Evaluation report")
        doc.build(story, canvasmaker=_canvas_maker(footer))

    return _atomic_build(Path(path), build)


# ---------------------------------------------------------------------------
# Student report cards
# ---------------------------------------------------------------------------


def _student_name(student: Mapping[str, Any], display: Sequence[str]) -> Tuple[str, str]:
    """Headline and detail line of a report card, as on the checked sheets: the
    first student detail (in the order chosen under Student details) that has a
    value, then the next two ("Roll No 1001  ·  Class 10 B"). The scan's file
    name only when the student has no details at all."""
    shown: List[Tuple[str, str]] = []
    for column in display:
        value = " ".join(str(student["values"].get(column, "")).split())
        if value:
            shown.append((column, value))
    if shown:
        return shown[0][1], "  ·  ".join(f"{column} {value}" for column, value in shown[1:3])
    return str(student.get("file") or student.get("id")), ""


class AnswerGrid(Flowable):
    """Question / answer / key / marks columns for one student, drawn directly.

    Much faster than a styled ``Table`` (one report card per student) and it
    splits across pages for long papers. Records run down each column group.
    """

    ROW = 11.2
    HEAD = 15.0
    GAP = 8.0

    def __init__(self, records: Sequence[Tuple[str, Mapping[str, Any]]], width: float = CONTENT_W,
                 groups: int = 4, rows: Optional[int] = None) -> None:
        super().__init__()
        self.records = list(records)
        self.groups = max(1, min(groups, len(self.records)))
        self.rows = rows or max(1, math.ceil(len(self.records) / self.groups))
        self.width = width

    def wrap(self, avail_width: float, avail_height: float) -> Tuple[float, float]:
        self.height = self.HEAD + self.rows * self.ROW + 2
        return self.width, self.height

    def split(self, avail_width: float, avail_height: float) -> List[Flowable]:
        fit = int((avail_height - self.HEAD - 2) // self.ROW)
        if fit >= self.rows:
            return [self]
        if fit < 4:
            return []
        first = AnswerGrid(self.records[: fit * self.groups], self.width, self.groups, fit)
        rest = AnswerGrid(self.records[fit * self.groups:], self.width, self.groups)
        return [first, rest]

    def draw(self) -> None:
        canvas = self.canv
        regular, bold = _Fonts.regular, _Fonts.bold
        group_width = (self.width - self.GAP * (self.groups - 1)) / self.groups
        columns = (0.0, 0.3, 0.56, 0.82)  # Q, answer, key, marks as fractions of a group
        cell = group_width * 0.22
        top = self.height
        fills = {name: colors.HexColor(value) for name, value in VERDICT_FILL.items()}
        width_of = pdfmetrics.stringWidth

        def fitted(value: str, font: str, limit: float) -> str:
            return value if len(value) <= 3 else _fit(value, limit, font, 7)

        # Backgrounds and rules first, then all text in two text objects (one
        # BT/ET block per font instead of one per cell keeps this fast).
        labels = canvas.beginText()
        labels.setFont(bold, 7)
        values = canvas.beginText()
        values.setFont(regular, 7)
        headers = canvas.beginText()
        headers.setFont(bold, 6.8)
        headers.setFillColor(C["muted"])
        for group in range(self.groups):
            x0 = group * (group_width + self.GAP)
            for title, fraction in (("Q", None), ("Answer", columns[1]), ("Key", columns[2]), ("Marks", columns[3])):
                if fraction is None:
                    headers.setTextOrigin(x0 + 3, top - 10)
                else:
                    headers.setTextOrigin(x0 + group_width * (fraction + 0.11) - width_of(title, bold, 6.8) / 2, top - 10)
                headers.textOut(title)
            canvas.setStrokeColor(C["ink"])
            canvas.setLineWidth(0.8)
            canvas.line(x0, top - self.HEAD + 1, x0 + group_width, top - self.HEAD + 1)
            canvas.setLineWidth(0.25)
            canvas.setStrokeColor(C["line"])
            for row in range(self.rows):
                index = group * self.rows + row
                if index >= len(self.records):
                    break
                column, record = self.records[index]
                y = top - self.HEAD - (row + 1) * self.ROW
                verdict = record.get("v")
                muted = verdict in ("dropped", "ignored")
                fill = fills.get(verdict)
                if fill is not None and not muted:
                    canvas.setFillColor(fill)
                    canvas.rect(x0 + group_width * columns[1], y + 0.6, group_width * 0.24, self.ROW - 1.2,
                                stroke=0, fill=1)
                canvas.line(x0, y, x0 + group_width, y)
                labels.setFillColor(C["faint"] if muted else C["ink"])
                labels.setTextOrigin(x0 + 3, y + 3.3)
                labels.textOut(fitted(str(column), bold, group_width * 0.28 - 4))
                values.setFillColor(C["faint"] if muted else C["text"])
                for value, fraction in ((record.get("r") or "–", columns[1]), (record.get("k") or "", columns[2]),
                                        (_fmt(record.get("m")), columns[3])):
                    text = fitted(str(value), regular, cell)
                    values.setTextOrigin(x0 + group_width * (fraction + 0.11) - width_of(text, regular, 7) / 2, y + 3.3)
                    values.textOut(text)
        canvas.drawText(headers)
        canvas.drawText(labels)
        canvas.drawText(values)


def _question_grid(student: Mapping[str, Any], styles: Dict[str, ParagraphStyle]) -> List[Flowable]:
    records = list((student.get("questions") or {}).items())
    if not records:
        return []
    legend = "  ".join(_chip(VERDICT_LABEL[name], tone) for name, tone in (
        ("correct", "good"), ("wrong", "bad"), ("multi", "warn"), ("partial", "accent"), ("blank", "neutral")))
    return [AnswerGrid(records), Spacer(1, 2 * mm), _p("Answer cell colour: " + legend, styles["small"])]


def write_student_reports_pdf(
    path: Union[str, Path],
    result: Mapping[str, Any],
    run_summary: Optional[Mapping[str, Any]] = None,
    options: Optional[Mapping[str, Any]] = None,
) -> Path:
    """Write one report card per evaluated student (rank order) and return the path."""
    run_summary = run_summary or {}
    opts = {**DEFAULT_OPTIONS, **(options or {})}
    _setup_fonts(opts)
    styles = _styles()
    summary = result["summary"]
    title = str(opts.get("title") or summary.get("name") or "Evaluation")
    generated = str(run_summary.get("evaluatedAt") or datetime.now().strftime("%d %b %Y, %H:%M"))
    template = str(run_summary.get("templateName") or "")
    students = [student for student in ranked_students(result) if student.get("rank") is not None]
    # The first three student details; with several sets the set is in the caption ("Set B"), not repeated.
    several_sets = len(result["config"].get("sets") or {}) > 1
    display = [column for column in _display_columns(result, 4)
               if not (several_sets and column == result["config"].get("setColumn"))][:3]
    stats = summary["stats"]
    sections = result.get("sections") or []
    section_mean = {section["name"]: section.get("meanPercent") for section in sections}
    has_grade = bool(result["config"]["grading"]["bands"])
    has_pass = summary["pass"]["enabled"]
    evaluated = summary["counts"]["evaluated"]

    story: List[Flowable] = []
    if not students:
        story += [Spacer(1, 20 * mm), _p("No evaluated students", styles["h2"]),
                  _p("Add an answer key and evaluate the run to create report cards.", styles["empty"])]
    for index, student in enumerate(students):
        if index:
            story.append(PageBreak())
        name, detail = _student_name(student, display)
        caption = "  ·  ".join(part for part in (detail, f"Set {student['set']}" if several_sets and student.get("set") else "") if part)
        story += [_p("STUDENT REPORT", styles["eyebrow"]), _p(_e(name), ParagraphStyle("name", parent=styles["title"],
                                                                                       fontSize=20, leading=24)),
                  _p(_e(caption), styles["subtitle"]), Spacer(1, 5 * mm)]
        tiles = [
            ("Score", f"{_fmt(student['total'])} / {_fmt(student['max'])}",
             f"class average {_fmt(stats.get('mean'))}"),
            ("Percent", _fmt_pct(student.get("percent")), f"class average {_fmt_pct(stats.get('meanPercent'))}"),
            ("Rank", f"{_fmt(student.get('rank'))}", f"of {evaluated:,} students"),
            ("Percentile", _fmt_pctl(student.get("percentile")),
             "share at or below" if summary.get("percentileMethod") == "nta" else "mid-rank"),
        ]
        if has_grade or has_pass:
            grade = student.get("grade") or "–"
            outcome = "" if student.get("pass") is None else ("Passed" if student["pass"] else "Not passed")
            tiles.append(("Grade" if has_grade else "Result", grade if has_grade else outcome,
                          outcome if has_grade else ""))
        columns = len(tiles)
        story.append(_tile_grid(tiles, columns=columns, height=60))
        if len(sections) > 1:
            rows = [(section["name"], (student["sections"].get(section["name"]) or {}).get("percent"),
                     section_mean.get(section["name"])) for section in sections]
            story += [Spacer(1, 2 * mm), _p("Sections", styles["h3"]), _section_bars_drawing(rows, CONTENT_W)]
            from src.scoring.excel_results import counted_columns

            # Multiple marks and Invalid get their own columns when any student has one (inspection S1).
            counted = [(label.replace("Multiple marks", "Multiple"), key) for label, key in counted_columns(result)]
            detail_rows = [["Section", *(label for label, _key in counted), "Marks", "Max", "Percent"]]
            numbers = len(counted) + 3
            number_w = 52 if numbers <= 6 else 46
            for section in sections:
                body = student["sections"].get(section["name"]) or {}
                detail_rows.append([_fit(section["name"], min(150, CONTENT_W - numbers * number_w - 8), size=7.4),
                                    *(str(body.get(key, 0)) for _label, key in counted), _fmt(body.get("marks")),
                                    _fmt(body.get("max")), _fmt_pct(body.get("percent"))])
            table = Table(detail_rows, colWidths=[CONTENT_W - numbers * number_w, *([number_w] * numbers)], hAlign="LEFT")
            style = _table_style(1, True, 7.4, len(detail_rows))
            style.append(("ALIGN", (1, 0), (-1, -1), "RIGHT"))
            table.setStyle(TableStyle(style))
            story += [Spacer(1, 2 * mm), table]
        story += [Spacer(1, 3 * mm), _p("Answers", styles["h3"]), *_question_grid(student, styles)]

    header_left = title + (f"  ·  {template}" if template else "")
    footer = f"Generated {generated} with CRATOR"

    def build(target: Path) -> None:
        doc = _document(target, title, header_left, "Student report", cover=False)
        doc.build(story, canvasmaker=_canvas_maker(footer))

    return _atomic_build(Path(path), build)
