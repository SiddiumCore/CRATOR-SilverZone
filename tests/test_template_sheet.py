"""Another sheet under a saved template (owner, 10 November 2026: "There should be an option to change the
reference sheet for a template, like i imported a template but now i want another sheet that template should
display over").

The new scan is lined up exactly as a batch lines up every sheet; it is shown in the drawer and kept only when
the template is saved; the template's fields and reading settings do not change. Fixtures: the EBSR sheets
(tests/fixtures/ebsr, personal data blurred).
"""

from __future__ import annotations

import json
import shutil

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.test_drawer_ebsr import FIXTURES, _upload_and_align
from tests.test_generic_api import ORIGIN, ROOT


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture()
def drawn(client):
    """A template drawn on the filled EBSR sheet: (template id, its document, its MCQ field origins)."""
    draft, aligned = _upload_and_align(client, "ebsr_filled.jpg")
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    document = {
        "pageDimensions": aligned["pageDimensions"], "bubbleDimensions": [30, 30], "fieldBlocks": {},
        "preProcessors": aligned.get("preProcessors") or [],
        "crator": {
            "schema": 2, "name": "EBSR sheet test", "source": "drawer", "validation": "standard",
            "processing": aligned["processing"],
            "fields": [{k: v for k, v in f.items() if k not in ("confidence", "detected")} for f in detected["fields"]],
            "zones": detected["zones"], "reference": "reference.jpg",
        },
    }
    saved = client.post("/api/drawer/save", json={"draftId": draft, "document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]
    stored = client.get(f"/api/templates/{template_id}").json()["document"]
    origins = sorted(tuple(f["origin"]) for f in stored["crator"]["fields"] if f["kind"] == "mcq")
    return template_id, stored, origins


def _send(client, template_id, name, folder=FIXTURES):
    data = (folder / name).read_bytes()
    return client.post("/api/drawer/template-sheet", data={"templateId": template_id},
                       files={"file": (name, data, "image/jpeg")}, headers=ORIGIN)


def _image(response):
    assert response.status_code == 200, response.text
    return cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)


def _folder(template_id):
    from src.generic.library import user_data_dir

    return user_data_dir() / "templates" / template_id


def test_another_sheet_lines_up_with_the_fields_and_is_kept_only_when_saved(client, drawn):
    template_id, stored, origins = drawn
    folder = _folder(template_id)
    before = {name: (folder / name).read_bytes() for name in ("reference.jpg", "reference_full.jpg", "omr_marker.jpg")}

    answer = _send(client, template_id, "ebsr_absent.jpg")
    assert answer.status_code == 200, answer.text
    sheet = answer.json()
    assert sheet["match"]["level"] == "good" and sheet["match"]["score"] >= 0.59  # the same sheet design
    width, height = stored["pageDimensions"]
    x, y, w, h = sheet["referenceRect"]
    assert x < 0 and y < 0 and x + w > width and y + h > height
    frame = _image(client.get(f"/api/drawer/{sheet['sheetId']}/reference"))
    assert frame.shape[:2] == (height, width)
    assert _image(client.get(f"/api/drawer/{sheet['sheetId']}/reference-full")).shape[:2] == (h, w)
    # Nothing changes until the template is saved with it.
    assert all((folder / name).read_bytes() == data for name, data in before.items())

    saved = client.post("/api/templates", json={"id": template_id, "document": stored, "sheet": sheet["sheetId"]}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    after = client.get(f"/api/templates/{template_id}").json()["document"]
    assert after["crator"]["referenceFull"] == {"file": "reference_full.jpg", "rect": [x, y, w, h]}
    assert (folder / "reference.jpg").read_bytes() != before["reference.jpg"]
    assert (folder / "omr_marker.jpg").read_bytes() == before["omr_marker.jpg"]  # how sheets are read: unchanged
    for key in ("fields", "zones", "processing"):
        assert after["crator"][key] == stored["crator"][key]
    assert after["preProcessors"] == stored["preProcessors"] and after["pageDimensions"] == stored["pageDimensions"]
    assert client.get(f"/api/drawer/{sheet['sheetId']}/reference").status_code == 404  # the waiting copy is gone

    # The fields sit on the new picture: auto-detect on it finds the answer blocks where the fields are.
    found = client.post("/api/drawer/autodetect", json={"templateId": template_id}, headers=ORIGIN).json()["fields"]
    again = sorted(tuple(f["origin"]) for f in found if f["kind"] == "mcq")
    assert len(again) == len(origins) == 5
    assert max(abs(a - b) for old, new in zip(origins, again) for a, b in zip(old, new)) <= 6


def test_a_save_keeps_the_picture_rectangle_of_the_template_on_disk(client, drawn):
    template_id, stored, _ = drawn
    rect = stored["crator"]["referenceFull"]["rect"]
    stale = json.loads(json.dumps(stored))
    stale["crator"]["referenceFull"] = {"file": "reference_full.jpg", "rect": [r + 40 for r in rect]}  # an editor's old copy
    assert client.post("/api/templates", json={"id": template_id, "document": stale}, headers=ORIGIN).status_code == 200
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["referenceFull"]["rect"] == rect
    stale["crator"].pop("referenceFull")
    assert client.post("/api/templates", json={"id": template_id, "document": stale}, headers=ORIGIN).status_code == 200
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["referenceFull"]["rect"] == rect


def test_a_template_without_a_picture_gets_one(client, drawn):
    """The owner's case: a template imported as template.json alone shows no sheet."""
    template_id, stored, _ = drawn
    folder = _folder(template_id)
    for name in ("reference.jpg", "reference_full.jpg"):
        (folder / name).unlink()
    bare = json.loads(json.dumps(stored))
    bare["crator"].pop("referenceFull")
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("referenceFull")
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    assert client.get(f"/api/templates/{template_id}").json()["summary"]["hasReference"] is False

    sheet = _send(client, template_id, "ebsr_faint.jpg").json()
    assert sheet["match"] == {"score": None, "level": "none"}  # nothing to compare with
    saved = client.post("/api/templates", json={"id": template_id, "document": bare, "sheet": sheet["sheetId"]}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    assert saved.json()["template"]["hasReference"] is True
    assert client.get(f"/api/templates/{template_id}/reference").status_code == 200
    assert client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["referenceFull"]["rect"] == sheet["referenceRect"]


def test_another_sheet_design_is_not_taken_for_this_one(client, drawn):
    template_id, _, _ = drawn
    answer = _send(client, template_id, "Input_1.jpeg", ROOT / "inputs")  # the olympiad sheet, not EBSR
    assert answer.status_code == 400 or answer.json()["match"]["level"] != "good", answer.text


def test_a_new_sheet_is_refused_for_the_wrong_template_and_after_it_expired(client, drawn):
    template_id, stored, _ = drawn
    sheet = _send(client, template_id, "ebsr_absent.jpg").json()
    other = client.post("/api/templates/" + template_id + "/duplicate", json={}, headers=ORIGIN).json()["template"]["id"]
    wrong = client.post("/api/templates", json={"id": other, "document": stored, "sheet": sheet["sheetId"]}, headers=ORIGIN)
    assert wrong.status_code == 400 and "another template" in wrong.json()["detail"]
    new = client.post("/api/templates", json={"document": stored, "sheet": sheet["sheetId"]}, headers=ORIGIN)
    assert new.status_code == 400
    from agent.api_drawer import drafts_root

    shutil.rmtree(drafts_root() / sheet["sheetId"])
    gone = client.post("/api/templates", json={"id": template_id, "document": stored, "sheet": sheet["sheetId"]}, headers=ORIGIN)
    assert gone.status_code == 404 and "expired" in gone.json()["detail"]
    bad = client.post("/api/templates", json={"id": template_id, "document": stored, "sheet": "../x"}, headers=ORIGIN)
    assert bad.status_code == 400


def test_built_in_templates_keep_their_sheet(client):
    answer = _send(client, "olympiad-50", "Input_1.jpeg", ROOT / "inputs")
    assert answer.status_code == 400 and "read-only" in answer.json()["detail"]


def test_an_unreadable_file_is_refused(client, drawn):
    template_id, _, _ = drawn
    answer = client.post("/api/drawer/template-sheet", data={"templateId": template_id},
                         files={"file": ("sheet.jpg", b"not an image", "image/jpeg")}, headers=ORIGIN)
    assert answer.status_code == 400
