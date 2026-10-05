"""Evaluation configuration: answer keys, marking scheme, grading and ranking.

The app stores one configuration per run at ``<output>/.crator/evaluation.json``.
:func:`normalize_config` turns whatever the UI (or a hand-edited file) holds
into a canonical, validated dictionary; :func:`default_config` builds a
sensible starting point from a template.

Shape (every key optional except where noted)::

    {
      "version": 1, "name": "Unit Test 3",
      "questions": ["F001", ...],          # scored columns, in order
      "setColumn": "Test P1" | null,       # column that selects the key set
      "defaultSet": "A" | null,            # used when the set value is blank/unknown
      "sets": {"A": {"answers": {"F001": "C", ...}, "map": {"F001": "F003"}}},
      "sections": [{"name": "Physics", "questions": [...],
                    "marks": {"correct": 4, "wrong": -1, "blank": 0, "multi": "wrong"},
                    "partial": "none", "attemptLimit": null, "cap": null, "floor": null}],
      "marks": {"correct": 1, "wrong": 0, "blank": 0, "multi": "wrong"},
      "overrides": {"F007": {"marks": {...}, "bonus": null, "drop": false, "weight": 1.0}},
      "totals": {"floor": null, "cap": null, "grace": {"mode": "none", "marks": 0}},
      "grading": {"bands": [{"min": 90, "grade": "A+"}, ...]},
      "pass": {"percent": 33, "sectionMin": {"Physics": 25}},
      "ranking": {"method": "standard", "tieBreak": [...], "groupBy": null},
      "percentile": "nta",
      "studentColumns": ["Roll", "Name"],
      "errorSheets": "exclude"
    }

Answer syntax (option questions)::

    "C"            single correct option
    "A|C", "A/C"   any one of the alternatives is accepted (also ["A", "C"])
    "AC", "A+C"    all of A and C are required (multi-correct; partial schemes apply)
    "*", "BONUS"   any non-blank response is correct

Answer syntax (numeric questions)::

    2.5, "2.5"                 exact value
    {"value": 2.5, "tol": 0.01}, "2.5 +- 0.01", "2.5 ± 0.01"
    {"range": [2.45, 2.55]},   "2.45..2.55", "2.45 to 2.55"
    "2|3" or a list            any one of several values/ranges

Questions, sections and overrides use *master* question ids (the scored column
names). A set's ``answers`` are keyed by the column the student marked in that
set, and the optional ``map`` translates a set's column to its master question
so shuffled sets are scored and analysed as the same items.
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Tuple

CONFIG_VERSION = 1

PARTIAL_MODES = ("none", "proportional", "proportional_penalty", "jee_advanced", "per_option")
RANK_METHODS = ("standard", "dense", "ordinal", "modified", "fractional")
PERCENTILE_METHODS = ("nta", "midrank")
GRACE_MODES = ("none", "uniform", "to_pass")
ERROR_SHEET_MODES = ("exclude", "absent")
BONUS_MODES = ("all", "attempted")
MULTI_POLICIES = ("wrong", "blank")
TIE_BREAK_TOKENS = ("fewerWrong", "moreCorrect", "lowerWrongToCorrect", "id")
TIE_BREAK_SECTION_PREFIX = "section:"
IMPLICIT_SECTION = "General"

DEFAULT_MARKS: Dict[str, Any] = {"correct": 1.0, "wrong": 0.0, "blank": 0.0, "multi": "wrong"}

KEY_SET = "set"  # all listed options must be marked (single option when len == 1)
KEY_ANY = "any"  # exactly one of several alternative responses
KEY_BONUS = "bonus"  # any non-blank response is correct
KEY_NUM = "num"  # numeric value / tolerance / range

_BONUS_WORDS = {"*", "BONUS", "ANY"}
_ALT_SPLIT = re.compile(r"\s*(?:\||/|\bOR\b)\s*", re.IGNORECASE)
_NUM_ALT_SPLIT = re.compile(r"\s*(?:\||\bOR\b)\s*", re.IGNORECASE)
_ALLOF_SEPARATORS = re.compile(r"[\s,+&;]+")
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
_NUMBER_RE = re.compile(rf"^{_NUMBER}$")
_TOL_RE = re.compile(rf"^({_NUMBER})\s*(?:±|\+/-|\+-)\s*({_NUMBER})$")
_RANGE_RE = re.compile(rf"^({_NUMBER})\s*(?:\.\.|~|\bto\b)\s*({_NUMBER})$", re.IGNORECASE)


class EvaluationConfigError(ValueError):
    """A configuration problem that makes evaluation impossible."""


class AnswerSyntaxError(ValueError):
    """An answer-key entry that cannot be understood for its question."""


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------


def format_number(value: float) -> str:
    """Compact human/JSON friendly number text (``2.0`` -> ``"2"``)."""
    if value is None:
        return ""
    number = float(value)
    if number == int(number) and abs(number) < 1e15:
        return str(int(number))
    return format(number, ".10g")


def parse_number(text: Any) -> Optional[float]:
    """Parse a plain decimal number (``"01"``, ``"+2"``, ``"-3.5"``); None if not one."""
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        number = float(text)
        return number if math.isfinite(number) else None
    cleaned = str(text).strip()
    if not _NUMBER_RE.match(cleaned):
        return None
    return float(cleaned)


def _finite(value: Any, what: str) -> float:
    if isinstance(value, bool):
        raise EvaluationConfigError(f"{what} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise EvaluationConfigError(f"{what} must be a number") from None
    if not math.isfinite(number):
        raise EvaluationConfigError(f"{what} must be a finite number")
    return number


def _optional_number(value: Any, what: str) -> Optional[float]:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return _finite(value, what)


def _clean_name(value: Any, what: str, limit: int = 120) -> str:
    text = str(value if value is not None else "").strip()
    if not text:
        raise EvaluationConfigError(f"{what} must not be empty")
    return text[:limit]


# ---------------------------------------------------------------------------
# Options and answer keys
# ---------------------------------------------------------------------------


class OptionSpace:
    """The option values of one question, with tolerant parsing of option strings.

    The OMR engine writes marked options concatenated in option order ("AC");
    options may be longer than one character ("PCB"), so splitting uses a
    small backtracking search over the known option values (case-insensitive).
    With no known options every non-space character is one option.
    """

    __slots__ = ("options", "rank", "_lookup", "_tokens", "_cache")

    def __init__(self, options: Sequence[Any] = ()) -> None:
        cleaned = []
        for option in options or ():
            text = str(option)
            if text.strip() and text not in cleaned:
                cleaned.append(text)
        self.options: Tuple[str, ...] = tuple(cleaned)
        self.rank: Dict[str, int] = {option: index for index, option in enumerate(cleaned)}
        self._lookup: Dict[str, str] = {}
        for option in cleaned:
            self._lookup.setdefault(option.upper(), option)
        self._tokens = sorted(self._lookup, key=len, reverse=True)
        self._cache: Dict[str, Optional[Tuple[str, ...]]] = {}

    @property
    def single_char(self) -> bool:
        return all(len(option) == 1 for option in self.options)

    def split(self, text: str) -> Optional[Tuple[str, ...]]:
        """Split concatenated options into a tuple of option values.

        Returns ``()`` for blank text and ``None`` when the text cannot be
        expressed with this question's options.
        """
        cached = self._cache.get(text)
        if cached is not None or text in self._cache:
            return cached
        result = self._split(text)
        if len(self._cache) < 4096:
            self._cache[text] = result
        return result

    def _split(self, text: str) -> Optional[Tuple[str, ...]]:
        compact = "".join(str(text).split()).upper()
        if not compact:
            return ()
        if not self.options:
            return tuple(dict.fromkeys(compact))
        tokens: List[str] = []

        def walk(position: int) -> bool:
            if position == len(compact):
                return True
            for token in self._tokens:
                if compact.startswith(token, position):
                    tokens.append(self._lookup[token])
                    if walk(position + len(token)):
                        return True
                    tokens.pop()
            return False

        if not walk(0):
            return None
        return tuple(tokens)

    def order(self, options: Iterable[str]) -> List[str]:
        """Options de-duplicated and sorted in this question's option order."""
        unique = set(options)
        return sorted(unique, key=lambda option: (self.rank.get(option, len(self.rank)), option))

    def join(self, options: Iterable[str]) -> str:
        """Canonical text for a set of options ("AC", or "PCB+PCM" for long options)."""
        ordered = self.order(options)
        separator = "" if all(len(option) == 1 for option in ordered) else "+"
        return separator.join(ordered)


@dataclass(frozen=True)
class AnswerKey:
    """One parsed answer-key entry.

    ``kind`` is one of :data:`KEY_SET`, :data:`KEY_ANY`, :data:`KEY_BONUS`,
    :data:`KEY_NUM`. ``spec`` is the canonical JSON value stored in the config.
    """

    kind: str
    options: FrozenSet[str] = frozenset()
    alternatives: Tuple[FrozenSet[str], ...] = ()
    intervals: Tuple[Tuple[float, float], ...] = ()
    display: str = ""
    spec: Any = None

    @property
    def single_answer(self) -> bool:
        """True when only single-option responses can be correct."""
        if self.kind == KEY_SET:
            return len(self.options) == 1
        if self.kind == KEY_ANY:
            return all(len(alternative) == 1 for alternative in self.alternatives)
        return False

    @property
    def key_options(self) -> FrozenSet[str]:
        """Every option that appears in a correct response."""
        if self.kind == KEY_SET:
            return self.options
        if self.kind == KEY_ANY:
            merged: set = set()
            for alternative in self.alternatives:
                merged |= alternative
            return frozenset(merged)
        return frozenset()


def is_numeric_question(question: Optional[Mapping[str, Any]]) -> bool:
    """True for joined numeric fields (free numeric answers, no option bubbles)."""
    if not question:
        return False
    return question.get("kind") == "numeric" or not question.get("options")


def _interval_display(spec: Mapping[str, Any]) -> str:
    if "range" in spec:
        low, high = spec["range"]
        return f"{format_number(low)} to {format_number(high)}"
    if spec.get("tol"):
        return f"{format_number(spec['value'])} ± {format_number(spec['tol'])}"
    return format_number(spec["value"])


def _numeric_part(value: Any) -> Tuple[Tuple[float, float], Dict[str, Any]]:
    """Parse one numeric alternative into ``((low, high), canonical_spec)``."""
    if isinstance(value, Mapping):
        if "range" in value or ("min" in value and "max" in value):
            pair = value.get("range") if "range" in value else [value.get("min"), value.get("max")]
            if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                raise AnswerSyntaxError("a numeric range needs two numbers [low, high]")
            low, high = (parse_number(item) for item in pair)
            if low is None or high is None:
                raise AnswerSyntaxError("a numeric range needs two numbers [low, high]")
            low, high = min(low, high), max(low, high)
            return (low, high), {"range": [low, high]}
        center = parse_number(value.get("value"))
        if center is None:
            raise AnswerSyntaxError("a numeric answer needs a 'value' number")
        tol = parse_number(value.get("tol", 0) if value.get("tol") is not None else 0)
        if tol is None or tol < 0:
            raise AnswerSyntaxError("tolerance 'tol' must be a number of 0 or more")
        return (center - tol, center + tol), {"value": center, "tol": tol}
    number = parse_number(value)
    if number is not None:
        return (number, number), {"value": number, "tol": 0.0}
    text = str(value).strip()
    match = _TOL_RE.match(text)
    if match:
        center, tol = float(match.group(1)), abs(float(match.group(2)))
        return (center - tol, center + tol), {"value": center, "tol": tol}
    match = _RANGE_RE.match(text)
    if match:
        low, high = sorted((float(match.group(1)), float(match.group(2))))
        return (low, high), {"range": [low, high]}
    raise AnswerSyntaxError(f"'{text}' is not a number, 'value ± tol' or 'low..high' range")


def _numeric_key(value: Any) -> AnswerKey:
    if isinstance(value, (list, tuple)):
        parts = list(value)
    elif isinstance(value, str):
        parts = [part for part in _NUM_ALT_SPLIT.split(value.strip()) if part.strip()]
    else:
        parts = [value]
    if not parts:
        raise AnswerSyntaxError("empty numeric answer")
    intervals, specs = [], []
    for part in parts:
        interval, spec = _numeric_part(part)
        if spec not in specs:
            intervals.append(interval)
            specs.append(spec)
    display = " | ".join(_interval_display(spec) for spec in specs)
    canonical: Any = specs[0] if len(specs) == 1 else specs
    return AnswerKey(KEY_NUM, intervals=tuple(intervals), display=display, spec=canonical)


def _option_alternative(text: str, space: OptionSpace) -> FrozenSet[str]:
    compact = _ALLOF_SEPARATORS.sub("", str(text))
    tokens = space.split(compact)
    if tokens is None or not tokens:
        allowed = ", ".join(space.options) if space.options else "option letters"
        raise AnswerSyntaxError(f"'{str(text).strip()}' is not a valid answer (options: {allowed})")
    return frozenset(tokens)


def _option_key(value: Any, space: OptionSpace) -> AnswerKey:
    if isinstance(value, (list, tuple)):
        parts = [str(item) for item in value if str(item).strip()]
    else:
        if isinstance(value, float) and value == int(value):
            value = int(value)
        parts = [part for part in _ALT_SPLIT.split(str(value).strip()) if part.strip()]
    if not parts:
        raise AnswerSyntaxError("empty answer")
    alternatives: List[FrozenSet[str]] = []
    for part in parts:
        alternative = _option_alternative(part, space)
        if alternative not in alternatives:
            alternatives.append(alternative)
    if len(alternatives) == 1:
        text = space.join(alternatives[0])
        return AnswerKey(KEY_SET, options=alternatives[0], display=text, spec=text)
    text = "|".join(space.join(alternative) for alternative in alternatives)
    return AnswerKey(KEY_ANY, alternatives=tuple(alternatives), display=text, spec=text)


def parse_answer(value: Any, question: Optional[Mapping[str, Any]] = None) -> Optional[AnswerKey]:
    """Parse one answer-key entry for ``question`` (an item of ``question_columns``).

    Returns ``None`` for an empty answer (the question is unkeyed) and raises
    :class:`AnswerSyntaxError` with a user-facing message for invalid input.
    """
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    if isinstance(value, (list, tuple)) and not any(str(item).strip() for item in value):
        return None
    if isinstance(value, bool):
        raise AnswerSyntaxError("true/false is not an answer")
    if isinstance(value, str) and value.strip().upper() in _BONUS_WORDS:
        return AnswerKey(KEY_BONUS, display="*", spec="*")
    if question is not None and is_numeric_question(question):
        return _numeric_key(value)
    if isinstance(value, Mapping):
        raise AnswerSyntaxError("numeric answers are only allowed for numeric questions")
    options = (question or {}).get("options") or ()
    space = OptionSpace(options)
    return _option_key(_option_numbers_to_letters(value, options), space)


_OPTION_NUMBERS = re.compile(r"^[1-9](?:\s*[,+/|&]?\s*[1-9])*$")


def _option_numbers_to_letters(value: Any, options: Sequence[Any]) -> Any:
    """Keys written as option numbers (1 = first option, "2" or 2.0 from Excel,
    "1+3" for multi-correct) become option letters, when no option is a digit."""
    option_texts = [str(option) for option in options]
    if not option_texts or any(text.strip().isdigit() for text in option_texts):
        return value
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        number = float(value)
        if not number.is_integer():
            return value
        text = str(int(number))
    elif isinstance(value, str):
        text = value.strip()
    else:
        return value
    if not _OPTION_NUMBERS.match(text):
        return value
    if any(int(ch) > len(option_texts) for ch in text if ch.isdigit()):
        return value
    return "".join(option_texts[int(ch) - 1] if ch.isdigit() else ch for ch in text if not ch.isspace())


# ---------------------------------------------------------------------------
# Marks
# ---------------------------------------------------------------------------


def _normalize_multi(value: Any, what: str) -> Any:
    if isinstance(value, str):
        word = value.strip().lower()
        if word in MULTI_POLICIES:
            return word
        number = parse_number(word)
        if number is None:
            raise EvaluationConfigError(f"{what} 'multi' must be a number, 'wrong' or 'blank'")
        return number
    return _finite(value, f"{what} 'multi'")


def normalize_marks(
    raw: Optional[Mapping[str, Any]],
    base: Optional[Mapping[str, Any]] = None,
    what: str = "marks",
    partial: bool = False,
) -> Dict[str, Any]:
    """Validate a marks dict.

    With ``partial=True`` only the keys present in ``raw`` are returned (used
    for per-question overrides that are merged over the section marks).
    """
    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError(f"{what} must be an object")
    result: Dict[str, Any] = {} if partial else dict(base or DEFAULT_MARKS)
    for key in ("correct", "wrong", "blank"):
        if raw.get(key) is not None and not (isinstance(raw.get(key), str) and not raw[key].strip()):
            result[key] = _finite(raw[key], f"{what} '{key}'")
    if raw.get("multi") is not None and not (isinstance(raw.get("multi"), str) and not raw["multi"].strip()):
        result["multi"] = _normalize_multi(raw["multi"], what)
    if not partial:
        result.setdefault("multi", "wrong")
    return result


def merge_marks(base: Mapping[str, Any], override: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    merged = dict(base)
    merged.update(override or {})
    return merged


def multi_marks(marks: Mapping[str, Any]) -> float:
    """Marks awarded for a multi-marked single-answer question."""
    policy = marks.get("multi", "wrong")
    if policy == "wrong":
        return float(marks["wrong"])
    if policy == "blank":
        return float(marks["blank"])
    return float(policy)


# ---------------------------------------------------------------------------
# Whole configuration
# ---------------------------------------------------------------------------


def _string_list(value: Any, what: str) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        raise EvaluationConfigError(f"{what} must be a list")
    result: List[str] = []
    for item in value:
        text = str(item).strip()
        if text and text not in result:
            result.append(text)
    return result


def _choice(value: Any, allowed: Sequence[str], default: str, what: str) -> str:
    if value is None or value == "":
        return default
    text = str(value).strip()
    if text not in allowed:
        raise EvaluationConfigError(f"{what} must be one of: {', '.join(allowed)} (got '{text}')")
    return text


def _normalize_answers(
    set_name: str,
    answers: Any,
    meta_by_column: Mapping[str, Mapping[str, Any]],
    warn,
) -> Dict[str, Any]:
    if answers is None:
        return {}
    if not isinstance(answers, Mapping):
        raise EvaluationConfigError(f"Set '{set_name}' answers must be an object of question: answer")
    result: Dict[str, Any] = {}
    for column, value in answers.items():
        column = str(column).strip()
        question = meta_by_column.get(column)
        if meta_by_column and question is None:
            warn(f"Set {set_name}: '{column}' is not a question in this template; its answer is ignored")
            continue
        try:
            key = parse_answer(value, question)
        except AnswerSyntaxError as exc:
            warn(f"Set {set_name}: {column}: {exc}")
            continue
        if key is not None:
            result[column] = copy.deepcopy(key.spec)
    return result


def _normalize_map(set_name: str, mapping: Any, questions: Sequence[str], warn) -> Dict[str, str]:
    if not mapping:
        return {}
    if not isinstance(mapping, Mapping):
        raise EvaluationConfigError(f"Set '{set_name}' map must be an object of column: master question")
    known = set(questions)
    result: Dict[str, str] = {}
    targets: Dict[str, str] = {}
    for column, master in mapping.items():
        column, master = str(column).strip(), str(master).strip()
        if column not in known or master not in known:
            warn(f"Set {set_name}: map entry {column} -> {master} refers to a question that is not scored; ignored")
            continue
        if master in targets:
            warn(f"Set {set_name}: {column} and {targets[master]} both map to {master}; keeping {targets[master]}")
            continue
        targets[master] = column
        if column != master:
            result[column] = master
    return result


def _normalize_sets(
    raw_sets: Any,
    questions: Sequence[str],
    meta_by_column: Mapping[str, Mapping[str, Any]],
    warn,
) -> Dict[str, Dict[str, Any]]:
    if raw_sets is None:
        raw_sets = {}
    if isinstance(raw_sets, list):
        converted = {}
        for index, item in enumerate(raw_sets):
            if not isinstance(item, Mapping):
                raise EvaluationConfigError("Each set must be an object")
            converted[str(item.get("name") or chr(ord("A") + index))] = item
        raw_sets = converted
    if not isinstance(raw_sets, Mapping):
        raise EvaluationConfigError("'sets' must be an object of set name: {answers, map}")
    sets: Dict[str, Dict[str, Any]] = {}
    seen_lower: Dict[str, str] = {}
    for name, body in raw_sets.items():
        set_name = _clean_name(name, "Set name", 40)
        if set_name.lower() in seen_lower:
            raise EvaluationConfigError(
                f"Set names '{seen_lower[set_name.lower()]}' and '{set_name}' differ only by case"
            )
        seen_lower[set_name.lower()] = set_name
        if body is None:
            body = {}
        if not isinstance(body, Mapping):
            raise EvaluationConfigError(f"Set '{set_name}' must be an object")
        if "answers" in body or "map" in body:
            answers, mapping = body.get("answers"), body.get("map")
        else:  # convenience: {"A": {"F001": "C", ...}}
            answers, mapping = body, None
        sets[set_name] = {
            "answers": _normalize_answers(set_name, answers, meta_by_column, warn),
            "map": _normalize_map(set_name, mapping, questions, warn),
        }
    if not sets:
        sets["A"] = {"answers": {}, "map": {}}
    return sets


def _normalize_sections(
    raw_sections: Any,
    questions: Sequence[str],
    top_marks: Mapping[str, Any],
    warn,
) -> List[Dict[str, Any]]:
    if raw_sections is None:
        return []
    if not isinstance(raw_sections, list):
        raise EvaluationConfigError("'sections' must be a list")
    known = set(questions)
    assigned: Dict[str, str] = {}
    names: set = set()
    sections: List[Dict[str, Any]] = []
    for index, raw in enumerate(raw_sections):
        if not isinstance(raw, Mapping):
            raise EvaluationConfigError("Each section must be an object")
        name = str(raw.get("name") or f"Section {index + 1}").strip()[:60] or f"Section {index + 1}"
        if name.lower() in names:
            raise EvaluationConfigError(f"Section name '{name}' is used twice")
        names.add(name.lower())
        what = f"Section '{name}'"
        members: List[str] = []
        for column in _string_list(raw.get("questions"), f"{what} questions"):
            if column not in known:
                warn(f"{what}: '{column}' is not a scored question; ignored")
            elif column in assigned:
                warn(f"{what}: {column} is already in section '{assigned[column]}'; ignored here")
            else:
                assigned[column] = name
                members.append(column)
        if not members:
            warn(f"{what} has no questions")
        # A section either has its own marks or follows the default marks.
        # ``ownMarks`` keeps that choice across saves: an inheriting section is
        # re-resolved from the current default every time, so changing the
        # default later still applies to it.
        own = raw.get("ownMarks")
        own = (raw.get("marks") is not None) if own is None else bool(own)
        marks = normalize_marks(raw.get("marks") if own else None, top_marks, what)
        partial = _choice(raw.get("partial"), PARTIAL_MODES, "none", f"{what} partial")
        limit_raw = raw.get("attemptLimit")
        limit: Optional[int] = None
        if limit_raw is not None and limit_raw != "":
            limit_value = _finite(limit_raw, f"{what} attemptLimit")
            if limit_value != int(limit_value) or limit_value < 1:
                raise EvaluationConfigError(f"{what} attemptLimit must be a whole number of 1 or more")
            limit = int(limit_value)
            if members and limit >= len(members):
                warn(f"{what}: attempt limit {limit} is not below its {len(members)} questions, so it has no effect")
        cap = _optional_number(raw.get("cap"), f"{what} cap")
        floor = _optional_number(raw.get("floor"), f"{what} floor")
        if cap is not None and floor is not None and floor > cap:
            raise EvaluationConfigError(f"{what} floor ({format_number(floor)}) is above its cap ({format_number(cap)})")
        if marks["wrong"] > 0:
            warn(f"{what}: marks for a wrong answer are positive ({format_number(marks['wrong'])}); use a negative number for negative marking")
        sections.append(
            {
                "name": name,
                "questions": members,
                "marks": marks,
                "ownMarks": own,
                "partial": partial,
                "attemptLimit": limit,
                "cap": cap,
                "floor": floor,
            }
        )
    return sections


def _normalize_overrides(raw: Any, questions: Sequence[str], warn) -> Dict[str, Dict[str, Any]]:
    if not raw:
        return {}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("'overrides' must be an object of question: settings")
    known = set(questions)
    result: Dict[str, Dict[str, Any]] = {}
    for column, body in raw.items():
        column = str(column).strip()
        if column not in known:
            warn(f"Override for '{column}' ignored: it is not a scored question")
            continue
        if not isinstance(body, Mapping):
            raise EvaluationConfigError(f"Override for {column} must be an object")
        what = f"Override for {column}"
        bonus = body.get("bonus")
        if bonus is True:
            bonus = "all"
        elif bonus in (False, "", "none", "None"):
            bonus = None
        if bonus is not None:
            bonus = _choice(str(bonus).strip().lower(), BONUS_MODES, "all", f"{what} bonus")
        weight = _finite(body.get("weight", 1.0) if body.get("weight") is not None else 1.0, f"{what} weight")
        if weight < 0:
            raise EvaluationConfigError(f"{what} weight must not be negative")
        drop = bool(body.get("drop", False))
        if drop:
            # One scoring choice per question (see _one_scoring_choice): the
            # engine applies drop before bonus, so "dropped and bonus" is dropped.
            bonus = None
        entry = {
            # None (not {}) when the question has no marks of its own.
            "marks": normalize_marks(body.get("marks"), what=what, partial=True) or None,
            "bonus": bonus,
            "drop": drop,
            "weight": weight,
        }
        if entry["marks"] or entry["bonus"] or entry["drop"] or entry["weight"] != 1.0:
            result[column] = entry
    return result


def _set_column(mapping: Mapping[str, str], master: str) -> Optional[str]:
    """The column that holds master question ``master`` in a set (as the engine maps it)."""
    for column, target in mapping.items():
        if target == master:
            return column
    return None if master in mapping else master


def _one_scoring_choice(sets: Mapping[str, Dict[str, Any]], overrides: Mapping[str, Dict[str, Any]], warn) -> None:
    """Keep one scoring choice per question.

    A question is scored in exactly one way: with its key, "any answer is
    correct" (a ``*`` key, per set), bonus for everyone, bonus if attempted, or
    dropped. The engine applies them in this order: drop, then bonus, then the
    key (``engine._effective``), so conflicting settings are resolved the same
    way here and never kept:

    * dropped and bonus: the question stays dropped (:func:`_normalize_overrides`);
    * a ``*`` key on a dropped or bonus question has no effect and is removed
      from the set, except when it is that set's only answer: removing it would
      leave the set without a key, and the engine would then report the set's
      sheets as an unknown set. It is kept, with a warning.
    """
    for column, override in overrides.items():
        if not (override["drop"] or override["bonus"]):
            continue
        choice = "dropped" if override["drop"] else "a bonus question"
        for set_name, body in sets.items():
            answers = body["answers"]
            set_column = _set_column(body["map"], column)
            if set_column is None or answers.get(set_column) != "*":
                continue
            if len(answers) > 1:
                del answers[set_column]
            else:
                warn(f"Set {set_name}: {column} is {choice}, so its 'any answer is correct' key is not used")


def _normalize_totals(raw: Any) -> Dict[str, Any]:
    raw = raw or {}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("'totals' must be an object")
    floor = _optional_number(raw.get("floor"), "Total floor")
    cap = _optional_number(raw.get("cap"), "Total cap")
    if floor is not None and cap is not None and floor > cap:
        raise EvaluationConfigError("Total floor is above the total cap")
    grace_raw = raw.get("grace") or {}
    if not isinstance(grace_raw, Mapping):
        raise EvaluationConfigError("'totals.grace' must be an object")
    mode = _choice(grace_raw.get("mode"), GRACE_MODES, "none", "Grace mode")
    marks = _finite(grace_raw.get("marks", 0) or 0, "Grace marks")
    if marks < 0:
        raise EvaluationConfigError("Grace marks must not be negative")
    return {"floor": floor, "cap": cap, "grace": {"mode": mode, "marks": marks}}


def _normalize_grading(raw: Any, warn) -> Dict[str, Any]:
    if raw is None:
        return {"bands": []}
    if isinstance(raw, list):
        raw = {"bands": raw}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("'grading' must be an object with 'bands'")
    bands = []
    for item in raw.get("bands") or []:
        if not isinstance(item, Mapping):
            raise EvaluationConfigError("Each grade band must be an object {min, grade}")
        grade = _clean_name(item.get("grade"), "Grade name", 20)
        minimum = _finite(item.get("min"), f"Grade '{grade}' minimum percent")
        bands.append({"min": minimum, "grade": grade})
    bands.sort(key=lambda band: -band["min"])
    minimums = [band["min"] for band in bands]
    if len(set(minimums)) != len(minimums):
        warn("Two grade bands have the same minimum percent; the first one listed wins")
    return {"bands": bands}


def _normalize_pass(raw: Any) -> Dict[str, Any]:
    if raw is None:
        return {"percent": None, "sectionMin": {}}
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        raw = {"percent": raw}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("'pass' must be an object {percent, sectionMin}")
    percent = _optional_number(raw.get("percent"), "Pass percent")
    if percent is not None and not 0 <= percent <= 100:
        raise EvaluationConfigError("Pass percent must be between 0 and 100")
    section_min_raw = raw.get("sectionMin") or {}
    if not isinstance(section_min_raw, Mapping):
        raise EvaluationConfigError("'pass.sectionMin' must be an object of section: percent")
    section_min = {}
    for name, value in section_min_raw.items():
        number = _optional_number(value, f"Section minimum for '{name}'")
        if number is not None:
            section_min[str(name).strip()] = number
    return {"percent": percent, "sectionMin": section_min}


def _normalize_ranking(raw: Any, warn) -> Dict[str, Any]:
    raw = raw or {}
    if isinstance(raw, str):
        raw = {"method": raw}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("'ranking' must be an object")
    method = _choice(raw.get("method"), RANK_METHODS, "standard", "Ranking method")
    tie_break: List[str] = []
    for token in _string_list(raw.get("tieBreak"), "Ranking tieBreak"):
        if token in TIE_BREAK_TOKENS or (
            token.startswith(TIE_BREAK_SECTION_PREFIX) and token[len(TIE_BREAK_SECTION_PREFIX):].strip()
        ):
            tie_break.append(token)
        else:
            warn(
                f"Unknown tie-break '{token}' ignored (use section:<name>, "
                + ", ".join(TIE_BREAK_TOKENS)
                + ")"
            )
    group_by = raw.get("groupBy")
    group_by = str(group_by).strip() if group_by not in (None, "") else None
    return {"method": method, "tieBreak": tie_break, "groupBy": group_by or None}


def normalize_config(
    raw: Optional[Mapping[str, Any]],
    questions_meta: Optional[Sequence[Mapping[str, Any]]] = None,
    warnings: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Validate ``raw`` and return a canonical evaluation config.

    ``questions_meta`` is ``src.generic.fields.question_columns(meta)``; when
    given, question names and answers are checked against the template.
    Structural problems raise :class:`EvaluationConfigError`; recoverable
    problems (unknown questions, invalid answer entries, ...) are fixed by
    dropping the offending entry and described in ``warnings``.
    """
    sink: List[str] = warnings if warnings is not None else []

    def warn(message: str) -> None:
        if message not in sink:
            sink.append(message)

    if raw is None:
        raw = {}
    if not isinstance(raw, Mapping):
        raise EvaluationConfigError("The evaluation config must be a JSON object")
    version = raw.get("version", CONFIG_VERSION)
    try:
        version = int(version)
    except (TypeError, ValueError):
        raise EvaluationConfigError("'version' must be a whole number") from None
    if version > CONFIG_VERSION:
        raise EvaluationConfigError(
            f"This evaluation config was made by a newer CRATOR (version {version}); please update"
        )

    meta_list = list(questions_meta or [])
    meta_by_column = {str(item["column"]): item for item in meta_list}

    if raw.get("questions") is None:
        if meta_list:
            questions = [str(item["column"]) for item in meta_list]
        else:
            questions = []
            raw_sets = raw.get("sets") if isinstance(raw.get("sets"), Mapping) else {}
            for body in raw_sets.values():
                answers = body.get("answers", body) if isinstance(body, Mapping) else {}
                for column in answers if isinstance(answers, Mapping) else {}:
                    if str(column) not in questions:
                        questions.append(str(column))
    else:
        questions = []
        for column in _string_list(raw.get("questions"), "'questions'"):
            if meta_by_column and column not in meta_by_column:
                warn(f"'{column}' is not a question in this template; it is not scored")
            else:
                questions.append(column)

    top_marks = normalize_marks(raw.get("marks"), DEFAULT_MARKS, "Default marks")
    if top_marks["wrong"] > 0:
        warn("Default marks for a wrong answer are positive; use a negative number for negative marking")
    sets = _normalize_sets(raw.get("sets"), questions, meta_by_column, warn)

    set_column = raw.get("setColumn")
    set_column = str(set_column).strip() if set_column not in (None, "") else None
    default_set = raw.get("defaultSet")
    default_set = str(default_set).strip() if default_set not in (None, "") else None
    if default_set is not None and default_set not in sets:
        match = next((name for name in sets if name.lower() == default_set.lower()), None)
        if match is None:
            warn(f"Default set '{default_set}' has no answer key; sheets with an unknown set will be flagged")
        default_set = match

    sections = _normalize_sections(raw.get("sections"), questions, top_marks, warn)
    overrides = _normalize_overrides(raw.get("overrides"), questions, warn)
    _one_scoring_choice(sets, overrides, warn)
    totals = _normalize_totals(raw.get("totals"))
    grading = _normalize_grading(raw.get("grading"), warn)
    pass_rule = _normalize_pass(raw.get("pass"))
    ranking = _normalize_ranking(raw.get("ranking"), warn)
    percentile = _choice(raw.get("percentile"), PERCENTILE_METHODS, "nta", "Percentile method")
    student_columns = _string_list(raw.get("studentColumns"), "'studentColumns'")
    error_sheets = _choice(raw.get("errorSheets"), ERROR_SHEET_MODES, "exclude", "errorSheets")
    if totals["grace"]["mode"] == "to_pass" and pass_rule["percent"] is None:
        warn("Grace 'to_pass' needs a pass percent; no grace will be given")

    return {
        "version": CONFIG_VERSION,
        "name": str(raw.get("name") or "Evaluation").strip()[:120] or "Evaluation",
        "questions": questions,
        "setColumn": set_column,
        "defaultSet": default_set,
        "sets": sets,
        "sections": sections,
        "marks": top_marks,
        "overrides": overrides,
        "totals": totals,
        "grading": grading,
        "pass": pass_rule,
        "ranking": ranking,
        "percentile": percentile,
        "studentColumns": student_columns,
        "errorSheets": error_sheets,
    }


def validate_config(
    raw: Optional[Mapping[str, Any]], questions_meta: Optional[Sequence[Mapping[str, Any]]] = None
) -> List[str]:
    """Return the list of recoverable problems in ``raw`` (raises on fatal ones)."""
    problems: List[str] = []
    normalize_config(raw, questions_meta, problems)
    return problems


def section_names(config: Mapping[str, Any]) -> List[str]:
    """Section names in evaluation order, including the implicit 'General' section."""
    names = [section["name"] for section in config.get("sections") or []]
    assigned = {column for section in config.get("sections") or [] for column in section["questions"]}
    if any(column not in assigned for column in config.get("questions") or []):
        names.append(implicit_section_name(names))
    return names


def implicit_section_name(existing: Iterable[str]) -> str:
    taken = {name.lower() for name in existing}
    if IMPLICIT_SECTION.lower() not in taken:
        return IMPLICIT_SECTION
    index = 2
    while f"{IMPLICIT_SECTION} {index}".lower() in taken:
        index += 1
    return f"{IMPLICIT_SECTION} {index}"


# ---------------------------------------------------------------------------
# Defaults from a template
# ---------------------------------------------------------------------------


def _template_student_columns(meta: Mapping[str, Any], codes_too: bool = True) -> List[str]:
    """Default report columns: who the student is, without noise.

    Name-like columns first (name grids, handwriting and ICR outputs called
    "...name..."): the first student detail is the title of checked sheets and
    report cards. Then the identity fields (roll number). Barcode/QR/ICR codes
    are added only when the sheet has no identity field (then they usually
    carry the roll number). Other info fields and contact details stay
    available but are not shown by default.
    """
    from src.generic.fields import role_columns, zone_columns

    identity: List[str] = list(role_columns(dict(meta), "identity"))
    names: List[str] = []
    codes: List[str] = []
    for field in meta.get("fields") or []:
        if field.get("kind") == "alpha":
            names.extend(role_columns({"fields": [field], "zones": []}, field.get("role") or "info"))
    for zone in meta.get("zones") or []:
        try:
            outputs = zone_columns(zone)
        except (KeyError, TypeError):
            continue
        kind = zone.get("kind")
        for column in outputs:
            if kind in ("handwriting", "icr") and re.search(r"(^|[_\s])name($|[_\s])", str(column), re.IGNORECASE):
                names.append(column)
            elif kind in ("barcode", "qr", "icr") and not identity:
                codes.append(column)
    unique: List[str] = []
    for column in names + identity + (codes if codes_too else []):
        if column not in unique:
            unique.append(column)
    return unique


def default_student_columns(meta: Mapping[str, Any], codes_too: bool = True) -> List[str]:
    """The student details a template suggests (a new evaluation's ``studentColumns``):
    its name fields, then its student ID, then (``codes_too``, only on a sheet
    without an ID field) its barcode/QR/ICR values; never the set field."""
    from src.generic.fields import role_columns

    set_columns = role_columns(dict(meta), "set")
    return [column for column in _template_student_columns(meta, codes_too) if column not in set_columns]


def default_config(meta: Optional[Mapping[str, Any]], name: Optional[str] = None) -> Dict[str, Any]:
    """A ready-to-edit config for a template's ``crator`` meta block.

    All question columns are scored with +1/0/0, one key set with empty
    answers, standard ranking, NTA percentiles. Student columns are the
    template's identity fields, its barcode/QR/ICR/handwriting zone outputs
    and its info fields (zones carry roll numbers and names on many sheets).
    """
    questions_meta: List[Dict[str, Any]] = []
    set_columns: List[str] = []
    student_columns: List[str] = []
    set_name = "A"
    if meta:
        from src.generic.fields import question_columns, role_columns, set_values

        questions_meta = question_columns(dict(meta))
        set_columns = role_columns(dict(meta), "set")
        student_columns = default_student_columns(meta)
        for field in meta.get("fields") or []:
            if field.get("role") == "set" and isinstance(field.get("values"), list) and field["values"]:
                # The first set as the sheet reads it: "A", or "AA" for a joined paper type (A A, B B ...).
                names = set_values(field)
                first = names[0] if names else field["values"][0]
                if isinstance(first, str) and first.strip():
                    set_name = first.strip()[:40]
                break
    raw = {
        "version": CONFIG_VERSION,
        "name": name or (str(meta.get("name")) if meta and meta.get("name") else "Evaluation"),
        "questions": [item["column"] for item in questions_meta],
        "setColumn": set_columns[0] if set_columns else None,
        "defaultSet": None,
        "sets": {set_name: {"answers": {}, "map": {}}},
        "sections": [],
        "marks": dict(DEFAULT_MARKS),
        "overrides": {},
        "totals": {"floor": None, "cap": None, "grace": {"mode": "none", "marks": 0}},
        "grading": {"bands": []},
        "pass": {"percent": None, "sectionMin": {}},
        "ranking": {"method": "standard", "tieBreak": [], "groupBy": None},
        "percentile": "nta",
        "studentColumns": student_columns,
        "errorSheets": "exclude",
    }
    return normalize_config(raw, questions_meta)


# ---------------------------------------------------------------------------
# Readable description (Excel "Settings" sheet, PDF)
# ---------------------------------------------------------------------------

PARTIAL_TEXT = {
    "none": "exact match required for multi-correct questions",
    "proportional": "partial credit in proportion to correct options chosen; any wrong option gives the wrong-answer marks",
    "proportional_penalty": "(correct chosen - wrong chosen) / total correct x full marks, never below 0",
    "jee_advanced": "JEE Advanced: full marks for all correct options, +3/+2/+1 (scaled) for 3/2/1 correct options with none wrong, otherwise the wrong-answer marks",
    "per_option": "each correct option chosen earns full/total-correct; each wrong option chosen adds wrong-marks/number-of-wrong-options",
}


def _marks_text(marks: Mapping[str, Any]) -> str:
    multi = marks.get("multi", "wrong")
    multi_text = (
        "multiple marks count as wrong"
        if multi == "wrong"
        else "multiple marks count as blank"
        if multi == "blank"
        else f"multiple marks {format_number(multi):s}"
    )
    return (
        f"correct {format_number(marks['correct'])}, wrong {format_number(marks['wrong'])}, "
        f"blank {format_number(marks['blank'])}; {multi_text}"
    )


TIE_BREAK_TEXT = {
    "fewerWrong": "fewer wrong answers",
    "moreCorrect": "more correct answers",
    "lowerWrongToCorrect": "lower wrong-to-correct ratio",
    # "id" orders by the scan's file name (engine._sheet_id), a stable order.
    "id": "file name (stable order)",
}


def _tie_break_text(token: str) -> str:
    if token.startswith(TIE_BREAK_SECTION_PREFIX):
        return f"higher {token[len(TIE_BREAK_SECTION_PREFIX):]} marks"
    return TIE_BREAK_TEXT.get(token, token)


def scheme_summary(config: Mapping[str, Any]) -> List[Tuple[str, str]]:
    """The marking scheme as ``(label, text)`` lines for people to read."""
    lines: List[Tuple[str, str]] = [
        ("Evaluation", str(config.get("name", ""))),
        ("Questions scored", str(len(config.get("questions") or []))),
        ("Default marks", _marks_text(config["marks"])),
    ]
    sets = config.get("sets") or {}
    lines.append(("Answer key sets", ", ".join(f"{name} ({len(body['answers'])} answers)" for name, body in sets.items())))
    if config.get("setColumn"):
        lines.append(("Set chosen by column", str(config["setColumn"])))
        lines.append(
            (
                "Blank or unknown set",
                f"use set {config['defaultSet']}" if config.get("defaultSet") else "flag the sheet and score it 0",
            )
        )
    for section in config.get("sections") or []:
        details = [_marks_text(section["marks"]), PARTIAL_TEXT[section["partial"]]]
        if section.get("attemptLimit"):
            details.append(f"only the first {section['attemptLimit']} attempted questions count")
        if section.get("cap") is not None:
            details.append(f"capped at {format_number(section['cap'])}")
        if section.get("floor") is not None:
            details.append(f"never below {format_number(section['floor'])}")
        lines.append((f"Section {section['name']} ({len(section['questions'])} Q)", "; ".join(details)))
    for column, override in (config.get("overrides") or {}).items():
        parts = []
        if override.get("drop"):
            parts.append("dropped (not scored, not in maximum)")
        if override.get("bonus") == "all":
            parts.append("bonus: full marks for everyone")
        elif override.get("bonus") == "attempted":
            parts.append("bonus: full marks for any response")
        if override.get("marks"):
            parts.append("marks " + ", ".join(f"{key} {format_number(value) if not isinstance(value, str) else value}" for key, value in override["marks"].items()))
        if override.get("weight", 1.0) != 1.0:
            parts.append(f"weight x{format_number(override['weight'])}")
        lines.append((f"Question {column}", "; ".join(parts)))
    totals = config.get("totals") or {}
    grace = totals.get("grace") or {}
    if totals.get("floor") is not None:
        lines.append(("Total floor", format_number(totals["floor"])))
    if totals.get("cap") is not None:
        lines.append(("Total cap", format_number(totals["cap"])))
    if grace.get("mode") == "uniform":
        lines.append(("Grace", f"{format_number(grace['marks'])} marks added to every total"))
    elif grace.get("mode") == "to_pass":
        lines.append(("Grace", f"up to {format_number(grace['marks'])} marks to reach the pass mark"))
    bands = (config.get("grading") or {}).get("bands") or []
    if bands:
        lines.append(("Grades", ", ".join(f"{band['grade']} >= {format_number(band['min'])}%" for band in bands)))
    pass_rule = config.get("pass") or {}
    if pass_rule.get("percent") is not None:
        text = f"{format_number(pass_rule['percent'])}% of the maximum"
        if pass_rule.get("sectionMin"):
            text += "; and " + ", ".join(
                f"{name} >= {format_number(value)}%" for name, value in pass_rule["sectionMin"].items()
            )
        lines.append(("Pass mark", text))
    ranking = config.get("ranking") or {}
    rank_text = {
        "standard": "standard competition (1, 2, 2, 4)",
        "dense": "dense (1, 2, 2, 3)",
        "ordinal": "ordinal (1, 2, 3, 4)",
        "modified": "modified competition (1, 3, 3, 4)",
        "fractional": "fractional (1, 2.5, 2.5, 4)",
    }[ranking.get("method", "standard")]
    lines.append(("Ranking", rank_text))
    if ranking.get("tieBreak"):
        lines.append(("Tie-breaks", " > ".join(_tie_break_text(token) for token in ranking["tieBreak"])))
    if ranking.get("groupBy"):
        lines.append(("Group ranks by", str(ranking["groupBy"])))
    lines.append(
        (
            "Percentile",
            "NTA: share of candidates scoring at or below"
            if config.get("percentile") == "nta"
            else "mid-rank: share below plus half of equal scores",
        )
    )
    lines.append(
        (
            "Unreadable sheets",
            "excluded from results" if config.get("errorSheets") == "exclude" else "listed as absent (0, not ranked)",
        )
    )
    return lines
