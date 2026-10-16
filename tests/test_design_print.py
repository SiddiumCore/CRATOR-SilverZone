"""Mail-merge data loading, print planning and background print jobs."""

from __future__ import annotations

import datetime as dt
import io
import time
from pathlib import Path

import pytest

from src.design.model import DesignError
from src.design.presets import jee_pattern, standard_exam_100
from src.design.print_jobs import PrintJob, load_rows, plan_print


# ---------------------------------------------------------------------------
# load_rows
# ---------------------------------------------------------------------------


def test_csv_keeps_leading_zeros_and_strings(tmp_path):
    path = tmp_path / "list.csv"
    path.write_text('Roll,Name,Phone\n007,"Patel, Asha",09876543210\n00123,Li Wei,+911234\n\n,,\n', encoding="utf-8")
    columns, rows = load_rows(path)
    assert columns == ["Roll", "Name", "Phone"]
    assert rows == [
        {"Roll": "007", "Name": "Patel, Asha", "Phone": "09876543210"},
        {"Roll": "00123", "Name": "Li Wei", "Phone": "+911234"},
    ]


def test_csv_bom_semicolon_cp1252_and_bytes():
    data = "﻿Roll;Nom\n0042;Renée\n".encode("utf-8")
    columns, rows = load_rows(data, "export.csv")
    assert columns == ["Roll", "Nom"] and rows == [{"Roll": "0042", "Nom": "Renée"}]
    legacy = "Roll,Name\n01,José\n".encode("cp1252")
    assert load_rows(legacy, "old.csv")[1] == [{"Roll": "01", "Name": "José"}]
    tabbed = b"Roll\tName\n0001\tA\n"
    assert load_rows(io.BytesIO(tabbed), "t.tsv")[1] == [{"Roll": "0001", "Name": "A"}]


def test_csv_duplicate_and_blank_headers():
    columns, rows = load_rows(b"Name,Name,,Roll\nA,B,C,01\n", "d.csv")
    assert columns == ["Name", "Name_2", "Column3", "Roll"]
    assert rows[0] == {"Name": "A", "Name_2": "B", "Column3": "C", "Roll": "01"}


def test_xlsx_values(tmp_path):
    import openpyxl

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Roll", "Padded", "Plain", "Score", "DOB", "Flag", "Name"])
    sheet.append(["00451", 123, 456, 12.5, dt.datetime(2009, 3, 7), True, "  Asha  "])
    sheet.append([None, None, None, None, None, None, None])
    sheet.append(["00007", 7, 0, 3.0, dt.date(2010, 8, 15), False, "Li"])
    for row in (2, 4):
        sheet.cell(row=row, column=2).number_format = "000000"
    path = tmp_path / "list.xlsx"
    workbook.save(path)
    columns, rows = load_rows(path)
    assert columns == ["Roll", "Padded", "Plain", "Score", "DOB", "Flag", "Name"]
    assert rows[0] == {"Roll": "00451", "Padded": "000123", "Plain": "456", "Score": "12.5", "DOB": "2009-03-07",
                       "Flag": "TRUE", "Name": "Asha"}
    assert rows[1]["Roll"] == "00007" and rows[1]["Padded"] == "000007" and rows[1]["Score"] == "3"
    assert rows[1]["DOB"] == "2010-08-15" and len(rows) == 2
    # same file as bytes
    assert load_rows(path.read_bytes(), "upload.xlsx") == (columns, rows)


def test_unsupported_formats():
    with pytest.raises(ValueError):
        load_rows(b"\xd0\xcf\x11\xe0", "old.xls")
    with pytest.raises(ValueError):
        load_rows(b"{}", "data.json")


# ---------------------------------------------------------------------------
# plan_print
# ---------------------------------------------------------------------------


def _messages(plan, level=None):
    return [w["message"] for w in plan["warnings"] if level is None or w["level"] == level]


def test_plan_counts_pages():
    design = standard_exam_100()
    assert plan_print(design, copies=5)["pages"] == 5
    rows = [{"Roll": f"{i:08d}"} for i in range(7)]
    plan = plan_print(design, rows=rows, copies=3)
    assert plan["pages"] == 21
    assert plan["columnsUsed"] == ["Roll"]
    assert not _messages(plan, "error")


def test_plan_reports_data_problems():
    design = standard_exam_100()
    plan = plan_print(design, rows=[{"Name": "A"}])
    assert any("column 'Roll' is not in the data list" in m for m in _messages(plan, "error"))
    plan = plan_print(design)
    assert any("no data list is attached" in m for m in _messages(plan, "warning"))
    rows = [{"Roll": "00000001"}, {"Roll": ""}, {"Roll": "00000001"}, {"Roll": "café"}]
    plan = plan_print(design, rows=rows)
    assert any("empty 'Roll'" in m for m in _messages(plan, "warning"))
    assert any("appears more than once" in m for m in _messages(plan, "warning"))
    assert any("non-ASCII" in m for m in _messages(plan, "error"))
    invalid = [w for w in plan["warnings"] if "non-ASCII" in w["message"]][0]
    assert invalid["rows"] == [4]


def test_each_repeated_barcode_value_has_its_own_warning_with_all_its_rows():
    # FINDINGS F32: two repeated values were one warning naming only the first value.
    design = standard_exam_100()
    rows = [{"Roll": roll} for roll in ("00004233", "00104202", "00004233", "00104202", "00000007", "00104202")]
    duplicates = [w for w in plan_print(design, rows=rows)["warnings"] if "more than once" in w["message"]]
    assert [(w["message"].split(": ", 1)[1], w["rows"]) for w in duplicates] == [
        ("value '00004233' appears more than once (2 rows)", [1, 3]),
        ("value '00104202' appears more than once (3 rows)", [2, 4, 6]),
    ]
    # A wrong column repeats everything: ten values one by one, then one warning for the rest.
    rows = [{"Roll": f"{n % 15:08d}"} for n in range(30)]
    duplicates = [w for w in plan_print(design, rows=rows)["warnings"] if "more than once" in w["message"]]
    assert len(duplicates) == 11 and duplicates[-1]["message"].endswith("more values appear more than once (10 rows)")


def test_plan_ean13_and_prefill_checks():
    design = {"elements": [
        {"id": "ean", "type": "barcode", "x": 30, "y": 30, "w": 50, "h": 18, "symbology": "ean13", "name": "EAN",
         "source": {"type": "column", "column": "EAN"}},
        {"id": "roll", "type": "id", "x": 30, "y": 60, "digits": 4, "prefill": {"column": "Roll"}},
        {"id": "dob", "type": "date", "x": 90, "y": 60, "name": "DOB", "prefill": {"column": "DOB"}},
        {"id": "set", "type": "choice", "x": 150, "y": 60, "name": "Set", "options": ["A", "B"],
         "prefill": {"column": "Set"}},
        {"id": "t", "type": "text", "x": 30, "y": 140, "w": 100, "h": 6, "text": "Hello {Nickname} {page}"},
    ]}
    rows = [
        {"EAN": "5901234123457", "Roll": "1234", "DOB": "2009-03-07", "Set": "a"},
        {"EAN": "5901234123458", "Roll": "123456", "DOB": "31/13/2009x", "Set": "Z"},
        {"EAN": "59012A", "Roll": "12a", "DOB": "", "Set": "B"},
    ]
    plan = plan_print(design, rows=rows)
    errors = " | ".join(_messages(plan, "error"))
    assert "check digit" in errors
    assert "12 or 13 digits" in errors
    assert "grid has 4" in errors
    assert "other than digits" in errors
    assert "not a date" in errors
    assert "not one of the options" in errors
    assert any("{Nickname}" in m for m in _messages(plan, "warning"))
    assert not any("{page}" in m for m in _messages(plan))


def test_plan_serial_overflow():
    design = {"elements": [{"id": "q", "type": "qr", "x": 30, "y": 30, "size": 20,
                            "source": {"type": "serial", "prefix": "S", "start": 98, "digits": 2}}]}
    plan = plan_print(design, copies=5)
    assert any("outgrow 2 digits" in m for m in _messages(plan, "warning"))


# ---------------------------------------------------------------------------
# PrintJob
# ---------------------------------------------------------------------------


def _leftovers(folder: Path):
    return [p.name for p in folder.iterdir() if p.name.endswith(".part")]


def test_print_job_progress_and_atomic_output(tmp_path):
    out = tmp_path / "print" / "sheets.pdf"
    rows = [{"Roll": f"{i:08d}"} for i in range(600)]
    job = PrintJob(jee_pattern(), out, rows=rows)
    assert job.status()["state"] == "pending" and job.status()["total"] == 600
    job.start()
    seen = []
    while not job.wait(0.02):
        status = job.status()
        seen.append(status["done"])
        if status["state"] == "running":
            assert not out.exists()  # never a half-written final file
    status = job.status()
    assert status["state"] == "done", status
    assert status["done"] == status["total"] == 600 and status["percent"] == 100.0
    assert seen == sorted(seen) and any(0 < value < 600 for value in seen)
    assert out.is_file() and out.read_bytes()[:5] == b"%PDF-"
    assert _leftovers(out.parent) == []
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(out))
    assert len(document) == 600
    document.close()


def test_print_job_cancel_keeps_previous_file(tmp_path):
    out = tmp_path / "sheets.pdf"
    out.write_bytes(b"OLD")
    job = PrintJob(jee_pattern(), out, rows=[{"Roll": f"{i:08d}"} for i in range(4000)])
    job.start()
    deadline = time.time() + 30
    while job.status()["done"] == 0 and time.time() < deadline:
        time.sleep(0.01)
    job.cancel()
    assert job.wait(30)
    status = job.status()
    assert status["state"] == "cancelled", status
    assert 0 < status["done"] < 4000
    assert out.read_bytes() == b"OLD"
    assert _leftovers(tmp_path) == []


def test_print_job_sync_run_and_errors(tmp_path):
    out = tmp_path / "one.pdf"
    status = PrintJob(standard_exam_100(), out, copies=3).run()
    assert status["state"] == "done" and status["total"] == 3 and out.is_file()
    with pytest.raises(DesignError):
        PrintJob({"elements": [{"type": "nonsense"}]}, tmp_path / "bad.pdf").start()
