"""Lifetime rights, large timestamps and optional checks use local TEST grants."""

import json

import pytest

from licence_helpers import FP_A, NOW, cache_lease, key, lease
from telemetry_helpers import terms as terms_for_test
from test_licence_manager import agent, manager, server
from src.licensing.client import LicenceError
from src.licensing.clock import DAY, effective_now
from src.licensing.manager import checked_lease
from src.licensing.messages import message

FAR = NOW + 36500 * DAY
GUIDANCE = "This licence is active on another PC. On that PC, open Settings → Licence → Move this licence to another PC, then activate here. If that PC no longer works, contact us."


@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.parametrize("clock", [NOW - 20 * 365 * DAY, NOW, NOW + 10 * 365 * DAY])
def test_lifetime_works_offline_for_years_with_a_frozen_or_wrong_clock(tmp_path, server, offline, clock):
    envelope = lease(offline=offline, expires=FAR)
    cache_lease(tmp_path, envelope)
    client = manager(tmp_path, clock)
    client.start = lambda: None
    client._client.post = lambda *_: pytest.fail("local use contacted the network")
    for _ in range(3):
        assert client.can_scan() == (True, None)
        assert client.status()["renewDue"] is None
        assert client.features()["evaluateAny"]
    client.close()
    restarted = manager(tmp_path, clock)
    assert restarted.can_scan() == (True, None)
    restarted.close()


@pytest.mark.parametrize("offline", [False, True])
def test_import_and_clock_math_accept_expiry_beyond_unsigned_32_bit(tmp_path, server, offline):
    assert FAR > 2 ** 32
    envelope = lease(expires=FAR, validUntil=FAR, offline=offline)
    assert checked_lease(envelope)["expires"] == FAR
    client = manager(tmp_path)
    client.start = lambda: None
    assert client.load_licence_file(json.dumps(envelope).encode())["state"] == "licensed"
    client.accept_terms(terms_for_test())
    client._now = lambda: FAR - 1
    assert client.can_scan() == (True, None)
    assert effective_now(FAR - 1, NOW, NOW) == (FAR - 1, None)
    client._now = lambda: FAR
    assert client.status()["reason"] == "expired"
    client.close()


@pytest.mark.parametrize("kind", ["demo", "dated", "lifetime"])
@pytest.mark.parametrize("guard", ["rollback", "untrusted"])
def test_clock_guard_only_applies_to_time_limited_rights(tmp_path, server, kind, guard):
    changes = {"validUntil": NOW + DAY} if kind == "dated" else {}
    if kind == "demo":
        changes = {"type": "demo", "demo": {"endsAt": NOW + DAY, "scansLeft": 10, "vm": False}}
    cache_lease(tmp_path, lease(**changes))
    client = manager(tmp_path, NOW - 2 * DAY if guard == "rollback" else NOW)
    if guard == "untrusted":
        client._clock_untrusted = True
    expected = "clock_behind" if guard == "rollback" else "bad_lease"
    assert client.status()["reason"] == (None if kind == "lifetime" else expected)
    client.close()


@pytest.mark.parametrize("offline", [False, True])
def test_silent_failed_renewal_keeps_lifetime_rights_and_backoff(tmp_path, server, offline):
    client = manager(tmp_path)
    client.start = lambda: None
    client.activate(key(), terms=terms_for_test())
    if offline:
        client.load_licence_file(json.dumps(lease(offline=True)).encode())
    clock = NOW + 10 * 365 * DAY
    client._now = lambda: clock
    before = client._store.read_lease()
    server.error = "server_error"
    assert client.renewal_needed()
    with pytest.raises(LicenceError):
        client.refresh(automatic=True)
    assert client._store.read_lease() == before
    assert client.can_scan() == (True, None)
    assert client.status()["renewDue"] is None
    assert client._next_attempt == clock + 3600
    assert not client.renewal_needed()
    client.close()


def test_release_first_message_and_agent_conflict(agent, server):
    assert message("release_first") == GUIDANCE
    server.error = "release_first"
    response = agent.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()})
    assert response.status_code == 409
    assert response.json()["code"] == "release_first"
    assert response.json()["message"] == GUIDANCE


def test_agent_import_reports_always_without_renewal_deadline(agent):
    response = agent.post("/api/licence/file", content=json.dumps(lease(offline=True, expires=FAR)))
    assert response.status_code == 200
    assert response.json()["leaseExpires"] == FAR
    assert response.json()["validUntil"] is None
    assert response.json()["renewDue"] is None


def test_wrong_clock_still_receives_owner_changes_with_daily_cadence(tmp_path, server):
    client = manager(tmp_path)
    client.start = lambda: None
    client.activate(key(), terms=terms_for_test())
    clock = [NOW - 20 * 365 * DAY]
    client._now = lambda: clock[0]
    assert client.can_scan() == (True, None)
    assert client.renewal_needed()
    client.refresh(automatic=True)
    assert not client.renewal_needed()
    clock[0] += DAY
    server.status = "revoked"
    assert client.renewal_needed()
    assert client.refresh(automatic=True)["reason"] == "revoked"
    client.close()


@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.parametrize("days", [30, 365, 36500])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_undated_paid_grants_keep_their_signed_expiry(tmp_path, server, offline, days, offset):
    expires = NOW + days * DAY
    envelope = lease(expires=expires, offline=offline)
    assert checked_lease(envelope)["validUntil"] is None
    cache_lease(tmp_path, envelope)
    client = manager(tmp_path, expires + offset)
    client.start = lambda: None
    client._client.post = lambda *_: pytest.fail("expiry check contacted the network")
    expected = None if offset < 0 else "expired"
    assert client.status()["reason"] == expected
    assert client.can_scan() == (expected is None, expected)
    client.close()
    restarted = manager(tmp_path, expires + offset)
    assert restarted.can_scan() == (expected is None, expected)
    restarted.close()


@pytest.mark.parametrize("offline", [False, True])
def test_undated_paid_expiry_uses_pc_time_without_clock_guard_math(tmp_path, server, monkeypatch, offline):
    cache_lease(tmp_path, lease(offline=offline, expires=FAR))
    client = manager(tmp_path)
    client.start = lambda: None
    client._state["lastSeen"] = FAR + DAY
    client._clock_untrusted = True
    monkeypatch.setattr("src.licensing.manager.effective_now", lambda *_: pytest.fail("undated paid grant used clock guard"))
    assert client.can_scan() == (True, None)
    client._now = lambda: FAR
    assert client.can_scan() == (False, "expired")
    client.close()
