"""Format checks of handwriting values: is a reading an e-mail address, a mobile number?

A handwriting value whose kind of text has a form (``fields.CHECKED_KINDS``)
and whose template turned the check on (``check``) is flagged when its reading
is not in that form (issue ``hw_format``). The check reads the value as it
stands, whoever read it (the offline reader, AI) and whenever (a batch, its
AI pass, a test in the drawer), so it is worked out where the issues of a
batch are (``runstore.load_run``, ``review.read_test_handwriting``).

Owner, 8 November 2026: students run an e-mail address past its box ("@gmail"
does not fit), so the offline reader reads only the part in the box; a flagged
value goes to AI with the picture of the whole contact box, and what AI cannot
read either stays flagged for the team. A mobile number has 10 digits, or 12
with the country code 91 in front.

Standard library only.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence

# A value that says "none": a dash or a line (read as "-"), or a word for it. It is an answer, not a misreading.
_NONE_WORDS = {"na", "nil", "none", "no", "notapplicable", "notavailable"}
# Dashes as typed by AI too: AI answers a drawn line with a long dash "—" (U+2014), not "-" (MBDL001, 8 November
# 2026: three e-mail boxes holding only a line were flagged "Not an e-mail address: —").
DASHES = "‐‑‒–—―−"
_PUNCTUATION = re.compile(r"[\s._/\\" + DASHES + r"-]+")
_DASH_ONLY = re.compile(r"[\s_" + DASHES + r"-]+")


def as_dash(value: str) -> str:
    """A value made only of dashes or lines, however typed ("—", "– –", "_"), as the offline reader gives it: "-".
    Anything else is returned unchanged."""
    text = str(value or "")
    return "-" if text.strip() and _DASH_ONLY.fullmatch(text) else text

# An e-mail address: name@domain.tld, without spaces (a space in a handwritten address is a gap
# between letters, not a character, so it is not counted). The name may hold letters, digits and . _ % + -
# (not first or last, no two dots in a row); the domain one or more labels and a top-level domain
# of two letters or more.
_EMAIL = re.compile(
    r"[a-z0-9](?:[a-z0-9._%+-]*[a-z0-9_])?"
    r"@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}",
    re.IGNORECASE,
)
# What may stand between the digits of a mobile number as written ("98765 43210", "98765-43210", "(+91)").
_MOBILE_GAPS = re.compile(r"[\s().-]+")
# An Indian mobile number starts with 6, 7, 8 or 9.
_MOBILE_FIRST = "6789"

FORM_TEXT = {"email": "Not an e-mail address", "mobile": "Not a mobile number"}


def says_none(value: str) -> bool:
    """A value written to mean "none": only dashes, dots or lines, or NA, NIL, NONE, NO."""
    plain = _PUNCTUATION.sub("", str(value or "")).lower()
    return plain == "" or plain in _NONE_WORDS


def is_email(value: str) -> bool:
    text = re.sub(r"\s+", "", str(value or ""))
    return bool(_EMAIL.fullmatch(text)) and ".." not in text


def is_mobile(value: str) -> bool:
    """10 digits starting 6-9 (a "+" written before them too: MBDL001); or 12 with 91 in front (or +91);
    or 11 with a 0 in front (as dialled)."""
    text = _MOBILE_GAPS.sub("", str(value or ""))
    plus = text.startswith("+")
    digits = text[1:] if plus else text
    if not digits.isdigit():
        return False
    if len(digits) == 12 and digits.startswith("91"):
        number = digits[2:]
    elif len(digits) == 11 and digits.startswith("0") and not plus:
        number = digits[1:]
    elif len(digits) == 10:
        number = digits
    else:
        return False
    return number[0] in _MOBILE_FIRST


def mobile_digits(value: str) -> str:
    """The number a mobile reading stands for, to compare two readings of it: its digits, without the
    91 or 0 in front of ten digits ("+91 98765-43210", "098765 43210" and "9876543210" are the same);
    anything that is not a number keeps all its characters, so it never equals a number."""
    text = _MOBILE_GAPS.sub("", str(value or ""))
    digits = text[1:] if text.startswith("+") else text
    if not digits.isdigit():
        return text.lower()
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:]
    return digits


_CHECKS = {"email": is_email, "mobile": is_mobile}


def form_problem(kind: str, value: Optional[str]) -> Optional[str]:
    """Why ``value`` is not in the form of ``kind`` ("Not an e-mail address"), or None when it is, when
    it is blank or says "none", or when the kind has no form."""
    check = _CHECKS.get(kind)
    text = str(value or "").strip()
    if check is None or not text or says_none(text) or check(text):
        return None
    return FORM_TEXT[kind]


# ---------------------------------------------------------------- an e-mail address as AI gave it, tidied (ADR-062)
#
# Owner, 14 November 2026 ("Yes remove spaces, you can also clean the data. yes write gmail.com"), limited to what was
# measured on 1,507 real AI answers to make no address wrong: spaces taken out when one address in form remains; dots
# and dashes cut from the ends; a misspelt gmail domain written gmail.com. Not done, measured wrong or undecidable: a
# comma read as a dot, only the last @ kept, an @ put before a known domain, other domains snapped. The value as AI gave
# it is kept beside the tidied one (``keep_ai_reading``: the row's ``aiRead``), so no change is silent.

GMAIL = "gmail.com"
# The offline reader's providers (handwriting_local.KNOWN_DOMAINS, kept equal by a test): a domain nearer one of the
# others, or one of them, is never written gmail.com.
PROVIDERS = (
    "gmail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "hotmail.com", "outlook.com", "live.com",
    "rediffmail.com", "icloud.com", "protonmail.com", "aol.com", "msn.com", "ymail.com", "zoho.com",
)
# Real providers one or two letters from gmail.com: never taken for it.
NOT_GMAIL = frozenset({"email.com", "mail.com", "gmx.com"})
_ENDS = ".-"


def _distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def gmail_domain(domain: str) -> bool:
    """Whether a domain is a misspelt gmail.com: the offline reader's repair (``handwriting_local.fix_email``: the nearest
    known provider within max(1, its length / 4) edits) when that provider is gmail.com, and only then; never a domain
    with a digit, gmail.com itself, a known provider, or ``NOT_GMAIL``."""
    d = str(domain or "").strip().lower()
    if not d or d == GMAIL or d in PROVIDERS or d in NOT_GMAIL or any(ch.isdigit() for ch in d):
        return False
    distances = {provider: _distance(d, provider) for provider in PROVIDERS}
    nearest = min(distances.values())
    return distances[GMAIL] == nearest and nearest <= max(1, len(GMAIL) // 4) and list(distances.values()).count(nearest) == 1


def tidy_email(value: str) -> str:
    """An e-mail address as AI gave it, tidied: spaces taken out only when one address in form with exactly one @
    remains (otherwise the value is returned exactly as given); dots and dashes cut from its ends; a misspelt gmail
    domain written gmail.com (``gmail_domain``). A blank, a dash or NA is returned as it is."""
    text = str(value or "")
    if not text.strip() or says_none(text):
        return text
    trimmed = text.strip().strip(_ENDS).strip()
    if re.search(r"\s", trimmed):
        joined = re.sub(r"\s+", "", trimmed).strip(_ENDS)
        if joined.count("@") != 1 or not is_email(joined):
            return text  # several addresses, an address and a note, words: as AI gave it (the check lists it)
        trimmed = joined
    if trimmed.count("@") == 1:
        local, domain = trimmed.split("@")
        if gmail_domain(domain):
            trimmed = f"{local}@{GMAIL}"
    return trimmed or text


def tidy_emails(values: Dict[str, str], columns: Sequence[str]) -> Dict[str, str]:
    """AI's answer with its e-mail values (``columns``) tidied (a new dict)."""
    out = dict(values)
    for column in columns:
        if column in out and out[column]:
            out[column] = tidy_email(out[column])
    return out


def keep_ai_reading(row: Dict[str, Any], answer: Dict[str, str], values: Dict[str, str], asked: Sequence[str]) -> None:
    """Keep in the row (``aiRead``) each asked value as AI gave it where the value laid over differs from it (tidied,
    a letter settled by another value); a value asked again without a change loses its entry."""
    kept = dict(row.get("aiRead") or {})
    for column in asked:
        kept.pop(column, None)
        given = answer.get(column)
        if given is not None and str(values.get(column)) != str(given):
            kept[column] = str(given)
    if kept:
        row["aiRead"] = kept
    else:
        row.pop("aiRead", None)


def form_issues(values: Dict[str, str], checks: Dict[str, str]) -> List[Dict[str, str]]:
    """The ``hw_format`` issues of a sheet's ``values`` (``checks``: ``{column: kind}``,
    ``fields.checked_columns``). The message names the form and the reading."""
    issues = []
    for column, kind in checks.items():
        if column not in values:
            continue
        problem = form_problem(kind, values.get(column))
        if problem:
            issues.append({"col": column, "code": "hw_format", "msg": f"{problem}: {str(values[column]).strip()[:120]}"})
    return issues
