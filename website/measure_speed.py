"""Three real runner commands on repository samples; outputs go outside the repo."""
import argparse
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path
import shutil

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from agent.cpu_budget import calculate_cpu_budget
from tools.bench_speed import run_once


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    scans = work / "sample6-300"
    scans.mkdir(exist_ok=False)
    sources = sorted((REPO / "samples/sample6/doc-scans").glob("*.jpg"))
    for i in range(300):
        shutil.copyfile(sources[i % len(sources)], scans / f"demo_{i:03}.jpg")
    template = work / "template.json"
    shutil.copyfile(REPO / "samples/sample6/template.json", template)
    cpu = json.loads(subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json"
    ], text=True))
    workers = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).recommended_omr_threads
    rounds = []
    for i in range(3):
        result = run_once(scans, template, workers, work / f"round-{i + 1}")
        summary = json.loads((work / f"round-{i + 1}/.crator/run.json").read_text(encoding="utf-8"))
        result["counts"] = summary["counts"]
        rounds.append(result)
        print(json.dumps(result), flush=True)
    result = {"cpu": cpu, "workers": workers, "rounds": rounds,
              "readingMedian": statistics.median(r["reading"] for r in rounds),
              "wholeMedian": statistics.median(r["whole"] for r in rounds),
              "published": math.floor(statistics.median(r["whole"] for r in rounds))}
    (work / "speed.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
