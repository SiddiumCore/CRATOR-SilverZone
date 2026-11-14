"""PC data stays Local; user-authored documents keep their Roaming paths."""

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.generic import library
from src.licensing.store import LicenceStore
from src.runtime_paths import RuntimePaths
from agent.registry import RunRegistry
from agent.updater import UpdateManager


@pytest.mark.parametrize("local,user", [("local", "roaming"), ("", "roaming"), ("local", "")])
def test_local_data_overrides_take_precedence(tmp_path, monkeypatch, local, user):
    monkeypatch.setenv("CRATOR_LOCAL_DATA", str(tmp_path / local) if local else "")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / user) if user else "")
    assert library.local_data_dir() == (tmp_path / (local or user)).resolve()


@pytest.mark.parametrize("fallback", [False, True])
def test_windows_local_default_and_home_fallback(tmp_path, monkeypatch, fallback):
    env = {"APPDATA": str(tmp_path / "Roaming")}
    if not fallback:
        env["LOCALAPPDATA"] = str(tmp_path / "Local")
    monkeypatch.setattr(library, "os", SimpleNamespace(name="nt", environ=env))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert library.local_data_dir() == (tmp_path / "AppData/Local/CRATOR" if fallback else tmp_path / "Local/CRATOR")
    assert library.user_data_dir() == tmp_path / "Roaming/CRATOR"


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_other_platforms_share_user_folder(tmp_path, monkeypatch, platform):
    monkeypatch.setattr(library, "os", SimpleNamespace(name="posix", environ={}))
    monkeypatch.setattr(library.sys, "platform", platform)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert library.local_data_dir() == library.user_data_dir()


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows Local\\logs; a Mac logs to ~/Library/Logs/CRATOR (src/runtime_paths.py)")
def test_all_moved_and_retained_data_paths_with_split_folders(tmp_path, monkeypatch):
    from agent.api_drawer import drafts_root
    from agent.api_design import build_design_router
    from src.licensing.demo import claim_ticket
    from src.licensing.usage import UsageRecorder
    from telemetry_helpers import APP, COMPUTER

    roaming, local = tmp_path / "Roaming", tmp_path / "Local"
    monkeypatch.setenv("CRATOR_USER_DATA", str(roaming))
    monkeypatch.setenv("CRATOR_LOCAL_DATA", str(local))
    paths = RuntimePaths(packaged=True, payload=tmp_path / "payload")
    paths.prepare()
    assert paths.work_dir == local / "agent_work"
    assert paths.log_dir == local / "logs"
    assert Path(os.environ["MPLCONFIGDIR"]) == local / "cache/matplotlib"
    assert paths.user_data == roaming  # settings continue to use this property.
    assert RunRegistry().path == local / "recent_runs.json"
    store = LicenceStore()
    assert store.folder == local / "licence"
    assert store.templates == roaming / "templates"
    store.write_lease({"TEST": "lease"})
    store.write_state({"installId": "TEST", "terms": {"TEST": "acceptance"}}, {})
    claim_ticket({"ticketId": "TEST-ticket", "runId": "TEST-run"}, tmp_path / "output", store.folder)
    recorder = UsageRecorder(store.folder / "usage", enabled=lambda: True, app=APP,
                             facts=lambda: COMPUTER, schedule=False, now=lambda: 2_000_000_000)
    recorder.count("health.updateChecks.ok")
    recorder.fault(OSError("TEST"), test_all_moved_and_retained_data_paths_with_split_folders, crash=True)
    recorder.flush(force=True)
    assert list((local / "licence/tickets").glob("*.json"))
    assert list((local / "licence/usage").glob("????-??-??.json"))
    assert not (roaming / "licence").exists()
    manager = UpdateManager(lambda: False, licence_status=lambda: {"state": "dev"}, registry_reader=lambda: False)
    assert manager._status_path == local / "updates/status.json"
    assert manager._policy.path == local / "updates/settings.json"
    assert manager._seen_path == local / "updates/newest.json"
    assert library.TemplateLibrary(tmp_path / "builtins").user_root == roaming / "templates"
    assert drafts_root() == roaming / "drafts"

    # Exercise the real router's folder closures without creating an app or opening credentials.
    router = build_design_router(SimpleNamespace(library=None, jobs=None))
    functions = [route.endpoint for route in router.routes]
    found, seen = {}, set()
    while functions:
        function = functions.pop()
        if id(function) in seen:
            continue
        seen.add(id(function))
        if getattr(function, "__name__", "") in {"assets_dir", "data_dir"}:
            found[function.__name__] = function()
        for cell in getattr(function, "__closure__", None) or ():
            if callable(cell.cell_contents):
                functions.append(cell.cell_contents)
    assert found == {"assets_dir": roaming / "design_assets", "data_dir": roaming / "print_data"}


def test_recent_runs_copy_once_preserves_absolute_paths_and_roaming_file(tmp_path, monkeypatch):
    roaming, local = tmp_path / "Roaming", tmp_path / "Local"
    roaming.mkdir()
    monkeypatch.setenv("CRATOR_USER_DATA", str(roaming))
    monkeypatch.setenv("CRATOR_LOCAL_DATA", str(local))
    old = roaming / "recent_runs.json"
    content = json.dumps([{"dir": str(tmp_path / "old/absolute/output"), "opened": 123}]).encode()
    old.write_bytes(content)
    registry = RunRegistry()
    assert registry.path.read_bytes() == content and old.read_bytes() == content
    registry.path.write_bytes(b"[]")
    old.write_bytes(b"[{\"dir\":\"TEST later\"}]")
    assert RunRegistry().path.read_bytes() == b"[]"
    assert old.read_bytes() == b"[{\"dir\":\"TEST later\"}]"


def test_recent_runs_custom_path_has_no_migration(tmp_path, monkeypatch):
    roaming = tmp_path / "Roaming"
    roaming.mkdir()
    monkeypatch.setenv("CRATOR_USER_DATA", str(roaming))
    (roaming / "recent_runs.json").write_bytes(b"[]")
    custom = tmp_path / "custom.json"
    assert RunRegistry(custom).path == custom and not custom.exists()


def test_the_suite_never_falls_back_to_the_real_folders(monkeypatch):
    """tests/conftest.py: a test that lost its data-folder override (a delenv, or monkeypatch.undo(), which undoes the
    suite's own override too) gets an error, never the user's real CRATOR folders; so does every process it starts."""
    import subprocess

    real = [Path(os.environ.get("APPDATA", "")) / "CRATOR", Path(os.environ.get("LOCALAPPDATA", "")) / "CRATOR"]
    assert os.environ.get("CRATOR_TEST_SANDBOX") == "1"
    monkeypatch.undo()  # what happened on 14 November 2026: the test's own override is gone with it
    assert os.environ.get("CRATOR_TEST_SANDBOX") == "1"
    assert all(library.local_data_dir() != folder and library.user_data_dir() != folder for folder in real)  # the session's
    monkeypatch.delenv("CRATOR_USER_DATA")  # and with no override at all: an error, never the real folders
    monkeypatch.delenv("CRATOR_LOCAL_DATA", raising=False)
    with pytest.raises(RuntimeError, match="real CRATOR data folders"):
        library.local_data_dir()
    with pytest.raises(RuntimeError, match="real CRATOR data folders"):
        library.user_data_dir()
    probe = "from src.generic.library import local_data_dir; local_data_dir()"
    child = subprocess.run([sys.executable, "-c", probe], cwd=str(Path(__file__).resolve().parents[1]),
                           capture_output=True, text=True, timeout=120)
    assert child.returncode != 0 and "real CRATOR data folders" in child.stderr