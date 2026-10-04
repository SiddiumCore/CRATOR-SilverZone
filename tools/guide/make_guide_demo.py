"""Synthetic demo data for the in-app Guide screenshots (made-up students; no real data).

    python tools/guide/make_guide_demo.py [--out <folder>] [--font <handwriting font.ttf> ...]

Run it with the CRATOR development Python (the conda "omr" environment). It
takes about a minute and creates in --out (default: <work>/demo-pristine, see
paths.py):

  userdata/        CRATOR_USER_DATA for the screenshot agent (2 user templates + run registry)
  scans/<batch>/   rendered, filled and "scanned" answer sheets
  results/<batch>/ real CRATOR runs of those scans (batch 1 graded)

Batch 1  "Final Exam 2026 - Class 10": designer preset "Standard exam - 100 questions" (roll grid,
         letter-grid name, set A-D, Code 128 barcode from the roll number), 64 students, with a few
         multiple marks, light marks, a blank set, a smudged barcode, a duplicate roll number and one
         sheet whose corner marker is covered. Graded with 4 sections (+4 / -1).
Batch 2  "Class Test - Section B": preset "Quick test - 50 questions" with the name / class / date
         boxes read by the offline handwriting reader, 40 students (handwriting NOT read yet).

Everything is seeded (random.Random(2026)), so a run with the same fonts gives the same data.
Names come from the short lists below. Nothing is written into the repository; the output
folder is replaced only when it was made by this script (it holds a .crator-guide-demo file).
Handwriting is drawn with handwriting-style TrueType fonts: by default the Windows fonts
Segoe Print, Ink Free and Segoe Script; elsewhere pass --font (or CRATOR_GUIDE_HAND_FONTS,
paths separated by os.pathsep).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

from paths import DEMO_MARKER, PRISTINE, REPO

ROOT = REPO


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Synthetic demo data for the Guide screenshots.")
    parser.add_argument("--out", type=Path, default=PRISTINE, help=f"output folder (default {PRISTINE})")
    parser.add_argument("--font", type=Path, action="append", default=[], help="handwriting-style TrueType font (repeatable)")
    # Spawned helper processes import this module too: they must not read the parent's arguments.
    return parser.parse_args() if __name__ == "__main__" else parser.parse_args([])


ARGS = _arguments()
DEMO = ARGS.out.expanduser().resolve()
USERDATA = DEMO / "userdata"
os.environ["CRATOR_USER_DATA"] = str(USERDATA)
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

DPI = 150.0
PX = DPI / 25.4
FIRST = ["AARAV", "ISHA", "KABIR", "MEERA", "ROHAN", "SANYA", "VIVAAN", "ZOYA", "ARJUN", "DIYA", "NEEL", "TARA",
         "YASH", "PRIYA", "ADITI", "KUNAL", "RIYA", "OMAR", "LEELA", "DEV", "ANIKA", "RAHUL", "NAINA", "SAMEER"]
LAST = ["SHARMA", "IYER", "KHAN", "PATEL", "GUPTA", "REDDY", "SINGH", "DAS", "NAIR", "JOSHI", "MEHTA", "RAO"]
_WINDOWS_FONTS = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
HAND_FONTS = [_WINDOWS_FONTS / "segoepr.ttf", _WINDOWS_FONTS / "Inkfree.ttf", _WINDOWS_FONTS / "segoesc.ttf"]
HAND_FONTS += [Path(item) for item in os.environ.get("CRATOR_GUIDE_HAND_FONTS", "").split(os.pathsep) if item.strip()]
HAND_FONTS += list(ARGS.font)


def save_template(design, name, description):
    """Exactly what POST /api/design/save does."""
    from src.design.compile import compile_design, write_marker
    from src.design.model import lint
    from src.design.render import render_reference
    from src.generic.library import TemplateLibrary

    errors = [item for item in lint(design) if item["level"] == "error"]
    assert not errors, errors
    library = TemplateLibrary(ROOT / "templates" / "library", USERDATA / "templates")
    document = compile_design(dict(design, name=name), name=name, description=description)
    with tempfile.TemporaryDirectory(prefix="crator_demo_") as temp_name:
        temp = Path(temp_name)
        assets = {"omr_marker.jpg": write_marker(temp / "omr_marker.jpg")}
        reference = render_reference(document, asset_dir=USERDATA / "design_assets")
        cv2.imwrite(str(temp / "reference.jpg"), reference, [cv2.IMWRITE_JPEG_QUALITY, 88])
        assets["reference.jpg"] = temp / "reference.jpg"
        summary = library.save(document, None, assets=assets)
    return summary["id"], library.template_path(summary["id"])


def fill(gray, cx, cy, d, ink=34, ratio=0.42):
    u, v = cx * PX - 0.5, cy * PX - 0.5
    cv2.circle(gray, (int(round(u * 16)), int(round(v * 16))), int(round(ratio * d * PX * 16)), ink, -1, cv2.LINE_AA, 4)


def scan(gray, rng, angle, shift, blur=0.7, noise=3.5, background=150):
    h, w = gray.shape
    pad_y, pad_x = int(h * 0.03), int(w * 0.035)
    canvas = np.full((h + 2 * pad_y, w + 2 * pad_x), background, np.uint8)
    canvas[pad_y: pad_y + h, pad_x: pad_x + w] = gray
    matrix = cv2.getRotationMatrix2D((canvas.shape[1] / 2.0, canvas.shape[0] / 2.0), angle, 0.99)
    matrix[:, 2] += shift
    out = cv2.warpAffine(canvas, matrix, (canvas.shape[1], canvas.shape[0]), flags=cv2.INTER_LINEAR, borderValue=background)
    out = cv2.GaussianBlur(out, (0, 0), blur)
    return np.clip(out.astype(np.float32) + rng.normal(0, noise, out.shape), 0, 255).astype(np.uint8)


def handwrite(gray, rect_mm, text, rng, size_mm=5.2, messy=False):
    """Pen-like text inside a zone rectangle (mm, page coordinates)."""
    x, y, w, h = [value * PX for value in rect_mm]
    font_path = rng.choice([path for path in HAND_FONTS if path.is_file()])
    font = ImageFont.truetype(str(font_path), int(size_mm * PX * (0.8 if messy else 1.0)))
    layer = Image.new("L", (int(w), int(h)), 0)
    draw = ImageDraw.Draw(layer)
    draw.text((int(0.04 * w) + rng.randint(0, 8), int(0.5 * h)), text, fill=255, font=font, anchor="lm")
    stamp = np.array(layer.rotate(rng.uniform(-2.5, 2.5) + (6 if messy else 0), resample=Image.BICUBIC))
    region = gray[int(y): int(y) + stamp.shape[0], int(x): int(x) + stamp.shape[1]]
    stamp = stamp[: region.shape[0], : region.shape[1]]
    ink = rng.choice([40, 55, 70])
    region[:] = np.where(stamp > 90, np.minimum(region, ink + (255 - stamp) // 5), region)


def student_marks(rng, bmap, key_by_q, ability, light_q=None, multi_q=None):
    marks, light = [], []
    for column, info in bmap.items():
        if info["joined"] or column not in key_by_q:
            continue
        options = sorted(info["values"])
        if column == multi_q:
            for value in rng.sample(options, 2):
                marks.append(info["values"][value])
            continue
        if rng.random() < 0.06:
            continue
        p_correct = 1 / (1 + np.exp(-(ability + key_by_q[column][1])))
        choice = key_by_q[column][0] if rng.random() < p_correct else rng.choice([o for o in options if o != key_by_q[column][0]])
        (light if column == light_q else marks).append(info["values"][choice])
    return marks, light


def joined_marks(bmap, column, text):
    info = bmap[column]
    out = []
    for index, ch in enumerate(text):
        if index < len(info["positions"]) and ch != " " and ch in info["positions"][index]:
            out.append(info["positions"][index][ch])
    return out


def batch_exam(rng):
    from src.design.layout import bubble_map
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes

    design = PRESETS["designer-standard-exam-100"][0]()
    template_id, template_path = save_template(design, "Final Exam 2026", "100 questions, sets A-D, roll number barcode.")
    bmap = bubble_map(design)
    keys = {s: {f"q{i}": (rng.choice("ABCD"), rng.uniform(-1.4, 1.6)) for i in range(1, 101)} for s in "ABCD"}
    # question columns of the preset are Q1..Q100
    keys = {s: {k.upper(): v for k, v in key.items()} for s, key in keys.items()}
    rows, used = [], set()
    for n in range(64):
        while True:
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if len(name) <= 20 and name not in used:
                used.add(name)
                break
        rows.append({"Roll": f"2610{1000 + n * 7:04d}", "Name": name, "Set": "ABCD"[n % 4]})
    rows[23]["Roll"] = rows[11]["Roll"]  # duplicate roll number
    pdf = render_pdf_bytes(design, rows=rows)
    pages = rasterize(pdf, dpi=DPI, grayscale=True)
    out = DEMO / "scans" / "Final Exam 2026 - Class 10"
    out.mkdir(parents=True, exist_ok=True)
    answer_keys = {}
    for n, (page, row) in enumerate(zip(pages, rows)):
        page = page.copy()
        set_name = row["Set"]
        key_by_q = keys[set_name]
        answer_keys[set_name] = {q: v[0] for q, v in key_by_q.items()}
        marks, light = student_marks(rng, bmap, key_by_q, rng.gauss(0.3, 1.0),
                                     light_q=f"Q{rng.randint(1, 100)}" if n % 13 == 5 else None,
                                     multi_q=f"Q{rng.randint(1, 100)}" if n % 9 == 4 else None)
        marks += joined_marks(bmap, "Roll", row["Roll"]) + joined_marks(bmap, "Name", row["Name"])
        if n != 30:  # sheet 31 leaves the set blank
            marks.append(bmap["Set"]["values"][set_name])
        for cx, cy, d in marks:
            fill(page, cx, cy, d)
        for cx, cy, d in light:
            fill(page, cx, cy, d, ink=210, ratio=0.36)  # a half-hearted mark: near the engine's threshold
        if n == 41:  # smudged barcode
            cv2.rectangle(page, (int(146 * PX), int(10.5 * PX)), (int(187 * PX), int(25.5 * PX)), 250, -1)
        if n == 57:  # a sticker over the bottom-right corner marker
            cv2.rectangle(page, (page.shape[1] - int(24 * PX), page.shape[0] - int(24 * PX)), (page.shape[1], page.shape[0]), 235, -1)
        image = scan(page, np.random.default_rng(n), angle=rng.uniform(-1.2, 1.2), shift=(rng.uniform(-12, 12), rng.uniform(-9, 9)))
        cv2.imwrite(str(out / f"EXAM_{n + 1:03d}.jpg"), image, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    return template_id, template_path, out, answer_keys


def batch_class_test(rng):
    from src.design.layout import bubble_map, layout_design
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes

    design = PRESETS["designer-quick-test-50"][0]()
    for element in design["elements"]:
        if element["type"] == "handwriting":
            element["engine"] = "local"
            element["charset"] = "name" if element["name"] == "Name" else "text"
    template_id, template_path = save_template(design, "Class Test - 50 questions", "Roll number grid, 50 questions, name / class / date read from handwriting.")
    bmap = bubble_map(design)
    zones = {zone["name"]: zone["rect"] for item in layout_design(design)["elements"] for zone in item.zones}
    key_by_q = {f"Q{i}": (rng.choice("ABCD"), rng.uniform(-1.0, 1.8)) for i in range(1, 51)}
    pages = rasterize(render_pdf_bytes(design), dpi=DPI, grayscale=True)
    base = pages[0]
    out = DEMO / "scans" / "Class Test - Section B"
    out.mkdir(parents=True, exist_ok=True)
    used = set()
    for n in range(40):
        page = base.copy()
        while True:
            first, last = rng.choice(FIRST).title(), rng.choice(LAST).title()
            if (first, last) not in used:
                used.add((first, last))
                break
        marks, light = student_marks(rng, bmap, key_by_q, rng.gauss(0.4, 1.0), multi_q="Q7" if n == 6 else None)
        marks += joined_marks(bmap, "Roll", f"{4100 + n * 3:06d}")
        for cx, cy, d in marks:
            fill(page, cx, cy, d)
        handwrite(page, zones["Name"], f"{first} {last}", rng, messy=n in (9, 27))
        handwrite(page, zones["Class"], "10 B", rng, size_mm=4.6)
        handwrite(page, zones["Test_Date"], "12/09/2026", rng, size_mm=4.4)
        image = scan(page, np.random.default_rng(100 + n), angle=rng.uniform(-1.0, 1.0), shift=(rng.uniform(-10, 10), rng.uniform(-8, 8)))
        cv2.imwrite(str(out / f"CT_{n + 1:03d}.jpg"), image, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    return template_id, template_path, out


def process(template_path, input_dir, name):
    from src.generic.runner import GenericRun

    output = DEMO / "results" / name
    if output.exists():
        shutil.rmtree(output)
    summary = GenericRun(input_dir, output, template_path, num_threads=4, allow_processes=False,
                         resource_config=ROOT / "templates" / "config.json", progress=lambda *_: None).run()
    from agent.registry import RunRegistry

    RunRegistry(USERDATA / "recent_runs.json").add(output)
    from src.generic.export import build_outputs

    build_outputs(output, formats=["csv", "xlsx"])
    return output, summary


def grade(output, answer_keys):
    from src.generic.runstore import load_template_meta
    from src.scoring.config import default_config
    from src.scoring.pipeline import run_evaluation, save_config

    _document, meta = load_template_meta(output)
    config = default_config(meta, name="Final Exam 2026")
    config["setColumn"] = "Set"
    config["sets"] = {name: {"answers": dict(sorted(key.items(), key=lambda kv: int(kv[0][1:]))), "map": {}} for name, key in answer_keys.items()}
    config["sections"] = [
        {"name": "Physics", "questions": [f"Q{i}" for i in range(1, 26)]},
        {"name": "Chemistry", "questions": [f"Q{i}" for i in range(26, 51)]},
        {"name": "Mathematics", "questions": [f"Q{i}" for i in range(51, 76)]},
        {"name": "Biology", "questions": [f"Q{i}" for i in range(76, 101)]},
    ]
    config["marks"] = dict(config.get("marks") or {}, correct=4, wrong=-1, blank=0)
    warnings = []
    saved = save_config(output, config, warnings)
    result = run_evaluation(output, config=saved, formats=["xlsx", "csv"], report=True, student_reports=False)
    record = {"summary": result["summary"], "paths": result["paths"], "warnings": result["warnings"],
              "evaluatedAt": __import__("datetime").datetime.now().isoformat(timespec="seconds")}
    (output / ".crator" / "evaluation_summary.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    return warnings + result["warnings"]


def prepare_output() -> None:
    """Start from an empty folder; only a folder this script made earlier is ever replaced."""
    if DEMO.exists() and any(DEMO.iterdir()):
        if not (DEMO / DEMO_MARKER).is_file():
            sys.exit(f"{DEMO} is not empty and was not made by this script: choose another --out.")
        shutil.rmtree(DEMO)
    (USERDATA / "design_assets").mkdir(parents=True)
    (DEMO / DEMO_MARKER).write_text("Synthetic CRATOR Guide demo data (tools/guide/make_guide_demo.py).\n", encoding="utf-8")


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    if not any(path.is_file() for path in HAND_FONTS):
        sys.exit("No handwriting-style font found: pass --font <file.ttf> (or set CRATOR_GUIDE_HAND_FONTS).")
    prepare_output()
    rng = random.Random(2026)
    exam_id, exam_path, exam_scans, keys = batch_exam(rng)
    test_id, test_path, test_scans = batch_class_test(rng)
    exam_out, exam_summary = process(exam_path, exam_scans, "Final Exam 2026 - Class 10")
    test_out, test_summary = process(test_path, test_scans, "Class Test - Section B")
    notes = grade(exam_out, keys)
    print(json.dumps({"templates": [exam_id, test_id], "exam": exam_summary["counts"], "test": test_summary["counts"],
                      "grading_notes": notes[:5], "demo": str(DEMO)}, indent=1))
