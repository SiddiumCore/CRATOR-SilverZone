"""Run the correction check (wt\\q src/generic/correction_marks.py, a given model) on a set of sheets, as the app does:
cv2.imread, the window cut with the sheet's matrix, an earlier window / print boxes / ignore areas. Keeps, for a grid of
cell thresholds, every mark found (ink, longest side, rect) so the decision can be re-made offline, and the time.
Usage: evaluate.py <set: h1|h2|val|real> <model.onnx> <out.json> [--barcodes-visible] [--limit N]
Everything it writes stays in the work folder. At most 8 processes (CORRECTION_WORKERS)."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
_S = {}


def _init(model, barcodes_visible):
    import cv2

    cv2.setNumThreads(1)
    import onnxruntime as ort

    import sheets as q

    if os.environ.get("CORRECTION_DRAFT"):  # the round-3 draft module (policy CORRECTION_POLICY for "marked"; CORRECTION_ZONES=0: round 2's areas)
        from src.generic import correction_marks as cm

        if os.environ.get("CORRECTION_ZONES") == "0":
            cm.ZONES_SEEN = False
    else:
        from src.generic import correction_marks as cm

    o = ort.SessionOptions()
    o.intra_op_num_threads = 1
    o.inter_op_num_threads = 1
    o.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    o.log_severity_level = 3
    cm._SESSION["session"] = ort.InferenceSession(model, o, providers=["CPUExecutionProvider"])
    ignore = q.always_ignored() if barcodes_visible else list(q.IGNORE_RECTS)
    _S.update(cm=cm, q=q, ignore=ignore, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))


def _one(item):
    import cv2

    from src.generic import printed_check as pc

    key, path, batch, source = item
    q, cm = _S["q"], _S["cm"]
    q.wait_quiet()  # another engineer times: wait (HEAVY.soon / HEAVY.lock)
    t0 = time.perf_counter()
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    t1 = time.perf_counter()
    m = q.matrix(batch, source)
    crop = pc.page_crop(image, m, q.WINDOW)
    t2 = time.perf_counter()
    result = cm.marks(crop, q.VALUE_RECTS, _S["ignore"], None, _S["prepared"], policy=os.environ.get("CORRECTION_POLICY") or None)
    t3 = time.perf_counter()
    chance, ink = cm.cell_chances(crop, _S["ignore"], _S["prepared"])
    # where this sheet's print text is: strong ink inside the print boxes, widened 12 px (for a "near the text" policy)
    strong = np.zeros(ink.shape, np.uint8)
    for rect in q.VALUE_RECTS:
        x0, y0, x1, y1 = cm._box(rect, ink.shape)
        strong[y0:y1, x0:x1] = ink[y0:y1, x0:x1] >= 128
    near_text = cv2.dilate(strong, np.ones((25, 25), np.uint8)) + cv2.dilate(strong, np.ones((49, 49), np.uint8))  # 2: 12 px, 1: 24 px
    grid = {}
    for t in THRESHOLDS:
        found = cm.found_marks(chance, ink, _S["ignore"], t)
        rows = []
        for f in found:
            if f["ink"] < 8:
                continue
            x, y, w, h = f["rect"]
            peak = float(chance[y // 4:(y + h - 1) // 4 + 1, x // 4:(x + w - 1) // 4 + 1].max())
            rows.append([f["ink"], f["extent"], x, y, w, h, round(peak, 3), int(near_text[y:y + h, x:x + w].max(initial=0))])
        grid[str(t)] = rows
    colour = [[f["ink"], f["extent"]] + f["rect"] + [1.0, int(near_text[f["rect"][1]:f["rect"][1] + f["rect"][3], f["rect"][0]:f["rect"][0] + f["rect"][2]].max(initial=0))]
              for f in cm.colour_marks(crop, _S["ignore"], _S["prepared"]) if f["counts"]]
    return key, {"marked": result["marked"], "colour": colour, "where": result["where"], "pen": result["pen"], "dark": result["dark"],
                 "grid": grid, "peak": round(float(chance.max()), 4), "read_ms": round(1000 * (t1 - t0), 2),
                 "crop_ms": round(1000 * (t2 - t1), 2), "check_ms": round(1000 * (t3 - t2), 2)}


def items_for(which, limit):
    import sheets as q

    twins_only = "--twins" in sys.argv
    if which == "h1":
        manifest = json.loads((q.H1 / "manifest.json").read_text(encoding="utf-8"))
        out = [(r["file"], str(q.H1 / r["file"]), r["batch"], r["source"]) for r in manifest if r["twin"] or not twins_only]
    elif which in ("h2", "val", "s2", "s3"):
        manifest = json.loads((q.WORK / which / "manifest.json").read_text(encoding="utf-8"))
        out = [(r["file"], str(q.WORK / which / r["file"]), r["batch"], r["source"]) for r in manifest if r["twin"] or not twins_only]
    elif which == "lab":  # the 1,385 sheets WP-L labelled
        import csv

        path = os.environ.get("CORRECTION_LABELS") or str(q.WORK / "data" / "wpl_v3.csv")  # the sheet labels (CSV: file, label)
        lab = {r["file"] for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig"))}
        out = [(n, str(q.BATCH_DIR[q.batch_of(n)] / n), q.batch_of(n), n) for n in q.split()["aligned"] if n in lab]
    elif which in ("fresh", "freshall"):  # round 3: the owner's fresh set (WP-M's labelled sheets, or every aligned one)
        import csv

        if which == "fresh":
            names = set()
            for path in q.FRESH_LABELS:
                names |= {r["file"] for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig")) if r["label"].strip()}
        else:
            names = {n for b in q.FRESH for n in json.loads((q.FRESH_MATRICES / f"matrices_{b}.json").read_text(encoding="utf-8"))}
        out = [(n, str(q.BATCH_DIR[q.batch_of(n)] / n), q.batch_of(n), n) for n in sorted(names)
               if q.batch_of(n) != "YBDL005" and q.matrix(q.batch_of(n), n) is not None]
    else:
        out = [(n, str(q.BATCH_DIR[q.batch_of(n)] / n), q.batch_of(n), n) for n in q.split()["aligned"]]
    return out[:limit] if limit else out


def main():
    which, model, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    visible = "--barcodes-visible" in sys.argv
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 0
    items = items_for(which, limit)
    started = time.perf_counter()
    results = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init, initargs=(model, visible)) as pool:
        for key, res in pool.map(_one, items, chunksize=8):
            results[key] = res
    out.write_bytes(json.dumps(results).encode("utf-8"))
    cm = sorted(v["check_ms"] for v in results.values())
    print(f"{which}: {len(results)} files, marked {sum(v['marked'] for v in results.values())}, {time.perf_counter() - started:.0f} s; "
          f"check median {cm[len(cm) // 2]:.1f} ms p95 {cm[int(0.95 * len(cm))]:.1f} ms -> {out.name}")


if __name__ == "__main__":
    main()
