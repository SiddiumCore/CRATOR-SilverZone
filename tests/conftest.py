"""The developer's live Gemini settings must never be opened by the test suite."""

from pathlib import Path

import pytest

# On a Mac, a plain `pytest` isolates the Keychain, Finder, the folder chooser and the browser like
# macos/run_tests.sh does (FINDINGS F10); on Windows the guard does nothing.
pytest_plugins = ["macos.tests.mac_guard"]


@pytest.fixture(autouse=True)
def isolate_app_data(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "user-data_TEST"))
    monkeypatch.delenv("CRATOR_LOCAL_DATA", raising=False)


@pytest.fixture(autouse=True)
def protect_live_gemini_settings(monkeypatch):
    live = Path(__file__).resolve().parents[1] / "gemini_config.json"
    original = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.absolute() == live:
            raise OSError("Live Gemini settings are unavailable to tests")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
