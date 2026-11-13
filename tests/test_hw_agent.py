"""The agent's side of reading handwriting on the graphics card (ADR-059): the Settings choice reaches the reader,
the reader gets every processor but one or two once the bubbles and JPG copies are done, the Process screen is told
where the handwriting is read, and run.json records it. The handwriting worker is a stand-in."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from src.generic import hw_card
from tests.test_generic_api import client  # noqa: F401  (fixture)
from tests.test_handwriting_choice import LOCAL_ONE, _mixed_template, _run, _run_json, no_ai_key  # noqa: F401
from tests.test_generic_api import _wait_done

DEVICE_WORKER = r"""
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
print("CRATOR_HW_DEVICE message=Reading handwriting on the graphics card (Test Card)", flush=True)
(out / "handwriting.device.json").write_text(json.dumps({"used": "card", "name": "Test Card", "reason": "", "lines": 3,
    "linesReread": 0, "sheetsReread": 0, "largestDrift": 0.0001, "audits": 1, "dropped": False}), encoding="utf-8")
row = {"path": str(out / "not-a-sheet.jpg"), "rel": "not-a-sheet.jpg", "values": {}, "uncertain": [], "error": ""}
(out / "handwriting.jsonl").write_text(json.dumps(row) + chr(10), encoding="utf-8")
"""


@pytest.fixture()
def device_worker(monkeypatch):
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    commands = []

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        commands.append(list(command))
        return real_popen([sys.executable, "-c", DEVICE_WORKER, command[command.index("--outputDir") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return commands


def _value(command, flag):
    return command[command.index(flag) + 1]


def test_automatic_is_the_default_and_off_reaches_the_reader(client, tmp_path, device_worker, no_ai_key):
    template_id = _mixed_template(client, (LOCAL_ONE,), name="Card choice")
    for name, extra, want in (("a", {}, "auto"), ("b", {"handwritingDevice": "off"}, "off"), ("c", {"handwritingDevice": "auto"}, "auto")):
        session_id, started = _run(client, tmp_path, name, handwritingEngine="local", templateId=template_id, **extra)
        assert started.status_code == 200, started.text
        _wait_done(client, session_id)
        assert _value(device_worker[-1], "--hwDevice") == want
        final = int(_value(device_worker[-1], "--hwProcessesFinal"))
        assert final >= int(_value(device_worker[-1], "--hwProcessesAfter"))


def test_the_process_screen_is_told_where_and_run_json_records_it(client, tmp_path, device_worker, no_ai_key):
    template_id = _mixed_template(client, (LOCAL_ONE,), name="Card shown")
    session_id, started = _run(client, tmp_path, "d", handwritingEngine="local", templateId=template_id)
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert status["contactProgress"]["device"] == "Reading handwriting on the graphics card (Test Card)"
    device = _run_json(tmp_path / "d" / "results")["handwriting"]["device"]
    assert device["used"] == "card" and device["name"] == "Test Card" and device["lines"] == 3


def test_the_device_line_is_the_latest_one():
    log = "CRATOR_HW_DEVICE message=Reading handwriting on the graphics card (A)\nother\nCRATOR_HW_DEVICE message=The graphics card stopped (x); reading continues on the processor\r\n"
    assert hw_card.hw_device_message(log) == "The graphics card stopped (x); reading continues on the processor"
    assert hw_card.hw_device_message("") == ""
