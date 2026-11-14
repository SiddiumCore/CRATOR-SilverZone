"""Results screen, round 3: why sheets are flagged, and reading handwriting later.

Covers the ``handwriting`` block of ``GET /api/runs/summary`` (which handwriting
command the screen offers), ``POST /api/runs/handwriting`` with and without
``again`` (the worker is replaced by a tiny script, so nothing is read and
Gemini is never called), and the issue counts behind the filter chips.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.generic import runstore
from src.generic.fields import normalize_crator

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1000, 1400]
ROLL = {"id": "roll", "kind": "id", "role": "identity", "rows": 10, "cols": 3, "origin": [10, 10], "bubble": [20, 20], "gap": [30, 30]}
LOCAL_ZONE = {"id": "hw_name", "kind": "handwriting", "name": "Name", "engine": "local", "rect": [100, 600, 500, 80]}
GEMINI_ZONE = {"id": "hw_contact", "kind": "handwriting", "name": "Contact", "engine": "gemini", "rect": [100, 800, 500, 120], "outputs": [{"name": "Phone"}, {"name": "Email"}]}
CHECKPOINT = "handwriting.checkpoint.jsonl"
FINAL = "handwriting.jsonl"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def _seed_run(root: Path, zones=(LOCAL_ZONE,), count: int = 6) -> Path:
    """A run record like the runner writes. Sheet 1 has two multiple-mark
    questions, sheet 3 one; the last sheet could not be aligned (engine error)."""
    out = root / "seeded"
    folder = out / ".crator"
    (folder / "template").mkdir(parents=True)
    (root / "in").mkdir(exist_ok=True)
    crator = normalize_crator({"fields": [ROLL], "zones": list(zones)}, PAGE)
    columns = ["Q1", "Q2", "roll"] + [output["name"] for zone in crator["zones"] for output in zone["outputs"]]
    summary = {
        "format": 1,
        "app": "CRATOR",
        "created": "2026-10-04T08:00:00+00:00",
        "templateName": "Seed",
        "templateId": "seed",
        "inputDir": str(root / "in"),
        "outputDir": str(out),
        "columns": columns,
        "pageDimensions": PAGE,
        "counts": {"total": count, "ok": count - 3, "review": 2, "error": 1},
    }
    (folder / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (folder / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": crator}), encoding="utf-8")
    with (folder / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index in range(count):
            issues = []
            if index == 1:
                issues = [{"col": "Q1", "code": "multi", "msg": "Multiple marks: AB"}, {"col": "Q2", "code": "multi", "msg": "Multiple marks: CD"}]
            elif index == 3:
                issues = [{"col": "Q2", "code": "multi", "msg": "Multiple marks: BC"}]
            error = index == count - 1
            if error:
                issues = [{"col": "", "code": "no_markers", "msg": "Alignment markers not found"}]
            values = {column: "" for column in columns}
            if not error:
                values.update({"Q1": "A", "Q2": "B", "roll": str(100 + index)})
            row = {
                "i": index,
                "file": f"S{index:03d}.jpg",
                "rel": f"S{index:03d}.jpg",
                "path": str(root / "in" / f"S{index:03d}.jpg"),
                "folder": "in",
                "status": "error" if error else ("review" if issues else "ok"),
                "issues": issues,
                "values": values,
                "M": None if error else [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            }
            handle.write(json.dumps(row) + "\n")
    return out


def _rows(root: Path, count: int = 6, failed=(2,), label: str = "NAME") -> list:
    """Handwriting rows as the worker writes them; the last sheet cannot be aligned."""
    rows = []
    for index in range(count):
        error = ""
        if index == count - 1:
            error = "Alignment markers not found"
        elif index in failed:
            error = "The offline handwriting reader failed on this sheet"
        rows.append({"path": str(root / "in" / f"S{index:03d}.jpg"), "rel": f"S{index:03d}.jpg", "values": {} if error else {"Name": f"{label} {index}"}, "uncertain": [], "error": error})
    return rows


def _write_rows(path: Path, rows: list) -> str:
    text = "".join(json.dumps(row) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8")
    return text


def _open(client, out: Path) -> str:
    response = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["dir"]


def _summary(client, run: str) -> dict:
    response = client.get("/api/runs/summary", params={"dir": run})
    assert response.status_code == 200, response.text
    return response.json()


# ----------------------------------------------------------- summary block


def test_summary_has_no_handwriting_block_without_handwriting_zones(client, tmp_path):
    run = _open(client, _seed_run(tmp_path, zones=()))
    assert _summary(client, run)["handwriting"] is None


def test_summary_handwriting_block_follows_the_handwriting_file(client, tmp_path, monkeypatch):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    calls = []
    from src.generic import results_index

    original = results_index.handwriting_progress  # worked out from the batch's index (ADR-056 stage 2)

    def counting(index):
        calls.append(index)
        return original(index)

    monkeypatch.setattr(results_index, "handwriting_progress", counting)

    # Five sheets were read by the run (the last one could not be aligned): none has handwriting yet.
    # (choice / skipped: what processing chose; a run from before the handwriting choice has none.)
    assert _summary(client, run)["handwriting"] == {
        "zones": 1, "engines": ["local"], "read": False, "reader": "template", "aiBoxes": [], "total": 1, "offline": 1, "aiOnly": [],
        "choice": None, "skipped": [], "sheets": 0, "done": 0, "failed": 0, "missing": 5, "unsaved": 0, "updated": None,
    }

    final = out / ".crator" / FINAL
    _write_rows(final, _rows(tmp_path))
    block = _summary(client, run)["handwriting"]
    # Sheet 2 failed and can be retried; the unaligned last sheet is not counted.
    assert {key: block[key] for key in ("zones", "engines", "read", "sheets", "done", "failed", "missing", "unsaved")} == {
        "zones": 1, "engines": ["local"], "read": True, "sheets": 6, "done": 4, "failed": 1, "missing": 0, "unsaved": 0,
    }
    assert block["updated"] == pytest.approx(final.stat().st_mtime)
    worked_out = len(calls)
    # Asked again, or after an edit, it comes from the run cache.
    assert _summary(client, run)["handwriting"] == block
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, "values": {"Name": "Fixed"}}, headers=ORIGIN)
    assert edit.status_code == 200, edit.text
    assert _summary(client, run)["handwriting"] == block
    assert len(calls) == worked_out

    # A new handwriting file (a retry that worked) is picked up at once.
    _write_rows(final, _rows(tmp_path, failed=()))
    block = _summary(client, run)["handwriting"]
    assert block["read"] is True and block["sheets"] == 6 and block["done"] == 5 and block["failed"] == 0
    assert len(calls) == worked_out + 1


def test_summary_counts_the_sheets_a_stopped_reading_did_not_reach(client, tmp_path):
    """A reading that stops part-way leaves only its checkpoint (handwriting.jsonl is written at the end)."""
    out = _seed_run(tmp_path)
    run = _open(client, out)
    checkpoint = out / ".crator" / CHECKPOINT
    _write_rows(checkpoint, _rows(tmp_path)[:3])  # sheets 0 and 1 read, sheet 2 failed
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write('{"path": "half a line')  # the worker was stopped while writing
    block = _summary(client, run)["handwriting"]
    assert {key: block[key] for key in ("read", "sheets", "done", "failed", "missing", "unsaved")} == {"read": False, "sheets": 0, "done": 2, "failed": 1, "missing": 2, "unsaved": 2}

    # The checkpoint alone changing (handwriting.jsonl untouched) is picked up.
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write("\n" + json.dumps(_rows(tmp_path, failed=())[2]) + "\n")
    block = _summary(client, run)["handwriting"]
    assert (block["done"], block["failed"], block["missing"], block["unsaved"]) == (3, 0, 2, 3)

    # A finished pass whose checkpoint has newer reads than handwriting.jsonl (a retry that stopped).
    _write_rows(out / ".crator" / FINAL, _rows(tmp_path, failed=(2, 3)))
    _write_rows(checkpoint, _rows(tmp_path, failed=(2, 3)) + [_rows(tmp_path, failed=())[2]])
    block = _summary(client, run)["handwriting"]
    assert {key: block[key] for key in ("read", "done", "failed", "missing", "unsaved")} == {"read": True, "done": 4, "failed": 1, "missing": 0, "unsaved": 1}

    # A sheet the checkpoint lost (a half-written line) keeps its handwriting.jsonl row.
    _write_rows(out / ".crator" / FINAL, _rows(tmp_path, failed=()))
    _write_rows(checkpoint, _rows(tmp_path, failed=())[:4])
    block = _summary(client, run)["handwriting"]
    assert {key: block[key] for key in ("done", "failed", "missing", "unsaved")} == {"done": 5, "failed": 0, "missing": 0, "unsaved": 0}


def test_a_half_written_checkpoint_line_does_not_swallow_the_next_row(tmp_path):
    from src.generic.handwriting import end_partial_line, load_checkpoint

    checkpoint = tmp_path / CHECKPOINT
    end_partial_line(checkpoint)  # no file yet: nothing to do
    assert not checkpoint.exists()
    rows = _rows(tmp_path, failed=())
    checkpoint.write_text(json.dumps(rows[0]) + "\n" + '{"path": "half', encoding="utf-8")
    end_partial_line(checkpoint)
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(rows[1]) + "\n")
    assert len(load_checkpoint(checkpoint)) == 2
    before = checkpoint.read_bytes()
    end_partial_line(checkpoint)  # already ends with a new line
    assert checkpoint.read_bytes() == before


def test_summary_lists_both_handwriting_engines(client, tmp_path):
    run = _open(client, _seed_run(tmp_path, zones=(LOCAL_ZONE, GEMINI_ZONE)))
    block = _summary(client, run)["handwriting"]
    assert block["zones"] == 2 and block["engines"] == ["local", "gemini"] and block["read"] is False


def test_issue_counts_count_sheets_like_the_filtered_list(client, tmp_path):
    run = _open(client, _seed_run(tmp_path))
    summary = _summary(client, run)
    listed = client.get("/api/runs/sheets", params={"dir": run, "issue": "multi"}).json()["total"]
    # Sheet 1 has two multiple-mark questions and sheet 3 one: two sheets.
    assert listed == 2 and summary["issueCounts"]["multi"] == 2
    assert summary["issueCounts"]["no_markers"] == 1
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q1": "B"}}, headers=ORIGIN)
    assert edit.json()["issueCounts"]["multi"] == 2  # Q2 still has two marks
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q2": "C"}}, headers=ORIGIN)
    assert edit.json()["issueCounts"]["multi"] == 1


# ------------------------------------------------- reading handwriting later

FAKE_WORKER = r"""
import json, os, pathlib, sys, time
out, plan = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text(encoding="utf-8"))
checkpoint = out / "handwriting.checkpoint.jsonl"
seen = checkpoint.read_text(encoding="utf-8") if checkpoint.is_file() else None
(out / "seen.json").write_text(json.dumps({"checkpoint": seen}), encoding="utf-8")
rows = plan["rows"]
if plan["mode"] == "ok":
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows))
    temp = out / "handwriting.jsonl.tmp"
    temp.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    os.replace(temp, out / "handwriting.jsonl")
    sys.exit(0)
with checkpoint.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(rows[0]) + "\n")
if plan["mode"] == "fail":
    sys.exit(1)
(out / "started").write_text("1", encoding="utf-8")
time.sleep(60)
"""


@pytest.fixture()
def worker(tmp_path, monkeypatch):
    """Replaces the handwriting worker process with FAKE_WORKER (a real child process)."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    plan_path = tmp_path / "plan.json"
    commands = []

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        commands.append(list(command))
        out = command[command.index("--outputDir") + 1]
        return real_popen([sys.executable, "-c", FAKE_WORKER, out, str(plan_path)], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)

    def plan(mode: str, rows: list) -> None:
        plan_path.write_text(json.dumps({"mode": mode, "rows": rows}), encoding="utf-8")

    plan.commands = commands  # type: ignore[attr-defined]
    return plan


def _start(client, run: str, **body):
    return client.post("/api/runs/handwriting", json={"dir": run, "formats": ["csv"], **body}, headers=ORIGIN)


def _finish(client, job_id: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    job = {}
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"job did not finish: {job}")


def _seen(out: Path):
    return json.loads((out / ".crator" / "seen.json").read_text(encoding="utf-8"))["checkpoint"]


def test_retry_keeps_the_checkpoint_so_only_missing_sheets_are_read(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    old = _write_rows(out / ".crator" / CHECKPOINT, _rows(tmp_path))
    _write_rows(out / ".crator" / FINAL, _rows(tmp_path))
    assert _summary(client, run)["handwriting"]["failed"] == 1
    worker("ok", _rows(tmp_path, failed=()))
    response = _start(client, run)
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _seen(out) == old
    assert "--handwritingOnly" in worker.commands[0]
    block = _summary(client, run)["handwriting"]
    assert block["read"] is True and block["failed"] == 0


def test_retry_after_processing_starts_from_the_rows_already_read(client, tmp_path, worker):
    """Handwriting read during processing leaves no checkpoint in .crator: the rows are the starting point."""
    out = _seed_run(tmp_path)
    run = _open(client, out)
    final = _write_rows(out / ".crator" / FINAL, _rows(tmp_path))
    worker("ok", _rows(tmp_path, failed=()))
    response = _start(client, run)
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _seen(out) == final


def test_continue_after_a_stopped_reading_resumes_from_the_checkpoint(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    partial = _write_rows(out / ".crator" / CHECKPOINT, _rows(tmp_path)[:3])
    worker("ok", _rows(tmp_path, failed=()))
    response = _start(client, run)
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _seen(out) == partial  # resumed: neither replaced by handwriting.jsonl nor moved aside
    block = _summary(client, run)["handwriting"]
    assert {key: block[key] for key in ("read", "done", "failed", "missing", "unsaved")} == {"read": True, "done": 5, "failed": 0, "missing": 0, "unsaved": 0}


def test_reading_handwriting_rebuilds_every_result_file_the_batch_has(client, tmp_path, worker):
    """Only CSV is asked for, but the batch already has an Excel file: it is rebuilt too."""
    out = _seed_run(tmp_path)
    run = _open(client, out)
    (out / "seeded.xlsx").write_bytes(b"stale")
    worker("ok", _rows(tmp_path, failed=()))
    job = _finish(client, _start(client, run).json()["id"])
    assert job["state"] == "done", job
    assert set(job["result"]["files"]) >= {"csv", "xlsx"}
    assert (out / "seeded.xlsx").read_bytes()[:2] == b"PK"  # a real workbook again
    assert not (out / "seeded.accdb").exists()  # formats the batch does not have are not added


def test_read_again_moves_the_checkpoint_aside(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    _write_rows(record / CHECKPOINT, _rows(tmp_path))
    _write_rows(record / FINAL, _rows(tmp_path))
    new_rows = _rows(tmp_path, failed=(), label="AGAIN")
    worker("ok", new_rows)
    response = _start(client, run, again=True)
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _seen(out) is None  # nothing was skipped
    assert (record / FINAL).read_text(encoding="utf-8") == "".join(json.dumps(row) + "\n" for row in new_rows)
    assert (record / CHECKPOINT).read_text(encoding="utf-8") == "".join(json.dumps(row) + "\n" for row in new_rows)
    assert not (record / f"{CHECKPOINT}.previous").exists()
    sheets = {sheet["i"]: sheet for sheet in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert sheets[2]["values"]["Name"] == "AGAIN 2"


def test_read_again_puts_the_checkpoint_back_when_it_fails(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    old = _write_rows(record / CHECKPOINT, _rows(tmp_path))
    final = _write_rows(record / FINAL, _rows(tmp_path))
    worker("fail", _rows(tmp_path, failed=(), label="PARTIAL"))
    response = _start(client, run, again=True)
    job = _finish(client, response.json()["id"])
    assert job["state"] == "error" and "handwriting.log" in job["error"]
    assert _seen(out) is None
    assert (record / CHECKPOINT).read_text(encoding="utf-8") == old
    assert (record / FINAL).read_text(encoding="utf-8") == final
    assert not (record / f"{CHECKPOINT}.previous").exists()


def test_read_again_puts_the_checkpoint_back_when_cancelled(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    old = _write_rows(record / CHECKPOINT, _rows(tmp_path))
    final = _write_rows(record / FINAL, _rows(tmp_path))
    worker("hang", _rows(tmp_path, failed=(), label="PARTIAL"))
    job_id = _start(client, run, again=True).json()["id"]
    deadline = time.time() + 30
    while not (record / "started").exists():
        assert time.time() < deadline, "the worker did not start"
        time.sleep(0.05)
    assert client.post(f"/api/jobs/{job_id}/cancel", headers=ORIGIN).status_code == 200
    assert _finish(client, job_id)["state"] == "cancelled"
    assert (record / CHECKPOINT).read_text(encoding="utf-8") == old
    assert (record / FINAL).read_text(encoding="utf-8") == final
    assert not (record / f"{CHECKPOINT}.previous").exists()


def test_read_again_without_a_checkpoint_leaves_none_when_it_fails(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    final = _write_rows(record / FINAL, _rows(tmp_path))
    worker("fail", _rows(tmp_path, failed=()))
    assert _finish(client, _start(client, run, again=True).json()["id"])["state"] == "error"
    assert _seen(out) is None  # not started from the rows already read
    assert not (record / CHECKPOINT).exists()
    assert (record / FINAL).read_text(encoding="utf-8") == final


def test_read_again_flag_is_validated(client, tmp_path, worker):
    run = _open(client, _seed_run(tmp_path))
    response = _start(client, run, again="yes")
    assert response.status_code == 400 and "again" in response.json()["detail"]
    response = _start(client, _open(client, _seed_run(tmp_path / "plain", zones=())))
    assert response.status_code == 400 and "no handwriting zones" in response.json()["detail"]
