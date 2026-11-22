"""The agent's side of printed values read once (ADR-061): the Settings switch reaches the reader (a run and Results'
Read handwriting), run.json records what the reading read once (under run.json's lock), and the drawer is told whether
each printed value may be read once and why not. The handwriting worker is a stand-in."""

from __future__ import annotations

import json
import subprocess
import sys

import cv2
import numpy as np
import pytest

from src.generic import print_reuse
from tests.test_generic_api import _wait_done, client  # noqa: F401  (fixture)
from tests.test_handwriting_choice import LOCAL_ONE, _mixed_template, _run, _run_json, no_ai_key  # noqa: F401

RECORD = {"version": 1, "readOnce": {"Subject_Printed": {"reused": 7, "read": 5, "prints": 1}}, "sheetsAuditedOnProcessor": 2,
          "refused": {"Code_Printed": "Its print is too small."}}

READ_ONCE_WORKER = r"""
import json, pathlib, sys

pytestmark = pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
row = {"path": str(out / "not-a-sheet.jpg"), "rel": "not-a-sheet.jpg", "values": {}, "uncertain": [], "error": ""}
(out / "handwriting.jsonl").write_text(json.dumps(row) + chr(10), encoding="utf-8")
(out / "handwriting.reuse.json").write_text(sys.argv[2], encoding="utf-8")
"""


@pytest.fixture()
def read_once_worker(monkeypatch):
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    commands = []

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        commands.append(list(command))
        return real_popen([sys.executable, "-c", READ_ONCE_WORKER, command[command.index("--outputDir") + 1], json.dumps(RECORD)], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return commands


def _value(command, flag):
    return command[command.index(flag) + 1]


def test_read_once_is_on_by_default_off_reaches_the_reader_and_run_json_records_it(client, tmp_path, read_once_worker, no_ai_key):
    template_id = _mixed_template(client, (LOCAL_ONE,), name="Read once choice")
    for name, extra, want in (("a", {}, "on"), ("b", {"printedReadOnce": "off"}, "off"), ("c", {"printedReadOnce": "on"}, "on")):
        session_id, started = _run(client, tmp_path, name, handwritingEngine="local", templateId=template_id, **extra)
        assert started.status_code == 200, started.text
        status = _wait_done(client, session_id)
        assert status["state"] == "done", status
        assert _value(read_once_worker[-1], "--hwReadOnce") == want
    record = _run_json(tmp_path / "a" / "results")["handwriting"]["readOnce"]
    assert record == {key: RECORD[key] for key in ("readOnce", "sheetsAuditedOnProcessor", "refused")}


def test_results_read_handwriting_records_what_it_read_once_and_forgets_an_earlier_reading(tmp_path):
    record_dir = tmp_path / ".crator"
    record_dir.mkdir()
    (record_dir / "run.json").write_text(json.dumps({"handwriting": {"engine": "local", "readOnce": {"readOnce": {"old": {}}}}}), encoding="utf-8")
    (record_dir / print_reuse.RECORD_FILE).write_text(json.dumps(RECORD), encoding="utf-8")
    assert print_reuse.record_read_once(tmp_path)
    handwriting = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))["handwriting"]
    assert handwriting["engine"] == "local" and handwriting["readOnce"]["readOnce"] == RECORD["readOnce"]
    (record_dir / print_reuse.RECORD_FILE).unlink()  # a reading with nothing read once
    assert print_reuse.record_read_once(tmp_path)
    assert "readOnce" not in json.loads((record_dir / "run.json").read_text(encoding="utf-8"))["handwriting"]
    (record_dir / "run.json").write_text(json.dumps({"columns": []}), encoding="utf-8")
    assert not print_reuse.record_read_once(tmp_path)  # no handwriting record to change


def test_results_read_handwriting_passes_the_switch(client, tmp_path, read_once_worker, no_ai_key):
    """Results' Read handwriting follows Settings too (the page sends printedReadOnce)."""
    template_id = _mixed_template(client, (LOCAL_ONE,), name="Read once again")
    session_id, started = _run(client, tmp_path, "r", handwritingEngine="local", templateId=template_id)
    assert started.status_code == 200, started.text
    _wait_done(client, session_id)
    out = tmp_path / "r" / "results"
    origin = {"Origin": "http://127.0.0.1:5757"}
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=origin).json()["dir"]
    for value, want in (("off", "off"), (None, "on")):
        body = {"dir": run, "engine": "local", "formats": ["csv"], "infoThreads": 1, **({"printedReadOnce": value} if value else {})}
        job = client.post("/api/runs/handwriting", json=body, headers=origin)
        assert job.status_code == 200, job.text
        for _ in range(600):
            state = client.get(f"/api/jobs/{job.json()['id']}").json()["state"]
            if state not in ("queued", "running"):
                break
            import time

            time.sleep(0.05)
        assert _value(read_once_worker[-1], "--hwReadOnce") == want
    assert _run_json(out)["handwriting"]["readOnce"]["readOnce"] == RECORD["readOnce"]


def test_the_drawer_is_told_which_printed_values_can_be_read_once(client, tmp_path):
    """Names never; a box whose picture shows no print, or a value without its own box, cannot be; a large print can."""
    from agent.api_drawer import drafts_root

    folder = drafts_root() / "0123456789abcdef0123456789abcdef"
    folder.mkdir(parents=True, exist_ok=True)
    picture = np.full((400, 800, 3), 250, np.uint8)
    cv2.putText(picture, "006", (40, 140), cv2.FONT_HERSHEY_DUPLEX, 1.25, (20, 20, 20), 3, cv2.LINE_AA)
    cv2.imwrite(str(folder / "reference.jpg"), picture)
    (folder / "meta.json").write_text(json.dumps({"name": "draft", "pages": []}), encoding="utf-8")
    values = [{"name": "Class_Printed", "rect": [30, 90, 120, 70]}, {"name": "Participant_Name_Printed", "rect": [30, 90, 120, 70], "charset": "name"},
              {"name": "Section_Printed", "rect": [400, 250, 100, 60]}, {"name": "Serial_Printed"}]
    answer = client.post("/api/drawer/read-once", json={"draftId": folder.name, "values": values}, headers={"Origin": "http://127.0.0.1:5757"})
    assert answer.status_code == 200, answer.text
    verdicts = {item["name"]: item for item in answer.json()["values"]}
    assert verdicts["Class_Printed"]["ok"] and verdicts["Class_Printed"]["reason"] == ""
    assert not verdicts["Participant_Name_Printed"]["ok"] and "Names" in verdicts["Participant_Name_Printed"]["reason"]
    assert not verdicts["Section_Printed"]["ok"] and "no print" in verdicts["Section_Printed"]["reason"]
    assert not verdicts["Serial_Printed"]["ok"] and "own box" in verdicts["Serial_Printed"]["reason"]


def test_the_worker_reads_once_unless_told_off(monkeypatch, tmp_path):
    import main
    from src.generic import handwriting

    seen = []
    monkeypatch.setattr(handwriting, "run_handwriting_extraction", lambda **kwargs: seen.append(kwargs["read_once"]))
    base = ["-i", str(tmp_path), "--outputDir", str(tmp_path / "out"), "--handwritingOnly", "--template", str(tmp_path / "t.json")]
    for extra, want in (([], True), (["--hwReadOnce", "on"], True), (["--hwReadOnce", "off"], False)):
        main._run_for_args(main.parse_args(base + extra))
    assert seen == [True, True, False]
