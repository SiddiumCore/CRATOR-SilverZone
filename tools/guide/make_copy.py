"""Copy <work>/demo-pristine to <work>/demo and point every absolute path inside it at the copy.

Usage: python make_copy.py   (re-run to reset the copy to the pristine demo; stop the dev agent first)
"""
import json
import shutil

from paths import DEMO as DST, DEMO_MARKER, PRISTINE as SRC

if not (SRC / DEMO_MARKER).is_file():
    raise SystemExit(f"No pristine demo at {SRC}: run make_guide_demo.py first.")
if DST.exists():
    if not (DST / DEMO_MARKER).is_file():
        raise SystemExit(f"{DST} was not made by make_copy.py; not replacing it.")
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

old, new = str(SRC), str(DST)
old_j, new_j = json.dumps(old)[1:-1], json.dumps(new)[1:-1]
count = 0
for path in DST.rglob("*"):
    if not path.is_file() or path.suffix.lower() not in {".json", ".jsonl"}:
        continue
    text = path.read_text(encoding="utf-8")
    if old_j in text or old in text:
        path.write_text(text.replace(old_j, new_j).replace(old, new), encoding="utf-8", newline="")
        count += 1
print("rewrote", count, "files ->", DST)
