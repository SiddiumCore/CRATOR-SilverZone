"""A column under another title in the result files is named by that title in the cells too (owner, 1 December 2026:
his ERP reads the titles; SilverZone 2.6.1, generic).

Review Notes ("column: note", "Edited: ...", a settled letter's note) and Handwriting To Check name a column by its title
in the files (``resultTitles``) when it has one, by its name otherwise, in every writer: the CSV, the Excel workbook (and
so the Access database, made from the CSV), the writer that streams the rows (``finish.write_result_files``: the end of a
run and Save result files) and the export of selected sheets. Without titles the files are as before, byte for byte.
Names are invented.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

from src.generic import export, name_hint, result_layout, runstore
from src.generic.assemble import issue
from ai_correction_seed import _seed
from test_ai_correction_values import VALUE_WINDOW, _rows, _write_rows

TITLES = {
    "columns": {"Parent_Name": "Parent_Name_Written", "Email_ID": "Email Written", "Name_Corrected": "Name_Fixed"},
    "fixed": {"status": "OMRStatus", "notes": "Review_Notes", "check": "Handwriting_To_Check"},
}


def _batch(root: Path) -> Path:
    """The seed with value columns, and on its sheets what the cells name: an unclear parent's name (S1), a mobile
    number not in its form and an e-mail address unclear (S2), a corrected name AI could not read (S0, its Correction 1)."""
    out = _seed(root, window=VALUE_WINDOW)
    record = out / ".crator"
    summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
    summary["columns"] = summary["columns"] + ["Name_Corrected", "Class_Corrected"]
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    sheets = [json.loads(line) for line in (record / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    for sheet in sheets:
        sheet["values"].update({"Name_Corrected": "", "Class_Corrected": ""})
    sheets[2]["issues"] = [issue("Mobile_Number", "invalid", "'98765' does not match the expected format")]
    (record / "sheets.jsonl").write_text("".join(json.dumps(sheet) + "\n" for sheet in sheets), encoding="utf-8")
    rows = _rows(out)
    rows[0]["aiCorrection"] = {"state": "marked", "kind": "written", "fields": ["name"], "values": {}, "unclear": ["name"], "valuesRead": True}
    rows[1]["uncertain"] = ["Parent_Name"]
    rows[2]["uncertain"] = ["Email_ID"]
    _write_rows(out, rows)
    return out


def _titled(out: Path) -> None:
    record = out / ".crator"
    summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
    summary["resultTitles"] = TITLES
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")


def _csv(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _xlsx(path: Path) -> List[Dict[str, str]]:
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True)
    rows = [["" if value is None else str(value) for value in row] for row in book["Results"].iter_rows(values_only=True)]
    book.close()
    return [dict(zip(rows[0], row)) for row in rows[1:]]


def test_without_titles_the_cells_name_columns_as_before(tmp_path):
    out = _batch(tmp_path)
    export.build_outputs(out, formats=["csv"])
    rows = _csv(out / "results.csv")
    assert [row["Handwriting To Check"] for row in rows] == ["Name_Corrected", "Parent_Name", "Mobile_Number, Email_ID", ""]
    assert rows[0]["Review Notes"] == "Name_Corrected: Corrected by hand, not clear enough to read"
    assert rows[1]["Review Notes"] == "Parent_Name: Handwriting unclear"
    assert rows[2]["Review Notes"] == "Mobile_Number: Invalid value: '98765' does not match the expected format; Email_ID: Handwriting unclear"


def test_a_titled_column_is_named_by_its_title_in_every_file(tmp_path):
    out = _batch(tmp_path)
    _titled(out)
    export.build_outputs(out, formats=["csv", "xlsx"])  # the streaming writer of the end of a run and Save result files
    for rows in (_csv(out / "results.csv"), _xlsx(out / "results.xlsx")):
        header = list(rows[0])
        assert {"Parent_Name_Written", "Email Written", "Name_Fixed", "OMRStatus", "Review_Notes", "Handwriting_To_Check"} <= set(header)
        assert "Parent_Name" not in header and "Handwriting To Check" not in header
        assert [row["Handwriting_To_Check"] for row in rows] == ["Name_Fixed", "Parent_Name_Written", "Mobile_Number, Email Written", ""]
        assert rows[0]["Review_Notes"] == "Name_Fixed: Corrected by hand, not clear enough to read"
        assert rows[1]["Review_Notes"] == "Parent_Name_Written: Handwriting unclear"
        # a column without a title keeps its name in the cells, as in the header
        assert rows[2]["Review_Notes"] == "Mobile_Number: Invalid value: '98765' does not match the expected format; Email Written: Handwriting unclear"
        # every column a cell names is a column of the header
        named = {name for row in rows for name in row["Handwriting_To_Check"].split(", ") if name}
        assert named <= set(header)
    # The export of selected sheets (Results) writes the same cells.
    summary, sheets = runstore.load_run(out)
    selected = export.export_selected(out, summary, sheets[:3])
    picked = _csv(Path(selected["csv"]))
    assert [row["Handwriting_To_Check"] for row in picked] == ["Name_Fixed", "Parent_Name_Written", "Mobile_Number, Email Written"]
    # Inside CRATOR the columns keep their names (the record, Results): only the files say the titles.
    assert "Parent_Name" in [item["col"] for item in sheets[1]["issues"]] and "Parent_Name_Written" not in str(sheets[1]["issues"])


def test_review_notes_name_the_columns_of_an_edit_and_of_a_settled_letter_by_their_titles():
    titles = {"Parent_Name": "Parent_Name_Written", "Email_ID": "Email Written"}
    hint = name_hint.note("Email_ID", {"now": "r", "was": "n", "by": "Parent_Name"})
    sheet: Dict[str, Any] = {"issues": [hint, issue("Parent_Name", "icr_low")], "edited": ["Email_ID", "Mobile_Number"]}
    assert export.notes_for(sheet) == ('Letter settled by another value: Email_ID has "r" where AI read "n", as in Parent_Name; '
                                       "Parent_Name: Handwriting unclear; Edited: Email_ID, Mobile_Number")
    assert export.notes_for(sheet, titles) == ('Letter settled by another value: Email Written has "r" where AI read "n", as in '
                                               "Parent_Name_Written; Parent_Name_Written: Handwriting unclear; Edited: Email Written, Mobile_Number")
    # A note in other words is left as it is.
    assert name_hint.titled_note("Letter settled by another value", titles) == "Letter settled by another value"


def test_the_titles_the_cells_use_are_the_files_titles():
    """Only the template columns' titles (``resultTitles`` columns), cleaned as the header cleans them."""
    summary = {"resultTitles": {"columns": {"A": "  Title  of A ", "B": "B", "C": "Bad.Title"}, "fixed": {"notes": "Review_Notes"}}}
    assert export.column_titles(summary) == {"A": "Title of A"}  # its own name or a refused title: no title
    assert export.column_titles({}) == {} and result_layout.title("A", result_layout.clean_titles(summary["resultTitles"])) == "Title of A"
