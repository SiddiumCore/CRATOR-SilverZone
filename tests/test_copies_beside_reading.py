"""The JPG copies beside a reading with offline handwriting (ADR-059 addendum of 23 November 2026, ADR-054): they are
not held back from the bubble workers; each copy is made below normal priority while the bubble reading or the
handwriting reader is still at work and at normal priority after; the scans are moved only once every copy is made.
The handwriting worker is a stand-in."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time

import pytest

from src.utils import power
from tests.test_generic_api import client, _wait_done  # noqa: F401  (fixture)
from tests.test_handwriting_choice import LOCAL_ONE, _mixed_template, no_ai_key  # noqa: F401

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="thread priorities are Windows'")


@windows_only
def test_a_thread_goes_below_normal_and_back():
    seen = []

    def body():
        seen.append(power.thread_priority())
        seen.append(power.yield_to_reading(True))
        seen.append(power.thread_priority())
        seen.append(power.yield_to_reading(False))
        seen.append(power.thread_priority())

    thread = threading.Thread(target=body)
    thread.start()
    thread.join()
    assert seen == [power.THREAD_PRIORITY_NORMAL, True, power.THREAD_PRIORITY_BELOW_NORMAL, True, power.THREAD_PRIORITY_NORMAL]
    assert power.thread_priority() == power.THREAD_PRIORITY_NORMAL  # only the calling thread changed


@pytest.mark.skipif(sys.platform == "win32", reason="elsewhere nothing is changed")
def test_elsewhere_nothing_changes():
    assert power.yield_to_reading(True) is False and power.thread_priority() == power.THREAD_PRIORITY_NORMAL


READING_WORKER = r"""
import json, pathlib, sys, time
out, said = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
started = time.time()
time.sleep(float(sys.argv[3]))
(out / "handwriting.jsonl").write_text("", encoding="utf-8")
said.write_text(json.dumps({"started": started, "ended": time.time()}), encoding="utf-8")
"""


@pytest.fixture()
def reading_worker(monkeypatch, tmp_path):
    """The handwriting worker as a stand-in that reads for 2.5 s and says when it started and ended."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    said = tmp_path / "reader-said.json"

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        out = command[command.index("--outputDir") + 1]
        return real_popen([sys.executable, "-c", READING_WORKER, out, str(said), "2.5"], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return said


@windows_only
def test_copies_yield_while_the_reading_goes_on_and_the_move_waits_for_them(client, tmp_path, reading_worker, monkeypatch, no_ai_key):
    import agent.app as agent_app
    from agent import run_end
    from tests.test_bundle_batches import _bundles, _copies_done, _session, _start

    monkeypatch.setattr("agent.cpu_budget.os.cpu_count", lambda: 4)  # one copy worker: the copies come one after another
    copies = []
    real_copy = agent_app.compress_image_file

    def slow_copy(source, dest, stop=None, *args, **kwargs):
        started = time.time()
        priority = power.thread_priority()
        time.sleep(0.6)
        real_copy(source, dest, stop, *args, **kwargs)
        copies.append({"started": started, "ended": time.time(), "priority": priority})

    monkeypatch.setattr(agent_app, "compress_image_file", slow_copy)
    hooked = []

    def hook(batch_dir, run_id, scans_dir, choice, outcome, wait_for):
        hooked.append({"at": time.time(), "ready": wait_for(), "copies": len(copies)})
        deadline = time.time() + 60
        while not wait_for() and time.time() < deadline:
            time.sleep(0.05)
        hooked.append({"at": time.time(), "ready": wait_for(), "copies": len(copies)})

    run_end.set_after_run(hook)
    try:
        template_id = _mixed_template(client, (LOCAL_ONE,), name="Copies beside the reading")
        names = [f"s{i}.jpeg" for i in range(8)]
        scans = _bundles(tmp_path / "1. Input", {"EBDL002": names})
        session_id = _session(client)
        response = _start(client, session_id, scans, tmp_path / "2. Output", compressJpg="true", templateId=template_id,
                          handwritingEngine="local")
        assert response.status_code == 200, response.text
        started = response.json()
        assert started["cpuBudget"]["jpg_below_normal"] is True and started["compression"]["workers"] == 1
        assert _wait_done(client, session_id, timeout=90)["state"] == "done"
        assert _copies_done(client, session_id)["state"] == "done"
        for _ in range(400):
            if len(hooked) >= 2:
                break
            time.sleep(0.05)
    finally:
        run_end.set_after_run(None)

    from datetime import datetime

    reading = json.loads(reading_worker.read_text(encoding="utf-8"))
    record = json.loads(next((tmp_path / "2. Output").glob("Batches/*/.crator/run.json")).read_text(encoding="utf-8"))
    bubbles_ended = datetime.fromisoformat(record["finished"]).timestamp()
    first_end = min(reading["ended"], bubbles_ended)  # until then both readers are at work
    last_end = max(reading["ended"], bubbles_ended)  # from then on neither is
    assert len(copies) == len(names)
    during = [copy for copy in copies if copy["started"] < first_end - 0.2]
    after = [copy for copy in copies if copy["started"] > last_end + 0.5]
    assert during and after, (reading, copies)  # the copies outlast the stand-in's reading
    assert {copy["priority"] for copy in during} == {power.THREAD_PRIORITY_BELOW_NORMAL}
    assert {copy["priority"] for copy in after} == {power.THREAD_PRIORITY_NORMAL}
    # The scans' move (the work after the run) waits until every copy is made.
    assert len(hooked) == 2 and hooked[1]["ready"] is True
    assert hooked[1]["at"] >= max(copy["ended"] for copy in copies)
    if hooked[0]["copies"] < len(names):
        assert hooked[0]["ready"] is False


def test_copies_without_offline_handwriting_are_held_back_as_before(client, tmp_path):
    from tests.test_bundle_batches import _bundles, _copies_done, _session, _start

    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "2. Output", compressJpg="true")
    assert response.status_code == 200, response.text
    budget = response.json()["cpuBudget"]
    assert budget["jpg_below_normal"] is False
    assert response.json()["compression"]["workers"] == max(1, budget["jpg_worker_reserve"])
    assert _copies_done(client, session_id)["state"] == "done"
    assert _wait_done(client, session_id)["state"] == "done"
