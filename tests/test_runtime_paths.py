"""Frozen user state is selected before configuration, logging or credential reads."""

import json
import os
import sys
from types import SimpleNamespace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent.config import AgentConfig
from src.runtime_paths import RuntimePaths


def frozen_paths(tmp_path):
    payload = tmp_path / "versions" / "TEST-build"
    resources = payload / "CRATOR_Files"
    resources.mkdir(parents=True)
    return RuntimePaths(packaged=True, payload=payload, resources=resources, user_data=tmp_path / "user")


def test_work_path_chosen_at_config_creation(tmp_path, monkeypatch):
    paths = frozen_paths(tmp_path)
    monkeypatch.chdir(tmp_path)
    config = AgentConfig(paths=paths)
    assert config.base_work_dir == paths.user_data / "agent_work"
    assert not (tmp_path / "agent_work").exists()


def test_source_work_dir_resolves_current_directory_lazily(tmp_path, monkeypatch):
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.chdir(first)
    assert AgentConfig.base_work_dir == first / "agent_work"
    monkeypatch.chdir(second)
    assert AgentConfig().base_work_dir == second / "agent_work"


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows Local AppData cache; Mac: macos/tests/test_launcher.py (Library/Caches)")
def test_frozen_logging_and_cache_are_selected_before_handler(tmp_path, monkeypatch):
    from agent import run_server

    paths = frozen_paths(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CRATOR_LOG_DIR", str(tmp_path / "ignored"))
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "ignored-cache"))
    seen = []

    def configure(value):
        assert os.environ["MPLCONFIGDIR"] == str(paths.user_data / "cache/matplotlib")
        assert Path(os.environ["MPLCONFIGDIR"]).is_dir()
        seen.append(value["handlers"]["file"]["filename"])

    monkeypatch.setattr(run_server.logging.config, "dictConfig", configure)
    run_server.setup_environment(paths=paths)
    assert seen == [str(paths.user_data / "logs/CRATOR.log")]
    assert not (paths.payload / "CRATOR.log").exists()


def test_source_log_and_cache_behavior_unchanged(tmp_path, monkeypatch):
    paths = RuntimePaths(packaged=False, payload=tmp_path)
    monkeypatch.delenv("CRATOR_LOG_DIR", raising=False)
    monkeypatch.setenv("MPLCONFIGDIR", "TEST existing")
    paths.prepare()
    assert paths.log_dir == tmp_path / "agent"
    assert os.environ["MPLCONFIGDIR"] == "TEST existing"
    monkeypatch.setenv("CRATOR_LOG_DIR", str(tmp_path / "source-logs"))
    assert paths.log_dir == tmp_path / "source-logs"


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows settings-file migration; a Mac keeps the key in the Keychain")
def test_gemini_settings_copy_once_keeps_old_file(tmp_path):
    paths = frozen_paths(tmp_path)
    old = paths.resources / "gemini_config.json"
    old.write_bytes(b'{"gemini_api_key":"TEST old"}\n')
    target = paths.gemini_settings()
    assert target == paths.user_data / "settings/gemini_config.json"
    assert target.read_bytes() == old.read_bytes()
    target.write_bytes(b'{"gemini_api_key":"TEST new"}\n')
    old.write_bytes(b'{"gemini_api_key":"TEST later old"}\n')
    assert paths.gemini_settings().read_bytes() == b'{"gemini_api_key":"TEST new"}\n'
    assert old.read_bytes() == b'{"gemini_api_key":"TEST later old"}\n'


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows settings-file migration; a Mac keeps the key in the Keychain")
def test_blank_default_generated_without_old_config(tmp_path):
    paths = frozen_paths(tmp_path)
    assert json.loads(paths.gemini_settings().read_bytes()) == {"gemini_api_key": ""}
    assert not (paths.resources / "gemini_config.json").exists()


def test_packaged_module_path_is_not_mistaken_for_repository(tmp_path, monkeypatch):
    from src import runtime_paths

    paths = frozen_paths(tmp_path)
    monkeypatch.setattr(runtime_paths, "__file__", str(paths.resources / "src/runtime_paths.py"))
    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: True)
    old = paths.resources / "gemini_config.json"
    old.write_text('{"gemini_api_key":"TEST installed"}')
    assert paths.gemini_settings().read_bytes() == old.read_bytes()


def test_source_settings_use_resource_root_without_creating_file(tmp_path):
    paths = RuntimePaths(packaged=False, resources=tmp_path)
    assert paths.gemini_settings() == tmp_path / "gemini_config.json"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="Windows Credential Manager seam")
@pytest.mark.parametrize("packaged,env,file_key,credential,expected,credential_read", [
    (True, "TEST env", "TEST file", "TEST credential", "environment", False),
    # Both are read and the one saved last wins (owner, 1 November 2026: the key is pasted in Settings);
    # a stored credential without a save time, as here, never hides the settings file, so a rotated
    # gemini_config.json key is not shadowed by an old one (tests/test_ai_key_precedence.py: the times).
    (True, "", "TEST file", "TEST credential", "config_file", True),
    (True, "", "", "TEST credential", "windows_credential", True),
    (False, "", "TEST file", "TEST credential", "config_file", True),
    (False, "", "", "TEST credential", "windows_credential", True),
])
def test_gemini_precedence_and_paths_before_first_load(
    tmp_path, monkeypatch, packaged, env, file_key, credential, expected, credential_read
):
    from agent.app import create_app
    import win32cred

    paths = frozen_paths(tmp_path)
    paths.packaged = packaged
    (paths.resources / "gemini_config.json").write_text(json.dumps({"gemini_api_key": file_key}))
    monkeypatch.setenv("GEMINI_API_KEY", env)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.delenv("CRATOR_LICENSING", raising=False)
    calls = []

    def read_credential(*args):
        if packaged:
            assert (paths.user_data / "settings/gemini_config.json").is_file()
            assert os.environ["MPLCONFIGDIR"] == str(paths.user_data / "cache/matplotlib")
        calls.append(args)
        return {"CredentialBlob": credential.encode("utf-8")}

    monkeypatch.setattr(win32cred, "CredRead", read_credential)
    with TestClient(create_app(runtime_paths=paths)) as client:
        result = client.get("/gemini/settings").json()
    assert result["source"] == expected
    assert result["configPath"] == str(paths.gemini_settings())
    assert all(secret not in json.dumps(result) for secret in ("TEST file", "TEST credential", "TEST env"))
    assert bool(calls) is credential_read


def test_macos_user_data_and_keychain_remain_the_same(tmp_path, monkeypatch):
    from agent.app import create_app
    paths = frozen_paths(tmp_path)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("MPLCONFIGDIR", "TEST Mac cache")
    monkeypatch.setenv("CRATOR_LOG_DIR", str(tmp_path / "Mac logs"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setitem(sys.modules, "macos.platform", SimpleNamespace(read_keychain_secret=lambda: "TEST keychain"))
    with TestClient(create_app(runtime_paths=paths)) as client:
        result = client.get("/gemini/settings").json()
    assert result["source"] == "macos_keychain" and result["configPath"] is None
    assert os.environ["MPLCONFIGDIR"] == "TEST Mac cache"
    assert paths.log_dir == tmp_path / "Mac logs"
    assert not (paths.user_data / "settings/gemini_config.json").exists()


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_packaged_detection_and_resource_paths_without_sys_frozen(tmp_path, monkeypatch, platform):
    from src import runtime_paths

    monkeypatch.setattr(sys, "platform", platform)  # a packaged Mac app ignores the override too (F5)
    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "versions/TEST/CRATOR.exe"))
    internal = tmp_path / "versions/TEST/CRATOR_Files"
    internal.mkdir(parents=True)
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(tmp_path / "ignored"))
    assert runtime_paths.payload_root() == internal.parent
    assert runtime_paths.resource_root() == internal


def test_nuitka_detection_uses_helper_module_marker(monkeypatch):
    from src import runtime_paths

    monkeypatch.setitem(runtime_paths.__dict__, "__compiled__", object())
    assert runtime_paths.is_packaged()


def test_updater_no_longer_requires_settings_seed(tmp_path):
    from agent.updater import APP_VERSION, validate_manifest
    from tests.test_updater import create_valid_package

    create_valid_package(tmp_path)
    assert validate_manifest(tmp_path, APP_VERSION)["seededPaths"] == []
