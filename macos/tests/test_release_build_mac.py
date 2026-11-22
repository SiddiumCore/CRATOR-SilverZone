"""macos/release/build_release_mac.py: the parts of the Mac release build that can be checked without compiling."""

import ast
import json
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

from macos.release import build_release_mac as builder

ROOT = Path(__file__).resolve().parents[2]


def test_replace_constants_replaces_whole_multiline_assignments(tmp_path):
    staged = tmp_path / "keys.py"
    staged.write_text((ROOT / "src/licensing/keys.py").read_text(encoding="utf-8"), encoding="utf-8")
    fixture = json.loads((ROOT / "tests/fixtures/licensing/keys_TEST_licence.json").read_text())
    licence = {kid: item["public_raw_b64"] for kid, item in fixture.items()}
    builder.replace_constants(staged, {"LICENCE_PUBLIC_KEYS": licence, "RELEASE_PUBLIC_KEYS": {"test-rel-a": "AA=="}})
    tree = ast.parse(staged.read_text(encoding="utf-8"))  # still valid Python (the shared helper broke this)
    values = {node.targets[0].id: ast.literal_eval(node.value) for node in tree.body
              if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
              and node.targets[0].id.endswith("PUBLIC_KEYS")}
    assert values == {"LICENCE_PUBLIC_KEYS": licence, "RELEASE_PUBLIC_KEYS": {"test-rel-a": "AA=="}}
    code = "\n".join(line for line in staged.read_text().splitlines() if not line.lstrip().startswith("#"))
    assert "lic-2026" not in code and "rel-2026" not in code  # no production key survives in a TEST build


def test_replace_constants_refuses_a_missing_constant(tmp_path):
    staged = tmp_path / "version.py"
    staged.write_text('APP_VERSION = "1.0.0"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="NOT_THERE"):
        builder.replace_constants(staged, {"NOT_THERE": 1})


def test_entry_wrappers_dispatch_spawned_children_first():
    for function in ("agent_main", "runner_main"):
        text = builder.ENTRY.format(function=function)
        tree = ast.parse(text)
        body = tree.body[0].body
        assert "freeze_support" in ast.unparse(body[1])  # before anything CRATOR imports
        assert ast.unparse(body[-1]) == f"{function}()"


def test_nuitka_command_compiles_both_executables_and_the_mac_package(tmp_path):
    args = [str(item) for item in builder.nuitka_arguments(tmp_path / "s", tmp_path / "a", tmp_path / "o", tmp_path / "r.xml", 8)]
    assert f"--main={tmp_path / 's' / 'CRATOR.py'}" in args
    assert f"--main={tmp_path / 's' / 'CRATORRunner.py'}" in args  # names must equal the executables on macOS
    for package in ("agent", "src.licensing", "macos", "cryptography", "onnxruntime.capi", "reportlab.graphics.barcode"):
        assert f"--include-package={package}" in args
    excluded = next(a for a in args if a.startswith("--nofollow-import-to=")).split("=", 1)[1].split(",")
    assert {"pyzbar", "scipy", "skimage", "pytest", "src.tools.train_icr"} <= set(excluded)
    assert "--include-package-data=certifi" in args  # the HTTPS store
    assert any(a.endswith("=CRATOR_Files/src/generic/models") for a in args)


def test_minimum_macos_reads_only_real_deployment_targets():
    import cv2

    so = Path(cv2.__file__).with_name("cv2.abi3.so")
    value = builder.minimum_macos([so, Path(sys.executable)])
    major = int(value.split(".")[0])
    assert 11 <= major <= 27, value  # never a dylib "current version" such as 80.0


def test_payload_check_refuses_gpl_video_libraries_and_test_packages(tmp_path):
    payload = tmp_path / "payload"
    models = payload / "CRATOR_Files/src/generic/models"
    models.mkdir(parents=True)
    for index in range(7):
        (models / f"m{index}.onnx.enc").write_bytes(b"x")
    for name in ("CRATOR", "CRATORRunner"):
        (payload / name).write_bytes(b"same")
    for name in ("CRATOR_Files/ui/index.html", "CRATOR_Files/access/runtime/bin/java",
                 "CRATOR_Files/access/crator-access-export.jar", "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt"):
        (payload / name).parent.mkdir(parents=True, exist_ok=True)
        (payload / name).write_bytes(b"x")
    builder.check_payload(payload)
    (payload / "libavcodec.61.dylib").write_bytes(b"x")
    with pytest.raises(ValueError, match="video/GPL"):
        builder.check_payload(payload)
    (payload / "libavcodec.61.dylib").unlink()
    (payload / "scipy").mkdir()
    with pytest.raises(ValueError, match="test or build package"):
        builder.check_payload(payload)


def test_info_plist_names_the_app_and_its_requirements():
    info = builder.info_plist("2.0.0", "abc-20261015T000000Z", "14.0")
    plistlib.dumps(info)
    assert info["CFBundleName"] == info["CFBundleDisplayName"] == info["CFBundleExecutable"] == "OMR CRATOR"
    assert info["CFBundleIdentifier"] == "org.crator.omr" and info["LSMinimumSystemVersion"] == "14.0"
    assert info["LSMultipleInstancesProhibited"] is True and info["CFBundleShortVersionString"] == "2.0.0"
    assert all(info[key] for key in ("NSDownloadsFolderUsageDescription", "NSDocumentsFolderUsageDescription",
                                     "NSDesktopFolderUsageDescription", "NSRemovableVolumesUsageDescription"))


@pytest.mark.skipif(sys.platform != "darwin", reason="clang and Cocoa")
def test_native_launcher_compiles_without_warnings(tmp_path):
    output = tmp_path / "OMR CRATOR"
    result = subprocess.run(["/usr/bin/clang", "-fobjc-arc", "-O2", "-Wall", "-Werror", "-arch", "arm64",
                             "-mmacosx-version-min=14.0", "-framework", "Cocoa",
                             str(ROOT / "macos/release/launcher/OMRCrator.m"), "-o", str(output)],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert output.stat().st_size > 0


def test_published_feed_merge_keeps_every_windows_field():
    from macos.release.feed import with_mac_asset

    published = {"v": 1, "kid": "rel-2026a", "version": "2.0.0", "date": "2026-10-13", "minVersion": "2.0.0",
                 "channel": "stable", "entitlement": "paid", "notes": "CRATOR release",
                 "assets": [{"platform": "win-x64", "name": "CRATOR-2.0.0-win-x64.zip", "size": 10, "sha256": "a" * 64}]}
    mac = {"platform": "mac-arm64", "name": "CRATOR-2.0.0-mac-arm64.zip", "size": 20, "sha256": "b" * 64}
    merged = with_mac_asset(published, mac)
    assert {k: v for k, v in merged.items() if k != "assets"} == {k: v for k, v in published.items() if k != "assets"}
    assert merged["assets"] == published["assets"] + [mac]
    assert with_mac_asset(merged, dict(mac, size=21))["assets"][1]["size"] == 21  # replaces, never duplicates


def test_corrected_licence_client_meets_the_server_limits_on_a_mac(tmp_path):
    """FINDINGS F15: the Mac build's os_info() must pass licensing/worker/src/validation.ts osInfo."""
    import re as regex

    staged = tmp_path / "src/licensing/client.py"
    staged.parent.mkdir(parents=True)
    staged.write_text((ROOT / "src/licensing/client.py").read_text(encoding="utf-8"), encoding="utf-8")
    applied = builder.apply_text_patches(tmp_path, ("src/",))
    # The build corrected it until 16 October 2026; since then the shared source has it (9aeda0a). Either way:
    assert all(item["result"] in ("corrected", "already in the shared source") for item in applied), applied
    source = staged.read_text(encoding="utf-8")
    function = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == "os_info")
    namespace = {}
    exec("import platform, sys\n" + ast.get_source_segment(source, function), namespace)  # the corrected function alone
    info = namespace["os_info"]()
    if sys.platform == "darwin":
        assert info["name"] == "macos"
        assert regex.fullmatch(r"\d+\.\d+(\.\d+)?", info["version"]), info
    for field in ("version", "build"):
        assert 1 <= len(info[field]) <= 40, info  # the server's limit (validation.ts osInfo)


def test_owner_signing_keeps_the_build_time_apple_identity(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "production_preflight", lambda: None)
    pending = tmp_path / "pending-signature.json"
    state = {"mode": "production", "kid": "rel-2026a", "identity": "-", "app": str(tmp_path / "OMR CRATOR.app")}
    pending.write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setenv("CRATOR_CODESIGN_IDENTITY", "Developer ID Application: Example (TEAMID)")
    with pytest.raises(ValueError, match="at build time"):
        builder.sign_pending(pending, tmp_path / "rel-2026a.pem")
    monkeypatch.delenv("CRATOR_CODESIGN_IDENTITY")
    with pytest.raises(ValueError, match="Notarization needs"):
        builder.sign_pending(pending, tmp_path / "rel-2026a.pem", notarize=True)
    with pytest.raises(ValueError, match="this checkout's macos/dist"):  # identity accepted, then the path check
        builder.sign_pending(pending, tmp_path / "rel-2026a.pem")


def test_text_corrections_apply_once_and_recognise_adopted_text(tmp_path):
    patches = [{"file": "web/a.css", "old": ".x {\n}", "new": ".x {\n}\n.y {\n}"},  # insertion
               {"file": "web/a.css", "old": "macOS 26", "new": "macOS 14"},          # replacement
               {"file": "web/a.css", "old": "a,\nb,\nc,", "new": "a,\nc,"}]          # deletion
    target = tmp_path / "web/a.css"
    target.parent.mkdir()
    target.write_text(".x {\n}\nmacOS 26\na,\nb,\nc,\n", encoding="utf-8")
    results = builder.apply_text_patches(tmp_path, ("web/",), patches)
    assert [r["result"] for r in results] == ["corrected"] * 3
    corrected = target.read_text(encoding="utf-8")
    assert corrected == ".x {\n}\n.y {\n}\nmacOS 14\na,\nc,\n"
    # The shared source adopted every correction: nothing is applied twice.
    results = builder.apply_text_patches(tmp_path, ("web/",), patches)
    assert [r["result"] for r in results] == ["already in the shared source"] * 3
    assert target.read_text(encoding="utf-8") == corrected
    target.write_text("something else\n", encoding="utf-8")
    with pytest.raises(ValueError, match="does not fit"):
        builder.apply_text_patches(tmp_path, ("web/",), patches)
