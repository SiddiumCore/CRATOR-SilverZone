"""Crossed-out offline handwriting and the explicit paid AI unsure-values pass."""

from __future__ import annotations

import json
import csv
import pathlib
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic.fields import normalize_crator
from src.generic.ai_boxed import BoxedAiField
from src.generic.assemble import issue
from src.generic.handwriting_local import LocalTextReader, crossed_out

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1000, 1400]
ZONES = (
    {"id": "name", "kind": "handwriting", "name": "Name", "engine": "local", "charset": "name", "rect": [100, 500, 500, 80]},
    {"id": "note", "kind": "handwriting", "name": "Note", "engine": "local", "charset": "text", "rect": [100, 650, 500, 80]},
)


def _writing(crossed: bool) -> np.ndarray:
    image = np.full((100, 520), 245, np.uint8)
    cv2.putText(image, "FINAL ANSWER", (20, 68), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 35, 3, cv2.LINE_AA)
    if crossed:
        cv2.line(image, (12, 52), (508, 52), 25, 3, cv2.LINE_AA)
    return image


def test_crossed_out_detector_and_read_value(monkeypatch):
    clean, struck = _writing(False), _writing(True)
    assert crossed_out(struck) is True
    assert crossed_out(clean) is False

    monkeypatch.setattr("src.generic.handwriting_local.clean_crop", lambda crop, _analysis=None: ([crop], True))
    monkeypatch.setattr("src.generic.handwriting_local.crossed_out", lambda crop, _analysis=None: True)
    reader = LocalTextReader.__new__(LocalTextReader)
    reader.recognise_lines = lambda lines, charsets: [("replacement", [0.99] * 11)]
    result = reader.read([struck], ["text"])[0]
    assert result["crossed"] is True and result["low"] is True


@pytest.fixture()
def no_ai_key(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    real_read_text = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            raise FileNotFoundError(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    try:
        import win32cred  # type: ignore[import-not-found]

        monkeypatch.setattr(win32cred, "CredRead", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("no credential")))
    except ImportError:
        pass


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _seed_run(root: Path) -> Path:
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"zones": list(ZONES)}, PAGE)
    summary = {
        "format": 1, "app": "CRATOR", "templateName": "AI unsure", "templateId": "ai-unsure",
        "inputDir": str(inputs), "outputDir": str(out), "columns": ["Name", "Note"],
        "pageDimensions": PAGE, "counts": {"total": 3, "ok": 1, "review": 2, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Name", "Note"], "ai": [], "skipped": [], "aiReadOffline": []},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets = []
    handwriting = []
    for index in range(3):
        path = inputs / f"S{index}.jpg"
        values = {"Name": f"offline-{index}", "Note": f"confident-{index}"}
        sheets.append({
            "i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs",
            "status": "ok", "issues": [], "values": {"Name": "", "Note": ""},
            "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        })
        handwriting.append({
            "path": str(path), "rel": path.name, "values": values,
            "uncertain": ["Name"] if index in (0, 2) else [],
            "crossed": ["Name"] if index == 0 else [], "error": "",
        })
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in handwriting), encoding="utf-8")
    return out


def _open(client: TestClient, out: Path) -> str:
    response = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["dir"]


def _finish(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 60
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("AI unsure job did not finish")


FAKE_AI_WORKER = r"""
import json, os, pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template = map(pathlib.Path, sys.argv[1:4])
calls_path = output_dir / "ai-unsure-calls.json"
calls = []

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        self.page_dimensions = document["pageDimensions"]
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

def extract(self, crops):
    calls.append({"crops": len(crops), "fields": list(self.key_to_name.values()), "hints": self.zone_text})
    calls_path.write_text(json.dumps(calls), encoding="utf-8")
    empty = os.environ.get("FAKE_AI_EMPTY") == "1"  # the AI read nothing
    answers = json.loads(os.environ.get("FAKE_AI_ANSWERS", "{}"))
    unsure = json.loads(os.environ.get("FAKE_AI_UNSURE", "[]"))  # keys the AI lists as hard to read
    return ({name: "" if empty else answers.get(name, "AI-" + name) for name in self.key_to_name.values()}, [n for n in unsure if n in self.key_to_name.values()])

handwriting._Aligner = Aligner
handwriting.GeminiZoneExtractor.extract = extract
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-unsure")
"""


@pytest.fixture()
def fake_ai_worker(monkeypatch):
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-unsure":
            return real_popen(command, *args, **kwargs)
        return real_popen([
            sys.executable, "-c", FAKE_AI_WORKER,
            command[command.index("-i") + 1], command[command.index("--outputDir") + 1], command[command.index("--template") + 1],
        ], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


def test_ai_unsure_requires_a_key(client, tmp_path, no_ai_key):
    run = _open(client, _seed_run(tmp_path))
    response = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure"}, headers=ORIGIN)
    assert response.status_code == 400
    assert response.json()["detail"] == "No AI key is set up on this computer. Set up AI in Settings, or read the handwriting offline."


def test_ai_unsure_sends_only_flagged_sheets_and_replaces_only_flagged_values(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    out = _seed_run(tmp_path)
    run = _open(client, out)
    corrected = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "values": {"Name": "teacher correction"}}, headers=ORIGIN)
    assert corrected.status_code == 200, corrected.text
    block = client.get("/api/runs/summary", params={"dir": run}).json()["handwriting"]
    assert (block["unsureBoxes"], block["unsureSheets"]) == (1, 1)

    started = client.post(
        "/api/runs/handwriting",
        json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1},
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    job = _finish(client, started.json()["id"])
    assert job["state"] == "done", job
    calls = json.loads((out / ".crator" / "ai-unsure-calls.json").read_text(encoding="utf-8"))
    assert [call["crops"] for call in calls] == [1]
    assert calls[0]["fields"] == ["Name"]

    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"] == {"Name": "AI-Name", "Note": "confident-0"}
    assert rows[1]["values"] == {"Name": "offline-1", "Note": "confident-1"}
    assert rows[2]["values"] == {"Name": "teacher correction", "Note": "confident-2"}
    assert all(item["code"] not in ("icr_low", "hw_crossed") for item in rows[0]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["sheetsRead"] == 1 and reading["boxesReplaced"] == 1 and reading["when"]



def test_ai_unsure_keeps_the_offline_value_when_the_ai_reads_nothing(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_EMPTY", "1")
    out = _seed_run(tmp_path)
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    job = _finish(client, started.json()["id"])
    assert job["state"] == "done", job
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    # nothing read: the unsure offline reading and its flag stay, and nothing counts as replaced
    assert rows[0]["values"]["Name"] == "offline-0"
    assert any(item["code"] in ("icr_low", "hw_crossed") and item.get("col") == "Name" for item in rows[0]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["boxesReplaced"] == 0


def _blank_offline_name(out: Path, value: str = "") -> None:
    """Sheet 0's Name read offline as "ink, no text" (or a mark read as ``value``), flagged unclear and possibly crossed out."""
    path = out / ".crator" / "handwriting.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows[0]["values"]["Name"] = value
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_ai_unsure_clears_a_box_ai_finds_empty_when_nothing_was_read_offline(client, tmp_path, monkeypatch, fake_ai_worker):
    """Owner, 1 November 2026: blank boxes drawn taller than their printed line stayed "unclear" after
    the AI pass, because an empty answer kept the offline flag. AI sure the box is empty, and nothing
    read offline: the box is blank and no longer flagged."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_EMPTY", "1")
    out = _seed_run(tmp_path)
    _blank_offline_name(out)
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"]["Name"] == ""
    assert not any(item.get("col") == "Name" and item["code"] in ("icr_low", "hw_crossed") for item in rows[0]["issues"])
    # sheet 2 read "offline-2" offline: an empty answer keeps that reading and its flag
    assert rows[2]["values"]["Name"] == "offline-2"
    assert any(item.get("col") == "Name" and item["code"] == "icr_low" for item in rows[2]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["boxesReplaced"] == 1


def test_ai_unsure_clears_a_mark_read_offline_when_ai_finds_the_box_empty(client, tmp_path, monkeypatch, fake_ai_worker):
    """An empty e-mail box whose print showing through was read offline as "i" stayed unclear after AI."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_EMPTY", "1")
    out = _seed_run(tmp_path)
    _blank_offline_name(out, "i")
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"]["Name"] == ""
    assert not any(item.get("col") == "Name" and item["code"] in ("icr_low", "hw_crossed") for item in rows[0]["issues"])
    assert rows[2]["values"]["Name"] == "offline-2"  # a real reading is kept, and stays flagged
    assert any(item.get("col") == "Name" and item["code"] == "icr_low" for item in rows[2]["issues"])


def test_ai_unsure_keeps_the_flag_when_ai_is_unsure_the_box_is_empty(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_EMPTY", "1")
    monkeypatch.setenv("FAKE_AI_UNSURE", json.dumps(["Name"]))
    out = _seed_run(tmp_path)
    _blank_offline_name(out)
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert any(item.get("col") == "Name" and item["code"] in ("icr_low", "hw_crossed") for item in rows[0]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["boxesReplaced"] == 0


BOXED_ZONES = (
    {"id": "mobile", "kind": "icr", "name": "Mobile", "boxes": 10, "charset": "digits", "format": "full", "rect": [100, 800, 500, 50]},
    {"id": "date", "kind": "icr", "name": "Date", "boxes": 8, "charset": "digits", "format": "date-dmy", "rect": [100, 900, 400, 50]},
    {"id": "class", "kind": "icr", "name": "Class", "boxes": 1, "charset": "digits", "format": "class", "rect": [650, 500, 70, 60]},
    {"id": "code", "kind": "icr", "name": "Code", "boxes": 4, "charset": "alnum", "format": "full", "rect": [100, 1000, 200, 50]},
    {"id": "safe", "kind": "icr", "name": "Safe", "boxes": 3, "charset": "digits", "format": "full", "rect": [650, 650, 180, 50]},
)
BOXED_ANSWERS = {"Mobile": "09876 543-21", "Date": "29/02/2000", "Class": "04", "Code": "ab-01"}
BOXED_EXPECTED = {"Mobile": "0987654321", "Date": "29022000", "Class": "4", "Code": "AB01"}


def _seed_boxed_run(root: Path, mixed: bool = False) -> Path:
    out = _seed_run(root)
    record = out / ".crator"
    zones = (list(ZONES) if mixed else []) + list(BOXED_ZONES)
    meta = normalize_crator({"zones": zones, "fields": [{
        "id": "q", "kind": "mcq", "name": "Question", "labels": ["Q1"],
        "origin": [100, 200], "rows": 1, "cols": 4,
        "bubble": [20, 20], "rowGap": 40, "colGap": 40,
    }]}, PAGE)
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    columns = (["Name", "Note"] if mixed else []) + [zone["name"] for zone in BOXED_ZONES] + ["Q1"]
    summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
    summary["columns"] = columns
    if not mixed:
        summary.pop("handwriting")
        (record / "handwriting.jsonl").unlink()
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    rows = [json.loads(line) for line in (record / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    for index, row in enumerate(rows):
        row["values"] = {column: "" for column in columns}
        row["values"].update({"Mobile": "9000000000", "Date": "31022000", "Class": "7", "Code": "ZZ99", "Safe": "123", "Q1": "A"})
        flagged = ["Mobile", "Date", "Class", "Code"] if index == 0 else ["Mobile"] if index == 2 else []
        row["issues"] = [issue(column, "icr_low") for column in flagged]
        if index == 0:
            row["issues"].extend([issue("Date", "icr_date"), issue("Mobile", "incomplete")])
        row["status"] = "review" if row["issues"] else "ok"
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return out


@pytest.mark.parametrize("mixed", [False, True])
def test_boxed_ai_selection_api_exports_evaluate_and_undo(client, tmp_path, monkeypatch, fake_ai_worker, mixed):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps(BOXED_ANSWERS))
    out = _seed_boxed_run(tmp_path, mixed)
    original = (out / ".crator" / "sheets.jsonl").read_bytes()
    run = _open(client, out)
    corrections = {"Mobile": "teacher mobile", **({"Name": "teacher name"} if mixed else {})}
    response = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "values": corrections}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert (summary["handwriting"]["unsureBoxes"], summary["handwriting"]["unsureSheets"]) == (5 if mixed else 4, 1)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv", "xlsx"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    job = _finish(client, started.json()["id"])
    assert job["state"] == "done", job
    calls = json.loads((out / ".crator" / "ai-unsure-calls.json").read_text(encoding="utf-8"))
    assert len(calls) == 1  # handwriting and combs share the same request
    assert calls[0]["crops"] == (5 if mixed else 4)
    assert set(calls[0]["fields"]) == set(BOXED_EXPECTED) | ({"Name"} if mixed else set())
    for zone in BOXED_ZONES:
        if zone["name"] in BOXED_EXPECTED:
            assert BoxedAiField.from_zone(zone).hint in calls[0]["hints"]
    rows = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]
    assert {column: rows[0]["values"][column] for column in BOXED_EXPECTED} == BOXED_EXPECTED
    assert rows[0]["issues"] == []
    assert rows[0]["values"]["Safe"] == "123"  # unflagged field on a selected sheet
    assert rows[1]["values"]["Mobile"] == "9000000000"  # confident sheet never sent
    assert rows[2]["values"]["Mobile"] == "teacher mobile"  # corrected sheet never sent
    assert (out / ".crator" / "sheets.jsonl").read_bytes() == original
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert summary["handwriting"].get("unsureBoxes", 0) == 0
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert (reading["sheetsRead"], reading["boxesReplaced"]) == (1, 5 if mixed else 4)

    from src.generic.export import build_outputs
    import openpyxl

    access_rows = []
    def access_export(csv_path):
        with open(csv_path, encoding="utf-8-sig", newline="") as handle:
            access_rows.extend(csv.DictReader(handle))
        return SimpleNamespace(ok=True, accdb_path=out / "results.accdb")
    monkeypatch.setattr("src.tools.access_export.export_csv_to_access", access_export)
    files = build_outputs(out, formats=["csv", "xlsx", "accdb"])
    assert access_rows[0]["Mobile"] == BOXED_EXPECTED["Mobile"]
    workbook = openpyxl.load_workbook(files["xlsx"], read_only=True)
    table = list(workbook.worksheets[0].values)
    assert table[1][table[0].index("Mobile")] == BOXED_EXPECTED["Mobile"]
    workbook.close()
    from src.scoring.pipeline import run_evaluation, RESULT_FILE

    evaluated = run_evaluation(out, formats=["csv"])
    assert evaluated["paths"]["csv"]
    result = json.loads((out / ".crator" / RESULT_FILE).read_text(encoding="utf-8"))
    assert result["students"][0]["values"]["Mobile"] == BOXED_EXPECTED["Mobile"]

    correction = client.post("/api/runs/sheets/bulk", json={"dir": run, "items": [0], "action": "set", "values": {"Mobile": "teacher later"}}, headers=ORIGIN)
    assert correction.status_code == 200, correction.text
    assert client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"][0]["values"]["Mobile"] == "teacher later"
    undo = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": correction.json()["undo"]}, headers=ORIGIN)
    assert undo.status_code == 200, undo.text
    assert client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"][0]["values"]["Mobile"] == BOXED_EXPECTED["Mobile"]
    history = [json.loads(line) for line in (out / ".crator" / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert history[-2]["from"] == BOXED_EXPECTED["Mobile"]
    assert history[-1]["to"] == BOXED_EXPECTED["Mobile"]


@pytest.mark.parametrize("answers,accepted", [
    ({"Mobile": "123", "Date": "31/02/2000", "Class": "13", "Code": "ABCDE"}, {}),
    ({"Mobile": "098765432X", "Date": "", "Class": "IV", "Code": "AB?1"}, {}),
    (BOXED_ANSWERS, BOXED_EXPECTED),
])
def test_boxed_invalid_ai_answers_keep_offline_values_and_flags(client, tmp_path, monkeypatch, fake_ai_worker, answers, accepted):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps(answers))
    out = _seed_boxed_run(tmp_path)
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    row = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"][0]
    for column, original in {"Mobile": "9000000000", "Date": "31022000", "Class": "7", "Code": "ZZ99"}.items():
        assert row["values"][column] == accepted.get(column, original)
        assert any(item["code"] == "icr_low" and item.get("col") == column for item in row["issues"]) == (column not in accepted)


@pytest.mark.parametrize("zone,answer,expected", [
    ({"boxes": 10, "format": "full"}, "01234 567-89", "0123456789"),
    ({"boxes": 10, "format": "full"}, "12345", None),
    ({"boxes": 10, "format": "full"}, "012345678X", None),
    ({"boxes": 10, "format": "full"}, "+1234567890", None),
    ({"boxes": 10}, "0012", "0012"),
    ({"boxes": 2}, "123", None),
    ({"boxes": 4, "charset": "letters", "format": "full"}, "a b-cd", "ABCD"),
    ({"boxes": 4, "charset": "letters", "format": "full"}, "AB12", None),
    ({"boxes": 4, "charset": "alnum", "format": "full"}, "a1-b2", "A1B2"),
    ({"boxes": 8, "format": "date-dmy"}, "29.02.2000", "29022000"),
    ({"boxes": 8, "format": "date-mdy"}, "02/29/2000", "02292000"),
    ({"boxes": 8, "format": "date-ymd"}, "2000-02-29", "20000229"),
    ({"boxes": 6, "format": "date-dmy"}, "29/02/00", "290200"),
    ({"boxes": 6, "format": "date-mdy"}, "02/29/00", "022900"),
    ({"boxes": 6, "format": "date-ymd"}, "00/02/29", "000229"),
    ({"boxes": 8, "format": "date-dmy"}, "29/02/2001", None),
    ({"boxes": 8, "format": "date-dmy"}, "31/04/2000", None),
    ({"boxes": 8, "format": "date-dmy"}, "00/01/2000", None),
    ({"boxes": 8, "format": "date-dmy"}, "01/13/2000", None),
    ({"boxes": 8, "format": "date-dmy"}, "29/02/00", None),
    ({"boxes": 1, "format": "class"}, "04", "4"),
    ({"boxes": 1, "format": "class"}, "12", "12"),
    ({"boxes": 1, "format": "class"}, "13", None),
    ({"boxes": 1, "format": "class"}, "0", None),
    ({"boxes": 1, "format": "class"}, "4th", None),
    ({"boxes": 3, "format": "class"}, "012", "012"),
    ({"boxes": 4, "format": "date-dmy"}, "0123", "0123"),
    ({"boxes": 2}, "", None),
    ({"boxes": 2}, " - / ", None),
    ({"boxes": 2}, "１２", None),
    ({"boxes": 2}, 12, None),
])
def test_boxed_ai_normalization(zone, answer, expected):
    assert BoxedAiField.from_zone(zone).normalize(answer) == expected


@pytest.mark.parametrize("zone,hint", [
    ({"boxes": 10, "format": "full"}, "10 handwritten digits, one per box; answer only the digits, no spaces or separators"),
    ({"boxes": 8, "format": "date-dmy"}, "8 handwritten digits, one per box forming a real calendar date in DDMMYYYY order; answer only the digits, no spaces or separators"),
    ({"boxes": 6, "format": "date-ymd"}, "6 handwritten digits, one per box forming a real calendar date in YYMMDD order; answer only the digits, no spaces or separators"),
    ({"boxes": 4, "charset": "letters", "format": "full"}, "4 handwritten letters A-Z, one per box; answer only the uppercase letters, no spaces or separators"),
    ({"boxes": 4, "charset": "alnum"}, "1 to 4 handwritten characters A-Z and 0-9, one per box; answer only the uppercase letters and digits, no spaces or separators"),
    ({"boxes": 1, "format": "class"}, "Handwritten class in one box (1-12, possibly written as 04, 4th, IV or 4A); answer only the class number from 1 to 12, no leading zero or section letter"),
])
def test_boxed_ai_exact_hints(zone, hint):
    assert BoxedAiField.from_zone(zone).hint == hint


def test_boxed_ai_crops_match_offline_reader():
    from src.generic.handwriting import ai_zone_crops
    from src.generic.icr import crop_comb

    image = np.arange(1000 * 1400, dtype=np.uint8).reshape(1400, 1000)
    matrix = np.array([[1, 0.05, 20], [0.02, 1, 10], [0.00002, 0, 1]], dtype=np.float64)
    for zone, crop in zip(BOXED_ZONES, ai_zone_crops(image, matrix, BOXED_ZONES, PAGE)):
        expected, _nominal = crop_comb(image, matrix, zone["rect"], zone["boxes"])
        np.testing.assert_array_equal(crop, expected)


@pytest.mark.parametrize("checkpoint", [False, True])
def test_normal_reread_carries_boxed_ai_values_and_validation(tmp_path, monkeypatch, checkpoint):
    from src.generic import handwriting
    from src.generic.runstore import load_run

    out = _seed_boxed_run(tmp_path, mixed=True)
    record = out / ".crator"
    rows = handwriting.read_rows(record / handwriting.FINAL_FILE)
    if checkpoint:
        (record / handwriting.CHECKPOINT_FILE).write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    rows[0]["values"].update(BOXED_EXPECTED)
    rows[0]["aiBoxed"] = list(BOXED_EXPECTED)
    (record / handwriting.FINAL_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    monkeypatch.setattr(handwriting, "discover_sheets", lambda *_: [tmp_path / "inputs" / "S0.jpg"])
    monkeypatch.setattr(handwriting._Aligner, "align", lambda *_: (np.full((1400, 1000), 255, np.uint8), np.eye(3)))
    class Reader:
        processes = 0
        def __init__(self, *_): pass
        def crops(self, *_): return []
        def submit(self, *_):
            from concurrent.futures import Future
            future = Future()
            future.set_result([])
            return future
        def values(self, *_): return ({"Name": "reread", "Note": "reread"}, [], [])
        def close(self): pass
    monkeypatch.setattr(handwriting, "LocalZoneReader", Reader)
    handwriting.run_handwriting_extraction(tmp_path / "inputs", record, record / "template" / "template.json", engine="local", info_threads=1, local_processes=0)
    row = load_run(out)[1][0]
    assert {column: row["values"][column] for column in BOXED_EXPECTED} == BOXED_EXPECTED
    assert not any(item.get("col") in BOXED_EXPECTED for item in row["issues"])


def test_teacher_corrected_boxed_field_is_excluded_on_selected_sheet(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps(BOXED_ANSWERS))
    out = _seed_boxed_run(tmp_path)
    run = _open(client, out)
    for index in (0, 2):
        changed = client.post("/api/runs/sheet/edit", json={"dir": run, "i": index, "values": {"Mobile": "teacher mobile"}}, headers=ORIGIN)
        assert changed.status_code == 200, changed.text
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert (summary["handwriting"]["unsureBoxes"], summary["handwriting"]["unsureSheets"]) == (3, 1)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    calls = json.loads((out / ".crator" / "ai-unsure-calls.json").read_text(encoding="utf-8"))
    assert len(calls) == 1 and set(calls[0]["fields"]) == {"Date", "Class", "Code"}
    rows = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]
    assert rows[0]["values"]["Mobile"] == "teacher mobile"
    written = json.loads((out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8"))
    assert "Mobile" not in written["values"]
