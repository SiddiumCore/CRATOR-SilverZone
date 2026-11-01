"""Printed outlines stay outside both ink looks, including shifted drawer boxes."""

from __future__ import annotations

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.design.compile import compile_design, write_marker
from src.design.layout import bubble_map
from src.design.render import rasterize, render_pdf_bytes
from src.engine import default_settings
from src.engine import marks
from src.engine.imaging import scale_to, stretch_contrast
from src.engine.settings import LIGHT_MARK_LEVELS
from src.engine.sheet import Block, Bubble
from src.generic.fields import compile_template
from src.generic.runner import SheetProcessor, snapshot_template
from src.tools.make_light_mark_examples import DPI, draw_mark, scan


LEVELS = ("standard", "sensitive", "very-sensitive")


@pytest.fixture(scope="module", params=("#1F2937", "#E06C80"))
def printed(request):
    design = {
        "version": 1, "name": "Ring test", "page": {"size": "A4", "orientation": "portrait", "margin": 6},
        "markers": {"size": 9, "inset": 6},
        "theme": {"ink": request.param, "accent": "#D7263D", "bubbleLabels": "inside", "font": "Helvetica"},
        "elements": [{
            "id": "answers", "type": "mcq", "x": 30, "y": 35, "title": "ANSWERS",
            "questions": 12, "start": 1, "options": ["A", "B", "C", "D"], "columns": 1,
            "bubble": 5.0, "pitch": 7.4, "row": 7.0,
        }],
    }
    page = rasterize(render_pdf_bytes(design), dpi=DPI, grayscale=True)[0]
    # A small pink-only grid has too little page-wide content for the batch
    # crop sanity check. Give this synthetic sheet a black printed heading.
    cv2.putText(page, "SYNTHETIC RING TEST", (180, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 25, 3, cv2.LINE_AA)
    return design, page, bubble_map(design)


def _document(design, scale, shift, level, second=None):
    document = compile_design(design, name="Ring test")
    for field in document["crator"]["fields"]:
        w, h = field["bubble"]
        nw, nh = round(w * scale), round(h * scale)
        field["origin"] = [round(field["origin"][0] - (nw - w) / 2) + shift[0],
                           round(field["origin"][1] - (nh - h) / 2) + shift[1]]
        field["bubble"] = [nw, nh]
    if level != "standard":
        document["crator"].setdefault("review", {})["lightMarks"] = level
    if second is not None:
        document["crator"].setdefault("review", {})["secondMark"] = second
    return compile_template(document)


@pytest.mark.parametrize("scale", (1.0, 1.44))
@pytest.mark.parametrize("shift", ((0, 0), (3, 2)))
def test_finder_tracks_the_printed_centre_and_stays_inside_it(printed, scale, shift):
    _design, page, mapping = printed
    px = DPI / 25.4
    diameter = 5 * px
    width = round(diameter * scale)
    bubbles = []
    centres = []
    for info in mapping.values():
        for cx, cy, _d in info["values"].values():
            cx, cy = cx * px - 0.5, cy * px - 0.5
            x = round(cx - (width - 1) / 2) + shift[0]
            y = round(cy - (width - 1) / 2) + shift[1]
            bubbles.append(Bubble(x, y, "Q", "A"))
            centres.append((cx - x - (width - 1) / 2, cy - y - (width - 1) / 2))
    rng = np.random.default_rng(2026)
    image = cv2.GaussianBlur(page, (0, 0), 0.7)
    image = np.clip(image.astype(np.float32) + rng.normal(0, 2, image.shape), 0, 255).astype(np.uint8)
    image = stretch_contrast(image)
    averages = [image[b.y : b.y + width, b.x : b.x + width].mean() for b in bubbles]
    ring = marks.ring_inside(image, bubbles, averages, (width, width))
    assert ring is not None
    dx, dy = np.mean(centres, axis=0)
    assert abs(ring.dx - dx) <= 1
    assert abs(ring.dy - dy) <= 1
    assert 0.3 * diameter < ring.rx < diameter / 2 - 1
    assert 0.3 * diameter < ring.ry < diameter / 2 - 1


def _plain_template():
    rows = [[Bubble(25 + col * 50, 25 + row * 50, f"Q{row + 1}", "ABCD"[col]) for col in range(4)]
            for row in range(4)]
    return SimpleNamespace(settings=default_settings(), page_size=[250, 250],
                           blocks=[Block("plain", [25, 25], [30, 30], "", rows)])


def test_no_ring_and_insufficient_safe_windows_fall_back():
    template = _plain_template()
    bubbles = [b for row in template.blocks[0].rows for b in row]
    paper = np.full((250, 250), 240, np.uint8)
    assert marks.ring_inside(paper, bubbles, [240] * len(bubbles), [30, 30]) is None
    assert marks.ring_inside(paper, bubbles[:3], [240] * 3, [30, 30]) is None
    edges = [Bubble(0, 0, "Q", "A")] * 8
    assert marks.ring_inside(paper, edges, [240] * 8, [30, 30]) is None


def _old_read(template, page, stats):
    """Pre-fix reading order, using the unchanged square-only measurements."""
    settings = template.settings
    stroke = dict(marks.STROKE_DEFAULTS)
    stroke.update(settings.stroke_params)
    light = marks._light_limits(settings)
    image = scale_to(page, *template.page_size)
    if image.max() > image.min():
        image = stretch_contrast(image)
    totals = cv2.integral(image)
    dark = cv2.integral((image < stroke["DARK_PIXEL_THRESHOLD"]).astype(np.uint8))
    questions = []
    for block in template.blocks:
        bubbles = [b for row in block.rows for b in row]
        xs = np.array([b.x for b in bubbles], dtype=np.int64)
        ys = np.array([b.y for b in bubbles], dtype=np.int64)
        averages, ink = marks._measure_block(image, totals, dark, xs, ys, block.bubble_size, stroke["INNER_MARGIN_RATIO"])
        start = 0
        for row in block.rows:
            end = start + len(row)
            questions.append((block, row, averages[start:end], ink[start:end]))
            start = end
    spreads = [round(np.std(a), 2) for _, _, a, _ in questions]
    uniform = marks.page_threshold(spreads, 1, settings)
    page_value = marks.page_threshold([v for _, _, a, _ in questions for v in a.tolist()], 4, settings)
    answers, multi = {}, False
    for (block, row, averages, ink), spread in zip(questions, spreads):
        values = averages.tolist()
        threshold = marks.question_threshold(values, page_value, spread < uniform, settings)
        dark_marks = [threshold > v for v in values]
        flags = dark_marks if any(dark_marks) else marks.ink_marks(ink.tolist(), stroke["MIN_INK_RATIO"], stroke["MIN_CONTRAST"])
        used_ink, used_light = not any(dark_marks) and any(flags), False
        if light is not None and not any(flags):
            w, h = block.bubble_size
            found = marks.light_marks([image[b.y : b.y + h, b.x : b.x + w] for b in row], light)
            if any(found):
                flags, used_light = found, True
        chosen = [b.value for b, flag in zip(row, flags) if flag]
        label = row[0].label
        stats[label] = (sum(flags), round(float(min(abs(threshold - v) for v in values)), 1), used_ink, used_light)
        answers[label] = "".join(chosen) if chosen else block.empty_value
        multi = multi or len(chosen) > 1
    return answers, multi


@pytest.mark.parametrize("level", LEVELS)
def test_no_ring_answers_and_stats_are_unchanged(level):
    template = _plain_template()
    if level != "standard":
        template.settings.light_marks.update(enabled=True, **LIGHT_MARK_LEVELS[level])
    image = np.full((250, 250), 240, np.uint8)
    cv2.circle(image, (90, 40), 7, 40, -1)
    cv2.line(image, (90, 85), (90, 95), 130, 2)
    before, after = {}, {}
    assert marks.read_marks(template, image, after) == _old_read(template, image, before)
    assert before == {label: stat[:4] for label, stat in after.items()}
    assert all(stat[4] is False for stat in after.values())


def test_contained_square_is_used_exactly():
    ring = marks.RingInside(0, 0, 18, 18)
    for ratio in (0.22, 0.2):
        assert marks._ink_region_mask([30, 30], ratio, ring) is None
    mask = marks._ink_region_mask([48, 48], 0.2, ring)
    assert mask is not None and mask.dtype == bool
    assert not mask[10, 10] and mask[24, 24]


def test_nearby_row_cannot_replace_a_clear_ring_peak():
    # A 46 px drawer box around a 32 px ring, shifted (3, 2). The padded
    # window includes the next row's top outline at a distance of 28.5 px,
    # slightly darker than this ring: the innermost strong peak is the ring.
    horizontal = np.zeros(64, np.float32)
    vertical = np.zeros(64, np.float32)
    horizontal[[13, 44]] = 39
    vertical[[14, 44, 60]] = [36.4, 35.9, 36.5]
    x = marks._ring_profile(horizontal, 31.5, 46)
    y = marks._ring_profile(vertical, 31.5, 46)
    assert x is not None and y is not None
    assert y[0] == -2.5 and y[1] == 15


def test_dense_grid_neighbour_arc_is_not_taken_for_the_ring():
    # Measured on a designer name grid read with 1.44x boxes (33 px box,
    # pad 7): the next row's arc (87, position 41) is darker than this
    # bubble's own outline (86, position 34). Picking the darkest point made
    # a tall ellipse that reached the outline, so empty bubbles were read.
    vertical = np.array([23, 21, 23, 33, 49, 55, 44, 25, 9, 11, 28, 60, 80, 82, 56, 29, 14, 5, 2, 3, 4, 5, 6, 6, 6, 6,
                         5, 3, 3, 4, 11, 26, 50, 74, 86, 63, 34, 13, 13, 29, 61, 87, 78, 56, 28, 12, 5], np.float32)
    horizontal = np.array([65, 75, 65, 39, 16, 4, 1, 1, 3, 14, 37, 65, 80, 73, 49, 25, 11, 4, 2, 3, 4, 6, 7, 8, 7, 5, 3,
                           2, 2, 5, 15, 33, 58, 78, 78, 55, 27, 9, 2, 0, 2, 8, 26, 54, 77, 81, 65], np.float32)
    x = marks._ring_profile(horizontal, 23.0, 33)
    y = marks._ring_profile(vertical, 23.0, 33)
    assert x[:3] == (-0.5, 10.5, 7.0)
    assert y[:3] == (0.5, 10.5, 7.0)


def test_an_axis_rejected_for_a_neighbour_is_searched_again_within_the_other_radius():
    # Measured on a real two-column "paper type" block (37 px boxes, faint
    # pink rings): the next column's outline (54) is twice as dark as this
    # ring (24), so the horizontal axis first takes it and fails the
    # clear-paper check; searched again within the vertical radius it finds
    # this ring, the same answer the finder gave before the corrections.
    horizontal = np.array([5, 2, 1, 0, 0, 0, 0, 1, 1, 2, 3, 9, 16, 22, 27, 23, 18, 12, 7, 5, 4, 3, 2, 2, 2, 2, 2, 2, 3, 4,
                           6, 9, 14, 19, 23, 24, 19, 12, 6, 2, 1, 1, 1, 1, 1, 1, 7, 12, 32, 54, 59, 61, 49], np.float32)
    vertical = np.array([11, 5, 2, 1, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 5, 12, 21, 28, 27, 20, 14, 10, 6, 5, 4, 3, 2, 2, 1, 2,
                         2, 3, 3, 5, 6, 10, 14, 21, 29, 26, 17, 9, 3, 1, 1, 1, 1, 1, 0, 0, 0, 0, 1], np.float32)
    assert marks._ring_profile(horizontal, 26.0, 37) is None
    x, y = marks._ring_axes(horizontal, vertical, 26.0, 26.0, 37, 37)
    assert x[:3] == (-1.5, 10.5, 6.0)
    assert y[:2] == (1.5, 10.5) and 6.0 <= y[2] <= 7.0  # profile rounded to whole grey levels here


def test_an_outline_between_the_peaks_means_no_ring():
    # Two strong peaks with another outline between them (beyond the letter
    # zone): these peaks cannot be one bubble's ring, so the finder declines.
    profile = np.zeros(47, np.float32)
    profile[[6, 40]] = 80
    profile[13] = 40  # inner band: below the strong share (48), above 0.4 of the peaks (32), 10 px from the centre
    assert marks._ring_profile(profile, 23.0, 33) is None


def test_finder_is_lazy_and_cached_only_for_one_page(monkeypatch):
    template = _plain_template()
    image = np.full((250, 250), 240, np.uint8)
    calls = []

    def find(*args):
        calls.append(args)
        return None

    monkeypatch.setattr(marks, "ring_inside", find)
    for row in template.blocks[0].rows:
        b = row[0]
        image[b.y : b.y + 30, b.x : b.x + 30] = 40
    marks.read_marks(template, image)
    assert not calls
    image[:] = 240
    template.settings.light_marks.update(enabled=True, **LIGHT_MARK_LEVELS["sensitive"])
    marks.read_marks(template, image)
    assert len(calls) == 1
    marks.read_marks(template, image)
    assert len(calls) == 2


@pytest.fixture(scope="module")
def marked_scan(printed):
    design, blank, mapping = printed
    page = blank.copy()
    rng = np.random.default_rng(2026)
    for question, option, kind, strength in (
        (1, "B", "dot", 0.6), (2, "C", "tick", 0.5), (3, "D", "light_pencil", 0.85),
        (4, "A", "pen_fill", 1.0), (4, "C", "dot", 0.6),
    ):
        draw_mark(page, *mapping[f"Q{question}"]["values"][option], kind, strength, rng)
    return design, scan(page, rng)


def _processor(tmp_path, design, image, scale, shift, level, second=None):
    source = tmp_path / f"source-{scale}-{level}-{second}"
    source.mkdir(exist_ok=True)
    path = source / "template.json"
    path.write_text(json.dumps(_document(design, scale, shift, level, second)), encoding="utf-8")
    write_marker(source / "omr_marker.jpg")
    sheet = tmp_path / "sheet.png"
    cv2.imwrite(str(sheet), image)
    snapshot = snapshot_template(path, tmp_path / f"run-{scale}-{level}-{second}")
    return SheetProcessor(str(snapshot), str(source), None, str(tmp_path), str(tmp_path / "out"),
                          False, False, False, False), sheet


@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("shift", ((3, 2), (3, 3), (-3, -3), (3, -3), (-3, 3)))
def test_shifted_drawer_boxes_never_read_empty_printed_bubbles(tmp_path, marked_scan, level, shift):
    design, image = marked_scan
    processor, sheet = _processor(tmp_path, design, image, 1.44, shift, level)
    record = processor.process(0, sheet)
    assert record["status"] != "error", record["issues"]
    assert all(record["values"][f"Q{i}"] == "" for i in range(5, 13))
    assert record["values"]["Q4"] == "A"
    assert all(len(stat) == 3 for stat in record["stats"].values())
    if level == "sensitive":
        assert [record["values"][f"Q{i}"] for i in range(1, 4)] == ["B", "C", "D"]


@pytest.mark.parametrize("level", LEVELS)
def test_tight_answers_and_stats_match_the_old_reading(tmp_path, marked_scan, level):
    """The ring changes of ADR-027 in the flagging Second mark modes (Decide reads below)."""
    design, image = marked_scan
    processor, sheet = _processor(tmp_path, design, image, 1.0, (0, 0), level, "strong")
    template = processor.template()
    page = template.straighten(image, sheet).page
    before, after = {}, {}
    assert marks.read_marks(template, page, after) == _old_read(template, page, before)
    assert before == {label: stat[:4] for label, stat in after.items()}
    assert all(stat[4] is False for stat in after.values())


@pytest.mark.parametrize("scale", (1.0, 1.44))
@pytest.mark.parametrize("shift", ((0, 0), (3, -3)))
def test_decide_reads_every_mark_on_tight_and_drawer_boxes(tmp_path, marked_scan, scale, shift):
    """Second mark Decide (ADR-040): a dot, a tick and a light pencil mark alone count; a pen fill
    beside a dot keeps only the fill; empty printed bubbles stay empty."""
    design, image = marked_scan
    processor, sheet = _processor(tmp_path, design, image, scale, shift, "standard")
    record = processor.process(0, sheet)
    # The rules' answers are the record's "ai" layer (ADR-044); ``values`` hold the standard reading.
    decided = dict(record["values"], **record["ai"]["values"])
    assert [decided[f"Q{i}"] for i in range(1, 13)] == ["B", "C", "D", "A"] + [""] * 8
    assert record["ai"]["issues"] == []


@pytest.mark.parametrize("scale", (1.0, 1.44))
def test_faint_marks_alone_are_read_at_least_as_often(tmp_path, marked_scan, scale):
    design, image = marked_scan
    processor, sheet = _processor(tmp_path, design, image, scale, (0, 0), "sensitive")
    template = processor.template()
    page = template.straighten(image, sheet).page
    old, _ = _old_read(template, page, {})
    new, _ = marks.read_marks(template, page)
    for question, option in (("Q1", "B"), ("Q2", "C"), ("Q3", "D")):
        assert old[question] != option or new[question] == option
    assert sum(new[q] != "" for q in ("Q1", "Q2", "Q3")) >= sum(old[q] != "" for q in ("Q1", "Q2", "Q3"))
