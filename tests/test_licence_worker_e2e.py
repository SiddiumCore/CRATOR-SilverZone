"""Opt in with CRATOR_E2E_WORKER=1; real workerd + isolated local D1."""

from telemetry_helpers import terms as terms_for_test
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


def test_real_worker_lifetime_and_offline_file_owner_changes(real_worker, tmp_path, monkeypatch):
    from src.licensing.client import LicenceError, OfflineError
    from src.licensing.clock import DAY

    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")

    def admin(route, body=None, method="POST"):
        request = urllib.request.Request(real_worker + "/admin/api/" + route,
            data=json.dumps(body or {}).encode(), method=method,
            headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    key = admin("keys", {"type": "paid", "count": 1, "customer": {}})["keys"][0]
    pc = LicenceManager(tmp_path / "old", enforced=True, collect=lambda: {"fp": FP_A, "vm": VM})
    other = LicenceManager(tmp_path / "new", enforced=True, collect=lambda: {"fp": FP_B, "vm": VM})
    pc.start = other.start = lambda: None
    try:
        pc.load_local()
        other.load_local()
        pc.activate(key["key"], terms=terms_for_test())
        assert pc.status()["leaseExpires"] > 2 ** 32
        assert pc.status()["renewDue"] is None
        issued = pc._lease["issued"]
        pc._now = lambda: issued + 10 * 365 * DAY
        assert pc.can_scan() == (True, None)
        pc._now = lambda: issued - 2 * DAY
        assert pc.can_scan() == (True, None)
        with pytest.raises(LicenceError) as caught:
            other.activate(key["key"], move=True, terms=terms_for_test())
        assert caught.value.code == "release_first"
        pc.deactivate()

        proof = other._client.post("offline/activate", {
            **other._common(key["key"]), "nonce": "nonce_12345678", "terms": terms_for_test(),
        })["lease"]
        other.accept_terms(terms_for_test())
        assert other.load_licence_file(json.dumps(proof).encode())["state"] == "licensed"
        assert other._key is None
        assert other.refresh()["state"] == "licensed"
        assert other.status()["offline"] is True
        before = other._store.read_lease()
        post = other._client.post

        def offline(*_):
            raise OfflineError()

        other._client.post = offline
        with pytest.raises(OfflineError):
            other.refresh()
        assert other._store.read_lease() == before and other.can_scan() == (True, None)
        other._client.post = post
        pc_id = other._lease["pcId"]
        admin(f"keys/{key['id']}/seats/{pc_id}/deactivate")
        assert other.can_scan() == (True, None)
        assert other.refresh()["reason"] == "revoked"
        other.activate(key["key"], terms=terms_for_test())
        admin("keys/" + key["id"], {"status": "revoked"}, "PATCH")
        assert other.can_scan() == (True, None)
        assert other.refresh()["reason"] == "revoked"
    finally:
        pc.close()
        other.close()


def test_real_worker_phase4_acceptance_and_telemetry(real_worker, tmp_path, monkeypatch):
    from telemetry_helpers import maximal_report, terms

    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")

    def admin_request(route, body=None):
        request = urllib.request.Request(
            real_worker + "/admin/api/" + route,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    made = admin_request("keys", {"type": "paid", "count": 1, "customer": {"school": "TEST School"}})["keys"][0]
    manager = LicenceManager(tmp_path / "phase4", enforced=True, collect=lambda: {"fp": FP_A, "vm": VM})
    try:
        manager.load_local()
        consent = terms()
        consent["acceptedAt"] = int(time.time())
        assert manager.activate(made["key"], terms=consent)["state"] == "licensed"
        rows = admin_request("keys/" + made["id"])["acceptances"]
        assert len(rows) == 1
        assert rows[0]["institution"] == consent["institution"]
        assert rows[0]["terms_version"] == consent["version"]
        assert rows[0]["privacy_version"] == consent["privacyVersion"]
        assert rows[0]["accepted_at"] == consent["acceptedAt"]
        assert type(rows[0]["received_at"]) is int
        report = maximal_report()
        report["day"] = time.strftime("%Y-%m-%d", time.gmtime())
        body = {"install": manager.status()["installId"], "reports": [report]}
        assert manager._client.post("telemetry", body) == {"ok": True, "accepted": 1}
        body["install"] = str(uuid.uuid4())
        assert manager._client.post("telemetry", body) == {"ok": True, "accepted": 0}
        consent["acceptedAt"] += 1
        manager.accept_terms(consent)
        manager.refresh()
        assert len(admin_request("keys/" + made["id"])["acceptances"]) == 2
    finally:
        manager.close()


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
        assert demo.activate(create_key("demo"), terms=terms_for_test())["state"] == "demo"
        assert demo.status()["pcsUsed"] == 1 and demo.status()["movesLeft"] is None
        assert demo.status()["demo"]["scansLeft"] == 10000
        assert demo.refresh()["state"] == "demo"
        assert demo.status()["pcsUsed"] == 1 and demo.status()["movesLeft"] is None
        paid = create_key("paid")
        assert a.activate(paid, terms=terms_for_test())["state"] == "licensed"
        assert a.status()["pcsUsed"] == 1 and a.status()["movesLeft"] == 2
        from src.licensing.client import LicenceError

        with pytest.raises(LicenceError) as caught:
            b.activate(paid, move=True, terms=terms_for_test())
        assert caught.value.code == "release_first"
        assert a.deactivate()["state"] == "unlicensed"
        assert b.activate(paid, terms=terms_for_test())["state"] == "licensed"
        assert b.status()["pcsUsed"] == 1 and b.status()["movesLeft"] == 1
        # Release cleared the old PC's local permission before moving.
        assert a.status()["state"] == "unlicensed"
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
        for status in (demo.activate(demo_key, terms=terms_for_test()), demo.refresh()):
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
        assert manager.activate(demo_key, terms=terms_for_test())["demo"]["scansLeft"] == 5
        manager.close()
        manager._thread.join(2)
        envelope = manager.demo_ticket(3, str(uuid.uuid4()))
        atomic_json(tmp_path / "ticket.json", envelope)
        output = tmp_path / "sample"
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/olympiad-50", num_threads=1,
            skip_export=True, ticket_path=tmp_path / "ticket.json")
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


@pytest.mark.parametrize("change", ["convert", "cancel"])
def test_real_worker_offline_seal_resolves_after_admin_key_change(real_worker, tmp_path, monkeypatch, change):
    from src.engine.template_documents import registered_codec, register_codec
    from src.generic.runner import run_generic
    from src.licensing import runtime
    from src.licensing.client import LicenceError, OfflineError
    from src.licensing.demo import require_batch
    from src.licensing.store import atomic_json
    from src.scoring.pipeline import run_evaluation

    previous = (registered_codec(), runtime._manager, runtime._demo_mark)
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "demo"))
    monkeypatch.setenv("CRATOR_LICENCE_API", real_worker)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))

    def admin(route, body, method="POST"):
        request = urllib.request.Request(
            real_worker + "/admin/api/" + route, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"},
            method=method,
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    created = admin("keys", {"type": "demo", "count": 1, "customer": {"school": "Offline Seal TEST"}})["keys"][0]
    manager = LicenceManager(enforced=True)
    manager.load_local()
    try:
        assert manager.activate(created["key"], terms=terms_for_test())["state"] == "demo"
        manager.close()
        manager._thread.join(2)
        envelope = manager.demo_ticket(2, str(uuid.uuid4()))
        ticket_path = tmp_path / "ticket.json"
        atomic_json(ticket_path, envelope)
        output = tmp_path / "offline_batch"
        run_generic(
            ROOT / "inputs", output, ROOT / "templates/library/olympiad-50",
            num_threads=1, skip_export=True, ticket_path=ticket_path,
        )
        manager.finish_demo(output, envelope)
        original_post = manager._client.post

        def offline(*_args):
            raise OfflineError()

        monkeypatch.setattr(manager._client, "post", offline)
        manager.retry_pending_seals(force=True)
        assert manager._state["pendingSeals"][0]["failures"] == 1
        assert (output / ".crator/seal.pending.json").exists()
        key_id = manager._lease["keyId"]
        if change == "convert":
            admin(f"keys/{key_id}/convert", {"seats": 1})
            expected = "not_allowed"
        else:
            admin(f"keys/{key_id}", {"status": "revoked"}, method="PATCH")
            expected = "key_revoked"
        monkeypatch.setattr(manager._client, "post", original_post)
        manager.retry_pending_seals(force=True)
        assert not manager._state["pendingSeals"]
        assert not (output / ".crator/seal.pending.json").exists()
        if change == "convert":
            failure = json.loads((output / ".crator/seal.failed.json").read_text())
            assert failure["code"] == expected
            assert not (output / ".crator/seal.json").exists()
        else:
            # The Worker accepts an outstanding receipt after cancellation,
            # returning unused scans. The revoked licence still blocks Evaluate.
            assert (output / ".crator/seal.json").exists()
            assert not (output / ".crator/seal.failed.json").exists()
        calls = []

        def tracked_post(route, body):
            calls.append(route)
            return original_post(route, body)

        monkeypatch.setattr(manager._client, "post", tracked_post)
        manager.retry_pending_seals(force=True)
        assert not calls
        fresh = LicenceManager(tmp_path / "demo", enforced=True)
        fresh.load_local()
        try:
            assert not fresh._state["pendingSeals"]
        finally:
            fresh.close()
        if change == "convert":
            assert manager.refresh()["state"] == "licensed"
            require_batch(manager, output)
            result = run_evaluation(output, formats=[], report=False)
            assert result["summary"]["counts"]["sheets"] == 2
        else:
            assert manager.refresh()["reason"] == "revoked"
            with pytest.raises(LicenceError):
                require_batch(manager, output)
    finally:
        manager.close()
        register_codec(previous[0])
        runtime._manager, runtime._demo_mark = previous[1:]
