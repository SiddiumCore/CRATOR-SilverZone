"""Regressions found by end-to-end QA of the Evaluate module."""

from __future__ import annotations

from src.scoring.config import default_config, normalize_config
from src.scoring.engine import evaluate

QUESTIONS = [{"column": f"Q{i}", "field": "q", "kind": "mcq", "options": ["A", "B", "C", "D"], "multi": False} for i in range(1, 5)]


def _config(**changes):
    raw = {
        "questions": [q["column"] for q in QUESTIONS],
        "sets": {"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D"}}},
        "marks": {"correct": 1, "wrong": 0, "blank": 0, "multi": "wrong"},
    }
    raw.update(changes)
    return normalize_config(raw, QUESTIONS)


def _sheet(i, answers, set_value=""):
    values = {f"Q{n + 1}": value for n, value in enumerate(answers)}
    values["Set"] = set_value
    return {"file": f"s{i}.jpg", "status": "ok", "values": values}


def test_sections_follow_the_default_marks_after_saving():
    first = _config(sections=[{"name": "One", "questions": ["Q1", "Q2"], "marks": None}, {"name": "Two", "questions": ["Q3", "Q4"], "marks": {"correct": 2, "wrong": -1}}])
    assert first["sections"][0]["ownMarks"] is False and first["sections"][1]["ownMarks"] is True
    # The saved config is re-normalized with new default marks: section One follows, Two keeps its own.
    saved = dict(first, marks={"correct": 4, "wrong": -1, "blank": 0, "multi": "wrong"})
    second = normalize_config(saved, QUESTIONS)
    assert second["sections"][0]["marks"]["correct"] == 4.0
    assert second["sections"][1]["marks"]["correct"] == 2.0
    assert normalize_config(second, QUESTIONS) == second


def test_override_without_marks_is_stored_as_none():
    config = _config(overrides={"Q1": {"bonus": "all"}, "Q2": {"drop": True}, "Q3": {"weight": 2}})
    assert all(entry["marks"] is None for entry in config["overrides"].values())


def test_partial_scheme_does_not_change_single_correct_questions():
    config = _config(marks={"correct": 4, "wrong": -1, "blank": 0, "multi": "wrong"}, sections=[{"name": "All", "questions": ["Q1", "Q2", "Q3", "Q4"], "partial": "per_option"}])
    result = evaluate([_sheet(1, ["B", "BC", "C", ""])], config, QUESTIONS)
    questions = result["students"][0]["questions"]
    assert (questions["Q1"]["v"], questions["Q1"]["m"]) == ("wrong", -1)
    assert (questions["Q2"]["v"], questions["Q2"]["m"]) == ("multi", -1)
    assert (questions["Q3"]["v"], questions["Q3"]["m"]) == ("correct", 4)


def test_set_without_a_key_is_not_scored_as_zero_out_of_zero():
    config = _config(setColumn="Set", sets={"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D"}}, "B": {"answers": {}}}, **{"pass": {"percent": 40}})
    sheets = [_sheet(1, ["A", "B", "C", "D"], "A"), _sheet(2, ["A", "B", "C", "D"], "B")]
    result = evaluate(sheets, config, QUESTIONS)
    by_file = {student["file"]: student for student in result["students"]}
    assert by_file["s1.jpg"]["rank"] == 1 and by_file["s1.jpg"]["pass"] is True
    unkeyed = by_file["s2.jpg"]
    assert "unknown_set" in unkeyed["flags"] and unkeyed["rank"] is None and unkeyed["pass"] is not True
    assert result["summary"]["stats"]["n"] == 1
    assert any("set B" in warning and "no answer key" in warning for warning in result["warnings"])


def test_option_numbers_in_keys_become_letters():
    from src.scoring.config import parse_answer

    question = QUESTIONS[0]
    assert parse_answer("2", question).display == "B"
    assert parse_answer(3.0, question).display == "C"
    assert parse_answer("1+3", question).display in ("AC", "A+C")
    assert parse_answer("A", question).display == "A"
    numeric_options = {"column": "Q9", "field": "q", "kind": "mcq", "options": ["1", "2", "3"], "multi": False}
    assert parse_answer("2", numeric_options).display == "2"


def test_default_config_keeps_sections_inheriting():
    meta = {"name": "T", "fields": [], "zones": [], "columns": [q["column"] for q in QUESTIONS]}
    config = default_config(meta)
    assert config["sections"] == []
