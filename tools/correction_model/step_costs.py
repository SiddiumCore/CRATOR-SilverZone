"""Cost of each step of the correction check (the worktree's module), one thread, pinned: the cut (page_crop), the
input planes (paper level, ink LUT, padding), the finder (session.run), the cells' sigmoid, grouping (found_marks),
the coloured backstop, the second stage (text mask, coloured mask, features, trees) and the whole marks().
Usage: t_cost.py <cpu> [sheets] [set: old|fresh]. Everything it writes stays in the work folder."""
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cv2  # noqa: E402

cv2.setNumThreads(1)
import numpy as np  # noqa: E402
import psutil  # noqa: E402

import sheets as q  # noqa: E402
import importlib  # noqa: E402

cm = importlib.import_module(os.environ.get("CORRECTION_MODULE") or "src.generic.correction_marks")
from src.generic import printed_check as pc  # noqa: E402


def main():
    cpu = int(sys.argv[1])
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    which = sys.argv[3] if len(sys.argv) > 3 else "old"
    psutil.Process().cpu_affinity([cpu])
    if which == "old":
        names = sorted(q.split()["aligned"], key=lambda n: q.h01("wpq-time|" + n))[:count]
    else:
        import json
        names = sorted((n for b in q.FRESH if b not in ("YBDL005", "TBDL003", "TBDL002") for n in
                        json.loads((q.FRESH_MATRICES / f"matrices_{b}.json").read_text(encoding="utf-8"))),
                       key=lambda n: q.h01("wpq-time|" + n))[:count]
    if os.environ.get("CORRECTION_MODEL"):
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        o.inter_op_num_threads = 1
        o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        o.log_severity_level = 3
        cm._SESSION["session"] = ort.InferenceSession(str(q.WORK / os.environ["CORRECTION_MODEL"]), o, providers=["CPUExecutionProvider"])
    sess = cm.session()
    prepared = cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS)
    t = {k: [] for k in ("cut", "planes", "finder", "group", "colour", "stage2", "marks")}
    ignore = list(q.IGNORE_RECTS)
    for n in names:
        b = q.batch_of(n)
        image = cv2.imread(str(q.BATCH_DIR[b] / n), cv2.IMREAD_COLOR)
        m = q.matrix(b, n)
        if image is None or m is None:
            continue
        t0 = time.perf_counter()
        crop = pc.page_crop(image, m, q.WINDOW)
        t1 = time.perf_counter()
        x, ink = cm.model_input(crop, () if getattr(cm, "ZONES_SEEN", False) else ignore, prepared)
        t2 = time.perf_counter()
        logit = sess.run(None, {"x": x})[0][0, 0]
        chance = 1.0 / (1.0 + np.exp(-logit))
        if getattr(cm, "FINDER_SCALE", 1) > 1:
            rows_, cols_ = cm._padded(ink.shape)
            chance = np.repeat(np.repeat(chance, cm.FINDER_SCALE, axis=0), cm.FINDER_SCALE, axis=1)[:rows_ // cm.CELL, :cols_ // cm.CELL]
        t3 = time.perf_counter()
        found = cm.found_marks(chance, ink, () if getattr(cm, "ZONES_SEEN", False) else ignore)
        t4 = time.perf_counter()
        found += cm.colour_marks(crop, () if getattr(cm, "ZONES_SEEN", False) else ignore, prepared)
        t5 = time.perf_counter()
        cm.score_marks(found, crop, ink, chance, q.VALUE_RECTS)
        t6 = time.perf_counter()
        cm.marks(crop, q.VALUE_RECTS, ignore, None, prepared)
        t7 = time.perf_counter()
        for k, a, z in (("cut", t0, t1), ("planes", t1, t2), ("finder", t2, t3), ("group", t3, t4), ("colour", t4, t5),
                        ("stage2", t5, t6), ("marks", t6, t7)):
            t[k].append(1000 * (z - a))
    print(f"{os.environ.get('CORRECTION_MODULE') or 'worktree'} {os.environ.get('CORRECTION_MODEL', '')} cpu {cpu}, {which}, {len(t['cut'])} sheets: " + ", ".join(
        f"{k} {statistics.median(v):.2f} (mean {statistics.mean(v):.2f})" for k, v in t.items())
          + f"; cut + marks median {statistics.median([a + b for a, b in zip(t['cut'], t['marks'])]):.2f} ms")


if __name__ == "__main__":
    main()
