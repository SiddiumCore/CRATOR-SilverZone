"""A solid centre can rescue only a still-blank one/two-option question."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.engine import default_settings, marks
from src.engine.settings import LIGHT_MARK_LEVELS
from src.engine.sheet import Block, Bubble
from src.generic.assemble import assemble_values, sheet_status


def _sheet(options, size, shift, kind, grey=0, level="standard", mode="strong"):
    image = np.full((180, 300), 255, np.uint8)
    row = []
    for index in range(options):
        cx, cy = 45 + 60 * index, 70
        cv2.circle(image, (cx, cy), 12, 0, 1, cv2.LINE_AA)
        if kind == "fill":
            cv2.circle(image, (cx, cy), 10, grey, -1, cv2.LINE_AA)
        elif kind == "dot":
            cv2.circle(image, (cx, cy), 2, 0, -1)
        elif kind == "tick":
            cv2.polylines(image, [np.array([[cx - 7, cy], [cx - 2, cy + 5], [cx + 7, cy - 6]])], False, 0, 1)
        elif kind == "x":
            cv2.line(image, (cx - 8, cy - 8), (cx + 8, cy + 8), 0, 1)
            cv2.line(image, (cx + 8, cy - 8), (cx - 8, cy + 8), 0, 1)
        elif kind != "empty":
            (tw, th), _ = cv2.getTextSize(kind, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1)
            cv2.putText(image, kind, (cx - tw // 2, cy + th // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.45, 0, 1, cv2.LINE_AA)
        row.append(Bubble(round(cx - (size - 1) / 2) + shift[0],
                          round(cy - (size - 1) / 2) + shift[1], "Q1", str(index + 1)))
    settings = default_settings()
    # A page with dark answers elsewhere can have this absolute threshold.
    settings.threshold_params.PAGE_TYPE_FOR_THRESHOLD = "black"
    settings.second_mark.update(MODE=mode, SINGLE_LABELS=["Q1"])
    if level != "standard":
        settings.light_marks.update(enabled=True, **LIGHT_MARK_LEVELS[level])
    block = Block("test", [0, 0], [size, size], "", [row])
    template = SimpleNamespace(settings=settings, page_size=[300, 180], blocks=[block])
    field = {"id": "test", "name": "Test", "kind": "choice", "labels": ["Q1"],
             "rows": 1, "cols": options, "axis": "rows", "multi": False}
    return template, image, {"fields": [field], "zones": [], "review": {"lightMarks": level}}


@pytest.mark.parametrize("options", (1, 2))
@pytest.mark.parametrize("size", (26, 37))
@pytest.mark.parametrize("shift", ((0, 0), (3, 3), (-3, -3)))
@pytest.mark.parametrize("grey", (0, 110, 150))
@pytest.mark.parametrize("level", ("standard", "sensitive", "very-sensitive"))
def test_solid_blank_is_read_and_flagged(monkeypatch, options, size, shift, grey, level):
    template, image, meta = _sheet(options, size, shift, "fill", grey, level)
    if size == 26:
        template.settings.threshold_params.PAGE_TYPE_FOR_THRESHOLD = "white"
    before = {}
    with monkeypatch.context() as patch:
        patch.setattr(marks, "_centre_marks", lambda crops, mask, dark: [False] * len(crops))
        marks.read_marks(template, image, before)
    stats = {}
    response, multi = marks.read_marks(template, image, stats)
    assert response["Q1"] == "".join(str(i + 1) for i in range(options))
    assert multi == (options == 2)
    if before["Q1"][0]:
        assert stats["Q1"] == before["Q1"]
        return
    assert stats["Q1"][5] is True
    values, issues, _ = assemble_values(meta, response, stats)
    assert values == response
    assert {item["code"] for item in issues} == ({"centre_mark", "multi"} if multi else {"centre_mark"})
    assert next(item["msg"] for item in issues if item["code"] == "centre_mark") == "Read from the bubble's centre"
    assert sheet_status(issues) == "review"


@pytest.mark.parametrize("options", (1, 2))
@pytest.mark.parametrize("size", (26, 37))
@pytest.mark.parametrize("shift", ((0, 0), (3, 3), (-3, -3)))
@pytest.mark.parametrize("kind", ("empty", "A", "8", "dot", "tick", "x"))
def test_print_and_thin_strokes_do_not_rescue_blanks(options, size, shift, kind):
    template, image, _ = _sheet(options, size, shift, kind)
    stats = {}
    response, multi = marks.read_marks(template, image, stats)
    assert response == {"Q1": ""}
    assert not multi and stats["Q1"][5] is False


@pytest.mark.parametrize("mode", ("ignore", "strong", "always"))
def test_second_mark_handling_cannot_resolve_the_new_pair(mode):
    template, image, meta = _sheet(2, 37, (3, 3), "fill", 110, mode=mode)
    stats = {}
    response, multi = marks.read_marks(template, image, stats)
    assert response == {"Q1": "12"} and multi and stats["Q1"][5]
    assert {item["code"] for item in assemble_values(meta, response, stats)[1]} == {"centre_mark", "multi"}


@pytest.mark.parametrize("options", (1, 2, 4))
def test_existing_answer_and_four_options_are_unchanged(monkeypatch, options):
    template, image, _ = _sheet(options, 37, (0, 0), "fill", 110)
    if options < 3:
        template.settings.threshold_params.PAGE_TYPE_FOR_THRESHOLD = "white"
    before, after = {}, {}
    original = marks._centre_marks
    monkeypatch.setattr(marks, "_centre_marks", lambda crops, mask, dark: [False] * len(crops))
    expected = marks.read_marks(template, image, before)
    monkeypatch.setattr(marks, "_centre_marks", original)
    assert marks.read_marks(template, image, after) == expected
    assert before == after
    assert not any(stat[5] for stat in after.values())


def test_found_ring_interior_and_clipped_crops():
    mask = marks._centre_mask([37, 37], marks.RingInside(-3, -3, 10, 9))
    assert mask[15, 15] and not mask[25, 25]
    assert marks._centre_marks([np.zeros((36, 37), np.uint8)], mask, 180) == [False]
    assert not marks._centre_mask([20, 20], None).any()


@pytest.mark.parametrize("shift", ((0, 0), (3, 3), (-3, -3), (3, -3), (-3, 3)))
def test_unknown_ring_stays_entirely_outside_the_centre(shift):
    template, image, _ = _sheet(1, 37, shift, "empty")
    bubble = template.blocks[0].rows[0][0]
    crop = image[bubble.y : bubble.y + 37, bubble.x : bubble.x + 37]
    mask = marks._centre_mask([37, 37], None)
    assert mask.any() and np.all(crop[mask] == 255)


@pytest.mark.parametrize("char", tuple("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"))
@pytest.mark.parametrize("size", (20, 23, 24, 25, 26, 27, 28, 30, 37))
def test_bold_print_is_not_a_solid_fill(char, size):
    for font in (0.4, 0.45, 0.5, 0.55, 0.6):
        image = np.full((80, 80), 255, np.uint8)
        (tw, th), _ = cv2.getTextSize(char, cv2.FONT_HERSHEY_SIMPLEX, font, 2)
        cv2.putText(image, char, (40 - tw // 2, 40 + th // 2), cv2.FONT_HERSHEY_SIMPLEX, font, 0, 2, cv2.LINE_AA)
        start = round(40 - (size - 1) / 2)
        crop = image[start : start + size, start : start + size]
        assert marks._centre_marks([crop], marks._centre_mask([size, size], None), 180) == [False]


def test_solid_share_includes_the_cutoff():
    mask = np.ones((10, 10), dtype=bool)
    pixels = np.full((10, 10), 255, np.uint8)
    pixels.flat[:95] = 150
    assert marks._centre_marks([pixels], mask, 180) == [True]
    pixels.flat[94] = 255
    assert marks._centre_marks([pixels], mask, 180) == [False]


@pytest.mark.parametrize("size", (26, 37))
@pytest.mark.parametrize("shift", ((0, 0), (3, 3)))
def test_block_ring_is_used_for_the_new_look(monkeypatch, size, shift):
    template, small, _ = _sheet(1, size, shift, "fill", 150)
    image = np.full((500, 300), 255, np.uint8)
    image[:180] = small
    block = template.blocks[0]
    for index in range(1, 7):
        cy = 70 + 50 * index
        cv2.circle(image, (45, cy), 12, 0, 1, cv2.LINE_AA)
        first = block.rows[0][0]
        block.rows.append([Bubble(first.x, first.y + 50 * index, f"Q{index + 1}", "1")])
    template.page_size = [300, 500]
    found = []
    original = marks._centre_mask

    def capture(size, ring):
        found.append(ring)
        return original(size, ring)

    monkeypatch.setattr(marks, "_centre_mask", capture)
    monkeypatch.setattr(marks, "page_threshold", lambda values, spread, settings: 100)
    stats = {}
    response, _ = marks.read_marks(template, image, stats)
    assert found and all(ring is not None for ring in found)
    assert response["Q1"] == "1" and stats["Q1"][5]
    assert all(response[f"Q{i}"] == "" for i in range(2, 8))


def test_a_template_without_crator_metadata_flags_a_centre_read_too(tmp_path):
    from src.engine import template_documents as documents
    from src.generic.runner import SheetProcessor

    block = {"bubbleValues": ["1"], "direction": "horizontal", "fieldLabels": ["absent"], "origin": [27, 52],
             "bubblesGap": 60, "labelsGap": 60}
    document = {"pageDimensions": [300, 180], "bubbleDimensions": [37, 37], "fieldBlocks": {"Absent": block}}
    source = tmp_path / "template"
    path = documents.write_template(source, document)
    image = np.full((180, 300), 255, np.uint8)
    cv2.circle(image, (45, 70), 12, 0, 1, cv2.LINE_AA)
    cv2.circle(image, (45, 70), 10, 150, -1, cv2.LINE_AA)  # a 37 px box dilutes it above the page threshold
    scan = tmp_path / "scan.png"
    cv2.imwrite(str(scan), image)
    record = SheetProcessor(str(path), str(source), None, str(tmp_path), str(tmp_path / "out")).process(0, scan)
    assert record["values"]["absent"] == "1"
    assert [item["code"] for item in record["issues"]] == ["centre_mark"] and record["status"] == "review"


def test_joined_position_and_old_five_element_stats():
    _, _, meta = _sheet(2, 37, (0, 0), "empty")
    field = meta["fields"][0]
    field.update(labels=["Q1", "Q2"], rows=2, join={"column": "Joined"})
    field["id"] = "joined"
    response = {"joined_1": "1", "joined_2": "2"}
    old = {"joined_1": (1, 0, False, False, False), "joined_2": (1, 99, False, False, False)}
    assert assemble_values(meta, response, old)[:2] == ({"Joined": "12"}, [
        {"col": "Joined", "code": "low_conf", "msg": "Unclear mark"},
    ])
    new = dict(old, joined_1=(*old["joined_1"], True))
    assert assemble_values(meta, response, new)[:2] == ({"Joined": "12"}, [
        {"col": "Joined", "code": "centre_mark", "msg": "Read from the bubble's centre: position 1"},
    ])
