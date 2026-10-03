"""PDFium is not thread-safe: concurrent previews/renders must not crash the process."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from src.design.presets import quick_test_50, standard_exam_100
from src.design.render import render_page_png, render_pdf_bytes, rasterize
from src.drawer.documents import load_document


def test_concurrent_rasterizing_and_pdf_loading():
    designs = [quick_test_50(), standard_exam_100()]
    pdf = render_pdf_bytes(designs[0], copies=2)

    def work(index: int):
        kind = index % 3
        if kind == 0:
            return render_page_png(designs[index % 2], width=400).shape
        if kind == 1:
            return rasterize(pdf, dpi=60)[0].shape
        return load_document(pdf, "sheet.pdf")[0]["image"].shape

    with ThreadPoolExecutor(max_workers=8) as pool:
        shapes = list(pool.map(work, range(24)))
    assert len(shapes) == 24 and all(len(shape) >= 2 for shape in shapes)
