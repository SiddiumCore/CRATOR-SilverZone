"""Synthetic printed rings: external cancellation strokes and accepted fills."""

import itertools
import math

import cv2
import numpy as np
import pytest

from src.engine import marks
from tests.test_second_mark import _question, _read


LEVELS = ("standard", "sensitive", "very-sensitive")
CROSS_CASES = tuple(itertools.product(
    ("x", "asterisk3", "asterisk4"), (1.5, 2.0, 3.0), (1, 2, 3),
    (0, 17, 37, 63, 81), ("clean", "ring", "lighter"), (False, True), ("full", "tight"),
))
ACCEPTED = ("erased_smudge", "partial_scribble", "small_inside_cancel",
            "light_grey_120", "light_grey_135", "light_grey_140", "partial_stroke")
REAL_CROSS_CASES = tuple(itertools.product(
    ("x", "asterisk3", "asterisk4"), (0.5, 1.0, 1.5), (1, 2, 3),
    (0, 17, 37, 63, 81), ("clean", "ring"), (False, True), ("full", "tight"),
))


def ring_question(level="standard", right=False, pitch=50):
    template, page, meta = _question(mode="strong", level=level)
    if pitch != 50:
        block = template.blocks[0]
        block.rows = [[type(b)(25 + i * pitch, b.y + 20, b.label, b.value) for i, b in enumerate(row)]
                      for row in block.rows]
    for row in template.blocks[0].rows:
        for bubble in row:
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1, cv2.LINE_AA)
    return template, page, meta, (2, 1) if right else (1, 2)


def centre(template, option):
    bubble = template.blocks[0].rows[0][option]
    return bubble.x + 15, bubble.y + 15


def disk(page, template, option, grey, radius=12):
    cv2.circle(page, centre(template, option), radius, grey, -1, cv2.LINE_AA)


def partner(page, template, option, kind, radius=12):
    disk(page, template, option, {"clean": 95, "ring": 50 if radius == 14 else 90, "lighter": 100}[kind], radius)
    if kind == "ring":
        cv2.circle(page, centre(template, option), 5 if radius == 12 else 6, 255, -1, cv2.LINE_AA)


def crossed_fixture(case, level="standard"):
    kind, length, width, angle, other, right, *box = case
    # Three-radius strokes must not paint over the neighboring clean answer.
    template, page, meta, (crossed, chosen) = ring_question(level, right, pitch=70)
    disk(page, template, crossed, 50, 14)
    partner(page, template, chosen, other, 14)
    if box == ["tight"]:
        disk(page, template, chosen, {"clean": 130, "ring": 90, "lighter": 135}[other], 14)
        if other == "ring":
            cv2.circle(page, centre(template, chosen), 5, 255, -1, cv2.LINE_AA)
    x, y = centre(template, crossed)
    offsets = (0, 90) if kind == "x" else tuple(range(0, 180, 60 if kind == "asterisk3" else 45))
    for offset in offsets:
        a = math.radians(angle + offset)
        dx, dy = 14 * length * math.cos(a), 14 * length * math.sin(a)
        cv2.line(page, (round(x - dx), round(y - dy)), (round(x + dx), round(y + dy)),
                 20, width, cv2.LINE_AA)
    if box == ["tight"]:
        block = template.blocks[0]
        block.bubble_size = [20, 20]
        block.rows = [[type(b)(b.x + 5, b.y + 5, b.label, b.value) for b in row] for row in block.rows]
    return template, page, meta, "BC"


def real_crossed_fixture(case, level="standard"):
    """Owner-described stroke lengths, with neither clipping nor neighbour ink.

    Reach is in bubble diameters *beyond* the ring, per outward arm. Strokes
    vary in angle and endpoint length within each X / asterisk.
    """
    kind, reach, width, angle, other, right, box = case
    template, _, meta = _question(mode="strong", level=level)
    template.page_size = [600, 760]
    block = template.blocks[0]
    block.rows = [[type(b)(75 + i * 140, 95 + j * 85, b.label, b.value) for i, b in enumerate(row)]
                  for j, row in enumerate(block.rows)]
    page = np.full((760, 600), 255, np.uint8)
    page[0, 0] = 0
    for row in block.rows:
        for b in row:
            cv2.circle(page, (b.x + 15, b.y + 15), 14, 50, 1, cv2.LINE_AA)
    crossed, chosen = (2, 1) if right else (1, 2)
    # Both relative darkness orders are represented, on both sides.
    darker_cross = angle in (0, 37, 81)
    disk(page, template, crossed, 20 if darker_cross else 95, 14 if darker_cross else 13)
    disk(page, template, chosen, (95 if other == "clean" else 65) if darker_cross else 35,
         14 if darker_cross else 13)
    if other == "ring":
        cv2.circle(page, centre(template, chosen), 5, 180, -1, cv2.LINE_AA)
    x, y = centre(template, crossed)
    displacement = {1: 2, 2: 4, 3: 0}[width]
    x, y = x + displacement, y + displacement
    offsets = (0, 90) if kind == "x" else tuple(range(0, 180, 60 if kind == "asterisk3" else 45))
    for i, offset in enumerate(offsets):
        a = math.radians(angle + offset + (i % 2) * 7)
        left = 14 + 28 * reach
        right_arm = 14 + 28 * min(1.5, max(0.5, reach + (0.15 if i % 2 else -0.15)))
        cv2.line(page, (round(x - left * math.cos(a)), round(y - left * math.sin(a))),
                 (round(x + right_arm * math.cos(a)), round(y + right_arm * math.sin(a))),
                 20, width, cv2.LINE_AA)
    if box == "tight":
        block.bubble_size = [20, 20]
        block.rows = [[type(b)(b.x + 5, b.y + 5, b.label, b.value) for b in row] for row in block.rows]
    return template, page, meta, "BC"


def accepted_fixture(kind, level="standard", right=False):
    template, page, meta, (chosen, other) = ring_question(level, right)
    disk(page, template, chosen, 35)
    x, y = centre(template, other)
    if kind == "erased_smudge":
        disk(page, template, other, 135)
        cv2.ellipse(page, (x, y), (10, 11), 25, 10, 160, 145, -1, cv2.LINE_AA)
    elif kind == "partial_scribble":
        disk(page, template, other, 150)
        points = np.array([(x - 9, y - 5), (x + 7, y - 2), (x - 8, y + 2), (x + 6, y + 5)])
        cv2.polylines(page, [points], False, 100, 2, cv2.LINE_AA)
    elif kind == "small_inside_cancel":
        disk(page, template, other, 145)
        for slope in (-1, 1):
            cv2.line(page, (x - 4, y - slope * 4), (x + 4, y + slope * 4), 70, 1, cv2.LINE_AA)
    elif kind == "ring_fill":
        partner(page, template, other, "ring")
    elif kind == "partial_stroke":
        disk(page, template, other, 150)
        cv2.line(page, (x - 8, y - 4), (x + 7, y + 4), 80, 2, cv2.LINE_AA)
    else:
        disk(page, template, other, int(kind.rsplit("_", 1)[1]))
    return template, page, meta, template.blocks[0].rows[0][chosen].value


def overflow_fixture(spill, tail, level="standard", right=False, paired=True):
    template, page, meta, (chosen, other) = ring_question(level, right)
    disk(page, template, chosen, 80, 14 + spill)
    x, y = centre(template, chosen)
    if tail:
        cv2.line(page, (x + 8, y + 8), (x + 21, y + 19), 40, 2, cv2.LINE_AA)
    if paired:
        disk(page, template, other, 112)
    return template, page, meta, "BC" if paired else template.blocks[0].rows[0][chosen].value


@pytest.mark.parametrize("case", CROSS_CASES)
@pytest.mark.parametrize("level", LEVELS)
def test_external_cross_keeps_all_default_candidates(case, level):
    template, page, meta, expected = crossed_fixture(case, level)
    default = _read(template, page, meta)
    assert default[:2] == (expected, ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default
    diagnostics = {"ignore_ratios": []}
    marks.read_marks(template, page, {}, diagnostics)
    assert next(r for r in diagnostics["ignore_ratios"] if r[0] == "Q1")[2]


@pytest.mark.parametrize("case", REAL_CROSS_CASES)
@pytest.mark.parametrize("level", LEVELS)
def test_real_length_crosses_keep_two_fills_even_without_cross_detection(monkeypatch, case, level):
    template, page, meta, expected = real_crossed_fixture(case, level)
    default = _read(template, page, meta)
    assert default[:2] == (expected, ["multi"])
    # The overriding inside-ring rule must be sufficient by itself.
    monkeypatch.setattr(marks, "_crossing_strokes", lambda *args: False)
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default
    diagnostics = {"ignore_interiors": []}
    marks.read_marks(template, page, {}, diagnostics)
    assert next(r for r in diagnostics["ignore_interiors"] if r["label"] == "Q1")["solid_count"] == 2


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("right", (False, True))
@pytest.mark.parametrize("other", ("clean", "ring"))
def test_two_solid_fills_without_crosses_keep_default(level, right, other):
    template, page, meta, (first, second) = ring_question(level, right)
    disk(page, template, first, 20, 14)
    partner(page, template, second, other, 14)
    default = _read(template, page, meta)
    assert default[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default


def annular_fixture(radius, grey, level="standard", right=False):
    template, page, meta, (first, second) = ring_question(level, right)
    disk(page, template, first, 20, 14)
    disk(page, template, second, grey, 14)
    cv2.circle(page, centre(template, second), radius, 180, -1, cv2.LINE_AA)
    return template, page, meta, "BC"


@pytest.mark.parametrize("radius", (5, 7, 8, 9))
@pytest.mark.parametrize("grey", (50, 70))
@pytest.mark.parametrize("right", (False, True))
@pytest.mark.parametrize("level", LEVELS)
def test_dark_annular_fill_with_large_light_centre_keeps_both(radius, grey, right, level):
    template, page, meta, _ = annular_fixture(radius, grey, level, right)
    default = _read(template, page, meta)
    assert default[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default
    diagnostics = {"ignore_interiors": []}
    marks.read_marks(template, page, {}, diagnostics)
    own = next(r for r in diagnostics["ignore_interiors"] if r["label"] == "Q1")
    assert own["solid_count"] == 2 and not own["crossed"]


def unmarked_solid_fixture(level="standard", right=False):
    template, page, meta, (chosen, weak) = ring_question(level, right)
    disk(page, template, chosen, 35)
    disk(page, template, weak, 145, 20)
    other = 0 if right else 3
    # A faint/missing outline changes the whole-box average, while the dark
    # partial-size fill still covers a majority of the clear interior.
    disk(page, template, other, 255, 15)
    cv2.ellipse(page, centre(template, other), (9, 8), 0, 0, 360, 100, -1, cv2.LINE_AA)
    return template, page, meta, "BC"


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("right", (False, True))
def test_solid_fill_veto_checks_options_not_marked_by_default(level, right):
    template, page, meta, _ = unmarked_solid_fixture(level, right)
    default = _read(template, page, meta)
    assert default[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default
    diagnostics = {"ignore_interiors": []}
    marks.read_marks(template, page, {}, diagnostics)
    own = next(r for r in diagnostics["ignore_interiors"] if r["label"] == "Q1")
    assert own["solid_count"] == 2 and not own["crossed"] and own["ratio"] < 0.62


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("right", (False, True))
def test_crossing_guard_checks_the_weaker_default_option(level, right):
    template, page, meta, (chosen, other) = ring_question(level, right, pitch=70)
    disk(page, template, chosen, 35, 14)
    disk(page, template, other, 140, 14)
    x, y = centre(template, other)
    for angle in (17, 107):
        a = math.radians(angle)
        cv2.line(page, (round(x - 35 * math.cos(a)), round(y - 35 * math.sin(a))),
                 (round(x + 35 * math.cos(a)), round(y + 35 * math.sin(a))), 100, 2, cv2.LINE_AA)
    default = _read(template, page, meta)
    assert default[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default
    diagnostics = {"ignore_interiors": []}
    marks.read_marks(template, page, {}, diagnostics)
    own = next(r for r in diagnostics["ignore_interiors"] if r["label"] == "Q1")
    assert own["solid_count"] == 1 and own["crossed"]


@pytest.mark.parametrize("kind", ACCEPTED)
@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("right", (False, True))
def test_accepted_internal_marks_resolve_to_clean_fill(kind, level, right):
    template, page, meta, expected = accepted_fixture(kind, level, right)
    assert _read(template, page, meta)[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta)[:2] == (expected, [])


@pytest.mark.parametrize("spill", range(2, 7))
@pytest.mark.parametrize("tail", (False, True))
@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("right", (False, True))
@pytest.mark.parametrize("paired", (False, True))
def test_generous_overflow_and_one_tail_are_not_crosses(spill, tail, level, right, paired):
    template, page, meta, expected = overflow_fixture(spill, tail, level, right, paired)
    default = _read(template, page, meta)
    template.settings.second_mark.MODE = "ignore"
    ignored = _read(template, page, meta)
    if not paired:
        assert ignored == default
    else:
        assert default[:2] == ("BC", ["multi"])
        assert ignored == default  # Two solid fills still keep the default.
    diagnostics = {"ignore_ratios": []}
    marks.read_marks(template, page, {}, diagnostics)
    assert not any(r[2] for r in diagnostics["ignore_ratios"])


@pytest.mark.parametrize("kind", ("x", "asterisk3", "asterisk4"))
@pytest.mark.parametrize("level", LEVELS)
def test_single_mark_never_runs_the_crossing_check(monkeypatch, kind, level):
    template, page, meta, _ = crossed_fixture((kind, 3.0, 3, 37, "clean", False), level)
    disk(page, template, 2, 255, 15)
    cv2.circle(page, centre(template, 2), 14, 50, 1, cv2.LINE_AA)
    default = _read(template, page, meta)
    assert default[:2] == ("B", [])

    def unexpected(*args):
        raise AssertionError("Single-mark rows must not run the crossing check")

    monkeypatch.setattr(marks, "_crossing_strokes", unexpected)
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default


@pytest.mark.parametrize("level", LEVELS)
def test_crossed_darkest_keeps_three_default_marks(level):
    template, page, meta, _ = crossed_fixture(("asterisk3", 2.0, 1, 17, "clean", False), level)
    disk(page, template, 3, 95, 14)
    default = _read(template, page, meta)
    assert default[:2] == ("BCD", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta) == default


def dense_overflow_fixture(spill, tail, level="standard"):
    template, _, meta = _question(mode="strong", level=level)
    block = template.blocks[0]
    block.rows = [[type(b)(b.x, 25 + i * 30, b.label, b.value) for b in row]
                  for i, row in enumerate(block.rows)]
    page = np.full((500, 300), 255, np.uint8)
    page[0, 0] = 0
    for row in block.rows:
        for bubble in row:
            cv2.circle(page, (bubble.x + 15, bubble.y + 15), 14, 50, 1, cv2.LINE_AA)
    disk(page, template, 1, 80, 14 + spill)
    disk(page, template, 2, 112)
    if tail:
        x, y = centre(template, 1)
        cv2.line(page, (x + 8, y + 8), (x + 21, y + 19), 40, 2, cv2.LINE_AA)
    return template, page, meta, "BC"


@pytest.mark.parametrize("spill", range(2, 7))
@pytest.mark.parametrize("tail", (False, True))
@pytest.mark.parametrize("level", LEVELS)
def test_dense_row_spacing_does_not_turn_overflow_into_strokes(spill, tail, level):
    template, page, meta, _ = dense_overflow_fixture(spill, tail, level)
    assert _read(template, page, meta)[:2] == ("BC", ["multi"])
    template.settings.second_mark.MODE = "ignore"
    assert _read(template, page, meta)[:2] == ("BC", ["multi"])
    diagnostics = {"ignore_ratios": []}
    marks.read_marks(template, page, {}, diagnostics)
    assert not any(r[2] for r in diagnostics["ignore_ratios"])
