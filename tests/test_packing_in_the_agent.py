"""The agent's side of packing a batch for Google (ADR-074, 26 December 2026): a packing ends with CRATOR and goes on with
the next one, it is never begun again for a file that cannot be read just now, why it stopped is shown and kept, and what
was already sent to Google is never packed and sent again.

Google is the local stand-in of ``test_ai_batch``; no request leaves this computer.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest
from fastapi.testclient import TestClient

from ai_correction_seed import LOCAL, READINGS, _seed
from src.generic import ai_batch
from test_ai_batch import ORIGIN, _batch, _open, _until, google, now_requests  # noqa: F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="the worker is tied to CRATOR by a Windows job object")

# The packing worker as the agent starts it: real pictures cut from the seed's pages; "control" (a folder) slows it down
# or makes it fail; it notes its process and each sheet it packs there.
WORKER = r"""
import os, sys, time
root, control = sys.argv[1:3]
sys.path[:0] = [root, os.path.join(root, "tests")]
from pathlib import Path
from ai_correction_seed import _pack
from src.generic import ai_batch
control = Path(control)
(control / f"worker-{os.getpid()}").touch()
if (control / "fail").exists():
    raise RuntimeError("the disk is full")
slow = (control / "slow").exists()
for kind in (ai_batch._BoxRequests, ai_batch._WindowRequests):
    def build(self, item, real=kind.build):
        if slow:
            time.sleep(0.15)
        with (control / "built").open("a") as handle:
            handle.write(self.key(item) + "\n")
        return real(self, item)
    kind.build = build
_pack(Path(sys.argv[3]), Path(sys.argv[4]))
"""


@pytest.fixture()
def worker(tmp_path, monkeypatch):
    """The folder that controls the packing worker; ``CRATOR_TEST_CONTROL`` names it for an agent in another process."""
    control = tmp_path / "control"
    control.mkdir()
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if not isinstance(command, list) or "--aiBatchDir" not in command:
            return real_popen(command, *args, **kwargs)
        out = Path(command[command.index("--outputDir") + 1]).parent
        return real_popen([sys.executable, "-c", WORKER, str(ROOT), str(control), str(out), command[command.index("--aiBatchDir") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    return control


@pytest.fixture()
def agent(tmp_path, monkeypatch):
    """Starts an agent (``with agent() as client``), as often as asked: CRATOR closed and started again."""
    import agent.ai_batches as batches
    from agent.app import create_app

    monkeypatch.setattr(batches, "CHECK_EVERY", 3600.0)
    monkeypatch.setattr(batches, "TICK", 0.05)
    monkeypatch.setattr(batches, "READ_AGAIN", 0.05, raising=False)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent-anywhere")
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "4")
    return lambda: TestClient(create_app())


def _results(root: Path, sheets: int = 22) -> Path:
    return _seed(root, readings=[dict(READINGS[n % 4]) for n in range(sheets)], local=[LOCAL[n % 4] for n in range(sheets)])


def _start(client, out: Path) -> str:
    run = _open(client, out)
    response = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return run


def _again(client, run: str) -> None:
    assert client.post("/api/runs/ai-batch/check", json={"dir": run}, headers=ORIGIN).status_code == 200


def _wait(test, seconds: float = 30.0):
    deadline = time.time() + seconds
    while time.time() < deadline:
        found = test()
        if found:
            return found
        time.sleep(0.02)
    raise AssertionError("it never happened")


def _workers(control: Path):
    return [int(path.name.split("-")[1]) for path in control.glob("worker-*")]


def _built(control: Path):
    path = control / "built"
    return path.read_text().split() if path.exists() else []


def _folder(out: Path) -> Path:
    import agent.ai_batches as batches

    return ai_batch.batch_root(out) / json.loads(batches.state_path(out).read_text(encoding="utf-8"))["id"]


# ------------------------------------------------------------------ CRATOR closes, ends, is ended


def test_a_packing_stopped_with_crator_goes_on_at_the_next_start(tmp_path, worker, agent, google, now_requests):
    out = _results(tmp_path)
    (worker / "slow").touch()
    with agent() as client:
        run = _start(client, out)
        _wait(lambda: len(_built(worker)) >= 9)
        assert _batch(client, run)["state"] == "packing"
    pid, = _workers(worker)
    assert not psutil.pid_exists(pid)  # ended, not left to go on alone
    assert not (ai_batch.batch_root(out) / "lock").exists()
    first = len(_built(worker))
    (worker / "slow").unlink()
    with agent() as client:
        batch = _until(client, run, ("waiting",))
        assert batch["packed"] is None and batch["stages"]["total"] == 22
    assert first < 39 and len(_built(worker)) <= 39 + 5  # the few that were being packed when it stopped
    manifest = json.loads((_folder(out) / ai_batch.MANIFEST_FILE).read_text(encoding="utf-8"))
    keys = [json.loads(line)["key"] for part in manifest["parts"] for line in (_folder(out) / part["file"]).read_text(encoding="utf-8").splitlines()]
    assert len(keys) == len(set(keys)) == 39 and len(google.batches) == len(manifest["parts"])


AGENT = r"""
import os, sys, time
root, control, out = sys.argv[1:4]
sys.path[:0] = [root, os.path.join(root, "tests")]
import subprocess
from pathlib import Path
real = subprocess.Popen
import test_packing_in_the_agent as here
def popen(command, *args, **kwargs):
    if not isinstance(command, list) or "--aiBatchDir" not in command:
        return real(command, *args, **kwargs)
    return real([sys.executable, "-c", here.WORKER, root, control, out, command[command.index("--aiBatchDir") + 1]], *args, **kwargs)
subprocess.Popen = popen
from fastapi.testclient import TestClient
from agent.app import create_app
app = create_app()
with TestClient(app) as client:
    here._start(client, Path(out))
    here._wait(lambda: len(here._built(Path(control))) >= 5)
    print("packing", flush=True)
    if sys.argv[4] == "power button":
        client.post("/shutdown", headers=here.ORIGIN)
    time.sleep(60)
"""


@WINDOWS
@pytest.mark.parametrize("way", ["power button", "ended in Task Manager"])
def test_no_way_out_of_crator_leaves_the_worker_behind(way, tmp_path, worker, agent, google, now_requests):
    """K: the power button ends CRATOR with os._exit, an end in Task Manager or a crash runs nothing at all: the worker
    went on alone, writing in the batch's folder, and the next CRATOR packed into the same files."""
    out = _results(tmp_path)
    (worker / "slow").touch()
    crator = psutil.Popen([sys.executable, "-c", AGENT, str(ROOT), str(worker), str(out), way], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        _wait(lambda: "packing" in crator.stdout.readline(), 60)
        pid, = _workers(worker)
        assert psutil.pid_exists(pid)
        if way != "power button":
            crator.kill()
        crator.wait(30)
        _wait(lambda: not psutil.pid_exists(pid), 5)
    finally:
        for found in [crator, *(psutil.Process(pid) for pid in _workers(worker) if psutil.pid_exists(pid))]:
            if found.is_running():
                found.kill()
    (worker / "slow").unlink()
    with agent() as client:  # the next start goes on at once: it stood still for 20 minutes behind the lock left there
        run = _open(client, out)
        assert _until(client, run, ("waiting",), seconds=20)["stages"]["total"] == 22
    assert len(_built(worker)) <= 39 + 5


@WINDOWS
def test_the_lock_of_a_batch_is_let_go_by_a_holder_that_was_ended_and_only_by_one(tmp_path):
    from agent.ai_batches import LOCK_STALE, RunLock

    holder = subprocess.Popen([sys.executable, "-c", (
        f"import sys, time; sys.path.insert(0, {str(ROOT)!r})\n"
        "from pathlib import Path\nfrom agent.ai_batches import RunLock\n"
        f"lock = RunLock(Path({str(tmp_path)!r})); print(lock.acquire(), flush=True); time.sleep(60)")], stdout=subprocess.PIPE, text=True)
    path = ai_batch.batch_root(tmp_path) / "lock"
    try:
        _wait(lambda: "True" in holder.stdout.readline())
        assert not RunLock(tmp_path).acquire()
        os.utime(path, (time.time() - 2 * LOCK_STALE,) * 2)  # it is busy for long, or its computer slept: still its own
        assert not RunLock(tmp_path).acquire()
    finally:
        holder.kill()
        holder.wait(10)
    mine = RunLock(tmp_path)
    assert mine.acquire() and not RunLock(tmp_path).acquire()
    mine.release()
    assert not path.exists()
    # a lock left by 2.8.0 or before says nothing of its holder: its age decides, as before
    path.write_text("4242 1700000000", encoding="utf-8")
    assert not RunLock(tmp_path).acquire()
    os.utime(path, (time.time() - 2 * LOCK_STALE,) * 2)
    old = RunLock(tmp_path)
    assert old.acquire()
    old.release()


def test_a_new_lock_another_program_has_open_is_still_taken(tmp_path, monkeypatch):
    """A virus scanner on the file just made: the lock is held as in 2.8.0 (by the file and its age), never an error."""
    from agent.ai_batches import RunLock

    def refused(self):
        raise PermissionError("in use")

    with monkeypatch.context() as patched:
        patched.setattr(RunLock, "_hold", refused, raising=False)
        lock = RunLock(tmp_path)
        assert lock.acquire()
    assert not RunLock(tmp_path).acquire()
    lock.release()
    assert not lock.path.exists()


@pytest.fixture()
def refusing(monkeypatch):
    """Windows refuses to make a batch's lock file ("being deleted") as often as ``refusing["times"]`` says."""
    from agent.ai_batches import RunLock

    monkeypatch.setattr(RunLock, "LETTING_GO", 0.1, raising=False)
    refused = {"times": 0, "asked": 0}
    real = os.open

    def opened(path, *args, **kwargs):
        if str(path).endswith(os.sep + "lock"):
            refused["asked"] += 1
            if refused["times"] > 0:
                refused["times"] -= 1
                raise PermissionError(13, "Permission denied", str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", opened)
    return refused


def test_a_lock_file_still_being_deleted_is_waited_for(tmp_path, refusing):
    from agent.ai_batches import RunLock

    refusing["times"] = 1
    lock = RunLock(tmp_path)
    assert lock.acquire() and lock.held and refusing["asked"] == 2
    assert not RunLock(tmp_path).acquire()
    lock.release()
    assert not lock.path.exists()


def test_a_lock_file_refused_for_good_is_a_lock_not_taken(tmp_path, refusing):
    from agent.ai_batches import RunLock

    refusing["times"] = 10**6
    lock = RunLock(tmp_path)
    assert lock.acquire() is False and not lock.held and 2 <= refusing["asked"] <= 10  # small steps, no busy loop
    lock.release()  # nothing to let go
    refusing["times"] = 0
    assert lock.acquire()
    lock.release()


@pytest.mark.parametrize("why", ["being deleted", "another error"])
def test_a_packing_whose_lock_is_refused_is_begun_by_the_next_round(why, tmp_path, worker, agent, google, now_requests, refusing, monkeypatch):
    """It stayed "packing" with no worker until CRATOR was started again."""
    from agent.ai_batches import RunLock

    out = _results(tmp_path)
    if why == "being deleted":
        refusing["times"] = 12  # longer than the first packing waits
    else:
        real, failed = RunLock.acquire, []

        def acquire(self):
            if not failed:
                failed.append(1)
                raise OSError(28, "No space left on device")
            return real(self)

        monkeypatch.setattr(RunLock, "acquire", acquire)
    with agent() as client:
        run = _start(client, out)
        batch = _until(client, run, ("waiting",), seconds=20)
        assert batch["stages"]["total"] == 22 and len(_workers(worker)) == 1
    assert len(_built(worker)) == len(set(_built(worker)))


def test_many_threads_take_the_lock_one_at_a_time(tmp_path):
    from agent.ai_batches import RunLock

    inside, most, taken, errors = [0], [0], [0], []
    guard = threading.Lock()

    def work():
        try:
            take()
        except Exception as error:
            errors.append(error)

    def take():
        for _ in range(40):
            lock = RunLock(tmp_path)
            if lock.acquire():
                with guard:
                    inside[0] += 1
                    most[0] = max(most[0], inside[0])
                    taken[0] += 1
                time.sleep(0.001)
                with guard:
                    inside[0] -= 1
                lock.release()

    threads = [threading.Thread(target=work) for _ in range(6)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert errors == [] and most[0] == 1 and taken[0] > 0 and not (ai_batch.batch_root(tmp_path) / "lock").exists()


# ------------------------------------------------------------------ it ended well: never packed again


def test_a_list_that_cannot_be_read_just_now_is_read_again_not_packed_again(tmp_path, worker, agent, google, now_requests, monkeypatch):
    """G: another program (a virus scanner, a backup) held the new list for a moment: every sheet was packed again."""
    import agent.ai_batches as batches

    real, refused = batches._json_now, [0]

    def read(path):
        if Path(path).name == ai_batch.MANIFEST_FILE and refused[0] < 5:
            refused[0] += 1
            return batches.UNREAD
        return real(path)

    monkeypatch.setattr(batches, "_json_now", read)
    out = _results(tmp_path)
    with agent() as client:
        run = _start(client, out)
        batch = _until(client, run, ("waiting",))
    assert refused[0] == 5 and len(_workers(worker)) == 1 and batch["parts"] == 11


def test_a_lost_list_never_sends_what_google_already_has_again(tmp_path, worker, agent, google, now_requests):
    """The list of the packed sheets is gone or damaged after the parts were sent: Try again packed and sent them again,
    paid twice. Nothing is sent again now, and the batch can be cancelled."""
    out = _results(tmp_path)
    with agent() as client:
        run = _start(client, out)
        _until(client, run, ("waiting",))
        sent = len(google.batches)
        (_folder(out) / ai_batch.MANIFEST_FILE).write_bytes(b"\0" * 200)
        _again(client, run)
        batch = _until(client, run, ("error",))
        assert "already sent to Google" in batch["message"] and "nothing is paid twice" in batch["message"]
        for _ in range(2):
            _again(client, run)
            time.sleep(0.5)
            assert _until(client, run, ("error",))["message"] == batch["message"]
        assert len(_workers(worker)) == 1 and len(google.batches) == sent
        assert client.post("/api/runs/ai-batch/cancel", json={"dir": run}, headers=ORIGIN).status_code == 200
        _until(client, run, ("cancelled",))
    assert len(google.batches) == sent and now_requests[0] == []


# ------------------------------------------------------------------ why it stopped


def test_why_a_packing_stopped_is_shown_and_its_log_kept(tmp_path, worker, agent, google, now_requests):
    out = _results(tmp_path)
    with agent() as client:
        (worker / "fail").touch()
        run = _start(client, out)
        batch = _until(client, run, ("error",))
        assert batch["message"] == "Packing the sheets for Google stopped: RuntimeError: the disk is full"
        for _ in range(4):
            before = len(_workers(worker))
            _again(client, run)
            _wait(lambda: len(_workers(worker)) == before + 1)
            _until(client, run, ("error",))
        (worker / "fail").unlink()
        _again(client, run)
        _until(client, run, ("waiting",))
    folder = _folder(out)
    assert sorted(path.name for path in folder.glob("pack*.log")) == ["pack.1.log", "pack.2.log", "pack.3.log", "pack.log"]
    assert all("the disk is full" in (folder / f"pack.{number}.log").read_text() for number in (1, 2, 3))
    assert "the disk is full" not in (folder / "pack.log").read_text()


def test_scans_that_are_not_there_are_said_with_their_folder_and_try_again_goes_on(tmp_path, worker, agent, google, now_requests):
    out = _results(tmp_path)
    for scan in (tmp_path / "inputs").glob("*.jpg"):
        (tmp_path / "away").mkdir(exist_ok=True)
        os.replace(scan, tmp_path / "away" / scan.name)
    with agent() as client:
        run = _start(client, out)
        batch = _until(client, run, ("error",))
        assert "22 of 22 sheets looked at were not found" in batch["message"] and str(tmp_path / "inputs") in batch["message"]
        assert _built(worker) == []
        for scan in (tmp_path / "away").glob("*.jpg"):
            os.replace(scan, tmp_path / "inputs" / scan.name)
        _again(client, run)
        assert _until(client, run, ("waiting",))["notSent"] == 0


def test_the_sheets_left_out_are_counted_for_each_reason(tmp_path, worker, agent, google, now_requests):
    import agent.ai_batches as batches

    out = _results(tmp_path)
    google.refuse_create = 10**6  # it stays "sending", with its message
    for number in (2, 6, 10):  # sheets without a correction window
        (tmp_path / "inputs" / f"S{number}.jpg").unlink()
    with agent() as client:
        run = _start(client, out)
        batch = _until(client, run, ("sending", "waiting"))
    state = json.loads(batches.state_path(out).read_text(encoding="utf-8"))
    (reason, count), = state["notPacked"].items()
    assert count == batch["notSent"] == 3 and reason.startswith("The scan of this sheet is not available")


def test_what_the_packing_does_before_the_first_sheet_is_its_message(tmp_path, worker, agent, google, now_requests):
    """E and H: said by the worker in pack.log, shown as the batch's message."""
    import agent.ai_batches as batches

    assert batches.PACKING_WORDS.findall("CRATOR_PACKING message=Looking through the batch before packing: 41%\r\nCRATOR_PACKING message=\r\n") \
        == ["Looking through the batch before packing: 41%", ""]
    out = _results(tmp_path)
    from src.generic import batch_lock

    (worker / "slow").touch()
    with agent() as client:
        run = _start(client, out)
        packing = _wait(lambda: [b for b in [_batch(client, run)] if b["packed"] and b["packed"]["total"]])[0]
        assert packing["state"] == "packing" and packing["message"] == "Packing the sheets for Google" and packing["packed"]["total"] == 22
    assert not any(psutil.pid_exists(pid) for pid in _workers(worker))
    # (Windows lets the locks of a process that was ended go a moment after the process is gone.)
    with batch_lock.hold(_folder(out), ai_batch.PACK_AT, wait=10):  # another packing of the batch is still ending
        with agent() as client:
            _wait(lambda: _batch(client, run)["message"] == "Waiting for an earlier packing of this batch to end")
            assert _batch(client, run)["packed"]["total"] == 0  # no "0 of ..." while nothing is packed


# ------------------------------------------------------------------ after the packing, at 2.8 lakh sheets


def test_rounds_that_only_check_google_do_not_read_the_list_again(tmp_path, worker, agent, google, now_requests, monkeypatch):
    """The list of the packed sheets (218 MB at 2.8 lakh sheets) was read at every round, every few seconds, for as long
    as Google had the batch."""
    import agent.ai_batches as batches

    real, read = batches._json_now, []

    def noted(path):
        if Path(path).name == ai_batch.MANIFEST_FILE:
            read.append(1)
        return real(path)

    monkeypatch.setattr(batches, "_json_now", noted)
    out = _results(tmp_path)
    with agent() as client:
        run = _start(client, out)
        _until(client, run, ("waiting",))
        before = len(read)
        for _ in range(4):
            checked = _batch(client, run)["lastChecked"]
            _again(client, run)
            _wait(lambda: _batch(client, run)["lastChecked"] > checked)
        assert len(read) == before == 1  # the packing's own look
        google.finished = True
        google.answers = {f"s{number}": {"parent_name": "AI"} for number in range(22)}
        google.answers.update({f"s{number}c": {"kind": "none", "correction": False, "fields": []} for number in range(22)})
        batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["sheets"] == 22 and batch["result"]["checks"] == 17 and len(read) > before


def test_a_merge_reads_each_other_batchs_moves_once_and_resolves_each_path_once(tmp_path, monkeypatch):
    """In the agent, where only a few batches' lists of moves are kept: a scan gone since it was packed asked every other
    batch, whose list was read again for each such sheet."""
    from collections import Counter

    from ai_correction_seed import _pack
    from src.generic import handwriting, sheet_files
    from test_packing_many_moves import _other_batches

    out = _results(tmp_path)
    batches = _other_batches(tmp_path / "inputs", tmp_path)
    manifest = _pack(out, tmp_path / "batch")
    for number in range(10):
        (tmp_path / "inputs" / f"S{number}.jpg").unlink()
    monkeypatch.setattr(sheet_files, "_CACHE", {})
    plans, paths = Counter(), Counter()
    load, resolve = sheet_files.Locations._load_plan, handwriting._path_key

    def loaded(self, plan, stamp):
        if stamp is not None:
            plans[self.output_dir.name] += 1
        return load(self, plan, stamp)

    def resolved(path):
        paths[str(path)] += 1
        return resolve(path)

    monkeypatch.setattr(sheet_files.Locations, "_load_plan", loaded)
    monkeypatch.setattr(handwriting, "_path_key", resolved)
    read = {f"s{number}": ({"Parent_Name": "AI"}, []) for number in range(22)}
    counts = ai_batch.merge_answers(out, manifest, read)
    assert counts["sheets"] == 22 and counts["skipped"] == 0 and counts["scanAway"] == 10
    assert plans == {batch.name: 1 for batch in batches} and len(sheet_files._CACHE) <= 4
    assert len(paths) == 22 and set(paths.values()) == {1}
