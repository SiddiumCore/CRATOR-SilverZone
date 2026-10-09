"""Opt in with CRATOR_E2E_WORKER=1; real workerd + isolated local D1."""

import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from licence_helpers import FP_A, FP_B, KEYS, VM
from src.licensing.manager import LicenceManager
from concurrent.futures import ThreadPoolExecutor
import uuid

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "licensing/worker"
BASE = "http://127.0.0.1:18791"

pytestmark = [pytest.mark.worker_e2e, pytest.mark.skipif(os.environ.get("CRATOR_E2E_WORKER") != "1", reason="opt-in local Worker integration")]


@pytest.fixture
def real_worker(tmp_path):
    env = {**os.environ, "WRANGLER_SEND_METRICS": "false", "WRANGLER_HIDE_BANNER": "true", "WRANGLER_SEND_ERROR_REPORTS": "false", "BROWSER": "none"}
    if not (WORKER / "node_modules/.bin/wrangler.cmd").exists():
        subprocess.run(["npm.cmd" if os.name == "nt" else "npm", "ci"], cwd=WORKER, env=env, check=True, timeout=240, capture_output=True)
    npx = "npx.cmd" if os.name == "nt" else "npx"
    persist = str(tmp_path / "d1_TEST_state")
    subprocess.run([npx, "wrangler", "d1", "migrations", "apply", "crator-licence-test", "--env", "test", "--local", "--persist-to", persist], cwd=WORKER, env=env, check=True, capture_output=True, timeout=120)
    variables = {"SIGNING_KEYS": json.dumps({"test-2026a": KEYS["test-2026a"]["private_pkcs8_b64"]}), "KEY_PEPPER": "phase2-TEST-only-pepper", "KEY_ENC_KEY": base64.b64encode(b"T" * 32).decode()}
    command = [npx, "wrangler", "dev", "--env", "test", "--local", "--port", "18791", "--persist-to", persist]
    for name, value in variables.items():
        command.extend(["--var", name + ":" + value])
    # TEST keys stay in the fixture; no production credentials or .dev.vars
    # files are read or written. All Wrangler output is kept out of the report.
    log = (tmp_path / "worker_TEST.log").open("wb")
    proc = subprocess.Popen(command, cwd=WORKER, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    try:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(BASE + "/not-a-route", timeout=.5)
            except urllib.error.HTTPError:
                break
            except OSError:
                if proc.poll() is not None:
                    pytest.fail("local Worker stopped before readiness; inspect worker_TEST.log")
                time.sleep(.1)
        else:
            pytest.fail("local Worker did not become ready")
        yield BASE
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=15)
        else:
            proc.terminate()
        proc.wait(timeout=15)
        log.close()


def test_real_worker_demo_refresh_paid_move_deactivate(real_worker, tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")

    def create_key(kind):
        request = urllib.request.Request(real_worker + "/admin/api/keys", data=json.dumps({"type": kind, "count": 1, "customer": {"school": "Synthetic E2E School"}}).encode(), headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"}, method="POST")
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)["keys"][0]["key"]

    def pc(name, fp):
        value = LicenceManager(tmp_path / name, enforced=True, collect=lambda: {"fp": fp, "vm": VM})
        value.load_local()
        return value

    demo, a, b = pc("demo", FP_A), pc("a", FP_A), pc("b", FP_B)
    try:
        assert demo.activate(create_key("demo"))["state"] == "demo"
        assert demo.status()["pcsUsed"] == 1 and demo.status()["movesLeft"] is None
        assert demo.status()["demo"]["scansLeft"] == 10000
        assert demo.refresh()["state"] == "demo"
        assert demo.status()["pcsUsed"] == 1 and demo.status()["movesLeft"] is None
        paid = create_key("paid")
        assert a.activate(paid)["state"] == "licensed"
        assert a.status()["pcsUsed"] == 1 and a.status()["movesLeft"] == 2
        assert b.activate(paid, move=True)["state"] == "licensed"
        assert b.status()["pcsUsed"] == 1 and b.status()["movesLeft"] == 1
        # A's previously signed permission remains valid until renewal/expiry.
        # The real server refuses its next renewal after the move.
        from src.licensing.client import LicenceError

        with pytest.raises(LicenceError) as caught:
            a.refresh()
        assert caught.value.code == "not_activated"
        assert b.deactivate()["state"] == "unlicensed"
    finally:
        demo.close(); a.close(); b.close()


def test_real_worker_demo_activation_and_renewal_counters(real_worker, tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    request = urllib.request.Request(real_worker + "/admin/api/keys", data=json.dumps({"type": "demo", "count": 1, "customer": {"school": "Synthetic Demo Counters"}}).encode(), headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        demo_key = json.load(response)["keys"][0]["key"]
    demo = LicenceManager(tmp_path / "demo", enforced=True, collect=lambda: {"fp": FP_A, "vm": VM})
    demo.load_local()
    try:
        for status in (demo.activate(demo_key), demo.refresh()):
            assert status["state"] == "demo"
            assert status["pcsUsed"] == 1 and status["movesLeft"] is None
            assert demo._lease["seatsUsed"] == 1 and demo._lease["movesLeft"] is None
    finally:
        demo.close()


def test_real_worker_demo_run_seal_refund_and_atomic_tickets(real_worker, tmp_path, monkeypatch):
    from src.engine.template_documents import registered_codec, register_codec
    from src.licensing import runtime
    from src.licensing.demo import require_batch
    from src.licensing.store import atomic_json
    from src.generic.runner import run_generic
    from src.scoring.pipeline import run_evaluation

    previous = (registered_codec(), runtime._manager, runtime._demo_mark)
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "demo"))
    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))
    request = urllib.request.Request(real_worker + "/admin/api/keys", data=json.dumps({"type": "demo", "count": 1, "demoScans": 5,
        "customer": {"school": "Synthetic Phase 3"}}).encode(), headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"}, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        demo_key = json.load(response)["keys"][0]["key"]
    manager = LicenceManager(enforced=True)
    manager.load_local()
    try:
        assert manager.activate(demo_key)["demo"]["scansLeft"] == 5
        manager.close()
        manager._thread.join(2)
        envelope = manager.demo_ticket(3, str(uuid.uuid4()))
        atomic_json(tmp_path / "ticket.json", envelope)
        output = tmp_path / "sample"
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad", num_threads=1, skip_export=True, ticket_path=tmp_path / "ticket.json")
        assert manager.status()["demo"]["scansLeft"] == 2
        manager.finish_demo(output, envelope)
        manager.retry_pending_seals(force=True)
        assert not manager._state["pendingSeals"]
        assert manager.status()["demo"]["scansLeft"] == 3  # two records used; one returned
        require_batch(manager, output)
        outcome = run_evaluation(output, formats=[], report=False)
        assert outcome["summary"]["counts"]["sheets"] == 2
        # Two independently started batches request more than the remaining
        # balance. Their requests race at D1, not at the client's operation lock.
        body = {"key": demo_key, "install": manager._state["installId"], "fp": FP_A, "count": 2}
        def acquire(_):
            request = urllib.request.Request(real_worker + "/v1/demo/ticket", data=json.dumps({**body, "runId": str(uuid.uuid4())}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=10) as response: return response.status
            except urllib.error.HTTPError as error: return error.code
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(acquire, range(2))) == [200, 409]
        assert manager.refresh()["demo"]["scansLeft"] == 1
    finally:
        manager.close()
        register_codec(previous[0])
        runtime._manager, runtime._demo_mark = previous[1:]
