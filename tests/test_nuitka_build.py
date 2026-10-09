"""Offline release configuration gates; no compilation or environment mutation."""

from pathlib import Path
import pytest

from tools.nuitka import release_build as build


def test_production_refuses_unprovisioned_keys():
    with pytest.raises(ValueError, match="real licence and release public keys"):
        build.production_preflight()


def test_compile_resource_and_dependency_contract():
    args = build.nuitka_arguments(Path("R:/src"), Path("R:/assets"), Path("R:/out"), Path("R:/report.xml"),
                                  "2.0.0", "sha-TEST")
    assert "--jobs=12" in args
    assert "--msvc=latest" in args
    assert "--force-dll-dependency-cache-update" in args
    assert "--mode=standalone" in args
    assert "--windows-console-mode=force" in args
    assert "--assume-yes-for-downloads" not in args
    assert "--disable-plugin=upx" in args
    assert all(f"--include-module={name}" in args for name in ("win32job", "win32event", "win32process"))
    assert "--noinclude-dlls=*opencv_videoio_ffmpeg*.dll" in args
    assert any(item.startswith("--nofollow-import-to=pyzbar,") for item in args)
    assert "--include-data-dir=R:\\assets\\models=CRATOR_Files/src/generic/models" in args


def test_staged_constants_replace_annotations(tmp_path):
    path = tmp_path / "keys.py"
    path.write_text('KEYS: dict[str, str] = {} # staged only\n')
    build.replace_constants(path, {"KEYS": {"test-key": "public"}})
    assert build.constants(path)["KEYS"] == {"test-key": "public"}


def test_frozen_test_feed_ignores_environment(monkeypatch):
    from agent import updater

    monkeypatch.setattr(updater, "is_packaged", lambda: True)
    monkeypatch.setattr(updater, "CHANNEL", "test")
    monkeypatch.setattr(updater, "TEST_RELEASES_BASE", build.TEST_FEED)
    monkeypatch.setenv("CRATOR_RELEASES_BASE", "http://127.0.0.1:9999/evil")
    assert updater.releases_base() == build.TEST_FEED
    assert updater._checked_https_url(build.TEST_FEED + "/release.json").startswith(build.TEST_FEED)
    with pytest.raises(updater.UpdateVerificationError):
        updater._checked_https_url("http://127.0.0.1:9999/evil")


def test_production_feed_does_not_accept_test_base(monkeypatch):
    from agent import updater

    monkeypatch.setattr(updater, "is_packaged", lambda: True)
    monkeypatch.setattr(updater, "CHANNEL", "stable")
    monkeypatch.setattr(updater, "TEST_RELEASES_BASE", build.TEST_FEED)
    monkeypatch.setenv("CRATOR_RELEASES_BASE", build.TEST_FEED)
    assert updater.releases_base().startswith("https://github.com/")
    with pytest.raises(updater.UpdateVerificationError):
        updater._checked_https_url(build.TEST_FEED + "/release.json")


def test_readonly_install_has_an_actionable_update_message(tmp_path, monkeypatch):
    from agent import updater
    from versioned_helpers import create_install

    install = create_install(tmp_path / "installed")
    manager = updater.UpdateManager(lambda: False, packaged=True, status_path=tmp_path / "status.json", layout_probe=lambda: True)
    monkeypatch.setattr(manager, "_release_for_install", lambda: object())
    def denied(root):
        raise PermissionError("TEST current-user ACL denies writes")
    monkeypatch.setattr(updater, "InstallationLock", denied)
    with pytest.raises(updater.UpdateError, match="Ask your IT team"):
        manager.prepare_and_launch(install, "127.0.0.1", 18796)
    assert manager.status()["state"] == "installer_required"


def test_rollback_process_has_valid_input_and_no_console(tmp_path, monkeypatch):
    import subprocess
    from agent import versioned_update

    calls = []
    sentinel = object()
    def launch(command, **options):
        calls.append((command, options))
        return sentinel
    monkeypatch.setattr(versioned_update.subprocess, "Popen", launch)
    monkeypatch.setattr(versioned_update.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    assert versioned_update.start_payload(tmp_path, ["--port", "18798"]) is sentinel
    command, options = calls[0]
    assert command == [str(tmp_path / "CRATOR.exe"), "--port", "18798"]
    assert options["stdin"] == subprocess.DEVNULL
    assert options["creationflags"] == 0x08000000


def test_layout_probe_normalizes_nuitka_short_executable_path(tmp_path, monkeypatch):
    from agent import updater
    from versioned_helpers import create_install

    install = create_install(tmp_path / "installed")
    pointer = updater.read_pointer(install)
    actual = install / pointer["active"] / "CRATOR.exe"
    alias = tmp_path / "INSTAL~1" / "VERSIO~1" / "200~1" / "CRATOR.exe"
    real_resolve = Path.resolve
    def resolve(path, *args, **kwargs):
        return actual if path == alias else real_resolve(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(updater.sys, "executable", str(alias))
    assert updater.windows_layout_available()


def test_build_refuses_missing_or_unpinned_helper_cache(tmp_path):
    with pytest.raises(ValueError, match="downloads are disabled"):
        build.check_dependency_cache(tmp_path)
    folder = tmp_path / "cache/downloads/depends/x86_64"
    folder.mkdir(parents=True)
    (folder / "depends22_x64.zip").write_bytes(b"TEST unknown helper archive")
    with pytest.raises(ValueError, match="downloads are disabled"):
        build.check_dependency_cache(tmp_path)
