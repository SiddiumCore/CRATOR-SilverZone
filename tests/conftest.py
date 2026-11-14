"""The developer's live Gemini settings must never be opened by the test suite, nor the user's real CRATOR folders
written (%APPDATA%\\CRATOR, %LOCALAPPDATA%\\CRATOR; on a Mac and Linux, the folders ``library`` names)."""

import os
import sys
from pathlib import Path

import pytest

# On a Mac, a plain `pytest` isolates the Keychain, Finder, the folder chooser and the browser like
# macos/run_tests.sh does (FINDINGS F10); on Windows the guard does nothing.
pytest_plugins = ["macos.tests.mac_guard"]


# ---------------------------------------------------------------- the user's real CRATOR folders: never written
#
# Three layers (WP-B, 14 November 2026: a test's monkeypatch.undo() removed its data-folder override and the code under
# test wrote into %LOCALAPPDATA%\CRATOR):
# 1. every test runs with CRATOR_USER_DATA and CRATOR_LOCAL_DATA in its own tmp_path (``isolate_app_data``);
# 2. CRATOR_TEST_SANDBOX=1 and a CRATOR_USER_DATA of the session, set outside monkeypatch (so no undo removes them)
#    and inherited by every process a test starts: code outside a test's fixtures, or after an undo, reaches that
#    folder; and should an override be removed all the same, ``library.user_data_dir`` / ``local_data_dir`` refuse to
#    fall back to the real folders;
# 3. the real folders' files (names, sizes, times) are compared before and after the session: any difference fails it.


def _real_folders():
    """The user's real CRATOR folders, as ``src.generic.library`` would name them without an override."""
    if os.name == "nt":
        home = Path.home()
        return [Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "CRATOR",
                Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "CRATOR"]
    if sys.platform == "darwin":
        return [Path.home() / "Library" / "Application Support" / "CRATOR"]
    return [Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "CRATOR"]


def _snapshot():
    found = {}
    for root in _real_folders():
        for current, _folders, names in os.walk(root):
            for name in names:
                path = os.path.join(current, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                found[path] = (stat.st_size, stat.st_mtime_ns)
    return found


def _live_crator_running() -> bool:
    """Whether an installed CRATOR (not a test) runs now: its own writes to its folders are not the suite's."""
    try:
        import psutil
    except ImportError:
        return False
    for process in psutil.process_iter(["name"]):
        if str(process.info.get("name") or "").lower() in ("crator.exe", "cratorrunner.exe", "crator", "cratorrunner"):
            return True
    return False


def pytest_configure(config):
    import tempfile

    os.environ["CRATOR_TEST_SANDBOX"] = "1"
    # A folder of the session for code that runs outside a test's own fixtures (a module- or session-scoped fixture):
    # it reaches the sandbox, never the real folders. Each test then has its own (``isolate_app_data``).
    config._crator_session_data = tempfile.mkdtemp(prefix="crator-test-session-")
    os.environ["CRATOR_USER_DATA"] = config._crator_session_data
    os.environ.pop("CRATOR_LOCAL_DATA", None)
    config._crator_real_before = _snapshot()
    config._crator_live_before = _live_crator_running()


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if getattr(config, "_crator_session_data", None):
        import shutil

        shutil.rmtree(config._crator_session_data, ignore_errors=True)
    before = getattr(config, "_crator_real_before", None)
    if before is None:
        return
    after = _snapshot()
    changed = sorted(path for path in set(before) | set(after) if before.get(path) != after.get(path))
    if not changed:
        return
    live = config._crator_live_before or _live_crator_running()
    lines = [f"The test suite changed the user's real CRATOR folders ({len(changed)} file(s)):"]
    lines += [f"  {path}" for path in changed[:20]]
    if live:
        lines.append("  (an installed CRATOR ran during the suite: these may be its own; run the suite again with it closed)")
    print("\n" + "\n".join(lines), file=sys.stderr)
    session.exitstatus = 1


@pytest.fixture(autouse=True)
def isolate_app_data(tmp_path, monkeypatch):
    data = tmp_path / "user-data_TEST"
    monkeypatch.setenv("CRATOR_USER_DATA", str(data))
    # CRATOR_LOCAL_DATA unset: the PC data then follows CRATOR_USER_DATA (``library.local_data_dir``), here and in every
    # test that sets its own CRATOR_USER_DATA (in its tmp_path); setting it here moved the PC data of those tests away.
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
