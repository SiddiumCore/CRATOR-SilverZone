"""Timed, isolated Windows standalone release builder. Never print model keys.

Production can be split so the long compile runs unattended and the owner signs afterwards:
`--unsigned` stops before signing and writes pending-signature.json in the evidence folder;
`--sign <that file>` asks for the passphrase once, then signs, packages and (optionally) builds the installer. A passphrase
saved in the user environment variable CRATOR_Signing is used without asking (the owner, 9 December 2026: signing while
he sleeps); one that does not open the key stops the signing at once.
"""

import argparse
import ast
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from licensing.tools.build_integrity import build_integrity
from licensing.tools.encrypt_models import encrypt_models
from licensing.tools.sign_release import make_release, sign_manifest
from src.licensing.envelope import b64url
from src.licensing.integrity import INTEGRITY_PATH, hash_file, payload_files, verify_payload
from src.release_paths import audit_zip_paths
from tools.write_build_info import main as write_build_info
from tools.notices.build_notices import Mapper, Payload, check_complete, compact_bundle, readable_bundle, write_json
from tools.notices.gates import check_compiled, check_fonts

TEST_FEED = "http://127.0.0.1:18790/releases"
PENDING = "pending-signature.json"
DEPENDENCY_WALKER_SHA256 = "35db68a613874a2e8c1422eb0ea7861f825fc71717d46dabf1f249ce9634b4f1"
EXCLUDED = (
    "pyzbar,barcode_utils,cupy,cupyx,scipy,skimage,sklearn,tensorflow,torch,torchaudio,torchvision,"
    "transformers,IPython,jupyter,notebook,pytest,src.tools.train_icr,onnxruntime.tools,"
    "onnxruntime.quantization,onnxruntime.transformers"
)
PACKAGES = (
    "agent", "src.engine", "src.generic", "src.design", "src.scoring", "src.drawer", "src.utils",
    "src.licensing", "onnxruntime.capi", "reportlab.graphics.barcode", "xlsxwriter", "openpyxl",
    "fastapi", "starlette", "uvicorn", "win32com.client", "cryptography",
)
MODULES = (
    "main", "zxingcpp", "matplotlib.backends.backend_agg", "pythoncom", "pywintypes", "win32timezone",
    "win32cred", "win32crypt", "win32job", "win32process", "win32event",
)
# CRATOR's own Nuitka package configuration: onnxruntime-directml's DirectML.dll beside the runtime (ADR-059).
PACKAGE_CONFIG = ROOT / "build/nuitka/crator.nuitka-package.config.yml"
DIRECTML = "onnxruntime/capi/DirectML.dll"


def constants(path):
    result = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    try:
                        result[target.id] = ast.literal_eval(node.value)
                    except (ValueError, TypeError):
                        pass
    return result


def production_preflight():
    from urllib.parse import urlparse

    keys = constants(ROOT / "src/licensing/keys.py")
    for name in ("LICENCE_PUBLIC_KEYS", "RELEASE_PUBLIC_KEYS"):
        group = keys.get(name)
        if not isinstance(group, dict) or not group:
            raise ValueError("Production build refused: real licence and release public keys have not been provisioned.")
        for kid, public in group.items():
            if kid.startswith("test-") or len(base64.b64decode(public, validate=True)) != 32:
                raise ValueError("Production build refused: TEST or invalid public key.")
    endpoints = constants(ROOT / "src/licensing/config.py")
    for name in ("API_BASE", "SITE_BASE"):
        url = urlparse(endpoints.get(name) or "")
        if url.scheme != "https" or not url.hostname or url.hostname in ("localhost", "127.0.0.1"):
            raise ValueError("Production build refused: real HTTPS API_BASE and SITE_BASE have not been provisioned.")
        if url.hostname.endswith((".test", ".invalid", "example.com", "example.invalid")):
            raise ValueError("Production build refused: placeholder service address.")


def legal_preflight(root=ROOT):
    """The app shows these texts at first run: each must match the shared copy and every {{NAME}} needs a value."""
    values = json.loads((root / "web/src/legal/values.json").read_text(encoding="utf-8"))
    needed = set()
    for name in ("terms", "privacy", "refund", "contact"):
        shared = (root / "legal" / f"{name}.md").read_text(encoding="utf-8")
        if (root / "web/src/legal" / f"{name}.md").read_text(encoding="utf-8") != shared:
            raise ValueError(f"Production build refused: web/src/legal/{name}.md differs from legal/{name}.md "
                             "(run node tools/sync_legal.mjs).")
        needed.update(re.findall(r"\{\{([A-Z0-9_]+)\}\}", shared))
    missing = sorted(name for name in needed if not str(values.get(name, "")).strip() or "{{" in str(values[name]))
    if missing:
        raise ValueError("Production build refused: the app's legal texts still need " + ", ".join(missing)
                         + " (fill website/config.json, then run node tools/sync_legal.mjs).")


def json_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def replace_constants(path, values):
    """Replace each whole top-level assignment ``NAME = ...`` with ``NAME = repr(value)``.

    The statement's full span is replaced, so a multi-line value (the key tables of src/licensing/keys.py) cannot
    leave its continuation lines behind; a line-based rewrite did, and Nuitka then silently left the module out of
    TEST builds (FINDINGS F12). The staged module must still parse.
    """
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    spans = {}
    for node in ast.parse(source).body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        for target in targets:
            if isinstance(target, ast.Name) and target.id in values:
                if target.id in spans:
                    raise ValueError(f"Expected one staged {target.id} constant")
                spans[target.id] = (node.lineno, node.end_lineno)
    for name in values:
        if name not in spans:
            raise ValueError(f"Expected one staged {name} constant")
    for name, (first, last) in sorted(spans.items(), key=lambda item: -item[1][0]):
        lines[first - 1:last] = [f"{name} = {values[name]!r}\n"]
    text = "".join(lines)
    ast.parse(text)
    path.write_text(text, encoding="utf-8", newline="\n")


def dropped_modules(log):
    """CRATOR modules Nuitka could not compile: it only warns, which for CRATOR's own code is fatal."""
    excluded = tuple(EXCLUDED.split(","))
    found = re.findall(r"Cannot follow import to module '((?:agent|src|main)\b[^']*)' because of '([^']+)'", log)
    return [(module, why) for module, why in found if not module.startswith(excluded)]


def stage(source, assets, *, notice_prefix="CRATOR_Files/legal/third_party"):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    for name in names:
        path = Path(name)
        if name == "main.py" or (path.parts and path.parts[0] in ("agent", "src") and path.suffix == ".py"):
            target = source / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)
    for name, entry in (("crator", "agent.run_server"), ("cratorrunner", "main")):
        (source / f"{name}.py").write_text(
            'if __name__ == "__main__":\n    import multiprocessing\n    multiprocessing.freeze_support()\n'
            f"    from {entry} import main\n    main()\n", encoding="utf-8", newline="\n",
        )
    for origin, target in (
        (ROOT / "web/dist", assets / "ui"), (ROOT / "templates", assets / "templates"),
        (ROOT / "src/generic/models", assets / "models"), (ROOT / "legal", assets / "legal"),
    ):
        shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "gemini_config.json"))
    shutil.copyfile(ROOT / "licensing/schema/telemetry.v1.json", assets / "telemetry.v1.json")
    shutil.rmtree(assets / "legal/third_party")
    compact_bundle(ROOT / "legal/third_party", assets / "legal/third_party", notice_prefix)
    (assets / "legal/THIRD_PARTY_NOTICES.txt").write_text(
        readable_bundle(assets / "legal/third_party"), encoding="utf-8", newline="\n",
    )
    (source / "web/public").mkdir(parents=True)
    shutil.copyfile(ROOT / "web/public/icon.ico", source / "web/public/icon.ico")


def nuitka_arguments(source, assets, output, report, version, build):
    args = [
        sys.executable, "-m", "nuitka", "--mode=standalone", "--msvc=latest", "--jobs=12",
        f"--main={source / 'crator.py'}", f"--main={source / 'cratorrunner.py'}",
        f"--output-dir={output}", f"--report={report}", "--force-dll-dependency-cache-update",
        "--enable-plugin=matplotlib", "--disable-plugin=upx", "--windows-console-mode=force",
        "--include-windows-runtime-dlls=yes", "--company-name=Eleway", "--product-name=CRATOR",
        f"--file-version={version}.0", f"--product-version={version}.0",
        f"--file-description=CRATOR {version} {build}", "--python-flag=isolated", "--python-flag=safe_path",
        "--noinclude-dlls=*opencv_videoio_ffmpeg*.dll", f"--nofollow-import-to={EXCLUDED}",
        "--noinclude-data-files=reportlab/fonts/*",
        f"--windows-icon-from-ico={source / 'web/public/icon.ico'}",
        f"--user-package-configuration-file={PACKAGE_CONFIG}",
    ]
    args += [f"--include-package={package}" for package in PACKAGES]
    args += [f"--include-module={module}" for module in MODULES]
    args += [f"--include-package-data={package}" for package in ("reportlab", "pypdfium2", "pypdfium2_raw")]
    for name, destination in (
        ("ui", "ui"), ("templates", "templates"), ("models", "src/generic/models"), ("legal", "legal"),
    ):
        args.append(f"--include-data-dir={assets / name}=CRATOR_Files/{destination}")
    args.append(f"--include-data-files={assets / 'telemetry.v1.json'}=CRATOR_Files/licensing/schema/telemetry.v1.json")
    return args


def test_sign(path, kid="test-rel-a"):
    from cryptography.hazmat.primitives.serialization import load_der_private_key

    fixture = json.loads((ROOT / "tests/fixtures/licensing/keys_TEST_release.json").read_text())
    private = load_der_private_key(base64.b64decode(fixture[kid]["private_pkcs8_b64"]), None)
    path.with_name(path.name + ".sig").write_text(b64url(private.sign(path.read_bytes())) + "\n", encoding="ascii")


def check_payload(payload):
    for path in payload_files(payload):
        name = path.name.casefold()
        if (name == "gemini_config.json" or name.endswith((".onnx", ".py", ".pyc")) or "pyzbar" in name
                or "zbar" in name or "opencv_videoio_ffmpeg" in name):
            raise ValueError(f"Forbidden release asset: {path.relative_to(payload)}")
    models = list((payload / "CRATOR_Files/src/generic/models").rglob("*.onnx.enc"))
    if len(models) != 7 or not (payload / "ffi-8.dll").is_file():  # 5 ICR, PP-OCR, the correction check (ADR-065)
        raise ValueError("Seven encrypted models and conda's ffi-8.dll are required")
    check_directml(payload)


def check_directml(payload, site=None):
    """The graphics-card part (ADR-059): onnxruntime-directml's DirectML.dll beside onnxruntime's extension module, the
    very file of the build environment. The runtime loads it from its own folder; without it Windows' own copy in
    System32 (another version), or none, would be used, and a copy without it reads on the processor only. Every other
    DirectML.dll in the payload must be that same file."""
    site = Path(site) if site is not None else Path(sys.prefix) / "Lib/site-packages"
    expected = site / DIRECTML
    if not expected.is_file():
        raise ValueError(f"The build environment has no {DIRECTML}: install onnxruntime-directml (make_build_env.ps1 -Update)")
    shipped = payload / DIRECTML
    if not shipped.is_file() or not (shipped.parent / "onnxruntime_pybind11_state.pyd").is_file():
        raise ValueError(f"{DIRECTML} is missing beside onnxruntime's extension module in the payload")
    digest = hash_file(expected)
    for path in payload.rglob("*"):
        if path.name.casefold() == "directml.dll" and hash_file(path) != digest:
            raise ValueError(f"{path.relative_to(payload).as_posix()} is not the build environment's DirectML.dll")


def check_distribution_notices(payload, report, evidence):
    """Offline gates run before signing; refreshing committed notices is a separate action."""
    inventory = Payload(payload)
    try:
        compiled = check_compiled(report, inventory.original)
        mapper = Mapper(Path(sys.prefix), report).map(inventory)
        write_json(evidence / "notice-mapping.json", {
            "components": mapper.index(), "unmapped": mapper.unmapped, "compiled": compiled,
        })
        check_fonts(inventory.original, mapper.fonts)
        check_complete(mapper, ROOT / "legal/third_party")
        # Check the delivered copy as well as the reviewed source copy.
        check_complete(mapper, payload / "CRATOR_Files/legal/third_party")
    finally:
        inventory.close()


def check_dependency_cache(work):
    folder = work / "cache/downloads/depends/x86_64"
    archive = folder / "depends22_x64.zip"
    if not archive.is_file() or hash_file(archive) != DEPENDENCY_WALKER_SHA256:
        raise ValueError("Seed the pinned Dependency Walker cache from the successful local proof; downloads are disabled.")
    with zipfile.ZipFile(archive) as package:
        for name in ("depends.exe", "depends.dll"):
            helper = folder / name
            expected = hashlib.sha256(package.read(name)).hexdigest()
            if not helper.is_file() or hash_file(helper) != expected:
                raise ValueError("The cached Dependency Walker helper differs from its pinned archive")


class Builder:
    def __init__(self, evidence, timings="build-timings.json"):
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
            record["seconds"] = time.perf_counter() - start
            self.steps.append(record)
            json_file(self.evidence / self.timings, self.steps)
            print(f"{name}: {'passed' if record['ok'] else 'FAILED'} in {record['seconds']:.2f} s", flush=True)

    def run(self, name, args, cwd=ROOT, *, compile=False):
        flags = subprocess.CREATE_NO_WINDOW
        if compile:
            flags |= subprocess.BELOW_NORMAL_PRIORITY_CLASS
        with (self.evidence / f"{name}.log").open("wb") as log:
            subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                           check=True, creationflags=flags)


def package_release(builder, state, mode, sign_feed, *, installer=False):
    """ZIP, SHA-256, fresh-install pointers, the signed release feed and the optional installer."""
    version, build_id, reference = state["version"], state["build"], state["reference"]
    package = Path(state["package"])
    distribution = package.parent
    evidence = builder.evidence
    with builder.step("08-zip-sha256-fresh-pointer"):
        archive = distribution / f"CRATOR-{version}-win-x64.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zip_file:
            for path in sorted(package.rglob("*")):
                if path.is_file() and path.suffix not in (".obj", ".lib", ".exp"):
                    zip_file.write(path, path.relative_to(package).as_posix())
        paths = audit_zip_paths(archive)
        json_file(evidence / "zip-paths.json", paths)
        print(f"Longest ZIP file ({paths['longestFileCharacters']}): {paths['longestFile']}")
        print(f"Longest ZIP directory ({paths['longestDirectoryCharacters']}): {paths['longestDirectory']}")
        digest = hash_file(archive)
        archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
        json_file(package / "current.json", {"active": reference, "previous": reference})
        json_file(distribution / f"current-{version}.json", {"active": reference, "previous": reference})
        release = make_release(state["kid"], version, state["date"], state["entitlement"],
                               "TEST BUILD: NEVER PUBLISH" if mode == "test" else "CRATOR release",
                               {"win-x64": archive}, "2.0.0")
        json_file(evidence / "release.json", release)
        sign_feed(evidence / "release.json")
        json_file(evidence / "artifact.json", {
            "mode": mode, "version": version, "build": build_id, "zip": str(archive),
            "size": archive.stat().st_size, "sha256": digest, "payload": str(package / reference),
            "neverPublish": mode == "test", "pythonBuild": "3.10.22 hc20f281_0_cpython",
        })
        print(f"{'TEST: NEVER PUBLISH. ' if mode == 'test' else ''}{archive.name}: {archive.stat().st_size} bytes")
        print(f"SHA-256: {digest}")
    if installer:
        with builder.step("09-installer"):
            arguments = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                         str(ROOT / "build/installer/build_installer.ps1"), "-Package", str(package)]
            if mode == "test":
                arguments.append("-Test")
            if os.environ.get("CRATOR_PUBLISHER"):
                arguments += ["-Publisher", os.environ["CRATOR_PUBLISHER"]]
            builder.run("installer", arguments)


# The release key's passphrase, saved by the owner as a Windows user environment variable so a release can be signed while
# he sleeps (9 December 2026). Its value is never printed, logged or stored by CRATOR's tools.
SIGNING_VARIABLE = "CRATOR_Signing"


def user_environment(name):
    """A variable of the Windows user's environment (HKCU\\Environment, as saved), or None. A process started before the
    variable was saved does not have it in its own environment."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            value, _kind = winreg.QueryValueEx(key, name)
    except OSError:
        return None
    return value if isinstance(value, str) and value else None


def saved_passphrases(name=SIGNING_VARIABLE):
    """The saved passphrase as this process has it, then as the user's environment holds it (different only when the
    process started before it was saved, or Windows expanded a % in it): the distinct non-empty values, in that order."""
    found = []
    for value in (os.environ.get(name), user_environment(name)):
        if value and value not in found:
            found.append(value)
    return found


def release_passphrase(key_bytes, *, saved=saved_passphrases, ask=getpass.getpass):
    """The passphrase that opens the release key. A saved one (``SIGNING_VARIABLE``) is used without asking; when none
    opens the key, signing stops at once with a clear message (an unattended release must never wait at a prompt).
    Without a saved one it is asked, up to three times, as before."""
    from cryptography.hazmat.primitives import serialization

    def opens(value):
        try:
            serialization.load_pem_private_key(key_bytes, value.encode("utf-8"))
            return True
        except (ValueError, TypeError):
            return False

    candidates = saved()
    if candidates:
        for value in candidates:
            if opens(value):
                print(f"Using the release-key passphrase saved in the environment variable {SIGNING_VARIABLE}.", flush=True)
                return value
        raise ValueError(f"The passphrase saved in the environment variable {SIGNING_VARIABLE} does not open the release key. "
                         "Nothing was signed. Correct the variable (or remove it to be asked), then sign again.")
    for _ in range(3):
        passphrase = ask("Release-key passphrase (hidden while you type or paste): ")
        if opens(passphrase):
            return passphrase
        print("That passphrase does not open the release key. Try again.", flush=True)
    raise ValueError("The release key could not be opened with that passphrase")


def sign_pending(pending, release_key, *, installer=False):
    """Sign an --unsigned production build: the passphrase (saved in ``SIGNING_VARIABLE``, else asked once) opens the key
    for both signatures."""
    pending = pending.resolve()
    state = json.loads(pending.read_text(encoding="utf-8"))
    production_preflight()
    if state["kid"].startswith("test-"):
        raise ValueError("Only an unsigned production build can be signed")
    package = Path(state["package"])
    if package.parent != (ROOT / "dist/nuitka").resolve():
        raise ValueError("The pending build must be this checkout's dist/nuitka package")
    payload = package / state["reference"]
    key_bytes = release_key.read_bytes()
    passphrase = release_passphrase(key_bytes)
    ask = lambda _prompt: passphrase  # noqa: E731
    builder = Builder(pending.parent, "sign-timings.json")
    with builder.step("07b-sign-verify"):
        sign_manifest(payload / INTEGRITY_PATH, release_key, get_passphrase=ask)
        if not verify_payload(payload, version=state["version"], build=state["build"]).ok:
            raise ValueError("Final payload failed integrity verification")
    package_release(builder, state, "production", lambda path: sign_manifest(path, release_key, get_passphrase=ask),
                    installer=installer)


LAUNCHER_LOCK = ROOT / "build/launcher/launcher.lock.json"
FROZEN_LAUNCHER = ROOT / "build/launcher/frozen/CRATOR.exe"
LAUNCHER_SOURCES = ("build/launcher/crator_launcher.c", "build/launcher/build_launcher.ps1",
                    "build/launcher/crator_launcher.rc", "build/launcher/crator.ico")


def launcher_sources(root=ROOT):
    """SHA-256 of each launcher source file with CRLF read as LF, so a checkout with other
    line-ending settings does not look like a launcher change. The icon (crator.ico) is a source
    too (a new icon changes the launcher binary); it is binary, so its bytes are hashed as they are."""
    def digest(name):
        data = (root / name).read_bytes()
        return hashlib.sha256(data if name.endswith(".ico") else data.replace(b"\r\n", b"\n")).hexdigest()
    return {name: digest(name) for name in LAUNCHER_SOURCES}


def place_launcher(builder, target, *, mode, version, new_launcher=False):
    """Put the frozen launcher (root CRATOR.exe) at ``target``; return its SHA-256.

    Every installed copy compares an in-app update's launcher hash with its own and asks for the
    installer when they differ, so the launcher must stay byte-identical from release to release
    (inspection U5, 24 Oct 2026). build/launcher/launcher.lock.json (committed) pins the shipped
    binary and the source it was built from. The binary is kept in build/launcher/frozen/ (not
    committed: builds are not committed) and reused while the source is unchanged, so a newer
    compiler can no longer change it. A production build stops when the launcher would change,
    unless --new-launcher says the change is intended.
    """
    lock = json.loads(LAUNCHER_LOCK.read_text(encoding="utf-8"))
    pinned, sources = lock["sha256"], launcher_sources()
    source_changed = sources != lock["sources"]
    if source_changed and not new_launcher:
        problem = ("The launcher source (" + ", ".join(sorted(name for name in sources if sources[name] != lock["sources"].get(name)))
                   + f") changed since the frozen launcher of {lock['since']}. Every installed copy would download "
                   "this update and then be told to install from the website. Ship the change on purpose with "
                   "-NewLauncher (installed copies then need the installer once), or undo the source change.")
        if mode == "production":
            raise ValueError(problem)
        print("WARNING: " + problem, file=sys.stderr)  # a test build is never published
    if not source_changed and not new_launcher and FROZEN_LAUNCHER.is_file() and hash_file(FROZEN_LAUNCHER) == pinned:
        shutil.copyfile(FROZEN_LAUNCHER, target)
        return pinned
    builder.run("launcher", ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                             str(ROOT / "build/launcher/build_launcher.ps1"), "-Output", str(target)])
    actual = hash_file(target)
    if new_launcher:
        FROZEN_LAUNCHER.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, FROZEN_LAUNCHER)
        if actual != pinned or source_changed:
            json_file(LAUNCHER_LOCK, {
                "sha256": actual, "sources": sources, "since": version,
                "note": "The root CRATOR.exe launcher every release ships, and the source it was built from "
                        "(tools/nuitka/release_build.py place_launcher). Change it only on purpose: installed "
                        "copies then need the installer once.",
            })
            print(f"NEW LAUNCHER {actual}: installed copies of earlier versions must use the installer once "
                  f"(their in-app update stops at the launcher check). {LAUNCHER_LOCK} was updated: commit it.",
                  file=sys.stderr)
        return actual
    if source_changed:
        return actual  # test build only (production stopped above)
    if actual == pinned:
        FROZEN_LAUNCHER.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, FROZEN_LAUNCHER)
        return actual
    problem = (f"The launcher (CRATOR.exe) built now differs from the frozen one ({actual[:12]} instead of "
               f"{pinned[:12]}), although its source is unchanged: the compiler changed. Every installed copy "
               "would download this update and then be told to install from the website. Copy CRATOR.exe from "
               f"the root of the last published Windows ZIP to {FROZEN_LAUNCHER} and build again (or ship a new "
               "launcher on purpose with -NewLauncher).")
    if mode == "production":
        raise ValueError(problem)
    print("WARNING: " + problem, file=sys.stderr)
    return actual


def build(options):
    unsigned = getattr(options, "unsigned", False)
    if options.mode == "production":
        production_preflight()
        legal_preflight()
        if not options.release_kid or options.release_kid.startswith("test-"):
            raise ValueError("Production requires a real release key id")
        if not options.release_key and not unsigned:
            options.release_key = Path(input("Encrypted release-key file: ").strip())
    elif unsigned:
        raise ValueError("Only production builds can stop before signing")
    version = options.version or constants(ROOT / "agent/version.py")["APP_VERSION"]
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise ValueError("Version must be strict major.minor.patch")
    now = datetime.now(timezone.utc)
    sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    build_id = sha + "-" + now.strftime("%Y%m%dT%H%M%SZ")
    work = options.work.resolve()
    if work.is_relative_to(ROOT) or ROOT.is_relative_to(work) or work.name != "CRATOR-nuitka":
        raise ValueError("Use an external dedicated folder named CRATOR-nuitka for staged secrets and short paths")
    work.mkdir(parents=True, exist_ok=True)
    evidence = options.evidence or ROOT / "dist/nuitka" / (version + "-" + build_id)
    builder = Builder(evidence)
    stage_root = work / "stage"
    source, assets = stage_root / "source", stage_root / "assets"
    output = work / "compiled"
    distribution = ROOT / "dist/nuitka"
    package = distribution / f"package-{version}"
    mapped = False
    try:
        with builder.step("01-clean-staging"):
            for folder in (stage_root, package):
                if folder.exists():
                    if folder.resolve().parent not in (work, distribution.resolve()):
                        raise ValueError("Unsafe staging cleanup target")
                    shutil.rmtree(folder)
            source.mkdir(parents=True)
            assets.mkdir()
        with builder.step("02-web-build"):
            npm = shutil.which("npm.cmd")
            builder.run("npm-ci", [npm, "ci", "--no-audit", "--no-fund"], ROOT / "web")
            builder.run("npm-build", [npm, "run", "build"], ROOT / "web")
        with builder.step("03-stage-sources-resources"):
            stage(source, assets, notice_prefix=f"versions/{version}-{build_id}/CRATOR_Files/legal/third_party")
            modules = set()
            for package_name in PACKAGES:
                if not package_name.startswith(("src.", "agent")):
                    continue
                for path in (source / package_name.replace(".", "/")).rglob("*.py"):
                    parts = list(path.relative_to(source).with_suffix("").parts)
                    if parts[-1] == "__init__":
                        parts.pop()
                    module = ".".join(parts)
                    if module != "src.utils.self_test":
                        modules.add(module)
            replace_constants(source / "src/utils/self_test.py", {"PACKAGED_MODULES": tuple(sorted(modules))})
            replace_constants(source / "agent/version.py", {"APP_VERSION": version})
            if options.mode == "test":
                public = {}
                for kind, constant in (("licence", "LICENCE_PUBLIC_KEYS"), ("release", "RELEASE_PUBLIC_KEYS")):
                    fixture = json.loads((ROOT / f"tests/fixtures/licensing/keys_TEST_{kind}.json").read_text())
                    public[constant] = {kid: value["public_raw_b64"] for kid, value in fixture.items()}
                replace_constants(source / "src/licensing/keys.py", public)
                replace_constants(source / "src/licensing/config.py", {
                    "API_BASE": "http://127.0.0.1:18791", "SITE_BASE": "http://127.0.0.1:18790",
                })
        with builder.step("04-write-staged-build-info"):
            # In-house edition (owner, 27 October 2026): the production build needs no licence key and works
            # on any PC; Test builds keep enforcing, as tools/nuitka/release_gates.py expects.
            metadata_args = [
                "--licensing", "enforce" if options.mode == "test" else "off",
                "--channel", "test" if options.mode == "test" else "stable",
                "--build-id", build_id, "--release-date", now.date().isoformat(),
                "--entitlement", options.entitlement, "--output", str(source / "src/build_info.py"),
            ]
            write_build_info(metadata_args)
            replace_constants(source / "src/build_info.py", {"TEST_RELEASES_BASE": TEST_FEED if options.mode == "test" else None})
        with builder.step("05-encrypt-staged-models"):
            model_key = encrypt_models(assets / "models", stage_root, build_id)
            # In-process injection keeps the key out of argv, console, logs and the checkout.
            replace_constants(source / "src/build_info.py", {"MODEL_KEY": model_key})
            del model_key
        with builder.step("06-nuitka-multidist-below-normal"):
            check_dependency_cache(work)
            if Path("R:/").exists():
                raise ValueError("R: is in use; choose a free short build drive before compiling")
            subprocess.run(["subst", "R:", str(work)], check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            mapped = True
            os.environ.update(MPLBACKEND="Agg", NUITKA_CACHE_DIR="R:/cache", PYTHONDONTWRITEBYTECODE="1")
            args = nuitka_arguments(Path("R:/stage/source"), Path("R:/stage/assets"), Path("R:/compiled"),
                                    evidence / "compilation-report.xml", version, build_id)
            json_file(evidence / "compile-command.json", {"argv": args, "priority": "BELOW_NORMAL", "jobs": 12})
            builder.run("nuitka", args, Path("R:/stage/source"), compile=True)
            dropped = dropped_modules((evidence / "nuitka.log").read_text(encoding="utf-8", errors="replace"))
            if dropped:
                raise ValueError("Nuitka left out CRATOR modules: " + ", ".join(f"{m} ({why})" for m, why in dropped))
        with builder.step("07-assemble-sign-v2"):
            reference = f"versions/{version}-{build_id}"
            payload = package / reference
            shutil.copytree(output / "crator.dist", payload)
            binary = next(payload.glob("*.exe"))
            binary.rename(payload / "CRATOR.exe")
            shutil.copyfile(payload / "CRATOR.exe", payload / "CRATORRunner.exe")
            # Nuitka's data selection omits some upstream notices; deliver the exact reviewed bundle before checking/signing.
            shutil.copytree(assets / "legal", payload / "CRATOR_Files/legal", dirs_exist_ok=True)
            place_launcher(builder, package / "CRATOR.exe", mode=options.mode, version=version,
                           new_launcher=getattr(options, "new_launcher", False))
            manifest = {
                "schemaVersion": 2, "appId": "crator-omr", "platform": "win-x64", "version": version,
                "buildId": build_id, "layout": "versioned-nuitka", "payloadRoot": reference,
                "managedPaths": [reference], "seededPaths": [],
                "bootstrap": {"version": 1, "path": "CRATOR.exe", "sha256": hash_file(package / "CRATOR.exe")},
                "integrityPath": reference + "/" + INTEGRITY_PATH,
            }
            json_file(package / "update-manifest.json", manifest)
            json_file(payload / "update-manifest.json", manifest)
            check_payload(payload)
            check_distribution_notices(payload, evidence / "compilation-report.xml", evidence)
            kid = "test-rel-a" if options.mode == "test" else options.release_kid
            inventory = build_integrity(payload, version, build_id, kid)
            if options.mode == "test":
                test_sign(inventory)
                os.environ["CRATOR_RELEASE_TEST_KEYS"] = "1"
                (payload / "CRATOR_Files/TEST_BUILD_NEVER_PUBLISH.txt").write_text("TEST BUILD: NEVER PUBLISH\n")
                # The TEST marker is part of the signed inventory.
                inventory = build_integrity(payload, version, build_id, kid)
                test_sign(inventory)
            elif not unsigned:
                sign_manifest(inventory, options.release_key)
            if not unsigned and not verify_payload(payload, version=version, build=build_id).ok:
                raise ValueError("Final payload failed integrity verification")
        state = {"version": version, "build": build_id, "date": now.date().isoformat(),
                 "entitlement": options.entitlement, "kid": kid, "package": str(package.resolve()),
                 "reference": reference}
        if unsigned:
            json_file(evidence / PENDING, state)
            print(f"Unsigned production build ready. Sign and package it with: --sign {evidence / PENDING}")
            return
        sign_feed = test_sign if options.mode == "test" else (lambda path: sign_manifest(path, options.release_key))
        package_release(builder, state, options.mode, sign_feed, installer=getattr(options, "installer", False))
    finally:
        (source / "src/build_info.py").unlink(missing_ok=True)
        if mapped:
            subprocess.run(["subst", "R:", "/D"], check=True, creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("test", "production"))
    parser.add_argument("--entitlement", choices=("free", "paid"))
    parser.add_argument("--version")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--release-key", type=Path)
    parser.add_argument("--release-kid")
    parser.add_argument("--installer", action="store_true", help="Build an optional Inno Setup installer after the ZIP")
    parser.add_argument("--unsigned", action="store_true", help="Production: stop before signing (finish with --sign)")
    parser.add_argument("--sign", type=Path, metavar="PENDING_JSON", help="Sign and package an --unsigned production build")
    parser.add_argument("--new-launcher", action="store_true",
                        help="Ship a changed launcher on purpose (installed copies then need the installer once)")
    options = parser.parse_args()
    if options.sign:
        if not options.release_key:
            parser.error("--sign needs --release-key")
    elif not (options.mode and options.entitlement and options.work):
        parser.error("--mode, --entitlement and --work are required")
    try:
        if options.sign:
            sign_pending(options.sign, options.release_key, installer=options.installer)
        else:
            build(options)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"BUILD FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
