import json
import os
import subprocess
import sys
import time
from pathlib import Path

from licence_helpers import FP_A, VM, lease
from src.licensing.store import LicenceStore

ROOT = Path(__file__).resolve().parents[1]


def environment(tmp_path):
    return {**os.environ, "CRATOR_LICENSING": "enforce", "CRATOR_LICENCE_TEST_KEYS": "1", "CRATOR_FAKE_FINGERPRINT": json.dumps({"fp": FP_A, "vm": VM}), "CRATOR_USER_DATA": str(tmp_path), "CRATOR_DISABLE_UPDATER": "1"}


def run(env, *args):
    return subprocess.run([sys.executable, str(ROOT / "main.py"), *args], env=env, cwd=ROOT, capture_output=True, text=True, timeout=120)


def test_runner_without_licence_reads_nothing(tmp_path):
    output = tmp_path / "output"
    result = run(environment(tmp_path / "user"), "-i", str(tmp_path / "does-not-exist"), "-o", str(output))
    assert result.returncode == 23
    assert "Enter your licence" in result.stderr or "not connected" in result.stderr
    assert not output.exists()


def test_contact_only_refuses_demo_before_loading_ai(tmp_path):
    now = int(time.time())
    LicenceStore(tmp_path).write_lease(lease(now=now, type="demo", demo={"endsAt": now + 86400, "scansLeft": 100, "vm": False}))
    result = run(environment(tmp_path), "--contactInfoOnly", "-i", str(tmp_path / "missing"))
    assert result.returncode == 23
    assert "full licence" in result.stderr


def test_paid_runner_matches_source_on_repository_sample(tmp_path):
    user = tmp_path / "user"
    LicenceStore(user).write_lease(lease(now=int(time.time())))
    env = environment(user)
    records = []
    for enforced, folder in ((False, tmp_path / "dev"), (True, tmp_path / "paid")):
        env["CRATOR_LICENSING"] = "enforce" if enforced else "off"
        result = run(env, "-i", str(ROOT / "samples/sample6/doc-scans"), "-o", str(folder), "--template", str(ROOT / "samples/sample6/template.json"), "--resourceConfig", str(ROOT / "samples/sample6/config.json"), "--skipExport", "-t", "1")
        assert result.returncode == 0, result.stderr[-2000:]
        sheets = [json.loads(line) for line in (folder / ".crator/sheets.jsonl").read_text().splitlines()]
        assert len(sheets) == 3
        assert sheets[0]["values"]
        assert all(s["status"] != "error" for s in sheets)
        records.append([(s.get("values"), s.get("status"), s.get("issues")) for s in sheets])
    assert records[0] == records[1]


def test_runner_self_test_remains_allowed(tmp_path):
    report = tmp_path / "self_TEST.json"
    result = run(environment(tmp_path / "user"), "--self-test", str(report))
    assert result.returncode == 0, result.stderr[-2000:]
    data = json.loads(report.read_text())
    assert data["kind"] == "runner" and data["ok"]
