"""Checked sheets: each student's scan with the marking drawn on it (src/scoring/checked_sheets.py).

A synthetic run is made from the "Quick test - 50 questions" designer preset:
made-up answers are filled in, the page is "scanned" (rotated, shifted,
blurred, noisy) and read by the real batch runner, then graded. The checks
look at the drawn pixels: boxes are coloured by option (green: part of the
right answer, centred on the student's own ink when they marked it, around an
empty bubble when they missed it; red: a mark that is not part of it; grey: a
mark on a question that is not scored), never blue or amber; the header is a
compact strip above the sheet that names the student by the chosen details.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import shutil
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.scoring import checked_sheets as cs
from src.scoring.pipeline import RESULT_FILE, remove_temp_files, run_evaluation, save_config

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PRESET = "designer-quick-test-50"
DPI = 150.0
PX = DPI / 25.4

pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")

# The key and two students. Student 1 shows every case on purpose:
# Q1 right, Q2 wrong, Q3 blank, Q4 two marks, Q5 a bonus, Q6 dropped, Q7 multi-correct key, partly right.
KEY = {f"Q{i}": "ABCD"[(i * 7) % 4] for i in range(1, 51)}
KEY.update({"Q1": "A", "Q2": "C", "Q3": "D", "Q4": "A", "Q7": "BD"})
STUDENT_1 = {"Roll": "410007", "Q1": "A", "Q2": "B", "Q4": "AB", "Q5": "C", "Q6": "D", "Q7": "B",
             **{f"Q{i}": KEY[f"Q{i}"] for i in range(8, 51)}}
STUDENT_2 = {"Roll": "410019", **{f"Q{i}": KEY[f"Q{i}"] for i in range(1, 51)}}
CONFIG = {
    "name": "Unit Test 7",
    "sets": {"A": {"answers": KEY}},
    "sections": [
        {"name": "Physics", "questions": [f"Q{i}" for i in range(1, 26)], "marks": {"correct": 4, "wrong": -1}},
        {"name": "Chemistry", "questions": [f"Q{i}" for i in range(26, 51)], "marks": {"correct": 4, "wrong": -1}, "partial": "proportional"},
    ],
    "overrides": {"Q5": {"bonus": "all"}, "Q6": {"drop": True}},
    "studentColumns": ["Roll"],
}
# Q7 sits in Physics (no partial scheme): give it its own section member list.
CONFIG["sections"][0]["questions"].remove("Q7")
CONFIG["sections"][1]["questions"].append("Q7")


# ---------------------------------------------------------------------------
# A synthetic run
# ---------------------------------------------------------------------------


def _fill(gray, cx, cy, d, ink=34):
    cv2.circle(gray, (int(round((cx * PX - 0.5) * 16)), int(round((cy * PX - 0.5) * 16))), int(round(0.42 * d * PX * 16)), ink, -1, cv2.LINE_AA, 4)


def _scan(gray, angle, shift, seed):
    rng = np.random.default_rng(seed)
    h, w = gray.shape
    pad_y, pad_x = int(h * 0.03), int(w * 0.035)
    canvas = np.full((h + 2 * pad_y, w + 2 * pad_x), 236, np.uint8)
    canvas[pad_y:pad_y + h, pad_x:pad_x + w] = gray
    matrix = cv2.getRotationMatrix2D((canvas.shape[1] / 2.0, canvas.shape[0] / 2.0), angle, 0.99)
    matrix[:, 2] += shift
    out = cv2.warpAffine(canvas, matrix, (canvas.shape[1], canvas.shape[0]), flags=cv2.INTER_LINEAR, borderValue=236)
    out = cv2.GaussianBlur(out, (0, 0), 0.7)
    return np.clip(out.astype(np.float32) + rng.normal(0, 3.0, out.shape), 0, 255).astype(np.uint8)


def _make_run(folder: Path, students, angles=(2.5, -1.8), copies: int = 1) -> Path:
    from src.design.compile import compile_design, write_marker
    from src.design.layout import bubble_map
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes
    from src.generic.runner import GenericRun

    design = PRESETS[PRESET][0]()
    template_dir = folder / "template"
    template_dir.mkdir(parents=True)
    (template_dir / "template.json").write_text(json.dumps(compile_design(dict(design, name="Quick test"), name="Quick test")), encoding="utf-8")
    write_marker(template_dir / "omr_marker.jpg")
    bmap = bubble_map(design)
    page = rasterize(render_pdf_bytes(design), dpi=DPI, grayscale=True)[0]
    scans = folder / "scans"
    scans.mkdir()
    number = 0
    for index, marks in enumerate(students):
        sheet = page.copy()
        for column, value in marks.items():
            info = bmap[column]
            if info["joined"]:
                for position, char in enumerate(value):
                    _fill(sheet, *info["positions"][position][char])
            else:
                for option in value:
                    _fill(sheet, *info["values"][option])
        image = _scan(sheet, angles[index % len(angles)], (6.0 * (index % 3 - 1), -4.0 * (index % 2)), index)
        for _ in range(copies):
            number += 1
            cv2.imwrite(str(scans / f"S{number:03d}.jpg"), image, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    output = folder / "Unit Test 7"
    GenericRun(scans, output, template_dir / "template.json", num_threads=2, allow_processes=False,
               resource_config=ROOT / "templates" / "config.json", progress=lambda *_: None).run()
    return output


@pytest.fixture(scope="module")
def graded(tmp_path_factory):
    """A graded two-student run (read by the real runner) and its evaluation result."""
    folder = tmp_path_factory.mktemp("checked")
    output = _make_run(folder, [STUDENT_1, STUDENT_2])
    save_config(output, CONFIG)
    outcome = run_evaluation(output, formats=[], checked_sheets=True, checked_workers=2)
    result = json.loads((output / ".crator" / RESULT_FILE).read_text(encoding="utf-8"))
    return output, outcome, result


def _student(result, roll):
    return next(student for student in result["students"] if student["values"].get("Roll") == roll)


def _image(path: Path) -> np.ndarray:
    image = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    assert image is not None, path
    return image


# ---------------------------------------------------------------------------
# Pixels: boxes centred on the ink, in the verdict's colour
# ---------------------------------------------------------------------------


def _bgr(name):
    red, green, blue = cs.RGB[name]
    return np.array([blue, green, red], dtype=np.int32)


BLUE = np.array([235, 99, 37], dtype=np.int32)  # BGR: the former "correct answer" blue
AMBER = np.array([6, 119, 217], dtype=np.int32)  # BGR: the former dashed "not attempted" amber (now only the partial badge)


def _box_pixels(image, renderer, rect, pitch, colour):
    """(count, centre) of the pixels of ``colour`` (a palette name or a BGR array) in the ring where a box around ``rect`` is drawn."""
    stroke, outline = renderer._box(rect, pitch)
    ring = np.zeros(image.shape[:2], np.uint8)
    cv2.polylines(ring, [outline], False, 255, stroke, cv2.LINE_8, 4)
    ys, xs = np.nonzero(ring)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    window = image[y0:y1, x0:x1].astype(np.int32)
    target = _bgr(colour) if isinstance(colour, str) else colour
    slate = isinstance(colour, str) and colour == "neutral"
    hits = (np.linalg.norm(window - target, axis=2) < (40 if slate else 70)) & (ring[y0:y1, x0:x1] > 0)
    if slate:
        hits &= window[..., 0] - window[..., 2] >= 25  # bluish slate, not the grey of the scan (ink edges, paper)
    ys, xs = np.nonzero(hits)
    if not len(xs):
        return 0, None
    return int(hits.sum()), (x0 + xs.mean(), y0 + ys.mean())


def _ink_centre(image, renderer, rect):
    """Centre of the student's dark, colourless ink inside a bubble (measured on the drawn image)."""
    x, y, w, h = rect
    cx, cy = renderer.to_output(x + (w - 1) / 2.0, y + (h - 1) / 2.0)
    half = 0.5 * min(w, h) * renderer.scale
    x0, y0, x1, y1 = int(cx - half), int(cy - half), int(cx + half) + 1, int(cy + half) + 1
    window = image[y0:y1, x0:x1].astype(np.int32)
    dark = (window.max(axis=2) < 110) & ((window.max(axis=2) - window.min(axis=2)) < 40)
    ys, xs = np.nonzero(dark)
    assert len(xs) > 20, "no ink found in the bubble"
    return x0 + xs.mean(), y0 + ys.mean()


def _ink_inside(image, renderer, rect):
    """Dark, colourless pixels inside a bubble's printed ring (the student's ink), measured on the drawn image."""
    x, y, w, h = rect
    cx, cy = renderer.to_output(x + (w - 1) / 2.0, y + (h - 1) / 2.0)
    half = 0.3 * min(w, h) * renderer.scale
    window = image[int(cy - half):int(cy + half) + 1, int(cx - half):int(cx + half) + 1].astype(np.int32)
    return int(((window.max(axis=2) < 110) & ((window.max(axis=2) - window.min(axis=2)) < 40)).sum())


def test_boxes_are_coloured_by_option_and_sit_on_the_ink(graded):
    output, outcome, result = graded
    from src.generic.runstore import load_run

    _summary, sheets = load_run(output)
    prepared = cs.prepare(output, result, sheets)
    renderer = cs.Renderer(prepared["geometry"], prepared["width"])
    spec = next(item for item in prepared["specs"] if item["header"]["title"] == "410007")
    image = renderer.render(spec)
    header_height = image.shape[0] - renderer.height
    sheet = image[header_height:]
    questions = prepared["geometry"]["questions"]

    def place(column):
        return questions[column]["bubbles"], questions[column]["pitch"]

    checks = [  # (question, option, colour, the student marked it): green = part of the right answer
        ("Q1", "A", "correct", True),  # right and marked
        ("Q2", "B", "wrong", True),  # wrong: the mark red ...
        ("Q2", "C", "correct", False),  # ... the right answer green, around an empty bubble
        ("Q3", "D", "correct", False),  # not attempted: the right answer green (no dashed amber)
        ("Q4", "A", "correct", True),  # two marks, key A: the right one green ...
        ("Q4", "B", "wrong", True),  # ... the other red
        ("Q5", "C", "neutral", True),  # bonus: not scored, grey
        ("Q6", "D", "neutral", True),  # dropped: grey
        ("Q7", "B", "correct", True),  # partial credit, key BD: the marked right option green ...
        ("Q7", "D", "correct", False),  # ... and the one they missed green, empty
    ]
    for column, option, colour, marked in checks:
        bubbles, pitch = place(column)
        count, centre = _box_pixels(sheet, renderer, bubbles[option], pitch, colour)
        assert count > 80, (column, option, colour, count)
        ink = _ink_inside(sheet, renderer, bubbles[option])
        if marked:
            assert ink > 20, (column, option, ink)
            # Measured on the image: the box is centred on the student's own mark.
            ink_centre = _ink_centre(sheet, renderer, bubbles[option])
            assert abs(centre[0] - ink_centre[0]) < 2.0 and abs(centre[1] - ink_centre[1]) < 2.0, (column, option, centre, ink_centre)
        else:
            assert ink < 5, (column, option, ink)  # a green box around an empty bubble: the answer they missed
        for other in {"correct", "wrong", "neutral"} - {colour}:
            assert _box_pixels(sheet, renderer, bubbles[option], pitch, other)[0] < 25, (column, option, other)
    # Options that were neither marked nor right have no box.
    for column, option in (("Q1", "D"), ("Q13", "B"), ("Q17", "B")):  # no boxed neighbour (left, right, above, below)
        bubbles, pitch = place(column)
        for colour in ("correct", "wrong", "neutral"):
            count, _centre = _box_pixels(sheet, renderer, bubbles[option], pitch, colour)
            assert count < 25, (column, option, colour, count)
    # No blue and no amber box anywhere: around every bubble of every question
    # (amber is left only in the partial-credit badge), and no blue at all.
    for column, body in questions.items():
        for option, rect in body["bubbles"].items():
            for colour in (BLUE, AMBER):
                count, _centre = _box_pixels(sheet, renderer, rect, body["pitch"], colour)
                assert count < 6, (column, option, count)
    assert int((np.linalg.norm(image.astype(np.int32) - BLUE, axis=2) < 70).sum()) == 0
    # Nothing but the marking is drawn on the scan: the image is the header strip
    # above the sheet exactly as draw_marks leaves it.
    plain = renderer._load(spec)
    renderer.draw_marks(plain, spec)
    assert np.array_equal(sheet, plain)
    assert np.array_equal(image[:header_height], renderer.header(spec["header"], spec["stamp"]))
    # Each question's badge is filled with its verdict's colour (hollow badges have a white centre).
    for column, colour, hollow in (("Q1", "correct", False), ("Q2", "wrong", False), ("Q4", "wrong", False),
                                   ("Q7", "partial", False), ("Q3", "blank", True), ("Q6", "neutral", True)):
        cx, cy = renderer.to_output(*questions[column]["badge"])
        radius = questions[column]["d"] * renderer.scale / 2
        ring = sheet[int(cy - radius * 0.75):int(cy + radius * 0.75) + 1, int(cx - radius * 0.75):int(cx + radius * 0.75) + 1].astype(np.int32)
        share = float((np.linalg.norm(ring - _bgr(colour), axis=2) < 60).mean())
        assert share > (0.08 if hollow else 0.35), (column, share)


def test_batch_folder_header_and_names(graded):
    output, outcome, result = graded
    folder = Path(outcome["paths"]["checked"])
    assert folder == output / "Unit Test 7 Checked sheets"
    assert sorted(path.name for path in folder.iterdir()) == ["410007.jpg", "410019.jpg"]
    assert not any(path.name.startswith("Unit Test 7 Checked sheets.") for path in output.iterdir())  # no staging left
    first = _image(folder / "410007.jpg")
    assert 1500 <= first.shape[1] <= 2000 and first.shape[0] > first.shape[1]
    assert _image(folder / "410019.jpg").shape == first.shape  # one size per batch

    student = _student(result, "410007")
    info = cs.header_info(student, result, ["Roll"])
    assert info["title"] == "410007" and info["exam"] == "Unit Test 7"
    # No rank, no file name, no set (one set only): just the chosen detail.
    assert "rank" not in info and info["details"] == [] and info["set"] == ""
    assert info["total"] == student["total"] and info["max"] == student["max"] == 4 * 49 - 0  # Q6 dropped: 49 scored
    assert [section["name"] for section in info["sections"]] == ["Physics", "Chemistry"]
    assert [section["marks"] for section in info["sections"]] == [student["sections"]["Physics"]["marks"], student["sections"]["Chemistry"]["marks"]]
    counts = info["counts"]
    assert (counts["correct"], counts["wrong"], counts["blank"], counts["multi"], counts["partial"], counts["bonus"]) == (44, 1, 1, 1, 1, 1)
    # Q1 +4, Q2 -1, Q3 0, Q4 -1 (two marks), Q5 bonus +4, Q6 dropped (no marks), Q7 half of +4.
    spec = next(item for item in cs.prepare(output, result, _sheets(output))["specs"] if item["header"]["title"] == "410007")
    labels = {item["c"]: item["label"] for item in spec["marks"]}
    assert (labels["Q1"], labels["Q2"], labels["Q3"], labels["Q4"], labels["Q5"], labels["Q6"], labels["Q7"]) == ("+4", "−1", "0", "−1", "+4", "", "+2")
    assert spec["header"]["neutral"]  # the marks on bonus Q5 and dropped Q6 are grey: the legend shows "Not scored"


def _sheets(output):
    from src.generic.runstore import load_run

    return load_run(output)[1]


def test_names_and_text_helpers():
    student = {"index": 4, "file": "S005.jpg", "values": {"Roll No": " 1001 ", "Candidate Name": "Riya: Das?"}}
    assert cs.file_stem_for(student, ["Candidate Name", "Roll No"]) == "1001 - Riya_ Das_"
    assert cs.file_stem_for({"index": 0, "file": "scan 01.jpeg", "values": {}}, ["Roll"]) == "scan 01"
    assert cs.file_stem_for({"index": 2, "file": "", "values": {"Roll": ""}}, ["Roll"]) == "Sheet 3"
    assert cs.file_stem_for({"index": 0, "file": "x.jpg", "values": {"Roll": "CON"}}, ["Roll"]) == "_CON"
    assert len(cs.file_stem_for({"index": 0, "file": "x.jpg", "values": {"Name": "A" * 300}}, ["Name"])) <= 80
    assert cs.unique_names(["1001 - Riya", "1001 - riya", "1002", "1001 - Riya"]) == [
        "1001 - Riya.jpg", "1001 - riya (2).jpg", "1002.jpg", "1001 - Riya (3).jpg"]
    assert [cs.format_marks(value) for value in (4, -1, 0, 2.5, -0.25, 1 / 3, "x")] == ["+4", "−1", "0", "+2.5", "−0.25", "+0.33", ""]
    # Section percentages are whole numbers: 80 stays "80" (not "8"), 100 stays "100".
    assert [cs.format_number(value, 0) for value in (80, 100, 10, 0, 99.6, -0.2)] == ["80", "100", "10", "0", "100", "0"]
    assert [cs.format_number(value) for value in (286, 71.5, -3, 300.0, None)] == ["286", "71.5", "−3", "300", "–"]
    assert cs.key_label("-1.5 | 2 to 3") == "key −1.5 | 2 to 3"
    assert cs.student_identity({"values": {"Name": "Ana", "Roll": "7"}}, ["Name", "Roll"]) == ("Ana", "7")


def test_option_colours():
    colours = cs.Renderer.option_colours
    assert colours("correct", ["A"], ["A"]) == [("A", "correct")]
    assert colours("wrong", ["B"], ["C"]) == [("B", "wrong"), ("C", "correct")]  # the right answer they missed: green
    assert colours("multi", ["A", "B"], ["A"]) == [("A", "correct"), ("B", "wrong")]  # by option, not by verdict
    assert colours("blank", [], ["D"]) == [("D", "correct")]
    assert colours("partial", ["B"], ["B", "D"]) == [("B", "correct"), ("D", "correct")]
    assert colours("partial", ["A", "B"], ["B", "D"]) == [("A", "wrong"), ("B", "correct"), ("D", "correct")]
    assert colours("invalid", ["A"], ["C"]) == [("A", "wrong"), ("C", "correct")]
    for verdict in ("bonus", "dropped", "ignored"):  # not scored: the marks grey, no answer shown
        assert colours(verdict, ["C"], ["A"]) == [("C", "neutral")]
    assert colours("correct", ["A"], ["A", "C"]) == [("A", "correct")]  # "A or C": the other alternative was not missed


def _header_base():
    return {"exam": "Final Exam 2026", "set": "B", "title": "Aarav Sharma", "details": ["Roll No 26101231", "Class 10 B"],
            "total": 286, "max": 400, "percent": 71.5, "grade": "B1", "pass": True,
            "sections": [{"name": name, "marks": marks, "max": 100, "percent": marks} for name, marks in
                         (("Physics", 76), ("Chemistry", 81), ("Mathematics", 72), ("Biology", 57))],
            "counts": {"correct": 74, "wrong": 18, "blank": 8, "multi": 0, "partial": 0, "invalid": 0, "bonus": 0},
            "note": "", "scored": True, "neutral": False}


def _ink_columns(image, top, bottom, left=0):
    """Columns (from ``left``) with anything drawn in rows top..bottom of a header."""
    band = image[int(top):int(bottom), int(left):].astype(np.int32)
    return np.nonzero((band.min(axis=2) < 215).any(axis=0))[0] + int(left)


def _changed_columns(a, b, top, bottom):
    diff = np.abs(a[int(top):int(bottom)].astype(np.int32) - b[int(top):int(bottom)].astype(np.int32)).max(axis=2) > 40
    return np.nonzero(diff.any(axis=0))[0]


def test_the_header_strip_is_compact_and_nothing_overflows():
    painter = cs._HeaderPainter(1600, cs.FontBook())
    stamp = "5 Oct 2026, 20:15"
    base = _header_base()
    typical = painter.paint(base, stamp)
    assert typical.shape[1] == 1600 and typical.dtype == np.uint8
    assert 100 <= typical.shape[0] <= 140, typical.shape  # was about 400 px
    # Many sections: a second line, then "+N more"; the strip stays small.
    many = painter.paint(dict(base, sections=[{"name": f"Subject number {n + 1}", "marks": n, "max": 40} for n in range(30)]), stamp)
    assert typical.shape[0] < many.shape[0] <= 165
    drawn = [text for text in painter.texts if text.startswith("Subject number")]
    more = [text for text in painter.texts if text.endswith(" more")]
    assert len(more) == 1 and len(drawn) + int(more[0].split()[0].lstrip("+")) == 30 and drawn[:2] == ["Subject number 1", "Subject number 2"]
    painter.paint(base, stamp)
    assert not any(text.endswith(" more") for text in painter.texts)
    assert not any(text.startswith("Rank") or ".jpg" in text for text in painter.texts)
    assert cs._HeaderPainter(1800, painter.fonts).paint(base, stamp).shape[0] <= 160  # sizes scale with the width

    # Long, Hindi and unbroken names stay left of the score (line 2), long exam names
    # left of the legend (line 1), long section names left of the counts (line 3).
    line1, line2, line3 = (8, 44), (42, 95), (96, 119)
    bare = painter.paint(dict(base, title="", details=[]), stamp)
    score_left = _ink_columns(bare, *line2, left=800).min()
    for title, details in (("Venkata Subramaniam Ramakrishnan Iyer Chandrasekharan Pillai " * 3, ["Candidate Roll Number " + "9" * 60, "Class 10 B"]),
                           ("आरव शर्मा " * 12, ["रोल नंबर 4101", "कक्षा 10 ब"]),
                           ("W" * 300, ["Z" * 300])):
        drawn = painter.paint(dict(base, title=title, details=details), stamp)
        assert drawn.shape == bare.shape
        changed = _changed_columns(drawn, bare, *line2)
        assert len(changed) > 200 and changed.max() < score_left - 10, (title[:20], changed.max(), score_left)
    no_exam = painter.paint(dict(base, exam="", set=""), stamp)
    legend_left = _ink_columns(no_exam, *line1, left=800).min()
    drawn = painter.paint(dict(base, exam="All India Senior Secondary Mock Examination " * 6, note="No set marked: scored with set A"), stamp)
    assert _changed_columns(drawn, no_exam, *line1).max() < legend_left - 10
    no_sections = painter.paint(dict(base, sections=[]), stamp)
    counts_left = _ink_columns(no_sections, *line3, left=800).min()
    drawn = painter.paint(dict(base, sections=[{"name": "Section " + "W" * 200, "marks": 3, "max": 4}, {"name": "Hindi हिंदी", "marks": 1, "max": 4}]), stamp)
    assert drawn.shape == no_sections.shape and _changed_columns(drawn, no_sections, *line3).max() < counts_left - 10

    # The legend shows grey "Not scored" only when the sheet has grey boxes.
    def slate(image):
        region = image[line1[0]:line1[1], 800:].astype(np.int32)
        near = np.linalg.norm(region - _bgr("neutral"), axis=2) < 30
        return int((near & (region[..., 0] - region[..., 2] >= 30)).sum())

    assert slate(typical) == 0 and slate(painter.paint(dict(base, neutral=True), stamp)) > 20

    def swatch(image, name):
        region = image[line1[0]:line1[1], 800:].astype(np.int32)
        return int((np.linalg.norm(region - _bgr(name), axis=2) < 40).sum())

    assert swatch(typical, "correct") > 20 and swatch(typical, "wrong") > 20
    unscored = painter.paint(dict(base, scored=False, neutral=True, note="Not scored: the set on this sheet is blank"), stamp)
    assert swatch(unscored, "correct") == 0 and swatch(unscored, "wrong") == 0 and slate(unscored) > 20  # only "Not scored"
    assert "Correct answer" not in painter.texts and "Not scored" in painter.texts

    # Unusual students still render.
    for info in ({"exam": "E", "title": "T", "details": [], "total": 0, "max": 0, "percent": None, "sections": [], "counts": {}, "note": "",
                  "scored": True},
                 dict(base, scored=False, note="Not scored: the set on this sheet is blank, unknown or has no answer key"),
                 dict(base, total=-12.25, percent=-4.1, counts={"correct": 1210, "wrong": 4000, "blank": 5, "partial": 2, "bonus": 1})):
        image = painter.paint(info, "")
        assert image.shape[1] == 1600 and 100 <= image.shape[0] <= 140


def test_the_header_names_the_student_by_the_chosen_details():
    result = {"summary": {"name": "Unit Test"}, "config": {"sets": {"A": {}, "B": {}}, "setColumn": "Set"}, "sections": []}
    student = {"index": 4, "file": "S005.jpg", "set": "B", "flags": [], "questions": {}, "sections": {},
               "values": {"Name": "Riya Das", "Roll No": "1001", "Barcode": "1001", "Set": "B", "Class": "10 B", "Mobile": "98"}}
    info = cs.header_info(student, result, ["Name", "Roll No", "Class", "Mobile"])
    assert info["title"] == "Riya Das" and info["details"] == ["Roll No 1001", "Class 10 B"]  # the first, then the next two
    assert info["set"] == "B" and "rank" not in info
    info = cs.header_info(student, result, ["Roll No", "Name"])  # the order decides
    assert info["title"] == "1001" and info["details"] == ["Name Riya Das"]
    info = cs.header_info(student, result, ["Barcode", "Set", "Roll No", "Name"])  # with several sets the set column is skipped
    assert info["title"] == "1001" and info["details"] == ["Roll No 1001", "Name Riya Das"]  # equal values are both kept
    single = dict(result, config={"sets": {"A": {}}, "setColumn": "Set"})
    info = cs.header_info(dict(student, set="A"), single, ["Set", "Name"])  # one set: the set column is a detail like any other
    assert info["title"] == "B" and info["set"] == ""
    info = cs.header_info(dict(student, values={"Name": " ", "Roll No": ""}), result, ["Name", "Roll No"])
    assert info["title"] == "S005.jpg" and info["details"] == []  # the file name only when nothing else exists
    assert all("S005" not in part for part in cs.header_info(student, result, ["Name"])["details"])


def test_no_details_chosen_falls_back_to_the_template_id(graded):
    output, _outcome, result = graded
    config = dict(result["config"], studentColumns=[])
    sheets = [dict(sheet, values=dict(sheet["values"], Name="")) for sheet in _sheets(output)]  # no name read
    document, meta, page = cs.template_parts(output)
    assert cs.identity_columns(config, meta) == (["Name", "Roll"], [])  # the template's suggestion: names first, then the ID
    assert cs.identity_columns(result["config"], meta) == (["Roll"], [])  # a choice is kept as made
    unnamed = dict(result, config=config, students=[dict(student, values={}) for student in result["students"]])
    prepared = cs.prepare(output, unnamed, sheets)
    assert sorted(spec["header"]["title"] for spec in prepared["specs"]) == ["410007", "410019"]
    assert sorted(spec["name"] for spec in prepared["specs"]) == ["410007.jpg", "410019.jpg"]  # not S001.jpg


def test_the_header_preview_is_the_sheets_header(graded):
    """Grades & ranking > Student details previews the header strip with the painter
    of the sheets: after a grading it is the first student's checked-sheet header,
    pixel for pixel; the details follow the order asked for; before a grading the
    scores are an example, marked as such."""
    output, _outcome, result = graded
    sheets = _sheets(output)
    preview = cs.header_preview(output, ["Roll"], sheets=sheets, result=result, renderer_cache={})
    assert preview["example"] is False and preview["file"] == "S001.jpg"  # the first sheet in run order
    assert preview["title_column"] == "Roll"
    # A first detail that is empty on this sheet: the next one is the title, and the preview says which.
    assert cs.header_preview(output, ["Name", "Roll"], sheets=[dict(sheet, values=dict(sheet["values"], Name="")) for sheet in sheets],
                             result=result)["title_column"] == "Roll"
    strip = cv2.imdecode(np.frombuffer(preview["png"], np.uint8), cv2.IMREAD_COLOR)
    prepared = cs.prepare(output, result, sheets)
    renderer = cs.Renderer(prepared["geometry"], prepared["width"])
    spec = next(item for item in prepared["specs"] if item["file"] == "S001.jpg")
    image = renderer.render(spec)
    header = image[:image.shape[0] - renderer.height]
    assert strip.shape == header.shape == (preview["height"], preview["width"], 3)
    assert np.array_equal(strip, header)  # the same pixels as the checked sheet's top

    def drawn(columns):
        return cv2.imdecode(np.frombuffer(cs.header_preview(output, columns, sheets=sheets, result=result)["png"], np.uint8), cv2.IMREAD_COLOR)

    roll_first, question_first = drawn(["Roll", "Q1"]), drawn(["Q1", "Roll"])
    assert roll_first.shape == question_first.shape and not np.array_equal(roll_first, question_first)

    example = cs.header_preview(output, ["Roll"], sheets=sheets, result=None, config=CONFIG)
    assert example["example"] is True and example["width"] == preview["width"] and 100 <= example["height"] <= 165
    assert not np.array_equal(cv2.imdecode(np.frombuffer(example["png"], np.uint8), cv2.IMREAD_COLOR), strip)
    info = cs._example_header({"index": 0, "file": "S001.jpg", "values": {"Roll": "410007"}}, CONFIG, ["Roll"])
    assert info["note"] == cs.EXAMPLE_NOTE and info["title"] == "410007" and info["total"] == 60 and info["max"] == 80
    assert [section["name"] for section in info["sections"]] == ["Physics", "Chemistry"]
    # The example's grade and result come from the settings at 75% (the engine's band rule), no set is shown,
    # and a set column chosen as a detail is left out as on the sheets.
    settings = {"name": "Mock", "sets": {"A": {}, "B": {}}, "setColumn": "Set", "pass": {"percent": 80},
                "grading": {"bands": [{"min": 0, "grade": "E"}, {"min": 91, "grade": "A1"}, {"min": 71, "grade": "B1"}]}}
    info = cs._example_header({"index": 0, "file": "S001.jpg", "values": {"Set": "B", "Roll": "7"}}, settings, ["Set", "Roll"])
    assert (info["grade"], info["pass"], info["set"], info["title"], info["sections"]) == ("B1", False, "", "7", [])
    assert (info["total"], info["max"], info["percent"], info["scored"]) == (75, 100, 75.0, True)
    # Nothing to draw for: no sheet, or a grading whose students are no longer in the run.
    with pytest.raises(cs.CheckedSheetError) as no_sheets:
        cs.header_preview(output, ["Roll"], sheets=[], result=None, config=CONFIG)
    assert no_sheets.value.status == 404
    moved = [dict(sheet, rel=f"other/{sheet['file']}", file=f"X{sheet['file']}") for sheet in sheets]
    with pytest.raises(cs.CheckedSheetError, match="Grade again") as gone:
        cs.header_preview(output, ["Roll"], sheets=moved, result=dict(result, students=[dict(student, index=99) for student in result["students"]]))
    assert gone.value.status == 404


def test_codes_are_a_fallback_only_without_a_name_or_id():
    meta = {"fields": [], "zones": [{"id": "z1", "kind": "barcode", "name": "barcode_1", "rect": [0, 0, 100, 40], "outputs": [{"name": "barcode_1"}]},
                                    {"id": "z2", "kind": "handwriting", "name": "Name", "rect": [0, 50, 300, 40], "outputs": [{"name": "Name"}]}]}
    assert cs.identity_columns({"studentColumns": []}, meta) == (["Name"], ["barcode_1"])
    student = {"index": 0, "file": "S001.jpg", "values": {}}
    sheet = {"values": {"Name": "Riya Das", "barcode_1": "003A23"}}
    person, shown = cs.person_and_columns(student, sheet, ["Name"], ["barcode_1"])
    assert shown == ["Name"] and person["values"]["Name"] == "Riya Das"  # a name: no barcode line
    person, shown = cs.person_and_columns(student, {"values": {"Name": "", "barcode_1": "003A23"}}, ["Name"], ["barcode_1"])
    assert shown == ["barcode_1"] and cs.header_info(person, {"config": {}}, shown)["title"] == "003A23"  # better than the file name
    # A chosen column keeps the student's value; one the result does not hold comes from the sheet as read.
    person = cs.with_sheet_values({"values": {"Roll": "7", "Name": ""}}, {"values": {"Roll": "9", "Name": "Ana", "Class": "5"}}, ["Roll", "Name", "Class"])
    assert person["values"] == {"Roll": "7", "Name": "Ana", "Class": "5"}


def test_numeric_digits_are_green_red_or_grey():
    """A joined numeric answer: the digits read are boxed green when the answer is right, red when it is wrong, grey when not scored."""
    rects = [{str(digit): (40.0 + 30 * column, 40.0 + 30 * digit, 20.0, 20.0) for digit in range(10)} for column in range(2)]
    geometry = {"page": [200, 400], "extent": [0.0, 0.0, 200.0, 400.0],
                "questions": {"Q61": {"digits": rects, "labels": ["Q61_1", "Q61_2"], "pitch": 30.0, "badge": None, "d": 0.0, "label": 0.0, "dir": "right"}}}
    renderer = cs.Renderer(geometry, 1000)
    for verdict, colour in (("correct", "correct"), ("wrong", "wrong"), ("blank", None), ("bonus", "neutral"), ("dropped", "neutral")):
        image = np.full((renderer.height, renderer.width, 3), 255, np.uint8)
        digits = [] if verdict == "blank" else [["1"], ["2"]]
        renderer.draw_marks(image, {"marks": [{"c": "Q61", "v": verdict, "digits": digits, "key": [], "label": ""}]})
        for name in ("correct", "wrong", "neutral"):
            for column, digit in ((0, "1"), (1, "2")):
                count = _box_pixels(image, renderer, rects[column][digit], 30.0, name)[0]
                assert (count > 80) == (name == colour), (verdict, name, column, count)
        assert int((np.linalg.norm(image.astype(np.int32) - BLUE, axis=2) < 70).sum()) == 0


# ---------------------------------------------------------------------------
# Badge placement
# ---------------------------------------------------------------------------


def _rows_field(x: float, start: int) -> dict:
    return {"axis": "rows", "values": ["A", "B", "C", "D"], "role": "question", "id": f"f{start}", "kind": "mcq",
            "origin": [x, 100], "bubble": [37, 37], "rows": 10, "cols": 4, "rowGap": 40.0, "colGap": 48.0, "multi": False,
            "name": f"Questions {start}-{start + 9}", "labels": {"prefix": "Q", "start": start, "step": 1, "pad": 0},
            "required": False, "emptyValue": "", "pattern": None}


def _two_columns(second_x: int):
    """Questions 1-10 and 11-20 side by side, each row's number printed just left of
    its A bubble (as on the EBSR sheets): the geometry and the print map."""
    from src.generic.fields import question_columns

    meta = {"fields": [_rows_field(60, 1), _rows_field(second_x, 11)], "zones": []}
    page = [second_x + 300, 600]
    print_map = np.zeros((page[1] // 2, page[0] // 2), np.uint8)  # half resolution, as InkMap keeps it
    for field in meta["fields"]:
        x = int(field["origin"][0])
        for row in range(10):
            y = 100 + row * 40
            print_map[(y + 8) // 2:(y + 30) // 2, (x - 34) // 2:(x - 6) // 2] = 1
    geometry = cs.build_geometry(meta, {"preProcessors": []}, page, question_columns(meta),
                                 {"marks": {"correct": 4, "wrong": -1}}, ink=cs.InkMap(print_map, (0.0, 0.0), 0.5))
    return geometry, meta


def test_no_badge_reads_as_the_next_questions():
    # 28 px between question 1's D bubble and the printed "11": a badge fits, but
    # against "11" (it would read as question 11's), and left of the row it would
    # cover "1". The column after it has room, but columns show badges together.
    geometry, _meta = _two_columns(second_x=303)
    questions = geometry["questions"]
    assert len(questions) == 20 and all(body["badge"] is None and body["d"] == 0 for body in questions.values())

    # Room after each row: every question has its badge right of its D bubble, no
    # nearer the next number than its own bubbles.
    geometry, _meta = _two_columns(second_x=340)
    for column, body in geometry["questions"].items():
        assert body["badge"] is not None, column
        cx, d = body["badge"][0], body["d"]
        row_end = max(rect[0] + rect[2] for rect in body["bubbles"].values())
        gap = cx - d / 2 - row_end
        assert gap > 0, column
        if column in {f"Q{n}" for n in range(1, 11)}:
            assert (340 - 34) - (cx + d / 2) >= gap, column


def test_hidden_badges_are_not_drawn():
    geometry, _meta = _two_columns(second_x=303)
    renderer = cs.Renderer(geometry, 1600)
    image = np.full((renderer.height, renderer.width, 3), 255, np.uint8)
    renderer.draw_marks(image, {"marks": [{"c": "Q1", "v": "correct", "marked": ["A"], "key": ["A"], "label": "+4"},
                                          {"c": "Q2", "v": "wrong", "marked": ["B"], "key": ["C"], "label": "−1"}]})
    green = np.linalg.norm(image.astype(np.int32) - _bgr("correct"), axis=2) < 60
    red = np.linalg.norm(image.astype(np.int32) - _bgr("wrong"), axis=2) < 60
    # The boxes are drawn; nothing between the rows' D bubbles and the next column.
    assert green.sum() > 100 and red.sum() > 100
    x0, _y = renderer.to_output(60 + 3 * 48 + 37 + 2, 0)
    x1, _y = renderer.to_output(303 - 34, 0)
    assert not green[:, int(x0):int(x1)].any() and not red[:, int(x0):int(x1)].any()


def test_label_room_covers_every_label_a_question_can_get():
    config = {"marks": {"correct": 4, "wrong": -1},
              "sections": [{"name": "M", "questions": ["Q1"], "marks": {"correct": 3, "wrong": -1, "multi": -2}, "partial": "jee_advanced"}]}
    labels = {cs.format_marks(value) for value in cs._question_marks(config, "Q1")}
    assert {"+3", "−1", "0", "−2", "+2.99", "−0.99"} <= labels  # partial credit has two decimals ("+0.75")
    assert {cs.format_marks(value) for value in cs._question_marks(config, "Q2")} == {"+4", "−1", "0"}


# ---------------------------------------------------------------------------
# The folder: staging, swap, stop
# ---------------------------------------------------------------------------


def test_a_stopped_batch_leaves_the_previous_folder(graded, tmp_path):
    output, _outcome, result = graded
    target = tmp_path / "files"
    target.mkdir()
    final = target / "Unit Test 7 Checked sheets"
    final.mkdir()
    (final / "old.jpg").write_bytes(b"old")

    class Stop(Exception):
        pass

    def stop(done, total):
        raise Stop()

    with pytest.raises(Stop):
        cs.write_checked_sheets(output, result, _sheets(output), target, "Unit Test 7", workers=1, progress=stop)
    assert sorted(path.name for path in target.iterdir()) == ["Unit Test 7 Checked sheets"]
    assert [path.name for path in final.iterdir()] == ["old.jpg"]
    # Completed: the new images replace the old folder as a whole.
    written = cs.write_checked_sheets(output, result, _sheets(output), target, "Unit Test 7", workers=1)
    assert written["count"] == 2 and sorted(path.name for path in final.iterdir()) == ["410007.jpg", "410019.jpg"]
    assert sorted(path.name for path in target.iterdir()) == ["Unit Test 7 Checked sheets"]


def test_remove_temp_files_cleans_a_killed_grading(graded, tmp_path):
    output, _outcome, _result = graded
    target = tmp_path / "files"
    target.mkdir()
    staging = target / "Unit Test 7 Checked sheets.tmp-4242"
    staging.mkdir()
    (staging / "a.jpg").write_bytes(b"x")
    previous = target / "Unit Test 7 Checked sheets.old-4242"  # moved aside, the new folder not yet in place
    previous.mkdir()
    (previous / "b.jpg").write_bytes(b"y")
    other = target / "Unit Test 7 Checked sheets.tmp-999"  # another grading's: untouched
    other.mkdir()
    removed = remove_temp_files(output, target, 4242, wait=1.0)
    assert staging in removed and not staging.exists()
    assert (target / "Unit Test 7 Checked sheets" / "b.jpg").is_file()  # the previous images are back
    assert other.exists()
    # Stale staging folders of a grading killed long ago go at the next grading.
    old = time.time() - 7200
    os.utime(other, (old, old))
    cs.remove_stale(target, "Unit Test 7", 3600)
    assert not other.exists()


def test_long_folder_paths_and_unreadable_scans(graded, tmp_path):
    output, _outcome, result = graded
    sheets = [dict(sheet) for sheet in _sheets(output)]
    # A deep folder (files past 260 characters) is written with extended-length paths ...
    deep = tmp_path / ("d" * max(1, 200 - len(str(tmp_path)) - 1))
    deep.mkdir(parents=True)
    written = cs.write_checked_sheets(output, result, sheets, deep, "Unit Test 7", workers=1)
    assert written["count"] == 2 and Path(written["dir"]).is_dir() and len(written["dir"]) > 220
    # ... one whose own path is too long for Windows is refused with a reason.
    if os.name == "nt":
        deeper = Path("\\\\?\\" + str(deep)) / ("f" * 60)
        deeper.mkdir()
        with pytest.raises(cs.CheckedSheetError, match="too long"):
            cs.write_checked_sheets(output, result, sheets, Path(str(deep / ("f" * 60))), "Unit Test 7", workers=1)
    broken = [dict(sheet, path=str(tmp_path / "missing.jpg")) if sheet["values"].get("Roll") == "410019" else sheet for sheet in sheets]
    written = cs.write_checked_sheets(output, result, broken, tmp_path, "Broken", workers=1)
    assert written["count"] == 1 and len(written["skipped"]) == 1
    assert "1 sheet has no checked image" in written["warnings"][0] and "cannot be read" in written["warnings"][0]
    unaligned = [dict(sheet, M=None) for sheet in sheets]
    with pytest.raises(cs.CheckedSheetError):
        cs.write_checked_sheets(output, result, unaligned, tmp_path, "Unaligned", workers=1)
    assert not (tmp_path / "Unaligned Checked sheets").exists()


# ---------------------------------------------------------------------------
# Speed and the worker processes
# ---------------------------------------------------------------------------


def test_worker_processes_draw_the_same_images_fast(graded, tmp_path, monkeypatch):
    output, _outcome, result = graded
    sheets = _sheets(output)
    prepared = cs.prepare(output, result, sheets)
    specs = [dict(prepared["specs"][index % 2], index=index, name=f"{index:03d}.jpg") for index in range(12)]
    threads = tmp_path / "threads"
    threads.mkdir()
    started = time.perf_counter()
    assert cs.render_batch(prepared["geometry"], prepared["width"], specs, threads, workers=2) == {}
    per_sheet = (time.perf_counter() - started) / len(specs)
    assert per_sheet < 1.0, per_sheet  # about 0.05 s on a desktop; generous for CI
    monkeypatch.setattr(cs, "MIN_SHEETS_FOR_PROCESSES", 1)
    processes = tmp_path / "processes"
    processes.mkdir()
    assert cs.plan_processes(3, len(specs)) == 2
    assert cs.render_batch(prepared["geometry"], prepared["width"], specs, processes, workers=3) == {}
    for index in range(12):
        name = f"{index:03d}.jpg"
        assert (threads / name).read_bytes() == (processes / name).read_bytes(), name


def _grade_in_daemon(output: str, queue) -> None:
    """The agent's grading child (daemonic, spawned) with checked sheets on two worker processes."""
    import agent.eval_worker as worker
    from agent.eval_worker import evaluation_worker

    worker.checked_sheet_workers = lambda: 3
    evaluation_worker(output, None, [], False, False, queue, checked_sheets=True)


def test_the_daemonic_grading_child_starts_its_worker_processes(tmp_path):
    output = _make_run(tmp_path, [STUDENT_1, STUDENT_2], copies=13)  # 26 sheets: enough for worker processes
    save_config(output, CONFIG)
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    process = context.Process(target=_grade_in_daemon, args=(str(output), queue), daemon=True)
    process.start()
    messages = []
    deadline = time.time() + 240
    while time.time() < deadline:
        kind, *rest = queue.get(timeout=240)
        messages.append((kind, rest))
        if kind in ("done", "error"):
            break
    process.join(30)
    kind, rest = messages[-1]
    assert kind == "done", rest
    outcome = rest[0]
    assert not outcome["warnings"], outcome["warnings"]
    names = sorted(path.name for path in Path(outcome["paths"]["checked"]).iterdir())
    assert len(names) == 26 and names[:3] == ["410007 (10).jpg", "410007 (11).jpg", "410007 (12).jpg"]
    progress = [rest[0] for kind, rest in messages if kind == "progress"]
    assert "Drawing checked sheets" in progress and progress.count("Drawing checked sheets: 26 of 26") == 1


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _wait_job(client, job, timeout=180.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = client.get(f"/api/jobs/{job['id']}").json()
        if current["state"] not in ("queued", "running"):
            return current
        time.sleep(0.2)
    raise AssertionError(f"job did not finish: {job}")


def test_api_grades_with_checked_sheets_and_draws_one_on_demand(client, graded, tmp_path, monkeypatch):
    source, _outcome, _result = graded
    folder = tmp_path / "Unit Test 7"
    shutil.copytree(source, folder, ignore=shutil.ignore_patterns("Unit Test 7 Checked sheets"))
    opened = []
    monkeypatch.setattr(os, "startfile", lambda path, *args: opened.append(Path(path)), raising=False)
    monkeypatch.setenv("CRATOR_EVAL_INPROCESS", "1")
    assert client.post("/api/runs/open", json={"dir": str(folder)}, headers=ORIGIN).status_code == 200

    bad = client.post("/api/eval/run", json={"dir": str(folder), "config": CONFIG, "checkedSheets": True, "checkedSheetsWidth": 99}, headers=ORIGIN)
    assert bad.status_code == 400 and "width" in bad.json()["detail"]

    job = client.post("/api/eval/run", json={"dir": str(folder), "config": CONFIG, "formats": ["csv"], "report": False,
                                             "checkedSheets": True}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    checked = Path(done["result"]["paths"]["checked"])
    assert checked == folder.resolve() / "Unit Test 7 Checked sheets" and len(list(checked.iterdir())) == 2
    response = client.post("/api/eval/open", json={"dir": str(folder), "which": "checked"}, headers=ORIGIN)
    assert response.status_code == 200 and opened == [checked]

    students = client.get("/api/eval/students", params={"dir": str(folder)}).json()["students"]
    index = next(student["index"] for student in students if student["values"]["Roll"] == "410007")
    image = client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": index})
    assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    assert image.headers["content-disposition"].startswith('inline; filename="410007.jpg"')
    drawn = cv2.imdecode(np.frombuffer(image.content, np.uint8), cv2.IMREAD_COLOR)
    batch = _image(checked / "410007.jpg")
    assert drawn.shape == batch.shape  # the same image as the batch wrote
    assert float(np.abs(drawn.astype(np.int16) - batch.astype(np.int16)).mean()) < 1.0
    etag = image.headers["etag"]
    again = client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": index}, headers={"If-None-Match": etag})
    assert again.status_code == 304
    download = client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": index, "download": 1})
    assert download.headers["content-disposition"].startswith('attachment; filename="410007.jpg"')
    assert client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": 999}).status_code == 404
    assert client.get("/api/eval/checked-sheet", params={"dir": str(tmp_path), "index": 0}).status_code == 403

    # The folder can be opened only while it is the recorded one.
    record_path = folder / ".crator" / "evaluation_summary.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["paths"]["checked"] = str(folder / ".crator")
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "checked"}, headers=ORIGIN).status_code == 400

    # The Student details preview: the real header strip, as on that student's sheet.
    preview_url = "/api/eval/checked-header-preview"
    strip = client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Roll"])})
    assert strip.status_code == 200 and strip.headers["content-type"] == "image/png"
    assert strip.headers["x-preview-example"] == "0" and strip.headers["x-preview-file"] == "S001.jpg" and strip.headers["x-preview-title"] == "Roll"
    assert "X-Preview-Title" in strip.headers["access-control-expose-headers"]
    header = cv2.imdecode(np.frombuffer(strip.content, np.uint8), cv2.IMREAD_COLOR)
    first = next(student["index"] for student in students if student["file"] == "S001.jpg")
    sheet = cv2.imdecode(np.frombuffer(client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": first}).content, np.uint8),
                         cv2.IMREAD_COLOR)
    assert header.shape[1] == sheet.shape[1] and 100 <= header.shape[0] <= 165
    top = sheet[:header.shape[0]].astype(np.int16)
    assert float(np.abs(top - header.astype(np.int16)).mean()) < 2.0  # the sheet is a JPG: only its compression differs
    assert int(np.abs(sheet[header.shape[0] + 2:header.shape[0] + 12].astype(np.int16) - 255).max()) > 0  # the scan starts below it
    again = client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Roll"])}, headers={"If-None-Match": strip.headers["etag"]})
    assert again.status_code == 304
    # A new look (an app update) draws both again instead of the browser keeping the old image.
    monkeypatch.setattr(cs, "DRAWING_VERSION", cs.DRAWING_VERSION + 1)
    assert client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": index}, headers={"If-None-Match": etag}).status_code == 200
    assert client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Roll"])}, headers={"If-None-Match": strip.headers["etag"]}).status_code == 200
    swapped = client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Q1", "Roll"])})
    reordered = client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Roll", "Q1"])})
    assert swapped.status_code == reordered.status_code == 200 and swapped.headers["etag"] != reordered.headers["etag"]
    assert not np.array_equal(cv2.imdecode(np.frombuffer(swapped.content, np.uint8), cv2.IMREAD_COLOR),
                              cv2.imdecode(np.frombuffer(reordered.content, np.uint8), cv2.IMREAD_COLOR))
    assert client.get(preview_url, params={"dir": str(tmp_path), "columns": "[]"}).status_code == 403  # not a known run
    assert client.get(preview_url, params={"dir": "", "columns": "[]"}).status_code == 400
    assert client.get(preview_url, params={"dir": str(folder), "columns": "Roll,Name"}).status_code == 400  # not a JSON list
    assert client.get(preview_url, params={"dir": str(folder), "columns": "[]", "width": 99}).status_code == 400
    assert client.get(preview_url, params={"dir": str(folder), "columns": "[]", "width": "abc"}).status_code == 400
    assert client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["x"] * 51)}).status_code == 400
    # Not graded (the result file gone): the same student's details with example scores.
    result_path = folder / ".crator" / "evaluation_result.json"
    kept = result_path.read_bytes()
    result_path.unlink()
    example = client.get(preview_url, params={"dir": str(folder), "columns": json.dumps(["Roll"])})
    assert example.status_code == 200 and example.headers["x-preview-example"] == "1" and example.headers["etag"] != strip.headers["etag"]
    assert cv2.imdecode(np.frombuffer(example.content, np.uint8), cv2.IMREAD_COLOR).shape[1] == header.shape[1]
    result_path.write_bytes(kept)

    # A sheet that was not aligned has no checked sheet (a clear reason, not a broken image).
    sheets_path = folder / ".crator" / "sheets.jsonl"
    rows = [json.loads(line) for line in sheets_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        row["M"] = None
    sheets_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    refused = client.get("/api/eval/checked-sheet", params={"dir": str(folder), "index": index})
    assert refused.status_code == 422 and "not aligned" in refused.json()["detail"]
@pytest.mark.parametrize("packager", ["nuitka", "pyinstaller"])
def test_packaged_checked_sheets_find_shipped_ui_font(tmp_path, monkeypatch, packager):
    from src import runtime_paths
    from src.scoring import checked_sheets as cs

    monkeypatch.setattr(runtime_paths.sys, "frozen", packager == "pyinstaller", raising=False)
    if packager == "nuitka":
        monkeypatch.setattr(runtime_paths, "__compiled__", None, raising=False)
    monkeypatch.setattr(cs, "resource_root", lambda: tmp_path)
    font = tmp_path / "ui/assets/geist-latin-wght-normal-TEST.woff2"
    font.parent.mkdir(parents=True)
    font.write_bytes(b"TEST font discovery")
    assert cs._ui_font_files() == [font]
