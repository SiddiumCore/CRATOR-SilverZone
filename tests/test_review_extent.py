"""Review shows zones outside the marker frame; unclear handwriting flags can be turned off per zone."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from src.generic.assemble import assemble_values
from src.generic.fields import compile_template, normalize_zone, quiet_columns
from src.generic.review import test_template_on_sheets as run_test, view_extent

ROOT = Path(__file__).resolve().parents[1]
BUILTIN = ROOT / "templates" / "library" / "silverzone-olympiad"
# The Silverzone 'Date of examination' comb lies below the bottom markers (page height 1760).
DATE_ZONE = {"id": "z_date", "kind": "icr", "name": "Exam date", "rect": [713, 1845, 301, 36], "boxes": 8, "charset": "digits"}


def _document(extra_zones=()):
    document = json.loads((BUILTIN / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    document["crator"]["zones"] = [zone for zone in document["crator"]["zones"] if zone["kind"] != "handwriting"] + [copy.deepcopy(zone) for zone in extra_zones]
    return document


def test_view_extent_is_the_frame_without_outside_zones():
    meta = compile_template(_document())["crator"]
    assert view_extent(meta, [1240, 1760]) == [0, 0, 1240, 1760]


def test_view_extent_reaches_zones_below_the_frame():
    meta = compile_template(_document([DATE_ZONE]))["crator"]
    x, y, w, h = view_extent(meta, [1240, 1760])
    assert (x, y, w) == (0, 0, 1240)
    assert y + h >= 1845 + 36 + 16  # the comb plus padding
    assert y + h <= 1760 * 1.5  # never beyond ZONE_MARGIN


def test_template_test_images_cover_the_extent():
    document = _document([DATE_ZONE])
    result = run_test(document, [ROOT / "inputs" / "Input_1.jpeg"], asset_dir=BUILTIN, image_width=620)
    extent = result["extent"]
    sheet = result["sheets"][0]
    assert extent[3] > 1760
    width, height = sheet["imageSize"]
    assert abs(height / width - extent[3] / extent[2]) < 0.01  # the image covers the whole extent
    assert sheet["values"]["Exam date"]  # read from below the frame


def test_flag_unclear_is_stored_only_when_off():
    assert "flagUnclear" not in normalize_zone(dict(DATE_ZONE))
    assert "flagUnclear" not in normalize_zone(dict(DATE_ZONE, flagUnclear=True))
    assert normalize_zone(dict(DATE_ZONE, flagUnclear=False))["flagUnclear"] is False
    # Codes keep their own "required" flag; flagUnclear does not apply to them.
    assert "flagUnclear" not in normalize_zone({"id": "b", "kind": "barcode", "name": "Code", "rect": [0, 0, 50, 20], "flagUnclear": False})


def test_unclear_icr_not_flagged_when_turned_off():
    low = {"z_date": {"v": "12?72026", "low": True, "conf": 0.4}}
    meta = compile_template(_document([DATE_ZONE]))["crator"]
    _values, issues, _ = assemble_values(meta, {}, {}, low)
    assert any(item["col"] == "Exam date" and item["code"] == "icr_low" for item in issues)
    quiet = compile_template(_document([dict(DATE_ZONE, flagUnclear=False)]))["crator"]
    values, issues, _ = assemble_values(quiet, {}, {}, low)
    assert values["Exam date"] == "12?72026"  # still read and saved
    assert not any(item["col"] == "Exam date" and item["code"] == "icr_low" for item in issues)
    assert quiet_columns(quiet) == {"Exam date"}
