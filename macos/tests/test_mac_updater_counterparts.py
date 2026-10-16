"""Mac counterparts of shared updater tests that patch only the Windows UpdateManager.

On macOS ``agent.app`` always builds ``MacUpdateManager`` (assisted updates), so the shared
tests' ``monkeypatch.setattr("agent.app.UpdateManager", ...)`` never reaches the agent there.
These run the same scenarios through the class a Mac really uses (see macos/tests/mac_guard.py,
which marks the Windows versions as Windows-only on a Mac).
"""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from src.licensing.releases import release_day_end  # noqa: E402
from test_signed_updates import feed, manager  # noqa: E402,F401  (feed is a fixture)

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS assisted updater")


@pytest.mark.parametrize("rights,kind,allowed", [
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09") - 1}, "paid", False),
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09")}, "paid", True),
    ({"state": "licensed", "type": "paid", "updatesUntil": release_day_end("2026-10-09") + 1}, "paid", True),
    ({"state": "demo", "type": "demo"}, "paid", True),
    ({"state": "dev"}, "paid", True),
    ({"state": "unlicensed"}, "paid", False),
    ({"state": "unlicensed"}, "free", True),
])
def test_mac_install_endpoint_downloads_only_covered_releases(feed, tmp_path, monkeypatch, rights, kind, allowed):
    from agent.app import create_app

    feed.data["entitlement"] = kind
    item = manager(tmp_path, rights, mac=True)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "app_TEST"))
    monkeypatch.setenv("CRATOR_LICENSING", "dev")
    monkeypatch.setattr("agent.app.MacUpdateManager", lambda *a, **kw: item)
    with TestClient(create_app()) as client:
        response = client.post("/updater/install")
    assert response.status_code == (200 if allowed else 400)
    assert any(p.endswith(".zip") for p in feed.requests) is allowed
    if allowed:
        body = response.json()
        assert body["requiresManualInstall"] is True and body["started"] is False
        assert Path(body["downloadPath"]).parent == tmp_path / "Downloads"
        assert Path(body["downloadPath"]).name.endswith("-mac-arm64.zip")
    else:
        assert not (tmp_path / "Downloads").exists()


def test_mac_it_managed_setting_blocks_every_update_request(feed, tmp_path, monkeypatch):
    """Mac IT management is the saved agent setting (no registry): no request reaches the feed."""
    from agent.app import create_app

    item = manager(tmp_path, mac=True)
    item.save_settings(True)
    item = manager(tmp_path, mac=True)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "app_TEST"))
    monkeypatch.setenv("CRATOR_LICENSING", "dev")
    monkeypatch.setattr("agent.app.MacUpdateManager", lambda *a, **kw: item)
    with TestClient(create_app()) as client:
        assert feed.requests == []
        for path, method in [("status", client.get), ("check", client.post), ("install", client.post)]:
            assert method("/updater/" + path).json()["state"] == "managed"
    assert feed.requests == []
    assert not (tmp_path / "Downloads").exists()


def test_mac_agent_builds_the_assisted_updater(tmp_path, monkeypatch):
    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "app_TEST"))
    monkeypatch.setenv("CRATOR_LICENSING", "dev")
    monkeypatch.delenv("CRATOR_DISABLE_UPDATER", raising=False)
    with TestClient(create_app()) as client:
        status = client.get("/updater/status").json()
    assert status["platform"] == "macos"
    assert status["installMode"] == "assisted"
