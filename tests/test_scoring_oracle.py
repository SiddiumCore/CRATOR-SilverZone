"""Every number of the Evaluate engine checked against an independent oracle.

The oracle below is a second implementation of CRATOR's evaluation rules,
written from the documented rules (the module docstrings of
src/scoring/config.py and src/scoring/engine.py, and the Evaluate guide), not
from the engine: it never imports src.scoring.engine, keeps every mark as an
exact Fraction (0.1 is 1/10, not the binary float), and uses plain loops for
judging, attempt limits, ranks, percentiles and statistics.

Seeded random configs and answer sheets (several sets with shuffled question
maps, sections, all five partial schemes, numeric answers with tolerances and
ranges, any-of / all-of / bonus keys in their friendly spellings, overrides,
attempt limits, caps and floors, grace, grades, pass rules with section
minimums, every rank method with tie-breaks and groups, both percentile
methods, absent / unknown-set / review sheets) are scored by the engine and by
the oracle, and every student field, section, item statistic, reliability
figure and summary statistic is compared. Keys are given to the oracle by
meaning, so the engine's parsing of the key syntax is checked too.

Tolerances follow the engine's documented output rounding (marks, percents and
statistics to 4 decimals, percentiles to 7). Deterministic and fast (seconds).
"""

from __future__ import annotations

import copy
import json
import math
import random
import re
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import pytest

# ===========================================================================
# The oracle (independent of src.scoring.engine)
# ===========================================================================

EPS = 1e-9
DEFAULT_MARKS = {"correct": F(1), "wrong": F(0), "blank": F(0), "multi": "wrong"}
COUNTED = ("correct", "wrong", "blank", "multi", "partial", "invalid", "bonus", "ignored")


def dec(value: Any) -> F:
    """The exact decimal value of a config number (0.1 is 1/10, not the binary float)."""
    if isinstance(value, F):
        return value
    if isinstance(value, bool):
        raise TypeError("bool is not a number")
    if isinstance(value, int):
        return F(value)
    if isinstance(value, float):
        return F(repr(value))
    return F(str(value).strip())


def fnum(value: F) -> str:
    """Compact number text as documented: 2.0 -> "2", else up to 10 significant digits."""
    number = float(value)
    if number == int(number) and abs(number) < 1e15:
        return str(int(number))
    return format(number, ".10g")


# ---------------------------------------------------------------------------
# Marks, keys and responses
# ---------------------------------------------------------------------------


def merge_marks(base: Dict[str, Any], raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    marks = dict(base)
    for name in ("correct", "wrong", "blank"):
        if raw and raw.get(name) is not None and str(raw.get(name)).strip() != "":
            marks[name] = dec(raw[name])
    if raw and raw.get("multi") is not None and str(raw.get("multi")).strip() != "":
        policy = raw["multi"]
        if isinstance(policy, str) and policy.strip().lower() in ("wrong", "blank"):
            marks["multi"] = policy.strip().lower()
        else:
            marks["multi"] = dec(policy)
    return marks


def multi_value(marks: Dict[str, Any]) -> F:
    policy = marks["multi"]
    if policy == "wrong":
        return marks["wrong"]
    if policy == "blank":
        return marks["blank"]
    return policy


def option_order(options: List[str], chosen) -> List[str]:
    rank = {option: index for index, option in enumerate(options)}
    return sorted(set(chosen), key=lambda option: (rank.get(option, len(rank)), option))


def join_options(options: List[str], chosen) -> str:
    ordered = option_order(options, chosen)
    return ("" if all(len(option) == 1 for option in ordered) else "+").join(ordered)


def key_display(key, options: List[str]) -> str:
    kind = key[0]
    if kind == "bonus":
        return "*"
    if kind == "set":
        return join_options(options, key[1])
    if kind == "any":
        return "|".join(join_options(options, alt) for alt in key[1])
    parts = []
    for spec in key[1]:
        if spec[0] == "range":
            parts.append(f"{fnum(spec[1])} to {fnum(spec[2])}")
        elif spec[2]:
            parts.append(f"{fnum(spec[1])} ± {fnum(spec[2])}")
        else:
            parts.append(fnum(spec[1]))
    return " | ".join(parts)


def key_options(key) -> frozenset:
    if key[0] == "set":
        return key[1]
    if key[0] == "any":
        merged = set()
        for alt in key[1]:
            merged |= alt
        return frozenset(merged)
    return frozenset()


def single_answer(key) -> bool:
    if key[0] == "set":
        return len(key[1]) == 1
    if key[0] == "any":
        return all(len(alt) == 1 for alt in key[1])
    return False


_DECIMAL = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)$")


def is_numeric(meta: Optional[Dict[str, Any]]) -> bool:
    return bool(meta) and (meta.get("kind") == "numeric" or not meta.get("options"))


def split_options(text: str, options: List[str]) -> Optional[Tuple[str, ...]]:
    """Concatenated options -> tuple (longest option first at each step); None if impossible."""
    compact = "".join(text.split()).upper()
    lookup = {}
    for option in options:
        lookup.setdefault(option.upper(), option)
    tokens = sorted(lookup, key=len, reverse=True)
    memo: Dict[int, Optional[Tuple[str, ...]]] = {}

    def parse(position: int) -> Optional[Tuple[str, ...]]:
        if position == len(compact):
            return ()
        if position in memo:
            return memo[position]
        memo[position] = None
        for token in tokens:
            if compact.startswith(token, position):
                rest = parse(position + len(token))
                if rest is not None:
                    memo[position] = (lookup[token],) + rest
                    break
        return memo[position]

    return parse(0)


def parse_response(raw: Any, meta: Optional[Dict[str, Any]]):
    """("blank", None) | ("invalid", None) | ("ok", Fraction or frozenset)."""
    text = "" if raw is None else str(raw)
    stripped = text.strip()
    if is_numeric(meta) if meta is not None else False:
        if not stripped or set(stripped) <= {"?", " "}:
            return "blank", None
        if "*" in stripped or "?" in stripped:
            return "invalid", None
        compact = stripped.replace(" ", "")
        if not _DECIMAL.match(compact):
            return "invalid", None
        return "ok", F(compact)
    if not stripped:
        return "blank", None
    options = list((meta or {}).get("options") or [])
    tokens = split_options(stripped, options) if options else tuple(dict.fromkeys("".join(stripped.split()).upper()))
    if tokens is None:
        return "invalid", None
    if not tokens:
        return "blank", None
    return "ok", frozenset(tokens)


def judge(state: str, payload, key, marks: Dict[str, Any], partial: str, options: List[str]):
    """(verdict, marks, credit) of one parsed response, before drop/bonus/weight."""
    full, wrong, blank = marks["correct"], marks["wrong"], marks["blank"]
    if state == "blank":
        return "blank", blank, F(0)
    if key[0] == "bonus":
        return "bonus", full, F(1)
    if state == "invalid":
        return "invalid", wrong, F(0)
    if key[0] == "num":
        if not isinstance(payload, F):
            return "wrong", wrong, F(0)
        for spec in key[1]:
            low, high = (spec[1] - spec[2], spec[1] + spec[2]) if spec[0] == "tol" else (spec[1], spec[2])
            if low <= payload <= high:
                return "correct", full, F(1)
        return "wrong", wrong, F(0)
    if not isinstance(payload, frozenset):
        return "wrong", wrong, F(0)
    if key[0] == "any":
        if len(payload) > 1 and single_answer(key):
            return "multi", multi_value(marks), F(0)
        return ("correct", full, F(1)) if payload in key[1] else ("wrong", wrong, F(0))
    target = key[1]
    if partial == "none" or len(target) == 1:
        if len(target) == 1 and len(payload) > 1:
            return "multi", multi_value(marks), F(0)
        return ("correct", full, F(1)) if payload == target else ("wrong", wrong, F(0))
    hits, misses, total = len(payload & target), len(payload - target), len(target)
    if hits == total and misses == 0:
        return "correct", full, F(1)
    if partial == "proportional":
        if misses:
            return "wrong", wrong, F(0)
        value = full * hits / total
    elif partial == "proportional_penalty":
        value = full * (hits - misses) / total
        if value <= 0:
            return "wrong", F(0), F(0)
    elif partial == "jee_advanced":
        if misses:
            return "wrong", wrong, F(0)
        value = full * hits / max(4, total)
    else:  # per_option
        others = len(options) - total if options else misses
        value = full * hits / total + (wrong / others if others > 0 else F(0)) * misses
        if value <= 0:
            return "wrong", value, F(0)
    credit = min(F(1), max(F(0), value / full)) if full > 0 else F(0)
    return "partial", value, credit


# ---------------------------------------------------------------------------
# Small statistics helpers (floats)
# ---------------------------------------------------------------------------


def quantile(values: List[float], p: float) -> float:
    """Linear interpolation between order statistics (h = (n - 1) p)."""
    data = sorted(values)
    h = (len(data) - 1) * p
    low = math.floor(h)
    high = min(low + 1, len(data) - 1)
    return data[low] + (h - low) * (data[high] - data[low])


def pearson(x: List[float], y: List[float]) -> Optional[float]:
    n = len(x)
    if n < 2:
        return None
    mx, my = math.fsum(x) / n, math.fsum(y) / n
    sxy = math.fsum((a - mx) * (b - my) for a, b in zip(x, y))
    sxx = math.fsum((a - mx) ** 2 for a in x)
    syy = math.fsum((b - my) ** 2 for b in y)
    if math.sqrt(sxx * syy) <= 1e-12:
        return None
    return sxy / math.sqrt(sxx * syy)


def pvar(values: List[float]) -> float:
    m = math.fsum(values) / len(values)
    return math.fsum((v - m) ** 2 for v in values) / len(values)


@lru_cache(maxsize=None)
def t_quantile_975(df: int) -> float:
    """Student t 0.975 quantile by integrating the density (Simpson) and bisection."""
    log_c = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)

    def cdf(t: float) -> float:
        steps = 4000
        h = t / steps
        total = 0.0
        for i in range(steps + 1):
            x = i * h
            weight = 1 if i in (0, steps) else (4 if i % 2 else 2)
            total += weight * math.exp(log_c - (df + 1) / 2 * math.log1p(x * x / df))
        return 0.5 + total * h / 3

    low, high = 0.0, 20.0
    for _ in range(50):
        middle = (low + high) / 2
        if cdf(middle) < 0.975:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def describe(values: List[F]) -> Dict[str, Any]:
    n = len(values)
    if n == 0:
        return {"n": 0, "mean": None, "median": None, "modes": [], "modeCount": 0, "sd": None, "sdSample": None,
                "variance": None, "min": None, "max": None, "range": None, "q1": None, "q3": None, "iqr": None,
                "skewness": None, "kurtosis": None, "ci95": None}
    mean = sum(values, F(0)) / n
    m2 = sum(((v - mean) ** 2 for v in values), F(0)) / n
    m3 = sum(((v - mean) ** 3 for v in values), F(0)) / n
    m4 = sum(((v - mean) ** 4 for v in values), F(0)) / n
    sd = math.sqrt(m2)
    floats = [float(v) for v in values]
    sd_sample = math.sqrt(float(m2 * n / (n - 1))) if n > 1 else None
    counts = Counter(values)
    top = max(counts.values())
    modes = sorted(v for v, c in counts.items() if c == top) if (top > 1 or n == 1) else []
    ci = None
    if sd_sample is not None:
        half = t_quantile_975(n - 1) * sd_sample / math.sqrt(n)
        ci = [float(mean) - half, float(mean) + half]
    q1, median, q3 = quantile(floats, 0.25), quantile(floats, 0.5), quantile(floats, 0.75)
    return {
        "n": n, "mean": float(mean), "median": median, "modes": [float(v) for v in modes[:10]],
        "modeCount": top if modes else 0, "sd": sd, "sdSample": sd_sample, "variance": float(m2),
        "min": float(min(values)), "max": float(max(values)), "range": float(max(values) - min(values)),
        "q1": q1, "q3": q3, "iqr": q3 - q1,
        "skewness": float(m3) / sd ** 3 if sd > 1e-12 else None,
        "kurtosis": float(m4 / m2 ** 2) - 3 if sd > 1e-12 else None,
        "ci95": ci,
    }


def ranks(keys: List[tuple], method: str) -> List[Any]:
    """Competition ranks of rows by ascending key; ties are equal keys (ordinal: input order)."""
    order = sorted(range(len(keys)), key=lambda i: (keys[i], i))
    result: List[Any] = [None] * len(keys)
    distinct = 0
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and keys[order[end + 1]] == keys[order[start]]:
            end += 1
        distinct += 1
        for place in range(start, end + 1):
            if method == "standard":
                value: Any = start + 1
            elif method == "dense":
                value = distinct
            elif method == "ordinal":
                value = place + 1
            elif method == "modified":
                value = end + 1
            else:  # fractional: average of the places start+1 .. end+1
                value = F(start + 1 + end + 1, 2)
            result[order[place]] = value
        start = end + 1
    return result


def group_weights(totals: List[F], size: int, upper: bool) -> List[F]:
    """Top/bottom ``size`` membership; students tied at the cut share the remaining places."""
    if size <= 0:
        return [F(0)] * len(totals)
    ordered = sorted(totals, reverse=upper)
    cutoff = ordered[size - 1]
    beyond = [(t > cutoff) if upper else (t < cutoff) for t in totals]
    tied = [t == cutoff for t in totals]
    remaining = size - sum(beyond)
    share = F(remaining, sum(tied)) if remaining > 0 and any(tied) else F(0)
    return [F(1) if b else (share if t else F(0)) for b, t in zip(beyond, tied)]


def group_size(n: int) -> int:
    return 0 if n < 2 else max(1, math.floor(0.27 * n + 0.5))


# ---------------------------------------------------------------------------
# The evaluation
# ---------------------------------------------------------------------------


def oracle_evaluate(sheets: List[Dict[str, Any]], raw: Dict[str, Any], meta: List[Dict[str, Any]],
             keys: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    meta_by = {m["column"]: m for m in meta}
    questions: List[str] = list(raw["questions"])
    known = set(questions)
    top = merge_marks(DEFAULT_MARKS, raw.get("marks"))

    # Sets: answers (semantic) and maps.
    set_names = list(raw["sets"])
    answers = {name: dict(keys.get(name) or {}) for name in set_names}
    maps: Dict[str, Dict[str, str]] = {}
    for name in set_names:
        mapping, targets = {}, {}
        for column, master in ((raw["sets"][name] or {}).get("map") or {}).items():
            if column not in known or master not in known or master in targets:
                continue
            targets[master] = column
            if column != master:
                mapping[column] = master
        maps[name] = mapping

    def physical(set_name: str, master: str) -> Optional[str]:
        for column, target in maps[set_name].items():
            if target == master:
                return column
        return None if master in maps[set_name] else master

    # Sections (non-empty ones) and the implicit General section.
    sections: List[Dict[str, Any]] = []
    assigned: Dict[str, str] = {}
    for index, body in enumerate(raw.get("sections") or []):
        name = str(body.get("name") or f"Section {index + 1}").strip()[:60] or f"Section {index + 1}"
        members = []
        for column in body.get("questions") or []:
            if column in known and column not in assigned:
                assigned[column] = name
                members.append(column)
        own = body.get("ownMarks")
        own = (body.get("marks") is not None) if own is None else bool(own)
        limit = body.get("attemptLimit")
        if members:
            sections.append({"name": name, "members": members,
                             "marks": merge_marks(top, body.get("marks")) if own else dict(top),
                             "partial": body.get("partial") or "none",
                             "limit": int(limit) if limit not in (None, "") else None,
                             "cap": None if body.get("cap") is None else dec(body["cap"]),
                             "floor": None if body.get("floor") is None else dec(body["floor"])})
    leftovers = [q for q in questions if q not in assigned]
    if leftovers:
        taken = {s["name"].lower() for s in sections}
        name = "General"
        number = 2
        while name.lower() in taken:
            name = f"General {number}"
            number += 1
        sections.append({"name": name, "members": leftovers, "marks": dict(top), "partial": "none",
                         "limit": None, "cap": None, "floor": None})
    section_of = {q: s for s in sections for q in s["members"]}

    # Overrides, then "one scoring choice per question" for "*" keys.
    overrides: Dict[str, Dict[str, Any]] = {}
    for column, body in (raw.get("overrides") or {}).items():
        bonus = body.get("bonus")
        if bonus is True:
            bonus = "all"
        elif bonus in (False, "", "none", "None"):
            bonus = None
        elif bonus is not None:
            bonus = str(bonus).strip().lower()
        drop = bool(body.get("drop", False))
        if drop:
            bonus = None
        weight = dec(body.get("weight")) if body.get("weight") is not None else F(1)
        own = {k: v for k, v in (body.get("marks") or {}).items() if v is not None and str(v).strip() != ""}
        entry = {"marks": own, "bonus": bonus, "drop": drop, "weight": weight}
        if own or bonus or drop or weight != 1:
            overrides[column] = entry
    for column, entry in overrides.items():
        if not (entry["drop"] or entry["bonus"]):
            continue
        for name in set_names:
            col = physical(name, column)
            if col is None or (answers[name].get(col) or ("",))[0] != "bonus":
                continue
            if len(answers[name]) > 1:
                del answers[name][col]

    plan = {}
    for q in questions:
        section = section_of[q]
        override = overrides.get(q) or {}
        plan[q] = {"section": section,
                   "marks": merge_marks(section["marks"], override.get("marks")),
                   "partial": section["partial"],
                   "weight": override.get("weight", F(1)),
                   "drop": override.get("drop", False),
                   "bonus": override.get("bonus"),
                   "meta": meta_by.get(q)}
    key_of = {name: {q: (answers[name].get(physical(name, q)) if physical(name, q) is not None else None)
                     for q in questions} for name in set_names}
    qmax = {name: {q: (plan[q]["marks"]["correct"] * plan[q]["weight"]
                       if not plan[q]["drop"] and (key_of[name][q] is not None or plan[q]["bonus"]) else None)
                   for q in questions} for name in set_names}
    default_raw = raw.get("defaultSet")
    default_set = next((n for n in set_names if default_raw and n.lower() == str(default_raw).strip().lower()), None)
    # The analysis set: the default when it has answers, else the first set with answers (FINDINGS F27).
    with_answers = [name for name in set_names if answers[name]]
    if default_set is not None and (default_set in with_answers or not with_answers):
        reference = default_set
    else:
        reference = with_answers[0] if with_answers else set_names[0]
    position = {q: i for i, q in enumerate(questions)}

    def section_max(name: str, section) -> F:
        values = sorted((qmax[name][q] for q in section["members"] if qmax[name][q] is not None), reverse=True)
        if section["limit"]:
            values = values[: section["limit"]]
        total = sum(values, F(0))
        return min(total, section["cap"]) if section["cap"] is not None else total

    sec_max = {name: {s["name"]: section_max(name, s) for s in sections} for name in set_names}
    totals_cfg = raw.get("totals") or {}
    total_cap = None if totals_cfg.get("cap") is None else dec(totals_cfg["cap"])
    total_floor = None if totals_cfg.get("floor") is None else dec(totals_cfg["floor"])
    grace_cfg = totals_cfg.get("grace") or {}
    grace_mode = grace_cfg.get("mode") or "none"
    grace_marks = dec(grace_cfg.get("marks") or 0)
    total_max = {}
    for name in set_names:
        value = sum(sec_max[name].values(), F(0))
        total_max[name] = min(value, total_cap) if total_cap is not None else value
    unkeyed_sets = {name for name in set_names if not answers[name]}
    set_column = raw.get("setColumn") or None
    error_mode = raw.get("errorSheets") or "exclude"
    student_columns = list(raw.get("studentColumns") or [])
    pass_cfg = raw.get("pass") or {}
    pass_percent = None if pass_cfg.get("percent") is None else dec(pass_cfg["percent"])
    section_names = [s["name"] for s in sections]
    section_min = {name: dec(v) for name, v in (pass_cfg.get("sectionMin") or {}).items() if name in section_names}
    pass_enabled = pass_percent is not None or bool(section_min)
    bands = sorted((raw.get("grading") or {}).get("bands") or [], key=lambda b: -dec(b["min"]))
    ranking = raw.get("ranking") or {}
    method = ranking.get("method") or "standard"

    def sheet_id(sheet, index):
        return str(sheet.get("rel") or sheet.get("file") or sheet.get("path") or f"sheet-{index + 1}")

    # ------------------------------------------------------------- students
    students: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []  # internal per scored row
    excluded = []
    for index, sheet in enumerate(sheets):
        status = str(sheet.get("status") or "ok")
        values = sheet.get("values") or {}
        student = {"id": sheet_id(sheet, index), "index": index, "file": str(sheet.get("file") or ""),
                   "values": {c: "" if values.get(c) is None else str(values.get(c)) for c in student_columns},
                   "set": None, "setValue": "", "status": status, "total": F(0), "raw": F(0), "grace": F(0),
                   "max": total_max[reference], "percent": F(0), "rank": None, "groupRank": None, "group": None,
                   "percentile": None, "z": None, "t": None, "grade": None, "pass": None,
                   "sections": {}, "questions": {}, "flags": []}
        if status == "error":
            if error_mode == "exclude":
                excluded.append(student["id"])
                continue
            student["flags"].append("absent")
            student["sections"] = {s["name"]: dict({c: 0 for c in COUNTED}, attempted=0, marks=F(0), max=F(0),
                                                   percent=F(0)) for s in sections}
            students.append(student)
            continue
        raw_set = values.get(set_column, "") if set_column else ""
        text = str(raw_set or "").strip().lower()
        lookup = {n.lower(): n for n in set_names}
        if not set_column:
            chosen = default_set if default_set is not None else set_names[0]
        elif text and text in lookup:
            chosen = lookup[text]
        elif default_set is not None:
            chosen = default_set
            student["flags"].append("default_set")
        else:
            chosen = None
            student["flags"].append("unknown_set")
        if chosen is not None and chosen in unkeyed_sets:
            chosen = None
            student["flags"].append("unknown_set")
        if status == "review":
            student["flags"].append("review")
        student["setValue"] = str(raw_set or "")
        row = {"student": student, "set": chosen, "sheet": sheet, "index": index}
        rows.append(row)
        students.append(student)

        # Questions: (verdict, marks, credit, slot, answered, column, response, key display)
        cells = {}
        for q in questions:
            info = plan[q]
            column = q if chosen is None else physical(chosen, q)
            if column is None:
                # The set has no column for this master question (an incomplete map):
                # no response and no key, so only a bonus scores it ("Unkeyed questions
                # are dropped for that set" unless bonus). Not in the sheet's order, so
                # no attempt-limit slot and no per-question record.
                weight = info["weight"]
                if info["drop"] or not info["bonus"]:
                    verdict, marks = "dropped", F(0)
                elif info["bonus"] == "all":
                    verdict, marks = "bonus", info["marks"]["correct"] * weight
                else:
                    verdict, marks = "blank", info["marks"]["blank"] * weight
                cells[q] = {"verdict": verdict, "marks": marks, "credit": None, "slot": False, "answered": False,
                            "column": None, "missing": True, "r": "", "k": "", "state": "blank", "payload": None}
                continue
            response = values.get(column)
            response_text = "" if response is None else str(response)
            state, payload = parse_response(response, info["meta"])
            key = None if chosen is None else key_of[chosen][q]
            base = None
            if key is not None:
                base = judge(state, payload, key, info["marks"], info["partial"],
                             list((info["meta"] or {}).get("options") or []))
            weight = info["weight"]
            full = info["marks"]["correct"] * weight
            if chosen is None or info["drop"]:
                verdict, marks, slot = "dropped", F(0), False
            elif info["bonus"] == "all":
                verdict, marks, slot = "bonus", full, True
            elif info["bonus"] == "attempted":
                if state == "blank":
                    verdict, marks, slot = "blank", info["marks"]["blank"] * weight, False
                else:
                    verdict, marks, slot = "bonus", full, True
            elif base is None:
                verdict, marks, slot = "dropped", F(0), False
            else:
                verdict, marks, slot = base[0], base[1] * weight, state != "blank"
            key_meta = meta_by.get(column) or {}
            cells[q] = {"verdict": verdict, "marks": marks, "credit": None if base is None else base[2],
                        "slot": slot, "answered": state != "blank", "column": column, "r": response_text,
                        "k": key_display(key, list(key_meta.get("options") or [])) if key is not None else "",
                        "state": state, "payload": payload}
        # Attempt limits: in sheet order (physical column order).
        if chosen is not None:
            for section in sections:
                if not section["limit"]:
                    continue
                members = [q for q in section["members"] if cells[q] is not None and not cells[q].get("missing")]
                members.sort(key=lambda q: position[cells[q]["column"]])
                used = 0
                for q in members:
                    if cells[q]["slot"]:
                        used += 1
                        if used > section["limit"]:
                            cells[q]["verdict"] = "ignored"
                            cells[q]["marks"] = F(0)
        row["cells"] = cells
        # Sections
        set_for_max = chosen if chosen is not None else reference
        body_all = {}
        sec_marks = {}
        for section in sections:
            counts = Counter(cells[q]["verdict"] for q in section["members"] if cells[q] is not None)
            marks = sum((cells[q]["marks"] for q in section["members"] if cells[q] is not None), F(0))
            if section["floor"] is not None:
                marks = max(marks, section["floor"])
            if section["cap"] is not None:
                marks = min(marks, section["cap"])
            if chosen is None:
                marks = F(0)
            maximum = sec_max[set_for_max][section["name"]]
            percent = 100 * marks / maximum if maximum > 0 else F(0)
            body = {c: counts.get(c, 0) for c in COUNTED}
            body["attempted"] = sum(1 for q in section["members"] if cells[q] is not None and cells[q]["answered"])
            body.update(marks=marks, max=maximum, percent=percent)
            if section["name"] in section_min:
                body["pass"] = percent >= section_min[section["name"]] - F(EPS)
            body_all[section["name"]] = body
            sec_marks[section["name"]] = marks
        student["sections"] = body_all
        row["sec_marks"] = sec_marks
        # Question records in sheet order.
        ordered = [q for q in questions if cells[q] is not None and not cells[q].get("missing")]
        ordered.sort(key=lambda q: position[cells[q]["column"]])
        student["questions"] = {cells[q]["column"]: {"r": cells[q]["r"], "k": cells[q]["k"],
                                                     "v": cells[q]["verdict"], "m": cells[q]["marks"]}
                                for q in ordered}
        student["_order"] = [cells[q]["column"] for q in ordered]
        if chosen is None:
            continue
        # Totals
        raw_total = sum(sec_marks.values(), F(0))
        grace = F(0)
        total = raw_total
        if grace_mode == "uniform" and grace_marks:
            grace = grace_marks
            total += grace
        if total_floor is not None:
            total = max(total, total_floor)
        if total_cap is not None:
            total = min(total, total_cap)
        maximum = total_max[chosen]
        sections_ok = all(body_all[name]["percent"] >= minimum - F(EPS) for name, minimum in section_min.items())
        pass_marks = maximum * pass_percent / 100 if pass_percent is not None else None
        if grace_mode == "to_pass" and grace_marks and pass_percent is not None:
            short = pass_marks - total
            if sections_ok and short > F(EPS) and short <= grace_marks + F(EPS):
                grace = short
                total = pass_marks
        percent = 100 * total / maximum if maximum > 0 else F(0)
        passed = None
        if pass_enabled:
            passed = sections_ok and (pass_marks is None or total >= pass_marks - F(EPS))
        grade = None
        if bands:
            for position_band, band in enumerate(bands):
                if percent >= dec(band["min"]) - F(EPS):
                    grade = band["grade"]
                    break
                if position_band == len(bands) - 1 and dec(band["min"]) <= 0:
                    grade = band["grade"]
        student.update(set=chosen, total=total, raw=raw_total, grace=grace, max=maximum, percent=percent,
                       grade=grade, **{"pass": passed})
        if grace > F(EPS):
            student["flags"].append("grace")

    population = [row for row in rows if row["set"] is not None]
    n = len(population)

    # --------------------------------------------------------------- ranks
    def verdict_total(row, names):
        return sum(1 for cell in row["cells"].values() if cell is not None and cell["verdict"] in names)

    tie_parts = []
    for token in ranking.get("tieBreak") or []:
        if token.startswith("section:"):
            name = token[len("section:"):].strip()
            if name in section_names:
                tie_parts.append(("section", name))
        else:
            tie_parts.append((token, None))

    def rank_key(row):
        key: List[Any] = [-row["student"]["total"]]
        for token, argument in tie_parts:
            if token == "section":
                key.append(-row["sec_marks"][argument])
            elif token == "fewerWrong":
                key.append(verdict_total(row, ("wrong", "multi", "invalid")))
            elif token == "moreCorrect":
                key.append(-verdict_total(row, ("correct",)))
            elif token == "lowerWrongToCorrect":
                bad, good = verdict_total(row, ("wrong", "multi", "invalid")), verdict_total(row, ("correct",))
                key.append(F(bad, good) if good else (math.inf if bad else F(0)))
            elif token == "id":
                key.append(row["student"]["id"])
        return tuple(key)

    keys_by_row = [rank_key(row) for row in population]
    for row, value in zip(population, ranks(keys_by_row, method)):
        row["student"]["rank"] = value
    group_by = ranking.get("groupBy") or None
    if group_by:
        buckets: Dict[str, List[int]] = {}
        for position_row, row in enumerate(population):
            value = str((row["sheet"].get("values") or {}).get(group_by, "") or "").strip()
            row["student"]["group"] = value
            buckets.setdefault(value, []).append(position_row)
        for members in buckets.values():
            for position_row, value in zip(members, ranks([keys_by_row[i] for i in members], method)):
                population[position_row]["student"]["groupRank"] = value
    totals = [row["student"]["total"] for row in population]
    if n:
        mean = sum(totals, F(0)) / n
        sd = math.sqrt(float(sum(((t - mean) ** 2 for t in totals), F(0)) / n))
        for row in population:
            t = row["student"]["total"]
            at_or_below = sum(1 for other in totals if other <= t)
            below = sum(1 for other in totals if other < t)
            if (raw.get("percentile") or "nta") == "midrank":
                row["student"]["percentile"] = F(100) * (below + F(at_or_below - below, 2)) / n
            else:
                row["student"]["percentile"] = F(100 * at_or_below, n)
            z = float(t - mean) / sd if sd > 1e-12 else 0.0
            row["student"]["z"] = z
            row["student"]["t"] = 50 + 10 * z

    # --------------------------------------------------------------- items
    upper_all = group_weights(totals, group_size(n), True)
    lower_all = group_weights(totals, group_size(n), False)
    item_sum = [sum((cell["marks"] for cell in row["cells"].values() if cell is not None), F(0)) for row in population]
    items = []
    for j, q in enumerate(questions):
        info = plan[q]
        qmeta = info["meta"] or {}
        options = list(qmeta.get("options") or [])
        numeric = is_numeric(info["meta"]) if info["meta"] is not None else False
        keyed_sets = [(name, key_of[name][q]) for name in set_names if key_of[name][q] is not None]
        ref_key = key_of[reference][q] if key_of[reference][q] is not None else (keyed_sets[0][1] if keyed_sets else None)

        def disp(name, key):
            return key_display(key, list((meta_by.get(physical(name, q)) or {}).get("options") or []))

        displays = {name: disp(name, key) for name, key in keyed_sets}
        consistent = len(set(displays.values())) <= 1
        ref_name = reference if key_of[reference][q] is not None else (keyed_sets[0][0] if keyed_sets else None)
        item = {"question": q, "section": info["section"]["name"],
                "kind": str(qmeta.get("kind") or ("numeric" if numeric else "mcq")),
                "key": displays[ref_name] if ref_name else "",
                "keyOptions": option_order(options, key_options(ref_key)) if ref_key is not None else [],
                "keys": displays if len(displays) > 1 and not consistent else None,
                "columns": {name: physical(name, q) for name in set_names
                            if physical(name, q) not in (None, q)} or None,
                "max": qmax[reference][q] if qmax[reference][q] is not None else F(0),
                "n": n, "p": None, "D": None, "pUpper": None, "pLower": None, "pbis": None,
                "meanMarks": None, "options": {}, "selected": None, "blank": None, "multi": None,
                "invalid": None, "values": None, "keyPbis": None, "distractors": {}, "nonfunctional": [],
                "miskeyOptions": [], "flags": [], "dropped": info["drop"], "bonus": info["bonus"]}
        if info["drop"]:
            item["flags"].append("dropped")
        if info["bonus"]:
            item["flags"].append("bonus")
        if ref_key is None and not info["bonus"] and not info["drop"]:
            item["flags"].append("unkeyed")
        marks_j = [row["cells"][q]["marks"] if row["cells"][q] is not None else F(0) for row in population]
        rest = [float(s - m) for s, m in zip(item_sum, marks_j)]
        if n:
            item["meanMarks"] = float(sum(marks_j, F(0)) / n)
        credits = [row["cells"][q]["credit"] if row["cells"][q] is not None else None for row in population]
        valid = [i for i, c in enumerate(credits) if c is not None]
        if n and valid:
            values = [credits[i] for i in valid]
            item["p"] = float(sum(values, F(0)) / len(values))
            if len(valid) == n:
                size, upper, lower = group_size(n), upper_all, lower_all
            else:
                sub = [totals[i] for i in valid]
                size = group_size(len(valid))
                upper, lower = group_weights(sub, size, True), group_weights(sub, size, False)
            if size:
                pu = sum((w * c for w, c in zip(upper, values)), F(0)) / size
                pl = sum((w * c for w, c in zip(lower, values)), F(0)) / size
                item["pUpper"], item["pLower"], item["D"] = float(pu), float(pl), float(pu - pl)
            item["pbis"] = pearson([float(c) for c in values], [rest[i] for i in valid])
        # Answer distribution over everyone, parsed as the master question.
        if n:
            parsed = [parse_response((row["sheet"].get("values") or {}).get(row["cells"][q]["column"])
                                     if row["cells"][q] is not None else "", info["meta"]) for row in population]
            blank = sum(1 for s, _p in parsed if s == "blank")
            invalid = sum(1 for s, _p in parsed if s == "invalid")
            multi = 0
            single = {o: 0 for o in options}
            selected = {o: 0 for o in options}
            numbers: Counter = Counter()
            category = []
            for state, payload in parsed:
                cat = None
                if state == "ok":
                    if numeric:
                        numbers[payload] += 1
                    else:
                        for option in payload:
                            selected[option] = selected.get(option, 0) + 1
                        if len(payload) == 1:
                            (option,) = payload
                            single[option] = single.get(option, 0) + 1
                            cat = option
                        else:
                            multi += 1
                category.append(cat)
            item["blank"], item["multi"], item["invalid"] = blank / n, multi / n, invalid / n
            item["options"] = {o: c / n for o, c in single.items()}
            if numeric:
                item["values"] = numbers  # compared as a multiset of the top shares
            if (ref_key is not None and ref_key[0] == "set" and len(ref_key[1]) > 1) or info["partial"] != "none":
                item["selected"] = {o: c / n for o, c in selected.items()}
            if (ref_key is not None and not numeric and ref_key[0] in ("set", "any") and single_answer(ref_key)
                    and consistent and options):
                kopts = key_options(ref_key)
                key_pbis = pearson([1.0 if c in kopts else 0.0 for c in category], rest)
                item["keyPbis"] = key_pbis
                key_share = sum(single.get(o, 0) for o in kopts) / n
                suspects = []
                for option in options:
                    if option in kopts:
                        continue
                    r = pearson([1.0 if c == option else 0.0 for c in category], rest)
                    item["distractors"][option] = r
                    share = single.get(option, 0) / n
                    if share < 0.05:
                        item["nonfunctional"].append(option)
                    better = (r is not None and r > 0 and (key_pbis is None or r > key_pbis + 1e-12)
                              and share >= 0.05 and single.get(option, 0) >= 2)
                    if share > key_share + 1e-12 or better:
                        suspects.append(option)
                if n >= 10:
                    if suspects:
                        item["miskeyOptions"] = suspects
                        item["flags"].append("possible_miskey")
                    if item["nonfunctional"]:
                        item["flags"].append("nonfunctional_distractor")
        if n >= 10:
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

    # ---------------------------------------------------------- reliability
    scored_items = [q for q in questions if qmax[reference][q] is not None and qmax[reference][q] > 0]
    k = len(scored_items)
    reliability = {"kr20": None, "alpha": None, "sem": None, "items": k, "method": None}
    if k >= 2 and n >= 2:
        def cell_marks(row, q):
            return float(row["cells"][q]["marks"]) if row["cells"][q] is not None else 0.0

        sums = [math.fsum(cell_marks(row, q) for q in scored_items) for row in population]
        if pvar(sums) > 1e-12:
            reliability["alpha"] = k / (k - 1) * (1 - math.fsum(pvar([cell_marks(r, q) for r in population])
                                                            for q in scored_items) / pvar(sums))
        right = [[1.0 if row["cells"][q] is not None and row["cells"][q]["verdict"] in ("correct", "bonus") else 0.0
                  for q in scored_items] for row in population]
        right_sums = [math.fsum(r) for r in right]
        if pvar(right_sums) > 1e-12:
            ps = [math.fsum(r[i] for r in right) / n for i in range(k)]
            reliability["kr20"] = k / (k - 1) * (1 - math.fsum(p * (1 - p) for p in ps) / pvar(right_sums))
        chosen = reliability["alpha"] if reliability["alpha"] is not None else reliability["kr20"]
        if chosen is not None:
            reliability["method"] = "cronbach_alpha" if reliability["alpha"] is not None else "kr20"
            sd_totals = math.sqrt(float(pvar([float(t) for t in totals])))
            reliability["sem"] = sd_totals * math.sqrt(1 - min(1.0, max(0.0, chosen)))

    # -------------------------------------------------------------- summary
    percents = [row["student"]["percent"] for row in population]
    stats = describe(totals)
    stats["meanPercent"] = float(sum(percents, F(0)) / n) if n else None
    stats["medianPercent"] = quantile([float(p) for p in percents], 0.5) if n else None
    pass_count = sum(1 for row in population if row["student"]["pass"]) if pass_enabled else None
    band_counts = [0] * 10
    for p in percents:
        clipped = min(F(100), max(F(0), p))
        band_counts[min(9, int(clipped // 10))] += 1
    verdicts = Counter(cell["verdict"] for row in population for cell in row["cells"].values() if cell is not None)
    summary = {
        "name": str(raw.get("name") or "Evaluation").strip()[:120] or "Evaluation",
        "counts": {"sheets": len(sheets), "students": len(students), "evaluated": n,
                   "absent": sum(1 for s in students if "absent" in s["flags"]),
                   "unknownSet": sum(1 for row in rows if row["set"] is None),
                   "review": sum(1 for row in rows if row["student"]["status"] == "review"),
                   "excluded": len(excluded)},
        "maxMarks": total_max[reference],
        "maxBySet": dict(total_max),
        "questions": len(questions),
        "scoredQuestions": sum(1 for q in questions if qmax[reference][q] is not None),
        "stats": stats,
        "reliability": reliability,
        "percentBands": band_counts,
        "pass": {"enabled": pass_enabled, "percent": pass_percent, "count": pass_count,
                 "failCount": (n - pass_count) if pass_count is not None else None,
                 "rate": (100 * pass_count / n) if (pass_count is not None and n) else None},
        "sets": {name: sum(1 for row in population if row["set"] == name) for name in set_names},
        "verdicts": {name: verdicts.get(name, 0) for name in COUNTED},
        "rankMethod": method,
        "percentileMethod": raw.get("percentile") or "nta",
        "groupBy": group_by,
    }
    section_summaries = []
    for section in sections:
        marks = [row["sec_marks"][section["name"]] for row in population]
        pcts = [float(row["student"]["sections"][section["name"]]["percent"]) for row in population]
        d = describe(marks)
        section_summaries.append({
            "name": section["name"], "questions": list(section["members"]), "count": len(section["members"]),
            "maxMarks": sec_max[reference][section["name"]], "partial": section["partial"],
            "attemptLimit": section["limit"], "mean": d["mean"], "median": d["median"], "sd": d["sd"],
            "min": d["min"], "max": d["max"],
            "meanPercent": math.fsum(pcts) / n if n else None,
            "medianPercent": quantile(pcts, 0.5) if n else None,
            "percents": {"min": min(pcts) if n else None, "q1": quantile(pcts, 0.25) if n else None,
                         "median": quantile(pcts, 0.5) if n else None, "q3": quantile(pcts, 0.75) if n else None,
                         "max": max(pcts) if n else None},
            "passMin": section_min.get(section["name"]),
        })
    grade_counts = {band["grade"]: 0 for band in bands}
    ungraded = 0
    for row in population:
        grade = row["student"]["grade"]
        if grade is None:
            ungraded += 1
        else:
            grade_counts[grade] += 1
    grades = {"counts": grade_counts,
              "shares": {g: (c / n if n else None) for g, c in grade_counts.items()},
              "ungraded": ungraded}
    return {"students": students, "summary": summary, "sections": section_summaries, "items": items,
            "grades": grades, "totals": totals, "plan": plan, "answers": answers, "meta_by": meta_by}


# ===========================================================================
# Random synthetic cases and the field-by-field comparison
# ===========================================================================

LETTERS = "ABCDE"
LONG = ["PCB", "PCM", "COM"]
SCENARIOS = ("random", "all_blank", "all_multi", "ties", "negative_floor", "single", "zero_max_section",
             "all_dropped", "bonus_attempted_limits", "thirds", "boundary")


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def num_text(value: F) -> str:
    return fnum(value)


def gen_meta(rng: random.Random, count: int) -> List[Dict[str, Any]]:
    meta = []
    for index in range(count):
        kind = rng.choices(["mcq", "multi", "numeric", "long"], [5, 3, 2, 0.6])[0]
        column = f"Q{index + 1}"
        if kind == "numeric":
            meta.append({"column": column, "kind": "numeric", "options": [], "multi": False})
        elif kind == "long":
            meta.append({"column": column, "kind": "mcq", "options": list(LONG), "multi": True})
        else:
            options = list(LETTERS[: rng.choice([4, 4, 5, 3])])
            meta.append({"column": column, "kind": "mcq", "options": options, "multi": kind == "multi"})
    return meta


def gen_key(rng: random.Random, meta: Dict[str, Any], scenario: str) -> Tuple[Any, tuple]:
    """(raw key text/object for the engine, semantic key for the oracle)."""
    options = meta["options"]
    if not options:  # numeric
        r = rng.random()
        values = [F("2.5"), F(3), F("0.5"), F("-1.25"), F(12), F("7.75"), F(0)]
        v = rng.choice(values)
        if r < 0.05:
            return rng.choice(["*", "BONUS"]), ("bonus",)
        if r < 0.35:
            return rng.choice([float(v), num_text(v), f" {num_text(v)} "]), ("num", (("tol", v, F(0)),))
        if r < 0.6:
            t = rng.choice([F("0.1"), F("0.05"), F(1)])
            raw = rng.choice([{"value": float(v), "tol": float(t)}, f"{num_text(v)} ± {num_text(t)}",
                              f"{num_text(v)} +- {num_text(t)}", f"{num_text(v)}+/-{num_text(t)}"])
            return raw, ("num", (("tol", v, t),))
        if r < 0.85:
            lo, hi = v, v + rng.choice([F("0.5"), F(1), F("0.25")])
            raw = rng.choice([{"range": [float(lo), float(hi)]}, f"{num_text(lo)}..{num_text(hi)}",
                              f"{num_text(lo)} to {num_text(hi)}", f"{num_text(hi)}..{num_text(lo)}",
                              {"min": float(lo), "max": float(hi)}])
            return raw, ("num", (("range", lo, hi),))
        a, b = rng.sample(values, 2)
        lo = b
        hi = b + 1
        raw = rng.choice([f"{num_text(a)}|{num_text(b)}..{num_text(hi)}", [float(a), {"range": [float(lo), float(hi)]}],
                          f"{num_text(a)} OR {num_text(b)} to {num_text(hi)}"])
        return raw, ("num", (("tol", a, F(0)), ("range", lo, hi)))
    r = rng.random()
    long = options == LONG
    if r < 0.06 and scenario != "thirds":
        return rng.choice(["*", "BONUS", "any", "Any"]), ("bonus",)
    multi_ok = meta.get("multi") or rng.random() < 0.2
    if scenario == "thirds" and len(options) >= 3:
        chosen = rng.sample(options, 3)
        return "+".join(chosen) if long else "".join(chosen), ("set", frozenset(chosen))
    if r < 0.5 or (not multi_ok and r < 0.75):
        o = rng.choice(options)
        position = options.index(o) + 1
        if long:
            raw = rng.choice([o, o.lower(), f" {o} ", [o]])
        else:
            raw = rng.choice([o, o.lower(), f" {o} ", [o], str(position), position, float(position)])
        return raw, ("set", frozenset([o]))
    if r < 0.7:
        a, b = rng.sample(options, 2)
        if long:
            raw = rng.choice([f"{a}|{b}", f"{a}/{b}", f"{a} OR {b}", [a, b]])
        else:
            pa, pb = options.index(a) + 1, options.index(b) + 1
            raw = rng.choice([f"{a}|{b}", f"{a}/{b}", f"{a} OR {b}", [a, b], f"{a} | {b}", f"{pa}/{pb}"])
        return raw, ("any", (frozenset([a]), frozenset([b])))
    if r < 0.78 and len(options) >= 3:
        a, b, c = rng.sample(options, 3)
        sep = "+" if long else ""
        return f"{a}|{b}{sep}{c}", ("any", (frozenset([a]), frozenset([b, c])))
    size = rng.randint(2, min(4, len(options)))
    chosen = rng.sample(options, size)
    if long:
        raw = rng.choice(["+".join(chosen), ",".join(chosen), " + ".join(chosen)])
    else:
        positions = [str(options.index(o) + 1) for o in chosen]
        raw = rng.choice(["".join(chosen), "+".join(chosen), ",".join(chosen), " ".join(chosen), "+".join(positions),
                          "".join(chosen).lower()])
    return raw, ("set", frozenset(chosen))


def gen_marks(rng: random.Random, scenario: str) -> Dict[str, Any]:
    marks: Dict[str, Any] = {}
    if rng.random() < 0.9:
        marks["correct"] = 1 if scenario == "thirds" else rng.choice([1, 2, 3, 4, 2.5, 4, 4])
    if rng.random() < 0.85:
        marks["wrong"] = rng.choice([0, -1, -0.5, -2, -1, 0, -0.25]) if scenario != "negative_floor" else -3
    if rng.random() < 0.3:
        marks["blank"] = rng.choice([0, -0.25, 0])
    if rng.random() < 0.5:
        marks["multi"] = rng.choice(["wrong", "blank", 0, -1, 0.5, "-0.5"])
    return marks


def response_for(rng: random.Random, meta: Dict[str, Any], key, ability: float, scenario: str) -> str:
    options = meta["options"]
    if scenario == "all_blank":
        return rng.choice(["", " ", ""]) if options else rng.choice(["", "??", "? ?"])
    if not options:
        if scenario == "all_multi":
            return rng.choice(["1*5", "*", "2*"])
        right = None
        if key is not None and key[0] == "num":
            spec = key[1][0]
            right = spec[1] if spec[0] == "tol" else (spec[1] + spec[2]) / 2
        r = rng.random()
        if right is not None and r < ability:
            text = num_text(right)
            return rng.choice([text, f" {text} ", text + "0" if "." in text else text + ".0", "+" + text if right >= 0 else text])
        return rng.choice(["", "?", "??", "1?5", "*", "abc", "2 5", "3", "2.5", "-1.25", "0.55", "12", "7.7", "-0", ".5", "2.45", "2.55",
                           "13", "7.75", "0.5"])
    if scenario == "all_multi":
        size = rng.randint(2, len(options))
        chosen = rng.sample(options, size)
        return "".join(chosen)
    r = rng.random()
    if key is not None and key[0] in ("set", "any") and r < ability:
        target = key[1] if key[0] == "set" else rng.choice(key[1])
        chosen = list(target)
        rng.shuffle(chosen)
        if rng.random() < 0.25 and len(chosen) > 1:
            chosen = chosen[: rng.randint(1, len(chosen) - 1)]  # partial
        text = "".join(chosen)
        return text.lower() if rng.random() < 0.05 else text
    r = rng.random()
    if r < 0.18:
        return rng.choice(["", " "])
    if r < 0.68:
        return rng.choice(options)
    if r < 0.88:
        return "".join(rng.sample(options, rng.randint(2, len(options))))
    return rng.choice(["Z", "?", "A?", "XYZ", "1"]) if options != LONG else rng.choice(["XYZ", "PC", "P"])


def gen_case(seed: int, scenario: str = "random") -> Dict[str, Any]:
    rng = random.Random(seed)
    if scenario == "random":
        scenario = rng.choice(SCENARIOS) if rng.random() < 0.35 else "random"
    nq = rng.randint(1, 14)
    meta = gen_meta(rng, nq)
    questions = [m["column"] for m in meta]
    by = {m["column"]: m for m in meta}

    # Sets with optional shuffling maps (within questions of the same shape).
    set_names = rng.choice([["A"], ["A"], ["A", "B"], ["A", "B", "C"], ["AA", "BB"], ["1", "2"]])
    sets: Dict[str, Any] = {}
    sem: Dict[str, Dict[str, Any]] = {}
    for position, name in enumerate(set_names):
        mapping = {}
        if position and rng.random() < 0.5:
            shapes: Dict[tuple, List[str]] = {}
            for q in questions:
                shapes.setdefault((by[q]["kind"], tuple(by[q]["options"])), []).append(q)
            for group in shapes.values():
                if len(group) > 1 and rng.random() < 0.7:
                    shuffled = group[:]
                    rng.shuffle(shuffled)
                    for column, master in zip(group, shuffled):
                        if column != master or rng.random() < 0.3:
                            mapping[column] = master
            if rng.random() < 0.1 and len(questions) >= 2:  # a broken map: one master has no column
                a, b = rng.sample(questions, 2)
                if by[a]["kind"] == by[b]["kind"] and by[a]["options"] == by[b]["options"]:
                    mapping = {a: b}
        answers_raw, answers_sem = {}, {}
        empty_set = position and rng.random() < 0.08
        for q in questions:
            if empty_set or rng.random() < 0.06:
                continue
            raw_key, key = gen_key(rng, by[q], scenario)
            answers_raw[q] = raw_key
            answers_sem[q] = key
        sets[name] = {"answers": answers_raw, "map": mapping}
        sem[name] = answers_sem

    # Sections.
    sections = []
    pool = questions[:]
    rng.shuffle(pool)
    for index in range(rng.choice([0, 1, 1, 2, 2, 3])):
        if not pool:
            break
        take = pool[: rng.randint(1, max(1, len(pool) // 2 + 1))]
        pool = pool[len(take):]
        take.sort(key=questions.index)
        section: Dict[str, Any] = {"name": rng.choice(["Physics", "Chem", "Maths", "General", f"Part {index + 1}"]),
                                   "questions": take, "partial": rng.choice(
                                       ["none", "proportional", "proportional_penalty", "jee_advanced", "per_option"])}
        if any(s["name"].lower() == section["name"].lower() for s in sections):
            section["name"] = f"S{index + 1}"
        if rng.random() < 0.6 or scenario == "thirds":
            section["marks"] = gen_marks(rng, scenario)
            if scenario == "thirds":
                section["partial"] = "proportional"
        if rng.random() < 0.2:
            section["ownMarks"] = rng.random() < 0.5
        if rng.random() < 0.25 or scenario == "bonus_attempted_limits":
            section["attemptLimit"] = rng.randint(1, max(1, len(take)))
        if rng.random() < 0.15:
            section["cap"] = rng.choice([2, 5, 10])
        if rng.random() < 0.15 or scenario == "negative_floor":
            section["floor"] = rng.choice([0, -2, -1.5])
        sections.append(section)

    overrides: Dict[str, Any] = {}
    for q in questions:
        r = rng.random()
        if scenario == "all_dropped":
            overrides[q] = {"drop": True}
            continue
        if r < 0.25:
            body: Dict[str, Any] = {}
            choice = rng.random()
            if choice < 0.2:
                body["drop"] = True
            elif choice < 0.4 or scenario == "bonus_attempted_limits":
                body["bonus"] = rng.choice(["all", "attempted", True, "attempted"])
            if rng.random() < 0.3:
                body["weight"] = rng.choice([0, 0.5, 1.5, 2])
            if rng.random() < 0.3:
                body["marks"] = {"correct": rng.choice([3, 5, 1]), "wrong": rng.choice([-1, 0])}
            if rng.random() < 0.1:
                body["drop"] = True
                body["bonus"] = "all"
            overrides[q] = body
    if scenario == "zero_max_section" and sections:
        for q in sections[0]["questions"]:
            overrides[q] = rng.choice([{"drop": True}, {"weight": 0}])

    totals: Dict[str, Any] = {}
    if rng.random() < 0.3 or scenario == "negative_floor":
        totals["floor"] = rng.choice([0, -5, 0])
    if rng.random() < 0.1:
        totals["cap"] = rng.choice([10, 20])
    grace_mode = rng.choice(["none", "none", "uniform", "to_pass"])
    if grace_mode != "none":
        totals["grace"] = {"mode": grace_mode, "marks": rng.choice([1, 2, 0.5, 3])}
    grading = None
    if rng.random() < 0.6:
        mins = rng.sample([90, 75, 60, 50, 33, 0, 40, 80, 33.5], rng.randint(1, 5))
        grading = {"bands": [{"min": m, "grade": f"G{int(m)}"} for m in mins]}
    pass_rule = None
    if rng.random() < 0.6:
        pass_rule = {"percent": rng.choice([33, 40, 50, 35.5, 0, 100])}
        if sections and rng.random() < 0.4:
            pass_rule["sectionMin"] = {rng.choice([s["name"] for s in sections] + ["General", "Nope"]): rng.choice([25, 30, 0])}
    elif sections and rng.random() < 0.1:
        pass_rule = {"sectionMin": {sections[0]["name"]: 20}}
    tie_tokens = ["fewerWrong", "moreCorrect", "lowerWrongToCorrect", "id"] + [f"section:{s['name']}" for s in sections]
    ranking = {"method": rng.choice(["standard", "dense", "ordinal", "modified", "fractional"]),
               "tieBreak": rng.sample(tie_tokens, rng.randint(0, min(3, len(tie_tokens)))),
               "groupBy": "Class" if rng.random() < 0.3 else None}
    multi_set = len(set_names) > 1
    set_column = "Set" if (multi_set and rng.random() < 0.9) or rng.random() < 0.1 else None
    default_set = rng.choice([None, None, set_names[-1], set_names[0].lower()])
    config = {"name": "Oracle check", "questions": questions, "setColumn": set_column, "defaultSet": default_set,
              "sets": sets, "sections": sections, "marks": gen_marks(rng, scenario), "overrides": overrides,
              "totals": totals, "grading": grading, "pass": pass_rule, "ranking": ranking,
              "percentile": rng.choice(["nta", "midrank"]), "studentColumns": ["Name", "Roll"],
              "errorSheets": rng.choice(["exclude", "absent"])}

    count = 1 if scenario == "single" else rng.choice([2, 5, 12, 25, 40])
    sheets = []
    template_values = None
    for index in range(count):
        ability = rng.random()
        set_value = rng.choice(set_names) if rng.random() < 0.85 else rng.choice(["", "X", None, " "])
        if set_value and rng.random() < 0.2:
            set_value = f" {set_value.lower()} "
        status = rng.choices(["ok", "review", "error"], [85, 8, 7])[0]
        values: Dict[str, Any] = {"Name": f"Student {index + 1}", "Roll": str(1000 + index),
                                  "Class": rng.choice(["C1", "C2", "C3", ""]), "Set": set_value}
        set_for_key = next((n for n in set_names if set_value and n.lower() == str(set_value).strip().lower()), set_names[0])
        for q in questions:  # answers are keyed by the column the student marked (the set's own column)
            key = sem[set_for_key].get(q)
            values[q] = response_for(rng, by[q], key, ability, scenario)
        if scenario == "ties":
            if template_values is None:
                template_values = dict(values)
            else:
                values = dict(template_values, Name=f"Student {index + 1}", Roll=str(1000 + index))
        if rng.random() < 0.03:
            del values[questions[0]]  # a missing column
        sheets.append({"i": index, "file": f"s{index:03d}.jpg", "rel": f"b/s{index:03d}.jpg", "status": status,
                       "issues": [], "values": values})
    case = {"seed": seed, "scenario": scenario, "config": config, "meta": meta, "keys": sem, "sheets": sheets}
    if scenario == "boundary":
        make_boundary(rng, case)
    return case


def finite_decimal(value: F) -> bool:
    denominator = value.denominator
    for prime in (2, 5):
        while denominator % prime == 0:
            denominator //= prime
    return denominator == 1


def make_boundary(rng: random.Random, case: Dict[str, Any]) -> None:
    """Put the pass mark, a grade band and the to-pass grace exactly on students' scores."""
    config = case["config"]
    config["totals"] = {key: value for key, value in (config.get("totals") or {}).items() if key != "grace"}
    expected = oracle_evaluate(case["sheets"], config, case["meta"], case["keys"])
    ranked = [s for s in expected["students"] if s["rank"] is not None and s["max"] > 0
              and 0 < s["percent"] <= 100 and finite_decimal(s["percent"])]
    if not ranked:
        return
    edge = rng.choice(ranked)
    percent = edge["percent"]
    config["pass"] = {"percent": float(percent)}
    bands = [{"min": float(percent), "grade": "EDGE"}, {"min": 0, "grade": "LOW"}]
    if percent < 100:
        bands.append({"min": 100, "grade": "TOP"})
    config["grading"] = {"bands": bands}
    below = [s for s in ranked if s["set"] == edge["set"] and s["total"] < edge["total"]]
    if below and rng.random() < 0.7:
        short = max(below, key=lambda s: s["total"])
        gap = edge["total"] - short["total"]
        if finite_decimal(gap):
            config["totals"]["grace"] = {"mode": "to_pass", "marks": float(gap)}
    case["boundary"] = {"student": edge["index"], "percent": percent}


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


class Diff:
    def __init__(self) -> None:
        self.problems: List[str] = []
        self.checks = 0

    def num(self, where: str, engine: Any, expected: Any, tol: float = 6e-5) -> None:
        self.checks += 1
        if expected is None or engine is None:
            if not (expected is None and engine is None):
                self.problems.append(f"{where}: engine {engine!r} vs oracle {expected!r}")
            return
        e = float(engine)
        o = float(expected)
        if math.isinf(o) or math.isinf(e):
            if e != o:
                self.problems.append(f"{where}: engine {engine!r} vs oracle {expected!r}")
            return
        if abs(e - o) > tol + 1e-9 * max(1.0, abs(o)):
            self.problems.append(f"{where}: engine {engine!r} vs oracle {float(expected)!r}")

    def eq(self, where: str, engine: Any, expected: Any) -> None:
        self.checks += 1
        if engine != expected:
            self.problems.append(f"{where}: engine {engine!r} vs oracle {expected!r}")


def compare(engine: Dict[str, Any], expected: Dict[str, Any], diff: Diff) -> None:
    es, os_ = engine["students"], expected["students"]
    diff.eq("student count", len(es), len(os_))
    for e, o in zip(es, os_):
        tag = f"student {o['index']}"
        for field in ("id", "index", "file", "values", "status", "setValue", "grade", "pass", "group", "flags"):
            diff.eq(f"{tag}.{field}", e[field], o[field])
        diff.eq(f"{tag}.set", e["set"], o["set"])
        for field in ("total", "raw", "grace", "max", "percent"):
            diff.num(f"{tag}.{field}", e[field], o[field])
        for field in ("rank", "groupRank"):
            diff.num(f"{tag}.{field}", e[field], o[field], 0)
        diff.num(f"{tag}.percentile", e["percentile"], o["percentile"], 6e-8)
        diff.num(f"{tag}.z", e["z"], o["z"])
        diff.num(f"{tag}.t", e["t"], o["t"])
        diff.eq(f"{tag}.sections names", list(e["sections"]), list(o["sections"]))
        for name, body in o["sections"].items():
            eb = e["sections"].get(name) or {}
            for field in ("correct", "wrong", "blank", "multi", "partial", "invalid", "bonus", "ignored", "attempted"):
                diff.eq(f"{tag}.sections[{name}].{field}", eb.get(field), body[field])
            for field in ("marks", "max", "percent"):
                diff.num(f"{tag}.sections[{name}].{field}", eb.get(field), body[field])
            diff.eq(f"{tag}.sections[{name}].pass", eb.get("pass"), body.get("pass"))
        diff.eq(f"{tag}.questions order", list(e["questions"]), o.get("_order", list(o["questions"])))
        for column, record in o["questions"].items():
            er = e["questions"].get(column) or {}
            diff.eq(f"{tag}.q[{column}].r", er.get("r"), record["r"])
            diff.eq(f"{tag}.q[{column}].k", er.get("k"), record["k"])
            diff.eq(f"{tag}.q[{column}].v", er.get("v"), record["v"])
            diff.num(f"{tag}.q[{column}].m", er.get("m"), record["m"])

    s, x = engine["summary"], expected["summary"]
    diff.eq("summary.counts", s["counts"], x["counts"])
    diff.num("summary.maxMarks", s["maxMarks"], x["maxMarks"])
    for name, value in x["maxBySet"].items():
        diff.num(f"summary.maxBySet[{name}]", s["maxBySet"].get(name), value)
    diff.eq("summary.scoredQuestions", s["scoredQuestions"], x["scoredQuestions"])
    diff.eq("summary.sets", s["sets"], x["sets"])
    diff.eq("summary.verdicts", s["verdicts"], x["verdicts"])
    diff.eq("summary.percentBands", [b["count"] for b in s["percentBands"]], x["percentBands"])
    for field in ("enabled", "count", "failCount"):
        diff.eq(f"summary.pass.{field}", s["pass"][field], x["pass"][field])
    diff.num("summary.pass.rate", s["pass"]["rate"], x["pass"]["rate"])
    diff.num("summary.pass.percent", s["pass"]["percent"], x["pass"]["percent"], 0)
    st, xt = s["stats"], x["stats"]
    for field in ("n", "modeCount"):
        diff.eq(f"stats.{field}", st[field], xt[field])
    for field in ("mean", "median", "sd", "sdSample", "variance", "min", "max", "range", "q1", "q3", "iqr",
                  "meanPercent", "medianPercent"):
        diff.num(f"stats.{field}", st[field], xt[field])
    for field in ("skewness", "kurtosis"):
        # Undefined for (near-)constant data; the engine rounds to 4 decimals.
        diff.num(f"stats.{field}", st[field], xt[field], 6e-5 + 1e-6 * abs(xt[field] or 0))
    diff.eq("stats.modes count", len(st["modes"]), len(xt["modes"]))
    for a, b in zip(st["modes"], xt["modes"]):
        diff.num("stats.modes", a, b)
    if xt["ci95"] is None:
        diff.eq("stats.ci95", st["ci95"], None)
    else:
        width = 2e-3 * (xt["sdSample"] or 0) / math.sqrt(xt["n"]) + 1e-4
        diff.num("stats.ci95[0]", st["ci95"][0], xt["ci95"][0], width)
        diff.num("stats.ci95[1]", st["ci95"][1], xt["ci95"][1], width)
    # Histogram: counts must match the published edges exactly.
    hist = s["histogram"]
    totals = expected["totals"]
    if totals:
        edges = [F(repr(edge)) for edge in hist["edges"]]
        diff.eq("histogram bins", len(hist["counts"]), len(edges) - 1)
        diff.eq("histogram sum", sum(hist["counts"]), len(totals))
        expected_counts = []
        for i in range(len(edges) - 1):
            last = i == len(edges) - 2
            expected_counts.append(sum(1 for t in totals if edges[i] <= t and (t < edges[i + 1] or (last and t <= edges[i + 1]))))
        diff.eq("histogram counts vs published edges", hist["counts"], expected_counts)
        steps = {edges[i + 1] - edges[i] for i in range(len(edges) - 1)}
        diff.eq("histogram uniform step", len(steps), 1)
    else:
        diff.eq("histogram empty", hist, {"edges": [], "counts": []})
    r, xr = s["reliability"], x["reliability"]
    diff.eq("reliability.items", r["items"], xr["items"])
    diff.eq("reliability.method", r["method"], xr["method"])
    for field in ("kr20", "alpha"):
        diff.num(f"reliability.{field}", r[field], xr[field], 6e-5 + 1e-6 * abs(xr[field] or 0))
    diff.num("reliability.sem", r["sem"], xr["sem"], 2e-4 * max(1.0, abs(xr["sem"] or 0)))

    diff.eq("section count", len(engine["sections"]), len(expected["sections"]))
    for es_, xs in zip(engine["sections"], expected["sections"]):
        tag = f"section {xs['name']}"
        for field in ("name", "questions", "count", "partial", "attemptLimit"):
            diff.eq(f"{tag}.{field}", es_[field], xs[field])
        for field in ("maxMarks", "mean", "median", "sd", "min", "max", "meanPercent", "medianPercent", "passMin"):
            diff.num(f"{tag}.{field}", es_[field], xs[field])
        for field in ("min", "q1", "median", "q3", "max"):
            diff.num(f"{tag}.percents.{field}", es_["percents"][field], xs["percents"][field])

    g, xg = engine["grades"], expected["grades"]
    diff.eq("grades.counts", g["counts"], xg["counts"])
    diff.eq("grades.ungraded", g["ungraded"], xg["ungraded"])
    for grade, share in xg["shares"].items():
        diff.num(f"grades.shares[{grade}]", g["shares"].get(grade), share)

    diff.eq("item count", len(engine["items"]), len(expected["items"]))
    for ei, xi in zip(engine["items"], expected["items"]):
        tag = f"item {xi['question']}"
        for field in ("question", "section", "kind", "key", "keyOptions", "keys", "columns", "n", "flags",
                      "nonfunctional", "miskeyOptions", "dropped", "bonus"):
            diff.eq(f"{tag}.{field}", ei[field], xi[field])
        for field in ("max", "p", "D", "pUpper", "pLower", "pbis", "meanMarks", "blank", "multi", "invalid", "keyPbis"):
            diff.num(f"{tag}.{field}", ei[field], xi[field], 6e-5 + 1e-6 * abs(xi[field] or 0) if xi[field] is not None else 0)
        diff.eq(f"{tag}.options keys", list(ei["options"]), list(xi["options"]))
        for option, share in xi["options"].items():
            diff.num(f"{tag}.options[{option}]", ei["options"].get(option), share)
        if xi["selected"] is None:
            diff.eq(f"{tag}.selected", ei["selected"], None)
        else:
            for option, share in xi["selected"].items():
                diff.num(f"{tag}.selected[{option}]", (ei["selected"] or {}).get(option), share)
        diff.eq(f"{tag}.distractor options", sorted(ei["distractors"]), sorted(xi["distractors"]))
        for option, value in xi["distractors"].items():
            diff.num(f"{tag}.distractors[{option}]", ei["distractors"].get(option), value, 6e-5)
        if xi["values"] is not None:
            n = xi["n"]
            top = sorted(xi["values"].values(), reverse=True)[:5]
            diff.eq(f"{tag}.values shares", sorted((round(v[1], 4) for v in ei["values"]), reverse=True),
                    [round(c / n, 4) for c in top])
            for value, share in ei["values"]:
                diff.num(f"{tag}.values[{value}]", share, xi["values"].get(F(repr(float(value))), 0) / n)


# ===========================================================================
# Tests
# ===========================================================================

# The oracle encodes the Evaluate guide's own worked examples ------------------

GUIDE_PARTIAL = [  # guide "Partial marking for multi-correct questions": key A and C of A-D, marks +4 / -2
    ("AC", (4, 4, 4, 4, 4)),
    ("A", (-2, 2, 2, 1, 2)),
    ("AB", (-2, -2, 0, -2, 1)),
    ("ABC", (-2, -2, 2, -2, 3)),
    ("ABCD", (-2, -2, 0, -2, 2)),
    ("B", (-2, -2, 0, -2, -1)),
    ("", (0, 0, 0, 0, 0)),
]
SCHEMES = ("none", "proportional", "proportional_penalty", "jee_advanced", "per_option")


@pytest.mark.parametrize("response, expected", GUIDE_PARTIAL)
def test_oracle_partial_marks_match_the_guide_table(response, expected):
    meta = {"column": "Q1", "kind": "mcq", "options": list("ABCD"), "multi": True}
    marks = merge_marks(DEFAULT_MARKS, {"correct": 4, "wrong": -2})
    state, payload = parse_response(response, meta)
    got = tuple(judge(state, payload, ("set", frozenset("AC")), marks, scheme, list("ABCD"))[1] for scheme in SCHEMES)
    assert got == expected


def test_oracle_and_engine_ranks_and_percentiles_match_the_guide():
    """Guide: totals 90, 80, 80, 70 rank 1,2,2,4 / 1,2,2,3 / 1,2,3,4 / 1,3,3,4 /
    1,2.5,2.5,4; NTA percentiles 100, 75, 75, 25; mid-rank 87.5, 50, 50, 12.5."""
    from src.scoring.engine import evaluate

    meta = [{"column": q, "kind": "mcq", "options": list("ABCD"), "multi": False} for q in ("Q1", "Q2", "Q3")]
    keys = {"A": {q: ("set", frozenset("A")) for q in ("Q1", "Q2", "Q3")}}
    sheets = [{"file": f"s{i}.jpg", "status": "ok", "values": dict(zip(("Q1", "Q2", "Q3"), row))}
              for i, row in enumerate([("A", "A", "A"), ("A", "A", ""), ("A", "", "A"), ("A", "", "")])]
    expected_ranks = {"standard": [1, 2, 2, 4], "dense": [1, 2, 2, 3], "ordinal": [1, 2, 3, 4],
                      "modified": [1, 3, 3, 4], "fractional": [1, 2.5, 2.5, 4]}
    for percentile, expected_percentiles in (("nta", [100, 75, 75, 25]), ("midrank", [87.5, 50, 50, 12.5])):
        for method, expected in expected_ranks.items():
            config = {"questions": ["Q1", "Q2", "Q3"], "sets": {"A": {"answers": {"Q1": "A", "Q2": "A", "Q3": "A"}}},
                      "overrides": {"Q1": {"marks": {"correct": 70}}, "Q2": {"marks": {"correct": 10}},
                                    "Q3": {"marks": {"correct": 10}}},
                      "ranking": {"method": method}, "percentile": percentile}
            for result in (oracle_evaluate(sheets, config, meta, keys), evaluate(sheets, config, meta)):
                assert [float(s["total"]) for s in result["students"]] == [90, 80, 80, 70]
                assert [float(s["rank"]) for s in result["students"]] == expected
                assert [float(s["percentile"]) for s in result["students"]] == expected_percentiles


# The engine against the oracle -------------------------------------------------

FEATURES = Counter()


def _features(case):
    config = case["config"]
    seen = {f"scenario:{case['scenario']}", f"rank:{config['ranking']['method']}", f"percentile:{config['percentile']}",
            f"errors:{config['errorSheets']}", f"grace:{(config['totals'].get('grace') or {}).get('mode', 'none')}"}
    seen |= {f"partial:{section['partial']}" for section in config["sections"]}
    seen |= {"attemptLimit" for section in config["sections"] if section.get("attemptLimit")}
    seen |= {"sectionCapOrFloor" for section in config["sections"] if section.get("cap") is not None or section.get("floor") is not None}
    seen |= {f"override:{key}" for body in config["overrides"].values() for key, value in body.items() if value not in (None, False)}
    seen |= {f"key:{key[0]}" for answers in case["keys"].values() for key in answers.values()}
    seen |= {"map" for body in config["sets"].values() if body["map"]}
    seen |= {"severalSets" for _ in [0] if len(config["sets"]) > 1}
    seen |= {"groupBy" for _ in [0] if config["ranking"]["groupBy"]}
    seen |= {f"tieBreak:{token.split(':')[0]}" for token in config["ranking"]["tieBreak"]}
    seen |= {f"status:{sheet['status']}" for sheet in case["sheets"]}
    seen |= {"grades" for _ in [0] if config["grading"]} | {"pass" for _ in [0] if config["pass"]}
    return seen


def _check_cases(seeds, scenario):
    from src.scoring.engine import evaluate

    problems = []
    checks = 0
    for seed in seeds:
        case = gen_case(seed, scenario)
        FEATURES.update(_features(case))
        engine = evaluate(copy.deepcopy(case["sheets"]), copy.deepcopy(case["config"]), case["meta"])
        json.dumps(engine, allow_nan=False)
        expected = oracle_evaluate(case["sheets"], case["config"], case["meta"], case["keys"])
        diff = Diff()
        compare(engine, expected, diff)
        checks += diff.checks
        problems += [f"seed {seed} ({case['scenario']}): {problem}" for problem in diff.problems[:5]]
    assert not problems, f"{len(problems)} differences, e.g.:\n" + "\n".join(problems[:15])
    return checks


@pytest.mark.parametrize("block", range(5))
def test_engine_matches_oracle_on_random_cases(block):
    assert _check_cases(range(block * 100, block * 100 + 100), "random") > 100_000


@pytest.mark.parametrize("scenario", [s for s in SCENARIOS if s not in ("random", "boundary")])
def test_engine_matches_oracle_on_edge_scenarios(scenario):
    """All blank, all multi-marked, ties everywhere, negative totals with floors,
    one student, zero-maximum sections, everything dropped, bonus-if-attempted
    with attempt limits, partial credit in thirds."""
    _check_cases(range(1000, 1012), scenario)


def test_engine_matches_oracle_on_exact_pass_and_grade_boundaries():
    """Pass percent and a grade band set exactly to a student's percent, and
    to-pass grace exactly equal to a shortfall: the student on the boundary
    passes with that grade, and every lifted student passes."""
    from src.scoring.engine import evaluate

    _check_cases(range(120), "boundary")
    on_edge = lifted = 0
    for seed in range(120):
        case = gen_case(seed, "boundary")
        if not case.get("boundary"):
            continue
        result = evaluate(copy.deepcopy(case["sheets"]), copy.deepcopy(case["config"]), case["meta"])
        student = next(s for s in result["students"] if s["index"] == case["boundary"]["student"])
        assert student["pass"] is True and student["grade"] == "EDGE", (seed, student)
        on_edge += 1
        for other in result["students"]:
            if "grace" in other["flags"]:
                assert other["pass"] is True, (seed, other)
                lifted += 1
    assert on_edge >= 80 and lifted >= 50


def test_generated_cases_cover_every_rule():
    """The random cases exercise every scheme, key kind, rank method and option
    (so a generator change cannot quietly stop testing something)."""
    for seed in range(500):
        FEATURES.update(_features(gen_case(seed, "random")))
    wanted = ({f"partial:{s}" for s in SCHEMES} | {f"rank:{m}" for m in ("standard", "dense", "ordinal", "modified", "fractional")}
              | {"percentile:nta", "percentile:midrank", "errors:exclude", "errors:absent", "grace:none", "grace:uniform",
                 "grace:to_pass", "attemptLimit", "sectionCapOrFloor", "override:drop", "override:bonus", "override:weight",
                 "override:marks", "key:set", "key:any", "key:bonus", "key:num", "map", "severalSets", "groupBy",
                 "tieBreak:section", "tieBreak:fewerWrong", "tieBreak:moreCorrect", "tieBreak:lowerWrongToCorrect",
                 "tieBreak:id", "status:ok", "status:review", "status:error", "grades", "pass"}
              | {f"scenario:{s}" for s in SCENARIOS if s != "boundary"})
    missing = sorted(wanted - set(FEATURES))
    assert not missing, missing
