"""Test Paper Type printed as two letter columns (the student marks A A, B B, C C or D D).

Owner question: "what should be the configuration for Test Paper Type where the
student will select AA, BB, CC, DD - my sheets are getting flagged always".

One 4 x 2 block read across rows (each row = one answer with two options) sees
two marks in row B and flags it. Read down the columns instead (each column is
one answer A-D) and join the columns into one value: BB.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_drawer_api import _document
from tests.test_generic_api import ORIGIN

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ebsr" / "ebsr_filled.jpg"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _drawn(client):
    upload = client.post("/api/drawer/document", files={"file": (FIXTURE.name, FIXTURE.read_bytes(), "image/jpeg")}, headers=ORIGIN).json()
    draft = upload["draftId"]
    aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
    assert aligned["found"], aligned
    detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
    document = _document(aligned, detected, "Paper type")
    saved = client.post("/api/drawer/save", json={"draftId": draft, "document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]
    return template_id, client.get(f"/api/templates/{template_id}").json()["document"]


def _paper_columns(document):
    """The two auto-detected Test Paper columns (single choices A-D, left first)."""
    columns = [field for field in document["crator"]["fields"] if field["kind"] == "choice" and field["rows"] == 4 and field["cols"] == 1 and list(field["values"]) == ["A", "B", "C", "D"]]
    columns.sort(key=lambda field: field["origin"][0])
    assert len(columns) == 2, [field["name"] for field in document["crator"]["fields"]]
    return columns


def _with_block(document, block):
    left, right = _paper_columns(document)
    changed = copy.deepcopy(document)
    changed["crator"]["fields"] = [field for field in changed["crator"]["fields"] if field["id"] not in (left["id"], right["id"])] + [block]
    return changed


def _block(document, **settings):
    left, right = _paper_columns(document)
    block = {
        "id": "paper_type",
        "kind": "choice",
        "name": "Paper_Type",
        "origin": left["origin"],
        "bubble": left["bubble"],
        "rows": 4,
        "cols": 2,
        "rowGap": left["rowGap"],
        "colGap": right["origin"][0] - left["origin"][0],
        "values": ["A", "B", "C", "D"],
        "multi": False,
    }
    block.update(settings)
    return block


def _read(client, template_id, document):
    result = client.post("/api/templates/test", json={"templateId": template_id, "document": document, "paths": [str(FIXTURE)], "imageWidth": 200}, headers=ORIGIN).json()
    assert result.get("sheets"), result
    return result["sheets"][0]


def test_paper_type_read_down_columns_and_joined(client):
    template_id, document = _drawn(client)
    # The setup the drawer's "Paper type / set" button applies to a 4 x 2 block.
    configured = _with_block(document, _block(document, role="set", axis="cols", join={"column": "Paper_Type"}))
    sheet = _read(client, template_id, configured)
    assert sheet["values"]["Paper_Type"] == "BB", sheet["values"]
    assert not [issue for issue in sheet["issues"] if issue["col"] == "Paper_Type"], sheet["issues"]


def test_paper_type_read_across_rows_is_flagged(client):
    """The setup that flags every sheet: rows as answers puts B and B in one answer. With Second mark
    Decide (the in-house default, ADR-040) that answer reads as both values instead, without a flag."""
    template_id, document = _drawn(client)
    across = _with_block(document, _block(document, kind="mcq", role="question", axis="rows", values=["1", "2"], labels={"prefix": "PT", "start": 1}))
    decided = _read(client, template_id, across)
    assert not any(issue["code"] == "multi" for issue in decided["issues"]), decided["issues"]
    assert "12" in decided["values"].values()
    across["crator"]["review"] = dict(across["crator"].get("review") or {}, secondMark="strong")
    sheet = _read(client, template_id, across)
    assert any(issue["code"] == "multi" for issue in sheet["issues"]), sheet["issues"]


def test_two_separate_columns_also_read_cleanly(client):
    """What auto-detect proposes: two single-choice columns, each A-D, no flags."""
    template_id, document = _drawn(client)
    left, right = _paper_columns(document)
    sheet = _read(client, template_id, document)
    assert sheet["values"][left["name"]] == "B" and sheet["values"][right["name"]] == "B"
    assert not [issue for issue in sheet["issues"] if issue["col"] in (left["name"], right["name"])], sheet["issues"]
