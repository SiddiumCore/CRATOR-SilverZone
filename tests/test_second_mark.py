"""Single-answer second-mark rules, persisted settings, and truthful pictures."""

import copy
import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.engine import marks
from src.engine.settings import LIGHT_MARK_LEVELS, default_settings
from src.engine.sheet import Block, Bubble
from src.generic.assemble import assemble_values
from src.generic.calibrate import apply_calibration
from src.generic.fields import compile_template, normalize_crator, second_mark
from src.generic.runner import build_tuning_config
from tests.test_generic_api import ORIGIN, ROOT


def _question(options="ABCD", multi=False, mode="strong", level="standard", count=8):
    rows = [
        [Bubble(25 + col * 50, 25 + row * 50, f"Q{row + 1}", value) for col, value in enumerate(options)]
        for row in range(count)
    ]
    field = {
        "id": "q", "kind": "grid", "origin": [25, 25], "bubble": [30, 30], "rows": count,
        "cols": len(options), "axis": "rows", "values": list(options), "multi": multi,
    }
    meta = normalize_crator(
        {"name": "Second mark test", "fields": [field], "zones": [],
         "review": {"secondMark": mode, "lightMarks": level, "lowConfidenceMargin": 0}}, [300, 500],
    )
    settings = default_settings()
    settings.second_mark = {"MODE": mode, "SINGLE_LABELS": [] if multi else [r[0].label for r in rows]}
    settings.light_marks.update(enabled=level != "standard", **LIGHT_MARK_LEVELS.get(level, {}))
    template = SimpleNamespace(settings=settings, page_size=[300, 500], blocks=[Block("q", [25, 25], [30, 30], "", rows)])
    page = np.full((500, 300), 255, np.uint8)
    page[0, 0] = 0  # Contrast stretch leaves the deliberately chosen grey values alone.
    return template, page, meta


def _fill(page, template, option, grey, question=0):
    b = template.blocks[0].rows[question][option]
    page[b.y:b.y + 30, b.x:b.x + 30] = grey


@pytest.fixture
def square_boxes(monkeypatch):
    """Ratio arithmetic uses flat patches; crossing tests below use real rings."""
    monkeypatch.setattr(marks, "ring_inside", lambda *args: marks.RingInside(0, 0, 13, 13, 15, 15))
    monkeypatch.setattr(marks, "_crossing_strokes", lambda *args: False)


def _read(template, page, meta):
    stats = {}
    response, _ = marks.read_marks(template, page, stats)
    values, issues, _ = assemble_values(meta, response, stats)
    return values["Q1"], [i["code"] for i in issues if i["col"] == "Q1"], stats["Q1"]


# The in-house edition's default is "decide" (ADR-040): it is the value never stored.
@pytest.mark.parametrize("value", ("ignore", "strong", "always"))
def test_setting_storage_and_defaults(value):
    meta = {"name": "T", "fields": [], "zones": [], "review": {"secondMark": value}}
    compiled = compile_template({"pageDimensions": [300, 300], "crator": meta})
    assert compiled["crator"]["review"]["secondMark"] == value
    assert compile_template(compiled) == compiled
    cleared = apply_calibration(compiled, {"secondMark": "decide"})
    assert "secondMark" not in cleared["crator"]["review"]
    assert "secondMark" in compiled["crator"]["review"]


@pytest.mark.parametrize("value", (None, "", "decide", "bad", ["ignore"], 3, {"mode": "always"}))
def test_unknown_second_mark_is_not_stored(value):
    meta = {"name": "T", "fields": [], "zones": [], "review": {"secondMark": value}}
    assert second_mark(meta) == "decide"
    assert "secondMark" not in normalize_crator(meta, [300, 300])["review"]
    assert second_mark(None) == second_mark({"review": "ignore"}) == second_mark("bad") == "decide"


def test_config_uses_internal_joined_labels_and_excludes_multi(tmp_path):
    meta = normalize_crator({
        "name": "T", "review": {"secondMark": "always"}, "zones": [],
        "fields": [
            {"id": "id", "kind": "id", "origin": [10, 10], "bubble": [10, 10], "rows": 10, "cols": 2},
            {"id": "m", "kind": "matrix", "origin": [100, 10], "bubble": [10, 10], "rows": 2, "cols": 5},
        ],
    }, [300, 300])
    settings = build_tuning_config(tmp_path, {"crator": meta})
    assert settings.second_mark.MODE == "always"
    assert settings.second_mark.SINGLE_LABELS == ["id_1", "id_2"]
    assert build_tuning_config(tmp_path, {}).second_mark.MODE == "decide"


def test_ignore_erased_fill_removes_the_near_threshold_margin(square_boxes):
    t, page, meta = _question(mode="ignore")
    _fill(page, t, 1, 80)
    _fill(page, t, 2, 160)
    assert _read(t, page, meta) == ("B", [], (1, 87.5, False, False, False, False))
    meta["review"]["lowConfidenceMargin"] = 8
    assert _read(t, page, meta)[1] == []
    t.settings.second_mark.MODE = "strong"
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])


def test_ignore_single_mark_preserves_the_default_margin_and_flag(square_boxes):
    t, page, meta = _question(mode="ignore")
    _fill(page, t, 1, 80)
    _fill(page, t, 2, 200)  # Faint C is below the default's mark threshold.
    meta["review"]["lowConfidenceMargin"] = 40
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("B", ["low_conf"]) and ignored[2][4] is False


@pytest.mark.parametrize("level", ("sensitive", "very-sensitive"))
def test_ignore_single_light_mark_preserves_the_default_flag(level):
    t, page, meta = _question(mode="ignore", level=level)
    b = t.blocks[0].rows[0][2]
    page[b.y + 10:b.y + 15, b.x + 10:b.x + 15] = 200
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("C", ["light_mark"]) and ignored[2][4] is False


def test_ignore_two_fills_and_the_ratio_band(square_boxes):
    t, page, meta = _question(mode="ignore")
    _fill(page, t, 1, 80)
    _fill(page, t, 2, 80)
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])
    _fill(page, t, 2, 143)
    value, issues, stat = _read(t, page, meta)
    assert value == "B" and issues == ["low_conf"] and stat[4] is True
    assert meta["review"]["lowConfidenceMargin"] == 0


@pytest.mark.parametrize("grey,level,used_ink,used_light", ((135, "standard", True, False), (200, "very-sensitive", False, True)))
def test_ignore_compares_inside_ink_in_both_fallback_looks(grey, level, used_ink, used_light, square_boxes):
    t, page, meta = _question(mode="ignore", level=level)
    _fill(page, t, 0, 80, question=3)  # Sets the page threshold below these small marks.
    for option, count in ((1, 48), (2, 30)):
        b = t.blocks[0].rows[0][option]
        patch = page[b.y + 8:b.y + 20, b.x + 8:b.x + 12]
        patch.flat[:count] = grey
    value, issues, stat = _read(t, page, meta)
    assert value == "B" and "low_conf" in issues
    assert stat[2:] == (used_ink, used_light, True, False)


@pytest.mark.parametrize("score,expected", ((61, []), (62, ["low_conf"]), (66, ["low_conf"]), (67, ["multi"])))
def test_ignore_band_boundaries(square_boxes, score, expected):
    t, page, meta = _question(mode="ignore")
    _fill(page, t, 1, 155)
    _fill(page, t, 2, 255 - score)
    assert _read(t, page, meta)[1] == expected


def _dot(page, t, option, grey=40):
    b = t.blocks[0].rows[0][option]
    cv2.circle(page, (b.x + 15, b.y + 15), 2, grey, -1)


def test_always_rereads_a_dot_and_gives_only_multi():
    t, page, meta = _question(mode="always", level="very-sensitive")
    _fill(page, t, 1, 80)
    _dot(page, t, 2)
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])
    assert _read(t, page, meta)[2][3:] == (False, False, False)


def test_always_column_darkness_alone_can_find_a_second_mark():
    t, page, meta = _question(mode="always")
    _fill(page, t, 1, 80)
    _fill(page, t, 2, 200)
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])
    t.settings.second_mark.MODE = "strong"
    assert _read(t, page, meta)[:2] == ("B", [])


@pytest.mark.parametrize("level", ("sensitive", "very-sensitive"))
def test_always_column_light_ink_finds_a_faint_stroke_beside_a_fill(level):
    t, page, meta = _question(mode="always", level=level)
    _fill(page, t, 1, 80)
    bubble = t.blocks[0].rows[0][2]
    page[bubble.y + 10:bubble.y + 15, bubble.x + 10:bubble.x + 15] = 200
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])
    assert _read(t, page, meta)[2][3] is False


@pytest.mark.parametrize("level", ("sensitive", "very-sensitive"))
@pytest.mark.parametrize("grey", (40, 200))
def test_always_letter_free_mark_near_ring_keeps_standalone_sensitivity(level, grey):
    t, page, meta = _question(mode="always", level=level)
    for row in t.blocks[0].rows:
        for b in row:
            cv2.circle(page, (b.x + 15, b.y + 15), 10, 50, 1)
    b, c = t.blocks[0].rows[0][1:3]
    # This dot sits inside the real ring but overlaps the ring's dilated
    # print envelope. Printed-letter confirmation used to erase its signal.
    cv2.circle(page, (c.x + 21, c.y + 15), 2, grey, -1)
    alone = page.copy()
    t.settings.second_mark.MODE = "strong"
    assert _read(t, alone, meta)[:2] == ("C", ["light_mark"] if grey == 200 else [])
    cv2.circle(page, (b.x + 15, b.y + 15), 8, 40, -1)
    assert _read(t, page, meta)[:2] == ("B", [])
    t.settings.second_mark.MODE = "always"
    value, issues, stat = _read(t, page, meta)
    assert (value, issues) == ("BC", ["multi"])
    assert stat[3:] == (False, False, False)


def test_ignore_without_enough_references_keeps_the_default_marks(square_boxes):
    t, page, meta = _question(mode="ignore", count=2)
    _fill(page, t, 1, 80)
    _fill(page, t, 2, 160)
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])


def test_ignore_outside_ink_without_references_does_not_flag_a_single_fill():
    t, page, meta = _question(mode="ignore", count=2)
    _fill(page, t, 1, 80)
    b = t.blocks[0].rows[0][1]
    cv2.line(page, (b.x - 3, b.y + 15), (b.x + 33, b.y + 15), 20, 3)
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert _read(t, page, meta) == ignored


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_always_one_odd_clean_reference_does_not_hide_a_dot(level):
    t, page, meta = _question(mode="always", level=level)
    _fill(page, t, 1, 80)
    _dot(page, t, 2)
    b = t.blocks[0].rows[1][2]
    # Three pixels in the 16x16 centre: clean in every look, but enough
    # to inflate the old full-range allowance above the dot's contrast.
    page[b.y + 9, b.x + 9:b.x + 12] = 40
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
@pytest.mark.parametrize("spill", range(7))
@pytest.mark.parametrize("tail", (False, True))
def test_ignore_single_real_ring_overfill_matches_default(level, spill, tail):
    t, page, meta = _question(mode="ignore", level=level)
    for row in t.blocks[0].rows:
        for bubble in row:
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1)
    b = t.blocks[0].rows[0][1]
    cv2.circle(page, (b.x + 15, b.y + 15), 14 + spill, 40, -1)
    if tail:
        cv2.line(page, (b.x + 23, b.y + 23), (b.x + 36, b.y + 34), 40, 2, cv2.LINE_AA)
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("B", []) and ignored[2][4] is False


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_ignore_neighbouring_row_fills_are_not_cancellation_ink(level):
    t, page, meta = _question(mode="ignore", level=level)
    block = t.blocks[0]
    block.rows = [[type(b)(b.x, 25 + i * 30, b.label, b.value) for b in row]
                  for i, row in enumerate(block.rows)]
    for i, row in enumerate(block.rows):
        for b in row:
            cv2.circle(page, (b.x + 15, b.y + 15), 14, 50, 1)
        b = row[1 if i % 2 == 0 else 0]
        cv2.circle(page, (b.x + 15, b.y + 15), 12, 40, -1)
    stats = {}
    answers, _ = marks.read_marks(t, page, stats)
    assert answers == {row[0].label: ("B" if i % 2 == 0 else "A") for i, row in enumerate(block.rows)}
    assert not any(s[4] for s in stats.values())


@pytest.mark.parametrize("grey,level", ((40, "standard"), (200, "very-sensitive")))
def test_always_rejected_messy_row_is_unclear_even_at_zero_margin(grey, level):
    t, page, meta = _question(mode="always", level=level)
    _fill(page, t, 1, 80)
    # Two of the three remaining options: rejected by centre ink or Light marks.
    for option in (2, 3):
        b = t.blocks[0].rows[0][option]
        page[b.y + 10:b.y + 15, b.x + 10:b.x + 15] = grey
    assert _read(t, page, meta)[:2] == ("B", ["low_conf"])
    assert _read(t, page, meta)[2][4] is True


def test_always_two_option_question_uses_columns():
    t, page, meta = _question(options="TF", mode="always", level="very-sensitive")
    _fill(page, t, 0, 80)
    _dot(page, t, 1)
    assert _read(t, page, meta)[:2] == ("TF", ["multi"])
    _fill(page, t, 1, 80)
    assert _read(t, page, meta)[:2] == ("TF", ["multi"])


@pytest.mark.parametrize("count,expected", ((4, "B"), (5, "BC")))
def test_always_requires_four_other_clean_column_references(count, expected):
    t, page, meta = _question(mode="always", count=count)
    _fill(page, t, 1, 80)
    _dot(page, t, 2)
    diagnostics = {}
    answers, _ = marks.read_marks(t, page, {}, diagnostics)
    assert answers["Q1"] == expected
    assert diagnostics.get("fewer_than_four", 0) == (3 if count == 4 else 0)


@pytest.mark.parametrize("grey", (40, 200))
def test_always_excludes_column_references_marked_by_either_ink_look(grey):
    t, page, meta = _question(mode="always", level="very-sensitive")
    _fill(page, t, 1, 80)
    _dot(page, t, 2)
    for row in t.blocks[0].rows[1:5]:
        bubble = row[2]
        page[bubble.y + 10:bubble.y + 15, bubble.x + 10:bubble.x + 15] = grey
    # Only three other C windows are clean in every look, so Q1's C is skipped.
    assert _read(t, page, meta)[:2] == ("B", [])


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_always_never_reads_bold_printed_letters(level):
    t, page, _meta = _question(options="ABCDE", mode="always", level=level)
    for row_index, row in enumerate(t.blocks[0].rows):
        for index, bubble in enumerate(row):
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1)
            cv2.putText(page, bubble.value, (bubble.x + 8, bubble.y + 21), cv2.FONT_HERSHEY_SIMPLEX,
                        0.55, 35, 3 if index in (1, 3) else 1, cv2.LINE_AA)
        bubble = row[row_index % 5]
        cv2.circle(page, (bubble.x + 15, bubble.y + 15), 12, 25, -1)
    stats = {}
    answers, _ = marks.read_marks(t, page, stats)
    assert answers == {row[0].label: row[index % 5].value for index, row in enumerate(t.blocks[0].rows)}
    assert all(stat[0] == 1 and not stat[4] for stat in stats.values())


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_always_print_strength_and_scan_displacement_do_not_add_marks(level):
    t, page, _meta = _question(options="ABCDE", mode="always", level=level)
    for row_index, row in enumerate(t.blocks[0].rows):
        for index, bubble in enumerate(row):
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1)
            shift = row_index % 3 - 1
            grey = 35 if row_index == 0 else 90
            cv2.putText(page, bubble.value, (bubble.x + 8 + shift, bubble.y + 21), cv2.FONT_HERSHEY_SIMPLEX,
                        0.55, grey, 3 if index in (1, 3) else 1, cv2.LINE_AA)
        bubble = row[row_index % 5]
        cv2.circle(page, (bubble.x + 15, bubble.y + 15), 12, 25, -1)
    stats = {}
    answers, _ = marks.read_marks(t, page, stats)
    assert answers == {row[0].label: row[index % 5].value for index, row in enumerate(t.blocks[0].rows)}
    assert all(stat[0] == 1 and not stat[4] for stat in stats.values())


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
@pytest.mark.parametrize("kind", ("x", "scribble"))
def test_ignore_single_cancelled_fill_keeps_default_reading(level, kind):
    t, page, meta = _question(mode="ignore", level=level)
    for row in t.blocks[0].rows:
        for bubble in row:
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 10, 50, 1)
    for option, grey in ((1, 80), (2, 135)):
        bubble = t.blocks[0].rows[0][option]
        cv2.circle(page, (bubble.x + 15, bubble.y + 15), 8, grey, -1)
    b = t.blocks[0].rows[0][1]
    if kind == "x":
        for slope in (-1, 1):
            cv2.line(page, (b.x + 3, b.y + 15 - slope * 12), (b.x + 27, b.y + 15 + slope * 12), 20, 3)
    else:
        points = np.array([(b.x + x, b.y + y) for x, y in ((3, 4), (26, 8), (4, 14), (27, 20), (3, 25))])
        cv2.polylines(page, [points], False, 20, 3)
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("B", [])


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_ignore_crossing_protection_preserves_two_default_candidates(level):
    t, page, meta = _question(mode="ignore", level=level)
    for row in t.blocks[0].rows:
        for b in row:
            cv2.circle(page, (b.x + 15, b.y + 15), 14, 50, 1)
    b, c = t.blocks[0].rows[0][1:3]
    cv2.circle(page, (b.x + 15, b.y + 15), 12, 80, -1)
    cv2.circle(page, (c.x + 15, c.y + 15), 10, 105, -1)
    assert _read(t, page, meta)[:2] == ("BC", ["multi"])
    # Four visible arms beyond the fill, without changing the interior's
    # darkness: the two-solid-fill veto already protects this row.
    for sx in (-1, 1):
        for sy in (-1, 1):
            cv2.line(page, (round(b.x + 15 + sx * 14 * .85), round(b.y + 15 + sy * 14 * .85)),
                     (round(b.x + 15 + sx * 14 * 1.2), round(b.y + 15 + sy * 14 * 1.2)), 20, 3)
    diagnostics = {"ignore_ratios": []}
    values, _ = marks.read_marks(t, page, {}, diagnostics)
    assert values["Q1"] == "BC"
    assert next(r for r in diagnostics["ignore_ratios"] if r[0] == "Q1")[2] is True
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert _read(t, page, meta)[0] == "BC"
    assert ignored[:2] == ("BC", ["multi"])


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_ignore_single_horizontal_cancellation_keeps_default_reading(level):
    t, page, meta = _question(mode="ignore", level=level)
    for row in t.blocks[0].rows:
        for bubble in row:
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1)
    for option, grey in ((1, 80), (2, 175)):
        bubble = t.blocks[0].rows[0][option]
        cv2.circle(page, (bubble.x + 15, bubble.y + 15), 12, grey, -1)
    bubble = t.blocks[0].rows[0][1]
    points = np.array([(bubble.x + x, bubble.y + y) for x, y in ((-3, 6), (33, 10), (-3, 15), (33, 20), (-3, 24))])
    cv2.polylines(page, [points], False, 20, 3)
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("B", [])


@pytest.mark.parametrize("mode", ("ignore", "strong", "always"))
@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_several_marks_allowed_and_single_option_are_unchanged(mode, level):
    for options, multi in (("ABCD", True), ("A", False)):
        t, page, meta = _question(options=options, multi=multi, mode=mode, level=level)
        _fill(page, t, 0, 80)
        if len(options) > 1:
            _dot(page, t, 2)
        actual = _read(t, page, meta)
        t.settings.second_mark.MODE = "strong"
        assert _read(t, page, meta) == actual


@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_ignore_single_crossed_fill_without_a_ring_keeps_default_reading(level):
    t, page, meta = _question(mode="ignore", level=level)
    t.blocks[0].bubble_size = [40, 24]
    meta["fields"][0]["bubble"] = [40, 24]
    for option, grey in ((1, 80), (2, 175)):
        bubble = t.blocks[0].rows[0][option]
        cv2.circle(page, (bubble.x + 20, bubble.y + 12), 10, grey, -1)
    bubble = t.blocks[0].rows[0][1]
    cv2.line(page, (bubble.x + 2, bubble.y + 12), (bubble.x + 38, bubble.y + 12), 20, 3)
    ignored = _read(t, page, meta)
    t.settings.second_mark.MODE = "strong"
    assert ignored == _read(t, page, meta)
    assert ignored[:2] == ("B", [])


def test_older_stats_and_unsure_never_add_low_conf_to_multi():
    _t, _page, meta = _question()
    response = {"Q1": "BC"}
    old = {"Q1": (2, 30, False, False)}
    unsure = {"Q1": (2, 30, False, False, True)}
    assert assemble_values(meta, response, old) == assemble_values(meta, response, unsure)
    joined = copy.deepcopy(meta)
    joined["fields"][0].update(kind="id", join={"column": "ID"})
    stats = {"q_1": (1, 30, False, False, True)}
    _values, issues, _ = assemble_values(joined, {"q_1": "B"}, stats)
    assert [i["code"] for i in issues] == ["low_conf"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as c:
        yield c


def test_calibration_api_validates_before_copy_and_preserves_the_other_key(client):
    before = client.get("/api/templates").json()["templates"]
    builtin = next(t for t in before if t["id"] == "olympiad-50")
    assert builtin["lightMarks"] == "standard" and builtin["secondMark"] == "decide"
    rejected = client.post("/api/templates/olympiad-50/calibrate", json={"secondMark": "sometimes"}, headers=ORIGIN)
    assert rejected.status_code == 400 and "ignore, strong or always" in rejected.text
    assert len(client.get("/api/templates").json()["templates"]) == len(before)
    saved = client.post("/api/templates/olympiad-50/calibrate",
                        json={"lightMarks": "sensitive", "secondMark": "always"}, headers=ORIGIN).json()
    assert saved["copied"] is True and saved["template"]["secondMark"] == "always"
    target = saved["template"]["id"]
    for mode in ("ignore", "strong", "decide"):
        saved = client.post(f"/api/templates/{target}/calibrate", json={"secondMark": mode}, headers=ORIGIN).json()
        assert saved["template"]["secondMark"] == mode and saved["template"]["lightMarks"] == "sensitive"
    review = client.get(f"/api/templates/{target}").json()["document"]["crator"]["review"]
    assert "secondMark" not in review and review["lightMarks"] == "sensitive"


def test_test_endpoint_uses_unsaved_second_mark_and_reports_the_saved_setting(client, tmp_path):
    from src.tools.make_second_mark_examples import render_scan

    image, design, placed = render_scan()
    sheet = tmp_path / "sheet.png"
    cv2.imwrite(str(sheet), image)
    saved = client.post("/api/design/save", json={"design": design, "name": "Second mark"}, headers=ORIGIN).json()
    template_id = saved["template"]["id"]
    tested = client.post("/api/templates/test", json={
        "templateId": template_id, "paths": [str(sheet)], "calibration": {"secondMark": "always"},
    }, headers=ORIGIN)
    assert tested.status_code == 200, tested.text
    result = tested.json()
    assert result["secondMark"] == "decide"
    assert result["sheets"][0]["values"][placed["dot"]] == "BC"
    assert [i["code"] for i in result["sheets"][0]["issues"] if i["col"] == placed["dot"]] == ["multi"]
    client.post(f"/api/templates/{template_id}/calibrate", json={"secondMark": "always"}, headers=ORIGIN)
    tested = client.post("/api/templates/test", json={"templateId": template_id, "paths": [str(sheet)]}, headers=ORIGIN).json()
    assert tested["secondMark"] == "always" and tested["sheets"][0]["values"][placed["dot"]] == "BC"
    assert all(len(stat) == 3 for stat in tested["sheets"][0]["stats"].values())


def test_second_mark_pictures_match_the_real_engine():
    from src.tools.make_second_mark_examples import OUT_DIR, build_table, check_order

    committed = json.loads((OUT_DIR / "examples.json").read_text(encoding="utf-8"))
    table, *_ = build_table()
    assert table == committed
    assert check_order(table) == []
    assert all(outcome in (("one", "both") if mode == "decide" else ("one", "flagged"))
               for example in table["examples"] for mode, levels in example["outcomes"].items() for outcome in levels.values())
    by_id = {example["id"]: example for example in table["examples"]}
    # Decide (ADR-040, ADR-072): fills alike count both, also one 0.85 as filled (from 0.67); a crossed-out fill beside a
    # clean one does not (owner, 22 December 2026; until then "both"), nor does a tick's tail in the next bubble; a half
    # fill, a light pencil fill or a dot beside a fill is left out, and since 8 November 2026 (ADR-048) the pictures' tick
    # too: of two letters, a mark under 60% as dark as the other is left out, and this tick is drawn small and thin.
    decide = {"two-fills": "both", "lighter-fill": "both", "crossed-fill": "one", "tick-tail": "one", "half-fill": "one",
              "light-pencil": "one", "tick": "one", "dot": "one"}
    assert set(by_id) == set(decide)
    for level in table["levels"]:
        for example_id, outcome in decide.items():
            assert by_id[example_id]["outcomes"]["decide"][level] == outcome
        for mode in ("ignore", "strong", "always"):
            for example_id in ("two-fills", "lighter-fill", "crossed-fill", "tick-tail"):
                assert by_id[example_id]["outcomes"][mode][level] == "flagged"
        assert by_id["half-fill"]["outcomes"]["ignore"][level] == "one"
        assert by_id["half-fill"]["outcomes"]["strong"][level] == "flagged"
        for example_id in ("light-pencil", "tick", "dot"):
            assert by_id[example_id]["outcomes"]["ignore"][level] == "one"
            assert by_id[example_id]["outcomes"]["strong"][level] == "one"
            assert by_id[example_id]["outcomes"]["always"][level] == "flagged"
    for example in table["examples"]:
        swatch = cv2.imread(str(OUT_DIR / (example["id"] + ".webp")))
        assert swatch.shape[:2] == (68, 136)
