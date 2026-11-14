"""Columns left out of the result files (owner, 14 November 2026: "columns can be disabled in the column order ... so
that they don't appear in the excel"; he chose CSV, Excel and Access alike, so the three files always match).

Stored as ``resultHidden`` ({"columns": [...], "fixed": [...]}) beside ``resultLayout``; one filter
(``export.visible_layout``) for ``table_rows`` and the Excel writer. Inside CRATOR nothing changes.
"""

from __future__ import annotations

import csv
import itertools
import json
import random
from pathlib import Path

import pytest

from src.generic import export, result_layout, runstore
from src.generic.fields import normalize_crator
from tests.test_column_order import MOVED, F, _header, _meta, _template
from tests.test_handwriting_choice import fake_handwriting_worker, no_ai_key  # noqa: F401  (fixtures)
from tests.test_results_round3 import ORIGIN, PAGE, _open, _seed_run, _summary, client  # noqa: F401  (fixture)


# ------------------------------------------------------------------------------------------- the rules


def test_what_is_left_out_is_cleaned_and_kept_by_name_and_key():
    raw = {"columns": ["Q1", "Q1", "", 7, "Error"], "fixed": ["status", "bogus", "status", "path"], "other": ["x"]}
    assert result_layout.clean_hidden(raw) == {"columns": ["Q1", "Error"], "fixed": ["status", "path"]}
    assert result_layout.clean_hidden({"columns": [], "fixed": []}) == {}
    assert result_layout.clean_hidden(None) == {} and result_layout.clean_hidden(["Q1"]) == {}
    # A template column called "Error" is not CRATOR's Error column.
    hidden = {"columns": ["Error"]}
    assert result_layout.is_hidden("Error", hidden) and not result_layout.is_hidden(F("error"), hidden)
    assert result_layout.visible(["Error", F("error"), "Q1"], hidden) == [F("error"), "Q1"]
    assert result_layout.visible(MOVED, {}) == MOVED


def test_a_column_removed_from_the_template_drops_out_and_one_added_is_written():
    assert result_layout.hidden_for({"columns": ["Q1", "Gone"], "fixed": ["notes"]}, ["Q1", "Q2"]) == {"columns": ["Q1"], "fixed": ["notes"]}
    assert result_layout.hidden_for({"columns": ["Gone"]}, ["Q1"]) == {}
    crator = _meta(resultHidden={"columns": ["Q1", "Gone"], "fixed": ["status", "bogus"]})
    assert crator["resultHidden"] == {"columns": ["Q1"], "fixed": ["status"]}
    assert "resultHidden" not in _meta(resultHidden={"columns": ["Gone"]})


# ------------------------------------------------------------------- the files: one filter, every role


def _summary_with(hidden) -> dict:
    """A batch with handwriting (Handwriting To Check), printed details (Correction), titles and a moved layout."""
    layout = [F("path"), F("file"), F("error"), "Q1", F("correction"), "Q2", "Name", F("status"), "Printed", F("notes"), F("folder"), F("check")]
    summary = {"columns": ["Q1", "Q2", "Name", "Printed"], "handwritingColumns": ["Name", "Printed"], "printedColumns": ["Printed"],
               "resultLayout": layout, "resultTitles": {"columns": {"Q2": "Question 2"}, "fixed": {"path": "FILENM"}},
               "templateName": "Seed", "counts": {"total": 5}}
    if hidden is not None:
        summary["resultHidden"] = hidden
    return summary


SHEETS = [
    {"file": "A.jpg", "path": "C:/in/A.jpg", "folder": "in", "status": "ok", "values": {"Q1": "A", "Q2": "B", "Name": "Neva", "Printed": "X"}, "issues": [], "edited": []},
    {"file": "B.jpg", "path": "C:/in/B.jpg", "folder": "in", "status": "review", "values": {"Q1": "AB", "Q2": "C", "Name": "Tomo", "Printed": "Y"},
     "issues": [{"col": "Q1", "code": "multi", "msg": "Multiple marks: AB"}, {"col": "Name", "code": "hw_unclear", "msg": "Unclear"}], "edited": ["Q2"]},
    {"file": "C.jpg", "path": "C:/in/C.jpg", "folder": "in", "status": "error", "values": {"Q1": "A", "Name": "Ilvo"},
     "issues": [{"col": "", "code": "no_markers", "msg": "Alignment markers not found"}], "edited": []},
    {"file": "D.jpg", "path": "C:/in/D.jpg", "folder": "in", "status": "ok", "values": {"Q1": "D", "Q2": "A", "Printed": "Z"},
     "issues": [{"col": "Printed", "code": "pr_marked", "msg": "Written on"}], "edited": []},
    {"file": "E.jpg", "path": "C:/in/E.jpg", "folder": "in", "status": "ok", "values": {"Q1": "C"}, "issues": [], "edited": [], "printedUnchecked": True},
]


def _workbook_columns(path: Path):
    """Each column of the Results sheet: (header, [(value, type, fill) per row])."""
    import openpyxl

    sheet = openpyxl.load_workbook(path)["Results"]
    rows = list(sheet.iter_rows())
    return [(rows[0][j].value, [(row[j].value, row[j].data_type, row[j].fill.fgColor.rgb if row[j].fill and row[j].fill.fill_type else None) for row in rows[1:]])
            for j in range(len(rows[0]))]


def _files(tmp_path: Path, hidden, name: str):
    summary = _summary_with(hidden)
    header, rows = export.table_rows(summary, SHEETS)
    export.write_csv(tmp_path / f"{name}.csv", header, rows)
    export.write_xlsx(tmp_path / f"{name}.xlsx", header, rows, summary, SHEETS)
    with (tmp_path / f"{name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        written = list(csv.reader(handle))
    return export.file_layout(summary), written, _workbook_columns(tmp_path / f"{name}.xlsx")


def _subsets():
    items = [json.dumps(item) for item in _summary_with(None)["resultLayout"]]
    chosen = [set(), *({item} for item in items), *(set(pair) for pair in itertools.combinations(items, 2))]
    rng = random.Random(14112026)
    chosen += [set(rng.sample(items, rng.randint(3, len(items) - 1))) for _ in range(25)]
    chosen.append(set(items) - {items[4]})  # everything but Correction
    return [[json.loads(item) for item in sorted(subset)] for subset in chosen]


def _checked(left_out):
    gone = {item for item in left_out if isinstance(item, str)}
    return lambda text: ", ".join(name for name in (text or "").split(", ") if name and name not in gone)


def _expected_rows(full_layout, left_out, full_csv):
    """The full CSV rows with ``left_out`` taken out; Handwriting To Check no longer names a column left out (F10)."""
    keep = [index for index, item in enumerate(full_layout) if item not in left_out]
    check_at = full_layout.index(F("check")) if F("check") in full_layout else None
    checked = _checked(left_out)
    return [[(checked(row[index]) if index == check_at and number else row[index]) for index in keep] for number, row in enumerate(full_csv)]


def _expected_book(full_layout, left_out, full_book):
    """The full worksheet's columns with ``left_out`` taken out; a check cell left empty by F10 loses its colour, as an
    empty one always has."""
    keep = [index for index, item in enumerate(full_layout) if item not in left_out]
    check_at = full_layout.index(F("check")) if F("check") in full_layout else None
    checked = _checked(left_out)
    book = []
    for index in keep:
        title, cells = full_book[index]
        if index == check_at:
            cells = [(checked(value) or None, kind if checked(value) else "n", fill if checked(value) else None) for value, kind, fill in cells]
        book.append((title, cells))
    return book

def _same_cells(book, expected):
    """Cells equal, an empty cell however the workbook reader gives it (None or "")."""
    norm = lambda column: (column[0], [((value if value not in ("", None) else None), kind if value not in ("", None) else "n", fill) for value, kind, fill in column[1]])
    return [norm(column) for column in book] == [norm(column) for column in expected]


def test_every_file_is_the_full_one_without_the_columns_left_out_and_every_role_stays_right(tmp_path):
    """For 92 sets of left-out columns (none, each one, each pair, 25 random larger sets, all but one): the CSV and
    the Excel workbook equal the full ones with exactly those columns taken out, cell by cell (value, number or text,
    colour); so Error and Correction stay numbers, Status and Handwriting To Check keep their colours, an edited or
    flagged answer keeps its colour, wherever the columns stand and whichever are left out. Handwriting To Check names
    no column left out (F10)."""
    full_layout, full_csv, full_book = _files(tmp_path, None, "full")
    assert [cell for cell, _ in full_book] == full_csv[0]
    error_at = full_layout.index(F("error"))
    assert all(kind == "n" for _, kind, _ in full_book[error_at][1])  # Error: numbers
    for case, left_out in enumerate(_subsets()):
        hidden = {"columns": [item for item in left_out if isinstance(item, str)], "fixed": [item["fixed"] for item in left_out if not isinstance(item, str)]}
        _, written, book = _files(tmp_path, hidden, f"case{case}")
        assert written == _expected_rows(full_layout, left_out, full_csv), left_out
        assert _same_cells(book, _expected_book(full_layout, left_out, full_book)), left_out


def test_nothing_left_out_writes_exactly_what_was_written_before(tmp_path):
    """No ``resultHidden``, or an empty one: the same bytes (the CSV) and the same cells (Excel)."""
    for name, hidden in (("none", None), ("empty", {}), ("empty-lists", {"columns": [], "fixed": []})):
        _files(tmp_path, hidden, name)
    assert (tmp_path / "none.csv").read_bytes() == (tmp_path / "empty.csv").read_bytes() == (tmp_path / "empty-lists.csv").read_bytes()
    assert _workbook_columns(tmp_path / "none.xlsx") == _workbook_columns(tmp_path / "empty.xlsx")


# ------------------------------------------------------------------------ the batch, through the agent


def test_results_leaves_columns_out_of_the_batch_files_and_keeps_listing_them(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    hidden = {"columns": ["Q2"], "fixed": ["path", "notes"]}
    response = client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "titles": {}, "hidden": hidden}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert _header(out) == ["File", "Error", "roll", "Q1", "Status", "Folder"]
    assert runstore.read_summary(out)["resultHidden"] == hidden
    listed = _summary(client, run)["resultColumns"]
    assert [item["name"] for item in listed] == ["File Path", "File", "Error", "roll", "Q2", "Q1", "Status", "Review Notes", "Folder"]
    assert [item.get("hidden", False) for item in listed] == [True, False, False, False, True, False, False, True, False]
    # Saved again without ``hidden``: kept; with an empty one: every column back.
    assert client.post("/api/runs/columns", json={"dir": run, "layout": MOVED}, headers=ORIGIN).status_code == 200
    assert "File Path" not in _header(out)
    assert client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "hidden": {}}, headers=ORIGIN).status_code == 200
    assert _header(out)[0] == "File Path" and "resultHidden" not in runstore.read_summary(out)


def test_leaving_out_every_column_or_one_the_batch_has_not_is_refused(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    everything = {"columns": ["roll", "Q2", "Q1"], "fixed": ["path", "file", "error", "status", "notes", "folder"]}
    for hidden, words in ((everything, "at least one column"), ({"columns": ["Nope"]}, "no column"), ({"fixed": ["check"]}, "no column"),
                          ({"columns": "Q1"}, "hidden must be"), ({"rows": []}, "hidden must be")):
        response = client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "hidden": hidden}, headers=ORIGIN)
        assert response.status_code == 400 and words in response.text, (hidden, response.text)
    assert "resultHidden" not in runstore.read_summary(out)


def test_export_selected_and_save_readings_leave_the_same_columns_out(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    hidden = {"columns": ["Q1"], "fixed": ["status"]}
    assert client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "hidden": hidden}, headers=ORIGIN).status_code == 200
    summary, sheets = runstore.load_run(out)
    written = export.export_selected(out, summary, sheets[:2])
    with open(written["csv"], encoding="utf-8-sig", newline="") as handle:
        assert next(csv.reader(handle)) == _header(out)
    import openpyxl

    assert [cell.value for cell in openpyxl.load_workbook(written["xlsx"])["Results"][1]] == _header(out)


ACCESS_FILES = """
import json, sys
from src.generic.export import build_outputs
written = build_outputs(sys.argv[1], formats=["csv", "xlsx", "accdb"])
if not written.get("accdb"):
    print(json.dumps({"skip": written.get("accessWarning") or "no Access file"}))
    raise SystemExit(0)
import pythoncom, win32com.client
pythoncom.CoInitialize()
connection = win32com.client.Dispatch("ADODB.Connection")
connection.Open("Provider=Microsoft.ACE.OLEDB.12.0;Data Source=" + written["accdb"])
answer = connection.Execute("SELECT * FROM FRMDATA")
records = answer[0] if isinstance(answer, tuple) else answer
print(json.dumps({"columns": [records.Fields.Item(index).Name for index in range(records.Fields.Count)]}))
records.Close()
connection.Close()
"""


def _access_columns(out: Path):
    """The batch's files written with Access, and the Access table's columns, in a process of its own (COM, as the
    Access export uses it, stays out of the test process)."""
    import os
    import subprocess
    import sys

    pytest.importorskip("win32com.client")
    env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]), PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, "-c", ACCESS_FILES, str(out)], capture_output=True, text=True, timeout=300, env=env)
    if result.returncode != 0:
        pytest.skip(f"The Access file cannot be made or read here: {result.stderr.strip()[-300:]}")
    answer = json.loads(result.stdout.strip().splitlines()[-1])
    if "skip" in answer:
        pytest.skip(f"Access file not made here: {answer['skip']}")
    return answer["columns"]


def test_the_access_database_leaves_out_the_same_columns(client, tmp_path):
    """Access is made from the CSV: the same columns, under the same titles (where Access can take them)."""
    from src.tools.access_export import _field_mapping

    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    hidden = {"columns": ["Q2"], "fixed": ["path", "notes"]}
    titles = {"fixed": {"file": "FILE"}}
    assert client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "titles": titles, "hidden": hidden}, headers=ORIGIN).status_code == 200
    columns = _access_columns(out)
    header = _header(out)
    assert header == ["FILE", "Error", "roll", "Q1", "Status", "Folder"]
    assert columns == [_field_mapping(header)[title] for title in header]


# ------------------------------------------------------------------------------------- the template


def test_saved_into_the_template_the_left_out_columns_go_with_it(client, tmp_path):
    template_id = _template(client)
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary.update(templateId=template_id, columns=["Top", "Code", "Q1", "Q2", "Q3"])
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    layout = [F("file"), "Top", "Code", "Q1", "Q2", "Q3", F("error"), F("status"), F("notes"), F("folder"), F("path")]
    hidden = {"columns": ["Code"], "fixed": ["folder"]}
    response = client.post("/api/runs/columns", json={"dir": run, "layout": layout, "hidden": hidden, "template": True}, headers=ORIGIN)
    assert response.status_code == 200 and response.json()["template"]["saved"], response.text
    crator = client.get(f"/api/templates/{template_id}").json()["document"]["crator"]
    assert crator["resultHidden"] == hidden
    # Unticked: the template keeps what it had.
    assert client.post("/api/runs/columns", json={"dir": run, "layout": layout, "hidden": {}}, headers=ORIGIN).status_code == 200
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["resultHidden"] == hidden
    # Ticked with nothing left out: the template keeps none.
    assert client.post("/api/runs/columns", json={"dir": run, "layout": layout, "hidden": {}, "template": True}, headers=ORIGIN).status_code == 200
    assert "resultHidden" not in client.get(f"/api/templates/{template_id}").json()["document"]["crator"]


def test_the_template_order_is_offered_to_a_batch_made_before(client, tmp_path):
    """"Use the template's order": the rows of the batch as its template arranges them now; nothing is written."""
    template_id = _template(client)
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary.update(templateId=template_id, columns=["Top", "Code", "Q1", "Q2", "Q3"])
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    first = client.get("/api/runs/template-columns", params={"dir": run}).json()
    assert first["template"] == {"id": template_id, "name": "Seed template"} and first["differs"] is False
    # The template gets another order, titles and a column left out (the drawer, or another batch).
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    document["crator"].update(resultLayout=[F("path"), F("file"), "Q3", F("error")], resultTitles={"fixed": {"path": "FILENM"}},
                              resultHidden={"fixed": ["notes"]}, columns=["Q3", "Q2", "Q1", "Code", "Top"])
    assert client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN).status_code == 200
    before = (out / ".crator" / "run.json").read_bytes()
    offer = client.get("/api/runs/template-columns", params={"dir": run}).json()
    assert offer["differs"] is True
    assert [row["title"] for row in offer["rows"]] == ["FILENM", "File", "Q3", "Q2", "Q1", "Code", "Top", "Error", "Status", "Review Notes", "Folder"]
    assert [row for row in offer["rows"] if row.get("hidden")] == [{"name": "Review Notes", "title": "Review Notes", "fixed": "notes", "hidden": True}]
    assert (out / ".crator" / "run.json").read_bytes() == before  # read only
    # Saving those rows gives the batch the template's order: they no longer differ.
    rows = offer["rows"]
    layout = [{"fixed": row["fixed"]} if row["fixed"] else row["name"] for row in rows]
    body = {"dir": run, "layout": layout, "titles": {"fixed": {"path": "FILENM"}}, "hidden": {"fixed": ["notes"]}}
    assert client.post("/api/runs/columns", json=body, headers=ORIGIN).status_code == 200
    assert client.get("/api/runs/template-columns", params={"dir": run}).json()["differs"] is False


def test_a_batch_whose_template_is_gone_is_told_so(client, tmp_path):
    out = _seed_run(tmp_path, zones=())  # its template "seed" is not in the library
    run = _open(client, out)
    answer = client.get("/api/runs/template-columns", params={"dir": run}).json()
    assert answer["template"] is None and "no longer exists" in answer["reason"]


def test_a_real_batch_takes_the_left_out_columns_of_its_template(client, tmp_path, fake_handwriting_worker, no_ai_key):
    """The runner copies the template's ``resultHidden`` into the new batch, whose files leave those columns out."""
    from tests.test_generic_api import _wait_done
    from tests.test_handwriting_choice import _mixed_template, _run, _run_json

    template_id = _mixed_template(client, (), name="Left out next time")
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    document["crator"]["resultHidden"] = {"fixed": ["path", "folder"]}
    assert client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN).status_code == 200
    session_id, started = _run(client, tmp_path, "left", handwritingEngine="off", templateId=template_id)
    assert started.status_code == 200, started.text
    assert _wait_done(client, session_id)["state"] == "done"
    results = tmp_path / "left" / "results"
    assert _run_json(results)["resultHidden"] == {"fixed": ["path", "folder"]}
    with (results / "results.csv").open(encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    columns = _run_json(results)["columns"]
    assert header == ["File"] + columns + ["Error", "Status", "Review Notes"]


# --------------------------------------------------------------- the writer of ADR-056 (one sheet at a time)


def _sheet_columns(path: Path):
    """Every Results worksheet of a workbook (Results, Results (2), ...): its columns as ``_workbook_columns`` gives them."""
    import openpyxl

    book = openpyxl.load_workbook(path)
    parts = {}
    for name in book.sheetnames:
        if not name.startswith("Results"):
            continue
        rows = list(book[name].iter_rows())
        parts[name] = [(rows[0][j].value, [(row[j].value, row[j].data_type, row[j].fill.fgColor.rgb if row[j].fill and row[j].fill.fill_type else None) for row in rows[1:]])
                       for j in range(len(rows[0]))]
    return parts


@pytest.mark.parametrize("hidden", [
    {"fixed": ["error"]},
    {"columns": ["Q2", "Mobile"], "fixed": ["status", "correction"]},
    {"fixed": ["file", "path", "folder", "check", "notes"]},
    {"columns": ["Q1", "roll", "Participant_Name_Printed"]},
])
def test_the_streaming_writer_leaves_out_the_same_columns_on_every_worksheet(tmp_path, monkeypatch, hidden):
    """The result files as the finish writes them (finish.write_result_files, one chunk of sheets at a time, ADR-056),
    past Excel's row limit (three Results worksheets here): with columns left out, the CSV and every Results worksheet
    are the full ones with exactly those columns taken out, cell by cell; Error and Correction stay numbers."""
    from tests.test_overlay import make_record

    monkeypatch.setattr(export, "XLSX_MAX_ROWS", 11)  # 10 sheets a worksheet: Results, Results (2), Results (3)
    full = make_record(tmp_path, 25, 11, "full", under="full")
    left = make_record(tmp_path, 25, 11, "full", under="left")
    layout = list(reversed(export.file_layout(runstore.load_run(full)[0])))  # every column moved
    runstore.set_result_layout(full, layout, {"fixed": {"path": "FILENM"}})
    runstore.set_result_layout(left, layout, {"fixed": {"path": "FILENM"}}, hidden)
    export.build_outputs(full, formats=["csv", "xlsx"])
    export.build_outputs(left, formats=["csv", "xlsx"])
    full_layout = export.file_layout(runstore.load_run(full)[0])
    left_out = [item for item in full_layout if result_layout.is_hidden(item, hidden)]
    with (full / f"{full.name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        whole = list(csv.reader(handle))
    with (left / f"{left.name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        written = list(csv.reader(handle))
    whole_book, book = _sheet_columns(full / f"{full.name}.xlsx"), _sheet_columns(left / f"{left.name}.xlsx")
    assert written == _expected_rows(full_layout, left_out, whole)
    assert list(book) == list(whole_book) == ["Results", "Results (2)", "Results (3)"]
    for name in book:
        assert _same_cells(book[name], _expected_book(full_layout, left_out, whole_book[name])), name
    error_at = [item for item in export.file_layout(runstore.load_run(full)[0])].index(F("error"))
    assert all(kind == "n" for _, kind, _ in whole_book["Results"][error_at][1])


def _job_end(client, job):
    import time

    for _ in range(600):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"the job did not end: {job}")


def test_save_order_writes_the_files_as_a_job_and_a_failed_job_keeps_the_order(client, tmp_path):
    """Column order saved with ``background`` (ADR-056's finish job): the order is saved at once, the files are written
    by the job with the columns left out; a job that fails leaves the saved order, and Save result files writes them."""
    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    hidden = {"columns": ["Q2"], "fixed": ["notes"]}
    answer = client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "hidden": hidden, "background": True}, headers=ORIGIN).json()
    assert answer["ok"] and "files" not in answer and answer["job"]["kind"] == "files"
    assert runstore.read_summary(out)["resultHidden"] == hidden  # saved before the files are written
    job = _job_end(client, answer["job"])
    assert job["state"] == "done", job
    assert _header(out) == ["File Path", "File", "Error", "roll", "Q1", "Status", "Folder"]
    # A job that fails (here a folder stands where the CSV is written first): the order stays saved, the files are not
    # rewritten.
    (out / f"{out.name}.csv.tmp").mkdir()
    again = {"dir": run, "layout": MOVED, "hidden": {"fixed": ["path"]}, "background": True}
    failed = _job_end(client, client.post("/api/runs/columns", json=again, headers=ORIGIN).json()["job"])
    assert failed["state"] == "error" and failed["error"], failed
    assert runstore.read_summary(out)["resultHidden"] == {"fixed": ["path"]}
    assert _summary(client, run)["finish"]["state"] == "failed"
    assert _header(out) == ["File Path", "File", "Error", "roll", "Q1", "Status", "Folder"]  # the files as before
    (out / f"{out.name}.csv.tmp").rmdir()
    redone = client.post("/api/runs/export", json={"dir": run, "formats": ["csv"], "background": True}, headers=ORIGIN).json()["job"]
    assert _job_end(client, redone)["state"] == "done"
    assert _header(out) == ["File", "Error", "roll", "Q2", "Q1", "Status", "Review Notes", "Folder"]  # File Path left out


def test_an_order_saved_while_the_files_are_being_written_says_so(client, tmp_path):
    """Another job writes this batch's files (Save result files, another tab): the order is saved and the answer says
    to write the files again when that ends, instead of a 409 that would read as "not saved"; Results keeps saying
    what the files do not show (review F1)."""
    import threading

    out = _seed_run(tmp_path, zones=())
    run = _open(client, out)
    release = threading.Event()
    jobs = client.app.state.jobs
    holder = jobs.start("files", lambda job: release.wait(30), label="held", key=f"files:{Path(run).resolve()}")
    try:
        answer = client.post("/api/runs/columns", json={"dir": run, "layout": MOVED, "hidden": {"fixed": ["notes"]}, "background": True}, headers=ORIGIN)
        assert answer.status_code == 200, answer.text
        body = answer.json()
        assert body["job"] is None and body["files"] is None
        assert "being written by another job" in body["filesNotWritten"] and "Save result files" in body["filesNotWritten"]
        assert runstore.read_summary(out)["resultHidden"] == {"fixed": ["notes"]}  # the order is saved
    finally:
        release.set()
    assert _job_end(client, holder)["state"] == "done"
    behind = client.get("/api/runs/summary", params={"dir": run}).json()["filesBehind"]
    assert behind["what"] == ["the new column order"]  # that job wrote nothing in the new order: still said


# ------------------------------------------------- Handwriting To Check names only columns the files have (F10)


def test_handwriting_to_check_names_only_columns_written_to_the_files(tmp_path):
    """Task master's ruling (14 November 2026, review finding F10): a handwriting value left out of the files cannot be
    checked there, so Handwriting To Check does not name it; Status and Review Notes stay as CRATOR has them."""
    hidden = {"columns": ["Name"]}
    header, rows = export.table_rows(_summary_with(hidden), SHEETS)
    full_header, full_rows = export.table_rows(_summary_with(None), SHEETS)
    check_at, notes_at, status_at = header.index("Handwriting To Check"), header.index("Review Notes"), header.index("Status")
    full_check = full_header.index("Handwriting To Check")
    assert full_rows[1][full_check] == "Name"  # sheet B: Name unclear
    assert rows[1][check_at] == ""  # Name is not in the files: not named
    assert "Name: Unclear" in rows[1][notes_at] and rows[1][status_at] == "Needs review"  # the sheet's notes and status stay
    both = {"columns": ["Q1"]}  # another column left out: Name is still named
    header2, rows2 = export.table_rows(_summary_with(both), SHEETS)
    assert rows2[1][header2.index("Handwriting To Check")] == "Name"
