"""Offline release configuration gates; no compilation or environment mutation."""

from pathlib import Path
import json
import sys
import pytest

from tools.nuitka import release_build as build


def test_production_preflight_accepts_the_provisioned_keys_and_endpoints():
    build.production_preflight()  # the repository's real production keys and https addresses
    keys = build.constants(build.ROOT / "src/licensing/keys.py")
    assert keys["LICENCE_PUBLIC_KEYS"] and keys["RELEASE_PUBLIC_KEYS"]


def _staged_root(tmp_path, keys_source, config_source):
    folder = tmp_path / "src" / "licensing"
    folder.mkdir(parents=True)
    (folder / "keys.py").write_text(keys_source, encoding="utf-8")
    (folder / "config.py").write_text(config_source, encoding="utf-8")
    return tmp_path


REAL_KEY = "sjUyNzBbksWToCil46CqoDlDNBSA2d5e0ob574Q+15Y="
GOOD_CONFIG = 'API_BASE = "https://crator-api.eleway.in"\nSITE_BASE = "https://crator.eleway.in"\n'


@pytest.mark.parametrize("keys_source,config_source,message", [
    ("LICENCE_PUBLIC_KEYS: dict[str, str] = {}\nRELEASE_PUBLIC_KEYS: dict[str, str] = {}\n", GOOD_CONFIG,
     "real licence and release public keys"),
    (f'LICENCE_PUBLIC_KEYS = {{"test-2026a": "{REAL_KEY}"}}\nRELEASE_PUBLIC_KEYS = {{"rel-1": "{REAL_KEY}"}}\n', GOOD_CONFIG,
     "TEST or invalid public key"),
    (f'LICENCE_PUBLIC_KEYS = {{"lic-1": "{REAL_KEY}"}}\nRELEASE_PUBLIC_KEYS = {{"rel-1": "{REAL_KEY}"}}\n',
     'API_BASE = "http://127.0.0.1:18791"\nSITE_BASE = "https://crator.eleway.in"\n', "real HTTPS API_BASE and SITE_BASE"),
    (f'LICENCE_PUBLIC_KEYS = {{"lic-1": "{REAL_KEY}"}}\nRELEASE_PUBLIC_KEYS = {{"rel-1": "{REAL_KEY}"}}\n',
     'API_BASE = "https://api.example.invalid"\nSITE_BASE = "https://crator.eleway.in"\n', "placeholder service address"),
])
def test_production_refuses_unprovisioned_or_test_settings(tmp_path, monkeypatch, keys_source, config_source, message):
    monkeypatch.setattr(build, "ROOT", _staged_root(tmp_path, keys_source, config_source))
    with pytest.raises(ValueError, match=message):
        build.production_preflight()


@pytest.mark.skipif(sys.platform == "darwin", reason="Windows-only: Windows Nuitka command (MSVC, R: drive); Mac: macos/tests/test_release_build_mac.py")
def test_compile_resource_and_dependency_contract():
    args = build.nuitka_arguments(Path("R:/src"), Path("R:/assets"), Path("R:/out"), Path("R:/report.xml"),
                                  "2.0.0", "sha-TEST")
    assert "--jobs=12" in args
    assert "--msvc=latest" in args
    assert "--force-dll-dependency-cache-update" in args
    assert "--mode=standalone" in args
    assert "--windows-console-mode=force" in args
    assert "--assume-yes-for-downloads" not in args
    assert "--disable-plugin=upx" in args
    assert all(f"--include-module={name}" in args for name in ("win32job", "win32event", "win32process"))
    assert "--noinclude-dlls=*opencv_videoio_ffmpeg*.dll" in args
    assert "--noinclude-data-files=reportlab/fonts/*" in args
    assert any(item.startswith("--nofollow-import-to=pyzbar,") for item in args)
    assert "--include-data-dir=R:\\assets\\models=CRATOR_Files/src/generic/models" in args


def test_staged_constants_replace_annotations(tmp_path):
    path = tmp_path / "keys.py"
    path.write_text('KEYS: dict[str, str] = {} # staged only\n')
    build.replace_constants(path, {"KEYS": {"test-key": "public"}})
    assert build.constants(path)["KEYS"] == {"test-key": "public"}


def test_staged_constants_replace_multi_line_values_whole(tmp_path):
    # FINDINGS F12: only the first line was replaced, leaving the rest of a multi-line dict behind.
    path = tmp_path / "module.py"
    path.write_text('"""Doc."""\nA: dict[str, str] = {\n    "x": "1",\n    "y": "2",\n}\nB = 3\n\n\ndef f():\n    return A\n')
    build.replace_constants(path, {"A": {"z": "9"}, "B": 4})
    assert path.read_text() == '"""Doc."""\nA = {\'z\': \'9\'}\nB = 4\n\n\ndef f():\n    return A\n'
    with pytest.raises(ValueError, match="Expected one staged C constant"):
        build.replace_constants(path, {"C": 1})


def test_staged_test_keys_keep_the_real_keys_module_valid(tmp_path):
    path = tmp_path / "keys.py"
    path.write_bytes((build.ROOT / "src/licensing/keys.py").read_bytes())
    public = {}
    for kind, constant in (("licence", "LICENCE_PUBLIC_KEYS"), ("release", "RELEASE_PUBLIC_KEYS")):
        fixture = json.loads((build.ROOT / f"tests/fixtures/licensing/keys_TEST_{kind}.json").read_text())
        public[constant] = {kid: value["public_raw_b64"] for kid, value in fixture.items()}
    build.replace_constants(path, public)
    staged = build.constants(path)
    assert {name: staged[name] for name in public} == public
    production = build.constants(build.ROOT / "src/licensing/keys.py")
    text = path.read_text()
    assert "def release_public_keys" in text
    assert not any(value in text for name in public for value in production[name].values())


def test_nuitka_log_names_left_out_crator_modules():
    log = "\n".join([
        "Nuitka-Imports:WARNING: Cannot follow import to module 'src.licensing.keys' because of 'IndentationError'",
        "Nuitka-Imports:WARNING: Cannot follow import to module 'src.tools.train_icr' because of 'SyntaxError'",
        "Nuitka-Imports:WARNING: Cannot follow import to module 'yaml' because of 'ImportError'",
        "Nuitka: Completed.",
    ])
    assert build.dropped_modules(log) == [("src.licensing.keys", "IndentationError")]
    assert build.dropped_modules("Nuitka: Completed.") == []


def test_staged_notices_are_part_of_signed_inventory(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    licence = repo / "legal/third_party/widget-1.0/LICENSE"
    licence.parent.mkdir(parents=True)
    licence.write_bytes(b"Exact upstream terms\r\n")
    (repo / "legal/third_party/index.json").write_text(json.dumps({"components": [
        {"id": "widget-1.0", "name": "widget", "version": "1.0", "homepage": "", "files": ["LICENSE"]},
    ]}))
    for folder in ["web/dist", "templates", "src/generic/models", "web/public", "licensing/schema"]:
        (repo / folder).mkdir(parents=True, exist_ok=True)
    (repo / "web/public/icon.ico").write_bytes(b"TEST icon")
    (repo / "licensing/schema/telemetry.v1.json").write_text("{}")
    monkeypatch.setattr(build, "ROOT", repo)
    monkeypatch.setattr(build.subprocess, "check_output", lambda *args, **kwargs: b"")
    source = tmp_path / "source"
    source.mkdir()
    assets = tmp_path / "payload/CRATOR_Files"
    build.stage(source, assets)
    assert (assets / "legal/third_party/widget-1.0/LICENSE").read_bytes() == licence.read_bytes()
    assert "Exact upstream terms" in (assets / "legal/THIRD_PARTY_NOTICES.txt").read_text()
    inventory = json.loads(build.build_integrity(assets.parent, "2.0.1", "TEST-notices", "test-rel-a").read_text())
    paths = {item["path"] for item in inventory["files"]}
    assert "CRATOR_Files/legal/third_party/index.json" in paths
    assert "CRATOR_Files/legal/third_party/widget-1.0/LICENSE" in paths
    assert "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt" in paths


def test_frozen_test_feed_ignores_environment(monkeypatch):
    from agent import updater

    monkeypatch.setattr(updater, "is_packaged", lambda: True)
    monkeypatch.setattr(updater, "CHANNEL", "test")
    monkeypatch.setattr(updater, "TEST_RELEASES_BASE", build.TEST_FEED)
    monkeypatch.setenv("CRATOR_RELEASES_BASE", "http://127.0.0.1:9999/evil")
    assert updater.releases_base() == build.TEST_FEED
    assert updater._checked_https_url(build.TEST_FEED + "/release.json").startswith(build.TEST_FEED)
    with pytest.raises(updater.UpdateVerificationError):
        updater._checked_https_url("http://127.0.0.1:9999/evil")


def test_production_feed_does_not_accept_test_base(monkeypatch):
    from agent import updater

    monkeypatch.setattr(updater, "is_packaged", lambda: True)
    monkeypatch.setattr(updater, "CHANNEL", "stable")
    monkeypatch.setattr(updater, "TEST_RELEASES_BASE", build.TEST_FEED)
    monkeypatch.setenv("CRATOR_RELEASES_BASE", build.TEST_FEED)
    assert updater.releases_base().startswith("https://github.com/")
    with pytest.raises(updater.UpdateVerificationError):
        updater._checked_https_url(build.TEST_FEED + "/release.json")


def test_readonly_install_has_an_actionable_update_message(tmp_path, monkeypatch):
    from agent import updater
    from versioned_helpers import create_install

    install = create_install(tmp_path / "installed")
    manager = updater.UpdateManager(lambda: False, packaged=True, status_path=tmp_path / "status.json", layout_probe=lambda: True)
    monkeypatch.setattr(manager, "_release_for_install", lambda: object())
    def denied(root):
        raise PermissionError("TEST current-user ACL denies writes")
    monkeypatch.setattr(updater, "InstallationLock", denied)
    with pytest.raises(updater.UpdateError, match="Ask your IT team"):
        manager.prepare_and_launch(install, "127.0.0.1", 18796)
    assert manager.status()["state"] == "installer_required"


def test_rollback_process_has_valid_input_and_no_console(tmp_path, monkeypatch):
    import subprocess
    from agent import versioned_update

    calls = []
    sentinel = object()
    def launch(command, **options):
        calls.append((command, options))
        return sentinel
    monkeypatch.setattr(versioned_update.subprocess, "Popen", launch)
    monkeypatch.setattr(versioned_update.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    assert versioned_update.start_payload(tmp_path, ["--port", "18798"]) is sentinel
    command, options = calls[0]
    assert command == [str(tmp_path / "CRATOR.exe"), "--port", "18798"]
    assert options["stdin"] == subprocess.DEVNULL
    assert options["creationflags"] == 0x08000000


def test_layout_probe_normalizes_nuitka_short_executable_path(tmp_path, monkeypatch):
    from agent import updater
    from versioned_helpers import create_install

    install = create_install(tmp_path / "installed")
    pointer = updater.read_pointer(install)
    actual = install / pointer["active"] / "CRATOR.exe"
    alias = tmp_path / "INSTAL~1" / "VERSIO~1" / "200~1" / "CRATOR.exe"
    real_resolve = Path.resolve
    def resolve(path, *args, **kwargs):
        return actual if path == alias else real_resolve(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    monkeypatch.setattr(updater.sys, "executable", str(alias))
    assert updater.windows_layout_available()


def test_build_refuses_missing_or_unpinned_helper_cache(tmp_path):
    with pytest.raises(ValueError, match="downloads are disabled"):
        build.check_dependency_cache(tmp_path)
    folder = tmp_path / "cache/downloads/depends/x86_64"
    folder.mkdir(parents=True)
    (folder / "depends22_x64.zip").write_bytes(b"TEST unknown helper archive")
    with pytest.raises(ValueError, match="downloads are disabled"):
        build.check_dependency_cache(tmp_path)


def _legal_tree(root, text, values):
    for folder in ("legal", "web/src/legal"):
        (root / folder).mkdir(parents=True, exist_ok=True)
        for name in ("terms", "privacy", "refund", "contact"):
            (root / folder / f"{name}.md").write_text(text, encoding="utf-8")
    (root / "web/src/legal/values.json").write_text(json.dumps(values), encoding="utf-8")


def test_legal_preflight_refuses_blank_or_stale_texts(tmp_path):
    _legal_tree(tmp_path, "Supplied by {{BUSINESS_NAME}} at {{POSTAL_ADDRESS}}.", {"BUSINESS_NAME": "TEST Name"})
    with pytest.raises(ValueError, match="still need POSTAL_ADDRESS"):
        build.legal_preflight(tmp_path)
    (tmp_path / "web/src/legal/values.json").write_text(json.dumps(
        {"BUSINESS_NAME": "TEST Name", "POSTAL_ADDRESS": "{{POSTAL_ADDRESS}}"}), encoding="utf-8")
    with pytest.raises(ValueError, match="still need POSTAL_ADDRESS"):
        build.legal_preflight(tmp_path)
    (tmp_path / "web/src/legal/values.json").write_text(json.dumps(
        {"BUSINESS_NAME": "TEST Name", "POSTAL_ADDRESS": "TEST Street"}), encoding="utf-8")
    build.legal_preflight(tmp_path)
    (tmp_path / "web/src/legal/terms.md").write_text("Older terms", encoding="utf-8")
    with pytest.raises(ValueError, match="terms.md differs"):
        build.legal_preflight(tmp_path)
