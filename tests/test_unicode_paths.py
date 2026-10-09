"""Non-ASCII folder names (Hindi input, Cyrillic output) must work end to end."""

from __future__ import annotations

import shutil

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.test_generic_api import ORIGIN, ROOT, _wait_done


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "उपयोगकर्ता"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_imread_imwrite_roundtrip_unicode(tmp_path):
    import src  # noqa: F401  (installs the unicode-safe cv2 functions)

    path = tmp_path / "परीक्षा" / "छवि.png"
    path.parent.mkdir()
    image = np.full((20, 30), 127, np.uint8)
    assert cv2.imwrite(str(path), image)
    loaded = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    assert loaded is not None and loaded.shape == (20, 30)
    assert cv2.imread(str(tmp_path / "नहीं.png")) is None


def test_run_and_quick_test_with_unicode_folders(client, tmp_path):
    inputs = tmp_path / "परीक्षा 2026"
    inputs.mkdir()
    shutil.copy(ROOT / "inputs" / "Input_1.jpeg", inputs / "छात्र_1.jpeg")
    shutil.copy(ROOT / "inputs" / "Input_2.jpeg", inputs / "Input_2.jpeg")
    output = tmp_path / "тест результаты"
    tested = client.post("/api/templates/test", json={"templateId": "olympiad-50", "inputDir": str(inputs),
        "count": 2}, headers=ORIGIN).json()
    assert all(sheet["status"] != "error" for sheet in tested["sheets"]), tested["sheets"]
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    started = client.post(
        f"/session/{session_id}/run",
        data={"templateId": "olympiad-50", "inputDirPath": str(inputs), "outputDirPath": str(output),
            "numThreads": "2", "outputFormats": "csv,xlsx"},
        headers=ORIGIN,
    )
    assert started.status_code == 200, started.text
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert status["counts"]["error"] == 0 and status["counts"]["total"] == 2
    sheets = client.get("/api/runs/sheets", params={"dir": str(output)}).json()["sheets"]
    first = next(sheet for sheet in sheets if sheet["file"] == "छात्र_1.jpeg")
    assert first["values"]["F001"] == "C"
    image = client.get("/api/runs/sheet/image", params={"dir": str(output), "i": first["i"], "w": 300})
    assert image.status_code == 200
