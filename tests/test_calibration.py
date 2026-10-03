"""Template calibration: offset application, auto-calibration, saving."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.generic.calibrate import apply_calibration, auto_calibrate
from src.generic.library import TemplateLibrary
from tests.test_generic_api import ORIGIN, ROOT, _inputs


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _library(tmp_path: Path) -> TemplateLibrary:
    return TemplateLibrary(ROOT / "templates" / "library", tmp_path / "user")


def test_apply_calibration_moves_fields_zones_and_legacy_blocks(tmp_path):
    document = _library(tmp_path).load("silverzone-olympiad")
    moved = apply_calibration(document, {"dx": 5, "dy": -3, "lowConfidenceMargin": 12})
    first, shifted = document["crator"]["fields"][0], moved["crator"]["fields"][0]
    assert shifted["origin"] == [first["origin"][0] + 5, first["origin"][1] - 3]
    zone, shifted_zone = document["crator"]["zones"][0], moved["crator"]["zones"][0]
    assert shifted_zone["rect"][0] == zone["rect"][0] + 5 and shifted_zone["rect"][1] == zone["rect"][1] - 3
    assert moved["crator"]["review"]["lowConfidenceMargin"] == 12
    for name, block in document.get("fieldBlocks", {}).items():
        assert moved["fieldBlocks"][name]["origin"] == [block["origin"][0] + 5, block["origin"][1] - 3]
    # The input is not modified.
    assert document["crator"]["fields"][0]["origin"] == first["origin"]
    with pytest.raises(ValueError):
        apply_calibration(document, {"dx": 400})


def test_auto_calibrate_recovers_a_known_shift(tmp_path):
    library = _library(tmp_path)
    document = library.load("silverzone-olympiad")
    folder = library.folder("silverzone-olympiad")
    sheets = sorted(_inputs(tmp_path).iterdir())
    config = ROOT / "templates" / "config.json"
    aligned = auto_calibrate(document, sheets, asset_dir=folder, resource_config=config)
    assert aligned["aligned"] is True and (aligned["dx"], aligned["dy"]) == (0, 0)
    shifted = apply_calibration(document, {"dx": 8, "dy": -6})
    found = auto_calibrate(shifted, sheets, asset_dir=folder, resource_config=config)
    # Back within a few pixels of the original position (bubbles are 47 px).
    assert abs(8 + found["dx"]) <= 4 and abs(-6 + found["dy"]) <= 4, found
    assert found["gain"] > 0.05


def test_calibration_api_saves_a_copy_of_builtins(client, tmp_path):
    folder = _inputs(tmp_path)
    auto = client.post("/api/templates/calibrate/auto", json={"templateId": "silverzone-olympiad", "inputDir": str(folder), "calibration": {"dx": 7, "dy": 0}}, headers=ORIGIN)
    assert auto.status_code == 200, auto.text
    assert -11 <= auto.json()["dx"] <= -3
    tested = client.post("/api/templates/test", json={"templateId": "silverzone-olympiad", "inputDir": str(folder), "count": 2, "calibration": {"dx": 2, "dy": 1}}, headers=ORIGIN)
    assert tested.status_code == 200 and tested.json()["sheets"][0]["values"]["F001"] == "C"
    saved = client.post("/api/templates/silverzone-olympiad/calibrate", json={"dx": 2, "dy": 1, "lowConfidenceMargin": 10}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    payload = saved.json()
    assert payload["copied"] is True and payload["template"]["builtin"] is False
    copy = client.get(f"/api/templates/{payload['template']['id']}").json()["document"]
    original = client.get("/api/templates/silverzone-olympiad").json()["document"]
    assert copy["crator"]["fields"][0]["origin"][0] == original["crator"]["fields"][0]["origin"][0] + 2
    assert copy["crator"]["review"]["lowConfidenceMargin"] == 10
    # Saving again on the user copy updates it in place.
    again = client.post(f"/api/templates/{payload['template']['id']}/calibrate", json={"dx": -1}, headers=ORIGIN).json()
    assert again["copied"] is False and again["template"]["id"] == payload["template"]["id"]
