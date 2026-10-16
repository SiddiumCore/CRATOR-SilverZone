"""Score answer sheets against an evaluation config and analyse the test.

:func:`evaluate` is pure and deterministic: the same sheets and config always
give the same result dict (no clock, no randomness, no I/O).

Speed comes from judging each *distinct* response once. For every master
question the responses are turned into small integer codes; each
``(set, question, response)`` combination is judged once into lookup tables;
numpy then gathers marks/verdicts for all students at once. 20,000 sheets x 200
questions evaluate in roughly 1.5-2.5 seconds.

Design decisions (documented here because they change numbers):

* **Verdicts** -- ``blank, correct, wrong, multi, partial, bonus, dropped,
  invalid, ignored``. ``ignored`` marks attempted questions beyond a section's
  attempt limit. Unkeyed questions (no answer in the sheet's set and no bonus)
  are ``dropped`` for that set: not scored and not in the maximum.
* **Multi marks** -- the section ``multi`` policy applies whenever the key only
  accepts a single option, whatever the section's partial scheme: partial
  schemes judge multi-correct keys only. The verdict stays ``multi`` while the
  marks follow the policy.
* **Sets without answers** -- sheets of a set with an empty key are treated
  like an unknown set (scored 0, flagged ``unknown_set``, unranked, left out
  of statistics).
* **Bonus key ``*``** and override ``bonus: attempted`` -- any non-blank
  response (including invalid/multi) earns full marks; blank earns blank marks.
  ``bonus: all`` gives everyone full marks and counts as attempted for attempt
  limits (it consumes a slot in question order).
* **proportional_penalty** -- ``(correct chosen - wrong chosen) / total correct
  x full``, floored at 0: a net-negative response earns 0 (verdict ``wrong``),
  never negative marks.
* **per_option** -- each correct option chosen earns ``full / total correct``;
  each wrong option chosen adds ``wrong marks / number of wrong options`` (the
  wrong marks are negative for negative marking). Not floored: marking every
  option earns ``full + wrong``. Verdict ``correct`` only for the exact key.
* **jee_advanced** -- with ``k`` correct options chosen out of ``T`` and no
  wrong option: ``k == T`` full marks, else ``full * k / max(4, T)`` (exactly
  +3/+2/+1 of +4 for the official cases); any wrong option: the wrong marks.
* **Totals** -- section marks are clamped to the section floor/cap; the total
  is the sum, plus uniform grace, clamped to the total floor/cap. ``to_pass``
  grace then lifts a failing total to the pass mark when the shortfall is at
  most the grace marks and every section minimum is already met. Maxima use
  the section/total caps when lower than the natural maximum. Without a pass
  percent, only the section minimums decide pass / fail.
* **Precision** -- section marks and totals are rounded once to 6 decimals
  (float noise never splits a tie); the total adds the *unrounded* section
  marks, percents use unrounded marks, and the pass mark is compared at the
  same 6 decimals, so a total exactly on the pass mark always passes.
* **Tie-break counts** -- ``fewerWrong`` counts wrong + multi + invalid
  responses; ``lowerWrongToCorrect`` is that count divided by the correct count
  (0 correct: infinite, unless there is nothing wrong either).
* **Statistics population** -- sheets that were scored with a known set.
  Absent (error) sheets and sheets with an unknown set get total 0, no rank
  and are excluded from all statistics.
* **SD** -- population standard deviation (divide by N) for z/T scores,
  reliability and SEM; the sample SD (N-1) is also reported and used for the
  95% confidence interval of the mean (Student t).
* **Upper/lower 27% groups** -- ``n = floor(0.27 N + 0.5)`` (at least 1 when
  N >= 2). Students tied on the cut-off total share the remaining places
  fractionally, so the groups do not depend on input order.
* **Difficulty p** -- mean item credit: 1 correct/bonus, marks/full for
  partial credit (clipped to 0..1), 0 otherwise; negative marks never lower p.
  Item statistics use the key verdict *before* drop/bonus overrides so a
  dropped (miskeyed) item can still be inspected, and before attempt limits
  (an answer beyond a section's limit still shows whether it was right).
* **Point-biserial** -- corrected item-rest Pearson correlation of item credit
  with (sum of all item marks - this item's marks).
* **Possible miskey** -- single-answer items only: a distractor chosen by more
  students than the key, or a distractor (chosen by at least 2 students and
  5%) whose point-biserial is positive and higher than the key's.
* **Item flags** (too easy/hard, low/negative discrimination, miskey,
  nonfunctional distractor) are only raised with at least
  ``MIN_FLAG_STUDENTS`` (10) evaluated students; the statistics themselves are
  always reported.
* **Reliability** -- KR-20 on dichotomous correct/not-correct and Cronbach's
  alpha on item marks, both over scored items with population variances;
  ``SEM = SD x sqrt(1 - alpha)`` (KR-20 when alpha is undefined).
"""

from __future__ import annotations

import math
import operator
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from src.scoring.config import (
    KEY_ANY,
    KEY_BONUS,
    KEY_NUM,
    KEY_SET,
    TIE_BREAK_SECTION_PREFIX,
    AnswerKey,
    OptionSpace,
    implicit_section_name,
    is_numeric_question,
    merge_marks,
    multi_marks,
    normalize_config,
    parse_answer,
    parse_number,
)

VERDICTS: Tuple[str, ...] = (
    "blank",
    "correct",
    "wrong",
    "multi",
    "partial",
    "bonus",
    "dropped",
    "invalid",
    "ignored",
)
BLANK, CORRECT, WRONG, MULTI, PARTIAL, BONUS, DROPPED, INVALID, IGNORED = range(len(VERDICTS))
COUNTED_VERDICTS: Tuple[Tuple[str, int], ...] = (
    ("correct", CORRECT),
    ("wrong", WRONG),
    ("blank", BLANK),
    ("multi", MULTI),
    ("partial", PARTIAL),
    ("invalid", INVALID),
    ("bonus", BONUS),
    ("ignored", IGNORED),
)

FLAG_TEXT: Dict[str, str] = {
    "too_easy": "Too easy (p > 0.90)",
    "too_hard": "Too hard (p < 0.30)",
    "low_discrimination": "Low discrimination (D < 0.20)",
    "negative_discrimination": "Negative discrimination",
    "possible_miskey": "Possible miskey",
    "nonfunctional_distractor": "Distractor chosen by < 5%",
    "dropped": "Dropped",
    "bonus": "Bonus",
    "unkeyed": "No answer key",
}

MIN_FLAG_STUDENTS = 10  # statistical item flags need at least this many evaluated students

_STATE_BLANK, _STATE_INVALID, _STATE_OK = 0, 1, 2
_NUMERIC_EPS = 1e-9
_ROUND = 6  # internal rounding of totals so float noise never breaks ties
_EPS = 1e-9
_T_975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
          9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145, 15: 2.131,
          16: 2.120, 17: 2.110, 18: 2.101, 19: 2.093, 20: 2.086, 21: 2.080, 22: 2.074,
          23: 2.069, 24: 2.064, 25: 2.060, 26: 2.056, 27: 2.052, 28: 2.048, 29: 2.045, 30: 2.042}


# ---------------------------------------------------------------------------
# Numeric helpers (public ones are reused by the report writers and tests)
# ---------------------------------------------------------------------------


def _r(value: Any, digits: int = 4) -> Optional[float]:
    """Round to a JSON-friendly float; None/NaN/inf become None."""
    if value is None:
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    rounded = round(number, digits)
    return 0.0 if rounded == 0 else rounded


def _num_out(value: float, digits: int = 4) -> Any:
    """Marks for output: an int when integral, else a rounded float."""
    rounded = round(float(value), digits)
    if rounded == int(rounded) and abs(rounded) < 1e15:
        return int(rounded)
    return rounded


def _t_critical(df: int) -> float:
    """Two-sided 95% Student t critical value (table, then Cornish-Fisher)."""
    if df in _T_975:
        return _T_975[df]
    z = 1.959963985
    return z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df ** 2)


def _pearson(x: np.ndarray, y: np.ndarray) -> Optional[float]:
    if x.size < 2:
        return None
    xm = x - x.mean()
    ym = y - y.mean()
    denominator = math.sqrt(float((xm * xm).sum()) * float((ym * ym).sum()))
    if denominator <= 1e-12:
        return None
    return float((xm * ym).sum()) / denominator


def _pearson_columns(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Pearson r of each column of ``x`` (n, k) with vector ``y`` (n,); NaN where undefined."""
    if x.shape[0] < 2 or x.shape[1] == 0:
        return np.full(x.shape[1], np.nan)
    xm = x - x.mean(axis=0)
    ym = (y - y.mean())[:, None]
    denominator = np.sqrt((xm * xm).sum(axis=0) * float((ym * ym).sum()))
    numerator = (xm * ym).sum(axis=0)
    safe = denominator > 1e-12
    return np.where(safe, numerator / np.where(safe, denominator, 1.0), np.nan)


def _nice_step(raw: float) -> float:
    """Smallest 'nice' step (1, 2, 2.5, 4, 5 x 10^k) not below ``raw``."""
    if raw <= 0:
        return 1.0
    base = 10 ** math.floor(math.log10(raw))
    for multiple in (1, 2, 2.5, 4, 5, 10):
        if raw <= multiple * base + 1e-12:
            return multiple * base
    return 10 * base


def histogram(values: Sequence[float]) -> Dict[str, List[float]]:
    """Histogram with readable bin edges (one bin per mark for small integer ranges)."""
    data = np.asarray(values, dtype=float)
    if data.size == 0:
        return {"edges": [], "counts": []}
    low, high = float(data.min()), float(data.max())
    integral = bool(np.all(np.abs(data - np.round(data)) < 1e-9))
    if high - low < 1e-9:
        edges = np.array([low - 0.5, low + 0.5])
    elif integral and high - low <= 30:
        edges = np.arange(math.floor(low) - 0.5, math.ceil(high) + 1.0, 1.0)
    else:
        target = int(min(28, max(8, round(1.2 * math.sqrt(data.size)))))
        step = _nice_step((high - low) / target)
        if integral:
            step = max(1.0, round(step))
        start = math.floor(low / step) * step
        stop = math.ceil((high + 1e-9) / step) * step
        if stop <= high:
            stop += step
        edges = np.arange(start, stop + step / 2, step)
    # Count with the edges as published: 0.65 + 7 x 0.05 is 1.0000000000000002 in
    # floating point, which put a total of exactly 1 in the 0.95-1 bar.
    edges = np.round(edges, 9)
    counts, edges = np.histogram(data, bins=edges)
    return {"edges": [_r(edge, 6) for edge in edges], "counts": [int(count) for count in counts]}


def describe(values: Sequence[float]) -> Dict[str, Any]:
    """Descriptive statistics (population SD; sample SD for the mean's 95% CI)."""
    data = np.asarray(values, dtype=float)
    n = int(data.size)
    if n == 0:
        empty: Dict[str, Any] = {key: None for key in (
            "mean", "median", "sd", "sdSample", "variance", "min", "max", "range",
            "q1", "q3", "iqr", "skewness", "kurtosis", "ci95")}
        empty.update({"n": 0, "modes": [], "modeCount": 0})
        return empty
    mean = float(data.mean())
    centered = data - mean
    variance = float((centered ** 2).mean())
    sd = math.sqrt(variance)
    sd_sample = math.sqrt(float((centered ** 2).sum()) / (n - 1)) if n > 1 else None
    q1, median, q3 = (float(value) for value in np.percentile(data, [25, 50, 75]))
    skewness = kurtosis = None
    if sd > 1e-12:
        skewness = float((centered ** 3).mean()) / sd ** 3
        kurtosis = float((centered ** 4).mean()) / variance ** 2 - 3.0
    counter = Counter(np.round(data, _ROUND).tolist())
    top = max(counter.values())
    modes = sorted(value for value, count in counter.items() if count == top) if (top > 1 or n == 1) else []
    ci95 = None
    if sd_sample is not None:
        half = _t_critical(n - 1) * sd_sample / math.sqrt(n)
        ci95 = [_r(mean - half), _r(mean + half)]
    return {
        "n": n,
        "mean": _r(mean),
        "median": _r(median),
        "modes": [_r(value) for value in modes[:10]],
        "modeCount": top if modes else 0,
        "sd": _r(sd),
        "sdSample": _r(sd_sample),
        "variance": _r(variance),
        "min": _r(data.min()),
        "max": _r(data.max()),
        "range": _r(data.max() - data.min()),
        "q1": _r(q1),
        "q3": _r(q3),
        "iqr": _r(q3 - q1),
        "skewness": _r(skewness),
        "kurtosis": _r(kurtosis),
        "ci95": ci95,
    }


def percent_bands(percents: Sequence[float]) -> List[Dict[str, Any]]:
    """Counts in 0-10, 10-20, ..., 90-100 percent bands (values clipped to 0..100)."""
    data = np.clip(np.asarray(percents, dtype=float), 0, 100)
    counts = np.histogram(data, bins=np.arange(0, 101, 10))[0] if data.size else np.zeros(10, int)
    return [
        {"label": f"{low}-{low + 10}", "min": low, "max": low + 10, "count": int(counts[index])}
        for index, low in enumerate(range(0, 100, 10))
    ]


def assign_ranks(keys: Sequence[Tuple[Any, ...]], method: str) -> List[Any]:
    """Rank rows by ``keys`` (smaller is better); equal keys are ties.

    ``standard`` 1,2,2,4 · ``dense`` 1,2,2,3 · ``ordinal`` 1,2,3,4 (ties in input
    order) · ``modified`` 1,3,3,4 · ``fractional`` 1,2.5,2.5,4.
    """
    n = len(keys)
    order = sorted(range(n), key=lambda index: (keys[index], index))
    ranks: List[Any] = [None] * n
    position = 0
    dense = 0
    while position < n:
        end = position
        while end + 1 < n and keys[order[end + 1]] == keys[order[position]]:
            end += 1
        dense += 1
        for offset in range(position, end + 1):
            if method == "dense":
                rank: Any = dense
            elif method == "ordinal":
                rank = offset + 1
            elif method == "modified":
                rank = end + 1
            elif method == "fractional":
                value = (position + end + 2) / 2
                rank = int(value) if value == int(value) else value
            else:
                rank = position + 1
            ranks[order[offset]] = rank
        position = end + 1
    return ranks


def group_size(n: int) -> int:
    """Size of the upper/lower 27% groups: ``floor(0.27 n + 0.5)``, at least 1 for n >= 2."""
    if n < 2:
        return 0
    return max(1, int(math.floor(0.27 * n + 0.5)))


def group_weights(totals: np.ndarray, size: int, upper: bool) -> np.ndarray:
    """Membership weights of the top (``upper``) or bottom ``size`` students.

    Students strictly beyond the cut-off total weigh 1; students tied at the
    cut-off share the remaining places equally, so weights always sum to
    ``size`` and do not depend on input order.
    """
    weights = np.zeros(totals.size, dtype=float)
    if size <= 0 or totals.size == 0:
        return weights
    ordered = np.sort(totals)
    cutoff = ordered[-size] if upper else ordered[size - 1]
    beyond = totals > cutoff if upper else totals < cutoff
    tied = totals == cutoff
    weights[beyond] = 1.0
    remaining = size - int(beyond.sum())
    if remaining > 0 and tied.any():
        weights[tied] = remaining / int(tied.sum())
    return weights


def grade_for(bands: Sequence[Mapping[str, Any]], percent: float) -> Optional[str]:
    """Grade of ``percent`` from bands sorted by descending ``min``.

    The lowest band also catches percents below it when its minimum is <= 0
    (negative marking can push a percent below zero).
    """
    for position, band in enumerate(bands):
        if percent >= band["min"] - _EPS:
            return band["grade"]
        if position == len(bands) - 1 and band["min"] <= 0:
            return band["grade"]
    return None


# ---------------------------------------------------------------------------
# Plan: questions, sections, sets
# ---------------------------------------------------------------------------


@dataclass
class _Question:
    index: int
    column: str
    section: int
    marks: Dict[str, Any]
    partial: str
    weight: float
    drop: bool
    bonus: Optional[str]
    numeric: bool
    space: OptionSpace
    kind: str


@dataclass
class _Section:
    index: int
    name: str
    members: List[int]
    marks: Dict[str, Any]
    partial: str
    limit: Optional[int]
    cap: Optional[float]
    floor: Optional[float]


@dataclass
class _Plan:
    """Everything derived from the config alone (independent of the sheets)."""

    config: Dict[str, Any]
    questions: List[_Question]
    sections: List[_Section]
    set_names: List[str]
    column_of: List[List[Optional[str]]]  # [set][master] -> physical column; last row = unknown set
    keys: List[List[Optional[AnswerKey]]]  # [set][master]
    physical_order: List[List[Tuple[str, int]]]  # [set] -> [(column, master)] in sheet order
    qmax: np.ndarray  # (sets, questions) max marks; NaN = not scored in that set
    reference_set: int

    @property
    def unknown(self) -> int:
        """Index of the pseudo-set used for sheets whose set is blank/unknown."""
        return len(self.set_names)


def _preview(items: Sequence[str], limit: int = 6) -> str:
    shown = ", ".join(items[:limit])
    return shown + (f" and {len(items) - limit} more" if len(items) > limit else "")


def _build_sections(config: Dict[str, Any], columns: List[str]) -> Tuple[List[_Section], Dict[str, int]]:
    position = {column: index for index, column in enumerate(columns)}
    sections: List[_Section] = []
    section_of: Dict[str, int] = {}
    for raw in config["sections"]:
        members = [position[column] for column in raw["questions"] if column in position]
        if not members:
            continue
        index = len(sections)
        sections.append(_Section(index, raw["name"], members, raw["marks"], raw["partial"],
                                 raw["attemptLimit"], raw["cap"], raw["floor"]))
        section_of.update((columns[member], index) for member in members)
    leftovers = [index for index, column in enumerate(columns) if column not in section_of]
    if leftovers:
        index = len(sections)
        name = implicit_section_name(section.name for section in sections)
        sections.append(_Section(index, name, leftovers, config["marks"], "none", None, None, None))
        section_of.update((columns[member], index) for member in leftovers)
    return sections, section_of


def _build_plan(config: Dict[str, Any], questions_meta: Sequence[Mapping[str, Any]], warnings: List[str]) -> _Plan:
    meta_by_column = {str(item["column"]): dict(item) for item in questions_meta}
    columns: List[str] = list(config["questions"])
    position = {column: index for index, column in enumerate(columns)}
    sections, section_of = _build_sections(config, columns)

    questions: List[_Question] = []
    for index, column in enumerate(columns):
        section = sections[section_of[column]]
        override = config["overrides"].get(column) or {}
        meta = meta_by_column.get(column)
        numeric = is_numeric_question(meta) if meta is not None else False
        questions.append(
            _Question(
                index=index,
                column=column,
                section=section.index,
                marks=merge_marks(section.marks, override.get("marks")),
                partial=section.partial,
                weight=float(override.get("weight", 1.0)),
                drop=bool(override.get("drop")),
                bonus=override.get("bonus"),
                numeric=numeric,
                space=OptionSpace((meta or {}).get("options") or ()),
                kind=str((meta or {}).get("kind") or ("numeric" if numeric else "mcq")),
            )
        )

    set_names = list(config["sets"])
    column_of: List[List[Optional[str]]] = []
    keys: List[List[Optional[AnswerKey]]] = []
    physical_order: List[List[Tuple[str, int]]] = []
    qmax = np.full((len(set_names), len(columns)), np.nan)
    for set_index, set_name in enumerate(set_names):
        body = config["sets"][set_name]
        mapping = body.get("map") or {}
        inverse = {master: column for column, master in mapping.items()}
        row_columns: List[Optional[str]] = []
        row_keys: List[Optional[AnswerKey]] = []
        missing: List[str] = []
        unkeyed: List[str] = []
        for question in questions:
            column = inverse.get(question.column)
            if column is None and question.column not in mapping:
                column = question.column  # unmapped columns are their own master
            if column is None:
                missing.append(question.column)
            key = None
            if column is not None and column in body["answers"]:
                try:
                    key = parse_answer(body["answers"][column], meta_by_column.get(column))
                except ValueError:  # already reported by normalize_config
                    key = None
            if key is None and not question.bonus and not question.drop:
                unkeyed.append(question.column)
            if not question.drop and (key is not None or question.bonus is not None):
                qmax[set_index, question.index] = float(question.marks["correct"]) * question.weight
            row_columns.append(column)
            row_keys.append(key)
        if missing:
            warnings.append(
                f"Set {set_name}: no column maps to {_preview(missing)}; those questions are not scored for this set"
            )
        if unkeyed and len(unkeyed) == len(questions):
            warnings.append(f"Set {set_name} has no answers yet; enter or import an answer key")
        elif unkeyed:
            warnings.append(
                f"Set {set_name}: {len(unkeyed)} question(s) have no answer ({_preview(unkeyed)}) and are not scored"
            )
        column_of.append(row_columns)
        keys.append(row_keys)
        physical_order.append(sorted(
            ((column, question.index) for question, column in zip(questions, row_columns) if column is not None),
            key=lambda pair: position.get(pair[0], len(position)),
        ))
    # Unknown-set pseudo-set: master columns, no keys, nothing scored.
    column_of.append([question.column for question in questions])
    keys.append([None] * len(questions))
    physical_order.append([(question.column, question.index) for question in questions])

    # Question Analysis, reliability and the batch maximum follow one set: the default set when it has answers,
    # else the first set that has answers, so an unused empty set cannot give every question a maximum of 0.
    default_set = config.get("defaultSet")
    default_index = set_names.index(default_set) if default_set in set_names else None
    keyed = [index for index, name in enumerate(set_names) if config["sets"][name].get("answers")]
    if default_index is not None and (default_index in keyed or not keyed):
        reference = default_index
    else:
        reference = keyed[0] if keyed else 0
    return _Plan(config, questions, sections, set_names, column_of, keys, physical_order, qmax, reference)


# ---------------------------------------------------------------------------
# Judging one response
# ---------------------------------------------------------------------------


def _parse_response(text: str, question: _Question) -> Tuple[int, Any]:
    """Classify a raw response as ``(state, payload)``.

    Option questions give a frozenset of options; numeric questions a float.
    A numeric response made only of blank digits ('?') is blank; any other
    '?' (blank digit) or '*' (multi-marked digit) makes it invalid.
    """
    stripped = text.strip()
    if question.numeric:
        if not stripped or all(char in "? " for char in stripped):
            return _STATE_BLANK, None
        if "*" in stripped or "?" in stripped:
            return _STATE_INVALID, None
        number = parse_number(stripped.replace(" ", ""))
        return (_STATE_INVALID, None) if number is None else (_STATE_OK, number)
    if not stripped:
        return _STATE_BLANK, None
    tokens = question.space.split(stripped)
    if tokens is None:
        return _STATE_INVALID, None
    if not tokens:
        return _STATE_BLANK, None
    return _STATE_OK, frozenset(tokens)


def _judge(state: int, payload: Any, key: AnswerKey, question: _Question) -> Tuple[int, float, float]:
    """Verdict, marks and credit (0..1) of a parsed response under ``key``.

    Overrides (drop/bonus/weight) are applied by the caller.
    """
    marks = question.marks
    full, wrong, blank = float(marks["correct"]), float(marks["wrong"]), float(marks["blank"])
    if state == _STATE_BLANK:
        return BLANK, blank, 0.0
    if key.kind == KEY_BONUS:
        return BONUS, full, 1.0
    if state == _STATE_INVALID:
        return INVALID, wrong, 0.0
    if key.kind == KEY_NUM:
        if not isinstance(payload, float):
            return WRONG, wrong, 0.0
        tolerance = _NUMERIC_EPS * max(1.0, abs(payload))
        hit = any(low - tolerance <= payload <= high + tolerance for low, high in key.intervals)
        return (CORRECT, full, 1.0) if hit else (WRONG, wrong, 0.0)
    if not isinstance(payload, frozenset):
        return WRONG, wrong, 0.0
    chosen = payload
    if key.kind == KEY_ANY:
        if len(chosen) > 1 and key.single_answer:
            return MULTI, multi_marks(marks), 0.0
        return (CORRECT, full, 1.0) if chosen in key.alternatives else (WRONG, wrong, 0.0)
    target = key.options  # KEY_SET: every listed option is required
    mode = question.partial
    # Partial schemes are for multi-correct keys only: a single-correct question
    # in a partial-marking section keeps normal right/wrong marks and the
    # multi-mark policy (as in JEE Advanced, and as the UI describes the setting).
    if mode == "none" or len(target) == 1:
        if len(chosen) > 1 and len(target) == 1:
            return MULTI, multi_marks(marks), 0.0
        return (CORRECT, full, 1.0) if chosen == target else (WRONG, wrong, 0.0)
    total = len(target)
    hits = len(chosen & target)
    misses = len(chosen - target)
    if hits == total and misses == 0:
        return CORRECT, full, 1.0
    if mode == "proportional":
        if misses:
            return WRONG, wrong, 0.0
        value = full * hits / total
    elif mode == "proportional_penalty":
        value = max(0.0, full * (hits - misses) / total)
        if value <= 0:
            return WRONG, 0.0, 0.0
    elif mode == "jee_advanced":
        if misses:
            return WRONG, wrong, 0.0
        value = full * hits / max(4, total)
    else:  # per_option
        wrong_options = len(question.space.options) - total if question.space.options else misses
        penalty = wrong / wrong_options if wrong_options > 0 else 0.0
        value = full * hits / total + penalty * misses
        if value <= 0:
            return WRONG, value, 0.0
    credit = min(1.0, max(0.0, value / full)) if full > 0 else 0.0
    return PARTIAL, value, credit


def _effective(
    state: int, base: Optional[Tuple[int, float, float]], question: _Question, unknown_set: bool
) -> Tuple[int, float, bool]:
    """Apply drop/bonus/weight to a base judgement: ``(verdict, marks, attempted)``.

    ``attempted`` means the question uses an attempt-limit slot.
    """
    full = float(question.marks["correct"]) * question.weight
    if unknown_set or question.drop:
        return DROPPED, 0.0, False
    if question.bonus == "all":
        return BONUS, full, True
    if question.bonus == "attempted":
        if state == _STATE_BLANK:
            return BLANK, float(question.marks["blank"]) * question.weight, False
        return BONUS, full, True
    if base is None:
        return DROPPED, 0.0, False
    return base[0], base[1] * question.weight, state != _STATE_BLANK


# ---------------------------------------------------------------------------
# Evaluation stages
# ---------------------------------------------------------------------------


@dataclass
class _Batch:
    """The sheets split into scored rows, absent rows and excluded sheets."""

    entries: List[Dict[str, Any]]  # one per student row, in sheet order
    rows: List[Dict[str, Any]]  # scored entries; list index == matrix row
    excluded: List[Dict[str, Any]]
    set_idx: np.ndarray  # (rows,) set index per scored row (plan.unknown = unknown set)
    groups: Dict[int, np.ndarray]  # set index -> matrix rows

    @property
    def n(self) -> int:
        return len(self.rows)


@dataclass
class _Grid:
    """Per student x master-question matrices."""

    codes: np.ndarray  # response code
    texts: List[List[str]]  # [question][code] -> raw response
    parsed: List[List[Tuple[int, Any]]]  # [question][code] -> (state, payload)
    records: List[List[List[Dict[str, Any]]]]  # [question][set][code] -> output record
    marks: np.ndarray
    verdicts: np.ndarray
    attempted: np.ndarray  # uses an attempt-limit slot
    answered: np.ndarray  # non-blank response
    credit: np.ndarray  # base credit for item analysis (NaN = unkeyed)
    ignored: List[Tuple[int, int]] = field(default_factory=list)  # (row, question) beyond attempt limit


@dataclass
class _Scores:
    """Section and total scores per scored row."""

    section_marks: np.ndarray  # (rows, sections)
    section_max: np.ndarray  # (sets + 1, sections)
    section_answered: np.ndarray  # (rows, sections)
    section_percent: np.ndarray  # (rows, sections)
    counts: np.ndarray  # (rows, sections, verdicts)
    student_max: np.ndarray  # (rows,)
    total_max_by_set: np.ndarray  # (sets + 1,)
    raw_totals: np.ndarray
    grace: np.ndarray
    totals: np.ndarray
    percent: np.ndarray
    passed: np.ndarray
    pass_enabled: bool
    section_min: Dict[int, float]
    population: np.ndarray  # matrix rows in the statistics population


def _sheet_id(sheet: Mapping[str, Any], index: int) -> str:
    return str(sheet.get("rel") or sheet.get("file") or sheet.get("path") or f"sheet-{index + 1}")


def _split_sheets(sheets: Sequence[Mapping[str, Any]], plan: _Plan, warnings: List[str]) -> _Batch:
    config = plan.config
    set_column = config.get("setColumn")
    lookup = {name.lower(): index for index, name in enumerate(plan.set_names)}
    default = config.get("defaultSet")
    default_index = plan.set_names.index(default) if default in plan.set_names else None
    # A set without any answers cannot be scored: its sheets are treated like an
    # unknown set (scored 0, flagged, left out of ranks and statistics) instead
    # of getting 0 out of 0 and passing.
    unkeyed = {index for index, name in enumerate(plan.set_names) if not (config["sets"].get(name) or {}).get("answers")}
    unkeyed_counts: Dict[str, int] = {}
    entries: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for index, sheet in enumerate(sheets):
        status = str(sheet.get("status") or "ok")
        entry: Dict[str, Any] = {"index": index, "sheet": sheet, "status": status, "flags": []}
        if status == "error":
            if config["errorSheets"] == "exclude":
                excluded.append({"id": _sheet_id(sheet, index), "file": str(sheet.get("file") or ""),
                                 "reason": "unreadable sheet (OMR error)"})
                continue
            entry["absent"] = True
            entry["flags"].append("absent")
            entries.append(entry)
            continue
        raw_set = (sheet.get("values") or {}).get(set_column, "") if set_column else ""
        text = str(raw_set or "").strip().lower()
        if not set_column:
            set_index = default_index if default_index is not None else 0
        elif text and text in lookup:
            set_index = lookup[text]
        elif default_index is not None:
            set_index = default_index
            entry["flags"].append("default_set")
        else:
            set_index = plan.unknown
            entry["flags"].append("unknown_set")
        if set_index != plan.unknown and set_index in unkeyed:
            name = plan.set_names[set_index]
            unkeyed_counts[name] = unkeyed_counts.get(name, 0) + 1
            set_index = plan.unknown
            entry["flags"].append("unknown_set")
        if status == "review":
            entry["flags"].append("review")
        entry["set"] = set_index
        entry["setValue"] = str(raw_set or "")
        entry["row"] = len(rows)
        rows.append(entry)
        entries.append(entry)

    if sheets and set_column and not any(set_column in (sheet.get("values") or {}) for sheet in sheets):
        warnings.append(f"Set column '{set_column}' was not found on any sheet")
    if len(plan.set_names) > 1 and not set_column:
        warnings.append(
            f"There are {len(plan.set_names)} answer-key sets but no set column; set "
            f"{plan.set_names[default_index if default_index is not None else 0]} is used for every sheet"
        )
    for name, count in unkeyed_counts.items():
        warnings.append(f"{count} sheet{'' if count == 1 else 's'} {'uses' if count == 1 else 'use'} set {name}, which has no answer key yet; "
                        f"{'it is' if count == 1 else 'they are'} scored 0 and flagged")
    set_idx = np.array([entry["set"] for entry in rows], dtype=np.int64)
    unknown_count = int((set_idx == plan.unknown).sum()) - sum(unkeyed_counts.values())
    if unknown_count:
        warnings.append(
            f"{unknown_count} sheet{'' if unknown_count == 1 else 's'} {'has' if unknown_count == 1 else 'have'} a blank or unknown set "
            f"in '{set_column}'; {'it is' if unknown_count == 1 else 'they are'} scored 0 and flagged. Correct the set value or choose a default set."
        )
    groups = {int(value): np.nonzero(set_idx == value)[0] for value in np.unique(set_idx).tolist()}
    return _Batch(entries, rows, excluded, set_idx, groups)


def _encode_responses(plan: _Plan, batch: _Batch) -> Tuple[np.ndarray, List[List[str]]]:
    """Integer response codes per (row, master question); code 0 is blank ''."""
    n_questions = len(plan.questions)
    codes = np.zeros((batch.n, n_questions), dtype=np.int32)
    texts: List[List[str]] = [[""] for _ in range(n_questions)]
    vocab: List[Dict[Any, int]] = [{"": 0} for _ in range(n_questions)]
    for set_index, members in batch.groups.items():
        present = [(j, column) for j, column in enumerate(plan.column_of[set_index]) if column is not None]
        if not present:
            continue
        names = [column for _j, column in present]
        getter = operator.itemgetter(*names)
        table = []
        for row in members.tolist():
            values = batch.rows[row]["sheet"].get("values") or {}
            try:
                picked = getter(values)
            except KeyError:
                picked = tuple(values.get(name, "") for name in names) if len(names) > 1 else values.get(names[0], "")
            table.append(picked if len(names) > 1 else (picked,))
        for (j, _column), column_values in zip(present, zip(*table)):
            known = vocab[j]
            for value in set(column_values) - known.keys():
                known[value] = len(texts[j])
                texts[j].append("" if value is None else str(value))
            codes[members, j] = np.fromiter(map(known.__getitem__, column_values), dtype=np.int32,
                                            count=len(column_values))
    return codes, texts


def _score_grid(plan: _Plan, batch: _Batch, codes: np.ndarray, texts: List[List[str]]) -> _Grid:
    """Judge every distinct response once per set and gather the matrices."""
    n, n_questions, n_sets = batch.n, len(plan.questions), len(plan.set_names)
    marks = np.zeros((n, n_questions), dtype=np.float64)
    verdicts = np.zeros((n, n_questions), dtype=np.int8)
    attempted = np.zeros((n, n_questions), dtype=bool)
    answered = np.zeros((n, n_questions), dtype=bool)
    credit = np.full((n, n_questions), np.nan, dtype=np.float64)
    parsed: List[List[Tuple[int, Any]]] = []
    records: List[List[List[Dict[str, Any]]]] = []
    for question in plan.questions:
        j = question.index
        responses = [_parse_response(text, question) for text in texts[j]]
        parsed.append(responses)
        shape = (n_sets + 1, len(responses))
        lut_marks, lut_credit = np.zeros(shape), np.full(shape, np.nan)
        lut_verdict, lut_attempted = np.full(shape, DROPPED, dtype=np.int8), np.zeros(shape, dtype=bool)
        question_records: List[List[Dict[str, Any]]] = []
        for set_index in range(n_sets + 1):
            key = plan.keys[set_index][j]
            display = key.display if key is not None else ""
            set_records = []
            for code, (state, payload) in enumerate(responses):
                base = _judge(state, payload, key, question) if key is not None else None
                verdict, value, uses_slot = _effective(state, base, question, set_index == plan.unknown)
                if base is not None:
                    lut_credit[set_index, code] = base[2]
                lut_verdict[set_index, code] = verdict
                lut_marks[set_index, code] = value
                lut_attempted[set_index, code] = uses_slot
                set_records.append({"r": texts[j][code], "k": display, "v": VERDICTS[verdict], "m": _num_out(value)})
            question_records.append(set_records)
        records.append(question_records)
        if n:
            column_codes = codes[:, j]
            marks[:, j] = lut_marks[batch.set_idx, column_codes]
            verdicts[:, j] = lut_verdict[batch.set_idx, column_codes]
            attempted[:, j] = lut_attempted[batch.set_idx, column_codes]
            credit[:, j] = lut_credit[batch.set_idx, column_codes]
            non_blank = np.array([state != _STATE_BLANK for state, _payload in responses], dtype=bool)
            answered[:, j] = non_blank[column_codes]
    return _Grid(codes, texts, parsed, records, marks, verdicts, attempted, answered, credit)


def _apply_attempt_limits(plan: _Plan, batch: _Batch, grid: _Grid) -> None:
    """Zero attempted questions beyond each section's limit, in sheet order."""
    for section in plan.sections:
        if not section.limit:
            continue
        member_set = set(section.members)
        for set_index, members in batch.groups.items():
            if set_index == plan.unknown:
                continue
            ordered = [j for _column, j in plan.physical_order[set_index] if j in member_set]
            if len(ordered) <= section.limit:
                continue
            block = grid.attempted[np.ix_(members, ordered)]
            over = block & (np.cumsum(block, axis=1) > section.limit)
            if over.any():
                hit_rows, hit_cols = np.nonzero(over)
                rows_abs = members[hit_rows]
                cols_abs = np.asarray(ordered)[hit_cols]
                grid.verdicts[rows_abs, cols_abs] = IGNORED
                grid.marks[rows_abs, cols_abs] = 0.0
                grid.ignored.extend(zip(rows_abs.tolist(), cols_abs.tolist()))


def _section_maxima(plan: _Plan) -> Tuple[np.ndarray, np.ndarray]:
    """``(section_max[set, section], total_max[set])``; the last row is the unknown set."""
    n_sets = len(plan.set_names)
    section_max = np.zeros((n_sets + 1, len(plan.sections)))
    for section in plan.sections:
        for set_index in range(n_sets):
            values = plan.qmax[set_index, section.members]
            values = np.sort(values[~np.isnan(values)])[::-1]
            if section.limit:
                values = values[: section.limit]
            maximum = float(values.sum())
            if section.cap is not None:
                maximum = min(maximum, section.cap)
            section_max[set_index, section.index] = maximum
    if n_sets:
        section_max[plan.unknown] = section_max[plan.reference_set]
    total_max = section_max.sum(axis=1)
    cap = plan.config["totals"]["cap"]
    if cap is not None:
        total_max = np.minimum(total_max, cap)
    return section_max, total_max


def _safe_percent(marks: np.ndarray, maximum: np.ndarray) -> np.ndarray:
    positive = maximum > 0
    return np.where(positive, 100.0 * marks / np.where(positive, maximum, 1.0), 0.0)


def _compute_scores(plan: _Plan, batch: _Batch, grid: _Grid, warnings: List[str]) -> _Scores:
    config = plan.config
    n, n_sections, n_verdicts = batch.n, len(plan.sections), len(VERDICTS)
    section_max, total_max = _section_maxima(plan)
    scored = batch.set_idx != plan.unknown

    section_marks = np.zeros((n, n_sections))
    section_exact = np.zeros((n, n_sections))  # before the internal rounding: the total adds these
    section_answered = np.zeros((n, n_sections), dtype=np.int64)
    counts = np.zeros((n, n_sections, n_verdicts), dtype=np.int32)
    offsets = (np.arange(n, dtype=np.int64) * n_verdicts)[:, None]
    if n:
        for section in plan.sections:
            members = section.members
            values = grid.marks[:, members].sum(axis=1)
            if section.floor is not None:
                values = np.maximum(values, section.floor)
            if section.cap is not None:
                values = np.minimum(values, section.cap)
            section_exact[:, section.index] = np.where(scored, values, 0.0)
            section_marks[:, section.index] = np.round(section_exact[:, section.index], _ROUND)
            section_answered[:, section.index] = grid.answered[:, members].sum(axis=1)
            flat = (grid.verdicts[:, members].astype(np.int64) + offsets).ravel()
            counts[:, section.index, :] = np.bincount(flat, minlength=n * n_verdicts).reshape(n, n_verdicts)
    student_max = total_max[batch.set_idx]
    student_section_max = section_max[batch.set_idx]
    # Percents from the unrounded marks (2/3 of 2 marks is 33.3333%, not 33.3334%).
    section_percent = _safe_percent(section_exact, student_section_max)

    totals_cfg = config["totals"]
    grace_cfg = totals_cfg["grace"]
    # The total adds the section marks before rounding and is rounded once:
    # adding rounded sections made 5/6 + 31/3 + 1/3 + 1/2 = 11.999999, not 12,
    # which split a tie and could fail a student sitting exactly on the pass mark.
    exact_totals = section_exact.sum(axis=1)
    raw_totals = np.round(exact_totals, _ROUND)
    grace = np.zeros(n)
    totals = exact_totals.copy()
    if grace_cfg["mode"] == "uniform" and grace_cfg["marks"]:
        grace = np.where(scored, grace_cfg["marks"], 0.0)
        totals = totals + grace
    if totals_cfg["floor"] is not None:
        totals = np.where(scored, np.maximum(totals, totals_cfg["floor"]), totals)
    if totals_cfg["cap"] is not None:
        totals = np.minimum(totals, totals_cfg["cap"])
    exact_totals = totals
    totals = np.round(totals, _ROUND)

    pass_cfg = config["pass"]
    section_index = {section.name: section.index for section in plan.sections}
    section_min: Dict[int, float] = {}
    for name, value in pass_cfg["sectionMin"].items():
        if name in section_index:
            section_min[section_index[name]] = value
        else:
            warnings.append(f"Pass rule: section '{name}' does not exist; its minimum is ignored")
    sections_ok = np.ones(n, dtype=bool)
    for index, minimum in section_min.items():
        sections_ok &= section_percent[:, index] >= minimum - _EPS
    pass_enabled = pass_cfg["percent"] is not None or bool(section_min)
    # Compared at the totals' internal precision, so a total equal to the pass
    # mark (or lifted to it by grace) is never a rounding step short of it.
    pass_exact = student_max * (pass_cfg["percent"] or 0) / 100.0
    pass_marks = np.round(pass_exact, _ROUND)
    if grace_cfg["mode"] == "to_pass" and grace_cfg["marks"] and pass_cfg["percent"] is not None:
        shortfall = pass_marks - totals
        lift = scored & sections_ok & (shortfall > _EPS) & (shortfall <= grace_cfg["marks"] + _EPS)
        grace = np.where(lift, np.round(shortfall, _ROUND), grace)
        totals = np.where(lift, pass_marks, totals)
        exact_totals = np.where(lift, pass_exact, exact_totals)
    totals = np.where(scored, totals, 0.0)
    percent = np.where(scored, np.round(_safe_percent(exact_totals, student_max), _ROUND), 0.0)
    # Without an overall pass percent only the section minimums decide (no hidden "total >= 0").
    reached = (totals >= pass_marks - _EPS) if pass_cfg["percent"] is not None else np.ones(n, dtype=bool)
    passed = (reached & sections_ok & scored) if pass_enabled else np.zeros(n, bool)
    return _Scores(
        section_marks=section_marks,
        section_max=section_max,
        section_answered=section_answered,
        section_percent=section_percent,
        counts=counts,
        student_max=student_max,
        total_max_by_set=total_max,
        raw_totals=raw_totals,
        grace=grace,
        totals=totals,
        percent=percent,
        passed=passed,
        pass_enabled=pass_enabled,
        section_min=section_min,
        population=np.nonzero(scored)[0],
    )


@dataclass
class _Ranking:
    rank: Dict[int, Any]
    group_rank: Dict[int, Any]
    group_value: Dict[int, str]
    percentile: Dict[int, float]
    mean: float
    sd: float


def _compute_ranking(
    plan: _Plan, batch: _Batch, scores: _Scores, sheets: Sequence[Mapping[str, Any]], warnings: List[str]
) -> _Ranking:
    config = plan.config
    counts = scores.counts
    incorrect = counts[:, :, [WRONG, MULTI, INVALID]].sum(axis=(1, 2))
    correct = counts[:, :, CORRECT].sum(axis=1)
    section_index = {section.name: section.index for section in plan.sections}
    tie_parts: List[Tuple[str, Optional[int]]] = []
    for token in config["ranking"]["tieBreak"]:
        if token.startswith(TIE_BREAK_SECTION_PREFIX):
            name = token[len(TIE_BREAK_SECTION_PREFIX):].strip()
            if name not in section_index:
                warnings.append(f"Tie-break '{token}': no section named '{name}'; ignored")
                continue
            tie_parts.append(("section", section_index[name]))
        else:
            tie_parts.append((token, None))

    def rank_key(row: int) -> Tuple[Any, ...]:
        key: List[Any] = [-float(scores.totals[row])]
        for token, argument in tie_parts:
            if token == "section":
                key.append(-float(scores.section_marks[row, argument]))
            elif token == "fewerWrong":
                key.append(int(incorrect[row]))
            elif token == "moreCorrect":
                key.append(-int(correct[row]))
            elif token == "lowerWrongToCorrect":
                bad, good = int(incorrect[row]), int(correct[row])
                key.append(bad / good if good else (math.inf if bad else 0.0))
            elif token == "id":
                key.append(_sheet_id(batch.rows[row]["sheet"], batch.rows[row]["index"]))
        return tuple(key)

    method = config["ranking"]["method"]
    population = scores.population.tolist()
    keys = {row: rank_key(row) for row in population}
    rank = dict(zip(population, assign_ranks([keys[row] for row in population], method)))
    group_rank: Dict[int, Any] = {}
    group_value: Dict[int, str] = {}
    group_by = config["ranking"]["groupBy"]
    if group_by:
        if sheets and not any(group_by in (sheet.get("values") or {}) for sheet in sheets):
            warnings.append(f"Group-by column '{group_by}' was not found on any sheet")
        buckets: Dict[str, List[int]] = defaultdict(list)
        for row in population:
            value = str((batch.rows[row]["sheet"].get("values") or {}).get(group_by, "") or "").strip()
            group_value[row] = value
            buckets[value].append(row)
        for members in buckets.values():
            group_rank.update(zip(members, assign_ranks([keys[row] for row in members], method)))

    pop_totals = scores.totals[scores.population]
    size = int(pop_totals.size)
    percentile: Dict[int, float] = {}
    if size:
        ordered = np.sort(pop_totals)
        at_or_below = np.searchsorted(ordered, pop_totals, side="right")
        below = np.searchsorted(ordered, pop_totals, side="left")
        if config["percentile"] == "midrank":
            values = 100.0 * (below + 0.5 * (at_or_below - below)) / size
        else:
            values = 100.0 * at_or_below / size
        percentile = dict(zip(population, values.tolist()))
    mean = float(pop_totals.mean()) if size else 0.0
    sd = float(pop_totals.std()) if size else 0.0
    return _Ranking(rank, group_rank, group_value, percentile, mean, sd)


def _question_records(plan: _Plan, batch: _Batch, grid: _Grid) -> Dict[int, Dict[str, Dict[str, Any]]]:
    """Per scored row: ``{physical column: {"r","k","v","m"}}`` in sheet order (shared records)."""
    result: Dict[int, Dict[str, Dict[str, Any]]] = {}
    getitem = operator.getitem
    for set_index, members in batch.groups.items():
        order = plan.physical_order[set_index]
        if not order:
            result.update((row, {}) for row in members.tolist())
            continue
        names = [column for column, _j in order]
        masters = [j for _column, j in order]
        lists = [grid.records[j][set_index] for j in masters]
        block = grid.codes[np.ix_(members, masters)].tolist()
        for row, code_row in zip(members.tolist(), block):
            result[row] = dict(zip(names, map(getitem, lists, code_row)))
    ignored_cache: Dict[Tuple[int, int, int], Dict[str, Any]] = {}
    for row, j in grid.ignored:
        set_index = int(batch.set_idx[row])
        code = int(grid.codes[row, j])
        record = ignored_cache.get((set_index, j, code))
        if record is None:
            base = grid.records[j][set_index][code]
            record = {"r": base["r"], "k": base["k"], "v": "ignored", "m": 0}
            ignored_cache[(set_index, j, code)] = record
        result[row][plan.column_of[set_index][j]] = record
    return result


def _student_records(
    plan: _Plan, batch: _Batch, grid: _Grid, scores: _Scores, ranking: _Ranking
) -> List[Dict[str, Any]]:
    config = plan.config
    student_columns = config["studentColumns"]
    bands = config["grading"]["bands"]
    group_by = config["ranking"]["groupBy"]
    reference_max = float(scores.total_max_by_set[plan.reference_set]) if plan.set_names else 0.0
    question_records = _question_records(plan, batch, grid)
    counts = scores.counts.tolist()
    answered = scores.section_answered.tolist()
    section_marks = scores.section_marks.tolist()
    section_percent = scores.section_percent.tolist()
    section_max = scores.section_max[batch.set_idx].tolist()
    empty_section = {name: 0 for name, _code in COUNTED_VERDICTS}
    empty_section.update({"attempted": 0, "marks": 0, "max": 0, "percent": 0.0})

    students: List[Dict[str, Any]] = []
    for entry in batch.entries:
        sheet = entry["sheet"]
        values = sheet.get("values") or {}
        student: Dict[str, Any] = {
            "id": _sheet_id(sheet, entry["index"]),
            "index": entry["index"],
            "file": str(sheet.get("file") or ""),
            "values": {column: "" if values.get(column) is None else str(values.get(column)) for column in student_columns},
            "set": None,
            "setValue": entry.get("setValue", ""),
            "status": entry["status"],
            "total": 0,
            "raw": 0,
            "grace": 0,
            "max": _num_out(reference_max),
            "percent": 0.0,
            "rank": None,
            "groupRank": None,
            "group": None,
            "percentile": None,
            "z": None,
            "t": None,
            "grade": None,
            "pass": None,
            "sections": {},
            "questions": {},
            "flags": list(entry["flags"]),
        }
        students.append(student)
        if entry.get("absent"):
            student["sections"] = {section.name: dict(empty_section) for section in plan.sections}
            continue
        row = entry["row"]
        set_index = entry["set"]
        student["questions"] = question_records.get(row, {})
        sections: Dict[str, Dict[str, Any]] = {}
        for section in plan.sections:
            k = section.index
            row_counts = counts[row][k]
            body: Dict[str, Any] = {name: row_counts[code] for name, code in COUNTED_VERDICTS}
            body["attempted"] = answered[row][k]
            body["marks"] = _num_out(section_marks[row][k])
            body["max"] = _num_out(section_max[row][k])
            body["percent"] = _r(section_percent[row][k])
            if k in scores.section_min:
                body["pass"] = bool(section_percent[row][k] >= scores.section_min[k] - _EPS)
            sections[section.name] = body
        student["sections"] = sections
        if set_index == plan.unknown:
            continue
        total = float(scores.totals[row])
        z_value = (total - ranking.mean) / ranking.sd if ranking.sd > 1e-12 else 0.0
        student.update(
            {
                "set": plan.set_names[set_index],
                "total": _num_out(total),
                "raw": _num_out(scores.raw_totals[row]),
                "grace": _num_out(scores.grace[row]),
                "max": _num_out(scores.student_max[row]),
                "percent": _r(scores.percent[row]),
                "rank": ranking.rank.get(row),
                "groupRank": ranking.group_rank.get(row) if group_by else None,
                "group": ranking.group_value.get(row) if group_by else None,
                "percentile": _r(ranking.percentile.get(row), 7),
                "z": _r(z_value),
                "t": _r(50 + 10 * z_value),
                "grade": grade_for(bands, float(scores.percent[row])) if bands else None,
                "pass": bool(scores.passed[row]) if scores.pass_enabled else None,
            }
        )
        if scores.grace[row] > _EPS:
            student["flags"].append("grace")
    return students


def _section_summaries(plan: _Plan, scores: _Scores) -> List[Dict[str, Any]]:
    population = scores.population
    summaries = []
    for section in plan.sections:
        k = section.index
        marks = scores.section_marks[population, k]
        percents = scores.section_percent[population, k]
        described = describe(marks)
        has = bool(percents.size)
        summaries.append(
            {
                "name": section.name,
                "questions": [plan.questions[j].column for j in section.members],
                "count": len(section.members),
                "maxMarks": _num_out(scores.section_max[plan.reference_set, k]) if plan.set_names else 0,
                "marks": dict(section.marks),
                "partial": section.partial,
                "attemptLimit": section.limit,
                "cap": section.cap,
                "floor": section.floor,
                "mean": described["mean"],
                "median": described["median"],
                "sd": described["sd"],
                "min": described["min"],
                "max": described["max"],
                "meanPercent": _r(percents.mean()) if has else None,
                "medianPercent": _r(np.median(percents)) if has else None,
                "percents": {
                    "min": _r(percents.min()) if has else None,
                    "q1": _r(np.percentile(percents, 25)) if has else None,
                    "median": _r(np.median(percents)) if has else None,
                    "q3": _r(np.percentile(percents, 75)) if has else None,
                    "max": _r(percents.max()) if has else None,
                },
                "passMin": scores.section_min.get(k),
            }
        )
    return summaries


def _grade_summary(bands: Sequence[Mapping[str, Any]], percents: np.ndarray) -> Dict[str, Any]:
    counts: Dict[str, int] = {band["grade"]: 0 for band in bands}
    ungraded = 0
    for value in percents.tolist():
        grade = grade_for(bands, value) if bands else None
        if grade is None:
            ungraded += 1
        else:
            counts[grade] += 1
    size = int(percents.size)
    return {
        "bands": [dict(band) for band in bands],
        "counts": counts,
        "shares": {grade: (_r(count / size) if size else None) for grade, count in counts.items()},
        "ungraded": ungraded,
    }


def evaluate(
    sheets: Sequence[Mapping[str, Any]],
    config: Optional[Mapping[str, Any]],
    questions_meta: Optional[Sequence[Mapping[str, Any]]] = None,
) -> Dict[str, Any]:
    """Score ``sheets`` (``runstore.load_run`` sheet dicts) with ``config``.

    ``questions_meta`` is ``src.generic.fields.question_columns(meta)``.
    Returns a JSON-serialisable dict with ``students``, ``summary``,
    ``sections``, ``items``, ``grades``, ``config`` (normalised) and
    ``warnings``. Per-question records inside ``students`` are shared between
    students with identical outcomes; treat the result as read-only.
    """
    warnings: List[str] = []
    questions_meta = list(questions_meta or [])
    cfg = normalize_config(config, questions_meta, warnings)
    plan = _build_plan(cfg, questions_meta, warnings)
    batch = _split_sheets(sheets, plan, warnings)
    codes, texts = _encode_responses(plan, batch)
    grid = _score_grid(plan, batch, codes, texts)
    _apply_attempt_limits(plan, batch, grid)
    scores = _compute_scores(plan, batch, grid, warnings)
    ranking = _compute_ranking(plan, batch, scores, sheets, warnings)
    students = _student_records(plan, batch, grid, scores, ranking)
    items, reliability = _item_analysis(plan, scores.population, grid, scores.totals, ranking.sd)

    population = scores.population
    pop_totals = scores.totals[population]
    pop_percent = scores.percent[population]
    evaluated = int(population.size)
    stats = describe(pop_totals)
    stats["meanPercent"] = _r(pop_percent.mean()) if evaluated else None
    stats["medianPercent"] = _r(np.median(pop_percent)) if evaluated else None
    pass_count = int(scores.passed[population].sum()) if scores.pass_enabled else None
    set_counts = {name: int((batch.set_idx[population] == index).sum()) for index, name in enumerate(plan.set_names)}
    reference_max = scores.total_max_by_set[plan.reference_set] if plan.set_names else 0.0
    pop_verdicts = grid.verdicts[population]
    summary = {
        "name": cfg["name"],
        "counts": {
            "sheets": len(sheets),
            "students": len(students),
            "evaluated": evaluated,
            "absent": sum(1 for entry in batch.entries if entry.get("absent")),
            "unknownSet": int((batch.set_idx == plan.unknown).sum()),
            "review": sum(1 for entry in batch.rows if entry["status"] == "review"),
            "excluded": len(batch.excluded),
        },
        "excluded": batch.excluded,
        "maxMarks": _num_out(reference_max),
        "maxBySet": {name: _num_out(scores.total_max_by_set[index]) for index, name in enumerate(plan.set_names)},
        "questions": len(plan.questions),
        "scoredQuestions": int((~np.isnan(plan.qmax[plan.reference_set])).sum()) if plan.set_names else 0,
        "stats": stats,
        "reliability": reliability,
        "histogram": histogram(pop_totals),
        "percentBands": percent_bands(pop_percent),
        "pass": {
            "enabled": scores.pass_enabled,
            "percent": cfg["pass"]["percent"],
            "count": pass_count,
            "failCount": (evaluated - pass_count) if pass_count is not None else None,
            "rate": _r(100.0 * pass_count / evaluated) if (pass_count is not None and evaluated) else None,
        },
        "sets": set_counts,
        "verdicts": {name: int((pop_verdicts == code).sum()) for name, code in COUNTED_VERDICTS},
        "rankMethod": cfg["ranking"]["method"],
        "percentileMethod": cfg["percentile"],
        "groupBy": cfg["ranking"]["groupBy"],
    }
    return {
        "students": students,
        "summary": summary,
        "sections": _section_summaries(plan, scores),
        "items": items,
        "grades": _grade_summary(cfg["grading"]["bands"], pop_percent),
        "config": cfg,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Item analysis
# ---------------------------------------------------------------------------


def _reference_key(plan: _Plan, j: int) -> Tuple[Optional[AnswerKey], bool, Dict[str, str]]:
    """The key used for distractor analysis, whether all sets agree, per-set displays."""
    displays: Dict[str, str] = {}
    keys: List[AnswerKey] = []
    for set_index, name in enumerate(plan.set_names):
        key = plan.keys[set_index][j]
        if key is not None:
            displays[name] = key.display
            keys.append(key)
    reference = plan.keys[plan.reference_set][j] if plan.set_names else None
    if reference is None and keys:
        reference = keys[0]
    consistent = all(key.display == keys[0].display for key in keys) if keys else True
    return reference, consistent, displays


@dataclass
class _ItemContext:
    """Population-level arrays shared by every item."""

    n: int
    codes: np.ndarray
    marks: np.ndarray
    credit: np.ndarray
    totals: np.ndarray
    rest: np.ndarray  # item-sum total minus each item's marks
    size: int
    upper: np.ndarray
    lower: np.ndarray


def _difficulty(item: Dict[str, Any], context: _ItemContext, j: int) -> None:
    credit = context.credit[:, j]
    valid = ~np.isnan(credit)
    if not context.n or not valid.any():
        return
    values = credit[valid]
    item["p"] = _r(values.mean())
    if valid.all():
        upper, lower, size, rest = context.upper, context.lower, context.size, context.rest[:, j]
    else:  # some sets have no key for this item: analyse the keyed students only
        sub_totals = context.totals[valid]
        size = group_size(int(valid.sum()))
        upper = group_weights(sub_totals, size, upper=True)
        lower = group_weights(sub_totals, size, upper=False)
        rest = context.rest[valid, j]
    if size:
        p_upper = float(upper @ values) / size
        p_lower = float(lower @ values) / size
        item["pUpper"], item["pLower"], item["D"] = _r(p_upper), _r(p_lower), _r(p_upper - p_lower)
    item["pbis"] = _r(_pearson(values, rest))


def _distribution(
    item: Dict[str, Any], question: _Question, key: Optional[AnswerKey], consistent: bool,
    context: _ItemContext, texts: List[str], responses: List[Tuple[int, Any]],
) -> None:
    n, j = context.n, question.index
    if not n:
        return
    counts = np.bincount(context.codes[:, j], minlength=len(texts)).tolist()
    options = list(question.space.options)
    option_index = {option: position for position, option in enumerate(options)}
    blank = invalid = multi = 0
    option_counts = {option: 0 for option in options}
    selected_counts = {option: 0 for option in options}
    numeric_counts: Counter = Counter()
    category = np.full(len(texts), -1, dtype=np.int64)  # code -> single-option index
    for code, count in enumerate(counts):
        if not count:  # a response only sheets outside the statistics gave (unknown set)
            continue
        state, payload = responses[code]
        if state == _STATE_BLANK:
            blank += count
        elif state == _STATE_INVALID:
            invalid += count
        elif question.numeric:
            numeric_counts[payload] += count
        else:
            for option in payload:
                selected_counts[option] = selected_counts.get(option, 0) + count
            if len(payload) == 1:
                (option,) = payload
                option_counts[option] = option_counts.get(option, 0) + count
                category[code] = option_index.get(option, -1)
            else:
                multi += count
    item["blank"], item["multi"], item["invalid"] = _r(blank / n), _r(multi / n), _r(invalid / n)
    item["options"] = {option: _r(count / n) for option, count in option_counts.items()}
    if question.numeric:
        # Most common first, equal shares by value: response codes follow set order,
        # which changes between processes, and the result must not.
        common = sorted(numeric_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:5]
        item["values"] = [[_num_out(value), _r(count / n)] for value, count in common]
    if (key is not None and key.kind == KEY_SET and len(key.options) > 1) or question.partial != "none":
        item["selected"] = {option: _r(count / n) for option, count in selected_counts.items()}

    if (key is None or question.numeric or key.kind not in (KEY_SET, KEY_ANY)
            or not key.single_answer or not consistent or not options):
        return
    key_options = key.key_options
    chosen = category[context.codes[:, j]]
    rest = context.rest[:, j]
    indicators = (chosen[:, None] == np.arange(len(options))[None, :]).astype(float)
    correlations = _pearson_columns(indicators, rest)
    key_positions = [option_index[option] for option in key_options if option in option_index]
    key_pbis = _pearson(np.isin(chosen, key_positions).astype(float), rest)
    item["keyPbis"] = _r(key_pbis)
    key_share = sum(option_counts.get(option, 0) for option in key_options) / n
    suspects: List[str] = []
    for position, option in enumerate(options):
        if option in key_options:
            continue
        r_value = None if np.isnan(correlations[position]) else float(correlations[position])
        item["distractors"][option] = _r(r_value)
        share = option_counts.get(option, 0) / n
        if share < 0.05:
            item["nonfunctional"].append(option)
        chosen_more = share > key_share + 1e-12
        better_r = (r_value is not None and r_value > 0 and (key_pbis is None or r_value > key_pbis + 1e-12)
                    and share >= 0.05 and option_counts.get(option, 0) >= 2)
        if chosen_more or better_r:
            suspects.append(option)
    if n < MIN_FLAG_STUDENTS:
        return
    if suspects:
        item["miskeyOptions"] = suspects
        item["flags"].append("possible_miskey")
    if item["nonfunctional"]:
        item["flags"].append("nonfunctional_distractor")


def _reliability(plan: _Plan, context: _ItemContext, verdicts: np.ndarray, sd: float) -> Dict[str, Any]:
    result: Dict[str, Any] = {"kr20": None, "alpha": None, "sem": None, "items": 0, "method": None}
    if not plan.set_names:
        return result
    reference = plan.qmax[plan.reference_set]
    scored = [j for j in range(len(plan.questions)) if not math.isnan(reference[j]) and reference[j] > 0]
    k = len(scored)
    result["items"] = k
    if k < 2 or context.n < 2:
        return result
    item_marks = context.marks[:, scored]
    total_variance = float(item_marks.sum(axis=1).var())
    alpha = kr20 = None
    if total_variance > 1e-12:
        alpha = k / (k - 1) * (1 - float(item_marks.var(axis=0).sum()) / total_variance)
    right = np.isin(verdicts[:, scored], (CORRECT, BONUS)).astype(float)
    right_variance = float(right.sum(axis=1).var())
    if right_variance > 1e-12:
        p = right.mean(axis=0)
        kr20 = k / (k - 1) * (1 - float((p * (1 - p)).sum()) / right_variance)
    result["alpha"], result["kr20"] = _r(alpha), _r(kr20)
    chosen = alpha if alpha is not None else kr20
    if chosen is not None:
        result["method"] = "cronbach_alpha" if alpha is not None else "kr20"
        # From the unrounded coefficient (not the 4-decimal figure shown).
        result["sem"] = _r(sd * math.sqrt(1 - min(1.0, max(0.0, chosen))))
    return result


def _item_analysis(
    plan: _Plan, population: np.ndarray, grid: _Grid, totals: np.ndarray, sd: float
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Per master question statistics and test reliability over ``population`` rows."""
    marks = grid.marks[population]
    pop_totals = totals[population]
    n = int(population.size)
    size = group_size(n)
    context = _ItemContext(
        n=n,
        codes=grid.codes[population],
        marks=marks,
        credit=grid.credit[population],
        totals=pop_totals,
        rest=marks.sum(axis=1)[:, None] - marks,
        size=size,
        upper=group_weights(pop_totals, size, upper=True),
        lower=group_weights(pop_totals, size, upper=False),
    )
    items: List[Dict[str, Any]] = []
    for question in plan.questions:
        j = question.index
        key, consistent, displays = _reference_key(plan, j)
        reference_max = plan.qmax[plan.reference_set, j] if plan.set_names else math.nan
        columns = {
            name: plan.column_of[set_index][j]
            for set_index, name in enumerate(plan.set_names)
            if plan.column_of[set_index][j] not in (None, question.column)
        }
        item: Dict[str, Any] = {
            "question": question.column,
            "section": plan.sections[question.section].name,
            "kind": question.kind,
            "key": key.display if key is not None else "",
            "keyOptions": question.space.order(key.key_options) if key is not None else [],
            "keys": displays if len(displays) > 1 and not consistent else None,
            "columns": columns or None,
            "max": 0 if math.isnan(reference_max) else _num_out(reference_max),
            "n": n,
            "p": None,
            "D": None,
            "pUpper": None,
            "pLower": None,
            "pbis": None,
            "meanMarks": _r(marks[:, j].mean()) if n else None,
            "options": {},
            "selected": None,
            "blank": None,
            "multi": None,
            "invalid": None,
            "values": None,
            "keyPbis": None,
            "distractors": {},
            "nonfunctional": [],
            "miskeyOptions": [],
            "flags": [],
            "dropped": question.drop,
            "bonus": question.bonus,
        }
        if question.drop:
            item["flags"].append("dropped")
        if question.bonus:
            item["flags"].append("bonus")
        if key is None and not question.bonus and not question.drop:
            item["flags"].append("unkeyed")
        _difficulty(item, context, j)
        _distribution(item, question, key, consistent, context, grid.texts[j], grid.parsed[j])
        if n < MIN_FLAG_STUDENTS:
            items.append(item)  # too few students for meaningful statistical flags
            continue
        if item["p"] is not None:
            if item["p"] > 0.9:
                item["flags"].append("too_easy")
            elif item["p"] < 0.3:
                item["flags"].append("too_hard")
        if item["D"] is not None:
            if item["D"] < 0:
                item["flags"].append("negative_discrimination")
            elif item["D"] < 0.2:
                item["flags"].append("low_discrimination")
        items.append(item)
    return items, _reliability(plan, context, grid.verdicts[population], sd)


# ---------------------------------------------------------------------------
# Helpers for consumers of the result
# ---------------------------------------------------------------------------


def verdict_counts(student: Mapping[str, Any]) -> Dict[str, int]:
    """Total verdict counts over all sections of one student record."""
    totals: Dict[str, int] = defaultdict(int)
    for body in (student.get("sections") or {}).values():
        for name, _code in COUNTED_VERDICTS:
            totals[name] += int(body.get(name, 0))
    return dict(totals)


def ranked_students(result: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Students sorted by rank (unranked rows last, in sheet order)."""
    return sorted(
        result.get("students") or [],
        key=lambda student: (
            student.get("rank") is None,
            student.get("rank") if student.get("rank") is not None else 0,
            student.get("index", 0),
        ),
    )
