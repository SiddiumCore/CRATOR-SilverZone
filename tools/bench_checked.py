"""Measure how fast Evaluate draws checked sheets, the way the app does it.

Builds a synthetic batch in a temporary folder (made-up students on the built-in
"Quick test - 50 questions" sheet, "scanned" with rotation, shift, blur and
noise), reads it with the batch runner, saves an answer key and grades it in a
spawned grading process with "Checked sheets (images)" on: the agent's own path
(``agent.eval_worker.evaluation_worker``, drawing pool sized by
``agent/cpu_budget.py``). Prints the drawing rate per attempt: images per minute
from the first "Drawing checked sheets" progress message to the last image.
Nothing outside the temporary folder is touched; no real data is used.

Close other heavy programs first: the result is the machine's spare speed.

    python tools/bench_checked.py
    python tools/bench_checked.py --students 400 --dpi 300 --repeats 2
"""

from __future__ import annotations

import argparse
import multiprocessing
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

PRESET = "designer-quick-test-50"
UNIQUE = 40  # distinct made-up students; the batch repeats them
KEY = {f"Q{i}": "ABCD"[(i * 7) % 4] for i in range(1, 51)}
CONFIG = {
    "name": "Checked sheets benchmark",
    "sets": {"A": {"answers": KEY}},
    "sections": [{"name": "Physics", "questions": [f"Q{i}" for i in range(1, 26)], "marks": {"correct": 4, "wrong": -1}},
                 {"name": "Chemistry", "questions": [f"Q{i}" for i in range(26, 51)], "marks": {"correct": 4, "wrong": -1}}],
    "studentColumns": ["Roll"],
}


def build_batch(folder: Path, students: int, dpi: float) -> Path:
    """Template, scans and a read run of ``students`` made-up students; returns the results folder."""
    import cv2
    import numpy as np

    from src.design.compile import compile_design, write_marker
    from src.design.layout import bubble_map
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes
    from src.generic.runner import GenericRun

    design = PRESETS[PRESET][0]()
    template_dir = folder / "template"
    template_dir.mkdir(parents=True)
    from src.engine.template_documents import write_template

    template = write_template(template_dir, compile_design(dict(design, name="Quick test"), name="Quick test"), indent=None, ensure_ascii=True)
    write_marker(template_dir / "omr_marker.jpg")
    marks_at = bubble_map(design)
    page = rasterize(render_pdf_bytes(design), dpi=dpi, grayscale=True)[0]
    px = dpi / 25.4
    rng = np.random.default_rng(7)

    def fill(gray, cx, cy, d):
        cv2.circle(gray, (int(round((cx * px - 0.5) * 16)), int(round((cy * px - 0.5) * 16))), int(round(0.42 * d * px * 16)), 34, -1, cv2.LINE_AA, 4)

    scans = folder / "scans"
    scans.mkdir()
    images = []
    for index in range(min(UNIQUE, students)):
        sheet = page.copy()
        answers = {column: (KEY[column] if rng.random() < 0.7 else "ABCD"[int(rng.integers(0, 4))]) for column in KEY if rng.random() < 0.92}
        answers["Roll"] = f"{410000 + index:06d}"
        for column, value in answers.items():
            info = marks_at.get(column)
            if not info:
                continue
            if info["joined"]:
                for position, char in enumerate(value):
                    if position < len(info["positions"]) and char in info["positions"][position]:
                        fill(sheet, *info["positions"][position][char])
            else:
                for option in value:
                    fill(sheet, *info["values"][option])
        h, w = sheet.shape
        canvas = np.full((h + int(h * 0.06), w + int(w * 0.07)), 236, np.uint8)
        canvas[int(h * 0.03):int(h * 0.03) + h, int(w * 0.035):int(w * 0.035) + w] = sheet
        matrix = cv2.getRotationMatrix2D((canvas.shape[1] / 2.0, canvas.shape[0] / 2.0), float(rng.uniform(-2.5, 2.5)), 0.99)
        matrix[:, 2] += rng.uniform(-6, 6, 2)
        scan = cv2.warpAffine(canvas, matrix, (canvas.shape[1], canvas.shape[0]), flags=cv2.INTER_LINEAR, borderValue=236)
        scan = cv2.GaussianBlur(scan, (0, 0), 0.7)
        scan = np.clip(scan.astype(np.float32) + rng.normal(0, 3.0, scan.shape), 0, 255).astype(np.uint8)
        ok, encoded = cv2.imencode(".jpg", scan, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        images.append(encoded.tobytes())
    for number in range(students):
        (scans / f"S{number + 1:04d}.jpg").write_bytes(images[number % len(images)])
    output = folder / "Checked sheets benchmark"
    GenericRun(scans, output, template, num_threads=8, resource_config=REPO / "templates" / "config.json",
               progress=lambda *_: None, allow_processes=False).run()
    return output


def grade_once(output: Path) -> dict:
    """One grading with checked sheets in a spawned (daemonic) grading process, as the agent runs it."""
    from agent.eval_worker import evaluation_worker
    from src.scoring.pipeline import CHECKED_STAGE

    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    process = context.Process(target=evaluation_worker, args=(str(output), None, [], False, False, queue),
                              kwargs={"checked_sheets": True}, daemon=True)
    started = time.perf_counter()
    process.start()
    first = end = None  # the drawing stage starts, the stage after it starts
    while True:
        kind, *rest = queue.get(timeout=900)
        now = time.perf_counter() - started
        if kind == "progress":
            message = str(rest[0])
            if first is None and message == CHECKED_STAGE:
                first = now
            elif first is not None and end is None and not message.startswith(CHECKED_STAGE):
                end = now
            continue
        process.join(60)
        if kind != "done":
            raise SystemExit(f"grading failed: {rest[0]}")
        outcome = rest[0]
        break
    whole = time.perf_counter() - started
    folder = Path(outcome["paths"]["checked"])
    count = sum(1 for path in folder.iterdir() if path.suffix.lower() == ".jpg")
    if first is None:
        raise SystemExit("no checked sheets were drawn")
    drawing = (end if end is not None else whole) - first
    return {"images": count, "drawing": drawing, "whole": whole, "warnings": outcome.get("warnings") or []}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--students", type=int, default=400, help="students in the synthetic batch (default 400)")
    parser.add_argument("--dpi", type=float, default=150.0, help="scan resolution of the synthetic sheets (150 or 300)")
    parser.add_argument("--repeats", type=int, default=2, help="gradings to time (default 2)")
    options = parser.parse_args()
    from agent.eval_worker import checked_sheet_workers
    from src.scoring.pipeline import save_config

    work = Path(tempfile.mkdtemp(prefix="crator-bench-checked-"))
    try:
        started = time.perf_counter()
        output = build_batch(work, max(1, options.students), options.dpi)
        save_config(output, CONFIG)
        print(f"{options.students} made-up students at {options.dpi:g} dpi, read in {time.perf_counter() - started:.0f} s; "
              f"drawing workers (CPU budget): {checked_sheet_workers()}")
        for attempt in range(max(1, options.repeats)):
            result = grade_once(output)
            print(f"attempt {attempt + 1}: {result['images']} images drawn in {result['drawing']:.2f} s = "
                  f"{result['images'] * 60 / result['drawing']:,.0f} per minute (whole grading {result['whole']:.2f} s)"
                  + (f"; warnings: {result['warnings'][:2]}" if result["warnings"] else ""))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
