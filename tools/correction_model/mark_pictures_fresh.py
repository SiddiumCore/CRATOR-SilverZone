"""Round 3: per-mark pictures of the owner's fresh set for WP-M, as round 2's (mark_pictures.py): the window (1:1,
colour) with every candidate mark of the frozen round-2 finder (v6, cells >= 0.5, the size floor; finder marks and
coloured-ink marks, a coloured mark lying inside a finder mark left out) outlined and numbered, and marks.csv (batch,
file, mark, x, y, w, h in window units, source). Sheets: every C sheet of WP-M's labels, and every N sheet with a
candidate on or near print (within NEAR px of a print box), of the JPG batches and TBDL003. A C sheet with no
candidate gets a picture and a row with mark "-". No scores are shown. Writes marks_fresh/<batch>_<file>.jpg and
marks_fresh/marks.csv. Usage: mark_pictures_fresh.py. Everything it writes stays in the work folder. At most 8 processes, pausing
on HEAVY files."""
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
import mark_pictures as mp  # noqa: E402

OUT = q.WORK / "marks_fresh"
LABELS = None  # q_lib.FRESH_LABELS
BATCHES = ("DBDL004", "DBDL006", "GBDL008", "HBDL007", "IBDL001", "IBDL002", "TBDL002", "TBDL003")
NEAR = 30  # px (5 mm at 150 dpi)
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
    cm._SESSION["session"] = ort.InferenceSession(str(q.WORK / "model_v6.onnx"), o, providers=["CPUExecutionProvider"])
    _S.update(cm=cm, q=q, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def near_print(rect, boxes):
    x, y, w, h = rect
    for bx, by, bw, bh in boxes:
        dx = max(bx - (x + w), x - (bx + bw), 0)
        dy = max(by - (y + h), y - (by + bh), 0)
        if max(dx, dy) <= NEAR:
            return True
    return False


def _one(item):
    from src.generic import printed_check as pc

    batch, name, is_c = item
    q, cm = _S["q"], _S["cm"]
    q.wait_quiet()
    image = cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR)
    m = q.matrix(batch, name)
    if image is None or m is None:
        return []
    crop = pc.page_crop(image, m, q.WINDOW)
    ignore = list(q.IGNORE_RECTS)
    chance, ink = cm.cell_chances(crop, ignore, _S["prepared"])
    found = [f for f in cm.found_marks(chance, ink, ignore, 0.5) if f["counts"] and f["ink"] >= cm.MIN_INK]
    colour = [f for f in cm.colour_marks(crop, ignore, _S["prepared"]) if f["counts"]]
    marks = [(f["rect"], "finder") for f in found]
    marks += [(f["rect"], "colour") for f in colour if not any(mp.inside(f["rect"], g["rect"]) for g in found)]
    if not is_c and not any(near_print(r, q.VALUE_RECTS) for r, _s in marks):
        return []
    marks.sort(key=lambda t: (t[0][1] // 40, t[0][0]))  # reading order
    view = crop.copy()
    for k, (rect, _src) in enumerate(marks):
        x, y, w, h = rect
        c = mp.COLOURS[k % len(mp.COLOURS)]
        cv2.rectangle(view, (x - 3, y - 3), (x + w + 3, y + h + 3), c, 1)
        label = str(k + 1)
        tx, ty = max(0, x - 3), y - 6 if y > 18 else y + h + 16
        cv2.putText(view, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 3, cv2.LINE_AA)
        cv2.putText(view, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1, cv2.LINE_AA)
    head = np.full((22, view.shape[1], 3), 255, np.uint8)
    cv2.putText(head, f"{batch}\\{name}   {len(marks)} candidate mark(s)", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / f"{batch}_{Path(name).stem}.jpg"), np.vstack([head, view]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    rows = [[batch, name, k + 1, *rect, src] for k, (rect, src) in enumerate(marks)]
    return rows or [[batch, name, "-", "", "", "", "", ""]]


def main():
    items = {}
    import sheets as q

    for path in q.FRESH_LABELS:
        for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig")):
            if r["batch"] in BATCHES and (r.get("label") or "").strip():
                items[(r["batch"], r["file"])] = r["label"].strip().startswith("C")
    work = sorted((b, f, c) for (b, f), c in items.items())
    OUT.mkdir(exist_ok=True)
    rows = []
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init) as pool:
        for out in pool.map(_one, work, chunksize=8):
            rows += out
    with open(OUT / "marks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["batch", "file", "mark", "x", "y", "w", "h", "source"])
        w.writerows(rows)
    sheets = {(r[0], r[1]) for r in rows}
    n_c = sum(1 for s in sheets if items[s])
    print(f"{len(work)} labelled sheets looked at; {len(sheets)} pictures ({n_c} C sheets, {len(sheets) - n_c} N sheets with a "
          f"candidate near print), {sum(1 for r in rows if r[2] != '-')} marks, {sum(1 for r in rows if r[2] == '-')} C sheets without a candidate")


if __name__ == "__main__":
    main()
