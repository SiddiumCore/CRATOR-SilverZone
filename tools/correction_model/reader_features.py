"""Experiment (the task master, 23 November 2026): the app's offline handwriting reader (src/generic/handwriting_local.py, the
contact box's PP-OCR recogniser) on each candidate mark's own ink, as extra second-stage features: does it read
letters or digits there, and how sure is it. The mark's pixels (widened 1 px) on white paper, the mark's box plus
4 px, read as one line with the "alnum" charset; all marks of a sheet in production's batches (batch_plan).
Features per candidate: characters read (capped 12), their mean and lowest probability, characters per height of
the line. Also the reader's time per sheet with candidates (one thread). Same candidates, same order as
features.py. Usage: reader_features.py <set> <model.onnx> <out.json>. Everything it writes stays in the work folder. At most 8
processes, pausing on HEAVY files."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
READER_FEATURES = ("rd_chars", "rd_conf", "rd_min", "rd_density")
_S = {}


def _init(model):
    import cv2

    cv2.setNumThreads(1)
    import onnxruntime as ort

    from src.generic import correction_marks as cm
    import sheets as q
    from src.generic import handwriting_local as hl

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(model, o, providers=["CPUExecutionProvider"])
    _S.update(cm=cm, q=q, hl=hl, reader=hl.LocalTextReader.load(),
              prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def mark_line(gray, mark):
    """The mark's own ink on white: its pixels widened 1 px, everything else of its box (+4 px) paper."""
    import cv2

    ox, oy, block = mark["pixels"]
    rows, cols = gray.shape
    x, y, w, h = mark["rect"]
    x0, y0, x1, y1 = max(0, x - 4), max(0, y - 4), min(cols, x + w + 4), min(rows, y + h + 4)
    mask = np.zeros((rows, cols), np.uint8)
    bh, bw = block.shape
    mh, mw = min(bh, rows - oy), min(bw, cols - ox)
    mask[oy:oy + mh, ox:ox + mw] = block[:mh, :mw]
    mask = cv2.dilate(mask[y0:y1, x0:x1], np.ones((3, 3), np.uint8))
    part = gray[y0:y1, x0:x1].copy()
    part[mask == 0] = 255
    return part


def _one(item):
    import cv2

    from src.generic import printed_check as pc

    key, path, batch, source = item
    q, cm, hl = _S["q"], _S["cm"], _S["hl"]
    q.wait_quiet()
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    crop = pc.page_crop(image, q.matrix(batch, source), q.WINDOW)
    ignore = list(q.IGNORE_RECTS)
    chance, ink = cm.cell_chances(crop, ignore, _S["prepared"])
    found = cm.found_marks(chance, ink, ignore, 0.5) + cm.colour_marks(crop, ignore, _S["prepared"])
    found = [m for m in found if m.get("counts") and (m.get("colour") or m["ink"] >= cm.MIN_INK)]
    if not found:
        return key, [], 0.0
    t0 = time.perf_counter()
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    lines = [mark_line(gray, m) for m in found]
    read = _S["reader"].recognise_lines(lines, ["alnum"] * len(lines))
    out = []
    for m, line, (text, probs) in zip(found, lines, read):
        chars = [p for ch, p in zip(text, probs) if ch.strip()]
        n = len(chars)
        density = n / max(1.0, line.shape[1] / max(1.0, float(line.shape[0])))
        out.append([m["rect"], [float(min(n, 12)), float(np.mean(chars)) if n else 0.0, float(min(chars)) if n else 0.0, float(density)]])
    return key, out, 1000 * (time.perf_counter() - t0)


def main():
    import evaluate

    which, model, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    items = evaluate.items_for(which, int(os.environ.get("CORRECTION_LIMIT", "0")))
    started = time.perf_counter()
    res, ms = {}, []
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init, initargs=(model,)) as pool:
        for key, marks, t in pool.map(_one, items, chunksize=8):
            res[key] = marks
            if marks:
                ms.append(t)
    out.write_bytes(json.dumps(res).encode("utf-8"))
    ms = sorted(ms)
    print(f"{which}: {len(res)} files, {len(ms)} with candidates, {sum(len(v) for v in res.values())} marks read; reader "
          f"median {ms[len(ms) // 2]:.1f} ms, p95 {ms[int(0.95 * len(ms))]:.1f} ms per sheet with candidates (8 processes "
          f"side by side, not pinned); {time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
