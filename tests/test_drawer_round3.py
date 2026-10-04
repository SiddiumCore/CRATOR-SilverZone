"""Drawer round 3: unique names for duplicated templates, the offline reader
default for new handwriting zones, and auto-detect numbering after the
questions already drawn."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.generic.library import TemplateLibrary
from tests.test_generic_api import ORIGIN, ROOT

FIXTURES = ROOT / "tests" / "fixtures" / "ebsr"


@pytest.fixture()
def library(tmp_path):
    return TemplateLibrary(ROOT / "templates" / "library", tmp_path / "user")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_duplicates_get_unique_names(library):
    first = library.duplicate("silverzone-olympiad")
    second = library.duplicate("silverzone-olympiad")
    assert first["name"] == "Silverzone Olympiad (copy)"
    assert second["name"] == "Silverzone Olympiad (copy 2)"
    assert first["id"] != second["id"]
    # A copy of a copy counts on from the original name, not "(copy) (copy)".
    third = library.duplicate(second["id"])
    assert third["name"] == "Silverzone Olympiad (copy 3)"
    names = [item["name"] for item in library.list()]
    assert len(names) == len(set(names))


def test_duplicate_with_a_given_name_stays_unique(library):
    assert library.duplicate("silverzone-olympiad", "Exam")["name"] == "Exam"
    assert library.duplicate("silverzone-olympiad", "Exam")["name"] == "Exam (2)"
    # New templates keep the "(2)" scheme.
    assert library.unique_name("Exam") == "Exam (3)"


def test_duplicate_api_twice(client):
    names = []
    for _ in range(2):
        response = client.post("/api/templates/silverzone-olympiad/duplicate", json={"name": None}, headers=ORIGIN)
        assert response.status_code == 200, response.text
        names.append(response.json()["template"]["name"])
    assert names == ["Silverzone Olympiad (copy)", "Silverzone Olympiad (copy 2)"]


def test_capabilities_report_the_offline_reader(client):
    from src.generic.handwriting_local import available

    response = client.get("/api/drawer/capabilities")
    assert response.status_code == 200, response.text
    assert response.json() == {"offlineHandwriting": available()}


def test_autodetect_numbers_from_the_start_label(client):
    data = (FIXTURES / "ebsr_filled.jpg").read_bytes()
    upload = client.post("/api/drawer/document", files={"file": ("ebsr_filled.jpg", data, "image/jpeg")}, headers=ORIGIN)
    assert upload.status_code == 200, upload.text
    draft = upload.json()["draftId"]
    aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
    assert aligned["found"], aligned
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft, "startLabel": 11}, headers=ORIGIN).json()
    mcq = [field for field in detected["fields"] if field["kind"] == "mcq"]
    assert [field["labels"]["start"] for field in mcq] == [11, 21, 31, 41, 51]
    assert [field["name"] for field in mcq] == [f"Questions {s}-{s + 9}" for s in (11, 21, 31, 41, 51)]
    # Without a start label the numbering still begins at 1.
    plain = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    assert [field["labels"]["start"] for field in plain["fields"] if field["kind"] == "mcq"] == [1, 11, 21, 31, 41]


def test_autodetect_skips_the_printed_marking_example():
    """The designer's "how to mark" legend (✓ ⊗ ⊙ ◐) is not a question: Q1-50 stay Q1-50."""
    import cv2

    from src.design.compile import compile_design
    from src.design.presets import PRESETS
    from src.design.render import render_reference
    from src.drawer.bubbles import autodetect_page

    design = PRESETS["designer-quick-test-50"][0]()
    page = render_reference(compile_design(design))
    gray = page if page.ndim == 2 else cv2.cvtColor(page, cv2.COLOR_BGR2GRAY)
    fields = autodetect_page(gray, read_codes=False)["fields"]
    questions = [f for f in fields if f.get("kind") == "mcq"]
    counts = sorted((f["labels"]["start"], f["rows"] if f["axis"] == "rows" else f["cols"]) for f in questions)
    assert counts == [(1, 17), (18, 17), (35, 16)], counts
