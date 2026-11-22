"""Round 3: the second stage on the old and the fresh labelled sheets pooled, measured by nested 5-fold
cross-validation by sheet (outer folds stratified by batch), with the operating rule fixed before the clean test:
the threshold giving the highest recall whose (design-weighted) precision is at least TARGET_PRECISION, chosen inside
each fold by 5 inner folds. Variant V2 (any correction, notes included) unless asked.

Inputs per source: candidates with features (feat_<source>_<tag>.json), sheet labels, the numbered marks shown to
the labellers and their per-mark kinds (if there are any yet), and the sample design's weights. A candidate's label:
on a sheet without a correction, not one; on a sheet with one, its mark's kind (overlap with a labelled mark), else
left out of training. Usage: pooled_cross_validate.py <tag> [variant] [--negs file.json] [--no-fresh-marks]. Everything it writes stays in the work folder."""
import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gbm  # noqa: E402
import sheets as q  # noqa: E402
import cross_validate as r2  # noqa: E402

TARGET_PRECISION = 0.85
GRID = np.round(np.concatenate([np.arange(0.02, 0.2, 0.01), np.arange(0.2, 0.99, 0.02)]), 3)
WPM = q.FRESH_DESIGN


def old_source():
    return {"name": "old", "feat": "real", "sheets": [HERE / "data" / "wpl_v3.csv"], "marks": q.WORK / "marks" / "marks.csv",
            "mark_labels": q.WORK / "data" / "wpl_marks.csv"}


def fresh_source():
    """WP-M's final labels of the fresh set (23 Nov): sheets (v2 + addon) and marks, copied into data/."""
    return {"name": "fresh", "feat": "fresh", "sheets": [HERE / "data" / "wpm_labels_fresh_v2.csv", q.WORK / "data" / "wpm_labels_fresh_addon.csv"],
            "marks": q.WORK / "marks_fresh" / "marks.csv", "mark_labels": q.WORK / "data" / "wpm_marks_fresh.csv"}


def design_weights():
    """Each labelled sheet's weight: its stratum's size over its labelled count (old: A = v4 any-mark, B = today's
    check besides, C = the rest; fresh: WP-M's union of detectors' marks, and the random sample of the rest per
    batch). Also the number of aligned sheets per source."""
    w = {}
    import r2_curve

    old_names = [r["file"] for r in csv.DictReader(open(q.WORK / "data" / "wpl_v3.csv", newline="", encoding="utf-8-sig"))]
    ow, n_old = r2_curve.weights(old_names)
    w.update(ow)
    counts = json.loads((WPM / "set_counts.json").read_text(encoding="utf-8"))
    for r in csv.DictReader(open(WPM / "membership.csv", newline="", encoding="utf-8-sig")):
        b = r["batch"]
        w[r["file"]] = 1.0 if r["set"] == "union" else counts["pool"][b] / max(1, counts["sample"][b])
    for r in csv.DictReader(open(WPM / "labels_fresh_addon.csv", newline="", encoding="utf-8-sig")):
        w.setdefault(r["file"], 1.0)
    n_fresh = sum(v for b, v in counts["aligned"].items() if b != "YBDL005")
    return w, {"old": n_old, "fresh": n_fresh}


def load_source(src, tag, variant):
    cands = json.loads((q.WORK / f"feat_{src['feat']}_{tag}.json").read_text(encoding="utf-8"))
    sheets = {}
    for path in src["sheets"]:
        for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig")):
            lab = (r.get("label") or "").strip()
            if lab and lab != "unsure" and r["file"] in cands:
                sheets[r["file"]] = (lab, r.get("batch") or q.batch_of(r["file"]), src["name"])
    shown = defaultdict(list)
    if src["marks"] and Path(src["marks"]).exists():
        for r in csv.DictReader(open(src["marks"], newline="", encoding="utf-8")):
            if r["mark"] != "-":
                shown[r["file"]].append((r["mark"], [int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])]))
    kinds = {}
    if src["mark_labels"] and Path(src["mark_labels"]).exists():
        for r in csv.DictReader(open(src["mark_labels"], newline="", encoding="utf-8-sig")):
            kinds[(r["file"], str(r["mark"]).strip())] = (r.get("kind") or r.get("label") or "").strip()
    X, y, sheet_of = [], [], []
    for f, (lab, batch, _s) in sheets.items():
        for rect, _ink, _ext, _colour, feats in cands.get(f, []):
            label = None
            if lab.startswith("N"):
                label = 0.0
            else:
                ks = [kinds[(f, m)] for m, rr in shown.get(f, []) if r2.overlap(rect, rr) and (f, m) in kinds]
                if ks:
                    label = 1.0 if any(r2.positive(k, variant) for k in ks) else 0.0
            X.append(feats)
            y.append(-1.0 if label is None else label)
            sheet_of.append(f)
    return X, y, sheet_of, sheets


def load(tag, variant, sources):
    X, y, sheet_of, sheets = [], [], [], {}
    for src in sources:
        a, b, c, d = load_source(src, tag, variant)
        X += a
        y += b
        sheet_of += c
        sheets.update(d)
    return np.asarray(X, np.float32), np.asarray(y, np.float32), np.asarray(sheet_of), sheets


def wpr(scores, truth, w, thr):
    pred = scores >= thr
    wtp, wmk, wpos = float(w[pred & truth].sum()), float(w[pred].sum()), float(w[truth].sum())
    return wtp / max(1e-9, wmk), wtp / max(1e-9, wpos), wmk


def rule_threshold(scores, truth, w):
    """The lowest threshold (highest recall) whose weighted precision is at least TARGET_PRECISION and stays so for
    the next two grid steps (one lucky step is not a plateau); else the threshold of the highest precision."""
    ps = [wpr(scores, truth, w, t)[0] for t in GRID]
    for i, t in enumerate(GRID):
        if all(p >= TARGET_PRECISION for p in ps[i:i + 3]):
            return float(t), "P>=%.2f" % TARGET_PRECISION
    return float(GRID[int(np.argmax(ps))]), "max P"


def sheet_scores(model, X, sheet_of, names):
    return r2.sheet_scores(model, X, sheet_of, names)


def choose(X, y, sheet_of, names, truth_of, weight_of, sheets, seed):
    inner = r2.folds(names, {n: (None, None, sheets[n][1]) for n in names}, 5, seed)
    scores = np.zeros(len(names))
    index = {n: i for i, n in enumerate(names)}
    for k in range(5):
        train = [n for n in names if inner[n] != k]
        test = [n for n in names if inner[n] == k]
        model = r2.fit(X, y, np.isin(sheet_of, train))
        m = np.isin(sheet_of, test)
        scores[[index[n] for n in test]] = sheet_scores(model, X[m], sheet_of[m], test)
    truth = np.asarray([truth_of[n] for n in names])
    w = np.asarray([weight_of[n] for n in names])
    return rule_threshold(scores, truth, w)


def main():
    tag = sys.argv[1]
    variant = int(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else 2
    sources = [old_source()] + ([] if "--old-only" in sys.argv else [fresh_source()])
    X, y, sheet_of, sheets = load(tag, variant, sources)
    if "--synthetic" in sys.argv:  # synthetic marks of s2 (the definition's kinds), weighted
        r2.synthetic_candidates(tag, ["s2"], float(sys.argv[sys.argv.index("--synthetic") + 1]))
    if "--negs" in sys.argv:
        r2.add_negatives(sys.argv[sys.argv.index("--negs") + 1])
    weight_of, _n = design_weights()
    names = sorted(sheets)
    truth_of = {n: r2.positive(sheets[n][0], variant) for n in names}
    for n in names:
        weight_of.setdefault(n, 1.0)
    print(f"V{variant}: {len(names)} sheets ({sum(truth_of.values())} with a correction; old "
          f"{sum(1 for n in names if sheets[n][2] == 'old')}, fresh {sum(1 for n in names if sheets[n][2] == 'fresh')}), "
          f"{len(y)} candidates ({int((y == 1).sum())} corrections, {int((y == 0).sum())} not, {int((y < 0).sum())} unlabelled)", flush=True)
    outer = r2.folds(names, {n: (None, None, sheets[n][1]) for n in names}, 5, 11)
    scores, thrs = np.zeros(len(names)), np.zeros(len(names))
    index = {n: i for i, n in enumerate(names)}
    for k in range(5):
        train = [n for n in names if outer[n] != k]
        test = [n for n in names if outer[n] == k]
        thr, rule = choose(X, y, sheet_of, train, truth_of, weight_of, sheets, 100 + k)
        model = r2.fit(X, y, np.isin(sheet_of, train))
        m = np.isin(sheet_of, test)
        idx = [index[n] for n in test]
        scores[idx] = sheet_scores(model, X[m], sheet_of[m], test)
        thrs[idx] = thr
        print(f"  outer fold {k}: threshold {thr} ({rule})", flush=True)
    truth = np.asarray([truth_of[n] for n in names])
    w = np.asarray([weight_of[n] for n in names])
    pred = scores >= thrs
    for part in ("all", "old", "fresh"):
        sel = np.asarray([part == "all" or sheets[n][2] == part for n in names])
        tp = int((pred & truth & sel).sum()); fp = int((pred & ~truth & sel).sum()); fn = int((~pred & truth & sel).sum())
        wp = float(w[pred & truth & sel].sum()) / max(1e-9, float(w[pred & sel].sum()))
        wr = float(w[pred & truth & sel].sum()) / max(1e-9, float(w[truth & sel].sum()))
        print(f"NESTED CV V{variant} {part}: precision {tp / max(1, tp + fp):.3f} recall {tp / max(1, tp + fn):.3f} "
              f"(tp {tp} fp {fp} fn {fn}); design-weighted {wp:.3f} / {wr:.3f}")
    suffix = os.environ.get("CORRECTION_SUFFIX", "")
    (q.WORK / f"r3_cv_{tag}{suffix}_V{variant}.json").write_bytes(json.dumps(
        {n: [float(s), float(t), sheets[n][2]] for n, s, t in zip(names, scores, thrs)}).encode())


if __name__ == "__main__":
    main()
