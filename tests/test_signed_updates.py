"""All keys, builds, machines, registry readers and servers here are TEST-only."""

import base64
import io
import json
import zipfile
from pathlib import Path

import pytest

from agent.updater import (
    APP_VERSION, MAC_ASSET_NAME, RELEASES_BASE, MacUpdateManager, UpdateError,
    UpdateManager, apply_staged_update, discover_latest_release, download_verified, releases_base,
)
from licence_helpers import FP_A, NOW, VM, cache_lease, lease
from release_helpers import KEYS, VERSION, ReleaseServer, manifest, signed
from src.licensing.keys import release_public_keys
from src.licensing.manager import LicenceManager
from src.licensing.messages import message
from src.licensing.releases import MAX_MANIFEST_BYTES, ReleaseVerificationError, release_day_end, verify_release
from test_updater import create_valid_package


@pytest.fixture
def feed(monkeypatch):
    server = ReleaseServer()
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_RELEASES_BASE", server.url)
    yield server
    server.close()


def manager(tmp_path, rights=None, registry=None, mac=False):
    kind = MacUpdateManager if mac else UpdateManager
    extra = {"downloads_dir": tmp_path / "Downloads", "open_download": lambda path: None} if mac else {}
    return kind(
        lambda: False, packaged=True, status_path=tmp_path / "updates/status.json",
        licence_status=lambda: rights or {"state": "dev"}, registry_reader=registry or (lambda: False),
        **({"layout_probe": lambda: True} if not mac else {}),
        **extra,
    )


@pytest.mark.parametrize("kid", ["test-rel-a", "test-rel-b"])
def test_valid_exact_bytes_and_backup(kid):
    data = manifest(kid=kid)
    raw, signature = signed(data)
    public = {key: value["public_raw_b64"] for key, value in KEYS.items()}
    assert verify_release(raw, signature, public) == data


@pytest.mark.parametrize("kind", ["json", "signature", "unknown", "whitespace"])
def test_signature_tampering_and_unknown_kid(kind, feed, tmp_path):
    raw, signature = signed(feed.data)
    if kind == "json":
        feed.raw_override = raw.replace(b"TEST release", b"FAKE release")
    elif kind == "whitespace":
        feed.raw_override = raw + b" "
    elif kind == "unknown":
        feed.raw_override = raw.replace(b"test-rel-a", b"unknown-id")
    else:
        feed.signature_override = (b"A" if signature[:1] != b"A" else b"B") + signature[1:]
    status = manager(tmp_path).check()
    assert status["state"] == "verification_failed"
    assert status["message"] == "The update could not be verified, so it was not installed."
    assert not status["updateAvailable"]
    assert not (tmp_path / "updates/newest.json").exists()


@pytest.mark.parametrize("field", sorted(manifest()))
def test_missing_manifest_fields(field):
    data = manifest()
    del data[field]
    raw, sig = signed(data, signing_kid="test-rel-a")
    with pytest.raises(ReleaseVerificationError):
        verify_release(raw, sig, {"test-rel-a": KEYS["test-rel-a"]["public_raw_b64"]})


@pytest.mark.parametrize("field,value", [
    ("extra", True), ("v", True), ("v", 2), ("version", 9), ("version", "v9.1.0"),
    ("version", "09.1.0"), ("date", "2026-02-30"), ("date", 1), ("minVersion", None),
    ("channel", "beta"), ("entitlement", "trial"), ("notes", []), ("notes", "x" * 16385),
    ("assets", {}), ("assets", []), ("minVersion", "10.0.0"),
])
def test_extra_fields_and_invalid_types(field, value):
    data = manifest(**{field: value})
    raw, sig = signed(data)
    with pytest.raises(ReleaseVerificationError):
        verify_release(raw, sig, {"test-rel-a": KEYS["test-rel-a"]["public_raw_b64"]})


@pytest.mark.parametrize("field,value", [
    ("extra", True), ("size", True), ("size", 0), ("size", 2 ** 31 + 1), ("sha256", "A" * 64),
    ("sha256", None), ("platform", []), ("platform", "linux"), ("name", "../CRATOR.zip"),
])
def test_invalid_asset_fields(field, value):
    data = manifest()
    data["assets"][0][field] = value
    raw, sig = signed(data)
    with pytest.raises(ReleaseVerificationError):
        verify_release(raw, sig, {"test-rel-a": KEYS["test-rel-a"]["public_raw_b64"]})


def test_duplicate_fields_platforms_and_limits(feed, tmp_path):
    data = manifest()
    raw, sig = signed(data, raw=json.dumps(data).replace('"v": 1', '"v": 1, "v": 1').encode())
    with pytest.raises(ReleaseVerificationError):
        verify_release(raw, sig, release_public_keys())
    feed.raw_override = b" " * (MAX_MANIFEST_BYTES + 1)
    assert manager(tmp_path).check()["state"] == "verification_failed"
    feed.raw_override = None
    feed.data["assets"][1] = feed.data["assets"][0].copy()
    assert manager(tmp_path).check()["state"] == "verification_failed"
    feed.data = manifest()
    feed.signature_override = b"A" * 129
    assert manager(tmp_path).check()["state"] == "verification_failed"


def test_newest_persists_and_rejects_older_signed_metadata(feed, tmp_path):
    raw, signature = signed(feed.data, raw=json.dumps(feed.data, indent=1).encode() + b"\n")
    feed.raw_override, feed.signature_override = raw, signature
    assert manager(tmp_path).check()["state"] == "available"
    receipt = json.loads((tmp_path / "updates/newest.json").read_bytes())
    assert set(receipt) == {"manifest", "signature"}
    assert base64.b64decode(receipt["manifest"]) == raw
    assert receipt["signature"].encode("ascii") == signature
    assert verify_release(base64.b64decode(receipt["manifest"]), signature)["version"] == VERSION
    assert not (tmp_path / "updates/newest.backup.json").exists()
    feed.raw_override = feed.signature_override = None
    feed.data = manifest(version="9.0.0")
    status = manager(tmp_path).check()
    assert status["state"] == "stale"
    assert not status["updateAvailable"]
    assert json.loads((tmp_path / "updates/newest.json").read_bytes()) == receipt


def test_newest_receipt_is_written_only_for_newer_release(feed, tmp_path, monkeypatch):
    from agent import updater

    original = updater.atomic_json
    writes = []

    def observe_write(path, receipt):
        writes.append(receipt)
        original(path, receipt)

    monkeypatch.setattr(updater, "atomic_json", observe_write)
    value = manager(tmp_path)
    assert value.check()["state"] == "available"
    assert value.check()["state"] == "available"
    feed.data = manifest(version="9.0.0")
    assert value.check()["state"] == "stale"
    feed.data = manifest(version="9.2.0")
    assert value.check()["state"] == "available"
    assert len(writes) == 2
    receipt = json.loads(value._seen_path.read_bytes())
    assert verify_release(base64.b64decode(receipt["manifest"]), receipt["signature"].encode())["version"] == "9.2.0"


@pytest.mark.parametrize("condition,state", [
    ("equal", "current"), ("older", "current"), ("blocked", "blocked"),
    ("minimum", "website_required"), ("no_asset", "no_asset"),
])
def test_release_refusals_no_download(feed, tmp_path, condition, state):
    rights = {"state": "licensed", "type": "paid", "blockedVersions": []}
    if condition == "equal":
        feed.data = manifest(version=APP_VERSION)
    if condition == "older":
        feed.data = manifest(version="1.0.0")
    if condition == "blocked":
        rights["blockedVersions"] = [VERSION]
    if condition == "minimum":
        feed.data["minVersion"] = "8.0.0"
    if condition == "no_asset":
        feed.data["assets"] = [feed.data["assets"][1]]
    value = manager(tmp_path, rights)
    status = value.check()
    assert status["state"] == state
    assert not status["updateAvailable"] and "downloadUrl" not in status
    with pytest.raises(UpdateError):
        value.prepare_and_launch(tmp_path / "install", "127.0.0.1", 18791)
    assert not any(path.endswith(".zip") for path in feed.requests)


@pytest.mark.parametrize("entitlement,rights,allowed", [
    ("free", {"state": "unlicensed"}, True),
    ("paid", {"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09")}, True),
    ("paid", {"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09") - 1}, False),
    ("paid", {"state": "licensed", "type": "paid", "updatesUntil": None}, False),
    ("paid", {"state": "unlicensed"}, False),
    ("paid", {"state": "demo", "type": "demo"}, True),
    ("paid", {"state": "dev"}, True),
])
def test_entitlement_never_downloads_uncovered_paid(feed, tmp_path, entitlement, rights, allowed):
    feed.data["entitlement"] = entitlement
    value = manager(tmp_path, rights, mac=allowed)
    assert value.check()["updateAvailable"] is allowed
    if allowed:
        result = value.prepare_and_launch(tmp_path / "install", "127.0.0.1", 18791)
        assert result["state"] == "downloaded"
        assert Path(result["downloadPath"]).read_bytes() == feed.content
        assert any(path.endswith(".zip") for path in feed.requests)
    else:
        with pytest.raises(UpdateError, match="updates renewal|updates plan"):
            value.prepare_and_launch(tmp_path / "install", "127.0.0.1", 18791)
        assert value.status()["state"] == "renewal_required"
        assert not any(path.endswith(".zip") for path in feed.requests)


def test_install_rechecks_rollout_and_coverage(feed, tmp_path):
    rights = {"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09")}
    value = manager(tmp_path, rights)
    assert value.check()["updateAvailable"]
    rights["blockedVersions"] = [VERSION]
    with pytest.raises(UpdateError, match="paused"):
        value.prepare_and_launch(tmp_path / "install", "127.0.0.1", 18791)
    assert not any(path.endswith(".zip") for path in feed.requests)


@pytest.mark.parametrize("failure", ["short", "long", "hash", "redirect"])
def test_signed_download_failures_leave_no_archive(feed, tmp_path, failure):
    release = discover_latest_release()
    if failure == "short":
        feed.content = b"x"
    elif failure == "long":
        feed.content += b"extra"
    elif failure == "hash":
        feed.content = b"FAKE zip"
    else:
        feed.redirect = "https://untrusted.invalid/stolen.zip"
    destination = tmp_path / "download.zip"
    with pytest.raises(UpdateError, match="could not be verified"):
        download_verified(release, destination)
    assert not destination.exists()
    assert not destination.with_suffix(".part").exists()


@pytest.mark.parametrize("healthy", [True, False])
def test_signed_feed_real_stage_switch_and_rollback(feed, tmp_path, monkeypatch, healthy):
    from versioned_helpers import archive_package, create_install, fake_processes

    package = create_valid_package(tmp_path / "source", VERSION)
    install = create_install(tmp_path / "install")
    archive = archive_package(package, tmp_path / "release_TEST.zip")
    feed.content = archive.read_bytes()
    feed.data = manifest(content=feed.content)
    launches = []
    monkeypatch.setattr("agent.updater.subprocess.Popen", lambda args, **kwargs: launches.append(args))
    value = manager(tmp_path)
    assert value.check()["state"] == "available"
    result = value.prepare_and_launch(install, "127.0.0.1", 18791)
    assert result["started"]
    payload_path = Path(launches[0][2])
    data = json.loads(payload_path.read_bytes())
    # The fake Popen did not inherit a real handle; acquire the lock normally in the helper.
    data.pop("lockHandle", None)
    payload_path.write_text(json.dumps(data))
    fake_processes(monkeypatch, healthy)
    assert apply_staged_update(payload_path) == (0 if healthy else 1)
    assert (install / "CRATOR.exe").read_bytes() == b"TEST fixed bootstrap"
    pointer = json.loads((install / "current.json").read_bytes())
    assert pointer["active"] == (f"versions/{VERSION}-new_TEST" if healthy else f"versions/{APP_VERSION}-old")
    assert manager(tmp_path).status()["state"] == ("updated" if healthy else "rolled_back")


def test_mac_uses_signed_manifest_and_hash(feed, tmp_path):
    value = MacUpdateManager(
        lambda: False, packaged=True, status_path=tmp_path / "updates/status.json",
        downloads_dir=tmp_path / "Downloads", open_download=lambda path: None,
        licence_status=lambda: {"state": "demo", "type": "demo"}, registry_reader=lambda: False,
    )
    feed.data["entitlement"] = "paid"
    assert value.check()["assetName"] == f"CRATOR-{VERSION}-mac-arm64.zip"
    result = value.prepare_and_launch(tmp_path / "app", "127.0.0.1", 18791)
    assert result["requiresManualInstall"] and not result["started"]
    assert Path(result["downloadPath"]).read_bytes() == feed.content


@pytest.mark.parametrize("policy", [False, True])
def test_lab_setting_and_policy_no_network(feed, tmp_path, policy):
    value = manager(tmp_path, registry=lambda: policy)
    if not policy:
        value.save_settings(True)
        value = manager(tmp_path)
    assert value.status()["state"] == "managed"
    assert value.check()["message"] == "Updates are managed by your IT team."
    assert value.prepare_and_launch(tmp_path / "app", "127.0.0.1", 18791)["state"] == "managed"
    assert feed.requests == []
    if policy:
        with pytest.raises(UpdateError, match="IT team"):
            value.save_settings(False)
    else:
        assert value.save_settings(False)["updatesDisabled"] is False


def test_frozen_ignores_release_source_and_test_keys(feed, monkeypatch):
    monkeypatch.setattr("sys.frozen", True, raising=False)
    assert releases_base() == RELEASES_BASE
    assert "test-rel-a" not in release_public_keys()


def test_redirect_rejected_before_destination_is_contacted(feed, tmp_path):
    destination_server = ReleaseServer()
    try:
        feed.redirect = destination_server.url + "/forbidden.zip"
        with pytest.raises(UpdateError):
            download_verified(discover_latest_release(), tmp_path / "TEST.zip")
        assert destination_server.requests == []
    finally:
        destination_server.close()


def test_policy_changed_after_check_stops_all_network(feed, tmp_path):
    disabled = [False]
    value = manager(tmp_path, registry=lambda: disabled[0])
    assert value.check()["updateAvailable"]
    requests = list(feed.requests)
    disabled[0] = True
    assert value.status()["state"] == "managed"
    assert value.check()["state"] == "managed"
    assert value.prepare_and_launch(tmp_path / "install", "127.0.0.1", 18791)["state"] == "managed"
    assert feed.requests == requests


def test_update_state_uses_user_data_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path))
    value = UpdateManager(lambda: False, packaged=False, registry_reader=lambda: False)
    assert value._seen_path == tmp_path / "updates/newest.json"
    value.save_settings(True)
    assert json.loads((tmp_path / "updates/settings.json").read_text()) == {"disableUpdates": True}


def test_corrupt_newest_does_not_block_newer_update(feed, tmp_path, caplog):
    folder = tmp_path / "updates"
    folder.mkdir()
    (folder / "newest.json").write_text("{bad json}")
    value = manager(tmp_path, mac=True)
    assert value.check()["state"] == "available"
    assert "Ignoring invalid update history" in caplog.text
    result = value.prepare_and_launch(tmp_path / "app", "127.0.0.1", 18791)
    assert result["state"] == "downloaded"
    assert Path(result["downloadPath"]).read_bytes() == feed.content
    receipt = json.loads((folder / "newest.json").read_bytes())
    assert verify_release(base64.b64decode(receipt["manifest"]), receipt["signature"].encode())["version"] == VERSION


def test_uncovered_build_api_refusal_has_correct_date(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from agent.licence import require_scan
    from src.licensing.client import LicenceError

    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setattr("src.build_info.RELEASE_DATE", "2026-10-09")
    monkeypatch.setattr("src.build_info.ENTITLEMENT", "paid")
    cache_lease(tmp_path, lease(updatesUntil=release_day_end("2026-10-08")))
    value = LicenceManager(tmp_path, enforced=True, now=lambda: NOW, collect=lambda: {"fp": FP_A, "vm": VM})
    value.load_local()
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(licence_manager=value)))
    with pytest.raises(LicenceError, match="until 8 October 2026") as caught:
        require_scan(request)
    assert caught.value.code == "licence_update_not_covered"


@pytest.mark.parametrize("blocked", ["9.1.0", [1], ["v9.1.0"], None])
def test_rollout_policy_requires_valid_signed_version_list(tmp_path, monkeypatch, blocked):
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    cache_lease(tmp_path, lease(blockedVersions=blocked))
    value = LicenceManager(tmp_path, enforced=True, now=lambda: NOW, collect=lambda: {"fp": FP_A, "vm": VM})
    value.load_local()
    assert value.status()["reason"] == "bad_lease"


@pytest.mark.parametrize("kind,covered,enforced,state", [
    ("paid", False, True, "readonly"), ("paid", True, True, "licensed"),
    ("demo", False, True, "demo"), ("paid", False, False, "dev"),
])
def test_manually_installed_paid_build_keeps_valid_lease(tmp_path, monkeypatch, kind, covered, enforced, state):
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setattr("src.build_info.RELEASE_DATE", "2026-10-09")
    monkeypatch.setattr("src.build_info.ENTITLEMENT", "paid")
    end = release_day_end("2026-10-09")
    changes = {"type": kind, "updatesUntil": end if covered else end - 1}
    if kind == "demo":
        changes["demo"] = {"endsAt": NOW + 86400, "scansLeft": 5, "vm": False}
    envelope = lease(**changes)
    cache_lease(tmp_path, envelope)
    value = LicenceManager(tmp_path, enforced=enforced, now=lambda: NOW, collect=lambda: {"fp": FP_A, "vm": VM})
    value.load_local()
    assert value.status()["state"] == state
    if state == "readonly":
        assert value.status()["reason"] == "update_not_covered"
        assert not value.can_scan()[0]
        assert value._store.read_lease() == envelope
        assert "until 8 October 2026." in message("update_not_covered", end - 1)
        assert "does not include paid updates" in message("update_not_covered", None)
        # A renewed/imported covered lease fixes the build without reinstalling.
        value._accept(lease(updatesUntil=end), imported=True)
        assert value.status()["state"] == "licensed"
