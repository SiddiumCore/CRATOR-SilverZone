"""Design -> engine template compilation."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from src.design.compile import (
    K,
    MARKER_RADII,
    compile_design,
    marker_image,
    processing_size,
    template_frame,
    write_template_folder,
)
from src.design.layout import bubble_map, layout_design
from src.design.model import DesignError, normalize_design
from src.design.presets import PRESETS, showcase
from src.generic.fields import FIELD_ID_PATTERN, compile_template, output_columns

ALL = list(PRESETS)


def _engine_config():
    from copy import deepcopy

    from dotmap import DotMap

    from src.defaults import CONFIG_DEFAULTS

    return DotMap(deepcopy(CONFIG_DEFAULTS.toDict()), _dynamic=False)


@pytest.mark.parametrize("preset", ALL + ["showcase"])
def test_compiled_template_is_engine_ready(preset, tmp_path):
    design = showcase() if preset == "showcase" else PRESETS[preset][0]()
    document = compile_design(design, name="X", description="d")
    # compile_template accepts it and is idempotent on it
    again = compile_template(document)
    assert again["fieldBlocks"] == document["fieldBlocks"]
    assert set(document) <= {"pageDimensions", "bubbleDimensions", "preProcessors", "fieldBlocks", "emptyValue",
                             "crator", "customLabels", "outputColumns"}
    meta = document["crator"]
    assert meta["schema"] == 2 and meta["source"] == "designer" and meta["validation"] == "standard"
    assert meta["name"] == "X" and meta["description"] == "d"
    assert meta["design"]["elements"] and meta["design"]["version"] == 1
    ids = [f["id"] for f in meta["fields"]] + [z["id"] for z in meta["zones"]]
    assert len(ids) == len(set(ids))
    assert all(FIELD_ID_PATTERN.match(i) for i in ids)
    columns = output_columns(meta)
    assert columns == meta["columns"] and len(columns) == len(set(columns))
    # the real engine loader accepts it
    from src.template import Template

    path = write_template_folder(document, tmp_path / "tpl")
    template = Template(path, _engine_config())
    assert template.page_dimensions == document["pageDimensions"]
    assert (tmp_path / "tpl" / "omr_marker.jpg").is_file()


@pytest.mark.parametrize("preset", ALL)
def test_frame_processing_and_marker_ratio(preset):
    design = normalize_design(PRESETS[preset][0]())
    document = compile_design(design)
    frame = template_frame(design)
    page_w = 297.0 if design["page"]["orientation"] == "landscape" else 210.0
    page_h = 210.0 if page_w == 297.0 else 297.0
    fw, fh = page_w - 21.0, page_h - 21.0  # marker centres 10.5 mm from each edge
    assert document["pageDimensions"] == [round(fw * K), round(fh * K)]
    assert frame["kx"] == pytest.approx(K, rel=0.004) and frame["ky"] == pytest.approx(K, rel=0.004)
    options = document["preProcessors"][0]["options"]
    assert document["preProcessors"][0]["name"] == "CropOnMarkers"
    assert options["relativePath"] == "omr_marker.jpg"
    assert options["sheetToMarkerWidthRatio"] == pytest.approx(page_w / 9.0, abs=1e-3)
    smallest = min(f["d"] for item in layout_design(design)["elements"] for f in item.fields)
    width = max(666, min(1100, math.ceil(14 * page_w / smallest)))
    assert document["crator"]["processing"] == {"width": width, "height": round(width * page_h / page_w)}
    assert processing_size(design) == (width, round(width * page_h / page_w))


def test_processing_width_rules():
    big = {"elements": [{"type": "mcq", "x": 30, "y": 40, "bubble": 5.0}]}
    small = {"elements": [{"type": "mcq", "x": 30, "y": 40, "bubble": 3.6, "pitch": 5.2, "row": 5.2}]}
    tiny = {"elements": [{"type": "mcq", "x": 30, "y": 40, "bubble": 2.0, "pitch": 4, "row": 4}]}
    assert compile_design(big)["crator"]["processing"]["width"] == 666
    assert compile_design(small)["crator"]["processing"]["width"] == math.ceil(14 * 210 / 3.6)
    assert compile_design(tiny)["crator"]["processing"]["width"] == 1100


def test_bubble_geometry_maps_mm_to_template_pixels():
    design = normalize_design({"elements": [{"id": "m", "type": "mcq", "x": 40, "y": 60, "questions": 3,
                                             "bubble": 5.0, "pitch": 7.0, "row": 7.5, "title": ""}]})
    document = compile_design(design)
    field = document["crator"]["fields"][0]
    frame = template_frame(design)
    cx, cy, d = bubble_map(design)["Q1"]["values"]["A"]
    size = round(d * K)
    assert field["bubble"] == [size, size]
    assert field["origin"] == [round((cx - frame["x0"]) * frame["kx"] - size / 2),
                               round((cy - frame["y0"]) * frame["ky"] - size / 2)]
    assert field["colGap"] == pytest.approx(7.0 * frame["kx"], abs=1e-3)
    assert field["rowGap"] == pytest.approx(7.5 * frame["ky"], abs=1e-3)
    assert field["axis"] == "rows" and field["labels"] == {"prefix": "Q", "start": 1}
    assert field["rows"] == 3 and field["cols"] == 4 and field["values"] == ["A", "B", "C", "D"]


def test_mcq_blocks_become_fields():
    design = {"elements": [{"id": "ans", "type": "mcq", "x": 20, "y": 30, "questions": 50, "columns": 3,
                            "start": 101, "prefix": "P"}]}
    fields = compile_design(design)["crator"]["fields"]
    assert [f["id"] for f in fields] == ["ans_b1", "ans_b2", "ans_b3"]
    assert [f["rows"] for f in fields] == [17, 17, 16]
    assert [f["labels"]["start"] for f in fields] == [101, 118, 135]
    assert compile_design(design)["crator"]["columns"][:2] == ["P101", "P102"]


def test_joined_fields_numeric_date_id_alpha():
    design = {"elements": [
        {"id": "roll", "type": "id", "x": 15, "y": 25, "digits": 7, "name": "Roll"},
        {"id": "nm", "type": "alpha", "x": 60, "y": 25, "letters": 6, "name": "Name"},
        {"id": "dob", "type": "date", "x": 100, "y": 25, "name": "DOB", "format": "DDMMYYYY"},
        {"id": "n", "type": "numeric", "x": 15, "y": 175, "name": "Answer", "sign": True, "before": 2, "after": 2},
    ]}
    meta = compile_design(design)["crator"]
    by_id = {f["id"]: f for f in meta["fields"]}
    roll = by_id["roll"]
    assert roll["axis"] == "cols" and roll["rows"] == 10 and roll["cols"] == 7
    assert roll["join"]["column"] == "Roll" and roll["role"] == "identity"
    alpha = by_id["nm"]
    assert alpha["rows"] == 26 and alpha["join"]["blank"] == " "
    dob = by_id["dob"]
    assert dob["values"][0] == ["0", "1", "2", "3"] and dob["values"][2] == ["0", "1"]
    assert dob["values"][4] == ["1", "2"] and dob["values"][5] == [str(d) for d in range(10)]
    assert dob["join"]["literals"] == {"2": "/", "4": "/"}
    numeric = by_id["n"]
    assert numeric["values"][0] == ["+", "-"] and len(numeric["values"]) == 5
    assert numeric["join"] == {"column": "Answer", "literals": {"3": "."}, "trim": True, "blank": "?", "multi": "*"}
    # identity / info columns come before questions
    assert meta["columns"] == ["Roll", "Name", "DOB", "Answer"]


def test_matrix_and_choice_fields():
    design = {"elements": [
        {"id": "mx", "type": "matrix", "x": 15, "y": 30, "questions": 2, "start": 16},
        {"id": "set", "type": "choice", "x": 120, "y": 30, "name": "Set", "options": ["A", "B", "C", "D"],
         "role": "set"},
        {"id": "g", "type": "choice", "x": 120, "y": 60, "name": "Gender", "options": ["M", "F"],
         "orientation": "vertical"},
    ]}
    meta = compile_design(design)["crator"]
    by_id = {f["id"]: f for f in meta["fields"]}
    assert by_id["mx_q16"]["labels"] == ["Q16A", "Q16B", "Q16C", "Q16D"] and by_id["mx_q16"]["multi"] is True
    assert by_id["mx_q17"]["values"] == ["P", "Q", "R", "S", "T"]
    assert by_id["set"]["labels"] == ["Set"] and by_id["set"]["role"] == "set" and by_id["set"]["axis"] == "rows"
    assert by_id["g"]["axis"] == "cols" and by_id["g"]["rows"] == 2
    assert meta["columns"][:2] == ["Set", "Gender"]
    assert meta["columns"][2:] == ["Q16A", "Q16B", "Q16C", "Q16D", "Q17A", "Q17B", "Q17C", "Q17D"]


def test_zones():
    design = normalize_design({"elements": [
        {"id": "bc", "type": "barcode", "x": 30, "y": 30, "w": 60, "h": 15, "name": "Code", "symbology": "code39"},
        {"id": "qr", "type": "qr", "x": 110, "y": 30, "size": 20, "quiet": 3, "name": "QR"},
        {"id": "icr", "type": "icr", "x": 30, "y": 60, "boxes": 8, "box": 6, "gap": 1, "charset": "alnum",
         "name": "Phone"},
        {"id": "hw", "type": "handwriting", "x": 30, "y": 80, "w": 80, "h": 12, "name": "Parent", "hint": "parent"},
        {"id": "ph", "type": "photo", "x": 140, "y": 60, "w": 30, "h": 38, "capture": True, "name": "Photo"},
        {"id": "sg", "type": "signature", "x": 30, "y": 110, "w": 60, "h": 18},
        {"id": "m", "type": "mcq", "x": 30, "y": 140, "questions": 2},
    ]})
    document = compile_design(design)
    frame = template_frame(design)
    zones = {z["id"]: z for z in document["crator"]["zones"]}
    assert set(zones) == {"bc", "qr", "icr", "hw", "ph"}  # signature without capture reads nothing
    x0 = math.floor((30 - frame["x0"]) * frame["kx"])
    assert zones["bc"]["rect"][0] == x0 and zones["bc"]["symbology"] == "code39" and zones["bc"]["required"]
    assert zones["bc"]["rect"][2] == pytest.approx(60 * frame["kx"], abs=2)
    assert zones["qr"]["rect"][2] == pytest.approx(26 * frame["kx"], abs=2)  # symbol + quiet zone
    assert zones["icr"]["boxes"] == 8 and zones["icr"]["charset"] == "alnum"
    assert zones["icr"]["rect"][2] == pytest.approx((8 * 6 + 7) * frame["kx"], abs=2)
    assert zones["hw"]["outputs"] == [{"name": "Parent", "hint": "parent"}] and zones["hw"]["engine"] == "gemini"
    assert zones["ph"]["kind"] == "image"
    assert document["crator"]["columns"][-5:] == ["Code", "QR", "Phone", "Parent", "Photo"]


def test_compile_rejects_unreadable_designs():
    outside = {"elements": [{"id": "m", "type": "mcq", "x": 2, "y": 2, "questions": 2, "frame": False}]}
    with pytest.raises(DesignError):
        compile_design(outside)
    duplicate = {"elements": [{"id": "a", "type": "id", "x": 20, "y": 30}, {"id": "b", "type": "id", "x": 120, "y": 30}]}
    with pytest.raises(DesignError):
        compile_design(duplicate)
    overlap = {"elements": [{"id": "a", "type": "mcq", "x": 30, "y": 40, "questions": 3},
                            {"id": "b", "type": "text", "x": 35, "y": 45, "w": 20, "h": 5}]}
    compile_design(overlap)  # lint error, but still a valid template
    with pytest.raises(DesignError):
        compile_design(overlap, strict=True)


def test_field_ids_are_sanitised_and_unique():
    design = {"elements": [
        {"id": "1-roll number", "type": "id", "x": 20, "y": 30, "name": "Roll"},
        {"id": "1_roll_number", "type": "id", "x": 120, "y": 30, "name": "Roll2"},
    ]}
    ids = [f["id"] for f in compile_design(design)["crator"]["fields"]]
    assert len(set(ids)) == 2 and all(FIELD_ID_PATTERN.match(i) for i in ids)


def test_marker_image_rings():
    image = marker_image(160)
    assert image.shape == (160, 160) and image.dtype == np.uint8
    c = 79.5
    row = image[80]
    for radius_fraction, black in [(0.95, True), (0.68, False), (0.47, True), (0.28, False), (0.08, True)]:
        x = int(round(c + radius_fraction * 80))
        assert (row[x] < 40) == black, (radius_fraction, row[x])
    assert image[0, 0] == 255 and image[159, 159] == 255
    # anti-aliased edges
    assert len(np.unique(image)) > 10
    # ring boundaries at the documented radii
    profile = image[80, 80:].astype(int)
    edges = [i for i in range(1, 80) if (profile[i - 1] < 128) != (profile[i] < 128)]
    expected = [r * 80 for r in reversed(MARKER_RADII[1:])] + [80]
    assert len(edges) == 4
    for edge, target in zip(edges, sorted(expected)[:4]):
        assert abs(edge - target) <= 1.0


@pytest.mark.parametrize("preset", ALL)
def test_builtin_library_folders_match_presets(preset):
    """templates/library/<id>/ is exactly what the round-trip-tested compiler produces."""
    import cv2

    folder = Path(__file__).resolve().parents[1] / "templates" / "library" / preset
    shipped = json.loads((folder / "template.json").read_text(encoding="ascii"))
    function, name, description = PRESETS[preset]
    fresh = compile_design(function(), name=name, description=description, template_id=preset,
                           reference="reference.jpg")
    assert shipped == json.loads(json.dumps(fresh)), "run: python -m src.design.build_presets"
    marker = cv2.imread(str(folder / "omr_marker.jpg"), cv2.IMREAD_GRAYSCALE)
    assert marker.shape == (160, 160) and np.abs(marker.astype(int) - marker_image(160)).mean() < 3
    thumb = cv2.imread(str(folder / "thumbnail.jpg"))
    assert thumb.shape[1] == 520
    reference = cv2.imread(str(folder / "reference.jpg"))
    assert list(reference.shape[:2]) == shipped["pageDimensions"][::-1]


def test_write_template_folder_copies_assets(tmp_path):
    import cv2

    assets = tmp_path / "assets"
    assets.mkdir()
    cv2.imwrite(str(assets / "logo.png"), np.full((40, 80, 3), (40, 90, 200), np.uint8))
    design = {"elements": [{"id": "logo", "type": "image", "x": 20, "y": 20, "w": 30, "h": 15, "asset": "logo.png"},
                           {"id": "m", "type": "mcq", "x": 30, "y": 50, "questions": 2}]}
    path = write_template_folder(design, tmp_path / "tpl", asset_dir=assets, name="With logo")
    assert (tmp_path / "tpl" / "logo.png").is_file()
    document = json.loads(path.read_text(encoding="utf-8"))
    assert document["crator"]["name"] == "With logo"
