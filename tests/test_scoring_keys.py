"""Answer-key template, importers (template/long/wide/two-column, xlsx/csv) and master sheets."""

from __future__ import annotations

import pytest
from openpyxl import Workbook, load_workbook

from src.scoring.config import normalize_config
from src.scoring.keys import KeyImportError, QuestionMatcher, import_key, key_from_sheet, key_template_xlsx


def mcq(*columns, options="ABCD"):
    return [{"column": column, "kind": "mcq", "options": list(options), "multi": False} for column in columns]


def numeric(*columns):
    return [{"column": column, "kind": "numeric", "options": [], "multi": False} for column in columns]


F_COLUMNS = [f"F{index:03d}" for index in range(1, 11)]
META = mcq(*F_COLUMNS) + numeric("N1")


def write_xlsx(path, rows, title="Sheet1"):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = title
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    return path


def write_csv(path, text):
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Template
# ---------------------------------------------------------------------------


def test_template_layout(tmp_path):
    path = key_template_xlsx(tmp_path / "key.xlsx", META, sets=["A", "B"])
    workbook = load_workbook(path)
    assert workbook.sheetnames == ["Answer Key", "How to fill"]
    sheet = workbook["Answer Key"]
    header = [cell.value for cell in sheet[1]]
    assert header == ["Question", "Options", "Answer A", "Answer B", "Marks Correct", "Marks Wrong", "Marks Blank",
                      "Section", "Bonus", "Drop"]
    assert [sheet.cell(row=index, column=1).value for index in range(2, 13)] == F_COLUMNS + ["N1"]
    assert sheet.cell(row=2, column=2).value == "A B C D"
    assert sheet.cell(row=12, column=2).value == "number"
    help_text = " ".join(str(cell.value) for row in workbook["How to fill"].iter_rows() for cell in row if cell.value)
    for syntax in ("A|C", "AC", "*", "2.5 +- 0.01", "2.45..2.55", "2|3", "Long:", "Wide:"):
        assert syntax in help_text
    assert not list(tmp_path.glob("*.tmp*"))


def test_single_set_template_has_one_answer_column(tmp_path):
    sheet = load_workbook(key_template_xlsx(tmp_path / "key.xlsx", META))["Answer Key"]
    assert [cell.value for cell in sheet[1]][2] == "Answer"


def test_filled_template_imports(tmp_path):
    path = key_template_xlsx(tmp_path / "key.xlsx", META)
    workbook = load_workbook(path)
    sheet = workbook["Answer Key"]
    answers = ["C", "a|c", "AC", "*", "B", "", "D", "A", "B", "C", "2.5 +- 0.01"]
    for row, answer in enumerate(answers, start=2):
        sheet.cell(row=row, column=3, value=answer)
    sheet.cell(row=2, column=4, value=4)  # marks correct
    sheet.cell(row=2, column=5, value=-1)  # marks wrong
    sheet.cell(row=2, column=7, value="Physics")
    sheet.cell(row=3, column=7, value="Physics")
    sheet.cell(row=4, column=8, value="attempted")
    sheet.cell(row=5, column=9, value="yes")
    workbook.save(path)
    result = import_key(path, None, META)
    assert result["layout"] == "template"
    assert result["sets"] == {"A": {"answers": {
        "F001": "C", "F002": "A|C", "F003": "AC", "F004": "*", "F005": "B", "F007": "D", "F008": "A", "F009": "B",
        "F010": "C", "N1": {"value": 2.5, "tol": 0.01}}}}
    assert result["sections"] == [{"name": "Physics", "questions": ["F001", "F002"], "marks": {"correct": 4.0, "wrong": -1.0}}]
    assert result["overrides"] == {"F003": {"bonus": "attempted"}, "F004": {"drop": True}}
    assert result["marks"] is None
    assert result["count"] == 10


def test_template_round_trip_with_config(tmp_path):
    config = normalize_config(
        {
            "questions": F_COLUMNS + ["N1"],
            "sets": {
                "A": {"answers": {"F001": "C", "F002": "A|C", "F003": "BD", "F004": "*", "N1": {"range": [1, 2]}}},
                "B": {"answers": {"F001": "D", "F002": "B", "N1": "7|8"}},
            },
            "sections": [
                {"name": "Physics", "questions": F_COLUMNS[:5], "marks": {"correct": 4, "wrong": -1}},
                {"name": "Maths", "questions": F_COLUMNS[5:] + ["N1"], "marks": {"correct": 3, "wrong": 0}},
            ],
            "overrides": {"F002": {"marks": {"correct": 8}}, "F006": {"bonus": "all"}, "F007": {"drop": True}},
        },
        META,
    )
    path = key_template_xlsx(tmp_path / "round.xlsx", META, config=config)
    result = import_key(path.read_bytes(), "round.xlsx", META)
    assert {name: body["answers"] for name, body in result["sets"].items()} == {
        name: body["answers"] for name, body in config["sets"].items()}
    assert [(section["name"], section["questions"]) for section in result["sections"]] == [
        (section["name"], section["questions"]) for section in config["sections"]]
    assert result["sections"][0]["marks"] == {"correct": 4.0, "wrong": -1.0, "blank": 0.0}
    assert result["sections"][1]["marks"] == {"correct": 3.0, "wrong": 0.0, "blank": 0.0}
    assert result["overrides"]["F002"]["marks"]["correct"] == 8
    assert result["overrides"]["F006"] == {"bonus": "all"}
    assert result["overrides"]["F007"] == {"drop": True}
    assert result["warnings"] == []


# ---------------------------------------------------------------------------
# Other layouts and file types
# ---------------------------------------------------------------------------


def test_long_format_csv(tmp_path):
    path = write_csv(tmp_path / "long.csv", "Set,Question,Answer,Section\nA,F001,C,P\nA,F002,B,P\nB,F001,A,P\nb,2,D,P\n")
    result = import_key(path, None, META)
    assert result["layout"] == "long"
    assert result["sets"] == {"A": {"answers": {"F001": "C", "F002": "B"}}, "B": {"answers": {"F001": "A", "F002": "D"}}}
    assert result["sections"][0]["questions"] == ["F001", "F002"]


def test_wide_format_xlsx_with_set_column(tmp_path):
    rows = [["Set", "Q1", "Q2", "Q3"], ["A", "C", "B", "AD"], ["B", "A", "A|B", "*"]]
    result = import_key(write_xlsx(tmp_path / "wide.xlsx", rows), None, META)
    assert result["layout"] == "wide"
    assert result["sets"] == {"A": {"answers": {"F001": "C", "F002": "B", "F003": "AD"}},
                              "B": {"answers": {"F001": "A", "F002": "A|B", "F003": "*"}}}


def test_wide_format_without_set_column_uses_template_names(tmp_path):
    rows = [["F001", "F002", "f003"], ["C", "B", "A"]]
    result = import_key(write_xlsx(tmp_path / "wide.xlsx", rows), None, META)
    assert result["sets"] == {"A": {"answers": {"F001": "C", "F002": "B", "F003": "A"}}}


def test_two_column_with_header(tmp_path):
    path = write_csv(tmp_path / "two.csv", "Q.No.,Key\n1,C\n2,b\n3,A\n")
    result = import_key(path, None, META)
    assert result["layout"] == "two-column"
    assert result["sets"]["A"]["answers"] == {"F001": "C", "F002": "B", "F003": "A"}


def test_two_column_without_header(tmp_path):
    rows = [[1, "C"], [2, "B"], ["Q3", "D"], ["question 4", "A|C"]]
    result = import_key(write_xlsx(tmp_path / "two.xlsx", rows), None, META)
    assert result["layout"] == "two-column"
    assert result["sets"]["A"]["answers"] == {"F001": "C", "F002": "B", "F003": "D", "F004": "A|C"}


def test_two_column_with_unrecognised_header(tmp_path):
    path = write_csv(tmp_path / "two.csv", "Item,Correct option\n1,C\n2,B\n")
    result = import_key(path, None, META)
    assert result["sets"]["A"]["answers"] == {"F001": "C", "F002": "B"}


def test_semicolon_csv_and_numeric_cells(tmp_path):
    path = write_csv(tmp_path / "semi.csv", "Question;Answer\nF001;C\nN1;12.50\n")
    result = import_key(path, None, META)
    assert result["sets"]["A"]["answers"] == {"F001": "C", "N1": {"value": 12.5, "tol": 0.0}}


def test_excel_numeric_cell_for_numeric_question(tmp_path):
    rows = [["Question", "Answer"], ["N1", 2.5], ["F001", "C"]]
    result = import_key(write_xlsx(tmp_path / "num.xlsx", rows), None, META)
    assert result["sets"]["A"]["answers"]["N1"] == {"value": 2.5, "tol": 0.0}


def test_per_set_answer_columns_with_bare_set_names(tmp_path):
    rows = [["Question", "A", "B"], ["F001", "C", "D"], ["F002", "A", "B"]]
    result = import_key(write_xlsx(tmp_path / "sets.xlsx", rows), None, META)
    assert result["sets"] == {"A": {"answers": {"F001": "C", "F002": "A"}}, "B": {"answers": {"F001": "D", "F002": "B"}}}


def test_answers_only_single_row(tmp_path):
    result = import_key(write_csv(tmp_path / "row.csv", "C,B,A,D\n"), None, META)
    assert result["layout"] == "answers-only"
    assert result["sets"]["A"]["answers"] == {"F001": "C", "F002": "B", "F003": "A", "F004": "D"}
    assert any("no question labels" in message for message in result["warnings"])


# ---------------------------------------------------------------------------
# Lenient matching and warnings
# ---------------------------------------------------------------------------


def test_question_matching_by_name_case_number_and_position():
    matcher = QuestionMatcher(META)
    resolved = matcher.resolve_all(["F001", "f002", "Q3", "4", "question 5", "F-006", "#7", "zz"])
    assert resolved == {"F001": "F001", "f002": "F002", "Q3": "F003", "4": "F004", "question 5": "F005",
                        "F-006": "F006", "#7": "F007", "zz": None}


def test_numbers_map_by_position_when_template_numbers_differ():
    meta = mcq(*[f"F{index:03d}" for index in range(11, 21)])
    by_position = QuestionMatcher(meta).resolve_all([f"Q{index}" for index in range(1, 11)])
    assert by_position["Q1"] == "F011" and by_position["Q10"] == "F020"
    by_number = QuestionMatcher(meta).resolve_all(["Q11", "Q20"])
    assert by_number == {"Q11": "F011", "Q20": "F020"}


def test_numbers_map_by_position_when_template_numbers_repeat():
    meta = mcq("P1", "P2", "C1", "C2")
    assert QuestionMatcher(meta).resolve_all(["3", "4"]) == {"3": "C1", "4": "C2"}
    assert QuestionMatcher(meta).resolve_all(["c2"]) == {"c2": "C2"}


def test_import_warnings_for_bad_rows(tmp_path):
    path = write_csv(tmp_path / "bad.csv", "Question,Answer,Marks Correct\nF001,E,4\nQ99,A,\nF002,B,x\nF002,C,\nF003,,\n")
    result = import_key(path, None, META)
    text = " | ".join(result["warnings"])
    assert "Row 2 (F001): 'E' is not a valid answer (options: A, B, C, D)" in text
    assert "Row 3: 'Q99' does not match any question" in text
    assert "marks 'x' is not a number" in text
    assert "F002 appears again for set A" in text
    assert result["sets"]["A"]["answers"] == {"F002": "B"}


def test_empty_and_unreadable_files(tmp_path):
    with pytest.raises(KeyImportError, match="empty"):
        import_key(b"", "key.csv", META)
    with pytest.raises(KeyImportError, match="Unsupported"):
        import_key(b"data", "key.pdf", META)
    with pytest.raises(KeyImportError, match="could not be opened"):
        import_key(b"not a zip", "key.xlsx", META)
    with pytest.raises(KeyImportError, match=r"\.xlsx|\.xls"):
        import_key(b"\xd0\xcf\x11\xe0 old excel bytes", "key.xls", META)
    with pytest.raises(KeyImportError, match="not found"):
        import_key(tmp_path / "missing.csv", None, META)
    with pytest.raises(KeyImportError, match="no question columns"):
        import_key(b"F001,A\n", "key.csv", [])


def test_xlsx_renamed_to_xls_still_reads(tmp_path):
    path = write_xlsx(tmp_path / "key.xlsx", [["Question", "Answer"], ["F001", "B"]])
    result = import_key(path.read_bytes(), "key.xls", META)
    assert result["sets"]["A"]["answers"] == {"F001": "B"}


def test_no_answers_found_warning(tmp_path):
    result = import_key(write_csv(tmp_path / "blank.csv", "Question,Answer\nF001,\n"), None, META)
    assert result["count"] == 0
    assert "No answers were found in the file" in result["warnings"]


# ---------------------------------------------------------------------------
# Master sheet
# ---------------------------------------------------------------------------


def test_key_from_sheet():
    values = {"F001": "A", "F002": "CA", "F003": "", "F004": "Z", "N1": "012.5"}
    result = key_from_sheet({"values": values}, mcq("F001", "F002", "F003", "F004") + numeric("N1", "N2"))
    assert result["answers"] == {"F001": "A", "F002": "AC", "N1": {"value": 12.5, "tol": 0.0}}
    assert result["multi"] == ["F002"]
    assert result["blank"] == ["F003", "N2"]
    assert result["invalid"] == ["F004"]
    assert len(result["warnings"]) == 3
    assert key_from_sheet({"N2": "1?"}, numeric("N2"))["invalid"] == ["N2"]
    normalized = normalize_config({"sets": {"A": {"answers": result["answers"]}}},
                                  mcq("F001", "F002", "F003", "F004") + numeric("N1", "N2"))
    assert normalized["sets"]["A"]["answers"] == result["answers"]
