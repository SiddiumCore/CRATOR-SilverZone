"""The correction check (src/generic/correction_marks.py, ADR-065) on pictures drawn here from scratch: paper,
print drawn with a font, pen and pencil strokes. No scan of anybody is used; every word is invented."""

from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import correction_marks as cm

pytest.importorskip("onnxruntime")

FONT = Path(r"C:\Windows\Fonts\arialbd.ttf")
H, W = 160, 720
BOX = [20, 60, 600, 40]  # where a value is printed
IGNORE = [[620, 10, 90, 140]]  # an area not looked at (a barcode's place)


def paper(seed=0):
    rng = np.random.default_rng(seed)
    image = np.full((H, W, 3), (236, 238, 240), np.int16) + rng.integers(-3, 4, (H, W, 1))
    return np.clip(image, 0, 255).astype(np.uint8)


def printed(image, text, x, y, size=26):
    """``text`` printed in bold black at (x, y) (top left), as the ERP prints values."""
    from PIL import Image, ImageDraw, ImageFont

    pil = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    ImageDraw.Draw(pil).text((x, y), text, font=ImageFont.truetype(str(FONT), size), fill=(20, 20, 20))
    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def pen(image, points, colour, width=2):
    out = image.copy()
    cv2.polylines(out, [np.asarray(points, np.int32)], False, colour, width, cv2.LINE_AA)
    return out


def check(image, reference="blank", ignore=IGNORE, policy=None):
    """The check with the template's picture (by default blank paper: no fixed print in this window)."""
    if isinstance(reference, str):
        reference = paper(9)
    prepared = cm.prepare(reference, image.shape[:2], [BOX])
    return cm.marks(image, [BOX], ignore, reference, prepared, policy=policy)


BLUE, BLACK, RED, PENCIL = (140, 40, 30), (30, 30, 30), (50, 50, 215), (150, 150, 150)
SCRIPT = cv2.FONT_HERSHEY_SCRIPT_SIMPLEX


def handwritten(image, text, x, y, colour=BLUE, scale=1.1, thickness=2):
    """``text`` in a handwriting-like stroke font (OpenCV's script font) with its baseline at (x, y)."""
    out = image.copy()
    cv2.putText(out, text, (x, y), SCRIPT, scale, colour, thickness, cv2.LINE_AA)
    return out


ZIGZAG = [(100, 30), (115, 50), (130, 28), (145, 52), (160, 30), (175, 50)]


def test_policy_constants():
    assert cm.MIN_EXTENT == 9 and cm.MIN_INK == 25


def test_blank_paper_is_not_marked():
    result = check(paper())
    assert result["marked"] is False and result["where"] == []


@pytest.mark.parametrize("colour", [BLUE, BLACK, RED, PENCIL], ids=["blue", "black", "red", "pencil"])
def test_any_mark_policy_marks_a_scribble_on_paper(colour):
    result = check(pen(paper(), ZIGZAG, colour, 3), policy="P1")
    assert result["marked"] is True
    x, y, w, h = result["where"][0]
    assert x < 175 and x + w > 100 and y < 52 and y + h > 28


def test_a_dot_is_not_a_correction():
    image = paper()
    cv2.circle(image, (300, 40), 2, BLUE, -1, cv2.LINE_AA)
    assert check(image)["marked"] is False


def test_red_needs_the_templates_picture():
    """Without the template's picture the sheet's red labels cannot be told from a red pen: the coloured backstop
    leaves red out then (the segmenter still looks)."""
    prepared = cm.prepare(None, (H, W), [BOX])
    assert prepared["paper"] is None
    assert cm.prepare(paper(9), (H, W), [BOX])["paper"].all()


def test_writing_in_an_area_not_looked_at_does_not_count():
    image = handwritten(paper(), "Qx", 630, 70, BLUE)
    assert check(image)["marked"] is False
    assert check(image, ignore=[])["marked"] is True


@pytest.mark.skipif(not FONT.is_file(), reason="needs Arial Bold")
def test_printed_value_is_not_writing_and_a_cross_or_line_through_it_is():
    image = printed(paper(), "VOLMERA TANSHIK", 26, 66)
    assert check(image)["marked"] is False
    assert check(image, policy="P1")["marked"] is False
    crossed = pen(pen(image, [(60, 64), (82, 92)], BLUE, 2), [(82, 64), (60, 92)], BLUE, 2)
    assert check(crossed)["marked"] is True
    struck = pen(image, [(20, 80), (300, 78)], BLUE, 2)
    assert check(struck)["marked"] is True


@pytest.mark.skipif(not FONT.is_file(), reason="needs Arial Bold")
def test_the_templates_own_print_is_print():
    """A label every sheet has (red, outside the print boxes) is print when the template's picture has it."""
    label = printed(paper(1), "SUBJECT", 30, 120, size=16)
    red = label.copy()
    dark = label.max(axis=2) < 120
    red[dark] = (60, 60, 220)
    assert check(red, reference=red)["marked"] is False


def test_same_sheet_same_answer():
    image = handwritten(paper(3), "Brelvo", 60, 45, PENCIL)
    first = check(image)
    check(pen(paper(4), ZIGZAG, BLUE, 3))  # another sheet in between: nothing is kept
    again = check(image)
    assert first == again
    assert cm.marks(image, [BOX], IGNORE, paper(9), None) == first  # prepared on the fly: the same


def test_grey_and_odd_sized_crops():
    image = cv2.cvtColor(handwritten(paper(), "Brelvo", 60, 45, BLACK), cv2.COLOR_BGR2GRAY)[:157, :713]
    result = cm.marks(image, [BOX], IGNORE)
    assert result["marked"] is True


def test_size_rule_on_found_marks():
    """A mark counts at MIN_EXTENT pixels long and MIN_INK ink pixels, not one pixel less (no model involved)."""
    chance = np.zeros((10, 20), np.float32)
    ink = np.zeros((40, 80), np.uint8)
    chance[2, 2:5] = 0.9  # cells of a short stroke
    ink[9:12, 8:8 + cm.MIN_EXTENT] = 255  # 3 rows x MIN_EXTENT columns
    found = cm.found_marks(chance, ink)
    assert len(found) == 1 and found[0]["extent"] == cm.MIN_EXTENT and found[0]["ink"] == 3 * cm.MIN_EXTENT
    assert found[0]["counts"] is True
    ink[9:12, 8 + cm.MIN_EXTENT - 1] = 0
    assert cm.found_marks(chance, ink)[0]["counts"] is False
    ink2 = np.zeros((40, 80), np.uint8)
    ink2[9, 8:8 + 12] = 255
    ink2[10, 8:8 + cm.MIN_INK - 12 - 1] = 255  # MIN_INK - 1 ink pixels, 12 long
    assert cm.found_marks(chance, ink2)[0]["counts"] is False


@pytest.mark.skipif(not FONT.is_file(), reason="needs Arial Bold")
def test_coloured_fringe_of_black_print_is_not_coloured_ink():
    """A scanner's colour misregistration (one pixel) gives black print a blue or red edge: not a coloured pen."""
    image = printed(paper(), "QUORATH VELMIN", 26, 66)
    for channel, shift in ((0, 1), (2, -1)):
        shifted = image.copy()
        shifted[:, :, channel] = np.roll(image[:, :, channel], shift, axis=1)
        assert cm.colour_marks(shifted, IGNORE, cm.prepare(paper(9), shifted.shape[:2], [BOX])) == []


# ------------------------------------------------------------------------------------------- the "corrections" policy

def test_default_policy_is_corrections_and_p1_is_kept():
    assert cm.POLICY == "corrections"
    assert set(cm.POLICIES) == {"corrections", "P1"}
    assert cm.POLICIES["P1"]["second_stage"] is False and cm.POLICIES["corrections"]["second_stage"] is True


@pytest.mark.parametrize("colour", [BLUE, RED, PENCIL], ids=["blue", "red", "pencil"])
def test_a_written_word_is_a_correction(colour):
    image = handwritten(paper(), "Zelvorin", 60, 45, colour)
    assert check(image)["marked"] is True


@pytest.mark.skipif(not FONT.is_file(), reason="needs Arial Bold")
def test_a_word_struck_and_written_again_is_a_correction():
    image = printed(paper(), "VOLMERA TANSHIK", 26, 66)
    image = pen(image, [(24, 80), (190, 78)], BLUE, 2)
    image = handwritten(image, "Valmera", 30, 50, BLUE, 0.9)
    assert check(image)["marked"] is True


@pytest.mark.skipif(not FONT.is_file(), reason="needs Arial Bold")
def test_a_stray_line_away_from_the_print_is_not_a_correction_but_is_a_mark():
    image = printed(paper(), "VOLMERA TANSHIK", 26, 66)
    image = pen(image, [(420, 120), (470, 140)], PENCIL, 2)
    assert check(image)["marked"] is False
    assert cm.marks(image, [BOX], IGNORE, paper(9), None, policy="P1")["marked"] is True


def test_the_second_stage_decides_with_its_threshold(monkeypatch):
    """Under "corrections" a mark of the size floor counts when the second stage's chance reaches its threshold."""
    image = handwritten(paper(), "Zelvorin", 60, 45, BLUE)
    stage = dict(cm.second_stage())
    monkeypatch.setattr(cm, "SECOND_STAGE", dict(stage, threshold=0.0))
    assert check(image)["marked"] is True
    monkeypatch.setattr(cm, "SECOND_STAGE", dict(stage, threshold=1.01))
    assert check(image)["marked"] is False
    assert check(image, policy="P1")["marked"] is True  # the any-mark policy does not ask the second stage


def test_second_stage_data_matches_the_features():
    from src.generic import correction_stage2 as data

    assert tuple(data.FEATURES) == cm.FEATURES
    assert 0.0 < data.THRESHOLD < 1.0 and len(data.MODELS) >= 1
    features = np.zeros(len(cm.FEATURES), np.float32)
    assert 0.0 <= cm.correction_score(features) <= 1.0


# ------------------------------------------------------------------------------- round 2: edges, boxes, the scan itself

def _mark(block, ox=0, oy=0):
    ys, xs = np.nonzero(block)
    return {"pixels": (ox, oy, block), "rect": [ox + int(xs.min()), oy + int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]}


def test_edge_and_box_features():
    """A line along the window's right edge is at the edge and runs along most of it; a word inside a print box is at
    gap 0 from it and far from every edge."""
    ink = np.zeros((H, W), np.uint8)
    text = np.zeros((H, W), bool)
    coloured = np.zeros((H, W), bool)
    edge = np.zeros((H, 4), bool)
    edge[5:H - 5, 1:3] = True
    ink[5:H - 5, W - 3:W - 1] = 200
    f = dict(zip(cm.FEATURES, cm.mark_features(_mark(edge, W - 4, 0), ink, text, coloured, [BOX])))
    assert f["edge_gap"] <= cm.EDGE_NEAR and f["edge_run"] > 0.9 and f["box_gap"] > 0
    word = np.zeros((20, 80), bool)
    word[5:15, 5:75] = True
    ink[70:90, 100:180] = 200
    f = dict(zip(cm.FEATURES, cm.mark_features(_mark(word, 100, 70), ink, text, coloured, [BOX])))
    assert f["box_gap"] == 0.0 and f["edge_run"] == 0.0 and f["edge_gap"] == cm.EDGE_GAP_MAX


@pytest.mark.parametrize("side", ["right", "left", "bottom"])
def test_a_dark_scanner_border_is_not_a_correction(side):
    image = paper().astype(np.int16)
    if side == "right":
        image[:, W - 18:] //= 4
    elif side == "left":
        image[:, :14] //= 4
    else:
        image[H - 12:, :] //= 4
    assert check(image.astype(np.uint8))["marked"] is False


def test_same_answer_after_saving_again_and_resampling():
    """A written word stays a correction when the scan is saved again by another JPEG encoder or comes at 80 %."""
    image = handwritten(paper(), "Zelvorin", 60, 45, BLUE)
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
    assert check(cv2.imdecode(buf, cv2.IMREAD_COLOR))["marked"] is True
    small = cv2.resize(image, (int(W * 0.8), int(H * 0.8)), interpolation=cv2.INTER_AREA)
    assert check(cv2.resize(small, (W, H), interpolation=cv2.INTER_LINEAR))["marked"] is True


# ------------------------------------------------------------------------- round 3: areas not looked at, ticks, the rule

def test_a_mark_reaching_into_an_area_not_looked_at_is_measured_whole():
    """A pen loop round a value that runs into an area not looked at (a circle round the paper type running into its
    barcode) is one mark, measured with its part inside; the same loop wholly inside the area does not count."""
    image = pen(paper(), [(560, 40), (660, 40), (660, 120), (560, 120), (560, 40)], BLUE, 3)
    result = check(image, policy="P1")
    assert result["marked"] is True
    assert any(x + w > 625 for x, _y, w, _h in result["where"])  # it reaches into the area at x 620
    inside = pen(paper(), [(640, 40), (700, 40), (700, 120), (640, 120), (640, 40)], BLUE, 3)
    assert check(inside, policy="P1")["marked"] is False


def test_tick_features_see_a_v():
    """A tick (a short arm down to a low point near the left, a long arm up to the right) has the V the second stage
    uses: its lowest point in the left part, the left arm going down, the right arm going up; a straight stroke not."""
    ink = np.zeros((H, W), np.uint8)
    text = np.zeros((H, W), bool)
    coloured = np.zeros((H, W), bool)
    tick = np.zeros((H, W), np.uint8)
    cv2.polylines(tick, [np.asarray([(300, 90), (315, 110), (360, 50)], np.int32)], False, 1, 3)
    ink[tick > 0] = 200
    f = dict(zip(cm.FEATURES, cm.mark_features(_mark(tick > 0), ink, text, coloured, [BOX])))
    assert f["low_x"] < 0.5 and f["slope_left"] > 0.3 and f["slope_right"] < -0.3
    line = np.zeros((H, W), np.uint8)
    cv2.line(line, (300, 60), (380, 100), 1, 3)
    f = dict(zip(cm.FEATURES, cm.mark_features(_mark(line > 0), ink, text, coloured, [BOX])))
    assert f["low_x"] > 0.8


def test_the_operating_rule_is_written_with_its_threshold():
    from src.generic import correction_stage2 as data

    assert 0.5 <= data.TARGET_PRECISION < 1.0
    assert 0.0 < data.THRESHOLD < 1.0
