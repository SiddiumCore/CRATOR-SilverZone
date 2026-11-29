"""Generic template model: high-level fields/zones <-> OMR engine blocks.

A CRATOR template.json keeps the keys the proven OMR core reads
(``pageDimensions``, ``bubbleDimensions``, ``fieldBlocks``, ``preProcessors``,
...) and adds a ``crator`` object that is the editor's source of truth::

    "crator": {
      "schema": 2,
      "id": "class-test-50", "name": "Class test (50 Q)", "description": "",
      "source": "designer" | "drawer" | "legacy",
      "validation": "standard" | "legacy",
      "fields": [ <bubble field>, ... ],
      "zones":  [ <zone>, ... ],
      "groups": [ {"column": "Roll", "labels": ["r1", "r2"]} ],   # legacy only
      "columns": [ optional explicit output column order ],
      "review": {"lowConfidenceMargin": 8.0,
                 "lightMarks": "sensitive",      # optional: "sensitive" | "very-sensitive" (absent = standard)
                 "secondMark": "strong"},        # optional: "ignore" | "strong" | "always" (absent = decide)
      "reference": "reference.jpg",
      "referenceFull": {"file": "reference_full.jpg", "rect": [x, y, w, h]},  # optional
      "design": { designer document, designer templates only }
    }

``referenceFull`` (drawn templates): the whole scan in page coordinates around
the marker frame, one image px per page px; ``rect`` is the page-px rectangle
the image covers (it reaches outside the frame, so zones printed beyond the
markers can be shown and drawn).

Bubble field (one rectangular grid of bubbles)::

    {"id": "f1", "kind": "mcq", "name": "Questions 1-10",
     "origin": [x, y], "bubble": [w, h], "rows": 10, "cols": 4,
     "rowGap": 57, "colGap": 48,          # centre-to-centre distances
     "axis": "rows",                      # each ROW is one field (options across)
     "values": ["A", "B", "C", "D"],      # or one list per field (date grids)
     "labels": {"prefix": "Q", "start": 1, "step": 1, "pad": 0} | ["F001", ...],
     "multi": false, "role": "question", "required": false,
     "join": null | {"column": "Roll", "trim": true, "blank": "?", "multi": "*",
                     "literals": {"2": "."}},
     "pattern": null,
     "flagUnclear": false,                # optional: read, but an unclear, light or double mark
                                          # does not send the sheet to review (blank-required,
                                          # incomplete and format checks still apply)
     "locked": true}                      # optional: the editor keeps it in place

Zone (a rectangle read by a non-bubble reader)::

    {"id": "z1", "kind": "barcode" | "qr" | "icr" | "handwriting" | "image",
     "name": "barcode_1", "rect": [x, y, w, h], "required": false,
     "locked": true,                      # optional: the editor keeps it in place
     # icr, handwriting: "flagUnclear": false   (optional: read, but do not flag unclear text)
     # icr:          "boxes": 10, "charset": "digits" | "letters" | "alnum"
     #               "format": "full" | "date-dmy" | "date-mdy" | "date-ymd" | "class"
     #               (optional; absent = any value. "full": every box must be filled,
     #               e.g. a mobile number. date-*: a calendar date in that order,
     #               digits in 8 boxes (4-digit year) or 6 (2-digit year), otherwise
     #               not checked. "class": one box read as a whole, 1-12 written as
     #               4, 04, 4th, IV or 4A -> "4"; see src/generic/icr.py)
     #               "same": true   (optional: the value is the same on every sheet of
     #               a batch, e.g. the exam date; a sheet that reads the batch's
     #               common value is not flagged as unclear, one that differs is;
     #               see src/generic/runstore.py)
     # handwriting:  "engine": "gemini" | "local",
     #               "outputs": [{"name": "Parent_Name", "hint": "parent's name"}]
     #               "charset": "text" | "name" | "digits" | "mobile" | "email" | "alnum"
     #               (the kind of text: always on an offline zone, optional on one set to AI)
     #               "check": true   (optional, for "email" and "mobile": a value not in that
     #               form is flagged, src/generic/value_checks.py)
     #               An offline zone holds one value, or several each with its own box. A zone
     #               set to AI may hold several values in one box; giving each value its own
     #               box ("rect" inside the zone) lets the offline reader read it too. A value
     #               with its own box may have its own "charset" and "check".
     #               "hintFrom": "Parent_Name"   (optional, on an e-mail value with its own box in a
     #               zone set to AI: one doubtful letter may be settled by that value of the
     #               same zone; src/generic/name_hint.py, ADR-062)
    }

All coordinates are in template page pixels (``pageDimensions``), i.e. the
marker-aligned frame the OMR core reads. Zones are cut from the original scan,
so they may lie partly outside that frame (up to ZONE_MARGIN, half the page
size, on every side), e.g. a contact section and date comb printed below the
bottom markers. Bubble fields always lie inside the frame.
"""

from __future__ import annotations

import copy
import re
from functools import cmp_to_key
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from src.engine.labels import FIELD_TYPES

SCHEMA_VERSION = 2

BUBBLE_KINDS = (
    "mcq",
    "truefalse",
    "integer",
    "matrix",
    "numeric",
    "id",
    "alpha",
    "date",
    "choice",
    "grid",
)
# "correction": the correction window (SilverZone, ADR-064, src/generic/correction.py): where the details printed on
# the sheet are; never read, no column, a sheet written on there gets 1 in the Correction column.
ZONE_KINDS = ("barcode", "qr", "icr", "handwriting", "image", "correction")
# The details of a correction window's print boxes whose corrected value AI reads (ADR-068, SilverZone; the values
# request's own words: src/generic/ai_correction.py DETAILS).
PRINT_BOX_DETAILS = ("name", "class", "section", "subject", "parent")
ROLES = ("question", "identity", "set", "info")
ICR_CHARSETS = ("digits", "letters", "alnum")
ICR_FORMATS = ("full", "date-dmy", "date-mdy", "date-ymd", "class")
HANDWRITING_ENGINES = ("gemini", "local")
LOCAL_TEXT_CHARSETS = ("text", "name", "digits", "mobile", "email", "alnum")
# Kinds of text with a form a value can be checked against (``check``; src/generic/value_checks.py).
CHECKED_KINDS = ("email", "mobile")
# AI instructions: per value (``outputs[].hint``) and for the whole template (``handwritingInstructions``),
# sent once with each sheet's request (src/generic/handwriting.py).
HINT_LIMIT = 1000
LABEL_LIMIT = 40  # a printed label left out of a value's reading ("Parent:")
INSTRUCTIONS_LIMIT = 2000
# How far (fraction of the page size) a zone may extend beyond the marker frame
# on each side. Half the page: e.g. a date comb ~25% below the bottom markers.
ZONE_MARGIN = 0.5
REFERENCE_FULL_FILE = "reference_full.jpg"

DIGITS = [str(digit) for digit in range(10)]
LETTERS = [chr(code) for code in range(ord("A"), ord("Z") + 1)]

# Sensible defaults for each kind. The editor applies these when a field is
# created; ``normalize_field`` applies them to fill any missing keys.
KIND_PRESETS: Dict[str, Dict[str, Any]] = {
    "mcq": {"axis": "rows", "values": ["A", "B", "C", "D"], "role": "question"},
    "truefalse": {"axis": "rows", "values": ["T", "F"], "role": "question"},
    "integer": {"axis": "rows", "values": DIGITS, "role": "question"},
    "matrix": {
        "axis": "rows",
        "values": ["P", "Q", "R", "S", "T"],
        "role": "question",
        "multi": True,
    },
    "numeric": {"axis": "cols", "values": DIGITS, "role": "question", "join": {}},
    "id": {"axis": "cols", "values": DIGITS, "role": "identity", "join": {}},
    "alpha": {
        "axis": "cols",
        "values": LETTERS,
        "role": "info",
        "join": {"blank": " "},
    },
    "date": {"axis": "cols", "values": DIGITS, "role": "info", "join": {}},
    "choice": {"axis": "rows", "values": ["A", "B", "C", "D"], "role": "info"},
    "grid": {"axis": "rows", "values": ["A", "B", "C", "D"], "role": "info"},
}

FIELD_ID_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,47}$")
# "Unclear-mark sensitivity" (``review.lowConfidenceMargin``): a read mark this close to the line between
# marked and blank (in grey levels of the box; a drawer template's disc distances are divided by
# src/engine/marks.py DISC_MARGIN_SCALE) is flagged for a person; it never changes an answer. Every saved
# template stores its own value, so this is what new ones get. (10 for a day, 4 November 2026: it flagged
# the blank questions of lightly marked sheets; back to 8 with the reading inside the circle.)
DEFAULT_LOW_CONFIDENCE_MARGIN = 8.0
# "Light marks" (``review.lightMarks``): how faint a mark may be and still be
# read. Stored only when not standard; the engine limits of each level are in
# src/engine/settings.py LIGHT_MARK_LEVELS.
LIGHT_MARK_LEVELS = ("standard", "sensitive", "very-sensitive")
LIGHT_MARK_LABELS = {"standard": "Standard", "sensitive": "Sensitive", "very-sensitive": "Very sensitive"}
# "Second mark" (``review.secondMark``): what happens when a question has more than
# one mark. "decide" (this in-house edition's default, stored only when not the
# default) answers every question by the team's marking policy without flags
# (src/engine/decide.py); the other three are the product's flagging rules.
SECOND_MARK_VALUES = ("decide", "ignore", "strong", "always")
DEFAULT_SECOND_MARK = "decide"
SECOND_MARK_LABELS = {"decide": "Decide", "ignore": "Ignore it", "strong": "Flag if strong", "always": "Always flag"}


class TemplateModelError(ValueError):
    """A user-correctable problem in a generic template definition."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _num(value: Any, what: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise TemplateModelError(f"{what} must be a number") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise TemplateModelError(f"{what} must be a finite number")
    return number


def _int(value: Any, what: str, minimum: int = 0) -> int:
    number = _num(value, what)
    if int(number) != number:
        raise TemplateModelError(f"{what} must be a whole number")
    number = int(number)
    if number < minimum:
        raise TemplateModelError(f"{what} must be at least {minimum}")
    return number


def _pair(value: Any, what: str, minimum: float = 0.0) -> List[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise TemplateModelError(f"{what} must be a pair of numbers")
    pair = [_num(value[0], what), _num(value[1], what)]
    if pair[0] < minimum or pair[1] < minimum:
        raise TemplateModelError(f"{what} must not be below {minimum:g}")
    return pair


def _clean_label(label: Any, what: str) -> str:
    text = str(label).strip()
    if not text:
        raise TemplateModelError(f"{what} contains an empty label")
    if "." in text:
        # The engine reserves '.' for range syntax such as q1..10.
        raise TemplateModelError(f"{what}: label '{text}' must not contain '.'")
    if len(text) > 64:
        raise TemplateModelError(f"{what}: label '{text[:20]}...' is too long")
    return text


def field_count(field: Dict[str, Any]) -> int:
    """Number of logical fields (questions/columns) in a bubble grid."""
    return int(field["rows"] if field["axis"] == "rows" else field["cols"])


def option_count(field: Dict[str, Any]) -> int:
    """Number of bubble positions per logical field."""
    return int(field["cols"] if field["axis"] == "rows" else field["rows"])


def generate_labels(spec: Any, count: int, what: str = "labels") -> List[str]:
    """Expand a label generator or validate an explicit label list."""
    if isinstance(spec, list):
        if len(spec) != count:
            raise TemplateModelError(
                f"{what}: {len(spec)} labels given for {count} fields"
            )
        return [_clean_label(label, what) for label in spec]
    spec = dict(spec or {})
    prefix = str(spec.get("prefix", "Q"))
    suffix = str(spec.get("suffix", ""))
    start = _int(spec.get("start", 1), f"{what} start", minimum=0)
    step = _int(spec.get("step", 1), f"{what} step", minimum=1)
    pad = _int(spec.get("pad", 0), f"{what} padding", minimum=0)
    labels = []
    for index in range(count):
        number = str(start + index * step).zfill(pad) if pad else str(start + index * step)
        labels.append(_clean_label(f"{prefix}{number}{suffix}", what))
    return labels


def field_values(field: Dict[str, Any]) -> List[List[str]]:
    """Return one value list per logical field."""
    count = field_count(field)
    options = option_count(field)
    values = field.get("values")
    if not isinstance(values, list) or not values:
        raise TemplateModelError(f"Field '{field.get('name')}' has no bubble values")
    if all(isinstance(item, list) for item in values):
        if len(values) != count:
            raise TemplateModelError(
                f"Field '{field.get('name')}': {len(values)} value lists for {count} fields"
            )
        per_field = [[str(item) for item in column] for column in values]
    else:
        per_field = [[str(item) for item in values] for _ in range(count)]
    for column in per_field:
        if not column:
            raise TemplateModelError(f"Field '{field.get('name')}' has an empty value list")
        if len(column) > options:
            raise TemplateModelError(
                f"Field '{field.get('name')}' has {len(column)} values but only "
                f"{options} bubbles per field"
            )
    return per_field


def engine_labels(field: Dict[str, Any]) -> List[str]:
    """Engine field labels. Joined fields use internal per-column labels."""
    count = field_count(field)
    if field.get("join") is not None:
        return [f"{field['id']}_{index + 1}" for index in range(count)]
    return generate_labels(field.get("labels"), count, f"Field '{field.get('name')}'")


def join_column(field: Dict[str, Any]) -> str:
    join = field.get("join") or {}
    return _clean_label(join.get("column") or field.get("name") or field["id"], "join column")


# ---------------------------------------------------------------------------
# Normalisation / validation
# ---------------------------------------------------------------------------


def normalize_field(raw: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise TemplateModelError("Each field must be an object")
    kind = str(raw.get("kind") or "grid")
    if kind not in BUBBLE_KINDS:
        raise TemplateModelError(f"Unknown field kind '{kind}'")
    field = copy.deepcopy(KIND_PRESETS[kind])
    field.update(copy.deepcopy(raw))
    field["kind"] = kind
    field_id = str(field.get("id") or "").strip()
    if not FIELD_ID_PATTERN.match(field_id):
        raise TemplateModelError(
            f"Field id '{field_id}' must start with a letter and use only letters, digits or '_'"
        )
    field["id"] = field_id
    field["name"] = str(field.get("name") or field_id).strip() or field_id
    name = field["name"]
    field["origin"] = [round(value) for value in _pair(field.get("origin"), f"'{name}' origin")]
    field["bubble"] = [
        max(1, round(value)) for value in _pair(field.get("bubble"), f"'{name}' bubble size", 1)
    ]
    field["rows"] = _int(field.get("rows", 1), f"'{name}' rows", minimum=1)
    field["cols"] = _int(field.get("cols", 1), f"'{name}' columns", minimum=1)
    field["rowGap"] = round(_num(field.get("rowGap", field["bubble"][1] * 1.4), f"'{name}' row gap"), 3)
    field["colGap"] = round(_num(field.get("colGap", field["bubble"][0] * 1.4), f"'{name}' column gap"), 3)
    if field["rows"] > 1 and field["rowGap"] < 1:
        raise TemplateModelError(f"'{name}' row gap must be at least 1 pixel")
    if field["cols"] > 1 and field["colGap"] < 1:
        raise TemplateModelError(f"'{name}' column gap must be at least 1 pixel")
    if field.get("axis") not in ("rows", "cols"):
        raise TemplateModelError(f"'{name}' axis must be 'rows' or 'cols'")
    field["multi"] = bool(field.get("multi", False))
    field["required"] = bool(field.get("required", False))
    if field.get("role") not in ROLES:
        raise TemplateModelError(f"'{name}' role must be one of {', '.join(ROLES)}")
    field["emptyValue"] = str(field.get("emptyValue", ""))
    join = field.get("join")
    if join is not None:
        if not isinstance(join, dict):
            raise TemplateModelError(f"'{name}' join must be an object")
        join = dict(join)
        join.setdefault("trim", True)
        join.setdefault("blank", " " if kind == "alpha" else "?")
        join.setdefault("multi", "*")
        literals = join.get("literals") or {}
        if not isinstance(literals, dict):
            raise TemplateModelError(f"'{name}' join literals must be an object")
        join["literals"] = {str(int(key)): str(value) for key, value in literals.items()}
        field["join"] = join
    pattern = field.get("pattern")
    if pattern:
        try:
            re.compile(str(pattern))
        except re.error as exc:
            raise TemplateModelError(f"'{name}' validation pattern is invalid: {exc}") from None
        field["pattern"] = str(pattern)
    else:
        field["pattern"] = None
    # Validate values/labels eagerly so errors surface on save.
    field_values(field)
    engine_labels(field)
    if field.get("join") is None:
        field["labels"] = field.get("labels") if isinstance(field.get("labels"), list) else dict(field.get("labels") or {"prefix": "Q", "start": 1})
    _normalize_locked(field)
    # Unclear, light and double marks are flagged for review unless the author turns it off
    # (the bubbles are still read and written; owner, 4 November 2026). Stored only when off.
    if field.get("flagUnclear") is False:
        field["flagUnclear"] = False
    else:
        field.pop("flagUnclear", None)
    return field


def _normalize_locked(item: Dict[str, Any]) -> None:
    """``locked`` (kept in place by the editor) is stored only when set."""
    if item.get("locked"):
        item["locked"] = True
    else:
        item.pop("locked", None)


def normalize_zone(raw: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        raise TemplateModelError("Each zone must be an object")
    zone = copy.deepcopy(raw)
    # A printed-details zone of a template made before ADR-064 (ADR-055: handwriting, printed, a box for each value)
    # is a correction window now: never read, no columns (owner, 22 November 2026).
    from src.generic.correction import from_printed_zone

    window = from_printed_zone(zone)
    if window is not None:
        zone = window
    kind = str(zone.get("kind") or "")
    if kind not in ZONE_KINDS:
        raise TemplateModelError(f"Unknown zone kind '{kind}'")
    zone_id = str(zone.get("id") or "").strip()
    if not FIELD_ID_PATTERN.match(zone_id):
        raise TemplateModelError(f"Zone id '{zone_id}' is invalid")
    zone["id"] = zone_id
    zone["name"] = _clean_label(zone.get("name") or zone_id, "zone name")
    rect = zone.get("rect")
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise TemplateModelError(f"Zone '{zone['name']}' needs a rectangle [x, y, w, h]")
    zone["rect"] = _zone_rect(rect, f"Zone '{zone['name']}'")
    # A barcode/QR zone is drawn where a code is printed, so an unreadable code
    # is a review issue unless the template author says the code is optional.
    zone["required"] = bool(zone.get("required", kind in ("barcode", "qr")))
    if kind == "icr":
        zone["boxes"] = _int(zone.get("boxes", 1), f"Zone '{zone['name']}' boxes", minimum=1)
        charset = zone.get("charset", "digits")
        if charset not in ICR_CHARSETS:
            raise TemplateModelError(f"Zone '{zone['name']}' charset must be one of {ICR_CHARSETS}")
        zone["charset"] = charset
        # The expected value, checked after reading. Stored only when set
        # (absent = any value), so older templates and readers are unaffected.
        # A date needs digits in 8 or 6 boxes; with other boxes the reader skips
        # the date check (the editor says so) rather than refusing the template
        # while the author is still adjusting the boxes.
        value_format = zone.get("format")
        if value_format in (None, "", "any"):
            zone.pop("format", None)
        elif value_format not in ICR_FORMATS:
            raise TemplateModelError(f"Zone '{zone['name']}' format must be one of {ICR_FORMATS}")
        # "Same on every sheet": stored only when on.
        if zone.get("same") is True:
            zone["same"] = True
        else:
            zone.pop("same", None)
    else:
        zone.pop("format", None)
        zone.pop("same", None)
    if kind == "handwriting":
        engine = zone.get("engine", "gemini")
        if engine not in HANDWRITING_ENGINES:
            raise TemplateModelError(f"Zone '{zone['name']}' engine must be gemini or local")
        outputs = zone.get("outputs") or [{"name": zone["name"], "hint": zone.get("hint", "")}]
        # Printed details (SilverZone; src/generic/printed_check.py) are always read offline, never with AI (owner,
        # 11 November 2026): a zone ticked as printed details, with a box for each value, is an offline zone.
        printed = zone.get("printed") is True and bool(outputs) and all(
            isinstance(output, dict) and output.get("rect") is not None for output in outputs)
        if printed:
            engine = "local"
        zone["engine"] = engine
        # The kind of text: what the offline reader may return, and the format check (``check``).
        # Offline zones always have one; a zone set to AI has one when its author chose it.
        if engine == "local":
            zone["charset"] = _text_charset(zone.get("charset", "text"), f"Zone '{zone['name']}'")
        elif zone.get("charset") in LOCAL_TEXT_CHARSETS:
            zone["charset"] = str(zone["charset"])
        else:
            zone.pop("charset", None)  # set to AI, the kind was not checked before: an unknown one is dropped, never refused
        _normalize_check(zone, zone.get("charset"))
        cleaned = []
        for output in outputs:
            if isinstance(output, str):
                output = {"name": output}
            item = {
                "name": _clean_label(output.get("name"), f"Zone '{zone['name']}' output"),
                "hint": str(output.get("hint", ""))[:HINT_LIMIT],
            }
            # A value's own box (the offline reader reads it; AI reads the whole zone) and its own
            # kind of text and format check, in a zone that holds several values (owner, 8 November 2026).
            if output.get("rect") is not None:
                item["rect"] = _zone_rect(output["rect"], f"Value '{item['name']}'")
                if not _inside(item["rect"], zone["rect"]):
                    raise TemplateModelError(f"The box of '{item['name']}' must lie inside the zone '{zone['name']}'")
            if output.get("charset") is not None and (engine == "local" or output["charset"] in LOCAL_TEXT_CHARSETS):
                item["charset"] = _text_charset(output["charset"], f"Value '{item['name']}'")
                item["check"] = output.get("check")
                _normalize_check(item, item["charset"])  # a value with its own kind has its own check
            # A label printed before the value inside its box ("Parent:"), left out of the reading.
            label = " ".join(str(output.get("label") or "").split())[:LABEL_LIMIT]
            if label:
                item["label"] = label
            # "Do not read this value" (ADR-061): the box stays (the other values are read and checked as before), the
            # value is never read, by the offline reader or by AI. Stored only when on.
            if output.get("doNotRead") is True:
                item["doNotRead"] = True
            # "The same print on many sheets: read it once" (ADR-061, SilverZone): a printed value whose print is read
            # once per print and reused (src/generic/print_reuse.py says when). Stored only when on.
            if output.get("readOnce") is True:
                item["readOnce"] = True
            cleaned.append(item)
        # An e-mail value whose doubtful letter another value of the zone may settle (ADR-062, src/generic/name_hint.py).
        from src.generic.name_hint import keep_hint_from

        keep_hint_from({**zone, "printed": printed}, outputs, cleaned)
        zone["outputs"] = cleaned
        # Printed details (SilverZone, 11 November 2026; src/generic/printed_check.py): values printed on the sheet,
        # each in its own box, read offline; a sheet a student wrote on gets 1 in the Correction column of the result
        # files, for the team to check. ``ignore``: areas inside the zone whose print changes from sheet to sheet (a
        # paper type), left out of the check.
        if printed and cleaned and all("rect" in item for item in cleaned):
            zone["printed"] = True
            ignore = []
            for rect in zone.get("ignore") or []:
                box = _zone_rect(rect, f"An area left out of '{zone['name']}'")
                if _inside(box, zone["rect"]):  # one the zone no longer holds (moved or made smaller) is dropped
                    ignore.append(box)
            if ignore:
                zone["ignore"] = ignore
            else:
                zone.pop("ignore", None)
        else:
            zone.pop("printed", None)
            zone.pop("ignore", None)
        if engine == "local":
            # The offline reader returns the text of one box; it cannot split a
            # box into several values the way the AI reader (Gemini) does.
            if len(cleaned) > 1 and any("rect" not in item for item in cleaned):
                raise TemplateModelError(
                    f"Zone '{zone['name']}' is read offline, which reads one value per box: "
                    "draw a box for each value, or read this zone with AI"
                )
    if kind == "barcode":
        zone["symbology"] = str(zone.get("symbology") or "any")
    if kind == "correction":
        _normalize_window(zone)
    if kind != "handwriting":
        zone.pop("printed", None)
        if kind != "correction":
            zone.pop("ignore", None)
    _normalize_locked(zone)
    # Unclear handwriting is flagged for review unless the author turns it off
    # (the value is still read). Stored only when off.
    if kind in ("icr", "handwriting") and zone.get("flagUnclear") is False:
        zone["flagUnclear"] = False
    else:
        zone.pop("flagUnclear", None)
    return zone


def _normalize_window(zone: Dict[str, Any]) -> None:
    """A correction window (ADR-064, src/generic/correction.py): ``printBoxes``, where each detail is printed (a name and
    a rectangle inside the window), and ``ignore``, areas inside it not looked at (one the window no longer holds is
    dropped, as for a printed-details zone). Nothing of it is read: no engine, values or kind of text."""
    for key in ("outputs", "engine", "charset", "check", "hint", "printed", "symbology"):
        zone.pop(key, None)
    zone["required"] = False
    raw_boxes = zone.get("printBoxes") or []
    zone.pop("boxes", None)
    boxes = []
    by_column: Dict[str, str] = {}
    by_detail: Dict[str, str] = {}
    for index, raw_box in enumerate(raw_boxes):
        if not isinstance(raw_box, dict):
            raise TemplateModelError(f"Each print box of '{zone['name']}' must be an object with a name and a rectangle")
        name = _clean_label(raw_box.get("name") or f"Box {index + 1}", f"A print box of '{zone['name']}'")
        rect = _zone_rect(raw_box.get("rect"), f"Print box '{name}'")
        if not _inside(rect, zone["rect"]):
            raise TemplateModelError(f"The print box '{name}' must lie inside the correction window '{zone['name']}'")
        box = {"name": name, "rect": rect}
        # Its corrected value (ADR-068, SilverZone): which detail of AI's answer (``detail``) goes into which result
        # column (``column``). Both or neither; several boxes may share a column only for the same detail (a detail
        # printed on two lines); one column a detail. Stored only when set.
        detail, column = raw_box.get("detail"), raw_box.get("column")
        if detail not in (None, "") or column not in (None, ""):
            if detail not in PRINT_BOX_DETAILS:
                raise TemplateModelError(f"Print box '{name}': the corrected value must be one of {', '.join(PRINT_BOX_DETAILS)}")
            if column is None or not str(column).strip():
                raise TemplateModelError(f"Print box '{name}': name the column of its corrected value")
            column = _clean_label(" ".join(str(column).split()), f"Print box '{name}' column")
            from src.generic.result_layout import title_problem

            problem = title_problem(column)
            if problem:
                raise TemplateModelError(f"Print box '{name}' column: {problem}")
            if by_column.get(column, detail) != detail:
                raise TemplateModelError(f"The column '{column}' holds another detail in a print box before '{name}'")
            if by_detail.get(detail, column) != column:
                raise TemplateModelError(f"The detail '{detail}' goes into '{by_detail[detail]}' already (print box '{name}')")
            by_column[column], by_detail[detail] = detail, column
            box.update(detail=detail, column=column)
        boxes.append(box)
    zone["printBoxes"] = boxes
    ignore = []
    for rect in zone.get("ignore") or []:
        box = _zone_rect(rect, f"An area left out of '{zone['name']}'")
        if _inside(box, zone["rect"]):
            ignore.append(box)
    if ignore:
        zone["ignore"] = ignore
    else:
        zone.pop("ignore", None)
    # "Check with AI" (ADR-066): a sheet the finder marks is sent to AI for its verdict; stored only when on.
    if zone.get("ai") is not True:
        zone.pop("ai", None)


def _inside(rect: Sequence[float], outer: Sequence[float]) -> bool:
    x, y, w, h = rect
    ox, oy, ow, oh = outer
    return x >= ox and y >= oy and x + w <= ox + ow and y + h <= oy + oh


def _normalize_check(item: Dict[str, Any], kind: Optional[str]) -> None:
    """``check`` (flag a value that is not in the form its kind needs) is stored only when on, for a kind
    that has a form (CHECKED_KINDS)."""
    if item.get("check") is True and kind in CHECKED_KINDS:
        item["check"] = True
    else:
        item.pop("check", None)


def value_kind(zone: Dict[str, Any], output: Dict[str, Any]) -> str:
    """A handwriting value's kind of text: its own, else its zone's, else "text"."""
    return str(output.get("charset") or zone.get("charset") or "text")


def value_checked(zone: Dict[str, Any], output: Dict[str, Any]) -> bool:
    """Whether a handwriting value's form is checked: a value with its own kind has its own check;
    the others follow the zone's."""
    flag = output.get("check") if output.get("charset") is not None else zone.get("check")
    return flag is True and value_kind(zone, output) in CHECKED_KINDS


def checked_columns(meta: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """``{column: kind}`` of the handwriting values whose form is checked (``check``: an e-mail
    address, a mobile number; src/generic/value_checks.py)."""
    found: Dict[str, str] = {}
    for zone in (meta or {}).get("zones") or []:
        if zone.get("kind") != "handwriting":
            continue
        for output in zone.get("outputs") or []:
            if isinstance(output, dict) and output.get("name") and value_checked(zone, output):
                found[str(output["name"])] = value_kind(zone, output)
    return found


def mobile_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """The handwriting values whose kind of text is a mobile number (whether or not their form is
    checked): where AI and a sure offline reading disagree, the value is flagged (owner, 9 November
    2026; ``handwriting.merge_ai_answer``)."""
    found: List[str] = []
    for zone in (meta or {}).get("zones") or []:
        if zone.get("kind") != "handwriting":
            continue
        for output in zone.get("outputs") or [{"name": zone.get("name")}]:
            if isinstance(output, dict) and output.get("name") and value_kind(zone, output) == "mobile":
                found.append(str(output["name"]))
    return found


def email_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """The handwriting values whose kind of text is an e-mail address (checked or not): AI's readings of them are
    tidied (``value_checks.tidy_email``, ADR-062)."""
    found: List[str] = []
    for zone in (meta or {}).get("zones") or []:
        if zone.get("kind") != "handwriting":
            continue
        for output in zone.get("outputs") or [{"name": zone.get("name")}]:
            if isinstance(output, dict) and output.get("name") and value_kind(zone, output) == "email":
                found.append(str(output["name"]))
    return found


def light_marks_level(meta: Optional[Dict[str, Any]]) -> str:
    """The template's Light marks level; anything unknown, missing or malformed is standard."""
    review = meta.get("review") if isinstance(meta, dict) else None
    level = review.get("lightMarks") if isinstance(review, dict) else None
    return level if isinstance(level, str) and level in LIGHT_MARK_LEVELS else "standard"


def second_mark(meta: Optional[Dict[str, Any]]) -> str:
    """The single-answer second-mark rule; unknown, missing or malformed means the default (decide)."""
    review = meta.get("review") if isinstance(meta, dict) else None
    value = review.get("secondMark") if isinstance(review, dict) else None
    return value if isinstance(value, str) and value in SECOND_MARK_VALUES else DEFAULT_SECOND_MARK


def same_value_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """Columns of ICR zones whose value is the same on every sheet (``same``)."""
    return [zone["name"] for zone in (meta or {}).get("zones") or [] if zone.get("kind") == "icr" and zone.get("same") is True]


def quiet_columns(meta: Optional[Dict[str, Any]]) -> set:
    """Output columns whose unclear handwriting is not flagged (flagUnclear off)."""
    columns = set()
    for zone in (meta or {}).get("zones") or []:
        if zone.get("flagUnclear") is False:
            columns.update(zone_columns(zone))
    return columns


def _reference_full(value: Any) -> Dict[str, Any]:
    """{"file": "reference_full.jpg", "rect": [x, y, w, h]} (page px)."""
    if not isinstance(value, dict):
        raise TemplateModelError("referenceFull must be an object")
    if value.get("file") != REFERENCE_FULL_FILE:
        raise TemplateModelError(f"referenceFull file must be {REFERENCE_FULL_FILE}")
    rect = value.get("rect")
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise TemplateModelError("referenceFull needs a rectangle [x, y, w, h]")
    x, y, w, h = (_num(item, "referenceFull rectangle") for item in rect)
    if w < 1 or h < 1:
        raise TemplateModelError("referenceFull rectangle is too small")
    return {"file": REFERENCE_FULL_FILE, "rect": [round(x), round(y), round(w), round(h)]}


def _zone_rect(rect: Any, what: str) -> List[int]:
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise TemplateModelError(f"{what} needs a rectangle [x, y, w, h]")
    x, y, w, h = (_num(value, f"{what} rectangle") for value in rect)
    if w < 2 or h < 2:
        raise TemplateModelError(f"{what} rectangle is too small")
    return [round(x), round(y), round(w), round(h)]


def _text_charset(value: Any, what: str) -> str:
    charset = str(value or "text")
    if charset not in LOCAL_TEXT_CHARSETS:
        raise TemplateModelError(f"{what} text kind must be one of {', '.join(LOCAL_TEXT_CHARSETS)}")
    return charset


def _zone_rect_in_reach(rect: Sequence[float], page_width: float, page_height: float) -> bool:
    """Zones are cut from the original scan, so they may extend past the marker
    frame by up to ZONE_MARGIN of the page (boxes printed outside the markers)."""
    x, y, w, h = rect
    mx, my = ZONE_MARGIN * page_width, ZONE_MARGIN * page_height
    return x >= -mx and y >= -my and x + w <= page_width + mx + 1 and y + h <= page_height + my + 1


def local_text_targets(zone: Dict[str, Any]) -> List[Tuple[str, List[int], str]]:
    """(output column, page rect, charset) for each value of an offline handwriting zone."""
    return [(output["name"], list(output.get("rect") or zone["rect"]), value_kind(zone, output)) for output in zone["outputs"]]


def window_value_columns(zone: Dict[str, Any]) -> List[str]:
    """A correction window's corrected-value columns (ADR-068): its print boxes' ``column``s, each once, in the boxes'
    order ([] when none names one)."""
    found: List[str] = []
    for box in zone.get("printBoxes") or []:
        column = box.get("column") if isinstance(box, dict) else None
        if column and column not in found:
            found.append(str(column))
    return found


def _column_writers(meta: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Every column the template's fields, groups and zones write, each with what writes it (a field, a zone, or a group
    as ``{"name": its column}``), in creation order: BEFORE the saved order (``columns``) merges a name written twice
    (``output_columns``)."""
    grouped = {label for group in meta.get("groups", []) for label in group["labels"]}
    writers: List[Tuple[str, Dict[str, Any]]] = []
    for field in meta.get("fields", []):
        if field.get("join") is not None:
            writers.append((join_column(field), field))
        else:
            writers.extend((label, field) for label in engine_labels(field) if label not in grouped)
    writers.extend((group["column"], {"name": group["column"]}) for group in meta.get("groups", []))
    for zone in meta.get("zones", []):
        writers.extend((column, zone) for column in zone_columns(zone))
    return writers


def _refuse_value_columns_taken(meta: Dict[str, Any]) -> None:
    """A corrected value's column (ADR-068) must be its own: one that another zone, field or group writes would have AI's
    corrected value laid over that reading on every marked sheet (WP-REL's review of 2.6.0: a Parent's name box set to
    the contact box's own column). Counted before the saved order merges names, which hid it from the check below."""
    writers = _column_writers(meta)
    for zone in meta.get("zones", []):
        if zone.get("kind") != "correction":
            continue
        for column in window_value_columns(zone):
            other = next((item for name, item in writers if name == column and item is not zone), None)
            if other is not None:
                box = next(box["name"] for box in zone.get("printBoxes") or [] if box.get("column") == column)
                raise TemplateModelError(f"Print box '{box}': the column '{column}' of its corrected value is a column of "
                                         f"'{other.get('name')}' already; give the corrected value a column of its own")


def zone_columns(zone: Dict[str, Any]) -> List[str]:
    if zone["kind"] == "correction":
        # The correction window reads no value of its own (ADR-064): the run's Correction column says it. Its print boxes
        # may name the columns of AI's corrected values (ADR-068); without them it has no column.
        return window_value_columns(zone)
    if zone["kind"] == "handwriting":
        return [output["name"] for output in zone["outputs"]]
    return [zone["name"]]


def normalize_crator(crator: Dict[str, Any], page_dimensions: Sequence[float]) -> Dict[str, Any]:
    """Validate the whole ``crator`` block and return a normalised copy."""
    if not isinstance(crator, dict):
        raise TemplateModelError("'crator' must be an object")
    meta = copy.deepcopy(crator)
    meta["schema"] = SCHEMA_VERSION
    meta["name"] = str(meta.get("name") or "Untitled template").strip()[:120]
    meta["description"] = str(meta.get("description") or "")[:2000]
    meta["validation"] = "legacy" if meta.get("validation") == "legacy" else "standard"
    instructions = str(meta.get("handwritingInstructions") or "").strip()[:INSTRUCTIONS_LIMIT]
    if instructions:
        meta["handwritingInstructions"] = instructions
    else:
        meta.pop("handwritingInstructions", None)
    fields = [normalize_field(item) for item in (meta.get("fields") or [])]
    zones = [normalize_zone(item) for item in (meta.get("zones") or [])]
    ids = [item["id"] for item in fields + zones]
    duplicates = sorted({item for item in ids if ids.count(item) > 1})
    if duplicates:
        raise TemplateModelError(f"Duplicate field/zone ids: {', '.join(duplicates)}")
    meta["fields"] = fields
    meta["zones"] = zones
    if meta.get("layerOrder") is not None:
        if not isinstance(meta["layerOrder"], list):
            raise TemplateModelError("'layerOrder' must be a list of field and zone ids")
        known, kept = set(ids), []
        for value in (str(item) for item in meta["layerOrder"]):
            if value in known and value not in kept:  # a deleted item's id is dropped
                kept.append(value)
        if kept:
            meta["layerOrder"] = kept
        else:
            meta.pop("layerOrder", None)
    groups = []
    for group in meta.get("groups") or []:
        groups.append(
            {
                "column": _clean_label(group.get("column"), "group column"),
                "labels": [_clean_label(label, "group label") for label in group.get("labels") or []],
            }
        )
    meta["groups"] = groups
    review = dict(meta["review"]) if isinstance(meta.get("review"), dict) else {}
    review["lowConfidenceMargin"] = float(
        review.get("lowConfidenceMargin", DEFAULT_LOW_CONFIDENCE_MARGIN)
    )
    level = light_marks_level({"review": review})
    if level == "standard":
        review.pop("lightMarks", None)
    else:
        review["lightMarks"] = level
    mode = second_mark({"review": review})
    if mode == DEFAULT_SECOND_MARK:
        review.pop("secondMark", None)
    else:
        review["secondMark"] = mode
    meta["review"] = review
    if meta.get("referenceFull") is not None:
        meta["referenceFull"] = _reference_full(meta["referenceFull"])
    else:
        meta.pop("referenceFull", None)

    page_width, page_height = (float(value) for value in page_dimensions)
    for field in fields:
        x0, y0, x1, y1 = field_bounds(field)
        if x0 < 0 or y0 < 0 or x1 >= page_width or y1 >= page_height:
            raise TemplateModelError(
                f"Field '{field['name']}' extends outside the page "
                f"({page_width:g} x {page_height:g})"
            )
    for zone in zones:
        rects = [zone["rect"]] + [output["rect"] for output in zone.get("outputs") or [] if "rect" in output]
        if not all(_zone_rect_in_reach(rect, page_width, page_height) for rect in rects):
            raise TemplateModelError(f"Zone '{zone['name']}' extends too far outside the page")

    _refuse_value_columns_taken(meta)
    all_columns = output_columns(meta)
    seen = set()
    for column in all_columns:
        if column in seen:
            raise TemplateModelError(f"Output column '{column}' is used twice; rename one field or zone")
        seen.add(column)
    if meta.get("resultLayout") is not None:
        # Where CRATOR's own result columns go among the template's (Results, Column order; owner,
        # 10 November 2026): names that are no longer columns are dropped; the default order is not kept.
        from src.generic.result_layout import for_template

        layout = for_template(meta["resultLayout"], all_columns)
        if layout:
            meta["resultLayout"] = layout
        else:
            meta.pop("resultLayout", None)
    if meta.get("resultTitles") is not None:
        # The columns' titles in the result files ("also renamable"): only those of its own columns.
        from src.generic.result_layout import titles_for

        titles = titles_for(meta["resultTitles"], all_columns)
        if titles:
            meta["resultTitles"] = titles
        else:
            meta.pop("resultTitles", None)
    if meta.get("resultHidden") is not None:
        # The columns left out of the result files (owner, 14 November 2026): only its own columns.
        from src.generic.result_layout import hidden_for

        hidden = hidden_for(meta["resultHidden"], all_columns)
        if hidden:
            meta["resultHidden"] = hidden
        else:
            meta.pop("resultHidden", None)
    labels = [label for field in fields for label in engine_labels(field)]
    repeated = sorted({label for label in labels if labels.count(label) > 1})
    if repeated:
        raise TemplateModelError(f"Bubble labels used twice: {', '.join(repeated[:8])}")
    return meta


def field_bounds(field: Dict[str, Any]) -> Tuple[float, float, float, float]:
    x, y = field["origin"]
    width = field["colGap"] * (field["cols"] - 1) + field["bubble"][0]
    height = field["rowGap"] * (field["rows"] - 1) + field["bubble"][1]
    return float(x), float(y), float(x + width), float(y + height)


# ---------------------------------------------------------------------------
# Output columns, questions
# ---------------------------------------------------------------------------


def _layer_rect(kind: str, item: Dict[str, Any]) -> Optional[Tuple[float, float, float, float]]:
    """The item's box on the page, or None when it has no geometry (a bare column list)."""
    try:
        if kind == "field":
            x0, y0, x1, y1 = field_bounds(item)
            return x0, y0, x1 - x0, y1 - y0
        x, y, w, h = (float(value) for value in item["rect"])
        return x, y, w, h
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def layer_order(meta: Dict[str, Any]) -> List[Tuple[str, Dict[str, Any]]]:
    """Fields and zones as the drawer's Layers list shows them (``layerSequence`` in
    web/src/editor/model.ts, the same rule): in the order arranged by dragging (``layerOrder``,
    item ids; owner, 1 November 2026), then every item not in it in page order. Page order
    (``readingOrder``, the same comparison on the same input order): top to bottom, and left
    to right among items whose tops are within 60% of the smaller height."""
    items = [("field", field) for field in meta.get("fields", [])] + [("zone", zone) for zone in meta.get("zones", [])]
    rects = [_layer_rect(kind, item) for kind, item in items]
    if any(rect is None for rect in rects):
        return items  # without geometry: as created

    def compare(a: int, b: int) -> float:
        ax, ay, _, ah = rects[a]
        bx, by, _, bh = rects[b]
        if abs(ay - by) < min(ah, bh) * 0.6:
            return ax - bx
        return ay - by

    index_of = {str(item.get("id")): index for index, (_, item) in enumerate(items)}
    listed: List[int] = []
    for item_id in meta.get("layerOrder") or []:
        index = index_of.get(str(item_id))
        if index is not None and index not in listed:
            listed.append(index)
    rest = sorted((index for index in range(len(items)) if index not in listed), key=cmp_to_key(compare))
    return [items[index] for index in listed + rest]


def layers_for_columns(meta: Dict[str, Any], columns: Sequence[str]) -> List[str]:
    """The Layers order (item ids) that matches a column order (owner, 10 November 2026: "there should be
    parity between the results and the layers"): each item where its first column is in ``columns``; items
    with no column there keep their place after them. [] when the items have no geometry (no Layers list)."""
    items = layer_order(meta)
    if any(_layer_rect(kind, item) is None for kind, item in items):
        return []
    rank = {str(column): index for index, column in enumerate(columns)}
    grouped = {label: group["column"] for group in meta.get("groups", []) for label in group["labels"]}
    keyed = []
    for position, (kind, item) in enumerate(items):
        if kind == "zone":
            own = zone_columns(item)
        elif item.get("join") is not None:
            own = [join_column(item)]
        else:
            own = [grouped.get(label, label) for label in engine_labels(item)]
        places = [rank[column] for column in own if column in rank]
        keyed.append((min(places) if places else len(rank), position, str(item.get("id"))))
    return [item_id for _first, _position, item_id in sorted(keyed)]


def _natural_order(meta: Dict[str, Any]) -> List[str]:
    """Output columns in the order of the drawer's Layers list (owner, 1 November 2026; creation order
    before): a bubble block's own columns in their order, a group's column where its first block is.
    Items without geometry (a bare column list) keep the creation order: fields, groups, zones."""
    if any(_layer_rect(kind, item) is None for kind, item in
           [("field", field) for field in meta.get("fields", [])] + [("zone", zone) for zone in meta.get("zones", [])]):
        return _creation_order(meta)
    columns: List[str] = []
    groups = meta.get("groups", [])
    grouped = {label: group["column"] for group in groups for label in group["labels"]}
    placed: set = set()
    for kind, item in layer_order(meta):
        if kind == "zone":
            columns.extend(zone_columns(item))
        elif item.get("join") is not None:
            columns.append(join_column(item))
        else:
            for label in engine_labels(item):
                column = grouped.get(label)
                if column is None:
                    columns.append(label)
                elif column not in placed:
                    placed.add(column)
                    columns.append(column)
    columns.extend(group["column"] for group in groups if group["column"] not in placed)
    return columns


def _creation_order(meta: Dict[str, Any]) -> List[str]:
    columns: List[str] = []
    grouped = {label for group in meta.get("groups", []) for label in group["labels"]}
    for field in meta.get("fields", []):
        if field.get("join") is not None:
            columns.append(join_column(field))
        else:
            columns.extend(label for label in engine_labels(field) if label not in grouped)
    columns.extend(group["column"] for group in meta.get("groups", []))
    for zone in meta.get("zones", []):
        columns.extend(zone_columns(zone))
    return columns


def output_columns(meta: Dict[str, Any]) -> List[str]:
    """Final output column order (template fields only, no status columns)."""
    natural = _natural_order(meta)
    explicit = [str(column) for column in meta.get("columns") or []]
    if not explicit:
        return natural
    available = set(natural)
    ordered = [column for column in explicit if column in available]
    ordered_set = set(ordered)
    ordered.extend(column for column in natural if column not in ordered_set)
    return ordered


def intelligence_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """Result columns that carry two readings (in-house "intelligence"; owner, 1 November 2026): with
    Second mark "decide", the single-answer bubble questions the policy answers, read both the ordinary
    way ("Flag if strong") and by the policy. A code's positions (a joined roll number, paper type or
    date) keep the ordinary reading only, as ``build_tuning_config`` sets the engine. In output order."""
    if not meta or second_mark(meta) != "decide":
        return []
    grouped = {label: group["column"] for group in meta.get("groups", []) for label in group["labels"]}
    chosen = {
        grouped.get(label, label)
        for field in meta.get("fields", [])
        if not field.get("multi") and field.get("join") is None
        for label in engine_labels(field)
    }
    return [column for column in output_columns(meta) if column in chosen]


def answer_columns(meta: Dict[str, Any]) -> List[str]:
    """Output columns read from bubbles (every column that is not a zone's), in output order."""
    zones = {column for zone in meta.get("zones", []) for column in zone_columns(zone)}
    return [column for column in output_columns(meta) if column not in zones]


def question_columns(meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Columns that can be scored, in output order, with their option values."""
    by_column: Dict[str, Dict[str, Any]] = {}
    for field in meta.get("fields", []):
        if field.get("role") != "question":
            continue
        values = field_values(field)
        if field.get("join") is not None:
            by_column[join_column(field)] = {
                "column": join_column(field),
                "field": field["id"],
                "kind": "numeric" if field["kind"] in ("numeric", "id", "date") else field["kind"],
                "options": [],
                "multi": False,
            }
            continue
        for label, options in zip(engine_labels(field), values):
            by_column[label] = {
                "column": label,
                "field": field["id"],
                "kind": field["kind"],
                "options": options,
                "multi": bool(field.get("multi")),
            }
    return [by_column[column] for column in output_columns(meta) if column in by_column]


def role_columns(meta: Dict[str, Any], role: str) -> List[str]:
    columns = []
    for field in meta.get("fields", []):
        if field.get("role") != role:
            continue
        if field.get("join") is not None:
            columns.append(join_column(field))
        else:
            columns.extend(engine_labels(field))
    return columns


def set_values(field: Dict[str, Any]) -> List[str]:
    """The answer-key set names a set field reads as.

    A plain field gives its options (A, B, C, D). A joined field (a paper type
    marked once per column: A A, B B ...) is read as one value, so each option
    is repeated once per column (AA, BB ...) when every column offers the same
    options; otherwise its possible values are not listed.
    """
    try:
        per_field = field_values(field)
    except (TemplateModelError, KeyError, TypeError, ValueError):
        return []
    if field.get("join") is None or len(per_field) == 1:
        return list(per_field[0]) if per_field else []
    if any(column != per_field[0] for column in per_field):
        return []
    return [value * len(per_field) for value in per_field[0]]


# ---------------------------------------------------------------------------
# Compile to engine blocks
# ---------------------------------------------------------------------------


def compile_field_blocks(fields: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Compile normalised bubble fields into engine ``fieldBlocks``."""
    blocks: Dict[str, Dict[str, Any]] = {}
    for field in fields:
        labels = engine_labels(field)
        values = field_values(field)
        rows_axis = field["axis"] == "rows"
        direction = "horizontal" if rows_axis else "vertical"
        bubbles_gap = field["colGap"] if rows_axis else field["rowGap"]
        labels_gap = field["rowGap"] if rows_axis else field["colGap"]
        ox, oy = field["origin"]
        # Group consecutive logical fields with identical value lists.
        groups: List[Tuple[int, int]] = []
        start = 0
        for index in range(1, len(labels) + 1):
            if index == len(labels) or values[index] != values[start]:
                groups.append((start, index))
                start = index
        for group_index, (first, last) in enumerate(groups):
            offset = first * labels_gap
            origin = [ox, round(oy + offset)] if rows_axis else [round(ox + offset), oy]
            name = field["id"] if len(groups) == 1 else f"{field['id']}#{group_index + 1}"
            blocks[name] = {
                "origin": [int(origin[0]), int(origin[1])],
                "bubblesGap": float(bubbles_gap) if len(values[first]) > 1 else 0,
                "labelsGap": float(labels_gap) if last - first > 1 else 0,
                "fieldLabels": labels[first:last],
                "bubbleValues": values[first],
                "direction": direction,
                "bubbleDimensions": [int(field["bubble"][0]), int(field["bubble"][1])],
                "emptyValue": field.get("emptyValue", ""),
            }
    return blocks


def compile_template(template: Dict[str, Any]) -> Dict[str, Any]:
    """Return an engine-ready template dict with a normalised ``crator`` block.

    Templates without ``crator`` (legacy OMRChecker format) are returned
    unchanged so the established engine path stays byte-for-byte identical.
    """
    if "crator" not in template:
        return copy.deepcopy(template)
    result = copy.deepcopy(template)
    page = template.get("pageDimensions")
    if not isinstance(page, list) or len(page) != 2:
        raise TemplateModelError("Template needs pageDimensions [width, height]")
    page = [int(round(_num(page[0], "page width"))), int(round(_num(page[1], "page height")))]
    if page[0] < 100 or page[1] < 100:
        raise TemplateModelError("Page dimensions must be at least 100 x 100 pixels")
    result["pageDimensions"] = page
    meta = normalize_crator(template["crator"], page)
    result["crator"] = meta
    if meta.get("source") == "legacy" and template.get("fieldBlocks"):
        # Legacy imports keep their original blocks verbatim.
        blocks = copy.deepcopy(template["fieldBlocks"])
    else:
        blocks = compile_field_blocks(meta["fields"])
    result["fieldBlocks"] = blocks
    first_bubble = meta["fields"][0]["bubble"] if meta["fields"] else [20, 20]
    result["bubbleDimensions"] = [int(first_bubble[0]), int(first_bubble[1])]
    if meta.get("source") != "legacy":
        result["customLabels"] = {}
        engine_order: List[str] = []
        for field in meta["fields"]:
            engine_order.extend(engine_labels(field))
        result["outputColumns"] = engine_order
    result.setdefault("emptyValue", "")
    result.setdefault("preProcessors", [])
    return result


# ---------------------------------------------------------------------------
# Legacy import
# ---------------------------------------------------------------------------


def _parse_label_list(labels: Sequence[str]) -> List[str]:
    from src.engine.labels import expand_labels

    return expand_labels("Field labels", list(labels))


def import_legacy(template: Dict[str, Any], name: str = "Imported template") -> Dict[str, Any]:
    """Describe a plain OMRChecker template as editable CRATOR fields.

    The original ``fieldBlocks``/``customLabels``/``outputColumns`` are kept
    and marked ``source: legacy`` so the engine reads exactly the same bubbles.
    """
    if "crator" in template:
        return copy.deepcopy(template)
    result = copy.deepcopy(template)
    default_bubble = template.get("bubbleDimensions") or [20, 20]
    fields = []
    used_ids = set()
    for index, (block_name, block) in enumerate((template.get("fieldBlocks") or {}).items()):
        block = dict(block)
        if "fieldType" in block:
            block = {**FIELD_TYPES[block["fieldType"]], **block}
        direction = block.get("direction", "vertical")
        labels = _parse_label_list(block.get("fieldLabels") or [])
        values = [str(value) for value in block.get("bubbleValues") or []]
        axis = "rows" if direction == "horizontal" else "cols"
        bubble = block.get("bubbleDimensions") or default_bubble
        base_id = re.sub(r"[^A-Za-z0-9_]", "_", str(block_name)) or f"f{index + 1}"
        if not base_id[0].isalpha():
            base_id = f"f_{base_id}"
        field_id = base_id[:40]
        suffix = 2
        while field_id in used_ids:
            field_id = f"{base_id[:36]}_{suffix}"
            suffix += 1
        used_ids.add(field_id)
        n_fields, n_options = len(labels), max(1, len(values))
        bubbles_gap = float(block.get("bubblesGap", 0))
        labels_gap = float(block.get("labelsGap", 0))
        fields.append(
            {
                "id": field_id,
                "kind": "mcq" if n_options in (4, 5) and axis == "rows" else "grid",
                "name": str(block_name),
                "origin": list(block.get("origin") or [0, 0]),
                "bubble": list(bubble),
                "rows": n_fields if axis == "rows" else n_options,
                "cols": n_options if axis == "rows" else n_fields,
                "rowGap": labels_gap if axis == "rows" else bubbles_gap,
                "colGap": bubbles_gap if axis == "rows" else labels_gap,
                "axis": axis,
                "values": values,
                "labels": labels,
                "multi": False,
                "role": "question" if n_options in (4, 5) and axis == "rows" else "info",
                "emptyValue": str(block.get("emptyValue", template.get("emptyValue", ""))),
            }
        )
    groups = []
    for column, label_strings in (template.get("customLabels") or {}).items():
        groups.append({"column": column, "labels": _parse_label_list(label_strings)})
    output_order = _parse_label_list(template.get("outputColumns") or []) if template.get("outputColumns") else []
    result["crator"] = {
        "schema": SCHEMA_VERSION,
        "name": name,
        "source": "legacy",
        "validation": "standard",
        "fields": fields,
        "zones": [],
        "groups": groups,
        "columns": output_order,
    }
    return result
