"""Three real runner commands on repository samples; outputs go outside the repo."""
import argparse
import json
import math
import statistics
import subprocess
import sys
from pathlib import Path
import shutil
from datetime import date
import re
import ctypes
import os

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from agent.cpu_budget import calculate_cpu_budget
from tools.bench_speed import run_once


def main():
    if os.name == 'nt':
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--sample", type=Path, default=Path("samples/sample6/doc-scans"))
    parser.add_argument("--template", type=Path, default=Path("samples/sample6/template.json"))
    parser.add_argument("--workers", type=int)
    parser.add_argument("--sheets", type=int, default=300)
    parser.add_argument("--probe-samples", action="store_true")
    args = parser.parse_args()
    if args.workers is not None and args.workers < 1:
        parser.error("Workers must be a positive integer.")
    if args.sheets < 1:
        parser.error("Sheets must be a positive integer.")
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
    scans = work / f"sheets-{args.sheets}"
    scans.mkdir(exist_ok=False)
    sources = [sample] if sample.is_file() else sorted(p for p in sample.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not sources:
        parser.error("The sample folder has no sheet images.")
    for i in range(args.sheets):
        source = sources[i % len(sources)]
        shutil.copyfile(source, scans / f"demo_{i:03}{source.suffix}")
    template = source_template
    template_data = json.loads(template.read_text(encoding='utf-8'))
    questions = set()
    for block in template_data.get('fieldBlocks', {}).values():
        if not str(block.get('fieldType', '')).startswith('QTYPE_MCQ'):
            continue
        for label in block.get('fieldLabels', []):
            match = re.fullmatch(r'[qQ](\d+)\.\.(\d+)', label)
            if match:
                questions.update(range(int(match[1]), int(match[2])+1))
            elif re.fullmatch(r'[qQ]\d+', label):
                questions.add(int(label[1:]))
    cpu = json.loads(subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors | ConvertTo-Json"
    ], text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    workers = args.workers or calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False).recommended_omr_threads
    system = json.loads(subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_OperatingSystem | Select-Object Caption,Version,BuildNumber,TotalVisibleMemorySize | ConvertTo-Json"
    ], text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    rounds = []
    for i in range(3):
        result = run_once(scans, template, workers, work / f"round-{i + 1}")
        summary = json.loads((work / f"round-{i + 1}/.crator/run.json").read_text(encoding="utf-8"))
        result["counts"] = summary["counts"]
        rounds.append(result)
        print(json.dumps(result), flush=True)
    result = {"cpu": cpu, "sample": sample.relative_to(REPO).as_posix(),
              "template": template.relative_to(REPO).as_posix(), "workers": workers, "sheets": args.sheets,
              "memoryBytes": int(system.pop("TotalVisibleMemorySize")) * 1024,
              "os": system, "date": date.today().isoformat(), "rounds": rounds,
              "readingMedian": statistics.median(r["reading"] for r in rounds),
              "wholeMedian": statistics.median(r["whole"] for r in rounds),
              "published": math.floor(statistics.median(r["whole"] for r in rounds))}
    result['memoryGB'] = round(result['memoryBytes'] / 2**30)
    result['questions'] = len(questions)
    (work / "speed.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
