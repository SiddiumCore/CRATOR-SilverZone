"""Polished starter designs for the sheet designer.

Each function returns a fresh design document (plain dict). ``PRESETS`` maps
built-in template ids to ``(function, name, description)``. Positions are
derived from ``element_bounds`` so the presets stay tidy if defaults change.
"""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Tuple

from src.design.layout import TITLE_H
from src.design.model import element_bounds

INK = "#1F2937"
ACCENT = "#D7263D"
PANEL_FILL = "#F8FAFC"


def _theme(accent: str = ACCENT) -> Dict[str, Any]:
    return {"ink": INK, "accent": accent, "bubbleLabels": "inside", "font": "Helvetica"}


def _bounds(el: Dict[str, Any], theme: Dict[str, Any]) -> Tuple[float, float, float, float]:
    return element_bounds(el, {"theme": theme})


def _height_to(el: Dict[str, Any], bottom: float) -> float:
    """``h`` for a box-like element (text/instructions/signature...) whose bounds end at ``bottom``."""
    offset = (TITLE_H + 0.6) if el.get("title") else 0.0
    return round(bottom - el["y"] - offset, 2)


def _header(title: str, subtitle: str, x: float = 20.0, w: float = 120.0) -> List[Dict[str, Any]]:
    return [
        {"id": "title", "type": "text", "x": x, "y": 6.6, "w": w, "h": 8.6, "text": title, "fontSize": 15,
         "bold": True, "valign": "middle"},
        {"id": "subtitle", "type": "text", "x": x, "y": 15.4, "w": w, "h": 5.0, "text": subtitle,
         "fontSize": 8.2, "color": "#4B5563", "valign": "middle"},
    ]


def _rule(y: float, x0: float = 19.0, x1: float = 191.0, accent: str = ACCENT) -> Dict[str, Any]:
    return {"id": "rule", "type": "line", "x": x0, "y": y, "x2": x1, "y2": y, "width": 0.5, "color": accent}


def _design(name: str, theme: Dict[str, Any], elements: List[Dict[str, Any]], orientation: str = "portrait") -> Dict[str, Any]:
    return {
        "version": 1,
        "name": name,
        "page": {"size": "A4", "orientation": orientation, "margin": 6},
        "markers": {"size": 9, "inset": 6},
        "theme": theme,
        "elements": elements,
    }


# ---------------------------------------------------------------------------
# Quick test - 50 questions
# ---------------------------------------------------------------------------


def quick_test_50() -> Dict[str, Any]:
    theme = _theme()
    elements: List[Dict[str, Any]] = []
    elements += _header("CLASS TEST", "OMR answer sheet  ·  50 questions  ·  use a black or blue ball-point pen",
                        w=150.0)
    elements.append(_rule(23.0))
    roll = {"id": "roll", "type": "id", "x": 12.0, "y": 27.0, "title": "ROLL NUMBER", "name": "Roll",
            "digits": 6, "bubble": 4.6, "pitch": 6.4, "row": 6.1, "writeIn": True}
    elements.append(roll)
    rx, ry, rw, rh = _bounds(roll, theme)
    right = rx + rw + 6.0
    width = 198.0 - right
    elements.append({"id": "name", "type": "handwriting", "x": right, "y": 27.0, "w": width, "h": 11.0,
                     "title": "CANDIDATE NAME", "name": "Name", "lines": 1, "hint": "the candidate's full name"})
    half = (width - 6.0) / 2.0
    elements.append({"id": "klass", "type": "handwriting", "x": right, "y": 47.0, "w": half, "h": 11.0,
                     "title": "CLASS / SECTION", "name": "Class", "lines": 1, "hint": "class and section"})
    elements.append({"id": "date", "type": "handwriting", "x": right + half + 6.0, "y": 47.0, "w": half,
                     "h": 11.0, "title": "DATE", "name": "Test_Date", "lines": 1, "hint": "the date"})
    instr = {"id": "instr", "type": "instructions", "x": right, "y": 67.0, "w": width, "title": "INSTRUCTIONS",
             "fontSize": 8.0, "fill": PANEL_FILL, "markingGuide": True,
             "text": "Write your roll number in the boxes and darken the matching circle below each box.\n"
                     "Darken one circle per question completely with a black or blue ball-point pen.\n"
                     "Do not tick, cross or partly fill a circle. Erasing is not allowed.\n"
                     "Keep the sheet clean and flat. Do not fold, staple or write in the margins."}
    instr["h"] = _height_to(instr, ry + rh)
    elements.append(instr)
    mcq = {"id": "answers", "type": "mcq", "x": 0.0, "y": ry + rh + 6.0, "title": "ANSWERS",
           "questions": 50, "start": 1, "options": ["A", "B", "C", "D"], "columns": 3,
           "bubble": 5.4, "pitch": 8.4, "row": 8.2, "blockGap": 13.0}
    mx, my, mw, mh = _bounds(mcq, theme)
    mcq["x"] = round((210.0 - mw) / 2.0, 2)
    elements.append(mcq)
    bottom = my + mh + 5.0
    elements.append({"id": "footer", "type": "text", "x": mcq["x"], "y": bottom, "w": mw - 72.0, "h": 16.0,
                     "text": "Check that your roll number is filled correctly before handing in the sheet.",
                     "fontSize": 7.5, "color": "#6B7280", "valign": "middle"})
    elements.append({"id": "sign", "type": "signature", "x": mcq["x"] + mw - 66.0, "y": bottom, "w": 66.0,
                     "h": 16.0, "caption": "Invigilator's signature"})
    return _design("Quick test - 50 questions", theme, elements)


# ---------------------------------------------------------------------------
# Standard exam - 100 questions
# ---------------------------------------------------------------------------


def standard_exam_100() -> Dict[str, Any]:
    theme = _theme()
    elements: List[Dict[str, Any]] = []
    elements.append({"id": "logo", "type": "image", "x": 20.0, "y": 7.0, "w": 24.0, "h": 13.0, "asset": "logo.png"})
    elements += _header("FINAL EXAMINATION 2026", "OMR answer sheet  ·  100 questions  ·  4 options",
                        x=48.0, w=90.0)
    elements.append({"id": "barcode", "type": "barcode", "x": 142.0, "y": 11.5, "w": 49.0, "h": 13.0,
                     "name": "Roll_Barcode", "symbology": "code128",
                     "source": {"type": "column", "column": "Roll"}, "humanReadable": True, "quiet": 3.0})
    elements.append(_rule(26.0))
    name = {"id": "name", "type": "alpha", "x": 11.0, "y": 28.0, "title": "CANDIDATE NAME (one letter per box)",
            "name": "Name", "letters": 20, "bubble": 3.5, "pitch": 5.0, "row": 4.45, "writeIn": True}
    elements.append(name)
    nx, ny, nw, nh = _bounds(name, theme)
    col = nx + nw + 4.0
    roll = {"id": "roll", "type": "id", "x": col, "y": 28.0, "title": "ROLL NUMBER", "name": "Roll",
            "digits": 8, "bubble": 3.6, "pitch": 5.1, "row": 5.1, "writeIn": True}
    elements.append(roll)
    rx, ry, rw, rh = _bounds(roll, theme)
    setc = {"id": "set", "type": "choice", "x": rx + rw + 4.0, "y": 28.0, "title": "SET", "name": "Set",
            "options": ["A", "B", "C", "D"], "orientation": "vertical", "bubble": 4.2, "pitch": 7.0,
            "row": 6.2, "role": "set"}
    elements.append(setc)
    sx, sy, sw, sh = _bounds(setc, theme)
    elements.append({"id": "sign", "type": "signature", "x": sx, "y": sy + sh + 3.0, "w": 199.0 - sx,
                     "h": ry + rh - (sy + sh + 3.0), "caption": "Candidate's signature"})
    instr = {"id": "instr", "type": "instructions", "x": col, "y": ry + rh + 4.0, "w": 199.0 - col,
             "title": "INSTRUCTIONS", "fontSize": 7.4, "fill": PANEL_FILL, "markingGuide": True,
             "text": "Use a black or blue ball-point pen only.\n"
                     "Write one letter or digit per box, then darken the matching circle below it. "
                     "Leave unused boxes blank.\n"
                     "Darken the circle completely. Do not tick, cross or partly fill a circle.\n"
                     "Mark only one answer per question.\n"
                     "Do not fold, staple or tear this sheet."}
    instr["h"] = _height_to(instr, ny + nh)
    elements.append(instr)
    mcq = {"id": "answers", "type": "mcq", "x": 0.0, "y": ny + nh + 2.6, "title": "ANSWERS",
           "questions": 100, "start": 1, "options": ["A", "B", "C", "D"], "columns": 4,
           "bubble": 3.5, "pitch": 6.8, "row": 4.45, "blockGap": 8.0, "header": False}
    mx, my, mw, mh = _bounds(mcq, theme)
    mcq["x"] = round((210.0 - mw) / 2.0, 2)
    elements.append(mcq)
    return _design("Standard exam - 100 questions", theme, elements)


# ---------------------------------------------------------------------------
# JEE pattern
# ---------------------------------------------------------------------------


def jee_pattern() -> Dict[str, Any]:
    accent = "#1D4ED8"
    theme = _theme(accent)
    grid = {"bubble": 3.6, "pitch": 5.1, "row": 5.1}
    elements: List[Dict[str, Any]] = []
    elements += _header("JEE (MAIN) PATTERN  ·  PRACTICE TEST",
                        "Section A: Q1-60 multiple choice  ·  Section B: Q61-70 numerical  ·  "
                        "Section C: Q71-72 matrix match", w=170.0)
    elements.append(_rule(23.0, accent=accent))
    roll = {"id": "roll", "type": "id", "x": 11.0, "y": 26.0, "title": "ROLL NUMBER", "name": "Roll",
            "digits": 8, **grid, "writeIn": True, "prefill": {"column": "Roll"}}
    elements.append(roll)
    rx, ry, rw, rh = _bounds(roll, theme)
    setc = {"id": "set", "type": "choice", "x": rx + rw + 3.0, "y": 26.0, "title": "SET", "name": "Set",
            "options": ["A", "B", "C", "D"], "orientation": "vertical", "bubble": 4.2, "pitch": 7.0, "row": 6.0,
            "role": "set"}
    elements.append(setc)
    sx, sy, sw, sh = _bounds(setc, theme)
    qr = {"id": "qr", "type": "qr", "x": sx, "y": sy + sh + 3.0, "size": 14.0, "quiet": 3.0,
          "name": "Sheet_No", "source": {"type": "serial", "prefix": "JEE-", "start": 1, "digits": 6}}
    elements.append(qr)
    matrix = {"id": "matrix", "type": "matrix", "x": 11.0, "y": ry + rh + 3.5,
              "title": "SECTION C  ·  MATRIX MATCH", "questions": 2, "start": 71, "rows": ["A", "B", "C", "D"],
              "cols": ["P", "Q", "R", "S", "T"], **grid, "columns": 2, "blockGap": 5.0}
    elements.append(matrix)
    mx, my, mw, mh = _bounds(matrix, theme)
    qx, qy, qw, qh = _bounds(qr, theme)
    left_edge = max(mx + mw, qx + qw, sx + sw) + 4.0
    mcq = {"id": "mcq", "type": "mcq", "x": left_edge, "y": 26.0, "title": "SECTION A  ·  MULTIPLE CHOICE",
           "questions": 60, "start": 1, "options": ["A", "B", "C", "D"], "columns": 3, "bubble": 3.6,
           "pitch": 5.4, "row": 5.1, "blockGap": 4.0}
    elements.append(mcq)
    ax, ay, aw, ah = _bounds(mcq, theme)
    top = max(ay + ah, my + mh) + 3.5
    numeric = {"id": "numeric", "type": "numeric", "x": 19.0, "y": top,
               "title": "SECTION B  ·  NUMERICAL ANSWERS  (sign, 2 digits . 2 digits)",
               "name": "Numeric", "questions": 10, "start": 61, "prefix": "Q", "sign": True, "before": 2,
               "after": 2, **grid, "writeIn": True, "columns": 5, "blockGap": 3.0}
    elements.append(numeric)
    nx, ny, nw, nh = _bounds(numeric, theme)
    side = nx + nw + 3.5
    instr = {"id": "instr", "type": "instructions", "x": side, "y": ny, "w": 191.0 - side,
             "title": "INSTRUCTIONS", "fontSize": 6.6, "fill": PANEL_FILL,
             "text": "Use a black ball-point pen. Darken circles fully.\n"
                     "Section A: one option per question.\n"
                     "Section B: mark the sign and every digit. Fill leading zeros, e.g. +05.50.\n"
                     "Section C: a row may match several columns.\n"
                     "Your roll number is pre-printed. Do not alter it."}
    instr["h"] = _height_to(instr, ny + nh - 22.0)
    elements.append(instr)
    elements.append({"id": "sign", "type": "signature", "x": side, "y": ny + nh - 19.0, "w": 191.0 - side,
                     "h": 19.0, "caption": "Signature"})
    return _design("JEE pattern", theme, elements)


# ---------------------------------------------------------------------------
# Survey - 20 statements
# ---------------------------------------------------------------------------

SURVEY_STATEMENTS = [
    "The staff were friendly and helpful.",
    "I was served within a reasonable time.",
    "The premises were clean and tidy.",
    "Prices were fair for the quality offered.",
    "The information I received was clear.",
    "My questions were answered correctly.",
    "Booking or ordering was easy.",
    "The product met my expectations.",
    "I felt my feedback was valued.",
    "Opening hours suit my needs.",
    "Parking and access were convenient.",
    "The website or app was easy to use.",
    "Problems were resolved quickly.",
    "Staff were knowledgeable.",
    "I trust this organisation.",
    "Communication was timely.",
    "The overall experience was pleasant.",
    "I would visit or buy again.",
    "I would recommend us to friends.",
    "Overall, I am satisfied.",
]


def survey_20() -> Dict[str, Any]:
    accent = "#0F766E"
    theme = _theme(accent)
    elements: List[Dict[str, Any]] = []
    elements += _header("CUSTOMER SATISFACTION SURVEY",
                        "Darken one circle per statement  ·  1 = strongly disagree, 5 = strongly agree", w=200.0)
    elements.append(_rule(23.0, x0=19.0, x1=278.0, accent=accent))
    likert = {"id": "likert", "type": "mcq", "x": 11.0, "y": 27.0, "title": "YOUR OPINION",
              "questions": 20, "start": 1, "prefix": "S", "options": ["1", "2", "3", "4", "5"], "columns": 1,
              "optionHeaders": ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"],
              "rowLabels": list(SURVEY_STATEMENTS), "labelWidth": 92.0, "bubble": 4.6, "pitch": 11.5,
              "row": 7.1, "zebra": True}
    elements.append(likert)
    lx, ly, lw, lh = _bounds(likert, theme)
    col = lx + lw + 5.0
    width = 278.0 - col
    gender = {"id": "gender", "type": "choice", "x": col, "y": 27.0, "title": "GENDER", "name": "Gender",
              "options": ["Male", "Female", "Other"], "orientation": "horizontal", "bubble": 4.4, "pitch": 7.0,
              "row": 7.0}
    elements.append(gender)
    gx, gy, gw, gh = _bounds(gender, theme)
    age = {"id": "age", "type": "choice", "x": col, "y": gy + gh + 3.0, "title": "AGE GROUP", "name": "Age",
           "options": ["Under 18", "18-30", "31-45", "46-60", "60+"], "orientation": "vertical", "bubble": 4.4,
           "pitch": 7.0, "row": 6.4}
    elements.append(age)
    ax, ay, aw, ah = _bounds(age, theme)
    visit = {"id": "visit", "type": "date", "x": ax + aw + 4.0, "y": gy + gh + 3.0, "title": "DATE OF VISIT",
             "name": "Visit_Date", "format": "DDMMYY", "separator": "/", "bubble": 3.6, "pitch": 5.1,
             "row": 5.1, "writeIn": True}
    elements.append(visit)
    vx, vy, vw, vh = _bounds(visit, theme)
    code_top = max(ay + ah, vy + vh) + 4.0
    code = {"id": "code", "type": "barcode", "x": col, "y": code_top, "w": min(width, 70.0), "h": 13.0,
            "title": "FORM NUMBER", "name": "Form_No", "symbology": "code39",
            "source": {"type": "serial", "prefix": "SRV", "start": 101, "digits": 5},
            "humanReadable": True, "quiet": 3.5}
    elements.append(code)
    cx, cy, cw, ch = _bounds(code, theme)
    comments = {"id": "comments", "type": "handwriting", "x": col, "y": cy + ch + 4.0, "w": width,
                "title": "COMMENTS (optional)", "name": "Comments", "lines": 3, "hint": "free-text comments"}
    comments["h"] = _height_to(comments, ly + lh)
    elements.append(comments)
    return _design("Survey - 20 statements", theme, elements, orientation="landscape")


def showcase(include_icr: bool = True, unicode_text: bool = True) -> Dict[str, Any]:
    """Every element type on one page (reference for UI work and coverage tests; not a built-in)."""
    accent = "#7C3AED"
    theme = _theme(accent)
    el: List[Dict[str, Any]] = []
    el += _header("ELEMENT SHOWCASE", "Every designer element on one sheet  ·  {Name}", w=120.0)
    el.append({"id": "logo", "type": "image", "x": 150.0, "y": 6.5, "w": 40.0, "h": 13.0, "asset": "logo.png"})
    el.append(_rule(22.5, accent=accent))
    el.append({"id": "nm", "type": "alpha", "x": 11.0, "y": 25.0, "title": "NAME (prefilled)", "name": "Name",
               "letters": 8, "bubble": 3.6, "pitch": 5.1, "row": 5.1, "prefill": {"column": "Name"}})
    el.append({"id": "roll", "type": "id", "x": 60.0, "y": 25.0, "title": "ROLL (prefilled)", "name": "Roll",
               "digits": 5, "bubble": 4.0, "pitch": 5.5, "row": 5.5, "prefill": {"column": "Roll"}})
    el.append({"id": "dob", "type": "date", "x": 96.0, "y": 25.0, "title": "DATE OF BIRTH", "name": "DOB",
               "format": "DDMMYYYY", "bubble": 3.6, "pitch": 5.1, "row": 5.1, "prefill": {"column": "DOB"}})
    el.append({"id": "num", "type": "numeric", "x": 145.0, "y": 25.0, "title": "NUMERIC", "name": "Value",
               "sign": True, "before": 3, "after": 1, "bubble": 3.6, "pitch": 5.1, "row": 5.1})
    el.append({"id": "qr", "type": "qr", "x": 177.0, "y": 25.0, "size": 14.0, "quiet": 3.5, "name": "Static_QR",
               "source": {"type": "static", "value": "CRATOR-SHOWCASE"}})
    el.append({"id": "bc128", "type": "barcode", "x": 60.0, "y": 100.0, "w": 40.0, "h": 13.0, "title": "CODE 128",
               "name": "Code128", "symbology": "code128", "source": {"type": "column", "column": "Roll"}})
    el.append({"id": "bc39", "type": "barcode", "x": 102.0, "y": 100.0, "w": 50.0, "h": 13.0, "title": "CODE 39",
               "name": "Code39", "symbology": "code39", "source": {"type": "serial", "prefix": "SC", "start": 7,
                                                                   "digits": 4}})
    el.append({"id": "ean", "type": "barcode", "x": 154.0, "y": 100.0, "w": 45.0, "h": 15.0, "title": "EAN-13",
               "name": "EAN", "symbology": "ean13", "source": {"type": "column", "column": "EAN"}, "quiet": 3.5})
    el.append({"id": "hw", "type": "handwriting", "x": 60.0, "y": 122.0, "w": 88.0, "h": 11.0,
               "title": "HANDWRITING", "name": "Parent_Name", "hint": "parent's name"})
    el.append({"id": "sig", "type": "signature", "x": 152.0, "y": 122.0, "w": 47.0, "h": 16.6,
               "caption": "Signature", "capture": True, "name": "Signature"})
    if include_icr:
        el.append({"id": "icr", "type": "icr", "x": 60.0, "y": 142.0, "title": "ICR (digits)", "name": "Phone",
                   "boxes": 10, "box": 5.4, "gap": 1.0, "charset": "digits"})
    el.append({"id": "gender", "type": "choice", "x": 126.0, "y": 142.0, "title": "GENDER", "name": "Gender",
               "options": ["Male", "Female", "Other"], "orientation": "vertical", "bubble": 4.0, "row": 6.0})
    el.append({"id": "stream", "type": "choice", "x": 150.0, "y": 142.0, "title": "STREAM", "name": "Stream",
               "options": ["A", "B", "C"], "orientation": "horizontal", "bubble": 4.4, "pitch": 7.0, "row": 6.5,
               "role": "set"})
    el.append({"id": "photo", "type": "photo", "x": 170.0, "y": 162.0, "w": 28.0, "h": 34.0, "capture": True,
               "name": "Photo"})
    el.append({"id": "mcq", "type": "mcq", "x": 60.0, "y": 175.0, "title": "MCQ", "questions": 12, "start": 1,
               "options": ["A", "B", "C", "D", "E"], "columns": 2, "bubble": 4.2, "pitch": 5.8, "row": 5.8,
               "blockGap": 4.0})
    el.append({"id": "tf", "type": "truefalse", "x": 140.0, "y": 175.0, "title": "T / F", "questions": 6,
               "start": 13, "bubble": 4.2, "pitch": 5.8, "row": 5.8})
    el.append({"id": "mx", "type": "matrix", "x": 11.0, "y": 180.0, "title": "MATRIX", "questions": 1,
               "start": 21, "rows": ["A", "B", "C"], "cols": ["P", "Q", "R", "S"], "bubble": 4.0, "pitch": 5.6,
               "row": 5.6, "columns": 1})
    el.append({"id": "int", "type": "integer", "x": 11.0, "y": 230.0, "title": "INTEGER (0-9)", "questions": 2,
               "start": 19, "bubble": 4.0, "pitch": 5.6, "row": 5.8})
    el.append({"id": "box", "type": "box", "x": 90.0, "y": 230.0, "w": 108.0, "h": 38.0, "radius": 2.0,
               "fill": "#F5F3FF", "color": accent})
    el.append({"id": "note", "type": "instructions", "x": 94.0, "y": 233.0, "w": 100.0, "h": 28.0,
               "fontSize": 7.2, "markingGuide": True,
               "text": "Boxes and lines are decorative and may enclose other elements.\n"
                       "Text elements fill placeholders from the data list per page: a column in braces, "
                       "or page, pages, copy and serial.\n"
                       "Barcodes and QR codes read a data column, a serial number or a fixed value."})
    el.append({"id": "pageno", "type": "text", "x": 140.0, "y": 262.0, "w": 52.0, "h": 5.0, "align": "right",
               "fontSize": 6.5, "color": "#6B7280", "text": "Page {page} of {pages}"})
    el.append({"id": "line", "type": "line", "x": 20.0, "y": 272.0, "x2": 190.0, "y2": 272.0, "width": 0.3,
               "dash": True})
    el.append({"id": "foot", "type": "text", "x": 20.0, "y": 274.0, "w": 170.0, "h": 8.0, "align": "center",
               "fontSize": 8.0, "italic": True,
               "text": "Candidate: {Name}  -  Roll {Roll}" + (
                   "  -  Unicode: नमस्ते éè" if unicode_text else "")})
    return _design("Element showcase", theme, el)


PRESETS: Dict[str, Tuple[Callable[[], Dict[str, Any]], str, str]] = {
    "designer-quick-test-50": (
        quick_test_50,
        "Quick test - 50 questions",
        "Designer starter: A4, 6-digit roll number grid, 50 questions (A-D) in 3 blocks, name / class / date "
        "write-in lines.",
    ),
    "designer-standard-exam-100": (
        standard_exam_100,
        "Standard exam - 100 questions",
        "Designer starter: A4, logo area, 8-digit roll number with write-in boxes, 20-letter name grid, set code "
        "A-D, 100 questions in 4 blocks, Code 128 barcode fed from the Roll column, signature box.",
    ),
    "designer-jee-pattern": (
        jee_pattern,
        "JEE pattern",
        "Designer starter: A4, pre-printed roll number (mail-merge), set code, 60 MCQ, 10 signed numerical "
        "answers with decimal point, 2 matrix-match questions, serial-number QR code.",
    ),
    "designer-survey-20": (
        survey_20,
        "Survey - 20 statements",
        "Designer starter: A4 landscape Likert survey, 20 statements rated 1-5, gender and age group, visit "
        "date, serial Code 39 form number, comments box.",
    ),
}


def preset(template_id: str) -> Dict[str, Any]:
    function = PRESETS[template_id][0]
    return copy.deepcopy(function())


def list_presets() -> List[Dict[str, str]]:
    return [{"id": key, "name": value[1], "description": value[2]} for key, value in PRESETS.items()]
