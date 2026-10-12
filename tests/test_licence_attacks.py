"""Independent Phase 2 attacks, using only TEST signatures and synthetic PCs."""

from telemetry_helpers import terms as terms_for_test
import base64
import json
import re
import shutil
import sys
from pathlib import Path
from queue import Queue

import pytest
from fastapi.testclient import TestClient

from licence_helpers import FIXTURES, FP_A, FP_B, NOW, VM, FakeServer, cache_lease, key, lease, sign
from src.licensing.client import LicenceError
from src.licensing.clock import DAY, observe_signed_time
from src.licensing.envelope import b64url, unb64url, verify
from src.licensing.manager import LicenceManager
from src.licensing.store import LicenceStore


@pytest.fixture
def server(monkeypatch):
    fake = FakeServer()
    monkeypatch.setenv("CRATOR_LICENCE_API", fake.url)
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))
    yield fake
    fake.close()


def manager(root, now=NOW, fp=FP_A):
    value = LicenceManager(root, enforced=True, now=lambda: now, collect=lambda: {"fp": fp, "vm": VM})
    value.load_local()
    # Drive automatic scheduling explicitly, without wall-clock threads.
    value.start = lambda: None
    return value


@pytest.fixture
def agent(tmp_path, monkeypatch, server):
    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    with TestClient(create_app()) as client:
        client.app.state.licence_manager.close()
        client.app.state.licence_manager = manager(tmp_path)
        yield client


@pytest.mark.parametrize("recovery", ["renew", "file"])
def test_future_clock_corrected_then_signed_time_recovers(tmp_path, server, recovery):
    server.overrides["validUntil"] = NOW + 30 * DAY
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    client._now = lambda: NOW + 90 * DAY
    assert client.status()["reason"] == "expired"
    client.close()
    client = manager(tmp_path, NOW)
    assert client.status()["reason"] == "clock_behind"
    if recovery == "renew":
        assert client.refresh()["state"] == "licensed"
    else:
        assert client.load_licence_file(json.dumps(lease(offline=True)).encode())["state"] == "licensed"
    assert client._state["lastSeen"] == NOW
    assert manager(tmp_path).can_scan() == (True, None)


@pytest.mark.parametrize("kind", ["lease", "ticket", "seal"])
def test_every_verified_signed_time_can_replace_a_later_time(server, kind):
    state = {"lastSeen": NOW + 90 * DAY}
    payload = verify(sign({"aud": "crator", "v": 1, "t": kind, "kid": "test-2026a", "serverTime": NOW}), kind)
    observe_signed_time(state, payload)
    assert state["lastSeen"] == NOW


def test_signed_time_lower_than_previous_signed_lease_recovers(tmp_path, server):
    client = manager(tmp_path, NOW + 2 * DAY)
    server.now = NOW + 2 * DAY
    server.overrides["validUntil"] = NOW + 365 * DAY
    client.activate(key(), terms=terms_for_test())
    client._now = lambda: NOW
    server.now = NOW
    assert client.status()["reason"] == "clock_behind"
    assert client.refresh()["state"] == "licensed"


def test_file_can_lower_signed_time_without_replaying_older_rights(tmp_path, server):
    client = manager(tmp_path)
    server.overrides["validUntil"] = NOW + 365 * DAY
    client.activate(key(), terms=terms_for_test())
    client._state["lastSeen"] = NOW + 90 * DAY
    assert client.status()["reason"] == "clock_behind"
    file = lease(offline=True, serverTime=NOW - 2 * DAY)
    assert client.load_licence_file(json.dumps(file).encode())["state"] == "licensed"
    assert client._state["lastSeen"] == NOW - 2 * DAY


@pytest.mark.parametrize("field,value", [("seatsUsed", -1), ("seatsUsed", True), ("movesLeft", "2"), ("movesLeft", -1)])
def test_invalid_signed_usage_counters_are_refused(tmp_path, server, field, value):
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.load_licence_file(json.dumps(lease(**{field: value})).encode())
    assert caught.value.code == "bad_lease"


@pytest.mark.parametrize("attack", ["byte", "field", "unknown_kid", "ticket", "seal", "other_pc"])
def test_disk_and_import_attacks_refuse_without_deleting_files(tmp_path, server, attack):
    envelope = lease()
    if attack == "byte":
        raw = bytearray(unb64url(envelope["payload"]))
        raw[0] ^= 1
        envelope["payload"] = b64url(raw)
    elif attack == "field":
        payload = json.loads(unb64url(envelope["payload"]))
        payload["expires"] += 365 * DAY
        envelope["payload"] = b64url(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode())
    elif attack == "unknown_kid":
        envelope["kid"] = "unknown-TEST"
    elif attack in ("ticket", "seal"):
        envelope = json.loads((FIXTURES / "envelopes_TEST.json").read_text())[attack]
    else:
        envelope = lease(fp=FP_B)
    store = LicenceStore(tmp_path)
    store.write_lease(envelope)
    before = (store.folder / "lease.json").read_bytes()
    client = manager(tmp_path)
    assert not client.can_scan()[0]
    with pytest.raises(LicenceError):
        client.load_licence_file(before)
    assert (store.folder / "lease.json").read_bytes() == before


def test_whole_licence_folder_copy_refuses_on_another_pc(tmp_path, server, monkeypatch):
    first = manager(tmp_path / "first")
    first.activate(key(), terms=terms_for_test())
    shutil.copytree(tmp_path / "first/licence", tmp_path / "second/licence")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_B, "vm": VM}))
    copied = LicenceManager(tmp_path / "second", enforced=True, now=lambda: NOW)
    copied.load_local()
    assert copied.can_scan() == (False, "wrong_pc")
    assert (tmp_path / "first/licence/lease.json").exists()
    assert (tmp_path / "second/licence/lease.json").exists()


@pytest.mark.parametrize("attack", ["edit_hmac", "missing_state"])
def test_state_attack_with_rollback_cannot_undo_signed_time(tmp_path, server, attack):
    client = manager(tmp_path)
    server.overrides["validUntil"] = NOW + 365 * DAY
    client.activate(key(), terms=terms_for_test())
    file = tmp_path / "licence/state.json"
    if attack == "edit_hmac":
        data = json.loads(file.read_text())
        data["lastSeen"] = NOW - 3 * DAY
        file.write_text(json.dumps(data))
    else:
        # Preserve the original while presenting the same missing-file condition.
        file.rename(file.with_name("state_original_TEST.json"))
    restarted = manager(tmp_path, NOW - 2 * DAY)
    assert restarted.can_scan() == (False, "clock_behind")
    assert (tmp_path / "licence/lease.json").exists()


@pytest.mark.parametrize("attack", ["edit_hmac", "missing_state"])
def test_old_expired_lease_state_attack_and_small_rollback_refuses(tmp_path, server, attack):
    envelope = lease(now=NOW - 30 * DAY, expires=NOW - DAY, validUntil=NOW - DAY)
    cache_lease(tmp_path, envelope)
    client = manager(tmp_path, NOW)
    assert client.can_scan() == (False, "expired")
    file = tmp_path / "licence/state.json"
    if attack == "edit_hmac":
        data = json.loads(file.read_text())
        data["lastSeen"] = NOW - 2 * DAY
        file.write_text(json.dumps(data))
    else:
        file.rename(file.with_name("state_original_TEST.json"))
    restarted = manager(tmp_path, NOW - 2 * DAY)
    assert restarted.can_scan() == (False, "bad_lease")
    assert LicenceStore(tmp_path).read_lease() == envelope
    assert manager(tmp_path, NOW - 2 * DAY).can_scan() == (False, "bad_lease")
    with pytest.raises(LicenceError) as caught:
        restarted.load_licence_file(json.dumps(envelope).encode())
    assert caught.value.code == "bad_lease"
    assert LicenceStore(tmp_path).read_lease() == envelope
    assert restarted.can_scan() == (False, "bad_lease")
    restarted._now = lambda: NOW
    assert restarted.load_licence_file(json.dumps(lease(offline=True)).encode())["state"] == "licensed"


def test_damaged_state_renews_at_once_when_online(tmp_path, server):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    file = tmp_path / "licence/state.json"
    data = json.loads(file.read_text())
    data["lastSeen"] = NOW - DAY
    file.write_text(json.dumps(data))
    restarted = manager(tmp_path)
    assert restarted.can_scan() == (False, "terms_required")
    # The lease was issued moments ago, but damaged state must not wait a day for renewal.
    assert restarted.renewal_needed()
    restarted.refresh(automatic=True)
    assert restarted.can_scan() == (False, "terms_required")
    restarted.accept_terms(terms_for_test())
    assert restarted.can_scan() == (True, None)


@pytest.mark.parametrize("another_key", [False, True])
def test_clock_rollback_valid_and_expired_lease_then_correct_clock(tmp_path, server, another_key):
    store = LicenceStore(tmp_path)
    cache_lease(tmp_path, lease(validUntil=NOW + 365 * DAY))
    client = manager(tmp_path, NOW - 2 * DAY)
    assert client.can_scan() == (False, "clock_behind")
    expired = lease(now=NOW - 30 * DAY, expires=NOW - DAY, validUntil=NOW - DAY)
    if another_key:
        payload = json.loads(unb64url(expired["payload"]))
        payload["keyId"] = "k_OTHERTEST000"
        expired = sign(payload)
    with pytest.raises(LicenceError) as caught:
        client.load_licence_file(json.dumps(expired).encode())
    assert caught.value.code == "expired"
    client._now = lambda: NOW
    assert client.can_scan() == (True, None)
    store.write_lease(expired)
    assert manager(tmp_path).can_scan() == (False, "expired")


@pytest.mark.parametrize("fault", ["offline", "500", "garbage", "another_key"])
def test_failed_renewal_preserves_lease_key_and_clock(tmp_path, server, monkeypatch, fault):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    before = (tmp_path / "licence/lease.json").read_bytes()
    if fault == "offline":
        monkeypatch.setenv("CRATOR_LICENCE_API", "http://127.0.0.1:1")
    elif fault == "500":
        server.http_status = 500
    elif fault == "garbage":
        server.garbage = True
    else:
        server.overrides = {"keyId": "k_OTHERTEST000", "serverTime": NOW + 90 * DAY}
    with pytest.raises(LicenceError):
        client.refresh()
    assert client.can_scan() == (True, None)
    assert client._key == key() and client._state["lastSeen"] == NOW
    assert (tmp_path / "licence/lease.json").read_bytes() == before


def test_simulated_day_no_request_storm_even_with_hourly_restarts(tmp_path, server):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    server.error = "server_error"
    server.calls.clear()
    attempts = []
    for minute in range(24 * 60):
        now = NOW + DAY + minute * 60
        if minute % 60 == 0:
            client = manager(tmp_path, now)
        client._now = lambda: now
        before = len(server.calls)
        try:
            client.refresh(automatic=True)
        except LicenceError:
            pass
        if len(server.calls) != before:
            attempts.append(minute)
    assert attempts == [0, 60, 180, 420, 900]
    assert len(server.calls) == 5
    assert client._failures == 5


@pytest.mark.parametrize("old", [False, True])
def test_usage_counters_and_legacy_lease(tmp_path, server, old):
    envelope = lease(seats=3, seatsUsed=2, movesLeft=1)
    if old:
        payload = json.loads(unb64url(envelope["payload"]))
        payload.pop("seatsUsed")
        payload.pop("movesLeft")
        envelope = sign(payload)
    cache_lease(tmp_path, envelope)
    status = manager(tmp_path).status()
    assert status["state"] == "licensed"
    assert status["pcsUsed"] == (None if old else 2)
    assert status["movesLeft"] == (None if old else 1)


def parse_website_activation(fragment):
    """Port of forms.mjs parseActivation; closed schemas and the same regexes."""
    encoded = fragment.removeprefix("#")
    assert 0 < len(encoded) <= 12000 and re.fullmatch(r"[A-Za-z0-9_-]+", encoded)
    source = json.loads(unb64url(encoded).decode("utf-8", errors="strict"))
    assert type(source) is dict and set(source) == {"key", "install", "fp", "nonce", "app"}
    assert isinstance(source["key"], str) and len(source["key"]) <= 200
    normalized = re.sub(r"[\s-]+", "", source["key"].upper()).removeprefix("CRTR").replace("O", "0").replace("I", "1").replace("L", "1")
    assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{20}", normalized)
    assert re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", source["install"], re.I)
    assert re.fullmatch(r"[A-Za-z0-9_-]{8,128}", source["nonce"])
    assert type(source["fp"]) is dict and set(source["fp"]) == {"uuid", "disk", "guid", "board"}
    assert all(isinstance(v, str) and re.fullmatch(r"(?:[a-f0-9]{32})?", v) for v in source["fp"].values()) and any(source["fp"].values())
    app = source["app"]
    assert type(app) is dict and set(app) == {"version", "build", "platform"}
    assert isinstance(app["version"], str) and len(app["version"]) <= 40 and re.fullmatch(r"\d+\.\d+\.\d+", app["version"], re.ASCII)
    assert re.fullmatch(r"[A-Za-z0-9._+-]{1,40}", app["build"]) and app["platform"] in ("win-x64", "mac-arm64")
    return normalized


@pytest.mark.parametrize("stored", [False, True])
def test_app_offline_link_matches_website_rules(tmp_path, server, monkeypatch, stored):
    monkeypatch.setenv("CRATOR_SITE", "https://site.test")
    client = manager(tmp_path)
    if stored:
        client.activate(key(), terms=terms_for_test())
    request = client.offline_request(None if stored else "crtr-" + key().lower())
    assert parse_website_activation(request["url"].split("#")[1]) == key()
    assert key() not in json.dumps(request) and "payload" not in request
    with pytest.raises(LicenceError) as caught:
        client.offline_request("CRTR-00000-00000-00000-00000")
    assert caught.value.code == "key_format"


@pytest.mark.parametrize("form", [{}, {"contactInfoOnly": "true"}, {"extractContactInfo": "true"}, {"handwritingEngine": "local"}, {"handwritingEngine": "ai-unsure"}, {"setLayout": "true"}])
def test_every_legacy_batch_mode_is_gated_before_launch(agent, form, monkeypatch):
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("runner launched"))
    session = agent.post("/session").json()["sessionId"]
    response = agent.post(f"/session/{session}/run", data=form)
    assert response.status_code == 403 and response.json()["code"] == "licence_unlicensed"


def test_enforced_agent_without_its_manager_refuses_to_scan(agent, monkeypatch):
    import subprocess

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("runner launched"))
    agent.app.state.licence_manager = None  # fail closed, never open
    session = agent.post("/session").json()["sessionId"]
    response = agent.post(f"/session/{session}/run", data={})
    assert response.status_code == 403 and response.json()["code"] == "licence_unlicensed"


@pytest.mark.parametrize("path,body", [("/api/runs/handwriting", {"engine": "template"}), ("/api/runs/handwriting", {"engine": "local", "again": True}), ("/api/runs/handwriting", {"engine": "ai-unsure"}), ("/api/eval/run", {"checkedSheets": True})])
def test_handwriting_and_evaluation_refuse_before_work(agent, path, body):
    response = agent.post(path, json=body)
    assert response.status_code == 403 and response.json()["code"] == "licence_unlicensed"


@pytest.mark.parametrize("flags", [[], ["--generic"], ["--handwritingOnly"], ["--handwritingOnly", "--hwEngine", "local"], ["--handwritingOnly", "--hwEngine", "ai-unsure"], ["--contactInfoOnly"], ["--extractContactInfo"], ["--setLayout"]])
def test_each_runner_entry_refuses_independently(tmp_path, server, monkeypatch, flags):
    import main

    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    monkeypatch.setattr(main, "_run_for_args", lambda a: pytest.fail("sheet reader reached"))
    with pytest.raises(SystemExit) as caught:
        main.entry_point_for_args(main.parse_args(flags))
    assert caught.value.code == 23
    assert not (tmp_path / "outputs").exists()


def test_evaluation_worker_refuses_on_its_own(tmp_path, server, monkeypatch):
    from agent.eval_worker import evaluation_worker
    import src.scoring.pipeline

    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    monkeypatch.setattr(src.scoring.pipeline, "run_evaluation", lambda *a, **k: pytest.fail("evaluation reached"))
    queue = Queue()
    evaluation_worker(str(tmp_path / "output"), None, [], False, False, queue)
    result = queue.get_nowait()
    assert result[0] == "error" and "Start a free demo" in result[1]
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("inprocess", ["0", "1"])
def test_queued_evaluation_rechecks_rights_before_child_or_inline(agent, server, tmp_path, monkeypatch, inprocess):
    import multiprocessing
    import src.scoring.pipeline

    monkeypatch.setenv("CRATOR_EVAL_INPROCESS", inprocess)
    monkeypatch.setattr(multiprocessing, "get_context", lambda *a: pytest.fail("grading child launched"))
    monkeypatch.setattr(src.scoring.pipeline, "run_evaluation", lambda *a, **k: pytest.fail("inline grading reached"))
    folder = tmp_path / "synthetic_results_TEST"
    records = folder / ".crator"
    records.mkdir(parents=True)
    (records / "run.json").write_text("{}")
    (records / "sheets.jsonl").write_text("")
    agent.app.state.run_registry.add(folder)
    queued = []

    def start(kind, work, **kwargs):
        queued.append(work)
        return {"id": "queued_TEST", "state": "queued"}

    monkeypatch.setattr(agent.app.state.jobs, "start", start)
    client = agent.app.state.licence_manager
    client.activate(key(), terms=terms_for_test())
    response = agent.post("/api/eval/run", json={"dir": str(folder), "checkedSheets": True})
    assert response.status_code == 200 and len(queued) == 1
    server.status = "paused"
    assert client.refresh()["reason"] == "paused"
    with pytest.raises(LicenceError) as caught:
        queued[0](None)
    assert caught.value.code == "licence_paused"
    assert sorted(path.name for path in records.iterdir()) == ["run.json", "sheets.jsonl"]


@pytest.mark.parametrize("body", [b"garbage", b"[]", b'{"key":123}'])
def test_offline_key_endpoint_rejects_bad_bodies(agent, body):
    response = agent.post("/api/licence/offline-request", content=body)
    assert response.status_code == 400 and response.json()["code"] == "bad_request"


def test_offline_key_endpoint_keeps_origin_and_size_guards(agent):
    assert agent.post("/api/licence/offline-request", json={"key": key(), "terms": terms_for_test()}, headers={"Origin": "https://untrusted.test"}).status_code == 403
    response = agent.post("/api/licence/offline-request", content=b"x" * 65537)
    assert response.status_code == 400 and response.json()["code"] == "payload_too_large"


def test_frozen_enforcement_cannot_be_disabled_by_environment(monkeypatch):
    from src import build_info
    from src.licensing import config, fingerprint, keys

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(build_info, "LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_LICENSING", "off")
    monkeypatch.setenv("CRATOR_LICENCE_API", "http://127.0.0.1:1")
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A}))
    monkeypatch.setattr(fingerprint, "_smbios", lambda: {"uuid": "SYNTHETIC-NATIVE"})
    monkeypatch.setattr(fingerprint, "_disk_serial", lambda: "TEST-DISK")
    monkeypatch.setattr(fingerprint, "_machine_guid", lambda: "TEST-GUID")
    assert build_info.licensing_enforced()
    assert config.api_base() is config.API_BASE and keys.public_keys() == keys.LICENCE_PUBLIC_KEYS
    assert fingerprint.fingerprint()["fp"] != FP_A


def test_every_licence_api_response_and_logs_redact_full_key(agent, server, caplog, monkeypatch, tmp_path):
    monkeypatch.setenv("CRATOR_SITE", "https://site.test")
    responses = [agent.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()})]
    responses += [agent.get("/api/licence"), agent.post("/api/licence/refresh"), agent.get("/api/licence/offline-request"), agent.post("/api/licence/offline-request", json={"key": key(), "terms": terms_for_test()})]
    server.error = key()
    responses.append(agent.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()}))
    server.error = None
    responses += [agent.post("/api/licence/file", content=b"garbage"), agent.post("/api/licence/file", content=json.dumps(lease(offline=True)))]
    responses.append(agent.post("/api/licence/deactivate"))
    for response in responses:
        assert key() not in response.text
        assert "CRTR-" + key() not in response.text
    assert key() not in caplog.text
    for file in tmp_path.rglob("*.log"):
        assert key() not in file.read_text(errors="replace")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI only")
def test_state_key_is_dpapi_ciphertext_not_plain_or_plain_base64(tmp_path, server):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    raw = (tmp_path / "licence/state.json").read_bytes()
    protected = json.loads(raw)["licenceKey"]
    assert protected["method"] == "dpapi" and key().encode() not in raw
    assert key().encode() not in base64.b64decode(protected["data"])
    assert manager(tmp_path)._key == key()


def test_cancelled_wording_for_both_revocation_errors():
    from src.licensing.messages import message

    assert "cancelled" in message("revoked") and "cancelled" in message("key_revoked")


def test_allowed_template_calibration_drawer_and_designer_paths(agent):
    from tests.test_generic_api import ROOT

    paths = [str(ROOT / "inputs/Input_1.jpeg")]
    tested = agent.post("/api/templates/test", json={"templateId": "olympiad-50", "paths": paths, "imageWidth": 200})
    assert tested.status_code == 200 and tested.json()["sheets"][0]["values"]["F001"] == "C"
    auto = agent.post("/api/templates/calibrate/auto", json={"templateId": "olympiad-50", "paths": paths})
    assert auto.status_code == 200, auto.text
    upload = agent.post("/api/drawer/document", files={"file": ("Synthetic_TEST.jpeg", Path(paths[0]).read_bytes(), "image/jpeg")})
    assert upload.status_code == 200, upload.text
    draft = upload.json()["draftId"]
    assert agent.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}).status_code == 200
    assert agent.post("/api/drawer/autodetect", json={"draftId": draft}).status_code == 200
    assert agent.get("/api/design/schema").status_code == 200
    assert agent.get("/api/design/presets").status_code == 200
