"""Crossed-out offline handwriting and the explicit paid AI unsure-values pass."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic.fields import normalize_crator
from src.generic.handwriting_local import LocalTextReader, crossed_out

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1000, 1400]
ZONES = (
    {"id": "name", "kind": "handwriting", "name": "Name", "engine": "local", "charset": "name", "rect": [100, 500, 500, 80]},
    {"id": "note", "kind": "handwriting", "name": "Note", "engine": "local", "charset": "text", "rect": [100, 650, 500, 80]},
)


def _writing(crossed: bool) -> np.ndarray:
    image = np.full((100, 520), 245, np.uint8)
    cv2.putText(image, "FINAL ANSWER", (20, 68), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 35, 3, cv2.LINE_AA)
    if crossed:
        cv2.line(image, (12, 52), (508, 52), 25, 3, cv2.LINE_AA)
    return image


def test_crossed_out_detector_and_read_value(monkeypatch):
    clean, struck = _writing(False), _writing(True)
    assert crossed_out(struck) is True
    assert crossed_out(clean) is False

    monkeypatch.setattr("src.generic.handwriting_local.clean_crop", lambda crop: ([crop], True))
    monkeypatch.setattr("src.generic.handwriting_local.crossed_out", lambda crop: True)
    reader = LocalTextReader.__new__(LocalTextReader)
    reader.recognise_lines = lambda lines, charsets: [("replacement", [0.99] * 11)]
    result = reader.read([struck], ["text"])[0]
    assert result["crossed"] is True and result["low"] is True


@pytest.fixture()
def no_ai_key(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    real_read_text = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            raise FileNotFoundError(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    try:
        import win32cred  # type: ignore[import-not-found]

        monkeypatch.setattr(win32cred, "CredRead", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("no credential")))
    except ImportError:
        pass


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _seed_run(root: Path) -> Path:
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"zones": list(ZONES)}, PAGE)
    summary = {
        "format": 1, "app": "CRATOR", "templateName": "AI unsure", "templateId": "ai-unsure",
        "inputDir": str(inputs), "outputDir": str(out), "columns": ["Name", "Note"],
        "pageDimensions": PAGE, "counts": {"total": 3, "ok": 1, "review": 2, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Name", "Note"], "ai": [], "skipped": [], "aiReadOffline": []},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets = []
    handwriting = []
    for index in range(3):
        path = inputs / f"S{index}.jpg"
        values = {"Name": f"offline-{index}", "Note": f"confident-{index}"}
        sheets.append({
            "i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs",
            "status": "ok", "issues": [], "values": {"Name": "", "Note": ""},
            "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        })
        handwriting.append({
            "path": str(path), "rel": path.name, "values": values,
            "uncertain": ["Name"] if index in (0, 2) else [],
            "crossed": ["Name"] if index == 0 else [], "error": "",
        })
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in handwriting), encoding="utf-8")
    return out


def _open(client: TestClient, out: Path) -> str:
    response = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["dir"]


def _finish(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 60
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("AI unsure job did not finish")


FAKE_AI_WORKER = r"""
import json, os, pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template = map(pathlib.Path, sys.argv[1:4])
calls_path = output_dir / "ai-unsure-calls.json"
calls = []

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        self.page_dimensions = document["pageDimensions"]
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

def extract(self, crops):
    calls.append(len(crops))
    calls_path.write_text(json.dumps(calls), encoding="utf-8")
    empty = os.environ.get("FAKE_AI_EMPTY") == "1"  # the AI read nothing
    return ({name: "" if empty else "AI-" + name for name in self.key_to_name.values()}, [])

handwriting._Aligner = Aligner
handwriting.GeminiZoneExtractor.extract = extract
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-unsure")
"""


@pytest.fixture()
def fake_ai_worker(monkeypatch):
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-unsure":
            return real_popen(command, *args, **kwargs)
        return real_popen([
            sys.executable, "-c", FAKE_AI_WORKER,
            command[command.index("-i") + 1], command[command.index("--outputDir") + 1], command[command.index("--template") + 1],
        ], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


def test_ai_unsure_requires_a_key(client, tmp_path, no_ai_key):
    run = _open(client, _seed_run(tmp_path))
    response = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure"}, headers=ORIGIN)
    assert response.status_code == 400
    assert response.json()["detail"] == "No AI key is set up on this computer. Set up AI in Settings, or read the handwriting offline."


def test_ai_unsure_sends_only_flagged_sheets_and_replaces_only_flagged_values(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    out = _seed_run(tmp_path)
    run = _open(client, out)
    corrected = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 2, "values": {"Name": "teacher correction"}}, headers=ORIGIN)
    assert corrected.status_code == 200, corrected.text
    block = client.get("/api/runs/summary", params={"dir": run}).json()["handwriting"]
    assert (block["unsureBoxes"], block["unsureSheets"]) == (1, 1)

    started = client.post(
        "/api/runs/handwriting",
        json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1},
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    job = _finish(client, started.json()["id"])
    assert job["state"] == "done", job
    assert json.loads((out / ".crator" / "ai-unsure-calls.json").read_text(encoding="utf-8")) == [2]

    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"] == {"Name": "AI-Name", "Note": "confident-0"}
    assert rows[1]["values"] == {"Name": "offline-1", "Note": "confident-1"}
    assert rows[2]["values"] == {"Name": "teacher correction", "Note": "confident-2"}
    assert all(item["code"] not in ("icr_low", "hw_crossed") for item in rows[0]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["sheetsRead"] == 1 and reading["boxesReplaced"] == 1 and reading["when"]



def test_ai_unsure_keeps_the_offline_value_when_the_ai_reads_nothing(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_EMPTY", "1")
    out = _seed_run(tmp_path)
    run = _open(client, out)
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    job = _finish(client, started.json()["id"])
    assert job["state"] == "done", job
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    # nothing read: the unsure offline reading and its flag stay, and nothing counts as replaced
    assert rows[0]["values"]["Name"] == "offline-0"
    assert any(item["code"] in ("icr_low", "hw_crossed") and item.get("col") == "Name" for item in rows[0]["issues"])
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["boxesReplaced"] == 0
