"""Settings' graphics card panel through the agent (agent/graphics_card.py, ADR-059 item 36): the cheap diagnosis,
Check now as a job in a worker process (a stand-in here: the real check is tests/test_hw_check.py), its result kept,
never while CRATOR reads sheets on this computer, and a run that starts stops a check."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time

import pytest

from agent import graphics_card
from src.generic import hw_adapters, hw_card, hw_check
from tests.test_generic_api import client  # noqa: F401  (fixture)
from tests.test_handwriting_choice import LOCAL_ONE, _mixed_template, _run, no_ai_key  # noqa: F401
from tests.test_generic_api import _wait_done
from tests.test_hw_check import BASIC, DRIVERS, RTX

ORIGIN = {"Origin": "http://127.0.0.1:5757"}

CHECK_WORKER = r"""
import json, pathlib, sys, time
out, how = pathlib.Path(sys.argv[1]), sys.argv[2]
print("CRATOR_HW_CHECK message=Reading test sheets on the graphics card", flush=True)
if how == "slow":
    time.sleep(60)
if how == "crash":
    print("something broke", flush=True)
    sys.exit(3)
facts = {"outcome": "read", "card": "NVIDIA GeForce RTX 4060", "sheets": 48, "values": 576, "processes": 2,
         "cardRate": 40.0, "processorRate": 20.0, "audits": 9, "detail": ""}
if how == "refused":
    facts = {"outcome": "refused", "card": "NVIDIA GeForce RTX 4060", "reason": "the graphics card could not be used",
             "detail": "D3D12 device removed"}
out.write_text(json.dumps(facts), encoding="utf-8")
print("CRATOR_HW_CHECK message=Done", flush=True)
"""


@pytest.fixture()
def one_card(monkeypatch):
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_check, "package_installed", lambda: True)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [RTX, BASIC])
    monkeypatch.setattr(hw_check, "drivers", lambda: DRIVERS)


@pytest.fixture()
def check_worker(monkeypatch):
    """The check's worker as a stand-in; ``state["how"]``: read / refused / slow / crash. Records each command, its
    options and the process."""
    real_popen = subprocess.Popen
    state = {"how": "read", "started": []}

    def fake_popen(command, *args, **kwargs):
        if "--hwCheck" not in command:
            return real_popen(command, *args, **kwargs)
        out = command[command.index("--hwCheck") + 1]
        process = real_popen([sys.executable, "-c", CHECK_WORKER, out, state["how"]], *args, **kwargs)
        state["started"].append((list(command), dict(kwargs), process))
        return process

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return state


def _job_done(client, job_id, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"the check did not end: {job}")


def test_the_panel_says_what_windows_lists_and_starts_nothing(client, one_card, check_worker):
    state = client.get("/api/graphics-card").json()
    assert state["status"] == hw_check.FOUND and state["card"]["name"] == "NVIDIA GeForce RTX 4060"
    assert [a["note"] for a in state["adapters"]] == ["Automatic uses this one", "Windows' own display without a graphics card driver: not used"]
    assert state["adapters"][0]["driverVersion"] == "32.0.15.6094" and state["checked"] is None
    assert state["job"] is None and state["reading"] is False
    assert check_worker["started"] == []


def test_check_now_runs_the_worker_headless_and_keeps_its_result(client, one_card, check_worker, tmp_path):
    started = client.post("/api/graphics-card/check", headers=ORIGIN)
    assert started.status_code == 200, started.text
    job = _job_done(client, started.json()["job"]["id"])
    assert job["state"] == "done", job
    result = job["result"]
    assert result["status"] == hw_check.READY
    assert result["summary"] == "NVIDIA GeForce RTX 4060: CRATOR can read handwriting on it, about 2.0 times as fast as the processor on CRATOR's test sheets."
    command, options, process = check_worker["started"][0]
    assert command[command.index("--processes") + 1] == str(graphics_card.reader_processes())
    if sys.platform == "win32":
        assert options["creationflags"] & subprocess.CREATE_NO_WINDOW
    assert process.poll() is not None
    kept = json.loads((tmp_path / "userdata" / graphics_card.RESULT_FILE).read_text(encoding="utf-8"))
    assert kept["card"] == "NVIDIA GeForce RTX 4060" and kept["facts"]["when"]
    state = client.get("/api/graphics-card").json()  # shown until the next check
    assert state["status"] == hw_check.READY and state["details"][0] == f"Checked {kept['facts']['when']}."


def test_a_failed_check_says_the_reason_and_keeps_the_drivers_words_off_screen(client, one_card, check_worker):
    check_worker["how"] = "refused"
    job = _job_done(client, client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]["id"])
    result = job["result"]
    assert result["status"] == hw_check.FAILED
    assert result["summary"] == "NVIDIA GeForce RTX 4060: CRATOR could not use it (the graphics card could not be used)."
    assert "Update the graphics driver" in result["todo"]
    assert "D3D12" not in " ".join([result["summary"], result["todo"], *result["details"]])
    assert result["checked"]["detail"] == "D3D12 device removed"  # for support, in the agent's answer and record


def test_a_worker_that_breaks_is_said_as_a_failed_check(client, one_card, check_worker):
    check_worker["how"] = "crash"
    result = _job_done(client, client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]["id"])["result"]
    assert result["status"] == hw_check.FAILED and "(the check stopped with an error)" in result["summary"]
    assert result["checked"]["detail"] == "exit 3: something broke"


def test_a_check_that_takes_too_long_is_ended(client, one_card, check_worker, monkeypatch):
    monkeypatch.setattr(graphics_card, "JOB_TIMEOUT", 2.0)
    check_worker["how"] = "slow"
    result = _job_done(client, client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]["id"])["result"]
    assert result["status"] == hw_check.FAILED and "(the check did not finish within 2 seconds)" in result["summary"]
    assert check_worker["started"][0][2].poll() is not None  # its process was ended


def test_without_the_card_part_or_a_card_no_worker_is_started(client, monkeypatch, check_worker):
    monkeypatch.setattr(hw_check, "drivers", lambda: [])
    monkeypatch.setattr(hw_card, "provider_available", lambda: False)
    monkeypatch.setattr(hw_check, "package_installed", lambda: False)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [RTX])
    result = _job_done(client, client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]["id"])["result"]
    assert result["status"] == hw_check.NOT_INSTALLED
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_check, "package_installed", lambda: True)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [BASIC])
    result = _job_done(client, client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]["id"])["result"]
    assert result["status"] == hw_check.NONE
    assert check_worker["started"] == []


def test_a_second_press_while_a_check_runs_is_the_same_check(client, one_card, check_worker):
    check_worker["how"] = "slow"
    first = client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]
    second = client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]
    assert first["id"] == second["id"]
    assert client.get("/api/graphics-card").json()["job"]["id"] == first["id"]
    client.app.state.graphics_check.stop_for_run()
    assert client.get(f"/api/jobs/{first['id']}").json()["state"] == "cancelled"


def test_a_run_that_begins_while_a_check_is_being_started_stops_it(tmp_path, monkeypatch):
    """WP-A's review: Check now asks whether CRATOR reads, then registers its job. A run beginning in between (it is
    active, then stops any check) must find that job and stop it: stop_for_run waits for the start under way."""
    from pathlib import Path

    from agent.jobs import JobManager

    jobs = JobManager()
    inside, go = threading.Event(), threading.Event()
    run = {"active": False}

    def runs_active():
        answer = run["active"]  # asked now: no run yet
        inside.set()
        go.wait(10)  # the start is here: answered, its job not registered yet
        return answer

    check = graphics_card.GraphicsCheck(jobs=jobs, worker_command=lambda: [], cwd=Path(tmp_path), popen_options={},
                                        terminate=lambda process: None, runs_active=runs_active, data_dir=tmp_path)
    monkeypatch.setattr(check, "_work", lambda job: {"waited": job.cancel_event.wait(10)})
    started = {}
    starting = threading.Thread(target=lambda: started.setdefault("job", check.start()))
    starting.start()
    assert inside.wait(5)
    run["active"] = True  # the run begins: active from now on, and it stops any check
    stopping = threading.Thread(target=check.stop_for_run)
    stopping.start()
    time.sleep(0.3)
    assert stopping.is_alive()  # it waits for the start under way, instead of finding no check
    go.set()
    starting.join(5)
    stopping.join(25)
    assert not stopping.is_alive()
    assert jobs.get(started["job"]["id"])["state"] == "cancelled"
    with pytest.raises(graphics_card.Refused):  # asked after the run began: refused
        check.start()


def test_check_now_is_refused_while_handwriting_is_read_from_results(client, one_card, check_worker):
    release = threading.Event()
    reading = client.app.state.jobs.start("handwriting", lambda job: release.wait(30), label="Handwriting for a batch")
    try:
        refused = client.post("/api/graphics-card/check", headers=ORIGIN)
        assert refused.status_code == 409
        assert refused.json()["detail"] == "CRATOR is reading sheets on this computer: check the graphics card after that reading ends."
        assert client.get("/api/graphics-card").json()["reading"] is True
    finally:
        release.set()
    _job_done(client, reading["id"])
    after = client.post("/api/graphics-card/check", headers=ORIGIN)
    assert after.status_code == 200
    assert _job_done(client, after.json()["job"]["id"])["result"]["status"] == hw_check.READY
    assert check_worker["started"]


SLOW_HANDWRITING = r"""
import pathlib, sys, time
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
time.sleep(float(sys.argv[2]))
(out / "handwriting.jsonl").write_text("", encoding="utf-8")
"""


@pytest.fixture()
def slow_reader(monkeypatch, check_worker):
    """A run's handwriting reader as a stand-in that takes a few seconds (the check worker's stand-in stays)."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    fake = subprocess.Popen  # the check worker's stand-in

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return fake(command, *args, **kwargs)
        return fake([sys.executable, "-c", SLOW_HANDWRITING, command[command.index("--outputDir") + 1], "6"], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    return check_worker


def test_check_now_is_refused_while_a_run_reads_and_a_run_stops_a_check(client, tmp_path, one_card, slow_reader, no_ai_key):
    slow_reader["how"] = "slow"
    check = client.post("/api/graphics-card/check", headers=ORIGIN).json()["job"]
    deadline = time.time() + 15
    while not slow_reader["started"] and time.time() < deadline:
        time.sleep(0.1)
    process = slow_reader["started"][0][2]
    template_id = _mixed_template(client, (LOCAL_ONE,), name="Card check")
    session_id, started = _run(client, tmp_path, "r", handwritingEngine="local", templateId=template_id)
    assert started.status_code == 200, started.text
    # The run stopped the check before its readers started: its process is gone and nothing was kept.
    assert _job_done(client, check["id"])["state"] == "cancelled"
    assert process.poll() is not None
    assert client.get("/api/graphics-card").json()["checked"] is None
    refused = client.post("/api/graphics-card/check", headers=ORIGIN)
    assert refused.status_code == 409 and "after that reading ends" in refused.json()["detail"]
    assert _wait_done(client, session_id)["state"] == "done"
    assert client.post("/api/graphics-card/check", headers=ORIGIN).status_code == 200
