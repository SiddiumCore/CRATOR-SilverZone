"""Robustness of the check (the worktree's module, its default policy and P1) on the H2 set (400 twins = clean sheets,
1,200 single corrections) under changes the old batches do not show: the scan resampled (x2 as a TIF cut down, x0.8),
JPEG noise of another encoder (quality 75, standard tables), marks at the window's right margin (a scanner border, a
punch hole, a paper edge shadow), and the subject line and school lines swapped with another sheet's print.
Usage: robustness.py <out.json> [variants...]. Everything it writes stays in the work folder. At most 8 processes, pausing on HEAVY files."""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
VARIANTS = ["none", "scale2", "scale08", "jpeg75", "edge", "swap"]
# shapes the v6 finder's training never drew (added after it was trained): a skewed page's dark corner, a torn or
# folded bottom edge, a stapled top edge; and a wider range of resolution and JPEG quality
VARIANTS_NEW = ["corner", "torn", "scale065", "jpeg50"]
# round 3: the black print offset against the red labels (v7 is trained for it): all rows by up to 12 px
VARIANTS_R3 = ["offset"]
_S = {}


def _init():
    cv2.setNumThreads(1)
    import sheets as q

    if os.environ.get("CORRECTION_DRAFT"):  # the round-2 draft module (its second stage: the worktree's data module)
        from src.generic import correction_marks as cm
    else:
        from src.generic import correction_marks as cm
    if os.environ.get("CORRECTION_MODEL"):  # another finder
        import onnxruntime as ort

        o = ort.SessionOptions()
        o.intra_op_num_threads = 1
        o.inter_op_num_threads = 1
        o.log_severity_level = 3
        cm._SESSION["session"] = ort.InferenceSession(str(q.WORK / os.environ["CORRECTION_MODEL"]), o, providers=["CPUExecutionProvider"])
    _S.update(q=q, cm=cm, prepared=cm.prepare(q.check_reference(), (q.WINDOW[3], q.WINDOW[2]), q.VALUE_RECTS))
    # donors of other print for the swap: a fixed list of clean sheets of the training pool
    names = sorted(q.split()["clean_train"], key=lambda n: q.h01("wpq-swap|" + n))[:60]
    _S["swap_names"] = names


def cut(image, m, scale=1.0):
    from src.generic import printed_check as pc

    q = _S["q"]
    if scale != 1.0:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC if scale > 1 else cv2.INTER_AREA)
        m = np.diag([scale, scale, 1.0]) @ m
    return pc.page_crop(image, m, q.WINDOW)


def edge_marks(crop, rng):
    out = crop.copy()
    h, w = out.shape[:2]
    x0 = w - int(rng.integers(30, 50))  # the right margin, beyond the printed area
    kind = rng.integers(0, 3)
    if kind == 0:  # a dark scanner border
        xb = x0 + int(rng.integers(5, 20))
        out[:, xb:] = out[:, xb:] // 4
    elif kind == 1:  # a punch hole
        cv2.circle(out, (w - int(rng.integers(10, 25)), int(rng.integers(60, h - 60))), int(rng.integers(14, 20)), (40, 40, 40), -1, cv2.LINE_AA)
    else:  # a paper edge shadow: a grey band with a dark line
        cv2.rectangle(out, (x0 + 10, 0), (w, h), (170, 170, 170), -1)
        cv2.line(out, (x0 + 10, 0), (x0 + 12, h), (60, 60, 60), 2, cv2.LINE_AA)
    return out


def corner_marks(crop, rng, kind):
    out = crop.copy()
    h, w = out.shape[:2]
    if kind == "corner":  # the page skewed on the glass: a dark triangle in a corner
        a, b = int(rng.integers(25, 70)), int(rng.integers(40, 160))
        cx, cy = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)][int(rng.integers(4))]
        sx, sy = (1 if cx == 0 else -1), (1 if cy == 0 else -1)
        pts = np.array([(cx, cy), (cx + sx * b, cy), (cx, cy + sy * a)], np.int32)
        cv2.fillPoly(out, [pts], (int(rng.integers(10, 60)),) * 3, cv2.LINE_AA)
    else:  # a torn / folded bottom edge with a staple at the top
        xs = np.arange(0, w, 6)
        ys = h - 1 - np.abs(np.cumsum(rng.normal(0, 1.2, len(xs)))).clip(0, 14) - 2
        pts = np.concatenate([np.stack([xs, ys], 1), [[w - 1, h - 1], [0, h - 1]]]).astype(np.int32)
        cv2.fillPoly(out, [pts], (int(rng.integers(20, 90)),) * 3, cv2.LINE_AA)
        x = int(rng.integers(100, w - 140))
        cv2.rectangle(out, (x, 1), (x + int(rng.integers(40, 90)), 4), (70, 70, 70), -1)
    return out


def offset_print(crop, rng):
    """The black print of every print box moved together by (dx, dy), |dy| 6-12 px, |dx| up to 8 px; red stays."""
    q = _S["q"]
    out = crop.astype(np.float32)
    b, g, r = out[..., 0], out[..., 1], out[..., 2]
    hi = np.maximum(np.maximum(b, g), r)
    red = (r - np.maximum(g, b)) > 40
    paper = np.median(out[hi >= np.percentile(hi, 60)], axis=0)
    dx = rng.uniform(-8, 8)
    dy = rng.uniform(6, 12) * (1 if rng.random() < 0.5 else -1)
    src = out.copy()
    for rect in q.VALUE_RECTS:
        x, y, w, h = [int(round(v)) for v in rect]
        x0, y0, x1, y1 = max(0, x - 4), max(0, y - 4), min(out.shape[1], x + w + 4), min(out.shape[0], y + h + 4)
        part = src[y0:y1, x0:x1]
        dark = ((hi[y0:y1, x0:x1] < 170) & ~red[y0:y1, x0:x1]).astype(np.uint8)
        if not dark.any():
            continue
        mask = cv2.dilate(dark, np.ones((5, 5), np.uint8)) > 0
        layer = np.where(mask[..., None], np.clip(part / np.maximum(paper, 1), 0, 1), 1.0).astype(np.float32)
        moved = cv2.warpAffine(layer, np.float32([[1, 0, dx], [0, 1, dy]]), (x1 - x0, y1 - y0), borderMode=cv2.BORDER_CONSTANT, borderValue=(1.0, 1.0, 1.0))
        base = np.where(mask[..., None], paper[None, None, :], out[y0:y1, x0:x1])
        out[y0:y1, x0:x1] = base * moved
    return np.clip(out, 0, 255).astype(np.uint8)


def swap(crop, name, rng):
    """The subject line and the school lines of another clean sheet pasted in their boxes."""
    q = _S["q"]
    other = _S["swap_names"][int(rng.integers(len(_S["swap_names"])))]
    b = q.batch_of(other)
    oc = cut(cv2.imread(str(q.BATCH_DIR[b] / other), cv2.IMREAD_COLOR), q.matrix(b, other))
    out = crop.copy()
    for key in ("subject", "school"):
        x, y, w, h = q.rel(q.BOXES[key])
        out[y:y + h, x:x + w] = oc[y:y + h, x:x + w]
    return out


def _one(item):
    q, cm = _S["q"], _S["cm"]
    q.wait_quiet()
    key, path, batch, source, variant = item
    rng = np.random.default_rng(int(q.h01(f"robust|{key}|{variant}") * 2 ** 32))
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    m = q.matrix(batch, source)
    if variant in ("jpeg75", "jpeg50"):
        ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 75 if variant == "jpeg75" else 50])
        image = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    crop = cut(image, m, {"scale2": 2.0, "scale08": 0.8, "scale065": 0.65}.get(variant, 1.0))
    if variant == "edge":
        crop = edge_marks(crop, rng)
    elif variant in ("corner", "torn"):
        crop = corner_marks(crop, rng, variant)
    elif variant == "offset":
        crop = offset_print(crop, rng)
    elif variant == "swap":
        crop = swap(crop, source, rng)
    a = cm.marks(crop, q.VALUE_RECTS, q.IGNORE_RECTS, None, _S["prepared"])["marked"]
    b = cm.marks(crop, q.VALUE_RECTS, q.IGNORE_RECTS, None, _S["prepared"], policy="P1")["marked"]
    return key, variant, bool(a), bool(b)


def main():
    import report
    import evaluate

    out = Path(sys.argv[1])
    variants = sys.argv[2:] or VARIANTS + VARIANTS_NEW + VARIANTS_R3
    items = evaluate.items_for("h2", 0)
    rows = {r["file"]: r for r in report.manifest("h2")}
    work = [(k, p, b, s, v) for v in variants for (k, p, b, s) in items if rows[k]["twin"] or (not rows[k].get("small") and report.clear(rows[k], "h2"))]
    started = time.perf_counter()
    res = {}
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "8")), initializer=_init) as pool:
        for key, v, a, b in pool.map(_one, work, chunksize=16):
            res.setdefault(v, {})[key] = [a, b]
    out.write_bytes(json.dumps(res).encode())
    for v in variants:
        tw = [k for k in res[v] if rows[k]["twin"]]
        cc = [k for k in res[v] if not rows[k]["twin"]]
        print(f"{v:<8} twins marked: corrections {sum(res[v][k][0] for k in tw)}/{len(tw)}, P1 {sum(res[v][k][1] for k in tw)}/{len(tw)}; "
              f"corrections found: corrections {100 * sum(res[v][k][0] for k in cc) / len(cc):.1f}%, P1 {100 * sum(res[v][k][1] for k in cc) / len(cc):.1f}% "
              f"(of {len(cc)})", flush=True)
    print(f"{time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
