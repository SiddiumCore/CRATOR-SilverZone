"""Boxed ICR review rule, expected value formats and comb segmentation fixes.

- compose_result / date_problem: which characters are unsure, the review
  reasons (``why``) and the Expected value check (src/generic/icr.py);
- assemble: the reasons become review issues; "Flag unclear handwriting" off
  silences unsure readings but not a format the author asked for;
- the template model stores ``format`` only when set;
- regression on synthetic EBSR-like combs (pink print, boxes 4 px apart, a
  date in 2-2-4 groups with printed dashes): every box border is located and
  the digits are read (before the fix the date comb's borders were found on
  fewer than half of the sheets and its boxes were cut in the wrong places).
"""

from __future__ import annotations

import datetime
import importlib.util
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.generic import icr  # noqa: E402
from src.generic.assemble import assemble_values  # noqa: E402
from src.generic.fields import TemplateModelError, normalize_zone  # noqa: E402

TODAY = datetime.date(2026, 10, 5)


def _probs(rows):
    """[(digit, p, second, p2)] -> softmax-like rows (the rest spread evenly)."""
    out = np.zeros((len(rows), 10), np.float32)
    for i, row in enumerate(rows):
        digit, p = row[0], row[1]
        second, p2 = (row[2], row[3]) if len(row) > 2 else ((digit + 1) % 10, 0.0)
        out[i, :] = (1.0 - p - p2) / 8.0
        out[i, digit] = p
        out[i, second] = p2 if p2 else out[i, second]
    return out


def _codes(result):
    return [code for code, _ in result["why"]]


# ---------------------------------------------------------------------------
# per-character rule
# ---------------------------------------------------------------------------


def test_confident_value_has_no_reasons():
    res = icr.compose_result(_probs([(9, 0.96), (8, 0.95), (7, 0.97)]), [True] * 3, "digits")
    assert res["v"] == "987" and res["why"] == [] and res["low"] is False and res["conf"] == pytest.approx(0.95, abs=1e-4)


def test_unsure_digit_names_the_box_and_the_second_reading():
    res = icr.compose_result(_probs([(9, 0.96), (7, 0.70, 1, 0.25), (3, 0.97)]), [True] * 3, "digits")
    assert res["low"] is True
    assert res["why"] == [["icr_low", "box 2 is 7 or 1"]]


def test_several_unsure_boxes_are_listed_by_box_number():
    # boxes are the printed boxes: a blank first box shifts nothing
    res = icr.compose_result(_probs([(4, 0.6, 9, 0.38), (2, 0.97), (5, 0.62)]), [False, True, True, True], "digits")
    assert res["v"] == "425"
    assert res["why"] == [["icr_low", "box 2 is 4 or 9; box 4 unsure"]]  # box 4: no second reading is likely enough to name


def test_thresholds():
    # Without an expected value every digit needs 0.90 (a box may hold anything: "IV", "3rd"); with
    # "Every box filled" the two-model ensemble may accept from DIGIT_CONFIDENCE (measured on real
    # mobile numbers: no wrong value let through); a date keeps 0.90 except a 1.
    assert icr.DIGIT_CONFIDENCE < icr.LOW_CONFIDENCE
    for digit in "0123456789":
        assert icr.char_threshold(digit, "digits") == icr.LOW_CONFIDENCE
        assert icr.char_threshold(digit, "digits", "full") == icr.DIGIT_CONFIDENCE
    one = icr.char_threshold("1", "digits", "date-dmy")
    assert one == icr.DATE_DIGIT_THRESHOLDS["1"] < icr.LOW_CONFIDENCE
    assert icr.char_threshold("7", "digits", "date-dmy") == icr.LOW_CONFIDENCE
    for digit, threshold, fmt in ((1, one, "date-dmy"), (7, icr.LOW_CONFIDENCE, "date-dmy"), (1, icr.LOW_CONFIDENCE, None),
                                  (4, icr.DIGIT_CONFIDENCE, "full")):
        above = icr.compose_result(_probs([(digit, threshold + 0.01)]), [True], "digits", fmt)
        below = icr.compose_result(_probs([(digit, threshold - 0.01)]), [True], "digits", fmt)
        assert "icr_low" not in _codes(above) and "icr_low" in _codes(below), (digit, fmt)  # (one box is no date: icr_date too)


def test_boxes_the_two_digit_models_read_differently_are_unsure():
    probs = _probs([(4, 0.97), (9, 0.97), (1, 0.97)])
    agreed = icr.compose_result(probs, [True, True, True], "digits", "full", disagree=[False, False, False])
    assert agreed["v"] == "491" and agreed["why"] == []
    split = icr.compose_result(probs, [True, True, True], "digits", "full", disagree=[False, True, False])
    assert _codes(split) == ["icr_low"] and "box 2" in split["why"][0][1]


def test_the_reader_reads_digits_with_both_models():
    reader = icr.BoxedIcr.load()
    glyphs = [np.zeros((28, 28), np.uint8), np.full((28, 28), 255, np.uint8)]
    probs, disagree = reader.classify_votes(glyphs, "digits")
    assert probs.shape == (2, 10) and len(disagree) == 2 and np.allclose(probs.sum(axis=1), 1.0, atol=1e-4)
    single = [reader._forward(model, np.stack(glyphs).astype(np.float32)[:, None] / 255.0, 2) for model in icr.DIGIT_ENSEMBLE]
    assert np.allclose(probs, np.mean(single, axis=0), atol=1e-5)
    assert disagree == [bool(a != b) for a, b in zip(single[0].argmax(1), single[1].argmax(1))]
    letters, none = reader.classify_votes(glyphs, "letters")
    assert letters.shape == (2, 26) and none == [False, False]


def test_letters_keep_the_general_threshold():
    probs = np.full((1, 26), 0.004, np.float32)
    probs[0, 0] = 0.89  # "A"
    assert _codes(icr.compose_result(probs, [True], "letters")) == ["icr_low"]
    probs[0, 0] = 0.91
    assert icr.compose_result(probs, [True], "letters")["why"] == []
    assert icr.char_threshold("1", "alnum") == icr.LOW_CONFIDENCE


def test_a_hesitant_one_is_accepted_only_in_a_date():
    rows = [(1, 0.96), (2, 0.96), (1, 0.70, 7, 0.28), (1, 0.96), (2, 0.96), (0, 0.96), (2, 0.96), (5, 0.96)]
    assert icr.compose_result(_probs(rows), [True] * 8, "digits")["why"] == [["icr_low", "box 3 is 1 or 7"]]
    assert icr.compose_result(_probs(rows), [True] * 8, "digits", "date-dmy")["why"] == []
    rows[2] = (7, 0.70, 1, 0.28)  # a hesitant 7 is still unsure in a date
    assert _codes(icr.compose_result(_probs(rows), [True] * 8, "digits", "date-dmy")) == ["icr_low", "icr_date"]  # 12172025


# ---------------------------------------------------------------------------
# blank boxes and expected value formats
# ---------------------------------------------------------------------------


def test_internal_blank_is_incomplete_with_its_box():
    res = icr.compose_result(_probs([(1, 0.96), (2, 0.96), (3, 0.96)]), [True, False, True, True, False], "digits")
    assert res["v"] == "1?23" and res["low"] is True
    assert res["why"] == [["incomplete", "box 2 empty"]]


def test_full_format_counts_filled_boxes():
    nine = [(d, 0.96) for d in (9, 8, 7, 6, 5, 4, 3, 2, 1)]
    res = icr.compose_result(_probs(nine), [True] * 9 + [False], "digits", "full")
    assert res["v"] == "987654321" and res["low"] is False
    assert res["why"] == [["incomplete", "9 of 10 boxes filled"]]
    assert icr.compose_result(_probs(nine + [(0, 0.96)]), [True] * 10, "digits", "full")["why"] == []
    # without the format a short number is not a problem
    assert icr.compose_result(_probs(nine), [True] * 9 + [False], "digits")["why"] == []


@pytest.mark.parametrize(
    "text, fmt, problem",
    [
        ("12112025", "date-dmy", ""),
        ("29022024", "date-dmy", ""),
        ("12172025", "date-dmy", "month 17"),
        ("00112025", "date-dmy", "day 00"),
        ("31042025", "date-dmy", "day 31 in April"),
        ("29022023", "date-dmy", "29 February 2023 is not in a leap year"),
        ("12112075", "date-dmy", "year 2075 is in the future"),
        ("12112027", "date-dmy", ""),  # next year is still plausible
        ("12111899", "date-dmy", "year 1899 is before 1900"),
        ("11122025", "date-mdy", ""),
        ("13122025", "date-mdy", "month 13"),
        ("20251112", "date-ymd", ""),
        ("20251312", "date-ymd", "month 13"),
        ("311225", "date-dmy", ""),
        ("290223", "date-dmy", "29 February '23 is not in a leap year"),
        ("12?12025", "date-dmy", "not a date"),
    ],
)
def test_date_problem(text, fmt, problem):
    assert icr.date_problem(text, fmt, TODAY) == problem


def test_date_zone_keeps_every_box_and_names_empty_ones():
    rows = [(2, 0.96), (1, 0.96), (1, 0.96), (2, 0.96), (0, 0.96), (2, 0.96), (5, 0.96)]
    res = icr.compose_result(_probs(rows), [False, True, True, True, True, True, True, True], "digits", "date-dmy")
    assert res["v"] == "?2112025"  # a leading blank box is part of a date
    assert res["why"] == [["icr_date", "box 1 empty"]]


def test_invalid_date_is_its_own_reason():
    rows = [(1, 0.96), (2, 0.96), (1, 0.96), (7, 0.96), (2, 0.96), (0, 0.96), (2, 0.96), (5, 0.96)]
    res = icr.compose_result(_probs(rows), [True] * 8, "digits", "date-dmy")
    assert res["v"] == "12172025" and res["low"] is False
    assert res["why"] == [["icr_date", "month 17"]]


def test_read_crop_ignores_a_date_format_it_cannot_apply():
    reader = icr.BoxedIcr.load()
    img = np.full((60, 300), 235, np.uint8)  # an empty comb of 5 boxes
    for k in range(6):
        cv2.line(img, (20 + k * 52, 10), (20 + k * 52, 50), 40, 2)
    cv2.line(img, (20, 10), (280, 10), 40, 2)
    cv2.line(img, (20, 50), (280, 50), 40, 2)
    res = reader.read_crop(img, 5, (20, 10, 280, 50), "digits", "date-dmy")  # 5 boxes cannot hold a date
    assert res["blank"] is True and res["why"] == []


# ---------------------------------------------------------------------------
# assemble + template model
# ---------------------------------------------------------------------------


def _meta(**zone):
    base = {"id": "z1", "kind": "icr", "name": "Date", "rect": [0, 0, 10, 10], "boxes": 8, "charset": "digits", "required": False}
    base.update(zone)
    return {"fields": [], "zones": [base], "groups": []}


def _issues(meta, result):
    _, issues, _ = assemble_values(meta, {}, {}, {"z1": result})
    return [(item["code"], item["msg"]) for item in issues]


def test_assemble_turns_reasons_into_precise_issues():
    result = {"v": "12172025", "low": True, "why": [["icr_low", "box 4 is 7 or 1"], ["icr_date", "month 17"]]}
    assert _issues(_meta(format="date-dmy"), result) == [
        ("icr_low", "Handwriting unclear: box 4 is 7 or 1"),
        ("icr_date", "Not a valid date: month 17"),
    ]


def test_flag_unclear_off_silences_unsure_readings_but_not_the_format():
    result = {"v": "12172025", "low": True, "why": [["icr_low", "box 4 is 7 or 1"], ["icr_date", "month 17"]]}
    assert _issues(_meta(format="date-dmy", flagUnclear=False), result) == [("icr_date", "Not a valid date: month 17")]
    blank_inside = {"v": "1?23", "low": True, "why": [["incomplete", "box 2 empty"]]}
    assert _issues(_meta(flagUnclear=False), blank_inside) == []  # as before: no format, nothing flagged
    assert _issues(_meta(), blank_inside) == [("incomplete", "Incomplete: box 2 empty")]


def test_required_blank_and_results_without_reasons():
    empty = {"v": "", "low": False, "blank": True, "why": []}
    assert _issues(_meta(required=True), empty) == [("blank", "Required but blank")]
    assert _issues(_meta(), empty) == []
    assert _issues(_meta(), {"v": "12", "low": True}) == [("icr_low", "Handwriting unclear")]  # a result from an older reader
    assert _issues(_meta(), {"v": "12", "low": False}) == []


def test_a_date_format_that_cannot_apply_is_not_treated_as_checked():
    """7 boxes cannot hold a date: the zone reads as any value, so "Flag unclear" off silences it as before."""
    blank_inside = {"v": "1?23", "low": True, "why": [["incomplete", "box 2 empty"]]}
    assert _issues(_meta(boxes=7, format="date-dmy", flagUnclear=False), blank_inside) == []
    assert _issues(_meta(charset="letters", format="date-dmy", flagUnclear=False), blank_inside) == []
    assert _issues(_meta(boxes=6, format="date-dmy", flagUnclear=False), {"v": "1?1225", "low": True, "why": [["icr_date", "box 2 empty"]]}) == [
        ("icr_date", "Not a valid date: box 2 empty")
    ]


def test_template_model_stores_the_format_only_when_set():
    base = {"id": "z1", "kind": "icr", "name": "Mobile", "rect": [0, 0, 100, 20], "boxes": 10}
    assert "format" not in normalize_zone(base)
    for empty in ("", "any", None):
        assert "format" not in normalize_zone(dict(base, format=empty))
    for fmt in ("full", "date-dmy", "date-mdy", "date-ymd"):
        assert normalize_zone(dict(base, format=fmt))["format"] == fmt  # kept even when the boxes do not fit a date yet
    with pytest.raises(TemplateModelError):
        normalize_zone(dict(base, format="dd/mm/yyyy"))
    code = normalize_zone({"id": "z2", "kind": "barcode", "name": "code", "rect": [0, 0, 100, 20], "format": "full"})
    assert "format" not in code


# ---------------------------------------------------------------------------
# segmentation on EBSR-like combs (tools/bench_icr.py renders them)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def bench():
    spec = importlib.util.spec_from_file_location("bench_icr", REPO / "tools" / "bench_icr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Measured with seeds 31-33: date borders located on 34-38 of 40 sheets (before the fix 13-20), mobile 39-40 (before 24-27).
@pytest.mark.parametrize("comb, min_located, min_accuracy", [("date", 0.8, 0.96), ("mobile", 0.9, 0.96)])
def test_ebsr_like_combs_are_segmented(bench, comb, min_located, min_accuracy):
    glyphs = bench.Glyphs("fixture")
    reader = icr.BoxedIcr.load()
    rng = np.random.default_rng(31)
    located = chars = chars_ok = 0
    sheets = 40
    for _ in range(sheets):
        layout = bench.layouts(rng)[comb]
        writer = bench.random_writer(rng, glyphs)
        value = bench.random_value(comb, rng)
        gray, p2o, rect = bench.render_comb(value, layout, rng, glyphs, writer)
        crop, nominal = icr.crop_comb(gray, p2o, rect, layout["boxes"])
        located += icr.segment_comb(crop, layout["boxes"], nominal).found == layout["boxes"]
        got = reader.read_zone(gray, p2o, {"rect": rect, "boxes": layout["boxes"], "charset": "digits"}, [2000, 2000])["v"]
        chars += len(value)
        chars_ok += sum(1 for k, ch in enumerate(value) if k < len(got) and got[k] == ch)
    assert located / sheets >= min_located, located
    assert chars_ok / chars >= min_accuracy, (chars_ok, chars)


def _double_border_strip(stem: bool):
    """Two boxes 4 px apart (pink borders); optionally a pen stroke beside the shared border running above the box."""
    img = np.full((70, 120), 250, np.uint8)
    for x0 in (10, 57):  # boxes 43 px wide, 4 px apart
        cv2.rectangle(img, (x0, 15), (x0 + 43, 55), 150, 2)
    if stem:
        cv2.line(img, (62, 4), (62, 45), 60, 2)  # starts above the box: a stroke, not a border
    return cv2.GaussianBlur(img, (0, 0), 0.6)


def test_a_stroke_beside_a_border_is_not_taken_for_a_border():
    layout = icr.segment_comb(_double_border_strip(False), 2, (10, 15, 100, 55))
    assert layout.found == 2 and 59 <= layout.cells[1][0] <= 63
    # The stroke starts above the box: it is not split off as the second box's
    # left border (that would start the box at ~66 and erase the stroke).
    layout = icr.segment_comb(_double_border_strip(True), 2, (10, 15, 100, 55))
    assert layout.cells[1][0] <= 62, layout.cells


def test_thin_one_against_the_border_is_not_taken_for_the_neighbours_stroke():
    """A 1 touching its box's right border, the neighbour's digit just beyond a paper gap: the 1 stays."""
    img = np.full((70, 130), 250, np.uint8)
    for x0 in (10, 62):
        cv2.rectangle(img, (x0, 15), (x0 + 46, 57), 150, 2)
    cv2.line(img, (40, 50), (53, 22), 40, 2)  # a slanted 1 reaching the right border at its top
    cv2.circle(img, (82, 36), 11, 40, 2)  # the neighbour's 0, starting right after the gap
    img = cv2.GaussianBlur(img, (0, 0), 0.5)
    glyphs, _, layout = icr.extract_glyphs(img, 2, (10, 15, 108, 57))
    assert layout.found == 2
    assert glyphs[0] is not None and glyphs[1] is not None
