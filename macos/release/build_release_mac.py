"""Timed, isolated macOS (Apple silicon) release builder for OMR CRATOR. Never prints model keys.

The macOS counterpart of tools/nuitka/release_build.py. It reuses the shared release tools
(build metadata, model encryption, signed integrity inventory, release feed, notices) and adds
only what a Mac app needs. Run it with macos/release/build.sh, which activates crator_mac.

    build.sh --mode test --entitlement paid                       # TEST keys: never publish
    build.sh --mode production --entitlement paid --unsigned     # compile; stops before signing
    build.sh --sign macos/dist/<build>/pending-signature.json --release-key <rel-2026a.pem>

The app: ``OMR CRATOR.app/Contents/MacOS/OMR CRATOR`` is a small native launcher (Dock, menu,
Quit); ``Contents/MacOS/payload`` is the compiled payload with ``CRATOR`` (agent),
``CRATORRunner`` (batches) and ``CRATOR_Files`` (UI, templates, encrypted models, legal texts,
Java runtime for Access export, the signed integrity inventory). The inventory covers the whole
payload; the launcher sits outside it because Apple's signature is written into it last.

Order matters: every payload file is Apple-signed first (signing changes Mach-O bytes), then the
inventory is made and signed with the release key, then the launcher and the bundle are signed.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MACOS = Path(__file__).resolve().parents[1]
ROOT = MACOS.parent
sys.path.insert(0, str(ROOT))

from licensing.tools.build_integrity import build_integrity  # noqa: E402
from licensing.tools.encrypt_models import encrypt_models  # noqa: E402
from licensing.tools.sign_release import make_release, sign_manifest  # noqa: E402
from src.licensing.integrity import INTEGRITY_PATH, hash_file, payload_files, verify_payload  # noqa: E402
from tools.notices.build_notices import notice_file, readable_bundle, write_json  # noqa: E402
from tools.nuitka.release_build import (  # noqa: E402
    constants, json_file, legal_preflight, production_preflight, test_sign,
)
from tools.write_build_info import main as write_build_info  # noqa: E402

APP_NAME = "OMR CRATOR"
BUNDLE_ID = "org.crator.omr"
PUBLISHER = "Eleway"
PLATFORM = "mac-arm64"
STABLE_ALIAS = "CRATOR-macOS-arm64.zip"
TEST_FEED = "http://127.0.0.1:18790/releases"
PENDING = "pending-signature.json"
DIST = MACOS / "dist"
RELEASE = MACOS / "release"
NOTICES = RELEASE / "legal_third_party"
# Java for the optional Access (.accdb) export: Eclipse Temurin JDK 17 (built for macOS 11+), from
# which jlink makes a small private runtime. Pinned by version and the publisher's SHA-256.
TEMURIN = {
    "version": "17.0.20.1+1",
    "url": "https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.20.1%2B1/"
           "OpenJDK17U-jdk_aarch64_mac_hotspot_17.0.20.1_1.tar.gz",
    "sha256": "196d13ba5f10414bef7f6a05a9b3f00edacb18ebacef2b99485db9e2ee18f0e8",
}
EXCLUDED = (
    "pyzbar,barcode_utils,cupy,cupyx,scipy,skimage,sklearn,tensorflow,torch,torchaudio,torchvision,"
    "transformers,IPython,jupyter,notebook,pytest,src.tools.train_icr,onnxruntime.tools,"
    "onnxruntime.quantization,onnxruntime.transformers,win32com,pythoncom,pywintypes,win32api"
)
PACKAGES = (
    "agent", "src.engine", "src.generic", "src.design", "src.scoring", "src.drawer", "src.utils",
    "src.licensing", "macos", "onnxruntime.capi", "reportlab.graphics.barcode", "xlsxwriter", "openpyxl",
    "fastapi", "starlette", "uvicorn", "cryptography",
)
MODULES = ("main", "zxingcpp", "matplotlib.backends.backend_agg", "certifi")
MAC_SOURCES = (
    "macos/__init__.py", "macos/launcher.py", "macos/platform.py", "macos/self_test.py",
    "macos/access_export/__init__.py", "macos/access_export/backend.py",
)
ENTRY = (
    'if __name__ == "__main__":\n'
    "    import multiprocessing\n\n"
    "    multiprocessing.freeze_support()  # spawned pool children stop here\n"
    "    from macos.launcher import {function}\n\n"
    "    {function}()\n"
)


# --------------------------------------------------------------------------- helpers

def replace_constants(path: Path, values: dict) -> None:
    """Replace whole top-level assignments ``NAME = …`` (also multi-line ones) with ``NAME = repr(value)``.

    The shared tools/nuitka/release_build.replace_constants rewrites only an assignment's first line,
    which breaks multi-line values such as the key tables in src/licensing/keys.py (IndentationError,
    and Nuitka then silently leaves the module out). This version uses the statement's full span.
    """
    import ast

    source = path.read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    spans = {}
    for node in ast.parse(source).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        for target in targets:
            if isinstance(target, ast.Name) and target.id in values:
                if target.id in spans:
                    raise ValueError(f"{path.name}: more than one {target.id} assignment")
                spans[target.id] = (node.lineno, node.end_lineno)
    missing = set(values) - set(spans)
    if missing:
        raise ValueError(f"{path.name}: no assignment for {', '.join(sorted(missing))}")
    for name, (first, last) in sorted(spans.items(), key=lambda item: -item[1][0]):
        lines[first - 1:last] = [f"{name} = {values[name]!r}\n"]
    text = "".join(lines)
    ast.parse(text)  # the staged module must still be valid Python
    path.write_text(text, encoding="utf-8")


class Builder:
    def __init__(self, evidence: Path, timings="build-timings.json"):
        self.evidence = evidence
        self.timings = timings
        evidence.mkdir(parents=True, exist_ok=True)
        self.steps = []

    @contextmanager
    def step(self, name):
        start = time.perf_counter()
        print(f"{name}: started", flush=True)
        record = {"step": name, "started": datetime.now(timezone.utc).isoformat(), "ok": False}
        try:
            yield
            record["ok"] = True
        finally:
            record["seconds"] = round(time.perf_counter() - start, 3)
            self.steps.append(record)
            json_file(self.evidence / self.timings, self.steps)
            print(f"{name}: {'passed' if record['ok'] else 'FAILED'} in {record['seconds']:.1f} s", flush=True)

    def run(self, name, args, cwd=ROOT, *, nice=False, env=None):
        command = (["/usr/bin/nice", "-n", "10"] if nice else []) + [str(a) for a in args]
        with (self.evidence / f"{name}.log").open("ab") as log:
            log.write(f"$ {' '.join(command)}\n".encode())
            log.flush()
            subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                           check=True, env=env)


def git_short_head():
    """The source commit for the build id: git's, or CRATOR_SOURCE_ID for a checkout copied without git
    (set it only after checking the shared files equal that commit), else "nogit"."""
    try:
        head = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL).strip()
        # Edited tracked files make it "<commit>m": the build is not exactly that commit.
        edited = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                                         text=True, stderr=subprocess.DEVNULL).strip()
        return head + ("m" if edited else "")
    except (OSError, subprocess.CalledProcessError):
        source = os.environ.get("CRATOR_SOURCE_ID", "").strip()
        if source and not re.fullmatch(r"[0-9a-f]{7,12}m?", source):
            raise ValueError("CRATOR_SOURCE_ID must be a short commit id (optionally followed by m)")
        return source or "nogit"


def source_files():
    """main.py plus every agent/src module; git's list when this checkout has one, else the folders.

    A stray experiment inside agent/ or src/ would be compiled in, so the list is written to the
    evidence folder (staged-sources.json) for review.
    """
    try:
        names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT, stderr=subprocess.DEVNULL).decode()
        tracked = [Path(n) for n in names.split("\0") if n]
        source = "git ls-files"
    except (OSError, subprocess.CalledProcessError):
        tracked = [p.relative_to(ROOT) for top in ("agent", "src") for p in (ROOT / top).rglob("*.py")]
        tracked.append(Path("main.py"))
        source = "folder walk (no git in this checkout)"
    files = sorted(
        p for p in tracked
        if p.as_posix() == "main.py" or (p.parts and p.parts[0] in ("agent", "src") and p.suffix == ".py"
                                          and "__pycache__" not in p.parts)
    )
    return files + [Path(name) for name in MAC_SOURCES], source


def mach_o(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            magic = handle.read(4)
    except OSError:
        return False
    return magic in (b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf", b"\xca\xfe\xba\xbe", b"\xbe\xba\xfe\xca")


def minimum_macos(paths) -> str:
    """The highest minimum macOS among the bundled Mach-O files (LC_BUILD_VERSION minos / LC_VERSION_MIN_MACOSX)."""
    highest = (11, 0)
    for path in paths:
        text = subprocess.run(["/usr/bin/otool", "-l", str(path)], capture_output=True, text=True).stdout
        command = ""
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("cmd "):
                command = line.split()[1]
            elif (command == "LC_BUILD_VERSION" and line.startswith("minos ")) or (
                    command == "LC_VERSION_MIN_MACOSX" and line.startswith("version ")):
                major, minor = (line.split()[1].split(".") + ["0"])[:2]
                highest = max(highest, (int(major), int(minor)))
    return f"{highest[0]}.{highest[1]}"


def codesign(paths, identity: str, *, entitlements: Path | None = None, runtime=False):
    paths = [str(p) for p in paths]
    if not paths:
        return
    args = ["/usr/bin/codesign", "--force", "--sign", identity]
    if identity == "-":
        args.append("--timestamp=none")
    else:
        args.append("--timestamp")
    if runtime:
        args += ["--options", "runtime"]
    if entitlements is not None:
        args += ["--entitlements", str(entitlements)]
    for start in range(0, len(paths), 200):
        result = subprocess.run(args + paths[start:start + 200], capture_output=True, text=True)
        if result.returncode:
            raise ValueError("codesign failed: " + (result.stderr or result.stdout).strip()[-1500:])


def sha256(path: Path) -> str:
    return hash_file(path)


# --------------------------------------------------------------------------- Java runtime

def java_runtime(cache: Path, builder: Builder) -> tuple[Path, Path]:
    """jlink runtime + shaded Jackcess helper JAR, built once per pinned version and reused."""
    cache.mkdir(parents=True, exist_ok=True)
    archive = cache / Path(TEMURIN["url"]).name.replace("%2B", "+")
    if not archive.is_file() or sha256(archive) != TEMURIN["sha256"]:
        partial = archive.with_suffix(".part")
        with urllib.request.urlopen(TEMURIN["url"], timeout=120) as response, partial.open("wb") as out:
            shutil.copyfileobj(response, out, 1024 * 1024)
        if sha256(partial) != TEMURIN["sha256"]:
            partial.unlink()
            raise ValueError("The Temurin JDK download does not match its pinned SHA-256")
        partial.replace(archive)
    jdk_root = cache / ("jdk-" + TEMURIN["version"])
    java_home = jdk_root / "Contents/Home"
    if not (java_home / "bin/jlink").is_file():
        shutil.rmtree(jdk_root, ignore_errors=True)
        with tempfile.TemporaryDirectory(dir=cache) as unpack:
            with tarfile.open(archive) as tar:
                tar.extractall(unpack, filter="tar")
            entries = list(Path(unpack).iterdir())
            if len(entries) != 1 or not (entries[0] / "Contents/Home/bin/jlink").is_file():
                raise ValueError("Unexpected Temurin archive layout")
            entries[0].rename(jdk_root)
    env = dict(os.environ, JAVA_HOME=str(java_home), PATH=f"{java_home / 'bin'}:{os.environ['PATH']}")
    project = MACOS / "access_export/java"
    builder.run("maven", ["mvn", "--batch-mode", "--quiet", "--file", project / "pom.xml", "clean", "package"],
                MACOS, env=env)
    jar = project / "target/crator-access-export.jar"
    if not jar.is_file():
        raise ValueError("Maven did not produce the Access helper JAR")
    modules = subprocess.check_output(
        [java_home / "bin/jdeps", "--ignore-missing-deps", "--multi-release", "17", "--print-module-deps", jar],
        text=True, env=env).strip() or "java.base,java.logging"
    runtime = cache / "jlink-runtime"
    shutil.rmtree(runtime, ignore_errors=True)
    builder.run("jlink", [java_home / "bin/jlink", "--add-modules", modules, "--bind-services",
                          "--compress=2", "--no-header-files", "--no-man-pages", "--strip-debug",
                          "--output", runtime], env=env)
    if not (runtime / "legal").is_dir() or not (runtime / "bin/java").is_file():
        raise ValueError("The Java runtime is incomplete (bin/java and its legal notices are required)")
    json_file(builder.evidence / "java-runtime.json", {"temurin": TEMURIN, "modules": modules,
                                                         "jar": {"sha256": sha256(jar), "size": jar.stat().st_size}})
    return runtime, jar


# --------------------------------------------------------------------------- staging

def compact_bundle_mac(source: Path, destination: Path) -> None:
    """Copy a notice bundle with no dot in any folder name, keeping every text and its listed name.

    Inside Contents/MacOS, codesign takes any folder whose name has a dot ("numpy-2.2.6",
    "java.base") for a nested bundle and refuses to seal the app. The shared index already maps
    listed names to stored ones (bundleDirectory / bundleFile, as Windows does for long paths), so
    only the stored folder names change; the app's notices pages and texts are unchanged.
    """
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    used = set()
    for component in index["components"]:
        directory = component.get("bundleDirectory", component["id"]).replace(".", "_")
        if directory.casefold() in used:
            raise ValueError(f"Two notice folders would share the name {directory}")
        used.add(directory.casefold())
        for name in component["files"]:
            original = notice_file(source, component, name)
            stored = component.get("sources", {}).get(name, {}).get("bundleFile", name)
            parts = stored.split("/")
            stored = "/".join([part.replace(".", "_") for part in parts[:-1]] + parts[-1:])
            target = destination / directory / stored
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(original.read_bytes())
            if stored != name:
                component.setdefault("sources", {}).setdefault(name, {})["bundleFile"] = stored
        if directory != component["id"]:
            component["bundleDirectory"] = directory
    write_json(destination / "index.json", index)
    for folder in destination.rglob("*"):
        if folder.is_dir() and "." in folder.name:
            raise ValueError(f"A notice folder still has a dot: {folder.relative_to(destination)}")


def apply_text_patches(base: Path, prefixes: tuple[str, ...], patches: list[dict] | None = None) -> list[dict]:
    """Apply macos/release/mac_text_patches.json to the staged copies under ``base`` (never the checkout)."""
    if patches is None:
        patches = json.loads((RELEASE / "mac_text_patches.json").read_text(encoding="utf-8"))["patches"]
    applied = []
    for patch in patches:
        if not patch["file"].startswith(prefixes):
            continue
        path = base / patch["file"]
        text = path.read_text(encoding="utf-8")
        found = text.count(patch["old"])
        # An insertion keeps its 'old' text inside 'new': adopted, its 'old' is still there exactly once.
        if patch["new"] in text and (found == 0 or patch["old"] in patch["new"]):
            applied.append({"file": patch["file"], "result": "already in the shared source"})
        elif found == 1:
            path.write_text(text.replace(patch["old"], patch["new"]), encoding="utf-8")
            applied.append({"file": patch["file"], "result": "corrected"})
        else:
            raise ValueError(f"Mac text correction does not fit {patch['file']} any more: {patch['old'][:60]!r}")
    return applied


def guide_check(staged_web: Path) -> dict:
    """The in-app Guide check on the corrected copy: it may not add a problem the shared source does not have."""
    def problems(*extra):
        result = subprocess.run(["node", str(ROOT / "tools/guide/check_content.mjs"), *map(str, extra)],
                                cwd=ROOT, capture_output=True, text=True)
        return sorted(line.strip() for line in (result.stdout + result.stderr).splitlines()
                      if re.match(r"\s*[\w.-]+\.md:\d+\s", line))
    shared = problems()
    staged = problems("--content", staged_web / "src/guide/content", "--shots", staged_web / "src/guide/shots")
    added = sorted(set(staged) - set(shared))
    if added:
        raise ValueError("The Mac text corrections add Guide problems: " + "; ".join(added))
    return {"sharedSourceProblems": shared, "macCopyProblems": staged, "added": []}


def web_build_report(web_dist: Path) -> dict:
    """How this UI build compares with the committed web/dist (the Windows UI of the same source)."""
    def files(root):
        return {p.relative_to(root).as_posix(): sha256(p) for p in root.rglob("*") if p.is_file()}
    built, committed = files(web_dist), files(ROOT / "web/dist") if (ROOT / "web/dist").is_dir() else {}
    return {"files": len(built), "identicalToCommitted": built == committed,
            "onlyInBuild": sorted(set(built) - set(committed)), "onlyCommitted": sorted(set(committed) - set(built)),
            "changed": sorted(n for n in set(built) & set(committed) if built[n] != committed[n])}


def stage(source: Path, assets: Path, builder: Builder, version: str, mode: str, web_dist: Path):
    files, origin = source_files()
    for relative in files:
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, target)
    json_file(builder.evidence / "staged-sources.json", {"source": origin, "files": [p.as_posix() for p in files],
                                                           "macTextCorrections": apply_text_patches(source, ("agent/", "src/", "main.py"))})
    (source / "CRATOR.py").write_text(ENTRY.format(function="agent_main"), encoding="utf-8")
    (source / "CRATORRunner.py").write_text(ENTRY.format(function="runner_main"), encoding="utf-8")
    for origin_dir, target in ((web_dist, assets / "ui"), (ROOT / "templates", assets / "templates"),
                               (ROOT / "src/generic/models", assets / "models"), (ROOT / "legal", assets / "legal")):
        shutil.copytree(origin_dir, target, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "gemini_config.json", ".DS_Store", "._*"))
    shutil.copyfile(ROOT / "licensing/schema/telemetry.v1.json", assets / "telemetry.v1.json")
    # The Mac notice bundle lists the components a Mac payload actually ships (macos/release/notices_mac.py).
    shutil.rmtree(assets / "legal/third_party")
    bundle = NOTICES if (NOTICES / "index.json").is_file() else ROOT / "legal/third_party"
    compact_bundle_mac(bundle, assets / "legal/third_party")
    (assets / "legal/THIRD_PARTY_NOTICES.txt").write_text(readable_bundle(assets / "legal/third_party"),
                                                          encoding="utf-8")
    modules = set()
    for package in ("agent", "src"):
        for path in (source / package).rglob("*.py"):
            parts = list(path.relative_to(source).with_suffix("").parts)
            if parts[-1] == "__init__":
                parts.pop()
            name = ".".join(parts)
            if name != "src.utils.self_test" and not name.startswith("src.tools.train_icr"):
                modules.add(name)
    replace_constants(source / "src/utils/self_test.py", {"PACKAGED_MODULES": tuple(sorted(modules))})
    replace_constants(source / "agent/version.py", {"APP_VERSION": version})
    if mode == "test":
        public = {}
        for kind, constant in (("licence", "LICENCE_PUBLIC_KEYS"), ("release", "RELEASE_PUBLIC_KEYS")):
            fixture = json.loads((ROOT / f"tests/fixtures/licensing/keys_TEST_{kind}.json").read_text())
            public[constant] = {kid: value["public_raw_b64"] for kid, value in fixture.items()}
        replace_constants(source / "src/licensing/keys.py", public)
        replace_constants(source / "src/licensing/config.py", {
            "API_BASE": "http://127.0.0.1:18791", "SITE_BASE": "http://127.0.0.1:18790",
        })
    return bundle


def nuitka_arguments(source: Path, assets: Path, output: Path, report: Path, jobs: int):
    args = [
        sys.executable, "-m", "nuitka", "--mode=standalone", f"--jobs={jobs}",
        f"--main={source / 'CRATOR.py'}", f"--main={source / 'CRATORRunner.py'}",
        f"--output-dir={output}", f"--report={report}", "--assume-yes-for-downloads",
        "--enable-plugin=matplotlib", "--python-flag=isolated", "--python-flag=safe_path",
        "--macos-target-arch=arm64", f"--nofollow-import-to={EXCLUDED}", "--noinclude-data-files=reportlab/fonts/*",
    ]
    args += [f"--include-package={package}" for package in PACKAGES]
    args += [f"--include-module={module}" for module in MODULES]
    args += [f"--include-package-data={package}" for package in ("reportlab", "pypdfium2", "pypdfium2_raw", "certifi")]
    for name, destination in (("ui", "ui"), ("templates", "templates"), ("models", "src/generic/models"),
                              ("legal", "legal")):
        args.append(f"--include-data-dir={assets / name}=CRATOR_Files/{destination}")
    args.append(f"--include-data-files={assets / 'telemetry.v1.json'}=CRATOR_Files/licensing/schema/telemetry.v1.json")
    return args


# --------------------------------------------------------------------------- the .app

def info_plist(version: str, build_id: str, minimum: str) -> dict:
    usage = ("OMR CRATOR reads the scanned answer sheets in the folders you choose "
             "and saves the results where you choose.")
    return {
        "CFBundleDevelopmentRegion": "en", "CFBundleExecutable": APP_NAME, "CFBundleIconFile": "CRATOR",
        "CFBundleIdentifier": BUNDLE_ID, "CFBundleInfoDictionaryVersion": "6.0", "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME, "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version,
        "CFBundleVersion": version, "CRATORBuildID": build_id, "LSApplicationCategoryType": "public.app-category.education",
        "LSMinimumSystemVersion": minimum, "LSMultipleInstancesProhibited": True,
        "LSArchitecturePriority": ["arm64"], "NSHighResolutionCapable": True, "NSPrincipalClass": "NSApplication",
        "NSHumanReadableCopyright": f"© {datetime.now().year} {PUBLISHER}. All rights reserved.",
        "NSDesktopFolderUsageDescription": usage, "NSDocumentsFolderUsageDescription": usage,
        "NSDownloadsFolderUsageDescription": usage, "NSRemovableVolumesUsageDescription": usage,
        "NSNetworkVolumesUsageDescription": usage,
    }


def make_icon(target: Path, builder: Builder):
    with tempfile.TemporaryDirectory() as folder:
        iconset = Path(folder) / "CRATOR.iconset"
        iconset.mkdir()
        for size, name in ((16, "16x16"), (32, "16x16@2x"), (32, "32x32"), (64, "32x32@2x"), (128, "128x128"),
                           (256, "128x128@2x"), (256, "256x256"), (512, "256x256@2x"), (512, "512x512"),
                           (1024, "512x512@2x")):
            builder.run("icon", ["/usr/bin/sips", "-s", "format", "png", "-z", size, size, ROOT / "web/public/icon.png",
                                 "--out", iconset / f"icon_{name}.png"])
        builder.run("icon", ["/usr/bin/iconutil", "--convert", "icns", "--output", target, iconset])


def unsigned_digest(path: Path) -> str:
    """SHA-256 of a Mach-O file without its Apple signature (which embeds the file's own name)."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "copy"
        shutil.copyfile(path, copy)
        subprocess.run(["/usr/bin/codesign", "--remove-signature", str(copy)], capture_output=True)
        return sha256(copy)


def check_payload(payload: Path):
    """Release rules shared with Windows, plus the Mac layout."""
    for path in payload_files(payload):
        name = path.name.casefold()
        if (name == "gemini_config.json" or name.endswith((".onnx", ".py", ".pyc")) or "pyzbar" in name
                or "zbar" in name or name in (".ds_store",) or name.startswith("._")):
            raise ValueError(f"Forbidden release asset: {path.relative_to(payload)}")
    # Never ship a GPL video stack (the PyPI macOS OpenCV wheel links a GPL-3 FFmpeg build with
    # x264/x265: macos/release/build_opencv.sh builds OpenCV without it) or a test-only package.
    for path in payload.rglob("*"):
        name = path.name.casefold()
        if re.match(r"lib(av(codec|format|util|device|filter)|sw(scale|resample)|postproc|x26[45]|xvid|gnutls|"
                    r"unistring|gmp|nettle|hogweed|idn2|intl|fdk|lame|bluray)\b", name):
            raise ValueError(f"Forbidden native library (video/GPL stack): {path.relative_to(payload)}")
    dotted = [path.relative_to(payload) for path in payload.rglob("*") if path.is_dir() and "." in path.name]
    if dotted:  # codesign takes such folders inside Contents/MacOS for nested bundles and refuses the app
        raise ValueError(f"Folders with a dot in their name cannot be sealed: {dotted[:5]}")
    for top in ("scipy", "skimage", "pytest", "_pytest", "jsonschema", "httpx", "psutil", "pyzbar", "nuitka"):
        if (payload / top).exists():
            raise ValueError(f"Forbidden test or build package in the payload: {top}")
    models = list((payload / "CRATOR_Files/src/generic/models").rglob("*.onnx.enc"))
    if len(models) != 7:  # 5 ICR, PP-OCR, the correction check (ADR-065)
        raise ValueError(f"Seven encrypted models are required, found {len(models)}")
    for name in ("CRATOR", "CRATORRunner", "CRATOR_Files/ui/index.html", "CRATOR_Files/access/runtime/bin/java",
                 "CRATOR_Files/access/crator-access-export.jar", "CRATOR_Files/legal/THIRD_PARTY_NOTICES.txt"):
        if not (payload / name).is_file():
            raise ValueError(f"Missing payload file: {name}")
    if unsigned_digest(payload / "CRATOR") != unsigned_digest(payload / "CRATORRunner"):
        raise ValueError("CRATOR and CRATORRunner must be the same compiled program")


def sign_payload_files(payload: Path, identity: str, entitlements: dict):
    """Apple-sign every payload file before the inventory: Mach-O first (inside out), then data files.

    Always with the hardened runtime (ad-hoc too): it makes macOS ignore DYLD_INSERT_LIBRARIES and
    DYLD_LIBRARY_PATH, so no code can be injected into CRATOR at launch. Data files inside
    Contents/MacOS keep their signature in extended attributes (ditto keeps them).
    """
    files = [p for p in sorted(payload.rglob("*"), key=lambda p: -len(p.parts)) if p.is_file() and not p.is_symlink()]
    code = [p for p in files if mach_o(p)]
    data = [p for p in files if not mach_o(p)]
    java = payload / "CRATOR_Files/access/runtime"
    executables = {payload / "CRATOR", payload / "CRATORRunner"}
    libraries = [p for p in code if p not in executables and not p.is_relative_to(java / "bin")]
    codesign(libraries, identity, runtime=True)
    codesign([p for p in code if p.is_relative_to(java / "bin")], identity, runtime=True, entitlements=entitlements["java"])
    codesign(sorted(executables), identity, runtime=True,
             entitlements=entitlements["app-adhoc" if identity == "-" else "app"])
    codesign(data, identity)


def verify_app(app: Path, payload: Path, version: str, build_id: str, *, test_keys: bool) -> dict:
    result = subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError("codesign verification failed: " + result.stderr[-2000:])
    previous = os.environ.get("CRATOR_RELEASE_TEST_KEYS")
    if test_keys:
        os.environ["CRATOR_RELEASE_TEST_KEYS"] = "1"
    try:
        integrity = verify_payload(payload, version=version, build=build_id)
    finally:
        if previous is None:
            os.environ.pop("CRATOR_RELEASE_TEST_KEYS", None)
    if not integrity.ok:
        raise ValueError(f"Final payload failed integrity verification: {integrity.reason}")
    return {"codesign": "valid", "integrity": integrity.reason}


def tree_manifest(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): (p.stat().st_size, sha256(p))
            for p in root.rglob("*") if p.is_file() and not p.is_symlink()}


def finish(builder: Builder, state: dict, sign_inventory, sign_feed, *, notarize: bool = False):
    """Sign the inventory, Apple-sign launcher and bundle, verify, ZIP (ditto) and write the feed."""
    app = Path(state["app"])
    payload = app / "Contents/MacOS/payload"
    version, build_id, identity = state["version"], state["build"], state["identity"]
    test = state["mode"] == "test"
    with builder.step("09-sign-inventory-and-bundle"):
        inventory = payload / INTEGRITY_PATH
        sign_inventory(inventory)
        codesign([inventory, inventory.with_name(inventory.name + ".sig")], identity)
        codesign([app / "Contents/MacOS" / APP_NAME], identity, runtime=True,
                 entitlements=Path(state["entitlements"]["launcher"]))
        codesign([app], identity, runtime=True)
        json_file(builder.evidence / "verify-candidate.json",
                  verify_app(app, payload, version, build_id, test_keys=test))
    if notarize:
        with builder.step("10-notarize-staple"):
            profile = os.environ.get("CRATOR_NOTARY_PROFILE", "")
            if not profile:
                raise ValueError("Set CRATOR_NOTARY_PROFILE to a notarytool keychain profile")
            with tempfile.TemporaryDirectory() as folder:
                upload = Path(folder) / "notarize.zip"
                builder.run("ditto", ["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, upload])
                builder.run("notarytool", ["/usr/bin/xcrun", "notarytool", "submit", upload,
                                           "--keychain-profile", profile, "--wait"])
            builder.run("stapler", ["/usr/bin/xcrun", "stapler", "staple", app])
    with builder.step("11-zip-sha256-feed"):
        distribution = app.parent
        archive = distribution / f"CRATOR-{version}-{PLATFORM}.zip"
        archive.unlink(missing_ok=True)
        builder.run("ditto", ["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, archive])
        digest = sha256(archive)
        archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        alias = distribution / STABLE_ALIAS
        shutil.copyfile(archive, alias)
        # The extracted copy must be byte-identical, still validly signed and still pass the tamper check.
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), folder], check=True)
            extracted = Path(folder) / app.name
            if tree_manifest(extracted) != tree_manifest(app):
                raise ValueError("The extracted app differs from the built app")
            json_file(builder.evidence / "verify-extracted.json",
                      verify_app(extracted, extracted / "Contents/MacOS/payload", version, build_id, test_keys=test))
        release = make_release(state["kid"], version, state["date"], state["entitlement"],
                               "TEST BUILD: NEVER PUBLISH" if test else "CRATOR release", {PLATFORM: archive},
                               state.get("minVersion", "2.0.0"))
        published = state.get("published")
        if published:
            # Windows already published this version: keep its feed exactly and add the Mac asset.
            from macos.release.feed import with_mac_asset

            release = with_mac_asset(published, release["assets"][0])
        feed = builder.evidence / "feed"
        feed.mkdir(exist_ok=True)
        json_file(feed / "release.json", release)
        sign_feed(feed / "release.json")
        if not test:
            steps = [f"Release v{version} in SiddiumCore/CRATOR-releases:",
                     f"  upload {archive.name}, {STABLE_ALIAS} (identical bytes) and {archive.name}.sha256;",
                     f"  replace release.json and release.json.sig with {feed}/release.json and .sig."]
            (builder.evidence / "UPLOAD-STEPS.txt").write_text("\n".join(steps) + "\n", encoding="utf-8")
            print("\n".join(steps))
        json_file(builder.evidence / "artifact.json", {
            "mode": state["mode"], "version": version, "build": build_id, "app": str(app), "zip": str(archive),
            "alias": str(alias), "size": archive.stat().st_size, "sha256": digest, "neverPublish": test,
            "minimumMacOS": state["minimum"], "signing": "ad-hoc" if identity == "-" else identity,
            "python": sys.version.split()[0],
        })
        print(f"{'TEST: NEVER PUBLISH. ' if test else ''}{archive.name}: {archive.stat().st_size} bytes")
        print(f"SHA-256: {digest}")


# --------------------------------------------------------------------------- build / sign

def build(options):
    unsigned = options.unsigned
    mode = options.mode
    if mode == "production":
        production_preflight()
        legal_preflight()
        if not options.release_kid or options.release_kid.startswith("test-"):
            raise ValueError("Production requires a real release key id (rel-2026a)")
        if not unsigned and not options.release_key:
            raise ValueError("Production needs --release-key, or --unsigned to sign later")
    elif unsigned:
        raise ValueError("Only production builds can stop before signing")
    identity = os.environ.get("CRATOR_CODESIGN_IDENTITY", "-") or "-"
    if options.notarize and identity == "-":
        raise ValueError("Notarization needs a Developer ID identity (CRATOR_CODESIGN_IDENTITY)")
    version = options.version or constants(ROOT / "agent/version.py")["APP_VERSION"]
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise ValueError("Version must be strict major.minor.patch")
    now = datetime.now(timezone.utc)
    published = None
    if mode == "production":
        from macos.release.feed import published as published_feed

        published = published_feed(version)
        if published and published["entitlement"] != options.entitlement:
            raise ValueError(f"v{version} is published as {published['entitlement']}; build the same entitlement")
        if published and options.release_date and options.release_date != published["date"]:
            raise ValueError(f"v{version} was released on {published['date']}; the Mac build must carry that date")
    # One version has one release date on both platforms (paid-update coverage is checked against it).
    release_date = options.release_date or (published["date"] if published else now.date().isoformat())
    build_id = git_short_head() + "-" + now.strftime("%Y%m%dT%H%M%SZ")
    work = options.work.expanduser().resolve()
    if work.is_relative_to(ROOT) or ROOT.is_relative_to(work) or work.name != "CRATOR-nuitka":
        raise ValueError("Use an external folder named CRATOR-nuitka (it holds the staged model key)")
    work.mkdir(parents=True, exist_ok=True)
    evidence = DIST / f"{version}-{build_id}"
    builder = Builder(evidence)
    stage_root = work / "stage"
    source, assets = stage_root / "source", stage_root / "assets"
    output = work / "compiled"
    entitlements = {name: RELEASE / f"entitlements-{name}.plist" for name in ("app", "app-adhoc", "java", "launcher")}
    try:
        with builder.step("01-clean-staging"):
            for folder in (stage_root, output, work / "webstage"):
                if folder.exists():
                    if folder.resolve().parent != work:
                        raise ValueError("Unsafe staging cleanup target")
                    shutil.rmtree(folder)
            source.mkdir(parents=True)
            assets.mkdir()
        web_dist = ROOT / "web/dist"
        if not options.skip_web:
            with builder.step("02-web-build"):
                # `npm run build` (tsc -b, vite build) on a staged copy of web/ with the Mac text corrections;
                # the checkout's web/ and committed web/dist are never changed by a Mac build.
                # Outside stage_root: the model encryptor refuses any link there (node_modules is linked).
                web_root = work / "webstage"
                web_dist = web_root / "dist"
                staged_web = web_root / "web"
                builder.run("npm-ci", ["npm", "ci", "--no-audit", "--no-fund"], ROOT / "web")
                shutil.copytree(ROOT / "web", staged_web, ignore=shutil.ignore_patterns(
                    "node_modules", "dist", "*.tsbuildinfo", ".DS_Store"))
                (staged_web / "node_modules").symlink_to(ROOT / "web/node_modules", target_is_directory=True)
                corrections = apply_text_patches(web_root, ("web/",))
                json_file(evidence / "guide-check.json", guide_check(staged_web))
                builder.run("npm-build", ["npx", "--no-install", "tsc", "-b"], staged_web)
                builder.run("npm-build", ["npx", "--no-install", "vite", "build", "--outDir", web_dist,
                                          "--emptyOutDir"], staged_web)
                json_file(evidence / "web-build.json", {**web_build_report(web_dist), "macTextCorrections": corrections})
        with builder.step("03-stage-sources-resources"):
            bundle = stage(source, assets, builder, version, mode, web_dist)
            json_file(evidence / "notice-bundle.json", {"bundle": str(bundle.relative_to(ROOT))})
        with builder.step("04-write-staged-build-info"):
            write_build_info(["--licensing", "enforce", "--channel", "test" if mode == "test" else "stable",
                              "--build-id", build_id, "--release-date", release_date,
                              "--entitlement", options.entitlement, "--output", str(source / "src/build_info.py")])
            replace_constants(source / "src/build_info.py",
                              {"TEST_RELEASES_BASE": TEST_FEED if mode == "test" else None})
        with builder.step("05-encrypt-staged-models"):
            model_key = encrypt_models(assets / "models", stage_root, build_id)
            # In-process injection keeps the key out of argv, logs and the checkout.
            replace_constants(source / "src/build_info.py", {"MODEL_KEY": model_key})
            del model_key
        with builder.step("06-nuitka-compile"):
            jobs = options.jobs or max(1, (os.cpu_count() or 2) - 1)
            env = dict(os.environ, MPLBACKEND="Agg", NUITKA_CACHE_DIR=str(work / "cache"),
                       PYTHONDONTWRITEBYTECODE="1")
            args = nuitka_arguments(source, assets, output, evidence / "compilation-report.xml", jobs)
            json_file(evidence / "compile-command.json", {"argv": [str(a) for a in args], "nice": 10, "jobs": jobs})
            builder.run("nuitka", args, source, nice=True, env=env)
            # Nuitka only warns when it cannot compile a module; for CRATOR's own code that is fatal.
            log = (evidence / "nuitka.log").read_text(encoding="utf-8", errors="replace")
            dropped = re.findall(r"Cannot follow import to module '((?:agent|src|main|macos)\b[^']*)' because of '([^']+)'", log)
            if dropped:
                raise ValueError("Nuitka left out CRATOR modules: " + ", ".join(f"{m} ({why})" for m, why in dropped))
        with builder.step("07-java-runtime"):
            runtime, jar = java_runtime(work / "java", builder)
        with builder.step("08-assemble-app"):
            staging = DIST / ".staging"
            if staging.exists():
                shutil.rmtree(staging)
            app = staging / f"{APP_NAME}.app"
            payload = app / "Contents/MacOS/payload"
            (app / "Contents/Resources").mkdir(parents=True)
            shutil.copytree(output / "CRATOR.dist", payload, symlinks=True)
            (payload / "CRATOR.bin").rename(payload / "CRATOR")
            shutil.copyfile(payload / "CRATOR", payload / "CRATORRunner")
            os.chmod(payload / "CRATORRunner", 0o755)
            # Nuitka's data selection omits some upstream notices; deliver the exact reviewed bundle.
            shutil.copytree(assets / "legal", payload / "CRATOR_Files/legal", dirs_exist_ok=True)
            # The runtime's legal/ folder is not read by Java; its texts ship in the notices bundle
            # (and its module-named folders such as java.base would break the app's seal).
            shutil.copytree(runtime, payload / "CRATOR_Files/access/runtime", symlinks=False,
                            ignore=lambda folder, names: ["legal"] if Path(folder) == runtime else [])
            shutil.copyfile(jar, payload / "CRATOR_Files/access/crator-access-export.jar")
            for path in payload.rglob("*"):
                if path.is_symlink():
                    raise ValueError(f"The payload must not contain links: {path.relative_to(payload)}")
                if path.name == ".DS_Store" or path.name.startswith("._"):
                    path.unlink()
            # Uniform permissions: some copied files are read-only (the JDK's legal notices), which stops
            # codesign attaching their signatures and makes the app awkward to replace or delete.
            for path in [payload, *payload.rglob("*")]:
                if path.is_dir():
                    path.chmod(0o755)
                elif path.is_file():
                    path.chmod(0o755 if (mach_o(path) and os.access(path, os.X_OK)) or path.suffix in ("", ".sh") and os.access(path, os.X_OK) else 0o644)
            if mode == "test":
                (payload / "CRATOR_Files/TEST_BUILD_NEVER_PUBLISH.txt").write_text("TEST BUILD: NEVER PUBLISH\n")
            check_payload(payload)
            minimum = minimum_macos([p for p in payload.rglob("*") if p.is_file() and mach_o(p)])
            builder.run("launcher", ["/usr/bin/clang", "-fobjc-arc", "-O2", "-Wall", "-Werror", "-arch", "arm64",
                                     f"-mmacosx-version-min={minimum}", "-framework", "Cocoa",
                                     RELEASE / "launcher/OMRCrator.m", "-o", app / "Contents/MacOS" / APP_NAME])
            with (app / "Contents/Info.plist").open("wb") as handle:
                plistlib.dump(info_plist(version, build_id, minimum), handle)
            (app / "Contents/PkgInfo").write_text("APPL????", encoding="ascii")
            make_icon(app / "Contents/Resources/CRATOR.icns", builder)
            json_file(evidence / "minimum-macos.json", {"minimum": minimum})
        with builder.step("08b-notices-and-compiled-code-gates"):
            from macos.release.notices_mac import check_distribution_notices

            check_distribution_notices(payload, evidence / "compilation-report.xml", evidence,
                                       refresh=options.refresh_notices, java_legal=runtime / "legal")
        with builder.step("08c-apple-sign-payload-and-inventory"):
            sign_payload_files(payload, identity, entitlements)
            kid = "test-rel-a" if mode == "test" else options.release_kid
            build_integrity(payload, version, build_id, kid)
        final = evidence / f"{APP_NAME}.app"  # each build keeps its own app next to its evidence
        if final.exists():
            shutil.rmtree(final)
        app.rename(final)
        shutil.rmtree(staging, ignore_errors=True)
        state = {"mode": mode, "version": version, "build": build_id, "date": release_date,
                 "entitlement": options.entitlement, "kid": kid, "app": str(final), "identity": identity,
                 "minimum": minimum, "entitlements": {k: str(v) for k, v in entitlements.items()},
                 "published": published, "minVersion": published["minVersion"] if published else "2.0.0"}
        if unsigned:
            json_file(evidence / PENDING, state)
            print(f"Unsigned production build ready. Sign it with:\n  macos/release/sign_release.sh {evidence / PENDING}")
            return
        if mode == "test":
            finish(builder, state, test_sign, test_sign)  # stays in its own folder: never a "latest" release
        else:
            from macos.release.owner_signing import open_release_key

            signer = open_release_key(Path(options.release_key))
            finish(builder, state, signer, signer, notarize=options.notarize)
            publish_latest(final)
    finally:
        (source / "src/build_info.py").unlink(missing_ok=True)


def publish_latest(app: Path):
    """macos/dist/OMR CRATOR.app and the two ZIP names always show the newest signed production build."""
    for name in (f"{APP_NAME}.app",):
        target = DIST / name
        if target.exists():
            shutil.rmtree(target)
        subprocess.run(["/usr/bin/ditto", str(app), str(target)], check=True)
    for archive in app.parent.glob("*.zip*"):
        shutil.copyfile(archive, DIST / archive.name)


def sign_pending(pending: Path, release_key: Path, *, notarize=False):
    from macos.release.owner_signing import open_release_key

    pending = pending.resolve()
    state = json.loads(pending.read_text(encoding="utf-8"))
    production_preflight()
    if state["mode"] != "production" or state["kid"].startswith("test-"):
        raise ValueError("Only an unsigned production build can be signed")
    # The Apple identity is fixed when the payload is signed (build step 08c); it cannot change here.
    requested = os.environ.get("CRATOR_CODESIGN_IDENTITY", "") or state["identity"]
    if requested != state["identity"]:
        raise ValueError(f"This build was Apple-signed with {state['identity']!r} at build time; "
                         "set CRATOR_CODESIGN_IDENTITY when running build.sh, not when signing")
    if notarize and state["identity"] == "-":
        raise ValueError("Notarization needs a build made with a Developer ID identity (CRATOR_CODESIGN_IDENTITY)")
    app = Path(state["app"])
    if app.parent != pending.parent or not app.is_relative_to(DIST.resolve()):
        raise ValueError("The pending build must be this checkout's macos/dist build")
    signer = open_release_key(release_key)
    builder = Builder(pending.parent, "sign-timings.json")
    finish(builder, state, signer, signer, notarize=notarize)
    publish_latest(app)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("test", "production"))
    parser.add_argument("--entitlement", choices=("free", "paid"))
    parser.add_argument("--version")
    parser.add_argument("--release-date", help="YYYY-MM-DD; defaults to today (UTC)")
    parser.add_argument("--work", type=Path, default=Path.home() / "Library/Caches/CRATOR-nuitka")
    parser.add_argument("--jobs", type=int)
    parser.add_argument("--release-key", type=Path)
    parser.add_argument("--release-kid", default="rel-2026a")
    parser.add_argument("--unsigned", action="store_true", help="Production: stop before the release-key signature")
    parser.add_argument("--sign", type=Path, metavar="PENDING_JSON", help="Sign and package an --unsigned build")
    parser.add_argument("--notarize", action="store_true", help="Notarize and staple (Developer ID builds only)")
    parser.add_argument("--skip-web", action="store_true", help="Use the committed web/dist (no npm ci/build)")
    parser.add_argument("--refresh-notices", action="store_true",
                        help="Rewrite macos/release/legal_third_party from this build (review the diff)")
    options = parser.parse_args(argv)
    try:
        if options.sign:
            if not options.release_key:
                parser.error("--sign needs --release-key")
            sign_pending(options.sign, options.release_key, notarize=options.notarize)
        else:
            if not (options.mode and options.entitlement):
                parser.error("--mode and --entitlement are required")
            build(options)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
