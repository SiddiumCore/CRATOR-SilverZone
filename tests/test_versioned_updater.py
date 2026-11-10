"""Offline failure and power-loss tests for immutable Windows installations."""

import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import updater, versioned_update
from agent.update_files import (
    InstallationLock, UpdateError, atomic_metadata, installation_lock, read_pointer, recover_installation,
)
from agent.update_processes import installation_pids, wait_installation_exit
from versioned_helpers import (
    create_install, create_package, create_payload, fake_processes, staged_transaction,
)


@pytest.fixture(autouse=True)
def test_keys(monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")


def test_successful_transaction_keeps_previous_and_launcher(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    phases = []
    assert updater.apply_staged_update(payload, checkpoint=phases.append) == 0
    assert read_pointer(root) == {"active": "versions/9.1.0-new_TEST", "previous": f"versions/{updater.APP_VERSION}-old"}
    assert (root / "CRATOR.exe").read_bytes() == b"TEST fixed bootstrap"
    assert launches[0][0] == root / "versions/9.1.0-new_TEST"
    journal = json.loads((root / "update-state.json").read_bytes())
    assert journal["phase"] == "committed" and launches[0][2] == journal["nonce"]
    assert phases == ["finalized", "prepared", "waiting", "pointer_replaced", "switched", "process_started",
                      "started", "committed"]


class PowerLoss(BaseException):
    pass


@pytest.mark.parametrize("crash", [
    "finalized", "prepared", "waiting", "pointer_replaced", "switched", "process_started", "started", "committed",
])
def test_power_loss_recovery_at_each_transaction_boundary(tmp_path, monkeypatch, crash):
    root, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    before = read_pointer(root)

    def checkpoint(phase):
        if phase == crash:
            raise PowerLoss()

    with pytest.raises(PowerLoss):
        updater.apply_staged_update(payload, checkpoint=checkpoint)
    recovered = recover_installation(root)
    if crash == "committed":
        assert not recovered and read_pointer(root)["active"] == "versions/9.1.0-new_TEST"
    else:
        assert read_pointer(root) == before
        assert recovered == (crash != "finalized")
    assert not recover_installation(root)  # Recovery is idempotent.


@pytest.mark.parametrize("crash", ["old_pointer_restored", "old_process_started", "rolled_back"])
def test_power_loss_during_rollback_is_recoverable(tmp_path, monkeypatch, crash):
    root, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch, healthy=False)
    before = read_pointer(root)

    def checkpoint(phase):
        if phase == crash:
            raise PowerLoss()

    with pytest.raises(PowerLoss):
        updater.apply_staged_update(payload, checkpoint=checkpoint)
    recover_installation(root)
    assert read_pointer(root) == before
    assert json.loads((root / "update-state.json").read_bytes())["phase"] == "rolled_back"


def leave_pending(root, payload, monkeypatch):
    fake_processes(monkeypatch)

    def crash(phase):
        if phase == "switched":
            raise PowerLoss()

    with pytest.raises(PowerLoss):
        updater.apply_staged_update(payload, checkpoint=crash)


@pytest.mark.parametrize("damage", [b"{broken", b"", b'{"active":"../../escape","previous":"versions/nope"}'])
def test_journal_recovers_damaged_pointer(tmp_path, monkeypatch, damage):
    root, package, payload = staged_transaction(tmp_path)
    before = read_pointer(root)
    leave_pending(root, payload, monkeypatch)
    (root / "current.json").write_bytes(damage)
    assert recover_installation(root)
    assert read_pointer(root) == before


def test_live_lock_prevents_recovery(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    leave_pending(root, payload, monkeypatch)
    before = (root / "current.json").read_bytes()
    with installation_lock(root):
        assert not recover_installation(root)
        assert (root / "current.json").read_bytes() == before
    assert recover_installation(root)


def _only_the_installed_copy_restarted(launches, root, before):
    # Inspection U3 (24 Oct 2026): the old agent quits for the helper, so after a failure before the
    # switch the installed, verified CRATOR is started again. The update candidate is never started.
    # "--update-restart": it opens no new browser tab, the tab that started the update shows the result
    # (owner, 10 November 2026: tabs opening by themselves).
    assert [(Path(folder).resolve(), args, nonce) for folder, args, nonce, _process in launches] == [
        ((root / before["active"]).resolve(), ["--update-restart"], None)
    ]


@pytest.mark.parametrize("damage", ["incoming", "staged", "signature"])
def test_verification_failure_never_switches_or_launches(tmp_path, monkeypatch, damage):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    before = read_pointer(root)
    if damage == "incoming":
        original = shutil.copytree

        def damaged_copy(source, destination, **kwargs):
            original(source, destination, **kwargs)
            (destination / "CRATOR.exe").write_bytes(b"TEST damaged incoming")

        monkeypatch.setattr(versioned_update.shutil, "copytree", damaged_copy)
    else:
        name = "CRATOR.exe" if damage == "staged" else "CRATOR_Files/integrity.json.sig"
        (package / "versions/9.1.0-new_TEST" / name).write_bytes(b"TEST forged")
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before
    _only_the_installed_copy_restarted(launches, root, before)
    assert not (root / "update-state.json").exists()


@pytest.mark.parametrize("field,value", [
    ("schemaVersion", True), ("schemaVersion", 1), ("appId", "other"), ("platform", "mac-arm64"),
    ("version", "v9.1.0"), ("version", None), ("buildId", "../bad"), ("buildId", "A" * 81),
    ("layout", "flat"), ("payloadRoot", "versions/9.1.0-new_TEST/../old"),
    ("managedPaths", ["CRATOR.exe"]), ("seededPaths", ["settings.json"]),
    ("integrityPath", "arbitrary"), ("bootstrap", {}), ("extra", 1),
])
def test_transport_manifest_rejects_every_invalid_field(tmp_path, field, value):
    root = create_package(tmp_path / "package", "9.1.0")
    path = root / "update-manifest.json"
    data = json.loads(path.read_bytes())
    data[field] = value
    atomic_metadata(path, data)
    with pytest.raises((UpdateError, OSError)):
        updater.validate_manifest(root, "9.1.0")


@pytest.mark.parametrize("field", sorted(versioned_update.MANIFEST_FIELDS))
def test_transport_manifest_requires_all_fields(tmp_path, field):
    root = create_package(tmp_path / "package", "9.1.0")
    path = root / "update-manifest.json"
    data = json.loads(path.read_bytes())
    del data[field]
    atomic_metadata(path, data)
    with pytest.raises(UpdateError):
        updater.validate_manifest(root, "9.1.0")


@pytest.mark.parametrize("field,value", [
    ("version", True), ("version", 2), ("path", "versions/9.1.0-new_TEST/CRATOR.exe"),
    ("sha256", "A" * 64), ("sha256", None), ("extra", 1),
])
def test_bootstrap_manifest_fields_are_strict(tmp_path, field, value):
    root = create_package(tmp_path / "package", "9.1.0")
    path = root / "update-manifest.json"
    data = json.loads(path.read_bytes())
    data["bootstrap"][field] = value
    atomic_metadata(path, data)
    with pytest.raises(UpdateError):
        updater.validate_manifest(root, "9.1.0")


def test_mismatched_bootstrap_requires_installer(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    before = read_pointer(root)
    (root / "CRATOR.exe").write_bytes(b"TEST different launcher")
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before
    _only_the_installed_copy_restarted(launches, root, before)
    status = json.loads((tmp_path / "updates/status.json").read_bytes())
    assert status["state"] == "failed" and status["message"] == "The update could not be installed. CRATOR was not changed."
    assert "Install the new version from the website." in json.loads((tmp_path / "updates/status.json").read_bytes())["error"]


@pytest.mark.parametrize("name", [
    "../outside", "/absolute", "C:/drive", "versions/x/../escape", "versions/x/./alias", "versions//x",
    "versions/x\\escape", "versions/x/file:ads", "versions/x/NUL.txt", "versions/x/COM1", "versions/x/LPT9.txt",
    "versions/x/COM\u00b9.txt", "versions/x/CON .txt", "versions/x/trailing.", "versions/x/trailing ",
])
def test_zip_path_tricks_are_rejected_before_extraction(tmp_path, name):
    archive = tmp_path / "attack_TEST.zip"
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr(name, b"TEST")
    destination = tmp_path / "extract"
    with pytest.raises(UpdateError):
        updater.safe_extract(archive, destination)
    assert not destination.exists()


@pytest.mark.parametrize("names", [
    ["CRATOR.exe", "CRATOR.exe"], ["CRATOR.exe", "crator.exe"],
    ["versions/x/A/file", "versions/x/a/other"], ["versions/x/file", "versions/x/file/child"],
    ["versions/x/file/child", "versions/x/file"],
])
def test_zip_duplicate_case_alias_and_file_directory_conflicts(tmp_path, names):
    archive = tmp_path / "attack_TEST.zip"
    with zipfile.ZipFile(archive, "w") as package:
        for name in names:
            package.writestr(name, b"TEST")
    with pytest.raises(UpdateError):
        updater.safe_extract(archive, tmp_path / "extract")


@pytest.mark.parametrize("layout", ["v1", "extra-root", "two-versions", "missing-runner", "extra-asset", "extra-code"])
def test_bad_release_layout_never_runs_code(tmp_path, layout):
    package = create_package(tmp_path / "package", "9.1.0")
    if layout == "v1":
        (package / "CRATOR_Files").mkdir()
    elif layout == "extra-root":
        (package / "unknown.txt").write_bytes(b"TEST")
    elif layout == "two-versions":
        create_payload(package / "versions/9.2.0-other", "9.2.0", "other")
    elif layout == "missing-runner":
        (package / "versions/9.1.0-new_TEST/CRATORRunner.exe").unlink()
    else:
        (package / "versions/9.1.0-new_TEST" / ("extra.txt" if layout == "extra-asset" else "extra.dll")).write_bytes(b"TEST")
    with pytest.raises((UpdateError, OSError, ValueError)):
        data = updater.validate_manifest(package, "9.1.0")
        versioned_update.verify_candidate(package / data["payloadRoot"], data)


def test_process_wait_includes_orphaned_payloads_and_all_children(tmp_path, monkeypatch):
    rows = [
        (100, 0, str(tmp_path / "versions/old/CRATOR.exe")), (101, 100, "other.exe"),
        (102, 101, "other.exe"), (103, 0, str(tmp_path / "versions/old/CRATORRunner.exe")),
        (104, 0, "outside.exe"),
    ]
    assert installation_pids(tmp_path, 100, rows) == {100, 101, 102, 103}
    monkeypatch.setattr("agent.update_processes.windows_processes", lambda: rows)
    with pytest.raises(UpdateError, match="still running"):
        wait_installation_exit(tmp_path, 100, [], lambda pid: pid == 103, timeout=0)


def test_busy_processes_leave_old_pointer_and_pending_journal(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    before = read_pointer(root)

    def still_running(*args, **kwargs):
        raise UpdateError("CRATOR is still running")

    monkeypatch.setattr(versioned_update, "wait_installation_exit", still_running)
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before and launches == []
    assert json.loads((root / "update-state.json").read_bytes())["phase"] == "waiting"


def test_pruning_keeps_current_previous_and_ignores_locked_folders(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    create_payload(root / "versions/1.0.0-obsolete", "1.0.0", "obsolete")
    create_payload(root / "versions/1.1.0-locked", "1.1.0", "locked")
    outside = tmp_path / "outside"
    outside.mkdir()
    fake_processes(monkeypatch)
    original = shutil.rmtree

    def remove(path, **kwargs):
        if path.name.endswith("locked"):
            raise PermissionError("TEST locked")
        original(path, **kwargs)

    monkeypatch.setattr(versioned_update.shutil, "rmtree", remove)
    assert updater.apply_staged_update(payload) == 0
    assert {path.name for path in (root / "versions").iterdir()} == {updater.APP_VERSION + "-old", "9.1.0-new_TEST", "1.1.0-locked"}
    assert outside.exists()


def test_lab_mode_rechecked_by_detached_helper(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    atomic_metadata(tmp_path / "updates/settings.json", {"disableUpdates": True})
    before = read_pointer(root)
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before
    _only_the_installed_copy_restarted(launches, root, before)


@pytest.mark.parametrize("packaged", [False, True])
def test_source_and_v1_layout_offer_website_download(tmp_path, monkeypatch, packaged):
    release = updater.ReleaseInfo("9.1.0", "v9.1.0", "https://github.com/TEST.zip", 1, "0" * 64, "")
    monkeypatch.setattr(updater, "discover_latest_release", lambda *args: release)
    manager = updater.UpdateManager(lambda: False, packaged=packaged, status_path=tmp_path / "status.json",
                                    layout_probe=lambda: False, licence_status=lambda: {"state": "dev"})
    result = manager.check()
    assert result["state"] == "website_required" and result["message"] == "Download the new version from the website."
    with pytest.raises(UpdateError, match="Download the new version"):
        manager.prepare_and_launch(tmp_path, "127.0.0.1", 18791)


@pytest.mark.parametrize("field,value", [
    ("version", "9.0.0"), ("build", "other"), ("nonce", "wrong"), ("integrity", "pending"),
    ("integrity", "tampered"), ("appId", "other"), ("status", "failed"),
])
def test_health_gate_refuses_stale_server_or_incomplete_integrity(monkeypatch, field, value):
    data = {"version": "9.1.0", "build": "new", "nonce": "TESTnonce", "integrity": "ok", "appId": updater.APP_ID,
            "status": "ok"}
    data[field] = value

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, size):
            return json.dumps(data).encode()

    monkeypatch.setattr(updater, "open_loopback", lambda *a, **kw: Response())
    monkeypatch.setattr(updater.time, "sleep", lambda seconds: None)
    assert not updater._healthy("127.0.0.1", 18791, "9.1.0", "new", "TESTnonce", timeout=0.003)


def test_health_gate_accepts_the_matching_server(monkeypatch):
    # Control for the refusal cases above: the same fake reply with every field right is
    # accepted, so those cases fail on the field and not on a missed patch (inspection U1
    # moved the health check from urlopen to open_loopback).
    data = {"version": "9.1.0", "build": "new", "nonce": "TESTnonce", "integrity": "ok", "appId": updater.APP_ID,
            "status": "ok"}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, size):
            return json.dumps(data).encode()

    monkeypatch.setattr(updater, "open_loopback", lambda *a, **kw: Response())
    monkeypatch.setattr(updater.time, "sleep", lambda seconds: None)
    assert updater._healthy("127.0.0.1", 18791, "9.1.0", "new", "TESTnonce", timeout=5)


def test_health_reports_nonce_and_preserves_smoke_contract(tmp_path, monkeypatch):
    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "user_TEST"))
    monkeypatch.setenv("CRATOR_UPDATE_NONCE", "TESTnonce")
    with TestClient(create_app()) as client:
        data = client.get("/health").json()
    assert data["nonce"] == "TESTnonce" and data["status"] == "ok"
    assert data["appId"] == updater.APP_ID and data["version"] == updater.APP_VERSION
    assert "build" in data and "integrity" in data


@pytest.mark.skipif(os.name != "nt", reason="Windows inherited lock handles")
def test_installation_lock_handoff_has_no_unlocked_gap(tmp_path):
    root = create_install(tmp_path / "installed")
    ready = tmp_path / "ready_TEST"
    release = tmp_path / "release_TEST"
    lock = InstallationLock(root)
    script = "\n".join([
        "import sys, time", "from pathlib import Path", "from agent.update_files import InstallationLock",
        "lock = InstallationLock(Path(sys.argv[1]), int(sys.argv[2]))", "Path(sys.argv[3]).touch()",
        "while not Path(sys.argv[4]).exists():", "    time.sleep(0.02)", "lock.close()",
    ])
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(root), str(lock.handle), str(ready), str(release)],
        close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW, **lock.child_options(),
    )
    lock.close()
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.02)
        assert ready.exists()
        with pytest.raises(UpdateError, match="already in progress"):
            InstallationLock(root)
        release.touch()
        assert process.wait(timeout=5) == 0
        with installation_lock(root):
            pass
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=3)


@pytest.mark.skipif(os.name != "nt", reason="Windows candidate process job")
@pytest.mark.parametrize("commit", [False, True])
def test_candidate_job_stops_children_or_releases_after_commit(tmp_path, commit):
    from agent.update_processes import commit_candidate, start_candidate, stop_candidate

    child_record = tmp_path / "child_pid_TEST"
    script = "\n".join([
        "import subprocess, sys, time", "from pathlib import Path",
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])",
        "Path(sys.argv[1]).write_text(str(child.pid))", "time.sleep(30)",
    ])
    process = start_candidate([sys.executable, "-c", script, str(child_record)], tmp_path, dict(os.environ))
    child = None
    try:
        deadline = time.monotonic() + 5
        while not child_record.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert child_record.exists()
        child = int(child_record.read_text())
        assert updater._pid_exists(child)
        if commit:
            commit_candidate(process)
            assert process.poll() is None and updater._pid_exists(child)
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True, capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            stop_candidate(process)
        deadline = time.monotonic() + 3
        while updater._pid_exists(child) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not updater._pid_exists(child)
    finally:
        if process.poll() is None:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)


@pytest.mark.parametrize("field,value", [("phase", []), ("oldActive", "versions/../escape"),
                                         ("nonce", "bad"), ("build", "../bad"), ("version", "bad")])
def test_damaged_journal_is_not_guessed_or_repaired(tmp_path, monkeypatch, field, value):
    root, package, payload = staged_transaction(tmp_path)
    leave_pending(root, payload, monkeypatch)
    data = json.loads((root / "update-state.json").read_bytes())
    data[field] = value
    atomic_metadata(root / "update-state.json", data)
    before = (root / "current.json").read_bytes()
    with pytest.raises(UpdateError):
        recover_installation(root)
    assert (root / "current.json").read_bytes() == before


def test_atomic_pointer_failure_leaves_old_pointer_then_recovers(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    fake_processes(monkeypatch)
    before = read_pointer(root)
    original = versioned_update.atomic_metadata

    def fail_pointer(path, data):
        if path.name == "current.json":
            raise PermissionError("TEST replacement denied")
        original(path, data)

    monkeypatch.setattr(versioned_update, "atomic_metadata", fail_pointer)
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before
    assert recover_installation(root)


def test_commit_journal_failure_rolls_back(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    launches = fake_processes(monkeypatch)
    before = read_pointer(root)
    original = versioned_update.atomic_metadata

    def fail_commit(path, data):
        if data.get("phase") == "committed":
            raise OSError("TEST disk full")
        original(path, data)

    monkeypatch.setattr(versioned_update, "atomic_metadata", fail_commit)
    assert updater.apply_staged_update(payload) == 1
    assert read_pointer(root) == before and launches[0][3].stopped
    assert json.loads((root / "update-state.json").read_bytes())["phase"] == "rolled_back"


@pytest.mark.skipif(os.name != "nt", reason="Windows job on helper death")
def test_helper_crash_kills_candidate_and_its_children(tmp_path):
    record = tmp_path / "candidate_pid_TEST"
    child_record = tmp_path / "child_pid_TEST"
    candidate_script = "\n".join([
        "import subprocess, sys, time", "from pathlib import Path",
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])",
        "Path(sys.argv[1]).write_text(str(child.pid))", "time.sleep(30)",
    ])
    helper_script = "\n".join([
        "import os, sys, time", "from pathlib import Path",
        "from agent.update_processes import start_candidate",
        "p = start_candidate([sys.executable, '-c', sys.argv[1], sys.argv[2]], Path(sys.argv[3]), dict(os.environ))",
        "Path(sys.argv[4]).write_text(str(p.pid))", "deadline = time.monotonic() + 5",
        "while not Path(sys.argv[2]).exists() and time.monotonic() < deadline:", "    time.sleep(0.02)",
        "os._exit(7)",
    ])
    helper = subprocess.Popen(
        [sys.executable, "-c", helper_script, candidate_script, str(child_record), str(tmp_path), str(record)],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        assert helper.wait(timeout=8) == 7
        assert record.exists() and child_record.exists()
        pids = [int(record.read_text()), int(child_record.read_text())]
        deadline = time.monotonic() + 3
        while any(updater._pid_exists(pid) for pid in pids) and time.monotonic() < deadline:
            time.sleep(0.02)
        assert not any(updater._pid_exists(pid) for pid in pids)
    finally:
        if helper.poll() is None:
            subprocess.run(["taskkill", "/PID", str(helper.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            helper.wait(timeout=3)


def test_retained_payload_cannot_update_as_the_active_agent(tmp_path):
    from agent.update_files import installed_root

    root = create_install(tmp_path / "installed")
    older = create_payload(root / "versions/1.0.0-retained", "1.0.0", "retained")
    with pytest.raises(UpdateError, match="Download the new version"):
        installed_root(older)


def test_prepare_shows_installer_message_for_bootstrap_change(tmp_path, monkeypatch):
    from versioned_helpers import archive_package

    root = create_install(tmp_path / "installed")
    package = create_package(tmp_path / "release", "9.1.0")
    (root / "CRATOR.exe").write_bytes(b"TEST changed launcher")
    archive = archive_package(package, tmp_path / "release_TEST.zip")
    release = updater.ReleaseInfo("9.1.0", "v9.1.0", "https://github.com/TEST.zip", archive.stat().st_size, "0" * 64, "")
    monkeypatch.setattr(updater, "discover_latest_release", lambda *args: release)
    monkeypatch.setattr(updater, "download_verified", lambda item, path, progress: shutil.copy2(archive, path))
    monkeypatch.setattr(updater.subprocess, "Popen", lambda *args, **kw: pytest.fail("The bootstrap must not be replaced"))
    manager = updater.UpdateManager(lambda: False, packaged=True, status_path=tmp_path / "updates/status.json",
                                    layout_probe=lambda: True, licence_status=lambda: {"state": "dev"})
    with pytest.raises(UpdateError, match="Install the new version from the website"):
        manager.prepare_and_launch(root, "127.0.0.1", 18791)
    assert manager.status()["state"] == "website_required"
    assert manager.status()["message"] == "Install the new version from the website."


def test_finalized_interrupted_release_can_be_retried_without_overwrite(tmp_path, monkeypatch):
    root, package, payload = staged_transaction(tmp_path)
    metadata = json.loads(payload.read_bytes())
    fake_processes(monkeypatch)

    def crash(phase):
        if phase == "finalized":
            raise PowerLoss()

    with pytest.raises(PowerLoss):
        updater.apply_staged_update(payload, checkpoint=crash)
    executable = root / "versions/9.1.0-new_TEST/CRATOR.exe"
    timestamp = executable.stat().st_mtime_ns
    assert not payload.parent.exists()
    # Retry downloads a fresh package after the prior helper cleaned its staging.
    create_package(package, "9.1.0")
    atomic_metadata(payload, metadata)
    assert updater.apply_staged_update(payload) == 0
    assert executable.stat().st_mtime_ns == timestamp
    assert read_pointer(root)["active"] == "versions/9.1.0-new_TEST"
