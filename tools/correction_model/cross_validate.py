"""Round 2: the second stage on per-mark labels, measured by nested 5-fold cross-validation over all labelled sheets.
Inputs: feat_real_<tag>.json (candidates of every aligned sheet, features), marks/marks.csv (the numbered marks WP-L
labelled), WP-L's per-mark labels (CSV: batch?, file, mark, kind ...) and sheet labels (CSV: file, label ...).
A candidate's label: its mark's kind (C... = correction, N... = not); a candidate on a sheet whose label is N is not a
correction (whether its mark was shown or not); the others are left out of training. Sheet truth: the sheet
labels. Outer folds by sheet, stratified by batch; inside each, 5 inner folds choose the threshold: the highest one
whose inner recall reaches the target (else the one with the best F2), then the model is fitted on the whole outer
training part and applied to the outer test part.
Usage: cross_validate.py <tag> <marks labels.csv> <sheet labels.csv> [variant 1|2] [--synthetic <weight> <feature tag> <sets,>] [--negs <file.json>]   Everything it writes stays in the work folder."""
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

TARGET_RECALL = 0.97


def positive(label, variant):
    label = (label or "").strip()
    if not label.startswith("C"):
        return False
    return variant == 2 or not label.startswith("C-note")


def overlap(a, b, pad=2):
    return a[0] < b[0] + b[2] + pad and b[0] - pad < a[0] + a[2] and a[1] < b[1] + b[3] + pad and b[1] - pad < a[1] + a[3]


def load(tag, marks_labels, sheet_labels, variant):
    cands = json.loads((q.WORK / f"feat_real_{tag}.json").read_text(encoding="utf-8"))
    sheets = {}
    for r in csv.DictReader(open(sheet_labels, newline="", encoding="utf-8-sig")):
        lab = (r.get("label") or "").strip()
        if lab and lab != "unsure":
            sheets[r["file"]] = (lab, (r.get("on_print") or "").strip(), r.get("batch") or q.batch_of(r["file"]))
    shown = defaultdict(list)  # file -> [(mark id, rect)]
    for r in csv.DictReader(open(q.WORK / "marks" / "marks.csv", newline="", encoding="utf-8")):
        if r["mark"] != "-":
            shown[r["file"]].append((r["mark"], [int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])]))
    kinds = {}
    for r in csv.DictReader(open(marks_labels, newline="", encoding="utf-8-sig")):
        kinds[(r["file"], str(r["mark"]).strip())] = (r.get("kind") or r.get("label") or "").strip()
    reader = json.loads((q.WORK / os.environ["CORRECTION_READER"]).read_text(encoding="utf-8")) if os.environ.get("CORRECTION_READER") else None
    X, y, sheet_of, known = [], [], [], []
    for f, (lab, on, batch) in sheets.items():
        for k, (rect, _ink, _ext, _colour, feats) in enumerate(cands.get(f, [])):
            if reader is not None:  # the handwriting reader's features of the same candidate (reader_features.py)
                rrect, rfeats = reader[f][k]
                assert list(rrect) == list(rect), (f, k)
                feats = list(feats) + list(rfeats)
            label = None
            ids = [m for m, rr in shown.get(f, []) if overlap(rect, rr)]
            ks = [kinds[(f, m)] for m in ids if (f, m) in kinds]
            if ks:
                label = 1.0 if any(positive(k, variant) for k in ks) else 0.0
            elif lab.startswith("N"):  # a sheet without a correction: none of its marks is one
                label = 0.0
            X.append(feats)
            y.append(-1.0 if label is None else label)
            sheet_of.append(f)
    return np.asarray(X, np.float32), np.asarray(y, np.float32), np.asarray(sheet_of), sheets


def sheet_scores(model, X, sheet_of, names):
    p = gbm.predict(model, X) if len(X) else np.zeros(0)
    best = defaultdict(float)
    for s, v in zip(sheet_of, p):
        best[s] = max(best[s], float(v))
    return np.asarray([best.get(n, 0.0) for n in names])


def pr(scores, truth, thr):
    pred = scores >= thr
    tp = int((pred & truth).sum()); fp = int((pred & ~truth).sum()); fn = int((~pred & truth).sum())
    return tp, fp, fn, tp / max(1, tp + fp), tp / max(1, tp + fn)


def folds(names, sheets, k, seed):
    rng = np.random.default_rng(seed)
    out = {}
    by_batch = defaultdict(list)
    for n in names:
        by_batch[sheets[n][2]].append(n)
    for b, ns in sorted(by_batch.items()):
        ns = sorted(ns)
        rng.shuffle(ns)
        for i, n in enumerate(ns):
            out[n] = i % k
    return out


SYN = {}  # synthetic candidates always added to training (--synthetic): X, y, weight


def synthetic_candidates(tag, sets, weight):
    """Candidates of synthetic sets with labels by the round-2 definition: a drawn mark of an always-correction kind
    (words, letters, overwrites, strikes, scribbles, circles, boxes) is one; a tick, underline, dot or caret is not;
    the kinds that depend on how they touch the print (cross, stray line, curve, transplanted mark) are left out
    when they touch it and are not corrections when they do not; every other candidate is not one."""
    import report
    import stage2

    Xs, ys = [], []
    for which in sets:
        cands = json.loads((q.WORK / f"feat_{which}_{tag}.json").read_text(encoding="utf-8"))
        touch = json.loads((q.WORK / "data" / f"{which}_touch.json").read_text(encoding="utf-8"))
        for r in report.manifest(which):
            if r["file"] not in cands:
                continue
            drawn = not r["twin"] and not r.get("small")
            kind = r.get("kind")
            box = r.get("visible_bbox")
            for rect, _ink, _ext, _colour, feats in cands[r["file"]]:
                on_mark = drawn and box is not None and stage2.overlap(rect, box)
                if not on_mark:
                    label = 0.0
                elif kind in stage2.ALWAYS:
                    label = 1.0 if report.clear(r, which) else -1.0
                elif kind in stage2.IF_ON_TEXT:
                    label = -1.0 if touch.get(r["file"]) else 0.0
                else:
                    label = 0.0
                Xs.append(feats)
                ys.append(label)
    X, y = np.asarray(Xs, np.float32), np.asarray(ys, np.float32)
    keep = y >= 0
    SYN.update(X=X[keep], y=y[keep], w=np.full(int(keep.sum()), weight, np.float32))
    print(f"synthetic: {int(keep.sum())} candidates ({int(y[keep].sum())} corrections), weight {weight}", flush=True)


def add_negatives(path, weight=1.0):
    """Candidates of changed clean scans (changed_scans.py): all "not a correction", always in training."""
    cands = json.loads((q.WORK / path).read_text(encoding="utf-8"))
    X = np.asarray([c[4] for v in cands.values() for c in v], np.float32)
    y = np.zeros(len(X), np.float32)
    w = np.full(len(X), weight, np.float32)
    if SYN:
        SYN.update(X=np.concatenate([SYN["X"], X]), y=np.concatenate([SYN["y"], y]), w=np.concatenate([SYN["w"], w]))
    else:
        SYN.update(X=X, y=y, w=w)
    print(f"negatives of changed scans: {len(X)} candidates ({len(cands)} sheets)", flush=True)


def extras(tag):
    """The training additions named on the command line (--synthetic <weight> <feature tag> <sets,>, --negs <file>)."""
    if "--synthetic" in sys.argv:
        i = sys.argv.index("--synthetic")
        synthetic_candidates(sys.argv[i + 2], sys.argv[i + 3].split(","), float(sys.argv[i + 1]))
    if "--negs" in sys.argv:
        add_negatives(sys.argv[sys.argv.index("--negs") + 1])


def fit(X, y, mask):
    keep = mask & (y >= 0)
    if SYN:
        return gbm.fit(np.concatenate([X[keep], SYN["X"]]), np.concatenate([y[keep], SYN["y"]]),
                       np.concatenate([np.ones(int(keep.sum()), np.float32), SYN["w"]]), trees=200, depth=3)
    return gbm.fit(X[keep], y[keep], trees=200, depth=3)


def choose_threshold(X, y, sheet_of, names, truth_of, sheets, seed):
    """Inner 5-fold CV over ``names``: the highest threshold whose recall reaches TARGET_RECALL, else the best F2."""
    inner = folds(names, sheets, 5, seed)
    scores = np.zeros(len(names))
    for k in range(5):
        train = {n for n in names if inner[n] != k}
        model = fit(X, y, np.isin(sheet_of, list(train)))
        test = [n for n in names if inner[n] == k]
        idx = [names.index(n) for n in test]
        scores[idx] = sheet_scores(model, X[np.isin(sheet_of, test)], sheet_of[np.isin(sheet_of, test)], test)
    truth = np.asarray([truth_of[n] for n in names])
    grid = np.round(np.arange(0.02, 0.99, 0.02), 2)
    ok = [t for t in grid if pr(scores, truth, t)[4] >= TARGET_RECALL]
    if ok:
        return float(max(ok)), "recall"
    f2 = []
    for t in grid:
        _tp, _fp, _fn, p, r = pr(scores, truth, t)
        f2.append(5 * p * r / max(1e-9, 4 * p + r))
    return float(grid[int(np.argmax(f2))]), "F2"


def main():
    tag, marks_labels, sheet_labels = sys.argv[1], sys.argv[2], sys.argv[3]
    variant = int(sys.argv[4]) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else 1
    X, y, sheet_of, sheets = load(tag, marks_labels, sheet_labels, variant)
    extras(tag)
    names = sorted(sheets)
    truth_of = {n: positive(sheets[n][0], variant) for n in names}
    print(f"V{variant}: {len(names)} sheets ({sum(truth_of.values())} with a correction), {len(y)} candidates "
          f"({int((y == 1).sum())} corrections, {int((y == 0).sum())} not, {int((y < 0).sum())} unlabelled)", flush=True)
    outer = folds(names, sheets, 5, 11)
    all_scores, all_thr = np.zeros(len(names)), np.zeros(len(names))
    for k in range(5):
        train = [n for n in names if outer[n] != k]
        test = [n for n in names if outer[n] == k]
        thr, rule = choose_threshold(X, y, sheet_of, train, truth_of, sheets, 100 + k)
        model = fit(X, y, np.isin(sheet_of, train))
        m = np.isin(sheet_of, test)
        idx = [names.index(n) for n in test]
        all_scores[idx] = sheet_scores(model, X[m], sheet_of[m], test)
        all_thr[idx] = thr
        truth = np.asarray([truth_of[n] for n in test])
        tp, fp, fn, p, r = pr(all_scores[idx], truth, thr)
        print(f"  outer fold {k}: threshold {thr} ({rule}); precision {p:.3f} recall {r:.3f} (tp {tp} fp {fp} fn {fn})", flush=True)
    truth = np.asarray([truth_of[n] for n in names])
    pred = all_scores >= all_thr
    tp = int((pred & truth).sum()); fp = int((pred & ~truth).sum()); fn = int((~pred & truth).sum())
    print(f"NESTED CV V{variant}: precision {tp / max(1, tp + fp):.3f} recall {tp / max(1, tp + fn):.3f} (tp {tp} fp {fp} fn {fn}) "
          f"thresholds {sorted(set(all_thr.tolist()))}")
    suffix = os.environ.get("CORRECTION_SUFFIX", "")
    (q.WORK / f"r2_cv_{tag}{suffix}_V{variant}.json").write_bytes(json.dumps({n: [float(s), float(t)] for n, s, t in zip(names, all_scores, all_thr)}).encode())


if __name__ == "__main__":
    main()
