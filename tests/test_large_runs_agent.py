"""Large runs through the agent (ADR-056): Start answers before the sheets are listed and Stop works meanwhile, leaving
nothing behind; the batch is in Results once its sheets are read; a finish that fails names its step, the batch stays,
and Save result files (a job with progress) writes the files; the quiet log and the growing-log reader."""

import json
import logging
import shutil
import threading
import time
from pathlib import Path

import pytest

from agent.log_filters import QuietPolling
from agent.log_follow import LastMatch
from src.generic import finish, sheet_list
from src.generic.result_files import BATCHES_FOLDER
from tests.test_bundle_batches import _bundles, _copies_done, _session, _start
from tests.test_generic_api import _wait_done
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


def _status(client, session_id):
    return client.get(f"/session/{session_id}/status").json()


def test_start_answers_before_the_sheets_are_listed_and_says_so(client, tmp_path, monkeypatch):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    release = threading.Event()
    real = sheet_list.list_sheets

    def slow(*args, **kwargs):
        kwargs["progress"](1234)
        assert release.wait(30)
        return real(*args, **kwargs)

    monkeypatch.setattr(sheet_list, "list_sheets", slow)
    session_id = _session(client)
    started = time.perf_counter()
    response = _start(client, session_id, scans, root)
    assert response.status_code == 200 and response.json()["preparing"] is True and time.perf_counter() - started < 5
    status = _status(client, session_id)
    assert status["state"] == "running" and status["omrState"] == "preparing"
    assert status["progress"]["message"].startswith("Finding sheets")
    release.set()
    done = _wait_done(client, session_id)
    assert done["state"] == "done" and done["counts"]["total"] == 2
    summary = json.loads((root / BATCHES_FOLDER / "E2_M5" / ".crator" / "run.json").read_text(encoding="utf-8"))
    assert summary["runId"] == response.json()["runId"] == done["runId"]
    assert finish.read_finish(root / BATCHES_FOLDER / "E2_M5")["state"] == "done"


def test_stop_while_the_sheets_are_listed_leaves_nothing(client, tmp_path, monkeypatch):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    root.mkdir()
    real = sheet_list.list_sheets

    def endless(*args, **kwargs):
        while not kwargs["stop"]():
            kwargs["progress"](7)
            time.sleep(0.02)
        return real(*args, **kwargs)  # its own stop() ends it

    monkeypatch.setattr(sheet_list, "list_sheets", endless)
    session_id = _session(client)
    assert _start(client, session_id, scans, root, compressJpg="true").status_code == 200
    assert client.post(f"/session/{session_id}/stop", headers=ORIGIN).json()["state"] == "stopped"
    final = _wait_done(client, session_id)
    assert final["state"] == "stopped"
    assert list(root.iterdir()) == []  # no batch folder, no record, no JPG folder
    assert _copies_done(client, session_id)["state"] == "stopped"


def test_a_failed_finish_names_its_step_and_save_result_files_writes_them(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "2. Output"
    root.mkdir()
    (root / "CSV").write_text("a file where the CSV folder goes", encoding="utf-8")  # the CSV cannot be written
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200
    done = _wait_done(client, session_id)
    batch = root / BATCHES_FOLDER / "E2"
    assert done["state"] == "done" and done["finishError"]["step"] == "files"
    assert "The result files were not written (writing the result files)" in done["warnings"][0]
    assert "Save result files" in done["warnings"][0]
    runs = client.get("/api/runs").json()["runs"]
    assert any(Path(run["dir"]) == batch.resolve() for run in runs)  # in Results all the same
    summary = client.get("/api/runs/summary", params={"dir": str(batch)}).json()
    assert summary["finish"]["state"] == "failed" and summary["finish"]["step"] == "files"
    assert len(client.get("/api/runs/sheets", params={"dir": str(batch)}).json()["sheets"]) == 2
    (root / "CSV").unlink()
    job = client.post("/api/runs/export", json={"dir": str(batch), "formats": ["csv", "xlsx"], "background": True}, headers=ORIGIN).json()["job"]
    for _ in range(300):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert job["state"] == "done", job
    assert Path(job["result"]["files"]["csv"]).is_file() and Path(job["result"]["files"]["xlsx"]).is_file()
    assert client.get("/api/runs/summary", params={"dir": str(batch)}).json()["finish"]["state"] == "done"


def test_after_run_is_called_once_at_the_very_end_with_the_outcome(client, tmp_path, monkeypatch):
    from agent import run_end

    calls = []

    def hook(batch_dir, run_id, scans_dir, choice, outcome, wait_for):
        written = finish.read_finish(batch_dir) or {}
        calls.append((Path(batch_dir).name, run_id, Path(scans_dir), choice, outcome, wait_for(), written.get("state")))

    def wait_for_calls(count):
        for _ in range(200):
            if len(calls) >= count:
                return
            time.sleep(0.05)

    run_end.set_after_run(hook)
    try:
        scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
        root = tmp_path / "2. Output"
        session_id = _session(client)
        run_id = _start(client, session_id, scans, root).json()["runId"]
        assert _wait_done(client, session_id)["state"] == "done"
        wait_for_calls(1)
        # The finish exited 0 and the batch is registered before the hook: its files are written.
        assert calls == [("E2", run_id, scans, None, "done", True, "done")]

        real = sheet_list.list_sheets

        def endless(*args, **kwargs):
            while not kwargs["stop"]():
                time.sleep(0.02)
            return real(*args, **kwargs)

        monkeypatch.setattr(sheet_list, "list_sheets", endless)
        session_id = _session(client)
        run_id = _start(client, session_id, scans, tmp_path / "3. Output").json()["runId"]
        client.post(f"/session/{session_id}/stop", headers=ORIGIN)
        assert _wait_done(client, session_id)["state"] == "stopped"
        wait_for_calls(2)
        assert len(calls) == 2 and calls[1][1] == run_id and calls[1][4] == "stopped" and calls[1][6] is None
    finally:
        run_end.set_after_run(None)


def test_a_finish_killed_part_way_reads_as_interrupted(tmp_path):
    record = tmp_path / "E2" / ".crator"
    record.mkdir(parents=True)
    finish.write_finish_state(tmp_path / "E2", {"state": "running", "step": "files", "pid": 999999999})
    assert finish.finish_state(tmp_path / "E2")["state"] == "interrupted"
    finish.write_finish_state(tmp_path / "E2", {"state": "running", "step": "files", "pid": __import__("os").getpid()})
    assert finish.finish_state(tmp_path / "E2")["state"] == "running"


def test_the_log_leaves_out_successful_polls_only():
    quiet = QuietPolling()

    def record(path, status=200, method="GET", name="uvicorn.access"):
        return logging.LogRecord(name, logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", method, path, "1.1", status), None)

    assert not quiet.filter(record("/session/abc/status"))
    assert not quiet.filter(record("/health"))
    assert not quiet.filter(record("/api/jobs/12ab?x=1"))
    assert quiet.filter(record("/session/abc/status", status=500))
    assert quiet.filter(record("/session/abc/run", method="POST"))
    assert quiet.filter(record("/api/runs/summary"))
    assert quiet.filter(record("/session/abc/status", name="uvicorn.error"))


def test_the_last_progress_line_is_read_as_the_log_grows(tmp_path):
    from agent.app import CONTACT_PROGRESS_PATTERN

    log = tmp_path / "contact_run.log"
    follow = LastMatch(CONTACT_PROGRESS_PATTERN)
    assert follow.last(log) is None
    log.write_text("".join(f"CRATOR_CONTACT_PROGRESS processed={k} total=9 failed=0 status=success file=s{k}.jpg\n" for k in range(1, 4)), encoding="utf-8")
    assert follow.last(log)[:3] == ("3", "9", "0")
    with log.open("a", encoding="utf-8") as handle:
        handle.write("CRATOR_CONTACT_PROGRESS processed=4 total=9 failed=1 status=error")  # half a line
    assert follow.last(log)[:3] == ("4", "9", "1")
    with log.open("a", encoding="utf-8") as handle:
        handle.write(" file=s4.jpg\nunrelated\n")
    assert follow.last(log)[:4] == ("4", "9", "1", "error")
    log.unlink()
    log.write_text("CRATOR_CONTACT_PROGRESS processed=1 total=2 failed=0\n", encoding="utf-8")  # a new run's log
    assert follow.last(log)[:2] == ("1", "2")


def test_the_jpg_walk_finds_the_same_copies_without_resolving_every_file(tmp_path, monkeypatch):
    from src.tools import jpg_compressor

    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "B.JPG"], "EBDL002/part": ["c.jpeg"], "MBDL005": ["d.tif"], "": ["loose.jpeg"]})
    (scans / "notes.txt").write_text("x", encoding="utf-8")
    dest = tmp_path / "2. Output" / "Compressed Files"
    tasks = jpg_compressor.get_compression_tasks(scans, dest, loose_into="1. Input")
    names = sorted(Path(source).name for source, _target in tasks)
    assert names == ["B.JPG", "a.jpeg", "c.jpeg", "d.tif", "loose.jpeg"]
    assert all(Path(target).is_relative_to(dest) for _source, target in tasks)
    resolved = []
    real = Path.resolve
    monkeypatch.setattr(Path, "resolve", lambda self, *a, **k: resolved.append(self.name) or real(self, *a, **k))
    assert jpg_compressor.get_compression_tasks(scans, dest, loose_into="1. Input") == tasks
    assert not set(resolved) & set(names)  # folders are resolved, files are not
    skipped = jpg_compressor.get_compression_tasks(scans, dest, loose_into="1. Input", skip_dir=lambda path: path.name == "MBDL005")
    assert sorted(Path(source).name for source, _t in skipped) == ["B.JPG", "a.jpeg", "c.jpeg", "loose.jpeg"]
