"""Verify the release lock without modifying either Python environment; plan bringing an existing crator_build to it.

``--prefix P``: crator_build must hold exactly the lock (``build/nuitka/requirements-build.txt``), nothing more, conda's
Python, and the same versions of CRATOR's runtime packages as the ``omr`` environment the owner runs.
``--prefix P --plan``: what ``make_build_env.ps1 -Update`` changes (JSON): the distributions to remove (not in the
lock) and the pins to install; refused when conda's Python differs (conda's part is never changed by an update).
"""

import argparse
import importlib.metadata as metadata
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "build/nuitka/requirements-build.txt"
PYTHON = ("3.10.22", "hc20f281_0_cpython")
# Modules two distributions can provide: they share one folder, so exactly the locked one may be installed (removing
# the other after installing it deletes files both use). onnxruntime-directml is the onnxruntime module (ADR-059).
FAMILIES = {"OpenCV": "opencv-", "ONNX Runtime": "onnxruntime"}


def canonical(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def lock_pins(text):
    pins = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            name, version = line.split("==")
            pins[canonical(name)] = version
    return pins


def runtime_names(text):
    """The packages ``requirements.txt`` asks for on this platform (a line whose marker excludes it is left out)."""
    from packaging.markers import Marker

    names = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        requirement, _, marker = line.partition(";")
        if marker.strip() and not Marker(marker.strip()).evaluate():
            continue
        names.append(canonical(re.split(r"[<>=!~\[ ]", requirement.strip())[0]))
    return names


def _family(name, prefix):
    return name.startswith(prefix) if prefix.endswith("-") else name == prefix or name.startswith(prefix + "-")


def problems(pins, installed, python, runtime, needed):
    """Everything that differs from the lock (empty: the environment is the lock). ``installed``: name -> version in
    crator_build; ``python``: conda's (version, build); ``runtime``: name -> version in ``omr``; ``needed``: the names
    ``requirements.txt`` asks for here."""
    failures = [f"{name}: expected {version}, found {installed.get(name)}"
                for name, version in pins.items() if installed.get(name) != version]
    failures += [f"{name} {installed[name]} is installed but not in the lock" for name in sorted(installed) if name not in pins]
    for label, prefix in FAMILIES.items():
        locked = sorted(name for name in pins if _family(name, prefix))
        present = sorted(name for name in installed if _family(name, prefix))
        if len(locked) != 1 or present != locked:
            failures.append(f"Exactly one {label} distribution ({', '.join(locked) or 'none locked'}) is required; "
                            f"installed: {', '.join(present) or 'none'}")
    if tuple(python) != PYTHON:
        failures.append(f"Python must be conda-forge {PYTHON[0]} {PYTHON[1]}")
    for name in needed:
        if pins.get(name) != runtime.get(name):
            failures.append(f"Runtime version drift for {name}: lock {pins.get(name)}, omr {runtime.get(name)}")
    return failures


def update_plan(pins, installed):
    """``remove``: installed distributions the lock does not name (removed before anything is installed);
    ``install``: pins missing or at another version."""
    return {"remove": sorted(name for name in installed if name not in pins),
            "install": sorted(f"{name}=={version}" for name, version in pins.items() if installed.get(name) != version)}


def installed_here():
    return {canonical(dist.metadata["Name"]): dist.version for dist in metadata.distributions()}


def conda_python(prefix):
    records = list((prefix / "conda-meta").glob("python-*.json"))
    python = json.loads(records[0].read_text()) if len(records) == 1 else {}
    return python.get("version"), python.get("build")


def omr_packages():
    source_python = Path.home() / ".conda/envs/omr/python.exe"
    listed = json.loads(subprocess.check_output(
        [str(source_python), "-m", "pip", "list", "--format=json", "--disable-pip-version-check"], text=True,
    ))
    return {canonical(item["name"]): item["version"] for item in listed}


def verify(prefix):
    pins = lock_pins(LOCK.read_text())
    python = conda_python(prefix)
    failures = problems(pins, installed_here(), python, omr_packages(),
                        runtime_names((ROOT / "requirements.txt").read_text()))
    if failures:
        raise ValueError("\n".join(failures))
    return {"python": python[0], "build": python[1], "packages": len(pins)}


def plan(prefix):
    if tuple(conda_python(prefix)) != PYTHON:
        raise ValueError(f"crator_build's Python is not conda-forge {PYTHON[0]} {PYTHON[1]}: conda's part is not changed "
                         "by an update. Repair it explicitly.")
    return update_plan(lock_pins(LOCK.read_text()), installed_here())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True, type=Path)
    parser.add_argument("--plan", action="store_true", help="print what make_build_env.ps1 -Update changes (JSON)")
    options = parser.parse_args()
    try:
        print(json.dumps(plan(options.prefix) if options.plan else verify(options.prefix)))
    except ValueError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
