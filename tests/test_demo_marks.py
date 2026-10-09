"""Marks change rendered branding, never cells or the sheet-reading geometry."""

import json
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook

from src.engine.template_documents import read_template
from src.generic.fields import import_legacy
from src.licensing.marks import mark_corner, mark_image, overlap
from src.scoring.checked_sheets import _obstacles, render_extent
from test_demo_batches import ORIGIN, ROOT, demo, run_sample, wait_for

TEMPLATES = sorted(set((ROOT / "templates/library").glob("*/template.json")) |
                   set((ROOT / "samples").rglob("template.json")) |
                   set((ROOT / "tests/fixtures").rglob("*template*.json")))


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda path: str(path.relative_to(ROOT)))
def test_mark_never_overlaps_repository_template_zones(path):
    document = read_template(path)
    if "crator" not in document:
        document = import_legacy(document)
    meta = document["crator"]
    extent = render_extent(meta, document, document["pageDimensions"])
    width, header = 1600, 150
    scale = width / extent[2]
    height = round(extent[3] * scale) + header
    obstacles = [((x - extent[0]) * scale, (y - extent[1]) * scale + header, w * scale, h * scale)
                 for x, y, w, h in _obstacles(meta, print_known=True)]
    font_height = max(14, round(height * .018))
    font_scale = font_height / cv2.getTextSize("CRATOR DEMO", cv2.FONT_HERSHEY_SIMPLEX, 1, 1)[0][1]
    (tw, th), baseline = cv2.getTextSize("CRATOR DEMO", cv2.FONT_HERSHEY_SIMPLEX, font_scale, max(1, round(font_height / 14)))
    box = mark_corner(width, height, tw + 2, th + baseline + 2, obstacles)
    assert sum(overlap(box, zone) for zone in obstacles) == 0, path


def test_corner_order_and_least_overlap_when_all_corners_are_occupied():
    assert mark_corner(100, 100, 20, 10, []) == (79, 89, 20, 10)
    corners = [(79, 89, 20, 10), (1, 89, 20, 10), (79, 1, 20, 10), (1, 1, 20, 10)]
    assert mark_corner(100, 100, 20, 10, corners[:1]) == corners[1]
    obstacles = corners[:3] + [(1, 1, 20, 5)]
    assert mark_corner(100, 100, 20, 10, obstacles) == corners[3]
    image = np.full((600, 500, 3), 255, np.uint8)
    marked = mark_image(image.copy(), [])
    changed = marked != image
    assert changed.any() and marked[changed].min() >= 200  # faint grey on white


def pdf_text(path):
    with pdfium.PdfDocument(str(path)) as pdf:
        return [page.get_textpage().get_text_range() for page in pdf]


def workbook_data(path):
    book = load_workbook(path)
    try:
        return (
            {sheet.title: list(sheet.values) for sheet in book}, book.properties.description,
            [(sheet.oddHeader.right.text, sheet.oddFooter.right.text) for sheet in book],
        )
    finally:
        book.close()


def test_demo_marks_paid_and_dev_outputs(demo, tmp_path, monkeypatch):
    from src.generic.export import build_outputs
    from src.generic.runstore import load_run
    from src.scoring.checked_sheets import render_student
    from src.scoring.pipeline import run_evaluation
    import src.scoring.pipeline as pipeline
    from datetime import datetime

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 9, 12, 0, tzinfo=tz)

    # Both exports describe the same instant, including a minute-boundary run.
    monkeypatch.setattr(pipeline, "datetime", FixedDatetime)

    client, server, _manager = demo
    output = tmp_path / "sample"
    run_sample(client, output)
    wait_for(lambda: (output / ".crator/seal.json").exists())
    outcome = run_evaluation(output, formats=["xlsx", "csv"], report=True, student_reports=True,
                             checked_sheets=True, checked_workers=1, checked_width=1000)
    paths = outcome["paths"]
    assert paths.get("checked"), outcome["warnings"]
    result = json.loads(Path(paths["result"]).read_text(encoding="utf-8"))
    _summary, sheets = load_run(output)
    demo_image, _ = render_student(output, result, 0, sheets=sheets, width=1000)
    csv_before = (output / "sample.csv").read_bytes()
    cells, comments, headers = workbook_data(output / "sample.xlsx")
    assert comments == "Made with the CRATOR demo" and all("CRATOR demo" in h and "CRATOR demo" in f for h, f in headers)
    eval_cells, comments, headers = workbook_data(paths["xlsx"])
    assert comments == "Made with the CRATOR demo" and all("CRATOR demo" in h and "CRATOR demo" in f for h, f in headers)
    texts = {kind: pdf_text(paths[kind]) for kind in ("pdf", "studentPdf")}
    assert all("CRATOR DEMO" in page for pages in texts.values() for page in pages)
    server.kind = "paid"
    assert client.post("/api/licence/refresh", headers=ORIGIN).json()["state"] == "licensed"
    paid_image, _ = render_student(output, result, 0, sheets=sheets, width=1000)
    assert demo_image != paid_image
    paid_pixels = cv2.imdecode(np.frombuffer(paid_image, np.uint8), cv2.IMREAD_COLOR)
    demo_pixels = cv2.imdecode(np.frombuffer(demo_image, np.uint8), cv2.IMREAD_COLOR)
    assert paid_pixels.shape == demo_pixels.shape
    build_outputs(output, formats=["csv", "xlsx"])
    paid_data = workbook_data(output / "sample.xlsx")
    assert paid_data[0] == cells and paid_data[1] is None and all(h is None and f is None for h, f in paid_data[2])
    assert (output / "sample.csv").read_bytes() == csv_before
    paid = run_evaluation(output, formats=["xlsx", "csv"], report=True, student_reports=True)
    assert workbook_data(paid["paths"]["xlsx"])[0] == eval_cells
    for kind in ("pdf", "studentPdf"):
        pages = pdf_text(paid["paths"][kind])
        assert all("CRATOR DEMO" not in page for page in pages)
        assert len(pages) == len(texts[kind])
    monkeypatch.setenv("CRATOR_LICENSING", "off")
    dev_image, _ = render_student(output, result, 0, sheets=sheets, width=1000)
    assert dev_image == paid_image
