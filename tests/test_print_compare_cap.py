"""The comparison made cheaper without changing one verdict (WP-F cap study, src/generic/print_compare.py and
print_library.py): ``same_print`` (the answer at the first difference that is not 0), ``_joined`` with one integer key per
pair of pieces, ``with_streaks`` (a box made ready once), what a box's comparisons share (``_new_part``) and the verdicts
remembered for a box (``print_library.match``). Each against the code it replaces, on invented prints and generated
pictures only."""

from __future__ import annotations

import itertools
from typing import Dict

import cv2
import numpy as np
import pytest

from src.generic import print_compare as pc
from src.generic import print_library as pl
from tests.test_print_compare import BIG, CODE, INKS, TITLE, _changes, _no_ink_changes, render, rescan


def _old_joined(new_any: np.ndarray, ex_any: np.ndarray) -> int:
    """``_joined`` as it was (cdf0c7d): a row-wise unique of the (new piece, stored piece) pairs."""
    n_ex, ex_lab, ex_st, _ = cv2.connectedComponentsWithStats(ex_any.astype(np.uint8), 8)
    if n_ex <= 2:
        return 0
    _n_new, new_lab = cv2.connectedComponents(new_any.astype(np.uint8), 8)
    both = (ex_lab > 0) & (new_lab > 0)
    if not both.any():
        return 0
    pairs = np.stack([new_lab[both], ex_lab[both]], axis=1)
    uniq, counts = np.unique(pairs, axis=0, return_counts=True)
    areas = ex_st[:, cv2.CC_STAT_AREA]
    covered: Dict[int, int] = {}
    for (nl, el), c in zip(uniq.tolist(), counts.tolist()):
        if areas[el] >= pc.JOIN_MIN and c >= pc.JOIN_SHARE * areas[el]:
            covered[nl] = covered.get(nl, 0) + 1
    return int(sum(k - 1 for k in covered.values() if k > 1))


def _fresh(img: np.ndarray, streaks=None) -> Dict:
    return pc.prepare(img, streaks)


def _equal(a: Dict, b: Dict) -> bool:
    keys = set(a) - {pc.NEW_PARTS, pc.SAME_MEMO}
    if keys != set(b) - {pc.NEW_PARTS, pc.SAME_MEMO}:
        return False
    for k in keys:
        x, y = a[k], b[k]
        if isinstance(x, np.ndarray) or isinstance(y, np.ndarray):
            if x is None or y is None or x.dtype != y.dtype or x.shape != y.shape or not np.array_equal(x, y):
                return False
        elif x != y:
            return False
    return True


def _pairs():
    """(new picture, stored picture): re-scans of the same print, other prints, and every change a person makes."""
    out = []
    for text, style in (("006", BIG), ("A", BIG), ("12", BIG), ("Q7", CODE), ("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)):
        paper = render(text, style)
        stored = rescan(paper, 1)
        out += [(rescan(paper, seed), stored) for seed in (2, 3, 4)]
        for ink in ("black", "pencil", "faint_pencil"):
            out += [(rescan(changed, 7), stored) for _name, changed in _changes(paper, INKS[ink])[::3]]
        out += [(rescan(changed, 8), stored) for _name, changed in _no_ink_changes(paper)]
    out += [(rescan(render("008", BIG), 5), rescan(render("006", BIG), 1)),
            (rescan(render("ZOLVIC-BRANDLE OLYMPIAD OF TESTING", TITLE), 3), rescan(render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE), 1)),
            (np.full((60, 120), 250, np.uint8), rescan(render("006", BIG), 1))]
    return out


PAIRS = _pairs()


def test_same_print_is_same_of_compare_on_every_kind_of_pair():
    verdicts = []
    for a, b in PAIRS:
        ex = pc.kept(_fresh(b))
        want = pc.same(pc.compare(_fresh(a), ex))
        assert pc.same_print(_fresh(a), ex) == want
        verdicts.append(want)
    assert any(verdicts) and not all(verdicts)  # both answers met


def test_a_box_compared_again_gives_the_same_dict_as_a_box_made_fresh():
    """What a box's comparisons share (``_new_part``) is made at its first comparison: later comparisons with other
    prints, and full comparisons after early ones, give exactly what a fresh box gives."""
    stored = [pc.kept(_fresh(b)) for _a, b in PAIRS[::20]]
    shared = 0
    for a, _b in PAIRS[::6]:
        box = _fresh(a)
        for ex in stored:
            pc.same_print(box, ex)  # parts made on an early answer
            got = pc.compare(box, ex)
            assert got == pc.compare(_fresh(a), ex)
            shared += got is not None
        assert pc.NEW_PARTS in box or not any(pc.compare(box, ex) for ex in stored)
    assert shared > 20


@pytest.mark.parametrize("forced", ["extra", "missing", "darker", "lighter", "joined", None])
def test_the_early_answer_is_no_whichever_difference_is_not_0(monkeypatch, forced):
    """Each difference forced to be the only one not 0 (the others 0): the answer is "not the same" at that one,
    whatever its place in the order; with all five 0 it is "the same". The verdict is the five tests together, so the
    order they are made in cannot change it."""
    order = ["extra", "missing", "darker", "lighter"]
    calls = {"n": 0}

    def pieces(_mask):
        calls["n"] += 1
        return 5 if forced in order and order.index(forced) == calls["n"] - 1 else 0

    monkeypatch.setattr(pc, "_pieces", pieces)
    monkeypatch.setattr(pc, "_joined", lambda *_a: 3 if forced == "joined" else 0)
    paper = render("006", BIG)
    new, ex = _fresh(rescan(paper, 2)), pc.kept(_fresh(rescan(paper, 1)))
    calls["n"] = 0
    full = pc.compare(new, ex)
    assert [k for k in pc.KEYS if full[k]] == ([forced] if forced else [])
    calls["n"] = 0
    assert pc.same_print(new, ex) is (forced is None)
    for perm in itertools.permutations(pc.KEYS):  # the answer read in any order of the five
        assert next((False for k in perm if full[k]), True) is (forced is None)


def test_with_streaks_is_prepare_with_them():
    rng = np.random.default_rng(5)
    crops = [rescan(render(t, s), seed) for t, s in (("006", BIG), ("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE), ("Q7", CODE))
             for seed in (1, 2)] + [np.full((60, 120), 250, np.uint8)]
    for crop in crops:
        w = crop.shape[1]
        for lines in (None, np.zeros(w, bool), rng.random(w) < 0.05, rng.random(w) < 0.5, np.ones(w, bool),
                      rng.random(w + 3) < 0.5, list((rng.random(w) < 0.1).astype(int))):
            base = _fresh(crop)
            base[pc.SAME_MEMO] = {1: True}  # a verdict for the box without streaks
            got = pc.with_streaks(base, lines)
            assert _equal(got, _fresh(crop, lines))
            assert pc.SAME_MEMO not in got  # its verdicts are its own


def test_joined_counts_as_before():
    rng = np.random.default_rng(11)
    checked = 0
    for _ in range(300):
        h, w = int(rng.integers(5, 70)), int(rng.integers(5, 820))
        ex = (rng.random((h, w)) < rng.uniform(0.02, 0.5)).astype(np.uint8)
        ex = cv2.dilate(ex, np.ones((int(rng.integers(1, 4)), int(rng.integers(1, 4))), np.uint8))
        new = np.roll(ex, (int(rng.integers(-2, 3)), int(rng.integers(-3, 4))), axis=(0, 1)) | (rng.random((h, w)) < 0.03)
        new = cv2.dilate(new.astype(np.uint8), np.ones((1, int(rng.integers(1, 5))), np.uint8))
        assert pc._joined(new, ex) == _old_joined(new, ex)
        checked += 1
    for a, b in PAIRS:  # pieces of real-looking print, the new box's ink against the stored one's
        na, nb = _fresh(a), _fresh(b)
        if na["any"].shape == nb["any"].shape:
            assert pc._joined(na["any"], nb["any"]) == _old_joined(na["any"], nb["any"])
            assert pc._joined(nb["any"], na["any"]) == _old_joined(nb["any"], na["any"])
            checked += 1
    for ex in (np.zeros((8, 8), np.uint8), np.ones((8, 8), np.uint8)):  # no piece, one piece: 0 both ways
        assert pc._joined(ex, ex) == _old_joined(ex, ex) == 0
    assert checked > 300


def test_a_stored_print_keeps_neither_shared_parts_nor_verdicts():
    box = _fresh(rescan(render("006", BIG), 2))
    pc.same_print(box, pc.kept(_fresh(rescan(render("006", BIG), 1))))
    box[pc.SAME_MEMO] = {7: True}
    stored = pc.kept(box)
    assert pc.NEW_PARTS not in stored and pc.SAME_MEMO not in stored and "streaks" not in stored


def test_a_verdict_is_remembered_per_box_and_print(monkeypatch):
    """``match`` asks each print once per box (decide, then learn with the same box): the second match takes the
    remembered verdicts and finds the same print; another box is compared afresh."""
    lib = pl.PrintLibrary(["Class_Printed"])
    paper = render("006", BIG)
    for seed in (1, 9):
        lib.learn("Class_Printed", _fresh(rescan(paper, seed)), "006", None)
    lib.learn("Class_Printed", _fresh(rescan(render("008", BIG), 1)), "008", None)
    asked = []
    real = pc.same_print
    monkeypatch.setattr(pc, "same_print", lambda a, b: asked.append(1) or real(a, b))
    box = _fresh(rescan(paper, 4))
    first = lib.match("Class_Printed", box)
    n = len(asked)
    assert first is not None and n >= 1
    assert lib.match("Class_Printed", box) is first and len(asked) == n  # remembered
    other = _fresh(rescan(paper, 5))
    assert lib.match("Class_Printed", other) is not None and len(asked) > n  # a new box is compared
