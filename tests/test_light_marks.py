"""The template setting "Light marks": stored level, engine second look, review flags,
calibration, and the example bubbles the screen shows (checked against the engine)."""

from __future__ import annotations

import copy
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic.assemble import assemble_values
from src.generic.calibrate import apply_calibration
from src.generic.fields import compile_template, light_marks_level, normalize_crator
from tests.test_generic_api import ORIGIN, ROOT

EXAMPLES_DIR = ROOT / "web" / "src" / "components" / "light-marks"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _meta(**review):
    return {"name": "T", "fields": [], "zones": [], "review": review}


# ---------------------------------------------------------------- the stored level


def test_level_is_stored_only_when_above_standard():
    for value, expected in (("sensitive", "sensitive"), ("very-sensitive", "very-sensitive")):
        assert normalize_crator(_meta(lightMarks=value), [1000, 1000])["review"]["lightMarks"] == expected
    for value in ("standard", None, "", "Sensitive", "high", 3, ["sensitive"]):
        meta = normalize_crator(_meta(lightMarks=value), [1000, 1000])
        assert "lightMarks" not in meta["review"] and light_marks_level(meta) == "standard"
    assert light_marks_level(None) == light_marks_level({}) == "standard"


def test_old_templates_compile_byte_for_byte_as_before():
    """A template without the setting compiles exactly as before (no new key appears)."""
    for path in sorted((ROOT / "templates" / "library").glob("*/template.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        compiled = compile_template(document)
        assert "lightMarks" not in json.dumps(compiled["crator"]["review"]), path
        assert compile_template(compiled) == compiled


def test_tuning_config_per_level(tmp_path):
    from src.engine.marks import STROKE_DEFAULTS, _light_limits
    from src.engine.settings import DEFAULTS, LIGHT_MARK_LEVELS
    from src.generic.runner import build_tuning_config

    # The centre-ink fallback's limits are the module constants by default.
    assert dict(DEFAULTS["stroke_params"]) == STROKE_DEFAULTS
    document = {"pageDimensions": [1000, 1000], "crator": {"review": {}}}
    standard = build_tuning_config(tmp_path, document, ROOT / "templates" / "config.json")
    assert standard.light_marks.enabled is False
    assert _light_limits(standard) is None
    assert dict(standard.stroke_params) == STROKE_DEFAULTS
    for level, params in LIGHT_MARK_LEVELS.items():
        document["crator"]["review"]["lightMarks"] = level
        config = build_tuning_config(tmp_path, document, ROOT / "templates" / "config.json")
        assert config.light_marks.enabled is True
        assert _light_limits(config) == params
    # Legacy OMRChecker templates (no crator block) read as Standard.
    assert build_tuning_config(tmp_path, {"pageDimensions": [1000, 1000]}).light_marks.enabled is False


def test_config_json_may_tune_the_fallback_but_not_wrongly(tmp_path):
    from src.engine.settings import SettingsError, load_settings

    path = tmp_path / "config.json"
    path.write_text(json.dumps({"stroke_params": {"DARK_PIXEL_THRESHOLD": 170}}), encoding="utf-8")
    assert load_settings(path).stroke_params.DARK_PIXEL_THRESHOLD == 170
    path.write_text(json.dumps({"stroke_params": {"INNER_MARGIN_RATIO": 0.9}}), encoding="utf-8")
    with pytest.raises(SettingsError, match="INNER_MARGIN_RATIO' must be at most 0.45"):
        load_settings(path)


# ---------------------------------------------------------------- the engine


def _strip(marks, size=30, paper=238):
    """Bubble crops of one question: a grey ring on paper, plus optional ink."""
    import cv2

    crops = []
    for mark in marks:
        crop = np.full((size, size), paper, np.uint8)
        cv2.circle(crop, (size // 2, size // 2), size // 2 - 2, 120, 1, cv2.LINE_AA)
        if mark == "circle":
            cv2.circle(crop, (size // 2, size // 2), size // 4, 150, 1, cv2.LINE_AA)
        elif mark == "smear":
            crop[6:-6, 6:-6] = paper - 20
        crops.append(crop)
    return crops


def test_second_look_reads_a_thin_circle_and_nothing_else():
    from src.engine.marks import light_marks as look
    from src.engine.settings import LIGHT_MARK_LEVELS

    params = LIGHT_MARK_LEVELS["sensitive"]
    assert look(_strip(["", "circle", "", ""]), params) == [False, True, False, False]
    assert look(_strip(["", "", "", ""]), params) == [False] * 4
    # A smooth grey smear is not ink at this level.
    assert look(_strip(["", "smear", "", ""]), params) == [False] * 4
    # More than half of the options darker is shading or print, not marks.
    assert look(_strip(["circle", "circle", "circle", ""]), params) == [False] * 4
    # Two light marks in four options are read (and flagged as multiple marks later).
    assert look(_strip(["circle", "", "circle", ""]), params) == [True, False, True, False]
    # A single bubble has nothing to compare with.
    assert look(_strip(["circle"]), params) == [False]


def test_light_marks_only_fill_blanks_and_flag_them():
    """On a sheet with marks of every strength: each level keeps every answer Standard
    read, fills only blanks, and flags each filled one with the level's name."""
    from src.tools.make_light_mark_examples import SEED, read_levels, render_scan

    image, design, _placed = render_scan(SEED)
    records = read_levels(image, design)
    standard = records["standard"]
    assert not any(item["code"] == "light_mark" for item in standard["issues"])
    for level, label in (("sensitive", "Sensitive"), ("very-sensitive", "Very sensitive")):
        record = records[level]
        flagged = {item["col"]: item for item in record["issues"] if item["code"] == "light_mark"}
        added = [column for column, value in record["values"].items() if value != standard["values"][column]]
        assert added, level
        for column in added:
            assert standard["values"][column] == "", (level, column)  # only blanks are filled
            assert flagged[column]["msg"] == f"Light mark: read because Light marks is set to {label}"
            assert not any(item["col"] == column and item["code"] == "low_conf" for item in record["issues"])
        assert set(flagged) == set(added)
        # stats keep their 3-value record format
        assert all(len(value) == 3 for value in record["stats"].values())


# ---------------------------------------------------------------- review flags


def test_assemble_flags_light_marks_and_keeps_old_stats_working():
    meta = normalize_crator(
        {
            "name": "T",
            "review": {"lightMarks": "sensitive"},
            "fields": [
                {"id": "q", "kind": "mcq", "origin": [10, 10], "bubble": [20, 20], "rows": 2, "cols": 4, "labels": {"prefix": "Q", "start": 1}},
                {"id": "roll", "kind": "id", "name": "Roll", "origin": [10, 100], "bubble": [20, 20], "rows": 10, "cols": 3},
            ],
            "zones": [],
        },
        [1000, 1000],
    )
    response = {"Q1": "B", "Q2": "C", "roll_1": "1", "roll_2": "2", "roll_3": "3"}
    stats = {"Q1": (1, 2.0, False, True), "Q2": (1, 2.0, False, False), "roll_1": (1, 30.0, False, False), "roll_2": (1, 30.0, False, True), "roll_3": (1, 30.0, False, False)}
    values, issues, _light = assemble_values(meta, response, stats)
    assert values["Q1"] == "B" and values["Roll"] == "123"
    by_column = {}
    for item in issues:
        by_column.setdefault(item["col"], []).append(item)
    assert [item["code"] for item in by_column["Q1"]] == ["light_mark"]  # not also "Unclear mark"
    assert by_column["Q1"][0]["msg"] == "Light mark: read because Light marks is set to Sensitive"
    assert [item["code"] for item in by_column["Q2"]] == ["low_conf"]
    assert by_column["Roll"][0]["msg"] == "Light mark: position 2, read because Light marks is set to Sensitive"
    # Older 3-value stats (and Standard) never raise it.
    old = {label: value[:3] for label, value in stats.items()}
    _values, old_issues, _ = assemble_values(meta, response, old)
    assert not any(item["code"] == "light_mark" for item in old_issues)
    standard = copy.deepcopy(meta)
    standard["review"].pop("lightMarks")
    assert assemble_values(standard, response, old) == assemble_values(standard, response, {label: (*value, False) for label, value in old.items()})


# ---------------------------------------------------------------- calibration, API


def test_calibration_sets_and_clears_the_level():
    document = json.loads((ROOT / "templates" / "library" / "olympiad-50" / "template.json").read_text(encoding="utf-8"))
    sensitive = apply_calibration(document, {"lightMarks": "very-sensitive"})
    assert sensitive["crator"]["review"]["lightMarks"] == "very-sensitive"
    assert "lightMarks" not in apply_calibration(sensitive, {"lightMarks": "standard"})["crator"]["review"]
    assert "lightMarks" not in document["crator"].get("review", {})  # the input is not modified
    with pytest.raises(ValueError):
        apply_calibration(document, {"lightMarks": "maximum"})


def test_calibration_api_saves_the_level_and_rejects_bad_ones(client):
    before = len(client.get("/api/templates").json()["templates"])
    rejected = client.post("/api/templates/olympiad-50/calibrate", json={"lightMarks": "maximum"}, headers=ORIGIN)
    assert rejected.status_code == 400
    assert len(client.get("/api/templates").json()["templates"]) == before  # no calibrated copy left behind
    saved = client.post("/api/templates/olympiad-50/calibrate", json={"lightMarks": "sensitive"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    copy_id = saved.json()["template"]["id"]
    assert client.get(f"/api/templates/{copy_id}").json()["document"]["crator"]["review"]["lightMarks"] == "sensitive"
    cleared = client.post(f"/api/templates/{copy_id}/calibrate", json={"lightMarks": "standard"}, headers=ORIGIN)
    assert cleared.status_code == 200 and cleared.json()["copied"] is False
    assert "lightMarks" not in client.get(f"/api/templates/{copy_id}").json()["document"]["crator"]["review"]


def test_test_window_reads_with_the_level_and_reports_it(client, tmp_path):
    import cv2

    from src.tools.make_light_mark_examples import SEED, render_scan

    image, design, placed = render_scan(SEED)
    folder = tmp_path / "scans"
    folder.mkdir()
    cv2.imwrite(str(folder / "sheet.png"), image)
    saved = client.post("/api/design/save", json={"design": design, "name": "Light marks"}, headers=ORIGIN)
    template_id = saved.json()["template"]["id"]
    # With Decide (the in-house default, ADR-040) the rules answer questions themselves: Light marks reads a
    # question with the flagging Second mark modes (and codes and the standard reading with Decide).
    client.post(f"/api/templates/{template_id}/calibrate", json={"secondMark": "strong"}, headers=ORIGIN)
    column = placed["thin-circle"]
    plain = client.post("/api/templates/test", json={"templateId": template_id, "paths": [str(folder / "sheet.png")]}, headers=ORIGIN).json()
    assert plain["lightMarks"] == "standard" and plain["sheets"][0]["values"][column] == ""
    tested = client.post(
        "/api/templates/test",
        json={"templateId": template_id, "paths": [str(folder / "sheet.png")], "calibration": {"dx": 0, "dy": 0, "lightMarks": "sensitive", "lowConfidenceMargin": 12}},
        headers=ORIGIN,
    ).json()
    assert tested["sheets"][0]["values"][column] == "B"  # read with the calibration ...
    assert any(item["col"] == column and item["code"] == "light_mark" for item in tested["sheets"][0]["issues"])
    # ... the template's saved values are reported (the built-in it was copied from stores 10 since 4 November 2026)
    assert tested["lightMarks"] == "standard" and tested["lowConfidenceMargin"] == 10.0

    # Saving the design again keeps the reading settings set while testing.
    client.post(f"/api/templates/{template_id}/calibrate", json={"lightMarks": "sensitive", "lowConfidenceMargin": 11}, headers=ORIGIN)
    saved_test = client.post("/api/templates/test", json={"templateId": template_id, "paths": [str(folder / "sheet.png")]}, headers=ORIGIN).json()
    assert saved_test["lightMarks"] == "sensitive" and saved_test["lowConfidenceMargin"] == 11.0
    again = client.post("/api/design/save", json={"design": design, "name": "Light marks", "templateId": template_id}, headers=ORIGIN)
    assert again.status_code == 200 and again.json()["template"]["id"] == template_id
    review = client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["review"]
    assert review == {"lowConfidenceMargin": 11.0, "lightMarks": "sensitive", "secondMark": "strong"}


def test_test_window_reports_defaults_for_odd_saved_values(client, tmp_path):
    """The posted (unsaved) document is not validated: odd reading values report the defaults, not a 500."""
    from tests.test_generic_api import _inputs

    document = client.get("/api/templates/olympiad-50").json()["document"]
    document["crator"]["review"] = {"lowConfidenceMargin": None, "lightMarks": ["sensitive"]}
    tested = client.post(
        "/api/templates/test",
        json={"templateId": "olympiad-50", "document": document, "inputDir": str(_inputs(tmp_path)), "count": 1,
              "calibration": {"dx": 0, "dy": 0, "lowConfidenceMargin": 9}},
        headers=ORIGIN,
    )
    assert tested.status_code == 200, tested.text
    assert tested.json()["lowConfidenceMargin"] == 10.0 and tested.json()["lightMarks"] == "standard"  # the default
    assert light_marks_level({"review": "sensitive"}) == light_marks_level("x") == "standard"


# ---------------------------------------------------------------- the examples on screen


def test_examples_on_screen_are_what_the_engine_reads():
    """Rebuilds the example table with the real engine; the screen imports examples.json."""
    from src.tools.make_light_mark_examples import EXAMPLES, SEED, build_table, check_order

    committed = json.loads((EXAMPLES_DIR / "examples.json").read_text(encoding="utf-8"))
    table, *_rest = build_table(SEED)
    assert table["levels"] == committed["levels"] == ["standard", "sensitive", "very-sensitive"]
    assert table["examples"] == committed["examples"]
    assert check_order(committed) == []
    for example_id, _label, _mark, _strength in EXAMPLES:
        assert (EXAMPLES_DIR / f"{example_id}.webp").stat().st_size > 200
    # The owner's case: a thin pen circle is read from Sensitive up, an empty bubble never.
    by_id = {example["id"]: example["read"] for example in committed["examples"]}
    assert by_id["thin-circle"] == {"standard": False, "sensitive": True, "very-sensitive": True}
    assert not any(by_id["empty"].values())
