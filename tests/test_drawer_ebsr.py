"""Drawer on EBSR Silverzone sheets: drop-out (pink) bubbles and zones outside the marker frame.

Fixtures (tests/fixtures/ebsr, personal data blurred): ``ebsr_filled.jpg``
(EBSR0020001, the owner's reference sheet), ``ebsr_absent.jpg`` (an absent
student: answers blank, the "absent" bubble filled by the teacher) and
``ebsr_faint.jpg`` (the faintest print of the batch). Unfilled bubbles are
light pink rings only 4-15 levels below the paper; the corner markers sit
inside the page, so the contact section (mobile-number comb, date comb) lies
below the marker frame.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.test_generic_api import ORIGIN, ROOT

FIXTURES = ROOT / "tests" / "fixtures" / "ebsr"
SHEETS = ["ebsr_filled.jpg", "ebsr_absent.jpg", "ebsr_faint.jpg"]
MOBILE = [140, 1500, 545, 75]  # page px, loosely around the 10-box mobile comb (below the frame)
DATE = [700, 1665, 330, 55]  # ... and the DD-MM-YYYY comb (8 boxes)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _upload_and_align(client, name: str):
    data = (FIXTURES / name).read_bytes()
    upload = client.post("/api/drawer/document", files={"file": (name, data, "image/jpeg")}, headers=ORIGIN)
    assert upload.status_code == 200, upload.text
    draft = upload.json()["draftId"]
    aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
    assert aligned["found"], aligned
    return draft, aligned


def _jpeg(response) -> np.ndarray:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"
    image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    return image


@pytest.mark.parametrize("name", SHEETS)
def test_autodetect_ebsr_layout(client, name):
    draft, aligned = _upload_and_align(client, name)
    width, height = aligned["pageDimensions"]
    assert width == 1240 and 1340 < height < 1380  # concentric markers inside the page
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    fields = detected["fields"]
    mcq = [f for f in fields if f["kind"] == "mcq"]
    assert [(f["rows"], f["cols"]) for f in mcq] == [(10, 4)] * 5
    assert [f["labels"]["start"] for f in mcq] == [1, 11, 21, 31, 41]  # Q1-Q50 in reading order
    assert [f["name"] for f in mcq] == [f"Questions {s}-{s + 9}" for s in (1, 11, 21, 31, 41)]
    assert all(f["values"] == ["A", "B", "C", "D"] for f in mcq)
    origins = [f["origin"][0] for f in mcq]
    assert origins == sorted(origins) and min(np.diff(origins)) > 200  # five separate blocks
    choices = [f for f in fields if f["kind"] == "choice"]
    paper_type = [f for f in choices if (f["rows"], f["cols"]) == (4, 1)]
    assert len(paper_type) == 2 and all(f["values"] == ["A", "B", "C", "D"] for f in paper_type)
    assert paper_type[0]["origin"][0] < paper_type[1]["origin"][0]  # left column first
    streams = [f for f in choices if (f["rows"], f["cols"]) == (2, 1)]
    assert len(streams) == 2 and streams[0]["origin"][0] < streams[1]["origin"][0]  # PCB/PCM, then IP/CS
    absent = [f for f in choices if (f["rows"], f["cols"]) == (1, 1)]
    if name == "ebsr_absent.jpg":
        # A lone filled mark is not proposed on its own (printed "correct
        # marking" examples look the same); everything else is found.
        assert len(fields) == 9 and absent == []
    else:
        assert len(fields) == 10 and len(absent) == 1
    zones = detected["zones"]
    codes = [z for z in zones if z["kind"] == "barcode"]
    assert len(codes) == 3
    if name == "ebsr_filled.jpg":
        assert [z["value"] for z in codes] == ["00BB", "E90224", "003A23"]
    combs = [z for z in zones if z["kind"] == "icr"]
    assert [(z["name"], z["boxes"], z["charset"]) for z in combs] == [("icr_1", 10, "digits"), ("icr_2", 8, "digits")]
    assert all(z["rect"][1] > height for z in combs)  # both combs lie below the marker frame


def test_reference_full_routes_and_save(client):
    draft, aligned = _upload_and_align(client, "ebsr_filled.jpg")
    width, height = aligned["pageDimensions"]
    x, y, w, h = aligned["referenceRect"]
    # The whole scan around the frame, at most ZONE_MARGIN (half the page) beyond it.
    assert -0.5 * width <= x < 0 and -0.5 * height <= y < 0
    assert x + w > width and height < y + h <= 1.5 * height + 1
    full = _jpeg(client.get(f"/api/drawer/{draft}/reference-full?v={aligned['version']}"))
    assert full.shape[:2] == (h, w)  # one page px per image px
    frame = _jpeg(client.get(f"/api/drawer/{draft}/reference"))
    assert frame.shape[:2] == (height, width)
    inner = full[-y : -y + height, -x : -x + width].astype(np.int16)
    assert float(np.abs(inner - frame.astype(np.int16)).mean()) < 3.0  # the frame part is reference.jpg

    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    document = {
        "pageDimensions": aligned["pageDimensions"],
        "bubbleDimensions": [30, 30],
        "fieldBlocks": {},
        "preProcessors": aligned.get("preProcessors") or [],
        "crator": {
            "schema": 2, "name": "EBSR drawn", "source": "drawer", "validation": "standard",
            "processing": aligned["processing"],
            "fields": [{k: v for k, v in f.items() if k not in ("confidence", "detected")} for f in detected["fields"]],
            "zones": detected["zones"],  # the combs below the frame are valid zones
            "reference": "reference.jpg",
        },
    }
    saved = client.post("/api/drawer/save", json={"draftId": draft, "document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]
    stored = client.get(f"/api/templates/{template_id}").json()["document"]["crator"]
    assert stored["referenceFull"] == {"file": "reference_full.jpg", "rect": [x, y, w, h]}
    assert _jpeg(client.get(f"/api/templates/{template_id}/reference-full")).shape[:2] == (h, w)
    # Snapping on the saved template uses its full reference too.
    snapped = client.post("/api/drawer/snap", json={"templateId": template_id, "rect": DATE, "kind": "icr"}, headers=ORIGIN).json()
    assert snapped["found"] and snapped["boxes"] == 8
    # Templates without one answer 404 (the editor falls back to reference.jpg).
    assert client.get("/api/templates/silverzone-olympiad/reference-full").status_code == 404
    assert client.get("/api/templates/no-such-template/reference-full").status_code == 404


def test_snap_zones_below_the_frame(client):
    draft, aligned = _upload_and_align(client, "ebsr_filled.jpg")
    height = aligned["pageDimensions"][1]
    for rect, boxes in ((MOBILE, 10), (DATE, 8)):
        snapped = client.post("/api/drawer/snap", json={"draftId": draft, "rect": rect, "kind": "icr"}, headers=ORIGIN).json()
        assert snapped["found"] and snapped["boxes"] == boxes, snapped
        sx, sy, sw, sh = snapped["rect"]
        assert sy > height and rect[0] <= sx and sx + sw <= rect[0] + rect[2]  # tight, outside the frame
    # Free zones outside the frame are kept as drawn (not pulled into the frame).
    hand = [300, 1455, 900, 50]
    snapped = client.post("/api/drawer/snap", json={"draftId": draft, "rect": hand, "kind": "handwriting"}, headers=ORIGIN).json()
    assert snapped["rect"] == hand
    # A barcode is still read through the original scan.
    snapped = client.post("/api/drawer/snap", json={"draftId": draft, "rect": [880, 450, 340, 90], "kind": "barcode"}, headers=ORIGIN).json()
    assert snapped["found"] and snapped["value"] == "003A23"


def test_rectangles_on_faint_bubbles():
    """A user rectangle around an all-faint block or the two stream bubbles."""
    from src.drawer import align_document, propose_field

    image = cv2.imread(str(FIXTURES / "ebsr_filled.jpg"), cv2.IMREAD_COLOR)
    page = align_document(image, mode="markers")["reference"]
    for rect, shape in (([780, 915, 215, 420], (10, 4)), ([1025, 915, 215, 420], (10, 4)),
                        ([500, 640, 100, 140], (2, 1)), ([840, 640, 100, 140], (2, 1))):
        field = propose_field(page, rect)
        assert (field["rows"], field["cols"]) == shape, (rect, field["rows"], field["cols"])


def test_reference_full_is_validated():
    from src.generic.fields import TemplateModelError, normalize_crator

    meta = normalize_crator({"fields": [], "zones": [], "referenceFull": {"file": "reference_full.jpg", "rect": [-96.0, -155, 1393, 1968]}}, [1240, 1361])
    assert meta["referenceFull"] == {"file": "reference_full.jpg", "rect": [-96, -155, 1393, 1968]}
    assert "referenceFull" not in normalize_crator({"fields": [], "zones": [], "referenceFull": None}, [1240, 1361])
    for bad in ({"file": "../template.json", "rect": [0, 0, 10, 10]}, {"file": "reference_full.jpg", "rect": [0, 0, 10]},
                {"file": "reference_full.jpg", "rect": [0, 0, "x", 10]}, {"file": "reference_full.jpg", "rect": [0, 0, 0, 10]}, "reference_full.jpg"):
        with pytest.raises(TemplateModelError):
            normalize_crator({"fields": [], "zones": [], "referenceFull": bad}, [1240, 1361])


def test_locked_round_trips_through_compile_template():
    from src.generic.fields import compile_template

    def field(field_id, y, start, locked):
        return {"id": field_id, "kind": "mcq", "name": f"Block {field_id}", "origin": [100, y], "bubble": [20, 20], "rows": 2, "cols": 4,
                "rowGap": 30, "colGap": 30, "labels": {"prefix": "Q", "start": start}, "locked": locked}

    document = {
        "pageDimensions": [1000, 1000],
        "crator": {
            "name": "Locked", "source": "drawer",
            "fields": [field("f1", 100, 1, True), field("f2", 300, 3, False)],
            "zones": [{"id": "z1", "kind": "barcode", "name": "code", "rect": [500, 500, 200, 60], "locked": True},
                      {"id": "z2", "kind": "image", "name": "photo", "rect": [100, 600, 100, 100], "locked": 0}],
        },
    }
    compiled = compile_template(document)
    fields, zones = compiled["crator"]["fields"], compiled["crator"]["zones"]
    assert fields[0]["locked"] is True and "locked" not in fields[1]
    assert zones[0]["locked"] is True and "locked" not in zones[1]
    assert "locked" not in json.dumps(compiled["fieldBlocks"])  # never reaches the engine blocks
    again = compile_template(compiled)  # stable on re-save
    assert again["crator"]["fields"] == fields and again["crator"]["zones"] == zones


def test_locked_design_elements():
    from src.design.compile import compile_design
    from src.design.model import normalize_design

    design = {"page": {"size": "A4"}, "elements": [
        {"type": "mcq", "id": "m1", "x": 20, "y": 60, "questions": 5, "locked": True},
        {"type": "text", "id": "t1", "x": 20, "y": 20, "text": "Hi", "locked": False},
        {"type": "barcode", "id": "b1", "x": 120, "y": 20, "locked": 1},
    ]}
    elements = normalize_design(design)["elements"]
    assert [e.get("locked") for e in elements] == [True, None, True] and "locked" not in elements[1]
    document = compile_design(design, name="Locked design")
    assert all("locked" not in item for item in document["crator"]["fields"] + document["crator"]["zones"])
    assert [e.get("locked") for e in document["crator"]["design"]["elements"]] == [True, None, True]
