"""Windows AI key: the key saved from Settings (Credential Manager) and gemini_config.json, the newer wins
(owner, 1 November 2026: the key is pasted in Settings instead of written to the file). Stand-ins only:
the real key file is never opened and no credential is read or written."""

from __future__ import annotations

import datetime
import os
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.skipif(sys.platform == "darwin", reason="Windows key storage")

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
FILE_TIME = 1_800_000_000.0  # the key file's modification time in these tests


@pytest.fixture()
def keys(monkeypatch, tmp_path):
    """``keys["file"]`` / ``keys["stored"]``: the key file's and Credential Manager's key ("" = none);
    ``keys["stored_at"]``: when the stored key was saved."""
    state = {"file": "", "stored": "", "stored_at": FILE_TIME}
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    real_read_text, real_stat = pathlib.Path.read_text, pathlib.Path.stat

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            if not state["file"]:
                raise FileNotFoundError(str(self))
            return '{"gemini_api_key": "%s"}' % state["file"]
        return real_read_text(self, *args, **kwargs)

    def stat(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            return os.stat_result((0o100644, 0, 0, 1, 0, 0, 40, FILE_TIME, FILE_TIME, FILE_TIME))
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    monkeypatch.setattr(pathlib.Path, "stat", stat)
    win32cred = pytest.importorskip("win32cred")

    def cred_read(*_args, **_kwargs):
        if not state["stored"]:
            raise OSError("no credential")
        written = datetime.datetime.fromtimestamp(state["stored_at"], datetime.timezone.utc)
        return {"CredentialBlob": state["stored"].encode("utf-8"), "LastWritten": written}

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test must not write or delete a real credential")

    monkeypatch.setattr(win32cred, "CredRead", cred_read)
    monkeypatch.setattr(win32cred, "CredWrite", refuse)
    monkeypatch.setattr(win32cred, "CredDelete", refuse)
    return state


@pytest.fixture()
def client(keys):
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _source(client):
    response = client.get("/gemini/settings")
    assert response.status_code == 200, response.text
    body = response.json()
    assert "apiKey" not in body and all("test-key" not in str(value) for value in body.values())
    return body["configured"], body["source"]


def test_no_key_anywhere(client):
    assert _source(client) == (False, "none")


def test_only_the_file(client, keys):
    keys["file"] = "file-test-key-0000000000"
    assert _source(client) == (True, "config_file")


def test_only_the_stored_key(client, keys):
    keys["stored"] = "stored-test-key-00000000"
    assert _source(client) == (True, "windows_credential")


def test_a_key_pasted_in_settings_after_the_file_was_written_wins(client, keys):
    keys.update(file="file-test-key-0000000000", stored="stored-test-key-00000000", stored_at=FILE_TIME + 60)
    assert _source(client) == (True, "windows_credential")


def test_a_file_written_after_the_stored_key_wins(client, keys):
    keys.update(file="file-test-key-0000000000", stored="stored-test-key-00000000", stored_at=FILE_TIME - 86_400)
    assert _source(client) == (True, "config_file")


def test_a_stored_key_without_a_save_time_does_not_hide_the_file(client, keys, monkeypatch):
    import win32cred

    keys["file"] = "file-test-key-0000000000"
    monkeypatch.setattr(win32cred, "CredRead", lambda *_a, **_k: {"CredentialBlob": "stored-test-key-00000000".encode("utf-8")})
    assert _source(client) == (True, "config_file")


def test_the_environment_always_comes_first(client, keys, monkeypatch):
    keys.update(file="file-test-key-0000000000", stored="stored-test-key-00000000", stored_at=FILE_TIME + 60)
    monkeypatch.setenv("GEMINI_API_KEY", "env-test-key-00000000000")
    assert _source(client) == (True, "environment")
