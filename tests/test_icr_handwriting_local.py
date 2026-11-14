"""Free-text handwriting engine (src/generic/handwriting_local.py).

Pure-python parts (charset-restricted CTC decoding, e-mail / digit post-fixes)
are tested without the model; recognition tests are skipped cleanly when
onnxruntime or the PP-OCR model files are absent.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.generic import handwriting_local as hw  # noqa: E402

needs_model = pytest.mark.skipif(not hw.available(), reason="onnxruntime or the PP-OCR model is not installed")


# ---------------------------------------------------------------------------
# decoding + post-fixes (no model needed)
# ---------------------------------------------------------------------------

VOCAB = ["<blank>"] + list("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ@._-+(") + [" "]


def _frames(seq, p=0.9):
    """One-hot-ish CTC frames spelling ``seq`` (each char followed by a blank)."""
    rows = []
    for ch in seq:
        row = np.full(len(VOCAB), (1 - p) / (len(VOCAB) - 1), np.float32)
        row[VOCAB.index(ch)] = p
        rows.append(row)
        blank = np.full(len(VOCAB), 0.01 / (len(VOCAB) - 1), np.float32)
        blank[0] = 0.99
        rows.append(blank)
    return np.stack(rows)


def test_digits_charset_folds_lookalikes():
    table = hw._charset_table(VOCAB, "digits")
    text, probs = hw.ctc_decode(_frames("9O8lZS"), table)
    assert text == "908125"
    assert len(probs) == 6 and min(probs) > 0.8


def test_email_charset_lowercases_and_drops_disallowed():
    table = hw._charset_table(VOCAB, "email")
    text, _ = hw.ctc_decode(_frames("Ab(c@X.com"), table)
    assert "(" not in text and text.startswith("ab") and "@x.com" in text


def test_name_charset_has_no_digits():
    table = hw._charset_table(VOCAB, "name")
    frames = _frames("Jo5h")
    frames[4, VOCAB.index("S")] = 0.08  # the model's runner-up for the "5" frame
    text, probs = hw.ctc_decode(frames, table)
    assert text == "JoSh"
    assert min(probs) < 0.5  # a forced substitution is low-confidence -> flagged for review


def test_email_fixups():
    assert hw.fix_email("kritisingh98@gmail lom") == "kritisingh98@gmail.com"
    assert hw.fix_email("kritisingh98@gmail(om") == "kritisingh98@gmail.com"
    assert hw.fix_email("ravi.kumar@gmailcom") == "ravi.kumar@gmail.com"
    assert hw.fix_email("ravi kumar12 @ yahoo.co.in") == "ravikumar12@yahoo.co.in"
    assert hw.fix_email("anu12agmail.com") == "anu12@gmail.com"
    assert hw.fix_email("a@b@gmial.com") == "ab@gmail.com"
    assert hw.fix_email("someone@company.org") == "someone@company.org"  # unknown domains are left alone


def test_digit_fixups():
    assert hw.fix_digits("98 765-43210") == "9876543210"
    assert hw.fix_digits("+91 98765+43210") == "+919876543210"


def test_available_is_false_for_missing_model(tmp_path):
    assert hw.available(tmp_path) is False


def _scripted_reader(monkeypatch, decoded):
    """A reader whose recogniser returns ``decoded`` (text, per-char probs) for one inked line."""
    monkeypatch.setattr(hw, "clean_crop", lambda crop, _analysis=None: ([crop], True))
    reader = hw.LocalTextReader.__new__(hw.LocalTextReader)
    reader.recognise_lines = lambda lines, charsets: [decoded]
    return reader


def test_word_gaps_and_initial_dots_do_not_flag_a_name(monkeypatch):
    # Owner's EBSR batch: "KASHVI M" had every letter >= 0.999 and the gap at 0.517.
    crop = np.zeros((10, 10), np.uint8)
    reader = _scripted_reader(monkeypatch, ("KASHVI M", [0.999] * 6 + [0.517] + [0.999]))
    res = reader.read([crop], ["name"])[0]
    assert res["text"] == "KASHVI M" and res["low"] is False and res["conf"] == 0.999
    reader = _scripted_reader(monkeypatch, ("SHOURYA.B.S", [0.99] * 7 + [0.673, 0.99, 0.571, 0.99]))
    assert reader.read([crop], ["name"])[0]["low"] is False


def test_unsure_letter_still_flags(monkeypatch):
    crop = np.zeros((10, 10), np.uint8)
    # "SAKSHI" read as "SARSHI": the substituted letter is unsure.
    reader = _scripted_reader(monkeypatch, ("SARSHI SAUMYA", [0.99, 0.99, 0.537] + [0.99] * 10))
    res = reader.read([crop], ["name"])[0]
    assert res["low"] is True and res["conf"] == 0.537
    # In an e-mail the dots matter: only the gap is ignored there.
    reader = _scripted_reader(monkeypatch, ("a.b@x.com", [0.99, 0.5] + [0.99] * 7))
    assert reader.read([crop], ["email"])[0]["low"] is True
    # Only separators read from real ink: nothing usable, so it is unclear.
    reader = _scripted_reader(monkeypatch, ("-", [0.99]))
    res = reader.read([crop], ["name"])[0]
    assert res["text"] == "" and res["low"] is True


# ---------------------------------------------------------------------------
# recognition (model required)
# ---------------------------------------------------------------------------


def _field(text, font=cv2.FONT_HERSHEY_SIMPLEX, scale=1.4, thick=2, box=True, seed=0, extra_line=None):
    rng = np.random.default_rng(seed)
    (w, h), base = cv2.getTextSize(text, font, scale, thick)
    lines = [text] + ([extra_line] if extra_line else [])
    H = (h + base + 16) * len(lines) + 24
    W = max(w, cv2.getTextSize(extra_line or "", font, scale, thick)[0][0]) + 60
    img = np.full((H, W), 238, np.uint8)
    for k, line in enumerate(lines):
        cv2.putText(img, line, (30, 14 + (k + 1) * (h + base + 8)), font, scale, 40, thick, cv2.LINE_AA)
    if box:
        cv2.rectangle(img, (4, 4), (W - 5, H - 5), 150, 2)  # printed (pink-grey) field box
    M = cv2.getRotationMatrix2D((W / 2, H / 2), float(rng.uniform(-1.5, 1.5)), 1.0)
    img = cv2.warpAffine(img, M, (W, H), borderValue=238)
    img = cv2.GaussianBlur(img, (0, 0), 0.6)
    img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)


@pytest.fixture(scope="module")
def reader():
    return hw.LocalTextReader.load()


def _cer(pred, truth):
    a, b = pred.replace(" ", ""), truth.replace(" ", "")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] / max(1, len(b))


@needs_model
def test_rendered_lines_digits_and_email(reader):
    cases = [
        ("9876543210", "digits", cv2.FONT_HERSHEY_SIMPLEX),
        ("7012 345 689", "digits", cv2.FONT_HERSHEY_PLAIN),
        ("ravi.kumar12@gmail.com", "email", cv2.FONT_HERSHEY_SIMPLEX),
        ("meena_rao@yahoo.co.in", "email", cv2.FONT_HERSHEY_DUPLEX),
        ("Sunita Sharma", "name", cv2.FONT_HERSHEY_SIMPLEX),
        ("arjun2011", "alnum", cv2.FONT_HERSHEY_SIMPLEX),
    ]
    crops = [_field(t, font=f, seed=i) for i, (t, _, f) in enumerate(cases)]
    results = reader.read(crops, [c for _, c, _ in cases])
    for (truth, charset, _), res in zip(cases, results):
        expected = truth.replace(" ", "") if charset in ("digits", "email", "alnum") else truth
        assert _cer(res["text"], expected) <= 0.1, (truth, res)
        assert res["blank"] is False
    assert results[0]["text"] == "9876543210" and results[0]["low"] is False


@needs_model
def test_charset_restriction_on_real_model(reader):
    crop = _field("O1Z345 67B9", font=cv2.FONT_HERSHEY_SIMPLEX, seed=3)
    digits = reader.read([crop], ["digits"])[0]["text"]
    assert digits.isdigit() and len(digits) >= 9
    text = reader.read([crop], ["text"])[0]["text"]
    assert any(c.isalpha() for c in text)  # unrestricted decoding keeps the letters


@needs_model
def test_blank_field_and_border_only(reader):
    empty = np.full((60, 400), 240, np.uint8)
    boxed = empty.copy()
    cv2.rectangle(boxed, (3, 3), (396, 56), 120, 2)
    cv2.line(boxed, (10, 45), (390, 45), 170, 1)  # underline / guide line
    res = reader.read([empty, boxed], ["text", "name"])
    for r in res:
        assert r["blank"] is True and r["text"] == "" and r["low"] is False


@needs_model
def test_multiline_field_is_joined(reader):
    crop = _field("Flat 12 Lake View", extra_line="Pune 411001", seed=5)
    text = reader.read([crop], ["text"])[0]["text"]
    assert "Lake" in text and "411001" in text.replace(" ", "")
    assert text.find("Lake") < text.find("Pune")  # lines read top to bottom, joined by a space


@needs_model
def test_low_flag_when_unsure(reader):
    rng = np.random.default_rng(1)
    scribble = np.full((60, 300), 240, np.uint8)
    pts = np.cumsum(rng.normal(0, 6, (40, 2)), axis=0) + [150, 30]
    cv2.polylines(scribble, [pts.astype(np.int32)], False, 40, 2)
    res = reader.read([scribble], ["email"])[0]
    assert res["low"] is True


@needs_model
def test_line_latency(reader):
    crops = [_field("9876543210", seed=s) for s in range(8)]
    reader.read(crops, ["digits"] * 8)
    t0 = time.perf_counter()
    reader.read(crops, ["digits"] * 8)
    per_line = (time.perf_counter() - t0) / 8
    assert per_line < 0.15, per_line  # measured ~15-25 ms/line on one core
