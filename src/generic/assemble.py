"""Turn raw engine responses into final column values plus review issues."""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.generic.fields import (
    DEFAULT_LOW_CONFIDENCE_MARGIN,
    LIGHT_MARK_LABELS,
    engine_labels,
    join_column,
    light_marks_level,
    output_columns,
)

ISSUE_TEXT = {
    "image_changed": "The image changed after it was read; read it again in a new batch.",
    "multi": "Multiple marks",
    "blank": "Required but blank",
    "low_conf": "Unclear mark",
    "light_mark": "Light mark",
    "centre_mark": "Read from the bubble's centre",
    "frame_check": "Alignment unsure",
    "incomplete": "Incomplete",
    "invalid": "Invalid value",
    "unread": "Code not read",
    "no_markers": "Alignment markers not found",
    "unreadable": "Image could not be read",
    "duplicate": "Duplicate ID",
    "icr_low": "Handwriting unclear",
    "hw_crossed": "possibly crossed out or overwritten",
    # The message names the form: "Not an e-mail address: ..." (src/generic/value_checks.py).
    "hw_format": "Not in the expected form",
    # A mobile number the offline reader was sure of, read as another number by AI (AI's reading stays;
    # the message names the offline reading: handwriting.merge_ai_answer, runstore.load_run).
    "hw_disagree": "AI and the offline reader read different numbers",
    # Printed details (SilverZone, 11 November 2026; src/generic/printed_check.py): a student wrote on them; the
    # sheet has 1 in the Correction column, for the team to check.
    "pr_marked": "Printed details written on, check for a correction",
    # A corrected value AI could not read for sure (ADR-068, SilverZone; correction.show_values): its column is blank and
    # named in Handwriting To Check.
    "cr_unclear": "Corrected by hand, not clear enough to read",
    # A doubtful letter of an e-mail address settled by another value of the box (ADR-062, src/generic/name_hint.py):
    # a note in Review Notes, not a problem.
    "hw_hint": "Letter settled by another value",
    "icr_date": "Not a valid date",
    "icr_differs": "Differs from other sheets",
    "edited": "Edited by reviewer",
}

# Notes that are not problems: they never send a sheet to review, and verifying a sheet or editing a value keeps
# them (printed details written on: the Correction column says 1 whatever the sheet's status; owner, 11 November
# 2026; runstore.load_run). A letter settled by another value (ADR-062) is one too.
INFORMATION = frozenset({"pr_marked", "hw_hint"})
# The notes a column of their own says (Correction): left out of Review Notes (export.notes_for).
OWN_COLUMN = frozenset({"pr_marked"})

DIGIT_KINDS = {"id", "numeric", "date", "integer"}

_BLANK = object()
_MULTI = object()


def issue(column: str, code: str, detail: str = "") -> Dict[str, str]:
    text = ISSUE_TEXT.get(code, code)
    return {"col": column, "code": code, "msg": f"{text}{': ' + detail if detail else ''}"}


def flags_marks(field: Dict[str, Any]) -> bool:
    """Whether a bubble field's unclear, light and double marks go to review (the drawer's "Flag
    for review", ``flagUnclear``; off for a paper type the barcode also gives: owner, 4 November 2026).
    Off, the bubbles are still read and written; a required blank, an incomplete code and the
    expected format are still checked."""
    return field.get("flagUnclear") is not False


def _stat(stats: Dict[str, Any], label: str) -> Tuple[int, float, bool, bool, bool, bool, bool, bool]:
    """(marked, margin, stroke, light, unsure, centre, decided, alike) of a field label.

    Missing light/unsure/centre/decided/alike values in older stats are False. A decided
    label was answered by the marking policy (Second mark "Decide", src/engine/decide.py)
    and raises no flag but a required blank.
    ``alike``: read blank with every bubble alike, so never unclear (src/engine/marks.py BLANK_ALIKE).
    """
    value = stats.get(label)
    if not value:
        return 0, 999.0, False, False, False, False, False, False
    marked, margin, stroke = value[0], value[1], value[2]
    light = len(value) > 3 and bool(value[3])
    unsure = len(value) > 4 and bool(value[4])
    centre = len(value) > 5 and bool(value[5])
    decided = len(value) > 6 and bool(value[6])
    alike = len(value) > 7 and bool(value[7])
    return int(marked), float(margin), bool(stroke), light, unsure, centre, decided, alike


def _light_detail(level_label: str, positions: Optional[List[int]] = None) -> str:
    reason = f"read because Light marks is set to {level_label}"
    if positions:
        return f"position {', '.join(map(str, positions))}, {reason}"
    return reason


def _assemble_joined(
    field: Dict[str, Any],
    response: Dict[str, str],
    stats: Dict[str, Any],
    low_margin: float,
    issues: List[Dict[str, str]],
    level_label: str,
) -> str:
    column = join_column(field)
    join = field.get("join") or {}
    labels = engine_labels(field)
    literals = {int(key): value for key, value in (join.get("literals") or {}).items()}
    parts: List[Any] = []
    unclear = False
    multi_positions = []
    light_positions = []
    centre_positions = []
    for index, label in enumerate(labels):
        if index in literals:
            parts.append(("lit", literals[index]))
        marked, margin, _stroke, light, unsure, centre, decided, alike = _stat(stats, label)
        if marked == 0:
            parts.append(("val", _BLANK))
        elif marked > 1 and not field.get("multi"):
            # An ID, name or date position holds one character even when the policy decided it.
            parts.append(("val", _MULTI))
            multi_positions.append(index + 1)
        else:
            parts.append(("val", str(response.get(label, ""))))
        if decided:
            continue
        if centre and marked > 0:
            centre_positions.append(index + 1)
        elif light and marked > 0:
            light_positions.append(index + 1)
        elif margin < low_margin and not alike:
            unclear = True
        unclear = unclear or unsure
    if len(labels) in literals:
        parts.append(("lit", literals[len(labels)]))

    value_parts = [part for part in parts if part[0] == "val"]
    if all(part[1] is _BLANK for part in value_parts):
        if field.get("required"):
            issues.append(issue(column, "blank"))
        return ""

    if join.get("trim", True):
        # Keep everything between the first and last answered position;
        # leading/trailing blanks (and literals beyond them) are dropped.
        filled = [
            index
            for index, part in enumerate(parts)
            if part[0] == "val" and part[1] is not _BLANK
        ]
        parts = parts[filled[0] : filled[-1] + 1]

    blank_char = str(join.get("blank", "?"))
    multi_char = str(join.get("multi", "*"))
    text_parts = []
    internal_blanks = 0
    for kind, piece in parts:
        if kind == "lit":
            text_parts.append(piece)
        elif piece is _BLANK:
            internal_blanks += 1
            text_parts.append(blank_char)
        elif piece is _MULTI:
            text_parts.append(multi_char)
        else:
            text_parts.append(piece)
    value = "".join(text_parts)
    if field["kind"] == "alpha":
        value = re.sub(r"\s+", " ", value).strip()
    flagged = flags_marks(field)
    if multi_positions and flagged:
        issues.append(issue(column, "multi", "position " + ", ".join(map(str, multi_positions))))
    if internal_blanks and field["kind"] in DIGIT_KINDS:
        issues.append(issue(column, "incomplete", "blank position inside the value"))
    if unclear and not multi_positions and flagged:
        issues.append(issue(column, "low_conf"))
    if light_positions and flagged:
        issues.append(issue(column, "light_mark", _light_detail(level_label, light_positions)))
    if centre_positions and flagged:
        issues.append(issue(column, "centre_mark", "position " + ", ".join(map(str, centre_positions))))
    pattern = field.get("pattern")
    if pattern and value and not multi_positions and not re.fullmatch(pattern, value):
        issues.append(issue(column, "invalid", f"'{value}' does not match the expected format"))
    return value


def _icr_format_applies(zone: Dict[str, Any]) -> bool:
    """Whether the reader checks the zone's expected value (a date needs digits in 8 or 6 boxes)."""
    value_format = zone.get("format")
    if value_format == "full":
        return True
    if isinstance(value_format, str) and value_format.startswith("date-"):
        return zone.get("charset", "digits") == "digits" and int(zone.get("boxes") or 0) in (6, 8)
    return False


def _icr_reasons(zone: Dict[str, Any], result: Dict[str, Any]) -> List[Tuple[str, str]]:
    """Review issues of a boxed-handwriting (ICR) zone: ``[(code, detail)]``.

    The reader lists its reasons in ``why`` (src/generic/icr.py compose_result).
    Unsure characters are flagged unless the author turned "Flag unclear
    handwriting" off; a zone with an expected format (a date, every box
    filled) is always checked against it, since the author asked for that.
    """
    why = result.get("why")
    if why is None:  # a result without reasons (older reader): unsure or not
        why = [("icr_low", "")] if result.get("low") else []
    flag_unclear = zone.get("flagUnclear", True)
    checked = _icr_format_applies(zone)
    reasons = []
    for code, detail in why:
        if code == "icr_low" or not checked:
            if not flag_unclear:
                continue
        reasons.append((str(code), str(detail)))
    return reasons


def assemble_values(
    meta: Dict[str, Any],
    response: Dict[str, str],
    stats: Dict[str, Any],
    zone_results: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[Dict[str, str], List[Dict[str, str]], List[str]]:
    """Return ``(values_by_column, issues, light_mark_columns)``.

    ``light_mark_columns``: labels read by the centre-ink (thin stroke)
    fallback. Values read only because of the template's Light marks setting
    get a ``light_mark`` issue instead of ``low_conf``, so they are checked.
    """
    values: Dict[str, str] = {}
    issues: List[Dict[str, str]] = []
    light: List[str] = []
    low_margin = float((meta.get("review") or {}).get("lowConfidenceMargin", DEFAULT_LOW_CONFIDENCE_MARGIN))
    level_label = LIGHT_MARK_LABELS[light_marks_level(meta)]
    grouped = {label for group in meta.get("groups", []) for label in group["labels"]}

    for field in meta.get("fields", []):
        if field.get("join") is not None:
            values[join_column(field)] = _assemble_joined(field, response, stats, low_margin, issues, level_label)
            continue
        flagged = flags_marks(field)
        for label in engine_labels(field):
            raw = str(response.get(label, field.get("emptyValue", "")))
            marked, margin, stroke, light_mark, unsure, centre_mark, decided, alike = _stat(stats, label)
            light_mark = light_mark and marked > 0
            centre_mark = centre_mark and marked > 0
            if label not in grouped:
                values[label] = raw
            if decided or not flagged:
                # The marking policy chose this answer (several marks give "AB"; nobody reviews it, owner,
                # 7 November 2026), or the field's "Flag for review" is off: nothing to check but a
                # required blank.
                if marked == 0 and field.get("required"):
                    issues.append(issue(label, "blank"))
                continue
            if marked > 1 and not field.get("multi"):
                issues.append(issue(label, "multi", raw))
            elif marked == 0 and field.get("required"):
                issues.append(issue(label, "blank"))
            if centre_mark:
                issues.append(issue(label, "centre_mark"))
            elif light_mark:
                issues.append(issue(label, "light_mark", _light_detail(level_label)))
            elif margin < low_margin and not (marked > 1 and not field.get("multi")) and not alike:
                issues.append(issue(label, "low_conf"))
            if unsure and not any(item["col"] == label and item["code"] in ("multi", "low_conf") for item in issues):
                issues.append(issue(label, "low_conf"))
            if stroke:
                light.append(label)

    for group in meta.get("groups", []):
        values[group["column"]] = "".join(str(response.get(label, "")) for label in group["labels"])

    for zone in meta.get("zones", []):
        result = (zone_results or {}).get(zone["id"]) or {}
        if zone["kind"] in ("barcode", "qr"):
            values[zone["name"]] = str(result.get("v", ""))
            if not result.get("ok") and zone.get("required"):
                issues.append(issue(zone["name"], "unread"))
        elif zone["kind"] == "icr":
            values[zone["name"]] = str(result.get("v", ""))
            reasons = _icr_reasons(zone, result)
            issues.extend(issue(zone["name"], code, detail) for code, detail in reasons)
            if not reasons and zone.get("required") and not result.get("v"):
                issues.append(issue(zone["name"], "blank"))
        elif zone["kind"] == "handwriting":
            outputs = result.get("values") or {}
            for output in zone["outputs"]:
                values[output["name"]] = str(outputs.get(output["name"], ""))
        elif zone["kind"] == "image":
            values[zone["name"]] = str(result.get("v", ""))

    ordered = {column: values.get(column, "") for column in output_columns(meta)}
    return ordered, issues, light


def legacy_values(template, response: Dict[str, str]) -> Dict[str, str]:
    """Exactly the established engine output for templates without ``crator``."""
    joined = template.joined_answers(response)
    return {column: str(joined.get(column, "")) for column in template.output_columns}


def sheet_status(issues: Iterable[Dict[str, str]], error: bool = False) -> str:
    if error:
        return "error"
    return "review" if any(item.get("code") not in INFORMATION for item in issues) else "ok"
