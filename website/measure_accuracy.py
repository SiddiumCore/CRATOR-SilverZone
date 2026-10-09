"""Bubble, roll number and barcode accuracy on the 300 synthetic test scans, against what each sheet really has.

    python website/measure_accuracy.py      (after website/make_batch.py; CRATOR development Python)

Reads website/.test-runtime/visual-demo/scans-300 with the demo's "Final Exam 2026" template (4 workers,
standard light-mark setting) exactly as a normal run does, then compares every answer, roll number, set
and barcode with scans-300-truth.json. A value counts as flagged when CRATOR raised an issue for it.
Writes website/accuracy.json; the Home page quotes it.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "website/.test-runtime/visual-demo"
BATCH = WORK / "scans-300"
TRUTH = WORK / "scans-300-truth.json"
TEMPLATE = WORK / "demo/userdata/templates/final-exam-2026/template.json"
OUT = ROOT / "website/accuracy.json"


def main():
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    from src.generic.runner import GenericRun

    truth = json.loads(TRUTH.read_text(encoding="utf-8"))
    output = Path(tempfile.mkdtemp(prefix="crator_accuracy_"))
    try:
        summary = GenericRun(BATCH, output / "run", TEMPLATE, num_threads=4, allow_processes=False,
                             resource_config=ROOT / "templates/config.json", progress=lambda *_: None).run()
        sheets = [json.loads(line) for line in
                  (output / "run/.crator/sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    finally:
        shutil.rmtree(output, ignore_errors=True)
    counts = {"answers": 0, "answersExact": 0, "answersFlagged": 0, "answersWrongUnflagged": 0,
              "marked": 0, "blank": 0, "doubleMarks": 0, "doubleFlagged": 0, "faintMarks": 0, "faintRead": 0,
              "rolls": 0, "rollsExact": 0, "sets": 0, "setsExact": 0, "barcodes": 0, "barcodesExact": 0}
    misses = []
    for sheet in sheets:
        expected = truth[sheet["file"]]
        flagged = {issue["col"] for issue in sheet["issues"]}
        values = sheet["values"]
        for number in range(1, 101):
            column = f"Q{number}"
            want, got = expected["answers"].get(column, ""), values.get(column, "")
            counts["answers"] += 1
            counts["marked" if want else "blank"] += 1
            if len(want) > 1:
                counts["doubleMarks"] += 1
                counts["doubleFlagged"] += column in flagged
            if expected["faint"] == column:
                counts["faintMarks"] += 1
                counts["faintRead"] += got == want
            if column in flagged:
                counts["answersFlagged"] += 1
            elif got == want:
                counts["answersExact"] += 1
            else:
                counts["answersWrongUnflagged"] += 1
                misses.append([sheet["file"], column, want, got])
        counts["rolls"] += 1
        counts["rollsExact"] += values.get("Roll") == expected["Roll"]
        counts["sets"] += 1
        counts["setsExact"] += values.get("Set", "") == expected["Set"]
        counts["barcodes"] += 1
        # The preset's Code 128 barcode carries the roll number.
        counts["barcodesExact"] += any(zone.get("v") == expected["Roll"] for zone in (sheet.get("zones") or {}).values())
    result = {"sheets": len(sheets), "run": summary["counts"], **counts, "wrongUnflagged": misses[:20],
              "method": "300 synthetic scans made by website/make_batch.py: rendered at 150 dpi, rotated up to 1.2 "
                        "degrees, shifted, blurred and noised, JPEG quality 86; read with the demo template, 4 workers."}
    OUT.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("method",)}, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
