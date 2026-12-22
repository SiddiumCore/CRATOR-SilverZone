"""Reading inside the printed circle, faint marks, doubtful second marks (owner, 4 November 2026).

A drawer template's reading box is about 1.4x the printed circle, so the circle is under half of the box and a
fill moves the box's mean by less than half of its darkness. Drawer templates now read Flag if strong and
Decide's standard reading on the disc inside the printed line (``reading.DISC``), with distances divided by
DISC_MARGIN_SCALE so Unclear-mark sensitivity keeps its meaning. Decide's standard reading flags a visible faint
mark (an erasure beside the answer); its intelligent reading decides a second mark the rules left out though
nearly as dark as the answer by its pencil lines (sharp: an answer; smeared: erased), without flags, as nobody
reviews the answers (owner, 7 November 2026); a question read blank whose bubbles are alike is never unclear; a
block the rules cannot judge (an Absent bubble, a two-option stream) is read the usual way, with its flags.
"""

from __future__ import annotations

import json
import random

import cv2
import numpy as np
import pytest

from src.engine import marks
from src.engine import decide
from src.engine.decide import DRAWN_SHADE, PEN_PEAK, STROKE_FLOOR, Mark, _choose, _lighter, _pair
from src.generic.assemble import assemble_values
from src.generic.runner import DRAWER_DISC, build_tuning_config
from tests import decide_cases as cases

DESIGNER = cases.ROOT / "templates/library/designer-quick-test-50/template.json"


@pytest.fixture(scope="module")
def bench():
    template = cases.load_template()
    clean = cases.clean_page(template)
    return template, clean, cases.block_geometry(template, clean)


def _meta():
    return json.loads(cases.TPATH.read_text(encoding="utf-8"))["crator"]


def _read(template, page):
    stats, normal = {}, {"answers": {}, "stats": {}}
    answers, _ = marks.read_marks(template, page, stats, normal=normal)
    return answers, stats, normal


def _block(template, name="q1_10"):
    return next(b for b in template.blocks if b.name == name)


def _answered_page(template, clean, geo, rng, value=None, skip=()):
    """Every question of every block but ``skip`` (block name, row) holds one fill, as on a normal sheet."""
    img = clean.copy()
    for block in template.blocks:
        if not block.name.startswith("q"):
            continue
        for row in range(len(block.rows)):
            if (block.name, row) in skip:
                continue
            cases.full_fill(img, geo[block.name].centre(row, rng.randrange(4)), geo[block.name], rng, value=value)
    return img


def test_drawer_templates_read_inside_the_circle():
    drawer = json.loads(cases.TPATH.read_text(encoding="utf-8"))
    assert build_tuning_config(cases.TPATH.parent, drawer).reading.DISC == DRAWER_DISC == 0.30
    designer = json.loads(DESIGNER.read_text(encoding="utf-8"))
    assert designer["crator"]["source"] == "designer"
    assert build_tuning_config(DESIGNER.parent, designer).reading.DISC == 0.0  # its boxes are the circle itself


def test_the_disc_measures_inside_the_circle():
    page = np.full((100, 200), 250, np.uint8)
    yy, xx = np.ogrid[:40, :40]
    disc = (xx + 0.5 - 20) ** 2 + (yy + 0.5 - 20) ** 2 <= (0.3 * 40) ** 2
    page[10:50, 10:50][disc] = 50  # a fill just covering the disc of a 40 px box
    xs, ys = np.array([10, 60, 180]), np.array([10, 10, 70])
    box = np.array([page[10:50, 10:50].mean(), 250.0, 123.0])
    means = marks._disc_means(cv2.integral(page), xs, ys, (40, 40), 0.3, box)
    assert means[0] == pytest.approx(50, abs=1) and box[0] > 190  # the box sees under a third of it
    assert means[1] == 250 and means[2] == 123.0  # a box past the page keeps its box mean


@pytest.mark.parametrize("size", [(47, 47), (47, 48), (36, 37), (49, 48), (20, 20), (9, 11)])
def test_the_disc_sums_are_the_mean_of_its_pixels(size):
    """Summed row by row from the integral image: exactly the mean of the disc mask's pixels."""
    rng = np.random.default_rng(sum(size))
    page = rng.integers(0, 256, (300, 400), dtype=np.uint8)
    xs, ys = rng.integers(0, 400 - size[0], 25), rng.integers(0, 300 - size[1], 25)
    for share in (0.30, 0.25, 0.36, 0.5):
        mask = marks._disc_mask(size, share)
        expected = [float(page[y:y + size[1], x:x + size[0]][mask].mean()) for x, y in zip(xs, ys)]
        got = marks._disc_means(cv2.integral(page), xs, ys, size, share, np.zeros(len(xs)))
        assert np.allclose(got, expected, rtol=0, atol=1e-9)


def test_a_light_pencil_sheet_flags_no_blank_question(bench):
    """MBDL0010013: light pencil puts the line near the paper, and every blank question came out unclear."""
    template, clean, geo = bench
    rng = random.Random(3)
    blanks = {("q1_10", 2), ("q1_10", 5), ("q11_20", 7), ("q21_30", 1), ("q41_50", 9)}
    page = _answered_page(template, clean, geo, rng, value=205, skip=blanks)
    meta = _meta()
    meta["review"] = {"lowConfidenceMargin": 10.0}
    for disc in (DRAWER_DISC, 0.0):
        template.settings.reading.DISC = disc
        _answers, _stats, normal = _read(template, page)
        _values, issues, _ = assemble_values(meta, normal["answers"], normal["stats"])
        labels = {_block(template, name).rows[row][0].label for name, row in blanks}
        assert all(normal["answers"][label] == "" for label in labels)
        assert not [item for item in issues if item["col"] in labels]
    template.settings.reading.DISC = DRAWER_DISC


def test_a_faint_mark_beside_the_answer(bench):
    """MBDL0010016: an erased answer beside the filled one is flagged in the standard reading, not in the rules'."""
    template, clean, geo = bench
    rng = random.Random(5)
    page = _answered_page(template, clean, geo, rng, skip={("q1_10", 3), ("q1_10", 6)})
    g = geo["q1_10"]
    cases.full_fill(page, g.centre(3, 0), g, rng, value=40)
    cases.erasure(page, g.centre(3, 2), g, rng, dense=True)
    cases.full_fill(page, g.centre(6, 1), g, rng, value=40)  # the same answer without an erasure
    answers, stats, normal = _read(template, page)
    faint, plain = _block(template).rows[3][0].label, _block(template).rows[6][0].label
    assert normal["answers"][faint] == answers[faint] == "A"
    assert normal["stats"][faint][4] is True and normal["stats"][plain][4] is False
    _values, issues, _ = assemble_values(_meta(), normal["answers"], normal["stats"])
    assert [item["code"] for item in issues if item["col"] == faint] == ["low_conf"]
    assert not [item for item in issues if item["col"] == plain]
    _values, issues, _ = assemble_values(_meta(), answers, stats)  # the rules' reading: an erasure, nothing to check
    assert not [item for item in issues if item["col"] in (faint, plain)]


def test_a_doubtful_mark_is_judged_by_its_pencil_lines():
    """No review since 7 November 2026: a doubtful mark (MBDL0010012 Q6 and Q12, MBDL0010344 Q16) counts when its
    pencil lines are sharp and stays out when they are smeared as an eraser leaves them; no flag either way."""
    geometry = decide._geometry((40, 40), None)
    size = 2 * geometry.half + 1
    yy, xx = np.mgrid[:size, :size] - geometry.half
    disc = (np.hypot(xx, yy) <= 0.75 * geometry.unit).astype(np.float32)
    answer = 170.0 * disc
    sharp = 120.0 * disc  # a lighter fill drawn with a pencil: as crisp as the answer
    smeared = cv2.GaussianBlur(90.0 * disc, (0, 0), 3.0)  # what an eraser leaves: thinner and soft-edged
    ink = lambda mark: mark >= 25  # noqa: E731
    reference = decide._smear(answer, ink(answer), geometry)
    assert decide._sharp(decide._smear(sharp, ink(sharp), geometry), reference)
    assert not decide._sharp(decide._smear(smeared, ink(smeared), geometry), reference)
    assert not decide._sharp(None, reference)
    stats = {"F001": (2, 20.0, False, False, False, False, True)}
    values, issues, _ = assemble_values(_questions(), {"F001": "AB"}, stats)
    assert values["F001"] == "AB" and issues == []


def test_which_marks_are_doubtful():
    """A fill left out though nearly as dark as the answer and, since 22 December 2026 (the dark mark wins), at least
    LIGHTER (0.67) as filled (the half fill, 90 beside 160, was doubtful before); a drawn mark beside an answer that is
    not a solid fill (MBDL0011819 Q15: a ring scribble in B beside a faint smudge in D read D), if it shades its bubble
    at least DRAWN_SHADE; a loop, ring or arc beside a solid fill stays out (owner, 27 October 2026)."""
    fill, half = Mark("fill", "", 160.0, 160.0, 180.0), Mark("fill", "", 90.0, 150.0, 170.0)
    most = Mark("fill", "", 110.0, 150.0, 170.0)
    erased = Mark("fill", "", 40.0, 45.0, 70.0)
    loop = Mark("stroke", "drawn", 55.0, 90.0, 150.0)
    assert _lighter([fill, most, marks_none(), marks_none()], [True, False, False, False]) == [1]
    assert _lighter([fill, half, marks_none(), marks_none()], [True, False, False, False]) == []
    assert _lighter([fill, erased, marks_none(), marks_none()], [True, False, False, False]) == []  # residue
    assert _lighter([fill, loop, marks_none(), marks_none()], [True, False, False, False]) == []  # beside a solid fill
    assert _lighter([fill, most, marks_none(), marks_none()], [True, True, False, False]) == []  # both kept
    smudge, ring = Mark("fill", "", 35.0, 40.0, 46.0), Mark("stroke", "drawn", 71.0, 90.0, 108.0)
    arc = Mark("stroke", "drawn", DRAWN_SHADE - 30, 90.0, 108.0)
    # The rules themselves choose the ring scribble since 22 December 2026 (twice as filled as the smudge); before, the
    # smudge, a fill, and the ring scribble was doubtful.
    assert _choose([marks_none(), ring, marks_none(), smudge]) == [False, True, False, False]
    assert _lighter([marks_none(), ring, marks_none(), smudge], [False, False, False, True]) == [1]
    assert _lighter([marks_none(), arc, marks_none(), smudge], [False, False, False, True]) == []


def test_of_two_letters_a_much_fainter_mark_is_left_out():
    """Owner, 8 November 2026: "60% of the darkest", for answers of two letters in pencil only (MBDL0011819 Q15: a
    ring scribble in B, peak 108, and a faint smudge in D, 46, read BD)."""
    ring, smudge = Mark("stroke", "drawn", 71.0, 90.0, 108.0), Mark("fill", "", 35.0, 40.0, 46.0)
    assert _pair([marks_none(), ring, marks_none(), smudge], [False, True, False, True]) == [False, True, False, False]
    alike = Mark("fill", "", 60.0, 60.0, 0.65 * 108.0)
    assert _pair([marks_none(), ring, marks_none(), alike], [False, True, False, True]) == [False, True, False, True]
    pen, tick = Mark("fill", "", 210.0, 200.0, PEN_PEAK + 14), Mark("stroke", "tick", 20.0, 100.0, 124.0)
    assert _pair([pen, tick, marks_none(), marks_none()], [True, True, False, False]) == [True, True, False, False]
    three = [ring, Mark("stroke", "drawn", 60.0, 60.0, 60.0), smudge, marks_none()]
    assert _pair(three, [True, True, True, False]) == [True, True, True, False]  # three letters: 1 November rule


def test_a_cross_cancels_unless_it_is_the_only_mark():
    """Owner, 7 November 2026: a cross beside an answer cancels its bubble (MBDL0010426 Q1: B filled, C crossed reads
    B); 4 November: a cross that is the question's only mark is its answer (MBDL0011805 Q20); a faint one, eraser
    residue whose strokes happen to cross, is not."""
    fill = Mark("fill", "", 200.0, 200.0, 230.0)
    tick = Mark("stroke", "tick", 20.0, 120.0, 150.0)
    cross, faint = Mark("cancel", "", 60.0, 150.0, STROKE_FLOOR + 50), Mark("cancel", "", 20.0, 40.0, STROKE_FLOOR - 20)
    assert _choose([fill, cross, marks_none(), marks_none()]) == [True, False, False, False]
    assert _choose([marks_none(), tick, cross, marks_none()]) == [False, True, False, False]
    assert _choose([marks_none(), marks_none(), cross, marks_none()]) == [False, False, True, False]
    assert _choose([marks_none(), marks_none(), faint, marks_none()]) == [False] * 4


def _questions():
    from src.generic.fields import normalize_crator

    field = {"id": "q", "kind": "mcq", "name": "Q", "origin": [100, 200], "bubble": [20, 20], "rows": 2, "cols": 4,
             "labels": ["F001", "F002"], "colGap": 40, "rowGap": 40}
    return normalize_crator({"fields": [field], "zones": [], "review": {"lowConfidenceMargin": 8.0}}, [1000, 1400])


def marks_none():
    return Mark("none", "", 0.0, 0.0, 0.0)


def test_a_partial_second_fill_counts_when_it_fills_enough_of_the_circle(bench):
    """A pencil fill and one that covers nearly three quarters of its circle, drawn as sharply: both count, no flag. One
    covering half does not (owner, 22 December 2026: under 0.67 as filled is not an answer; from 7 November a half fill
    with sharp lines counted in pencil), in pencil or in pen."""
    template, clean, geo = bench
    g = geo["q11_20"]
    label = _block(template, "q11_20").rows[4][0].label
    try:
        for pen, seed, value, sweep, expected in ((False, 8, 95, 180, "A"), (True, 1, 30, 180, "A"), (False, 8, 95, 270, "AC"),
                                                  (True, 1, 30, 300, "AC")):
            cases.ROW_PEN[0] = pen  # the instrument of every drawing below
            rng = random.Random(seed)
            page = _answered_page(template, clean, geo, rng, skip={("q11_20", 4)})
            cases.full_fill(page, g.centre(4, 0), g, rng, value=value, scale=1.1)
            cases.partial_fill(page, g.centre(4, 2), g, rng, sweep)
            answers, stats, _normal = _read(template, page)
            assert answers[label] == expected and stats[label][4] is False and stats[label][6] is True, (pen, sweep, answers[label])
            _values, issues, _ = assemble_values(_meta(), answers, stats)
            assert not [item for item in issues if item["col"] == label]
    finally:
        cases.ROW_PEN[0] = None


def test_a_block_the_rules_cannot_judge_is_read_the_usual_way(bench):
    """A filled Absent bubble compared only with itself passed as blank (MBDL001: two such sheets)."""
    template, clean, geo = bench
    rng = random.Random(9)
    page = _answered_page(template, clean, geo, rng)
    absent = next(b for b in template.blocks if len(b.rows) == 1 and len(b.rows[0]) == 1)
    bubble = absent.rows[0][0]
    w, h = absent.bubble_size
    cases.full_fill(page, (bubble.x + w / 2, bubble.y + h / 2), geo["q1_10"], rng, value=40)
    answers, stats, normal = _read(template, page)
    assert answers[bubble.label] == normal["answers"][bubble.label] == bubble.value
    assert len(stats[bubble.label]) == 6  # the ordinary reading with its flags, not "decided"


def test_alike_blank_questions_are_never_unclear():
    meta = _questions()
    near = (0, 3.0, False, False, False, False)
    _values, issues, _ = assemble_values(meta, {}, {"F001": near, "F002": near + (False, True)})
    assert [(item["col"], item["code"]) for item in issues] == [("F001", "low_conf")]
