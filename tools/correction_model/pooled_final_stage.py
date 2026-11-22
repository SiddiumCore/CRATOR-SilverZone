"""Round 3: the shipped second stage: the trees fitted on every labelled sheet, old and fresh pooled (per-mark labels
where there are any), and the threshold the operating rule gives on the pooled out-of-fold scores of the nested
cross-validation (pooled_cross_validate.py's r3_cv_<tag>[suffix]_V<v>.json): the highest recall whose design-weighted precision is at
least r3.TARGET_PRECISION. Writes stage2_final.json (for write_stage2_final.py).
Usage: pooled_final_stage.py <tag> <cv json> [variant] [--negs file.json]. Everything it writes stays in the work folder."""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
import cross_validate as r2  # noqa: E402
import pooled_cross_validate as r3  # noqa: E402
import pooled_curve as r3_curve  # noqa: E402


def main():
    tag, cv_name = sys.argv[1], sys.argv[2]
    variant = int(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else 2
    X, y, sheet_of, sheets = r3.load(tag, variant, [r3.old_source(), r3.fresh_source()])
    if "--synthetic" in sys.argv:  # synthetic marks of s2 (the definition's kinds), weighted
        r2.synthetic_candidates(tag, ["s2"], float(sys.argv[sys.argv.index("--synthetic") + 1]))
    if "--negs" in sys.argv:
        r2.add_negatives(sys.argv[sys.argv.index("--negs") + 1])
    cv = json.loads((q.WORK / cv_name).read_text(encoding="utf-8"))
    lab = r3_curve.labels()
    w_of, _n = r3.design_weights()
    names = sorted(cv)
    thr, rule = r3.rule_threshold(np.asarray([cv[n][0] for n in names]),
                                  np.asarray([r2.positive(lab[n], variant) for n in names]),
                                  np.asarray([w_of.get(n, 1.0) for n in names]))
    model = r2.fit(X, y, np.ones(len(y), bool))
    n_old = sum(1 for n in sheets if sheets[n][2] == "old")
    final = {"models": [model], "threshold": thr, "rule": rule, "variant": variant, "tag": tag, "cv": cv_name,
             "target_precision": r3.TARGET_PRECISION,
             "source": f"the owner's sheets labelled by eye ({n_old:,} of three batches and {len(sheets) - n_old:,} of a "
                       f"fresh set of eight, {int((y >= 0).sum()):,} candidate marks; V{variant}: any handwritten correction, "
                       f"notes included)"}
    (q.WORK / "stage2_final.json").write_bytes(json.dumps(final).encode())
    print(f"final: threshold {thr} ({rule}), {len(sheets)} sheets, {int((y >= 0).sum())} labelled candidates")


if __name__ == "__main__":
    main()
