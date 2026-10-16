"""Results screen: acting on several sheets at once, and exporting a selection.

Covers ``POST /api/runs/sheets/bulk`` (verify / unverify / set / revert / undo),
``POST /api/runs/export-selected`` and ``GET /api/runs/sheets/files``, plus the
runstore guarantees behind them: one write of edits.json per action, one audit
line per change, validation shared with the single-sheet edit.
"""

from __future__ import annotations

import csv
import json
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.generic import runstore
from src.generic.fields import normalize_crator

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:5757"}
COLUMNS = ["Q1", "Q2", "Paper Type", "roll"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def edits_writes(monkeypatch):
    """Counts writes of edits.json (every edit path goes through _write_json_atomic)."""
    calls = []
    original = runstore._write_json_atomic

    def counting(path, payload):
        if Path(path).name == "edits.json":
            calls.append(path)
        return original(path, payload)

    monkeypatch.setattr(runstore, "_write_json_atomic", counting)
    return calls


def _seed_run(root: Path, count: int = 6) -> Path:
    """A run record like the runner writes: odd sheets need review (two marks on Q2)."""
    out = root / "seeded"
    folder = out / ".crator"
    (folder / "template").mkdir(parents=True)
    review = [index for index in range(count) if index % 2]
    summary = {
        "format": 1,
        "app": "CRATOR",
        "created": "2026-10-03T08:00:00+00:00",
        "templateName": "Seed",
        "templateId": "seed",
        "inputDir": str(root / "in"),
        "outputDir": str(out),
        "columns": COLUMNS,
        "pageDimensions": [1000, 1400],
        "counts": {"total": count, "ok": count - len(review), "review": len(review), "error": 0},
    }
    (folder / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    roll = {"id": "roll", "kind": "id", "role": "identity", "rows": 10, "cols": 3, "origin": [10, 10], "bubble": [20, 20], "gap": [30, 30]}
    template = {"pageDimensions": [1000, 1400], "crator": normalize_crator({"fields": [roll], "zones": []}, [1000, 1400])}
    (folder / "template" / "template.json").write_text(json.dumps(template), encoding="utf-8")
    with (folder / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index in range(count):
            issues = [{"col": "Q2", "code": "multi", "msg": "More than one bubble is marked"}] if index in review else []
            row = {
                "i": index,
                "file": f"S{index:03d}.jpg",
                "rel": f"S{index:03d}.jpg",
                "path": str(root / "in" / f"S{index:03d}.jpg"),
                "folder": "in",
                "status": "review" if issues else "ok",
                "issues": issues,
                "values": {"Q1": "A", "Q2": "BC" if issues else "B", "Paper Type": "00AA", "roll": str(100 + index)},
            }
            handle.write(json.dumps(row) + "\n")
    return out


def _open(client, out: Path) -> str:
    response = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["dir"]


def _bulk(client, run: str, action: str, **body):
    return client.post("/api/runs/sheets/bulk", json={"dir": run, "action": action, **body}, headers=ORIGIN)


def _sheets(client, run: str, **params) -> dict:
    response = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000, **params})
    assert response.status_code == 200, response.text
    return {sheet["i"]: sheet for sheet in response.json()["sheets"]}


def _audit(out: Path) -> list:
    path = out / ".crator" / "audit.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


# --------------------------------------------------------------- verify


def test_bulk_verify_and_unverify_write_once_and_audit_each_sheet(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)

    response = _bulk(client, run, "verify", items=[1, 3, 4])
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["matched"] == 3 and payload["changed"] == 3
    assert payload["undo"]
    # Counts the screen needs come back with the answer: sheets 1 and 3 no longer need review.
    assert payload["statusCounts"] == {"ok": 5, "review": 1, "error": 0}
    assert payload["reviewedCount"] == 3
    assert len(edits_writes) == 1
    audit = _audit(out)
    assert [(row["sheet"], row["verified"], row["via"]) for row in audit] == [
        ("S001.jpg", True, "bulk"),
        ("S003.jpg", True, "bulk"),
        ("S004.jpg", True, "bulk"),
    ]
    sheets = _sheets(client, run)
    assert [i for i, sheet in sheets.items() if sheet["verified"]] == [1, 3, 4]
    assert sheets[1]["status"] == "ok" and sheets[1]["issues"] == []
    # The run list (and so the sidebar badge) sees the new counts at once.
    listed = client.get("/api/runs").json()["runs"][0]
    assert listed["counts"]["review"] == 1

    # Verifying sheets that already are verified changes nothing: no write, no audit line.
    again = _bulk(client, run, "verify", items=[1, 3])
    assert again.status_code == 200 and again.json()["changed"] == 0 and again.json()["undo"] is None
    assert len(edits_writes) == 1 and len(_audit(out)) == 3

    unverified = _bulk(client, run, "unverify", items=[1, 3, 4, 5])
    assert unverified.status_code == 200
    assert unverified.json()["matched"] == 4 and unverified.json()["changed"] == 3
    assert len(edits_writes) == 2
    assert [row["verified"] for row in _audit(out)[3:]] == [False, False, False]
    sheets = _sheets(client, run)
    assert not any(sheet["verified"] for sheet in sheets.values())
    assert sheets[1]["status"] == "review"
    # Nothing is left behind in edits.json.
    assert runstore.read_edits(out) == {}


def test_bulk_by_filter_selects_on_the_server(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path, count=9)
    run = _open(client, out)
    response = _bulk(client, run, "verify", filter={"status": "review,error"})
    assert response.status_code == 200, response.text
    assert response.json()["matched"] == 4 and response.json()["changed"] == 4
    assert len(edits_writes) == 1
    assert {row["sheet"] for row in _audit(out)} == {"S001.jpg", "S003.jpg", "S005.jpg", "S007.jpg"}
    # A search filter works the same way as in the table (file name / identity).
    searched = _bulk(client, run, "set", filter={"q": "S002"}, values={"Paper Type": "00BB"})
    assert searched.status_code == 200 and searched.json()["matched"] == 1
    assert _sheets(client, run)[2]["values"]["Paper Type"] == "00BB"
    # The same filter lists the file names (copying a large selection).
    files = client.get("/api/runs/sheets/files", params={"dir": run, "issue": "edited"}).json()
    assert files["total"] == 5 and files["files"][0] == "S001.jpg" and files["items"] == [1, 2, 3, 5, 7]


# ------------------------------------------------------------------ set


def test_bulk_set_value_is_validated_like_a_single_edit(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    unknown = _bulk(client, run, "set", items=[0, 1], values={"Nope": "X"})
    assert unknown.status_code == 400 and unknown.json()["detail"] == "Unknown column: Nope"
    assert edits_writes == [] and not (out / ".crator" / "edits.json").exists()
    # A single edit refuses the same column with the same message.
    single = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, "values": {"Nope": "X"}}, headers=ORIGIN)
    assert single.status_code == 400 and single.json()["detail"] == "Unknown column: Nope"
    for bad in ({}, {"Q1": True}, {"Q1": ["A"]}, "Q1=A"):
        assert _bulk(client, run, "set", items=[0], values=bad).status_code == 400

    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "values": {"Paper Type": "00BB"}}, headers=ORIGIN)
    writes_before = len(edits_writes)
    response = _bulk(client, run, "set", items=[0, 1, 2, 3], values={"Paper Type": "  00BB  "})
    assert response.status_code == 200, response.text
    # Sheet 2 already shows 00BB: left as it is.
    assert response.json()["matched"] == 4 and response.json()["changed"] == 3
    assert len(edits_writes) == writes_before + 1
    sheets = _sheets(client, run)
    for index in (0, 1, 2, 3):
        assert sheets[index]["values"]["Paper Type"] == "00BB"
        assert "Paper Type" in sheets[index]["edited"]
    assert sheets[4]["values"]["Paper Type"] == "00AA"
    lines = [row for row in _audit(out) if row.get("via") == "bulk"]
    assert [(row["sheet"], row["from"], row["to"]) for row in lines] == [
        ("S000.jpg", "00AA", "00BB"),
        ("S001.jpg", "00AA", "00BB"),
        ("S003.jpg", "00AA", "00BB"),
    ]

    # Setting the flagged column clears its issue, exactly as a single edit does.
    fixed = _bulk(client, run, "set", items=[1, 3], values={"Q2": "B"})
    assert fixed.json()["statusCounts"]["review"] == 1


def test_single_edit_of_an_unchanged_value_adds_no_audit_line(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    first = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q2": "C"}}, headers=ORIGIN)
    assert first.status_code == 200, first.text
    assert first.json()["sheet"]["values"]["Q2"] == "C"
    assert first.json()["statusCounts"]["review"] == 2  # counts come back with every edit
    # Saving the same value again (autosave after Enter, a repeated request) is a no-op.
    again = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q2": "C"}}, headers=ORIGIN)
    assert again.status_code == 200
    assert len(edits_writes) == 1
    assert [(row["from"], row["to"]) for row in _audit(out)] == [("BC", "C")]
    assert client.post("/api/runs/sheet/edit", json={"dir": run, "i": "x", "values": {}}, headers=ORIGIN).status_code == 400
    assert client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "verified": "yes"}, headers=ORIGIN).status_code == 400


# --------------------------------------------------------------- revert


def test_bulk_revert_removes_reviewer_corrections(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q2": "C", "Q1": "D"}}, headers=ORIGIN)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "verified": True}, headers=ORIGIN)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 4, "values": {"Q1": "B"}}, headers=ORIGIN)
    writes_before, audit_before = len(edits_writes), len(_audit(out))

    response = _bulk(client, run, "revert", items=[0, 1, 2])
    assert response.status_code == 200, response.text
    assert response.json()["matched"] == 3 and response.json()["changed"] == 2  # sheet 0 had nothing to revert
    assert len(edits_writes) == writes_before + 1
    sheets = _sheets(client, run)
    assert sheets[1]["values"]["Q2"] == "BC" and sheets[1]["values"]["Q1"] == "A"
    assert sheets[1]["edited"] == [] and sheets[1]["status"] == "review"
    assert sheets[2]["verified"] is False
    assert sheets[4]["values"]["Q1"] == "B"  # not selected: untouched
    assert set(runstore.read_edits(out)) == {"S004.jpg"}
    lines = _audit(out)[audit_before:]
    assert all(row["via"] == "revert" for row in lines)
    assert {(row["sheet"], row.get("column"), row.get("from"), row.get("to")) for row in lines if "column" in row} == {
        ("S001.jpg", "Q1", "D", "A"),
        ("S001.jpg", "Q2", "C", "BC"),
    }
    assert [(row["sheet"], row["verified"]) for row in lines if "verified" in row] == [("S002.jpg", False)]


# ----------------------------------------------------------------- undo


def test_undo_puts_back_only_what_the_action_changed(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, "values": {"Paper Type": "00CC"}}, headers=ORIGIN)
    response = _bulk(client, run, "set", items=[0, 1], values={"Paper Type": "00BB"})
    token = response.json()["undo"]
    # A later correction on another column of the same sheet must survive the undo.
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q1": "C"}}, headers=ORIGIN)
    writes_before = len(edits_writes)

    undone = _bulk(client, run, "undo", undo=token)
    assert undone.status_code == 200, undone.text
    assert undone.json()["changed"] == 2 and undone.json()["undo"] is None
    assert len(edits_writes) == writes_before + 1
    sheets = _sheets(client, run)
    assert sheets[0]["values"]["Paper Type"] == "00CC"  # the earlier single edit is back
    assert sheets[1]["values"]["Paper Type"] == "00AA" and "Paper Type" not in sheets[1]["edited"]
    assert sheets[1]["values"]["Q1"] == "C"
    assert [(row["sheet"], row["from"], row["to"]) for row in _audit(out) if row.get("via") == "undo"] == [
        ("S000.jpg", "00BB", "00CC"),
        ("S001.jpg", "00BB", "00AA"),
    ]
    # An undo works once.
    assert _bulk(client, run, "undo", undo=token).status_code == 410
    assert _bulk(client, run, "undo", undo="made-up").status_code == 410

    verified = _bulk(client, run, "verify", items=[2, 3]).json()["undo"]
    assert _bulk(client, run, "undo", undo=verified).json()["changed"] == 2
    assert not any(sheet["verified"] for sheet in _sheets(client, run).values())

    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 5, "values": {"Q2": "C"}, "verified": True}, headers=ORIGIN)
    reverted = _bulk(client, run, "revert", items=[5]).json()["undo"]
    assert _sheets(client, run)[5]["values"]["Q2"] == "BC"
    _bulk(client, run, "undo", undo=reverted)
    restored = _sheets(client, run)[5]
    assert restored["values"]["Q2"] == "C" and restored["verified"] is True


def test_undo_keeps_a_newer_correction_of_the_same_cell(client, tmp_path):
    """FINDINGS F33: set Q1 = D on two sheets, correct one of them to B, then Undo: the B stays."""
    out = _seed_run(tmp_path)
    run = _open(client, out)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "values": {"Q1": "C"}}, headers=ORIGIN)
    token = _bulk(client, run, "set", items=[0, 1, 2], values={"Q1": "D"}).json()["undo"]
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, "values": {"Q1": "B"}}, headers=ORIGIN)
    # The same letter typed again later is a newer correction too.
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q1": "C"}}, headers=ORIGIN)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q1": "D"}}, headers=ORIGIN)

    undone = _bulk(client, run, "undo", undo=token)
    assert undone.status_code == 200 and undone.json()["changed"] == 1
    sheets = _sheets(client, run)
    assert sheets[0]["values"]["Q1"] == "B" and sheets[1]["values"]["Q1"] == "D"
    assert sheets[2]["values"]["Q1"] == "C"  # untouched since the bulk action: its earlier correction is back
    assert [(row["sheet"], row["from"], row["to"]) for row in _audit(out) if row.get("via") == "undo"] == [
        ("S002.jpg", "D", "C"),
    ]


def test_an_undo_record_without_what_was_written_puts_every_column_back(tmp_path):
    out = _seed_run(tmp_path)
    keys = [sheet["rel"] for sheet in runstore.load_run(out)[1][:2]]
    result = runstore.bulk_edit(out, keys, "set", {"Q1": "D"})
    assert set(result["after"]) == set(keys) and all(entry["values"]["Q1"]["v"] == "D" for entry in result["after"].values())
    runstore.save_edit(out, keys[0], values={"Q1": "B"})
    runstore.undo_bulk_edit(out, {"action": "set", "before": result["before"], "columns": ["Q1"]})
    assert [sheet["values"]["Q1"] for sheet in runstore.load_run(out)[1][:2]] == ["A", "A"]


# ----------------------------------------------------------- validation


def test_bulk_requests_are_validated(client, tmp_path, edits_writes):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    assert _bulk(client, run, "delete", items=[0]).status_code == 400
    assert _bulk(client, run, "verify").status_code == 400  # neither items nor filter
    assert _bulk(client, run, "verify", items="0,1").status_code == 400
    assert _bulk(client, run, "verify", items=[0, "x"]).status_code == 400
    assert _bulk(client, run, "verify", items=[True]).status_code == 400
    assert _bulk(client, run, "verify", items=[]).status_code == 400
    missing = _bulk(client, run, "verify", items=[0, 99])
    assert missing.status_code == 404 and "not in these results" in missing.json()["detail"]
    assert _bulk(client, run, "verify", filter={"q": "no such sheet"}).status_code == 400
    assert edits_writes == []
    # Duplicated sheet numbers count once.
    assert _bulk(client, run, "verify", items=[0, 0, 0]).json()["matched"] == 1
    # Unknown folders are refused like every other run endpoint, and so are foreign pages.
    other = _seed_run(tmp_path / "other")
    assert client.post("/api/runs/sheets/bulk", json={"dir": str(other), "action": "verify", "items": [0]}, headers=ORIGIN).status_code == 403
    assert client.post("/api/runs/export-selected", json={"dir": str(other), "items": [0]}, headers=ORIGIN).status_code == 403
    assert client.get("/api/runs/sheets/files", params={"dir": str(other)}).status_code == 403
    foreign = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": [1]}, headers={"Origin": "https://example.com"})
    assert foreign.status_code == 403
    # An undo token only works on its own results folder.
    token = _bulk(client, run, "verify", items=[1]).json()["undo"]
    other_run = _open(client, other)
    assert _bulk(client, other_run, "undo", undo=token).status_code == 410
    assert _bulk(client, run, "undo", undo=token).status_code == 200


def test_bulk_edit_on_many_sheets_is_one_write(tmp_path, edits_writes):
    out = _seed_run(tmp_path, count=300)
    refs = [f"S{index:03d}.jpg" for index in range(300)]
    started = time.perf_counter()
    result = runstore.bulk_edit(out, refs, "set", {"Paper Type": "00ZZ"})
    elapsed = time.perf_counter() - started
    assert result["changed"] == 300 and len(edits_writes) == 1
    assert len(_audit(out)) == 300
    assert all(sheet["values"]["Paper Type"] == "00ZZ" for sheet in result["sheets"])
    assert elapsed < 5
    # Nothing is written when one reference is wrong.
    with pytest.raises(KeyError):
        runstore.bulk_edit(out, refs[:3] + ["missing.jpg"], "verify")
    with pytest.raises(ValueError):
        runstore.bulk_edit(out, refs[:3], "explode")
    assert len(edits_writes) == 1


# --------------------------------------------------------------- export


def test_export_selected_writes_only_those_rows(client, tmp_path):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    client.post("/api/runs/sheet/edit", json={"dir": run, "i": 3, "values": {"Q2": "C"}}, headers=ORIGIN)
    response = client.post("/api/runs/export-selected", json={"dir": run, "items": [3, 1]}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["count"] == 2
    csv_path, xlsx_path = Path(payload["files"]["csv"]), Path(payload["files"]["xlsx"])
    assert csv_path.parent == out.resolve() and xlsx_path.parent == out.resolve()
    assert csv_path.is_file() and xlsx_path.is_file()
    assert "2 selected" in csv_path.name and csv_path.stem == xlsx_path.stem == payload["name"]
    rows = list(csv.DictReader(open(csv_path, encoding="utf-8-sig")))
    assert [row["File"] for row in rows] == ["S001.jpg", "S003.jpg"]  # run order
    assert rows[1]["Q2"] == "C" and "Edited: Q2" in rows[1]["Review Notes"]
    assert list(rows[0])[: len(COLUMNS) + 1] == ["File", *COLUMNS]
    # The full result files are not written by a selected export.
    assert not (out / "seeded.csv").exists()

    import openpyxl

    workbook = openpyxl.load_workbook(xlsx_path, read_only=True)
    assert workbook["Results"].max_row == 3
    info = {row[0]: row[1] for row in workbook["Run info"].iter_rows(values_only=True)}
    assert info["Selection"] == "2 of 6 sheets"
    workbook.close()

    # A second export never overwrites the first; a filter selection works too.
    again = client.post("/api/runs/export-selected", json={"dir": run, "filter": {"status": "review"}}, headers=ORIGIN).json()
    assert again["count"] == 2  # sheet 3 was corrected, so 1 and 5 still need review
    assert again["files"]["csv"] != payload["files"]["csv"] and Path(again["files"]["csv"]).is_file()
    assert [row["File"] for row in csv.DictReader(open(again["files"]["csv"], encoding="utf-8-sig"))] == ["S001.jpg", "S005.jpg"]
    assert Path(payload["files"]["csv"]).is_file()
    # The toast's "Open" goes through the existing open-path endpoint by file name.
    assert client.post("/api/runs/open-path", json={"dir": run, "which": "xlsx", "file": "../escape.xlsx"}, headers=ORIGIN).status_code == 404


# ------------------------------------------------------- real engine run


def _wait_done(client, session_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/session/{session_id}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            return status
        time.sleep(0.4)
    raise AssertionError(f"run did not finish: {status}")


def test_bulk_actions_on_a_real_run(client, tmp_path):
    folder = tmp_path / "sheets"
    folder.mkdir()
    shutil.copy(ROOT / "inputs" / "Input_1.jpeg", folder / "Input_1.jpeg")
    shutil.copy(ROOT / "inputs" / "Input_2.jpeg", folder / "Input_2.jpeg")
    output = tmp_path / "results"
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    started = client.post(
        f"/session/{session_id}/run",
        data={"templateId": "olympiad-50", "inputDirPath": str(folder), "outputDirPath": str(output),
            "numThreads": "2", "outputFormats": "csv"},
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    assert _wait_done(client, session_id)["state"] == "done"
    run = str(output)
    original = {sheet["file"]: sheet["values"]["Paper Type"] for sheet in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert "00BB" not in original.values()

    response = _bulk(client, run, "set", filter={}, values={"Paper Type": "00BB"})
    assert response.status_code == 200, response.text
    assert response.json()["matched"] == 2 and response.json()["changed"] == 2
    sheets = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]
    assert all(sheet["values"]["Paper Type"] == "00BB" and "Paper Type" in sheet["edited"] for sheet in sheets)
    verified = _bulk(client, run, "verify", items=[sheets[0]["i"]])
    assert verified.json()["reviewedCount"] == 2

    exported = client.post("/api/runs/export-selected", json={"dir": run, "items": [sheets[1]["i"]]}, headers=ORIGIN)
    assert exported.status_code == 200, exported.text
    rows = list(csv.DictReader(open(exported.json()["files"]["csv"], encoding="utf-8-sig")))
    assert len(rows) == 1 and rows[0]["File"] == sheets[1]["file"] and rows[0]["Paper Type"] == "00BB"
    # The full CSV is unchanged until the reviewer saves the result files.
    full = list(csv.DictReader(open(output / "results.csv", encoding="utf-8-sig")))
    assert {row["File"]: row["Paper Type"] for row in full} == original
    audit = _audit(output)
    assert [(row["from"], row["to"]) for row in audit if row.get("column") == "Paper Type"] == [(original[sheet["file"]], "00BB") for sheet in sheets]
