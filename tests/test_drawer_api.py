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
