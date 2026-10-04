"""Round 3 designer rules: marker minimum, the area the corner markers enclose, presets, save rejection."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.design.layout import layout_design
from src.design.model import (
    FRAME_INSET,
    MIN_MARKER_SIZE,
    lint,
    marker_clear_zones,
    marker_frame,
    normalize_design,
    page_size,
    schema,
)
from src.design.presets import PRESETS
from tests.test_generic_api import ORIGIN

OUTSIDE = "outside the area enclosed by the corner markers"
MARKERS = "Corner markers must be at least"


def _design(*elements, markers=None, **page):
    design = {"page": {"size": "A4", **page}, "elements": list(elements)}
    if markers:
        design["markers"] = markers
    return design


def _levels(issues, element=None, contains=""):
    return [i["level"] for i in issues if (element is None or i["element"] == element) and contains in i["message"]]


# ---------------------------------------------------------------------------
# Marker size
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("size", [4, 5, 5.5, 5.99])
def test_markers_under_6_mm_are_an_error(size):
    issues = lint(_design({"id": "m", "type": "mcq", "x": 30, "y": 40, "questions": 5}, markers={"size": size, "inset": 6}))
    assert _levels(issues, None, MARKERS) == ["error"]
    message = next(i["message"] for i in issues if MARKERS in i["message"])
    assert f"now {size:g} mm" in message


@pytest.mark.parametrize("size", [6, 9, 20])
def test_markers_of_6_mm_or_more_are_fine(size):
    issues = lint(_design({"id": "m", "type": "mcq", "x": 40, "y": 50, "questions": 5}, markers={"size": size, "inset": 6}))
    assert not _levels(issues, None, MARKERS)
    assert not _levels(issues, None, "smaller than 6 mm")


def test_old_designs_with_small_markers_still_load():
    # normalize_design keeps its 4 mm lower bound: designs saved before the 6 mm rule still open.
    for size in (4, 5):
        assert normalize_design({"markers": {"size": size, "inset": 6}})["markers"]["size"] == size
    assert MIN_MARKER_SIZE == 6.0 and FRAME_INSET == 0.5
    data = schema()
    assert data["markerMinSize"] == 6.0 and data["frameInset"] == 0.5


# ---------------------------------------------------------------------------
# Area enclosed by the corner markers
# ---------------------------------------------------------------------------


def test_non_reading_elements_beyond_the_markers_outer_edges_warn():
    # Default markers: 9 mm, 6 mm from the edge -> outer edges at 6 mm and page - 6 mm.
    above = {"id": "t", "type": "text", "x": 30, "y": 4, "w": 60, "h": 6}
    assert _levels(lint(_design(above)), "t", OUTSIDE) == ["warning"]
    right = {"id": "b", "type": "box", "x": 150, "y": 100, "w": 57, "h": 20}
    assert _levels(lint(_design(right)), "b", OUTSIDE) == ["warning"]
    line = {"id": "l", "type": "line", "x": 30, "y": 293, "x2": 120, "y2": 293}
    assert _levels(lint(_design(line)), "l", OUTSIDE) == ["warning"]
    # In the band between the top markers (titles, logos): inside the outer edges, fine.
    title = {"id": "t", "type": "text", "x": 20, "y": 6.6, "w": 150, "h": 8.6}
    assert not _levels(lint(_design(title)), "t", OUTSIDE)
    edge = {"id": "t", "type": "text", "x": 20, "y": 6, "w": 150, "h": 8}
    assert not _levels(lint(_design(edge)), "t", OUTSIDE)


def test_beyond_the_page_is_reported_once():
    off_page = {"id": "t", "type": "text", "x": 190, "y": 100, "w": 40, "h": 5}
    issues = lint(_design(off_page))
    assert _levels(issues, "t", "beyond the page") == ["error"]
    assert not _levels(issues, "t", OUTSIDE)


def test_reading_elements_keep_their_whole_bounds_inside_the_frame():
    # Bubbles outside the frame: the existing error, no extra warning.
    header_bubbles = {"id": "m", "type": "choice", "x": 60, "y": 4, "frame": False}
    issues = lint(_design(header_bubbles))
    assert "error" in _levels(issues, "m", "between the four markers")
    assert not _levels(issues, "m", OUTSIDE)
    # Heading above the frame, bubbles inside: a warning (the designer keeps the whole element inside).
    frame = marker_frame(normalize_design({}))
    roll = {"id": "r", "type": "id", "x": 60, "y": frame[1] - 3, "title": "ROLL NUMBER", "frame": False, "writeIn": False}
    issues = lint(_design(roll))
    assert not _levels(issues, "r", "between the four markers")
    assert _levels(issues, "r", OUTSIDE) == ["warning"]
    # A handwriting box (read) in the band above the frame.
    hand = {"id": "h", "type": "handwriting", "x": 40, "y": 6.5, "w": 60, "h": 3.6}
    assert "error" in _levels(lint(_design(hand)), "h", "between the four markers")
    # Signature boxes only read when a cut-out is saved.
    sign = {"id": "s", "type": "signature", "x": 40, "y": 6.5, "w": 60, "h": 4}
    assert not _levels(lint(_design(sign)), "s", OUTSIDE)
    sign_capture = dict(sign, capture=True)
    assert "error" in _levels(lint(_design(sign_capture)), "s", "between the four markers")


def test_frame_follows_marker_size():
    text = {"id": "t", "type": "text", "x": 20, "y": 7, "w": 150, "h": 8}
    # 20 mm markers: the title band text now touches the top-left clear square.
    issues = lint(_design(text, markers={"size": 20, "inset": 6}))
    assert _levels(issues, "t", "corner marker") == ["error"]
    roll = {"id": "r", "type": "id", "x": 12, "y": 30}
    issues = lint(_design(roll, markers={"size": 20, "inset": 6}))
    assert "error" in _levels(issues, "r", "between the four markers")


@pytest.mark.parametrize("preset", list(PRESETS))
def test_presets_follow_the_marker_rules(preset):
    design = PRESETS[preset][0]()
    assert lint(design) == []
    normalized = normalize_design(design)
    width, height = page_size(normalized)
    x0, y0, x1, y1 = marker_frame(normalized)
    frame = (x0 + FRAME_INSET, y0 + FRAME_INSET, x1 - FRAME_INSET, y1 - FRAME_INSET)
    inset = normalized["markers"]["inset"]
    outer = (inset, inset, width - inset, height - inset)
    zones = marker_clear_zones(normalized)
    for item in layout_design(normalized, normalized=True)["elements"]:
        bx, by, bw, bh = item.bounds
        area = frame if item.reads else outer
        assert area[0] - 0.01 <= bx and bx + bw <= area[2] + 0.01, item.element["id"]
        assert area[1] - 0.01 <= by and by + bh <= area[3] + 0.01, item.element["id"]
        for zx, zy, zw, zh in zones:
            assert not (bx + 0.05 < zx + zw and zx + 0.05 < bx + bw and by + 0.05 < zy + zh and zy + 0.05 < by + bh), item.element["id"]


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_save_rejects_markers_under_6_mm(client):
    design = PRESETS["designer-quick-test-50"][0]()
    small = dict(design, markers={"size": 5, "inset": 6})
    rejected = client.post("/api/design/save", json={"design": small, "name": "Small markers"}, headers=ORIGIN)
    assert rejected.status_code == 400
    assert "Corner markers must be at least 6 mm" in rejected.json()["detail"]
    # The layout route still opens it (with the error listed), so the designer can fix it.
    laid = client.post("/api/design/layout", json={"design": small}, headers=ORIGIN).json()
    assert laid["ok"] and any(MARKERS in item["message"] and item["level"] == "error" for item in laid["lint"])
    fixed = dict(design, markers={"size": 6, "inset": 6})
    saved = client.post("/api/design/save", json={"design": fixed, "name": "Six mm markers"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text


def test_save_keeps_designs_with_outside_warnings(client):
    design = PRESETS["designer-quick-test-50"][0]()
    design["elements"].append({"id": "note", "type": "text", "x": 40, "y": 291.5, "w": 60, "h": 4, "text": "Note"})
    issues = lint(design)
    assert _levels(issues, "note", OUTSIDE) == ["warning"]
    assert not [i for i in issues if i["level"] == "error"]
    saved = client.post("/api/design/save", json={"design": design, "name": "With a warning"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
