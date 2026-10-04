"""The design PDF download works for any sheet name (header values must be Latin-1)."""

from __future__ import annotations

from urllib.parse import unquote

from tests.test_generic_api import ORIGIN, client  # noqa: F401  (fixture)


def test_design_pdf_with_a_hindi_name(client):  # noqa: F811
    design = {"elements": [{"id": "m", "type": "mcq", "x": 30, "y": 70, "questions": 3}]}
    response = client.post("/api/design/pdf", json={"design": design, "name": "परीक्षा 2026"}, headers=ORIGIN)
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")
    header = response.headers["content-disposition"]
    assert header.startswith('inline; filename="2026.pdf"')
    assert unquote(header.split("filename*=UTF-8''", 1)[1]) == "परीक्षा 2026.pdf"
