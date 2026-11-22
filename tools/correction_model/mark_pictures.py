"""Round 2: per-mark pictures for WP-L. For every C sheet and every N sheet whose mark is on or near print (WP-L's
labels.csv), the window (1:1, colour) with every candidate mark of the shipped finder (v4, cells >= 0.5, the size
floor; finder marks and coloured-ink marks, a coloured mark lying inside a finder mark left out) outlined and
numbered, and marks.csv (batch, file, mark, x, y, w, h in window units, source). A sheet with no candidate gets a
picture and a row with mark "-". No scores are shown. Writes marks/<batch>_<file>.jpg and marks/marks.csv.
Usage: mark_pictures.py <labels.csv>. Everything it writes stays in the work folder. At most 8 processes, pausing on HEAVY files."""
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
OUT = q.WORK / "marks"
COLOURS = [(0, 160, 0), (200, 0, 200), (0, 120, 255), (200, 120, 0), (0, 0, 220), (120, 60, 0)]
_S = {}


def _init():
    cv2.setNumThreads(1)
    import onnxruntime as ort

    from src.generic import correction_marks as cm
    import sheets as q

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(str(q.WORK / "model_v4.onnx"), o, providers=["CPUExecutionProvider"])
    _S.update(cm=cm, q=q, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def inside(a, b, pad=2):
    return a[0] >= b[0] - pad and a[1] >= b[1] - pad and a[0] + a[2] <= b[0] + b[2] + pad and a[1] + a[3] <= b[1] + b[3] + pad


def _one(item):
    from src.generic import printed_check as pc

    batch, name = item
    q, cm = _S["q"], _S["cm"]
    q.wait_quiet()
    image = cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR)
    crop = pc.page_crop(image, q.matrix(batch, name), q.WINDOW)
    ignore = list(q.IGNORE_RECTS)
    chance, ink = cm.cell_chances(crop, ignore, _S["prepared"])
    found = [m for m in cm.found_marks(chance, ink, ignore, 0.5) if m["counts"] and m["ink"] >= cm.MIN_INK]
    colour = [m for m in cm.colour_marks(crop, ignore, _S["prepared"]) if m["counts"]]
    marks = [(m["rect"], "finder") for m in found]
    marks += [(m["rect"], "colour") for m in colour if not any(inside(m["rect"], f["rect"]) for f in found)]
    marks.sort(key=lambda t: (t[0][1] // 40, t[0][0]))  # reading order
    view = crop.copy()
    for k, (rect, _src) in enumerate(marks):
        x, y, w, h = rect
        c = COLOURS[k % len(COLOURS)]
        cv2.rectangle(view, (x - 3, y - 3), (x + w + 3, y + h + 3), c, 1)
        label = str(k + 1)
        tx, ty = max(0, x - 3), y - 6 if y > 18 else y + h + 16
        cv2.putText(view, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(view, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1, cv2.LINE_AA)
    head = np.full((22, view.shape[1], 3), 255, np.uint8)
    cv2.putText(head, f"{batch}\\{name}   {len(marks)} candidate mark(s)", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / f"{batch}_{name[:-4]}.jpg"), np.vstack([head, view]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    rows = [[batch, name, k + 1, *rect, src] for k, (rect, src) in enumerate(marks)]
    return rows or [[batch, name, "-", "", "", "", "", ""]]


def main():
    labels = list(csv.DictReader(open(sys.argv[1], newline="", encoding="utf-8-sig")))
    items = []
    for r in labels:
        lab, on = r["label"], (r.get("on_print") or "").strip()
        if lab.startswith("C") or (lab.startswith("N") and on in ("on", "near")):
            items.append((r["batch"], r["file"]))
    items = sorted(set(items))
    OUT.mkdir(exist_ok=True)
    rows = []
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init) as pool:
        for out in pool.map(_one, items, chunksize=8):
            rows += out
    with open(OUT / "marks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["batch", "file", "mark", "x", "y", "w", "h", "source"])
        w.writerows(rows)
    print(f"{len(items)} sheets, {sum(1 for r in rows if r[2] != '-')} marks, {sum(1 for r in rows if r[2] == '-')} sheets without a candidate")


if __name__ == "__main__":
    main()
