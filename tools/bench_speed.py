"""Measure CRATOR's reading speed the way the app runs a batch.

Runs the exact command the agent starts for a run (``main.py --generic``, CSV and
Excel export) on a folder of scans, into a temporary folder that is deleted
afterwards, and prints two rates per worker count:

- reading: sheets per minute of the sheet-reading phase, the number the
  finished Process panel shows ("... at about N sheets per minute", run.json
  ``sheetsPerMinute``);
- whole command: including Python start-up and the CSV/Excel export.

The scans are only read. Close other heavy programs first: the result is the
machine's spare speed, and a second attempt reads the scans from the disk cache.

    python tools/bench_speed.py --input D:\\Scans\\Batch --template templates/library/olympiad-50/template.json
    python tools/bench_speed.py --input D:\\Scans\\Batch --template <user data>/templates/<id>/template.json --workers 8,18,24
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def run_once(scans: Path, template: Path, workers: int, out: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("GEMINI_API_KEY", None)
    args = [
        sys.executable, str(REPO / "main.py"), "-i", str(scans), "--outputDir", str(out),
        "--template", str(template), "--generic", "--numThreads", str(workers), "--formats", "csv,xlsx",
    ]
    config = REPO / "templates" / "config.json"
    if config.exists():
        args += ["--resourceConfig", str(config)]
    started = time.perf_counter()
    with (out.parent / f"{out.name}.log").open("ab", buffering=0) as log:
        code = subprocess.run(args, cwd=str(REPO), stdout=log, stderr=subprocess.STDOUT, env=env,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode
    whole = time.perf_counter() - started
    if code != 0:
        raise SystemExit(f"main.py exited with {code}; see {out.parent / (out.name + '.log')}")
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    total = summary["counts"]["total"]
    return {"sheets": total, "workers": summary["workers"], "reading": summary["sheetsPerMinute"],
            "seconds": summary["seconds"], "whole": total * 60.0 / whole, "wholeSeconds": whole}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--input", required=True, type=Path, help="folder of scanned sheets (only read)")
    parser.add_argument("--template", required=True, type=Path, help="template.json to read them with")
    parser.add_argument("--workers", default="8,18,24", help="comma-separated worker counts (default 8,18,24)")
    parser.add_argument("--repeat", type=int, default=2, help="attempts per worker count; the best is reported")
    options = parser.parse_args()

    temp = Path(tempfile.mkdtemp(prefix="crator-speed-"))
    try:
        for workers in [int(item) for item in options.workers.split(",") if item.strip()]:
            attempts = []
            for attempt in range(options.repeat):
                attempts.append(run_once(options.input, options.template, workers, temp / f"w{workers}_{attempt}"))
                shutil.rmtree(temp / f"w{workers}_{attempt}", ignore_errors=True)
            best = max(attempts, key=lambda item: item["reading"] or 0)
            plan = best["workers"]
            tries = ", ".join(format(item["reading"], ",.0f") for item in attempts)
            print(
                f"workers {workers:>2} ({plan.get('threads', plan['processes'] * plan['threadsPerProcess'])} threads "
                f"in {plan['processes']} processes): "
                f"{best['sheets']} sheets, reading {best['seconds']:.1f} s = {best['reading']:,.0f}/min; "
                f"whole command {best['wholeSeconds']:.1f} s = {best['whole']:,.0f}/min (attempts: {tries})",
                flush=True,
            )
    finally:
        shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    main()
