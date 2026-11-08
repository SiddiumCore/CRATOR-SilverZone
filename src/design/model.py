"""Design document: schema, defaults, normalisation, element bounds and lint.

All lengths are millimetres, origin = top-left corner of the physical page.

    {
      "version": 1,
      "page":    {"size": "A4", "width": 210, "height": 297,
                  "orientation": "portrait", "margin": 6},
      "markers": {"size": 9, "inset": 6},
      "theme":   {"ink": "#1F2937", "accent": "#D7263D",
                  "bubbleLabels": "inside", "font": "Helvetica"},
      "elements": [ {"id": "e1", "type": "mcq", "x": 12, "y": 40, ...}, ... ]
    }

``normalize_design`` fills every default (see ``ELEMENT_DEFAULTS``) and raises
``DesignError`` for structural problems. ``lint`` reports layout problems the
designer should fix (it never raises) and is fast enough to run on every edit.
"""

from __future__ import annotations

import copy
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

DESIGN_VERSION = 1

PAGE_SIZES: Dict[str, Tuple[float, float]] = {
    "A4": (210.0, 297.0),
    "A5": (148.0, 210.0),
    "Letter": (215.9, 279.4),
    "Legal": (215.9, 355.6),
}

DIGITS = [str(d) for d in range(10)]
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]

DEFAULT_PAGE = {"size": "A4", "width": 210.0, "height": 297.0, "orientation": "portrait", "margin": 6.0}
DEFAULT_MARKERS = {"size": 9.0, "inset": 6.0}
DEFAULT_THEME = {"ink": "#1F2937", "accent": "#D7263D", "bubbleLabels": "inside", "font": "Helvetica"}
FONTS = ("Helvetica", "Times-Roman", "Courier")

MARKER_CLEARANCE = 3.0  # mm of white space required around each corner marker
# Smallest marker a design may be saved or printed with. Older designs with 4-6 mm
# markers still load (normalize_design keeps its lower bound); lint reports them.
MIN_MARKER_SIZE = 6.0
FRAME_INSET = 0.5  # mm between the marker frame and anything the scanner reads

DEFAULT_INSTRUCTIONS = (
    "Use a black or blue ball-point pen.\n"
    "Darken the circle completely. Do not tick or cross.\n"
    "Do not fold, staple or tear this sheet.\n"
    "Make no stray marks on this sheet."
)

SOURCE_DEFAULTS = {
    "column": {"type": "column", "column": ""},
    "serial": {"type": "serial", "prefix": "", "start": 1, "digits": 6, "step": 1},
    "static": {"type": "static", "value": ""},
}

_GRID = {"frame": True, "required": False}

_MCQ = {
    **_GRID,
    "questions": 20,
    "start": 1,
    "options": ["A", "B", "C", "D"],
    "columns": 1,
    "rowsPerBlock": None,
    "bubble": 5.0,
    "pitch": 7.0,
    "row": 7.5,
    "blockGap": 6.0,
    "numbering": True,
    "header": True,
    "optionHeaders": None,
    "rowLabels": None,
    "labelWidth": 0.0,
    "prefix": "Q",
    "multi": False,
    "role": "question",
    "zebra": True,
}

ELEMENT_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "text": {"w": 80.0, "h": 8.0, "text": "Text", "fontSize": 10.0, "bold": False, "italic": False,
             "align": "left", "valign": "middle", "color": None},
    "image": {"w": 30.0, "h": 15.0, "asset": "logo.png"},
    "line": {"x2": None, "y2": None, "width": 0.3, "color": None, "dash": False},
    "box": {"w": 60.0, "h": 30.0, "radius": 2.0, "fill": None, "color": None, "strokeWidth": 0.3, "dash": False},
    "instructions": {"w": 90.0, "h": 30.0, "text": DEFAULT_INSTRUCTIONS, "fontSize": 7.5, "color": None,
                     "fill": None, "bullets": True, "markingGuide": False},
    "mcq": dict(_MCQ),
    "truefalse": {**_MCQ, "options": ["T", "F"]},
    "integer": {**_MCQ, "options": list(DIGITS), "bubble": 4.5, "pitch": 6.0, "row": 6.5},
    "matrix": {**_GRID, "questions": 2, "start": 1, "rows": ["A", "B", "C", "D"],
               "cols": ["P", "Q", "R", "S", "T"], "bubble": 5.0, "pitch": 7.0, "row": 7.0,
               "columns": 2, "blockGap": 6.0, "prefix": "Q", "role": "question"},
    "numeric": {**_GRID, "name": "Numeric", "questions": 1, "start": 1, "prefix": "Q", "sign": True,
                "before": 2, "after": 2, "bubble": 4.5, "pitch": 6.0, "row": 5.5, "writeIn": True,
                "columns": None, "blockGap": 4.0, "role": "question"},
    "id": {**_GRID, "name": "Roll", "digits": 6, "bubble": 4.5, "pitch": 6.0, "row": 5.5,
           "writeIn": True, "prefill": None, "role": "identity"},
    "alpha": {**_GRID, "name": "Name", "letters": 20, "bubble": 4.0, "pitch": 5.0, "row": 5.0,
              "writeIn": True, "prefill": None, "role": "info"},
    "date": {**_GRID, "name": "DOB", "format": "DDMMYYYY", "separator": "/", "bubble": 4.5,
             "pitch": 6.0, "row": 5.5, "writeIn": True, "prefill": None, "role": "info"},
    "choice": {**_GRID, "name": "Choice", "options": ["M", "F", "Other"], "orientation": "horizontal",
               "bubble": 4.5, "pitch": 7.0, "row": 6.5, "labels": "auto", "role": "info",
               "prefill": None},
    "barcode": {"w": 60.0, "h": 15.0, "name": "Barcode", "symbology": "code128",
                "source": {"type": "column", "column": "Roll"}, "humanReadable": True, "quiet": 3.0,
                "required": True, "sample": None},
    "qr": {"size": 20.0, "name": "QR", "source": {"type": "serial", "prefix": "", "start": 1, "digits": 6},
           "quiet": 4.0, "level": "M", "required": True, "sample": None},
    "icr": {"name": "ICR", "boxes": 10, "charset": "digits", "box": 6.0, "gap": 1.0, "required": False},
    "handwriting": {"w": 90.0, "h": 12.0, "name": "Handwriting", "lines": 1, "engine": "gemini", "hint": "", "charset": "text"},
    "signature": {"w": 60.0, "h": 18.0, "name": "Signature", "caption": "Signature", "capture": False},
    "photo": {"w": 30.0, "h": 38.0, "name": "Photo", "caption": "Affix recent passport-size photograph",
              "capture": False},
}
ELEMENT_TYPES = tuple(ELEMENT_DEFAULTS)

MCQ_TYPES = ("mcq", "truefalse", "integer")
BUBBLE_TYPES = MCQ_TYPES + ("matrix", "numeric", "id", "alpha", "date", "choice")
ZONE_TYPES = ("barcode", "qr", "icr", "handwriting")
DECORATIVE_TYPES = ("box", "line")
ROLES = ("question", "identity", "set", "info")
SYMBOLOGIES = ("code128", "code39", "ean13")
CHARSETS = ("digits", "letters", "alnum")
ENGINES = ("gemini", "local")
TEXT_KINDS = ("text", "name", "digits", "mobile", "email", "alnum")  # offline handwriting (fields.LOCAL_TEXT_CHARSETS)
CHECKED_KINDS = ("email", "mobile")  # a value of these kinds may be checked against its form (fields.CHECKED_KINDS)
DATE_TOKEN = re.compile(r"D+|M+|Y+")
_HEX = re.compile(r"^#?[0-9A-Fa-f]{6}$")


class DesignError(ValueError):
    """A user-correctable problem in a design document."""


# ---------------------------------------------------------------------------
# Small validators
# ---------------------------------------------------------------------------


def _where(el: Optional[Dict[str, Any]]) -> str:
    if not el:
        return ""
    return f"Element '{el.get('id')}' ({el.get('type')}): "


def _num(value: Any, what: str, el=None, lo: Optional[float] = None, hi: Optional[float] = None) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise DesignError(f"{_where(el)}{what} must be a number") from None
    if not math.isfinite(number):
        raise DesignError(f"{_where(el)}{what} must be a finite number")
    if lo is not None and number < lo:
        raise DesignError(f"{_where(el)}{what} must be at least {lo:g}")
    if hi is not None and number > hi:
        raise DesignError(f"{_where(el)}{what} must be at most {hi:g}")
    return number


def _int(value: Any, what: str, el=None, lo: Optional[int] = None, hi: Optional[int] = None) -> int:
    number = _num(value, what, el)
    if int(number) != number:
        raise DesignError(f"{_where(el)}{what} must be a whole number")
    number = int(number)
    if lo is not None and number < lo:
        raise DesignError(f"{_where(el)}{what} must be at least {lo}")
    if hi is not None and number > hi:
        raise DesignError(f"{_where(el)}{what} must be at most {hi}")
    return number


def _color(value: Any, what: str, el=None, allow_none: bool = True) -> Optional[str]:
    if value is None or value == "":
        if allow_none:
            return None
        raise DesignError(f"{_where(el)}{what} is required")
    text = str(value).strip()
    if not _HEX.match(text):
        raise DesignError(f"{_where(el)}{what} must be a colour like #1F2937")
    return "#" + text.lstrip("#").upper()


def _str_list(value: Any, what: str, el=None, min_len: int = 1) -> List[str]:
    if not isinstance(value, (list, tuple)):
        raise DesignError(f"{_where(el)}{what} must be a list")
    items = [str(item).strip() for item in value]
    if len(items) < min_len:
        raise DesignError(f"{_where(el)}{what} needs at least {min_len} item(s)")
    if any(not item for item in items):
        raise DesignError(f"{_where(el)}{what} contains an empty entry")
    if len(set(items)) != len(items):
        raise DesignError(f"{_where(el)}{what} contains duplicates")
    return items


def _bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


# ---------------------------------------------------------------------------
# Page geometry
# ---------------------------------------------------------------------------


def page_size(design: Dict[str, Any]) -> Tuple[float, float]:
    """Physical page (width, height) in mm, orientation applied."""
    page = design.get("page") or {}
    size = page.get("size", "A4")
    if size in PAGE_SIZES:
        width, height = PAGE_SIZES[size]
    else:
        width, height = float(page.get("width", 210.0)), float(page.get("height", 297.0))
        width, height = min(width, height), max(width, height)
    if page.get("orientation") == "landscape":
        width, height = max(width, height), min(width, height)
    else:
        width, height = min(width, height), max(width, height)
    return float(width), float(height)


def marker_centres(design: Dict[str, Any]) -> List[Tuple[float, float]]:
    """Centres (mm) of the 4 corner markers: TL, TR, BR, BL."""
    width, height = page_size(design)
    markers = design.get("markers") or DEFAULT_MARKERS
    off = float(markers.get("inset", 6.0)) + float(markers.get("size", 9.0)) / 2.0
    return [(off, off), (width - off, off), (width - off, height - off), (off, height - off)]


def marker_frame(design: Dict[str, Any]) -> Tuple[float, float, float, float]:
    """(x0, y0, x1, y1) in mm of the rectangle between the 4 marker centres.

    This rectangle is the OMR template coordinate frame: the engine warps the
    four matched marker centres onto the corners of the aligned image.
    """
    centres = marker_centres(design)
    return centres[0][0], centres[0][1], centres[2][0], centres[2][1]


def marker_clear_zones(design: Dict[str, Any]) -> List[Tuple[float, float, float, float]]:
    """Square keep-out rectangles (x, y, w, h) around each marker (marker + 3 mm)."""
    width, height = page_size(design)
    markers = design.get("markers") or DEFAULT_MARKERS
    size = float(markers.get("size", 9.0))
    inset = float(markers.get("inset", 6.0))
    lo = inset - MARKER_CLEARANCE
    span = size + 2 * MARKER_CLEARANCE
    return [
        (lo, lo, span, span),
        (width - inset - size - MARKER_CLEARANCE, lo, span, span),
        (width - inset - size - MARKER_CLEARANCE, height - inset - size - MARKER_CLEARANCE, span, span),
        (lo, height - inset - size - MARKER_CLEARANCE, span, span),
    ]


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------


def _normalize_source(raw: Any, el: Dict[str, Any]) -> Dict[str, Any]:
    if raw is None:
        raw = {"type": "serial"}
    if isinstance(raw, str):
        raw = {"type": "column", "column": raw}
    if not isinstance(raw, dict):
        raise DesignError(f"{_where(el)}source must be an object")
    kind = str(raw.get("type") or "column")
    if kind not in SOURCE_DEFAULTS:
        raise DesignError(f"{_where(el)}source type must be column, serial or static")
    source = {**SOURCE_DEFAULTS[kind], **raw, "type": kind}
    if kind == "column":
        source["column"] = str(source.get("column") or "").strip()
    elif kind == "serial":
        source["prefix"] = str(source.get("prefix") or "")
        source["start"] = _int(source.get("start", 1), "serial start", el, lo=0)
        source["digits"] = _int(source.get("digits", 6), "serial digits", el, lo=1, hi=30)
        source["step"] = _int(source.get("step", 1), "serial step", el, lo=1)
    else:
        source["value"] = str(source.get("value") or "")
    return source


def _normalize_prefill(raw: Any, el: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if raw in (None, False, "", {}):
        return None
    if isinstance(raw, str):
        raw = {"column": raw}
    if not isinstance(raw, dict):
        raise DesignError(f"{_where(el)}prefill must be an object like {{\"column\": \"Roll\"}}")
    column = str(raw.get("column") or "").strip()
    if not column:
        return None
    align = str(raw.get("align") or "left")
    if align not in ("left", "right", "pad"):
        raise DesignError(f"{_where(el)}prefill align must be left, right or pad")
    return {"column": column, "align": align}


def date_columns(fmt: str, el: Optional[Dict[str, Any]] = None) -> Tuple[List[List[str]], List[Tuple[str, int, int]]]:
    """Per-column value lists and segments [(token, first_col, length)] for a date format."""
    fmt = str(fmt or "").upper().strip()
    tokens = DATE_TOKEN.findall(fmt)
    if not tokens or "".join(tokens) != fmt:
        raise DesignError(f"{_where(el)}date format '{fmt}' may only use D, M and Y (e.g. DDMMYYYY)")
    values: List[List[str]] = []
    segments: List[Tuple[str, int, int]] = []
    seen = set()
    for token in tokens:
        kind = token[0]
        if kind in seen:
            raise DesignError(f"{_where(el)}date format '{fmt}' repeats '{kind}'")
        seen.add(kind)
        if kind in "DM" and len(token) != 2:
            raise DesignError(f"{_where(el)}date format needs DD and MM (two digits each)")
        if kind == "Y" and len(token) not in (2, 4):
            raise DesignError(f"{_where(el)}date format needs YY or YYYY")
        segments.append((token, len(values), len(token)))
        if kind == "D":
            values += [["0", "1", "2", "3"], list(DIGITS)]
        elif kind == "M":
            values += [["0", "1"], list(DIGITS)]
        elif len(token) == 4:
            values += [["1", "2"], list(DIGITS), list(DIGITS), list(DIGITS)]
        else:
            values += [list(DIGITS), list(DIGITS)]
    return values, segments


def normalize_element(raw: Dict[str, Any], index: int = 0) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise DesignError(f"Element #{index + 1} must be an object")
    kind = str(raw.get("type") or "").strip()
    if kind not in ELEMENT_DEFAULTS:
        raise DesignError(f"Element #{index + 1}: unknown type '{kind}'")
    el = copy.deepcopy(ELEMENT_DEFAULTS[kind])
    el.update(copy.deepcopy(raw))
    el["type"] = kind
    el["id"] = str(raw.get("id") or f"e{index + 1}").strip() or f"e{index + 1}"
    el["x"] = _num(el.get("x", 0), "x", el, lo=-1000, hi=2000)
    el["y"] = _num(el.get("y", 0), "y", el, lo=-1000, hi=2000)
    el["title"] = str(el.get("title") or "")
    if "name" in el:
        el["name"] = "" if el["name"] is None else str(el["name"]).strip()
    for key in ("w", "h"):
        if key in el:
            el[key] = _num(el[key], key, el, lo=0.5, hi=2000)
    if "frame" in el:
        el["frame"] = _bool(el["frame"])
    if "required" in el:
        el["required"] = _bool(el["required"])
    # Kept in place by the editor; stored only when set.
    if el.get("locked"):
        el["locked"] = True
    else:
        el.pop("locked", None)
    if "role" in el:
        if el["role"] not in ROLES:
            raise DesignError(f"{_where(el)}role must be one of {', '.join(ROLES)}")
    for key in ("bubble", "pitch", "row"):
        if key in el:
            el[key] = _num(el[key], key, el, lo=1.0, hi=40.0)

    if kind == "text":
        el["text"] = str(el.get("text") or "")
        el["fontSize"] = _num(el["fontSize"], "fontSize", el, lo=2, hi=120)
        el["bold"], el["italic"] = _bool(el["bold"]), _bool(el["italic"])
        if el["align"] not in ("left", "center", "right"):
            raise DesignError(f"{_where(el)}align must be left, center or right")
        if el["valign"] not in ("top", "middle", "bottom"):
            raise DesignError(f"{_where(el)}valign must be top, middle or bottom")
        el["color"] = _color(el.get("color"), "color", el)
    elif kind == "image":
        el["asset"] = str(el.get("asset") or "")
    elif kind == "line":
        el["x2"] = _num(el["x2"] if el.get("x2") is not None else el["x"] + 60.0, "x2", el)
        el["y2"] = _num(el["y2"] if el.get("y2") is not None else el["y"], "y2", el)
        el["width"] = _num(el["width"], "width", el, lo=0.05, hi=10)
        el["color"] = _color(el.get("color"), "color", el)
        el["dash"] = _bool(el["dash"])
    elif kind == "box":
        el["radius"] = _num(el["radius"], "radius", el, lo=0, hi=100)
        el["fill"] = _color(el.get("fill"), "fill", el)
        el["color"] = _color(el.get("color"), "color", el)
        el["strokeWidth"] = _num(el["strokeWidth"], "strokeWidth", el, lo=0, hi=10)
        el["dash"] = _bool(el["dash"])
    elif kind == "instructions":
        el["text"] = str(el.get("text") or "")
        el["fontSize"] = _num(el["fontSize"], "fontSize", el, lo=2, hi=60)
        el["color"] = _color(el.get("color"), "color", el)
        el["fill"] = _color(el.get("fill"), "fill", el)
        el["bullets"] = _bool(el.get("bullets", True))
        el["markingGuide"] = _bool(el.get("markingGuide", False))
    elif kind in MCQ_TYPES:
        el["questions"] = _int(el["questions"], "questions", el, lo=1, hi=2000)
        el["start"] = _int(el["start"], "start", el, lo=0, hi=100000)
        el["options"] = _str_list(el["options"], "options", el)
        el["columns"] = _int(el["columns"], "columns", el, lo=1, hi=40)
        if el.get("rowsPerBlock") not in (None, "", 0):
            el["rowsPerBlock"] = _int(el["rowsPerBlock"], "rowsPerBlock", el, lo=1, hi=2000)
        else:
            el["rowsPerBlock"] = None
        el["blockGap"] = _num(el["blockGap"], "blockGap", el, lo=0, hi=200)
        el["labelWidth"] = _num(el.get("labelWidth") or 0, "labelWidth", el, lo=0, hi=400)
        for key in ("numbering", "header", "multi", "zebra"):
            el[key] = _bool(el[key])
        el["prefix"] = str(el.get("prefix") if el.get("prefix") is not None else "Q")
        if el.get("optionHeaders"):
            headers = [str(item) for item in el["optionHeaders"]]
            if len(headers) != len(el["options"]):
                raise DesignError(f"{_where(el)}optionHeaders needs one entry per option")
            el["optionHeaders"] = headers
        else:
            el["optionHeaders"] = None
        if el.get("rowLabels"):
            el["rowLabels"] = [str(item) for item in el["rowLabels"]]
        else:
            el["rowLabels"] = None
    elif kind == "matrix":
        el["questions"] = _int(el["questions"], "questions", el, lo=1, hi=200)
        el["start"] = _int(el["start"], "start", el, lo=0, hi=100000)
        el["rows"] = _str_list(el["rows"], "rows", el)
        el["cols"] = _str_list(el["cols"], "cols", el)
        el["columns"] = _int(el["columns"], "columns", el, lo=1, hi=40)
        el["blockGap"] = _num(el["blockGap"], "blockGap", el, lo=0, hi=200)
        el["prefix"] = str(el.get("prefix") if el.get("prefix") is not None else "Q")
    elif kind == "numeric":
        el["questions"] = _int(el["questions"], "questions", el, lo=1, hi=200)
        el["start"] = _int(el["start"], "start", el, lo=0, hi=100000)
        el["prefix"] = str(el.get("prefix") if el.get("prefix") is not None else "Q")
        el["sign"] = _bool(el["sign"])
        el["before"] = _int(el["before"], "before", el, lo=0, hi=12)
        el["after"] = _int(el["after"], "after", el, lo=0, hi=12)
        if el["before"] + el["after"] < 1:
            raise DesignError(f"{_where(el)}needs at least one digit column")
        el["writeIn"] = _bool(el["writeIn"])
        el["columns"] = _int(el["columns"], "columns", el, lo=1, hi=40) if el.get("columns") else el["questions"]
        el["blockGap"] = _num(el["blockGap"], "blockGap", el, lo=0, hi=200)
    elif kind in ("id", "alpha", "date"):
        if kind == "id":
            el["digits"] = _int(el["digits"], "digits", el, lo=1, hi=40)
        elif kind == "alpha":
            el["letters"] = _int(el["letters"], "letters", el, lo=1, hi=60)
        else:
            el["format"] = str(el.get("format") or "DDMMYYYY").upper()
            date_columns(el["format"], el)
            el["separator"] = str(el.get("separator") or "")
            if "." in el["separator"]:
                el["separator"] = el["separator"].replace(".", "")
        el["writeIn"] = _bool(el["writeIn"])
        el["prefill"] = _normalize_prefill(el.get("prefill"), el)
    elif kind == "choice":
        el["options"] = _str_list(el["options"], "options", el)
        if el["orientation"] not in ("horizontal", "vertical"):
            raise DesignError(f"{_where(el)}orientation must be horizontal or vertical")
        if el["labels"] not in ("auto", "inside", "beside", "none"):
            raise DesignError(f"{_where(el)}labels must be auto, inside, beside or none")
        el["prefill"] = _normalize_prefill(el.get("prefill"), el)
    elif kind == "barcode":
        el["symbology"] = str(el.get("symbology") or "code128").lower()
        if el["symbology"] not in SYMBOLOGIES:
            raise DesignError(f"{_where(el)}symbology must be one of {', '.join(SYMBOLOGIES)}")
        el["source"] = _normalize_source(el.get("source"), el)
        el["humanReadable"] = _bool(el["humanReadable"])
        el["quiet"] = _num(el["quiet"], "quiet", el, lo=0, hi=50)
    elif kind == "qr":
        el["size"] = _num(el["size"], "size", el, lo=5, hi=200)
        el["source"] = _normalize_source(el.get("source"), el)
        el["quiet"] = _num(el["quiet"], "quiet", el, lo=0, hi=50)
        el["level"] = str(el.get("level") or "M").upper()
        if el["level"] not in ("L", "M", "Q", "H"):
            raise DesignError(f"{_where(el)}QR level must be L, M, Q or H")
    elif kind == "icr":
        el["boxes"] = _int(el["boxes"], "boxes", el, lo=1, hi=80)
        if el["charset"] not in CHARSETS:
            raise DesignError(f"{_where(el)}charset must be one of {', '.join(CHARSETS)}")
        el["box"] = _num(el["box"], "box", el, lo=2, hi=40)
        el["gap"] = _num(el["gap"], "gap", el, lo=0, hi=40)
    elif kind == "handwriting":
        el["lines"] = _int(el["lines"], "lines", el, lo=0, hi=40)
        if el["engine"] not in ENGINES:
            raise DesignError(f"{_where(el)}engine must be gemini or local")
        el["hint"] = str(el.get("hint") or "")[:200]
        el["charset"] = str(el.get("charset") or "text")
        if el["charset"] not in TEXT_KINDS:
            raise DesignError(f"{_where(el)}text kind must be one of {', '.join(TEXT_KINDS)}")
        # Flag a value not in its kind's form (an e-mail address, a mobile number); stored only when on.
        if _bool(el.get("check")) and el["charset"] in CHECKED_KINDS:
            el["check"] = True
        else:
            el.pop("check", None)
    elif kind in ("signature", "photo"):
        el["caption"] = str(el.get("caption") or "")
        el["capture"] = _bool(el["capture"])
    return el


def normalize_design(design: Dict[str, Any]) -> Dict[str, Any]:
    """Return a deep-copied design with every default filled in.

    Raises ``DesignError`` for structural problems (unknown element type,
    non-numeric sizes, duplicate element ids, ...).
    """
    if not isinstance(design, dict):
        raise DesignError("The design must be an object")
    result: Dict[str, Any] = {"version": DESIGN_VERSION}
    page = {**DEFAULT_PAGE, **(design.get("page") or {})}
    size = str(page.get("size") or "A4")
    if size not in PAGE_SIZES and size != "custom":
        raise DesignError(f"Page size must be one of {', '.join(PAGE_SIZES)} or custom")
    page["size"] = size
    if page.get("orientation") not in ("portrait", "landscape"):
        raise DesignError("Page orientation must be portrait or landscape")
    page["width"] = _num(page.get("width", 210), "page width", lo=50, hi=1200)
    page["height"] = _num(page.get("height", 297), "page height", lo=50, hi=1200)
    page["margin"] = _num(page.get("margin", 6), "page margin", lo=0, hi=50)
    if size in PAGE_SIZES:
        base_w, base_h = PAGE_SIZES[size]
        page["width"], page["height"] = base_w, base_h
    result["page"] = page
    width, height = page_size(result)
    page["width"], page["height"] = (min(width, height), max(width, height))

    markers = {**DEFAULT_MARKERS, **(design.get("markers") or {})}
    markers["size"] = _num(markers.get("size"), "marker size", lo=4, hi=30)
    markers["inset"] = _num(markers.get("inset"), "marker inset", lo=0, hi=60)
    if 2 * (markers["inset"] + markers["size"]) + 40 > min(width, height):
        raise DesignError("Markers are too large for this page")
    result["markers"] = markers

    theme = {**DEFAULT_THEME, **(design.get("theme") or {})}
    theme["ink"] = _color(theme.get("ink"), "theme ink", allow_none=False)
    theme["accent"] = _color(theme.get("accent"), "theme accent", allow_none=False)
    if theme.get("bubbleLabels") not in ("inside", "none"):
        raise DesignError("theme.bubbleLabels must be 'inside' or 'none'")
    if theme.get("font") not in FONTS:
        theme["font"] = "Helvetica"
    result["theme"] = theme

    for key in ("name", "description", "dataColumns"):
        if key in design:
            result[key] = copy.deepcopy(design[key])

    raw_elements = design.get("elements") or []
    if not isinstance(raw_elements, list):
        raise DesignError("'elements' must be a list")
    elements = [normalize_element(item, index) for index, item in enumerate(raw_elements)]
    ids = [el["id"] for el in elements]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise DesignError(f"Duplicate element ids: {', '.join(duplicates)}")
    result["elements"] = elements
    return result


def schema() -> Dict[str, Any]:
    """Every default and enum of the design document (for UIs; JSON-serialisable)."""
    return copy.deepcopy({
        "version": DESIGN_VERSION,
        "pageSizes": {name: list(size) for name, size in PAGE_SIZES.items()},
        "page": DEFAULT_PAGE,
        "markers": DEFAULT_MARKERS,
        "theme": DEFAULT_THEME,
        "elements": ELEMENT_DEFAULTS,
        "common": {"id": "auto e<n>", "type": None, "x": 0.0, "y": 0.0, "title": ""},
        "sources": SOURCE_DEFAULTS,
        "enums": {
            "type": list(ELEMENT_TYPES),
            "orientation": ["portrait", "landscape"],
            "bubbleLabels": ["inside", "none"],
            "font": list(FONTS),
            "role": list(ROLES),
            "symbology": list(SYMBOLOGIES),
            "charset": list(CHARSETS),
            "textKind": list(TEXT_KINDS),
            "engine": list(ENGINES),
            "align": ["left", "center", "right"],
            "valign": ["top", "middle", "bottom"],
            "choiceLabels": ["auto", "inside", "beside", "none"],
            "prefillAlign": ["left", "right", "pad"],
            "qrLevel": ["L", "M", "Q", "H"],
        },
        "markerClearance": MARKER_CLEARANCE,
        "markerMinSize": MIN_MARKER_SIZE,
        "frameInset": FRAME_INSET,
    })


# ---------------------------------------------------------------------------
# Bounds
# ---------------------------------------------------------------------------


def element_bounds(el: Dict[str, Any], design: Optional[Dict[str, Any]] = None) -> Tuple[float, float, float, float]:
    """Bounding box (x, y, w, h) in mm of everything an element prints.

    Includes the title band, frame, write-in boxes, labels and quiet zones.
    ``el`` may be raw (defaults are applied).
    """
    from src.design.layout import layout_element

    theme = (design or {}).get("theme") or DEFAULT_THEME
    return layout_element(normalize_element(el), {**DEFAULT_THEME, **theme}).bounds


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------


def _intersect(a: Sequence[float], b: Sequence[float], eps: float = 0.05) -> bool:
    return (
        a[0] + eps < b[0] + b[2]
        and b[0] + eps < a[0] + a[2]
        and a[1] + eps < b[1] + b[3]
        and b[1] + eps < a[1] + a[3]
    )


def _inside(inner: Sequence[float], outer: Sequence[float], eps: float = 0.01) -> bool:
    return (
        inner[0] >= outer[0] - eps
        and inner[1] >= outer[1] - eps
        and inner[0] + inner[2] <= outer[0] + outer[2] + eps
        and inner[1] + inner[3] <= outer[1] + outer[3] + eps
    )


_TYPE_LABELS = {
    "mcq": "the multiple-choice block", "truefalse": "the true/false block", "integer": "the integer block",
    "matrix": "the matrix block", "numeric": "the numeric answer", "id": "the roll number grid",
    "alpha": "the name grid", "date": "the date grid", "choice": "the choice field", "barcode": "the barcode",
    "qr": "the QR code", "icr": "the ICR boxes", "handwriting": "the handwriting box", "signature": "the signature box",
    "photo": "the photo box", "text": "a text element", "instructions": "the instructions", "image": "the logo/image",
    "line": "a line", "box": "a box",
}


def _friendly(el: Dict[str, Any]) -> str:
    """How lint names an element: its heading or name, else its kind (never a bare id)."""
    title = str(el.get("title") or "").strip()
    if title:
        return f"'{title.title() if title.isupper() else title}'"
    name = str(el.get("name") or "").strip()
    if name and el.get("type") not in ("text", "line", "box"):
        return f"'{name}'"
    if el.get("type") == "text" and str(el.get("text") or "").strip():
        snippet = str(el["text"]).strip().splitlines()[0][:24]
        return f"the text '{snippet}'"
    return _TYPE_LABELS.get(str(el.get("type")), "another element")


def _issue(level: str, element: Optional[str], message: str, code: Optional[str] = None) -> Dict[str, Any]:
    issue = {"level": level, "element": element, "message": message}
    if code:
        issue["code"] = code
    return issue


def lint(design: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Layout problems as ``[{"level": "error"|"warning", "element": id, "message"}]``.

    Never raises: a structurally invalid design yields a single error.
    """
    from src.design.layout import layout_design
    from src.design import symbols

    try:
        normalized = normalize_design(design)
    except DesignError as exc:
        return [_issue("error", None, str(exc))]
    try:
        layout = layout_design(normalized)
    except DesignError as exc:
        return [_issue("error", None, str(exc))]

    issues: List[Dict[str, Any]] = []
    width, height = page_size(normalized)
    margin = float(normalized["page"]["margin"])
    page_rect = (0.0, 0.0, width, height)
    printable = (margin, margin, width - 2 * margin, height - 2 * margin)
    fx0, fy0, fx1, fy1 = marker_frame(normalized)
    frame_rect = (fx0 + FRAME_INSET, fy0 + FRAME_INSET, fx1 - fx0 - 2 * FRAME_INSET, fy1 - fy0 - 2 * FRAME_INSET)
    inset = float(normalized["markers"]["inset"])
    outer_rect = (inset, inset, width - 2 * inset, height - 2 * inset)
    clear_zones = marker_clear_zones(normalized)
    items = layout["elements"]

    for item in items:
        el = item.element
        eid = el["id"]
        bounds = item.bounds
        if bounds[2] <= 0.05 or bounds[3] <= 0.05:
            issues.append(_issue("error", eid, "Element has no size"))
            continue
        on_page = _inside(bounds, page_rect)
        if not on_page:
            issues.append(_issue("error", eid, "Element extends beyond the page edge"))
        elif not _inside(bounds, printable):
            issues.append(_issue("warning", eid, f"Element is outside the {margin:g} mm printable margin"))
        for zone in clear_zones:
            if _intersect(bounds, zone):
                issues.append(_issue("error", eid, "Element is too close to a corner marker (keep 3 mm clear)"))
                break
        # Everything the scanner reads must sit inside the marker frame.
        reads_outside = False
        for rect in item.read_rects():
            if not _inside(rect, frame_rect):
                reads_outside = True
                issues.append(_issue(
                    "error", eid,
                    "Bubbles and code/zone areas must lie inside the rectangle between the four markers",
                ))
                break
        # The designer keeps an element the scanner reads (heading included) inside
        # the frame, and anything else inside the markers' outer edges.
        if on_page and not reads_outside and not _inside(bounds, frame_rect if item.reads else outer_rect):
            issues.append(_issue("warning", eid, "Element is outside the area enclosed by the corner markers"))

        kind = el["type"]
        if kind in BUBBLE_TYPES:
            d = float(el["bubble"])
            if d < 2.5:
                issues.append(_issue("error", eid, f"Bubbles of {d:g} mm are too small to read (minimum 2.5 mm)"))
            elif d < 3.5:
                issues.append(_issue("warning", eid, f"Bubbles of {d:g} mm are small; 4-5 mm is easier to fill"))
            # Round-trip tests read sheets exactly with 0.95 mm between bubbles,
            # so only gaps under 0.9 mm warn (under 0.6 mm is an error).
            for label, spacing in item.spacings():
                gap = spacing - d
                if gap < 0.6:
                    issues.append(_issue("error", eid, f"{label} of {spacing:g} mm leaves bubbles touching (needs at least bubble + 1 mm = {d + 1:g} mm)"))
                elif gap < 0.9 - 1e-6:
                    issues.append(_issue("warning", eid, f"{label} of {spacing:g} mm is tight; use at least bubble + 1 mm = {d + 1:g} mm"))
        if kind in ("text", "instructions"):
            size = float(el["fontSize"])
            if size < 6:
                issues.append(_issue("warning", eid, f"Font size {size:g} pt is below 6 pt and may not print legibly"))
        if kind == "barcode":
            issues.extend(_lint_barcode(el, symbols))
        if kind == "qr":
            issues.extend(_lint_qr(el, symbols))
        for column in item.columns:
            if "." in column:
                issues.append(_issue("error", eid, f"Output name '{column}' must not contain '.'"))
            if not column.strip():
                issues.append(_issue("error", eid, "Output name is empty"))
            elif len(column) > 64:
                issues.append(_issue("error", eid, f"Output name '{column[:20]}...' is too long"))

    # Overlaps.
    for i in range(len(items)):
        a = items[i]
        if a.element["type"] in DECORATIVE_TYPES:
            continue
        for j in range(i + 1, len(items)):
            b = items[j]
            if b.element["type"] in DECORATIVE_TYPES:
                continue
            if not _intersect(a.bounds, b.bounds):
                continue
            reads = a.reads or b.reads
            level = "error" if reads else "warning"
            issues.append(_issue(
                level, b.element["id"],
                f"Overlaps {_friendly(a.element)}" + (" (this would disturb reading)" if reads else ""),
            ))

    # Duplicate output columns.
    owner: Dict[str, str] = {}
    labels = {item.element["id"]: _friendly(item.element) for item in items}
    for item in items:
        for column in item.columns:
            if column in owner and owner[column] != item.element["id"]:
                issues.append(_issue("error", item.element["id"], f"Output column '{column}' is also used by {labels.get(owner[column], owner[column])}"))
            elif column in owner:
                issues.append(_issue("error", item.element["id"], f"Output column '{column}' is used twice"))
            else:
                owner[column] = item.element["id"]

    # Written when the engine read template.json with the platform encoding (on
    # Windows some non-Latin characters stopped the loading and non-ASCII bubble
    # labels came back garbled). The engine now reads UTF-8; these warnings stay
    # until non-Latin labels are checked end to end (outputs, Excel, Access).
    for item in items:
        el = item.element
        texts = [str(value) for key, value in el.items() if isinstance(value, str) and key not in ("id", "type")]
        texts += [str(v) for key in ("options", "rows", "cols", "rowLabels", "optionHeaders") for v in (el.get(key) or [])]
        if any(_engine_unsafe(text) for text in texts):
            issues.append(_issue("warning", el["id"], "Contains characters the OMR engine cannot load on Windows yet "
                                 "(it reads template.json with the system code page); printing works"))
        for field in item.fields:
            if field["join"] is None and any(not column.isascii() for column in field["columns"]):
                issues.append(_issue("warning", el["id"], "Use plain Latin letters/digits in bubble output names; "
                                     "non-ASCII names are read back garbled by the current engine on Windows"))
                break

    questions = sum(item.question_count for item in items)
    if questions > 250:
        issues.append(_issue("warning", None, f"{questions} questions on one page; more than ~250 gets crowded and error-prone"))
    if not any(item.reads for item in items):
        issues.append(_issue("warning", None, "The sheet has nothing to read yet (add bubbles, a barcode or a zone)"))
    markers = normalized["markers"]
    if markers["size"] < MIN_MARKER_SIZE:
        issues.append(_issue("error", None, f"Corner markers must be at least {MIN_MARKER_SIZE:g} mm "
                             f"(now {markers['size']:g} mm); smaller ones are hard to find on scans", code="marker_size"))
    if markers["inset"] < 4:
        issues.append(_issue("warning", None, "Markers closer than 4 mm to the edge may be cut off by printers"))
    # Reading looks for each marker in the top fifth or bottom 30% of the scan (src/engine/steps.py
    # corner_regions); a marker reaching past a fifth of the page height is not found. A warning, not
    # an error: the owner's rule is no limits that hinder the user (inspection D5, 24 Oct 2026).
    _page_w, page_h = page_size(normalized)
    reach = markers["inset"] + markers["size"]
    limit = 0.2 * page_h - 1.0
    if reach > limit:
        issues.append(_issue("warning", None, f"Corner markers reach {reach:g} mm from the page edge; CRATOR looks for them "
                             f"within {limit:.0f} mm of the top and bottom on this paper, so scans may not be read. "
                             "Lower the marker Inset", code="marker_reach"))

    issues.sort(key=lambda entry: (0 if entry["level"] == "error" else 1))
    return issues


_CP1252_UNDEFINED = {0x81, 0x8D, 0x8F, 0x90, 0x9D}


def _engine_unsafe(text: str) -> bool:
    """True when UTF-8 bytes of ``text`` cannot be decoded as cp1252 (engine loader crash)."""
    if text.isascii():
        return False
    return any(byte in _CP1252_UNDEFINED for byte in text.encode("utf-8"))


def _sample_value(el: Dict[str, Any]) -> str:
    if el.get("sample"):
        return str(el["sample"])
    source = el["source"]
    if source["type"] == "static":
        return source["value"]
    if source["type"] == "serial":
        return f"{source['prefix']}{str(source['start']).zfill(source['digits'])}"
    if el.get("type") == "barcode" and el.get("symbology") == "ean13":
        return "590123412345"
    return "00000000"


def _lint_barcode(el: Dict[str, Any], symbols) -> List[Dict[str, Any]]:
    issues = []
    eid = el["id"]
    if el["quiet"] < 3.0:
        issues.append(_issue("warning", eid, f"Quiet zone of {el['quiet']:g} mm is below the 3 mm minimum on each side"))
    bar_height = symbols.barcode_bar_height(el)
    if bar_height < 4:
        issues.append(_issue("error", eid, f"Bars are only {bar_height:.1f} mm tall; make the barcode taller"))
    elif bar_height < 7:
        issues.append(_issue("warning", eid, f"Bars are {bar_height:.1f} mm tall; 7 mm or more scans more reliably"))
    sample = _sample_value(el)
    problem = symbols.validate_value(el["symbology"], sample) if (el["source"]["type"] != "column" or el.get("sample")) else None
    if problem:
        issues.append(_issue("error", eid, problem))
        return issues
    try:
        modules = symbols.barcode_modules(el["symbology"], sample)
    except ValueError:
        return issues
    module = symbols.fit_module(el["symbology"], modules, el["w"], el["quiet"])
    if module < symbols.MIN_MODULE:
        issues.append(_issue("error", eid, f"Barcode is too narrow for '{sample}' ({module:.2f} mm bars; needs >= {symbols.MIN_MODULE} mm). Make it wider or shorten the data."))
    elif module < symbols.RECOMMENDED_MODULE.get(el["symbology"], 0.30) - 1e-9:
        issues.append(_issue("warning", eid, f"Thin bars ({module:.2f} mm) for '{sample}'; make the barcode wider "
                             f"(>= {symbols.RECOMMENDED_MODULE.get(el['symbology'], 0.30):.2f} mm bars scan reliably at 200 dpi)"))
    return issues


def _lint_qr(el: Dict[str, Any], symbols) -> List[Dict[str, Any]]:
    issues = []
    eid = el["id"]
    sample = _sample_value(el)
    try:
        count = symbols.qr_module_count(sample, el["level"])
    except Exception:
        return [_issue("error", eid, "QR data is too long")]
    module = el["size"] / count
    if module < 0.35:
        issues.append(_issue("warning", eid, f"QR modules are {module:.2f} mm; make the code larger for reliable scans"))
    if el["quiet"] < 4 * module - 1e-6:
        issues.append(_issue("warning", eid, f"QR quiet zone should be at least 4 modules ({4 * module:.1f} mm)"))
    return issues
