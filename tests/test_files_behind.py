"""Review F1: a change made in Results while the batch's result files are being written is kept and never reported as
failed. The record says what the files do not show yet (finish.note_files_behind, durable), the files are written by a
job that waits for the other writer with a truthful line, and the note goes only with a write that shows the change:
the Intelligence switch, a column order, a handwriting reading (the unsure pass) and a Google batch's end."""

from __future__ import annotations

import threading
import time

import pytest

from src.generic import export, finish
from src.generic.result_files import BATCHES_FOLDER
from tests.test_ai_batch import fake_pack_worker, google, now_requests  # noqa: F401  (fixtures)
from tests.test_ai_unsure import _finish, _open, _seed_run, client as unsure_client, fake_ai_worker  # noqa: F401
from tests.test_bundle_batches import _bundles, _session, _start
from tests.test_generic_api import _wait_done
from tests.test_overlay import make_record
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


class Holder:
    """Another writer of a batch's result files (the run's finish, a files job, a second window) for a while."""

    def __init__(self, folder):
        self.folder, self.release, self.held = folder, threading.Event(), threading.Event()
        self.thread = threading.Thread(target=self._hold, daemon=True)

    def _hold(self):
        with finish.files_lock(self.folder):
            self.held.set()
            self.release.wait(120)

    def __enter__(self):
        self.thread.start()
        assert self.held.wait(10)
        return self

    def __exit__(self, *_exc):
        self.release.set()
        self.thread.join(30)


def test_a_change_is_noted_until_a_write_that_shows_it(tmp_path, monkeypatch):
    out = make_record(tmp_path, 30, 31, "part")
    assert finish.files_behind(out) is None
    finish.note_files_behind(out, "the Intelligence switch (now off)")
    finish.note_files_behind(out, "the new column order")
    finish.note_files_behind(out, "the Intelligence switch (now off)")  # named once, the latest last
    assert finish.files_behind(out)["what"] == ["the new column order", "the Intelligence switch (now off)"]
    export.build_outputs(out, formats=["csv"])
    assert finish.files_behind(out) is None
    # A change made while the files are written is not in them: still noted after that write.
    real = finish._write_result_files

    def writing(*args, **kwargs):
        finish.note_files_behind(out, "corrections made while the result files were being written")
        return real(*args, **kwargs)

    monkeypatch.setattr(finish, "_write_result_files", writing)
    export.build_outputs(out, formats=["csv"])
    assert finish.files_behind(out)["what"] == ["corrections made while the result files were being written"]
    monkeypatch.setattr(finish, "_write_result_files", real)
    # A CSV another program holds keeps its old contents: the files still do not show the change.
    monkeypatch.setattr(finish, "_write_result_files", lambda *a, **k: dict(real(*a, **k), fileWarnings=["E2.csv is open in another program"]))
    export.build_outputs(out, formats=["csv"], keep_locked=True)
    assert finish.files_behind(out) is not None
    monkeypatch.setattr(finish, "_write_result_files", real)
    export.build_outputs(out, formats=["csv"])
    assert finish.files_behind(out) is None


def _batch(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200
    assert _wait_done(client, session_id)["state"] == "done"
    return root / BATCHES_FOLDER / "E2", root / "CSV" / "E2_2.csv"


def _job(client, job_id, until, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if until(job):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job: {job}")


def test_the_intelligence_switch_and_a_column_order_while_the_files_are_being_written(client, tmp_path):
    batch, csv = _batch(client, tmp_path)
    dir_ = str(batch)
    with Holder(batch):
        before = csv.stat().st_mtime_ns
        answer = client.post("/api/runs/intelligence", json={"dir": dir_, "on": False, "background": True}, headers=ORIGIN)
        assert answer.status_code == 200, answer.text  # was 409 "could not be switched" with the switch made
        job = answer.json()["job"]
        waiting = _job(client, job["id"], lambda job: "Waiting: the result files of this batch are being written" in (job.get("message") or ""))
        assert waiting["state"] == "running"
        summary = client.get("/api/runs/summary", params={"dir": dir_}).json()
        assert summary["filesBehind"]["what"] == ["the Intelligence switch (now off)"]
        assert csv.stat().st_mtime_ns == before  # nothing written under the other writer
    done = _job(client, job["id"], lambda job: job["state"] in ("done", "error"))
    assert done["state"] == "done", done
    assert csv.stat().st_mtime_ns != before
    assert client.get("/api/runs/summary", params={"dir": dir_}).json()["filesBehind"] is None
    # Without a job (an older screen): the request waits for the other writer, then answers with the files.
    columns = client.get("/api/runs/summary", params={"dir": dir_}).json()["summary"]["columns"]
    with Holder(batch) as holder:
        answers = []
        asking = threading.Thread(target=lambda: answers.append(client.post(
            "/api/runs/columns", json={"dir": dir_, "columns": list(reversed(columns))}, headers=ORIGIN)))
        asking.start()
        time.sleep(1.0)
        assert asking.is_alive()  # waiting, not refused
        assert client.get("/api/runs/summary", params={"dir": dir_}).json()["filesBehind"]["what"] == ["the new column order"]
        holder.release.set()
        asking.join(60)
    assert answers[0].status_code == 200 and answers[0].json()["files"]["csv"], answers[0].text
    assert client.get("/api/runs/summary", params={"dir": dir_}).json()["filesBehind"] is None


def test_a_correction_made_while_the_files_are_being_written_is_said_after(client, tmp_path):
    batch, _csv = _batch(client, tmp_path)
    with Holder(batch):
        edit = client.post("/api/runs/sheet/edit", json={"dir": str(batch), "i": 0, "values": {}, "verified": True}, headers=ORIGIN)
        assert edit.status_code == 200, edit.text
    behind = client.get("/api/runs/summary", params={"dir": str(batch)}).json()["filesBehind"]
    assert behind["what"] == ["corrections made while the result files were being written"]


def test_a_reading_saved_while_the_files_are_being_written_is_not_a_failed_reading(unsure_client, tmp_path, monkeypatch, fake_ai_worker):
    """The unsure pass read and saved AI's values, then the files met another writer: the job failed and the screen said
    the reading failed (the user might pay for AI again). Now the job waits, says so, and ends done."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    out = _seed_run(tmp_path)
    run = _open(unsure_client, out)
    with Holder(out):
        started = unsure_client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
        assert started.status_code == 200, started.text
        waiting = _job(unsure_client, started.json()["id"], lambda job: "Waiting: the result files" in (job.get("message") or "") or job["state"] != "running")
        assert waiting["state"] == "running", waiting
        # AI's answers go into handwriting.jsonl under the files lock, after the other writer (WP-A's read of 0c27c16):
        # meanwhile whole under their own name, never only in a temporary file.
        assert list((out / ".crator").glob("handwriting.ai-answers-*.jsonl.merging"))
    job = _finish(unsure_client, started.json()["id"])
    assert job["state"] == "done" and job["result"]["files"]["csv"], job
    assert unsure_client.get("/api/runs/summary", params={"dir": run}).json()["filesBehind"] is None


def test_a_google_batch_whose_files_meet_another_writer_waits_and_ends_with_its_answers_kept(tmp_path, monkeypatch, google, now_requests, fake_pack_worker):
    """A Google batch's end wrote the result files without waiting: another writer made it fail after AI's answers were
    saved (and paid for). Now it waits for that writer ("Waiting: ..."), then writes, and the batch ends as it should."""
    from tests import test_ai_batch as gb

    with __import__("contextlib").ExitStack() as stack:
        batch_client = stack.enter_context(_ai_batch_client(tmp_path, monkeypatch))
        out = gb._seed(tmp_path)
        run = gb._open(batch_client, out)
        (out / "results.csv").unlink()
        assert batch_client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
        gb._until(batch_client, run, ("waiting",), check=True)
        with Holder(out):
            assert batch_client.post("/api/runs/ai-batch/cancel", json={"dir": run}, headers=ORIGIN).status_code == 200
            deadline = time.time() + 30
            while "Waiting: the result files" not in str((gb._batch(batch_client, run) or {}).get("message")):
                assert time.time() < deadline, gb._batch(batch_client, run)
                time.sleep(0.05)
            assert not (out / "results.csv").exists()
        batch = gb._until(batch_client, run, ("cancelled",))
        assert batch["filesWritten"] is True
        assert [row["Parent_Name"] for row in gb._csv(out)] == [reading["Parent_Name"] for reading in gb.READINGS]  # the offline readings


def _ai_batch_client(tmp_path, monkeypatch):
    """test_ai_batch's client fixture, as a context manager."""
    import contextlib

    from tests import test_ai_batch as gb

    @contextlib.contextmanager
    def made():
        generator = gb.client.__wrapped__(tmp_path, monkeypatch)
        try:
            yield next(generator)
        finally:
            next(generator, None)

    return made()
