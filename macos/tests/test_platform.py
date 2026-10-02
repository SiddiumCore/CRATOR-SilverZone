from pathlib import Path
from types import SimpleNamespace

import pytest

from macos import platform as mac_platform


def _completed(returncode=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)


def test_pick_folder_uses_osascript_and_handles_cancel(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return _completed(stdout="/tmp/OMR Sheets/\n")

    monkeypatch.setattr(mac_platform.subprocess, "run", fake_run)

    assert mac_platform.pick_folder("Select OMR input") == "/tmp/OMR Sheets/"
    command, options = calls[0]
    assert command[:2] == ["/usr/bin/osascript", "-e"]
    assert "shell" not in options
    assert options["env"]["CRATOR_PICKER_TITLE"] == "Select OMR input"

    monkeypatch.setattr(
        mac_platform.subprocess,
        "run",
        lambda *_args, **_kwargs: _completed(stdout="\n"),
    )
    assert mac_platform.pick_folder("Select") == ""


def test_pick_folder_reports_osascript_failure(monkeypatch):
    monkeypatch.setattr(
        mac_platform.subprocess,
        "run",
        lambda *_args, **_kwargs: _completed(returncode=1, stderr="chooser failed"),
    )
    with pytest.raises(RuntimeError, match="chooser failed"):
        mac_platform.pick_folder("Select")


def test_open_path_uses_native_open_without_a_shell(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        mac_platform.subprocess,
        "run",
        lambda command, **kwargs: calls.append((command, kwargs)) or _completed(),
    )

    mac_platform.open_path(tmp_path / "Output Folder")

    command, options = calls[0]
    assert command == ["/usr/bin/open", str(tmp_path / "Output Folder")]
    assert "shell" not in options


def test_keychain_read_write_delete_use_native_backend_without_subprocess(monkeypatch):
    class FakeBackend:
        def __init__(self):
            self.value = "test-secret"
            self.calls = []

        def read(self, service, account):
            self.calls.append(("read", service, account))
            return self.value

        def save(self, secret, service, account):
            self.calls.append(("save", secret, service, account))
            self.value = secret

        def delete(self, service, account):
            self.calls.append(("delete", service, account))
            self.value = ""

    backend = FakeBackend()
    monkeypatch.setattr(mac_platform.sys, "platform", "darwin")
    monkeypatch.setattr(mac_platform, "_get_keychain_backend", lambda: backend)
    monkeypatch.setattr(
        mac_platform.subprocess,
        "run",
        lambda *_args, **_kwargs: pytest.fail("Keychain operations must not spawn"),
    )

    assert mac_platform.read_keychain_secret() == "test-secret"
    mac_platform.save_keychain_secret("replacement-secret")
    assert mac_platform.read_keychain_secret() == "replacement-secret"
    mac_platform.delete_keychain_secret()
    assert mac_platform.read_keychain_secret() == ""

    assert backend.calls == [
        ("read", mac_platform.KEYCHAIN_SERVICE, mac_platform.KEYCHAIN_ACCOUNT),
        (
            "save",
            "replacement-secret",
            mac_platform.KEYCHAIN_SERVICE,
            mac_platform.KEYCHAIN_ACCOUNT,
        ),
        ("read", mac_platform.KEYCHAIN_SERVICE, mac_platform.KEYCHAIN_ACCOUNT),
        ("delete", mac_platform.KEYCHAIN_SERVICE, mac_platform.KEYCHAIN_ACCOUNT),
        ("read", mac_platform.KEYCHAIN_SERVICE, mac_platform.KEYCHAIN_ACCOUNT),
    ]


def test_login_keychain_path_ignores_process_home(monkeypatch, tmp_path):
    real_home = tmp_path / "real-account-home"
    keychain = real_home / "Library" / "Keychains" / "login.keychain-db"
    keychain.parent.mkdir(parents=True)
    keychain.touch()
    monkeypatch.setenv("HOME", str(tmp_path / "isolated-app-home"))
    monkeypatch.setattr(
        mac_platform.pwd,
        "getpwuid",
        lambda _uid: SimpleNamespace(pw_dir=str(real_home)),
    )

    assert mac_platform._login_keychain_path() == keychain


def test_keychain_save_rejects_multiline_secrets(monkeypatch):
    monkeypatch.setattr(
        mac_platform,
        "_get_keychain_backend",
        lambda: pytest.fail("Keychain backend must not run"),
    )

    with pytest.raises(ValueError, match="single line"):
        mac_platform.save_keychain_secret("first\nsecond")


def test_keychain_native_failures_are_actionable(monkeypatch):
    class FailingBackend:
        def read(self, _service, _account):
            raise RuntimeError("login keychain is locked")

        def save(self, _secret, _service, _account):
            raise RuntimeError("login keychain is locked")

        def delete(self, _service, _account):
            raise RuntimeError("login keychain is locked")

    monkeypatch.setattr(mac_platform.sys, "platform", "darwin")
    monkeypatch.setattr(
        mac_platform, "_get_keychain_backend", lambda: FailingBackend()
    )

    with pytest.raises(RuntimeError, match="locked"):
        mac_platform.read_keychain_secret()
    with pytest.raises(RuntimeError, match="locked"):
        mac_platform.save_keychain_secret("replacement-secret")
    with pytest.raises(RuntimeError, match="locked"):
        mac_platform.delete_keychain_secret()


def test_keychain_non_macos_behavior_is_preserved(monkeypatch):
    monkeypatch.setattr(mac_platform.sys, "platform", "linux")

    assert mac_platform.read_keychain_secret() == ""
    with pytest.raises(RuntimeError, match="unavailable"):
        mac_platform.save_keychain_secret("replacement-secret")
    with pytest.raises(RuntimeError, match="unavailable"):
        mac_platform.delete_keychain_secret()
