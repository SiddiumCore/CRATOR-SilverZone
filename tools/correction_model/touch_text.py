"""For a synthetic set: does each drawn mark's visible part cross this sheet's printed text (the twin's strong ink in
the print boxes, widened 1 px, at least 6 px shared)? Writes data/<set>_touch.json {file: bool}. Usage: touch_text.py
<set>. Everything it writes stays in the work folder."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
SET = sys.argv[1] if len(sys.argv) > 1 else "val"


def root():
    import sheets as q

    return q.H1 if SET == "h1" else q.WORK / SET


def one(group):
    import sheets as q
    from src.generic import correction_marks as cm
    from src.generic import printed_check as pc

    cv2.setNumThreads(1)
    q.wait_quiet()
    twin_file, rows = group
    m = q.matrix(rows[0]["batch"], rows[0]["source"])
    twin = pc.page_crop(cv2.imread(str(root() / twin_file)), m, q.WINDOW)
    tb, tg, tr = cv2.split(twin)
    low = cv2.min(cv2.min(tb, tg), tr)
    text = np.zeros(low.shape, np.uint8)
    for rect in q.VALUE_RECTS:
        x0, y0, x1, y1 = cm._box(rect, low.shape)
        text[y0:y1, x0:x1] = low[y0:y1, x0:x1] < 120
    text = cv2.dilate(text, np.ones((3, 3), np.uint8)) > 0
    out = {}
    for r in rows:
        crop = pc.page_crop(cv2.imread(str(root() / r["file"])), m, q.WINDOW)
        diff = np.abs(crop.astype(np.int16) - twin.astype(np.int16)).max(axis=2) >= 24
        out[r["file"]] = bool((diff & text).sum() >= 6)
    return out


if __name__ == "__main__":
    man = json.loads((root() / "manifest.json").read_text(encoding="utf-8"))
    groups = {}
    for r in man:
        g = groups.setdefault(r["source"], {"twin": None, "rows": []})
        if r["twin"]:
            g["twin"] = r["file"]
        else:
            g["rows"].append(r)
    res = {}
    with ProcessPoolExecutor(max_workers=4) as pool:
        for o in pool.map(one, [(g["twin"], g["rows"]) for g in groups.values()], chunksize=8):
            res.update(o)
    import sheets as q

    (q.WORK / "data" / f"{SET}_touch.json").write_bytes(json.dumps(res).encode())
    print(SET, len(res), "files,", sum(res.values()), "cross the printed text")
