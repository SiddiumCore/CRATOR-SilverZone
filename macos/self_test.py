"""Mac-only packaged self-test: what the shared self-test (src/utils/self_test.py) cannot see.

``OMR CRATOR.app/Contents/MacOS/payload/CRATOR --mac-self-test [report.json] [--network] [--keychain]``
runs every check below and exits 0 only when all pass. ``--network`` also opens real HTTPS
connections to the licence server and GitHub (no request is sent, only the TLS handshake and
certificate check), which proves activation and updates are not blocked by a missing
certificate store. ``--keychain`` adds a round trip on a disposable item of its own. No other
Keychain item is read, written or deleted, and no identifier of this Mac is printed.
"""

from __future__ import annotations

import json
import os
import platform
import socket
import ssl
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Callable, Dict, List

NETWORK_HOSTS = ("crator-api.eleway.in", "api.github.com")


def check_platform() -> str:
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError(f"expected macOS on Apple silicon, got {sys.platform} {platform.machine()}")
    return f"macOS {platform.mac_ver()[0]} arm64"


def check_packaged_layout() -> str:
    from src.runtime_paths import is_packaged, payload_root, resource_root, runner_path

    if not is_packaged():
        return "source run (layout not applicable)"
    payload = payload_root()
    if payload.name != "payload" or payload.parent.name != "MacOS":
        raise RuntimeError(f"unexpected payload folder {payload}")
    for required in (payload / "CRATOR", runner_path(), resource_root() / "ui" / "index.html",
                     resource_root() / "integrity.json", resource_root() / "integrity.json.sig"):
        if not required.is_file():
            raise RuntimeError(f"missing {required.relative_to(payload.parents[1])}")
    models = list((resource_root() / "src/generic/models").rglob("*.onnx.enc"))
    plain = list((resource_root() / "src/generic/models").rglob("*.onnx"))
    if len(models) != 7 or plain:
        raise RuntimeError(f"expected 7 encrypted models and no plain ones, found {len(models)} / {len(plain)}")
    return "payload, runner, UI, signed inventory, 7 encrypted models"


def check_build_info() -> str:
    from agent.version import APP_VERSION
    from src.build_info import BUILD_ID, CHANNEL, ENTITLEMENT, licensing_enforced
    from src.runtime_paths import is_packaged

    if is_packaged() and not licensing_enforced():
        raise RuntimeError("a packaged app must enforce licensing")
    return f"{APP_VERSION} {BUILD_ID} channel {CHANNEL} entitlement {ENTITLEMENT} licensing {'on' if licensing_enforced() else 'off'}"


def check_certificates() -> str:
    from src.runtime_paths import is_packaged

    store = os.environ.get("SSL_CERT_FILE", "")
    if is_packaged() and not (store and Path(store).is_file()):
        raise RuntimeError("no certificate store: activation and updates would look offline")
    context = ssl.create_default_context()
    count = len(context.get_ca_certs())
    if count < 100:
        raise RuntimeError(f"only {count} trusted certificates loaded")
    return f"{count} trusted certificates ({Path(store).name if store else 'environment store'})"


def check_network() -> str:
    context = ssl.create_default_context()
    reached = []
    for host in NETWORK_HOSTS:
        with socket.create_connection((host, 443), timeout=10) as raw:
            with context.wrap_socket(raw, server_hostname=host) as tls:
                tls.getpeercert()
                reached.append(f"{host} {tls.version()}")
    return "; ".join(reached)


def check_keychain_binding() -> str:
    """Load Security.framework the way Settings does, without touching any Keychain item."""
    import macos.platform as mac_platform

    mac_platform._SecurityFrameworkKeychain()
    if not Path("/usr/bin/security").is_file():
        raise RuntimeError("/usr/bin/security is missing (licence key storage)")
    return "Security.framework bound; licence store command present"


def check_keychain_roundtrip() -> str:
    """Create, read, replace and delete a disposable item with the packaged Keychain code (``--keychain``).

    The item is new and made by this program, so macOS asks nothing; it is always deleted again.
    The Gemini key item and the licence item are never touched.
    """
    import uuid

    import macos.platform as mac_platform

    service = f"CRATOR/SelfTest-{uuid.uuid4().hex[:12]}"
    try:
        mac_platform.save_keychain_secret("TEST-first-value", service=service, account="self-test")
        if mac_platform.read_keychain_secret(service=service, account="self-test") != "TEST-first-value":
            raise RuntimeError("the saved value did not read back")
        mac_platform.save_keychain_secret("TEST-second-value", service=service, account="self-test")
        if mac_platform.read_keychain_secret(service=service, account="self-test") != "TEST-second-value":
            raise RuntimeError("the replaced value did not read back")
    finally:
        mac_platform.delete_keychain_secret(service=service, account="self-test")
    if mac_platform.read_keychain_secret(service=service, account="self-test"):
        raise RuntimeError("the item was not deleted")
    return "create, read, replace, delete in the login Keychain"


def check_access_export() -> str:
    """Create, reopen and verify a small .accdb with the bundled Java runtime and helper."""
    from macos.access_export.backend import create_access_database, resolve_helper_jar, resolve_java_executable

    java = resolve_java_executable()
    jar = resolve_helper_jar()
    from src.runtime_paths import is_packaged, payload_root

    if is_packaged() and not java.is_relative_to(payload_root()):
        raise RuntimeError(f"Java must come from the app, not {java}")
    with tempfile.TemporaryDirectory(prefix="crator-access-") as folder:
        csv_path = Path(folder) / "results.csv"
        csv_path.write_text("File,Roll_No,Q1\nsheet 1.jpg,00042,B\nशीट 2.jpg,00043,\n", encoding="utf-8")
        accdb = Path(folder) / "results.accdb"
        rows = create_access_database(csv_path, accdb, "FRMDATA", ["File", "Roll_No", "Q1"],
                                      {"File": "File", "Roll_No": "Roll_No", "Q1": "Q1"}, timeout_seconds=120)
        if rows != 2 or not accdb.is_file() or accdb.stat().st_size < 4096:
            raise RuntimeError(f"the Access database was not written correctly ({rows} rows)")
    return f"Java {java.parents[1].name if is_packaged() else java}; {jar.name}; 2 rows written and verified"


def check_macos_tools() -> str:
    for tool in ("/usr/bin/osascript", "/usr/bin/open", "/usr/sbin/ioreg", "/usr/sbin/diskutil", "/usr/bin/sw_vers"):
        if not Path(tool).is_file():
            raise RuntimeError(f"{tool} is missing")
    return "folder picker, Finder, fingerprint and computer facts tools present"


def check_fingerprint() -> str:
    from src.licensing.fingerprint import PARTS, fingerprint

    value = fingerprint()
    present = [part for part in PARTS if value["fp"].get(part)]
    if len(present) < 2:
        raise RuntimeError(f"only {len(present)} identifier parts found; a licence needs 2")
    return f"{len(present)} of {len(PARTS)} parts ({', '.join(present)}), {value['elapsedMs']:.0f} ms, VM {value['vm']['is']}"


def check_computer_facts() -> str:
    from src.licensing.computer import computer_facts

    facts = computer_facts()
    missing = [name for name in ("osVersion", "cpu", "ramGb", "cores") if facts.get(name) in (None, "", "Unknown", 0)]
    if missing:
        raise RuntimeError("missing " + ", ".join(missing))
    return f"macOS {facts['osVersion']}, {facts['cpu']}, {facts['ramGb']} GB, {facts['cores']} cores, {len(facts['screens'])} screen(s)"


def check_matplotlib_cache() -> str:
    folder = Path(os.environ.get("MPLCONFIGDIR", ""))
    if not folder.is_dir() or not os.access(folder, os.W_OK):
        raise RuntimeError("no writable Matplotlib cache folder")
    if os.environ.get("MPLBACKEND") != "Agg":
        raise RuntimeError("Matplotlib must use the non-interactive Agg backend")
    return str(folder).replace(str(Path.home()), "~")


CHECKS: List[Callable[[], str]] = [
    check_platform, check_packaged_layout, check_build_info, check_certificates, check_keychain_binding,
    check_access_export, check_macos_tools, check_fingerprint, check_computer_facts, check_matplotlib_cache,
]


def run(network: bool = False, keychain: bool = False) -> Dict:
    results = []
    extra = ([check_network] if network else []) + ([check_keychain_roundtrip] if keychain else [])
    for check in CHECKS + extra:
        started = time.perf_counter()
        try:
            detail, ok = check(), True
        except Exception as exc:
            detail, ok = f"{type(exc).__name__}: {exc}", False
            tail = traceback.format_exc().strip().splitlines()[-3:]
            detail += " | " + " / ".join(line.strip() for line in tail)
        results.append({"check": check.__name__.replace("check_", ""), "ok": ok,
                        "ms": round((time.perf_counter() - started) * 1000), "detail": detail[:600]})
    return {"kind": "mac", "ok": all(item["ok"] for item in results), "checks": results}


def main(argv: List[str]) -> int:
    network, keychain = "--network" in argv, "--keychain" in argv
    paths = [item for item in argv if item not in ("--network", "--keychain")]
    report = run(network, keychain)
    text = json.dumps(report, indent=2, ensure_ascii=False)
    if paths:
        Path(paths[0]).write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
