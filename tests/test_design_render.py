"""Vector PDF rendering: pages, static form reuse, markers, codes, prefill, text, speed."""

from __future__ import annotations

import io
import re
import time

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
import zxingcpp

from src.design.layout import bubble_map
from src.design.model import marker_centres, normalize_design
from src.design.presets import PRESETS, jee_pattern, showcase, standard_exam_100
from src.design.render import (
    PrintCancelled,
    date_digits,
    prefill_chars,
    rasterize,
    render_page_png,
    render_pdf,
    render_pdf_bytes,
    render_reference,
)


def _text(pdf: bytes, page: int = 0) -> str:
    document = pdfium.PdfDocument(pdf)
    try:
        return document[page].get_textpage().get_text_range()
    finally:
        document.close()


def test_page_count_rows_and_copies():
    design = standard_exam_100()
    rows = [{"Roll": "00000001"}, {"Roll": "00000002"}, {"Roll": "00000003"}]
    result = render_pdf(design, io.BytesIO(), rows=rows, copies=2)
    assert result["pages"] == 6
    assert len(rasterize(render_pdf_bytes(design, copies=4), dpi=20)) == 4
    assert len(rasterize(render_pdf_bytes(design), dpi=20)) == 1


def test_static_content_is_one_reused_form():
    design = standard_exam_100()
    one = render_pdf_bytes(design, rows=[{"Roll": "1"}])
    many = render_pdf_bytes(design, rows=[{"Roll": str(i)} for i in range(200)])
    assert len(re.findall(rb"/FormXob\.CratorStatic", many)) >= 1
    per_page = (len(many) - len(one)) / 199.0
    assert per_page < 2500, f"{per_page:.0f} bytes per extra page"


def test_markers_are_exact_pure_black_concentric_targets():
    design = normalize_design(showcase())
    dpi = 600.0
    page = rasterize(render_pdf_bytes(design), dpi=dpi)[0]
    px = dpi / 25.4
    radius = design["markers"]["size"] / 2 * px
    for cx_mm, cy_mm in marker_centres(design):
        cx, cy = cx_mm * px - 0.5, cy_mm * px - 0.5
        assert page[int(round(cy)), int(round(cx))] == 0  # pure black centre
        for fraction, black in [(0.97, True), (0.70, False), (0.48, True), (0.29, False), (0.09, True)]:
            for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                value = page[int(round(cy + dy * fraction * radius)), int(round(cx + dx * fraction * radius))]
                assert (value < 30) == black and (value > 225) == (not black), (fraction, value)
        outside = page[int(round(cy)), int(round(cx + 1.08 * radius))]
        assert outside > 225


def test_bubble_letters_never_look_like_ink():
    """Option letters printed inside bubbles must stay lighter than the engine's ink level (180)."""
    design = normalize_design({"elements": [{"id": "m", "type": "mcq", "x": 30, "y": 40, "questions": 2,
                                             "options": ["W", "M", "B", "8"], "bubble": 5.0}]})
    page = rasterize(render_pdf_bytes(design), dpi=300)[0]
    px = 300 / 25.4
    for column in ("Q1", "Q2"):
        for value, (cx, cy, d) in bubble_map(design)[column]["values"].items():
            r = 0.36 * d * px  # well inside the printed ring
            u, v = cx * px - 0.5, cy * px - 0.5
            yy, xx = np.mgrid[0:page.shape[0], 0:page.shape[1]]
            inner = page[(xx - u) ** 2 + (yy - v) ** 2 <= r * r]
            assert inner.min() > 180, (column, value, inner.min())
            assert inner.min() < 250  # the letter is printed


def test_variable_codes_change_per_page_and_decode():
    design = jee_pattern()
    rows = [{"Roll": "11112222"}, {"Roll": "33334444"}]
    pages = rasterize(render_pdf_bytes(design, rows=rows, serial={"start": 41}), dpi=300)
    texts = []
    for page in pages:
        found = zxingcpp.read_barcodes(page, formats=zxingcpp.BarcodeFormat.QRCode)
        texts.append([r.text for r in found])
    assert texts == [["JEE-000041"], ["JEE-000042"]]
    exam = standard_exam_100()
    page = rasterize(render_pdf_bytes(exam, rows=[{"Roll": "00987654"}]), dpi=300)[0]
    found = zxingcpp.read_barcodes(page, formats=zxingcpp.BarcodeFormat.Code128)
    assert [r.text for r in found] == ["00987654"]


def test_all_symbologies_decode():
    design = {"elements": [
        {"id": "a", "type": "barcode", "x": 30, "y": 30, "w": 60, "h": 15, "symbology": "code128",
         "source": {"type": "static", "value": "Abc-0123"}},
        {"id": "b", "type": "barcode", "x": 110, "y": 30, "w": 70, "h": 15, "symbology": "code39",
         "source": {"type": "static", "value": "CODE-39"}},
        {"id": "c", "type": "barcode", "x": 30, "y": 60, "w": 46, "h": 18, "symbology": "ean13",
         "source": {"type": "static", "value": "400638133393"}},
        {"id": "d", "type": "qr", "x": 110, "y": 60, "size": 20, "source": {"type": "static", "value": "QR text 1"}},
    ]}
    page = rasterize(render_pdf_bytes(design), dpi=300)[0]
    found = {r.text for r in zxingcpp.read_barcodes(page)}
    assert {"Abc-0123", "CODE-39", "4006381333931", "QR text 1"} <= found


def test_prefill_shades_the_right_bubbles():
    design = normalize_design(jee_pattern())
    page = rasterize(render_pdf_bytes(design, rows=[{"Roll": "50607080"}]), dpi=200)[0]
    px = 200 / 25.4
    positions = bubble_map(design)["Roll"]["positions"]
    for index, digit in enumerate("50607080"):
        for value, (cx, cy, d) in positions[index].items():
            r = int(0.3 * d * px)
            u, v = int(round(cx * px)), int(round(cy * px))
            mean = page[v - r: v + r, u - r: u + r].mean()
            assert (mean < 80) == (value == digit), (index, value, mean)
    assert "50607080"[:1] in _text(render_pdf_bytes(design, rows=[{"Roll": "50607080"}]))


def test_prefill_value_rules():
    positions = [{str(d): (0, 0, 4) for d in range(10)} for _ in range(4)]
    item = {"kind": "id", "positions": positions, "align": "left"}
    assert prefill_chars(item, "12")[0] == ["1", "2", None, None]
    assert prefill_chars({**item, "align": "right"}, "12")[0] == [None, None, "1", "2"]
    assert prefill_chars({**item, "align": "pad"}, "12")[0] == ["0", "0", "1", "2"]
    assert prefill_chars(item, "12345")[0] is None and "4" in prefill_chars(item, "12345")[1]
    assert prefill_chars(item, "12a")[0] is None
    assert date_digits("2009-03-07", "DDMMYYYY") == "07032009"
    assert date_digits("7/3/2009", "DDMMYYYY") == "07032009"
    assert date_digits("07032009", "DDMMYYYY") == "07032009"
    assert date_digits("15-08-2010", "DDMMYY") == "150810"
    assert date_digits("bad", "DDMMYYYY") is None


def test_placeholders_and_builtins():
    design = {"elements": [
        {"id": "t", "type": "text", "x": 20, "y": 30, "w": 150, "h": 8, "text": "Candidate {Name} roll {Roll} page {page}/{pages} {Missing}"},
        {"id": "m", "type": "mcq", "x": 30, "y": 50, "questions": 2},
    ]}
    pdf = render_pdf_bytes(design, rows=[{"Name": "ASHA", "Roll": "007"}, {"Name": "RAVI", "Roll": "008"}])
    assert "Candidate ASHA roll 007 page 1/2" in _text(pdf, 0)
    assert "Candidate RAVI roll 008 page 2/2" in _text(pdf, 1)
    assert "{Missing}" not in _text(pdf, 0)
    preview = render_pdf_bytes(design, preview=True)
    assert "{Name}" in _text(preview)


def test_unicode_text_never_crashes():
    design = {"elements": [
        {"id": "a", "type": "text", "x": 20, "y": 30, "w": 170, "h": 8, "text": "नमस्ते नाम"},
        {"id": "b", "type": "text", "x": 20, "y": 40, "w": 170, "h": 8, "text": "你好 こんにちは 안녕"},
        {"id": "c", "type": "text", "x": 20, "y": 50, "w": 170, "h": 8, "text": "مرحبا Здравствуй \U0001F600"},
        {"id": "d", "type": "instructions", "x": 20, "y": 60, "w": 100, "h": 20, "text": "Αθήνα - काले पेन"},
        {"id": "e", "type": "choice", "x": 30, "y": 90, "name": "Lang", "options": ["हिंदी", "English"]},
    ]}
    image = render_page_png(design, width=400)
    assert image.shape[1] == 400 and image.ndim == 3


def test_render_page_png_and_reference():
    design = PRESETS["designer-survey-20"][0]()
    image = render_page_png(design, width=520)
    assert image.shape[1:] == (520, 3) and abs(image.shape[0] - 520 * 210 / 297) <= 1 and image.dtype == np.uint8
    from src.design.compile import compile_design

    document = compile_design(design)
    reference = render_reference(document)
    assert list(reference.shape[:2]) == document["pageDimensions"][::-1]
    # the marker centres sit exactly at the reference corners: corner pixel is black marker ink
    gray = cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY)
    assert gray[1, 1] < 60 and gray[-2, -2] < 60


def test_images_and_missing_assets(tmp_path):
    cv2.imwrite(str(tmp_path / "logo.png"), np.full((60, 120, 3), (200, 80, 30), np.uint8))
    design = {"elements": [{"id": "logo", "type": "image", "x": 20, "y": 30, "w": 40, "h": 20, "asset": "logo.png"},
                           {"id": "none", "type": "image", "x": 100, "y": 30, "w": 40, "h": 20, "asset": "missing.png"}]}
    image = render_page_png(design, width=840, asset_dir=tmp_path)
    s = 840 / 210
    logo = image[int(35 * s): int(45 * s), int(25 * s): int(55 * s)]
    assert abs(float(logo[..., 0].mean()) - 200) < 25 and abs(float(logo[..., 2].mean()) - 30) < 25
    placeholder = image[int(30 * s): int(50 * s), int(100 * s): int(140 * s)]
    assert placeholder.min() < 230  # dashed outline + LOGO text drawn


def test_progress_and_cancel():
    design = standard_exam_100()
    calls = []
    render_pdf(design, io.BytesIO(), copies=50, progress=lambda done, total: calls.append((done, total)))
    assert calls and calls[-1] == (50, 50)
    assert all(a <= b for (a, _), (b, _) in zip(calls, calls[1:]))
    seen = {"pages": 0}

    def cancel():
        seen["pages"] += 1
        return seen["pages"] > 3

    with pytest.raises(PrintCancelled):
        render_pdf(design, io.BytesIO(), copies=100, cancel=cancel)


def test_performance_2000_pages_extrapolated():
    """300 pages of a 100-question sheet (with a per-page barcode), extrapolated to 2,000."""
    design = standard_exam_100()
    rows = [{"Roll": f"{i:08d}"} for i in range(300)]
    buffer = io.BytesIO()
    started = time.perf_counter()
    render_pdf(design, buffer, rows=rows)
    seconds = time.perf_counter() - started
    projected = seconds / 300 * 2000
    size_per_page = len(buffer.getvalue()) / 300
    print(f"\n[perf] 300 pages in {seconds:.2f}s -> 2000 pages ~{projected:.1f}s, {size_per_page / 1024:.1f} KB/page")
    assert projected < 20.0
    assert size_per_page < 8 * 1024
