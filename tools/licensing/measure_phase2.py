"""Measure native identifiers and process-start-to-health, without raw values."""

import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def startup(enforced, root):
    env = {**os.environ, "CRATOR_LICENSING": "enforce" if enforced else "off", "CRATOR_DISABLE_UPDATER": "1", "CRATOR_USER_DATA": str(root)}
    for name in ("CRATOR_FAKE_FINGERPRINT", "CRATOR_LICENCE_API", "CRATOR_LICENCE_TEST_KEYS", "CRATOR_SITE"):
        env.pop(name, None)
    command = [sys.executable, "-c", "from agent.app import create_app; import uvicorn; uvicorn.run(create_app(), host='127.0.0.1', port=18794, log_level='error')"]
    start = time.perf_counter()
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    try:
        deadline = start + 30
        while time.perf_counter() < deadline:
            try:
                with urllib.request.urlopen("http://127.0.0.1:18794/health", timeout=.1) as response:
                    if response.status == 200:
                        return (time.perf_counter() - start) * 1000
            except (OSError, urllib.error.URLError):
                time.sleep(.005)
            if process.poll() is not None:
                raise RuntimeError("measurement agent stopped before health")
        raise RuntimeError("measurement agent did not answer health")
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    from src.licensing.fingerprint import fingerprint

    native = [fingerprint() for _ in range(5)]
    # Only timings and part names may leave the measuring process.
    result = {"fingerprintMs": [round(f["elapsedMs"], 3) for f in native], "nonemptyParts": [p for p, v in native[-1]["fp"].items() if v]}
    with tempfile.TemporaryDirectory(prefix="crator_phase2_TEST_") as folder:
        times = {False: [], True: []}
        for n in range(5):
            for enforced in ([False, True] if n % 2 == 0 else [True, False]):
                times[enforced].append(round(startup(enforced, Path(folder) / f"{n}_{enforced}"), 3))
        result.update(startupOffMs=times[False], startupEnforcedMs=times[True], medianOffMs=statistics.median(times[False]), medianEnforcedMs=statistics.median(times[True]))
        result["differenceMs"] = round(result["medianEnforcedMs"] - result["medianOffMs"], 3)
    print(json.dumps(result, indent=2))
