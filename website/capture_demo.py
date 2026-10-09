"""Build the runbook's seeded demo with anonymous labels, in an isolated folder."""
import os
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "website/.test-runtime/visual-demo"
os.environ["CRATOR_GUIDE_WORK"] = str(WORK)
os.environ["CRATOR_USER_DATA"] = str(WORK / "demo/userdata")
os.environ["CRATOR_LOCAL_DATA"] = str(WORK / "local")
os.environ["CRATOR_DISABLE_UPDATER"] = "1"
sys.path.insert(0, str(ROOT / "tools/guide"))
source = (ROOT / "tools/guide/make_guide_demo.py").read_text(encoding="utf-8")
start = source.index("        while True:")
end = source.index("        rows.append", start)
source = source[:start] + '        name = ""\n' + source[end:]
start = source.index("        while True:")
end = source.index("        marks, light", start)
source = source[:start] + '        first, last = "Student", f"{n + 1:03d}"\n' + source[end:]
target = WORK / "anonymous_generator.py"
WORK.mkdir(parents=True, exist_ok=True)
target.write_text(source, encoding="utf-8")
sys.argv = [str(target)]
runpy.run_path(str(target), run_name="__main__")
sys.argv = [str(ROOT / "tools/guide/make_copy.py")]
runpy.run_path(sys.argv[0], run_name="__main__")

# Add only synthetic local data. No real workbook or Google reader is involved.
sys.path.insert(0, str(ROOT))
from src.design.presets import showcase
from src.scoring.pipeline import run_evaluation
from src.design.render import rasterize
from PIL import Image
import json

design = showcase(unicode_text=False)
design["elements"] = [element for element in design["elements"] if element["type"] != "image"]
for element in design["elements"]:
    if element["id"] == "icr":
        element.update(title="ROLL NUMBER IN BOXES", name="Roll_Number", boxes=6)
(WORK / "showcase-design.json").write_text(json.dumps(design), encoding="utf-8")
batch = WORK / "demo/results/Final Exam 2026 - Class 10"
run_evaluation(batch, formats=["xlsx"], report=True, student_reports=True)
out = ROOT / "website/.review/product"
out.mkdir(parents=True, exist_ok=True)
pdf = next(batch.glob("*Student_Reports.pdf"))
bgr = rasterize(pdf.read_bytes(), dpi=220, grayscale=False)[0]
Image.fromarray(bgr[:, :, ::-1]).save(out / "report-card.png")
