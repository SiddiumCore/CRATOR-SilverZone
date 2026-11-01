"""A dash written or printed for "none" reads as "-", without a flag (owner, 1 November 2026).

On MBDL001 a section printed as "-" was read as "=", "-", "I" or "1" and flagged unclear (285 sheets), and
students who drew a dash or a line in an empty WhatsApp or e-mail box were flagged too (92). Each case below is
one seen on the owner's batches: the dashes, and what must never pass for one.
"""

from __future__ import annotations

import cv2
import numpy as np

from src.generic.handwriting_local import DASH, LocalTextReader, lone_dash


def _section(height: int = 59, width: int = 106) -> np.ndarray:
    """A small box that is the zone itself, with a printed rule through it (as the Section box)."""
    image = np.full((height, width), 240, np.uint8)
    cv2.line(image, (35, 0), (35, height - 1), 200, 1)
    return image


def _contact(height: int = 55, width: int = 391) -> np.ndarray:
    """A zone drawn taller than its printed box (as the WhatsApp box): the box at the top."""
    image = np.full((height, width), 238, np.uint8)
    cv2.rectangle(image, (3, 6), (384, 40), 85, 2)
    return image


def _reader(text: str = "I", conf: float = 0.05) -> LocalTextReader:
    reader = LocalTextReader.__new__(LocalTextReader)
    reader.recognise_lines = lambda lines, charsets: [(text, [conf] * len(text)) for _ in lines]
    return reader


def test_a_printed_dash_reads_as_a_dash_without_a_flag():
    crop = _section()
    cv2.rectangle(crop, (28, 28), (40, 34), 20, -1)  # 13 x 7, solid
    assert lone_dash(crop)
    assert _reader("=").read([crop], ["text"])[0] == {"text": DASH, "conf": 1.0, "low": False, "blank": False, "crossed": False}


def test_a_hand_drawn_dash_or_line_in_a_taller_zone_reads_as_a_dash():
    for points in (((90, 22), (150, 21)), ((15, 28), (250, 19))):  # a short dash; a long slanting line
        crop = _contact()
        cv2.line(crop, *points, 50, 3, cv2.LINE_AA)
        assert lone_dash(crop), points
    wavy = _contact()
    xs = np.arange(20, 330)
    pts = np.stack([xs, 23 + 5 * np.sin(xs / 30.0)], axis=1).astype(np.int32)  # a hand's wave, not a ruled line
    cv2.polylines(wavy, [pts], False, 60, 4, cv2.LINE_AA)
    assert lone_dash(wavy)
    assert _reader("_").read([wavy], ["text"])[0]["text"] == DASH


def test_letters_and_digits_are_not_dashes():
    cases = {
        "I": lambda c: cv2.line(c, (50, 12), (50, 46), 30, 3),
        "o": lambda c: cv2.circle(c, (55, 30), 6, 30, 2),
        "m": lambda c: cv2.putText(c, "m", (45, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 30, 2),
        "A": lambda c: cv2.putText(c, "A", (40, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 30, 3),
        "n": lambda c: cv2.putText(c, "n", (48, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 30, 2),
        "u": lambda c: cv2.putText(c, "u", (48, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 30, 2),
        "slash": lambda c: cv2.line(c, (45, 44), (62, 14), 30, 3),
    }
    for name, draw in cases.items():
        crop = _section()
        draw(crop)
        assert not lone_dash(crop), name


def test_a_class_10_with_a_faint_1_is_not_a_dash():
    """EBSR002: a faint "1" standing from the top line to the bottom line beside a "0": only a fragment of
    the 0 was dark enough for the reader; the faint ink must still count as writing."""
    crop = np.full((52, 79), 250, np.uint8)
    cv2.rectangle(crop, (10, 4), (68, 50), 90, 1)
    cv2.line(crop, (30, 7), (30, 48), 205, 4)
    cv2.ellipse(crop, (48, 33), (7, 13), 0, 0, 360, 200, 2)
    cv2.rectangle(crop, (41, 26), (52, 34), 30, -1)
    assert not lone_dash(crop)


def test_a_stroke_beside_faint_writing_is_not_a_dash():
    crop = _contact()
    cv2.putText(crop, "jasmav", (20, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 195, 1, cv2.LINE_AA)
    cv2.line(crop, (200, 26), (240, 26), 40, 3)
    assert not lone_dash(crop)


def test_marks_outside_the_printed_box_or_touching_its_line_are_not_dashes():
    below = _contact()
    cv2.line(below, (100, 48), (160, 48), 40, 3)  # under the box, in the taller zone
    assert not lone_dash(below)
    loop = _contact()
    cv2.ellipse(loop, (300, 6), (6, 9), 0, 0, 180, 40, 2)  # the loop of a g from the line above, through the top line
    assert not lone_dash(loop)
    edge = _section()
    cv2.line(edge, (60, 1), (80, 1), 40, 2)  # cut by the zone's edge
    assert not lone_dash(edge)


def test_dust_and_two_strokes_are_not_dashes():
    dust = _section()
    cv2.rectangle(dust, (50, 30), (54, 32), 30, -1)  # 5 px: shorter than a dash
    assert not lone_dash(dust)
    two = _contact()
    cv2.line(two, (60, 20), (110, 20), 40, 3)
    cv2.line(two, (200, 22), (250, 22), 40, 3)
    assert not lone_dash(two)
