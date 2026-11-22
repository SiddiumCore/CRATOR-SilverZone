"""Workload and recall at an operating point, from WP-L's labels of one half: the share of ALL sheets marked (exact:
the detector runs on every aligned sheet) per batch, and the share of real corrections caught, estimated with the
sample design (stratum A: sheets the any-mark finder v4 marks, all labelled; B: sheets today's check marks besides,
all labelled; C: the rest, a random sample, weighted by its sampling fraction). Two variants: V1 marked = C-correction
+ C-filled, V2 = any C. Usage: workload.py <labels.csv> <marked.json: {sheet: 0/1}> [label for the printout]"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402
import real_labels as wpl  # noqa: E402


def main():
    labels = {k: v for k, v in wpl.load_labels(sys.argv[1]).items() if v != "unsure"}
    marked = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    name = sys.argv[3] if len(sys.argv) > 3 else ""
    aligned = q.split()["aligned"]
    A = {l.split("\\")[-1] for l in (q.WORK / "p1_v4_marked.txt").read_text().split()}
    today = {}
    for b in q.BATCHES:
        today.update(json.loads((q.WORK / "data" / f"check_{b}.json").read_text(encoding="utf-8")))
    B = {s for s in aligned if today.get(s, {}).get("marked")} - A
    C = set(aligned) - A - B
    print(f"{name}: strata A {len(A)}, B {len(B)}, C {len(C)}; labelled here A {len(A & set(labels))}, B {len(B & set(labels))}, C {len(C & set(labels))}")
    for b in q.BATCHES:
        keys = [s for s in aligned if q.batch_of(s) == b]
        m = sum(int(marked.get(s, 0)) for s in keys)
        print(f"  {b}: marked {m}/{len(keys)} = {100 * m / len(keys):.1f}%")
    total = sum(int(marked.get(s, 0)) for s in aligned)
    share = total / len(aligned)
    print(f"  all: marked {total}/{len(aligned)} = {100 * share:.2f}% -> at 15 lakh sheets about {share * 1_500_000:,.0f} to open")
    for v in (1, 2):
        est_pos = est_tp = est_marked_pos = 0.0
        for stratum, S in (("A", A), ("B", B), ("C", C)):
            lab = [s for s in S if s in labels]
            if not lab:
                continue
            weight = len(S) / len(lab)  # labelled share of the stratum (all of A and B in both halves together)
            pos = [s for s in lab if wpl.positive(labels[s], v)]
            tp = [s for s in pos if marked.get(s, 0)]
            est_pos += weight * len(pos)
            est_tp += weight * len(tp)
        mk = [s for s in labels if marked.get(s, 0)]
        prec = sum(1 for s in mk if wpl.positive(labels[s], v)) / max(1, len(mk))
        print(f"  V{v}: corrections caught (estimated over all sheets) {100 * est_tp / max(1, est_pos):.1f}% "
              f"(base rate about {100 * est_pos / len(aligned):.1f}% of sheets); precision on the labelled marked sheets {100 * prec:.1f}%")


if __name__ == "__main__":
    main()
