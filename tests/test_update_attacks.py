"""Independent update-channel attacks. Only loopback servers and published TEST keys."""

import base64
import http.client
import io
import json
import socket
import sys
import stat
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.serialization import load_der_private_key
from fastapi.testclient import TestClient

from agent import updater
from licence_helpers import KEYS as LICENCE_KEYS, lease
from release_helpers import KEYS, VERSION, manifest, signed
from src.licensing.envelope import b64url
from src.licensing.keys import LICENCE_PUBLIC_KEYS, RELEASE_PUBLIC_KEYS, public_keys, release_public_keys
from src.licensing.releases import MAX_MANIFEST_BYTES, MAX_SIGNATURE_BYTES, release_day_end
from test_signed_updates import feed, manager


def unchanged_install(tmp_path, monkeypatch):
    install = tmp_path / "installed_TEST"
    from versioned_helpers import create_install
    create_install(install)
    marker = install / "CRATOR.exe"
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *a, **k: pytest.fail("No rejected update may launch"))
    return install, marker


def refuse_install(value, install, marker, states):
    before = marker.read_bytes()
    with pytest.raises(updater.UpdateError):
        value.prepare_and_launch(install, "127.0.0.1", 18846)
    assert value.status()["state"] in states
    assert {path.name for path in install.iterdir()} <= {"CRATOR.exe", "current.json", "versions", "update.lock"}
    assert marker.read_bytes() == before
    assert not list(value._status_path.parent.glob("*/package"))


@pytest.mark.parametrize("attack", [
    "forged", "different-bytes", "licence-key", "lease-envelope", "lease-release-key", "duplicate", "unknown",
])
def test_manifest_attacks_through_feed(feed, tmp_path, monkeypatch, attack):
    raw, signature = signed(feed.data)
    if attack == "forged":
        raw = raw.replace(b"9.1.0", b"9.9.9")
    elif attack == "different-bytes":
        raw += b"\n"
    elif attack == "licence-key":
        data = manifest(kid="test-2026a")
        raw = json.dumps(data).encode()
        key = load_der_private_key(base64.b64decode(LICENCE_KEYS["test-2026a"]["private_pkcs8_b64"]), None)
        signature = b64url(key.sign(raw)).encode()
    elif attack == "lease-envelope":
        raw = json.dumps(lease()).encode()
    elif attack == "lease-release-key":
        envelope = {**lease(), "kid": "test-rel-a"}
        raw, signature = signed(envelope)
    elif attack == "duplicate":
        raw, signature = signed(feed.data, raw=raw.replace(b'"v": 1', b'"v": 1, "v": 1'))
    else:
        raw, signature = signed(manifest(kid="unknown"), signing_kid="test-rel-a")
    feed.raw_override, feed.signature_override = raw, signature
    install, marker = unchanged_install(tmp_path, monkeypatch)
    value = manager(tmp_path)
    assert value.check()["state"] == "verification_failed"
    refuse_install(value, install, marker, {"verification_failed"})
    assert not any(p.endswith(".zip") for p in feed.requests)


@pytest.mark.parametrize("field,value", [
    ("version", "９.1.0"), ("version", "9.١.0"), ("version", "9.1.0\u202e"),
    ("notes", "Update\u202eexe.txt"), ("notes", "Update\u2066text\u2069"),
    ("notes", "bad\ud800"), ("notes", "bad\x00"),
])
def test_unicode_manifest_refusals(feed, tmp_path, monkeypatch, field, value):
    feed.data[field] = value
    install, marker = unchanged_install(tmp_path, monkeypatch)
    item = manager(tmp_path)
    assert item.check()["state"] == "verification_failed"
    refuse_install(item, install, marker, {"verification_failed"})
    assert not any(p.endswith(".zip") for p in feed.requests)


def test_plain_multilingual_notes_and_backup_are_accepted(feed, tmp_path):
    feed.data["kid"] = "test-rel-b"
    feed.data["notes"] = "School notes: हिन्दी தமிழ்\n<img src=x onerror=alert(1)>"
    result = manager(tmp_path).check()
    assert result["state"] == "available"
    assert result["notes"] == feed.data["notes"]


@pytest.mark.parametrize("target,limit", [("manifest", MAX_MANIFEST_BYTES), ("signature", MAX_SIGNATURE_BYTES)])
def test_size_limit_during_actual_network_read(feed, tmp_path, monkeypatch, target, limit):
    if target == "manifest":
        feed.raw_override = b"x" * (limit * 64)
    else:
        feed.signature_override = b"x" * (limit * 1024)
    original = updater._open_release_url
    reads = []

    class Observed:
        def __init__(self, response, url):
            self.response, self.url = response, url

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.response.close()

        def __getattr__(self, name):
            return getattr(self.response, name)

        def read(self, size=-1):
            assert 0 < size <= (MAX_SIGNATURE_BYTES + 1 if self.url.endswith(".sig") else MAX_MANIFEST_BYTES + 1)
            data = self.response.read(size)
            reads.append((self.url, len(data)))
            return data

        def read1(self, size=-1):
            assert 0 < size <= (MAX_SIGNATURE_BYTES + 1 if self.url.endswith(".sig") else MAX_MANIFEST_BYTES + 1)
            data = self.response.read1(size)
            reads.append((self.url, len(data)))
            return data

    monkeypatch.setattr(updater, "_open_release_url", lambda req, timeout, deadline: Observed(
        original(req, timeout, deadline), req.full_url,
    ))
    assert manager(tmp_path).check()["state"] == "verification_failed"
    assert reads
    assert sum(size for url, size in reads if url.endswith(".sig") == (target == "signature")) <= limit + 1


@pytest.mark.parametrize("damage", [
    "deleted", "edited", "signature", "base64", "corrupt", "version-only", "oversized", "unreadable", "wrong-type",
])
def test_damaged_newest_falls_back_to_running_version(feed, tmp_path, caplog, damage):
    item = manager(tmp_path)
    assert item.check()["state"] == "available"
    newest = item._seen_path
    record = json.loads(newest.read_bytes())
    if damage == "deleted":
        newest.unlink()
    elif damage == "unreadable":
        newest.unlink()
        newest.mkdir()
    elif damage == "corrupt":
        newest.write_text("{broken")
    elif damage == "version-only":
        newest.write_text('{"version":"999999.0.0"}')
    elif damage == "oversized":
        newest.write_bytes(b"x" * (2 * MAX_MANIFEST_BYTES + 1))
    else:
        if damage == "edited":
            raw = base64.b64decode(record["manifest"]).replace(b"9.1.0", b"999999.0.0")
            record["manifest"] = base64.b64encode(raw).decode("ascii")
        elif damage == "signature":
            record["signature"] = "invalid TEST signature"
        else:
            record["manifest"] = "!not base64" if damage == "base64" else None
        newest.write_text(json.dumps(record))
    caplog.clear()
    # After a restart, only the running version remains a floor for damaged history.
    feed.data = manifest(version="9.0.0")
    assert manager(tmp_path).check()["state"] == "available"
    # A damaged file is reported; a missing one is the normal fresh-install case and stays quiet.
    assert ("Ignoring invalid update history" in caplog.text) == (damage != "deleted")
    feed.data = manifest(version="9.3.0")
    assert manager(tmp_path).check()["state"] == "available"


@pytest.mark.parametrize("damage", ["deleted", "edited", "replayed"])
def test_in_memory_newest_survives_damaged_receipt(feed, tmp_path, monkeypatch, damage):
    install, marker = unchanged_install(tmp_path, monkeypatch)
    item = manager(tmp_path)
    assert item.check()["state"] == "available"
    receipt = item._seen_path.read_bytes()
    feed.data = manifest(version="9.2.0")
    assert item.check()["state"] == "available"
    if damage == "deleted":
        item._seen_path.unlink()
    elif damage == "edited":
        item._seen_path.write_text('{"version":"999999.0.0"}')
    else:
        item._seen_path.write_bytes(receipt)
    feed.data = manifest(version="9.1.1")
    assert item.check()["state"] == "stale"
    refuse_install(item, install, marker, {"stale"})
    assert not any(p.endswith(".zip") for p in feed.requests)
    feed.data = manifest(version="9.3.0")
    assert item.check()["state"] == "available"


@pytest.mark.parametrize("version", ["0.0.1", updater.APP_VERSION])
@pytest.mark.parametrize("damage", ["deleted", "edited"])
def test_running_version_is_an_unconditional_floor(feed, tmp_path, monkeypatch, version, damage):
    install, marker = unchanged_install(tmp_path, monkeypatch)
    item = manager(tmp_path)
    assert item.check()["state"] == "available"
    if damage == "deleted":
        item._seen_path.unlink()
    else:
        item._seen_path.write_text('{"version":"0.0.0"}')
    feed.data = manifest(version=version, minVersion="0.0.0")
    refuse_install(manager(tmp_path), install, marker, {"current", "stale"})


def test_unwritable_newest_does_not_block_updates_or_lose_memory_floor(feed, tmp_path, monkeypatch, caplog):
    def fail_write(*args):
        raise OSError("TEST history is unwritable")

    monkeypatch.setattr(updater, "atomic_json", fail_write)
    item = manager(tmp_path)
    assert item.check()["state"] == "available"
    assert "Could not save update history" in caplog.text
    feed.data = manifest(version="9.0.0")
    assert item.check()["state"] == "stale"
    feed.data = manifest(version="9.3.0")
    assert item.check()["state"] == "available"


@pytest.mark.parametrize("rights,kind,allowed", [
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09") - 1}, "paid", False),
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09")}, "paid", True),
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09") + 1}, "paid", True),
    ({"state": "demo", "type": "demo"}, "paid", True),
    ({"state": "dev"}, "paid", True),
    ({"state": "unlicensed"}, "paid", False),
    ({"state": "unlicensed"}, "free", True),
])
@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: patches the Windows UpdateManager; Mac: test_mac_updater_counterparts.py")
def test_entitlement_direct_install_endpoint_has_no_uncovered_zip(feed, tmp_path, monkeypatch, rights, kind, allowed):
    from agent.app import create_app

    feed.data["entitlement"] = kind
    item = manager(tmp_path, rights, mac=True)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "app_TEST"))
    monkeypatch.setenv("CRATOR_LICENSING", "dev")
    monkeypatch.setattr("agent.app.UpdateManager", lambda *a, **kw: item)
    with TestClient(create_app()) as client:
        response = client.post("/updater/install")
    assert response.status_code == (200 if allowed else 400)
    assert any(p.endswith(".zip") for p in feed.requests) is allowed
    if not allowed:
        assert not (tmp_path / "Downloads").exists()


@pytest.mark.parametrize("hive", ["HKLM", "HKCU", "setting"])
@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: registry/Windows UpdateManager; Mac: test_mac_it_managed_setting_blocks_every_update_request")
def test_lab_mode_start_status_manual_and_install_have_empty_log(feed, tmp_path, monkeypatch, hive):
    from agent.app import create_app

    policy = {"HKLM": hive == "HKLM", "HKCU": hive == "HKCU"}
    item = manager(tmp_path, registry=lambda: any(policy.values()))
    if hive == "setting":
        item.save_settings(True)
        item = manager(tmp_path)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "app_TEST"))
    monkeypatch.setenv("CRATOR_LICENSING", "dev")
    monkeypatch.setattr("agent.app.UpdateManager", lambda *a, **kw: item)
    with TestClient(create_app()) as client:
        assert feed.requests == []
        for path, method in [("status", client.get), ("check", client.post), ("install", client.post)]:
            assert method("/updater/" + path).json()["state"] == "managed"
        if hive != "setting":
            assert client.put("/updater/settings", json={"disableUpdates": False}).status_code == 400
            assert client.get("/updater/status").json()["updatePolicyOn"]
    assert feed.requests == []


def test_frozen_key_sets_are_disjoint_and_test_keys_never_mutate_constants(monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    assert not set(release_public_keys()) & set(public_keys())
    assert not set(RELEASE_PUBLIC_KEYS) & set(KEYS)
    assert not set(LICENCE_PUBLIC_KEYS) & set(LICENCE_KEYS)
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setenv("CRATOR_RELEASES_BASE", "http://127.0.0.1:18847")
    assert updater.releases_base() == updater.RELEASES_BASE
    assert release_public_keys() == RELEASE_PUBLIC_KEYS


@pytest.mark.parametrize("offset,date", [(-1, "8 October 2026"), (0, "9 October 2026"), (1, "9 October 2026")])
def test_friendly_date_reports_last_fully_covered_utc_day(offset, date):
    from src.licensing.update_entitlement import covered_until_text

    assert covered_until_text(release_day_end("2026-10-09") + offset) == date


@pytest.mark.parametrize("hive", ["HKLM", "HKCU"])
@pytest.mark.parametrize("view", [64, 32])
@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows registry policy; a Mac has no registry")
def test_registry_reader_visits_each_hive_and_view_without_real_registry(monkeypatch, hive, view):
    from agent.update_policy import registry_disables_updates

    opened = []

    class FakeKey:
        def __init__(self, location):
            self.location = location

        def __enter__(self):
            return self.location

        def __exit__(self, *args):
            pass

    def open_key(location, path, reserved, access):
        assert path == r"Software\CRATOR"
        opened.append((location, access))
        return FakeKey((location, access))

    fake = SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM", HKEY_CURRENT_USER="HKCU", KEY_WOW64_64KEY=64,
        KEY_WOW64_32KEY=32, KEY_READ=0, REG_DWORD=4, OpenKey=open_key,
        QueryValueEx=lambda location, name: (int(location == (hive, view)), 4),
    )
    monkeypatch.setitem(sys.modules, "winreg", fake)
    assert registry_disables_updates()
    assert (hive, view) in opened


@pytest.mark.parametrize("attack", ["different", "truncated", "extra"])
def test_corrupt_download_preserves_existing_archive(feed, tmp_path, attack):
    release = updater.discover_latest_release()
    feed.content = {"different": b"FAKE zip", "truncated": b"T", "extra": b"TEST zipX"}[attack]
    destination = tmp_path / "existing_TEST.zip"
    destination.write_bytes(b"existing verified TEST archive")
    with pytest.raises(updater.UpdateError):
        updater.download_verified(release, destination)
    assert destination.read_bytes() == b"existing verified TEST archive"
    assert not destination.with_suffix(".part").exists()


@pytest.mark.parametrize("attack", ["different", "truncated", "extra"])
def test_corrupt_download_never_reaches_installer(feed, tmp_path, monkeypatch, attack):
    install, marker = unchanged_install(tmp_path, monkeypatch)
    feed.content = {"different": b"FAKE zip", "truncated": b"T", "extra": b"TEST zipX"}[attack]
    refuse_install(manager(tmp_path), install, marker, {"verification_failed"})


@pytest.mark.parametrize("attack", ["traversal", "absolute", "drive", "symlink", "entries", "ratio", "expanded"])
def test_signed_zip_attacks_run_safety_checks_before_launch(feed, tmp_path, monkeypatch, attack):
    install, marker = unchanged_install(tmp_path, monkeypatch)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as package:
        if attack == "symlink":
            info = zipfile.ZipInfo("CRATOR_Files/link")
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            package.writestr(info, "../../outside_TEST")
        else:
            name = {"traversal": "../outside_TEST", "absolute": "/outside_TEST", "drive": "C:/outside_TEST"}.get(
                attack, "CRATOR.exe"
            )
            package.writestr(name, b"0" * 200000 if attack == "ratio" else b"TEST")
        if attack == "entries":
            for i in range(updater.MAX_ARCHIVE_ENTRIES):
                package.writestr(f"CRATOR_Files/{i}", b"")
        if attack == "expanded":
            monkeypatch.setattr(updater, "MAX_EXPANDED_BYTES", 3)
    feed.content = stream.getvalue()
    feed.data = manifest(content=feed.content)
    item = manager(tmp_path)
    refuse_install(item, install, marker, {"failed"})
    assert any(p.endswith(".zip") for p in feed.requests)
    assert not (tmp_path / "outside_TEST").exists()


@pytest.mark.parametrize("attack", ["wrong-platform", "asset-name", "blocked", "minimum"])
def test_no_asset_or_policy_refusal_never_downloads(feed, tmp_path, monkeypatch, attack):
    install, marker = unchanged_install(tmp_path, monkeypatch)
    rights = {"state": "dev", "blockedVersions": []}
    state = {"wrong-platform": "no_asset", "asset-name": "verification_failed", "blocked": "blocked",
             "minimum": "website_required"}[attack]
    if attack == "wrong-platform":
        feed.data["assets"] = [feed.data["assets"][1]]
    elif attack == "asset-name":
        feed.data["assets"][0]["name"] = "CRATOR.zip"
    elif attack == "blocked":
        rights["blockedVersions"] = [VERSION]
    else:
        feed.data["minVersion"] = "9.0.0"
    item = manager(tmp_path, rights)
    assert item.check()["state"] == state
    refuse_install(item, install, marker, {state})
    assert not any(p.endswith(".zip") for p in feed.requests)


class ScriptedServer:
    """Route map for redirect chains, stalled servers, and continually trickling bodies."""

    def __init__(self, routes):
        self.routes, self.requests = routes, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                outer.requests.append(self.path)
                status, body, location, delay = outer.routes[self.path]
                try:
                    if delay == "headers":
                        time.sleep(0.3)
                    self.send_response(status)
                    if location:
                        self.send_header("Location", location)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if delay == "body-stall":
                        self.wfile.flush()
                        time.sleep(0.3)
                    for byte in body if delay == "trickle" else [body]:
                        self.wfile.write(bytes([byte]) if isinstance(byte, int) else byte)
                        self.wfile.flush()
                        if delay == "trickle":
                            time.sleep(0.025)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(2)


@pytest.mark.parametrize("destination", [
    "https://untrusted.invalid/zip", "http://github.com/zip", "https://user@github.com/zip",
    "https://user:pass@github.com/zip", "https://github.com:444/zip", "https://github.com:bad/zip",
    "https://@github.com/zip", "https://:@github.com/zip",
])
def test_allowed_then_disallowed_redirect_is_refused_before_request(tmp_path, monkeypatch, destination):
    server = ScriptedServer({
        "/zip": (302, b"", "https://github.com/allowed", None),
        "/allowed": (302, b"", destination, None),
    })
    monkeypatch.setenv("CRATOR_RELEASES_BASE", server.url)

    class LocalHTTPS(urllib.request.HTTPSHandler):
        handler_order = 499

        def https_open(self, request):
            # Real HTTP traffic stays on loopback; the redirect policy sees the original HTTPS URL.
            return self.do_open(lambda host, **kw: http.client.HTTPConnection(
                "127.0.0.1", server.server.server_port, **kw
            ), request)

    original = urllib.request.build_opener
    monkeypatch.setattr(urllib.request, "build_opener", lambda *handlers: original(LocalHTTPS(), *handlers))
    release = updater.ReleaseInfo(VERSION, "v" + VERSION, server.url + "/zip", 1, "0" * 64, "")
    try:
        with pytest.raises(updater.UpdateError):
            updater.download_verified(release, tmp_path / "TEST.zip")
        assert server.requests == ["/zip", "/allowed"]
        assert not (tmp_path / "TEST.zip").exists()
    finally:
        server.close()


@pytest.mark.parametrize("target", ["manifest", "asset"])
def test_dripping_bodies_have_total_deadlines(tmp_path, monkeypatch, target):
    path = "/release.json" if target == "manifest" else "/zip"
    server = ScriptedServer({path: (200, b"x" * 100, None, "trickle")})
    monkeypatch.setenv("CRATOR_RELEASES_BASE", server.url)
    monkeypatch.setattr(updater, "METADATA_TIMEOUT", 0.12)
    monkeypatch.setattr(updater, "DOWNLOAD_TIMEOUT", 1)
    monkeypatch.setattr(updater, "DOWNLOAD_DEADLINE", 0.12)
    started = time.monotonic()
    try:
        with pytest.raises(updater.UpdateError, match="took too long"):
            if target == "manifest":
                updater._request_bytes(server.url + path, MAX_MANIFEST_BYTES)
            else:
                release = updater.ReleaseInfo(VERSION, "v" + VERSION, server.url + path, 100, "0" * 64, "")
                updater.download_verified(release, tmp_path / "TEST.zip")
        assert time.monotonic() - started < 0.6
        assert not (tmp_path / "TEST.zip").exists()
        assert not (tmp_path / "TEST.part").exists()
    finally:
        server.close()


@pytest.mark.parametrize("target", ["manifest", "asset"])
@pytest.mark.parametrize("delay", ["headers", "body-stall"])
def test_stalled_servers_fail_by_idle_timeout(tmp_path, monkeypatch, target, delay):
    path = "/release.json" if target == "manifest" else "/zip"
    server = ScriptedServer({path: (200, b"x" * 100, None, delay)})
    monkeypatch.setenv("CRATOR_RELEASES_BASE", server.url)
    monkeypatch.setattr(updater, "METADATA_TIMEOUT", 0.09)
    monkeypatch.setattr(updater, "DOWNLOAD_TIMEOUT", 0.09)
    monkeypatch.setattr(updater, "DOWNLOAD_DEADLINE", 1)
    started = time.monotonic()
    try:
        with pytest.raises((TimeoutError, socket.timeout)):
            if target == "manifest":
                updater._request_bytes(server.url + path, MAX_MANIFEST_BYTES)
            else:
                release = updater.ReleaseInfo(VERSION, "v" + VERSION, server.url + path, 100, "0" * 64, "")
                updater.download_verified(release, tmp_path / "TEST.zip")
        assert time.monotonic() - started < 0.6
        assert not (tmp_path / "TEST.zip").exists()
        assert not (tmp_path / "TEST.part").exists()
    finally:
        server.close()


def test_redirect_refused_after_total_deadline():
    request = urllib.request.Request("https://github.com/zip")
    handler = updater._SafeReleaseRedirect(time.monotonic() - 1)
    with pytest.raises(updater.UpdateError, match="took too long"):
        handler.redirect_request(request, None, 302, "Found", {}, "https://github.com/allowed")
