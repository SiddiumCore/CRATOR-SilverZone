"""Verify the release lock without modifying either Python environment."""

import argparse
import importlib.metadata as metadata
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def verify(prefix):
    pins = {}
    for line in (ROOT / "build/nuitka/requirements-build.txt").read_text().splitlines():
        if line and not line.startswith("#"):
            name, version = line.split("==")
            pins[canonical(name)] = version
    installed = {canonical(dist.metadata["Name"]): dist.version for dist in metadata.distributions()}
    failures = [f"{name}: expected {version}, found {installed.get(name)}"
                for name, version in pins.items() if installed.get(name) != version]
    opencv = [name for name in installed if name.startswith("opencv-")]
    if opencv != ["opencv-python"]:
        failures.append("Exactly one OpenCV distribution (opencv-python) is required")
    records = list((prefix / "conda-meta").glob("python-*.json"))
    python = json.loads(records[0].read_text()) if len(records) == 1 else {}
    if (python.get("version"), python.get("build")) != ("3.10.22", "hc20f281_0_cpython"):
        failures.append("Python must be conda-forge 3.10.22 hc20f281_0_cpython")
    source_python = Path.home() / ".conda/envs/omr/python.exe"
    runtime = json.loads(subprocess.check_output(
        [str(source_python), "-m", "pip", "list", "--format=json", "--disable-pip-version-check"], text=True,
    ))
    runtime = {canonical(item["name"]): item["version"] for item in runtime}
    for line in (ROOT / "requirements.txt").read_text().splitlines():
        name = canonical(re.split(r"[<>=;]", line)[0].strip())
        if name and pins.get(name) != runtime.get(name):
            failures.append(f"Runtime version drift for {name}: lock {pins.get(name)}, omr {runtime.get(name)}")
    if failures:
        raise ValueError("\n".join(failures))
    return {"python": python["version"], "build": python["build"], "packages": len(pins)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True, type=Path)
    options = parser.parse_args()
    try:
        print(json.dumps(verify(options.prefix)))
    except ValueError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
