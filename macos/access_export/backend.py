"""macOS Access export (a Jet 4 ``.mdb``, Access 2000 format, since 23 November 2026; ``.accdb`` before) through the
bundled Java/Jackcess helper.

The adapter in :func:`create_access_database` intentionally matches the shape
of ``src.tools.access_export._create_access_database``.  A macOS integration
layer can therefore select this implementation while leaving the existing
Windows COM/ACE implementation untouched.

The caller remains authoritative for Access field names.  This module never
renames a field: it validates and forwards ``headers`` and ``mapping`` in CSV
column order, while the Java helper creates every field as Access Long Text.
"""

from __future__ import annotations

import base64
import csv
import os
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Mapping, Optional, Sequence, Tuple


TABLE_NAME = "FRMDATA"
HELPER_JAR_NAME = "crator-access-export.jar"
DEFAULT_TIMEOUT_SECONDS = 60 * 60
MAPPING_FORMAT_HEADER = "CRATOR_ACCESS_MAPPING_V1"
SUCCESS_PATTERN = re.compile(r"^CRATOR_ACCESS_(?:EXPORT|VERIFY)_OK rows=(\d+)$", re.MULTILINE)

INSTALL_MESSAGE = (
    "Microsoft Access export needs the CRATOR Java runtime and Jackcess helper. "
    "Reinstall the macOS CRATOR package, or set CRATOR_JAVA and "
    "CRATOR_ACCESS_EXPORT_JAR to valid bundled files."
)


@dataclass(frozen=True)
class AccessExportResult:
    """Result returned by the optional atomic convenience wrapper."""

    ok: bool
    csv_path: Path
    accdb_path: Path
    message: str
    rows_exported: int = 0
    warning_path: Optional[Path] = None


class AccessExportDependencyError(RuntimeError):
    """Raised when a usable Java runtime or helper JAR cannot be found."""


class AccessExportError(RuntimeError):
    """Raised when Jackcess cannot create or verify the database."""


def _probe_java_executable(java_path: Path) -> bool:
    """Return whether *java_path* starts successfully (filters Apple's stub)."""

    try:
        result = subprocess.run(
            [str(java_path), "-version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def _is_usable_java(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK) and _probe_java_executable(path)


def _default_search_roots() -> Tuple[Path, ...]:
    """Known source, PyInstaller, and ``.app`` resource locations."""

    module_dir = Path(__file__).resolve().parent
    roots: List[Path] = [module_dir, module_dir.parent, module_dir.parent.parent]

    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        roots.extend([Path(bundle_root), Path(bundle_root) / "macos" / "access_export"])

    executable = Path(sys.executable).resolve()
    roots.append(executable.parent)
    # ``Foo.app/Contents/MacOS/Foo`` -> include Contents and Foo.app.
    roots.extend(list(executable.parents[:3]))

    unique: List[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = os.fspath(root)
        if key not in seen:
            seen.add(key)
            unique.append(root)
    return tuple(unique)


def _bundled_java_candidates(roots: Iterable[Path]) -> Iterable[Path]:
    relative_paths = (
        Path("CRATOR_Files/access/runtime/bin/java"),  # OMR CRATOR.app payload (macos/release)
        Path("runtime/Contents/Home/bin/java"),
        Path("runtime/bin/java"),
        Path("jre/Contents/Home/bin/java"),
        Path("jre/bin/java"),
        Path("Contents/runtime/Contents/Home/bin/java"),
        Path("Contents/runtime/bin/java"),
        Path("Resources/runtime/Contents/Home/bin/java"),
        Path("../Resources/runtime/Contents/Home/bin/java"),
    )
    for root in roots:
        for relative_path in relative_paths:
            yield (root / relative_path).resolve()


def _java_from_home(home: str | os.PathLike[str] | None) -> Optional[Path]:
    if not home:
        return None
    return Path(home).expanduser().resolve() / "bin" / "java"


def _registered_macos_java() -> Optional[Path]:
    java_home_tool = Path("/usr/libexec/java_home")
    if not java_home_tool.is_file():
        return None
    try:
        result = subprocess.run(
            [str(java_home_tool), "-v", "17+"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return _java_from_home(result.stdout.strip())


def resolve_java_executable(
    explicit: Path | str | None = None,
    *,
    environ: Optional[Mapping[str, str]] = None,
    search_roots: Optional[Sequence[Path | str]] = None,
) -> Path:
    """Locate a real Java runtime, preferring CRATOR's bundled runtime.

    ``/usr/bin/java`` on macOS may be an executable placeholder even when no
    JRE is installed, so every candidate is started with ``-version`` before it
    is accepted.
    """

    env = os.environ if environ is None else environ

    if explicit is not None:
        explicit_text = os.fspath(explicit)
        explicit_path = Path(explicit_text).expanduser()
        if not explicit_path.is_absolute() and len(explicit_path.parts) == 1:
            found = shutil.which(explicit_text)
            explicit_path = Path(found) if found else explicit_path
        explicit_path = explicit_path.resolve()
        if _is_usable_java(explicit_path):
            return explicit_path
        raise AccessExportDependencyError(
            f"Configured Java executable is missing or unusable: {explicit_path}"
        )

    configured_java = env.get("CRATOR_JAVA")
    if configured_java:
        return resolve_java_executable(configured_java, environ=env, search_roots=search_roots)

    roots = (
        tuple(Path(root).expanduser().resolve() for root in search_roots)
        if search_roots is not None
        else _default_search_roots()
    )
    for candidate in _bundled_java_candidates(roots):
        if _is_usable_java(candidate):
            return candidate

    for variable in ("CRATOR_JAVA_HOME", "JAVA_HOME"):
        candidate = _java_from_home(env.get(variable))
        if candidate is not None and _is_usable_java(candidate):
            return candidate

    registered = _registered_macos_java()
    if registered is not None and _is_usable_java(registered):
        return registered

    path_java = shutil.which("java")
    if path_java:
        candidate = Path(path_java).resolve()
        if _is_usable_java(candidate):
            return candidate

    raise AccessExportDependencyError(INSTALL_MESSAGE)


def _helper_jar_candidates(roots: Iterable[Path]) -> Iterable[Path]:
    relative_paths = (
        Path("CRATOR_Files/access") / HELPER_JAR_NAME,  # OMR CRATOR.app payload (macos/release)
        Path("lib") / HELPER_JAR_NAME,
        Path("java/target") / HELPER_JAR_NAME,
        Path("access_export/lib") / HELPER_JAR_NAME,
        Path("macos/access_export/lib") / HELPER_JAR_NAME,
        Path("Resources/macos/access_export/lib") / HELPER_JAR_NAME,
        Path("../Resources/macos/access_export/lib") / HELPER_JAR_NAME,
    )
    for root in roots:
        for relative_path in relative_paths:
            yield (root / relative_path).resolve()


def resolve_helper_jar(
    explicit: Path | str | None = None,
    *,
    environ: Optional[Mapping[str, str]] = None,
    search_roots: Optional[Sequence[Path | str]] = None,
) -> Path:
    """Locate the shaded helper JAR in source or packaged layouts."""

    env = os.environ if environ is None else environ
    configured = explicit if explicit is not None else env.get("CRATOR_ACCESS_EXPORT_JAR")
    if configured is not None:
        jar_path = Path(configured).expanduser().resolve()
        if jar_path.is_file():
            return jar_path
        raise AccessExportDependencyError(f"Access export helper JAR not found: {jar_path}")

    roots = (
        tuple(Path(root).expanduser().resolve() for root in search_roots)
        if search_roots is not None
        else _default_search_roots()
    )
    for candidate in _helper_jar_candidates(roots):
        if candidate.is_file():
            return candidate
    raise AccessExportDependencyError(INSTALL_MESSAGE)


def _read_csv_headers(csv_path: Path) -> List[str]:
    with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            raw_headers = next(reader)
        except StopIteration as exc:
            raise ValueError(f"CSV is empty: {csv_path}") from exc
    headers = [str(header).strip() for header in raw_headers]
    if not any(headers):
        raise ValueError(f"CSV has no header row: {csv_path}")
    return headers


def _validate_schema(
    csv_path: Path,
    table_name: str,
    headers: Sequence[str],
    mapping: Mapping[str, str],
) -> List[Tuple[str, str]]:
    if not csv_path.is_file():
        raise FileNotFoundError(f"CSV output not found: {csv_path}")
    if not table_name or len(table_name) > 64:
        raise ValueError("Access table name must contain 1 to 64 characters")
    if not headers:
        raise ValueError("At least one CSV header is required")

    expected_headers = [str(header).strip() for header in headers]
    actual_headers = _read_csv_headers(csv_path)
    if actual_headers != expected_headers:
        raise ValueError("Supplied headers do not match the CSV header row in column order")

    ordered: List[Tuple[str, str]] = []
    used: set[str] = set()
    for header in expected_headers:
        if header not in mapping:
            raise ValueError(f"No Access field mapping was supplied for CSV header {header!r}")
        field_name = str(mapping[header])
        if not field_name or not field_name.strip():
            raise ValueError(f"Access field mapping for {header!r} is empty")
        if len(field_name) > 64:
            raise ValueError(f"Access field name exceeds 64 characters: {field_name!r}")
        folded = field_name.casefold()
        if folded in used:
            raise ValueError(f"Duplicate Access field name: {field_name!r}")
        used.add(folded)
        ordered.append((header, field_name))
    return ordered


def _encode_mapping_value(value: str) -> str:
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def _write_mapping_file(path: Path, ordered_mapping: Sequence[Tuple[str, str]]) -> None:
    lines = [MAPPING_FORMAT_HEADER]
    lines.extend(
        f"{_encode_mapping_value(source)}\t{_encode_mapping_value(destination)}"
        for source, destination in ordered_mapping
    )
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _bounded_process_message(completed: subprocess.CompletedProcess[str]) -> str:
    detail = (completed.stderr or completed.stdout or "").strip()
    if len(detail) > 4000:
        detail = detail[-4000:]
    return detail or f"Java helper exited with status {completed.returncode}"


def _terminate_helper_process(process: subprocess.Popen[str]) -> None:
    """Stop the complete isolated Java helper group with a bounded fallback."""

    if process.poll() is not None:
        return

    def send(sig: int) -> None:
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            return
        except (AttributeError, OSError):
            if sig == signal.SIGTERM:
                process.terminate()
            else:
                process.kill()

    send(signal.SIGTERM)
    try:
        process.communicate(timeout=2)
        return
    except subprocess.TimeoutExpired:
        pass
    send(signal.SIGKILL)
    try:
        process.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def _run_helper_with_cancellation(
    command: Sequence[str],
    cancel_event: threading.Event,
    timeout_seconds: float | None,
) -> subprocess.CompletedProcess[str]:
    """Run Java in its own group so a coordinator cancellation cannot orphan it."""

    if cancel_event.is_set():
        raise InterruptedError("Access export was cancelled")
    process = subprocess.Popen(
        list(command),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=True,
    )
    deadline = (
        time.monotonic() + float(timeout_seconds)
        if timeout_seconds is not None
        else None
    )
    while True:
        if cancel_event.is_set():
            _terminate_helper_process(process)
            raise InterruptedError("Access export was cancelled")
        wait_slice = 0.2
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _terminate_helper_process(process)
                raise AccessExportError(
                    f"Access helper timed out after {timeout_seconds:g} seconds"
                )
            wait_slice = min(wait_slice, remaining)
        try:
            stdout, stderr = process.communicate(timeout=wait_slice)
        except subprocess.TimeoutExpired:
            continue
        return subprocess.CompletedProcess(
            list(command), process.returncode, stdout=stdout, stderr=stderr
        )


def _invoke_helper(
    mode: str,
    *,
    csv_path: Path,
    database_path: Path,
    table_name: str,
    ordered_mapping: Sequence[Tuple[str, str]],
    java_executable: Path | str | None,
    helper_jar: Path | str | None,
    timeout_seconds: float | None,
    cancel_event: Optional[threading.Event] = None,
) -> int:
    java_path = resolve_java_executable(java_executable)
    jar_path = resolve_helper_jar(helper_jar)

    with tempfile.TemporaryDirectory(prefix="crator_access_mapping_") as temp_dir:
        mapping_path = Path(temp_dir) / "mapping.tsv"
        _write_mapping_file(mapping_path, ordered_mapping)
        command = [
            str(java_path),
            "-Djava.awt.headless=true",
            "-Dfile.encoding=UTF-8",
            "-jar",
            str(jar_path),
            mode,
            "--csv",
            str(csv_path),
            "--database",
            str(database_path),
            "--table",
            table_name,
            "--mapping",
            str(mapping_path),
        ]
        try:
            if cancel_event is None:
                completed = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    check=False,
                    timeout=timeout_seconds,
                )
            else:
                completed = _run_helper_with_cancellation(
                    command,
                    cancel_event,
                    timeout_seconds,
                )
        except FileNotFoundError as exc:
            raise AccessExportDependencyError(INSTALL_MESSAGE) from exc
        except subprocess.TimeoutExpired as exc:
            raise AccessExportError(
                f"Access {mode} timed out after {timeout_seconds:g} seconds"
            ) from exc
        except InterruptedError:
            raise
        except OSError as exc:
            raise AccessExportError(f"Could not start Access {mode}: {exc}") from exc

    if completed.returncode != 0:
        raise AccessExportError(_bounded_process_message(completed))
    match = SUCCESS_PATTERN.search(completed.stdout or "")
    if match is None:
        raise AccessExportError("Java helper completed without a valid success response")
    return int(match.group(1))


def create_access_database(
    csv_path: Path | str,
    temp_accdb_path: Path | str,
    table_name: str,
    headers: Sequence[str],
    mapping: Mapping[str, str],
    *,
    java_executable: Path | str | None = None,
    helper_jar: Path | str | None = None,
    timeout_seconds: float | None = DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> int:
    """Create one ``.mdb`` (Jet 4) and return the number of exported data rows.

    This low-level adapter does not replace an existing target.  It is intended
    to receive the unique temporary path already created by the shared Access
    export coordinator, which remains responsible for atomic replacement.
    """

    source = Path(csv_path).expanduser().resolve()
    target = Path(temp_accdb_path).expanduser().resolve()
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite existing Access database: {target}")
    if not target.parent.is_dir():
        raise FileNotFoundError(f"Access output directory not found: {target.parent}")
    if source == target:
        raise ValueError("CSV input and Access output must be different files")

    ordered_mapping = _validate_schema(source, str(table_name), headers, mapping)
    return _invoke_helper(
        "export",
        csv_path=source,
        database_path=target,
        table_name=str(table_name),
        ordered_mapping=ordered_mapping,
        java_executable=java_executable,
        helper_jar=helper_jar,
        timeout_seconds=timeout_seconds,
        cancel_event=cancel_event,
    )


def verify_access_database(
    csv_path: Path | str,
    accdb_path: Path | str,
    table_name: str,
    headers: Sequence[str],
    mapping: Mapping[str, str],
    *,
    java_executable: Path | str | None = None,
    helper_jar: Path | str | None = None,
    timeout_seconds: float | None = DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> int:
    """Round-trip verify schema, Long Text types, values, order, and row count."""

    source = Path(csv_path).expanduser().resolve()
    database = Path(accdb_path).expanduser().resolve()
    if not database.is_file():
        raise FileNotFoundError(f"Access database not found: {database}")
    ordered_mapping = _validate_schema(source, str(table_name), headers, mapping)
    return _invoke_helper(
        "verify",
        csv_path=source,
        database_path=database,
        table_name=str(table_name),
        ordered_mapping=ordered_mapping,
        java_executable=java_executable,
        helper_jar=helper_jar,
        timeout_seconds=timeout_seconds,
        cancel_event=cancel_event,
    )


def _write_warning(csv_path: Path, accdb_path: Path, message: str) -> Path:
    warning_path = csv_path.with_name(f"{csv_path.stem}_ACCESS_EXPORT_WARNING.txt")
    warning_path.write_text(
        "\n".join(
            (
                "CRATOR could not create the Microsoft Access output.",
                "",
                f"CSV output: {csv_path}",
                f"Expected Access output: {accdb_path}",
                "",
                message,
                "",
                "Reinstall the complete macOS CRATOR app and run CRATOR again.",
            )
        ),
        encoding="utf-8",
    )
    return warning_path


def export_csv_to_access(
    csv_path: Path | str,
    mapping: Mapping[str, str],
    accdb_path: Path | str | None = None,
    table_name: str = TABLE_NAME,
    *,
    headers: Optional[Sequence[str]] = None,
    java_executable: Path | str | None = None,
    helper_jar: Path | str | None = None,
    timeout_seconds: float | None = DEFAULT_TIMEOUT_SECONDS,
    cancel_event: Optional[threading.Event] = None,
) -> AccessExportResult:
    """Atomically create an Access file; retained CSV is always authoritative.

    The main application can keep using its existing result/replacement layer
    and call :func:`create_access_database` directly.  This convenience wrapper
    is useful for standalone macOS CLI operation and focused smoke tests.
    """

    source = Path(csv_path).expanduser().resolve()
    destination = (
        Path(accdb_path).expanduser().resolve()
        if accdb_path is not None
        else source.with_suffix(".mdb")
    )
    temp_destination = destination.with_name(
        f".{destination.stem}.{uuid.uuid4().hex}.tmp.mdb"
    )
    try:
        effective_headers = list(headers) if headers is not None else _read_csv_headers(source)
        rows = create_access_database(
            source,
            temp_destination,
            table_name,
            effective_headers,
            mapping,
            java_executable=java_executable,
            helper_jar=helper_jar,
            timeout_seconds=timeout_seconds,
            cancel_event=cancel_event,
        )
        os.replace(temp_destination, destination)
        warning_path = source.with_name(f"{source.stem}_ACCESS_EXPORT_WARNING.txt")
        if warning_path.exists():
            warning_path.unlink()
        return AccessExportResult(
            ok=True,
            csv_path=source,
            accdb_path=destination,
            rows_exported=rows,
            message=f"Access database created: {destination}",
        )
    except InterruptedError:
        try:
            temp_destination.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    except Exception as exc:
        try:
            temp_destination.unlink(missing_ok=True)
        except OSError:
            pass
        message = str(exc) or INSTALL_MESSAGE
        try:
            warning_path = _write_warning(source, destination, message)
        except OSError:
            warning_path = None
        return AccessExportResult(
            ok=False,
            csv_path=source,
            accdb_path=destination,
            warning_path=warning_path,
            message=message,
        )
