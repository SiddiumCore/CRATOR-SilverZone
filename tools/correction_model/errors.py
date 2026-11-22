"""Round 2: what the nested CV's errors are (out-of-fold sheet scores r2_cv_<tag>_V<v>.json): the PR curve, and for
the sheets marked wrongly the label of the mark that scored highest (WP-L's per-mark kinds). Everything it writes stays in the work folder.
Usage: errors.py <tag> <variant> [suffix]"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
import cross_validate as r2  # noqa: E402


def main():
    tag, v = sys.argv[1], int(sys.argv[2])
    suffix = sys.argv[3] if len(sys.argv) > 3 else ""
    cv = json.loads((q.WORK / f"r2_cv_{tag}{suffix}_V{v}.json").read_text(encoding="utf-8"))
    sheets = {r["file"]: r for r in csv.DictReader(open(q.WORK / "data" / "wpl_v3.csv", newline="", encoding="utf-8-sig"))}
    names = sorted(cv)
    s = np.asarray([cv[n][0] for n in names]); t = np.asarray([cv[n][1] for n in names])
    truth = np.asarray([r2.positive(sheets[n]["label"], v) for n in names])
    print(f"V{v}: {truth.sum()} positive of {len(names)}")
    for thr in (0.02, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        tp, fp, fn, p, r = r2.pr(s, truth, thr)
        print(f"  thr {thr:.2f}: P {p:.3f} R {r:.3f} (tp {tp} fp {fp} fn {fn})")
    pred = s >= t
    fps = [n for n, p_, tr in zip(names, pred, truth) if p_ and not tr]
    fns = [n for n, p_, tr in zip(names, pred, truth) if not p_ and tr]
    print("FP sheets by sheet label:", Counter(sheets[n]["label"] for n in fps).most_common())
    print("FN sheets by sheet label:", Counter(sheets[n]["label"] for n in fns).most_common())
    # kinds of the marks on FP sheets
    kinds = defaultdict(list)
    for r in csv.DictReader(open(q.WORK / "data" / "wpl_marks.csv", newline="", encoding="utf-8-sig")):
        kinds[r["file"]].append((r["kind"], (r.get("on_print") or "").strip()))
    c = Counter()
    for n in fps:
        ks = sorted(set(k for k, _ in kinds.get(n, [])))
        c[" + ".join(ks) or "(no marks shown)"] += 1
    print("FP sheets' mark kinds:", c.most_common(15))
    print("FP sheets' N-stray on_print:", Counter(o for n in fps for k, o in kinds.get(n, []) if k == "N-stray").most_common())
    print("FN:", [(sheets[n]["batch"], sheets[n]["label"], round(cv[n][0], 3), cv[n][1], sorted(set(k for k, _ in kinds.get(n, [])))) for n in fns])


if __name__ == "__main__":
    main()
