"""Round 2: the precision / recall curve of a nested CV's out-of-fold sheet scores (r2_cv_<tag>_V<v>.json), on the
labelled sheets and estimated over ALL aligned sheets with the sample design (strata: A = the v4 any-mark finder's
973 sheets, B = today's check's 12 besides, C = the rest, a random sample; each labelled sheet weighted by its
stratum's size over its labelled count), with the share of all sheets marked and the count at 15 lakh sheets.
Usage: curve.py <cv json> <variant> [thresholds,...]. Everything it writes stays in the work folder."""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402
import cross_validate as r2  # noqa: E402

GRID = (0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def weights(names):
    aligned = q.split()["aligned"]
    A = {l.split("\\")[-1] for l in (q.WORK / "p1_v4_marked.txt").read_text().split()}
    today = {}
    for b in q.BATCHES:
        today.update(json.loads((q.WORK / "data" / f"check_{b}.json").read_text(encoding="utf-8")))
    B = {s for s in aligned if today.get(s, {}).get("marked")} - A
    C = set(aligned) - A - B
    lab = set(names)
    w = {}
    for S in (A, B, C):
        n = len(S & lab)
        for s in S & lab:
            w[s] = len(S) / n
    return w, len(aligned)


def curve(cv, v, grid=GRID):
    sheets = {r["file"]: r for r in csv.DictReader(open(q.WORK / "data" / "wpl_v3.csv", newline="", encoding="utf-8-sig"))}
    names = sorted(cv)
    w, total = weights(names)
    s = np.asarray([cv[n][0] for n in names])
    truth = np.asarray([r2.positive(sheets[n]["label"], v) for n in names])
    wt = np.asarray([w[n] for n in names])
    rows = []
    for t in grid:
        pred = s >= t
        tp, fp, fn = int((pred & truth).sum()), int((pred & ~truth).sum()), int((~pred & truth).sum())
        wtp, wmk, wpos = float(wt[pred & truth].sum()), float(wt[pred].sum()), float(wt[truth].sum())
        rows.append({"t": t, "P": tp / max(1, tp + fp), "R": tp / max(1, tp + fn), "tp": tp, "fp": fp, "fn": fn,
                     "Pw": wtp / max(1e-9, wmk), "Rw": wtp / max(1e-9, wpos), "share": wmk / total})
    return rows, float(wt[truth].sum()) / total


def main():
    cv = json.loads((q.WORK / sys.argv[1]).read_text(encoding="utf-8"))
    v = int(sys.argv[2])
    grid = tuple(float(x) for x in sys.argv[3].split(",")) if len(sys.argv) > 3 else GRID
    rows, base = curve(cv, v, grid)
    print(f"{sys.argv[1]} V{v}: base rate {100 * base:.2f}% of all sheets")
    print("  thr   | labelled: P      R      (tp/fp/fn)   | all sheets (est.): P      R      marked   at 15 lakh")
    for r in rows:
        print(f"  {r['t']:.2f}  |  {100 * r['P']:5.1f}% {100 * r['R']:5.1f}% ({r['tp']}/{r['fp']}/{r['fn']})"
              f"{'':<4}| {100 * r['Pw']:5.1f}% {100 * r['Rw']:5.1f}%  {100 * r['share']:5.2f}%  {r['share'] * 1_500_000:9,.0f}")


if __name__ == "__main__":
    main()
