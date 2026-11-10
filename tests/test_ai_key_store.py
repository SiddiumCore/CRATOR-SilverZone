"""Windows AI key pasted in Settings (owner, 10 November 2026: "objects of type bytes cannot be converted
into unicode", so the key was never saved). pywin32's CredWrite refuses bytes and stores text as UTF-16;
the key is saved as text and read back. Stand-ins only, except one round trip through the real Credential
Manager under a throwaway test name (never CRATOR's), removed at once."""

from __future__ import annotations

import datetime
import os
import pathlib
import sys
import uuid

import pytest
from fastapi.testclient import TestClient

from agent.app import decode_credential_blob

windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows Credential Manager")
ORIGIN = {"Origin": "http://127.0.0.1:5757"}
KEY = "AIzaTestKey-0123456789_abcdefghij"


@pytest.mark.parametrize("blob", [
    KEY.encode("utf-16-le"),  # what CredRead gives for a key CredWrite stored as text
    KEY.encode("utf-16-le") + b"\x00\x00",  # with a closing NUL
    KEY.encode("utf-8"),  # written by another tool as UTF-8
    KEY,  # pywin32-ctypes hands back text
    bytearray(KEY.encode("utf-16-le")),
])
def test_the_stored_key_reads_back_as_it_was_pasted(blob):
    assert decode_credential_blob(blob) == KEY


@pytest.mark.parametrize("blob", [None, b"", 12, b"\x00\x00"])
def test_no_key_reads_as_empty(blob):
    assert decode_credential_blob(blob) == ""


def test_utf16_bytes_are_never_read_as_utf8_with_nuls():
    # Before: utf-8 was tried first and succeeded, giving "A\x00I\x00z\x00a..." as the key.
    assert "\x00" not in decode_credential_blob("AIza".encode("utf-16-le"))


class FakeCredentials:
    """pywin32 312's CredWrite/CredRead: bytes refused with its own message, text kept as UTF-16."""

    def __init__(self):
        self.stored = {}
        self.written = []

    def CredWrite(self, credential, flags):
        blob = credential["CredentialBlob"]
        if isinstance(blob, (bytes, bytearray)):
            raise TypeError("Objects of type 'bytes' can not be converted to Unicode.")
        self.written.append(dict(credential))
        self.stored[credential["TargetName"]] = blob.encode("utf-16-le")

    def CredRead(self, target, kind, flags):
        if target not in self.stored:
            raise OSError("no credential")
        return {"CredentialBlob": self.stored[target],
                "LastWritten": datetime.datetime(2030, 1, 1, tzinfo=datetime.timezone.utc)}

    def CredDelete(self, target, kind, flags):
        self.stored.pop(target, None)


@pytest.fixture()
def fake(monkeypatch, tmp_path):
    if sys.platform == "darwin":
        pytest.skip("Windows key storage")
    win32cred = pytest.importorskip("win32cred")
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    real_read_text = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":  # never the developer's real key file
            raise FileNotFoundError(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    credentials = FakeCredentials()
    for name in ("CredWrite", "CredRead", "CredDelete"):
        monkeypatch.setattr(win32cred, name, getattr(credentials, name))
    return credentials


@pytest.fixture()
def client(fake):
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def test_a_key_pasted_in_settings_is_saved_and_used(client, fake):
    response = client.put("/gemini/settings", json={"apiKey": KEY}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert response.json()["source"] == "windows_credential"
    written = fake.written[-1]
    assert written["TargetName"] == "CRATOR/GeminiAPIKey" and written["CredentialBlob"] == KEY
    settings = client.get("/gemini/settings").json()
    assert settings["configured"] is True and settings["source"] == "windows_credential"
    assert KEY not in str(settings)


def test_a_key_windows_keeps_differently_is_not_reported_saved(client, fake, monkeypatch):
    import win32cred

    def mangled(target, kind, flags):
        return {"CredentialBlob": b"something else", "LastWritten": datetime.datetime(2030, 1, 1, tzinfo=datetime.timezone.utc)}

    monkeypatch.setattr(win32cred, "CredRead", mangled)
    response = client.put("/gemini/settings", json={"apiKey": KEY}, headers=ORIGIN)
    assert response.status_code == 500
    assert "did not keep the key" in response.json()["detail"]


@windows_only
def test_the_real_credential_manager_round_trip():
    """pywin32 itself: text in, UTF-16 out, read back as the same key. A throwaway test name, this
    logon session only, deleted at once; CRATOR's own entry is never touched."""
    win32cred = pytest.importorskip("win32cred")
    target = f"CRATOR-test-{uuid.uuid4().hex}"
    with pytest.raises(TypeError):
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": target, "UserName": "test",
                             "CredentialBlob": KEY.encode("utf-8"), "Persist": win32cred.CRED_PERSIST_SESSION}, 0)
    try:
        win32cred.CredWrite({"Type": win32cred.CRED_TYPE_GENERIC, "TargetName": target, "UserName": "test",
                             "CredentialBlob": KEY, "Persist": win32cred.CRED_PERSIST_SESSION}, 0)
        blob = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC, 0)["CredentialBlob"]
        assert decode_credential_blob(blob) == KEY
    finally:
        try:
            win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC, 0)
        except Exception:
            pass
