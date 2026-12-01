"""A doubtful letter of an e-mail address settled by the parent's name (ADR-062; owner, 14 November 2026: "Ai can take
reference from that, a little bit, but not sway by it").

A handwriting value of kind E-mail address may name another value of the same zone set to AI that lends it a hint
(``hintFrom`` in the template, e.g. the parent's name). After AI has read the sheet (the unsure pass or a Google batch,
``handwriting.merge_ai_answer``), ONE letter of AI's e-mail is replaced by the letter the parent's name has at that
place only when three readings agree that this is the doubtful letter:

* AI was sure of the e-mail and of the name, and the name is one person (no "/", "&", "+", "and", comma);
* a word of 5+ letters of AI's name fits the part before the @ in exactly one place, with exactly one letter
  different, the two letters a known look-alike pair (``LOOKALIKE``), every other letter of the word equal;
* the offline reader read AI's letter there too, but hesitated (below ``DOUBT_BELOW``) with the name's letter among
  its other readings of that letter (at least ``SECOND_AT_LEAST``): ``letter_doubts``, kept in the offline row.

Never a letter added or dropped, never a digit, a dot or anything after the @; at most one change per value. Every
change is kept in the row (``hints``) and written in Review Notes (``note``, issue ``hw_hint``: a note, not a
problem, never in Handwriting To Check). Measured on the owner's three batches (1,370 sheets where it could act, with
real AI readings): 7 changes, 7 right, none on 300+ control sheets; AI told the same in its instructions made 10
e-mails worse (rejected). Without ``hintFrom`` nothing here runs and nothing is recorded.

Standard library and numpy only.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DOUBT_BELOW = 0.90  # = handwriting_local.LOW_CONFIDENCE (a test pins it): a letter read below it is a doubtful one
SECOND_AT_LEAST = 0.05  # another letter the offline reader saw there, at least this sure
MIN_WORD = 5  # a word of the name shorter than this lends nothing
NOTE_CODE = "hw_hint"
HINTED_KIND = "email"
# The offline reader's text kind for an e-mail value that takes a hint (``reader_charsets``): read as "email", and its
# lines also keep their doubtful letters. Every other e-mail value is read as before, at no cost (WP-D's review,
# 14 November 2026: the doubts of every e-mail line had sent lines back from the graphics card for nothing).
HINTED_CHARSET = "email_hint"

# Letters that look alike in handwriting (both ways), letters only: the pairs of the measurement (ADR-062).
LOOKALIKE = frozenset(frozenset(pair) for pair in (
    "cs", "uv", "nh", "ao", "ce", "il", "gq", "nu", "rv", "au", "ae",
    "bh", "gy", "ft", "hk", "jy", "ij", "co", "nr", "mn", "vy", "lt",
))
_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyz")
# Each letter's look-alikes: the only other readings of a doubtful letter worth keeping.
_PARTNERS = {letter: sorted(other for pair in LOOKALIKE if letter in pair for other in pair if other != letter) for letter in _LETTERS}
_TITLES = frozenset({"mr", "mrs", "ms", "miss", "dr", "shri", "sri", "smt", "late", "er", "prof", "adv", "capt", "col"})


# ------------------------------------------------------------------ the template


def keep_hint_from(zone: Dict[str, Any], raw_outputs: Sequence[Any], cleaned: List[Dict[str, Any]]) -> None:
    """``fields.normalize_zone``: keep a value's ``hintFrom`` (in place on ``cleaned``) only where it can work: an
    e-mail value with its own box (the offline reader reads it) in a zone set to AI, naming another value of the same
    zone (AI reads both in one request). Anything else is dropped, never refused."""
    names = [item["name"] for item in cleaned]
    for raw, item in zip(raw_outputs, cleaned):
        item.pop("hintFrom", None)
        lender = str(raw.get("hintFrom") or "").strip() if isinstance(raw, dict) else ""
        if (lender and lender != item["name"] and lender in names and zone.get("engine") == "gemini"
                and not zone.get("printed") and item.get("rect") is not None
                and str(item.get("charset") or zone.get("charset") or "text") == HINTED_KIND):
            item["hintFrom"] = lender


def hint_columns(meta: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """``{e-mail column: the column that lends it a hint}`` of a normalised template (``crator``)."""
    found: Dict[str, str] = {}
    for zone in (meta or {}).get("zones") or []:
        if zone.get("kind") != "handwriting":
            continue
        for output in zone.get("outputs") or []:
            if isinstance(output, dict) and output.get("hintFrom") and output.get("name"):
                found[str(output["name"])] = str(output["hintFrom"])
    return found


def reader_charsets(targets: Sequence[Tuple[str, Any, str]], hinted: Iterable[str]) -> List[str]:
    """The offline reader's text kind of each value (``handwriting.LocalZoneReader``; ``targets``: ``(column, rect,
    kind)``): HINTED_CHARSET for an e-mail value that takes a hint, its own kind for every other value."""
    wanted = set(hinted)
    return [HINTED_CHARSET if name in wanted and kind == HINTED_KIND else kind for name, _rect, kind in targets]


# ------------------------------------------------------------------ the offline reader's doubtful letters


class CharProbs(list):
    """A line's character probabilities (a plain list to everything that reads them), which for an e-mail line also
    carry its doubtful letters (``doubts``: ``(index in the text, letter read, other letters)``) and how close the line
    is to one of those decisions (``doubt_margin``, for ``handwriting_local.near_decision``: the graphics card's
    reading must record exactly the processor's doubts, ADR-059)."""

    doubts: Tuple[Tuple[int, str, str], ...] = ()
    doubt_margin: float = float("inf")


class HintedOutputs(list):
    """The outputs of HINTED_CHARSET's table (``handwriting_local._charset_table``): the e-mail table's letters, one for
    one; ``decode_merged`` keeps the doubtful letters of a line read with it (``keeps_doubts``)."""


def keeps_doubts(outputs: Sequence[str]) -> bool:
    """Whether a line decoded with a table of these outputs keeps its doubtful letters: HINTED_CHARSET's only."""
    return isinstance(outputs, HintedOutputs)


def letter_doubts(merged: Any, best: Any, group_ids: Any, outputs: Sequence[str], char_p: Sequence[float]) -> CharProbs:
    """``char_p`` of an e-mail line as ``CharProbs`` with its doubtful letters. A letter is doubtful when it was read
    below DOUBT_BELOW and has look-alikes (``LOOKALIKE``: the rule never uses any other letter); its other letters are
    its look-alikes at least SECOND_AT_LEAST sure at the frame where it was read best. ``doubt_margin``: the smallest
    distance of the line to these decisions (a letter with look-alikes against DOUBT_BELOW; a look-alike against
    SECOND_AT_LEAST; which frame is the best, two frames of the letter about as sure); a letter without look-alikes
    decides nothing, so it adds none (the graphics card's guard reads fewer lines again). The first margin is the
    reader's own guard against LOW_CONFIDENCE while the two are equal, and holds by itself should either move.
    ``merged``/``best``/``group_ids`` as ``decode_merged`` has them; runs of frames are its characters, one for one."""
    import numpy as np

    out = CharProbs(char_p)
    runs: List[List[int]] = []
    prev = -1
    for t, k in enumerate(best.tolist()):
        g = int(group_ids[k])
        if g != 0 and g != prev:
            runs.append([t, t + 1])
        elif g != 0:
            runs[-1][1] = t + 1
        prev = g
    column_of = {outputs[g - 1]: j for j, g in enumerate(group_ids.tolist()) if g > 0 and outputs[g - 1] in _LETTERS}
    doubts: List[Tuple[int, str, str]] = []
    margin = float("inf")
    for index, (start, end) in enumerate(runs):
        col = int(best[start])
        chosen = outputs[int(group_ids[col]) - 1]
        seg = merged[start:end, col]
        frame = start + int(seg.argmax())
        partners = [column_of[other] for other in _PARTNERS.get(chosen, ()) if other in column_of]
        if not partners:
            continue  # only a letter with look-alikes can be settled (and only by one of them)
        read = float(seg.max())
        margin = min(margin, abs(read - DOUBT_BELOW))  # doubtful or not: a decision of its own
        if not read < DOUBT_BELOW:
            continue
        if end - start > 1:
            top_two = np.partition(seg, len(seg) - 2)[-2:]
            margin = min(margin, float(top_two[1] - top_two[0]))
        row = merged[frame]
        others = []
        for j in partners:
            value = float(row[j])
            margin = min(margin, abs(value - SECOND_AT_LEAST))
            if value >= SECOND_AT_LEAST:
                others.append(outputs[int(group_ids[j]) - 1])
        if others:
            doubts.append((index, chosen, "".join(sorted(others))))
    out.doubts = tuple(doubts)
    out.doubt_margin = margin
    return out


def row_doubts(lines: Iterable[Tuple[str, Sequence[float]]]) -> Optional[Dict[str, Any]]:
    """An e-mail box's doubtful letters over its lines (``assemble_rows``): ``{"raw": the lines' text joined,
    "at": [[index in raw, letter read, other letters], ...]}``, or None when there are none."""
    raw = ""
    at: List[List[Any]] = []
    for text, probs in lines:
        for index, chosen, others in getattr(probs, "doubts", ()):
            at.append([len(raw) + index, chosen, others])
        raw += text
    return {"raw": raw, "at": at} if at else None


def offline_doubts(targets: Sequence[Tuple[str, Any, str]], readings: Sequence[Dict[str, Any]], hinted: Iterable[str]) -> Dict[str, Any]:
    """The doubtful letters an offline row keeps (``doubts``): only for the values that take a hint (``hintFrom``),
    so a template without it records nothing new."""
    wanted = set(hinted)
    return {name: reading["doubts"] for (name, _rect, _kind), reading in zip(targets, readings)
            if name in wanted and reading.get("doubts")}


# ------------------------------------------------------------------ the rule


def name_parts(name: str) -> List[List[str]]:
    """The people written in a name reading ("A / B", "A & B", "A + B", "A and B", "A, B" are two), each as its
    lower-case words without titles."""
    groups = re.split(r"[/&+,]|\band\b", str(name or "").lower())
    out = []
    for group in groups:
        words = [w for w in re.split(r"[^a-z]+", group) if w and w not in _TITLES]
        if words:
            out.append(words)
    return out


def _align_equal(a: str, b: str) -> Dict[int, int]:
    """Positions of ``b`` mapped to the equal characters of ``a`` on a best edit alignment of the two."""
    n, m = len(a), len(b)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j - 1] + (a[i - 1] != b[j - 1]), d[i - 1][j] + 1, d[i][j - 1] + 1)
    mapping: Dict[int, int] = {}
    i, j = n, m
    while i > 0 and j > 0:
        if d[i][j] == d[i - 1][j - 1] + (a[i - 1] != b[j - 1]):
            if a[i - 1] == b[j - 1]:
                mapping[j - 1] = i - 1
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return mapping


def letter_from(email: str, name: str, doubts: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The one letter of ``email`` (AI's reading) that the parent's ``name`` (AI's reading) settles, or None.

    ``doubts``: the offline row's doubtful letters of this box (``row_doubts``). Returns ``{"value": the e-mail with
    that letter changed (its case kept), "at": its position, "was": AI's letter, "now": the name's letter, "word":
    the name's word}``. The caller has checked that AI was sure of both readings."""
    email = str(email or "")
    if not doubts or email.count("@") != 1 or len(name_parts(name)) != 1:
        return None
    local = email.split("@", 1)[0]
    letters = [(i, ch) for i, ch in enumerate(local.lower()) if ch in _LETTERS]
    text = "".join(ch for _i, ch in letters)
    if len(text) < MIN_WORD:
        return None
    raw = str(doubts.get("raw") or "").lower()
    doubtful = {int(at): (str(chosen), str(others)) for at, chosen, others in doubts.get("at") or []}
    mapping = _align_equal(raw, email.lower())
    seen = set()
    for word in name_parts(name)[0]:
        if len(word) < MIN_WORD or word in seen:
            continue
        seen.add(word)
        places = []
        for start in range(0, len(text) - len(word) + 1):
            diff = [k for k in range(len(word)) if text[start + k] != word[k]]
            if not diff:
                places = []  # the word is there as it is: nothing to settle with it
                break
            if len(diff) == 1:
                places.append((start, diff[0]))
        if len(places) != 1:
            continue
        start, k = places[0]
        position = letters[start + k][0]
        was, now = text[start + k], word[k]
        if frozenset((was, now)) not in LOOKALIKE:
            continue
        offline_at = mapping.get(position)
        found = doubtful.get(offline_at) if offline_at is not None else None
        if found is None or found[0] != was or now not in found[1]:
            continue
        letter = now.upper() if email[position].isupper() else now
        return {"value": email[:position] + letter + email[position + 1:], "at": position, "was": email[position],
                "now": letter, "word": word}
    return None


def settle(row: Dict[str, Any], values: Dict[str, str], uncertain: Sequence[str], replace: Sequence[str],
           hints: Optional[Dict[str, str]]) -> Dict[str, str]:
    """AI's answer for one sheet with the hinted values settled (a new dict; ``values`` is left as it is), for
    ``handwriting.merge_ai_answer``. The row's ``hints`` record each change and lose the entry of a value asked again
    without one; values not asked (corrected, or on a verified sheet) are never touched. The same answer laid over
    the same row twice gives the same result."""
    if not hints:
        return values
    asked = set(replace)
    unsure = set(uncertain)
    out = dict(values)
    applied = dict(row.get("hints") or {})
    doubts = row.get("doubts") or {}
    for column, lender in hints.items():
        if column not in asked:
            continue
        applied.pop(column, None)
        if lender not in asked or column in unsure or lender in unsure:
            continue
        change = letter_from(out.get(column, ""), out.get(lender, ""), doubts.get(column))
        if change:
            out[column] = change["value"]
            applied[column] = {"by": lender, "at": change["at"], "was": change["was"], "now": change["now"]}
    if applied:
        row["hints"] = applied
    else:
        row.pop("hints", None)
    return out


def note_text(column: str, now: Any, was: Any, by: Any) -> str:
    """The words of one settled letter's note: the value's column, the two letters, the column that lent the hint."""
    return f'{column} has "{now}" where AI read "{was}", as in {by}'


_NOTE_WORDS = re.compile(r'^(?P<column>.+?) has "(?P<now>.*)" where AI read "(?P<was>.*)", as in (?P<by>.+)$', re.S)


def note(column: str, hint: Dict[str, Any]) -> Dict[str, str]:
    """The Review Notes note of one settled letter (a sheet note: not a problem, not in Handwriting To Check)."""
    from src.generic.assemble import issue

    return issue("", NOTE_CODE, note_text(column, hint.get("now", ""), hint.get("was", ""), hint.get("by", "")))


def titled_note(message: str, titles: Dict[str, str]) -> str:
    """A settled letter's note (the issue's whole message, ``note``) with its two columns under their titles in the result
    files (``titles``: {column: title}; owner, 1 December 2026); any other message as it is."""
    found = _NOTE_WORDS.match(message.split(": ", 1)[-1]) if titles else None
    if not found:
        return message
    prefix = message[: len(message) - len(message.split(": ", 1)[-1])]
    return prefix + note_text(titles.get(found["column"], found["column"]), found["now"], found["was"], titles.get(found["by"], found["by"]))


def notes(written: Optional[Dict[str, Any]], values: Dict[str, Any]) -> List[Dict[str, str]]:
    """The notes of a sheet's handwriting row (``runstore.load_run``, ``overlay.overlay_base``), in column order."""
    hints = (written or {}).get("hints") or {}
    return [note(column, hints[column]) for column in sorted(hints) if column in values and isinstance(hints[column], dict)]
