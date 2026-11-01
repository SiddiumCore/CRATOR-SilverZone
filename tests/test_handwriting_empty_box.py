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
