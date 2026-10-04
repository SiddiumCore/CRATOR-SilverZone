"""Round 3 printing fixes: no "LOGO" placeholder on printed output, truthful blank previews, real dates."""

from __future__ import annotations

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient

from src.design.compile import compile_design
from src.design.model import normalize_design
from src.design.render import date_digits, prefill_chars, rasterize, render_page_png, render_pdf_bytes, render_reference
from tests.test_generic_api import ORIGIN

LOGO_AT = (100, 30, 40, 20)  # x, y, w, h in mm


def _text(pdf: bytes, page: int = 0) -> str:
    document = pdfium.PdfDocument(pdf)
    try:
        return document[page].get_textpage().get_text_range()
    finally:
        document.close()


def _design():
    x, y, w, h = LOGO_AT
    return {"elements": [
        {"id": "logo", "type": "image", "x": x, "y": y, "w": w, "h": h, "asset": "missing.png"},
        {"id": "m", "type": "mcq", "x": 30, "y": 70, "questions": 3},
    ]}


def _logo_area(image: np.ndarray, page_w: float = 210.0) -> np.ndarray:
    s = image.shape[1] / page_w
    x, y, w, h = LOGO_AT
    return image[int(y * s): int((y + h) * s), int(x * s): int((x + w) * s)]


# ---------------------------------------------------------------------------
# Logo placeholder
# ---------------------------------------------------------------------------


def test_printed_pdf_has_no_logo_placeholder():
    printed = render_pdf_bytes(_design())
    assert "LOGO" not in _text(printed)
    page = rasterize(printed, dpi=100)[0]
    assert _logo_area(page).min() > 250  # nothing drawn where the picture is missing


def test_previews_choose_whether_to_show_the_placeholder():
    # The designer canvas keeps the dashed box (library default for previews) ...
    assert "LOGO" in _text(render_pdf_bytes(_design(), preview=True))
    assert _logo_area(render_page_png(_design(), width=840)).min() < 230
    # ... exact previews and PDFs ask for none.
    assert "LOGO" not in _text(render_pdf_bytes(_design(), preview=True, placeholders=False))
    assert _logo_area(render_page_png(_design(), width=840, placeholders=False)).min() > 250


def test_builtin_thumbnails_show_the_sheet_as_printed():
    """Preset thumbnails (src/design/build_presets.py) have no "LOGO" box where an image has no picture."""
    from pathlib import Path

    from src.design.presets import PRESETS

    library = Path(__file__).resolve().parents[1] / "templates" / "library"
    for template_id, (function, name, description) in PRESETS.items():
        folder = library / template_id
        document = compile_design(function(), name=name, description=description, template_id=template_id, reference="reference.jpg")
        printed = render_page_png(document, width=520, asset_dir=folder, placeholders=False).astype(int)
        boxed = render_page_png(document, width=520, asset_dir=folder).astype(int)  # with the dashed box
        shipped = cv2.imread(str(folder / "thumbnail.jpg")).astype(int)
        assert shipped.shape == printed.shape, template_id
        assert np.abs(shipped - printed).mean() < 4, template_id  # the same page (JPEG noise only)
        box = np.abs(boxed - printed).max(axis=2) > 40  # where a placeholder would be drawn
        if box.any():
            assert np.abs(shipped - printed)[box].mean() * 4 < np.abs(shipped - boxed)[box].mean(), template_id


def test_reference_image_shows_the_sheet_as_printed():
    document = compile_design(_design())
    reference = render_reference(document)
    gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
    # The reference covers the frame between the marker centres (10.5 mm in): map the logo area into it.
    frame_w = 210 - 21.0
    s = gray.shape[1] / frame_w
    x, y, w, h = LOGO_AT
    area = gray[int((y - 10.5) * s): int((y - 10.5 + h) * s), int((x - 10.5) * s): int((x - 10.5 + w) * s)]
    assert area.size and area.min() > 245


# ---------------------------------------------------------------------------
# Dates
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["31/02/2010", "30/02/2012", "29/02/2011", "31/04/2010", "2010-06-31", "31112010", "00/05/2010", "12/13/2010"])
def test_impossible_dates_are_refused(value):
    assert date_digits(value, "DDMMYYYY") is None


@pytest.mark.parametrize("value, fmt, expected", [
    ("29/02/2012", "DDMMYYYY", "29022012"),
    ("29/02/2000", "DDMMYYYY", "29022000"),
    ("31/12/2008", "DDMMYYYY", "31122008"),
    ("2009-03-07", "DDMMYYYY", "07032009"),
    ("29/02/12", "DDMMYY", "290212"),
    ("3002", "MMDD", None),
    ("0229", "MMDD", "0229"),  # no year on the sheet: 29 February is allowed
])
def test_real_dates(value, fmt, expected):
    assert date_digits(value, fmt) == expected


def test_prefill_says_why_a_date_is_refused():
    positions = [{str(d): (0, 0, 4) for d in range(10)} for _ in range(8)]
    item = {"kind": "date", "positions": positions, "format": "DDMMYYYY", "align": "left"}
    chars, problem = prefill_chars(item, "31/02/2010")
    assert chars is None and "not a real date" in problem
    chars, problem = prefill_chars(item, "soon")
    assert chars is None and "DDMMYYYY layout" in problem
    assert prefill_chars(item, "29/02/2012")[0] == list("29022012")


# ---------------------------------------------------------------------------
# API: exact previews, blank print preview
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _png(response) -> np.ndarray:
    assert response.status_code == 200, response.text
    return cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_GRAYSCALE)


def test_designer_previews_leave_the_logo_place_empty(client):
    pdf = client.post("/api/design/pdf", json={"design": _design(), "name": "x"}, headers=ORIGIN)
    assert pdf.status_code == 200 and "LOGO" not in _text(pdf.content)
    image = _png(client.post("/api/design/preview", json={"design": _design(), "width": 840}, headers=ORIGIN))
    assert _logo_area(image).min() > 250


def test_blank_print_preview_matches_the_print(client):
    design = normalize_design({"elements": [
        {"id": "m", "type": "mcq", "x": 30, "y": 90, "questions": 3},
        {"id": "code", "type": "barcode", "x": 40, "y": 40, "w": 60, "h": 15, "name": "Code",
         "source": {"type": "column", "column": "Roll"}},
    ]})
    saved = client.post("/api/design/save", json={"design": design, "name": "Blank preview"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]
    body = {"templateId": template_id, "copies": 2, "page": 0, "width": 840}
    s = 840 / 210

    def bars(image):
        return image[int(42 * s): int(53 * s), int(45 * s): int(95 * s)]

    sample = _png(client.post("/api/print/preview", json=body, headers=ORIGIN))
    blank = _png(client.post("/api/print/preview", json={**body, "blank": True}, headers=ORIGIN))
    assert bars(sample).min() < 80  # a list not uploaded yet: sample bars show where the code goes
    assert bars(blank).min() > 245  # blank sheets: the code is left empty, as printed
    printed = rasterize(render_pdf_bytes(design, copies=1), dpi=840 / (210 / 25.4), grayscale=True)[0]
    assert bars(printed).min() > 245


# ---------------------------------------------------------------------------
# Markers under 6 mm: new designs cannot save them, existing ones still print
# ---------------------------------------------------------------------------


def test_existing_small_marker_design_still_prints_with_a_warning():
    from src.design.print_jobs import plan_print

    design = normalize_design(dict(_design(), markers={"size": 5, "inset": 6}))
    plan = plan_print(design, rows=None, copies=2)
    errors = [item for item in plan["warnings"] if item["level"] == "error"]
    assert not errors, errors
    assert any("smaller than 6 mm" in item["message"] for item in plan["warnings"])
    assert plan["pages"] == 2
