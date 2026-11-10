"""Offline disk, path and cleanup proofs using tiny signed TEST packages."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
from types import SimpleNamespace
import zipfile

import pytest

from agent import updater, versioned_update, update_resources as resources
from agent.update_files import UpdateError, atomic_metadata, installation_lock, read_pointer
from src.release_paths import MAX_INSTALL_ROOT, audit_zip_paths, path_length
from versioned_helpers import archive_package, create_install, create_package, fake_processes, staged_transaction


@pytest.fixture(autouse=True)
def test_keys(monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")


def prepared(tmp_path, monkeypatch):
    install = create_install(tmp_path / "install")
    package = create_package(tmp_path / "source", "9.1.0")
    archive = archive_package(package, tmp_path / "release_TEST.zip")
    release = updater.ReleaseInfo("9.1.0", "v9.1.0", "https://github.com/TEST.zip", archive.stat().st_size, "0" * 64, "")
    downloads = []

    def download(item, target, progress):
        downloads.append(target)
        shutil.copyfile(archive, target)

    monkeypatch.setattr(updater, "discover_latest_release", lambda *args: release)
    monkeypatch.setattr(updater, "download_verified", download)
    monkeypatch.setattr(updater, "installation_pids", lambda *args: [])
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *args, **kwargs: object())
    manager = updater.UpdateManager(lambda: False, packaged=True, status_path=tmp_path / "updates/status.json",
                                    layout_probe=lambda: True, licence_status=lambda: {"state": "dev"})
    return manager, install, archive, downloads


def assert_no_work(install, updates):
    assert not any(resources.INCOMING_PATTERN.fullmatch(path.name) for path in (install / "versions").iterdir())
    if updates.exists():
        assert not any(path.is_dir() for path in updates.iterdir())


@pytest.mark.parametrize("outcome", ["commit", "rollback", "failure"])
def test_staging_removed_for_every_transaction_outcome(tmp_path, monkeypatch, outcome):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch, healthy=outcome != "rollback")
    updates = payload.parent.parent
    for name in ("status.json", "settings.json", "newest.json", "newest-signed.json"):
        (updates / name).write_text("{}")
    if outcome == "failure":
        (package / "CRATOR.exe").write_bytes(b"TEST changed bootstrap")
    assert updater.apply_staged_update(payload) == (0 if outcome == "commit" else 1)
    assert_no_work(install, updates)
    for name in ("settings.json", "newest.json", "newest-signed.json"):
        assert (updates / name).read_text() == "{}"
    assert (updates / "status.json").exists()
    keep = {Path(reference).name for reference in read_pointer(install).values()}
    assert {path.name for path in (install / "versions").iterdir()} == keep


def test_successful_preparation_deletes_zip_and_uses_short_names(tmp_path, monkeypatch):
    manager, install, archive, downloads = prepared(tmp_path, monkeypatch)
    result = manager.prepare_and_launch(install, "127.0.0.1", 18791)
    assert result["started"] and len(downloads) == 1
    assert not downloads[0].exists()
    staging = downloads[0].parent
    assert re.fullmatch(r"s-[0-9a-f]{8}", staging.name)
    assert (staging / "pkg/update-manifest.json").exists()
    resources.remove_work_directory(staging, staging.parent)


def test_staging_collision_retries_without_reusing_existing_folder(tmp_path, monkeypatch):
    existing = tmp_path / "s-aaaaaaaa"
    existing.mkdir()
    (existing / "keep.txt").write_text("TEST")
    tokens = iter(["aaaaaaaa", "bbbbbbbb"])
    monkeypatch.setattr(resources.secrets, "token_hex", lambda count: next(tokens) if count == 4 else pytest.fail("8 hex"))
    assert resources.create_staging(tmp_path).name == "s-bbbbbbbb"
    assert (existing / "keep.txt").read_text() == "TEST"


@pytest.mark.parametrize("failure", ["copy", "verify", "fsync", "move"])
def test_incoming_removed_after_copy_verify_or_flush_failure(tmp_path, monkeypatch, failure):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    before = read_pointer(install)
    if failure == "copy":
        def partial_copy(source, target, **kwargs):
            (target / "partial_TEST.bin").write_bytes(b"TEST")
            raise OSError("TEST disk stopped during copy")
        monkeypatch.setattr(versioned_update.shutil, "copytree", partial_copy)
    elif failure == "verify":
        original = versioned_update.verify_candidate
        def verify(folder, manifest):
            if folder.name.startswith("in-"):
                raise OSError("TEST verification read failed")
            return original(folder, manifest)
        monkeypatch.setattr(versioned_update, "verify_candidate", verify)
    elif failure == "fsync":
        def failed_flush(handle):
            raise OSError("TEST flush failed")
        monkeypatch.setattr(versioned_update.os, "fsync", failed_flush)
    elif os.name == "nt":
        import ctypes

        original = ctypes.WinDLL
        def failed_move_library(*args, **kwargs):
            kernel = original(*args, **kwargs)
            def fail_move(*args):
                ctypes.set_last_error(5)
                return 0
            kernel.MoveFileExW = fail_move
            return kernel
        monkeypatch.setattr(ctypes, "WinDLL", failed_move_library)
    else:
        def failed_move(*args):
            raise OSError("TEST final move failed")
        monkeypatch.setattr(versioned_update.os, "rename", failed_move)
    assert updater.apply_staged_update(payload) == 1
    assert_no_work(install, payload.parent.parent)
    assert read_pointer(install) == before


def test_incoming_name_never_exceeds_final_folder(tmp_path, monkeypatch):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    original = shutil.copytree
    seen = []
    def copy(source, target, *args, **kwargs):
        if Path(source) == package / "versions/9.1.0-new_TEST":
            seen.append(target.name)
            assert re.fullmatch(r"in-[0-9a-f]{8}", target.name)
            assert len(target.name) <= len("9.1.0-new_TEST")
        return original(source, target, *args, **kwargs)
    monkeypatch.setattr(versioned_update.shutil, "copytree", copy)
    assert updater.apply_staged_update(payload) == 0 and len(seen) == 1


def test_short_final_folder_is_refused_before_incoming(tmp_path, monkeypatch):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    resources.remove_work_directory(package, package.parent)
    create_package(package, "9.1.0", build="x")
    assert updater.apply_staged_update(payload) == 1
    assert_no_work(install, payload.parent.parent)


def test_stale_cleanup_selects_only_work_folders_and_unreferenced_incoming(tmp_path):
    install = create_install(tmp_path / "install")
    local, roaming = tmp_path / "local/updates", tmp_path / "roaming/updates"
    doomed = ["s-1234abcd", "2.0.1-" + "a" * 32]
    kept = ["s-9999ABCD", "s-1234abcd-extra", "notes", "settings.json", "newest.json"]
    for base in (local, roaming):
        base.mkdir(parents=True)
        for name in doomed + kept:
            (base / name).mkdir()
            (base / name / "TEST.txt").write_bytes(b"TEST")
        (base / "s-deadbeef").write_bytes(b"TEST file, not directory")
    versions = install / "versions"
    for name in ("in-deadbeef", "incoming-" + "b" * 32):
        (versions / name).mkdir()
    active = "versions/in-12345678"
    (versions / Path(active).name).mkdir()
    (versions / Path(active).name / "CRATOR.exe").write_bytes(b"TEST")
    pointer = read_pointer(install)
    atomic_metadata(install / "current.json", {**pointer, "previous": active})
    with installation_lock(install):
        resources.cleanup_locked(install, local, roaming)
    for base in (local, roaming):
        assert all(not (base / name).exists() for name in doomed)
        assert all((base / name).is_dir() for name in kept)
        assert (base / "s-deadbeef").is_file()
    assert {path.name for path in versions.iterdir()} == {Path(pointer["active"]).name, Path(active).name}


@pytest.mark.parametrize("kind", ["junction", "symlink"])
@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows versioned-update cleanup (never started on macOS, agent/run_server.py)")
def test_cleanup_skips_links_in_roots_and_inside_work(tmp_path, monkeypatch, kind):
    install = create_install(tmp_path / "install")
    base = tmp_path / "updates"
    base.mkdir()
    outside = tmp_path / "outside_TEST"
    outside.mkdir()
    marker = outside / "keep_TEST.txt"
    marker.write_text("TEST outside")
    link = base / "s-aaaaaaaa"
    nested = base / "s-bbbbbbbb"
    nested.mkdir()
    child = nested / "linked"
    links = [link, child, install / "versions/in-aaaaaaaa"]
    if kind == "symlink":
        original = resources.is_link
        monkeypatch.setattr(resources, "is_link", lambda path: path in links or original(path))
    try:
        for path in links:
            if kind == "junction" and os.name == "nt":
                target = str(outside).replace("'", "''")
                name = str(path).replace("'", "''")
                subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                                f"New-Item -ItemType Junction -Path '{name}' -Target '{target}' | Out-Null"],
                               check=True, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                # Deterministic link seam; Windows symlink privilege is not required.
                path.mkdir()
        with installation_lock(install):
            resources.cleanup_locked(install, base, tmp_path / "missing")
        assert all(path.exists() for path in links)
        assert marker.read_text() == "TEST outside"
        assert not resources.remove_work_directory(base / "s-aaaaaaaa" / "child", link)
    finally:
        for path in links:
            if path.exists():
                if os.name == "nt":
                    os.rmdir(path)
                else:
                    path.unlink()


def test_startup_cleanup_never_waits_for_busy_lock(tmp_path, monkeypatch):
    install = create_install(tmp_path / "install")
    called = []
    monkeypatch.setattr(resources, "cleanup_locked", lambda *args: called.append(True))
    monkeypatch.setattr(resources, "below_normal_priority", lambda: called.append("priority"))
    with installation_lock(install):
        thread = resources.start_cleanup(install)
        thread.join(2)
        assert not thread.is_alive()
    assert called == ["priority"]


def test_startup_cleanup_returns_while_sweep_runs_below_normal(tmp_path, monkeypatch):
    install = create_install(tmp_path / "install")
    entered, release = threading.Event(), threading.Event()
    calls = []
    monkeypatch.setattr(resources, "below_normal_priority", lambda: calls.append("priority"))
    def sweep(*args):
        calls.append("sweep")
        entered.set()
        assert release.wait(2)
    monkeypatch.setattr(resources, "cleanup_locked", sweep)
    thread = resources.start_cleanup(install)
    try:
        assert entered.wait(1) and thread.is_alive() and thread.daemon
        assert calls == ["priority", "sweep"]
    finally:
        release.set()
        thread.join(2)


@pytest.mark.parametrize("point", ["download", "extract", "copy"])
def test_space_refusals_leave_no_work_at_all_three_points(tmp_path, monkeypatch, point):
    manager, install, archive, downloads = prepared(tmp_path, monkeypatch)
    calls = []
    def disk_usage(path):
        calls.append(path)
        fail = (point == "download" and len(calls) == 1) or (point == "extract" and len(calls) == 2)
        return SimpleNamespace(free=0 if fail or point == "copy" and len(calls) == 3 else 10 ** 12)
    monkeypatch.setattr(resources.shutil, "disk_usage", disk_usage)
    if point == "copy":
        manager.prepare_and_launch(install, "127.0.0.1", 18791)
        fake_processes(monkeypatch)
        payload = downloads[0].parent / "apply-update.json"
        data = json.loads(payload.read_bytes())
        data.pop("lockHandle", None)  # The fake launch did not inherit the now-closed lock.
        atomic_metadata(payload, data)
        assert updater.apply_staged_update(payload) == 1
        assert "free space on drive" in json.loads(manager._status_path.read_bytes())["error"]
    else:
        with pytest.raises(UpdateError, match=r"free space on drive .*needs about \d+\.\d GB.*\d+\.\d GB is free"):
            manager.prepare_and_launch(install, "127.0.0.1", 18791)
        assert bool(downloads) == (point == "extract")
    assert len(calls) == {"download": 1, "extract": 2, "copy": 3}[point]
    assert_no_work(install, manager._status_path.parent)


@pytest.mark.parametrize("same", [True, False])
def test_pre_download_budget_accounts_for_zip_deletion_and_volumes(tmp_path, monkeypatch, same):
    monkeypatch.setattr(resources, "same_volume", lambda *args: same)
    calls = []
    monkeypatch.setattr(resources, "require_space", lambda path, size: calls.append((path, size)))
    stage, install = tmp_path / "pkg", tmp_path / "install"
    resources.preflight_resources(stage, install, 100)
    assert calls == ([(stage, 400)] if same else [(stage, 300), (install, 200)])


def test_exact_extraction_and_payload_budgets(tmp_path, monkeypatch):
    package = create_package(tmp_path / "source")
    archive = archive_package(package, tmp_path / "TEST.zip")
    with zipfile.ZipFile(archive) as zipped:
        total = sum(entry.file_size for entry in zipped.infolist())
    calls = []
    monkeypatch.setattr(updater, "require_space", lambda path, size: calls.append(size))
    updater.safe_extract(archive, tmp_path / "pkg")
    assert calls == [total]
    calls.clear()
    monkeypatch.setattr(resources, "require_space", lambda path, size: calls.append(size))
    payload = package / f"versions/{updater.APP_VERSION}-new_TEST"
    resources.check_copy_resources(payload, tmp_path / "versions/in-aaaaaaaa")
    assert calls == [sum(path.stat().st_size for path in payload.rglob("*") if path.is_file())]


def test_unavailable_update_drive_stops_without_waiting(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "exists", lambda path: False)
    with pytest.raises(UpdateError, match="update drive is unavailable"):
        resources.existing_parent(tmp_path / "missing")


@pytest.mark.parametrize("layout", ["versioned", "already_running", "legacy"])
@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows versioned-update cleanup (never started on macOS, agent/run_server.py)")
def test_agent_start_schedules_cleanup_once_without_waiting(tmp_path, monkeypatch, layout):
    from agent import run_server
    install = create_install(tmp_path / "install")
    payload = install / read_pointer(install)["active"]
    if layout == "legacy":
        payload = tmp_path / "legacy"  # No versions/ layout: nothing to clean, and start-up continues.
        payload.mkdir()
    already_running = layout == "already_running"
    calls = []
    monkeypatch.setattr(run_server, "setup_environment", lambda: payload)
    monkeypatch.setattr(run_server, "runtime_resource_root", lambda: tmp_path / "resources")
    monkeypatch.setattr(run_server, "is_packaged", lambda: True)
    monkeypatch.setattr(run_server, "running_agent", lambda url: {"status": "ok"} if already_running else None)
    monkeypatch.setattr(run_server, "claim_agent", lambda port: True)  # never the real lock of port 5757
    monkeypatch.setenv("CRATOR_NO_BROWSER", "1")
    monkeypatch.setattr(resources, "start_cleanup", lambda root: calls.append(root))
    monkeypatch.setattr(run_server, "create_app", lambda: object())
    monkeypatch.setattr(run_server.uvicorn, "run", lambda *args, **kwargs: None)
    run_server.main()
    assert calls == ([install] if layout == "versioned" else [])


@pytest.mark.parametrize("name", ["STATUS.JSON", "settings.json", "Newest-signed.json", "transaction", "s-0123"])
def test_only_a_real_staging_folder_is_ever_removed(tmp_path, monkeypatch, name):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    data = json.loads(payload.read_bytes())
    other = payload.parent.parent / name
    payload.parent.rename(other)
    data.update(stagingRoot=str(other), packageRoot=str(other / "pkg"))
    path = other / "apply-update.json"
    atomic_metadata(path, data)
    with pytest.raises(UpdateError, match="staging folder name is invalid"):
        updater.apply_staged_update(path)
    assert path.exists() and (other / "pkg/CRATOR.exe").exists()


@pytest.mark.parametrize("which", ["install", "staging"])
def test_path_preflight_refuses_before_download(tmp_path, monkeypatch, which):
    manager, install, archive, downloads = prepared(tmp_path, monkeypatch)
    long = tmp_path / ("x" * (MAX_INSTALL_ROOT - path_length(tmp_path)))
    assert path_length(long) > MAX_INSTALL_ROOT
    if which == "install":
        install.rename(long)
        install = long
        message = "Please reinstall CRATOR"
    else:
        manager._status_path = long / "status.json"
        message = "data folder path is too long.*from the website"  # Reinstalling would not help here.
    with pytest.raises(UpdateError, match=message):
        manager.prepare_and_launch(install, "127.0.0.1", 18791)
    assert downloads == []
    assert_no_work(install, manager._status_path.parent)


def test_locked_zip_does_not_stop_the_update(tmp_path, monkeypatch):
    manager, install, archive, downloads = prepared(tmp_path, monkeypatch)
    real_unlink = Path.unlink

    def antivirus_holds_zip(path, *args, **kwargs):
        if path.name == updater.ASSET_NAME:
            raise PermissionError("TEST: the file is in use")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", antivirus_holds_zip)
    assert manager.prepare_and_launch(install, "127.0.0.1", 18791)["started"]
    assert downloads[0].exists()  # Left for the helper's staging cleanup.
    monkeypatch.setattr(Path, "unlink", real_unlink)
    resources.remove_work_directory(downloads[0].parent, downloads[0].parent.parent)


def test_space_message_uses_the_gb_windows_explorer_shows(tmp_path, monkeypatch):
    gb = 1024 ** 3
    monkeypatch.setattr(resources.shutil, "disk_usage", lambda path: SimpleNamespace(free=gb // 2))
    with pytest.raises(UpdateError, match=r"needs about 1\.0 GB and 0\.5 GB is free"):
        resources.require_space(tmp_path, gb - resources.SPACE_MARGIN)


@pytest.mark.parametrize("directory", [False, True])
def test_safe_extract_checks_every_target_before_any_write(tmp_path, directory):
    archive = tmp_path / "long_TEST.zip"
    destination = tmp_path / "pkg"
    limit = 247 if directory else 259
    relative = "versions/" + "x" * (limit - path_length(destination) - len("versions/") - 1 + 1)
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("CRATOR.exe", "TEST first valid entry")
        package.writestr(relative + ("/" if directory else ""), "")
        package.writestr("update-manifest.json", "{}")
    with pytest.raises(UpdateError, match="path is too long"):
        updater.safe_extract(archive, destination)
    assert not destination.exists()


def test_copy_path_check_precedes_any_incoming_write(tmp_path, monkeypatch):
    install, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    long_root = tmp_path / ("x" * (MAX_INSTALL_ROOT - path_length(tmp_path) - 1))
    install.rename(long_root)
    data = json.loads(payload.read_bytes())
    data["installRoot"] = str(long_root)
    atomic_metadata(payload, data)
    candidate = package / "versions/9.1.0-new_TEST"
    (candidate / ("x" * 110)).write_bytes(b"TEST")
    monkeypatch.setattr(versioned_update, "verify_candidate", lambda *args: None)
    monkeypatch.setattr(versioned_update.shutil, "copytree", lambda *args, **kwargs: pytest.fail("copy must not start"))
    assert updater.apply_staged_update(payload) == 1
    assert "path is too long" in json.loads((payload.parent.parent / "status.json").read_bytes())["error"]
    assert_no_work(long_root, payload.parent.parent)


def test_build_and_static_gates_reject_every_over_budget_entry(tmp_path):
    from tools.nuitka import release_build, release_gates
    archive = tmp_path / "bad_TEST.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("a" * 129, "TEST")
        package.writestr("b" * 130, "TEST")
        package.writestr("d" * 117 + "/", "")
    for audit in (release_build.audit_zip_paths, release_gates.static_gate):
        with pytest.raises(ValueError) as error:
            audit(archive)
        assert "a" * 129 in str(error.value) and "b" * 130 in str(error.value) and "d" * 117 in str(error.value)


def test_zip_audit_includes_implicit_directories_and_reports_longest(tmp_path):
    archive = tmp_path / "good_TEST.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("versions/9.1.0-new_TEST/assets/test.woff2", "TEST")
    report = audit_zip_paths(archive)
    assert report["longestDirectory"] == "versions/9.1.0-new_TEST/assets"
    assert report["longestFileCharacters"] == len(report["longestFile"])


def test_python_and_native_install_limits_match():
    source = (Path(__file__).resolve().parents[1] / "build/launcher/crator_launcher.c").read_text()
    assert int(re.search(r"^#define MAX_INSTALL_ROOT (\d+)$", source, re.M).group(1)) == MAX_INSTALL_ROOT
    assert path_length("a\U0001f600") == 3
    assert MAX_INSTALL_ROOT + 1 + 128 == 259
    assert MAX_INSTALL_ROOT + 1 + 116 == 247


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows release-gate environment (SystemRoot)")
def test_gate_storage_checks_and_environment_are_exercised_with_fakes(tmp_path):
    from tools.nuitka.release_gates import update_storage_report, observed_update_path
    from tools.nuitka.smoke_release import child_environment
    install = create_install(tmp_path / "install")
    roaming, local = tmp_path / "roaming", tmp_path / "local"
    local.mkdir()
    (local / "licence_TEST.bin").write_bytes(b"TEST local")
    env = child_environment(roaming, 18791, local=local)
    assert env["CRATOR_USER_DATA"] == str(roaming) and env["CRATOR_LOCAL_DATA"] == str(local)
    report = update_storage_report(install, roaming, local)
    assert report["roamingBytes"] == 0 and report["localBytes"] == 10
    staging = local / "updates/s-deadbeef"
    staging.mkdir(parents=True)
    assert update_storage_report(install, roaming, local) is None
    (staging / "TEST.bin").write_bytes(b"TEST")
    assert observed_update_path(local, install)["worstObservedCharacters"] > 0
    resources.remove_work_directory(staging, staging.parent)
    (install / "versions/in-deadbeef").mkdir()
    assert update_storage_report(install, roaming, local) is None
    (roaming / "logs").mkdir(parents=True)
    with pytest.raises(AssertionError, match="PC data leaked"):
        update_storage_report(install, roaming, local)
