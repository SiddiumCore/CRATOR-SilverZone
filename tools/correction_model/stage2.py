"""The second stage: labels for candidate marks, a logistic regression on their features (numpy), and the sheet-level
measures. Synthetic labels follow the task master's definition of a correction (22 Nov 2026, late):
  correction: handwritten words / letters / digits anywhere, a letter over print, a strike, a scribble over print,
              a cross or a line through printed text, a circle or box round a printed detail;
  not:        a tick, an underline, a stray line / curve / blot / cross off the text, a dot, background marks.
Usage: stage2.py fit <tag> [real labels...]    -> stage2_<tag>.json (coefficients)
       stage2.py eval <tag> <set> [threshold]  -> sheet-level numbers
Everything it writes stays in the work folder."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402
import gbm  # noqa: E402
import report  # noqa: E402

ALWAYS = {"word_font", "word_real", "letter_font", "letter_real", "overwrite_font", "overwrite_real", "strike", "scribble",
          "circle", "box", "overwrite", "word_above", "word_beside", "letter"}
IF_ON_TEXT = {"cross", "stray_line", "curve", "mark_real"}
NEVER = {"tick", "underline", "dot", "caret"}


def correction_kind(r, touch):
    kind = r.get("kind")
    if kind in ALWAYS:
        return 1
    if kind in IF_ON_TEXT:
        return int(bool(touch.get(r["file"])))
    return 0


def overlap(a, b, pad=4):
    return a[0] < b[0] + b[2] + pad and b[0] - pad < a[0] + a[2] and a[1] < b[1] + b[3] + pad and b[1] - pad < a[1] + a[3]


def synthetic(which, tag):
    """(X, y, file index, files) for a synthetic set's candidates; plus per-file truth."""
    cands = json.loads((q.WORK / f"feat_{which}_{tag}.json").read_text(encoding="utf-8"))
    rows = report.manifest(which)
    touch = json.loads((q.WORK / "data" / f"{which}_touch.json").read_text(encoding="utf-8")) if (q.WORK / "data" / f"{which}_touch.json").exists() else {}
    X, y, fi, files, truth = [], [], [], [], {}
    for r in rows:
        if r["file"] not in cands:
            continue
        files.append(r)
        k = len(files) - 1
        drawn = not r["twin"] and not r.get("small")
        label = correction_kind(r, touch) if drawn else 0
        truth[r["file"]] = label if (drawn and report.clear(r, which)) or not drawn else None
        box = r.get("visible_bbox")
        for rect, ink, ext, colour, feats in cands[r["file"]]:
            on_mark = drawn and box is not None and overlap(rect, box)
            X.append(feats)
            y.append(label if on_mark else 0)
            fi.append(k)
    return np.asarray(X, np.float32), np.asarray(y, np.float32), np.asarray(fi), files, truth


def real_labels(tag, labels_modules):
    """Real candidate marks labelled through eye-labelled marks (review/marks_<t>.json + labels module): C and D
    (handwriting, circles) are corrections except where the module marks a doodle; S, M, F are not."""
    import importlib

    cands = json.loads((q.WORK / f"feat_real_{tag}.json").read_text(encoding="utf-8"))
    X, y, names = [], [], []
    for spec in labels_modules:
        rtag, mod = spec.split(":")
        labels = importlib.import_module(mod).L
        rec = json.loads((q.WORK / "review" / f"marks_{rtag}.json").read_text(encoding="utf-8"))
        for k, (name, marks) in enumerate(rec.items()):
            lab = labels.get(k, "")
            if not lab or name not in cands:
                continue
            names.append(name)
            for rect, ink, ext, colour, feats in cands[name]:
                hits = [lab[min(j, len(lab) - 1)] for j, m in enumerate(marks) if overlap(rect, m["rect"])]
                if not hits:
                    continue  # a candidate nobody looked at: left out
                cls = min(hits, key="CDSMF".index)
                X.append(feats)
                y.append(1.0 if cls in "CD" else 0.0)
    return np.asarray(X, np.float32), np.asarray(y, np.float32), names


def fit(X, y, l2=1e-2, steps=4000, lr=0.1, pos_weight=1.0):
    mean = X.mean(axis=0)
    scale = X.std(axis=0) + 1e-6
    Z = (X - mean) / scale
    w = np.zeros(Z.shape[1], np.float64)
    b = 0.0
    wt = np.where(y > 0.5, pos_weight, 1.0)
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(Z @ w + b)))
        g = (p - y) * wt
        w -= lr * (Z.T @ g / len(y) + l2 * w)
        b -= lr * g.mean()
    return {"mean": mean.tolist(), "scale": scale.tolist(), "coef": w.tolist(), "bias": float(b)}


def score(model, X):
    return gbm.predict(model, X)


def sheet_scores(which, tag, model):
    cands = json.loads((q.WORK / f"feat_{which}_{tag}.json").read_text(encoding="utf-8"))
    out = {}
    for f, marks in cands.items():
        X = np.asarray([m[4] for m in marks], np.float32)
        out[f] = float(score(model, X).max()) if len(X) else 0.0
    return out


def main():
    cmd, tag = sys.argv[1], sys.argv[2]
    if cmd == "fit":
        parts = []
        for which in ("val", "s2", "s3"):
            if (q.WORK / f"feat_{which}_{tag}.json").exists():
                X, y, _fi, _files, _t = synthetic(which, tag)
                parts.append((X, y))
                print(f"{which}: {len(y)} candidates, {int(y.sum())} corrections")
        if len(sys.argv) > 3:
            X, y, names = real_labels(tag, sys.argv[3:])
            parts.append((X, y))
            print(f"real: {len(y)} labelled candidates on {len(names)} sheets, {int(y.sum())} corrections")
        X = np.concatenate([p[0] for p in parts])
        y = np.concatenate([p[1] for p in parts])
        model = gbm.fit(X, y, trees=int(__import__('os').environ.get('CORRECTION_TREES', '200')), depth=3)
        model["threshold"] = 0.5
        (q.WORK / f"stage2_{tag}.json").write_bytes(json.dumps(model).encode())
        p = score(model, X)
        print(f"fit on {len(y)}: train accuracy {np.mean((p >= 0.5) == (y > 0.5)):.3f}")
        return
    which = sys.argv[3]
    model = json.loads((q.WORK / f"stage2_{tag}.json").read_text(encoding="utf-8"))
    thr = float(sys.argv[4]) if len(sys.argv) > 4 else model["threshold"]
    s = sheet_scores(which, tag, model)
    rows = [r for r in report.manifest(which) if r["file"] in s]
    touch = json.loads((q.WORK / "data" / f"{which}_touch.json").read_text(encoding="utf-8")) if (q.WORK / "data" / f"{which}_touch.json").exists() else {}
    groups = defaultdict(list)
    for r in rows:
        if r["twin"]:
            groups["twins (should be 0)"].append(r)
        elif r.get("small"):
            groups["small dots (should be 0)"].append(r)
        elif report.clear(r, which):
            c = correction_kind(r, touch)
            groups[("correction: " if c else "not a correction: ") + r["kind"]].append(r)
    print(f"{which} {tag} threshold {thr}")
    tot = defaultdict(lambda: [0, 0])
    for g in sorted(groups):
        items = groups[g]
        hit = sum(1 for r in items if s[r["file"]] >= thr)
        print(f"  {g:<40} {hit:>5}/{len(items):<5} {100 * hit / len(items):5.1f}%")
        key = "corrections" if g.startswith("correction") else ("twins" if g.startswith("twins") else "not")
        tot[key][0] += hit
        tot[key][1] += len(items)
    for k, (a, b) in tot.items():
        print(f"  ALL {k:<36} {a:>5}/{b:<5} {100 * a / max(1, b):5.1f}%")


if __name__ == "__main__":
    main()
