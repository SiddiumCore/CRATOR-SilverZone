"""The developer's live Gemini settings must never be opened by the test suite."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def protect_live_gemini_settings(monkeypatch):
    live = Path(__file__).resolve().parents[1] / "gemini_config.json"
    original = Path.open

    def guarded_open(path, *args, **kwargs):
        if path.absolute() == live:
            raise OSError("Live Gemini settings are unavailable to tests")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
