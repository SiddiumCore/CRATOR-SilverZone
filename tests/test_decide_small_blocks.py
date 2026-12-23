"""Decide on blocks of few rows, such as a paper type of two rows of A, B and C (src/engine/decide.py, FEW_ROWS).

Until 23 December 2026 the third lightest bubble of a column was its clean level whatever the number of rows. With two rows
that is the darker of two, so a marked bubble could pass for clean print: 34 values on 30 of 23,651 real sheets read blank
although marked. Here a two-row block is drawn on the built-in olympiad-50 sheet with the bubbles of its questions.
"""

import random

import cv2
import numpy as np
import pytest

from src.engine import marks
from src.engine.decide import CLEAN_GUARDS, CLEAN_RANK, FEW_ROWS, _clean_levels
from src.engine.sheet import _layout_block
from tests import decide_cases as cases

SEEDS = range(6)
OPTIONS = "ABC"


class Bench:
    """The clean page with a paper type block under it; ``letters``: also print each option's letter in "all" bubbles or
    only in the "paper" type's (grey 150, one pixel); ``size``: the paper type's box."""

    def __init__(self, letters=None, size=48, rows=("P1", "P2")):
        self.template = cases.load_template()
        self.clean = cases.clean_page(self.template)
        first = cases.block_geometry(self.template, self.clean)["q1_10"]
        self.geometry = first
        bubble = first.block.rows[0][0]
        w, h = first.block.bubble_size
        patch = self.clean[bubble.y:bubble.y + h, bubble.x:bubble.x + w].copy()
        spec = dict(origin=[80, 727], bubblesGap=57.0, labelsGap=105.0, fieldLabels=list(rows), bubbleValues=list(OPTIONS),
                    direction="vertical", bubbleDimensions=[size, size], emptyValue="")
        self.block = _layout_block("paper", spec, [size, size], "")
        questions = [block for block in self.template.blocks if block.name.startswith("q")]
        self.template.blocks = questions + [self.block]
        edge = (size - w) // 2
        for b in (b for row in self.block.rows for b in row):
            self.clean[b.y - 3:b.y + size + 3, b.x - 3:b.x + size + 3] = 245
            self.clean[b.y + edge:b.y + edge + h, b.x + edge:b.x + edge + w] = patch
        self.paper = self._geo(self.block, first.dx - (size - w) / 2 + edge, first.dy - (size - h) / 2 + edge)
        self.questions = [self._geo(block, first.dx, first.dy) for block in questions]
        for geo in {None: [], "all": self.questions + [self.paper], "paper": [self.paper]}[letters]:
            for r, row in enumerate(geo.block.rows):
                for o, b in enumerate(row):
                    (tw, th), _ = cv2.getTextSize(b.value, 0, 0.55, 2)
                    x, y = geo.centre(r, o)
                    cv2.putText(self.clean, b.value, (int(round(x - tw / 2)), int(round(y + th / 2))), 0, 0.55, 150, 1, cv2.LINE_AA)
        self.template.settings.second_mark = {
            "MODE": "decide", "SINGLE_LABELS": [row[0].label for block in self.template.blocks for row in block.rows]}

    def _geo(self, block, dx, dy):
        geo = cases.Geo(block, None)
        geo.dx, geo.dy, geo.r_out, geo.r_in = dx, dy, self.geometry.r_out, self.geometry.r_in
        return geo

    def read(self, draw, seed, details=None):
        """The paper type's answers, one per row, on an ordinary answer sheet with ``draw``'s marks."""
        rng = random.Random(seed)
        image = self.clean.copy()
        for geo in self.questions:
            for r in range(len(geo.block.rows)):
                if rng.random() < 0.9:
                    cases.full_fill(image, geo.centre(r, rng.randrange(4)), geo, rng)
        image = np.minimum(image, self.clean)
        draw(image, self.paper, rng)
        answers, _ = marks.read_marks(self.template, cases.scan(image, rng), {}, details)
        return [answers[row[0].label] for row in self.block.rows]


@pytest.fixture(scope="module")
def bench():
    return Bench()


def fills(*rows, value=None):
    def draw(image, g, rng):
        ink = value or cases._ink(rng)[0]
        for r, options in enumerate(rows):
            for option in options:
                cases.full_fill(image, g.centre(r, OPTIONS.index(option)), g, rng, value=ink)
    return draw


def drawn(mark, *rows):
    def draw(image, g, rng):
        ink = cases._ink(rng)[0]
        for r, option in enumerate(rows):
            mark(image, g.centre(r, OPTIONS.index(option)), g, rng, ink)
    return draw


def crossed(struck, *rows):
    """Fills, then an X over the ``struck`` options of each row."""
    def draw(image, g, rng):
        fills(*rows, value=40)(image, g, rng)
        for r, options in enumerate(struck):
            for option in options:
                cases.strike(image, g.centre(r, OPTIONS.index(option)), g, rng, 20, 2)
    return draw


def nothing(image, g, rng):
    pass


def shaded(draw):
    """``draw``, then a scanner shadow over the whole block."""
    def shadow(image, g, rng):
        draw(image, g, rng)
        x, y = (int(value) - 60 for value in g.centre(0, 0))
        area = image[y:y + 240, x:x + 230]
        area[:] = (area * rng.uniform(0.84, 0.92)).astype(np.uint8)
    return shadow


# Every one of these was read wrong before 23 December 2026, mostly blank.
MARKED = {
    "ticks at A and C": (drawn(cases.tick, "A", "C"), "A/C"),
    "slashes at A and B": (drawn(cases.slash, "A", "B"), "A/B"),
    "dots at A and C": (drawn(cases.dot, "A", "C"), "A/C"),
    "A and B filled in both rows": (fills("AB", "AB"), "AB/AB"),
    "every bubble filled": (fills("ABC", "ABC"), "ABC/ABC"),
    "every bubble filled, A and B crossed out": (crossed(("AB", "AB"), "ABC", "ABC"), "C/C"),
}
# These were read right and still are.
KEPT = {
    "blank": (nothing, "/"),
    "one row blank": (fills("", "B"), "/B"),
    "B in both rows": (fills("B", "B"), "B/B"),
    "ticks at B in both rows": (drawn(cases.tick, "B", "B"), "B/B"),
    "pale fills at A and C": (fills("A", "C", value=190), "A/C"),
    "two fills count both": (fills("AB", "C"), "AB/C"),
    "a crossed fill beside another": (crossed(("A", ""), "AB", "B"), "B/B"),
    "a crossed fill, A in the other row": (crossed(("A", ""), "AB", "A"), "B/A"),
    "a shadow over blank rows": (shaded(nothing), "/"),
    "a shadow over A and C": (shaded(fills("A", "C")), "A/C"),
}


@pytest.mark.parametrize("name", MARKED)
def test_a_marked_bubble_never_passes_for_clean_print(bench, name):
    draw, expected = MARKED[name]
    assert ["/".join(bench.read(draw, seed)) for seed in SEEDS] == [expected] * len(SEEDS)


@pytest.mark.parametrize("name", KEPT)
def test_the_marking_rules_hold_in_two_rows(bench, name):
    draw, expected = KEPT[name]
    assert ["/".join(bench.read(draw, seed)) for seed in SEEDS] == [expected] * len(SEEDS)


@pytest.mark.parametrize("letters", ["all", "paper"])
def test_letters_printed_in_the_bubbles_are_no_marks(letters):
    """Also when only the paper type has them, so that the questions' print is no measure for it."""
    printed = Bench(letters)
    for draw, expected in (KEPT["blank"], KEPT["one row blank"], KEPT["a shadow over blank rows"],
                           MARKED["ticks at A and C"], MARKED["A and B filled in both rows"], MARKED["every bubble filled"]):
        assert ["/".join(printed.read(draw, seed)) for seed in SEEDS] == [expected] * len(SEEDS)


def test_without_a_like_block_the_ordinary_reading_stands():
    """The questions' bubbles are smaller than this paper type's by more than LIKE_SIZE: no clean print to compare with. With
    every bubble marked nothing is decided; with clean bubbles left the block is judged by those."""
    alone = Bench(size=54)
    for draw, expected, judged in ((MARKED["every bubble filled"] + (False,)), (MARKED["ticks at A and C"] + (True,)),
                                   (KEPT["blank"] + (None,))):
        for seed in SEEDS:
            details = {"decide": []}
            assert "/".join(alone.read(draw, seed, details)) == expected
            looked = [entry for entry in details["decide"] if entry[0] in ("P1", "P2")]
            assert judged is None or bool(looked) == judged


def test_a_single_row_is_left_to_the_ordinary_reader():
    """A question of its own (a stream) has no rows to compare; all filled, its fills passed for clean print."""
    single = Bench(rows=("P1",))
    for draw, expected in ((fills("ABC"), "ABC"), (fills("AB"), "AB"), (fills("C"), "C"), (nothing, "")):
        for seed in SEEDS:
            details = {"decide": []}
            assert single.read(draw, seed, details) == [expected]
            assert not [entry for entry in details["decide"] if entry[0] == "P1"]


def test_blocks_of_five_rows_and_more_keep_their_clean_levels(bench, monkeypatch):
    """From FEW_ROWS rows on, the clean level is the column's third lightest bubble, or the middle column's where a column is
    marked in every row, and no other block has a say. With fewer rows the third lightest can be the darkest."""
    assert FEW_ROWS == 5 and CLEAN_RANK == 3
    seen = []

    class Watched(marks.PageDecider):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            seen.append(self)

    monkeypatch.setattr(marks, "PageDecider", Watched)
    bench.read(fills("A", "C"), 1)
    decider = seen[-1]
    for block in decider.siblings:
        if block is bench.block:
            continue
        data = decider._block(block)
        assert len(block.rows) == 10 and data.get("like") is None
        level = np.array(decider.measurements[id(block)][1]).reshape(10, -1)
        third = np.sort(level, axis=0)[-3]
        middle = np.median(third)
        assert np.array_equal(data["level"], np.where(middle - third > CLEAN_GUARDS[0], middle, third))
    values = np.arange(24.0).reshape(1, 6, 4)
    assert _clean_levels(values, np.array([99.0])).tolist() == [[12, 13, 14, 15]]
