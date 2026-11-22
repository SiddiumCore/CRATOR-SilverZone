"""Round 2: second-stage negatives from scans the old batches do not show: clean sheets of the training pool (not
val, not a hold-out) with margin artefacts at the window's edges (train.margin_artefacts: a dark scanner border, the
lid beyond the paper's edge, a punch hole, an edge shadow), saved again by another JPEG encoder (train.jpeg_again) or
resampled (train.resampled). Kept: the candidate marks the change made (touching the artefact, or on a sheet with no
candidate before the change), with their features; all are "not a correction".
Usage: changed_scans.py <model.onnx> <out.json> <sheets>. Everything it writes stays in the work folder. At most 8 processes."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_S = {}


def _init(model):
    import cv2

    cv2.setNumThreads(1)
    import onnxruntime as ort

    from src.generic import correction_marks as cm
    import sheets as q

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(model, o, providers=["CPUExecutionProvider"])
    _S.update(cm=cm, q=q, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def candidates(crop):
    cm, q = _S["cm"], _S["q"]
    ignore = list(q.IGNORE_RECTS)
    chance, ink = cm.cell_chances(crop, ignore, _S["prepared"])
    found = cm.found_marks(chance, ink, ignore, 0.5) + cm.colour_marks(crop, ignore, _S["prepared"])
    found = [m for m in found if m.get("counts") and (m.get("colour") or m["ink"] >= cm.MIN_INK)]
    if found:
        text = cm.text_mask(ink, chance, q.VALUE_RECTS)
        coloured = cm.coloured_mask(crop)
        for m in found:
            m["features"] = cm.mark_features(m, ink, text, coloured, q.VALUE_RECTS)
    return found


def _one(name):
    import cv2

    import train
    from src.generic import printed_check as pc

    q = _S["q"]
    q.wait_quiet()
    batch = q.batch_of(name)
    rng = np.random.default_rng(int(q.h01("wpq-edgeneg|" + name) * 2 ** 32))
    crop = pc.page_crop(cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR), q.matrix(batch, name), q.WINDOW)
    before = candidates(crop)
    r = rng.random()
    art = None
    if r < 0.6:
        crop, art = train.margin_artefacts(crop, rng)
        if rng.random() < 0.3:
            crop = train.jpeg_again(crop, rng)
    elif r < 0.8:
        crop = train.jpeg_again(crop, rng)
    else:
        crop = train.resampled(crop, rng)
    out = []
    for m in candidates(crop):
        x, y, w, h = m["rect"]
        if art is not None:
            keep = bool(art[max(0, y - 2):y + h + 2, max(0, x - 2):x + w + 2].any())
        else:
            keep = not before
        if keep:
            out.append([m["rect"], m["ink"], m["extent"], int(bool(m.get("colour"))), [round(float(v), 4) for v in m["features"]]])
    return name, out


def main():
    import sheets as q
    import train

    model, out, n = sys.argv[1], Path(sys.argv[2]), int(sys.argv[3])
    pool_names = sorted(train.train_names(), key=lambda s: q.h01("wpq-edgeneg-pick|" + s))[:n]
    started = time.perf_counter()
    res = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init, initargs=(model,)) as pool:
        for name, marks in pool.map(_one, pool_names, chunksize=8):
            if marks:
                res[name] = marks
    out.write_bytes(json.dumps(res).encode("utf-8"))
    print(f"edge negatives: {n} sheets, {len(res)} with a candidate, {sum(len(v) for v in res.values())} candidates, "
          f"{time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
