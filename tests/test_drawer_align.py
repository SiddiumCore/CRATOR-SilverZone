"""Drawer markers + alignment (the real engine runs underneath)."""

from __future__ import annotations

import functools
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.drawer import AlignmentError, align_document, find_corner_markers, marker_from_rect, sheet_to_marker_ratio
from src.generic import geometry

ROOT = Path(__file__).resolve().parents[1]
MARKER = ROOT / "templates" / "main" / "omr_marker.jpg"
REFERENCE = ROOT / "templates" / "library" / "silverzone-olympiad" / "reference.jpg"
SZ_PAGE = [1240, 1760]
SZ_PROC = (666, 820)

# Printed-structure regions of the Silverzone frame (page px) used to compare
# frames region by region (contact/handwriting areas excluded).
REGIONS = {
    "panel_left": (10, 585, 270, 330),
    "panel_right": (980, 585, 250, 330),
    "streams": (290, 585, 680, 330),
    "block1": (20, 925, 240, 600),
    "block3": (500, 925, 240, 600),
    "block5": (990, 925, 240, 600),
    "footer": (20, 1540, 1200, 80),
}


@functools.lru_cache(maxsize=None)
def _image(name: str) -> np.ndarray:
    return cv2.imread(str(ROOT / "inputs" / name), cv2.IMREAD_COLOR)


@functools.lru_cache(maxsize=None)
def _marker() -> np.ndarray:
    return cv2.imread(str(MARKER), cv2.IMREAD_GRAYSCALE)


def _engine_page_to_original(name: str) -> np.ndarray:
    """What the batch runner computes for the built-in Silverzone template."""
    from src.template import Template
    from src.utils.parsing import open_config_with_defaults

    config = open_config_with_defaults(ROOT / "templates" / "config.json")
    config.outputs.show_image_level = 0
    template = Template(ROOT / "templates" / "main" / "template.json", config)
    gray = cv2.cvtColor(_image(name), cv2.COLOR_BGR2GRAY)
    context: dict = {}
    template.image_instance_ops.apply_preprocessors(name, gray, template, context)
    return geometry.invert(geometry.original_to_page(context["matrix"], context["aligned_shape"], SZ_PAGE))


def _shifts(a: np.ndarray, b: np.ndarray):
    out = {}
    ga = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY) if a.ndim == 3 else a
    gb = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY) if b.ndim == 3 else b
    for name, (x, y, w, h) in REGIONS.items():
        pa = np.float32(ga[y : y + h, x : x + w])
        pb = np.float32(gb[y : y + h, x : x + w])
        (dx, dy), response = cv2.phaseCorrelate(pa, pb, cv2.createHanningWindow((w, h), cv2.CV_32F))
        out[name] = (dx, dy, response)
    return out


@pytest.mark.parametrize("name", ["Input_1.jpeg", "Input_2.jpeg"])
def test_generic_markers_are_the_concentric_corner_targets(name):
    gray = cv2.cvtColor(_image(name), cv2.COLOR_BGR2GRAY)
    generic = find_corner_markers(gray)
    template = find_corner_markers(gray, _marker())
    assert generic["found"] and template["found"]
    assert generic["style"] == "concentric"
    assert generic["engine_ok"] and template["engine_ok"]
    for a, b in zip(generic["centres"], template["centres"]):
        assert np.hypot(a[0] - b[0], a[1] - b[1]) <= 3.0
    # The targets are near the true page corners, not the side dots next to
    # question row 10 (which sit ~77% down the page).
    height = gray.shape[0]
    assert generic["centres"][2][1] > 0.85 * height and generic["centres"][3][1] > 0.85 * height
    crop = generic["marker_crop"]
    assert crop is not None and crop.ndim == 2 and min(crop.shape) >= 10


@pytest.mark.parametrize("name", ["Input_1.jpeg", "Input_2.jpeg"])
def test_align_with_production_marker_equals_engine_runtime(name):
    result = align_document(_image(name), "markers", _marker(), 18, 1240, 1760, SZ_PROC)
    assert result["pageDimensions"] == SZ_PAGE
    assert result["processing"] == {"width": 666, "height": 820}
    assert result["markerRatio"] == 18
    mine = np.array(result["page_to_original"]).reshape(3, 3)
    runtime = _engine_page_to_original(name)
    pts = np.array([[0, 0], [1240, 0], [1240, 1760], [0, 1760], [620, 880], [100, 1500]], dtype=float)
    assert np.abs(geometry.map_points(mine, pts) - geometry.map_points(runtime, pts)).max() < 0.01
    assert result["reference"].shape == (1760, 1240, 3)
    assert result["preProcessors"][0]["name"] == "CropOnMarkers"


def test_align_reproduces_builtin_reference_frame():
    reference = cv2.imread(str(REFERENCE), cv2.IMREAD_COLOR)
    # Input_2 is the scan the built-in reference.jpg was rendered from.
    result = align_document(_image("Input_2.jpeg"), "markers", _marker(), 18, 1240, 1760, SZ_PROC)
    for name, (dx, dy, response) in _shifts(reference, result["reference"]).items():
        assert response > 0.8, name
        assert abs(dx) <= 0.5 and abs(dy) <= 0.5, (name, dx, dy)
    # Input_1 is a different physical sheet/photo of the same form: the
    # printed structure lands within a few pixels.
    result = align_document(_image("Input_1.jpeg"), "markers", _marker(), 18, 1240, 1760, SZ_PROC)
    for name, (dx, dy, response) in _shifts(reference, result["reference"]).items():
        if response > 0.3:
            assert abs(dx) <= 4.0 and abs(dy) <= 4.0, (name, dx, dy)


@pytest.mark.parametrize("name", ["Input_1.jpeg", "Input_2.jpeg"])
def test_align_without_marker_uses_corner_targets(name):
    """Regression: the generic marker search used to pick the small side dots
    next to question row 10, giving a 1240x1242 frame that cut off the
    contact band. The engine must re-find the same four targets."""
    gray = cv2.cvtColor(_image(name), cv2.COLOR_BGR2GRAY)
    targets = find_corner_markers(gray, _marker())["centres"]
    result = align_document(_image(name), "markers")
    width, height = result["pageDimensions"]
    assert width == 1240 and 1550 <= height <= 1650  # true aspect of the target rectangle
    assert result["warnings"] == []
    for a, b in zip(result["centres"], targets):
        assert np.hypot(a[0] - b[0], a[1] - b[1]) <= 5.0
    marker = result["marker_image"]
    assert marker is not None and marker.ndim == 2
    assert result["preProcessors"][0]["options"]["sheetToMarkerWidthRatio"] == result["markerRatio"]

    # With the built-in template's processing size the frame is equivalent
    # to the production template's frame.
    same = align_document(_image(name), "markers", page_height=1760, processing=SZ_PROC)
    assert same["pageDimensions"] == SZ_PAGE
    mine = np.array(same["page_to_original"]).reshape(3, 3)
    runtime = _engine_page_to_original(name)
    pts = np.array([[0, 0], [1240, 0], [1240, 1760], [0, 1760], [620, 880], [60, 1580]], dtype=float)
    to_page = geometry.invert(runtime)
    diff_page = geometry.map_points(to_page, geometry.map_points(mine, pts)) - pts
    assert np.abs(diff_page).max() <= 4.0


def test_generic_alignment_matches_reference_regions():
    reference = cv2.imread(str(REFERENCE), cv2.IMREAD_COLOR)
    result = align_document(_image("Input_2.jpeg"), "markers", page_height=1760, processing=SZ_PROC)
    shifts = _shifts(reference, result["reference"])
    for name, (dx, dy, response) in shifts.items():
        assert response > 0.8, name
        # One engine processing pixel is ~1.9 page px at 666 px width.
        assert abs(dx) <= 3.0 and abs(dy) <= 3.0, (name, dx, dy)


def test_marker_from_rect_tightens_to_the_target():
    gray = cv2.cvtColor(_image("Input_2.jpeg"), cv2.COLOR_BGR2GRAY)
    found = find_corner_markers(gray, _marker())
    cx, cy = found["centres"][0]
    result = marker_from_rect(gray, [cx - 40, cy - 35, 85, 75])
    assert np.hypot(result["centre"][0] - cx, result["centre"][1] - cy) <= 2.5
    x, y, w, h = result["box"]
    assert 20 <= w <= 34 and 20 <= h <= 34  # the target is ~26 px on this scan
    assert result["marker_crop"].shape[0] >= h


def test_sheet_to_marker_ratio():
    assert sheet_to_marker_ratio(1796, 99.8) == pytest.approx(18.0, abs=0.01)
    with pytest.raises(ValueError):
        sheet_to_marker_ratio(1000, 0)


def test_page_mode_matches_engine_croppage():
    """mode="page" runs the engine's CropPage; same processing -> same frame."""
    folder = ROOT / "samples" / "sample2"
    image = cv2.imread(str(folder / "AdrianSample" / "adrian_omr.png"), cv2.IMREAD_COLOR)
    result = align_document(image, "page", page_width=300, page_height=400, processing=(666, 820))
    assert result["pageDimensions"] == [300, 400]
    assert result["preProcessors"][0]["name"] == "CropPage"
    from src.template import Template
    from src.utils.parsing import open_config_with_defaults

    config = open_config_with_defaults(folder / "config.json")
    config.outputs.show_image_level = 0
    template = Template(folder / "template.json", config)
    context: dict = {}
    template.image_instance_ops.apply_preprocessors("adrian", cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), template, context)
    runtime = geometry.invert(geometry.original_to_page(context["matrix"], context["aligned_shape"], [300, 400]))
    mine = np.array(result["page_to_original"]).reshape(3, 3)
    pts = np.array([[0, 0], [300, 0], [300, 400], [0, 400], [150, 200]], dtype=float)
    assert np.abs(geometry.map_points(mine, pts) - geometry.map_points(runtime, pts)).max() < 0.01


def test_page_then_markers_for_photos_on_a_background():
    """A phone photo of the sheet on a dark table: the targets are outside
    CropOnMarkers' search bands of the full photo, so plain "markers" must
    refuse, while "page+markers" (CropPage, then CropOnMarkers inside the
    page) finds exactly the four targets."""
    image = _image("Input_2.jpeg")
    height, width = image.shape[:2]
    rotation = cv2.getRotationMatrix2D((width / 2, height / 2), 3.0, 1.0)
    rotation[:, 2] += (380, 350)
    canvas = np.full((2300, 1900, 3), (45, 40, 38), np.uint8)
    photo = cv2.warpAffine(image, rotation, (1900, 2300), dst=canvas, borderMode=cv2.BORDER_TRANSPARENT)
    with pytest.raises(AlignmentError):
        align_document(photo, "markers")
    result = align_document(photo, "page+markers")
    assert [p["name"] for p in result["preProcessors"]] == ["CropPage", "CropOnMarkers"]
    targets = find_corner_markers(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), _marker())["centres"]
    expected = cv2.transform(np.array([targets], dtype=np.float64), rotation)[0]
    for found, want in zip(result["centres"], expected):
        assert np.hypot(found[0] - want[0], found[1] - want[1]) <= 5.0
    width_page, height_page = result["pageDimensions"]
    assert width_page == 1240 and 1550 <= height_page <= 1650


def test_none_mode_keeps_the_scan_frame():
    image = _image("Input_2.jpeg")
    result = align_document(image, "none", page_width=1240)
    height, width = image.shape[:2]
    assert result["pageDimensions"] == [1240, round(1240 * height / width)]
    p2o = np.array(result["page_to_original"]).reshape(3, 3)
    corners = geometry.map_points(p2o, [[0, 0], [1240, result["pageDimensions"][1]]])
    assert np.allclose(corners[0], [0, 0], atol=1.5)
    assert np.allclose(corners[1], [width, height], atol=1.5)


def test_alignment_errors_are_clear():
    blank = np.full((1200, 900, 3), 250, dtype=np.uint8)
    with pytest.raises(AlignmentError, match="marker"):
        align_document(blank, "markers")
    with pytest.raises(AlignmentError):
        align_document(blank, "page")
    with pytest.raises(AlignmentError, match="mode"):
        align_document(_image("Input_2.jpeg"), "sideways")
    with pytest.raises(AlignmentError):
        align_document(np.zeros((10, 10, 3), np.uint8), "none")
