"""End-to-end tests of the generic-platform API (real engine, real subprocess)."""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:5757"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def _inputs(tmp_path: Path) -> Path:
    folder = tmp_path / "sheets"
    folder.mkdir()
    shutil.copy(ROOT / "inputs" / "Input_1.jpeg", folder / "Input_1.jpeg")
    shutil.copy(ROOT / "inputs" / "Input_2.jpeg", folder / "Input_2.jpeg")
    return folder


def _wait_done(client, session_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/session/{session_id}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            return status
        time.sleep(0.4)
    raise AssertionError(f"run did not finish: {status}")


def test_library_lists_builtin_with_thumbnail(client):
    templates = client.get("/api/templates").json()["templates"]
    olympiad = next(item for item in templates if item["id"] == "olympiad-50")
    assert olympiad["builtin"] is True
    assert olympiad["questions"] == 50
    assert olympiad["zones"]["barcode"] == 3
    image = client.get("/api/templates/olympiad-50/thumbnail")
    assert image.status_code == 200 and image.content[:2] == b"\xff\xd8"


def test_template_crud_duplicate_import_export(client):
    duplicated = client.post("/api/templates/olympiad-50/duplicate", json={"name": "My copy"}, headers=ORIGIN)
    assert duplicated.status_code == 200, duplicated.text
    template_id = duplicated.json()["template"]["id"]
    assert template_id == "my-copy"
    document = client.get(f"/api/templates/{template_id}").json()["document"]
    document["crator"]["description"] = "edited"
    saved = client.post("/api/templates", json={"document": document, "id": template_id}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    # Built-ins stay read-only.
    builtin = client.get("/api/templates/olympiad-50").json()["document"]
    refused = client.post("/api/templates", json={"document": builtin, "id": "olympiad-50"}, headers=ORIGIN)
    assert refused.status_code == 400
    exported = client.get(f"/api/templates/{template_id}/export")
    assert exported.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(exported.content)).namelist()
    assert "template.json" in names and "omr_marker.jpg" in names
    imported = client.post("/api/templates/import", files={"file": ("copy.zip", exported.content, "application/zip")}, headers=ORIGIN)
    assert imported.status_code == 200, imported.text
    assert imported.json()["template"]["id"] != template_id
    assert client.delete(f"/api/templates/{template_id}", headers=ORIGIN).status_code == 200
    assert client.delete("/api/templates/olympiad-50", headers=ORIGIN).status_code == 400


def test_validate_reports_friendly_errors(client):
    document = client.get("/api/templates/olympiad-50").json()["document"]
    document["crator"]["fields"][0]["origin"] = [5000, 10]
    result = client.post("/api/templates/validate", json={"document": document}, headers=ORIGIN).json()
    assert result["ok"] is False and "outside the page" in result["error"]


def test_quick_test_reads_sample_sheets(client, tmp_path):
    folder = _inputs(tmp_path)
    result = client.post(
        "/api/templates/test",
        json={"templateId": "olympiad-50", "inputDir": str(folder), "count": 2},
        headers=ORIGIN,
    )
    assert result.status_code == 200, result.text
    payload = result.json()
    assert len(payload["sheets"]) == 2
    first = payload["sheets"][0]
    assert first["aligned"] is True
    assert first["values"]["F001"] == "C"
    assert first["values"]["Subject S Code"] == "S93400"
    assert first["image"].startswith("data:image/jpeg;base64,")
    assert payload["overlay"]["fields"]


def test_full_run_review_edit_export(client, tmp_path, monkeypatch):
    launches = []
    real_popen = subprocess.Popen
    def capture(command, **options):
        if "--numThreads" in command:
            launches.append(options)
        return real_popen(command, **options)
    monkeypatch.setattr(subprocess, "Popen", capture)
    folder = _inputs(tmp_path)
    output = tmp_path / "results"
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    started = client.post(
        f"/session/{session_id}/run",
        data={
            "templateId": "olympiad-50",
            "inputDirPath": str(folder),
            "outputDirPath": str(output),
            "numThreads": "2",
            "outputFormats": "csv,xlsx",
        },
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert status["counts"]["total"] == 2
    assert len(launches) == 1
    if os.name == "nt":
        assert launches[0]["creationflags"] == subprocess.CREATE_NO_WINDOW
        assert launches[0]["stdin"] == subprocess.DEVNULL
    elif os.name == "posix":
        assert "creationflags" not in launches[0]
    assert (output / "results.csv").is_file() and (output / "results.xlsx").is_file()
    # Input folder is never modified anymore (no marker/config copies).
    assert sorted(path.name for path in folder.iterdir()) == ["Input_1.jpeg", "Input_2.jpeg"]

    runs = client.get("/api/runs").json()["runs"]
    assert any(Path(item["dir"]) == output.resolve() for item in runs)
    summary = client.get("/api/runs/summary", params={"dir": str(output)}).json()
    # Input_2 questions 11-19 hold a lone cross: read as the answer and flagged (owner, 4 November 2026, ADR-047).
    assert summary["statusCounts"]["ok"] == 1 and summary["statusCounts"]["review"] == 1
    assert len(summary["questions"]) == 50
    sheets = client.get("/api/runs/sheets", params={"dir": str(output)}).json()
    assert sheets["total"] == 2
    first = sheets["sheets"][0]
    assert first["values"]["Paper Type"] == "00AA"
    image = client.get("/api/runs/sheet/image", params={"dir": str(output), "i": first["i"], "w": 600})
    assert image.status_code == 200 and image.content[:2] == b"\xff\xd8"

    edited = client.post(
        "/api/runs/sheet/edit",
        json={"dir": str(output), "i": first["i"], "values": {"F001": "D"}},
        headers=ORIGIN,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["sheet"]["values"]["F001"] == "D"
    assert "F001" in edited.json()["sheet"]["edited"]
    exported = client.post("/api/runs/export", json={"dir": str(output), "formats": ["csv"]}, headers=ORIGIN)
    assert exported.status_code == 200, exported.text
    rows = list(csv.DictReader(open(output / "results.csv", encoding="utf-8-sig")))
    assert rows[0]["F001"] == "D"  # a correction stands in both readings; the files hold one (ADR-044, 4 November 2026)
    assert "Edited: F001" in rows[0]["Review Notes"]
    audit = (output / ".crator" / "audit.jsonl").read_text(encoding="utf-8")
    assert '"from": "C"' in audit and '"to": "D"' in audit


def test_unknown_results_folder_is_refused(client, tmp_path):
    response = client.get("/api/runs/summary", params={"dir": str(tmp_path)})
    assert response.status_code == 403


def test_run_rejects_missing_template(client, tmp_path):
    folder = _inputs(tmp_path)
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    response = client.post(
        f"/session/{session_id}/run",
        data={"templateId": "does-not-exist", "inputDirPath": str(folder), "outputDirPath": str(tmp_path / "o")},
        headers=ORIGIN,
    )
    assert response.status_code == 400
    assert "not found" in response.json()["detail"]
