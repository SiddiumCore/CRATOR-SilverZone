"""300 distinct synthetic answer sheets for the workflow video (made-up roll numbers; no real data).

    python website/make_batch.py                    make the sheets
    python website/make_batch.py --key <run folder> save their answer key into a finished run

Uses the Guide demo's "Final Exam 2026" design (designer preset "Standard exam - 100 questions") and its
pen and scanner helpers, so the dev agent's saved template reads these sheets. Writes
website/.test-runtime/visual-demo/scans-300/Sheet_001.jpg ... Sheet_300.jpg and, beside the folder,
scans-300-key.json (the answer keys) and scans-300-truth.json (what each sheet really has marked, for
website/measure_accuracy.py). Four sheets carry a double mark, which the reader flags for review;
three carry a faint mark (read correctly) and one leaves the set blank (grading notes it). Seeded, so every
run gives the same sheets.

Run it with the CRATOR development Python (the conda "omr" environment); record_videos.py does both
through CRATOR_PYTHON so the video can grade the batch it has just read.
"""
import json
import os
import random
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "website/.test-runtime/visual-demo"
BATCH = WORK / "scans-300"
KEY = WORK / "scans-300-key.json"
TRUTH = WORK / "scans-300-truth.json"
COUNT = 300
DOUBLE = {6: "Q12", 88: "Q47", 171: "Q63", 254: "Q90"}
FAINT = {40: "Q28", 133: "Q71", 219: "Q9"}
BLANK_SET = 120


def make():
    os.environ["CRATOR_GUIDE_WORK"] = str(WORK)
    sys.path.insert(0, str(ROOT / "tools/guide"))
    import cv2
    import numpy as np
    import make_guide_demo as demo
    from src.design.layout import bubble_map
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes

    rng = random.Random(4126)
    design = PRESETS["designer-standard-exam-100"][0]()
    bmap = bubble_map(design)
    keys = {s: {f"Q{i}": (rng.choice("ABCD"), rng.uniform(-1.2, 1.8)) for i in range(1, 101)} for s in "ABCD"}
    rows = [{"Roll": f"2611{1000 + n * 7:04d}", "Name": "", "Set": "ABCD"[n % 4]} for n in range(COUNT)]
    pages = rasterize(render_pdf_bytes(design, rows=rows), dpi=demo.DPI, grayscale=True)
    shutil.rmtree(BATCH, ignore_errors=True)
    BATCH.mkdir(parents=True)
    # Every bubble's centre -> (column, option), to turn the drawn marks back into the truth.
    where = {tuple(xy): (column, value) for column, info in bmap.items() if not info["joined"]
             for value, xy in info["values"].items()}
    truth = {}
    for n, (page, row) in enumerate(zip(pages, rows)):
        page = page.copy()
        marks, light = demo.student_marks(rng, bmap, keys[row["Set"]], rng.gauss(0.5, 0.9),
                                          light_q=FAINT.get(n), multi_q=DOUBLE.get(n))
        answers = {}
        for mark in marks + light:
            column, value = where[tuple(mark)]
            answers[column] = "".join(sorted(answers.get(column, "") + value))
        truth[f"Sheet_{n + 1:03d}.jpg"] = {"Roll": row["Roll"], "Set": "" if n == BLANK_SET else row["Set"],
                                           "answers": answers, "faint": FAINT.get(n), "double": DOUBLE.get(n)}
        marks += demo.joined_marks(bmap, "Roll", row["Roll"])
        if n != BLANK_SET:
            marks.append(bmap["Set"]["values"][row["Set"]])
        for cx, cy, d in marks:
            demo.fill(page, cx, cy, d)
        for cx, cy, d in light:
            demo.fill(page, cx, cy, d, ink=210, ratio=0.36)
        image = demo.scan(page, np.random.default_rng(500 + n), angle=rng.uniform(-1.2, 1.2),
                          shift=(rng.uniform(-12, 12), rng.uniform(-9, 9)))
        cv2.imwrite(str(BATCH / f"Sheet_{n + 1:03d}.jpg"), image, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    KEY.write_text(json.dumps({s: {q: v[0] for q, v in key.items()} for s, key in keys.items()}), encoding="utf-8")
    TRUTH.write_text(json.dumps(truth), encoding="utf-8")
    print(f"{COUNT} sheets in {BATCH}")


def save_key(output):
    """Save the batch's answer key and marking into a finished run, as the Evaluate page's Save does."""
    sys.path.insert(0, str(ROOT))
    from src.generic.runstore import load_template_meta
    from src.scoring.config import default_config
    from src.scoring.pipeline import save_config

    _document, meta = load_template_meta(Path(output))
    config = default_config(meta, name="Final Exam 2026")
    config["setColumn"] = "Set"
    answers = json.loads(KEY.read_text(encoding="utf-8"))
    config["sets"] = {name: {"answers": key, "map": {}} for name, key in answers.items()}
    config["sections"] = [{"name": name, "questions": [f"Q{i}" for i in range(first, first + 25)]}
                          for name, first in (("Physics", 1), ("Chemistry", 26), ("Mathematics", 51), ("Biology", 76))]
    config["marks"] = dict(config.get("marks") or {}, correct=4, wrong=-1, blank=0)
    save_config(Path(output), config, [])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["--key"]:
        save_key(sys.argv[2])
    else:
        make()
