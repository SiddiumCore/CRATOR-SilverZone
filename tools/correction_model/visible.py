"""For a synthetic set (h1 = an earlier, h2, val): each marked file's visible part (its window crop against its twin's),
outside the areas not looked at (the barcodes, the strip). Writes data/<set>_visible.json {file: {visible_px,
visible_bbox, biggest_piece}}. Usage: visible.py <set>. Everything it writes stays in the work folder."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import cv2, numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)

SET = sys.argv[1] if len(sys.argv) > 1 else "h1"


def root():
    import sheets as q
    return q.H1 if SET == "h1" else q.WORK / SET


def one(group):
    import sheets as q
    from src.generic import printed_check as pc
    cv2.setNumThreads(1)
    twin_file, rows = group
    m = q.matrix(rows[0]["batch"], rows[0]["source"])
    twin = pc.page_crop(cv2.imread(str(root() / twin_file)), m, q.WINDOW)
    out = {}
    for r in rows:
        crop = pc.page_crop(cv2.imread(str(root() / r["file"])), m, q.WINDOW)
        diff = np.abs(crop.astype(np.int16) - twin.astype(np.int16)).max(axis=2) >= 24
        for rect in q.IGNORE_RECTS:
            x0, y0, x1, y1 = pc._box(rect, diff.shape)
            diff[y0:y1, x0:x1] = False
        n, lab, st, _ = cv2.connectedComponentsWithStats(cv2.dilate(diff.astype(np.uint8), np.ones((3, 3), np.uint8)), 8)
        ys, xs = np.nonzero(diff)
        out[r["file"]] = {"visible_px": int(diff.sum()), "biggest_piece": int(st[1:, cv2.CC_STAT_AREA].max()) if n > 1 else 0,
                          "visible_bbox": [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if len(xs) else None}
    return out

if __name__ == "__main__":
    import sheets as q
    man = json.loads((root() / "manifest.json").read_text(encoding="utf-8"))
    groups = {}
    for r in man:
        groups.setdefault(r["source"], {"twin": None, "rows": []})
        if r["twin"]:
            groups[r["source"]]["twin"] = r["file"]
        else:
            groups[r["source"]]["rows"].append(r)
    items = [(g["twin"], g["rows"]) for g in groups.values()]
    res = {}
    with ProcessPoolExecutor(max_workers=2) as pool:
        for o in pool.map(one, items, chunksize=8):
            res.update(o)
    (q.WORK / "data" / f"{SET}_visible.json").write_bytes(json.dumps(res).encode())
    print(len(res), "files")
