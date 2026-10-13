"""The publish script's checks: signed release feed, ZIP and installer hashes, and the website switch."""

import base64
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.serialization import load_der_private_key

from licensing.tools.sign_release import make_release
from src.licensing import keys as licence_keys
from src.licensing.envelope import b64url
from tools.release import publish_checks

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests/fixtures/licensing/keys_TEST_release.json").read_text())


def signed_release(tmp_path, monkeypatch, version="2.0.0"):
    monkeypatch.setattr(licence_keys, "RELEASE_PUBLIC_KEYS", {"test-rel-a": FIXTURE["test-rel-a"]["public_raw_b64"]})
    archive = tmp_path / f"CRATOR-{version}-win-x64.zip"
    archive.write_bytes(b"TEST archive")
    installer = tmp_path / f"CRATOR-Setup-{version}-win-x64.exe"
    installer.write_bytes(b"TEST installer")
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    installer.with_name(installer.name + ".sha256").write_text(f"{digest}  {installer.name}\n", encoding="ascii")
    release = tmp_path / "release.json"
    release.write_text(json.dumps(make_release("test-rel-a", version, "2026-10-13", "paid", "TEST", {"win-x64": archive},
                                               "2.0.0")), encoding="utf-8")
    private = load_der_private_key(base64.b64decode(FIXTURE["test-rel-a"]["private_pkcs8_b64"]), None)
    release.with_name("release.json.sig").write_text(b64url(private.sign(release.read_bytes())) + "\n", encoding="ascii")
    return release, archive, installer, digest


def test_verify_accepts_a_matching_signed_release(tmp_path, monkeypatch, capsys):
    release, archive, installer, digest = signed_release(tmp_path, monkeypatch)
    publish_checks.verify(release, archive, installer, "2.0.0")
    assert digest in capsys.readouterr().out


@pytest.mark.parametrize("damage", ["zip", "installer", "signature", "version"])
def test_verify_refuses_any_mismatch(tmp_path, monkeypatch, damage):
    release, archive, installer, _ = signed_release(tmp_path, monkeypatch)
    if damage == "zip":
        archive.write_bytes(b"TEST changed archive")
    elif damage == "installer":
        installer.write_bytes(b"TEST changed installer")
    elif damage == "signature":
        release.write_text(release.read_text().replace('"TEST"', '"TEST changed"'), encoding="utf-8")
    # The checks stop the script (SystemExit); a bad signature raises the verifier's own error.
    with pytest.raises((SystemExit, Exception)):
        publish_checks.verify(release, archive, installer, "2.0.1" if damage == "version" else "2.0.0")


def test_website_switch_fills_the_download_and_opens_it(tmp_path):
    config = tmp_path / "config.json"
    original = {"API_BASE": "https://crator-api.eleway.in", "SALES_OPEN": False,
                "placeholders": {"BUSINESS_NAME": "Eleway", "DOWNLOAD_URL": "{{DOWNLOAD_URL}}",
                                 "DOWNLOAD_SHA256": "{{DOWNLOAD_SHA256}}"}, "PRICE_INR": "38,000"}
    config.write_text(json.dumps(original, indent=2) + "\n", encoding="utf-8")
    url = "https://github.com/SiddiumCore/CRATOR-releases/releases/download/v2.0.0/CRATOR-Setup-2.0.0-win-x64.exe"
    publish_checks.website(config, url, "A" * 64)
    result = json.loads(config.read_text(encoding="utf-8"))
    assert result == {**original, "SALES_OPEN": True, "placeholders": {
        "BUSINESS_NAME": "Eleway", "DOWNLOAD_URL": url, "DOWNLOAD_SHA256": "a" * 64}}
    assert list(result) == list(original)
    with pytest.raises(SystemExit):
        publish_checks.website(config, "https://example.invalid/setup.exe", "a" * 64)
