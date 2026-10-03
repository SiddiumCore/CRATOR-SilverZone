"""Boxed-character ICR (src/generic/icr.py): accuracy, blanks, geometry, threads, speed, model integrity.

Synthetic sheets are rendered with ``src.tools.train_icr.render_comb_page``: a
printed comb on a template page, mapped to an "original scan" by a rotation /
scale / slight-perspective homography, blurred, noised and JPEG-compressed.
Handwriting comes from held-out EMNIST test glyphs (tests/test_icr_glyphs_data.py).
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
for _p in (str(REPO), str(Path(__file__).resolve().parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.generic import icr  # noqa: E402
from src.tools.train_icr import render_comb_page  # noqa: E402
import test_icr_glyphs_data as fixture  # noqa: E402

PAGE = (1240, 760)
RECT = (230, 380, 0, 52)  # x, y, width (auto), box height in template page px
MODELS = REPO / "src" / "generic" / "models"


@pytest.fixture(scope="module")
def reader():
    if not icr.BoxedIcr.available():
        pytest.fail("ICR model files are missing from src/generic/models")
    return icr.BoxedIcr.load()


@pytest.fixture(scope="module")
def glyphs():
    g, labels = fixture.load()
    order = np.random.default_rng(0).permutation(len(labels))  # the fixture is stored class by class
    digits = [(g[i], labels[i]) for i in order if labels[i].isdigit()]
    letters = [(g[i], labels[i]) for i in order if labels[i].isalpha()]
    return digits, letters


def _sheet(cells, seed, **kw):
    rng = np.random.default_rng(seed)
    kw.setdefault("dpi_scale", float(rng.uniform(1.3, 2.2)))
    kw.setdefault("rotation_deg", 3.0)
    kw.setdefault("page_size", PAGE)
    kw.setdefault("rect", RECT)
    return render_comb_page(cells, rng, **kw)


def _zone(rect, boxes, charset):
    return {"id": "z1", "kind": "icr", "name": "t", "rect": list(rect), "boxes": boxes, "charset": charset, "required": False}


def _read_many(reader, items, n_boxes, charset, seed0, **kw):
    ok = total = 0
    wrong = []
    for s in range(0, len(items) - n_boxes + 1, n_boxes):
        chunk = items[s : s + n_boxes]
        orig, p2o, rect = _sheet([g for g, _ in chunk], seed0 + s, contiguous=(s // n_boxes) % 2 == 0,
                                 line_gray=40.0 if (s // n_boxes) % 3 else 165.0, **kw)
        res = reader.read_zone(orig, p2o, _zone(rect, n_boxes, charset), list(PAGE))
        truth = "".join(c for _, c in chunk)
        for k, t in enumerate(truth):
            got = res["v"][k] if k < len(res["v"]) else ""
            total += 1
            ok += got == t
            if got != t:
                wrong.append((t, got))
    return ok / max(1, total), total, wrong


# ---------------------------------------------------------------------------
# accuracy on synthetic boxed sheets
# ---------------------------------------------------------------------------


def test_synthetic_boxed_digits_accuracy(reader, glyphs):
    digits, _ = glyphs
    acc, total, wrong = _read_many(reader, digits, 10, "digits", 100)
    assert total == 400
    assert acc >= 0.99, (acc, wrong)


def test_synthetic_boxed_letters_accuracy(reader, glyphs):
    _, letters = glyphs
    acc, total, wrong = _read_many(reader, letters, 8, "letters", 300)
    assert total == 416
    assert acc >= 0.95, (acc, wrong)


def test_synthetic_boxed_alnum_accuracy(reader, glyphs):
    digits, letters = glyphs
    mixed = [item for pair in zip(digits[::2], letters) for item in pair]
    acc, total, wrong = _read_many(reader, mixed, 8, "alnum", 500)
    # 36 classes include O/0, I/1, S/5, Z/2 look-alikes: lower bar by design
    assert acc >= 0.88, (acc, wrong)


# ---------------------------------------------------------------------------
# blanks, trimming, internal blanks
# ---------------------------------------------------------------------------


def test_all_blank_comb(reader):
    orig, p2o, rect = _sheet([None] * 10, 1)
    res = reader.read_zone(orig, p2o, _zone(rect, 10, "digits"), list(PAGE))
    assert res["blank"] is True and res["v"] == "" and res["low"] is False and res["chars"] == []


def test_leading_trailing_blanks_trimmed_and_internal_question_mark(reader, glyphs):
    digits, _ = glyphs
    cells = [None, digits[0][0], digits[45][0], None, digits[90][0], digits[130][0], None, None]
    truth = digits[0][1] + digits[45][1] + "?" + digits[90][1] + digits[130][1]
    orig, p2o, rect = _sheet(cells, 2)
    res = reader.read_zone(orig, p2o, _zone(rect, 8, "digits"), list(PAGE))
    assert res["v"] == truth
    assert res["low"] is True  # an internal blank in a digit field always needs review
    assert res["blank"] is False
    assert [c["c"] for c in res["chars"]] == list(truth)
    assert res["conf"] == min(c["p"] for c in res["chars"])


def test_internal_blank_is_space_for_letters(reader, glyphs):
    _, letters = glyphs
    cells = [letters[0][0], letters[20][0], None, letters[40][0], letters[60][0]]
    orig, p2o, rect = _sheet(cells, 3)
    res = reader.read_zone(orig, p2o, _zone(rect, 5, "letters"), list(PAGE))
    assert res["v"][2] == " " and len(res["v"]) == 5
    assert res["v"].replace(" ", "") == "".join(letters[i][1] for i in (0, 20, 40, 60))


# ---------------------------------------------------------------------------
# geometry: misregistration, rotation/scale, border remnants
# ---------------------------------------------------------------------------


def test_misregistered_zone_and_border_remnants(reader, glyphs):
    """Zone rect offset by up to ~12 % of a box: the printed borders are re-located and
    their remnants never become characters."""
    digits, _ = glyphs
    errors = 0
    total = 0
    for k, (dx, dy) in enumerate([(-6, 0), (6, 0), (0, -5), (0, 5), (5, 4), (-5, -4)]):
        chunk = digits[k * 10 : k * 10 + 10]
        orig, p2o, rect = _sheet([g for g, _ in chunk], 40 + k)
        moved = [rect[0] + dx, rect[1] + dy, rect[2], rect[3]]
        res = reader.read_zone(orig, p2o, _zone(moved, 10, "digits"), list(PAGE))
        truth = "".join(c for _, c in chunk)
        total += len(truth)
        errors += sum(1 for a, b in zip(res["v"].ljust(10), truth) if a != b)
    assert errors / total <= 0.03, errors


def test_rotation_and_scale_through_page_to_original(reader, glyphs):
    """A strongly rotated, high-resolution 'scan': geometry comes only from page_to_original."""
    digits, _ = glyphs
    chunk = digits[200:210]
    for seed, (angle, scale) in enumerate([(5.0, 2.4), (-5.0, 1.25)]):
        rng = np.random.default_rng(900 + seed)
        orig, p2o, rect = render_comb_page([g for g, _ in chunk], rng, dpi_scale=scale, angle_deg=angle,
                                           page_size=PAGE, rect=RECT)
        gray, nominal = icr.crop_comb(orig, p2o, rect, 10)
        layout = icr.segment_comb(gray, 10, nominal)
        assert layout.found >= 9  # printed borders located despite rotation/scale
        res = reader.read_zone(orig, p2o, _zone(rect, 10, "digits"), list(PAGE))
        truth = "".join(c for _, c in chunk)
        assert sum(a == b for a, b in zip(res["v"], truth)) >= 9, (res["v"], truth)


def test_border_fragments_alone_are_blank():
    """Cells that contain only pieces of printed borders / guide lines read as blank."""
    rng = np.random.default_rng(7)
    h, w = 60, 300
    img = np.full((h, w), 235, np.uint8)
    for k in range(6):  # contiguous comb, 5 boxes, thick black borders
        cv2.line(img, (20 + k * 52, 10), (20 + k * 52, 50), 30, 3)
    cv2.line(img, (20, 10), (280, 10), 30, 3)
    cv2.line(img, (20, 50), (280, 50), 30, 3)
    for x in range(20, 280, 9):  # faint dotted guide line through the boxes
        cv2.line(img, (x, 38), (x + 4, 38), 170, 1)
    img = cv2.GaussianBlur(img, (0, 0), 0.7)
    img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
    for offset in (-6, 0, 6):  # misregistered nominal rects push border pieces into the cells
        glyphs_, _, _ = icr.extract_glyphs(img, 5, (20 + offset, 10 + offset / 2, 280 + offset, 50 + offset / 2))
        assert all(g is None for g in glyphs_), offset


def test_comb_outside_the_page_frame(reader, glyphs):
    """Zones below the marker frame (y > page height) are not clipped away."""
    digits, _ = glyphs
    chunk = digits[300:308]
    rng = np.random.default_rng(11)
    orig, p2o, rect = render_comb_page([g for g, _ in chunk], rng, dpi_scale=1.5, rotation_deg=1.0,
                                       page_size=(1240, 760), rect=(230, 700, 0, 52))
    res = reader.read_zone(orig, p2o, _zone(rect, 8, "digits"), [1240, 720])  # rect extends past the frame
    truth = "".join(c for _, c in chunk)
    assert len(res["v"]) == 8 and sum(a == b for a, b in zip(res["v"], truth)) >= 7, (res["v"], truth)


# ---------------------------------------------------------------------------
# confidence, robustness
# ---------------------------------------------------------------------------


def test_low_confidence_flag_and_conf_value():
    probs = np.full((3, 10), 0.01, np.float32)
    probs[0, 3], probs[1, 7], probs[2, 1] = 0.91, 0.97, 0.62
    res = icr.compose_result(probs, [True, True, True], "digits")
    assert res["v"] == "371" and res["low"] is True and res["conf"] == pytest.approx(0.62, abs=1e-4)
    probs[2, 1] = 0.95
    res = icr.compose_result(probs, [True, True, True], "digits")
    assert res["low"] is False and res["conf"] == pytest.approx(0.91, abs=1e-4)


def test_out_of_charset_glyphs_are_flagged(reader, glyphs):
    """Letters written in a digits comb (no digit look-alikes) must mostly go to review."""
    _, letters = glyphs
    foreign = [(g, c) for g, c in letters if c in "CEFHKMNPRUVWXY"][:64]
    flagged = total = 0
    for s in range(0, len(foreign), 8):
        chunk = foreign[s : s + 8]
        orig, p2o, rect = _sheet([g for g, _ in chunk], 700 + s)
        res = reader.read_zone(orig, p2o, _zone(rect, len(chunk), "digits"), list(PAGE))
        flagged += sum(1 for c in res["chars"] if c["p"] < icr.LOW_CONFIDENCE)
        total += len(chunk)
    assert flagged / total >= 0.70, (flagged, total)  # measured 56/64 = 0.875


def test_bad_zone_never_raises(reader):
    res = reader.read_zone(np.zeros((10, 10), np.uint8), np.eye(3), {"rect": [0, 0, 1, 1], "boxes": 3}, [100, 100])
    assert isinstance(res, dict) and res["v"] == ""


# ---------------------------------------------------------------------------
# threads + speed
# ---------------------------------------------------------------------------


def _sample_zones(glyphs, n_sheets=16):
    digits, _ = glyphs
    zones = []
    for s in range(n_sheets):
        chunk = digits[(s * 10) % 390 : (s * 10) % 390 + 10]
        orig, p2o, rect = _sheet([g for g, _ in chunk], 600 + s)
        zones.append((orig, p2o, _zone(rect, 10, "digits")))
    return zones


def test_thread_safety_one_reader_per_thread(glyphs):
    zones = _sample_zones(glyphs)
    single = icr.BoxedIcr.load()
    expected = [json.dumps(single.read_zone(o, m, z, list(PAGE)), sort_keys=True) for o, m, z in zones]
    results = {}
    errors = []

    def worker(tid):
        try:
            own = icr.BoxedIcr.load()  # the runner keeps one per thread (threading.local)
            for _rep in range(3):
                for i, (o, m, z) in enumerate(zones):
                    out = json.dumps(own.read_zone(o, m, z, list(PAGE)), sort_keys=True)
                    results.setdefault((tid, i), set()).add(out)
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(t,)) for t in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    for (tid, i), outs in results.items():
        assert outs == {expected[i]}, (tid, i)


def test_performance_per_character(glyphs):
    zones = _sample_zones(glyphs, 12)
    reader = icr.BoxedIcr.load()
    cv2.setNumThreads(1)
    for o, m, z in zones:  # warm-up (net load)
        reader.read_zone(o, m, z, list(PAGE))
    best = []
    for o, m, z in zones:
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            reader.read_zone(o, m, z, list(PAGE))
            times.append(time.perf_counter() - t0)
        best.append(min(times) / z["boxes"])
    per_char_ms = 1000.0 * float(np.median(best))
    # measured ~0.3 ms/char on an i7-14700K; generous bound for slower / busy machines
    assert per_char_ms < 1.5, per_char_ms


# ---------------------------------------------------------------------------
# model files
# ---------------------------------------------------------------------------


def test_model_files_match_models_md():
    text = (MODELS / "MODELS.md").read_text(encoding="utf-8")
    listed = dict(re.findall(r"`([\w./-]+\.(?:onnx|txt))`\s*\|[^|\n]*\|\s*`([0-9a-f]{64})`", text))
    files = [p for p in MODELS.rglob("*") if p.suffix in (".onnx", ".txt")]
    assert files, "no model files"
    for path in files:
        rel = path.relative_to(MODELS).as_posix()
        assert rel in listed, f"{rel} not documented in MODELS.md"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == listed[rel], f"{rel}: sha256 {digest} != MODELS.md {listed[rel]}"
    for name in icr.MODEL_FILES.values():
        assert (MODELS / name).is_file()


def test_models_load_in_cv2_dnn():
    reader = icr.BoxedIcr.load()
    for charset, classes in icr.CLASSES.items():
        p = reader.classify([np.zeros((28, 28), np.uint8)], charset)
        assert p.shape == (1, len(classes)) and abs(float(p.sum()) - 1.0) < 1e-4
