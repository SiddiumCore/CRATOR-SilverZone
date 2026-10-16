"""macOS entry points: the compiled OMR CRATOR app (agent and runner) and source runs.

The release build (macos/release/build_release_mac.py) compiles two tiny wrappers with
Nuitka, ``CRATOR.py`` and ``CRATORRunner.py``. Each calls ``multiprocessing.freeze_support()``
first (spawned pool children stop there) and then ``agent_main()`` or ``runner_main()``.
Both executables sit in ``OMR CRATOR.app/Contents/MacOS/payload`` with ``CRATOR_Files``, the
same payload layout as Windows v2: resources are read from the signed payload, never copied.

Everything platform-specific that must happen before the shared code starts is here:

- a persistent Matplotlib cache and the non-interactive backend (before Matplotlib loads);
- the HTTPS certificate store: the compiled app has no system OpenSSL folder, so licence
  activation, updates and AI requests would otherwise fail as "offline". The store is the
  bundled Mozilla list (certifi) plus the certificates macOS itself trusts, so schools whose
  firewall inspects HTTPS with their own root certificate work as on Windows;
- the log folder.

Source runs (``macos/run_source.command``) use ``main()``: the agent, or a worker with
``--crator-worker`` (the agent itself starts ``python main.py`` from source).
"""

from __future__ import annotations

import multiprocessing
import os
import subprocess
import sys
from pathlib import Path

WORKER_FLAG = "--crator-worker"
MAC_SELF_TEST_FLAG = "--mac-self-test"
CACHE_ROOT = Path.home() / "Library" / "Caches" / "org.crator.omr"
LOG_ROOT = Path.home() / "Library" / "Logs" / "CRATOR"
# Certificates macOS trusts for everyone: Apple's roots and those an administrator installed.
SYSTEM_KEYCHAINS = (
    "/System/Library/Keychains/SystemRootCertificates.keychain",
    "/Library/Keychains/System.keychain",
)


def _is_packaged() -> bool:
    from src.runtime_paths import is_packaged

    return is_packaged()


def _configure_matplotlib_cache() -> None:
    """One persistent font cache for the agent and every worker (not rebuilt per process).

    A cache that cannot be created must never stop CRATOR: Matplotlib then uses its own fallback.
    """
    os.environ.setdefault("MPLBACKEND", "Agg")
    if os.environ.get("MPLCONFIGDIR"):
        return
    cache_dir = CACHE_ROOT / "matplotlib"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    os.environ["MPLCONFIGDIR"] = str(cache_dir)


def _bundled_ca_file() -> Path | None:
    try:
        import certifi

        path = Path(certifi.where())
    except Exception:
        return None
    return path if path.is_file() else None


def _system_certificates() -> bytes:
    """PEM certificates from the macOS system keychains; empty when they cannot be read."""
    chunks = []
    for keychain in SYSTEM_KEYCHAINS:
        if not Path(keychain).exists():
            continue
        try:
            result = subprocess.run(
                ["/usr/bin/security", "find-certificate", "-a", "-p", keychain],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=15, check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode == 0 and b"-----BEGIN CERTIFICATE-----" in result.stdout:
            chunks.append(result.stdout)
    return b"\n".join(chunks)


def _write_atomic(path: Path, data: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def configure_certificates() -> Path | None:
    """Point Python's HTTPS (urllib) at a complete certificate store; return its path.

    Child processes inherit ``SSL_CERT_FILE``, so only the agent builds the store. A failure
    leaves the bundled list alone in use, never no store at all.
    """
    if not _is_packaged():
        return None  # source runs use the environment's own OpenSSL store
    inherited = os.environ.get("SSL_CERT_FILE", "")
    if inherited and os.environ.get("CRATOR_CA_STORE") == inherited and Path(inherited).is_file():
        return Path(inherited)  # a worker started by the agent
    bundled = _bundled_ca_file()
    if bundled is None:
        return None
    store = bundled
    try:
        system = _system_certificates()
        if system:
            CACHE_ROOT.mkdir(parents=True, exist_ok=True)
            combined = CACHE_ROOT / "ca-certificates.pem"
            _write_atomic(combined, bundled.read_bytes().rstrip(b"\n") + b"\n\n" + system.rstrip(b"\n") + b"\n")
            import ssl

            ssl.create_default_context(cafile=str(combined))  # refuse a store OpenSSL cannot load
            store = combined
    except Exception:
        store = bundled
    os.environ["SSL_CERT_FILE"] = str(store)
    os.environ["CRATOR_CA_STORE"] = str(store)
    return store


def configure_environment() -> None:
    """Prepare the process before any shared CRATOR module (logging, Matplotlib, HTTPS) loads."""
    for folder in (LOG_ROOT, Path.home() / "Library" / "Application Support" / "CRATOR"):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
    _configure_matplotlib_cache()
    configure_certificates()


def agent_main() -> None:
    """``Contents/MacOS/payload/CRATOR``: the local agent (serves the UI, manages work)."""
    if MAC_SELF_TEST_FLAG in sys.argv[1:]:
        from macos.self_test import main as mac_self_test

        configure_environment()
        arguments = list(sys.argv[1:])
        arguments.remove(MAC_SELF_TEST_FLAG)
        raise SystemExit(mac_self_test(arguments))
    configure_environment()
    from agent.run_server import main as run_server

    run_server()


def runner_main() -> None:
    """``Contents/MacOS/payload/CRATORRunner``: reads a batch (checks its own integrity first)."""
    configure_environment()
    from main import main as run_batch

    run_batch()


def _run_worker(arguments: list[str]) -> None:
    sys.argv = [sys.argv[0], *arguments]
    from main import main as run_batch

    run_batch()


def main() -> None:
    """Source runs: the agent, or a worker re-entered with ``--crator-worker``."""
    multiprocessing.freeze_support()
    configure_environment()
    if WORKER_FLAG in sys.argv[1:]:
        arguments = list(sys.argv[1:])
        arguments.remove(WORKER_FLAG)
        _run_worker(arguments)
        return
    from agent.run_server import main as run_server

    run_server()


if __name__ == "__main__":
    main()
