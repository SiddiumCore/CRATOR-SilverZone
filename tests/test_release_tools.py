"""Exercise owner tools with encrypted TEST keys and noninteractive seams."""

import base64
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization

from licensing.tools import release_keys, sign_release
from release_helpers import KEYS, manifest
from src.licensing.releases import ReleaseVerificationError, verify_release, verify_signed_manifest


PASSWORD = "TEST-only-passphrase"


def encrypted_test_key(path, kid="test-rel-a"):
    key = serialization.load_der_private_key(base64.b64decode(KEYS[kid]["private_pkcs8_b64"]), None)
    path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(PASSWORD.encode()),
    ))
    return path


def test_generate_encrypted_current_backup_outside_repo(tmp_path):
    calls = []

    def password(prompt):
        calls.append(prompt)
        return PASSWORD

    folder = tmp_path / "keys_TEST_release"
    public = release_keys.generate_keys(folder, "test-rel-current", "test-rel-backup", get_passphrase=password)
    assert len(calls) == 2
    assert set(public) == {"test-rel-current", "test-rel-backup"}
    for kid, expected in public.items():
        raw = (folder / f"{kid}.pem").read_bytes()
        assert b"ENCRYPTED PRIVATE KEY" in raw
        with pytest.raises(TypeError):
            serialization.load_pem_private_key(raw, None)
        key = serialization.load_pem_private_key(raw, PASSWORD.encode())
        actual = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        assert base64.b64encode(actual).decode() == expected
    with pytest.raises(ValueError, match="overwrite"):
        release_keys.generate_keys(folder, "test-rel-current", "test-rel-backup", get_passphrase=password)


def test_keys_refuse_repo_path_before_prompt():
    with pytest.raises(ValueError, match="outside"):
        release_keys.generate_keys(
            release_keys.REPO / "tests/fixtures/licensing/TEST_private", "test-a", "test-b",
            get_passphrase=lambda _: pytest.fail("A refused path must not prompt"),
        )


def test_keys_refuse_another_repository_or_worktree(tmp_path):
    other = tmp_path / "other_TEST_repo"
    other.mkdir()
    (other / ".git").write_text("gitdir: TEST")
    with pytest.raises(ValueError, match="outside"):
        release_keys.generate_keys(
            other / "TEST_keys", "test-a", "test-b", get_passphrase=lambda _: pytest.fail("Must refuse first"),
        )


@pytest.mark.parametrize("answers", [["", ""], ["TEST-a", "TEST-b"]])
def test_key_passphrase_must_match(tmp_path, answers):
    values = iter(answers)
    with pytest.raises(ValueError, match="match"):
        release_keys.generate_keys(tmp_path / "TEST_keys", "test-a", "test-b", get_passphrase=lambda _: next(values))
    assert not (tmp_path / "TEST_keys").exists()


def test_sign_verify_tamper_and_test_key_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    path = tmp_path / "release.json"
    path.write_text(json.dumps(manifest()))
    key = encrypted_test_key(tmp_path / "private_TEST_release.pem")
    with pytest.raises(ValueError, match="allow-test-keys"):
        sign_release.sign_manifest(path, key, get_passphrase=lambda _: pytest.fail("TEST opt-in comes first"))
    sig = sign_release.sign_manifest(path, key, allow_test_keys=True, get_passphrase=lambda _: PASSWORD)
    assert verify_release(path.read_bytes(), sig.read_bytes())["version"] == "9.1.0"
    with pytest.raises(ReleaseVerificationError):
        verify_release(path.read_bytes() + b" ", sig.read_bytes())
    other = encrypted_test_key(tmp_path / "backup_TEST_release.pem", "test-rel-b")
    with pytest.raises(ReleaseVerificationError):
        sign_release.sign_manifest(path, other, allow_test_keys=True, get_passphrase=lambda _: PASSWORD)


def test_generic_integrity_signer_and_encrypted_key_required(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    path = tmp_path / "integrity.json"
    path.write_text(json.dumps({"v": 1, "kid": "test-rel-a", "files": []}))
    raw = path.read_bytes()
    key = encrypted_test_key(tmp_path / "private_TEST_release.pem")
    sign_release.main(["--manifest", str(path), "--key", str(key), "--allow-test-keys"], get_passphrase=lambda _: PASSWORD)
    assert path.read_bytes() == raw
    assert verify_signed_manifest(raw, path.with_suffix(".json.sig").read_bytes())["files"] == []
    with pytest.raises(ValueError):
        sign_release.sign_manifest(path, key, allow_test_keys=True, get_passphrase=lambda _: "TEST-wrong-password")
    with pytest.raises(ValueError, match="nonempty"):
        sign_release.sign_manifest(path, key, allow_test_keys=True, get_passphrase=lambda _: "")


def test_cli_builds_sizes_hashes_and_prints_exact_upload_steps(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    zip_path = tmp_path / "built_TEST.zip"
    zip_path.write_bytes(b"TEST binary ZIP")
    notes = tmp_path / "notes_TEST.txt"
    notes.write_text("TEST notes\nSecond line", encoding="utf-8")
    output = tmp_path / "release.json"
    key = encrypted_test_key(tmp_path / "private_TEST_release.pem")
    sign_release.main([
        "--key", str(key), "--kid", "test-rel-a", "--date", "2026-10-09", "--entitlement", "paid",
        "--notes", str(notes), "--win-x64", str(zip_path), "--output", str(output), "--allow-test-keys",
        "--min-version", "1.0.0",
    ], get_passphrase=lambda _: PASSWORD)
    data = verify_release(output.read_bytes(), output.with_suffix(".json.sig").read_bytes())
    assert data["version"] == sign_release.APP_VERSION
    assert data["minVersion"] == "1.0.0"
    assert data["assets"][0]["size"] == len(b"TEST binary ZIP")
    assert data["notes"] == notes.read_text()
    steps = capsys.readouterr().out
    assert "SiddiumCore/CRATOR-SilverZone" in steps
    assert f"CRATOR-{sign_release.APP_VERSION}-win-x64.zip" in steps
    assert "CRATOR.zip" in steps and "Never replace bytes" in steps


def test_cli_requires_an_explicit_minimum_version(tmp_path, monkeypatch):
    # Defaulting it to the new version would tell every older copy to download from the website.
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    zip_path = tmp_path / "built_TEST.zip"
    zip_path.write_bytes(b"TEST binary ZIP")
    notes = tmp_path / "notes_TEST.txt"
    notes.write_text("TEST notes", encoding="utf-8")
    key = encrypted_test_key(tmp_path / "private_TEST_release.pem")
    with pytest.raises(SystemExit):
        sign_release.main([
            "--key", str(key), "--kid", "test-rel-a", "--date", "2026-10-09", "--entitlement", "free",
            "--notes", str(notes), "--win-x64", str(zip_path), "--output", str(tmp_path / "release.json"),
            "--allow-test-keys",
        ], get_passphrase=lambda _: PASSWORD)
    assert not (tmp_path / "release.json").exists()
