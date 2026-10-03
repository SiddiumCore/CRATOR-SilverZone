"""Drawer end to end through the API: upload, align, auto-detect, save, read other scans."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_generic_api import ORIGIN, ROOT

INPUTS = [ROOT / "inputs" / "Input_1.jpeg", ROOT / "inputs" / "Input_2.jpeg"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _document(aligned: dict, detected: dict, name: str) -> dict:
    """The document the drawer UI builds (blankDocument + detected fields/zones)."""
    return {
        "pageDimensions": aligned["pageDimensions"],
        "bubbleDimensions": [30, 30],
        "fieldBlocks": {},
        "preProcessors": aligned.get("preProcessors") or [],
        "emptyValue": "",
        "crator": {
            "schema": 2,
            "name": name,
            "description": "",
            "source": "drawer",
            "validation": "standard",
            "processing": aligned["processing"],
            "fields": [{k: v for k, v in field.items() if k not in ("confidence", "detected")} for field in detected["fields"]],
            "zones": [dict(zone, autoName=True) for zone in detected["zones"]],
            "reference": "reference.jpg",
        },
    }


@pytest.mark.parametrize("source", [0, 1])
def test_template_drawn_from_one_scan_reads_both(client, source):
    upload = client.post("/api/drawer/document", files={"file": (INPUTS[source].name, INPUTS[source].read_bytes(), "image/jpeg")}, headers=ORIGIN)
    assert upload.status_code == 200, upload.text
    draft = upload.json()["draftId"]
    aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
    assert aligned["found"], aligned
    width, height = aligned["pageDimensions"]
    assert width == 1240 and 1550 < height < 1660  # true aspect of the marker rectangle
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    mcq = [field for field in detected["fields"] if field["kind"] == "mcq"]
    assert len(mcq) == 5 and all((field["rows"], field["cols"]) == (10, 4) for field in mcq)
    saved = client.post("/api/drawer/save", json={"draftId": draft, "document": _document(aligned, detected, f"Drawn {source}")}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]

    paths = [str(path) for path in INPUTS]
    builtin = client.post("/api/templates/test", json={"templateId": "silverzone-olympiad", "paths": paths, "imageWidth": 200}, headers=ORIGIN).json()
    drawn = client.post("/api/templates/test", json={"templateId": template_id, "paths": paths, "imageWidth": 200}, headers=ORIGIN).json()
    for reference, sheet in zip(builtin["sheets"], drawn["sheets"]):
        assert sheet["aligned"], sheet["file"]
        expected = [reference["values"][f"F{i:03d}"] for i in range(1, 51)]
        got = [sheet["values"][f"Q{i}"] for i in range(1, 51)]
        assert got == expected, f"{sheet['file']}: {[i + 1 for i, (a, b) in enumerate(zip(got, expected)) if a != b]}"
    # Barcodes on Input_1 are found as zones and read.
    codes = sorted(value for key, value in drawn["sheets"][0]["values"].items() if key.startswith("barcode_"))
    if source == 0:
        assert codes == ["001F04", "00AA", "S93400"]


def _rotated(image, angle: float):
    """Rotate on an enlarged white canvas (a skewed sheet on a scanner bed: nothing is cut off)."""
    import math

    import cv2

    h, w = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
    new_w, new_h = int(w * cos + h * sin) + 2, int(h * cos + w * sin) + 2
    matrix[0, 2] += new_w / 2 - w / 2
    matrix[1, 2] += new_h / 2 - h / 2
    return cv2.warpAffine(image, matrix, (new_w, new_h), borderValue=(255, 255, 255))


def test_drawn_template_tolerates_skewed_scans(client, tmp_path):
    """A template drawn on a straight scan reads the same sheet skewed by up to 5 degrees."""
    import cv2

    upload = client.post("/api/drawer/document", files={"file": (INPUTS[0].name, INPUTS[0].read_bytes(), "image/jpeg")}, headers=ORIGIN)
    draft = upload.json()["draftId"]
    aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
    assert aligned["found"], aligned
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    saved = client.post("/api/drawer/save", json={"draftId": draft, "document": _document(aligned, detected, "Skew")}, headers=ORIGIN)
    template_id = saved.json()["template"]["id"]

    image = cv2.imread(str(INPUTS[0]))
    paths = []
    for angle in (0, 3, -3, 5, -5):
        path = tmp_path / f"skew_{angle}.jpg"
        cv2.imwrite(str(path), _rotated(image, angle))
        paths.append(str(path))
    result = client.post("/api/templates/test", json={"templateId": template_id, "paths": paths, "imageWidth": 200}, headers=ORIGIN).json()
    straight = result["sheets"][0]
    assert straight["status"] == "ok", straight["issues"]
    answers = [straight["values"][f"Q{i}"] for i in range(1, 51)]
    for sheet in result["sheets"][1:]:
        assert sheet["status"] == "ok", (sheet["file"], sheet["issues"])
        assert [sheet["values"][f"Q{i}"] for i in range(1, 51)] == answers, sheet["file"]
