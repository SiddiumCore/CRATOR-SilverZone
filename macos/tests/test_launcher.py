import os
import ssl
import sys
from pathlib import Path

from agent.config import AgentConfig
from agent.version import APP_VERSION
from macos import launcher


def test_bundle_self_test_accepts_a_populated_ca_store(monkeypatch):
    ca_file = Path(ssl.get_default_verify_paths().cafile or "")
    assert ca_file.is_file()
    monkeypatch.setenv("SSL_CERT_FILE", str(ca_file))

    launcher._run_bundle_self_test()


def test_packaged_resources_refresh_ui_but_preserve_user_state(tmp_path):
    bundle = tmp_path / "bundle"
    state = tmp_path / "state"
    (bundle / "ui").mkdir(parents=True)
    (bundle / "ui" / "index.html").write_text("new-ui", encoding="utf-8")
    (bundle / "templates" / "main").mkdir(parents=True)
    (bundle / "templates" / "main" / "template.json").write_text(
        "bundled-template", encoding="utf-8"
    )
    (bundle / "gemini_config.json").write_text("{}", encoding="utf-8")

    resources = state / "resources"
    (resources / "ui").mkdir(parents=True)
    (resources / "ui" / "index.html").write_text("old-ui", encoding="utf-8")
    (resources / ".ui-version").write_text("older-version\n", encoding="utf-8")
    (resources / "templates" / "main").mkdir(parents=True)
    (resources / "templates" / "main" / "template.json").write_text(
        "user-template", encoding="utf-8"
    )
    (resources / "gemini_config.json").write_text(
        "user-config", encoding="utf-8"
    )

    result = launcher._seed_packaged_resources(bundle, state)

    assert result == resources
    assert (resources / "ui" / "index.html").read_text(encoding="utf-8") == "new-ui"
    assert (resources / ".ui-version").read_text(encoding="utf-8").strip() == APP_VERSION
    assert (resources / ".ui-sha256").read_text(encoding="utf-8").strip() == launcher._directory_digest(bundle / "ui")
    assert (
        resources / "templates" / "main" / "template.json"
    ).read_text(encoding="utf-8") == "user-template"
    assert (resources / "gemini_config.json").read_text(encoding="utf-8") == "user-config"


def test_packaged_resources_refresh_changed_ui_at_same_version(tmp_path):
    bundle = tmp_path / "bundle"
    state = tmp_path / "state"
    (bundle / "ui").mkdir(parents=True)
    (bundle / "ui" / "index.html").write_text("latest-ui", encoding="utf-8")

    resources = state / "resources"
    (resources / "ui").mkdir(parents=True)
    (resources / "ui" / "index.html").write_text("stale-ui", encoding="utf-8")
    (resources / ".ui-version").write_text(APP_VERSION + "\n", encoding="utf-8")

    launcher._seed_packaged_resources(bundle, state)

    assert (resources / "ui" / "index.html").read_text(encoding="utf-8") == "latest-ui"
    assert (resources / ".ui-sha256").read_text(encoding="utf-8").strip() == launcher._directory_digest(bundle / "ui")


def test_packaged_template_updates_refresh_only_untouched_vendor_files(tmp_path):
    bundle = tmp_path / "bundle"
    state = tmp_path / "state"
    (bundle / "ui").mkdir(parents=True)
    (bundle / "ui" / "index.html").write_text("ui", encoding="utf-8")
    bundled_template = bundle / "templates" / "main" / "template.json"
    bundled_template.parent.mkdir(parents=True)
    bundled_template.write_text("vendor-v1", encoding="utf-8")

    resources = launcher._seed_packaged_resources(bundle, state)
    installed_template = resources / "templates" / "main" / "template.json"
    assert installed_template.read_text(encoding="utf-8") == "vendor-v1"

    bundled_template.write_text("vendor-v2", encoding="utf-8")
    launcher._seed_packaged_resources(bundle, state)
    assert installed_template.read_text(encoding="utf-8") == "vendor-v2"

    installed_template.write_text("user-edited", encoding="utf-8")
    bundled_template.write_text("vendor-v3", encoding="utf-8")
    launcher._seed_packaged_resources(bundle, state)
    assert installed_template.read_text(encoding="utf-8") == "user-edited"


def test_frozen_launcher_uses_writable_application_support(monkeypatch, tmp_path):
    bundle = tmp_path / "bundle"
    (bundle / "ui").mkdir(parents=True)
    (bundle / "ui" / "index.html").write_text("ui", encoding="utf-8")
    (bundle / "templates").mkdir()
    (bundle / "gemini_config.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(launcher, "_application_support_dir", lambda: tmp_path / "support")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "original")
    environment_names = (
        "CRATOR_PLATFORM",
        "CRATOR_DISABLE_UPDATER",
        "CRATOR_LOG_DIR",
        "CRATOR_BUNDLE_ROOT",
        "CRATOR_RESOURCE_ROOT",
        "CRATOR_RUNNER_MODE",
        "MPLCONFIGDIR",
    )
    original_environment = {
        name: os.environ.get(name) for name in environment_names
    }
    for name in environment_names:
        monkeypatch.delenv(name, raising=False)

    try:
        launcher._configure_macos_environment()

        support = tmp_path / "support"
        assert AgentConfig.base_work_dir == (support / "agent_work").resolve()
        assert Path(os.environ["CRATOR_RESOURCE_ROOT"]) == (
            support / "resources"
        ).resolve()
        assert os.environ["CRATOR_RUNNER_MODE"] == "same-executable"
        assert Path(os.environ["CRATOR_LOG_DIR"]) == (
            tmp_path / "Library" / "Logs" / "CRATOR"
        )
        expected_matplotlib_cache = (
            tmp_path / "Library" / "Caches" / "org.crator.omr" / "matplotlib"
        )
        assert Path(os.environ["MPLCONFIGDIR"]) == expected_matplotlib_cache
        assert expected_matplotlib_cache.is_dir()
        assert (support / "resources" / "ui" / "index.html").is_file()
    finally:
        for name, original_value in original_environment.items():
            if original_value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = original_value


def test_macos_environment_replaces_pyinstaller_temporary_matplotlib_cache(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(launcher, "_application_support_dir", lambda: tmp_path / "support")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "original")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "pyinstaller-temporary-cache"))
    environment_names = (
        "CRATOR_PLATFORM",
        "CRATOR_DISABLE_UPDATER",
        "CRATOR_LOG_DIR",
        "CRATOR_BUNDLE_ROOT",
        "CRATOR_RESOURCE_ROOT",
        "CRATOR_RUNNER_MODE",
    )
    original_environment = {
        name: os.environ.get(name) for name in environment_names
    }

    try:
        launcher._configure_macos_environment()

        expected = (
            tmp_path / "Library" / "Caches" / "org.crator.omr" / "matplotlib"
        )
        assert Path(os.environ["MPLCONFIGDIR"]) == expected
        assert expected.is_dir()
    finally:
        for name, original_value in original_environment.items():
            if original_value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = original_value


def test_matplotlib_cache_failure_keeps_existing_fallback(monkeypatch, tmp_path):
    fallback = tmp_path / "pyinstaller-temporary-cache"
    monkeypatch.setenv("MPLCONFIGDIR", str(fallback))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    original_mkdir = Path.mkdir

    def reject_cache_directory(path, *args, **kwargs):
        if path.name == "matplotlib":
            raise PermissionError("cache directory is unavailable")
        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", reject_cache_directory)

    launcher._configure_matplotlib_cache()

    assert Path(os.environ["MPLCONFIGDIR"]) == fallback
