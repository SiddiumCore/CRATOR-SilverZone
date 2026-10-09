"""Drawer accuracy on the real olympiad scans (inputs/Input_1, Input_2).

Ground truth: templates/library/olympiad-50/template.json. That
production template is hand-tuned with 47x47 reading boxes; for some fields
it sits a few pixels off the PRINTED rings (blocks 31-50 by 5-7 px in x, the
choice row by 3-6 px in y; see test_gt_offsets_are_measured). Origins are
therefore checked against the GT with that independently measured bias
added (OpenCV HoughCircles ring centres, not the drawer detector), and the
proposed grid is additionally checked directly against those ring centres.
"""

from __future__ import annotations

import functools
import json
import random
import shutil
import statistics
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.drawer import align_document, autodetect_page, propose_field, snap_zone

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "templates" / "library" / "olympiad-50"
MARKER = ROOT / "templates" / "main" / "omr_marker.jpg"
DOC = json.loads((LIBRARY / "template.json").read_text(encoding="utf-8"))
FIELDS = DOC["crator"]["fields"]
ZONES = {z["id"]: z for z in DOC["crator"]["zones"]}
MCQ_IDS = ["q1_10", "q11_20", "q21_30", "q31_40", "q41_50"]
NAMES = ["Input_1.jpeg", "Input_2.jpeg"]


def test_builtin_identity_and_generator_geometry():
    from src.generic.fields import compile_template
    from src.tools.make_olympiad_builtin import ROOT as generator_root, build_document

    assert generator_root == ROOT
    generated = compile_template(build_document())
    expected = (
        "Olympiad answer sheet: 50 questions (A-D), test paper type, streams, absent flag, "
        "three Code 39 barcodes and a handwritten contact band."
    )
    assert DOC["crator"]["id"] == "olympiad-50"
    assert DOC["crator"]["name"] == generated["crator"]["name"] == "Olympiad, 50 questions"
    assert DOC["crator"]["description"] == generated["crator"]["description"] == expected
    for key in ("fields", "zones", "columns"):
        assert DOC["crator"][key] == generated["crator"][key]
    for key in ("pageDimensions", "bubbleDimensions", "preProcessors", "fieldBlocks"):
        assert DOC[key] == generated[key]


@functools.lru_cache(maxsize=None)
def aligned(name: str):
    image = cv2.imread(str(ROOT / "inputs" / name), cv2.IMREAD_COLOR)
    marker = cv2.imread(str(MARKER), cv2.IMREAD_GRAYSCALE)
    result = align_document(image, "markers", marker, 18, 1240, 1760, (666, 820))
    return image, result


def reference(name: str) -> np.ndarray:
    return aligned(name)[1]["reference"]


def field_by_id(field_id: str):
    return next(f for f in FIELDS if f["id"] == field_id)


def gt_bounds(field):
    x, y = field["origin"]
    x1 = x + field["colGap"] * (field["cols"] - 1) + field["bubble"][0]
    y1 = y + field["rowGap"] * (field["rows"] - 1) + field["bubble"][1]
    return x, y, x1, y1


@functools.lru_cache(maxsize=None)
def ring_truth(name: str, field_id: str):
    """First-bubble centre of the printed rings (independent Hough fit)."""
    from test_drawer_samples import hough_truth

    field = field_by_id(field_id)
    block = {k: field[k] for k in ("origin", "bubble", "rows", "cols", "rowGap", "colGap")}
    block["origin"] = list(block["origin"])
    truth = hough_truth(reference(name), block)
    if truth is None:
        return None
    return (truth["origin"][0] + field["bubble"][0] / 2.0, truth["origin"][1] + field["bubble"][1] / 2.0)


def check_proposal(name: str, field, proposal, tag: str = ""):
    label = f"{name}:{field['id']}{tag}"
    assert (proposal["rows"], proposal["cols"]) == (field["rows"], field["cols"]), label
    if field["cols"] > 1:
        assert abs(proposal["colGap"] - field["colGap"]) <= 1.5, label
    if field["rows"] > 1:
        assert abs(proposal["rowGap"] - field["rowGap"]) <= 1.5, label
    assert abs(proposal["bubble"][0] - field["bubble"][0]) <= 5, label
    assert abs(proposal["bubble"][1] - field["bubble"][1]) <= 5, label
    gx = field["origin"][0] + field["bubble"][0] / 2.0
    gy = field["origin"][1] + field["bubble"][1] / 2.0
    px = proposal["origin"][0] + proposal["bubble"][0] / 2.0
    py = proposal["origin"][1] + proposal["bubble"][1] / 2.0
    truth = ring_truth(name, field["id"])
    bias_x = abs(truth[0] - gx) if truth else 0.0
    bias_y = abs(truth[1] - gy) if truth else 0.0
    assert abs(proposal["origin"][0] - field["origin"][0]) <= 3 + bias_x + 0.5, (label, proposal["origin"], bias_x)
    assert abs(proposal["origin"][1] - field["origin"][1]) <= 3 + bias_y + 0.5, (label, proposal["origin"], bias_y)
    if truth:
        # Hough itself is only good to ~1-2 px (e.g. stream_ios on Input_1:
        # a direct profile puts the ring centre at y=755.0, Hough at 753.0).
        assert abs(px - truth[0]) <= 3.0 and abs(py - truth[1]) <= 3.0, (label, (px, py), truth)
    if field["id"] in MCQ_IDS:
        assert (proposal["kind"], proposal["axis"]) == ("mcq", "rows"), label
        assert proposal["values"] == ["A", "B", "C", "D"], label
    else:
        assert (proposal["kind"], proposal["axis"]) == ("choice", "cols"), label


@pytest.mark.parametrize("name", NAMES)
def test_every_gt_field_from_a_rough_rectangle(name):
    page = reference(name)
    rng = random.Random(20261003 + NAMES.index(name))
    for field in FIELDS:
        x0, y0, x1, y1 = gt_bounds(field)
        for trial in range(6):
            m = [rng.randint(10, 40) for _ in range(4)]
            rect = [x0 - m[0], y0 - m[1], (x1 - x0) + m[0] + m[2], (y1 - y0) + m[1] + m[3]]
            check_proposal(name, field, propose_field(page, rect), f" margins={m}")


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("block", MCQ_IDS)
def test_rectangles_including_question_numbers_and_header(name, block):
    """Regression: users draw boxes that include the printed question-number
    column and the 'Q A B C D' header; those glyphs must not become bubbles."""
    field = field_by_id(block)
    ox = field["origin"][0]
    numbers_left = ox - 31  # left edge of the 2-digit question numbers
    for left_pad in (15, 25, 35):
        for top in (905, 915, 925):
            x0 = numbers_left - left_pad
            x1 = ox + 3 * 48 + 47 + 10  # 10 px right of option D
            y1 = 955 + 9 * 57 + 47 + 10
            proposal = propose_field(reference(name), [x0, top, x1 - x0, y1 - top])
            check_proposal(name, field, proposal, f" sloppy left={left_pad} top={top}")


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("field_id,x0", [("test_p1", 40), ("test_p2", 148)])
def test_choice_rectangles_including_type_box_and_letters(name, field_id, x0):
    """The 'TEST PAPER TYPE' panel: printed A/B/C letters left of the bubbles
    and the square 'Type' write-in box above them inside the rectangle."""
    field = field_by_id(field_id)
    rect = [x0, 668, 100, 240]  # letters + type box + three bubbles
    check_proposal(name, field, propose_field(reference(name), rect), " with labels")


@pytest.mark.parametrize("name", NAMES)
def test_gt_offsets_are_measured(name):
    """Documents the GT template's own offset from the printed rings."""
    offsets = {}
    for field in FIELDS:
        truth = ring_truth(name, field["id"])
        assert truth is not None, field["id"]
        gx = field["origin"][0] + field["bubble"][0] / 2.0
        gy = field["origin"][1] + field["bubble"][1] / 2.0
        offsets[field["id"]] = (round(truth[0] - gx, 1), round(truth[1] - gy, 1))
    print(f"\n{name} printed-ring centre minus GT centre (px):", offsets)
    # Blocks 31-50 are printed left of the GT boxes on both scans.
    assert offsets["q41_50"][0] < -3 and offsets["q31_40"][0] < -3


def _match(fields, field):
    gx = field["origin"][0] + field["bubble"][0] / 2.0
    gy = field["origin"][1] + field["bubble"][1] / 2.0
    for proposal in fields:
        px = proposal["origin"][0] + proposal["bubble"][0] / 2.0
        py = proposal["origin"][1] + proposal["bubble"][1] / 2.0
        if (proposal["rows"], proposal["cols"]) == (field["rows"], field["cols"]) and np.hypot(px - gx, py - gy) <= 10:
            return proposal
    return None


@functools.lru_cache(maxsize=None)
def autodetected(name: str):
    return autodetect_page(reference(name))


@pytest.mark.parametrize("name", NAMES)
def test_autodetect_recovers_every_field(name):
    result = autodetected(name)
    recovered = {f["id"]: _match(result["fields"], f) for f in FIELDS}
    print(f"\n{name}: autodetect recovered {sum(v is not None for v in recovered.values())}/10 fields, "
          f"{len(result['fields'])} proposed, stats={result['stats']}")
    assert all(v is not None for v in recovered.values()), [k for k, v in recovered.items() if v is None]
    assert len(result["fields"]) == len(FIELDS)
    for index, block in enumerate(MCQ_IDS):
        proposal = recovered[block]
        assert proposal["kind"] == "mcq" and proposal["axis"] == "rows"
        assert proposal["labels"]["start"] == 1 + 10 * index  # column-major numbering
        assert proposal["name"] == f"Questions {1 + 10 * index}-{10 + 10 * index}"
    for field_id in ("test_p1", "test_p2", "stream_ios", "stream_iio", "absent"):
        assert recovered[field_id]["kind"] == "choice"


def test_autodetect_barcode_zones_on_input_1():
    zones = autodetected("Input_1.jpeg")["zones"]
    assert [z["name"] for z in zones] == ["barcode_1", "barcode_2", "barcode_3"]
    assert [z["value"] for z in zones] == ["00AA", "S93400", "001F04"]  # top-to-bottom, left-to-right
    assert all(z["kind"] == "barcode" and z["symbology"] == "code39" for z in zones)
    for zone, gt_id in zip(zones, ("bc_paper", "bc_subject", "bc_class")):
        x, y, w, h = zone["rect"]
        gx, gy, gw, gh = ZONES[gt_id]["rect"]
        overlap_x = min(x + w, gx + gw) - max(x, gx)
        overlap_y = min(y + h, gy + gh) - max(y, gy)
        assert overlap_x > 0.8 * min(w, gw) and overlap_y > 0.6 * min(h, gh)
    assert autodetected("Input_2.jpeg")["zones"] == []  # printed without barcodes


@pytest.mark.parametrize("use_original", [False, True])
def test_snap_barcode_zones_decode_code39(use_original):
    image, result = aligned("Input_1.jpeg")
    expected = {"bc_subject": "S93400", "bc_paper": "00AA", "bc_class": "001F04"}
    kwargs = {"original": image, "page_to_original": result["page_to_original"]} if use_original else {}
    for zone_id, value in expected.items():
        rect = ZONES[zone_id]["rect"]
        snapped = snap_zone(result["reference"], rect, "barcode", **kwargs)
        assert snapped["ok"] and snapped["value"] == value, (zone_id, snapped)
        assert snapped["format"] == "Code39" and snapped["symbology"] == "code39"
        assert snapped["value"] != "A000046084"  # the Code 32 misreading of 001F04
        x, y, w, h = snapped["rect"]
        gx, gy, gw, gh = rect
        assert gx - 25 <= x and x + w <= gx + gw + 25 and gy - 25 <= y and y + h <= gy + gh + 25


# Printed borders (x0, y0, x1, y1; end exclusive) of single write-in boxes,
# measured on these references: the paper 'Type' box and the parent's-name
# box (handwritten "Kriti Singh" on Input_1, the 't' crossing the whole box).
SINGLE_BOXES = {
    "Input_1.jpeg": {"type": (70, 677, 111, 721), "parent": (315, 1617, 785, 1663)},
    "Input_2.jpeg": {"type": (70, 678, 111, 723), "parent": (315, 1618, 785, 1665)},
}


@pytest.mark.parametrize("name", NAMES)
def test_snap_single_write_in_box_keeps_the_printed_border(name):
    """Regression: 'Detect boxes' on one large box cut it to a piece (split by
    the handwritten 't') or 2 px inside its border."""
    page = reference(name)
    for label, (x0, y0, x1, y1) in SINGLE_BOXES[name].items():
        for margin in (-5, 0, 15):  # drawn inside the border, on it, loosely around it
            rect = [x0 - margin, y0 - margin, x1 - x0 + 2 * margin, y1 - y0 + 2 * margin]
            snapped = snap_zone(page, rect, "icr")
            assert snapped["ok"] and snapped["boxes"] == 1, (label, margin, snapped)
            sx, sy, sw, sh = snapped["rect"]
            assert sx <= x0 and sy <= y0 and sx + sw >= x1 and sy + sh >= y1, (label, margin, snapped["rect"])
            assert sx >= x0 - 4 and sy >= y0 - 4 and sx + sw <= x1 + 4 and sy + sh <= y1 + 4, (label, margin, snapped["rect"])


def _read_with_engine(document: dict, image_name: str, folder: Path):
    from src.generic.fields import compile_template
    from src.engine import SheetTemplate
    from src.generic.runner import build_tuning_config

    folder.mkdir(parents=True, exist_ok=True)
    compiled = compile_template(document)
    (folder / "template.json").write_text(json.dumps(compiled), encoding="utf-8")
    shutil.copyfile(MARKER, folder / "omr_marker.jpg")
    config = build_tuning_config(folder, compiled)
    template = SheetTemplate(folder / "template.json", config)
    gray = cv2.imread(str(ROOT / "inputs" / image_name), cv2.IMREAD_GRAYSCALE)
    straightened = template.straighten(gray, image_name)
    response, _ = template.read(straightened.page)
    return compiled, response


@pytest.mark.parametrize("name", NAMES)
def test_engine_reads_autodetected_template_like_builtin(name, tmp_path):
    """End to end: a template built purely from autodetect_page proposals
    reads the same answers as the production olympiad template."""
    fields = autodetected(name)["fields"]
    clean = [{k: v for k, v in f.items() if k not in ("confidence", "detected", "printed", "residual_px", "missing")}
             for f in fields]
    drawer_doc = {
        "pageDimensions": [1240, 1760],
        "bubbleDimensions": [47, 47],
        "fieldBlocks": {},
        "preProcessors": aligned(name)[1]["preProcessors"],
        "crator": {"schema": 2, "name": "drawer", "source": "drawer", "processing": {"width": 666, "height": 820},
                   "fields": clean, "zones": []},
    }
    _, ours = _read_with_engine(drawer_doc, name, tmp_path / "drawer")
    _, builtin = _read_with_engine(json.loads((LIBRARY / "template.json").read_text(encoding="utf-8")), name,
                                   tmp_path / "builtin")
    by_label = {}
    for field in clean:
        if field["kind"] == "mcq":
            for k in range(field["rows"]):
                by_label[f"F{field['labels']['start'] + k:03d}"] = f"Q{field['labels']['start'] + k}"
    mismatches = [(gt, builtin[gt], ours[q]) for gt, q in by_label.items() if builtin[gt] != ours[q]]
    assert len(by_label) == 50
    assert mismatches == []
    # Choice fields: same selected position.
    for gt_field in FIELDS:
        if gt_field["kind"] != "choice":
            continue
        proposal = _match(fields, gt_field)
        label = proposal["labels"][0]
        gt_value = builtin[gt_field["labels"][0]]
        our_value = ours[label]
        gt_pos = gt_field["values"].index(gt_value) if gt_value else None
        our_pos = proposal["values"].index(our_value) if our_value else None
        assert gt_pos == our_pos, (gt_field["id"], gt_value, our_value)


def test_proposals_are_valid_crator_fields():
    from src.generic.fields import normalize_crator

    fields = autodetected("Input_1.jpeg")["fields"]
    meta = normalize_crator({"fields": [dict(f) for f in fields], "zones": autodetected("Input_1.jpeg")["zones"]},
                            [1240, 1760])
    assert len(meta["fields"]) == 10 and len(meta["zones"]) == 3
    one = propose_field(reference("Input_2.jpeg"), [40, 925, 240, 610])
    assert one["id"].startswith("f_") and len(one["id"]) == 8
    assert isinstance(one["origin"][0], int) and isinstance(one["bubble"][0], int)
    assert one["labels"] == {"prefix": "Q", "start": 1, "step": 1, "pad": 0}
    assert 0.8 <= one["confidence"] <= 1.0 and len(one["detected"]) >= 36


def _timed(fn, repeats: int) -> float:
    """Best of ``repeats`` calls. Uses CPU time when it is measurable (Windows
    ticks are ~16 ms) and lower than wall time, so the budget stays meaningful
    when other jobs load the machine."""
    best = float("inf")
    for _ in range(repeats):
        wall, cpu = time.perf_counter(), time.process_time()
        fn()
        wall, cpu = time.perf_counter() - wall, time.process_time() - cpu
        best = min(best, min(wall, cpu) if cpu >= 0.03 else wall)
    return best


def _foreign_cpu_load() -> float:
    """System CPU usage (%) while this process idles; 0 if psutil is missing."""
    try:
        import psutil
    except Exception:  # pragma: no cover
        return 0.0
    return float(psutil.cpu_percent(interval=0.5))


def test_performance_budget():
    page = reference("Input_1.jpeg")
    autodetect_page(page)
    load = _foreign_cpu_load()
    best = _timed(lambda: autodetect_page(page), 3)
    print(f"\nautodetect_page best {best * 1000:.0f} ms (other processes using {load:.0f}% CPU)")
    if load > 50 and best >= 0.4:
        pytest.skip(f"machine saturated by other processes ({load:.0f}% CPU): timing not meaningful "
                    f"(autodetect {best * 1000:.0f} ms)")
    assert best < 0.4
    per_field = []
    for field in FIELDS:
        x0, y0, x1, y1 = gt_bounds(field)
        rect = [x0 - 20, y0 - 20, x1 - x0 + 40, y1 - y0 + 40]
        propose_field(page, rect)
        per_field.append(_timed(lambda: propose_field(page, rect), 2))
    print(f"propose_field ms: {[round(t * 1000, 1) for t in per_field]}")
    if load > 50 and statistics.median(per_field) >= 0.06:
        pytest.skip(f"machine saturated by other processes ({load:.0f}% CPU): timing not meaningful")
    assert statistics.median(per_field) < 0.06
    assert max(per_field) < 0.12
