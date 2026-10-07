from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import json
import shutil
import signal
import threading
import time

from fastapi.testclient import TestClient

from agent.app import create_app
from agent.config import AgentConfig
from macos import platform as mac_platform
from src.events import emit_machine_event


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _copy_run_resources(tmp_path: Path) -> Path:
    resources = tmp_path / "resources"
    shutil.copytree(REPOSITORY_ROOT / "templates", resources / "templates")
    shutil.copyfile(REPOSITORY_ROOT / "main.py", resources / "main.py")
    (resources / "gemini_config.json").write_text("{}", encoding="utf-8")
    return resources


def test_macos_capabilities_and_disabled_windows_updater(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")

    with TestClient(create_app()) as client:
        paths = client.get("/system/paths?geminiEnabled=true&jpgEnabled=true")
        assert paths.status_code == 200
        payload = paths.json()
        assert payload["platform"] == "macos"
        assert payload["pathSeparator"] == "/"
        assert payload["defaultOmrOutputPath"].endswith("/Downloads/CRATOR-Outputs")
        assert payload["defaultCompressOutputPath"].endswith(
            "/Downloads/CRATOR-Compressed-JPG"
        )

        updater = client.get("/updater/status")
        assert updater.status_code == 200
        assert updater.json()["supported"] is False
        assert updater.json()["platform"] == "macos"
        assert client.post("/updater/check").status_code == 400


def test_macos_enabled_updater_reports_the_assisted_asset_contract(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.delenv("CRATOR_DISABLE_UPDATER", raising=False)
    monkeypatch.setattr("agent.app.sys.platform", "darwin")
    monkeypatch.setattr(
        "agent.updater._default_update_root", lambda: tmp_path / "updates"
    )

    with TestClient(create_app()) as client:
        response = client.get("/updater/status")

    assert response.status_code == 200
    status = response.json()
    assert status["supported"] is True
    assert status["platform"] == "macos"
    assert status["installMode"] == "assisted"
    assert status["assetName"] == "CRATOR-macOS-arm64.zip"


def test_picker_and_open_template_routes_use_macos_adapters(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    selected = tmp_path / "Input Folder"
    selected.mkdir()
    opened = []
    monkeypatch.setattr(mac_platform, "pick_folder", lambda _title: str(selected))
    monkeypatch.setattr(mac_platform, "open_path", lambda path: opened.append(Path(path)))

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        picked = client.post(f"/session/{session_id}/pick_input_dir")
        assert picked.status_code == 200
        assert picked.json()["path"] == str(selected)

        opened_response = client.post(
            f"/session/{session_id}/open_template", data={"kind": "main"}
        )
        assert opened_response.status_code == 200
        assert opened and opened[0].name == "template.json"


def test_open_templates_folder_reveals_active_writable_resource_directory(
    monkeypatch, tmp_path
):
    resources = tmp_path / "Application Support" / "CRATOR" / "resources"
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    opened = []
    monkeypatch.setattr(mac_platform, "open_path", lambda path: opened.append(Path(path)))

    with TestClient(create_app()) as client:
        response = client.post("/templates/open_folder")

    templates_dir = (resources / "templates").resolve()
    assert response.status_code == 200
    assert response.json() == {"ok": True, "path": str(templates_dir)}
    assert templates_dir.is_dir()
    assert opened == [templates_dir]


def test_open_templates_folder_route_is_not_available_outside_macos(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setattr("agent.app.sys.platform", "win32")

    with TestClient(create_app()) as client:
        response = client.post("/templates/open_folder")

    assert response.status_code == 404
    assert "macOS only" in response.json()["detail"]


def test_gemini_settings_round_trip_through_keychain_adapter(monkeypatch, tmp_path):
    resources = tmp_path / "resources"
    resources.mkdir()
    (resources / "gemini_config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    stored = {"value": ""}
    monkeypatch.setattr(
        mac_platform, "read_keychain_secret", lambda: stored["value"]
    )
    monkeypatch.setattr(
        mac_platform,
        "save_keychain_secret",
        lambda value: stored.__setitem__("value", value),
    )
    monkeypatch.setattr(
        mac_platform,
        "delete_keychain_secret",
        lambda: stored.__setitem__("value", ""),
    )

    with TestClient(create_app()) as client:
        assert client.get("/gemini/settings").json()["configured"] is False
        saved = client.put(
            "/gemini/settings", json={"apiKey": "test-key-that-is-long-enough"}
        )
        assert saved.status_code == 200
        assert saved.json()["source"] == "macos_keychain"
        assert client.get("/gemini/settings").json()["configured"] is True
        removed = client.delete("/gemini/settings")
        assert removed.status_code == 200
        assert removed.json()["configured"] is False


def test_macos_never_falls_back_to_legacy_config(monkeypatch, tmp_path):
    resources = tmp_path / "resources"
    resources.mkdir()
    (resources / "gemini_config.json").write_text(
        '{"gemini_api_key":"legacy-config-key-value"}', encoding="utf-8"
    )
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    stored = {"value": "secure-keychain-key-value"}
    monkeypatch.setattr(
        mac_platform, "read_keychain_secret", lambda: stored["value"]
    )
    monkeypatch.setattr(
        mac_platform,
        "delete_keychain_secret",
        lambda: stored.__setitem__("value", ""),
    )

    with TestClient(create_app()) as client:
        current = client.get("/gemini/settings").json()
        assert current["configured"] is True
        assert current["source"] == "macos_keychain"

        removed = client.delete("/gemini/settings").json()
        assert removed["configured"] is False
        assert removed["source"] == "none"


def test_gemini_delete_surfaces_keychain_failure(monkeypatch, tmp_path):
    resources = tmp_path / "resources"
    resources.mkdir()
    (resources / "gemini_config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setattr(
        mac_platform,
        "delete_keychain_secret",
        lambda: (_ for _ in ()).throw(RuntimeError("keychain locked")),
    )

    with TestClient(create_app()) as client:
        response = client.delete("/gemini/settings")

    assert response.status_code == 500
    assert "keychain locked" in response.json()["detail"]


def test_main_starter_template_uses_canonical_marker_ratio(monkeypatch, tmp_path):
    resources = tmp_path / "resources"
    resources.mkdir()
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")

    with TestClient(create_app()) as client:
        response = client.get("/templates?kind=main")

    assert response.status_code == 200
    starter = json.loads(response.json()["content"])
    assert starter["preProcessors"][0]["options"]["sheetToMarkerWidthRatio"] == 18


def test_template_preview_ignores_macos_metadata_images(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "preview-input"
    metadata_dir = input_dir / "__MACOSX"
    metadata_dir.mkdir(parents=True)
    (input_dir / "._000-first.jpeg").write_bytes(b"not an image")
    (metadata_dir / "000-first.jpeg").write_bytes(b"not an image")
    real_image = input_dir / "real-sheet.jpeg"
    shutil.copyfile(REPOSITORY_ROOT / "inputs" / "Input_1.jpeg", real_image)
    template = (REPOSITORY_ROOT / "templates" / "main" / "template.json").read_text(
        encoding="utf-8"
    )

    with TestClient(create_app()) as client:
        response = client.post(
            "/templates/preview",
            data={"content": template, "kind": "main", "inputDirPath": str(input_dir)},
        )

    assert response.status_code == 200, response.text
    assert response.json()["imagePath"] == str(real_image)
    assert response.json()["image"].startswith("data:image/jpeg;base64,")


def test_run_progress_total_ignores_macos_metadata_images(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "run-input"
    output_dir = tmp_path / "run-output"
    metadata_dir = input_dir / "__MACOSX"
    metadata_dir.mkdir(parents=True)
    (input_dir / "real-sheet.jpeg").write_bytes(b"image content is handled by the real worker")
    (input_dir / "._real-sheet.jpeg").write_bytes(b"appledouble")
    (input_dir / ".DS_Store").write_bytes(b"finder")
    (metadata_dir / "phantom.jpeg").write_bytes(b"zip metadata")

    class FinishedProcess:
        pid = 42424

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    monkeypatch.setattr("agent.app.subprocess.Popen", lambda *args, **kwargs: FinishedProcess())

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        response = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(input_dir), "outputDirPath": str(output_dir)},
        )
        assert response.status_code == 200, response.text
        log_text = (tmp_path / "work" / session_id / "run.log").read_text(encoding="utf-8")

    assert "CRATOR_PROGRESS_TOTAL total=1" in log_text


def test_redirected_machine_events_remain_single_line_and_fully_parse(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    long_file_name = f"{'Long Mac filename ' * 20}sheet.jpeg"
    redirected = StringIO()
    with redirect_stdout(redirected):
        emit_machine_event(
            "CRATOR_PROGRESS processed=7 total=12 "
            f"status=success file={long_file_name}"
        )
        emit_machine_event(
            "CRATOR_STAGE status=creating_access "
            "message=Creating Microsoft Access database"
        )

    event_lines = redirected.getvalue().splitlines()
    assert len(event_lines) == 2
    assert event_lines[0].endswith(long_file_name)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        run_log = tmp_path / "work" / session_id / "run.log"
        run_log.write_text(redirected.getvalue(), encoding="utf-8")
        response = client.get(f"/session/{session_id}/status")

    assert response.status_code == 200, response.text
    progress = response.json()["progress"]
    assert progress["processed"] == 7
    assert progress["total"] == 12
    assert progress["status"] == "success"
    assert progress["file"] == long_file_name
    assert progress["stage"] == "creating_access"
    assert progress["message"] == "Creating Microsoft Access database"


def test_macos_worker_stop_terminates_the_entire_process_group(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "stop-input"
    output_dir = tmp_path / "stop-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    finished = threading.Event()
    popen_options = []
    signals = []

    class ControlledProcess:
        pid = 51515

        def poll(self):
            return -signal.SIGTERM if finished.is_set() else None

        def wait(self, timeout=None):
            finished.wait(timeout=timeout or 2)
            return -signal.SIGTERM

        def terminate(self):
            raise AssertionError("macOS cancellation must signal the worker process group")

        def kill(self):
            raise AssertionError("macOS cancellation must signal the worker process group")

    def fake_popen(*args, **kwargs):
        popen_options.append(kwargs)
        return ControlledProcess()

    def fake_killpg(process_group, sig):
        signals.append((process_group, sig))
        finished.set()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)
    monkeypatch.setattr("agent.app.os.killpg", fake_killpg)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(input_dir), "outputDirPath": str(output_dir)},
        )
        assert started.status_code == 200, started.text
        stopped = client.post(f"/session/{session_id}/stop")

    assert stopped.status_code == 200
    assert stopped.json()["state"] == "stopped"
    assert popen_options and popen_options[0]["start_new_session"] is True
    assert signals == [(ControlledProcess.pid, signal.SIGTERM)]


def test_app_shutdown_idempotently_terminates_tracked_process_groups(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "shutdown-input"
    output_dir = tmp_path / "shutdown-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    finished = threading.Event()
    signals = []

    class ControlledProcess:
        pid = 61616

        def poll(self):
            return -signal.SIGTERM if finished.is_set() else None

        def wait(self, timeout=None):
            if not finished.wait(timeout=timeout):
                raise TimeoutError("test worker did not receive its shutdown signal")
            return -signal.SIGTERM

        def terminate(self):
            raise AssertionError("macOS shutdown must signal the worker process group")

        def kill(self):
            raise AssertionError("macOS shutdown must signal the worker process group")

    monkeypatch.setattr(
        "agent.app.subprocess.Popen", lambda *args, **kwargs: ControlledProcess()
    )

    def fake_killpg(process_group, sig):
        signals.append((process_group, sig))
        finished.set()

    monkeypatch.setattr("agent.app.os.killpg", fake_killpg)
    app = create_app()

    with TestClient(app) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(input_dir), "outputDirPath": str(output_dir)},
        )
        assert started.status_code == 200, started.text

    assert signals == [(ControlledProcess.pid, signal.SIGTERM)]
    assert finished.is_set()

    # Explicit close, lifespan shutdown, and any outer runner safeguard may all
    # converge on the same cleanup callback without signalling children twice.
    app.state.stop_all_work_for_shutdown()
    assert signals == [(ControlledProcess.pid, signal.SIGTERM)]


def test_app_shutdown_preserves_non_macos_process_termination(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setattr("agent.app.sys.platform", "win32")
    input_dir = tmp_path / "windows-shutdown-input"
    output_dir = tmp_path / "windows-shutdown-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    finished = threading.Event()
    termination_calls = []
    popen_options = []

    class ControlledProcess:
        pid = 62626

        def poll(self):
            return 0 if finished.is_set() else None

        def wait(self, timeout=None):
            if not finished.wait(timeout=timeout):
                raise TimeoutError("test worker was not terminated")
            return 0

        def terminate(self):
            termination_calls.append("terminate")
            finished.set()

        def kill(self):
            raise AssertionError("a responsive Windows worker must not be killed")

    def fake_popen(*args, **kwargs):
        popen_options.append(kwargs)
        return ControlledProcess()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(input_dir), "outputDirPath": str(output_dir)},
        )
        assert started.status_code == 200, started.text

    assert termination_calls == ["terminate"]
    assert popen_options and "start_new_session" not in popen_options[0]


def test_app_shutdown_terminates_both_combined_mode_process_groups(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setenv("GEMINI_API_KEY", "test-combined-shutdown-key-value")
    input_dir = tmp_path / "combined-shutdown-input"
    output_dir = tmp_path / "combined-shutdown-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    process_events = {63631: threading.Event(), 63632: threading.Event()}
    created_processes = []
    signals = []

    class ControlledProcess:
        def __init__(self, pid):
            self.pid = pid

        def poll(self):
            return -signal.SIGTERM if process_events[self.pid].is_set() else None

        def wait(self, timeout=None):
            if not process_events[self.pid].wait(timeout=timeout):
                raise TimeoutError("combined worker was not terminated")
            return -signal.SIGTERM

        def terminate(self):
            raise AssertionError("macOS shutdown must signal each process group")

        def kill(self):
            raise AssertionError("macOS shutdown must signal each process group")

    def fake_popen(*args, **kwargs):
        process = ControlledProcess(63631 + len(created_processes))
        created_processes.append(process)
        return process

    def fake_killpg(process_group, sig):
        signals.append((process_group, sig))
        process_events[process_group].set()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)
    monkeypatch.setattr("agent.app.os.killpg", fake_killpg)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(output_dir),
                "extractContactInfo": "true",
            },
        )
        assert started.status_code == 200, started.text
        assert started.json()["mode"] == "combined"

    assert len(created_processes) == 2
    assert sorted(signals) == [
        (63631, signal.SIGTERM),
        (63632, signal.SIGTERM),
    ]


def test_stop_during_finalization_cancels_and_cannot_publish_stale_outputs(
    monkeypatch, tmp_path
):
    resources = _copy_run_resources(tmp_path)
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setenv("GEMINI_API_KEY", "test-finalizer-stop-key-value")
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "finalizer-input"
    output_dir = tmp_path / "finalizer-output"
    duplicate_output = tmp_path / "duplicate-output"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")
    old_access = output_dir / "previous.accdb"
    old_access.write_bytes(b"known-good database from an older run")

    finalizer_started = threading.Event()
    finalizer_cancelled = threading.Event()
    processes_created = []

    class FinishedProcess:
        def __init__(self, pid):
            self.pid = pid

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    def fake_popen(command, **kwargs):
        process = FinishedProcess(64641 + len(processes_created))
        processes_created.append(process)
        if "--contactInfoOnly" not in command:
            stage = Path(command[command.index("--outputDir") + 1])
            stage.mkdir(parents=True, exist_ok=True)
            (stage / "omr.csv").write_text(
                f"FILENM,Score\n{input_dir / 'sheet.jpeg'},7\n", encoding="utf-8"
            )
        return process

    def cancellable_merge(**kwargs):
        cancel_event = kwargs["cancel_event"]
        finalizer_started.set()
        if not cancel_event.wait(timeout=5):
            raise TimeoutError("finalizer did not receive cancellation")
        finalizer_cancelled.set()
        raise InterruptedError("test finalizer cancelled")

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)
    monkeypatch.setattr("agent.app.merge_omr_and_contact_results", cancellable_merge)
    app = create_app()
    template_path = resources / "templates" / "main" / "template.json"
    original_template = template_path.read_text(encoding="utf-8")

    with TestClient(app) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(output_dir),
                "extractContactInfo": "true",
            },
        )
        assert started.status_code == 200, started.text
        assert finalizer_started.wait(timeout=5)
        assert app.state.updater_has_active_work() is True

        template_save = client.post(
            "/templates",
            data={"kind": "main", "content": '{"emptyValue":"changed"}'},
        )
        assert template_save.status_code == 409
        assert template_path.read_text(encoding="utf-8") == original_template

        duplicate = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(duplicate_output),
            },
        )
        assert duplicate.status_code == 409
        assert not duplicate_output.exists()

        stopped = client.post(f"/session/{session_id}/stop")
        assert stopped.status_code == 200
        assert stopped.json()["state"] == "stopped"
        assert finalizer_cancelled.wait(timeout=5)

        deadline = time.monotonic() + 5
        while app.state.updater_has_active_work() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert app.state.updater_has_active_work() is False
        final_status = client.get(f"/session/{session_id}/status").json()

    assert final_status["state"] == "stopped"
    assert all(item["path"] != str(old_access) for item in final_status["outputs"])
    assert old_access.read_bytes() == b"known-good database from an older run"


def test_shutdown_waits_for_and_cancels_running_finalizer(monkeypatch, tmp_path):
    resources = _copy_run_resources(tmp_path)
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setenv("GEMINI_API_KEY", "test-finalizer-shutdown-key-value")
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "shutdown-finalizer-input"
    output_dir = tmp_path / "shutdown-finalizer-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")
    finalizer_started = threading.Event()
    finalizer_finished = threading.Event()
    process_count = 0

    class FinishedProcess:
        def __init__(self, pid):
            self.pid = pid

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    def fake_popen(command, **kwargs):
        nonlocal process_count
        process_count += 1
        if "--contactInfoOnly" not in command:
            stage = Path(command[command.index("--outputDir") + 1])
            stage.mkdir(parents=True, exist_ok=True)
            (stage / "omr.csv").write_text(
                f"FILENM,Score\n{input_dir / 'sheet.jpeg'},7\n", encoding="utf-8"
            )
        return FinishedProcess(65650 + process_count)

    def cancellable_merge(**kwargs):
        finalizer_started.set()
        try:
            if not kwargs["cancel_event"].wait(timeout=5):
                raise TimeoutError("shutdown did not cancel finalizer")
            raise InterruptedError("test shutdown cancellation")
        finally:
            finalizer_finished.set()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)
    monkeypatch.setattr("agent.app.merge_omr_and_contact_results", cancellable_merge)
    app = create_app()

    with TestClient(app) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(output_dir),
                "extractContactInfo": "true",
            },
        )
        assert started.status_code == 200, started.text
        assert finalizer_started.wait(timeout=5)

    assert process_count == 2
    assert finalizer_finished.is_set()
    status = json.loads((tmp_path / "work" / session_id / "status.json").read_text())
    assert status["state"] == "stopped"


def test_run_outputs_include_changed_artifacts_but_not_unchanged_old_files(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "signature-input"
    output_dir = tmp_path / "signature-output"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")
    changed_csv = output_dir / "result.csv"
    unchanged_access = output_dir / "result.accdb"
    changed_csv.write_text("old\n", encoding="utf-8")
    unchanged_access.write_bytes(b"known-good old access")

    class FinishedProcess:
        pid = 66666

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    def fake_popen(*args, **kwargs):
        changed_csv.write_text("new,current,run\n1,2,3\n", encoding="utf-8")
        return FinishedProcess()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(input_dir), "outputDirPath": str(output_dir)},
        )
        assert started.status_code == 200, started.text
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            status = client.get(f"/session/{session_id}/status").json()
            if status["state"] == "done":
                break
            time.sleep(0.01)

    output_paths = {item["path"] for item in status["outputs"]}
    assert str(changed_csv) in output_paths
    assert str(unchanged_access) not in output_paths


def test_duplicate_run_is_rejected_before_second_output_is_prepared(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "race-input"
    first_output = tmp_path / "first-output"
    second_output = tmp_path / "second-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    preparation_started = threading.Event()
    allow_preparation = threading.Event()
    original_copyfile = shutil.copyfile
    popen_calls = []

    def blocking_copyfile(source, destination, *args, **kwargs):
        if (
            Path(destination) == input_dir / "omr_marker.jpg"
            and not preparation_started.is_set()
        ):
            preparation_started.set()
            if not allow_preparation.wait(timeout=5):
                raise TimeoutError("test did not release the first run")
        return original_copyfile(source, destination, *args, **kwargs)

    class FinishedProcess:
        pid = 71717

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    def fake_popen(*args, **kwargs):
        popen_calls.append((args, kwargs))
        return FinishedProcess()

    monkeypatch.setattr("agent.app.shutil.copyfile", blocking_copyfile)
    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        first_response = {}

        def start_first_run():
            first_response["value"] = client.post(
                f"/session/{session_id}/run",
                data={
                    "inputDirPath": str(input_dir),
                    "outputDirPath": str(first_output),
                },
            )

        first_thread = threading.Thread(target=start_first_run)
        first_thread.start()
        assert preparation_started.wait(timeout=5)
        try:
            duplicate = client.post(
                f"/session/{session_id}/run",
                data={
                    "inputDirPath": str(input_dir),
                    "outputDirPath": str(second_output),
                },
            )
            assert duplicate.status_code == 409, duplicate.text
            assert not second_output.exists()
            assert not (tmp_path / "work" / session_id / "status.json").exists()
        finally:
            allow_preparation.set()
            first_thread.join(timeout=10)

        assert not first_thread.is_alive()
        assert first_response["value"].status_code == 200

    assert len(popen_calls) == 1


def test_failed_run_validation_releases_atomic_reservation(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    missing_input = tmp_path / "missing-input"

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        first = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(missing_input)},
        )
        retry = client.post(
            f"/session/{session_id}/run",
            data={"inputDirPath": str(missing_input)},
        )

    assert first.status_code == 400
    assert retry.status_code == 400
    assert "does not exist" in retry.json()["detail"]


def test_contact_only_stop_reports_gemini_state(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setenv("GEMINI_API_KEY", "test-contact-only-key-value")
    input_dir = tmp_path / "contact-input"
    output_dir = tmp_path / "contact-output"
    input_dir.mkdir()
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")

    finished = threading.Event()

    class ControlledProcess:
        pid = 52525

        def poll(self):
            return -signal.SIGTERM if finished.is_set() else None

        def wait(self, timeout=None):
            finished.wait(timeout=timeout or 2)
            return -signal.SIGTERM

        def terminate(self):
            raise AssertionError("macOS cancellation must signal the worker process group")

        def kill(self):
            raise AssertionError("macOS cancellation must signal the worker process group")

    monkeypatch.setattr(
        "agent.app.subprocess.Popen", lambda *args, **kwargs: ControlledProcess()
    )
    monkeypatch.setattr(
        "agent.app.os.killpg", lambda _process_group, _signal: finished.set()
    )

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(output_dir),
                "contactInfoOnly": "true",
            },
        )
        assert started.status_code == 200, started.text
        stopped = client.post(f"/session/{session_id}/stop")

    assert stopped.status_code == 200
    assert stopped.json()["state"] == "stopped"
    assert stopped.json()["mode"] == "contact_only"
    assert stopped.json()["omrState"] is None
    assert stopped.json()["contactState"] == "stopped"


def test_set_layout_api_does_not_mutate_input_or_output(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    input_dir = tmp_path / "layout-input"
    output_dir = tmp_path / "layout-output"
    prior_results = output_dir / "Main" / "Results"
    input_dir.mkdir()
    prior_results.mkdir(parents=True)
    (input_dir / "sheet.jpeg").write_bytes(b"worker input")
    sentinel = prior_results / "existing.csv"
    sentinel.write_text("must remain", encoding="utf-8")

    class FinishedProcess:
        pid = 53535

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

        def terminate(self):
            return None

        def kill(self):
            return None

    popen_calls = []

    def fake_popen(*args, **kwargs):
        popen_calls.append((args, kwargs))
        return FinishedProcess()

    monkeypatch.setattr("agent.app.subprocess.Popen", fake_popen)

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        started = client.post(
            f"/session/{session_id}/run",
            data={
                "inputDirPath": str(input_dir),
                "outputDirPath": str(output_dir),
                "setLayout": "true",
                "extractContactInfo": "true",
            },
        )

    assert started.status_code == 200, started.text
    assert started.json()["mode"] == "layout"
    assert popen_calls
    command = popen_calls[0][0][0]
    assert "--setLayout" in command
    assert "--extractContactInfo" not in command
    assert not (input_dir / "omr_marker.jpg").exists()
    assert not (input_dir / "config.json").exists()
    assert sentinel.read_text(encoding="utf-8") == "must remain"
