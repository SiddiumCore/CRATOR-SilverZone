"""An empty printed box in a handwriting zone drawn taller than it (owner, 1 November 2026).

The owner drew the e-mail zone below its printed box, to take in the tails of g and y. The box's
sides then no longer ran 85 % of the zone's height, counted as ink, and every blank box was read as
"ink, no text": flagged unclear (1,673 of 1,804 blank e-mail boxes on MBDL001). Such a box is now
blank when the reader reads nothing and the box holds no more than dust; any writing keeps the flag.
"""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from src.generic import handwriting_local as hl
from src.generic.handwriting_local import LocalTextReader, box_interior_ink, empty_box


def _zone(height: int = 65, width: int = 481, box=(3, 6, 470, 41)) -> np.ndarray:
    """A zone taller than its printed box: the box at the top, paper below it."""
    image = np.full((height, width), 238, np.uint8)
    x0, y0, x1, y1 = box
    cv2.rectangle(image, (x0, y0), (x1, y1), 85, 2)
    return image


def _reader(text: str = "") -> LocalTextReader:
    reader = LocalTextReader.__new__(LocalTextReader)
    reader.recognise_lines = lambda lines, charsets: [(text, [0.5] * len(text)) for _ in lines]
    return reader


def test_the_sides_of_a_shorter_box_used_to_read_as_ink():
    crop = _zone()
    lines, inked = hl.clean_crop(crop)
    assert inked, "the box's sides count as ink when the zone is taller than the box"
    assert box_interior_ink(crop) == {"total": 0, "largest": 0}


def test_an_empty_box_in_a_taller_zone_is_blank_not_unclear():
    crop = _zone()
    for x, y in ((60, 20), (200, 30), (400, 15)):  # dust inside the box
        cv2.rectangle(crop, (x, y), (x + 1, y + 1), 150, -1)
    cv2.ellipse(crop, (300, 0), (8, 3), 0, 0, 180, 60, 2)  # the tail of a g from the line above, above the box
    cv2.line(crop, (120, 52), (180, 52), 120, 1)  # a mark below the box
    result = _reader().read([crop], ["text"])[0]
    assert result == {"text": "", "conf": 1.0, "low": False, "blank": True, "crossed": False}


def test_a_tail_reaching_into_the_box_keeps_the_flag():
    """Ink inside the box is never ignored, whatever line it came from: a person (or AI) checks it."""
    crop = _zone()
    cv2.ellipse(crop, (300, 6), (8, 10), 0, 0, 180, 60, 2)  # 10 px down into the box
    assert box_interior_ink(crop)["largest"] > hl.EMPTY_BOX_SPECK
    assert _reader().read([crop], ["text"])[0]["low"] is True


def test_writing_inside_the_box_keeps_the_flag_even_when_nothing_is_read():
    crop = _zone()
    cv2.putText(crop, "Zain", (20, 34), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 200, 1, cv2.LINE_AA)  # faint pencil
    assert box_interior_ink(crop)["total"] > hl.EMPTY_BOX_INK
    result = _reader().read([crop], ["text"])[0]
    assert result["low"] is True and result["blank"] is False


def test_a_single_short_stroke_keeps_the_flag():
    crop = _zone()
    cv2.line(crop, (240, 16), (241, 30), 120, 1)  # a "1", 15 px tall
    inner = box_interior_ink(crop)
    assert inner["largest"] > hl.EMPTY_BOX_SPECK
    assert _reader().read([crop], ["digits"])[0]["low"] is True


def test_anything_the_reader_reads_is_kept_as_before():
    crop = _zone()
    result = _reader("i").read([crop], ["text"])[0]
    assert result["text"] == "i" and result["low"] is True


def test_handwritten_bars_are_not_a_printed_box():
    """A written "III" with bars: its bars are not the box's lines, its strokes not the box's sides."""
    crop = np.full((52, 79), 238, np.uint8)
    for y in (14, 38):
        cv2.line(crop, (18, y), (58, y), 40, 3)
    for x in (22, 38, 54):
        cv2.line(crop, (x, 14), (x, 38), 40, 3)
    assert box_interior_ink(crop) is None
    assert _reader().read([crop], ["text"])[0]["low"] is True


def test_a_written_iii_inside_a_printed_box_is_not_empty():
    crop = np.full((60, 79), 238, np.uint8)
    cv2.rectangle(crop, (2, 4), (76, 46), 120, 1)
    for y in (14, 38):
        cv2.line(crop, (18, y), (58, y), 40, 3)
    for x in (22, 38, 54):
        cv2.line(crop, (x, 14), (x, 38), 40, 3)
    inner = box_interior_ink(crop)
    assert inner is not None and inner["total"] > hl.EMPTY_BOX_INK
    assert not empty_box(crop)


def test_a_zone_that_is_the_box_reads_as_before():
    crop = _zone(height=40, box=(3, 1, 470, 38))  # the box fills the zone: its sides are printed lines
    assert hl.clean_crop(crop) == ([], False)
    assert _reader().read([crop], ["text"])[0]["blank"] is True


@pytest.mark.parametrize("scale, expected", [(1.0, False), (2.0, True)])
def test_the_dust_allowed_follows_the_scan_resolution(scale, expected):
    crop = cv2.resize(_zone(), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)  # a scan at twice the page's resolution
    for x in (120, 300, 600):  # three specks of 2 x 2 page pixels
        cv2.rectangle(crop, (x, 40), (x + 3, 43), 150, -1)
    assert box_interior_ink(crop)["total"] == 48
    assert empty_box(crop, scale) is expected


# ---- 8 November 2026: scanner streaks, and a box's side alone (owner's MBDL001: 684 blank e-mail and WhatsApp
# boxes were "unclear", 212 WhatsApp boxes "crossed out"; every one looked at, none holds writing).


def _streak(crop: np.ndarray, x: int = 240) -> np.ndarray:
    """A faint scanner streak down the whole zone, darker (caught as ink) in two pieces inside the box."""
    streak = np.full_like(crop, 255)
    cv2.line(streak, (x, 0), (x, crop.shape[0] - 1), 228, 1)
    for y0, y1 in ((9, 20), (24, 37)):
        cv2.line(streak, (x, y0), (x, y1), 214, 1)
    return np.minimum(crop, streak)


def test_a_scanner_streak_in_an_empty_box_is_blank_not_unclear():
    crop = _streak(_zone())
    inner = box_interior_ink(crop)
    assert inner == {"total": 0, "largest": 0}, "the streak's pieces run on outside the box: not ink"
    assert _reader().read([crop], ["email"])[0] == {"text": "", "conf": 1.0, "low": False, "blank": True, "crossed": False}


def test_a_written_stroke_beside_a_streak_keeps_the_flag():
    """A "1" stands on clean paper: its column is not darker outside the box, so it is ink, streak or not."""
    crop = _streak(_zone())
    cv2.line(crop, (100, 16), (101, 30), 120, 1)
    assert box_interior_ink(crop)["largest"] > hl.EMPTY_BOX_SPECK
    assert _reader().read([crop], ["digits"])[0]["low"] is True


def test_a_faint_upright_stroke_inside_the_box_only_is_ink():
    """As faint as a streak but only inside the box (pencil): it counts."""
    crop = _zone()
    cv2.line(crop, (300, 10), (300, 36), 214, 1)
    assert box_interior_ink(crop)["total"] > hl.EMPTY_BOX_INK
    assert not empty_box(crop)


def _one_side() -> np.ndarray:
    """A zone that holds a printed box's top, bottom and right side; its left side lies outside the zone."""
    crop = np.full((55, 391), 238, np.uint8)
    cv2.rectangle(crop, (-20, 4), (385, 39), 85, 2)
    return crop


def test_a_box_side_alone_is_not_crossed_out():
    crop = _one_side()
    lines, inked = hl.clean_crop(crop)
    assert inked, "the side counts as ink (it is shorter than the zone)"
    assert hl.crossed_out(crop) is False


def test_a_blank_box_with_dust_is_unclear_but_not_crossed_out():
    crop = _one_side()
    for x in (60, 150, 250):
        cv2.circle(crop, (x, 22), 3, 200, -1)  # faint dust: too much for an empty box, too faint to read
    result = _reader().read([crop], ["text"])[0]
    assert result["low"] is True and result["crossed"] is False


def test_writing_beside_a_box_side_goes_to_the_strike_test_as_before():
    """Only a box holding nothing but its sides is exempt: with writing in it, the strike and density tests
    decide as they always did (measured on MBDL001, EBSR002, EBSR125, RBSR018: no other box changed)."""
    crop = _one_side()
    cv2.putText(crop, "Rahul", (40, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.9, 40, 2, cv2.LINE_AA)
    found = hl._ink_analysis(crop)
    assert found is not None and hl._only_box_sides(found) is False
    scribble = crop.copy()
    for x in range(44, 120, 3):  # a value scribbled over: a dense patch
        cv2.line(scribble, (x, 10), (x + 8, 34), 30, 2)
    assert hl.crossed_out(scribble) is True
