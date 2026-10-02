import io
import json
import threading
import time
import zipfile

import pytest

from agent.updater import (
    APP_ID,
    APP_VERSION,
    MAC_ASSET_NAME,
    MANAGED_PATHS,
    MacUpdateManager,
    ReleaseInfo,
    SEEDED_PATHS,
    UpdateError,
    UpdateManager,
    apply_staged_update,
    build_release_manifest,
    download_verified,
    discover_latest_release,
    parse_version,
    safe_extract,
    validate_manifest,
)


def create_valid_package(root):
    (root / "CRATOR_Files" / "ui").mkdir(parents=True)
    (root / "CRATOR_Files" / "templates").mkdir(parents=True)
    (root / "CRATOR.exe").write_bytes(b"agent")
    (root / "CRATOR_Files" / "CRATORRunner.exe").write_bytes(b"runner")
    (root / "CRATOR_Files" / "ui" / "index.html").write_text("ui")
    (root / "CRATOR_Files" / "templates" / "template.json").write_text("{}")
    (root / "CRATOR_Files" / "gemini_config.json").write_text("{}")
    build_release_manifest(root / "update-manifest.json")


def test_release_manifest_matches_crator_contract(tmp_path):
    create_valid_package(tmp_path)
    manifest = validate_manifest(tmp_path, APP_VERSION)
    assert manifest["appId"] == APP_ID
    assert tuple(manifest["managedPaths"]) == MANAGED_PATHS
    assert tuple(manifest["seededPaths"]) == SEEDED_PATHS


def test_release_discovery_selects_the_exact_platform_asset(monkeypatch):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    assets = [
        {
            "name": "CRATOR.zip",
            "digest": "sha256:" + "1" * 64,
            "size": 10,
            "browser_download_url": "https://github.com/SiddiumCore/OMR/releases/download/test/CRATOR.zip",
        },
        {
            "name": MAC_ASSET_NAME,
            "digest": "sha256:" + "2" * 64,
            "size": 20,
            "browser_download_url": f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
        },
    ]
    monkeypatch.setattr(
        "agent.updater._request_json",
        lambda _url: {
            "draft": False,
            "prerelease": False,
            "tag_name": f"v{next_version}",
            "html_url": "https://github.com/SiddiumCore/OMR/releases/tag/test",
            "assets": assets,
        },
    )

    windows = discover_latest_release()
    mac = discover_latest_release(MAC_ASSET_NAME)

    assert windows.asset_url.endswith("/CRATOR.zip")
    assert windows.asset_size == 10
    assert mac.asset_url.endswith("/" + MAC_ASSET_NAME)
    assert mac.asset_size == 20


def test_safe_extract_rejects_traversal(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("../outside.txt", "bad")
    with pytest.raises(UpdateError, match="Unsafe ZIP path"):
        safe_extract(archive, tmp_path / "extract")


def test_manifest_rejects_wrong_application(tmp_path):
    create_valid_package(tmp_path)
    manifest_path = tmp_path / "update-manifest.json"
    value = json.loads(manifest_path.read_text())
    value["appId"] = "different-app"
    manifest_path.write_text(json.dumps(value))
    with pytest.raises(UpdateError, match="different application"):
        validate_manifest(tmp_path, APP_VERSION)


def test_apply_preserves_gemini_config(tmp_path, monkeypatch):
    install = tmp_path / "installed"
    staging = tmp_path / "staging"
    package = staging / "package"
    create_valid_package(package)
    create_valid_package(install)
    (install / "CRATOR_Files" / "gemini_config.json").write_text('{"gemini_api_key":"secret"}')
    (install / "CRATOR_Files" / "CRATORRunner.exe").write_bytes(b"old-runner")
    payload = staging / "apply-update.json"
    payload.write_text(json.dumps({
        "installRoot": str(install),
        "packageRoot": str(package),
        "stagingRoot": str(staging),
        "oldPid": 123,
        "targetVersion": APP_VERSION,
        "host": "127.0.0.1",
        "port": 5757,
    }))
    monkeypatch.setattr("agent.updater._wait_for_exit", lambda _pid: None)
    monkeypatch.setattr("agent.updater._healthy", lambda *_args, **_kwargs: True)
    monkeypatch.setattr("agent.updater.subprocess.Popen", lambda *_args, **_kwargs: object())

    assert apply_staged_update(payload) == 0
    assert "secret" in (install / "CRATOR_Files" / "gemini_config.json").read_text()
    assert (install / "CRATOR_Files" / "CRATORRunner.exe").read_bytes() == b"runner"
    status = json.loads((tmp_path / "status.json").read_text())
    assert status["state"] == "updated"


def test_unhealthy_update_rolls_back(tmp_path, monkeypatch):
    install = tmp_path / "installed"
    staging = tmp_path / "staging"
    package = staging / "package"
    create_valid_package(package)
    create_valid_package(install)
    (install / "CRATOR_Files" / "CRATORRunner.exe").write_bytes(b"known-good")
    payload = staging / "apply-update.json"
    payload.write_text(json.dumps({
        "installRoot": str(install),
        "packageRoot": str(package),
        "stagingRoot": str(staging),
        "oldPid": 123,
        "targetVersion": APP_VERSION,
        "host": "127.0.0.1",
        "port": 5757,
    }))
    monkeypatch.setattr("agent.updater._wait_for_exit", lambda _pid: None)
    monkeypatch.setattr("agent.updater._healthy", lambda *_args, **_kwargs: False)
    monkeypatch.setattr("agent.updater.subprocess.Popen", lambda *_args, **_kwargs: object())

    assert apply_staged_update(payload) == 1
    assert (install / "CRATOR_Files" / "CRATORRunner.exe").read_bytes() == b"known-good"
    status = json.loads((tmp_path / "status.json").read_text())
    assert status["state"] == "rolled_back"


def test_progress_status_remains_readable_during_download(tmp_path, monkeypatch):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    release = ReleaseInfo(
        version=next_version,
        tag=f"v{next_version}",
        asset_url="https://github.com/SiddiumCore/OMR/releases/download/test/CRATOR.zip",
        asset_size=100,
        sha256="0" * 64,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )
    started = threading.Event()
    finish = threading.Event()
    failures = []

    def fake_download(_release, destination, progress_callback):
        destination.write_bytes(b"x" * 100)
        progress_callback(25, 100)
        started.set()
        assert finish.wait(5)
        progress_callback(100, 100)

    def fake_extract(_archive, destination):
        destination.mkdir(parents=True)

    monkeypatch.setattr("agent.updater.download_verified", fake_download)
    monkeypatch.setattr("agent.updater.safe_extract", fake_extract)
    monkeypatch.setattr("agent.updater.validate_manifest", lambda *_args: {})
    monkeypatch.setattr("agent.updater.subprocess.Popen", lambda *_args, **_kwargs: object())

    manager = UpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "updates" / "status.json",
    )
    manager._latest = release

    def prepare():
        try:
            manager.prepare_and_launch(tmp_path / "installed", "127.0.0.1", 5757)
        except Exception as exc:  # pragma: no cover - assertion reports the exact failure
            failures.append(exc)

    worker = threading.Thread(target=prepare)
    worker.start()
    assert started.wait(5)
    before = time.monotonic()
    status = manager.status()
    elapsed = time.monotonic() - before

    assert elapsed < 0.25
    assert status["state"] == "downloading"
    assert status["bytesDownloaded"] == 25
    assert status["downloadPercent"] == 25.0

    finish.set()
    worker.join(5)
    assert not worker.is_alive()
    assert failures == []
    assert manager.status()["state"] == "installing"


def test_platform_can_explicitly_disable_windows_update_contract(tmp_path):
    manager = UpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "status.json",
        supported=False,
        platform_name="macos",
    )

    status = manager.status()
    assert status["supported"] is False
    assert status["platform"] == "macos"
    with pytest.raises(UpdateError, match="not available"):
        manager.check()


def test_macos_assisted_update_downloads_verified_zip_without_replacing_app(tmp_path, monkeypatch):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    release = ReleaseInfo(
        version=next_version,
        tag=f"v{next_version}",
        asset_url=(
            "https://github.com/SiddiumCore/OMR/releases/download/test/"
            + MAC_ASSET_NAME
        ),
        asset_size=7,
        sha256="0" * 64,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )
    opened = []

    def fake_download(_release, destination, progress_callback):
        destination.write_bytes(b"mac-zip")
        progress_callback(7, 7)

    monkeypatch.setattr("agent.updater.download_verified", fake_download)
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=opened.append,
    )
    manager._latest = release

    installed_app = tmp_path / "Applications" / "CRATOR.app"
    installed_app.mkdir(parents=True)
    installed_marker = installed_app / "known-good.txt"
    installed_marker.write_text("unchanged", encoding="utf-8")

    result = manager.prepare_and_launch(installed_app, "127.0.0.1", 5757)

    expected = tmp_path / "Downloads" / f"CRATOR-macOS-{next_version}-arm64.zip"
    assert expected.read_bytes() == b"mac-zip"
    assert opened == [expected]
    assert result["state"] == "downloaded"
    assert result["started"] is False
    assert result["requiresManualInstall"] is True
    assert result["installMode"] == "assisted"
    assert result["assetName"] == MAC_ASSET_NAME
    assert result["archiveOpened"] is True
    assert installed_marker.read_text(encoding="utf-8") == "unchanged"


def test_macos_assisted_check_uses_the_exact_asset_and_reports_mode(
    tmp_path, monkeypatch
):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    release = ReleaseInfo(
        version=next_version,
        tag=f"v{next_version}",
        asset_url=f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
        asset_size=7,
        sha256="0" * 64,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )
    requested_assets = []

    def fake_discovery(asset_name):
        requested_assets.append(asset_name)
        return release

    monkeypatch.setattr("agent.updater.discover_latest_release", fake_discovery)
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=lambda _path: None,
    )

    status = manager.check()

    assert requested_assets == [MAC_ASSET_NAME]
    assert status["state"] == "available"
    assert status["platform"] == "macos"
    assert status["installMode"] == "assisted"
    assert status["assetName"] == MAC_ASSET_NAME
    persisted = json.loads((tmp_path / "state" / "status.json").read_text())
    assert persisted["state"] == "available"


def test_failed_check_does_not_overwrite_persisted_terminal_result(
    tmp_path, monkeypatch
):
    status_path = tmp_path / "state" / "status.json"
    status_path.parent.mkdir(parents=True)
    terminal = {
        "state": "downloaded",
        "latestVersion": "9.9.9",
        "message": "Verified archive is ready",
        "archiveOpened": False,
    }
    status_path.write_text(json.dumps(terminal), encoding="utf-8")
    monkeypatch.setattr(
        "agent.updater.discover_latest_release",
        lambda *_args: (_ for _ in ()).throw(UpdateError("GitHub unavailable")),
    )
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=status_path,
        downloads_dir=tmp_path / "Downloads",
        open_download=lambda _path: None,
    )

    with pytest.raises(UpdateError, match="GitHub unavailable"):
        manager.check()

    live_status = manager.status()
    assert live_status["state"] == "downloaded"
    assert live_status["message"] == terminal["message"]
    assert live_status["archiveOpened"] is False
    assert json.loads(status_path.read_text(encoding="utf-8")) == terminal


@pytest.mark.parametrize("starting_state", ["idle", "current"])
def test_failed_nonterminal_check_reports_check_failed(
    tmp_path, monkeypatch, starting_state
):
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=lambda _path: None,
    )
    if starting_state == "current":
        release = ReleaseInfo(
            version=APP_VERSION,
            tag=f"v{APP_VERSION}",
            asset_url=f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
            asset_size=7,
            sha256="0" * 64,
            html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
        )
        monkeypatch.setattr(
            "agent.updater.discover_latest_release", lambda *_args: release
        )
        assert manager.check()["state"] == "current"

    monkeypatch.setattr(
        "agent.updater.discover_latest_release",
        lambda *_args: (_ for _ in ()).throw(UpdateError("GitHub unavailable")),
    )

    with pytest.raises(UpdateError, match="GitHub unavailable"):
        manager.check()

    status = manager.status()
    assert status["state"] == "check_failed"
    assert status["error"] == "GitHub unavailable"


def test_macos_assisted_update_rejects_check_and_download_during_active_work(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        "agent.updater.discover_latest_release",
        lambda *_args: pytest.fail("Release discovery must not run during active work"),
    )
    manager = MacUpdateManager(
        lambda: True,
        packaged=True,
        status_path=tmp_path / "state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=lambda _path: None,
    )
    installed_app = tmp_path / "Applications" / "CRATOR.app"
    installed_app.mkdir(parents=True)
    marker = installed_app / "known-good.txt"
    marker.write_text("unchanged", encoding="utf-8")

    with pytest.raises(UpdateError, match="active|Finish or stop"):
        manager.check()
    with pytest.raises(UpdateError, match="active|Finish or stop"):
        manager.prepare_and_launch(installed_app, "127.0.0.1", 5757)

    assert marker.read_text(encoding="utf-8") == "unchanged"
    assert not (tmp_path / "Downloads").exists()


def test_macos_assisted_update_keeps_verified_download_when_open_fails(
    tmp_path, monkeypatch
):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    release = ReleaseInfo(
        version=next_version,
        tag=f"v{next_version}",
        asset_url=f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
        asset_size=7,
        sha256="0" * 64,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )

    def fake_download(_release, destination, progress_callback):
        destination.write_bytes(b"mac-zip")
        progress_callback(7, 7)

    def fail_to_open(_path):
        raise RuntimeError("Finder is unavailable")

    monkeypatch.setattr("agent.updater.download_verified", fake_download)
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=fail_to_open,
    )
    manager._latest = release

    result = manager.prepare_and_launch(
        tmp_path / "Applications" / "CRATOR.app", "127.0.0.1", 5757
    )

    downloaded = tmp_path / "Downloads" / f"CRATOR-macOS-{next_version}-arm64.zip"
    assert downloaded.read_bytes() == b"mac-zip"
    assert result["state"] == "downloaded"
    assert result["archiveOpened"] is False
    assert "could not open it automatically" in result["message"]
    assert result["error"] == ""


def test_macos_assisted_update_status_persistence_is_best_effort(
    tmp_path, monkeypatch
):
    major, minor, patch = parse_version(APP_VERSION)
    next_version = f"{major}.{minor}.{patch + 1}"
    release = ReleaseInfo(
        version=next_version,
        tag=f"v{next_version}",
        asset_url=f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
        asset_size=7,
        sha256="0" * 64,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )

    def fake_download(_release, destination, progress_callback):
        destination.write_bytes(b"mac-zip")
        progress_callback(7, 7)

    monkeypatch.setattr("agent.updater.download_verified", fake_download)
    manager = MacUpdateManager(
        lambda: False,
        packaged=True,
        status_path=tmp_path / "read-only-state" / "status.json",
        downloads_dir=tmp_path / "Downloads",
        open_download=lambda _path: None,
    )
    manager._latest = release
    monkeypatch.setattr(
        manager,
        "_persist_status",
        lambda: (_ for _ in ()).throw(PermissionError("read-only status path")),
    )

    result = manager.prepare_and_launch(
        tmp_path / "Applications" / "CRATOR.app", "127.0.0.1", 5757
    )

    assert result["state"] == "downloaded"
    assert result["archiveOpened"] is True
    assert manager.status()["state"] == "downloaded"


@pytest.mark.parametrize(
    ("payload", "declared_size", "sha256", "expected_error"),
    [
        (b"short", 6, "0" * 64, "size does not match"),
        (b"seven!!", 7, "0" * 64, "SHA-256 does not match"),
    ],
)
def test_verified_download_rejects_bad_size_or_digest_and_cleans_partial_file(
    tmp_path, monkeypatch, payload, declared_size, sha256, expected_error
):
    release = ReleaseInfo(
        version="9.9.9",
        tag="v9.9.9",
        asset_url=f"https://github.com/SiddiumCore/OMR/releases/download/test/{MAC_ASSET_NAME}",
        asset_size=declared_size,
        sha256=sha256,
        html_url="https://github.com/SiddiumCore/OMR/releases/tag/test",
    )

    class DownloadResponse(io.BytesIO):
        def geturl(self):
            return release.asset_url

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            self.close()
            return False

    monkeypatch.setattr(
        "agent.updater.urllib.request.urlopen",
        lambda *_args, **_kwargs: DownloadResponse(payload),
    )
    destination = tmp_path / MAC_ASSET_NAME

    with pytest.raises(UpdateError, match=expected_error):
        download_verified(release, destination)

    assert not destination.exists()
    assert not destination.with_suffix(".part").exists()
