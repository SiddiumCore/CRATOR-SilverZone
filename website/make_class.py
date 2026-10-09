"""The hero student's class, read and graded by the real CRATOR engine, for the Home page's student analysis.

    python website/make_class.py        (after website/make_hero_sheet.py)

32 made-up students (roll numbers 24115301 to 24115332, no names) fill the hero's own sheet design.
The hero student (24115307) is the very sheet the hero shows, unchanged. CRATOR reads every sheet,
the teacher's decision on the hero's two marks on Q23 (B erased, C kept) is recorded exactly as the Review screen
records it, and the batch is graded with CRATOR's evaluation pipeline (four sections, CBSE-style
grade bands, student report cards and checked sheets).

Writes website/src/class.json (the ranked class and the top eight students' answer details, taken
from CRATOR's evaluation record) and, for those eight, their checked sheet and report card page as
WebP images in website/assets/class/. Work files stay in website/.test-runtime/class/.
"""
import copy
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "website"))

import make_hero_sheet as hero  # noqa: E402

WORK = ROOT / "website/.test-runtime/class"
SCANS = WORK / "scans"
RUN = WORK / "Unit test - Class 10 B"
USERDATA = WORK / "userdata"
OUT_JSON = ROOT / "website/src/class.json"
OUT_IMAGES = ROOT / "website/assets/class"
SHOWN = 8
SECTIONS = [("Algebra", 1), ("Geometry", 11), ("Trigonometry", 21), ("Statistics", 31)]
BANDS = [(91, "A1"), (81, "A2"), (71, "B1"), (61, "B2"), (51, "C1"), (41, "C2"), (33, "D"), (0, "E")]
# Scores for everyone but the hero (37/40, third). Ties are allowed: CRATOR ranks them equally.
SCORES = [39, 38, 36, 35, 35, 34, 33, 33, 32, 31, 31, 30, 29, 29, 28, 27, 27, 26, 25, 24, 24, 23, 22, 21, 20, 19,
          18, 17, 16, 14, 12]
# How hard each question is (higher: more students get it wrong). Statistics is the hard section.
DIFFICULTY = [1.0] * 10 + [1.25] * 10 + [1.15] * 10 + [1.45] * 10


def sheet_number(roll):
    return str(40817229 + int(roll[-2:]))


def fill(rng, font, roll, score):
    """A full page for one student: roll boxes and bubbles, set B, and `score` correct answers."""
    document = hero.design()
    for element in document["elements"]:
        if element["type"] == "barcode":
            element["source"] = {"type": "static", "value": sheet_number(roll)}
    page = hero.render_page_png(document, width=hero.RENDER_W, preview=True, placeholders=False)
    image = Image.fromarray(page[:, :, ::-1].copy())
    misses = 40 - score
    weights = np.array(DIFFICULTY) * np.array([rng.uniform(0.45, 1.55) for _ in range(40)])
    order = sorted(range(40), key=lambda i: -weights[i])
    missed = set(order[:misses]) if misses else set()
    blanks = set(rng.sample(sorted(missed), min(len(missed), rng.choice([0, 0, 1, 1, 2]) if misses > 6 else 0)))
    for item in hero.layout_design(document)["elements"]:
        element = item.element
        if element["type"] == "id":
            boxes = [s for s in item.shapes if s["t"] == "rect" and s.get("fill") == "#FFFFFF"
                     and abs(s["h"] - hero.WRITE_H) < 1e-6]
            for index, shape in enumerate(boxes):
                hero.handwrite(image, roll[index], (hero.px(shape["x"]), hero.px(shape["y"]), hero.px(shape["w"]),
                                                    hero.px(shape["h"])), rng, font)
            for index, column in enumerate(item.fields[0]["positions"]):
                cx, cy, d = column[roll[index]]
                hero.pen_mark(image, hero.px(cx), hero.px(cy), hero.px(d), rng)
        if element["type"] == "choice":
            for value, cx, cy, d in hero.bubble_centres(item.fields[0]):
                if value == hero.SET:
                    hero.pen_mark(image, hero.px(cx), hero.px(cy), hero.px(d), rng)
        if element["type"] == "mcq":
            for field in item.fields:
                for row in range(field["rows"]):
                    number = field["labels"]["start"] + row
                    if number - 1 in blanks:
                        continue
                    right = hero.KEY[number - 1]
                    chosen = rng.choice([o for o in "ABCD" if o != right]) if number - 1 in missed else right
                    option = field["values"].index(chosen)
                    hero.pen_mark(image, hero.px(field["cx0"] + option * field["colPitch"]),
                                  hero.px(field["cy0"] + row * field["rowPitch"]), hero.px(field["d"]), rng)
    return image


def make_template():
    """The hero design saved as a CRATOR template, exactly as the designer's Save does."""
    from src.design.compile import compile_design, write_marker
    from src.design.render import render_reference
    from src.generic.library import TemplateLibrary
    import cv2

    library = TemplateLibrary(ROOT / "templates/library", USERDATA / "templates")
    document = compile_design(dict(hero.design(), name="Unit test - Mathematics"), name="Unit test - Mathematics",
                              description="40 questions, roll number, set and sheet barcode.")
    with tempfile.TemporaryDirectory(prefix="crator_class_") as temp_name:
        temp = Path(temp_name)
        assets = {"omr_marker.jpg": write_marker(temp / "omr_marker.jpg")}
        cv2.imwrite(str(temp / "reference.jpg"), render_reference(document, asset_dir=USERDATA / "design_assets"),
                    [cv2.IMWRITE_JPEG_QUALITY, 88])
        assets["reference.jpg"] = temp / "reference.jpg"
        summary = library.save(document, None, assets=assets)
    return library.template_path(summary["id"])


def grade():
    from src.generic.runstore import load_template_meta
    from src.scoring.config import default_config
    from src.scoring.pipeline import run_evaluation, save_config

    _document, meta = load_template_meta(RUN)
    config = default_config(meta, name="Class 10 B")
    config["setColumn"] = "Set"
    config["sets"] = {"B": {"answers": {f"Q{i + 1}": hero.KEY[i] for i in range(40)}, "map": {}}}
    config["sections"] = [{"name": name, "questions": [f"Q{i}" for i in range(first, first + 10)]}
                          for name, first in SECTIONS]
    config["marks"] = dict(config.get("marks") or {}, correct=1, wrong=0, blank=0)
    config["grading"] = {"bands": [{"min": minimum, "grade": grade} for minimum, grade in BANDS]}
    saved = save_config(RUN, config, [])
    return run_evaluation(RUN, config=saved, formats=["xlsx"], report=True, student_reports=True,
                          checked_sheets=True, checked_workers=2)


def export():
    """The ranked class and the top students' details, exactly as CRATOR's evaluation record holds them."""
    import pypdfium2 as pdfium

    record = json.loads((RUN / ".crator/evaluation_result.json").read_text(encoding="utf-8"))
    ranked = sorted(record["students"], key=lambda s: (s["rank"] is None, s["rank"] or 0, s["index"]))
    stats = record["summary"]["stats"]
    if OUT_IMAGES.exists():
        shutil.rmtree(OUT_IMAGES)
    OUT_IMAGES.mkdir(parents=True)
    reports = pdfium.PdfDocument(str(RUN / f"{RUN.name}_Student_Reports.pdf"))
    pages = {}
    for number in range(len(reports)):
        text = reports[number].get_textpage().get_text_range()
        for student in ranked[:SHOWN]:
            if student["values"]["Roll"] in text:
                pages[student["values"]["Roll"]] = number

    def webp(image, name, width=1080):
        image = image.convert("RGB")
        image.resize((width, round(image.height * width / image.width)), Image.LANCZOS).save(
            OUT_IMAGES / name, quality=82, method=6)
        return {"file": f"class/{name}", "width": width, "height": round(image.height * width / image.width)}

    rows = []
    for student in ranked:
        roll = student["values"]["Roll"]
        row = {"rank": student["rank"], "roll": roll, "set": student["set"], "total": student["total"],
               "max": student["max"], "percent": student["percent"], "percentile": student["percentile"],
               "grade": student["grade"]}
        if len(rows) < SHOWN:
            row["sections"] = {name: {k: body[k] for k in ("marks", "max", "correct", "wrong", "blank")}
                               for name, body in student["sections"].items()}
            row["answers"] = [[q[1:], body["r"], body["k"], body["v"]] for q, body in student["questions"].items()]
            checked = Image.open(RUN / f"{RUN.name} Checked sheets" / student["file"])
            # The checked header and the printed sheet down to just below the answers.
            row["checked"] = webp(checked.crop((0, 0, checked.width, round(checked.height * 0.665))), f"checked-{roll}.webp")
            page = reports[pages[roll]].render(scale=2.4).to_pil()
            row["report"] = webp(page.crop((0, 0, page.width, round(page.height * 0.68))), f"report-{roll}.webp", 960)
        rows.append(row)
    out = {
        "exam": "Unit test, Mathematics", "group": "Class 10 B", "students": stats["n"], "maxMarks": record["summary"]["maxMarks"],
        "mean": round(stats["mean"], 2), "meanPercent": round(stats["meanPercent"], 1), "median": stats["median"],
        "highest": stats["max"], "reliability": round(record["summary"]["reliability"]["kr20"], 2),
        "sections": [{"name": s["name"], "max": s["maxMarks"], "mean": round(s["mean"], 2),
                      "meanPercent": round(s["meanPercent"], 1)} for s in record["sections"]],
        "grades": record["grades"]["counts"],
        "rows": rows,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"exported {len(rows)} students ({SHOWN} with details) -> {OUT_JSON}")


def main():
    import os

    os.environ["CRATOR_USER_DATA"] = str(USERDATA)
    os.chdir(ROOT)
    if WORK.exists():
        shutil.rmtree(WORK)
    (USERDATA / "design_assets").mkdir(parents=True)
    SCANS.mkdir(parents=True)
    rng = random.Random(1015)
    font = ImageFont.truetype(str(hero.FONT), 96)
    others = [f"241153{n:02d}" for n in range(1, 33) if n != 7]
    scores = SCORES[:]
    rng.shuffle(scores)
    for roll, score in zip(others, scores):
        fill(rng, font, roll, score).convert("RGB").save(SCANS / f"{roll}.jpg", quality=90)
    shutil.copyfile(ROOT / "website/.test-runtime/hero-full.jpg", SCANS / f"{hero.ROLL}.jpg")

    from src.generic.runner import GenericRun
    from src.generic.runstore import save_edit

    template = make_template()
    summary = GenericRun(SCANS, RUN, template, num_threads=4, allow_processes=False,
                         resource_config=ROOT / "templates/config.json", progress=lambda *_: None).run()
    print("read:", summary["counts"])
    # The teacher checks the hero's two marks on Q23 (B erased, C kept) and keeps C, as on the Review screen.
    sheets = [json.loads(line) for line in (RUN / ".crator/sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    for sheet in sheets:
        if sheet["status"] != "ok":
            print("flagged:", sheet["file"], sheet["issues"], {k: sheet["values"].get(k) for k in ("Roll", "Set")})
    flagged = next((s for s in sheets if s["file"] == f"{hero.ROLL}.jpg"), None)
    kept = hero.KEY[hero.CHANGED - 1]
    if flagged and flagged["values"].get(f"Q{hero.CHANGED}") != kept:
        save_edit(RUN, flagged["file"], values={f"Q{hero.CHANGED}": kept}, verified=True)
    elif flagged and flagged["status"] != "ok":
        save_edit(RUN, flagged["file"], verified=True)
    result = grade()
    print("graded:", result["summary"].get("n") if isinstance(result.get("summary"), dict) else "?",
          "warnings:", result.get("warnings"))
    print(json.dumps(result.get("paths"), indent=1))
    export()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
