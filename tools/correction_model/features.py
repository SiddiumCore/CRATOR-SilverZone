"""Second-stage data: every candidate mark (segmenter marks at cell threshold T and coloured-ink marks, of the size
floor) of every file of a set, with its features (correction_marks.mark_features). Usage: features.py <set> <model.onnx>
<out.json> [T]. Sets: val, h1, h2, s2, real. Everything it writes stays in the work folder. At most 8 processes, pausing on
HEAVY.soon / HEAVY.lock."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_S = {}


def _init(model, t):
    import cv2

    cv2.setNumThreads(1)
    import onnxruntime as ort

    from src.generic import correction_marks as cm
    import sheets as q

    if os.environ.get("CORRECTION_ZONES") == "0":  # the areas not looked at blanked as in round 2 (for comparison)
        cm.ZONES_SEEN = False

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(model, o, providers=["CPUExecutionProvider"])
    _S.update(cm=cm, q=q, t=t, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def _one(item):
    import cv2

    from src.generic import printed_check as pc

    key, path, batch, source = item
    q, cm = _S["q"], _S["cm"]
    q.wait_quiet()
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    crop = pc.page_crop(image, q.matrix(batch, source), q.WINDOW)
    ignore = list(q.IGNORE_RECTS)
    found, chance, ink = cm.candidates(crop, ignore, _S["prepared"], _S["t"])
    found = [m for m in found if m.get("counts") and (m.get("colour") or m["ink"] >= cm.MIN_INK)]
    if found:
        text = cm.text_mask(ink, chance, q.VALUE_RECTS)
        coloured = cm.coloured_mask(crop)
        for m in found:
            m["features"] = cm.mark_features(m, ink, text, coloured, q.VALUE_RECTS)
    out = [[m["rect"], m["ink"], m["extent"], int(bool(m.get("colour"))), [round(float(v), 4) for v in m["features"]]] for m in found]
    return key, out


def main():
    import evaluate

    which, model, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    t = float(sys.argv[4]) if len(sys.argv) > 4 else 0.4
    items = evaluate.items_for(which, 0)
    started = time.perf_counter()
    res = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init, initargs=(model, t)) as pool:
        for key, marks in pool.map(_one, items, chunksize=8):
            res[key] = marks
    out.write_bytes(json.dumps(res).encode("utf-8"))
    print(f"{which}: {len(res)} files, {sum(len(v) for v in res.values())} candidate marks, {time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
