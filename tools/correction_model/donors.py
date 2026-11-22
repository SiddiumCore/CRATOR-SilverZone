"""Real handwriting and real marks cut from the lower part of donor sheets (answer grid: fills, crosses, ticks,
scribbles; bottom boxes and contact box: names, digits, signatures), print left out with the template's picture.
Each piece: its scan pixels (BGR), its ink mask and the paper level around it, to be pasted (multiplied) elsewhere.
Usage: donors.py <train|hold> <count>. Output data/donors_<split>.npz. Everything it writes stays in the work folder."""
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402

LOW_TOP = 545  # page units: below the correction window, its barcodes and their overflowing bars


def donor_names(which, count):
    s = q.split()
    used = set(s["h1"]) | set(s["clean_hold"][:400])  # the first 400 clean hold-out sheets are H2's targets
    pool = [n for n in s["aligned"] if n not in used]
    if which == "train":
        pool = [n for n in pool if q.h01("wpq-split|" + n) < 0.75]
    else:
        pool = [n for n in pool if q.h01("wpq-split|" + n) >= 0.75]
    pool.sort(key=lambda n: q.h01("wpq-donor|" + n))
    return pool[:count]


def pieces(name):
    q.wait_quiet()
    batch = q.batch_of(name)
    m = q.matrix(batch, name)
    scan = cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR)
    full, page_to_full = q.reference_full()
    hgt, wid = scan.shape[:2]
    # the template's picture in scan coordinates (for each scan pixel: the picture's pixel there)
    scan_to_full = page_to_full @ np.linalg.inv(m)
    ref = cv2.warpPerspective(full, scan_to_full, (wid, hgt), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR,
                              borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))
    top = int(max(0, (m @ np.array([0, LOW_TOP, 1.0]))[1] / (m @ np.array([0, LOW_TOP, 1.0]))[2]))
    img = scan[top:].astype(np.int16)
    rf = ref[top:].astype(np.int16)
    b, g, r = img[..., 0], img[..., 1], img[..., 2]
    hi = np.maximum(np.maximum(b, g), r)
    lo = np.minimum(np.minimum(b, g), r)
    red = (r - np.maximum(g, b)) > 30
    ref_print = np.minimum(np.minimum(rf[..., 0], rf[..., 1]), rf[..., 2]) < 215
    ref_print = cv2.dilate(ref_print.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    blue = ((b - r) > 25) & ((b - g) > 5)
    ink = ((hi < 200) | blue) & ~red & ~ref_print
    ink[:, :12] = False
    ink[:, -12:] = False
    ink[-6:] = False
    ink8 = ink.astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(ink8, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 6
    ink = keep[lab]
    grouped = cv2.dilate(ink.astype(np.uint8), np.ones((5, 15), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(grouped, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if w < 6 or h < 6 or w > 320 or h > 90:
            continue
        x0, y0, x1, y1 = max(0, x - 3), max(0, y - 3), min(img.shape[1], x + w + 3), min(img.shape[0], y + h + 3)
        mask = (lab[y0:y1, x0:x1] == i) & ink[y0:y1, x0:x1]
        if mask.sum() < 25:
            continue
        mask = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        patch = scan[top + y0:top + y1, x0:x1].copy()
        around = scan[top + max(0, y0 - 8):top + min(img.shape[0], y1 + 8), max(0, x0 - 8):min(img.shape[1], x1 + 8)].reshape(-1, 3)
        light = around[around.max(axis=1) > 200]
        paper = np.median(light, axis=0) if len(light) > 20 else np.array([240, 240, 240])
        # where it came from: the answer grid (page y < ~1370) or the boxes below
        page_y = (np.linalg.inv(m) @ np.array([x0, top + y0, 1.0]))
        page_y = page_y[1] / page_y[2]
        out.append((patch, mask.astype(np.uint8), paper.astype(np.uint8), int(page_y >= 1370)))
    return name, out


def main():
    which, count = sys.argv[1], int(sys.argv[2])
    names = donor_names(which, count)
    started = time.perf_counter()
    patches, masks, papers, origin, sheet = [], [], [], [], []
    with ProcessPoolExecutor(max_workers=int(os.environ.get("CORRECTION_WORKERS", "6"))) as pool:
        for name, found in pool.map(pieces, names, chunksize=4):
            for p, mk, pa, o in found:
                patches.append(p); masks.append(mk); papers.append(pa); origin.append(o); sheet.append(name)
    obj = np.empty(len(patches), dtype=object)
    obj[:] = patches
    mobj = np.empty(len(masks), dtype=object)
    mobj[:] = masks
    np.savez(q.WORK / "data" / f"donors_{which}.npz", patches=obj, masks=mobj, papers=np.array(papers), origin=np.array(origin),
             sheet=np.array(sheet))
    print(f"{which}: {len(names)} donor sheets, {len(patches)} pieces ({sum(origin)} from the boxes below), "
          f"{time.perf_counter() - started:.1f} s")


if __name__ == "__main__":
    main()
