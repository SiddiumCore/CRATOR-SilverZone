"""Round 3: the precision / recall curve of pooled_cross_validate.py's out-of-fold sheet scores, design-weighted (every labelled sheet
weighted by its stratum's size over its labelled count), pooled and per source (old three batches, fresh set), with
the share of all aligned sheets marked and that share of 15 lakh; and the threshold the operating rule gives on the
pooled curve. Usage: pooled_curve.py <r3_cv json> [variant]. Everything it writes stays in the work folder."""
import csv
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
import cross_validate as r2  # noqa: E402
import pooled_cross_validate as r3  # noqa: E402

SHOW = (0.02, 0.04, 0.06, 0.08, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)


def labels():
    out = {}
    for src in (r3.old_source(), r3.fresh_source()):
        for path in src["sheets"]:
            for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig")):
                if (r.get("label") or "").strip():
                    out[r["file"]] = r["label"].strip()
    return out


def main():
    cv = json.loads((q.WORK / sys.argv[1]).read_text(encoding="utf-8"))
    v = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    lab = labels()
    w_of, n_aligned = r3.design_weights()
    names = sorted(cv)
    s = np.asarray([cv[n][0] for n in names])
    src = np.asarray([cv[n][2] for n in names])
    truth = np.asarray([r2.positive(lab[n], v) for n in names])
    w = np.asarray([w_of.get(n, 1.0) for n in names])
    thr, rule = r3.rule_threshold(s, truth, w)
    print(f"{sys.argv[1]} V{v}: the operating rule ({rule}) gives threshold {thr}")
    total = n_aligned["old"] + n_aligned["fresh"]
    print("  thr  | pooled: P     R      marked  at 15 lakh | old: P     R      marked | fresh: P     R      marked")
    for t in sorted(set(SHOW) | {thr}):
        cells = []
        for part, n_all in (("all", total), ("old", n_aligned["old"]), ("fresh", n_aligned["fresh"])):
            sel = np.ones(len(names), bool) if part == "all" else src == part
            p, r, wmk = r3.wpr(s[sel], truth[sel], w[sel], t)
            share = wmk / n_all
            cells.append(f"{100 * p:5.1f}% {100 * r:5.1f}% {100 * share:5.2f}%" + (f" {share * 1_500_000:9,.0f}" if part == "all" else ""))
        print(f"  {t:.2f}{'*' if t == thr else ' '}| " + " | ".join(cells))


if __name__ == "__main__":
    main()
