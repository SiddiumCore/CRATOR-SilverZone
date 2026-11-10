"""The developer's live Gemini settings must never be opened by the test suite."""

import sys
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


@pytest.fixture(autouse=True)
def no_real_agent_lock(monkeypatch):
    """No test takes the real one-agent lock of a port (``agent.run_server.claim_agent``, a Windows named
    mutex): a CRATOR started on this computer while the suite runs would wait for the test process. Tests
    that start ``run_server.main`` also replace it themselves; tests/test_browser_tabs.py checks the real
    lock on a port of its own through ``REAL_CLAIM_AGENT``."""
    module = sys.modules.get("agent.run_server")
    if module is not None:
        monkeypatch.setattr(module, "claim_agent", lambda port: True)
