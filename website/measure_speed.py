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
    parser.add_argument("--sample", type=Path, default=Path("samples/sample6/doc-scans"))
    parser.add_argument("--template", type=Path, default=Path("samples/sample6/template.json"))
    parser.add_argument("--workers", type=int)
    parser.add_argument("--probe-samples", action="store_true")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("Workers must be a positive integer.")
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if args.probe_samples:
        probes = []
        for index, source_template in enumerate(sorted((REPO / "samples").rglob("template.json"))):
            sources = [p for p in sorted(source_template.parent.rglob("*"))
                       if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
                       and p.name not in {"omr_marker.jpg", "reference.png", "answer_key.jpg"}
                       and not any((parent / "template.json").exists()
                                   for parent in p.parents if parent != source_template.parent
                                   and source_template.parent in parent.parents)]
            if not sources:
                continue
            scans = work / f"probe-{index}"
            scans.mkdir(exist_ok=False)
            lookup = {}
            for n, source in enumerate(sources):
                name = f"sheet-{n}{source.suffix}"
                shutil.copyfile(source, scans / name)
                lookup[name] = source.relative_to(REPO).as_posix()
            output = work / f"probe-result-{index}"
            try:
                run_once(scans, source_template, 4, output)
                rows = [json.loads(line) for line in (output / ".crator/sheets.jsonl").read_text(encoding="utf-8").splitlines()]
                record = {"template": source_template.relative_to(REPO).as_posix(),
                          "sheets": [{"sample": lookup[Path(row["file"]).name], "status": row["status"]} for row in rows]}
            except SystemExit as error:
                record = {"template": source_template.relative_to(REPO).as_posix(), "error": str(error)}
            probes.append(record)
            print(json.dumps(record), flush=True)
        (work / "probes.json").write_text(json.dumps(probes, indent=2), encoding="utf-8")
        return
    sample = (REPO / args.sample).resolve()
    source_template = (REPO / args.template).resolve()
    for source in (sample, source_template):
        if not source.is_relative_to(REPO / "samples"):
            parser.error("Use repository samples only.")
    scans = work / "sheets-300"
    scans.mkdir(exist_ok=False)
    sources = [sample] if sample.is_file() else sorted(p for p in sample.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not sources:
        parser.error("The sample folder has no sheet images.")
    for i in range(300):
        source = sources[i % len(sources)]
        shutil.copyfile(source, scans / f"demo_{i:03}{source.suffix}")
    template = source_template
    cpu = json.loads(subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json"
    ], text=True))
    workers = args.workers or calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).recommended_omr_threads
    rounds = []
    for i in range(3):
        result = run_once(scans, template, workers, work / f"round-{i + 1}")
        summary = json.loads((work / f"round-{i + 1}/.crator/run.json").read_text(encoding="utf-8"))
        result["counts"] = summary["counts"]
        rounds.append(result)
        print(json.dumps(result), flush=True)
    result = {"cpu": cpu, "sample": sample.relative_to(REPO).as_posix(),
              "template": template.relative_to(REPO).as_posix(), "workers": workers, "rounds": rounds,
              "readingMedian": statistics.median(r["reading"] for r in rounds),
              "wholeMedian": statistics.median(r["whole"] for r in rounds),
              "published": math.floor(statistics.median(r["whole"] for r in rounds))}
    (work / "speed.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
