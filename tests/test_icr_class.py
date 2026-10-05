"""The class reader (ICR zone with Expected value "Class", src/generic/icr.py read_class).

A one-box zone where students write their class as 4, 04, 12, IV, IX or 4A is
read as a whole and normalised to the class number ("4"). The tokens below
are composed from the held-out EMNIST test glyphs of tests/test_icr_glyphs_data
(digits and the letters I, V, X, A) and drawn into a printed box, so the
model has never seen them.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.generic import fields, icr  # noqa: E402
from src.generic.assemble import _icr_reasons  # noqa: E402
import test_icr_glyphs_data as fixture  # noqa: E402

ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII"}


@pytest.fixture(scope="module")
def glyphs():
    images, labels = fixture.load()
    by_char = {}
    for image, label in zip(images, labels):
        by_char.setdefault(label, []).append(image)
    return by_char


def _token(text: str, glyphs, rng) -> np.ndarray:
    """Characters side by side (ink bright, 0..1)."""
    parts = []
    for ch in text:
        g = glyphs[ch][int(rng.integers(len(glyphs[ch])))].astype(np.float32) / 255.0
        ys, xs = np.nonzero(g > 0.15)
        parts.append(g[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1])
    height = max(p.shape[0] for p in parts)
    row = [np.pad(p, ((height - p.shape[0], 0), (2, 2))) for p in parts]
    return np.hstack(row)


def _box(token: np.ndarray, rng, box=(60, 50)) -> tuple:
    """The token written in a printed box on a scanned page: (gray, nominal rect)."""
    bw, bh = box
    page = np.full((bh + 40, bw + 40), 245.0, np.float32)
    cv2.rectangle(page, (20, 20), (20 + bw, 20 + bh), 90.0, 2)
    th, tw = token.shape
    s = min(0.7 * bh / th, 0.85 * bw / tw)
    ink = cv2.resize(token, (max(1, int(tw * s)), max(1, int(th * s))), interpolation=cv2.INTER_AREA)
    ink = cv2.dilate(ink, np.ones((2, 2), np.uint8)) if rng.random() < 0.5 else ink
    y0 = 20 + (bh - ink.shape[0]) // 2
    x0 = 20 + (bw - ink.shape[1]) // 2
    region = page[y0: y0 + ink.shape[0], x0: x0 + ink.shape[1]]
    region[:] = region * (1 - ink) + 40.0 * ink
    page = cv2.GaussianBlur(page, (0, 0), 0.6) + rng.normal(0, 2.0, page.shape)
    return np.clip(page, 0, 255).astype(np.uint8), (20.0, 20.0, 20.0 + bw, 20.0 + bh)


def test_class_reader_reads_digits_roman_numerals_and_sections(glyphs):
    reader = icr.BoxedIcr.load()
    rng = np.random.default_rng(20261006)
    cases = []
    for value in range(1, 13):
        cases += [(str(value), value), (ROMAN[value], value)]
        if value < 10:
            cases += [("0" + str(value), value), (str(value) + "A", value)]
    right = 0
    unsure_wrong = 0
    confident_wrong = []
    for text, value in cases * 2:
        gray, nominal = _box(_token(text, glyphs, rng), rng)
        result = reader.read_crop(gray, 1, nominal, "digits", "class")
        assert not result["blank"], text
        if result["v"] == str(value):
            right += 1
        elif result["why"]:
            unsure_wrong += 1
        else:
            confident_wrong.append((text, result["v"], result["conf"]))
    total = len(cases) * 2
    assert right / total >= 0.85, (right, total, confident_wrong)
    # A wrong class is almost never accepted silently.
    assert len(confident_wrong) <= 0.03 * total, confident_wrong


def test_an_empty_class_box_is_blank_and_a_class_needs_one_box(glyphs):
    reader = icr.BoxedIcr.load()
    rng = np.random.default_rng(3)
    empty, nominal = _box(np.zeros((10, 10), np.float32), rng)
    blank = reader.read_crop(empty, 1, nominal, "digits", "class")
    assert blank["blank"] and blank["v"] == "" and blank["why"] == []
    # Two boxes with "class" set: read box by box as any value (the editor says a class is one box).
    gray, nominal = _box(_token("7", glyphs, rng), rng, box=(100, 50))
    two = reader.read_crop(gray, 2, nominal, "digits", "class")
    assert "chars" in two and all(len(c["c"]) == 1 for c in two["chars"])


def test_a_shaded_comb_is_never_a_silent_blank(glyphs):
    """Digits written in grey-shaded boxes: the faint-stroke step must not take the shading for ink."""
    reader = icr.BoxedIcr.load()
    rng = np.random.default_rng(11)
    box, gap, boxes = 40, 6, 10
    for shade in (150, 170, 200):
        page = np.full((box + 40, boxes * (box + gap) + 40), 255.0, np.float32)
        for k in range(boxes):
            x0 = 20 + k * (box + gap)
            page[20:20 + box, x0:x0 + box] = shade
            cv2.rectangle(page, (x0, 20), (x0 + box, 20 + box), 60.0, 1)
            g = glyphs[str(k)][int(rng.integers(len(glyphs[str(k)])))].astype(np.float32) / 255.0
            ink = cv2.resize(g, (28, 28), interpolation=cv2.INTER_AREA)
            region = page[26:54, x0 + 6:x0 + 34]
            region[:] = region * (1 - ink) + 20.0 * ink
        gray = np.clip(page, 0, 255).astype(np.uint8)
        nominal = (20.0, 20.0, 20.0 + boxes * (box + gap) - gap, 20.0 + box)
        result = reader.read_crop(gray, boxes, nominal, "digits", "full")
        assert not result["blank"], shade
        assert result["v"] == "0123456789" or result["why"], (shade, result["v"])


def test_unsure_class_reasons_follow_flag_unclear(glyphs):
    zone = {"kind": "icr", "name": "Class", "boxes": 1, "format": "class"}
    unsure = {"v": "4", "low": True, "conf": 0.5, "chars": [{"c": "4", "p": 0.5}], "blank": False, "why": [["icr_low", "class 4 or 9"]]}
    assert _icr_reasons(zone, unsure) == [("icr_low", "class 4 or 9")]
    assert _icr_reasons(dict(zone, flagUnclear=False), unsure) == []


def test_templates_accept_the_class_value_and_the_same_on_every_sheet_option():
    meta = {"name": "T", "fields": [], "zones": [
        {"id": "z1", "kind": "icr", "name": "Class", "rect": [10, 10, 50, 40], "boxes": 1, "charset": "digits", "format": "class"},
        {"id": "z2", "kind": "icr", "name": "Exam date", "rect": [10, 60, 300, 40], "boxes": 8, "charset": "digits",
         "format": "date-dmy", "same": True},
        {"id": "z3", "kind": "icr", "name": "Mobile", "rect": [10, 110, 300, 40], "boxes": 10, "same": False},
    ]}
    normal = fields.normalize_crator(meta, [1000, 1400])
    zones = {zone["name"]: zone for zone in normal["zones"]}
    assert zones["Class"]["format"] == "class" and "same" not in zones["Class"]
    assert zones["Exam date"]["same"] is True
    assert "same" not in zones["Mobile"]  # stored only when on: older templates stay byte for byte
    assert fields.same_value_columns(normal) == ["Exam date"]
