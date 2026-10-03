"""Scoring engine: marking rules, totals, ranking, percentiles and item statistics.

Expected values are worked out by hand in the comments next to each case.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from src.scoring.engine import (
    VERDICTS,
    assign_ranks,
    describe,
    evaluate,
    group_size,
    group_weights,
    histogram,
    percent_bands,
    ranked_students,
    verdict_counts,
)

ABCD = ["A", "B", "C", "D"]


def mcq(*columns, options=ABCD, multi=False):
    return [{"column": column, "kind": "mcq", "options": list(options), "multi": multi} for column in columns]


def numeric(*columns):
    return [{"column": column, "kind": "numeric", "options": [], "multi": False} for column in columns]


def sheet(values, index=0, status="ok", rel=None):
    return {"i": index, "file": f"s{index}.jpg", "rel": rel or f"s{index}.jpg", "status": status,
            "issues": [], "values": dict(values)}


def sheets_from(rows):
    return [sheet(values, index) for index, values in enumerate(rows)]


def score_one(answer, response, meta=None, marks=None, partial="none", overrides=None):
    """Evaluate one response to one question; returns the question record."""
    meta = meta or mcq("Q1")
    config = {
        "sets": {"A": {"answers": {"Q1": answer}}},
        "sections": [{"name": "S", "questions": ["Q1"], "marks": marks or {"correct": 4, "wrong": -1, "blank": 0},
                      "partial": partial}],
        "overrides": overrides or {},
    }
    result = evaluate([sheet({"Q1": response})], config, meta)
    return result["students"][0]["questions"]["Q1"]


def no_nan_json(result):
    return json.dumps(result, allow_nan=False)


# ---------------------------------------------------------------------------
# Single responses: every answer syntax
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer, response, verdict, marks",
    [
        ("C", "C", "correct", 4),
        ("C", "B", "wrong", -1),
        ("C", "", "blank", 0),
        ("C", "  ", "blank", 0),
        ("C", "BC", "multi", -1),  # multi policy "wrong" (default)
        ("C", "Z", "invalid", -1),  # not an option of this question
        ("A|C", "A", "correct", 4),
        ("A|C", "C", "correct", 4),
        ("A|C", "B", "wrong", -1),
        ("A|C", "AC", "multi", -1),
        (["A", "C"], "C", "correct", 4),
        ("A|BC", "BC", "correct", 4),
        ("A|BC", "AB", "wrong", -1),  # multi-option alternatives: not a multi-mark error
        ("AC", "AC", "correct", 4),  # partial none: exact match
        ("AC", "A", "wrong", -1),
        ("AC", "ABC", "wrong", -1),
        ("*", "B", "bonus", 4),
        ("*", "AB", "bonus", 4),
        ("*", "", "blank", 0),
        ("BONUS", "D", "bonus", 4),
    ],
)
def test_answer_syntax(answer, response, verdict, marks):
    record = score_one(answer, response)
    assert (record["v"], record["m"]) == (verdict, marks)
    assert record["r"] == response


@pytest.mark.parametrize(
    "policy, marks",
    [("wrong", -1), ("blank", 0.5), (-0.25, -0.25), ("2", 2)],
)
def test_multi_policies(policy, marks):
    record = score_one("B", "AB", marks={"correct": 4, "wrong": -1, "blank": 0.5, "multi": policy})
    assert record["v"] == "multi"
    assert record["m"] == marks


# ---------------------------------------------------------------------------
# Partial-credit algorithms
# ---------------------------------------------------------------------------

JEE = {"correct": 4, "wrong": -2, "blank": 0}


@pytest.mark.parametrize(
    "answer, response, verdict, marks",
    [
        # JEE Advanced 2016+ table: +4 all correct, +3/+2/+1 for 3/2/1 correct options with no wrong one.
        ("ABCD", "ABCD", "correct", 4),
        ("ABCD", "ABC", "partial", 3),
        ("ABCD", "AB", "partial", 2),
        ("ABCD", "A", "partial", 1),
        ("ABCD", "", "blank", 0),
        ("ABC", "ABC", "correct", 4),
        ("ABC", "AB", "partial", 2),
        ("ABC", "C", "partial", 1),
        ("ABC", "ABD", "wrong", -2),
        ("ABC", "ABCD", "wrong", -2),
        ("ABC", "D", "wrong", -2),
        ("AB", "AB", "correct", 4),
        ("AB", "B", "partial", 1),
        ("AB", "AC", "wrong", -2),
        ("A", "A", "correct", 4),
        ("A", "AB", "multi", -2),  # single-correct keys keep the multi policy under partial schemes
        ("A", "C", "wrong", -2),
    ],
)
def test_jee_advanced(answer, response, verdict, marks):
    record = score_one(answer, response, marks=JEE, partial="jee_advanced")
    assert (record["v"], record["m"]) == (verdict, marks)


def test_jee_advanced_scales_with_section_marks():
    # +3 of +4 becomes 3/4 of the section's correct marks: 8 * 3/4 = 6.
    record = score_one("ABCD", "ABC", marks={"correct": 8, "wrong": -2}, partial="jee_advanced")
    assert record["m"] == 6


@pytest.mark.parametrize(
    "answer, response, verdict, marks",
    [
        ("ABC", "ABC", "correct", 4),
        ("ABC", "AB", "partial", round(4 * 2 / 3, 4)),  # 2 of 3 correct, no wrong
        ("ABC", "A", "partial", round(4 / 3, 4)),
        ("ABC", "ABD", "wrong", -1),  # any wrong option: wrong marks
        ("ABC", "", "blank", 0),
    ],
)
def test_proportional(answer, response, verdict, marks):
    record = score_one(answer, response, partial="proportional")
    assert record["v"] == verdict
    assert record["m"] == pytest.approx(marks)


@pytest.mark.parametrize(
    "answer, response, verdict, marks",
    [
        ("ABC", "ABD", "partial", round(4 * (2 - 1) / 3, 4)),  # (2 - 1) / 3 * 4 = 1.3333
        ("ABC", "ABCD", "partial", round(4 * (3 - 1) / 3, 4)),  # 2.6667
        ("ABC", "AD", "wrong", 0),  # (1 - 1) / 3 = 0: floored at 0, verdict wrong
        ("ABC", "D", "wrong", 0),  # negative, floored at 0
        ("ABC", "ABC", "correct", 4),
    ],
)
def test_proportional_penalty(answer, response, verdict, marks):
    record = score_one(answer, response, partial="proportional_penalty")
    assert record["v"] == verdict
    assert record["m"] == pytest.approx(marks)


@pytest.mark.parametrize(
    "answer, response, verdict, marks",
    [
        # key AB of ABCD: each correct option +4/2 = +2, each wrong option -1/2 = -0.5
        ("AB", "AB", "correct", 4),
        ("AB", "A", "partial", 2),
        ("AB", "AC", "partial", 1.5),
        ("AB", "ABC", "partial", 3.5),
        ("AB", "ABCD", "partial", 3),
        ("AB", "CD", "wrong", -1),
        ("AB", "C", "wrong", -0.5),
    ],
)
def test_per_option(answer, response, verdict, marks):
    record = score_one(answer, response, partial="per_option")
    assert (record["v"], record["m"]) == (verdict, marks)


# ---------------------------------------------------------------------------
# Numeric questions
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "answer, response, verdict",
    [
        ({"value": 2.5, "tol": 0.01}, "2.505", "correct"),
        ({"value": 2.5, "tol": 0.01}, "2.51", "correct"),  # boundary is inclusive
        ({"value": 2.5, "tol": 0.01}, "2.52", "wrong"),
        ({"value": 2.5, "tol": 0.01}, "02.50", "correct"),
        ({"value": 2.5, "tol": 0.01}, "+2.5", "correct"),
        ({"range": [2.45, 2.55]}, "2.45", "correct"),
        ({"range": [2.45, 2.55]}, "2.56", "wrong"),
        ("1", "01", "correct"),
        ("-3", "-3", "correct"),
        ("2|3", "3", "correct"),
        ("12", "1?", "invalid"),  # a blank digit
        ("12", "1*", "invalid"),  # a multi-marked digit
        ("12", "??", "blank"),  # all digits blank
        ("12", "", "blank"),
        ("12", "abc", "invalid"),
        ("*", "7", "bonus"),
    ],
)
def test_numeric_matching(answer, response, verdict):
    record = score_one(answer, response, meta=numeric("Q1"))
    assert record["v"] == verdict
    assert record["m"] == {"correct": 4, "wrong": -1, "blank": 0, "invalid": -1, "bonus": 4}[verdict]


# ---------------------------------------------------------------------------
# Overrides: bonus, drop, weight, override marks
# ---------------------------------------------------------------------------


def _two_question_result(rows, overrides, answers=None):
    config = {"sets": {"A": {"answers": answers or {"Q1": "A", "Q2": "B"}}},
              "marks": {"correct": 4, "wrong": -1, "blank": 0}, "overrides": overrides}
    return evaluate(sheets_from(rows), config, mcq("Q1", "Q2"))


def test_bonus_all_gives_everyone_full_marks():
    result = _two_question_result([{"Q1": "", "Q2": "B"}, {"Q1": "C", "Q2": "B"}], {"Q1": {"bonus": "all"}})
    for student in result["students"]:
        assert student["questions"]["Q1"]["v"] == "bonus"
        assert student["total"] == 8
    assert result["summary"]["maxMarks"] == 8


def test_bonus_attempted_needs_a_response():
    result = _two_question_result([{"Q1": "", "Q2": "B"}, {"Q1": "C", "Q2": "B"}], {"Q1": {"bonus": "attempted"}})
    first, second = result["students"]
    assert (first["questions"]["Q1"]["v"], first["total"]) == ("blank", 4)
    assert (second["questions"]["Q1"]["v"], second["total"]) == ("bonus", 8)


def test_drop_removes_question_from_score_and_maximum():
    result = _two_question_result([{"Q1": "A", "Q2": "B"}, {"Q1": "D", "Q2": "B"}], {"Q1": {"drop": True}})
    assert [student["total"] for student in result["students"]] == [4, 4]
    assert result["summary"]["maxMarks"] == 4
    assert result["students"][0]["questions"]["Q1"]["v"] == "dropped"
    assert result["students"][0]["percent"] == 100.0
    assert "dropped" in result["items"][0]["flags"]
    assert result["items"][0]["p"] == 0.5  # item statistics still use the key


def test_weight_and_override_marks():
    result = _two_question_result(
        [{"Q1": "A", "Q2": "C"}],
        {"Q1": {"weight": 2}, "Q2": {"marks": {"wrong": -3}}},
    )
    student = result["students"][0]
    assert student["questions"]["Q1"]["m"] == 8
    assert student["questions"]["Q2"]["m"] == -3
    assert student["total"] == 5
    assert student["max"] == 12


def test_unkeyed_questions_are_not_scored():
    result = _two_question_result([{"Q1": "A", "Q2": "B"}], {}, answers={"Q1": "A"})
    student = result["students"][0]
    assert student["questions"]["Q2"]["v"] == "dropped"
    assert student["max"] == 4
    assert any("have no answer" in message for message in result["warnings"])
    assert "unkeyed" in result["items"][1]["flags"]


# ---------------------------------------------------------------------------
# Attempt limits
# ---------------------------------------------------------------------------


def test_attempt_limit_scores_first_n_attempted_in_order():
    columns = [f"Q{index}" for index in range(1, 6)]
    config = {
        "sets": {"A": {"answers": {column: "A" for column in columns}}},
        "sections": [{"name": "B", "questions": columns, "marks": {"correct": 4, "wrong": -1}, "attemptLimit": 3}],
    }
    # Q1 right, Q2 blank, Q3 wrong, Q4 right, Q5 right -> Q1, Q3, Q4 count: 4 - 1 + 4 = 7; Q5 ignored.
    rows = [{"Q1": "A", "Q2": "", "Q3": "B", "Q4": "A", "Q5": "A"}]
    result = evaluate(sheets_from(rows), config, mcq(*columns))
    student = result["students"][0]
    assert student["total"] == 7
    assert student["max"] == 12  # 3 attempts x 4
    assert student["questions"]["Q5"]["v"] == "ignored" and student["questions"]["Q5"]["m"] == 0
    section = student["sections"]["B"]
    assert (section["correct"], section["wrong"], section["blank"], section["ignored"], section["attempted"]) == (2, 1, 1, 1, 4)


def test_attempt_limit_only_affects_its_section():
    config = {
        "sets": {"A": {"answers": {"Q1": "A", "Q2": "A", "Q3": "A"}}},
        "sections": [{"name": "A", "questions": ["Q1", "Q2"], "attemptLimit": 1}],
    }
    result = evaluate(sheets_from([{"Q1": "A", "Q2": "A", "Q3": "A"}]), config, mcq("Q1", "Q2", "Q3"))
    student = result["students"][0]
    assert student["sections"]["A"]["marks"] == 1
    assert student["sections"]["General"]["marks"] == 1
    assert student["total"] == 2 and student["max"] == 2


# ---------------------------------------------------------------------------
# Sets
# ---------------------------------------------------------------------------


def _set_config(default=None):
    return {
        "setColumn": "Set",
        "defaultSet": default,
        "sets": {"A": {"answers": {"Q1": "A", "Q2": "B"}}, "B": {"answers": {"Q1": "C", "Q2": "D"}}},
    }


def test_set_column_selects_key_case_insensitively():
    rows = [{"Set": "A", "Q1": "A", "Q2": "B"}, {"Set": " b ", "Q1": "C", "Q2": "D"}, {"Set": "B", "Q1": "A", "Q2": "B"}]
    result = evaluate(sheets_from(rows), _set_config(), mcq("Q1", "Q2"))
    assert [student["set"] for student in result["students"]] == ["A", "B", "B"]
    assert [student["total"] for student in result["students"]] == [2, 2, 0]
    assert result["summary"]["sets"] == {"A": 1, "B": 2}


def test_default_set_used_for_blank_or_unknown_set():
    rows = [{"Set": "", "Q1": "C", "Q2": "D"}, {"Set": "Z", "Q1": "C", "Q2": "D"}]
    result = evaluate(sheets_from(rows), _set_config(default="B"), mcq("Q1", "Q2"))
    for student in result["students"]:
        assert student["set"] == "B" and student["total"] == 2
        assert "default_set" in student["flags"]


def test_unknown_set_without_default_is_flagged_scored_zero_and_unranked():
    rows = [{"Set": "A", "Q1": "A", "Q2": "B"}, {"Set": "?", "Q1": "C", "Q2": "D"}]
    result = evaluate(sheets_from(rows), _set_config(), mcq("Q1", "Q2"))
    known, unknown = result["students"]
    assert "unknown_set" in unknown["flags"]
    assert (unknown["total"], unknown["rank"], unknown["set"], unknown["percentile"]) == (0, None, None, None)
    assert unknown["questions"]["Q1"]["v"] == "dropped"
    assert known["rank"] == 1
    assert result["summary"]["counts"]["unknownSet"] == 1
    assert result["summary"]["counts"]["evaluated"] == 1
    assert result["summary"]["stats"]["n"] == 1
    assert any("unknown set" in message for message in result["warnings"])


def test_set_map_consolidates_item_analysis():
    # Set B prints the two questions in swapped order: B's Q1 is master Q2 and B's Q2 is master Q1.
    config = {
        "setColumn": "Set",
        "sets": {
            "A": {"answers": {"Q1": "A", "Q2": "B"}},
            "B": {"answers": {"Q1": "B", "Q2": "A"}, "map": {"Q1": "Q2", "Q2": "Q1"}},
        },
        "sections": [{"name": "First", "questions": ["Q1"]}, {"name": "Second", "questions": ["Q2"]}],
    }
    rows = [
        {"Set": "A", "Q1": "A", "Q2": "B"},  # both right
        {"Set": "B", "Q1": "B", "Q2": "C"},  # master Q2 right (B's Q1), master Q1 wrong (B's Q2 = C)
    ]
    result = evaluate(sheets_from(rows), config, mcq("Q1", "Q2"))
    student_b = result["students"][1]
    assert student_b["questions"]["Q1"]["v"] == "correct"  # keyed by the column the student marked
    assert student_b["questions"]["Q2"]["v"] == "wrong"
    # Master Q1 lives in section "First": set B's Q2 counts there.
    assert student_b["sections"]["First"]["wrong"] == 1 and student_b["sections"]["Second"]["correct"] == 1
    item_q1 = next(item for item in result["items"] if item["question"] == "Q1")
    assert item_q1["p"] == 0.5
    assert item_q1["options"] == {"A": 0.5, "B": 0.0, "C": 0.5, "D": 0.0}
    assert item_q1["columns"] == {"B": "Q2"}
    item_q2 = next(item for item in result["items"] if item["question"] == "Q2")
    assert item_q2["p"] == 1.0 and item_q2["options"]["B"] == 1.0


# ---------------------------------------------------------------------------
# Section caps/floors, totals, grace, grading, pass
# ---------------------------------------------------------------------------


def test_section_floor_and_cap():
    config = {
        "sets": {"A": {"answers": {"Q1": "A", "Q2": "A", "Q3": "A", "Q4": "A"}}},
        "sections": [
            {"name": "Floored", "questions": ["Q1", "Q2"], "marks": {"correct": 4, "wrong": -1}, "floor": 0},
            {"name": "Capped", "questions": ["Q3", "Q4"], "marks": {"correct": 4, "wrong": -1}, "cap": 5},
        ],
    }
    result = evaluate(sheets_from([{"Q1": "B", "Q2": "B", "Q3": "A", "Q4": "A"}]), config, mcq("Q1", "Q2", "Q3", "Q4"))
    student = result["students"][0]
    assert student["sections"]["Floored"]["marks"] == 0  # -2 floored to 0
    assert student["sections"]["Capped"]["marks"] == 5  # 8 capped to 5
    assert student["sections"]["Capped"]["max"] == 5
    assert student["total"] == 5 and student["max"] == 13


def _ten_question_config(**extra):
    columns = [f"Q{index}" for index in range(1, 11)]
    config = {"sets": {"A": {"answers": {column: "A" for column in columns}}}}
    config.update(extra)
    return config, columns


def _rows_with_correct(columns, counts):
    return [{column: ("A" if index < count else "B") for index, column in enumerate(columns)} for count in counts]


def test_total_floor_cap_and_uniform_grace():
    config, columns = _ten_question_config(
        marks={"correct": 1, "wrong": -1}, totals={"floor": 0, "cap": 9, "grace": {"mode": "uniform", "marks": 2}})
    # raw totals: 3 right/7 wrong = -4 -> +2 = -2 -> floor 0; 9 right = 8 -> 10 -> cap 9.
    result = evaluate(sheets_from(_rows_with_correct(columns, [3, 9])), config, mcq(*columns))
    low, high = result["students"]
    assert (low["raw"], low["total"], low["grace"]) == (-4, 0, 2)
    assert (high["raw"], high["total"]) == (8, 9)
    assert high["max"] == 9  # the cap is below the natural maximum
    assert "grace" in high["flags"]


def test_grace_to_pass():
    config, columns = _ten_question_config(marks={"correct": 1, "wrong": -0.5}, totals={"grace": {"mode": "to_pass", "marks": 1}})
    config["pass"] = {"percent": 40}  # pass mark 4 of 10
    # 5 right 5 wrong = 2.5: shortfall 1.5 > 1 grace, stays failed.
    # 6 right 4 wrong = 4: passes without grace.
    # 4 right, 1 wrong, 5 blank = 3.5: shortfall 0.5 <= 1, lifted to 4.
    rows = _rows_with_correct(columns, [5, 6])
    rows.append({column: ("A" if index < 4 else ("B" if index == 4 else "")) for index, column in enumerate(columns)})
    result = evaluate(sheets_from(rows), config, mcq(*columns))
    failed, passed, lifted = result["students"]
    assert (failed["total"], failed["pass"], failed["grace"]) == (2.5, False, 0)
    assert (passed["total"], passed["pass"], passed["grace"]) == (4, True, 0)
    assert (lifted["raw"], lifted["total"], lifted["grace"], lifted["pass"]) == (3.5, 4, 0.5, True)
    assert result["summary"]["pass"] == {"enabled": True, "percent": 40.0, "count": 2, "failCount": 1,
                                         "rate": pytest.approx(66.6667)}


def test_grading_bands_and_negative_percent():
    config, columns = _ten_question_config(
        marks={"correct": 1, "wrong": -1},
        grading={"bands": [{"min": 90, "grade": "A+"}, {"min": 75, "grade": "A"}, {"min": 0, "grade": "C"}]},
    )
    result = evaluate(sheets_from(_rows_with_correct(columns, [10, 9, 8, 2])), config, mcq(*columns))
    # percents: 100, 80, 60, -60 (2 right, 8 wrong)
    assert [student["percent"] for student in result["students"]] == [100.0, 80.0, 60.0, -60.0]
    assert [student["grade"] for student in result["students"]] == ["A+", "A", "C", "C"]
    assert result["grades"]["counts"] == {"A+": 1, "A": 1, "C": 2}
    assert result["grades"]["shares"]["C"] == 0.5


def test_grade_boundary_is_inclusive_and_gap_is_ungraded():
    config, columns = _ten_question_config(grading={"bands": [{"min": 90, "grade": "A"}, {"min": 50, "grade": "B"}]})
    result = evaluate(sheets_from(_rows_with_correct(columns, [9, 5, 4])), config, mcq(*columns))
    assert [student["grade"] for student in result["students"]] == ["A", "B", None]
    assert result["grades"]["ungraded"] == 1


def test_pass_requires_section_minimums():
    config = {
        "sets": {"A": {"answers": {f"Q{index}": "A" for index in range(1, 5)}}},
        "sections": [{"name": "P", "questions": ["Q1", "Q2"]}, {"name": "M", "questions": ["Q3", "Q4"]}],
        "pass": {"percent": 50, "sectionMin": {"M": 50}},
    }
    rows = [
        {"Q1": "A", "Q2": "A", "Q3": "B", "Q4": "B"},  # 50% overall but M = 0% -> fail
        {"Q1": "A", "Q2": "B", "Q3": "A", "Q4": "B"},  # 50% overall and M = 50% -> pass
    ]
    result = evaluate(sheets_from(rows), config, mcq("Q1", "Q2", "Q3", "Q4"))
    first, second = result["students"]
    assert first["pass"] is False and first["sections"]["M"]["pass"] is False
    assert second["pass"] is True and second["sections"]["M"]["pass"] is True


def test_no_pass_rule_means_pass_is_none():
    config, columns = _ten_question_config()
    result = evaluate(sheets_from(_rows_with_correct(columns, [5])), config, mcq(*columns))
    assert result["students"][0]["pass"] is None
    assert result["summary"]["pass"]["enabled"] is False


# ---------------------------------------------------------------------------
# Ranking and percentiles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "method, expected",
    [
        ("standard", [1, 2, 2, 4]),
        ("dense", [1, 2, 2, 3]),
        ("ordinal", [1, 2, 3, 4]),
        ("modified", [1, 3, 3, 4]),
        ("fractional", [1, 2.5, 2.5, 4]),
    ],
)
def test_rank_methods(method, expected):
    config, columns = _ten_question_config(ranking={"method": method})
    result = evaluate(sheets_from(_rows_with_correct(columns, [10, 8, 8, 6])), config, mcq(*columns))
    assert [student["rank"] for student in result["students"]] == expected


def test_assign_ranks_helper_on_unsorted_input():
    keys = [(-8,), (-10,), (-8,), (-6,), (-8,)]
    assert assign_ranks(keys, "standard") == [2, 1, 2, 5, 2]
    assert assign_ranks(keys, "dense") == [2, 1, 2, 3, 2]
    assert assign_ranks(keys, "modified") == [4, 1, 4, 5, 4]
    assert assign_ranks(keys, "fractional") == [3, 1, 3, 5, 3]
    assert assign_ranks(keys, "ordinal") == [2, 1, 3, 5, 4]
    assert assign_ranks([], "standard") == []


def test_tie_break_chain_runs_before_the_rank_method():
    config = {
        "sets": {"A": {"answers": {f"Q{index}": "A" for index in range(1, 5)}}},
        "marks": {"correct": 2, "wrong": -1},
        "sections": [{"name": "Math", "questions": ["Q1", "Q2"]}, {"name": "Sci", "questions": ["Q3", "Q4"]}],
        "ranking": {"method": "standard", "tieBreak": ["section:Math", "fewerWrong", "id"]},
    }
    rows = [
        {"Q1": "A", "Q2": "", "Q3": "A", "Q4": ""},  # 4 total, Math 2, 0 wrong
        {"Q1": "A", "Q2": "A", "Q3": "", "Q4": ""},  # 4 total, Math 4 -> first
        {"Q1": "A", "Q2": "B", "Q3": "A", "Q4": "A"},  # 5 total, best overall
        {"Q1": "A", "Q2": "", "Q3": "A", "Q4": ""},  # same as row 0 -> broken by id (s0 < s3)
    ]
    result = evaluate(sheets_from(rows), config, mcq("Q1", "Q2", "Q3", "Q4"))
    assert [student["rank"] for student in result["students"]] == [3, 2, 1, 4]
    config["ranking"]["tieBreak"] = ["section:Math"]
    result = evaluate(sheets_from(rows), config, mcq("Q1", "Q2", "Q3", "Q4"))
    assert [student["rank"] for student in result["students"]] == [3, 2, 1, 3]


def test_lower_wrong_to_correct_tie_break():
    config = {
        "sets": {"A": {"answers": {f"Q{index}": "A" for index in range(1, 7)}}},
        "marks": {"correct": 2, "wrong": -1},
        "ranking": {"tieBreak": ["lowerWrongToCorrect"]},
    }
    rows = [
        {"Q1": "A", "Q2": "A", "Q3": "A", "Q4": "B", "Q5": "B", "Q6": ""},  # 6 - 2 = 4, ratio 2/3
        {"Q1": "A", "Q2": "A", "Q3": "", "Q4": "", "Q5": "", "Q6": ""},  # 4, ratio 0
    ]
    result = evaluate(sheets_from(rows), config, mcq(*[f"Q{index}" for index in range(1, 7)]))
    assert [student["rank"] for student in result["students"]] == [2, 1]


def test_group_ranks():
    config, columns = _ten_question_config(ranking={"groupBy": "Class"})
    rows = _rows_with_correct(columns, [9, 7, 8, 6])
    for row, group in zip(rows, ["X", "Y", "X", "Y"]):
        row["Class"] = group
    result = evaluate(sheets_from(rows), config, mcq(*columns))
    assert [student["rank"] for student in result["students"]] == [1, 3, 2, 4]
    assert [student["groupRank"] for student in result["students"]] == [1, 1, 2, 2]
    assert [student["group"] for student in result["students"]] == ["X", "Y", "X", "Y"]


def test_percentiles_nta_and_midrank_and_z_t_scores():
    config, columns = _ten_question_config()
    rows = _rows_with_correct(columns, [10, 8, 8, 6])
    nta = evaluate(sheets_from(rows), config, mcq(*columns))
    # NTA: 100 * count(score <= X) / N -> 100, 75, 75, 25
    assert [student["percentile"] for student in nta["students"]] == [100, 75, 75, 25]
    config["percentile"] = "midrank"
    mid = evaluate(sheets_from(rows), config, mcq(*columns))
    # mid-rank: 100 * (below + equal / 2) / N -> (3 + .5)/4, (1 + 1)/4, (0 + .5)/4
    assert [student["percentile"] for student in mid["students"]] == [87.5, 50, 50, 12.5]
    # mean 8, population SD sqrt((4 + 0 + 0 + 4) / 4) = sqrt(2)
    assert nta["students"][0]["z"] == pytest.approx(2 / math.sqrt(2), abs=1e-4)
    assert nta["students"][0]["t"] == pytest.approx(50 + 10 * 2 / math.sqrt(2), abs=1e-4)
    assert nta["students"][1]["z"] == 0


def test_ranked_students_orders_unranked_last():
    rows = [{"Set": "?", "Q1": "A", "Q2": "B"}, {"Set": "A", "Q1": "A", "Q2": ""}, {"Set": "A", "Q1": "A", "Q2": "B"}]
    result = evaluate(sheets_from(rows), _set_config(), mcq("Q1", "Q2"))
    assert [student["id"] for student in ranked_students(result)] == ["s2.jpg", "s1.jpg", "s0.jpg"]


# ---------------------------------------------------------------------------
# Item statistics (hand-computed 5-student example)
# ---------------------------------------------------------------------------

#        Q1 Q2 Q3  total
#   S1    1  1  1    3
#   S2    1  1  0    2
#   S3    1  0  1    2
#   S4    0  1  0    1
#   S5    0  0  0    0
PATTERN = [(1, 1, 1), (1, 1, 0), (1, 0, 1), (0, 1, 0), (0, 0, 0)]


def _pattern_result():
    rows = [{f"Q{q + 1}": ("A" if right else "B") for q, right in enumerate(pattern)} for pattern in PATTERN]
    config = {"sets": {"A": {"answers": {"Q1": "A", "Q2": "A", "Q3": "A"}}}}
    return evaluate(sheets_from(rows), config, mcq("Q1", "Q2", "Q3"))


def test_item_difficulty_discrimination_and_corrected_point_biserial():
    result = _pattern_result()
    items = {item["question"]: item for item in result["items"]}
    # p = proportion correct
    assert [items[q]["p"] for q in ("Q1", "Q2", "Q3")] == [0.6, 0.6, 0.4]
    # N = 5 -> 27% group size floor(1.35 + .5) = 1: upper = S1 (all right), lower = S5 (all wrong)
    assert [items[q]["D"] for q in ("Q1", "Q2", "Q3")] == [1.0, 1.0, 1.0]
    # Q1: x = [1,1,1,0,0], rest = total - x = [2,1,1,1,0]; cov 1.0, Sxx 1.2, Syy 2 -> r = 1/sqrt(2.4)
    assert items["Q1"]["pbis"] == pytest.approx(1 / math.sqrt(2.4), abs=1e-4)
    # Q3: x = [1,0,1,0,0], rest = [2,2,1,1,0]; cov 0.6, Sxx 1.2, Syy 2.8 -> r = 0.6/sqrt(3.36)
    assert items["Q3"]["pbis"] == pytest.approx(0.6 / math.sqrt(3.36), abs=1e-4)
    assert items["Q1"]["options"]["A"] == 0.6 and items["Q1"]["options"]["B"] == 0.4
    assert items["Q1"]["flags"] == []  # fewer than 10 students: no statistical flags


def test_reliability_kr20_alpha_sem():
    summary = _pattern_result()["summary"]
    # totals [3,2,2,1,0]: mean 1.6, population variance 5.2/5 = 1.04
    assert summary["stats"]["variance"] == pytest.approx(1.04)
    # KR-20 = 3/2 * (1 - (0.24 + 0.24 + 0.24) / 1.04) = 0.461538; alpha equals KR-20 for 0/1 items
    assert summary["reliability"]["kr20"] == pytest.approx(0.461538, abs=1e-4)
    assert summary["reliability"]["alpha"] == pytest.approx(0.461538, abs=1e-4)
    # SEM = sqrt(1.04) * sqrt(1 - 0.461538) = sqrt(0.56)
    assert summary["reliability"]["sem"] == pytest.approx(math.sqrt(0.56), abs=1e-3)
    assert summary["reliability"]["items"] == 3


def test_alpha_uses_marks_with_partial_and_negative_marking():
    # Two items marked +2/-1; totals: [4, 1, 1, -2]; alpha = 2 * (1 - (2.25 + 2.25) / 4.5) = 0
    config = {"sets": {"A": {"answers": {"Q1": "A", "Q2": "A"}}}, "marks": {"correct": 2, "wrong": -1}}
    rows = [{"Q1": "A", "Q2": "A"}, {"Q1": "A", "Q2": "B"}, {"Q1": "B", "Q2": "A"}, {"Q1": "B", "Q2": "B"}]
    summary = evaluate(sheets_from(rows), config, mcq("Q1", "Q2"))["summary"]
    assert summary["reliability"]["alpha"] == pytest.approx(0.0, abs=1e-9)


def test_group_size_and_fractional_ties_at_the_cut():
    assert [group_size(n) for n in (0, 1, 2, 3, 10, 50, 100)] == [0, 0, 1, 1, 3, 14, 27]
    totals = np.array([5, 4, 4, 4, 3, 2, 1, 1, 1, 0], dtype=float)
    upper = group_weights(totals, 3, upper=True)
    lower = group_weights(totals, 3, upper=False)
    # upper: 5 is in; three students tied on 4 share the 2 remaining places
    assert upper.tolist() == pytest.approx([1, 2 / 3, 2 / 3, 2 / 3, 0, 0, 0, 0, 0, 0])
    assert lower.tolist() == pytest.approx([0, 0, 0, 0, 0, 0, 2 / 3, 2 / 3, 2 / 3, 1])
    assert upper.sum() == pytest.approx(3) and lower.sum() == pytest.approx(3)


def test_discrimination_with_ties_at_the_cut():
    # 10 students; Q1 right for the four students with totals 5,4,4,4 except one of the 4s.
    columns = [f"Q{index}" for index in range(1, 6)]
    counts = [5, 4, 4, 4, 3, 2, 1, 1, 1, 0]
    rows = _rows_with_correct(columns, counts)
    rows[3]["Q1"] = "B"  # one of the tied 4s gets Q1 wrong (total becomes 3) -> recompute below
    config = {"sets": {"A": {"answers": {column: "A" for column in columns}}}}
    result = evaluate(sheets_from(rows), config, mcq(*columns))
    totals = [student["total"] for student in result["students"]]
    assert totals == [5, 4, 4, 3, 3, 2, 1, 1, 1, 0]
    item = result["items"][0]
    # upper 3: totals 5, 4, 4 (no tie at cut) -> Q1 right for all three -> 1.0
    # lower 3: totals 0, then three 1s share 2 places; Q1 right only for count >= 1 students -> 2/3 * 3 / 3
    lower_expected = (0 + 3 * (2 / 3) * 1) / 3
    assert item["pUpper"] == 1.0
    assert item["pLower"] == pytest.approx(lower_expected, abs=1e-4)
    assert item["D"] == pytest.approx(1 - lower_expected, abs=1e-4)


def test_item_flags_on_a_realistic_group():
    rng = np.random.default_rng(3)
    rows = []
    for rank in range(40):  # rank 0 = strongest student
        strong = rank < 20
        row = {
            "Q1": "A",  # everyone right -> too easy
            "Q2": "B" if strong else "C",  # strong students pick B, key says C -> miskey + negative D
            "Q3": "A" if strong else str(rng.choice(["B", "C"])),  # discriminates well; D never chosen
            "Q4": "A" if rank % 7 == 0 else "B",  # key A, few right -> too hard
        }
        for extra in range(5, 11):  # filler items that track ability so the 27% groups separate
            row[f"Q{extra}"] = "A" if rank < 40 - 3 * (extra - 2) else "B"
        rows.append(row)
    columns = [f"Q{index}" for index in range(1, 11)]
    answers = {column: "A" for column in columns}
    answers["Q2"] = "C"
    config = {"sets": {"A": {"answers": answers}}}
    items = {item["question"]: item for item in evaluate(sheets_from(rows), config, mcq(*columns))["items"]}
    assert "too_easy" in items["Q1"]["flags"]
    assert {"possible_miskey", "negative_discrimination"} <= set(items["Q2"]["flags"])
    assert items["Q2"]["miskeyOptions"] == ["B"]
    assert items["Q2"]["distractors"]["B"] > 0 > items["Q2"]["keyPbis"]
    assert "nonfunctional_distractor" in items["Q3"]["flags"] and "D" in items["Q3"]["nonfunctional"]
    assert items["Q3"]["D"] > 0.2
    assert "too_hard" in items["Q4"]["flags"]


def test_partial_credit_difficulty_uses_mean_credit():
    config = {"sets": {"A": {"answers": {"Q1": "ABCD"}}},
              "sections": [{"name": "S", "questions": ["Q1"], "marks": {"correct": 4, "wrong": -2},
                            "partial": "jee_advanced"}]}
    rows = [{"Q1": "ABCD"}, {"Q1": "AB"}, {"Q1": ""}, {"Q1": "A"}]
    item = evaluate(sheets_from(rows), config, mcq("Q1"))["items"][0]
    # credits: 1, 0.5, 0, 0.25 -> p = 0.4375
    assert item["p"] == pytest.approx(0.4375)
    assert item["selected"] == {"A": 0.75, "B": 0.5, "C": 0.25, "D": 0.25}


def test_numeric_item_distribution():
    config = {"sets": {"A": {"answers": {"N1": "12"}}}}
    rows = [{"N1": "12"}, {"N1": "012"}, {"N1": "13"}, {"N1": "1?"}, {"N1": ""}]
    item = evaluate(sheets_from(rows), config, numeric("N1"))["items"][0]
    assert item["p"] == 0.4
    assert item["blank"] == 0.2 and item["invalid"] == 0.2
    assert item["values"][0] == [12, 0.4]


# ---------------------------------------------------------------------------
# Test statistics helpers
# ---------------------------------------------------------------------------


def test_describe_statistics():
    stats = describe([2, 4, 4, 4, 5, 5, 7, 9])
    assert stats["mean"] == 5 and stats["median"] == 4.5
    assert stats["sd"] == 2  # population SD of the classic example
    assert stats["sdSample"] == pytest.approx(2.1381, abs=1e-4)
    assert stats["variance"] == 4
    assert stats["modes"] == [4] and stats["modeCount"] == 3
    assert stats["q1"] == 4 and stats["q3"] == 5.5 and stats["iqr"] == 1.5
    assert stats["range"] == 7
    assert stats["skewness"] == pytest.approx(0.65625, abs=1e-4)  # m3 / sd^3 = 5.25 / 8
    assert stats["kurtosis"] == pytest.approx(-0.21875, abs=1e-4)  # m4 / var^2 - 3 = 44.5 / 16 - 3
    low, high = stats["ci95"]
    half = 2.365 * 2.1381 / math.sqrt(8)  # t(0.975, 7)
    assert low == pytest.approx(5 - half, abs=1e-3) and high == pytest.approx(5 + half, abs=1e-3)


def test_describe_edge_cases():
    assert describe([])["n"] == 0 and describe([])["mean"] is None
    single = describe([7])
    assert single["sd"] == 0 and single["sdSample"] is None and single["ci95"] is None
    assert single["skewness"] is None and single["modes"] == [7]
    assert describe([1, 2, 3])["modes"] == []  # no repeated value: no mode


def test_histogram_and_percent_bands():
    small = histogram([1, 2, 2, 3])
    assert small["counts"] == [1, 2, 1] and small["edges"] == [0.5, 1.5, 2.5, 3.5]
    wide = histogram(list(range(0, 201)))
    assert sum(wide["counts"]) == 201 and 8 <= len(wide["counts"]) <= 30
    assert histogram([5, 5])["counts"] == [2]
    assert histogram([]) == {"edges": [], "counts": []}
    bands = percent_bands([0, 9.99, 10, 55, 100, 120, -5])
    assert [band["count"] for band in bands] == [3, 1, 0, 0, 0, 1, 0, 0, 0, 2]


# ---------------------------------------------------------------------------
# Robustness
# ---------------------------------------------------------------------------


def test_identical_scores_are_safe():
    config, columns = _ten_question_config()
    result = evaluate(sheets_from(_rows_with_correct(columns, [6] * 12)), config, mcq(*columns))
    summary = result["summary"]
    assert summary["stats"]["sd"] == 0
    assert summary["reliability"]["alpha"] is None and summary["reliability"]["kr20"] is None
    assert summary["reliability"]["sem"] is None
    assert all(student["z"] == 0 and student["t"] == 50 for student in result["students"])
    assert all(student["rank"] == 1 and student["percentile"] == 100 for student in result["students"])
    assert all(item["D"] == 0 and item["pbis"] is None for item in result["items"])
    no_nan_json(result)


def test_empty_input():
    config, columns = _ten_question_config()
    result = evaluate([], config, mcq(*columns))
    assert result["students"] == []
    assert result["summary"]["counts"]["evaluated"] == 0
    assert result["summary"]["stats"]["n"] == 0 and result["summary"]["histogram"]["counts"] == []
    assert len(result["items"]) == 10 and result["items"][0]["p"] is None
    no_nan_json(result)


def test_no_questions_and_no_config():
    result = evaluate([sheet({"X": "1"})], None, [])
    assert result["students"][0]["total"] == 0 and result["students"][0]["max"] == 0
    no_nan_json(result)


def test_error_sheets_excluded_or_absent():
    config, columns = _ten_question_config()
    rows = [sheet({column: "A" for column in columns}, 0), sheet({}, 1, status="error"),
            sheet({column: "A" for column in columns}, 2, status="review")]
    excluded = evaluate(rows, config, mcq(*columns))
    assert len(excluded["students"]) == 2
    assert excluded["summary"]["excluded"] == [{"id": "s1.jpg", "file": "s1.jpg", "reason": "unreadable sheet (OMR error)"}]
    assert "review" in excluded["students"][1]["flags"] and excluded["students"][1]["rank"] == 1
    config["errorSheets"] = "absent"
    absent = evaluate(rows, config, mcq(*columns))
    assert len(absent["students"]) == 3
    student = absent["students"][1]
    assert student["flags"] == ["absent"] and student["total"] == 0 and student["rank"] is None
    assert student["questions"] == {}
    assert absent["summary"]["counts"]["absent"] == 1 and absent["summary"]["counts"]["evaluated"] == 2
    assert absent["summary"]["stats"]["n"] == 2


def test_student_record_shape_and_verdict_counts():
    config = {"sets": {"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C"}}}, "studentColumns": ["Roll", "Name"]}
    result = evaluate([sheet({"Q1": "A", "Q2": "", "Q3": "AB", "Roll": "7", "Name": None})], config, mcq("Q1", "Q2", "Q3"))
    student = result["students"][0]
    assert set(student) >= {"id", "file", "values", "set", "status", "total", "max", "percent", "rank", "groupRank",
                            "percentile", "z", "t", "grade", "pass", "sections", "questions", "flags"}
    assert student["values"] == {"Roll": "7", "Name": ""}
    assert student["questions"]["Q1"] == {"r": "A", "k": "A", "v": "correct", "m": 1}
    assert verdict_counts(student) == {"correct": 1, "wrong": 0, "blank": 1, "multi": 1, "partial": 0,
                                       "invalid": 0, "bonus": 0, "ignored": 0}
    assert set(VERDICTS) >= {record["v"] for record in student["questions"].values()}


def test_evaluate_is_deterministic_and_json_serialisable():
    rng = np.random.default_rng(11)
    columns = [f"Q{index}" for index in range(1, 21)]
    rows = [{column: rng.choice(["A", "B", "C", "D", "", "AB"]) for column in columns} for _ in range(60)]
    config = {"sets": {"A": {"answers": {column: "A" for column in columns}}},
              "marks": {"correct": 4, "wrong": -1}, "grading": {"bands": [{"min": 50, "grade": "P"}]}}
    first = no_nan_json(evaluate(sheets_from(rows), config, mcq(*columns)))
    second = no_nan_json(evaluate(sheets_from(rows), config, mcq(*columns)))
    assert first == second


def test_set_column_missing_warns():
    result = evaluate([sheet({"Q1": "A", "Q2": "B"})], _set_config(default="A"), mcq("Q1", "Q2"))
    assert any("was not found on any sheet" in message for message in result["warnings"])
