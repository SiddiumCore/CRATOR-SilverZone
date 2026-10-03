"""Excel results workbook: structure, values, formats, constant-memory mode."""

from __future__ import annotations

import pytest
from openpyxl import load_workbook

from src.scoring.engine import evaluate
from src.scoring.excel_results import write_results_xlsx

# openpyxl cannot parse Excel 2010 data-bar extensions; it only warns while reading them back.
pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")

COLUMNS = [f"Q{index}" for index in range(1, 7)]
SHEETS_NAMES = ["Results", "Responses", "Question Analysis", "Summary", "Answer Key", "Settings"]


def _result():
    meta = [{"column": column, "kind": "mcq", "options": list("ABCD"), "multi": False} for column in COLUMNS]
    config = {
        "name": "Weekly test",
        "setColumn": "Set",
        "sets": {"A": {"answers": {"Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D", "Q5": "AC", "Q6": "A"}},
                 "B": {"answers": {"Q1": "B", "Q2": "B", "Q3": "C", "Q4": "D", "Q5": "AC", "Q6": "A"}}},
        "sections": [
            {"name": "Physics", "questions": ["Q1", "Q2", "Q3"], "marks": {"correct": 4, "wrong": -1}},
            {"name": "Maths", "questions": ["Q4", "Q5", "Q6"], "marks": {"correct": 4, "wrong": -1},
             "partial": "proportional"},
        ],
        "overrides": {"Q6": {"bonus": "all"}},
        "grading": {"bands": [{"min": 80, "grade": "A"}, {"min": 0, "grade": "B"}]},
        "pass": {"percent": 40},
        "ranking": {"groupBy": "Class"},
        "studentColumns": ["Roll", "Name"],
    }
    rows = [
        {"Set": "A", "Q1": "A", "Q2": "B", "Q3": "C", "Q4": "D", "Q5": "AC", "Q6": "", "Roll": "101", "Name": "=SUM(A1)", "Class": "X"},
        {"Set": "B", "Q1": "B", "Q2": "", "Q3": "AB", "Q4": "D", "Q5": "A", "Q6": "B", "Roll": "102", "Name": "Meera", "Class": "Y"},
        {"Set": "A", "Q1": "C", "Q2": "C", "Q3": "", "Q4": "", "Q5": "", "Q6": "", "Roll": "103", "Name": "Kabir", "Class": "X"},
    ]
    sheets = [{"i": index, "file": f"s{index}.jpg", "rel": f"s{index}.jpg", "status": "ok", "issues": [], "values": row}
              for index, row in enumerate(rows)]
    return evaluate(sheets, config, meta)


@pytest.mark.parametrize("constant_memory", [False, True])
def test_workbook_structure_and_values(tmp_path, constant_memory):
    result = _result()
    path = write_results_xlsx(tmp_path / "results.xlsx", result, {"templateName": "Template X"},
                              constant_memory=constant_memory)
    assert not list(tmp_path.glob("*.tmp*"))
    workbook = load_workbook(path)
    assert workbook.sheetnames == SHEETS_NAMES

    sheet = workbook["Results"]
    groups = [cell.value for cell in sheet[1]]
    header = [cell.value for cell in sheet[2]]
    assert "Physics" in groups and "Maths" in groups
    for title in ("Rank", "Class", "Group Rank", "Roll", "Name", "File", "Set", "Correct", "Wrong", "Blank", "Marks",
                  "Total", "Max", "Percent", "Percentile", "Grade", "Result", "Flags"):
        assert title in header, title
    first = {title: sheet.cell(row=3, column=index + 1).value for index, title in enumerate(header) if title}
    top = max(result["students"], key=lambda student: student["total"])
    assert first["Rank"] == 1 and first["Total"] == top["total"] and first["Roll"] == "101"
    assert first["Name"] == "=SUM(A1)"  # stored as text, never as a formula
    assert first["Result"] == "Pass" and first["Grade"] == "A"
    assert sheet.max_row == 2 + len(result["students"])
    assert sheet.freeze_panes is not None
    assert sheet.auto_filter.ref is not None
    assert len(sheet.conditional_formatting) >= 1
    assert sheet.cell(row=3, column=header.index("Percent") + 1).number_format == "0.00"

    responses = workbook["Responses"]
    titles = [cell.value for cell in responses[2]]
    q1 = titles.index("Q1") + 1
    assert responses.cell(row=3, column=q1).value == "A"
    assert responses.cell(row=3, column=q1).fill.fgColor.rgb.endswith("DCFCE7")  # correct = green
    wrong_row = next(row for row in range(3, 6) if responses.cell(row=row, column=titles.index("Q2") + 1).value == "C")
    assert responses.cell(row=wrong_row, column=titles.index("Q2") + 1).fill.fgColor.rgb.endswith("FEE2E2")

    analysis = workbook["Question Analysis"]
    analysis_header = [cell.value for cell in analysis[1]]
    assert analysis_header[:5] == ["Question", "Section", "Key", "Max", "Difficulty (p)"]
    assert "A %" in analysis_header and "Flags" in analysis_header
    assert analysis.cell(row=2, column=1).value == "Q1"
    assert analysis.cell(row=2, column=5).value == pytest.approx(result["items"][0]["p"])

    summary_cells = {row[0].value: row[1].value for row in workbook["Summary"].iter_rows() if row[0].value}
    assert summary_cells["Mean"] == pytest.approx(result["summary"]["stats"]["mean"])
    assert summary_cells["Students evaluated"] == 3
    assert "Grade distribution" in summary_cells

    key_header = [cell.value for cell in workbook["Answer Key"][1]]
    assert key_header[:4] == ["Question", "Section", "Set A", "Set B"]
    assert workbook["Answer Key"].cell(row=2, column=4).value == "B"
    settings = {row[0].value: row[1].value for row in workbook["Settings"].iter_rows(min_row=3) if row[0].value}
    assert settings["Ranking"].startswith("standard")
    assert "bonus" in settings["Question Q6"]


def test_workbook_without_grades_or_pass(tmp_path):
    result = evaluate(
        [{"i": 0, "file": "a.jpg", "rel": "a.jpg", "status": "ok", "issues": [], "values": {"Q1": "A"}}],
        {"sets": {"A": {"answers": {"Q1": "A"}}}},
        [{"column": "Q1", "kind": "mcq", "options": list("ABCD"), "multi": False}],
    )
    workbook = load_workbook(write_results_xlsx(tmp_path / "plain.xlsx", result))
    header = [cell.value for cell in workbook["Results"][2]]
    assert "Grade" not in header and "Result" not in header
    assert workbook["Results"].cell(row=3, column=header.index("Total") + 1).value == 1


def test_empty_result_workbook(tmp_path):
    result = evaluate([], {"sets": {"A": {"answers": {"Q1": "A"}}}},
                      [{"column": "Q1", "kind": "mcq", "options": list("ABCD"), "multi": False}])
    workbook = load_workbook(write_results_xlsx(tmp_path / "empty.xlsx", result))
    assert workbook.sheetnames == SHEETS_NAMES
    assert workbook["Results"].max_row == 2
