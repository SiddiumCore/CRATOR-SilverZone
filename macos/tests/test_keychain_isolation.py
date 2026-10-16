"""The Mac test run must never reach the owner's real login Keychain."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="macOS Keychain isolation")


def test_gemini_keychain_uses_the_test_folder(tmp_path, monkeypatch):
    import macos.platform as mac_platform

    monkeypatch.setenv("CRATOR_TEST_KEYCHAIN_DIR", str(tmp_path))
    backend = mac_platform._get_keychain_backend()
    assert type(backend).__name__ == "_TestFileKeychain"
    assert mac_platform.read_keychain_secret() == ""
    mac_platform.save_keychain_secret("TEST-not-a-key")
    assert mac_platform.read_keychain_secret() == "TEST-not-a-key"
    mac_platform.delete_keychain_secret()
    assert mac_platform.read_keychain_secret() == ""


def test_packaged_app_ignores_the_test_folder(tmp_path, monkeypatch):
    import macos.platform as mac_platform
    import src.runtime_paths as runtime_paths

    monkeypatch.setenv("CRATOR_TEST_KEYCHAIN_DIR", str(tmp_path))
    monkeypatch.setattr(runtime_paths, "is_packaged", lambda: True)
    assert mac_platform._test_keychain_folder() is None


def test_licence_store_security_command_is_the_stand_in(tmp_path):
    found = Path(shutil.which("security") or "")
    assert found.parent.name == "fake_bin", "run the suite with macos/run_tests.sh"
    from src.licensing.store import protect_key, unprotect_key

    install = "00000000-0000-4000-8000-000000000000"
    stored = protect_key("TEST-KEY-1234", install)
    assert stored == {"method": "keychain"}
    assert unprotect_key(stored, install) == "TEST-KEY-1234"
    assert list(tmp_path.glob("keychain_TEST/*.item")), "the key must land in this test's own folder"
    result = subprocess.run(["security", "delete-generic-password", "-s", "CRATOR/Licence", "-a", install],
                            capture_output=True)
    assert result.returncode == 0
    assert unprotect_key(stored, install) is None
