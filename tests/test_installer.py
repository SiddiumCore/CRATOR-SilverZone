"""Small offline package fixtures exercise the actual builder and Inno compiler."""

import json
import os
from pathlib import Path
import subprocess
import uuid

import pytest

from src.release_paths import MAX_INSTALL_ROOT, path_length
from tools.installer.build_installer import PLACEHOLDER, SCRIPT, TEST_MARKER, build, package_defines, write_defines


@pytest.fixture
def installer_package(tmp_path):
    package = tmp_path / "package"
    reference = "versions/2.0.0-fixture_TEST"
    payload = package / reference
    payload.mkdir(parents=True)
    for file in (package / "CRATOR.exe", payload / "CRATOR.exe", payload / "CRATORRunner.exe"):
        file.write_bytes(b"TEST fixture only")
    marker = payload / TEST_MARKER
    marker.parent.mkdir(parents=True)
    marker.write_text("TEST BUILD: NEVER PUBLISH\n", encoding="utf-8")
    legal = payload / "CRATOR_Files/legal"
    (legal / "third_party").mkdir(parents=True)
    (legal / "THIRD_PARTY_NOTICES.txt").write_text("TEST notices\n")
    (legal / "third_party/index.json").write_text("{}")
    (package / "update-manifest.json").write_text(json.dumps({
        "schemaVersion": 2, "appId": "crator-omr", "platform": "win-x64", "layout": "versioned-nuitka",
        "version": "2.0.0", "buildId": "fixture_TEST", "payloadRoot": reference,
    }))
    return package


def test_define_generation_identity_and_limit(installer_package, tmp_path):
    definitions = package_defines(installer_package, test=True, output=tmp_path / "out")
    assert definitions["AppVersion"] == "2.0.0"
    assert definitions["BuildId"] == "fixture_TEST"
    assert definitions["TestBuild"] == 1
    assert definitions["MaxInstallRoot"] == MAX_INSTALL_ROOT == 130
    assert definitions["InstallName"] == "CRATOR TEST"
    assert definitions["OutputName"] == "CRATOR-Setup-2.0.0-TEST-win-x64"
    target = tmp_path / "defines.iss"
    write_defines(target, definitions)
    text = target.read_text()
    assert '#define MaxInstallRoot 130\n' in text
    assert '#define Publisher "{{BUSINESS_NAME}}"' in text
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'Length(ExpandConstant(\'{app}\')) > {#MaxInstallRoot}' in script
    assert "130" not in script


@pytest.mark.parametrize("marker", [None, "not a TEST marker"])
def test_test_marker_refusal(installer_package, marker):
    path = installer_package / "versions/2.0.0-fixture_TEST" / TEST_MARKER
    if marker is None:
        path.unlink()
    else:
        path.write_text(marker)
    with pytest.raises(ValueError, match="TEST marker"):
        package_defines(installer_package, test=True)


@pytest.mark.parametrize("publisher", [PLACEHOLDER, "", "{{UNSET}}", "School {{BUSINESS_NAME}}"])
def test_placeholder_refusal(installer_package, publisher):
    with pytest.raises(ValueError, match="publisher"):
        package_defines(installer_package, publisher=publisher)


def test_production_cannot_wrap_test_package(installer_package):
    with pytest.raises(ValueError, match="TEST package"):
        package_defines(installer_package, publisher="Fixture School")


def test_production_has_separate_fixed_identity(installer_package):
    test_defines = package_defines(installer_package, test=True)
    (installer_package / "versions/2.0.0-fixture_TEST" / TEST_MARKER).unlink()
    production = package_defines(installer_package, publisher="Fixture School")
    assert production["AppId"] != test_defines["AppId"]
    assert production["InstallName"] == "CRATOR"
    assert production["OutputName"] == "CRATOR-Setup-2.0.0-win-x64"


@pytest.mark.parametrize("field,value", [("version", None), ("buildId", None), ("version", "2.0"), ("version", "65536.0.0"),
                                         ("buildId", "../bad"), ("payloadRoot", "versions/other")])
def test_invalid_identity_refused(installer_package, field, value):
    path = installer_package / "update-manifest.json"
    manifest = json.loads(path.read_text())
    manifest[field] = value
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        package_defines(installer_package, test=True)


def test_no_config_or_missing_notices(installer_package):
    (installer_package / "versions/2.0.0-fixture_TEST/CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt").unlink()
    with pytest.raises(ValueError, match="notice"):
        package_defines(installer_package, test=True)


def test_lab_policy_is_admin_only_and_test_isolated():
    script = SCRIPT.read_text(encoding="utf-8")
    registry = script.split("[Registry]", 1)[1].split("[UninstallDelete]", 1)[0]
    entries = [line for line in registry.splitlines() if line.startswith("Root:")]
    assert len(entries) == 2
    assert all('Root: HKLM64;' in line and 'Check: IsAdminInstallMode;' in line and
               'uninsdeletevalue' in line and 'ValueData: "1"' in line for line in entries)
    assert 'Software\\CRATOR TEST' in entries[0]
    assert 'Software\\CRATOR"' in entries[1]
    assert "PrivilegesRequiredOverridesAllowed=dialog commandline" in script
    assert "SetupArchitecture=x64" in script
    assert "CloseApplications=no" in script and "RestartApplications=no" in script
    assert "TerminateProcess" not in script
    assert "LicenseFile=" not in script
    assert "if (CurPageID = wpSelectDir) and not WizardSilent then" in script
    assert "MB_YESNO or MB_DEFBUTTON2" in script
    assert "if Result and not UninstallSilent then" in script
    assert "gemini_config.json" not in script


def test_uninstall_always_removes_the_results_index_and_nothing_else_local(monkeypatch, tmp_path):
    """The results index (derived; students' values) goes on every uninstall; the rest of the local data only when the
    user says yes; nothing deletes there on install or update (ADR-056 stage 2)."""
    from src.generic import results_index

    if os.name == "nt":  # the folder the line names is the one the agent uses
        monkeypatch.delenv("CRATOR_LOCAL_DATA", raising=False)
        monkeypatch.delenv("CRATOR_USER_DATA", raising=False)
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))  # the "real" folder is this test's own: the sandbox may allow it
        monkeypatch.delenv("CRATOR_TEST_SANDBOX", raising=False)
        assert results_index.index_root() == tmp_path / "CRATOR" / "results-index"
    script = SCRIPT.read_text(encoding="utf-8")
    section = script.split("[UninstallDelete]", 1)[1].split("[Code]", 1)[0]
    entries = [line for line in section.splitlines() if line.startswith("Type:")]
    assert entries == ['Type: filesandordirs; Name: "{app}"',
                       'Type: filesandordirs; Name: "{localappdata}\\CRATOR\\' + results_index.INDEX_FOLDER + '"']
    assert "[InstallDelete]" not in script
    assert script.count("DelTree(") == 2 and "and DeleteUserData then" in script


@pytest.mark.skipif(os.name != "nt", reason="Inno Setup Windows compiler")
def test_script_compiles_hidden_with_q(installer_package, tmp_path):
    compiler = Path(os.environ.get("CRATOR_ISCC", Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 7/ISCC.exe"))
    if not compiler.is_file():
        pytest.skip("Inno Setup 7.1.0 is not installed")
    result = build(installer_package, test=True, output=tmp_path / "out", iscc=compiler)
    assert result.is_file() and result.with_suffix(".exe.sha256").is_file()
    log = result.with_name(result.stem + ".compile.log").read_text(encoding="utf-8-sig")
    assert "Error" not in log
    # Also execute the native API seams. Compilation alone cannot validate DLL buffer arguments.
    from tools.installer.installer_gates import no_profile_artifacts, refused, run_silent, tree_hashes
    from agent.update_files import installation_lock

    definitions = package_defines(installer_package, test=True)
    install = SCRIPT.parents[2] / "dist/installer-gates" / ("unit-" + uuid.uuid4().hex[:8])
    no_profile_artifacts(definitions["AppId"], install)
    try:
        fresh = run_silent(result, tmp_path / "out", "fixture-fresh", target=install)
        assert fresh["exit"] == 0, Path(fresh["log"]).read_text(encoding="utf-8-sig")
        reference = definitions["PayloadRoot"]
        assert json.loads((install / "current.json").read_text()) == {"active": reference, "previous": reference}
        assert (install / "current.json").read_bytes() == (
            json.dumps({"active": reference, "previous": reference}, indent=2) + "\n"
        ).encode("ascii")
        initial = tree_hashes(install)
        (install / "current.json").write_text('{"active":"bad","active":"bad","previous":"bad"}')
        refused(result, install, tmp_path / "out", "duplicate-json", "installed version could not be checked")
        (install / "current.json").write_text(json.dumps({"active": reference, "previous": reference}))
        journal = install / "update-state.json"
        journal.write_text('{"phase":"started"}')
        refused(result, install, tmp_path / "out", "pending-journal", "An update is still finishing")
        journal.unlink()
        journal.mkdir()
        refused(result, install, tmp_path / "out", "journal-directory", "An update is still finishing")
        journal.rmdir()
        terminal = {"phase": "committed", "oldActive": reference, "oldPrevious": reference, "newActive": reference,
                    "version": "2.0.0", "build": "../bad", "nonce": "a" * 32}
        journal.write_text(json.dumps(terminal))
        refused(result, install, tmp_path / "out", "invalid-terminal-journal", "An update is still finishing")
        terminal["build"] = "fixture_TEST"
        journal.write_text(json.dumps(terminal))
        repaired = run_silent(result, tmp_path / "out", "terminal-journal-repair", target=install)
        assert repaired["exit"] == 0, repaired
        journal.unlink()
        identity = install / "installer-id.txt"
        identity.write_text("TEST other installation")
        refused(result, install, tmp_path / "out", "other-identity", "belongs to another CRATOR installation")
        identity.write_text(definitions["AppId"])
        lock_digest = tree_hashes(install)["update.lock"]
        with installation_lock(install):
            refused(result, install, tmp_path / "out", "held-lock", "Another update is running", lock_digest=lock_digest)
        assert initial.keys() == tree_hashes(install).keys()
        long_folder = install.parent / ("x" * (MAX_INSTALL_ROOT + 1 - path_length(install.parent) - 1))
        long_path = run_silent(result, tmp_path / "out", "fixture-long-path", target=long_folder)
        assert long_path["exit"] != 0 and not long_folder.exists()
        assert "PrepareToInstall failed" in Path(long_path["log"]).read_text(encoding="utf-8-sig")
        emoji_folder = long_folder.with_name(long_folder.name[:-2] + "\U0001f600")
        assert path_length(emoji_folder) == MAX_INSTALL_ROOT + 1 and len(str(emoji_folder)) == MAX_INSTALL_ROOT
        emoji = run_silent(result, tmp_path / "out", "fixture-utf16-path", target=emoji_folder)
        assert emoji["exit"] != 0 and not emoji_folder.exists()
        # Version comparison is numeric: 10.0.0 must refuse an incoming 2.0.0.
        newer = install / "versions/10.0.0-fixture_TEST"
        newer.mkdir()
        (newer / "CRATOR.exe").write_bytes(b"TEST newer version")
        (install / "current.json").write_text(json.dumps({"active": "versions/10.0.0-fixture_TEST", "previous": reference}))
        refused(result, install, tmp_path / "out", "numeric-downgrade", "A newer version")
    finally:
        if (install / "unins000.exe").is_file():
            cleanup = run_silent(install / "unins000.exe", tmp_path / "out", "fixture-uninstall")
            assert cleanup["exit"] == 0, cleanup
        no_profile_artifacts(definitions["AppId"], install)


@pytest.mark.skipif(os.name != "nt", reason="PowerShell entrypoint")
def test_powershell_define_entrypoint(installer_package, tmp_path):
    script = SCRIPT.with_name("build_installer.ps1")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                             "-Package", str(installer_package), "-Test", "-DefinesOnly",
                             "-OutputDirectory", str(tmp_path / "out")], capture_output=True, text=True,
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=30)
    assert result.returncode == 0, result.stderr
    assert list((tmp_path / "out").glob("*.defines.iss"))
