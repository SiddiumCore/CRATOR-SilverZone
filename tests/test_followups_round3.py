"""Round 3 follow-ups: what a result-file rebuild says about Access, following and
stopping a handwriting reading, "read again" keeping good values, a summary read
while the checkpoint is being written, downloads named in any script, and no
temporary files left by a stopped grading.

The handwriting worker is the tiny stand-in of ``test_results_round3`` (nothing
is read and Gemini is never called).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

import pytest

from src.scoring.pipeline import RESULT_FILE, remove_temp_files, run_evaluation, temp_file_paths
from tests.test_eval_round3 import _make_run
from tests.test_results_round3 import (  # noqa: F401  (client and worker are fixtures)
    CHECKPOINT,
    FINAL,
    ORIGIN,
    _finish,
    _open,
    _rows,
    _seed_run,
    _start,
    _summary,
    _write_rows,
    client,
    worker,
)

ACCESS_REASON = "MS Access export skipped. Install Microsoft Access or Microsoft Access Database Engine to create the .accdb output."


@pytest.fixture()
def no_access(monkeypatch):
    """The Access export fails as it does on a PC without Access."""
    import src.tools.access_export as access_export

    monkeypatch.setattr(access_export, "export_csv_to_access", lambda _path: SimpleNamespace(ok=False, accdb_path=None, message=ACCESS_REASON))


# --------------------------------------------------- Access not created


def test_save_result_files_says_why_access_was_not_created(client, tmp_path, no_access):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    answer = client.post("/api/runs/export", json={"dir": run, "formats": ["csv", "xlsx", "accdb"]}, headers=ORIGIN).json()
    assert answer["ok"] is True
    assert answer["accessWarning"] == ACCESS_REASON
    assert answer["warnings"] == [f"Access database was not created: {ACCESS_REASON}"]
    assert Path(answer["files"]["csv"]).is_file() and Path(answer["files"]["xlsx"]).is_file()
    assert answer["files"]["accdb"] is None
    # Without Access asked for there is nothing to say.
    plain = client.post("/api/runs/export", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).json()
    assert plain["accessWarning"] is None and plain["warnings"] == []


def test_an_access_database_that_is_open_is_named_plainly(client, tmp_path, monkeypatch):
    import src.tools.access_export as access_export

    locked = r"[WinError 32] The process cannot access the file because it is being used by another process: 'C:\a\.x.tmp.accdb' -> 'C:\a\x.accdb'"
    monkeypatch.setattr(access_export, "export_csv_to_access", lambda _path: SimpleNamespace(ok=False, accdb_path=None, message=locked))
    run = _open(client, _seed_run(tmp_path))
    answer = client.post("/api/runs/export", json={"dir": run, "formats": ["csv", "accdb"]}, headers=ORIGIN).json()
    assert answer["accessWarning"] == "The Access database could not be replaced: it is open in another program or read-only. Close it and save the result files again."
    assert answer["warnings"] == [f"Access database was not created: {answer['accessWarning']}"]


def test_handwriting_result_carries_the_access_warning(client, tmp_path, worker, no_access):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    (out / "seeded.accdb").write_bytes(b"older database")  # the batch has an Access file: it is rebuilt too
    worker("ok", _rows(tmp_path, failed=()))
    job = _finish(client, _start(client, run).json()["id"])
    assert job["state"] == "done", job
    result = job["result"]
    assert result["accessWarning"] == ACCESS_REASON
    assert result["warnings"] == [f"Access database was not created: {ACCESS_REASON}"]
    assert result["files"]["csv"] and result["files"]["accdb"] is None
    assert result["kept"] == 0
    assert (out / "seeded.accdb").read_bytes() == b"older database"  # left as it was


# ------------------------------------------ following and stopping a reading


def _wait_for(path: Path, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while not path.exists():
        assert time.time() < deadline, f"{path.name} did not appear"
        time.sleep(0.05)


def test_a_running_reading_is_found_again_and_can_be_stopped(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    assert client.get("/api/runs/handwriting/job", params={"dir": run}).json() == {"job": None}
    worker("hang", _rows(tmp_path, failed=()))
    job_id = _start(client, run).json()["id"]
    _wait_for(record / "started")
    # The review screen opened again finds the reading (and only for this folder).
    found = client.get("/api/runs/handwriting/job", params={"dir": run}).json()["job"]
    assert found["id"] == job_id and found["state"] == "running"
    other = _open(client, _seed_run(tmp_path / "other"))
    assert client.get("/api/runs/handwriting/job", params={"dir": other}).json() == {"job": None}
    assert client.get("/api/runs/handwriting/job", params={"dir": str(tmp_path / "unknown")}).status_code == 403
    # A second start is refused while it runs; Stop reading cancels it.
    assert _start(client, run).status_code == 409
    assert client.post(f"/api/jobs/{job_id}/cancel", headers=ORIGIN).status_code == 200
    assert _finish(client, job_id)["state"] == "cancelled"
    assert client.get("/api/runs/handwriting/job", params={"dir": run}).json() == {"job": None}
    # The sheet read before the stop is kept: the screen offers to continue.
    block = _summary(client, run)["handwriting"]
    assert {key: block[key] for key in ("read", "done", "missing", "unsaved")} == {"read": False, "done": 1, "missing": 4, "unsaved": 1}


TREE_WORKER = r"""
import pathlib, subprocess, sys, time
out = pathlib.Path(sys.argv[1])
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
(out / "child.pid").write_text(str(child.pid), encoding="utf-8")
time.sleep(120)
"""


@pytest.mark.skipif(sys.platform.startswith("linux"), reason="the agent stops whole process trees on Windows and macOS")
def test_stopping_a_reading_stops_the_readers_it_started(client, tmp_path, monkeypatch):
    """The offline reader runs in child processes of the worker: Stop must not leave them running."""
    psutil = pytest.importorskip("psutil")

    def running(pid: int) -> bool:
        try:
            return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            return False

    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        return real_popen([sys.executable, "-c", TREE_WORKER, command[command.index("--outputDir") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    out = _seed_run(tmp_path)
    run = _open(client, out)
    job_id = _start(client, run).json()["id"]
    _wait_for(out / ".crator" / "child.pid")
    child = int((out / ".crator" / "child.pid").read_text(encoding="utf-8"))
    assert running(child)
    try:
        assert client.post(f"/api/jobs/{job_id}/cancel", headers=ORIGIN).status_code == 200
        assert _finish(client, job_id)["state"] == "cancelled"
        deadline = time.time() + 10
        while running(child):
            assert time.time() < deadline, "the reader process the worker started is still running"
            time.sleep(0.1)
    finally:
        if running(child):
            psutil.Process(child).kill()


def test_jobs_cancel_uses_the_terminator_given_with_the_process():
    from agent.jobs import JobManager

    jobs = JobManager()
    stopped = []
    ready = __import__("threading").Event()

    def work(job):
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        jobs.attach_process(job.id, process, terminate=lambda proc: (stopped.append(proc.pid), proc.kill()))
        ready.set()
        process.wait(30)
        return {"cancelled": True}

    job = jobs.start("handwriting", work, key="hw:test")
    assert ready.wait(10)
    jobs.cancel(job["id"])
    deadline = time.time() + 10
    while jobs.get(job["id"])["state"] == "running":
        assert time.time() < deadline
        time.sleep(0.05)
    assert jobs.get(job["id"])["state"] == "cancelled"
    assert len(stopped) == 1


# ------------------------------------------- read again keeps good values


def test_read_again_keeps_earlier_values_where_the_new_reading_failed(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    earlier = _rows(tmp_path, failed=(2,))  # sheet 2 had failed before
    _write_rows(record / CHECKPOINT, earlier)
    _write_rows(record / FINAL, earlier)
    worker("ok", _rows(tmp_path, failed=(1, 2), label="AGAIN"))  # sheet 1 fails now (rate limit...)
    job = _finish(client, _start(client, run, again=True).json()["id"])
    assert job["state"] == "done", job
    assert job["result"]["kept"] == 1
    final = {Path(row["path"]).name: row for row in map(json.loads, (record / FINAL).read_text(encoding="utf-8").splitlines())}
    assert final["S001.jpg"] == earlier[1]  # its earlier, good row
    assert final["S000.jpg"]["values"] == {"Name": "AGAIN 0"}
    assert final["S002.jpg"]["error"]  # failed before too: nothing to keep
    # The checkpoint's last attempt at sheet 1 is the good row, so a retry does not read it again.
    last = {}
    for row in map(json.loads, (record / CHECKPOINT).read_text(encoding="utf-8").splitlines()):
        last[Path(row["path"]).name] = row
    assert last["S001.jpg"] == earlier[1]
    sheets = {sheet["i"]: sheet for sheet in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert sheets[1]["values"]["Name"] == "NAME 1" and sheets[0]["values"]["Name"] == "AGAIN 0"
    assert _summary(client, run)["handwriting"]["failed"] == 1
    assert not (record / f"{CHECKPOINT}.previous").exists() and not (record / f"{FINAL}.previous").exists()


def test_read_again_with_nothing_failing_keeps_nothing(client, tmp_path, worker):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    _write_rows(record / FINAL, _rows(tmp_path))
    new_rows = _rows(tmp_path, failed=(), label="AGAIN")
    worker("ok", new_rows)
    job = _finish(client, _start(client, run, again=True).json()["id"])
    assert job["state"] == "done" and job["result"]["kept"] == 0
    assert (record / FINAL).read_text(encoding="utf-8") == "".join(json.dumps(row) + "\n" for row in new_rows)
    assert not (record / f"{FINAL}.previous").exists()


@pytest.mark.parametrize("mode", ["fail", "hang"])
def test_read_again_that_does_not_finish_leaves_both_files_as_they_were(client, tmp_path, worker, mode):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    record = out / ".crator"
    old = _write_rows(record / CHECKPOINT, _rows(tmp_path))
    final = _write_rows(record / FINAL, _rows(tmp_path))
    worker(mode, _rows(tmp_path, failed=(), label="PARTIAL"))
    job_id = _start(client, run, again=True).json()["id"]
    if mode == "hang":
        _wait_for(record / "started")
        client.post(f"/api/jobs/{job_id}/cancel", headers=ORIGIN)
    assert _finish(client, job_id)["state"] == ("error" if mode == "fail" else "cancelled")
    assert (record / CHECKPOINT).read_text(encoding="utf-8") == old
    assert (record / FINAL).read_text(encoding="utf-8") == final
    assert not (record / f"{CHECKPOINT}.previous").exists() and not (record / f"{FINAL}.previous").exists()


def test_keep_earlier_values_prefers_the_row_the_results_showed(tmp_path):
    from src.generic.handwriting import keep_earlier_values

    path = str(tmp_path / "a.jpg")
    good_old = {"path": path, "values": {"Name": "OLD"}, "uncertain": [], "error": ""}
    shown = {"path": path, "values": {"Name": "SHOWN"}, "uncertain": [], "error": ""}
    failed_attempt = {"path": path, "values": {}, "uncertain": [], "error": "Gemini request failed with HTTP 429"}
    _write_rows(tmp_path / FINAL, [failed_attempt])
    # Checkpoint rows first, then handwriting.jsonl: a failed attempt never hides a good row.
    assert keep_earlier_values(tmp_path, [good_old, failed_attempt, shown]) == 1
    assert json.loads((tmp_path / FINAL).read_text(encoding="utf-8")) == shown
    assert keep_earlier_values(tmp_path, [failed_attempt]) == 0  # no good row before: nothing kept


# --------------------------------------------- summary during a reading


def test_summary_survives_a_checkpoint_cut_inside_a_character(client, tmp_path):
    out = _seed_run(tmp_path)
    run = _open(client, out)
    rows = _rows(tmp_path, failed=())[:2]
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode("utf-8")
    half = json.dumps({**rows[0], "path": str(tmp_path / "in" / "S002.jpg"), "values": {"Name": "राम"}}, ensure_ascii=False).encode("utf-8")
    cut = half[: half.index("राम".encode("utf-8")) + 2]  # inside the first character
    (out / ".crator" / CHECKPOINT).write_bytes(data + cut)
    block = _summary(client, run)["handwriting"]
    assert block["done"] == 2 and block["missing"] == 3


# ---------------------------------------------- downloads in any script


def test_answer_key_template_download_with_a_hindi_folder_name(client, tmp_path):
    folder = tmp_path / "परीक्षा"
    folder.mkdir()
    config = _make_run(folder)
    run = _open(client, folder)
    expected = f"attachment; filename=\"answer key.xlsx\"; filename*=UTF-8''{quote('परीक्षा - answer key.xlsx', safe='')}"
    saved = client.get("/api/eval/key-template", params={"dir": run})
    assert saved.status_code == 200 and saved.content[:2] == b"PK"
    assert saved.headers["content-disposition"] == expected
    on_screen = client.post("/api/eval/key-template", json={"dir": run, "config": config}, headers=ORIGIN)
    assert on_screen.status_code == 200 and on_screen.headers["content-disposition"] == expected


def test_download_name_keeps_the_latin_part_of_a_mixed_name():
    from agent.api_eval import _attachment

    header = _attachment('Class 10 "B" परीक्षा - answer key.xlsx', "answer key.xlsx")
    assert header.startswith('attachment; filename="Class 10 B - answer key.xlsx"; filename*=UTF-8\'\'Class%2010%20%22B%22%20')
    header.encode("latin-1")  # a valid header value


# ----------------------------------------- key import: what each row states


def test_key_import_lists_the_adjustments_each_row_gives():
    """Only these replace a question's settings when merged (an empty cell keeps a weight, own marks...)."""
    from src.scoring.keys import import_key

    meta = [{"column": f"Q{n}", "kind": "mcq", "options": list("ABCD"), "multi": False} for n in range(1, 6)]
    text = "Question,Answer,Marks Correct,Bonus,Drop\nQ1,A,,,\nQ2,B,,all,\nQ3,C,4,no,\nQ4,D,,,yes\nQ5,A,,maybe,no\n"
    result = import_key(text.encode("utf-8"), "key.csv", meta)
    assert result["stated"] == {"Q2": ["bonus"], "Q3": ["bonus", "marks"], "Q4": ["drop"], "Q5": ["drop"]}
    assert result["overrides"] == {"Q2": {"bonus": "all"}, "Q4": {"drop": True}}
    assert result["marks"] == {"correct": 4.0}
    assert any("maybe" in warning for warning in result["warnings"])


# ------------------------------------------- grading leaves no temp files


STOPPED_WRITER = r"""
import pathlib, sys, time
for name in sys.argv[1:]:
    pathlib.Path(name.replace("{pid}", str(__import__("os").getpid()))).open("wb").write(b"half written")
handles = [pathlib.Path(name.replace("{pid}", str(__import__("os").getpid()))).open("ab") for name in sys.argv[1:]]
print("ready", flush=True)
time.sleep(120)
"""


def test_temp_files_of_a_stopped_grading_are_removed_and_nothing_else(tmp_path):
    run = tmp_path / "Unit test 4"
    (run / ".crator").mkdir(parents=True)
    files = tmp_path / "Exports"
    files.mkdir()
    real = [files / "Unit test 4_Results.xlsx", files / "Unit test 4_Analysis.pdf", files / "notes.tmp-1.xlsx", run / ".crator" / RESULT_FILE]
    for path in real:
        path.write_bytes(b"keep")
    patterns = [str(path).replace("999999", "{pid}") for path in temp_file_paths(run, files, 999999)]
    # A grading process killed while its files are open (Windows keeps them locked until it is gone).
    process = subprocess.Popen([sys.executable, "-c", STOPPED_WRITER, *patterns], stdout=subprocess.PIPE, text=True)
    assert process.stdout.readline().strip() == "ready"
    temps = temp_file_paths(run, files, process.pid)
    assert all(path.is_file() for path in temps)
    process.kill()
    process.wait(10)
    removed = remove_temp_files(run, files, process.pid)
    assert sorted(removed) == sorted(temps)
    assert not any(path.exists() for path in temps)
    assert all(path.read_bytes() == b"keep" for path in real)


def test_grading_removes_temp_files_left_by_a_killed_grading_long_ago(tmp_path):
    run = tmp_path / "Unit test 4"
    run.mkdir()
    config = _make_run(run)
    old, recent = temp_file_paths(run, None, 1234), temp_file_paths(run, None, 5678)
    hour_ago = time.time() - 3700
    for path in old + recent:
        path.write_bytes(b"half written")
    for path in old:
        os.utime(path, (hour_ago, hour_ago))
    run_evaluation(run, config=config, formats=["csv"])
    assert not any(path.exists() for path in old)
    assert all(path.exists() for path in recent)  # possibly still being written by another grading
    assert (run / "Unit test 4_Results.csv").is_file() and (run / ".crator" / RESULT_FILE).is_file()


def test_cancelled_grading_leaves_no_temp_file_beside_the_results(client, tmp_path, monkeypatch):
    """A large batch, cancelled while its Excel file is being written (the moment the temporary file appears)."""
    monkeypatch.delenv("CRATOR_EVAL_INPROCESS", raising=False)
    run = tmp_path / "Big batch"
    run.mkdir()
    config = _make_run(run, count=1500)
    _open(client, run)
    chosen = tmp_path / "Exports"
    job = client.post("/api/eval/run", json={"dir": str(run), "config": config, "formats": ["xlsx", "csv"], "report": True,
                                             "outputDir": str(chosen)}, headers=ORIGIN).json()
    deadline = time.time() + 180
    seen = []
    while time.time() < deadline and not seen:
        seen = [item.name for item in chosen.iterdir() if ".tmp-" in item.name] if chosen.is_dir() else []
        if not seen:
            assert client.get(f"/api/jobs/{job['id']}").json()["state"] == "running", "grading ended before writing its Excel file"
            time.sleep(0.005)
    assert seen and seen[0].startswith("Big batch_Results.tmp-"), seen
    client.post(f"/api/jobs/{job['id']}/cancel", headers=ORIGIN)
    deadline = time.time() + 60
    while client.get(f"/api/jobs/{job['id']}").json()["state"] == "running":
        assert time.time() < deadline
        time.sleep(0.1)
    assert client.get(f"/api/jobs/{job['id']}").json()["state"] == "cancelled"
    left = [item.name for item in chosen.iterdir() if ".tmp" in item.name] if chosen.is_dir() else []
    assert left == []
    assert not [item.name for item in (run / ".crator").iterdir() if ".tmp" in item.name]
