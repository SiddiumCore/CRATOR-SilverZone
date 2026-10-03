"""Drawer document loading: images, multi-page TIFF, PDF, alpha, EXIF, limits."""

from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from src.drawer import documents
from src.drawer.documents import DocumentError, load_document

ROOT = Path(__file__).resolve().parents[1]
INPUT_1 = ROOT / "inputs" / "Input_1.jpeg"


def _png_bytes(array: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", array)
    assert ok
    return encoded.tobytes()


def test_jpeg_loads_as_bgr_page():
    data = INPUT_1.read_bytes()
    pages = load_document(data, "Input_1.jpeg")
    assert len(pages) == 1
    page = pages[0]
    assert page["image"].dtype == np.uint8 and page["image"].ndim == 3 and page["image"].shape[2] == 3
    assert (page["width"], page["height"]) == (1796, 2560)
    assert page["index"] == 0 and page["pages"] == 1
    reference = cv2.imread(str(INPUT_1), cv2.IMREAD_COLOR)
    # Pillow and OpenCV JPEG decoders differ by at most a couple of levels.
    assert float(np.mean(np.abs(page["image"].astype(int) - reference.astype(int)))) < 2.0


def test_pdf_rendered_at_200_dpi(tmp_path):
    reportlab = pytest.importorskip("reportlab")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf_path = tmp_path / "sheet.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    width_pt, height_pt = A4
    c.drawImage(str(INPUT_1), 0, 0, width=width_pt, height=height_pt)
    c.showPage()
    c.setFont("Helvetica", 24)
    c.drawString(72, 700, "second page")
    c.showPage()
    c.save()
    pages = load_document(pdf_path.read_bytes(), "sheet.pdf")
    assert len(pages) == 2 and pages[0]["pages"] == 2
    first = pages[0]
    assert first["dpi"] == pytest.approx(200, abs=0.5)
    assert first["width"] == pytest.approx(width_pt / 72 * 200, abs=2)
    assert first["height"] == pytest.approx(height_pt / 72 * 200, abs=2)
    # The rendered scan is not blank and resembles the source photo.
    gray = cv2.cvtColor(first["image"], cv2.COLOR_BGR2GRAY)
    assert gray.std() > 20
    source = cv2.cvtColor(cv2.imread(str(INPUT_1)), cv2.COLOR_BGR2GRAY)
    source = cv2.resize(source, (gray.shape[1], gray.shape[0]), interpolation=cv2.INTER_AREA)
    corr = np.corrcoef(cv2.resize(gray, (200, 280)).ravel(), cv2.resize(source, (200, 280)).ravel())[0, 1]
    assert corr > 0.9
    # max_pages truncates.
    assert len(load_document(pdf_path.read_bytes(), "sheet.pdf", max_pages=1)) == 1


def test_pdf_oversized_page_rendered_within_pixel_limit(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas

    monkeypatch.setattr(documents, "MAX_PIXELS", 2_000_000)
    pdf_path = tmp_path / "big.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=(612, 792))  # letter: 1700x2200 px at 200 dpi
    c.drawString(72, 700, "big page")
    c.showPage()
    c.save()
    page = load_document(pdf_path.read_bytes(), "big.pdf")[0]
    assert page["width"] * page["height"] <= 2_000_000
    assert page["dpi"] < 200


def test_multipage_tiff(tmp_path):
    frames = []
    for value in (40, 120, 200):
        frames.append(Image.fromarray(np.full((120, 90), value, dtype=np.uint8)))
    buffer = io.BytesIO()
    frames[0].save(buffer, format="TIFF", save_all=True, append_images=frames[1:], dpi=(300, 300))
    pages = load_document(buffer.getvalue(), "scan.tif")
    assert len(pages) == 3
    assert [p["index"] for p in pages] == [0, 1, 2]
    assert [int(p["image"][5, 5, 0]) for p in pages] == [40, 120, 200]
    assert pages[0]["dpi"] == pytest.approx(300)
    assert len(load_document(buffer.getvalue(), "scan.tif", max_pages=2)) == 2


def test_sideways_page_is_recognised():
    """A portrait sheet scanned turned by 90 degrees is flagged; upright
    sheets and landscape designs are not."""
    upright = cv2.imread(str(INPUT_1), cv2.IMREAD_COLOR)
    assert not documents.looks_sideways(upright)
    assert documents.looks_sideways(cv2.rotate(upright, cv2.ROTATE_90_CLOCKWISE))
    assert documents.looks_sideways(cv2.rotate(upright, cv2.ROTATE_90_COUNTERCLOCKWISE))
    landscape = cv2.imread(str(ROOT / "templates" / "library" / "designer-survey-20" / "reference.jpg"), cv2.IMREAD_COLOR)
    assert landscape.shape[1] > landscape.shape[0] and not documents.looks_sideways(landscape)


def test_png_alpha_composited_on_white():
    rgba = np.zeros((50, 60, 4), dtype=np.uint8)  # fully transparent black
    rgba[10:20, 10:20] = (0, 0, 255, 255)  # opaque red square (BGRA)
    page = load_document(_png_bytes(rgba), "alpha.png")[0]
    image = page["image"]
    assert image.shape == (50, 60, 3)
    assert tuple(int(v) for v in image[40, 40]) == (255, 255, 255)
    assert tuple(int(v) for v in image[15, 15]) == (0, 0, 255)


def test_exif_orientation_applied():
    array = np.zeros((40, 100, 3), dtype=np.uint8)
    array[:, :50] = 255  # left half white
    image = Image.fromarray(array)
    exif = image.getexif()
    exif[0x0112] = 6  # rotate 90 CW on display
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif.tobytes(), quality=95)
    page = load_document(buffer.getvalue(), "photo.jpg")[0]
    assert (page["width"], page["height"]) == (40, 100)
    # After a 90 deg clockwise rotation the white half is on top.
    assert page["image"][10, 20].mean() > 200
    assert page["image"][90, 20].mean() < 50


def test_grayscale_16bit_cmyk_and_palette():
    gray16 = (np.linspace(0, 65535, 64 * 64).reshape(64, 64)).astype(np.uint16)
    page = load_document(_png_bytes(gray16), "deep.png")[0]
    assert page["image"].dtype == np.uint8 and page["image"].shape == (64, 64, 3)
    assert page["image"][0, 0, 0] < 5 and page["image"][-1, -1, 0] > 250

    gray8 = np.full((30, 30), 77, dtype=np.uint8)
    page = load_document(_png_bytes(gray8), "gray.png")[0]
    assert page["image"].shape == (30, 30, 3) and int(page["image"][3, 3, 1]) == 77

    cmyk = Image.new("CMYK", (32, 32), (0, 255, 255, 0))  # pure red in CMYK
    buffer = io.BytesIO()
    cmyk.save(buffer, format="JPEG", quality=95)
    pixel = load_document(buffer.getvalue(), "cmyk.jpg")[0]["image"][16, 16]
    assert pixel[2] > 200 and pixel[0] < 60 and pixel[1] < 60  # BGR red

    palette = Image.new("P", (20, 20), 0)
    palette.putpalette([0, 128, 0] + [0] * 765)
    buffer = io.BytesIO()
    palette.save(buffer, format="PNG")
    pixel = load_document(buffer.getvalue(), "pal.png")[0]["image"][5, 5]
    assert tuple(int(v) for v in pixel) == (0, 128, 0)


def test_size_limits_and_bad_input(monkeypatch):
    with pytest.raises(DocumentError, match="empty"):
        load_document(b"", "x.png")
    with pytest.raises(DocumentError, match="MB"):
        load_document(b"\0" * (documents.MAX_BYTES + 1), "huge.png")
    with pytest.raises(DocumentError, match="could not be read"):
        load_document(b"definitely not an image", "notes.txt")
    with pytest.raises(DocumentError):
        load_document(b"not a pdf at all", "fake.pdf")
    # > 80 megapixels is refused before decoding the pixels.
    big = Image.new("L", (9000, 9000), 255)
    buffer = io.BytesIO()
    big.save(buffer, format="PNG", optimize=False, compress_level=9)
    with pytest.raises(DocumentError, match="megapixels"):
        load_document(buffer.getvalue(), "poster.png")
