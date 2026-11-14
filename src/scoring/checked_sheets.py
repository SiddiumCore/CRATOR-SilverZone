"""Checked sheets: each student's scanned sheet with the marking drawn on it.

One JPG per graded student: the straightened scan with

* a compact header strip added above the sheet (about 130 px at 1,600 px
  wide; nothing on the sheet is covered): the student as the report's
  student details give them (the first in large type, the next two small),
  the exam and set, the total of the maximum and percentage, grade, pass or
  fail, the marks of every section on one line, the answer counts and a
  legend. No rank and no file name (only when the student has no details);
* on every scored question, boxes coloured by option, not by the question's
  verdict: green around every option of the right answer (the student's own
  filled bubble, or an empty one: the answer they missed), red around every
  option the student marked that is not part of it, grey around the marks of
  a question that is not scored (bonus, dropped, beyond an attempt limit); a
  round badge beside the question (tick, cross, dash, star or slash) and the
  marks earned for it (+4, −1, 0). Nothing else is drawn on the scan.

Geometry is exact by construction: the image is the aligned page rendered from
the original scan through the run's page->scan transform (the transform the
bubbles were read with), so the template's bubble rectangles apply directly.
The scan is never read again for marks: what is drawn is what was scored
(``evaluation_result.json`` with the run record, including reviewer edits).
Badges go where the sheet has no print: a print map is made once per batch
from the first aligned scans (:class:`InkMap`), so they never cover printed
question numbers, option letters or text.

Speed: the parent builds a small picklable spec per student; a pool of spawned
worker processes (as many as the CPU budget the caller passes) decodes, warps,
draws and encodes with OpenCV and writes the files itself. Greyscale scans are
decoded and warped as one channel. Text is rendered with Pillow from a
TrueType font: the app's own Geist when the UI files are present, else
reportlab's Bitstream Vera (always bundled); marks labels are rendered once
per worker and reused as alpha masks.

A batch is written into ``<stem> Checked sheets.tmp-<pid>`` and swapped in
only when complete; a stopped grading leaves at most that folder, which
:func:`src.scoring.pipeline.remove_temp_files` deletes.

Grades & ranking > Student details previews the header strip while its order
is changed: :func:`header_preview` draws it with the same renderer and cache
as :func:`render_student`, so the preview is the sheet's header, pixel for pixel.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import cv2
import numpy as np

from src.engine.template_documents import template_file
from src.runtime_paths import is_packaged, resource_root

CHECKED_SUFFIX = " Checked sheets"
# Output width of the sheet in pixels: the scan's own detail, kept between these.
MIN_WIDTH = 1600
MAX_WIDTH = 1800
WIDTH_LIMITS = (1000, 4000)  # what a caller may ask for instead
JPEG_QUALITY = 88
# Raise when the look of the sheets or of their header changes: it is part of the
# ETags in agent/api_eval.py, so a browser never keeps an image drawn the old way.
DRAWING_VERSION = 2
# Corner markers sit on the frame corners: a margin (fraction of the page width)
# shows them whole, with the sheet's title above the frame.
MARKER_MARGIN = 0.05
CHUNK = 6  # sheets per worker task
MIN_SHEETS_FOR_PROCESSES = 24  # fewer: threads in this process (no start-up cost)
MAX_PROCESSES = 32
REFERENCE_WIDTH = 1600.0  # header sizes below are for this width and scale with the image

# Palette (RGB). Reads on white, bone and tinted (pink, green) paper; every mark
# on the sheet gets a thin white halo. Boxes use only correct, wrong and neutral.
RGB: Dict[str, Tuple[int, int, int]] = {
    "correct": (22, 150, 74),
    "wrong": (220, 38, 38),
    "partial": (217, 119, 6),
    "neutral": (100, 116, 139),
    "blank": (148, 163, 184),
    "accent": (13, 116, 128),
    "ink": (20, 24, 29),
    "text": (67, 76, 86),
    "muted": (102, 112, 123),
    "faint": (148, 156, 166),
    "line": (224, 229, 235),
    "chip": (246, 248, 250),
    "band": (243, 245, 248),
    "track": (226, 231, 237),
    "white": (255, 255, 255),
    "good_soft": (226, 243, 232),
    "good_ink": (21, 112, 58),
    "bad_soft": (252, 231, 229),
    "bad_ink": (175, 35, 30),
    "warn_soft": (252, 241, 217),
    "warn_ink": (146, 84, 0),
    "accent_soft": (226, 241, 242),
    "accent_ink": (10, 93, 102),
}

# The badge beside a question shows its verdict; the boxes show each option
# (Renderer.draw_marks): green part of the right answer, red marked but not
# part of it, grey a mark on a question that is not scored.
BADGE_GLYPH = {"correct": "tick", "wrong": "cross", "invalid": "cross", "multi": "cross", "partial": "tick",
               "blank": "dash", "bonus": "star", "dropped": "slash", "ignored": "slash"}
BADGE_COLOUR = {"correct": "correct", "wrong": "wrong", "invalid": "wrong", "multi": "wrong", "partial": "partial",
                "blank": "blank", "bonus": "neutral", "dropped": "neutral", "ignored": "neutral"}
HOLLOW_BADGES = {"blank", "dropped", "ignored"}
NOT_SCORED = frozenset({"bonus", "dropped", "ignored"})  # the marks are boxed in grey; no answer is shown

_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}
_NAME_HINT = re.compile(r"name", re.IGNORECASE)
_ID_HINT = re.compile(r"roll|\bid\b|admission|reg|code|barcode|serial|candidate|enrol|number|\bno\b", re.IGNORECASE)

Rect = Tuple[float, float, float, float]  # x, y, width, height (page px)


class CheckedSheetError(ValueError):
    """A checked sheet cannot be drawn (message for people; ``status``: the HTTP status to answer with)."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


# ---------------------------------------------------------------------------
# Text and names
# ---------------------------------------------------------------------------


def format_marks(value: Any) -> str:
    """Marks as a label: +4, −1, 0, +2.5, −0.25 (true minus sign)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(number):
        return ""
    number = round(number, 2)
    if number == 0:
        return "0"
    text = f"{abs(number):.2f}".rstrip("0").rstrip(".")
    return ("+" if number > 0 else "\u2212") + text


def format_number(value: Any, digits: int = 2) -> str:
    """286, 71.5, −3: no trailing zeros; '–' for no value."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "\u2013"
    if not math.isfinite(number):
        return "\u2013"
    # Rounded as the app's screens round (JavaScript toFixed: the exact value, halves away
    # from zero), so a sheet never shows 80.2% where the Students table shows 80.3%.
    places = max(0, int(digits))
    text = str(Decimal(number).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))
    if "." in text:  # trailing zeros of the decimals only: 80 stays 80
        text = text.rstrip("0").rstrip(".")
    if text in ("-0", ""):
        text = "0"
    return text.replace("-", "\u2212")


def plural(count: int, one: str, many: Optional[str] = None) -> str:
    return f"{count:,} {one if count == 1 else (many or one + 's')}"


def checked_dir_name(stem: str) -> str:
    return f"{stem}{CHECKED_SUFFIX}"


def _safe_part(text: str) -> str:
    cleaned = "".join("_" if ch in '<>:"/\\|?*' or ord(ch) < 32 else ch for ch in str(text))
    return " ".join(cleaned.split()).strip(" .")


def identity_columns(config: Mapping[str, Any], meta: Optional[Mapping[str, Any]]) -> Tuple[List[str], List[str]]:
    """``(columns, codes)``: the student details a checked sheet shows.

    The ones chosen for the reports (``studentColumns``, in that order; no
    codes). With none chosen, the template's suggestion: its name fields and
    student ID, and separately its barcode/QR/ICR values, which are shown only
    for a student without a name or ID value (:func:`person_and_columns`).
    """
    chosen = [str(column) for column in config.get("studentColumns") or []]
    if chosen or not meta:
        return chosen, []
    from src.scoring.config import default_student_columns

    try:
        primary = default_student_columns(meta, codes_too=False)
        return primary, [column for column in default_student_columns(meta) if column not in primary]
    except Exception:
        return [], []


def with_sheet_values(student: Mapping[str, Any], sheet: Mapping[str, Any], columns: Sequence[str]) -> Dict[str, Any]:
    """The student with a value for every column of ``columns``: the result keeps
    only the chosen report columns, the run's sheet has every column as read."""
    own = student.get("values") or {}
    read = sheet.get("values") or {}
    values = {column: own.get(column) if str(own.get(column) or "").strip() else read.get(column) for column in columns}
    return dict(student, values={column: "" if value is None else str(value) for column, value in values.items()})


def person_and_columns(student: Mapping[str, Any], sheet: Mapping[str, Any],
                       columns: Sequence[str], codes: Sequence[str]) -> Tuple[Dict[str, Any], List[str]]:
    """The student with the values of the details shown, and those details: the
    codes (a fallback, see :func:`identity_columns`) only when no other column
    has a value. The scan's file name is used only when none has."""
    person = with_sheet_values(student, sheet, list(columns) + [column for column in codes if column not in columns])
    if codes and not student_details(person, columns):
        return person, list(codes)
    return person, list(columns)


def student_details(student: Mapping[str, Any], columns: Sequence[str], skip: Sequence[str] = ()) -> List[Tuple[str, str]]:
    """``(column, value)`` of every column with a value, in the chosen order."""
    values = student.get("values") or {}
    shown: List[Tuple[str, str]] = []
    for column in columns:
        if column in skip:
            continue
        value = " ".join(str(values.get(column) or "").split())
        if value:
            shown.append((str(column), value))
    return shown


def student_identity(student: Mapping[str, Any], columns: Sequence[str]) -> Tuple[str, str]:
    """``(name, roll)`` of a student from the report columns (either may be empty): the file name's parts."""
    values = student.get("values") or {}

    def value(column: str) -> str:
        return str(values.get(column) or "").strip()

    name = next((value(c) for c in columns if _NAME_HINT.search(c) and value(c)), "")
    roll = next((value(c) for c in columns if not _NAME_HINT.search(c) and _ID_HINT.search(c) and value(c)), "")
    return name, roll


def file_stem_for(student: Mapping[str, Any], columns: Sequence[str]) -> str:
    """'<Roll> - <Name>', else whichever exists, else the scan's file name (no extension)."""
    name, roll = student_identity(student, columns)
    parts = [part for part in (_safe_part(roll), _safe_part(name)) if part]
    stem = " - ".join(parts) if parts else _safe_part(Path(str(student.get("file") or "")).stem)
    stem = stem or f"Sheet {int(student.get('index') or 0) + 1}"
    if len(stem) > 80:  # with the folder, well inside Windows' 260-character path limit
        stem = stem[:80].rstrip(" .-")
    if stem.split(".")[0].strip().upper() in _RESERVED_NAMES:
        stem = f"_{stem}"
    return stem


def unique_names(stems: Iterable[str], suffix: str = ".jpg") -> List[str]:
    """File names from stems, numbered ' (2)', ' (3)'... where they repeat (case-insensitive)."""
    used: set = set()
    names = []
    for stem in stems:
        candidate, counter = stem, 2
        while candidate.lower() in used:
            candidate = f"{stem} ({counter})"
            counter += 1
        used.add(candidate.lower())
        names.append(candidate + suffix)
    return names


def _local_stamp(value: Any) -> str:
    """'5 Oct 2026, 14:05' from an ISO time (UTC or local), else the text as given."""
    text = str(value or "").strip()
    if not text:
        return datetime.now().strftime("%d %b %Y, %H:%M").lstrip("0")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return text
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%d %b %Y, %H:%M").lstrip("0")


# ---------------------------------------------------------------------------
# Template geometry (once per batch)
# ---------------------------------------------------------------------------


def _overlap(a: Rect, b: Rect) -> float:
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return width * height if width > 0 and height > 0 else 0.0


def _label_width(text: str, size: float) -> float:
    """Approximate width of a marks label (digits, sign, point) in page px."""
    return sum(0.32 if ch in ".," else 0.6 for ch in text) * size + 0.1 * size


def located_sheets(output_dir: Path, sheets: Sequence[Mapping[str, Any]]) -> Sequence[Mapping[str, Any]]:
    """The sheets, each with ``scanFrom``, its batch: ``scan_file`` then finds the sheet's own scan where it is now
    (Processed_files / Error_files after a move, ADR-057; ``path`` stays where it was read). No look at the disk here.
    The Results index's sheets (``results_index.IndexSheets``, ``located``) carry ``scanFrom`` already: they are not
    copied into a list of the whole batch."""
    if getattr(sheets, "located", False):
        return sheets
    return [dict(sheet, scanFrom=str(output_dir)) if not sheet.get("scanAt") else sheet for sheet in sheets]


def scan_file(item: Mapping[str, Any]) -> str:
    """The file of a sheet's scan: only the sheet's own scan (its fingerprint), where it is now; "" when it is not
    available (never another file at its place, ADR-057). A spec given its ``scanAt`` is taken as it is."""
    if item.get("scanAt"):
        return str(item["scanAt"])
    if item.get("scanFrom"):
        from src.generic.sheet_files import locate_scan

        found = locate_scan(Path(str(item["scanFrom"])), dict(item))
        return str(found) if found is not None else ""
    return str(item.get("path") or "")


def template_parts(output_dir: Path) -> Tuple[Dict[str, Any], Dict[str, Any], List[int]]:
    """``(document, meta, page)`` of a run's template; legacy templates are described as fields."""
    from src.generic.fields import import_legacy
    from src.generic.runstore import load_template_meta

    document, meta = load_template_meta(Path(output_dir))
    if meta is None:
        meta = import_legacy(document).get("crator")
    page = document.get("pageDimensions")
    if not meta or not isinstance(page, list) or len(page) != 2:
        raise CheckedSheetError("The run's template cannot be read, so its bubbles cannot be located.")
    return document, meta, [int(page[0]), int(page[1])]


def render_extent(meta: Optional[Mapping[str, Any]], document: Mapping[str, Any], page: Sequence[int]) -> List[float]:
    """Page-px rectangle drawn: the frame and every zone, with a margin when corner markers sit on the frame corners."""
    from src.generic.review import view_extent

    x, y, w, h = (float(v) for v in view_extent(dict(meta) if meta else None, page))
    uses_markers = any(str((item or {}).get("name")) == "CropOnMarkers" for item in document.get("preProcessors") or [])
    if uses_markers:
        margin = float(round(MARKER_MARGIN * float(page[0])))
        x0, y0 = min(x, -margin), min(y, -margin)
        x1, y1 = max(x + w, float(page[0]) + margin), max(y + h, float(page[1]) + margin)
        x, y, w, h = x0, y0, x1 - x0, y1 - y0
    return [x, y, w, h]


def _question_marks(config: Mapping[str, Any], column: str) -> List[float]:
    """The marks a question can give (to size its label): right, wrong, blank, a
    numeric multiple-mark penalty and, in a partial-marking section, the widest
    partial credit (two decimals, "+2.99", "−0.99")."""
    from src.scoring.config import merge_marks

    marks: Dict[str, Any] = dict(config.get("marks") or {})
    partial = False
    for section in config.get("sections") or []:
        if column in (section.get("questions") or []):
            if section.get("marks"):
                marks = dict(section["marks"])
            partial = str(section.get("partial") or "none") != "none"
            break
    override = (config.get("overrides") or {}).get(column) or {}
    if override.get("marks"):
        marks = merge_marks(marks, override["marks"])
    try:
        weight = float(override.get("weight", 1.0) or 1.0)
    except (TypeError, ValueError):
        weight = 1.0
    values: Dict[str, float] = {}
    for key in ("correct", "wrong", "blank", "multi"):
        try:
            values[key] = float(marks.get(key, 0)) * weight
        except (TypeError, ValueError):
            continue  # "multi": "wrong" (the wrong-answer marks)
    if partial:
        right, wrong = values.get("correct", 1.0), values.get("wrong", 0.0)
        values["partial"] = right - 0.01 if right > 0 else 0.99
        if wrong < 0:
            values["penalty"] = wrong + 0.01  # per-option schemes: a fraction of the wrong marks
    return list(values.values()) or [1.0]


# Badge sizes, tried in order for every field: (badge diameter and gap as a
# fraction of the bubble size, label size as a fraction of the badge, label shown).
_LEVELS = ((0.95, 0.36, 0.84, True), (0.84, 0.3, 0.76, True), (0.78, 0.28, 0.0, False), (0.62, 0.2, 0.0, False))
# A badge with no free place may cover this much (cost per area; about a quarter
# print): the edge of its own printed bubble, not a question number.
_FALLBACK_COVER = 0.75
INK_SCALE = 0.5  # the print map is kept at half the page resolution
INK_SHEETS = 3  # scans the print map is made from


class InkMap:
    """Where the sheet has print (text, lines, numbers), in page px, from a few aligned scans.

    A pixel is print when it is clearly darker than the paper around it
    (local contrast on the darkest colour channel), so coloured print counts
    and tinted panels do not. Queries use an integral image: O(1) per rectangle.
    """

    def __init__(self, ink: np.ndarray, origin: Tuple[float, float], scale: float) -> None:
        self.integral = cv2.integral(ink.astype(np.uint8))
        self.origin = origin
        self.scale = scale
        self.shape = ink.shape

    def coverage(self, rect: Rect) -> float:
        """Share of a page-px rectangle that is print (0..1)."""
        x, y, w, h = rect
        x0 = int(math.floor((x - self.origin[0]) * self.scale))
        y0 = int(math.floor((y - self.origin[1]) * self.scale))
        x1 = int(math.ceil((x + w - self.origin[0]) * self.scale))
        y1 = int(math.ceil((y + h - self.origin[1]) * self.scale))
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.shape[1], x1), min(self.shape[0], y1)
        if x1 <= x0 or y1 <= y0:
            return 0.0
        total = self.integral[y1, x1] - self.integral[y0, x1] - self.integral[y1, x0] + self.integral[y0, x0]
        return float(total) / float((x1 - x0) * (y1 - y0))

    @classmethod
    def from_sheets(cls, sheets: Sequence[Mapping[str, Any]], extent: Sequence[float]) -> Optional["InkMap"]:
        """From the first readable aligned scans (None when none can be read)."""
        ex, ey, ew, eh = (float(v) for v in extent)
        width, height = max(1, int(round(ew * INK_SCALE))), max(1, int(round(eh * INK_SCALE)))
        output_to_page = np.array([[ew / width, 0.0, ex], [0.0, eh / height, ey], [0.0, 0.0, 1.0]])
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        combined = None
        used = 0
        for sheet in sheets:
            values = sheet.get("M") or []
            if len(values) != 9:
                continue
            image = cv2.imread(scan_file(sheet), cv2.IMREAD_COLOR)
            if image is None:
                continue
            matrix = np.asarray(values, dtype=np.float64).reshape(3, 3)
            native = page_scale(values) or 1.0
            shrink = native / INK_SCALE
            if shrink > 1.5:
                from src.engine.imaging import scaling_matrix as resize_matrix

                target = (max(1, int(round(image.shape[1] / shrink))), max(1, int(round(image.shape[0] / shrink))))
                matrix = resize_matrix(image.shape[1], image.shape[0], target[0], target[1]) @ matrix
                image = cv2.resize(image, target, interpolation=cv2.INTER_AREA)
            page = cv2.warpPerspective(image, matrix @ output_to_page, (width, height),
                                       flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                       borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
            darkest = page.min(axis=2)
            paper = cv2.dilate(darkest, kernel)
            ink = (paper.astype(np.int16) - darkest.astype(np.int16)) > 45
            combined = ink if combined is None else (combined | ink)
            used += 1
            if used >= INK_SHEETS:
                break
        if combined is None:
            return None
        combined = cv2.dilate(combined.astype(np.uint8), np.ones((3, 3), np.uint8))
        return cls(combined, (ex, ey), INK_SCALE)


# Where a badge may go, by how the field's options run.
_SIDES = {"rows": ("right", "left"), "cols": ("below", "above"), "joined": ("below", "right", "above", "left")}


def _obstacles(meta: Mapping[str, Any], print_known: bool = False) -> List[Rect]:
    """Rectangles a badge must not cover: every bubble field, every zone, the write-in
    boxes and title above grids read as one value (roll number, numeric answer)
    and, when the print map is not known, the print expected around rows and
    columns of options (question numbers, option letters).
    """
    from src.generic.fields import field_bounds

    obstacles: List[Rect] = []
    for field in meta.get("fields") or []:
        x0, y0, x1, y1 = field_bounds(field)
        width, height = x1 - x0, y1 - y0
        bw, bh = float(field["bubble"][0]), float(field["bubble"][1])
        obstacles.append((x0, y0, width, height))
        if field.get("join") is not None:  # empty write-in boxes look like paper inside
            obstacles.append((x0 - 0.3 * bw, y0 - 2.8 * bh, width + 0.6 * bw, 2.8 * bh))
        elif print_known:
            continue
        elif field["axis"] == "rows":
            obstacles.append((x0 - 1.6 * bw, y0, 1.6 * bw, height))
            obstacles.append((x0, y0 - 1.3 * bh, width, 1.3 * bh))
        else:
            obstacles.append((x0, y0 - 1.4 * bh, width, 1.4 * bh))
            obstacles.append((x0 - 1.3 * bw, y0, 1.3 * bw, height))
    for zone in meta.get("zones") or []:
        rect = zone.get("rect")
        if isinstance(rect, (list, tuple)) and len(rect) == 4:
            obstacles.append((float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])))
    return obstacles


def _key_texts(config: Mapping[str, Any], column: str, question: Optional[Mapping[str, Any]]) -> List[str]:
    """Every set's answer for a column as the label shows it ("key 12.5"): numeric answers are text."""
    from src.scoring.config import parse_answer

    texts = []
    for body in (config.get("sets") or {}).values():
        try:
            key = parse_answer((body.get("answers") or {}).get(column), question)
        except ValueError:
            continue
        if key is not None and key.display and key.display != "*":
            texts.append(key_label(key.display))
    return texts


def key_label(display: str) -> str:
    """'key 12.5', 'key −1.5', 'key 2 to 3': the answer as a label (true minus signs)."""
    return "key " + re.sub(r"(?<![\w.])-(?=\d|\.\d)", "\u2212", str(display))


def build_geometry(meta: Mapping[str, Any], document: Mapping[str, Any], page: Sequence[int],
                   questions_meta: Sequence[Mapping[str, Any]], config: Mapping[str, Any],
                   ink: Optional[InkMap] = None) -> Dict[str, Any]:
    """Where everything is drawn, in page px, for every scored column of the template.

    ``questions``: column -> ``{"bubbles": {value: rect}}`` (option questions)
    or ``{"digits": [{value: rect}, ...], "labels": [...]}`` (a joined numeric
    answer), plus the badge centre (``badge``), its diameter (``d``), the
    marks label size (``label``, 0 = no label), the label's side of the
    badge (``dir``) and the bubble pitch (``pitch``, which limits box sizes).

    Badges go right of rows of options (else left), below columns of options
    (else above), and below grids read as one value (else right, above,
    left), where they cover no bubbles, print (``ink``, the sheet's print
    map; without one, where question numbers and option letters usually are),
    write-in boxes, zones or other badges, and, after the options (right of a
    row, below a column), no nearer the next print than their own bubbles.
    Every question of a field uses the largest size that fits nearly all of
    them; a question that still does not fit takes the smaller sizes, then the
    place that covers least. A field without clear room for its badges (more
    than 15% of its questions) has none (``badge`` None): the boxes alone show
    its verdicts.
    """
    from src.generic.fields import engine_labels, field_values, join_column

    page = [int(page[0]), int(page[1])]
    extent = render_extent(meta, document, page)
    extent_rect: Rect = (extent[0], extent[1], extent[2], extent[3])
    wanted = {str(item["column"]) for item in questions_meta}
    meta_by_column = {str(item["column"]): item for item in questions_meta}
    obstacles = _obstacles(meta, print_known=ink is not None)
    questions: Dict[str, Dict[str, Any]] = {}
    placed: List[Rect] = []
    records: List[Tuple[Mapping[str, Any], List[str]]] = []  # question fields and their columns
    bare: List[int] = []  # records whose questions show no badges

    def footprint(group: Mapping[str, Any], side: str, level: Tuple[float, float, float, bool]) -> Tuple[Rect, Tuple[float, float], str]:
        """(rectangle, badge centre, label direction) of a badge and its label beside a group of bubbles."""
        unit = group["unit"]
        diameter, gap = level[0] * unit, level[1] * unit
        width = diameter
        if level[3]:
            size = level[2] * diameter
            text = max([group["label"]] + group["extra"], key=len) if group["extra"] else group["label"]
            width += 0.22 * diameter + _label_width(text, size) + (0.3 * size + _label_width(group["label"], size) if group["extra"] else 0.0)
        gx0, gy0, gx1, gy1 = group["bounds"]
        if side == "right":
            x0, cy = gx1 + gap, group["side_cy"]
            return (x0, cy - diameter / 2, width, diameter), (x0 + diameter / 2, cy), "right"
        if side == "left":
            x1, cy = gx0 - gap, group["side_cy"]
            return (x1 - width, cy - diameter / 2, width, diameter), (x1 - diameter / 2, cy), "left"
        # Under (over) a grid read as one value the badge starts at its left edge,
        # so the label stays under that grid; under a column of options it is centred.
        x0 = gx0 if group["layout"] == "joined" else group["column_cx"] - width / 2
        y0 = gy1 + gap if side == "below" else gy0 - gap - diameter
        return (x0, y0, width, diameter), (x0 + diameter / 2, y0 + diameter / 2), "right"

    def cost(rect: Rect, extra: Sequence[Rect]) -> float:
        area = rect[2] * rect[3]
        value = sum(_overlap(rect, other) for other in obstacles) + sum(_overlap(rect, other) for other in extra)
        value += 4.0 * max(0.0, area - _overlap(rect, extent_rect))
        if ink is not None:
            value += 3.0 * area * ink.coverage(rect)
        return value

    def fits(rect: Rect, extra: Sequence[Rect]) -> bool:
        return cost(rect, extra) <= 0.025 * rect[2] * rect[3]

    def clear(rect: Rect, side: str, layout: str, gap: float, extra: Sequence[Rect]) -> bool:
        """A badge after its options (right of a row, below a column) is no nearer the
        next print than its own bubbles: that print is usually the next question's
        number, and a badge against it reads as that question's ("✔ 11" for question 1)."""
        if (layout, side) not in (("rows", "right"), ("cols", "below")):
            return True
        x, y, w, h = rect
        probe = (x + w, y, gap, h) if side == "right" else (x, y + h, w, gap)
        area = probe[2] * probe[3]
        value = sum(_overlap(probe, other) for other in obstacles) + sum(_overlap(probe, other) for other in extra)
        if ink is not None:
            value += 3.0 * area * ink.coverage(probe)
        return value <= 0.025 * area

    def try_place(info: Mapping[str, Any], side: str, level: Tuple[float, float, float, bool],
                  extra: Sequence[Rect]) -> Optional[Tuple[Rect, Tuple[float, float], str]]:
        rect, centre, direction = footprint(info, side, level)
        if fits(rect, extra) and clear(rect, side, info["layout"], level[1] * info["unit"], extra):
            return rect, centre, direction
        return None

    for field in meta.get("fields") or []:
        if field.get("role") != "question":
            continue
        labels = engine_labels(field)
        values = field_values(field)
        ox, oy = float(field["origin"][0]), float(field["origin"][1])
        bw, bh = float(field["bubble"][0]), float(field["bubble"][1])
        rows_axis = field["axis"] == "rows"
        col_gap, row_gap = float(field["colGap"]), float(field["rowGap"])
        # Centre-to-centre distance of neighbouring bubbles: boxes never reach the next bubble.
        gaps = [gap for gap, count in ((col_gap, field["cols"]), (row_gap, field["rows"])) if count > 1 and gap > 0]
        pitch = min(gaps) if gaps else 1.6 * max(bw, bh)

        def rects_of(index: int, options: Sequence[str]) -> Dict[str, Rect]:
            out: Dict[str, Rect] = {}
            for position, value in enumerate(options):
                if rows_axis:
                    x, y = ox + position * col_gap, oy + index * row_gap
                else:
                    x, y = ox + index * col_gap, oy + position * row_gap
                # The engine reads each bubble at whole pixels (template.Bubble rounds).
                out.setdefault(str(value), (float(round(x)), float(round(y)), bw, bh))
            return out

        groups: List[Tuple[str, Dict[str, Any], str]] = []
        if field.get("join") is not None:
            column = join_column(field)
            if column in wanted:
                digits = [rects_of(index, options) for index, options in enumerate(values)]
                groups.append((column, {"digits": digits, "labels": list(labels)}, "joined"))
        else:
            for index, (label, options) in enumerate(zip(labels, values)):
                if label in wanted:
                    groups.append((label, {"bubbles": rects_of(index, options)}, "rows" if rows_axis else "cols"))

        infos = []
        for column, body, layout in groups:
            rects = list(body["bubbles"].values()) if "bubbles" in body else [r for d in body["digits"] for r in d.values()]
            gx0, gy0 = min(r[0] for r in rects), min(r[1] for r in rects)
            gx1, gy1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
            infos.append({
                "column": column, "body": body, "layout": layout, "unit": max(6.0, min(bw, bh, 0.8 * pitch)),
                "bounds": (gx0, gy0, gx1, gy1),
                "side_cy": (gy0 + gy1) / 2.0 if layout == "rows" else gy0 + bh / 2.0,
                "column_cx": (gx0 + gx1) / 2.0,
                "label": max((format_marks(value) for value in _question_marks(config, column)), key=len, default="+1"),
                "extra": _key_texts(config, column, meta_by_column.get(column)) if layout == "joined" else [],
            })
        if not infos:
            continue
        # The largest size at which (nearly) every question of the field fits.
        chosen: Dict[str, Tuple[Rect, Tuple[float, float], str, int]] = {}
        for level_index, level in enumerate(_LEVELS):
            trial: Dict[str, Tuple[Rect, Tuple[float, float], str, int]] = {}
            taken: List[Rect] = list(placed)
            for info in infos:
                for side in _SIDES[info["layout"]]:
                    spot = try_place(info, side, level, taken)
                    if spot:
                        trial[info["column"]] = (*spot, level_index)
                        taken.append(spot[0])
                        break
            if len(trial) >= 0.85 * len(infos) or level_index == len(_LEVELS) - 1:
                chosen = trial
                break
        taken = list(placed) + [item[0] for item in chosen.values()]
        unplaced = []
        for info in infos:
            if info["column"] in chosen:
                continue
            best = None  # smaller sizes first, then the side that covers least
            for level_index in range(len(_LEVELS)):
                for rank, side in enumerate(_SIDES[info["layout"]]):
                    spot = try_place(info, side, _LEVELS[level_index], taken)
                    if spot:
                        best = (0.0, level_index, rank, *spot)
                        break
                if best:
                    break
            if best is None:
                level_index = len(_LEVELS) - 1
                level = _LEVELS[level_index]
                options = []
                for rank, side in enumerate(_SIDES[info["layout"]]):
                    rect, centre, direction = footprint(info, side, level)
                    value = cost(rect, taken)
                    # Grazing the print of its own bubbles is fine; covering a
                    # question number, or reading as the next question's, is not.
                    if value <= _FALLBACK_COVER * rect[2] * rect[3] and clear(rect, side, info["layout"], level[1] * info["unit"], taken):
                        options.append((value, level_index, rank, rect, centre, direction))
                if not options:
                    unplaced.append(info["column"])
                    continue
                best = min(options, key=lambda item: (item[0], item[2]))
            _cost, level_index, _rank, rect, centre, direction = best
            chosen[info["column"]] = (rect, centre, direction, level_index)
            taken.append(rect)
        # A field without room for badges (tight rows: the next column's numbers
        # right after each row) shows none: its boxes carry the verdicts.
        if len(unplaced) > 0.15 * len(infos):
            chosen = {}
            bare.append(len(records))
        records.append((field, [info["column"] for info in infos]))
        for info in infos:
            info["body"]["pitch"] = round(pitch, 3)
            questions[info["column"]] = info["body"]
            if info["column"] not in chosen:
                info["body"].update({"badge": None, "d": 0.0, "label": 0.0, "dir": "right"})
                continue
            rect, centre, direction, level_index = chosen[info["column"]]
            level = _LEVELS[level_index]
            diameter = level[0] * info["unit"]
            placed.append(rect)
            info["body"].update({"badge": [round(centre[0], 3), round(centre[1], 3)], "d": round(diameter, 3),
                                 "label": round(level[2] * diameter, 3) if level[3] else 0.0, "dir": direction})
    # Identical fields side by side (the columns of one block of questions) show
    # badges together or not at all: never only in the column that has room.
    pending = list(bare)
    while pending:
        index = pending.pop()
        for other, (field, _columns) in enumerate(records):
            if other not in bare and _siblings(records[index][0], field):
                bare.append(other)
                pending.append(other)
    for index in bare:
        for column in records[index][1]:
            questions[column].update({"badge": None, "d": 0.0, "label": 0.0, "dir": "right"})
    result = {"page": page, "extent": [round(v, 3) for v in extent], "questions": questions}
    from src.licensing.runtime import demo_mark_active

    if demo_mark_active():
        result["demoObstacles"] = _obstacles(meta, print_known=True)
    return result


def _siblings(a: Mapping[str, Any], b: Mapping[str, Any]) -> bool:
    """Two fields of the same shape in one row or column of the sheet."""
    if a["axis"] != b["axis"] or (a.get("join") is None) != (b.get("join") is None):
        return False
    options = "cols" if a["axis"] == "rows" else "rows"
    if a[options] != b[options]:
        return False
    (aw, ah), (bw, bh) = ([float(v) for v in field["bubble"]] for field in (a, b))
    if abs(aw - bw) > 1 or abs(ah - bh) > 1:
        return False
    if abs(float(a["colGap"]) - float(b["colGap"])) > 1 or abs(float(a["rowGap"]) - float(b["rowGap"])) > 1:
        return False
    (ax, ay), (bx, by) = ([float(v) for v in field["origin"]] for field in (a, b))
    return abs(ay - by) <= 0.5 * ah or abs(ax - bx) <= 0.5 * aw


def geometry_for(meta: Mapping[str, Any], document: Mapping[str, Any], page: Sequence[int],
                 questions_meta: Sequence[Mapping[str, Any]], config: Mapping[str, Any],
                 sheets: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """:func:`build_geometry` with the print map of the run's first readable scans
    (the same scans every time, so a batch and a single sheet drawn later agree)."""
    extent = render_extent(meta, document, page)
    try:
        ink = InkMap.from_sheets([sheet for sheet in sheets if len(sheet.get("M") or []) == 9], extent)
    except Exception:
        ink = None  # placement then assumes where numbers usually are
    return build_geometry(meta, document, page, questions_meta, config, ink=ink)


def page_scale(matrix: Sequence[float]) -> Optional[float]:
    """Scan pixels per page pixel of a page->scan transform (None when unusable)."""
    if not matrix or len(matrix) != 9:
        return None
    values = [float(v) for v in matrix]
    scale = math.sqrt(abs(values[0] * values[4] - values[1] * values[3]))
    return scale if math.isfinite(scale) and scale > 1e-6 else None


def choose_width(sheets: Iterable[Mapping[str, Any]], extent: Sequence[float], requested: Optional[int] = None) -> int:
    """Output width of the sheet image: ``requested`` (clamped to WIDTH_LIMITS), else the
    scans' typical detail across the drawn area, kept between MIN_WIDTH and MAX_WIDTH.
    One width per batch, so every image of a batch has the same size."""
    if requested:
        return int(max(WIDTH_LIMITS[0], min(WIDTH_LIMITS[1], int(requested))))
    scales = [scale for scale in (page_scale(sheet.get("M") or []) for sheet in sheets) if scale]
    if not scales:
        return MIN_WIDTH
    native = float(np.median(scales)) * float(extent[2])
    return int(max(MIN_WIDTH, min(MAX_WIDTH, round(native))))


# ---------------------------------------------------------------------------
# Per-student specs (parent side, cheap)
# ---------------------------------------------------------------------------


def _key_options(config: Mapping[str, Any], set_name: Optional[str], column: str,
                 meta_by_column: Mapping[str, Mapping[str, Any]], cache: Optional[Dict[Any, Any]] = None) -> Tuple[List[str], str, bool]:
    """``(right options, key text, numeric)`` of a physical column in a set, parsed as the engine does."""
    if cache is not None:
        entry = ("key", set_name, column)
        if entry not in cache:
            cache[entry] = _key_options(config, set_name, column, meta_by_column)
        options, text, numeric = cache[entry]
        return list(options), text, numeric
    from src.scoring.config import KEY_BONUS, KEY_NUM, parse_answer

    if not set_name:
        return [], "", False
    answers = ((config.get("sets") or {}).get(set_name) or {}).get("answers") or {}
    if column not in answers:
        return [], "", False
    try:
        key = parse_answer(answers[column], meta_by_column.get(column))
    except ValueError:
        return [], "", False
    if key is None or key.kind == KEY_BONUS:
        return [], "", False
    if key.kind == KEY_NUM:
        return [], key.display, True
    return sorted(key.key_options), key.display, False


def _split_options(text: str, options: Sequence[str], cache: Optional[Dict[Any, Any]] = None) -> List[str]:
    """Marked options of a response ("AC" -> ["A", "C"]), split as the engine splits them."""
    from src.scoring.config import OptionSpace

    if cache is None:
        return list(OptionSpace(options).split(str(text or "")) or [])
    entry = ("split", tuple(options), str(text or ""))
    if entry not in cache:
        space = cache.get(("space", tuple(options)))
        if space is None:
            space = cache[("space", tuple(options))] = OptionSpace(options)
        cache[entry] = list(space.split(str(text or "")) or [])
    return list(cache[entry])


def header_info(student: Mapping[str, Any], result: Mapping[str, Any], columns: Sequence[str]) -> Dict[str, Any]:
    """The header's facts for one student (plain data).

    ``title``: the value of the first student detail (``columns``, in order)
    that has one; ``details``: the next two ("Roll No 1001"). The scan's file
    name is the title only when the student has no details at all. With
    several answer-key sets, the set goes with the exam's name ("Set B").
    """
    summary = result.get("summary") or {}
    config = result.get("config") or {}
    several_sets = bool(student.get("set")) and len(config.get("sets") or {}) > 1
    # With several sets the set column would repeat the "Set B" shown with the exam.
    shown = student_details(student, columns, skip=[config.get("setColumn")] if several_sets else [])
    if shown:
        title = shown[0][1]
        details = [f"{column} {value}" for column, value in shown[1:3]]
    else:
        title = str(student.get("file") or "") or f"Sheet {int(student.get('index') or 0) + 1}"
        details = []
    sections = []
    for section in result.get("sections") or []:
        body = (student.get("sections") or {}).get(section.get("name")) or {}
        sections.append({"name": str(section.get("name")), "marks": body.get("marks", 0), "max": body.get("max", 0),
                         "percent": body.get("percent")})
    counts = {key: 0 for key in ("correct", "wrong", "blank", "multi", "partial", "invalid", "bonus")}
    for body in (student.get("sections") or {}).values():
        for key in counts:
            try:
                counts[key] += int(body.get(key, 0) or 0)
            except (TypeError, ValueError):
                continue
    flags = list(student.get("flags") or [])
    scored = student.get("set") is not None and "unknown_set" not in flags
    note = ""
    if not scored:
        note = "Not scored: the set on this sheet is blank, unknown or has no answer key"
    elif "default_set" in flags:
        note = f"No set marked: scored with set {student.get('set')}"
    return {
        "exam": str(summary.get("name") or config.get("name") or "Evaluation"),
        "set": str(student["set"]) if several_sets else "",
        "title": title,
        "titleColumn": shown[0][0] if shown else "",  # the detail the title comes from ("": the file name)
        "details": details,
        "total": student.get("total"),
        "max": student.get("max"),
        "percent": student.get("percent"),
        "grade": student.get("grade"),
        "pass": student.get("pass"),
        "sections": sections if len(sections) > 1 else [],
        "counts": counts,
        "note": note,
        "scored": scored,
        "neutral": False,  # grey "not scored" boxes on the sheet (build_spec sets it): the legend shows them
    }


def build_spec(student: Mapping[str, Any], sheet: Mapping[str, Any], result: Mapping[str, Any],
               geometry: Mapping[str, Any], meta_by_column: Mapping[str, Mapping[str, Any]],
               columns: Sequence[str], stamp: str, cache: Optional[Dict[Any, Any]] = None) -> Dict[str, Any]:
    """Everything a worker needs to draw one student's checked sheet (plain, picklable data).

    Option questions: the marked options are the scored response (reviewer
    corrections included) and ``key`` the options of the right answer.
    Joined numeric answers: the digits as the engine read them per column
    (``raw``), coloured by the verdict, with the key as text when the answer
    is not right. ``student`` carries the values of ``columns``
    (:func:`with_sheet_values`).
    """
    config = result.get("config") or {}
    set_name = student.get("set")
    raw = sheet.get("raw") or {}
    marks = []
    neutral = False  # grey boxes on the sheet
    for column, record in (student.get("questions") or {}).items():
        place = geometry["questions"].get(column)
        verdict = str(record.get("v") or "")
        if place is None or verdict not in BADGE_GLYPH:
            continue
        key_options, key_text, _numeric = _key_options(config, set_name, column, meta_by_column, cache)
        label = "" if verdict in ("dropped", "ignored") else format_marks(record.get("m"))
        # The answer as text where the boxes cannot show it: a numeric answer, or
        # options not on the sheet; only when the student's answer is not right.
        show_key = verdict != "correct" and verdict not in NOT_SCORED
        if "bubbles" in place:
            options = list((meta_by_column.get(column) or {}).get("options") or place["bubbles"].keys())
            item: Dict[str, Any] = {"c": column, "v": verdict, "marked": _split_options(record.get("r", ""), options, cache),
                                    "key": key_options, "label": label}
            if show_key and key_text and any(option not in place["bubbles"] for option in key_options):
                item["extra"] = key_label(key_text)
            neutral = neutral or (verdict in NOT_SCORED and any(option in place["bubbles"] for option in item["marked"]))
        else:
            digits = []
            for index, engine_label in enumerate(place["labels"]):
                text = str(raw.get(engine_label, "") or "")
                digits.append(_split_options(text, list(place["digits"][index].keys()), cache) if text.strip() else [])
            item = {"c": column, "v": verdict, "digits": digits, "key": [], "label": label}
            if show_key and key_text:
                item["extra"] = key_label(key_text)
            neutral = neutral or (verdict in NOT_SCORED and any(
                value in place["digits"][index] for index, values in enumerate(digits) if index < len(place["digits"]) for value in values))
        marks.append(item)
    header = header_info(student, result, columns)
    header["neutral"] = neutral
    return {
        "index": int(student.get("index") or 0),
        "file": str(student.get("file") or ""),
        "path": str(sheet.get("path") or ""),
        "scanAt": str(sheet.get("scanAt") or ""),
        # Where its own scan is now is found when it is drawn (``scan_file``: the batch, its fingerprint, its place).
        "scanFrom": str(sheet.get("scanFrom") or ""),
        "scan": str(sheet.get("scan") or ""),
        "rel": str(sheet.get("rel") or ""),
        "M": [float(v) for v in (sheet.get("M") or [])],
        "size": [int(v) for v in (sheet.get("size") or [])],
        "header": header,
        "marks": marks,
        "stamp": stamp,
    }


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------


def _ui_font_files() -> List[Path]:
    """Geist (the app's UI font) where the UI is installed or built, if anywhere."""
    folders: List[Path] = []
    if is_packaged():
        folders.append(resource_root() / "ui" / "assets")
    else:
        repo = Path(__file__).resolve().parents[2]
        folders += [repo / "web" / "dist" / "assets", repo / "web" / "node_modules" / "@fontsource-variable" / "geist" / "files"]
    found = []
    for folder in folders:
        try:
            found += sorted(folder.glob("geist-latin-wght-normal*.woff2"))
        except OSError:
            continue
    return found


def _vera_files() -> Tuple[Optional[Path], Optional[Path]]:
    try:
        import reportlab

        folder = Path(reportlab.__file__).resolve().parent / "fonts"
        regular, bold = folder / "Vera.ttf", folder / "VeraBd.ttf"
        return (regular if regular.is_file() else None), (bold if bold.is_file() else None)
    except Exception:
        return None, None


def _system_fallbacks(text: str, bold: bool = False) -> List[Tuple[Path, int]]:
    """``(font file, face index)`` with wider coverage for names outside Latin-1 (Devanagari, Cyrillic, ...)."""
    windows = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    indic = any(0x0900 <= ord(ch) <= 0x0DFF for ch in text)  # Devanagari to Sinhala
    candidates: List[Tuple[Path, int]] = []
    if indic:  # Nirmala.ttc: 0 regular, 1 bold
        candidates += [(windows / "Nirmala.ttc", 1 if bold else 0), (windows / ("NirmalaB.ttf" if bold else "Nirmala.ttf"), 0)]
    candidates += [(windows / ("segoeuib.ttf" if bold else "segoeui.ttf"), 0), (windows / ("arialbd.ttf" if bold else "arial.ttf"), 0),
                   (Path("/System/Library/Fonts/Supplemental/Arial Unicode.ttf"), 0), (Path("/Library/Fonts/Arial Unicode.ttf"), 0),
                   (Path("/System/Library/Fonts/Supplemental/Arial.ttf"), 0)]
    return [(path, index) for path, index in candidates if path.is_file()]


_LATIN_EXTRA = set("\u2212\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026\u20ac\u2122\u00b7")


def _latin(text: str) -> bool:
    return all(ord(ch) <= 0xFF or ch in _LATIN_EXTRA for ch in text)


class FontBook:
    """TrueType fonts by (size, weight), Geist first, reportlab's Vera as the fallback."""

    def __init__(self) -> None:
        self._variable = None
        for path in _ui_font_files():
            try:
                from PIL import ImageFont

                font = ImageFont.truetype(str(path), 20)
                font.set_variation_by_axes([400])
                self._variable = path
                break
            except Exception:
                continue
        self._regular, self._bold = _vera_files()
        self._cache: Dict[Tuple[Any, ...], Any] = {}
        self.lock = threading.Lock()

    @property
    def family(self) -> str:
        return "Geist" if self._variable else ("Vera" if self._regular else "default")

    def get(self, size: float, weight: int = 400, text: str = ""):
        from PIL import ImageFont

        size = max(6, int(round(size)))
        fallback = bool(text) and not _latin(text)
        key = (size, weight, fallback and tuple(_system_fallbacks(text, weight >= 600)[:1]))
        font = self._cache.get(key)
        if font is not None:
            return font
        font = None
        if fallback:
            for path, index in _system_fallbacks(text, weight >= 600):
                try:
                    font = ImageFont.truetype(str(path), size, index=index)
                    break
                except Exception:
                    continue
        if font is None and self._variable is not None:
            try:
                font = ImageFont.truetype(str(self._variable), size)
                font.set_variation_by_axes([int(weight)])
            except Exception:
                font = None
        if font is None:
            path = self._bold if weight >= 600 and self._bold else self._regular
            try:
                font = ImageFont.truetype(str(path), size) if path else ImageFont.load_default(size)
            except Exception:
                font = ImageFont.load_default()
        self._cache[key] = font
        return font


# ---------------------------------------------------------------------------
# Drawing primitives (OpenCV, anti-aliased, sub-pixel)
# ---------------------------------------------------------------------------

_SHIFT = 4
_ONE = 1 << _SHIFT


def _fixed(points: np.ndarray) -> np.ndarray:
    return np.round(np.asarray(points, dtype=np.float64) * _ONE).astype(np.int32)


def rounded_rect(x0: float, y0: float, x1: float, y1: float, radius: float, steps: int = 6) -> np.ndarray:
    """Outline points of a rounded rectangle (output px, float)."""
    radius = max(0.0, min(radius, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    corners = ((x1 - radius, y0 + radius, -90.0), (x1 - radius, y1 - radius, 0.0),
               (x0 + radius, y1 - radius, 90.0), (x0 + radius, y0 + radius, 180.0))
    points = []
    for cx, cy, start in corners:
        for step in range(steps + 1):
            angle = math.radians(start + 90.0 * step / steps)
            points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return np.array(points, dtype=np.float64)


def _thickness(value: float) -> int:
    return max(1, int(round(value)))


def _star(cx: float, cy: float, outer: float, inner: float) -> np.ndarray:
    points = []
    for index in range(10):
        radius = outer if index % 2 == 0 else inner
        angle = math.radians(-90 + 36 * index)
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return np.array(points, dtype=np.float64)


def draw_badge(image: np.ndarray, cx: float, cy: float, diameter: float, kind: str, colour: Tuple[int, int, int],
               hollow: bool = False) -> None:
    """A round badge with a white (or coloured, when hollow) glyph; colours are in the image's channel order."""
    radius = diameter / 2.0
    white = (255, 255, 255)
    centre = (int(round(cx * _ONE)), int(round(cy * _ONE)))
    halo = max(1.0, diameter * 0.07)
    cv2.circle(image, centre, int(round((radius + halo) * _ONE)), white, -1, cv2.LINE_AA, _SHIFT)
    stroke = _thickness(diameter * 0.115)
    if hollow:
        ring = _thickness(diameter * 0.085)
        cv2.circle(image, centre, int(round((radius - ring / 2.0) * _ONE)), colour, ring, cv2.LINE_AA, _SHIFT)
        glyph = colour
    else:
        cv2.circle(image, centre, int(round(radius * _ONE)), colour, -1, cv2.LINE_AA, _SHIFT)
        glyph = white
    r = radius
    if kind == "tick":
        points = np.array([(cx - 0.42 * r, cy + 0.02 * r), (cx - 0.12 * r, cy + 0.32 * r), (cx + 0.44 * r, cy - 0.3 * r)])
        cv2.polylines(image, [_fixed(points)], False, glyph, stroke, cv2.LINE_AA, _SHIFT)
    elif kind == "cross":
        for a, b in (((-0.3, -0.3), (0.3, 0.3)), ((0.3, -0.3), (-0.3, 0.3))):
            points = np.array([(cx + a[0] * r, cy + a[1] * r), (cx + b[0] * r, cy + b[1] * r)])
            cv2.polylines(image, [_fixed(points)], False, glyph, stroke, cv2.LINE_AA, _SHIFT)
    elif kind == "dash":
        points = np.array([(cx - 0.34 * r, cy), (cx + 0.34 * r, cy)])
        cv2.polylines(image, [_fixed(points)], False, glyph, stroke, cv2.LINE_AA, _SHIFT)
    elif kind == "slash":
        points = np.array([(cx - 0.3 * r, cy + 0.3 * r), (cx + 0.3 * r, cy - 0.3 * r)])
        cv2.polylines(image, [_fixed(points)], False, glyph, stroke, cv2.LINE_AA, _SHIFT)
    elif kind == "star":
        cv2.fillPoly(image, [_fixed(_star(cx, cy + 0.04 * r, 0.6 * r, 0.26 * r))], glyph, cv2.LINE_AA, _SHIFT)


class TextSprites:
    """Text rendered once as an alpha mask (plus a halo mask) and blended wherever it is needed."""

    def __init__(self, fonts: FontBook) -> None:
        self.fonts = fonts
        self._cache: Dict[Tuple[Any, ...], Tuple[np.ndarray, np.ndarray, int, int]] = {}

    def get(self, text: str, size: float, weight: int = 700, halo: float = 0.0):
        key = (text, int(round(size)), weight, round(halo, 1))
        sprite = self._cache.get(key)
        if sprite is not None:
            return sprite
        from PIL import Image, ImageDraw

        pad = int(math.ceil(halo)) + 1
        with self.fonts.lock:
            font = self.fonts.get(size, weight, text)
            left, top, right, bottom = font.getbbox(text, anchor="lm")
            width, height = max(1, right - left) + 2 * pad, max(1, bottom - top) + 2 * pad
            layer = Image.new("L", (width, height), 0)
            ImageDraw.Draw(layer).text((pad - left, pad - top), text, fill=255, font=font, anchor="lm")
        mask = np.asarray(layer, dtype=np.uint8)
        if halo > 0:
            k = 2 * int(math.ceil(halo)) + 1
            glow = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        else:
            glow = np.zeros_like(mask)
        # (mask, halo mask, padding, middle line): the ink starts at x = padding,
        # is (width - 2 * padding) wide, and its middle line is at y = middle.
        sprite = (mask, glow, pad, pad - top)
        if len(self._cache) < 4096:
            self._cache[key] = sprite
        return sprite


def _blend(image: np.ndarray, mask: np.ndarray, x: int, y: int, colour: Sequence[int]) -> None:
    """Blend ``colour`` into ``image`` through an alpha ``mask`` placed at (x, y), clipped to the image."""
    height, width = mask.shape
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(image.shape[1], x + width), min(image.shape[0], y + height)
    if x1 <= x0 or y1 <= y0:
        return
    alpha = mask[y0 - y: y1 - y, x0 - x: x1 - x].astype(np.uint16)[..., None]
    if not alpha.any():
        return
    region = image[y0:y1, x0:x1].astype(np.uint16)
    tint = np.asarray(colour, dtype=np.uint16)[None, None, :]
    image[y0:y1, x0:x1] = ((region * (255 - alpha) + tint * alpha + 127) // 255).astype(np.uint8)


def draw_text(image: np.ndarray, sprites: TextSprites, text: str, x: float, y: float, size: float,
              colour: Sequence[int], weight: int = 700, align: str = "left", halo: float = 0.0) -> float:
    """Text whose middle line starts (left), ends (right) or is centred at (x, y); returns its width."""
    mask, glow, pad, middle = sprites.get(text, size, weight, halo)
    width = mask.shape[1] - 2 * pad
    left = x - pad if align == "left" else (x - pad - width if align == "right" else x - pad - width / 2.0)
    left, top = int(round(left)), int(round(y - middle))
    if halo > 0:
        _blend(image, glow, left, top, (255, 255, 255))
    _blend(image, mask, left, top, colour)
    return float(width)


# ---------------------------------------------------------------------------
# The renderer (one per worker; also used for single sheets on demand)
# ---------------------------------------------------------------------------


def _jpeg_is_greyscale(path: str) -> bool:
    """Whether a JPEG holds one colour component (read from its frame header, not decoded)."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(65536)
    except OSError:
        return False
    if data[:2] != b"\xff\xd8":
        return False
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return False
        marker = data[position + 1]
        if marker == 0xFF:  # fill byte
            position += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            position += 2
            continue
        length = int.from_bytes(data[position + 2:position + 4], "big")
        # Start of frame (baseline, progressive, lossless ...; not DHT/JPG/DAC): byte 9 = components.
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return position + 9 < len(data) and data[position + 9] == 1
        if marker == 0xDA:  # start of scan before any frame header
            return False
        position += 2 + length
    return False


def _reorder(colour: Tuple[int, int, int]) -> Tuple[int, int, int]:
    """RGB -> BGR (the sheet is drawn in OpenCV's channel order)."""
    return colour[2], colour[1], colour[0]


class Renderer:
    """Draws checked sheets for one template geometry at one output width."""

    def __init__(self, geometry: Mapping[str, Any], width: int, fonts: Optional[FontBook] = None) -> None:
        self.geometry = geometry
        self.extent = [float(v) for v in geometry["extent"]]
        self.width = int(width)
        self.scale = self.width / self.extent[2]
        self.height = max(1, int(round(self.extent[3] * self.scale)))
        self.fonts = fonts or FontBook()
        self.sprites = TextSprites(self.fonts)
        self.lock = threading.Lock()  # the header's Pillow drawing (fonts are not thread-safe)

    # -------------------------------------------------------------- sheet

    def _load(self, spec: Mapping[str, Any]) -> np.ndarray:
        """The drawn area of the page from the original scan, straightened, at the output size."""
        from src.engine.imaging import scaling_matrix as resize_matrix

        path = scan_file(spec)
        if not path:
            raise CheckedSheetError("The scan cannot be read: it is neither where it was read nor where it was moved to.")
        matrix_values = spec.get("M") or []
        if len(matrix_values) != 9:
            raise CheckedSheetError("This sheet was not aligned (its corner markers were not found).")
        matrix = np.asarray(matrix_values, dtype=np.float64).reshape(3, 3)
        native = page_scale(matrix_values) or 1.0
        ratio = native / self.scale  # scan px per output px
        size = spec.get("size") or []
        jpeg = Path(path).suffix.lower() in (".jpg", ".jpeg")
        # Greyscale scans (most OMR scans) are decoded, shrunk and warped as one
        # channel, a third of the work, and turned into colour only at the end.
        grey = jpeg and _jpeg_is_greyscale(path)
        image = None
        if ratio >= 2.0 and len(size) == 2 and jpeg:
            factor = 8 if ratio >= 8 else 4 if ratio >= 4 else 2
            flag = ({2: cv2.IMREAD_REDUCED_GRAYSCALE_2, 4: cv2.IMREAD_REDUCED_GRAYSCALE_4, 8: cv2.IMREAD_REDUCED_GRAYSCALE_8} if grey
                    else {2: cv2.IMREAD_REDUCED_COLOR_2, 4: cv2.IMREAD_REDUCED_COLOR_4, 8: cv2.IMREAD_REDUCED_COLOR_8})[factor]
            reduced = cv2.imread(path, flag)
            # Same orientation and the expected size, else read it whole.
            if reduced is not None and abs(reduced.shape[1] - size[0] / factor) <= 1.5 and abs(reduced.shape[0] - size[1] / factor) <= 1.5:
                matrix = resize_matrix(size[0], size[1], reduced.shape[1], reduced.shape[0]) @ matrix
                image = reduced
        if image is None:
            image = cv2.imread(path, cv2.IMREAD_GRAYSCALE if grey else cv2.IMREAD_ANYCOLOR)
            if image is None:
                raise CheckedSheetError(f"The scan is missing or cannot be read: {path}")
            if len(size) == 2 and (image.shape[1], image.shape[0]) != (size[0], size[1]):
                raise CheckedSheetError(f"The scan has changed since it was processed: {path}")
        remaining = (page_scale(list(matrix.reshape(-1))) or 1.0) / self.scale
        if remaining > 1.25:  # shrink first, so the warp does not alias fine print
            target = (max(1, int(round(image.shape[1] / remaining))), max(1, int(round(image.shape[0] / remaining))))
            matrix = resize_matrix(image.shape[1], image.shape[0], target[0], target[1]) @ matrix
            image = cv2.resize(image, target, interpolation=cv2.INTER_AREA)
        ex, ey, ew, eh = self.extent
        output_to_page = np.array([[ew / self.width, 0.0, ex], [0.0, eh / self.height, ey], [0.0, 0.0, 1.0]])
        page = cv2.warpPerspective(image, matrix @ output_to_page, (self.width, self.height),
                                   flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
        return cv2.cvtColor(page, cv2.COLOR_GRAY2BGR) if page.ndim == 2 else page

    def to_output(self, x: float, y: float) -> Tuple[float, float]:
        """Page px (pixel-centre coordinates) -> output px."""
        return (x - self.extent[0]) * self.scale, (y - self.extent[1]) * self.scale

    def _box(self, rect: Sequence[float], pitch: float) -> Tuple[int, np.ndarray]:
        """``(stroke, outline)``: a rounded box around a bubble rectangle (page px).

        The box is a sixth of the bubble larger on each side, but never wider
        than 0.94 of the distance to the next bubble: the bubble inside stays
        in full view (filled: the student marked it; empty: not marked).
        """
        x, y, w, h = rect
        size = min(w, h)
        # The engine's bubble covers pixels x .. x+w-1 (centre x + (w-1)/2).
        cx, cy = x + (w - 1) / 2.0, y + (h - 1) / 2.0
        half_w = min(w / 2.0 + 0.17 * size, 0.47 * pitch)
        half_h = min(h / 2.0 + 0.17 * size, 0.47 * pitch)
        x0, y0 = self.to_output(cx - half_w, cy - half_h)
        x1, y1 = self.to_output(cx + half_w, cy + half_h)
        stroke = max(2, int(round(0.08 * min(x1 - x0, y1 - y0))))
        outline = rounded_rect(x0, y0, x1, y1, 0.36 * min(x1 - x0, y1 - y0))
        return stroke, _fixed(np.vstack([outline, outline[:1]]))  # closed

    @staticmethod
    def option_colours(verdict: str, marked: Sequence[str], key: Iterable[str]) -> List[Tuple[str, str]]:
        """``(option, colour)`` of every boxed option of a question, by option:

        * ``correct`` (green): an option of the right answer, marked (the
          filled bubble) or not (the empty bubble: the answer they missed);
        * ``wrong`` (red): an option the student marked that is not part of it;
        * ``neutral`` (grey): a mark on a question that is not scored (bonus,
          dropped, beyond an attempt limit), where no answer is shown.

        A right answer shows only the student's marks: with alternative answers
        ("A or C") the other alternative is not something they missed.
        """
        if verdict in NOT_SCORED:
            return [(option, "neutral") for option in marked]
        if verdict == "correct":
            return [(option, "correct") for option in marked]
        right = set(key)
        boxes = [(option, "correct" if option in right else "wrong") for option in marked]
        boxes += [(option, "correct") for option in sorted(right) if option not in marked]
        return boxes

    def draw_marks(self, image: np.ndarray, spec: Mapping[str, Any]) -> None:
        """Boxes, badges and marks labels of one student, on the sheet image (BGR)."""
        questions = self.geometry["questions"]
        outlines: Dict[str, List[Tuple[int, np.ndarray]]] = {}
        badges = []
        labels = []
        for item in spec.get("marks") or []:
            place = questions.get(item["c"])
            if place is None:
                continue
            verdict = item["v"]
            glyph = BADGE_GLYPH.get(verdict, "slash")
            pitch = float(place.get("pitch") or 1e9)
            if "bubbles" in place:
                bubbles = place["bubbles"]
                marked = [option for option in item.get("marked") or [] if option in bubbles]
                key = [option for option in item.get("key") or [] if option in bubbles]
                for option, colour in self.option_colours(verdict, marked, key):
                    outlines.setdefault(colour, []).append(self._box(bubbles[option], pitch))
            else:
                # Digits read for a numeric answer: green when the answer is right, red when not.
                colour = "neutral" if verdict in NOT_SCORED else "correct" if verdict == "correct" else "wrong"
                for index, values in enumerate(item.get("digits") or []):
                    digit_rects = place["digits"][index] if index < len(place["digits"]) else {}
                    for value in values:
                        if value in digit_rects:
                            outlines.setdefault(colour, []).append(self._box(digit_rects[value], pitch))
            if not place.get("badge"):  # no clear room beside this field's questions (build_geometry)
                continue
            cx, cy = self.to_output(*place["badge"])
            diameter = place["d"] * self.scale
            colour = BADGE_COLOUR.get(verdict, "neutral")
            badges.append((cx, cy, diameter, glyph, colour, verdict in HOLLOW_BADGES))
            size = float(place.get("label") or 0.0) * self.scale
            if size > 0 and (item.get("label") or item.get("extra")):
                labels.append((place.get("dir", "right"), cx, cy, diameter, size, item.get("label") or "", colour, item.get("extra") or ""))

        # Outlines: every white halo first, then the colours (a mark never hides
        # under another's halo); one polylines call per colour and stroke width.
        if outlines:
            halos: Dict[int, List[np.ndarray]] = {}
            strokes: Dict[Tuple[str, int], List[np.ndarray]] = {}
            for name, group in outlines.items():
                for stroke, points in group:
                    halos.setdefault(stroke, []).append(points)
                    strokes.setdefault((name, stroke), []).append(points)
            for stroke, lines in halos.items():
                cv2.polylines(image, lines, False, (255, 255, 255), stroke + 2 * max(1, round(stroke * 0.45)), cv2.LINE_AA, _SHIFT)
            for name in ("neutral", "wrong", "correct"):
                for (group_name, stroke), lines in strokes.items():
                    if group_name == name:
                        cv2.polylines(image, lines, False, _reorder(RGB[name]), stroke, cv2.LINE_AA, _SHIFT)
        for cx, cy, diameter, glyph, colour, hollow in badges:
            draw_badge(image, cx, cy, diameter, glyph, _reorder(RGB[colour]), hollow)
        for direction, cx, cy, diameter, size, text, colour, extra in labels:
            halo = max(1.0, size * 0.12)
            ink = _reorder(RGB["text"] if colour == "blank" else RGB[colour])
            parts = [(text, ink, 700)] if text else []
            if extra:  # the right answer ("key 12.5"), in the right answer's green
                parts.append((extra, _reorder(RGB["good_ink"]), 600))
            gap = diameter * 0.22
            if direction == "left":
                x = cx - diameter / 2 - gap
                for part, part_ink, weight in reversed(parts):
                    x -= draw_text(image, self.sprites, part, x, cy, size, part_ink, weight, align="right", halo=halo) + size * 0.3
            else:
                x = cx + diameter / 2 + gap
                for part, part_ink, weight in parts:
                    x += draw_text(image, self.sprites, part, x, cy, size, part_ink, weight, align="left", halo=halo) + size * 0.3

    # -------------------------------------------------------------- header

    def header(self, info: Mapping[str, Any], stamp: str) -> np.ndarray:
        """The header band (BGR), as wide as the sheet image."""
        with self.lock:
            return _HeaderPainter(self.width, self.fonts).paint(info, stamp)

    # -------------------------------------------------------------- all

    def render(self, spec: Mapping[str, Any]) -> np.ndarray:
        sheet = self._load(spec)
        self.draw_marks(sheet, spec)
        header = self.header(spec.get("header") or {}, str(spec.get("stamp") or ""))
        image = np.vstack([header, sheet])
        from src.licensing.runtime import demo_mark_active

        if demo_mark_active():
            from src.licensing.marks import mark_image

            ex, ey = self.extent[:2]
            obstacles = [((x - ex) * self.scale, (y - ey) * self.scale + header.shape[0], w * self.scale, h * self.scale)
                         for x, y, w, h in self.geometry.get("demoObstacles", [])]
            mark_image(image, obstacles)
        return image


class _HeaderPainter:
    """Lays out and paints the header strip: shapes with OpenCV (anti-aliased), text with Pillow.

    Three lines (sizes are for a 1,600 px wide image and scale with it; the
    strip is about 130 px high, 155 with a second line of sections):

    1. the exam (and set) in small capitals and a set note; the legend of the
       boxes on the right (grey "Not scored" only when the sheet has grey
       boxes). No app name and no date on the sheet (owner's request);
    2. the student (the first student detail in large type, the next two
       small); the total of the maximum, the percentage, grade and pass / fail
       on the right;
    3. the marks of every section ("Physics 34/76 · Chemistry 43/80", a second
       line when they do not fit, then "+2 more"); the answer counts with the
       sheet's badges (tick, cross, dash) on the right.

    Every text is fitted to its room: shrunk a little, then cut with "…".
    Small text is at least 15 px (about 5.5 pt when the image is printed
    across an A4 page); the title 34 px, the total 40 px.
    """

    def __init__(self, width: int, fonts: FontBook) -> None:
        self.width = width
        self.s = width / REFERENCE_WIDTH
        self.fonts = fonts
        self.texts: List[str] = []  # the texts of the last header painted

    def px(self, value: float) -> float:
        return value * self.s

    def font(self, size: float, weight: int, text: str = ""):
        return self.fonts.get(self.px(size), weight, text)

    def text_width(self, text: str, size: float, weight: int, tracking: float = 0.0) -> float:
        font = self.font(size, weight, text)
        if not _latin(text):
            tracking = 0.0  # letter spacing would pull complex scripts apart (painted without it)
        return float(font.getlength(text)) + self.px(tracking) * max(0, len(text) - 1)

    def fit(self, text: str, size: float, weight: int, limit: float, minimum: float, tracking: float = 0.0) -> Tuple[str, float]:
        """Shrink a line to ``limit`` px (down to ``minimum`` size), then shorten it with an ellipsis."""
        while size > minimum and self.text_width(text, size, weight, tracking) > limit:
            size -= 1
        if self.text_width(text, size, weight, tracking) <= limit:
            return text, size
        while text and self.text_width(text + "\u2026", size, weight, tracking) > limit:
            text = text[:-1]
        return text.rstrip(" \u00b7") + "\u2026", size

    def paint(self, info: Mapping[str, Any], stamp: str) -> np.ndarray:
        # ``stamp`` (the grading date) is no longer drawn; callers and saved specs still pass it.
        from PIL import Image, ImageDraw

        W, px = self.width, self.px
        pad = px(40)
        counts = info.get("counts") or {}
        scored = bool(info.get("scored", True))
        texts: List[Tuple[Any, ...]] = []  # (x, y, text, size, weight, rgb, anchor, tracking)
        shapes: List[Callable[[np.ndarray], None]] = []

        def text(x: float, y: float, value: str, size: float, weight: int, colour: str, anchor: str = "ls", tracking: float = 0.0) -> None:
            texts.append((x, y, value, size, weight, RGB[colour], anchor, tracking))

        def pill(x_right: float, middle: float, value: str, fill: str, ink: str) -> float:
            """A rounded label ending at x_right, centred on ``middle``; returns its left edge."""
            size, height = 16.0, px(30)
            width = self.text_width(value, size, 600) + px(24)
            top, left = middle - height / 2, x_right - width

            def draw(canvas: np.ndarray, left=left, top=top, width=width) -> None:
                points = rounded_rect(left, top, left + width, top + height, height / 2)
                cv2.fillPoly(canvas, [_fixed(points)], RGB[fill], cv2.LINE_AA, _SHIFT)

            shapes.append(draw)
            text(left + width / 2, middle, value, size, 600, ink, anchor="mm")
            return left

        y_exam, y_title, y_info = px(31), px(77), px(107)  # baselines of lines 1 and 2, middle of line 3
        line_gap = px(27)  # a second line of sections

        # ---- line 2, right: total / max, percentage, grade, pass or fail
        x = W - pad
        middle = y_title - px(14)  # the middle of the total's figures
        if info.get("pass") is not None:
            x = pill(x, middle, "Passed" if info["pass"] else "Failed", "good_soft" if info["pass"] else "bad_soft",
                     "good_ink" if info["pass"] else "bad_ink") - px(8)
        if info.get("grade"):
            x = pill(x, middle, f"Grade {info['grade']}", "accent_soft", "accent_ink") - px(8)
        if not scored:
            x = pill(x, middle, "Not scored", "warn_soft", "warn_ink") - px(8)
        if x < W - pad:
            x -= px(8)
        if scored and info.get("percent") is not None:
            percent = f"{format_number(info.get('percent'), 1)}%"
            text(x, y_title, percent, 22, 600, "text", anchor="rs")
            x -= self.text_width(percent, 22, 600) + px(18)
        max_text = f"/ {format_number(info.get('max'))}"
        text(x, y_title, max_text, 20, 500, "muted", anchor="rs")
        x -= self.text_width(max_text, 20, 500) + px(8)
        total = format_number(info.get("total"))
        text(x, y_title, total, 40, 700, "ink" if scored else "faint", anchor="rs")
        score_left = x - self.text_width(total, 40, 700)

        # ---- line 2, left: the student
        room = max(px(160), score_left - px(36) - pad)
        title = str(info.get("title") or "")
        details = "  \u00b7  ".join(str(part) for part in info.get("details") or [])
        gap = px(18)
        title_w = self.text_width(title, 34, 700)
        details_w = self.text_width(details, 18, 500) if details else 0.0
        if details and title_w + gap + details_w > room:
            # The title keeps at least 60% of the room; the details get the rest (or are left out).
            title, title_size = self.fit(title, 34, 700, max(room - gap - details_w, 0.6 * room), 26)
        else:
            title, title_size = self.fit(title, 34, 700, room, 26)
        text(pad, y_title, title, title_size, 700, "ink")
        if details:
            left = pad + self.text_width(title, title_size, 700) + gap
            if pad + room - left >= px(90):
                details, details_size = self.fit(details, 18, 500, pad + room - left, 15)
                text(left, y_title, details, details_size, 500, "text")

        # ---- line 1: the legend of the boxes on the right; the exam and set and a
        # set note on the left
        badge, swatch = px(20), px(17)
        # Only what the sheet can show: no green or red on a sheet that is not scored.
        legend = [("correct", "Correct answer"), ("wrong", "Wrong mark")] if scored else []
        if info.get("neutral"):
            legend.append(("neutral", "Not scored"))
        legend_widths = [swatch + px(7) + self.text_width(label, 16, 500) for _colour, label in legend]
        x = W - pad - sum(legend_widths) - px(18) * max(0, len(legend) - 1)
        legend_left = x if legend else W - pad + px(40)  # no legend: the exam line may use the whole width
        y_legend = y_exam - px(5)  # the middle of the exam's capitals
        for (colour, label), width in zip(legend, legend_widths):

            def draw(canvas: np.ndarray, x=x, colour=colour) -> None:
                outline = rounded_rect(x, y_legend - swatch / 2, x + swatch, y_legend + swatch / 2, swatch * 0.32)
                cv2.polylines(canvas, [_fixed(np.vstack([outline, outline[:1]]))], False, RGB[colour],
                              _thickness(px(2.6)), cv2.LINE_AA, _SHIFT)

            shapes.append(draw)
            text(x + swatch + px(7), y_legend, label, 16, 500, "text", anchor="lm")
            x += width + px(18)
        exam = str(info.get("exam") or "Evaluation")
        if info.get("set"):
            exam += f"  \u00b7  Set {info['set']}"
        exam = exam.upper()
        room_end = legend_left - px(40)
        exam, exam_size = self.fit(exam, 15, 650, max(px(200), room_end - pad), 13, 1.4)
        text(pad, y_exam, exam, exam_size, 650, "accent", tracking=1.4)
        x = pad + self.text_width(exam, exam_size, 650, 1.4) + px(24)
        note = str(info.get("note") or "") if scored else ""  # "Not scored: ..." goes on line 3
        if note and room_end - x >= px(120):
            note, note_size = self.fit(note, 15, 600, room_end - x, 13)
            text(x, y_exam, note, note_size, 600, "warn_ink")

        # ---- line 3, right: the answer counts, with the badges of the sheet
        counted: List[Tuple[str, str, bool, int]] = []
        if scored:
            wrong = sum(int(counts.get(key, 0) or 0) for key in ("wrong", "invalid", "multi"))
            counted.append(("tick", "correct", False, int(counts.get("correct", 0) or 0)))
            if counts.get("partial"):
                counted.append(("tick", "partial", False, int(counts["partial"])))
            counted.append(("cross", "wrong", False, wrong))
            counted.append(("dash", "blank", True, int(counts.get("blank", 0) or 0)))
            if counts.get("bonus"):
                counted.append(("star", "neutral", False, int(counts["bonus"])))
        count_widths = [badge + px(6) + self.text_width(f"{number:,}", 18, 600) for *_rest, number in counted]
        x = W - pad - sum(count_widths) - px(18) * max(0, len(counted) - 1)
        right_block = x if counted else W - pad
        for (glyph, colour, hollow, number), width in zip(counted, count_widths):

            def draw(canvas: np.ndarray, x=x, glyph=glyph, colour=colour, hollow=hollow) -> None:
                draw_badge(canvas, x + badge / 2, y_info, badge, glyph, RGB[colour], hollow)

            shapes.append(draw)
            text(x + badge + px(6), y_info, f"{number:,}", 18, 600, "text", anchor="lm")
            x += width + px(18)

        # ---- line 3, left: the sections' marks (or why the sheet is not scored)
        lines_used = 1
        first_room = right_block - px(40) - pad
        if not scored:
            note_text = str(info.get("note") or "Not scored")
            note_text, note_size = self.fit(note_text, 17, 600, max(px(120), first_room), 14)
            text(pad, y_info, note_text, note_size, 600, "warn_ink", anchor="lm")
        else:
            segments = []
            for section in info.get("sections") or []:
                name, _size = self.fit(str(section.get("name") or ""), 17, 500, px(260), 17)
                value = format_number(section.get("marks"))
                of = f"/{format_number(section.get('max'))}"
                widths = (self.text_width(name, 17, 500), self.text_width(value, 18, 700), self.text_width(of, 17, 500))
                segments.append((name, value, of, widths, widths[0] + px(7) + widths[1] + px(1) + widths[2]))
            separator = px(30)  # " · " between sections
            rooms = [first_room, W - 2 * pad]
            lines: List[List[Any]] = [[]]
            used = 0.0
            for position, segment in enumerate(segments):
                need = segment[4] + (separator if lines[-1] else 0.0)
                if used + need <= rooms[len(lines) - 1]:
                    lines[-1].append(segment)
                    used += need
                    continue
                if not lines[-1]:  # wider than a whole line: the section's name is shortened to fit
                    name, value, of, widths, _width = segment
                    name, _size = self.fit(name, 17, 500, max(px(40), rooms[len(lines) - 1] - widths[1] - widths[2] - px(8)), 17)
                    widths = (self.text_width(name, 17, 500), widths[1], widths[2])
                    used = widths[0] + px(7) + widths[1] + px(1) + widths[2]
                    lines[-1].append((name, value, of, widths, used))
                    continue
                if len(lines) < len(rooms) and segment[4] <= rooms[len(lines)]:
                    lines.append([segment])
                    used = segment[4]
                    continue
                # No room for the rest: "+N more" closes the last line.
                rest = len(segments) - position
                while True:
                    more = f"+{rest} more"
                    more_w = self.text_width(more, 16, 500) + (separator if lines[-1] else 0.0)
                    if used + more_w <= rooms[len(lines) - 1] or not lines[-1]:
                        break
                    dropped = lines[-1].pop()
                    used -= dropped[4] + (separator if lines[-1] else 0.0)
                    rest += 1
                lines[-1].append(("more", more))
                break
            for line_index, line in enumerate(lines):
                y = y_info + line_index * line_gap
                x = pad
                for index, segment in enumerate(line):
                    if index:
                        text(x + separator / 2, y, "\u00b7", 18, 700, "faint", anchor="mm")
                        x += separator
                    if segment[0] == "more":
                        text(x, y, segment[1], 16, 500, "muted", anchor="lm")
                        continue
                    name, value, of, widths, width = segment
                    text(x, y, name, 17, 500, "text", anchor="lm")
                    text(x + widths[0] + px(7), y, value, 18, 700, "ink", anchor="lm")
                    text(x + widths[0] + px(7) + widths[1] + px(1), y, of, 17, 500, "muted", anchor="lm")
                    x += width
            lines_used = len(lines)  # the first section always starts on the first line

        height = int(round(y_info + (lines_used - 1) * line_gap + px(21)))
        self.texts = [item[2] for item in texts]  # what was written (tests read it)
        canvas = np.full((height, W, 3), 255, dtype=np.uint8)
        cv2.rectangle(canvas, (0, 0), (W, int(round(px(5)))), RGB["accent"], -1)
        cv2.line(canvas, (0, height - 1), (W, height - 1), RGB["line"], _thickness(px(2)))
        for paint in shapes:
            paint(canvas)
        image = Image.fromarray(canvas)
        draw = ImageDraw.Draw(image)
        for x, y, value, size, weight, colour, anchor, tracking in texts:
            font = self.font(size, weight, value)
            if tracking and anchor in ("ls", "lm") and _latin(value):
                cursor = x
                for ch in value:
                    draw.text((cursor, y), ch, font=font, fill=colour, anchor=anchor)
                    cursor += font.getlength(ch) + self.px(tracking)
            else:
                draw.text((x, y), value, font=font, fill=colour, anchor=anchor)
        return np.asarray(image)[:, :, ::-1].copy()


def encode_jpeg(image: np.ndarray, quality: int = JPEG_QUALITY) -> bytes:
    ok, data = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise CheckedSheetError("The checked sheet could not be encoded as JPG.")
    return data.tobytes()


# ---------------------------------------------------------------------------
# Batch preparation
# ---------------------------------------------------------------------------


def prepare(output_dir: Path, result: Mapping[str, Any], sheets: Sequence[Mapping[str, Any]],
            width: Optional[int] = None, stamp: Optional[str] = None) -> Dict[str, Any]:
    """Geometry, output width and one spec per student who can be drawn.

    Returns ``{"geometry", "width", "specs", "skipped"}``; ``skipped`` lists
    ``(file, reason)`` for students whose sheet cannot be drawn (not aligned,
    no longer in the run).
    """
    from src.generic.fields import question_columns
    from src.scoring.engine import ranked_students

    sheets = located_sheets(output_dir, sheets)
    document, meta, page = template_parts(output_dir)
    questions_meta = question_columns(meta)
    config = result.get("config") or {}
    geometry = geometry_for(meta, document, page, questions_meta, config, sheets)
    meta_by_column = {str(item["column"]): item for item in questions_meta}
    columns, codes = identity_columns(config, meta)
    stamp_text = _local_stamp(stamp if stamp is not None else (result.get("meta") or {}).get("evaluatedAt"))
    specs, stems, skipped = [], [], []
    cache: Dict[Any, Any] = {}  # parsed keys and split responses, shared by every student
    for student in ranked_students(result):  # rank order: a repeated name numbers the lower rank " (2)"
        sheet = locate_sheet(student, sheets)
        if sheet is None:
            skipped.append((str(student.get("file") or ""), "no longer in these results"))
            continue
        if not sheet.get("M") or len(sheet.get("M") or []) != 9:
            skipped.append((str(student.get("file") or ""), "not aligned, corner markers not found"))
            continue
        person, shown = person_and_columns(student, sheet, columns, codes)
        specs.append(build_spec(person, sheet, result, geometry, meta_by_column, shown, stamp_text, cache))
        stems.append(file_stem_for(person, shown))
    for spec, name in zip(specs, unique_names(stems)):
        spec["name"] = name
    width_value = choose_width([sheet for sheet in sheets if sheet.get("M")], geometry["extent"], width)
    return {"geometry": geometry, "width": width_value, "specs": specs, "skipped": skipped, "columns": columns}


def _sheet_id(sheet: Mapping[str, Any], index: int) -> str:
    """The id the engine gives a sheet (engine._sheet_id)."""
    return str(sheet.get("rel") or sheet.get("file") or sheet.get("path") or f"sheet-{index + 1}")


def locate_sheet(student: Mapping[str, Any], sheets: Sequence[Mapping[str, Any]]) -> Optional[Mapping[str, Any]]:
    """The run sheet a student was scored from: by position, checked by id; else by id."""
    index = student.get("index")
    wanted = str(student.get("id") or "")
    if isinstance(index, int) and 0 <= index < len(sheets):
        sheet = sheets[index]
        if not wanted or _sheet_id(sheet, index) == wanted:
            return sheet
    if wanted:
        for position, sheet in enumerate(sheets):
            if _sheet_id(sheet, position) == wanted:
                return sheet
    return None


def locate_student(result: Mapping[str, Any], index: int) -> Optional[Mapping[str, Any]]:
    return next((student for student in result.get("students") or [] if student.get("index") == index), None)


# ---------------------------------------------------------------------------
# Worker processes
# ---------------------------------------------------------------------------

_WORKER: Dict[str, Any] = {}


def _watch_parent() -> None:
    """Exit when the process that started this worker is gone (a stopped grading)."""
    import multiprocessing
    from multiprocessing.connection import wait

    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch() -> None:
        try:
            wait([parent.sentinel])
        finally:
            os._exit(3)

    threading.Thread(target=watch, name="crator-parent-watch", daemon=True).start()


def _worker_init(geometry_file: str, width: int) -> None:
    """Worker start-up. The geometry comes from a file: start-up arguments larger
    than the pipe buffer would make every worker's start wait for the previous one."""
    import pickle

    from src.utils.power import keep_full_speed

    keep_full_speed()  # Windows: not throttled onto the efficiency cores (src/utils/power.py)
    _watch_parent()
    from src.build_info import licensing_enforced

    if licensing_enforced():
        from src.licensing.manager import LicenceManager

        LicenceManager().load_local()
    try:
        cv2.setNumThreads(1)
    except Exception:
        pass
    with open(geometry_file, "rb") as handle:
        geometry = pickle.load(handle)
    _WORKER["renderer"] = Renderer(geometry, width)


def _long_path(path: str, limit: int = 250) -> str:
    """Windows: the extended-length form of a path at least ``limit`` characters long (MAX_PATH is 260)."""
    if os.name == "nt" and len(path) >= limit and not path.startswith("\\\\?\\"):
        absolute = os.path.abspath(path)
        return "\\\\?\\UNC\\" + absolute[2:] if absolute.startswith("\\\\") else "\\\\?\\" + absolute
    return path


def _render_to_file(renderer: Renderer, spec: Mapping[str, Any], folder: str) -> Optional[str]:
    """Draw one sheet into ``folder``; returns a problem (None when written)."""
    try:
        data = encode_jpeg(renderer.render(spec))
        with open(_long_path(os.path.join(folder, spec["name"])), "wb") as handle:
            handle.write(data)
        return None
    except CheckedSheetError as exc:
        return str(exc)
    except Exception as exc:  # one bad sheet never stops the batch
        return f"{exc.__class__.__name__}: {exc}"[:300]


def _worker_chunk(chunk: Sequence[Mapping[str, Any]], folder: str) -> List[Tuple[int, Optional[str]]]:
    renderer: Renderer = _WORKER["renderer"]
    return [(int(spec["index"]), _render_to_file(renderer, spec, folder)) for spec in chunk]


def plan_processes(workers: int, total: int) -> int:
    """Worker processes for a batch (0: draw with threads in this process)."""
    workers = max(1, int(workers or 1))
    if total < MIN_SHEETS_FOR_PROCESSES or workers < 3:
        return 0
    return max(2, min(MAX_PROCESSES, workers, math.ceil(total / CHUNK)))


def render_batch(geometry: Mapping[str, Any], width: int, specs: Sequence[Mapping[str, Any]], folder: Path,
                 workers: int = 1, progress: Optional[Callable[[int, int], None]] = None) -> Dict[int, str]:
    """Draw every spec into ``folder`` on all ``workers``; returns the problems by student index."""
    from concurrent.futures import ThreadPoolExecutor

    total = len(specs)
    problems: Dict[int, str] = {}
    finished: set = set()

    def collect(results: Iterable[Tuple[int, Optional[str]]]) -> None:
        for index, problem in results:
            finished.add(index)
            if problem:
                problems[index] = problem
        if progress:
            progress(len(finished), total)

    processes = plan_processes(workers, total)
    if processes:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor, as_completed

        # The grading child is daemonic (the agent stops it when it exits); its
        # workers watch it and exit with it (_watch_parent), so it may start them.
        current = multiprocessing.current_process()
        if current.daemon:
            current.daemon = False
        import pickle
        import tempfile

        chunks = [list(specs[start:start + CHUNK]) for start in range(0, total, CHUNK)]
        pool, futures = None, []
        handle, geometry_file = tempfile.mkstemp(prefix="crator-checked-", suffix=".pickle")
        try:
            with os.fdopen(handle, "wb") as stream:
                pickle.dump(dict(geometry), stream, protocol=pickle.HIGHEST_PROTOCOL)
            try:
                pool = ProcessPoolExecutor(processes, mp_context=multiprocessing.get_context("spawn"),
                                           initializer=_worker_init, initargs=(geometry_file, int(width)))
                futures = [pool.submit(_worker_chunk, chunk, str(folder)) for chunk in chunks]
            except Exception:
                futures = []  # no worker processes here: everything is drawn with threads below
            try:
                for future in as_completed(futures):
                    try:
                        results = future.result()
                    except Exception:
                        continue  # a worker died: its sheets are drawn with threads below
                    collect(results)  # may raise (a stopped grading): the pool is shut down below
            finally:
                if pool is not None:
                    pool.shutdown(wait=True, cancel_futures=True)
        finally:
            try:
                os.unlink(geometry_file)
            except OSError:
                pass
    remaining = [spec for spec in specs if int(spec["index"]) not in finished]
    if remaining:
        renderer = Renderer(geometry, width)
        threads = max(1, min(8, int(workers or 1), len(remaining)))
        chunks = [remaining[start:start + CHUNK] for start in range(0, len(remaining), CHUNK)]

        def draw_chunk(chunk: Sequence[Mapping[str, Any]]) -> List[Tuple[int, Optional[str]]]:
            return [(int(spec["index"]), _render_to_file(renderer, spec, str(folder))) for spec in chunk]

        executor = ThreadPoolExecutor(max_workers=threads, thread_name_prefix="crator-checked")
        try:
            for results in executor.map(draw_chunk, chunks):
                collect(results)
        finally:
            executor.shutdown(wait=True, cancel_futures=True)
    return problems


# ---------------------------------------------------------------------------
# Folder handling
# ---------------------------------------------------------------------------


def temp_dir(target_dir: Path, stem: str, pid: int) -> Path:
    return Path(target_dir) / f"{checked_dir_name(stem)}.tmp-{pid}"


def old_dir(target_dir: Path, stem: str, pid: int) -> Path:
    return Path(target_dir) / f"{checked_dir_name(stem)}.old-{pid}"


def _retry(action: Callable[[], None], attempts: int = 6, pause: float = 0.4) -> None:
    for attempt in range(attempts):
        try:
            action()
            return
        except OSError:
            if attempt == attempts - 1:
                raise
            time.sleep(pause)  # Explorer or a viewer may hold a file for a moment


def swap_in(staging: Path, final: Path, previous: Path) -> None:
    """Replace ``final`` with the finished ``staging`` folder (the old one goes to ``previous`` first)."""
    if final.exists():
        if previous.exists():
            shutil.rmtree(previous, ignore_errors=True)
        _retry(lambda: final.rename(previous))
    try:
        _retry(lambda: staging.rename(final))
    except OSError:
        if previous.exists() and not final.exists():
            previous.rename(final)  # put the old images back
        raise
    if previous.exists():
        shutil.rmtree(previous, ignore_errors=True)


def cleanup(target_dir: Path, stem: str, pid: int, wait: float = 5.0) -> List[Path]:
    """After a stopped grading: delete its staging folder and put back an old folder it had moved away."""
    target_dir = Path(_long_path(os.path.abspath(target_dir), limit=150))
    final = target_dir / checked_dir_name(stem)
    removed: List[Path] = []
    previous = old_dir(target_dir, stem, pid)
    if previous.exists():
        try:
            if final.exists():
                shutil.rmtree(previous)
            else:
                previous.rename(final)
            removed.append(previous)
        except OSError:
            pass
    staging = temp_dir(target_dir, stem, pid)
    deadline = time.monotonic() + wait
    while staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
        if not staging.exists():
            removed.append(staging)
            break
        if time.monotonic() >= deadline:
            break
        time.sleep(0.2)  # a worker that was just stopped may hold its file for a moment
    return removed


def remove_stale(target_dir: Path, stem: str, older_than: float) -> None:
    """Staging folders an earlier, killed grading left behind (older than ``older_than`` seconds)."""
    pattern = re.compile(rf"{re.escape(checked_dir_name(stem))}\.(tmp|old)-(\d+)")
    target_dir = Path(_long_path(os.path.abspath(target_dir), limit=150))
    final = target_dir / checked_dir_name(stem)
    now = time.time()
    try:
        entries = list(os.scandir(target_dir))
    except OSError:
        return
    for entry in entries:
        match = pattern.fullmatch(entry.name)
        if not match:
            continue
        try:
            if not entry.is_dir(follow_symlinks=False) or now - entry.stat().st_mtime <= older_than:
                continue
            if match.group(1) == "old" and not final.exists():
                os.rename(entry.path, final)
            else:
                shutil.rmtree(entry.path, ignore_errors=True)
        except OSError:
            continue


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def write_checked_sheets(output_dir: Path, result: Mapping[str, Any], sheets: Sequence[Mapping[str, Any]],
                         target_dir: Path, stem: str, workers: int = 1, width: Optional[int] = None,
                         progress: Optional[Callable[[int, int], None]] = None, stamp: Optional[str] = None) -> Dict[str, Any]:
    """Write ``<target_dir>/<stem> Checked sheets/`` (one JPG per student who can be drawn).

    Returns ``{"dir", "count", "skipped", "warnings", "seconds"}``.
    """
    started = time.perf_counter()
    shown = Path(os.path.abspath(target_dir)) / checked_dir_name(stem)  # what people see
    if os.name == "nt" and len(str(shown)) > 240:
        raise CheckedSheetError(f"the folder path is too long for Windows ({len(str(shown))} characters). "
                                "Choose a shorter folder for the result files.")
    # Deep folders: extended-length paths, so the files (up to ~90 characters
    # each) never hit Windows' 260-character limit.
    target_dir = Path(_long_path(os.path.abspath(target_dir), limit=150))
    final = target_dir / checked_dir_name(stem)
    staging = temp_dir(target_dir, stem, os.getpid())
    prepared = prepare(Path(output_dir), result, sheets, width=width, stamp=stamp)
    if not prepared["specs"]:
        raise CheckedSheetError("no graded sheet could be drawn (no student, or no sheet was aligned)")
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    try:
        problems = render_batch(prepared["geometry"], prepared["width"], prepared["specs"], staging,
                                workers=workers, progress=progress)
        if prepared["specs"] and len(problems) == len(prepared["specs"]):
            # Nothing could be drawn: keep the folder of an earlier grading as it is.
            raise CheckedSheetError(next(iter(problems.values())))
        swap_in(staging, final, old_dir(target_dir, stem, os.getpid()))
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    # Sheets left out of grading (unreadable, "Leave out") have no student, so no image either.
    skipped = [(str(item.get("file") or item.get("id") or ""), "left out of grading, unreadable")
               for item in (result.get("summary") or {}).get("excluded") or []]
    skipped += list(prepared["skipped"])
    by_index = {spec["index"]: spec for spec in prepared["specs"]}
    skipped += [(by_index[index]["file"], problem) for index, problem in problems.items() if index in by_index]
    warnings = []
    if skipped:
        sample = ", ".join(f"{file} ({reason[:160]})" for file, reason in skipped[:3])
        more = f" and {len(skipped) - 3} more" if len(skipped) > 3 else ""
        warnings.append(f"{plural(len(skipped), 'sheet')} {'has' if len(skipped) == 1 else 'have'} no checked image: {sample}{more}")
    count = len(prepared["specs"]) - len(problems)
    return {"dir": str(shown), "count": count, "skipped": skipped, "warnings": warnings,
            "seconds": round(time.perf_counter() - started, 3), "width": prepared["width"]}


def render_student(output_dir: Path, result: Mapping[str, Any], index: int, sheets: Optional[Sequence[Mapping[str, Any]]] = None,
                   width: Optional[int] = None, renderer_cache: Optional[Dict[str, Any]] = None) -> Tuple[bytes, str]:
    """One student's checked sheet as JPG bytes and its file name (drawn on demand).

    ``renderer_cache`` (a dict the caller keeps) reuses the geometry, fonts and
    label masks between calls; it is keyed by the template, the config and the width.
    """
    from src.generic.runstore import load_run

    output_dir = Path(output_dir)
    student = locate_student(result, int(index))
    if student is None:
        raise CheckedSheetError("This student is not in the last grading.", 404)
    if sheets is None:
        _summary, sheets = load_run(output_dir)
    sheets = located_sheets(output_dir, sheets)
    sheet = locate_sheet(student, sheets)
    if sheet is None:
        raise CheckedSheetError("This sheet is no longer in these results. Grade again to check it.", 404)
    if not sheet.get("M") or len(sheet.get("M") or []) != 9:
        raise CheckedSheetError("This sheet was not aligned (its corner markers were not found), so it cannot be checked on the scan.")
    config = result.get("config") or {}
    meta, meta_by_column, geometry, renderer = _cached_renderer(output_dir, config, sheets, width, renderer_cache)
    columns, codes = identity_columns(config, meta)
    person, shown = person_and_columns(student, sheet, columns, codes)
    spec = build_spec(person, sheet, result, geometry, meta_by_column, shown,
                      _local_stamp((result.get("meta") or {}).get("evaluatedAt")))
    data = encode_jpeg(renderer.render(spec))
    return data, file_stem_for(person, shown) + ".jpg"


def _cached_renderer(output_dir: Path, config: Mapping[str, Any], sheets: Sequence[Mapping[str, Any]], width: Optional[int],
                     renderer_cache: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], Dict[str, Mapping[str, Any]], Dict[str, Any], "Renderer"]:
    """``(meta, meta_by_column, geometry, renderer)`` of a run's checked sheets, kept in
    ``renderer_cache`` (keyed by the template, the grading's config, the width and
    the sheets), so sheets and header previews drawn on demand share one geometry,
    one output width and one font book."""
    import hashlib
    import json

    from src.generic.fields import question_columns
    from src.generic.runstore import run_dir

    output_dir = Path(output_dir)
    document, meta, page = template_parts(output_dir)
    questions_meta = question_columns(meta)
    meta_by_column = {str(item["column"]): item for item in questions_meta}
    try:
        stat = template_file(run_dir(output_dir) / "template").stat()
        template_stamp: Tuple[Any, ...] = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        template_stamp = ()
    digest = hashlib.sha1(json.dumps(config, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    from src.licensing.runtime import demo_mark_active

    signature = (str(output_dir), template_stamp, digest, width, len(sheets), demo_mark_active())
    cached = renderer_cache.get(str(output_dir)) if renderer_cache is not None else None
    if cached and cached[0] == signature:
        geometry, renderer = cached[1], cached[2]
    else:
        geometry = geometry_for(meta, document, page, questions_meta, config, sheets)
        chosen = choose_width([item for item in sheets if item.get("M")], geometry["extent"], width)
        renderer = Renderer(geometry, chosen, fonts=(renderer_cache or {}).get("_fonts"))
        if renderer_cache is not None:
            if len(renderer_cache) > 4:  # a few batches at most
                for key in [key for key in renderer_cache if key != "_fonts"][:2]:
                    renderer_cache.pop(key, None)
            renderer_cache[str(output_dir)] = (signature, geometry, renderer)
            renderer_cache["_fonts"] = renderer.fonts
    return meta, meta_by_column, geometry, renderer


EXAMPLE_NOTE = "Example score: grade once to see real totals"


def _example_header(person: Mapping[str, Any], config: Mapping[str, Any], columns: Sequence[str]) -> Dict[str, Any]:
    """The header of a batch not graded yet: the student's real details with
    example scores (75% of an example maximum, the grade and pass or fail the
    settings would give 75%), marked in the strip itself by :data:`EXAMPLE_NOTE`."""
    names = [str(section.get("name")) for section in config.get("sections") or [] if section.get("name")]
    counts = {"correct": 30, "wrong": 8, "blank": 2}
    if len(names) > 1:
        bodies = {name: {"marks": 30, "max": 40, "percent": 75.0} for name in names}
        total, maximum = 30 * len(names), 40 * len(names)
    else:
        bodies, total, maximum = {"": {}}, 75, 100
    next(iter(bodies.values())).update(counts)
    from src.scoring.engine import grade_for

    bands = sorted((config.get("grading") or {}).get("bands") or [], key=lambda item: -float(item.get("min") or 0))
    grade = grade_for([{"min": float(band.get("min") or 0), "grade": band.get("grade")} for band in bands], 75.0)
    # Pass or fail from the overall pass mark only (an example has no section marks to hold against minimums).
    percent = (config.get("pass") or {}).get("percent")
    sets = list((config.get("sets") or {}).keys())
    student = dict(person, set=sets[0] if sets else "A", flags=[], sections=bodies, total=total, max=maximum, percent=75.0,
                   grade=grade, **{"pass": None if percent is None else 75.0 >= float(percent)})
    result = {"summary": {"name": config.get("name")}, "config": config,
              "sections": [{"name": name} for name in names] if len(names) > 1 else []}
    info = header_info(student, result, columns)
    info.update({"set": "", "note": EXAMPLE_NOTE, "neutral": False})
    return info


def header_preview(output_dir: Path, columns: Sequence[str], sheets: Optional[Sequence[Mapping[str, Any]]] = None,
                   result: Optional[Mapping[str, Any]] = None, config: Optional[Mapping[str, Any]] = None,
                   width: Optional[int] = None, renderer_cache: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """The header strip a checked sheet gets with the student details ``columns``
    (in that order; empty: the template's suggestion, as on the sheets), as PNG.

    Returns ``{"png", "width", "height", "file", "example", "title_column"}``
    (the detail the title comes from: a later one when the first is empty on
    this sheet; "" for the file name). Drawn for the
    first student of the run in sheet order (preferring one whose sheet was
    aligned and scored), with the painter and width of the real sheets: after a
    grading (``result``) it is that student's checked-sheet header, pixel for
    pixel, except that the details follow ``columns``; before one, their real
    details with example scores, marked as such in the strip (``config``: the
    settings to take the exam name, sections, grades and pass mark from).
    Raises :class:`CheckedSheetError` (404) when there is no sheet to draw for:
    no sheet at all, or a grading none of whose students is in the run any more.
    """
    from src.generic.runstore import load_run

    output_dir = Path(output_dir)
    if sheets is None:
        _summary, sheets = load_run(output_dir)
    sheets = located_sheets(output_dir, sheets)
    chosen = None  # (preference, student, sheet): aligned and scored first
    for student in sorted((result or {}).get("students") or [], key=lambda item: int(item.get("index") or 0)):
        sheet = locate_sheet(student, sheets)
        if sheet is None:
            continue
        aligned = len(sheet.get("M") or []) == 9
        scored = student.get("set") is not None and "unknown_set" not in (student.get("flags") or [])
        preference = 0 if aligned and scored else 1 if aligned else 2
        if chosen is None or preference < chosen[0]:
            chosen = (preference, student, sheet)
        if preference == 0:
            break
    if chosen is not None and result is not None:
        grading = result.get("config") or {}
        meta, meta_by_column, geometry, renderer = _cached_renderer(output_dir, grading, sheets, width, renderer_cache)
        student, sheet = chosen[1], chosen[2]
        ids, codes = identity_columns(dict(grading, studentColumns=list(columns)), meta)
        person, shown = person_and_columns(student, sheet, ids, codes)
        spec = build_spec(person, sheet, result, geometry, meta_by_column, shown,
                          _local_stamp((result.get("meta") or {}).get("evaluatedAt")))
        image = renderer.header(spec["header"], spec["stamp"])
        title_column = str(spec["header"].get("titleColumn") or "")
        example = False
    elif result is not None:  # graded, but none of its students is in the run any more
        raise CheckedSheetError("The graded sheets are no longer in these results. Grade again to see the preview.", 404)
    else:
        if not sheets:
            raise CheckedSheetError("This batch has no sheets to show.", 404)
        settings = dict(config or (result or {}).get("config") or {})
        document, meta, page = template_parts(output_dir)
        index, sheet = next(((position, item) for position, item in enumerate(sheets) if len(item.get("M") or []) == 9),
                            (0, sheets[0]))
        ids, codes = identity_columns(dict(settings, studentColumns=list(columns)), meta)
        person, shown = person_and_columns({"index": index, "file": str(sheet.get("file") or ""), "values": {}}, sheet, ids, codes)
        info = _example_header(person, settings, shown)
        output_width = choose_width([item for item in sheets if item.get("M")], render_extent(meta, document, page), width)
        fonts = (renderer_cache or {}).get("_fonts") or FontBook()
        if renderer_cache is not None:
            renderer_cache["_fonts"] = fonts
        with fonts.lock:
            image = _HeaderPainter(output_width, fonts).paint(info, "")
        title_column = str(info.get("titleColumn") or "")
        student = person
        example = True
    ok, data = cv2.imencode(".png", image, [int(cv2.IMWRITE_PNG_COMPRESSION), 3])
    if not ok:
        raise CheckedSheetError("The preview could not be encoded.")
    return {"png": data.tobytes(), "width": int(image.shape[1]), "height": int(image.shape[0]),
            "file": str(student.get("file") or ""), "example": example, "title_column": title_column}
