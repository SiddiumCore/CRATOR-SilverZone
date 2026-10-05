"""ICR zones set to "Same on every sheet" (src/generic/runstore.py apply_same_values)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generic.assemble import issue, sheet_status  # noqa: E402
from src.generic.runstore import apply_same_values  # noqa: E402

DATE = "Exam date"


def _sheet(value: str, unsure: bool = False, **extra):
    issues = [issue(DATE, "icr_low", "box 7 is 2 or 7")] if unsure else []
    return {"values": {DATE: value, "Roll": "1"}, "issues": issues, "status": "review" if issues else "ok",
            "edited": [], "verified": False, **extra}


def _codes(sheet):
    return [item["code"] for item in sheet["issues"] if item.get("col") == DATE]


def test_the_common_value_clears_unsure_readings_and_a_different_value_is_flagged():
    sheets = [_sheet("13112025") for _ in range(6)] + [_sheet("13112025", unsure=True), _sheet("13112023"), _sheet("13112024", unsure=True)]
    found = apply_same_values(sheets, [DATE])
    assert found == {DATE: {"value": "13112025", "count": 7, "of": 9}}
    assert _codes(sheets[6]) == []  # read the common value: no longer unclear
    assert _codes(sheets[7]) == ["icr_differs"] and "13112023; most sheets have 13112025" in sheets[7]["issues"][0]["msg"]
    assert _codes(sheets[8]) == ["icr_low", "icr_differs"]  # unsure and different: both reasons
    for sheet in sheets:
        sheet["status"] = sheet_status(sheet["issues"])
    assert [sheet["status"] for sheet in sheets] == ["ok"] * 7 + ["review", "review"]


def test_reviewed_error_blank_and_incomplete_values_are_left_alone():
    sheets = [_sheet("13112025") for _ in range(5)]
    edited = _sheet("01012025", edited=[DATE])
    verified = _sheet("01012025", verified=True)
    error = _sheet("01012025", status="error")
    blank = _sheet("")
    incomplete = _sheet("1311?025")
    sheets += [edited, verified, error, blank, incomplete]
    apply_same_values(sheets, [DATE])
    for sheet in (edited, verified, error, blank, incomplete):
        assert "icr_differs" not in _codes(sheet)


def test_without_a_clear_common_value_nothing_changes():
    sheets = [_sheet("13112025", unsure=True), _sheet("14112025"), _sheet("15112025"), _sheet("16112025")]
    assert apply_same_values(sheets, [DATE]) == {}
    assert _codes(sheets[0]) == ["icr_low"] and all(_codes(sheet) == [] for sheet in sheets[1:])
    # A batch split evenly between two dates has no common value (a strict majority is needed).
    split = [_sheet("13112025") for _ in range(3)] + [_sheet("14112025") for _ in range(3)]
    assert apply_same_values(split, [DATE]) == {} and all(_codes(sheet) == [] for sheet in split)
    # A common value on fewer than SAME_MIN_SHEETS sheets is no basis either.
    two = [_sheet("13112025"), _sheet("13112025", unsure=True)]
    assert apply_same_values(two, [DATE]) == {} and _codes(two[1]) == ["icr_low"]
