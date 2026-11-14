"""Large runs through the agent (ADR-056): Start answers before the sheets are listed and Stop works meanwhile, leaving
nothing behind; the batch is in Results once its sheets are read; a finish that fails names its step, the batch stays,
and Save result files (a job with progress) writes the files; the quiet log and the growing-log reader."""

import json
import logging
import os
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


def _record(batch):
    return [json.loads(line) for line in (batch / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.mark.skipif(os.name != "nt", reason="a junction is a Windows folder link")
def test_a_scans_folder_given_another_way_stores_the_paths_launch_stored(client, tmp_path):
    """launch's reader listed the folder it resolved (``GenericRun``: ``Path(-i).resolve()``); the run's sheet list is
    made under the same folder, so a junction above the scans or the folder typed in another case store the real paths,
    and "rel" keeps the bundle folder."""
    import _winapi

    real = _bundles(tmp_path / "Real Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    via = tmp_path / "via"
    _winapi.CreateJunction(str(real), str(via))
    expected = [str(real.resolve() / "EBDL002" / name) for name in ("a.jpeg", "b.jpeg")]
    for number, given in enumerate((via, Path(str(real).upper()))):
        root = tmp_path / f"Output {number}"
        session_id = _session(client)
        assert _start(client, session_id, given, root).status_code == 200
        assert _wait_done(client, session_id)["state"] == "done"
        record = _record(root / BATCHES_FOLDER / "E2")
        assert [row["path"] for row in record] == expected, given
        assert [row["rel"] for row in record] == ["EBDL002/a.jpeg", "EBDL002/b.jpeg"]


@pytest.mark.skipif(os.name != "nt", reason="a junction is a Windows folder link")
def test_an_old_batch_with_resolved_paths_is_read_again_with_the_same_keys(tmp_path):
    """A batch made by 2.3.3 holds the paths under the folder its reader resolved. Results' Read handwriting gives the
    reader run.json's inputDir and no sheet list (api.start_handwriting): the rows it writes carry exactly the record's
    paths, every row is matched by its exact path (no realpath), and the record's corrections still apply."""
    import _winapi

    from src.generic import handwriting as hw
    from src.generic import overlay, runstore
    from src.generic.runner import GenericRun
    from tests.test_handwriting_boxes import ROOT, _FakeAI, _template

    template = _template(tmp_path, offline_box=False)
    scans = tmp_path / "Real Scans"
    (scans / "Part 1").mkdir(parents=True)
    names = ("Input_1.jpeg", "Input_2.jpeg")
    for name in names:
        shutil.copy(ROOT / "inputs" / name, scans / "Part 1" / name)
    via = tmp_path / "via"
    _winapi.CreateJunction(str(scans), str(via))
    batch = tmp_path / "Old batch"
    # Handed the scans through the junction, the reader lists the folder itself (no sheet list), as 2.3.3 did.
    GenericRun(via, batch, template, num_threads=1, allow_processes=False).run()
    record = _record(batch)
    assert [row["path"] for row in record] == [str(scans.resolve() / "Part 1" / name) for name in names]
    assert [row["rel"] for row in record] == [f"Part 1/{name}" for name in names]
    column = next(iter(record[1]["values"]))
    corrected = "B" if record[1]["values"][column] == "A" else "A"
    runstore.save_edit(batch, record[1]["rel"], values={column: corrected})

    summary = runstore.read_summary(batch)
    hw.run_handwriting_extraction(Path(summary["inputDir"]), batch / ".crator", template, info_threads=1,
                                  extractor=_FakeAI(), local_processes=0)
    rows = [json.loads(line) for line in (batch / ".crator" / hw.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    assert sorted(row["path"] for row in rows) == [row["path"] for row in record]
    assert overlay.Layers(batch).handwriting.bind({row["path"] for row in record})  # all matched exactly
    sheets = list(overlay.iter_sheets(batch))
    assert sheets == runstore.load_run(batch)[1]
    assert sheets[1]["values"][column] == corrected and sheets[1]["edited"] == [column]


def test_a_finish_killed_part_way_reads_as_interrupted(tmp_path):
    record = tmp_path / "E2" / ".crator"
    record.mkdir(parents=True)
    finish.write_finish_state(tmp_path / "E2", {"state": "running", "step": "files", "pid": os.getpid()})
    assert finish.finish_state(tmp_path / "E2")["state"] == "interrupted"  # nobody holds the files
    with finish.files_lock(tmp_path / "E2"):
        assert finish.finish_state(tmp_path / "E2")["state"] == "running"


def test_one_writer_of_a_batchs_files_across_the_runs_finish_jobs_and_windows(client, tmp_path):
    """While another writer holds the batch's files (here: this test, standing for the run's finish, a files job or a
    second CRATOR window), Save result files (a job, or in the request), a second tab's Save and the Intelligence
    switch are answered 409 "being written; try again" and touch nothing; the run's own finish waits for it, says so,
    and writes the files once it is let go."""
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200
    assert _wait_done(client, session_id)["state"] == "done"
    batch = root / BATCHES_FOLDER / "E2"
    csv = root / "CSV" / "E2_2.csv"  # the batch's total of sheets in the name (ADR-057)
    before = csv.read_bytes()
    release = threading.Event()
    held = threading.Event()

    def hold():
        with finish.files_lock(batch):
            held.set()
            release.wait(60)

    holder = threading.Thread(target=hold)
    holder.start()
    assert held.wait(10)
    try:
        for body in ({"background": True}, {}, {"background": True}):  # a job, in the request, a second tab's job
            answer = client.post("/api/runs/export", json={"dir": str(batch), "formats": ["csv", "xlsx"], **body}, headers=ORIGIN)
            assert answer.status_code == 409 and "being written; try again when that is done" in answer.json()["detail"], answer.text
        assert client.get("/api/runs/summary", params={"dir": str(batch)}).json()["finish"]["state"] == "done"
        assert csv.read_bytes() == before and not list(csv.parent.glob("*.tmp"))

        # The same batch processed again: its finish waits for the writer, then writes.
        session_id = _session(client)
        assert _start(client, session_id, scans, root).status_code == 200
        for _ in range(600):
            status = _status(client, session_id)
            progress = status.get("progress") or {}
            if "the result files of this batch are being written" in str(progress.get("message")):
                # The record waits (every sheet is read; Stop asks before throwing it away: review F11).
                assert progress.get("stage") == "waiting_record" and "every sheet is read" in progress["message"], progress
                break
            assert status.get("state") not in ("done", "error", "stopped"), status
            time.sleep(0.05)
        else:
            raise AssertionError("the run's finish did not say it waits")
    finally:
        release.set()
        holder.join()
    done = _wait_done(client, session_id)
    assert done["state"] == "done" and not done.get("finishError")
    assert finish.read_finish(batch)["state"] == "done" and csv.is_file()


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


def test_two_runs_into_one_batch_folder_the_second_is_refused_with_words_and_touches_nothing(client, tmp_path, monkeypatch):
    """Review F9: two windows that chose Replace for one batch, or two PCs on one output folder. Each run's reader used
    to clear .crator.new and write its own sheets.partial.jsonl into the same file, and a record could end up holding
    the other run's sheets. A run now holds the batch's folder (batch_lock.run_lock) from before it writes anything;
    here another process holds it (another PC's run): Start is refused with words, and a run that got past that look
    (the two pressed Start at one moment) ends with the same words before touching the folder."""
    import subprocess
    import sys

    from src.generic import batch_lock

    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200
    assert _wait_done(client, session_id)["state"] == "done"
    batch = root / BATCHES_FOLDER / "E2"

    def record():
        return {path.relative_to(batch).as_posix(): path.read_bytes() for path in batch.rglob("*") if path.is_file() and path.name != ".crator.lock"}

    before = record()
    held = tmp_path / "held"
    other = subprocess.Popen([sys.executable, "-c", (
        "import sys, time\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
        "from pathlib import Path\n"
        "from src.generic import batch_lock\n"
        f"with batch_lock.run_lock(Path({str(batch)!r})):\n"
        f"    Path({str(held)!r}).write_text('x')\n"
        "    time.sleep(60)\n")])
    try:
        deadline = time.monotonic() + 60
        while not held.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert batch_lock.run_busy(batch)
        refused = _start(client, _session(client), scans, root)
        assert refused.status_code == 409 and refused.json()["detail"] == batch_lock.RUN_BUSY_WORDS, refused.text
        # Move now while another computer's run holds the batch: refused the same way (ADR-057's move guard).
        moved = client.post("/api/runs/moves/retry", json={"dir": str(batch)}, headers=ORIGIN)
        assert moved.status_code == 409 and moved.json()["detail"] == batch_lock.RUN_BUSY_WORDS, moved.text
        # The two pressed Start at the same moment: the look found nothing; the run itself is refused. (A context of its
        # own: monkeypatch.undo() would also undo this test's data folder, and the next run's list was then built in the
        # real %LOCALAPPDATA%\CRATOR.)
        with monkeypatch.context() as patched:
            patched.setattr(batch_lock, "run_busy", lambda _folder: False)
            session_id = _session(client)
            assert _start(client, session_id, scans, root).status_code == 200
            ended = _wait_done(client, session_id)
        assert ended["state"] == "error" and ended["error"] == batch_lock.RUN_BUSY_WORDS, ended
        assert record() == before and not (batch / ".crator.new").exists()
    finally:
        other.kill()
        other.wait(30)
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200  # let go: the batch is processed again
    assert _wait_done(client, session_id)["state"] == "done"


def test_a_stopped_run_leaves_no_batch_folder_it_made_not_even_its_lock_file(client, tmp_path):
    """The run's folder lock (review F9) makes .crator.lock in a new batch's folder: a run stopped before its record was
    in place still leaves no folder it made."""
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg", "b.jpeg"] * 20})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200
    for _ in range(400):
        if (root / BATCHES_FOLDER / "E2" / ".crator.lock").exists():
            break
        time.sleep(0.02)
    client.post(f"/session/{session_id}/stop", headers=ORIGIN)
    status = _wait_done(client, session_id)
    if status["state"] == "stopped":
        assert not (root / BATCHES_FOLDER / "E2").exists()
