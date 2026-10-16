"""Regressions found by end-to-end QA of the Evaluate module."""

from __future__ import annotations

import pytest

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


# ---------------------------------------------------------------------------
# Calculation audit (oracle comparison, tests/test_scoring_oracle.py): each
# test below failed before its fix.
# ---------------------------------------------------------------------------

MULTI = [{"column": f"Q{i}", "field": "q", "kind": "mcq", "options": ["A", "B", "C", "D"], "multi": True} for i in range(1, 5)]


def test_total_adds_unrounded_section_marks_so_equal_totals_tie_and_pass():
    """Three sections worth 1/3 each are a total of exactly 1, not 0.999999.

    Each section used to be rounded to 6 decimals before the sections were
    added: the total became 0.999999, so the student was ranked below a
    classmate with 1, got a lower percentile and failed a pass mark of exactly
    1 (25% of 4), while every file showed both totals as 1.
    """
    raw = {
        "questions": ["Q1", "Q2", "Q3", "Q4"],
        "sets": {"A": {"answers": {"Q1": "ABC", "Q2": "ABC", "Q3": "ABC", "Q4": "A"}}},
        "sections": [{"name": f"S{i}", "questions": [f"Q{i}"], "marks": {"correct": 1}, "partial": "proportional"}
                     for i in (1, 2, 3)],
        "pass": {"percent": 25},
    }
    result = evaluate([_sheet(1, ["A", "B", "C", ""]), _sheet(2, ["", "", "", "A"])], normalize_config(raw, MULTI), MULTI)
    thirds, one_right = result["students"]
    assert [body["marks"] for body in thirds["sections"].values()] == [0.3333, 0.3333, 0.3333, 0]
    for student in (thirds, one_right):
        assert (student["total"], student["rank"], student["percentile"], student["pass"]) == (1, 1, 100.0, True)
    assert result["summary"]["stats"]["modes"] == [1.0]


def test_student_lifted_to_the_pass_mark_by_grace_passes():
    """30.03% of 0.375 marks is a pass mark of 0.1126125. Grace "to pass" lifted
    the student to 0.112612 (the totals' 6 decimals) and then compared that with
    the unrounded pass mark: flagged "Grace marks" but reported as failed."""
    config = _config(questions=["Q1", "Q2", "Q3"], sets={"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C"}}},
                     marks={"correct": 0.125, "wrong": 0, "blank": 0, "multi": "wrong"},
                     totals={"grace": {"mode": "to_pass", "marks": 1}}, **{"pass": {"percent": 30.03}})
    student = evaluate([_sheet(1, ["D", "", ""])], config, QUESTIONS)["students"][0]
    assert student["pass"] is True and "grace" in student["flags"]
    assert student["percent"] == 30.03


def test_percents_use_unrounded_marks():
    """2/3 of a 2-mark question is 33.3333%: it used to be worked out from the
    rounded 0.666667 marks and came out as 33.3334%."""
    raw = {"questions": ["Q1"], "sets": {"A": {"answers": {"Q1": "ABC"}}},
           "sections": [{"name": "S", "questions": ["Q1"], "marks": {"correct": 2}, "partial": "proportional"}]}
    student = evaluate([_sheet(1, ["A"])], normalize_config(raw, MULTI), MULTI)["students"][0]
    assert student["total"] == 0.6667
    assert student["percent"] == 33.3333 and student["sections"]["S"]["percent"] == 33.3333


def test_histogram_counts_each_total_in_the_bar_its_published_edges_say():
    """Edges 0.65, 0.70, ... 1.05: the floating-point edge 0.65 + 7 x 0.05 is
    1.0000000000000002, which counted a total of exactly 1 in the 0.95-1 bar."""
    from src.scoring.engine import histogram

    chart = histogram([0.666667, 1.0])
    assert chart["edges"][7] == 1.0 and chart["edges"][6] == 0.95
    assert chart["counts"][6] == 0 and chart["counts"][7] == 1


def test_sem_uses_the_unrounded_reliability():
    """Totals 0, 5 and 6 on six 1-mark items: alpha = 30/31 and the population
    variance of the totals is 62/9, so SEM = sqrt(62/9 x 1/31) = sqrt(2/9) =
    0.4714. It used to be worked out from alpha rounded to 0.9677 (0.4717)."""
    six = [{"column": f"Q{i}", "field": "q", "kind": "mcq", "options": ["A", "B"], "multi": False} for i in range(1, 7)]
    config = normalize_config({"sets": {"A": {"answers": {f"Q{i}": "A" for i in range(1, 7)}}}}, six)
    rows = ["BBBBBB", "AABAAA", "AAAAAA"]
    sheets = [{"file": f"s{n}.jpg", "status": "ok", "values": {f"Q{i + 1}": row[i] for i in range(6)}}
              for n, row in enumerate(rows)]
    reliability = evaluate(sheets, config, six)["summary"]["reliability"]
    assert reliability["alpha"] == round(30 / 31, 4)
    assert reliability["sem"] == round((2 / 9) ** 0.5, 4) == 0.4714


def test_section_minimums_alone_decide_pass_without_a_pass_percent():
    """With section minimums but no pass percent (a hand-edited config) the
    engine silently required the total to be at least 0 as well."""
    config = _config(sections=[{"name": "One", "questions": ["Q1", "Q2"]},
                               {"name": "Two", "questions": ["Q3", "Q4"], "marks": {"correct": 1, "wrong": -3}}],
                     **{"pass": {"percent": None, "sectionMin": {"One": 50}}})
    student = evaluate([_sheet(1, ["A", "B", "A", "A"])], config, QUESTIONS)["students"][0]
    assert student["total"] == -4 and student["sections"]["One"]["percent"] == 100
    assert student["pass"] is True


def test_numeric_answers_of_unscored_sheets_are_not_listed_as_common_values():
    """A value typed only on a sheet with an unknown set (left out of the
    statistics) used to be listed among the common answers with a 0% share.
    Equal shares are listed by value."""
    numeric = [{"column": "N1", "field": "n", "kind": "numeric", "options": [], "multi": False}]
    config = normalize_config({"setColumn": "Set", "sets": {"A": {"answers": {"N1": 2.5}}}}, numeric)
    sheets = [{"file": f"s{n}.jpg", "status": "ok", "values": {"N1": value, "Set": set_value}}
              for n, (value, set_value) in enumerate([("2.5", "A"), ("3", "A"), ("-1.25", "Z")])]
    item = evaluate(sheets, config, numeric)["items"][0]
    assert item["n"] == 2 and item["values"] == [[2.5, 0.5], [3, 0.5]]


@pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")
def test_excel_shows_fractional_ranks_and_halves_inside_whole_totals(tmp_path):
    """Fractional ranks were written with the "0" format (1.5 showed as 2), and
    section marks used "0" whenever every total was whole (1.5 + 0.5 = 2
    showed as 2 and 1)."""
    from openpyxl import load_workbook

    from src.scoring.excel_results import write_results_xlsx

    config = _config(sections=[{"name": "One", "questions": ["Q1"], "marks": {"correct": 1.5}},
                               {"name": "Two", "questions": ["Q2"], "marks": {"correct": 0.5}}],
                     questions=["Q1", "Q2"], ranking={"method": "fractional"})
    result = evaluate([_sheet(1, ["A", "B"]), _sheet(2, ["A", "B"])], config, QUESTIONS)
    assert [student["rank"] for student in result["students"]] == [1.5, 1.5]
    path = write_results_xlsx(tmp_path / "results.xlsx", result)
    sheet = load_workbook(path)["Results"]
    titles = [cell.value for cell in sheet[2]]
    rank = sheet.cell(3, 1)
    assert rank.value == 1.5 and rank.number_format == "General"
    marks = [sheet.cell(3, col + 1) for col, title in enumerate(titles) if title == "Marks"]
    assert [cell.value for cell in marks] == [1.5, 0.5]
    assert all(cell.number_format == "0.00" for cell in marks)
    assert sheet.cell(3, titles.index("Total") + 1).number_format == "0.00"


def _pdf_text(path):
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(path))
    try:
        return "\n".join(document[i].get_textpage().get_text_range().replace("\r\n", "\n") for i in range(len(document)))
    finally:
        document.close()


def test_report_card_score_is_never_cut_short(tmp_path):
    """With five tiles (grades on) "15.50 / 30.50" did not fit at 14 pt and was
    truncated to "15.50 / 3..." on the report card."""
    from src.scoring.report_pdf import write_student_reports_pdf

    config = _config(questions=["Q1", "Q2", "Q3"], sets={"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C"}}},
                     overrides={"Q1": {"marks": {"correct": 15}}, "Q2": {"marks": {"correct": 15}},
                                "Q3": {"marks": {"correct": 0.5}}},
                     grading={"bands": [{"min": 50, "grade": "B"}, {"min": 0, "grade": "C"}]})
    result = evaluate([_sheet(1, ["A", "D", "C"])], config, QUESTIONS)
    assert (result["students"][0]["total"], result["students"][0]["max"]) == (15.5, 30.5)
    text = _pdf_text(write_student_reports_pdf(tmp_path / "cards.pdf", result))
    assert "SCORE\n15.50 / 30.50\n" in text


def test_analysis_cover_highest_percent_is_of_the_students_own_maximum(tmp_path):
    """Set B has no key for Q4, so its maximum is 3 and its best student scored
    3 of 3 (100%); the cover worked the percent out from the reference set's
    maximum of 4 and showed 75.0%."""
    from src.scoring.report_pdf import write_analysis_pdf

    config = _config(setColumn="Set", sets={"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D"}},
                                            "B": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C"}}})
    result = evaluate([_sheet(1, ["A", "B", "C", ""], "B"), _sheet(2, ["A", "B", "", ""], "A")], config, QUESTIONS)
    assert result["summary"]["maxBySet"] == {"A": 4, "B": 3}
    text = _pdf_text(write_analysis_pdf(tmp_path / "analysis.pdf", result))
    assert "HIGHEST\n3\n100.0%\n" in text and "LOWEST\n2\n50.0%\n" in text


_SAME_RESULT_SCRIPT = """
import json, sys
from src.scoring.engine import evaluate
meta = [{"column": "N1", "kind": "numeric", "options": [], "multi": False},
        {"column": "Q1", "kind": "mcq", "options": ["A", "B", "C", "D"], "multi": False}]
answers = ["2.5", "3", "-1.25", "7", "0.5", "12", "4.75", "9", "", "?", "abc", "1*"]
sheets = [{"file": f"s{n}.jpg", "status": "ok", "values": {"N1": value, "Q1": "ABCD"[n % 4]}}
          for n, value in enumerate(answers * 2)]
result = evaluate(sheets, {"sets": {"A": {"answers": {"N1": 2.5, "Q1": "C"}}}}, meta)
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    json.dump(result, handle, sort_keys=True)
"""


def test_result_is_the_same_whatever_the_hash_seed(tmp_path):
    """Numeric answers with equal shares were listed in Python set order, which
    changes from one process to the next (hash randomisation): grading the
    same sheets twice could list them differently."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    outputs = set()
    for seed in ("1", "2", "3", "4"):
        target = tmp_path / f"result-{seed}.json"
        subprocess.run([sys.executable, "-c", _SAME_RESULT_SCRIPT, str(target)], cwd=root, check=True,
                       env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True)
        outputs.add(target.read_text(encoding="utf-8"))
    assert len(outputs) == 1


def test_an_unused_empty_set_does_not_empty_the_question_analysis():
    """FINDINGS F27: a batch keyed in sets AA and BB that still lists an empty set A first had Max 0 for every
    question, a batch maximum of 0 and no reliability; the students' marks were right all along."""
    key = {"Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D"}
    sheets = [_sheet(i, answers, "AA" if i % 2 else "BB")
              for i, answers in enumerate([list("ABCD"), list("ABCA"), list("ABAA"), list("AAAA"), list("DCBA"), list("ABDD")])]
    keyed = {"AA": {"answers": dict(key)}, "BB": {"answers": dict(key)}}

    def run(sets, **changes):
        return evaluate(sheets, _config(sets=sets, setColumn="Set", **changes), QUESTIONS)

    plain = run(keyed)
    for result in (run({"A": {"answers": {}}, **keyed}), run({"A": {"answers": {}}, **keyed}, defaultSet="A")):
        assert [item["max"] for item in result["items"]] == [item["max"] for item in plain["items"]] == [1, 1, 1, 1]
        assert result["summary"]["maxMarks"] == plain["summary"]["maxMarks"] == 4
        assert result["summary"]["reliability"] == plain["summary"]["reliability"]
        assert result["summary"]["scoredQuestions"] == 4
        assert [s["total"] for s in result["students"]] == [s["total"] for s in plain["students"]]
    # A default set with answers stays the analysis set; without a set column every sheet uses the default.
    assert run(keyed, defaultSet="BB")["summary"]["maxMarks"] == 4
    lone = evaluate(sheets, _config(sets={"A": {"answers": {}}, **keyed}), QUESTIONS)
    assert any("set A is used for every sheet" in warning for warning in lone["warnings"])