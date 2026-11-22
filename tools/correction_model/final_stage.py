"""Round 2: the shipped second stage: the trees fitted on every labelled sheet (per-mark labels), the threshold by the
same rule as inside the nested CV (5-fold CV over all sheets: the highest threshold whose recall reaches the target,
else the best F2). Writes stage2_final.json (for write_stage2_final.py). Usage: final_stage.py <tag> <marks labels.csv>
<sheet labels.csv> [variant]"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)
import cross_validate as r2  # noqa: E402


def main():
    tag, marks_labels, sheet_labels = sys.argv[1], sys.argv[2], sys.argv[3]
    variant = int(sys.argv[4]) if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else 1
    X, y, sheet_of, sheets = r2.load(tag, marks_labels, sheet_labels, variant)
    r2.extras(tag)
    names = sorted(sheets)
    truth_of = {n: r2.positive(sheets[n][0], variant) for n in names}
    thr, rule = r2.choose_threshold(X, y, sheet_of, names, truth_of, sheets, 7)
    model = r2.fit(X, y, np.ones(len(y), bool))
    (q.WORK / "stage2_final.json").write_bytes(json.dumps({"models": [model], "threshold": thr, "rule": rule,
                                                           "variant": variant, "tag": tag,
                                                           "extras": " ".join(sys.argv[5:]),
                                                           "source": f"the owner's sheets labelled mark by mark ({len(names):,} sheets, "
                                                                     f"{int((y >= 0).sum()):,} candidate marks; V{variant}"
                                                                     + (": any handwritten correction, notes included)" if variant == 2 else
                                                                        ": notes not counted)")}).encode())
    print(f"final: threshold {thr} ({rule}), {int((y >= 0).sum())} labelled candidates")


if __name__ == "__main__":
    main()
