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


# Shared tests of Windows-only behaviour. On a Mac the shared code takes its deliberate macOS branch
# (or never runs the Windows code at all), so these assert a Windows convention. Each is skipped only
# on macOS, and the Mac behaviour has its own test (named in the reason) where it exists on a Mac.
WINDOWS_ONLY = {
    "tests/test_nuitka_build.py::test_compile_resource_and_dependency_contract":
        "Windows Nuitka command (MSVC, R: drive); Mac: macos/tests/test_release_build_mac.py",
    "tests/test_update_attacks.py::test_registry_reader_visits_each_hive_and_view_without_real_registry":
        "Windows registry policy; a Mac has no registry",
    "tests/test_update_attacks.py::test_entitlement_direct_install_endpoint_has_no_uncovered_zip":
        "patches the Windows UpdateManager; Mac: test_mac_updater_counterparts.py",
    "tests/test_update_attacks.py::test_lab_mode_start_status_manual_and_install_have_empty_log":
        "registry/Windows UpdateManager; Mac: test_mac_it_managed_setting_blocks_every_update_request",
    "tests/test_update_hardening.py::test_cleanup_skips_links_in_roots_and_inside_work":
        "Windows versioned-update cleanup (never started on macOS, agent/run_server.py)",
    "tests/test_update_hardening.py::test_agent_start_schedules_cleanup_once_without_waiting":
        "Windows versioned-update cleanup (never started on macOS, agent/run_server.py)",
    "tests/test_update_hardening.py::test_gate_storage_checks_and_environment_are_exercised_with_fakes":
        "Windows release-gate environment (SystemRoot)",
    "tests/test_runtime_paths.py::test_frozen_logging_and_cache_are_selected_before_handler":
        "Windows Local AppData cache; Mac: macos/tests/test_launcher.py (Library/Caches)",
    "tests/test_runtime_paths.py::test_gemini_settings_copy_once_keeps_old_file":
        "Windows settings-file migration; a Mac keeps the key in the Keychain",
    "tests/test_runtime_paths.py::test_blank_default_generated_without_old_config":
        "Windows settings-file migration; a Mac keeps the key in the Keychain",
    "tests/test_runtime_paths.py::test_packaged_detection_and_resource_paths_without_sys_frozen":
        "Windows ignores CRATOR_RESOURCE_ROOT when packaged; macOS honours it (src/runtime_paths.py)",
    "tests/test_local_data_paths.py::test_all_moved_and_retained_data_paths_with_split_folders":
        "Windows Local\\logs; a Mac logs to ~/Library/Logs/CRATOR (src/runtime_paths.py)",
}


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
