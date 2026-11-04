"""Reading inside the printed circle, faint marks, doubtful second marks (owner, 4 November 2026).

A drawer template's reading box is about 1.4x the printed circle, so the circle is under half of the box and a
fill moves the box's mean by less than half of its darkness. Drawer templates now read Flag if strong and
Decide's standard reading on the disc inside the printed line (``reading.DISC``), with distances divided by
DISC_MARGIN_SCALE so Unclear-mark sensitivity keeps its meaning. Decide's standard reading flags a visible faint
mark (an erasure beside the answer); its intelligent reading writes a second mark the rules left out though
nearly as dark as the answer with the answer, and a cross, and flags them (the checking team finds them in its ERP
by the number of letters); a question read blank whose bubbles are alike is never unclear; a block the rules
cannot judge (an Absent bubble, a two-option stream) is read the usual way, with its flags.
"""

from __future__ import annotations

import json
import random

import cv2
import numpy as np
import pytest

from src.engine import marks
from src.engine.decide import STROKE_FLOOR, Mark, _choose, _lighter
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


def test_a_doubtful_second_mark_is_written_with_the_rules_answer():
    """MBDL0010012 Q6 and Q12: a second fill left out though its ink is as dark as the answer's. MBDL0010344 Q16:
    "in the excel it should have been BC. So that it gets flagged in the ERP" (owner, 4 November 2026)."""
    fill, half = Mark("fill", "", 160.0, 160.0, 180.0), Mark("fill", "", 90.0, 150.0, 170.0)
    erased = Mark("fill", "", 40.0, 45.0, 70.0)
    loop = Mark("stroke", "drawn", 30.0, 90.0, 150.0)
    assert _lighter([fill, half, marks_none(), marks_none()], [True, False, False, False]) == [1]
    assert _lighter([fill, erased, marks_none(), marks_none()], [True, False, False, False]) == []  # erasure residue
    assert _lighter([fill, loop, marks_none(), marks_none()], [True, False, False, False]) == []  # a loop: the policy's
    assert _lighter([fill, half, marks_none(), marks_none()], [True, True, False, False]) == []  # both kept
    stats = {"F001": (2, 20.0, False, False, True, False, True, False, {"lighter": "B", "crossed": ""})}
    values, issues, _ = assemble_values(_questions(), {"F001": "AB"}, stats)
    assert values["F001"] == "AB"
    assert issues == [{"col": "F001", "code": "multi", "msg": "Multiple marks: AB; B is lighter and may have been erased"}]
    stats = {"F001": (3, 20.0, False, False, True, False, True, False, {"lighter": "BC", "crossed": "D"})}
    _values, issues, _ = assemble_values(_questions(), {"F001": "ABCD"}, stats)
    assert issues == [{"col": "F001", "code": "multi",
                       "msg": "Multiple marks: ABCD; B and C are lighter and may have been erased; D is crossed out"}]


def test_a_cross_counts_and_is_shown():
    """Owner, 4 November 2026: a crossed choice beside a filled answer is written with it (MBDL0010426 Q1: B filled,
    C crossed: BC), a lone cross is the answer (MBDL0011805 Q20), both flagged; a faint cross (eraser residue whose
    strokes happen to cross) is left out, as before."""
    fill = Mark("fill", "", 200.0, 200.0, 230.0)
    cross, faint = Mark("cancel", "", 60.0, 150.0, STROKE_FLOOR + 50), Mark("cancel", "", 20.0, 40.0, STROKE_FLOOR - 20)
    assert _choose([fill, cross, marks_none(), marks_none()]) == [True, True, False, False]
    assert _choose([fill, faint, marks_none(), marks_none()]) == [True, False, False, False]
    assert _choose([marks_none(), marks_none(), cross, marks_none()]) == [False, False, True, False]
    assert _choose([marks_none(), marks_none(), faint, marks_none()]) == [False] * 4
    stats = {"F001": (1, 20.0, False, False, True, False, True, False, {"lighter": "", "crossed": "C"})}
    _values, issues, _ = assemble_values(_questions(), {"F001": "C"}, stats)
    assert issues == [{"col": "F001", "code": "low_conf", "msg": "Unclear mark: C is crossed out; read as the answer"}]
    stats = {"F001": (2, 20.0, False, False, True, False, True, False, {"lighter": "", "crossed": "C"})}
    _values, issues, _ = assemble_values(_questions(), {"F001": "BC"}, stats)
    assert issues == [{"col": "F001", "code": "multi", "msg": "Multiple marks: BC; C is crossed out"}]


def test_an_x_drawn_over_a_mark_counts_and_a_faint_answer_does_not_hide_a_darker_one():
    """Owner's batches, 4 November 2026, every drawn mark left out beside an answer looked at: a circle with an X
    through it (MBDL0010443 Q29, MBDL0010765 Q22) counts as a cross; a loop, ring or arc beside a solid fill stays
    out (owner, 27 October 2026); beside a faint answer a darker drawn mark is written with it (MBDL0011819 Q15: a
    ring scribble in B beside a faint smudge in D read D)."""
    fill = Mark("fill", "", 243.0, 230.0, 248.0)
    crossed_circle = Mark("stroke", "drawn", 66.0, 134.0, 179.0, True)
    loop = Mark("stroke", "drawn", 55.0, 90.0, 150.0)
    assert _choose([fill, crossed_circle, marks_none(), marks_none()]) == [True, True, False, False]
    assert _choose([fill, loop, marks_none(), marks_none()]) == [True, False, False, False]
    assert _lighter([fill, loop, marks_none(), marks_none()], [True, False, False, False]) == []
    smudge, ring = Mark("fill", "", 35.0, 40.0, 46.0), Mark("stroke", "drawn", 71.0, 90.0, 108.0)
    chosen = _choose([marks_none(), ring, marks_none(), smudge])
    assert chosen == [False, False, False, True]
    assert _lighter([marks_none(), ring, marks_none(), smudge], chosen) == [1]


def _questions():
    from src.generic.fields import normalize_crator

    field = {"id": "q", "kind": "mcq", "name": "Q", "origin": [100, 200], "bubble": [20, 20], "rows": 2, "cols": 4,
             "labels": ["F001", "F002"], "colGap": 40, "rowGap": 40}
    return normalize_crator({"fields": [field], "zones": [], "review": {"lowConfidenceMargin": 8.0}}, [1000, 1400])


def marks_none():
    return Mark("none", "", 0.0, 0.0, 0.0)


def test_a_partial_second_fill_is_written_and_flagged_on_a_page(bench):
    template, clean, geo = bench
    rng = random.Random(8)
    page = _answered_page(template, clean, geo, rng, skip={("q11_20", 4)})
    g = geo["q11_20"]
    cases.full_fill(page, g.centre(4, 0), g, rng, value=30, scale=1.1)
    cases.partial_fill(page, g.centre(4, 2), g, rng)
    answers, stats, _normal = _read(template, page)
    label = _block(template, "q11_20").rows[4][0].label
    assert answers[label] == "AC" and stats[label][4] is True and stats[label][6] is True
    _values, issues, _ = assemble_values(_meta(), answers, stats)
    assert [(item["code"], item["msg"]) for item in issues if item["col"] == label] == [
        ("multi", "Multiple marks: AC; C is lighter and may have been erased")]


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
