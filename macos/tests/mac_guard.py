"""pytest plugin: keep every test away from the owner's real Keychain, Finder and browser.

Loaded by ``macos/run_tests.sh`` (``-p macos.tests.mac_guard``). On a Mac the shared
suite would otherwise (a) ask the login Keychain for the Gemini key each time it builds the
agent, which shows a macOS access prompt per test, and (b) store test licence keys with
``/usr/bin/security``. This plugin points both at a temporary folder for the whole session,
including any child process the tests start, and stops the run if that isolation is not active.

Some shared tests replace only Windows' ``os.startfile``; on a Mac the same code calls Finder
(``macos.platform.open_path``) and the folder chooser (``pick_folder``), and the agent may open a
browser. Those are replaced for the whole session too: nothing appears on the owner's screen.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

FAKE_BIN = Path(__file__).resolve().parent / "fake_bin"
_session_folder: Path | None = None


def pytest_configure(config):
    global _session_folder
    if sys.platform != "darwin":
        return
    _session_folder = Path(tempfile.mkdtemp(prefix="crator-test-keychain-"))
    os.environ["CRATOR_TEST_KEYCHAIN_DIR"] = str(_session_folder)
    os.environ["PATH"] = str(FAKE_BIN) + os.pathsep + os.environ.get("PATH", "")
    found = shutil.which("security")
    if found is None or Path(found).resolve() != (FAKE_BIN / "security").resolve():
        pytest.exit("Keychain isolation failed: the test stand-in for `security` is not first on PATH", 2)
    # Keychain lookups that a test makes before macos.platform is imported must also stay isolated.
    os.environ.pop("GEMINI_API_KEY", None)
    os.environ.pop("GOOGLE_API_KEY", None)


# Shared tests of Windows-only behaviour that the shared files do not mark themselves, as
# "tests/<file>.py::<test>": reason. Each is skipped only on macOS. Empty since CHG-20261017-01: the
# shared tests carry their own skipif(sys.platform == "darwin") with the reasons that were here, and the
# packaged-paths test holds on a Mac since F5.
WINDOWS_ONLY: dict[str, str] = {}


def pytest_collection_modifyitems(config, items):
    if sys.platform != "darwin":
        return
    for item in items:
        node = item.nodeid.split("[", 1)[0]
        reason = WINDOWS_ONLY.get(node)
        if reason:
            item.add_marker(pytest.mark.skip(reason=f"Windows-only on a Mac: {reason}"))


def pytest_unconfigure(config):
    if _session_folder is not None:
        shutil.rmtree(_session_folder, ignore_errors=True)


OPENED: list = []


@pytest.fixture(autouse=True)
def _fresh_test_keychain(tmp_path, monkeypatch):
    """Each test starts with an empty Keychain of its own, as on a clean Mac."""
    if sys.platform == "darwin":
        monkeypatch.setenv("CRATOR_TEST_KEYCHAIN_DIR", str(tmp_path / "keychain_TEST"))
    yield


@pytest.fixture(autouse=True)
def _no_windows_on_screen(monkeypatch, request):
    """Finder, the folder chooser and the browser are recorded, never shown (tests may still patch them).

    macos/tests/test_platform.py tests those two functions themselves with ``subprocess`` replaced,
    so it keeps the real functions.
    """
    if sys.platform != "darwin" or request.module.__name__.endswith("macos.tests.test_platform"):
        yield
        return
    import webbrowser

    import macos.platform as mac_platform

    def fake_open(path):
        # Shared tests record what Evaluate/Results open by replacing Windows' os.startfile. The same
        # shared code calls Finder on a Mac, so hand the call to their replacement when there is one.
        startfile = getattr(os, "startfile", None)
        if startfile is not None:
            startfile(str(path))
        else:
            OPENED.append(str(path))

    def fake_pick(title):
        raise RuntimeError("The macOS folder chooser is not available in tests")

    monkeypatch.setattr(mac_platform, "open_path", fake_open)
    monkeypatch.setattr(mac_platform, "pick_folder", fake_pick)
    monkeypatch.setattr(webbrowser, "open", lambda *args, **kwargs: True)
    monkeypatch.setenv("CRATOR_NO_BROWSER", "1")
    yield
