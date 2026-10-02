"""macOS entry point for both source runs and the packaged CRATOR.app."""

from __future__ import annotations

import multiprocessing
import hashlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path


WORKER_FLAG = "--crator-worker"
SELF_TEST_FLAG = "--crator-bundle-self-test"


def _directory_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(candidate for candidate in root.rglob("*") if candidate.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _application_support_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "CRATOR"


def _configure_matplotlib_cache() -> None:
    """Use a persistent per-user Matplotlib cache when it is available.

    PyInstaller's Matplotlib runtime hook deliberately points ``MPLCONFIGDIR``
    at a process-specific temporary directory.  That is appropriate for a
    one-file bundle, but CRATOR is an onedir application and would otherwise
    rebuild the system-font cache for every worker process.  This runs after
    PyInstaller's hooks, so assignment must intentionally replace their value.

    If the normal user cache directory cannot be created, retain the existing
    environment value and let Matplotlib use its standard fallback.  A cache
    problem must never prevent CRATOR from starting or processing OMRs.
    """

    cache_dir = (
        Path.home() / "Library" / "Caches" / "org.crator.omr" / "matplotlib"
    )
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return
    os.environ["MPLCONFIGDIR"] = str(cache_dir)


def _replace_directory(source: Path, target: Path) -> None:
    """Replace a generated runtime directory without exposing a partial copy."""

    staged = target.with_name(f".{target.name}.{uuid.uuid4().hex}.staged")
    backup = target.with_name(f".{target.name}.{uuid.uuid4().hex}.old")
    shutil.copytree(source, staged)
    try:
        if target.exists():
            target.replace(backup)
        staged.replace(target)
        shutil.rmtree(backup, ignore_errors=True)
    except Exception:
        if not target.exists() and backup.exists():
            backup.replace(target)
        raise
    finally:
        shutil.rmtree(staged, ignore_errors=True)


def _seed_packaged_resources(bundle_root: Path, state_root: Path) -> Path:
    """Install immutable bundle resources into CRATOR's writable user area."""

    runtime_root = state_root / "resources"
    runtime_root.mkdir(parents=True, exist_ok=True)

    # The UI is generated from source and may safely refresh on every application
    # version.  Templates and the Gemini config are user-editable/seeded, so an
    # existing copy is always preserved.
    from agent.version import APP_VERSION

    bundled_ui = bundle_root / "ui"
    target_ui = runtime_root / "ui"
    ui_stamp = runtime_root / ".ui-version"
    ui_digest_stamp = runtime_root / ".ui-sha256"
    installed_version = ui_stamp.read_text(encoding="utf-8").strip() if ui_stamp.exists() else ""
    bundled_ui_digest = _directory_digest(bundled_ui) if bundled_ui.is_dir() else ""
    installed_ui_digest = (
        ui_digest_stamp.read_text(encoding="utf-8").strip()
        if ui_digest_stamp.exists()
        else ""
    )
    if bundled_ui.is_dir() and (
        installed_version != APP_VERSION
        or installed_ui_digest != bundled_ui_digest
        or not (target_ui / "index.html").exists()
    ):
        _replace_directory(bundled_ui, target_ui)
        ui_stamp.write_text(APP_VERSION + "\n", encoding="utf-8")
        ui_digest_stamp.write_text(bundled_ui_digest + "\n", encoding="utf-8")

    bundled_templates = bundle_root / "templates"
    if bundled_templates.is_dir():
        template_manifest_path = runtime_root / ".bundled-template-hashes.json"
        try:
            previous_template_hashes = json.loads(
                template_manifest_path.read_text(encoding="utf-8")
            )
            if not isinstance(previous_template_hashes, dict):
                previous_template_hashes = {}
        except (OSError, ValueError, TypeError):
            previous_template_hashes = {}
        current_template_hashes: dict[str, str] = {}
        for source in bundled_templates.rglob("*"):
            if not source.is_file():
                continue
            relative = source.relative_to(bundle_root)
            relative_key = relative.as_posix()
            destination = runtime_root / relative
            bundled_hash = _file_digest(source)
            current_template_hashes[relative_key] = bundled_hash
            previous_bundled_hash = str(previous_template_hashes.get(relative_key, ""))
            installed_hash = _file_digest(destination) if destination.is_file() else ""
            if not destination.exists() or (
                previous_bundled_hash
                and installed_hash == previous_bundled_hash
                and installed_hash != bundled_hash
            ):
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
        staged_manifest = template_manifest_path.with_name(
            f".{template_manifest_path.name}.{uuid.uuid4().hex}.tmp"
        )
        staged_manifest.write_text(
            json.dumps(current_template_hashes, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        staged_manifest.replace(template_manifest_path)

    bundled_config = bundle_root / "gemini_config.json"
    target_config = runtime_root / "gemini_config.json"
    if bundled_config.is_file() and not target_config.exists():
        shutil.copy2(bundled_config, target_config)

    return runtime_root


def _configure_macos_environment() -> None:
    state_root = _application_support_dir()
    log_root = Path.home() / "Library" / "Logs" / "CRATOR"
    state_root.mkdir(parents=True, exist_ok=True)
    log_root.mkdir(parents=True, exist_ok=True)
    _configure_matplotlib_cache()
    os.environ.setdefault("CRATOR_PLATFORM", "macos")
    os.environ.setdefault("CRATOR_LOG_DIR", str(log_root))

    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent)).resolve()
        resource_root = _seed_packaged_resources(bundle_root, state_root)
        os.environ.setdefault("CRATOR_BUNDLE_ROOT", str(bundle_root))
        os.environ.setdefault("CRATOR_RESOURCE_ROOT", str(resource_root))
        os.environ.setdefault("CRATOR_RUNNER_MODE", "same-executable")

    # AgentConfig is intentionally overridden only by this macOS launcher.  The
    # Windows import and package behavior therefore remain byte-for-byte intact.
    from agent.config import AgentConfig

    AgentConfig.base_work_dir = (state_root / "agent_work").resolve()


def _run_worker(arguments: list[str]) -> None:
    # Keep the existing CLI parser as the single source of truth for all worker
    # flags.  Each invocation is a separate OS process in packaged combined mode.
    sys.argv = [sys.argv[0], *arguments]
    from main import entry_point_for_args, parse_args

    entry_point_for_args(parse_args())


def _run_bundle_self_test() -> None:
    """Fail fast when the frozen TLS runtime or CA bundle is incomplete."""

    import ssl

    ca_file = Path(os.environ.get("SSL_CERT_FILE", ""))
    if not ca_file.is_file():
        raise RuntimeError("The bundled HTTPS certificate store is missing.")
    context = ssl.create_default_context()
    if not context.get_ca_certs():
        raise RuntimeError("The bundled HTTPS certificate store is unreadable.")
    expected_openssl = os.environ.get("CRATOR_EXPECTED_OPENSSL_VERSION", "").strip()
    if expected_openssl and ssl.OPENSSL_VERSION != expected_openssl:
        raise RuntimeError(
            f"The frozen SSL runtime is {ssl.OPENSSL_VERSION}; expected {expected_openssl}."
        )


def main() -> None:
    multiprocessing.freeze_support()

    if SELF_TEST_FLAG in sys.argv[1:]:
        _run_bundle_self_test()
        return

    _configure_macos_environment()

    if WORKER_FLAG in sys.argv[1:]:
        arguments = list(sys.argv[1:])
        arguments.remove(WORKER_FLAG)
        _run_worker(arguments)
        return

    from agent.run_server import main as run_server

    run_server()


if __name__ == "__main__":
    main()
