"""The H2 hold-out set: clean sheets of the hold-out pool (never trained on), each with a twin (re-encoded, nothing
drawn), three copies with ONE correction each and one with ONE small mark (a dot or speck under the policy's size),
drawn on the whole scan and saved as the scanner saves (its own tables, 4:2:2). Marks: real handwriting and real
answer-grid marks cut from hold-out donor sheets, hold-out fonts (Comic Sans, Viner Hand, Pristina), and the
procedural kinds. Writes h2/<batch>/... and h2/manifest.json. Usage: holdout.py [sheets]. Everything it writes stays in the work folder."""
import json
import os
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
SET = os.environ.get("CORRECTION_SET", "h2")  # "val": the calibration set (training pool's val sheets, training fonts/donors)
OUT = None  # set in main / _init: q.WORK / SET
KINDS = ["strike", "underline", "circle", "tick", "cross", "scribble", "overwrite_font", "overwrite_real", "word_font",
         "word_real", "letter_font", "letter_real", "stray_line", "curve", "mark_real", "box"]
PENS_H2 = ["blue_ball", "black_ball", "gel_black", "gel_blue", "red", "pencil"]

_D = None


def _init():
    global _D, OUT
    cv2.setNumThreads(1)
    import synth_marks as gen
    import sheets as q

    OUT = q.WORK / SET

    _D = gen.Donors("hold" if SET == "h2" else "train")


class FullSheet:
    def __init__(self, batch, name):
        import synth_marks as gen
        import sheets as q

        self.batch, self.name = batch, name
        self.m = q.matrix(batch, name)
        pil = Image.open(q.BATCH_DIR[batch] / name)
        self.qtables = pil.quantization
        self.region = cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR)
        self.origin = (0, 0)
        self.m_region = self.m
        from src.generic import printed_check as pc

        self.crop_single = pc.page_crop(self.region, self.m, q.WINDOW)
        self.words = gen.print_words(self.crop_single)

    to_region = __import__("synth_marks").Sheet.to_region
    scale = __import__("synth_marks").Sheet.scale


def encode(bgr, qtables):
    pil = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    buf = BytesIO()
    pil.save(buf, format="JPEG", qtables=qtables, subsampling=1, dpi=(150, 150))
    return buf.getvalue()


def one(item):
    import synth_marks as gen
    import sheets as q
    from src.generic import printed_check as pc

    k, name = item
    q.wait_quiet()
    batch = q.batch_of(name)
    sheet = FullSheet(batch, name)
    if not sheet.words.get("name") or not sheet.words.get("subject"):
        return []
    (OUT / batch).mkdir(parents=True, exist_ok=True)
    rows = []
    twin_bytes = encode(sheet.region, sheet.qtables)
    (OUT / batch / f"{name[:-4]}__twin.jpg").write_bytes(twin_bytes)
    twin = cv2.imdecode(np.frombuffer(twin_bytes, np.uint8), cv2.IMREAD_COLOR)
    twin_crop = pc.page_crop(twin, sheet.m, q.WINDOW)
    rows.append({"batch": batch, "source": name, "file": f"{batch}/{name[:-4]}__twin.jpg", "twin": True})
    for j in range(4):
        rng = np.random.default_rng(zlib.crc32(f"{SET}|{name}|{j}".encode()))
        canvas = gen.Canvas(sheet)
        if j < 3:
            kind = KINDS[(k * 3 + j) % len(KINDS)]
            pen = PENS_H2[(k * 3 + j * 7) % len(PENS_H2)]
            desc = add_with_pen(canvas, kind, pen, rng, gen)
            small = False
        else:
            desc = add_small(canvas, rng, gen, PENS_H2[k % len(PENS_H2)])
            small = True
        img = sheet.region.copy()
        canvas.render(img)
        data = encode(img, sheet.qtables)
        tag = f"{j}_{desc['kind']}_{desc['field']}_{desc['pen']}"
        rel = f"{batch}/{name[:-4]}__{tag}.jpg"
        (OUT / rel).write_bytes(data)
        out = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        crop = pc.page_crop(out, sheet.m, q.WINDOW)
        diff = np.abs(crop.astype(np.int16) - twin_crop.astype(np.int16)).max(axis=2) >= 24
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(diff.astype(np.uint8), np.ones((3, 3), np.uint8)), 8)
        biggest = int(st[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0
        ys, xs = np.nonzero(diff)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if len(xs) else None
        rows.append({"batch": batch, "source": name, "file": rel, "twin": False, "small": small, **desc,
                     "visible_px": int(diff.sum()), "visible_bbox": bbox, "biggest_piece": biggest})
    return rows


def add_with_pen(canvas, kind, pen, rng, gen):
    """gen.add_mark with the pen fixed (the H2 set spreads pens evenly)."""
    saved = gen.PEN_P.copy()
    p = np.zeros(len(gen.PEN_NAMES))
    p[gen.PEN_NAMES.index(pen)] = 1.0
    gen.PEN_P[:] = p
    try:
        return gen.add_mark(canvas, kind, rng, _D, gen.FONTS["hold" if SET == "h2" else "train"])
    finally:
        gen.PEN_P[:] = saved


def add_small(canvas, rng, gen, pen):
    """A dot or a speck smaller than the policy's 1.5 mm (longest side under 7 px)."""
    sheet = canvas.sheet
    target, field = gen.pick_target(sheet, rng)
    if target is None:
        target, field = (300.0, 150.0, 400.0, 170.0), "anywhere"
    x0, y0, x1, y1 = target
    bx, by = x1 + rng.uniform(4, 30), y0 + rng.uniform(0, 1) * (y1 - y0)
    size = rng.uniform(0.5, 3.0)
    width = rng.uniform(1.6, 3.2)
    canvas.stroke([[bx, by], [bx + size, by + rng.uniform(-1, 1)]], width, pen, rng)
    return {"kind": "dot", "field": field, "pen": pen, "width": round(float(width), 2)}


def main():
    global OUT
    import sheets as q

    OUT = q.WORK / SET

    count = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    if SET == "val":
        import train

        names = train.val_names()[:count]
    elif SET == "s3":  # more of the same: the next sheets of that pool
        import donors

        taken = set(donors.donor_names("hold", 200))
        pool = sorted((n for n in q.split()["clean_hold"] if n not in taken), key=lambda n: q.h01("wpq-h2|" + n))
        names = pool[900:900 + count]
    elif SET == "s2":  # the second stage's own synthetic set: hold-out pool sheets that are neither H2's nor donors
        import donors

        taken = set(donors.donor_names("hold", 200))
        pool = sorted((n for n in q.split()["clean_hold"] if n not in taken), key=lambda n: q.h01("wpq-h2|" + n))
        names = pool[400:400 + count]
    else:  # hold-out pool, all batches, not a hold-out donor sheet; a fixed hash order
        import donors

        taken = set(donors.donor_names("hold", 200))
        names = sorted((n for n in q.split()["clean_hold"] if n not in taken), key=lambda n: q.h01("wpq-h2|" + n))[:count]
    started = time.perf_counter()
    manifest = []
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "6")), initializer=_init) as pool:
        for rows in pool.map(one, list(enumerate(names)), chunksize=4):
            manifest += rows
    (OUT / "manifest.json").write_bytes(json.dumps(manifest, indent=1).encode("utf-8"))
    print(f"{SET}: {sum(r['twin'] for r in manifest)} twins, {sum(1 for r in manifest if not r['twin'] and not r['small'])} corrections, "
          f"{sum(1 for r in manifest if r.get('small'))} small marks; {time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
