"""Extra demo state for the screenshots (run with the conda "omr" Python after make_copy.py, agent stopped).

- a third batch "Class Test - Section A" (24 clean sheets of the class test, nothing flagged)
- daytime processing dates on the three batches, newest first in the results list
"""
import json
import os
import shutil
import sys
from pathlib import Path

from paths import DEMO, REPO as ROOT, WORK

USERDATA = DEMO / "userdata"
os.environ["CRATOR_USER_DATA"] = str(USERDATA)
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

RES = DEMO / "results"
EXAM = RES / "Final Exam 2026 - Class 10"
TEST_B = RES / "Class Test - Section B"
TEST_A = RES / "Class Test - Section A"


def make_section_a():
    src = DEMO / "scans" / "Class Test - Section B"
    dst = WORK / "extra_scans" / "Class Test - Section A"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for n, index in enumerate(range(11, 35), start=1):
        shutil.copy2(src / f"CT_{index:03d}.jpg", dst / f"CTA_{n:03d}.jpg")
    from src.generic.runner import GenericRun
    from src.generic.export import build_outputs

    if TEST_A.exists():
        shutil.rmtree(TEST_A)
    template = USERDATA / "templates" / "class-test-50-questions" / "template.json"
    summary = GenericRun(dst, TEST_A, template, num_threads=4, allow_processes=False,
                         resource_config=ROOT / "templates" / "config.json", progress=lambda *_: None).run()
    build_outputs(TEST_A, formats=["csv", "xlsx"])
    print("section A counts", summary["counts"])


def set_dates():
    dates = {
        EXAM: ("2026-10-03T05:12:40+00:00", "2026-10-03T05:12:44+00:00"),
        TEST_B: ("2026-10-02T04:41:05+00:00", "2026-10-02T04:41:08+00:00"),
        TEST_A: ("2026-10-01T08:58:21+00:00", "2026-10-01T08:58:23+00:00"),
    }
    for folder, (created, finished) in dates.items():
        path = folder / ".crator" / "run.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["created"], data["finished"] = created, finished
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def set_registry(order=(EXAM, TEST_B, TEST_A)):
    entries = [{"dir": str(folder), "opened": 1791100000.0 - i * 1000} for i, folder in enumerate(order)]
    (USERDATA / "recent_runs.json").write_text(json.dumps(entries, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    make_section_a()
    set_dates()
    set_registry()
    print("ok")
