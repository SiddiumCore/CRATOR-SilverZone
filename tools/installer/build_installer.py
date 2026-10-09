"""Offline Inno Setup builder. Package inputs are read only; compiler children have no windows."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.release_paths import MAX_INSTALL_ROOT, MAX_PAYLOAD_DIR, MAX_PAYLOAD_FILE, path_length

SCRIPT = ROOT / "build/installer/crator.iss"
TEST_MARKER = "CRATOR_Files/TEST_BUILD_NEVER_PUBLISH.txt"
PLACEHOLDER = "{{BUSINESS_NAME}}"


def quote(value):
    if any(char in str(value) for char in '\r\n\0'):
        raise ValueError("Build parameters must be a single line")
    return '"' + str(value).replace('"', '""') + '"'


def package_defines(package, *, test=False, publisher=PLACEHOLDER, output=None):
    package = Path(package).resolve(strict=True)
    manifest = json.loads((package / "update-manifest.json").read_text(encoding="utf-8"))
    version, build = manifest["version"], manifest["buildId"]
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("Package version must have three numeric parts")
    if any(int(part) > 65535 for part in version.split(".")):
        raise ValueError("Package version exceeds Windows version information limits")
    if not isinstance(build, str) or not re.fullmatch(r"[0-9A-Za-z][0-9A-Za-z._-]{0,79}", build) or ".." in build:
        raise ValueError("Invalid package build identity")
    reference = f"versions/{version}-{build}"
    if (manifest.get("schemaVersion"), manifest.get("appId"), manifest.get("platform"), manifest.get("layout")) != (
        2, "crator-omr", "win-x64", "versioned-nuitka"
    ) or manifest.get("payloadRoot") != reference:
        raise ValueError("A Windows v2 CRATOR package is required")
    if len(reference.split("/")[1]) > 80:
        raise ValueError("Version directory exceeds the launcher's reference limit")
    payload = package / reference
    marker = payload / TEST_MARKER
    marked = marker.is_file() and marker.read_text(encoding="utf-8").strip() == "TEST BUILD: NEVER PUBLISH"
    if test and not marked:
        raise ValueError("TEST installer requires the package TEST marker")
    if not test and (not publisher.strip() or re.search(r"\{\{.*?\}\}", publisher)):
        raise ValueError("Production installer requires a real publisher; {{BUSINESS_NAME}} is still a placeholder")
    if not test and marker.exists():
        raise ValueError("A TEST package cannot become a production installer")
    if not (package / "CRATOR.exe").is_file() or not (payload / "CRATOR.exe").is_file():
        raise ValueError("The package launcher and payload are required")
    if {p.name for p in (package / "versions").iterdir()} != {payload.name}:
        raise ValueError("The package must contain exactly one whole version folder")
    # Refuse unsafe/unbudgeted payload inputs without opening application settings.
    for path in package.rglob("*"):
        if path.name == "gemini_config.json":
            raise ValueError("Application settings must never be packaged")
        if path.is_symlink() or (os.name == "nt" and path.lstat().st_file_attributes & 0x400):
            raise ValueError("Package links are not allowed")
        relative = path.relative_to(package).as_posix()
        if path_length(relative) > (MAX_PAYLOAD_DIR if path.is_dir() else MAX_PAYLOAD_FILE):
            raise ValueError("Package paths exceed the release path budget")
    notice = payload / "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt"
    if not notice.is_file() or not (payload / "CRATOR_Files/legal/third_party/index.json").is_file():
        raise ValueError("Package licence notice bundle is required")
    identities = dict(re.findall(r'#define (ProductionAppId|TestAppId) "([^"]+)"', SCRIPT.read_text(encoding="utf-8")))
    return {
        "PackageDir": str(package), "AppVersion": version, "BuildId": build, "PayloadRoot": reference,
        "AppId": identities["TestAppId" if test else "ProductionAppId"],
        "InstallName": "CRATOR TEST" if test else "CRATOR", "Publisher": publisher,
        "MaxInstallRoot": MAX_INSTALL_ROOT, "TestBuild": int(test),
        "OutputDir": str(Path(output or ROOT / "dist/installer").resolve()),
        "OutputName": f"CRATOR-Setup-{version}{'-TEST' if test else ''}-win-x64",
    }


def write_defines(path, defines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"#define {key} {value if isinstance(value, int) else quote(value)}\n"
                            for key, value in defines.items()), encoding="utf-8")


def build(package, *, test=False, publisher=PLACEHOLDER, output=None, iscc=None, defines_only=False):
    defines = package_defines(package, test=test, publisher=publisher, output=output)
    destination = Path(defines["OutputDir"])
    destination.mkdir(parents=True, exist_ok=True)
    include = destination / (defines["OutputName"] + ".defines.iss")
    write_defines(include, defines)
    if defines_only:
        return include
    compiler = Path(iscc or os.environ.get("CRATOR_ISCC") or
                    Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 7/ISCC.exe")
    if not compiler.is_file():
        raise ValueError("Install Inno Setup 7.1.0, or supply -Iscc / CRATOR_ISCC")
    log = destination / (defines["OutputName"] + ".compile.log")
    with log.open("wb") as stream:
        subprocess.run([str(compiler), "/Q", f"/DGeneratedDefines={include}", str(SCRIPT)],
                       check=True, stdout=stream, stderr=subprocess.STDOUT,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    installer = destination / (defines["OutputName"] + ".exe")
    digest = hash_file(installer)
    installer.with_suffix(".exe.sha256").write_text(f"{digest}  {installer.name}\n", encoding="ascii")
    report = {"installer": str(installer), "bytes": installer.stat().st_size, "sha256": digest, "defines": defines,
              "compiler": str(compiler), "signed": False}
    installer.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{installer.name}: {report['bytes']} bytes; SHA-256 {digest}", flush=True)
    return installer


def hash_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--publisher", default=PLACEHOLDER)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--iscc")
    parser.add_argument("--defines-only", action="store_true")
    options = vars(parser.parse_args())
    try:
        build(**options)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(f"Installer build refused: {error}", file=sys.stderr)
        sys.exit(1)
