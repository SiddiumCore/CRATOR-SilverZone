# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller definition for the self-contained CRATOR macOS application."""

import os
import platform
import re
import subprocess
from pathlib import Path

import certifi
from PyInstaller.utils.hooks import collect_data_files, collect_submodules


MACOS_ROOT = Path(SPECPATH).resolve()
REPOSITORY_ROOT = MACOS_ROOT.parent


def application_version():
    version_source = (REPOSITORY_ROOT / "agent" / "version.py").read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION\s*=\s*["\']([^"\']+)["\']', version_source, re.MULTILINE)
    if match is None:
        raise SystemExit("Could not read APP_VERSION from agent/version.py")
    return match.group(1)


def required_file(environment_name, default_path, description):
    configured = os.environ.get(environment_name, "").strip()
    path = Path(configured).expanduser().resolve() if configured else default_path.resolve()
    if not path.is_file():
        raise SystemExit(
            f"Missing {description}: {path}\n"
            f"Run macos/build_app.sh, or set {environment_name} to its absolute path."
        )
    return path


def required_directory(environment_name, default_path, description):
    configured = os.environ.get(environment_name, "").strip()
    path = Path(configured).expanduser().resolve() if configured else default_path.resolve()
    if not path.is_dir():
        raise SystemExit(
            f"Missing {description}: {path}\n"
            f"Run macos/build_app.sh, or set {environment_name} to its absolute path."
        )
    return path


def find_zbar_library():
    configured = os.environ.get("CRATOR_ZBAR_LIBRARY", "").strip()
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())

    brew = os.environ.get("CRATOR_HOMEBREW", "").strip() or "/opt/homebrew/bin/brew"
    brew_path = Path(brew)
    if brew_path.is_file():
        try:
            prefix = subprocess.run(
                [str(brew_path), "--prefix", "zbar"],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            ).stdout.strip()
            if prefix:
                candidates.extend(
                    [
                        Path(prefix) / "lib" / "libzbar.dylib",
                        Path(prefix) / "lib" / "libzbar.0.dylib",
                    ]
                )
        except (OSError, subprocess.SubprocessError):
            pass

    candidates.extend(
        [
            Path("/opt/homebrew/opt/zbar/lib/libzbar.dylib"),
            Path("/usr/local/opt/zbar/lib/libzbar.dylib"),
        ]
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise SystemExit(
        "A zbar dylib is required to package barcode support. "
        "Run `brew install zbar` or set CRATOR_ZBAR_LIBRARY."
    )


def is_mach_o(path):
    """Classify Java launchers/dylibs as code so PyInstaller signs them."""

    mach_o_magics = {
        b"\xfe\xed\xfa\xce",
        b"\xce\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xcf\xfa\xed\xfe",
        b"\xca\xfe\xba\xbe",
        b"\xbe\xba\xfe\xca",
        b"\xca\xfe\xba\xbf",
        b"\xbf\xba\xfe\xca",
    }
    try:
        with path.open("rb") as handle:
            return handle.read(4) in mach_o_magics
    except OSError:
        return False


def collect_java_runtime(runtime_root):
    """Return separately typed Java code and data entries.

    Treating a JRE directory as one data tree would place Mach-O files under
    Contents/Resources, where nested code is not signed correctly.  Splitting
    the files lets PyInstaller put code in Frameworks and resource files in
    Resources while generating the cross-links Java expects.
    """

    binaries = []
    datas = []
    for source in sorted(path for path in runtime_root.rglob("*") if path.is_file()):
        relative = source.relative_to(runtime_root)
        destination = str(Path("runtime") / relative.parent)
        entry = (str(source), destination)
        if is_mach_o(source):
            binaries.append(entry)
        else:
            datas.append(entry)
    if not binaries or not datas:
        raise SystemExit(f"Java runtime does not contain the expected code and data files: {runtime_root}")
    return binaries, datas


launcher = MACOS_ROOT / "launcher.py"
ui_root = REPOSITORY_ROOT / "web" / "dist"
templates_root = REPOSITORY_ROOT / "templates"
empty_gemini_config = MACOS_ROOT / "resources" / "gemini_config.json"
access_jar = required_file(
    "CRATOR_ACCESS_EXPORT_JAR",
    MACOS_ROOT / "access_export" / "lib" / "crator-access-export.jar",
    "shaded Access export helper JAR",
)
java_runtime = required_directory(
    "CRATOR_JAVA_RUNTIME_DIR",
    MACOS_ROOT / "build" / "runtime",
    "jlink Java runtime",
)
app_icon = required_file(
    "CRATOR_APP_ICON",
    MACOS_ROOT / "build" / "CRATOR.icns",
    "application icon",
)
zbar_library = find_zbar_library()
app_version = application_version()
minimum_macos = os.environ.get("CRATOR_MINIMUM_MACOS", "").strip() or "26.0"
java_binaries, java_datas = collect_java_runtime(java_runtime)

for required_path, label in (
    (launcher, "macOS launcher"),
    (ui_root / "index.html", "compiled web UI"),
    (templates_root / "main" / "template.json", "main OMR template"),
    (templates_root / "default" / "template.json", "default OMR template"),
    (empty_gemini_config, "empty Gemini configuration seed"),
):
    if not required_path.exists():
        raise SystemExit(f"Missing {label}: {required_path}")


hidden_imports = sorted(
    set(
        collect_submodules("src.engine")
        + [
            "agent.app",
            "agent.run_server",
            "agent.updater",
            "agent.version",
            "cv2",
            "fastapi",
            "main",
            "macos.access_export",
            "macos.access_export.backend",
            "macos.platform",
            "matplotlib.backends.backend_agg",
            "multipart",
            "pyzbar.pyzbar",
            "pyzbar.wrapper",
            "pyzbar.zbar_library",
            "starlette.staticfiles",
            "uvicorn",
            "uvicorn.config",
            "uvicorn.logging",
            "uvicorn.loops.auto",
            "uvicorn.protocols.http.auto",
            "uvicorn.protocols.websockets.auto",
            "uvicorn.server",
        ]
    )
)

datas = [
    (str(ui_root), "ui"),
    (str(REPOSITORY_ROOT / "legal"), "legal"),
    (str(REPOSITORY_ROOT / "licensing/schema/telemetry.v1.json"), "licensing/schema"),
    (str(templates_root), "templates"),
    (str(empty_gemini_config), "."),
    (str(access_jar), "lib"),
    (str(MACOS_ROOT / "access_export" / "LICENSE-APACHE-2.0.txt"), "licenses/access-export"),
    (str(MACOS_ROOT / "access_export" / "THIRD_PARTY_NOTICES.md"), "licenses/access-export"),
    (str(Path(certifi.where()).resolve()), "certificates"),
]
datas += java_datas
datas += collect_data_files("matplotlib", include_py_files=False)

a = Analysis(
    [str(launcher)],
    pathex=[str(REPOSITORY_ROOT)],
    binaries=[(str(zbar_library), "native"), *java_binaries],
    datas=datas,
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(MACOS_ROOT / "runtime_hook.py")],
    excludes=[
        "IPython",
        "PyQt5",
        "PyQt6",
        "PySide2",
        "PySide6",
        "cupy",
        "cupyx",
        "jupyter",
        "notebook",
        "pytest",
        "skimage",
        "sklearn",
        "tensorflow",
        "torch",
        "torchaudio",
        "torchvision",
        "transformers",
        "win32com",
        "win32cred",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CRATOR",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=os.environ.get("CRATOR_TARGET_ARCH", "").strip() or platform.machine(),
    codesign_identity=os.environ.get("CRATOR_CODESIGN_IDENTITY", "").strip() or None,
    entitlements_file=os.environ.get("CRATOR_ENTITLEMENTS", "").strip() or None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CRATOR",
)

app = BUNDLE(
    coll,
    name="CRATOR.app",
    icon=str(app_icon),
    bundle_identifier="org.crator.omr",
    info_plist={
        "CFBundleDisplayName": "CRATOR",
        "CFBundleName": "CRATOR",
        "CFBundleShortVersionString": app_version,
        "CFBundleVersion": app_version,
        # The current arm64 dependency set includes Homebrew-built native
        # libraries whose LC_BUILD_VERSION deployment target is macOS 26.0.
        # build_app.sh exposes an override for rebuilds made with an older,
        # consistently targeted native dependency set, and verify_bundle.sh
        # rejects any value lower than a bundled Mach-O file actually needs.
        "LSMinimumSystemVersion": minimum_macos,
        "LSMultipleInstancesProhibited": True,
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSHighResolutionCapable": True,
        "NSHumanReadableCopyright": "CRATOR contributors",
    },
)
