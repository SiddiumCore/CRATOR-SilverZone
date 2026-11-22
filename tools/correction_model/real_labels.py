"""WP-L's blind labels: tune the second stage on half 1, measure on half 2.
labels file: CSV with a sheet column (file name, with or without its batch folder) and a label column (C-correction,
C-filled, C-note, N-..., unsure). Two variants: V1 marked = C-correction + C-filled; V2 marked = any C.
Usage: real_labels.py fit <half1.csv> <tag>        refit with half 1 (5-fold CV for the threshold) -> stage2_<tag>_wpl.json
       real_labels.py measure <half2.csv> <model json> [threshold]
Everything it writes stays in the work folder."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gbm  # noqa: E402
import sheets as q  # noqa: E402
import stage2  # noqa: E402

FEAT = __import__("os").environ.get("CORRECTION_FEAT", "v4")


def load_labels(path):
    out = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        keys = {k.lower().strip(): v for k, v in r.items()}
        sheet = keys.get("sheet") or keys.get("file") or keys.get("name") or keys.get("image")
        label = (keys.get("label") or "").strip()
        if not sheet or not label:
            continue
        sheet = sheet.replace("/", "\\").split("\\")[-1]
        out[sheet] = label
    return out


def positive(label, variant):
    if label.startswith("C-"):
        return label in ("C-correction", "C-filled") if variant == 1 else True
    return False


def candidates():
    return json.loads((q.WORK / f"feat_real_{FEAT}.json").read_text(encoding="utf-8"))


def sheet_score(model, cands, sheet):
    marks = cands.get(sheet, [])
    if not marks:
        return 0.0
    return float(gbm.predict(model, np.asarray([m[4] for m in marks], np.float32)).max())


def training_rows(labels, cands, model, variant):
    """Real rows from labelled sheets: every candidate of an N sheet is a non-correction; on a positive sheet the
    candidate the current model scores highest is the correction (the others are left out)."""
    X, y = [], []
    for sheet, label in labels.items():
        if label == "unsure" or sheet not in cands or not cands[sheet]:
            continue
        feats = np.asarray([m[4] for m in cands[sheet]], np.float32)
        if positive(label, variant):
            import os

            if os.environ.get("CORRECTION_MIL") == "all":  # every candidate of a C sheet counts as the correction
                X.extend(feats); y.extend([1.0] * len(feats))
            else:
                k = int(np.argmax(gbm.predict(model, feats)))
                X.append(feats[k]); y.append(1.0)
        elif label.startswith("N"):
            X.extend(feats); y.extend([0.0] * len(feats))
    return np.asarray(X, np.float32), np.asarray(y, np.float32)


def base_rows():
    parts = []
    for which in ("val", "s2", "s3"):
        X, y, _fi, _files, _t = stage2.synthetic(which, FEAT)
        parts.append((X, y))
    if (q.WORK / "labels_r4.py").exists():  # marks looked at by eye (review/marks_r4.json + labels_r4.py), if any
        X, y, _names = stage2.real_labels(FEAT, ["r4:labels_r4"])
        parts.append((X, y))
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def pr(scores, labels, variant, thr):
    tp = fp = fn = tn = 0
    for s, lab in zip(scores, labels):
        pos, pred = positive(lab, variant), s >= thr
        tp += pos and pred
        fp += (not pos) and pred
        fn += pos and not pred
        tn += (not pos) and not pred
    return tp, fp, fn, tn


def fit(path, tag, variant=1, real_weight=None):
    import os

    real_weight = float(os.environ.get("CORRECTION_RW", "3")) if real_weight is None else real_weight
    synthetic_weight = 0.0 if os.environ.get("CORRECTION_NOSYN") else 1.0
    labels = {k: v for k, v in load_labels(path).items() if v != "unsure"}
    cands = candidates()
    current = json.loads((q.WORK / f"stage2_{FEAT}.json").read_text(encoding="utf-8"))
    BX, By = base_rows()
    sheets = sorted(labels)
    rng = np.random.default_rng(7)
    fold = {s: int(f) for s, f in zip(sheets, rng.integers(0, 5, len(sheets)))}
    cv_scores = {}
    for k in range(5):
        train = {s: labels[s] for s in sheets if fold[s] != k}
        RX, Ry = training_rows(train, cands, current, variant)
        model = gbm.fit(np.concatenate([BX, RX]), np.concatenate([By, Ry]),
                        w=np.concatenate([np.full(len(By), synthetic_weight), np.full(len(Ry), real_weight)]), trees=200, depth=3)
        for s in sheets:
            if fold[s] == k:
                cv_scores[s] = sheet_score(model, cands, s)
    scores = [cv_scores[s] for s in sheets]
    labs = [labels[s] for s in sheets]
    (q.WORK / f"cv_{tag}.json").write_bytes(json.dumps(cv_scores).encode())
    print(f"half 1: {len(sheets)} sheets labelled: {Counter(l.split('-')[0] if l != 'unsure' else l for l in labs)}")
    best = None
    for thr in np.arange(0.05, 0.96, 0.05):
        for v in (1, 2):
            tp, fp, fn, tn = pr(scores, labs, v, thr)
            prec, rec = tp / max(1, tp + fp), tp / max(1, tp + fn)
            if v == variant:
                print(f"  CV thr {thr:.2f} V{v}: precision {prec:.3f} recall {rec:.3f} (tp {tp} fp {fp} fn {fn})")
                if rec >= 0.97 and (best is None or prec > best[1]):
                    best = (float(thr), prec, rec)
    RX, Ry = training_rows(labels, cands, current, variant)
    model = gbm.fit(np.concatenate([BX, RX]), np.concatenate([By, Ry]),
                    w=np.concatenate([np.full(len(By), synthetic_weight), np.full(len(Ry), real_weight)]), trees=200, depth=3)
    model["threshold"] = best[0] if best else 0.5
    model["cv"] = {"threshold": model["threshold"], "precision": best[1] if best else None, "recall": best[2] if best else None}
    (q.WORK / f"stage2_{tag}.json").write_bytes(json.dumps(model).encode())
    print(f"chosen threshold {model['threshold']} (CV precision / recall {model['cv']}) -> stage2_{tag}.json")


def measure(path, model_path, thr=None, exclude=()):
    labels = {k: v for k, v in load_labels(path).items() if v != "unsure" and k not in exclude}
    cands = candidates()
    model = json.loads(Path(model_path).read_text(encoding="utf-8"))
    thr = model.get("threshold", 0.5) if thr is None else thr
    sheets = sorted(labels)
    scores = [sheet_score(model, cands, s) for s in sheets]
    labs = [labels[s] for s in sheets]
    for v in (1, 2):
        tp, fp, fn, tn = pr(scores, labs, v, thr)
        print(f"V{v} thr {thr}: {len(sheets)} sheets: precision {tp / max(1, tp + fp):.3f} recall {tp / max(1, tp + fn):.3f} "
              f"(tp {tp} fp {fp} fn {fn} tn {tn})")
    return dict(zip(sheets, scores))


if __name__ == "__main__":
    if sys.argv[1] == "fit":
        fit(sys.argv[2], sys.argv[3])
    else:
        measure(sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else None)


def others(path, exclude=()):
    """Today's check and the any-mark policy (P1) on the same labels."""
    import policy_eval as pe

    labels = {k: v for k, v in load_labels(path).items() if v != "unsure" and k not in exclude}
    today = {}
    for b in q.BATCHES:
        today.update(json.loads((q.WORK / "data" / f"check_{b}.json").read_text(encoding="utf-8")))
    res4 = json.loads((q.WORK / "res_real_v4.json").read_text(encoding="utf-8"))
    res5 = json.loads((q.WORK / "res_real_v5.json").read_text(encoding="utf-8"))
    sheets = sorted(labels)
    labs = [labels[s] for s in sheets]
    for name, marked in (("today's check", lambda s: bool(today.get(s, {}).get("marked"))),
                         ("P1 v4 (0.5)", lambda s: s in res4 and pe.marked(res4[s], 0.5, "P1")),
                         ("P1 v5 (0.4)", lambda s: s in res5 and pe.marked(res5[s], 0.4, "P1"))):
        scores = [1.0 if marked(s) else 0.0 for s in sheets]
        for v in (1, 2):
            tp, fp, fn, tn = pr(scores, labs, v, 0.5)
            print(f"{name:<14} V{v}: precision {tp / max(1, tp + fp):.3f} recall {tp / max(1, tp + fn):.3f} (tp {tp} fp {fp} fn {fn} tn {tn})")
