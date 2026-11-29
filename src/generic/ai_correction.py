"""AI's verdict on a sheet's correction window (SilverZone, ADR-066).

The owner, 23 November 2026, after the clean test (WP-AI's measurement): a sheet's Correction is Gemini's verdict on its
printed-details window, for the sheets the local finder sends (a mark of the size floor anywhere in the window:
``correction.FLAG_KEY`` in the record row, the bubble reading's); 0 for the others (the local check finds nothing on
them either); the local check's own answer when no AI is used for the run or Google gives no answer for the sheet.

What is sent, one request a sheet beside the contact box's own (never in it: that request stays as it was): the
window of the template's first correction window set "Check with AI" (``ai``), cut from the scan in colour with the
straightening the run recorded (an upside-down sheet's turn is in it), one pixel per template unit
(``printed_check.page_crop``), JPEG quality 88, and the prompt and settings measured on the clean test (WP-AI's frozen
prompt v3, ``PROMPT``, ``generation_config``; tests/fixtures/ai_correction_v3.json holds that request, byte for byte).
The answer is ``{"kind": ..., "correction": true | false, "fields": [...]}``; ``correction`` decides. AI copies no
text of the window.

The verdict is kept on the sheet's handwriting row (``correction.AI_KEY``), laid over with the contact answers in the
same write (``ai_batch.merge_answers``); ``correction.sheet_state`` takes it where it is.

**The corrected values** (owner, 29 November 2026; ADR-068): for a sheet whose verdict above is "marked", a second
request of its own asks for the WHOLE corrected value of five details (name, class, section, subject, parent's name),
each with a clear flag (``values_request``: the very same picture as the verdict's request, ``VALUES_PROMPT``, values
round 2 frozen as sha256 919e2c66). It is
sent only when the template's window names value columns (print boxes with ``detail`` and ``column``,
``correction.value_columns``). Its answer never changes the verdict (the Correction column): it fills the value columns
(``correction.lay_values``), and a detail it cannot read for sure is named in Handwriting To Check.
"""

from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

if TYPE_CHECKING:
    import numpy as np

# A manifest entry and a part of a Google batch that hold correction requests (ai_batch); a request's key is the
# sheet's own key with this ending ("s12" -> "s12c").
KIND = "correction"
KEY_END = "c"
JPEG_QUALITY = 88
OUTPUT_TOKENS = 200
# Measured on the clean test (WP-AI, 23 November 2026): tokens of one request.
TOKENS_IN, TOKENS_OUT = 1738, 28

KINDS = ['written', 'filled', 'note', 'overwrite', 'strike', 'circle', 'none']
FIELDS = ['name', 'parent', 'school', 'class', 'section', 'serial', 'subject', 'paper_type', 'code', 'other']

PROMPT = """The picture is the top part of a scanned answer sheet: a box of PRINTED student details.
Red printed words are labels (SCHOOL, PARTICIPANT'S NAME, CLASS, SECTION, SERIAL NO., SUBJECT, SUBJECT/SCHOOL CODE,
CLASS/SEC/SERIAL NO., PAPER TYPE). The black print under or after them holds the details: school name and city,
the participant's name, class, section, serial number, subject, two codes, paper type, often a parent's name.
Barcodes and a printed dot at the top right are print too. A detail may be printed as a dash or left blank.
On some sheets nothing was printed (a blank form) and the details were written in by hand: that is a
correction too (filled).

Question: did someone mark a CORRECTION by hand on these printed details? It is a correction when you see any of:
- written: handwritten letters or digits beside, above, below or in place of a printed detail;
- filled: a detail written by hand where the print shows nothing, a dash or a blank. This includes a
  blank form whose details were all written in by hand instead of printed, and a single letter or digit
  written on or beside a printed dash: handwritten details always count, even when they look like the
  normal way of filling in a form;
- note: any other handwriting in the box (a word, numbers, a signature, rough work);
- overwrite: handwriting over printed characters, or printed characters inked out or scribbled over;
- strike: a line (straight or curved) drawn through printed text, roughly along the line of text, crossing at least two characters
  (or most of a value of 1 to 3 characters), or an X over a value;
- circle: a circle, oval, box or brackets drawn round a printed detail.
It is NOT a correction when the only hand-made marks are: ticks or check marks; a line under printed text with
nothing written; stray lines, dots, arcs, loops, scratches or doodles in which you cannot see letters or digits (also a stroke that touches or
crosses one letter steeply, or starts or ends at a letter); smudges, stains, folds or show-through from the back;
faint pencil traces that are not letters; scanner lines or streaks; marks at the paper's edge or punch holes;
printing that is bold, doubled, shifted or overlapping the red labels.
Printed text is never handwriting. Handwriting counts even when small, faint or in pencil, if you can see that
it is letters or digits.

Answer as JSON: "kind" = the main kind of correction seen (written, filled, note, overwrite, strike,
circle), or "none"; "correction" = true or false; "fields" = the details concerned (name, parent, school, class,
section, serial, subject, paper_type, code, other), empty when there is no correction. Do not copy any text."""


def generation_config() -> Dict[str, Any]:
    """The request's settings, in the order measured: temperature 0, the answer's form, minimal thinking."""
    return {
        "temperature": 0,
        "maxOutputTokens": OUTPUT_TOKENS,
        "responseMimeType": "application/json",
        "responseJsonSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(KINDS)},
                "correction": {"type": "boolean"},
                "fields": {"type": "array", "items": {"type": "string", "enum": list(FIELDS)}},
            },
            "required": ["kind", "correction", "fields"],
            "additionalProperties": False,
        },
        "thinkingConfig": {"thinkingLevel": "minimal"},
    }


def ai_window(meta: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The template's window sent to AI: its first correction window set "Check with AI" (a printed-details zone of a
    template made before is never: the prompt is written for the correction window); None when there is none."""
    from src.generic.correction import windows

    for window in windows(meta):
        if window.get("ai") is True and not window.get("legacy"):
            return window
    return None


def asked(sheet: Dict[str, Any]) -> bool:
    """Is this sheet's window sent to AI: the check ran on it and the finder found a mark (``FLAG_KEY``), and it is not
    a sheet the team verified or one that could not be read."""
    from src.generic.correction import CLEAN, FLAG_KEY, MARKED, ROW_KEY

    return (sheet.get(FLAG_KEY) is True and sheet.get(ROW_KEY) in (MARKED, CLEAN) and not sheet.get("verified")
            and sheet.get("status") != "error")


def request_key(sheet_key: str) -> str:
    return f"{sheet_key}{KEY_END}"


def is_key(key: str) -> bool:
    return str(key).endswith(KEY_END)


def window_picture(image: "np.ndarray", page_to_original: "np.ndarray", window: Dict[str, Any]) -> "np.ndarray":
    """The window of one scan (``image``: in colour) at one pixel per template unit, white outside the scan."""
    from src.generic.printed_check import page_crop

    return page_crop(image, page_to_original, window["rect"])


def request(picture: "np.ndarray") -> Dict[str, Any]:
    """The ``generateContent`` body for one window picture: the frozen prompt, then the picture."""
    import cv2

    ok, encoded = cv2.imencode(".jpg", picture, [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY])
    if not ok:
        from src.generic.handwriting import HandwritingError

        raise HandwritingError("Could not encode the correction window's picture")
    data = base64.b64encode(encoded.tobytes()).decode("ascii")
    return {
        "contents": [{"role": "user", "parts": [{"text": PROMPT}, {"inlineData": {"mimeType": "image/jpeg", "data": data}}]}],
        "generationConfig": generation_config(),
    }


def parse(envelope: Any) -> Dict[str, Any]:
    """AI's verdict from one answer: ``{"state": "marked" | "clean", "kind": ...}``. Raises ``HandwritingError`` (its
    words never hold the key) when the answer has no verdict."""
    from src.generic.correction import CLEAN, MARKED
    from src.generic.handwriting import HandwritingError

    reason = ""
    try:
        candidate = envelope["candidates"][0]
        reason = str(candidate.get("finishReason") or "")
        parts = candidate.get("content", {}).get("parts") or []
        text = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict) and not part.get("thought")).strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:].strip()
        payload = json.loads(text)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        cut = reason and reason != "STOP"
        raise HandwritingError(f"The AI reader returned an unreadable answer{f' ({reason})' if cut else ''}") from None
    verdict = payload.get("correction") if isinstance(payload, dict) else None
    if not isinstance(verdict, bool):
        raise HandwritingError("The AI reader returned no verdict on the correction window")
    kind = str(payload.get("kind") or "")
    found = {"state": MARKED if verdict else CLEAN, "kind": kind if kind in KINDS else ""}
    # The details AI says the correction concerns (ADR-068: a detail of the value columns it names that the values
    # request gives nothing for is named in Handwriting To Check, ``lay_values``). Kept only for a sheet it marks.
    fields = payload.get("fields") if verdict else None
    if isinstance(fields, list) and any(field in FIELDS for field in fields):
        found["fields"] = [str(field) for field in fields if field in FIELDS]
    return found


def lay_over(row: Dict[str, Any], verdict: Dict[str, Any]) -> None:
    """Keep AI's verdict on the sheet's handwriting row (in place). A verdict laid over again (the same answer, a stop
    before it was noted) keeps the values already read for it."""
    from src.generic.correction import AI_KEY

    earlier = row.get(AI_KEY) if isinstance(row.get(AI_KEY), dict) else {}
    row[AI_KEY] = {"state": verdict["state"], "kind": verdict.get("kind") or "", **({"fields": list(verdict["fields"])} if verdict.get("fields") else {})}
    if verdict["state"] == "marked" and earlier.get("state") == "marked":
        row[AI_KEY].update({key: earlier[key] for key in VALUE_KEYS if key in earlier})


# ------------------------------------------------------------------------------------------------ the corrected values

# A manifest entry and a part of a Google batch that hold values requests; a request's key: "s12" -> "s12v".
VALUES_KIND = "correction-values"
VALUES_KEY_END = "v"
# The details the values request asks for: a print box's ``detail`` (fields.PRINT_BOX_DETAILS is this list).
DETAILS = ("name", "class", "section", "subject", "parent")
VALUES_OUTPUT_TOKENS = 400
# A value longer than this is not a detail of the window: not shown (unclear).
VALUE_LIMIT = 120
# The keys of AI's values on the sheet's handwriting row, beside the verdict (``AI_KEY``).
VALUE_KEYS = ("values", "unclear", "unclearByVerdict", "valuesRead")
# A detail's answer, in the order AI gives it (values round 2, frozen as sha256 919e2c66; ADR-068): the detail as
# printed, the handwriting that belongs to it (and where it goes), whether it was corrected, the whole value, clear.
# ``printed`` and ``written`` help AI read; only ``corrected``, ``value`` and ``clear`` are taken (``parse_values``).
VALUE_ANSWER_KEYS = (("printed", "string"), ("written", "string"), ("corrected", "boolean"), ("value", "string"), ("clear", "boolean"))

VALUES_PROMPT = """The picture is the top part of a scanned answer sheet: a box of student details. Red printed words are labels
(SCHOOL, PARTICIPANT'S NAME, CLASS, SECTION, SERIAL NO., SUBJECT, SUBJECT/SCHOOL CODE, CLASS/SEC/SERIAL NO., PAPER
TYPE). The details are usually machine-printed in black after or under their labels, all in one even typeface: school
name and city, the participant's name, class, section, serial number, subject, two codes, paper type, often "Parent:"
and a parent's name. On some sheets nothing is printed after the labels (a blank form) and the details are written in
by hand. Print is one machine typeface: every letter of a kind the same shape and size, on a straight line.
Handwriting (pen or pencil, blue, grey or black, often in neat capitals) has letters that vary in shape, size and
slope: it is never print, however neat it is.

Someone wrote by hand on this box. Look at five details one by one: "name" (the participant's name), "class",
"section", "subject" (the whole subject line) and "parent" (the parent's name after "Parent:", without that word; both
lines as one value when it runs on to a second line). For each give, in this order:
- "printed": only the machine-printed text of the detail, exactly as printed ("" when nothing is printed there, "-" for
  a printed dash). Never put handwriting here.
- "written": only the handwriting that belongs to this detail (on, over, above, below or beside its print, or in its
  place on a blank form), exactly as written, letter by letter; when it changes only a part of the print, also say
  which part it replaces or where it is inserted (like "R over the Y", "H above a caret after the K", "NIVAR over
  KORLAN"); "" when there is none. Handwriting beside the name that gives the class, section, school or a code belongs
  to those, not to the name.
- "corrected": true when that handwriting changes, completes, replaces or fills in the detail: a line through it,
  letters or words written over, above, below or beside it that change it, a letter inserted with a caret, a value
  written where nothing or a dash is printed, a note that states its value, a circle round it. On a blank form every
  one of the five that is written by hand is corrected. The same value written again beside the print is corrected
  too. False when the detail has no handwriting of its own: a printed detail with no writing on or beside it is not
  corrected, even when other details on the sheet are written by hand. A tick, an underline, a stray mark, shading
  inside printed letters, a copy of a code or number written beside a detail (like 4410272C05, the codes or a roll
  number copied next to the name) and handwriting about something else (the school, the serial number, the paper type,
  a code, a status word, a signature, rough work, numbers in the margins) correct none of the five.
- "value": when corrected, the WHOLE detail as it should read after the correction. Start from the printed detail
  exactly as printed and apply the handwriting: replace each struck, blotted or overwritten character or word by what
  is written for it, in its own place; insert added letters and words where they go; drop struck words that have
  nothing written for them; keep every printed word and letter that is not struck or replaced. A struck or overwritten
  part is never kept, and a written letter is never just added at the end. Only when the handwriting replaces the
  whole detail (all of it struck, or a complete new value written for it), or fills in a blank or a printed dash, give
  the handwriting alone: a new first name written for a printed first name keeps the printed surname. Examples:
  printed TAVISH MORVETH with OLVEN written over MORVETH gives TAVISH OLVEN; printed KORLAN DESHVI with KORLAN struck
  and NIVAR written above it gives NIVAR DESHVI (not NIVAR); printed MERUVA with an I written over the U gives MERIVA
  (not MERUIVA, not MERUVAI); printed VELARI with an L written above a caret after the L gives VELLARI; printed
  section A struck with B written beside it gives B (not AB); a letter written on a printed section dash gives that
  letter; printed class 007 with an 8 written over its last digit gives 008, and a separate 8 written to replace it
  gives 8; printed subject MATHS-INTERNATIONAL OLYMPIAD OF MATHEMATICS with MATHS struck and SCIENCE written above it
  gives SCIENCE-INTERNATIONAL OLYMPIAD OF MATHEMATICS. Copy the handwriting letter by letter: keep its spelling,
  doubled letters and spaces, never change it into a more usual name. A class is written as on the sheet (digits,
  Roman numerals, or like 7TH) and never holds the section letter. A section is a letter or a short group name:
  never digits, never a subject, never with the class or the serial number added. Write capital letters with single
  spaces. When your value is the same as the print, a change has been missed: look again at what the handwriting
  changes. "" when not corrected;
- "clear": true only when you can read every character of the value for sure. False when a letter or digit could be
  read two ways, when the writing is faint, smudged, cut off or written over, and when the marks only show that the
  detail is wrong (a circle round it, a line through it) with nothing written for it: then the value is "". True when
  not corrected.

Answer as JSON with the keys "name", "class", "section", "subject" and "parent", each holding "printed", "written",
"corrected", "value" and "clear"."""


def values_generation_config() -> Dict[str, Any]:
    """The values request's settings: temperature 0, the answer's form (every detail answered, so none is passed over;
    ``VALUE_ANSWER_KEYS`` in their order), minimal thinking (as the verdict's)."""
    # Each detail's print first, then its handwriting and where it goes, then the verdict and the whole value (values
    # round 2: answering in this order told a blank form's neat capitals from print and kept the printed words).
    item = {"type": "object",
            "properties": {key: {"type": kind} for key, kind in VALUE_ANSWER_KEYS},
            "required": [key for key, _kind in VALUE_ANSWER_KEYS], "additionalProperties": False}
    return {
        "temperature": 0,
        "maxOutputTokens": VALUES_OUTPUT_TOKENS,
        "responseMimeType": "application/json",
        "responseJsonSchema": {"type": "object", "properties": {detail: item for detail in DETAILS},
                               "required": list(DETAILS), "additionalProperties": False},
        "thinkingConfig": {"thinkingLevel": "minimal"},
    }


def values_key(sheet_key: str) -> str:
    return f"{sheet_key}{VALUES_KEY_END}"


def values_request_from(body: Dict[str, Any]) -> Dict[str, Any]:
    """The values request for the sheet whose verdict request is ``body`` (``request``): the very same picture, the
    values text and settings. Made from the packed verdict request, so the picture is never cut or encoded again."""
    picture = next(part for part in body["contents"][0]["parts"] if isinstance(part, dict) and "inlineData" in part)
    return {
        "contents": [{"role": "user", "parts": [{"text": VALUES_PROMPT}, {"inlineData": dict(picture["inlineData"])}]}],
        "generationConfig": values_generation_config(),
    }


def values_request(picture: "np.ndarray") -> Dict[str, Any]:
    """The values request for one window picture (``values_request_from(request(picture))``)."""
    return values_request_from(request(picture))


def _answer_payload(envelope: Any) -> Tuple[Any, str]:
    """(the JSON of one answer, its finish reason); raises ``HandwritingError`` when it is not JSON."""
    from src.generic.handwriting import HandwritingError

    reason = ""
    try:
        candidate = envelope["candidates"][0]
        reason = str(candidate.get("finishReason") or "")
        parts = candidate.get("content", {}).get("parts") or []
        text = "".join(str(part.get("text") or "") for part in parts if isinstance(part, dict) and not part.get("thought")).strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:].strip()
        return json.loads(text), reason
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        cut = reason and reason != "STOP"
        raise HandwritingError(f"The AI reader returned an unreadable answer{f' ({reason})' if cut else ''}") from None


def clean_value(detail: str, value: Any) -> str:
    """One value as shown: spaces collapsed, capitals (the details are printed in capitals); a parent's name loses a
    "Parent:" AI copied with it."""
    text = " ".join(str(value or "").split()).upper()
    if detail == "parent" and text.startswith("PARENT:"):
        text = text[len("PARENT:"):].strip()
    return text


def parse_values(envelope: Any) -> Dict[str, Any]:
    """AI's corrected values from one answer of the values request: ``{"values": {detail: value}, "unclear": [detail],
    "found": n}`` (``found``: the details AI said were corrected; 0 = none of the five, the correction is elsewhere).
    A corrected detail is unclear when AI says so, gives no value or one over ``VALUE_LIMIT`` characters. Raises
    ``HandwritingError`` (no key in its words) when the answer does not say, for every one of the five, whether it was
    corrected (a part of an answer is no answer: the batch reads it again at once; then the columns stay blank).

    Each detail's ``printed`` and ``written`` (``VALUE_ANSWER_KEYS``) are AI's own working: never taken, whatever they
    hold, and an answer without them (asked by a build before values round 2, merged after the update) reads the same."""
    from src.generic.handwriting import HandwritingError

    payload, _reason = _answer_payload(envelope)
    if not isinstance(payload, dict) or not all(isinstance(payload.get(detail), dict) and isinstance(payload[detail].get("corrected"), bool)
                                                for detail in DETAILS):
        raise HandwritingError("The AI reader returned no corrected values")
    values: Dict[str, str] = {}
    unclear: List[str] = []
    found = 0
    for detail in DETAILS:
        item = payload[detail]
        if item["corrected"] is False:
            continue
        found += 1
        value = clean_value(detail, item.get("value"))
        if item.get("clear") is True and value and len(value) <= VALUE_LIMIT:
            values[detail] = value
        else:
            unclear.append(detail)
    return {"values": values, "unclear": unclear, "found": found}


def lay_values(row: Dict[str, Any], parsed: Dict[str, Any]) -> bool:
    """Keep AI's corrected values on the sheet's handwriting row beside its verdict (in place). Only on a sheet whose
    verdict there is "marked" (the values never make or change a Correction); False when there is none.

    A detail the verdict says the correction concerns (its ``fields``) that the values request gives no value for is
    unclear too (ADR-068, measured on the DEV sets: such a detail is nearly always a correction the values request did
    not see; naming it lets the team look instead of losing it silently). ``VALUES_NOT_READ`` (no answer at all) names
    them the same way, and never replaces values that were read."""
    from src.generic.correction import AI_KEY

    verdict = row.get(AI_KEY)
    if not isinstance(verdict, dict) or verdict.get("state") != "marked":
        return False
    if parsed.get("notRead") and verdict.get("valuesRead"):
        return False  # ``VALUES_NOT_READ`` never replaces values that were read
    values = dict(parsed.get("values") or {})
    unclear = list(parsed.get("unclear") or [])
    concerned = [detail for detail in DETAILS if detail in (verdict.get("fields") or []) and detail not in values and detail not in unclear]
    verdict["values"] = values
    verdict["unclear"] = [detail for detail in DETAILS if detail in unclear or detail in concerned]
    if concerned:
        verdict["unclearByVerdict"] = concerned
    else:
        verdict.pop("unclearByVerdict", None)
    verdict["valuesRead"] = not parsed.get("notRead")
    return True


# What is laid where the values request got no answer at all (ADR-068 decision 10: Google failed it and the at-once read
# too, or the batch was cancelled between its two rounds): no value, and so the details AI's verdict named among the five
# are named unclear, as the safeguard of ``lay_values`` names them; ``valuesRead`` stays false.
VALUES_NOT_READ: Dict[str, Any] = {"values": {}, "unclear": [], "found": 0, "notRead": True}
