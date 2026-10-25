from telemetry_helpers import contact, terms as terms_for_test
import json
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from licence_helpers import FP_A, FP_B, NOW, VM, FakeServer, cache_lease, key, lease
from agent.version import APP_VERSION
from src.licensing.client import LicenceError, SERVER_ERRORS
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


def manager(tmp_path, now=NOW, fp=FP_A):
    value = LicenceManager(tmp_path, enforced=True, now=lambda: now, collect=lambda: {"fp": fp, "vm": VM})
    value.load_local()
    return value


def test_activation_refresh_deactivate_and_common_fields(tmp_path, server):
    client = manager(tmp_path)
    assert client.status()["state"] == "unlicensed"
    assert client.activate("CRTR-" + key(), terms=terms_for_test())["state"] == "licensed"
    status = client.status()
    assert status["keyHint"] == key()[-5:]
    assert key() not in json.dumps(status)
    assert client.refresh()["state"] == "licensed"
    route, body, user_agent = server.calls[0]
    assert route == "/v1/activate" and user_agent == f"CRATOR/{APP_VERSION}"
    assert set(body) == {"key", "install", "fp", "vm", "app", "os", "move", "terms"}
    assert client.deactivate()["state"] == "unlicensed"
    client.close()
    assert not (tmp_path / "licence/lease.json").exists()


@pytest.mark.parametrize("code", ["key_not_found", "key_paused", "key_revoked", "key_expired", "no_seats", "release_first", "no_moves_left", "not_activated", "not_allowed", "demo_used_on_pc", "demo_ended", "no_scans_left", "rate_limited", "bad_request", "server_error"])
def test_activation_errors_safe_text(tmp_path, server, code):
    server.error = code
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.activate(key(), terms=terms_for_test())
    assert caught.value.code == code
    assert key() not in str(caught.value)
    assert caught.value.retryAfter == 12
    assert client.status()["state"] == "unlicensed"
    client.close()


def test_typo_never_contacts_server(tmp_path, server):
    client = manager(tmp_path)
    with pytest.raises(LicenceError, match="typo"):
        client.activate("CRTR-00000-00000-00000-00000", terms=terms_for_test())
    assert not server.calls


def test_unknown_server_error_cannot_echo_key_as_code(tmp_path, server):
    client = manager(tmp_path)
    server.error = key()
    with pytest.raises(LicenceError) as caught:
        client.activate(key(), terms=terms_for_test())
    assert caught.value.code == "server_error"
    assert key() not in str(caught.value)
    client.close()


def test_move_between_pcs(tmp_path, server):
    a = manager(tmp_path / "a")
    b = manager(tmp_path / "b", fp=FP_B)
    a.activate(key(), terms=terms_for_test())
    with pytest.raises(LicenceError) as caught:
        b.activate(key(), terms=terms_for_test())
    assert caught.value.code == "no_seats" and caught.value.details["movesLeft"] == 2
    with pytest.raises(LicenceError) as caught:
        b.activate(key(), move=True, terms=terms_for_test())
    assert caught.value.code == "release_first"
    assert server.owner == FP_A and server.moves == 2
    a.deactivate()
    assert b.activate(key(), terms=terms_for_test())["state"] == "licensed"
    assert server.moves == 1
    a.close(); b.close()


@pytest.mark.parametrize("changes,clock,fp,state,reason", [
    ({}, NOW, FP_A, "licensed", None),
    ({"status": "paused"}, NOW, FP_A, "readonly", "paused"),
    ({"status": "revoked"}, NOW, FP_A, "readonly", "revoked"),
    ({}, NOW + 10 * 365 * 86400, FP_A, "licensed", None),
    ({"validUntil": NOW + 1}, NOW + 1, FP_A, "readonly", "expired"),
    ({}, NOW - 86401, FP_A, "licensed", None),
    ({"validUntil": NOW + 86400}, NOW - 86401, FP_A, "readonly", "clock_behind"),
    ({"type": "demo", "demo": {"endsAt": NOW + 86400, "scansLeft": 10, "vm": False}}, NOW - 86401, FP_A, "readonly", "clock_behind"),
    ({}, NOW, FP_B, "readonly", "wrong_pc"),
    ({"type": "demo", "demo": {"endsAt": NOW + 86400, "scansLeft": 8214, "vm": False}}, NOW, FP_A, "demo", None),
    ({"type": "demo", "demo": {"endsAt": NOW, "scansLeft": 8214, "vm": False}}, NOW, FP_A, "readonly", "demo_ended"),
    ({"type": "demo", "demo": {"endsAt": NOW + 86400, "scansLeft": 0, "vm": True}}, NOW, FP_A, "readonly", "demo_used_up"),
])
def test_local_states(tmp_path, server, changes, clock, fp, state, reason):
    cache_lease(tmp_path, lease(**changes))
    client = manager(tmp_path, clock, fp)
    assert client.status()["state"] == state
    assert client.status()["reason"] == reason
    assert client.can_scan()[0] == (state in ("licensed", "demo"))


def test_signed_renewal_changes_status_and_failed_renewal_keeps_file(tmp_path, server, monkeypatch):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    original = LicenceStore(tmp_path).read_lease()
    server.error = "key_revoked"
    with pytest.raises(LicenceError):
        client.refresh()
    assert client.status()["state"] == "licensed"
    assert LicenceStore(tmp_path).read_lease() == original
    server.error, server.bad = None, True
    with pytest.raises(LicenceError):
        client.refresh()
    assert LicenceStore(tmp_path).read_lease() == original
    monkeypatch.setenv("CRATOR_LICENCE_API", "http://127.0.0.1:1")
    with pytest.raises(LicenceError) as caught:
        client.refresh()
    assert caught.value.code == "offline"
    assert client.status()["state"] == "licensed"
    monkeypatch.setenv("CRATOR_LICENCE_API", server.url)
    server.bad, server.status = False, "paused"
    assert client.refresh()["reason"] == "paused"
    server.status = "revoked"
    assert client.refresh()["reason"] == "revoked"
    client.close()


def test_automatic_renewal_schedule_and_backoff(tmp_path, server):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    clock = [NOW + 86400]
    client._now = lambda: clock[0]
    server.now = clock[0]
    assert client.renewal_needed()
    client.refresh(automatic=True)
    assert client.status()["leaseExpires"] == clock[0] + 36500 * 86400
    assert not client.renewal_needed()
    clock[0] += 86400
    server.error = "server_error"
    with pytest.raises(LicenceError):
        client.refresh(automatic=True)
    assert not client.renewal_needed()
    clock[0] += 3599
    assert not client.renewal_needed()
    clock[0] += 1
    assert client.renewal_needed()
    with pytest.raises(LicenceError):
        client.refresh(automatic=True)
    assert client._next_attempt == clock[0] + 7200
    client.close()


@pytest.mark.parametrize("change,expected", [({}, None), ({"fp": FP_B}, "wrong_pc"), ({"expires": NOW, "validUntil": NOW}, "expired")])
def test_file_load_checks(tmp_path, server, change, expected):
    client = manager(tmp_path)
    content = json.dumps(lease(**change)).encode()
    if expected:
        with pytest.raises(LicenceError) as caught:
            client.load_licence_file(content)
        assert caught.value.code == expected
    else:
        assert client.load_licence_file(content)["state"] == "licensed"
    client.close()


def test_corrupt_file_and_envelope_never_grant_rights(tmp_path, server):
    store = LicenceStore(tmp_path)
    store.write_lease({**lease(), "sig": "x" * 86})
    client = manager(tmp_path)
    assert client.status()["reason"] == "bad_lease"
    for content in (b"garbage", json.dumps({**lease(), "sig": "x" * 86}).encode()):
        with pytest.raises(LicenceError) as caught:
            client.load_licence_file(content)
        assert caught.value.code == "bad_lease"
    with pytest.raises(LicenceError) as caught:
        client.load_licence_file(b" " * 65537)
    assert caught.value.code == "payload_too_large"


def test_offline_files_renew_with_signed_proof_and_request_contains_key_in_fragment_only(tmp_path, server, monkeypatch):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    assert client.load_licence_file(json.dumps(lease(offline=True)).encode())["offline"]
    calls = len(server.calls)
    client.refresh()
    assert not client.renewal_needed() and len(server.calls) == calls + 1
    assert "lease" in server.calls[-1][1] and "key" not in server.calls[-1][1]
    monkeypatch.setenv("CRATOR_SITE", "https://site.test")
    request = client.offline_request()
    assert request["url"].startswith("https://site.test/activate#")
    from src.licensing.envelope import unb64url

    payload = json.loads(unb64url(request["url"].split("#", 1)[1]))
    assert set(payload) == {"key", "fp", "install", "nonce", "app"}
    assert payload["key"] == key()
    assert key() not in json.dumps(request)
    monkeypatch.delenv("CRATOR_SITE")
    assert not client.offline_request()["available"]
    client.close()


def test_not_connected_and_dev_never_network(tmp_path, monkeypatch):
    monkeypatch.delenv("CRATOR_LICENCE_API", raising=False)
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))
    client = manager(tmp_path)
    assert client.status()["reason"] == "not_connected"
    with pytest.raises(LicenceError) as caught:
        client.activate(key(), terms=terms_for_test())
    assert caught.value.code == "not_connected"
    dev = LicenceManager(tmp_path / "dev", enforced=False, collect=lambda: pytest.fail("fingerprint in dev"))
    dev._client.post = lambda *args: pytest.fail("network in dev")
    dev.start()
    assert dev.activate(key(), terms=terms_for_test())["state"] == "dev"
    assert dev.refresh()["state"] == "dev"
    assert dev.deactivate()["state"] == "dev"
    assert dev.load_licence_file(b"garbage")["state"] == "dev"
    assert dev.can_scan() == (True, None)
    assert dev.features()["evaluateAny"]
    assert not (tmp_path / "dev").exists()


def test_start_never_waits_for_identifier_collection(tmp_path, server):
    release = threading.Event()
    client = LicenceManager(tmp_path, enforced=True, now=lambda: NOW, collect=lambda: (release.wait(2), {"fp": FP_A, "vm": VM})[1])
    started = time.perf_counter()
    client.start()
    assert time.perf_counter() - started < .1
    assert client.status()["state"] == "checking"
    release.set()
    assert client._ready.wait(2)
    assert client.status()["state"] == "unlicensed"
    client.close()


def test_frozen_ignores_all_development_switches(monkeypatch):
    from src import build_info
    from src.licensing import config, fingerprint, keys

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    for name, value in (("CRATOR_LICENSING", "enforce"), ("CRATOR_LICENCE_API", "http://evil.test"), ("CRATOR_SITE", "http://evil.test"), ("CRATOR_LICENCE_TEST_KEYS", "1"), ("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A}))):
        monkeypatch.setenv(name, value)
    assert not build_info.licensing_enforced()
    # A packaged build uses only its built-in production addresses and keys, never the planted switches.
    assert config.api_base() == config.API_BASE and "evil" not in config.api_base()
    assert config.site_base() == config.SITE_BASE and "evil" not in config.site_base()
    assert keys.public_keys() == keys.LICENCE_PUBLIC_KEYS and not any(kid.startswith("test-") for kid in keys.public_keys())
    monkeypatch.setattr(fingerprint.sys, "platform", "linux")
    assert fingerprint.fingerprint()["fp"] != FP_A


@pytest.fixture
def agent(tmp_path, monkeypatch, server):
    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    with TestClient(create_app()) as client:
        value = manager(tmp_path)
        client.app.state.licence_manager.close()
        client.app.state.licence_manager = value
        yield client


@pytest.mark.parametrize("path,body", [("/session/missing/run", None), ("/api/runs/handwriting", {}), ("/api/eval/run", {})])
def test_all_scan_gates_and_open_routes(agent, path, body):
    response = agent.post(path, json=body)
    assert response.status_code == 403
    assert response.json()["code"] == "licence_unlicensed"
    assert agent.get("/health").status_code == 200
    assert agent.get("/api/templates").status_code == 200


def test_agent_actions_origin_file_limits_and_signed_pause(agent, server):
    response = agent.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()})
    assert response.status_code == 200 and response.json()["state"] == "licensed"
    assert key() not in response.text
    server.status = "paused"
    assert agent.post("/api/licence/refresh").json()["reason"] == "paused"
    assert agent.post("/api/eval/run", json={}).json()["code"] == "licence_paused"
    assert agent.post("/api/licence/file", content=b"x" * 65537).json()["code"] == "payload_too_large"
    assert agent.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()}, headers={"Origin": "https://untrusted.test"}).status_code == 403
    assert agent.post("/api/licence/activate", json={"key": key(), "move": "true"}).json()["code"] == "bad_request"
    assert agent.get("/api/licence/offline-request").json()["available"] is False
    assert agent.post("/api/licence/file", content=json.dumps(lease())).json()["state"] == "licensed"
    assert agent.post("/api/licence/deactivate").json()["state"] == "unlicensed"


def test_dev_agent_keeps_existing_routes_unchanged(tmp_path, monkeypatch):
    from agent.app import create_app

    monkeypatch.delenv("CRATOR_LICENSING", raising=False)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    with TestClient(create_app()) as client:
        assert client.app.state.licence_manager is None
        assert client.get("/api/licence").json()["state"] == "dev"
        assert client.post("/session/missing/run").status_code == 404
        assert client.post("/api/runs/handwriting", json={}).status_code == 400
        assert client.post("/api/eval/run", json={}).status_code == 400


@pytest.mark.parametrize("reason,changes,clock,fp", [
    ("paused", {"status": "paused"}, NOW, FP_A),
    ("revoked", {"status": "revoked"}, NOW, FP_A),
    ("expired", {"validUntil": NOW + 30 * 86400}, NOW + 30 * 86400, FP_A),
    ("wrong_pc", {}, NOW, FP_B),
    ("clock_behind", {"validUntil": NOW + 86400}, NOW - 86401, FP_A),
    ("demo_ended", {"type": "demo", "demo": {"endsAt": NOW, "scansLeft": 100, "vm": False}}, NOW, FP_A),
    ("demo_used_up", {"type": "demo", "demo": {"endsAt": NOW + 86400, "scansLeft": 0, "vm": False}}, NOW, FP_A),
])
def test_each_readonly_reason_on_every_gate(agent, server, tmp_path, reason, changes, clock, fp):
    cache_lease(tmp_path, lease(**changes))
    agent.app.state.licence_manager.close()
    agent.app.state.licence_manager = manager(tmp_path, clock, fp)
    for path in ("/session/missing/run", "/api/runs/handwriting", "/api/eval/run"):
        response = agent.post(path, json={})
        if reason in ("demo_ended", "demo_used_up") and path != "/session/missing/run":
            # Phase 3 allows existing sealed demo work after the scan limit.
            # With no results folder supplied, ordinary input validation applies.
            assert response.status_code == 400
            continue
        assert response.status_code == 403
        assert response.json()["code"] == "licence_" + reason


def test_pc_time_writes_at_most_once_a_minute_and_signed_time_advances(tmp_path, server, monkeypatch):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    clock = [NOW]
    client._now = lambda: clock[0]
    writes = []
    original = client._store.write_state

    def save(state, fp):
        writes.append(state["lastSeen"])
        original(state, fp)

    monkeypatch.setattr(client._store, "write_state", save)
    for tick in range(1, 60):
        clock[0] = NOW + tick
        client.status()
    assert writes == []
    clock[0] = NOW + 60
    client.status()
    assert writes == [NOW + 60]
    server.now = NOW + 900
    client.refresh()
    assert client._state["lastSeen"] == NOW + 900
    assert writes[-1] == NOW + 900
    client.close()


def test_renewal_backoff_survives_restart(tmp_path, server):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    client._now = lambda: NOW + 86400
    server.error = "server_error"
    with pytest.raises(LicenceError):
        client.refresh(automatic=True)
    client.close()
    restarted = manager(tmp_path, NOW + 86400 + 3599)
    assert not restarted.renewal_needed()
    restarted._now = lambda: NOW + 86400 + 3600
    assert restarted.renewal_needed()
    restarted.close()


def test_state_deletion_does_not_undo_signed_issue_time(tmp_path, server):
    LicenceStore(tmp_path).write_lease(lease(validUntil=NOW + 86400))
    client = manager(tmp_path, NOW - 7 * 86400)
    assert client.status()["reason"] == "clock_behind"
    assert client._state["lastSeen"] == NOW


def test_restart_preserves_install_and_protected_key(tmp_path, server):
    first = manager(tmp_path)
    status = first.activate(key(), terms=terms_for_test())
    first.close()
    restarted = manager(tmp_path)
    assert restarted.status()["installId"] == status["installId"]
    assert restarted.status()["keyHint"] == key()[-5:]
    assert restarted.refresh()["state"] == "licensed"
    restarted.close()


def test_disk_write_failure_does_not_replace_permission(tmp_path, server, monkeypatch):
    client = manager(tmp_path)
    client.activate(key(), terms=terms_for_test())
    original = LicenceStore(tmp_path).read_lease()
    server.status = "paused"

    def failed(*args):
        raise OSError("TEST read-only drive")

    monkeypatch.setattr(client._store, "write_state", failed)
    with pytest.raises(LicenceError) as caught:
        client.refresh()
    assert caught.value.code == "server_error"
    assert client.status()["state"] == "licensed"
    assert LicenceStore(tmp_path).read_lease() == original
    client.close()


def test_start_demo_stores_protected_key_lease_and_resumes(tmp_path, server):
    client = manager(tmp_path)
    accepted = terms_for_test()
    client._failures, client._next_attempt = 3, NOW + 1000
    assert client.start_demo(accepted, contact())["state"] == "demo"
    assert client._key == key()
    assert client._failures == client._next_attempt == 0
    state = LicenceStore(tmp_path).load_state(FP_A)
    assert state["terms"] == accepted
    assert key() not in json.dumps(state)
    assert LicenceStore(tmp_path).read_lease()
    route, body, _ = server.calls[-1]
    assert route == "/v1/demo/start"
    assert set(body) == {"install", "fp", "vm", "app", "os", "terms", "contact"}
    assert body["terms"] == accepted and body["contact"] == {**contact(), "gstin": "", "billingName": "", "billingAddress": ""}
    client.close()
    resumed = manager(tmp_path)
    assert resumed._key == key()
    assert resumed.start_demo(accepted, contact())["state"] == "demo"
    assert resumed.refresh()["state"] == "demo"
    assert server.calls[-1][1]["key"] == key()
    resumed.close()


@pytest.mark.parametrize("code", sorted(SERVER_ERRORS))
def test_start_demo_errors_preserve_state(tmp_path, server, code):
    server.error = code
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms_for_test(), contact())
    assert caught.value.code == code
    assert caught.value.retryAfter == 12
    assert key() not in str(caught.value)
    assert client.status()["state"] == "unlicensed"
    assert client._key is None
    client.close()


@pytest.mark.parametrize("terms", [None, {}, {"institution": "School"}])
def test_start_demo_requires_terms_before_network(tmp_path, server, terms):
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms, contact())
    assert caught.value.code == "bad_request"
    assert server.calls == []
    client.close()


def test_start_demo_not_connected_and_offline(tmp_path, server, monkeypatch):
    client = manager(tmp_path)
    monkeypatch.delenv("CRATOR_LICENCE_API")
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms_for_test(), contact())
    assert caught.value.code == "not_connected"
    monkeypatch.setenv("CRATOR_LICENCE_API", "http://127.0.0.1:1")
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms_for_test(), contact())
    assert caught.value.code == "offline"
    assert client._key is None
    client.close()


@pytest.mark.parametrize("returned", [None, 123, "", "CRTR-00000-00000-00000-00000"])
def test_start_demo_rejects_invalid_returned_key(tmp_path, server, returned):
    server.demo_key = returned
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms_for_test(), contact())
    assert caught.value.code == "server_error"
    assert client._key is None
    client.close()


def test_start_demo_rejects_bad_lease(tmp_path, server):
    server.bad = True
    client = manager(tmp_path)
    with pytest.raises(LicenceError) as caught:
        client.start_demo(terms_for_test(), contact())
    assert caught.value.code == "bad_lease"
    assert client._key is None
    client.close()


def test_agent_demo_start_checks_body_terms_origin_and_size(agent, server):
    for content in [b"null", b"[]", b"broken", b"{}", b'{"terms": null}']:
        assert agent.post("/api/licence/demo/start", content=content).json()["code"] == "bad_request"
    assert not server.calls
    assert agent.post("/api/licence/demo/start", json={"terms": terms_for_test()}).json()["code"] == "bad_request"
    assert not server.calls
    accepted = {"terms": terms_for_test(), "contact": contact()}
    assert agent.post("/api/licence/demo/start", json=accepted,
        headers={"Origin": "https://untrusted.test"}).status_code == 403
    assert agent.post("/api/licence/demo/start", content=b"x" * 65537).json()["code"] == "payload_too_large"
    response = agent.post("/api/licence/demo/start", json=accepted)
    assert response.status_code == 200 and response.json()["state"] == "demo"
    assert key() not in response.text
    assert agent.post("/api/licence/demo/start", json=accepted).json()["state"] == "demo"


@pytest.mark.parametrize("code", ["demo_busy", "demo_used_on_pc", "rate_limited", "bad_request", "server_error", "offline"])
def test_agent_demo_start_maps_errors(agent, server, code):
    server.error = code if code != "offline" else None
    if code == "offline":
        from src.licensing.client import OfflineError
        agent.app.state.licence_manager._client.post = lambda *args: (_ for _ in ()).throw(OfflineError())
    response = agent.post("/api/licence/demo/start", json={"terms": terms_for_test(), "contact": contact()})
    assert response.status_code >= 400
    assert response.json()["code"] == code
    assert key() not in response.text
