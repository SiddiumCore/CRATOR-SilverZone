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
"""

from __future__ import annotations

import base64
import json
from typing import TYPE_CHECKING, Any, Dict, Optional, Sequence, Tuple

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
    return {"state": MARKED if verdict else CLEAN, "kind": kind if kind in KINDS else ""}


def lay_over(row: Dict[str, Any], verdict: Dict[str, Any]) -> None:
    """Keep AI's verdict on the sheet's handwriting row (in place)."""
    from src.generic.correction import AI_KEY

    row[AI_KEY] = {"state": verdict["state"], "kind": verdict.get("kind") or ""}
