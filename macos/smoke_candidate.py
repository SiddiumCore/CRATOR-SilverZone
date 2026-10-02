#!/usr/bin/env python3
"""Black-box smoke test for an already-built macOS CRATOR candidate.

The test launches ``CRATOR.app`` directly and exercises its packaged HTTP API.
All mutable state is rooted below one disposable temporary directory: HOME,
Application Support, logs, inputs, and outputs.  The script deliberately does
not call any Gemini-settings endpoint, so it never reads or writes Keychain.

Run from any directory with the repository's Python environment::

    python macos/smoke_candidate.py --app macos/dist/CRATOR.app
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from agent.version import APP_ID, APP_VERSION  # noqa: E402
from macos.access_export import backend as access_backend  # noqa: E402


HOST = "127.0.0.1"
PORT = 5757
BASE_URL = f"http://{HOST}:{PORT}"
TERMINAL_STATES = {"done", "error", "stopped"}
EXPECTED_MAC_ASSET = "CRATOR-macOS-arm64.zip"


class SmokeFailure(RuntimeError):
    """A candidate failed one explicit smoke-test assertion."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def port_accepts_connections() -> bool:
    try:
        with socket.create_connection((HOST, PORT), timeout=0.25):
            return True
    except OSError:
        return False


def assert_port_free() -> None:
    require(
        not port_accepts_connections(),
        f"TCP port {PORT} is already in use; close the running CRATOR instance first.",
    )
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind((HOST, PORT))
    except OSError as exc:
        raise SmokeFailure(f"TCP port {PORT} cannot be bound: {exc}") from exc
    finally:
        probe.close()


def wait_for_port_release(timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not port_accepts_connections():
            return
        time.sleep(0.1)
    raise SmokeFailure(f"TCP port {PORT} was not released within {timeout:g} seconds.")


class ApiClient:
    """Small proxy-free JSON client for CRATOR's loopback API."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(
        self,
        method: str,
        path: str,
        *,
        form: Mapping[str, object] | None = None,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        data = None
        headers = {"Accept": "application/json"}
        if form is not None:
            data = urllib.parse.urlencode(
                {key: str(value) for key, value in form.items()}
            ).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            headers["Origin"] = BASE_URL
        request = urllib.request.Request(
            BASE_URL + path,
            data=data,
            headers=headers,
            method=method.upper(),
        )
        try:
            with self._opener.open(request, timeout=timeout) as response:
                body = response.read().decode("utf-8", errors="replace")
                status = int(response.status)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise SmokeFailure(
                f"{method.upper()} {path} returned HTTP {exc.code}: {body[:4000]}"
            ) from exc
        except (OSError, urllib.error.URLError) as exc:
            raise SmokeFailure(f"{method.upper()} {path} failed: {exc}") from exc

        require(200 <= status < 300, f"{method.upper()} {path} returned HTTP {status}.")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise SmokeFailure(
                f"{method.upper()} {path} did not return JSON: {body[:1000]}"
            ) from exc
        require(isinstance(payload, dict), f"{method.upper()} {path} returned non-object JSON.")
        return payload

    def health(self) -> dict[str, Any]:
        return self.request("GET", "/health", timeout=3.0)


@dataclass
class CandidateProcess:
    executable: Path
    environment: dict[str, str]
    log_path: Path
    process: subprocess.Popen[bytes] | None = None
    _log_handle: Any = None

    def start(self) -> None:
        require(self.process is None, "Candidate process was started twice by the harness.")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = self.log_path.open("ab", buffering=0)
        self.process = subprocess.Popen(
            [str(self.executable)],
            cwd=str(self.log_path.parent),
            env=self.environment,
            stdin=subprocess.DEVNULL,
            stdout=self._log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    @property
    def pid(self) -> int:
        require(self.process is not None, "Candidate process has not been started.")
        return int(self.process.pid)

    def wait_for_health(self, client: ApiClient, timeout: float = 120.0) -> dict[str, Any]:
        require(self.process is not None, "Candidate process has not been started.")
        deadline = time.monotonic() + timeout
        last_error = "server did not answer"
        while time.monotonic() < deadline:
            return_code = self.process.poll()
            if return_code is not None:
                raise SmokeFailure(
                    f"Candidate exited with status {return_code} before becoming healthy."
                )
            try:
                payload = client.health()
            except SmokeFailure as exc:
                last_error = str(exc)
                time.sleep(0.25)
                continue
            require(payload.get("status") == "ok", f"Unexpected health state: {payload}")
            require(payload.get("appId") == APP_ID, f"Unexpected health identity: {payload}")
            require(
                payload.get("version") == APP_VERSION,
                f"Candidate version does not match canonical source: {payload}",
            )
            return payload
        raise SmokeFailure(
            f"Candidate did not become healthy within {timeout:g} seconds: {last_error}"
        )

    def wait_for_exit(self, timeout: float = 30.0) -> int:
        require(self.process is not None, "Candidate process has not been started.")
        try:
            return_code = int(self.process.wait(timeout=timeout))
        except subprocess.TimeoutExpired as exc:
            raise SmokeFailure(
                f"Candidate PID {self.process.pid} did not exit within {timeout:g} seconds."
            ) from exc
        finally:
            self._close_log()
        return return_code

    def force_cleanup(self) -> None:
        if self.process is not None and self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGTERM)
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(self.process.pid, signal.SIGKILL)
                except OSError:
                    pass
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        self._close_log()

    def best_effort_graceful_cleanup(self, client: ApiClient) -> None:
        """Let CRATOR stop its isolated worker groups before a forced fallback."""

        if self.process is None or self.process.poll() is not None:
            self._close_log()
            return
        if port_accepts_connections():
            try:
                client.request("POST", "/shutdown", timeout=3)
            except SmokeFailure:
                pass
            try:
                self.process.wait(timeout=12)
            except subprocess.TimeoutExpired:
                pass
        if self.process.poll() is not None:
            self._close_log()

    def _close_log(self) -> None:
        if self._log_handle is not None:
            self._log_handle.close()
            self._log_handle = None


def candidate_paths(app_argument: Path) -> tuple[Path, Path]:
    app = app_argument.expanduser().resolve()
    if app.is_dir() and app.suffix == ".app":
        bundle = app
        executable = app / "Contents" / "MacOS" / "CRATOR"
    elif app.is_file() and app.name == "CRATOR":
        executable = app
        try:
            bundle = app.parents[2]
        except IndexError as exc:
            raise SmokeFailure(f"Cannot resolve an app bundle from {app}.") from exc
    else:
        raise SmokeFailure(f"--app must name CRATOR.app or its CRATOR executable: {app}")

    require(bundle.suffix == ".app", f"Resolved path is not an app bundle: {bundle}")
    require(executable.is_file(), f"Packaged executable is missing: {executable}")
    require(os.access(executable, os.X_OK), f"Packaged executable is not executable: {executable}")
    return bundle, executable


def isolated_environment(home: Path, temp_root: Path) -> dict[str, str]:
    environment = os.environ.copy()
    for name in (
        "CRATOR_BUNDLE_ROOT",
        "CRATOR_DISABLE_UPDATER",
        "CRATOR_LOG_DIR",
        "CRATOR_PLATFORM",
        "CRATOR_RESOURCE_ROOT",
        "CRATOR_RUNNER_MODE",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "MPLCONFIGDIR",
    ):
        environment.pop(name, None)
    environment.update(
        {
            "HOME": str(home),
            "TMPDIR": str(temp_root),
            "BROWSER": "/usr/bin/true",
            "NO_PROXY": "127.0.0.1,localhost",
            "no_proxy": "127.0.0.1,localhost",
        }
    )
    return environment


def wait_for_terminal_status(
    client: ApiClient,
    path: str,
    *,
    timeout: float,
    label: str,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_payload: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last_payload = client.request("GET", path)
        state = str(last_payload.get("state", ""))
        if state in TERMINAL_STATES:
            require(state == "done", f"{label} ended in state {state}: {last_payload}")
            return last_payload
        time.sleep(0.25)
    raise SmokeFailure(
        f"{label} did not reach a terminal state within {timeout:g} seconds; "
        f"last status: {last_payload}"
    )


def create_session(client: ApiClient) -> str:
    payload = client.request("POST", "/session")
    session_id = str(payload.get("sessionId", ""))
    require(bool(session_id), f"Session creation returned no sessionId: {payload}")
    return session_id


def prepare_nested_inputs(source_inputs: Sequence[Path], destination: Path) -> None:
    leaf = destination / "cohort-a" / "room-01"
    leaf.mkdir(parents=True)
    for source in source_inputs:
        shutil.copy2(source, leaf / source.name)

    # These contain genuine JPEG bytes.  A row/output-count assertion therefore
    # proves filtering, rather than merely relying on unreadable junk being skipped.
    shutil.copy2(source_inputs[0], leaf / "._FinderSidecar.jpeg")
    metadata_dir = destination / "__MACOSX" / "cohort-a"
    metadata_dir.mkdir(parents=True)
    shutil.copy2(source_inputs[1], metadata_dir / "FinderPhantom.jpeg")
    spotlight_dir = destination / ".Spotlight-V100"
    spotlight_dir.mkdir()
    shutil.copy2(source_inputs[0], spotlight_dir / "SpotlightPhantom.jpeg")
    trash_dir = destination / ".Trashes"
    trash_dir.mkdir()
    shutil.copy2(source_inputs[1], trash_dir / "TrashPhantom.jpeg")
    (destination / ".DS_Store").write_bytes(b"CRATOR smoke-test Finder metadata\n")


def _access_field_mapping(headers: Sequence[str]) -> dict[str, str]:
    """Mirror the canonical Access-name rules used when the DB was created."""

    used: set[str] = set()
    mapping: dict[str, str] = {}
    for header in headers:
        base = re.sub(r"[\[\]\.!`]", "_", str(header).strip()) or "Field"
        base = re.sub(r"[\x00-\x1f]", "", base).strip() or "Field"
        base = base[:64]
        candidate = base
        index = 2
        while candidate.lower() in used:
            suffix = f"_{index}"
            candidate = f"{base[:64 - len(suffix)]}{suffix}"
            index += 1
        used.add(candidate.lower())
        mapping[str(header)] = candidate
    return mapping


@dataclass(frozen=True)
class OmrResult:
    csv_path: Path
    accdb_path: Path
    csv_bytes: bytes
    csv_sha256: str
    headers: tuple[str, ...]
    rows: tuple[dict[str, str], ...]


def locate_bundled_access_tools(bundle: Path) -> tuple[Path, Path]:
    java_candidates = (
        bundle / "Contents" / "Frameworks" / "runtime" / "bin" / "java",
        bundle / "Contents" / "Resources" / "runtime" / "bin" / "java",
    )
    java = next((path for path in java_candidates if path.is_file()), None)
    jar = bundle / "Contents" / "Resources" / "lib" / "crator-access-export.jar"
    require(java is not None, f"Bundled Java executable was not found in {bundle}.")
    require(jar.is_file(), f"Bundled Jackcess helper was not found: {jar}")
    return java, jar


def validate_omr_output(
    output_dir: Path,
    *,
    bundle: Path,
    expected_names: set[str],
) -> OmrResult:
    csv_path = output_dir / f"{output_dir.name}.csv"
    accdb_path = csv_path.with_suffix(".accdb")
    warning_path = csv_path.with_name(f"{csv_path.stem}_ACCESS_EXPORT_WARNING.txt")
    require(csv_path.is_file(), f"Authoritative CSV is missing: {csv_path}")
    require(accdb_path.is_file(), f"Access database is missing: {accdb_path}")
    require(accdb_path.stat().st_size > 0, f"Access database is empty: {accdb_path}")
    require(not warning_path.exists(), f"Access warning was emitted: {warning_path}")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        headers = tuple(reader.fieldnames or ())
        rows = tuple(dict(row) for row in reader)

    require(len(headers) == 65, f"Expected 65 CSV columns, found {len(headers)}.")
    require(len(rows) == 2, f"Expected two OMR rows, found {len(rows)}.")
    actual_names = {Path(row.get("FILENM", "")).name for row in rows}
    require(
        actual_names == expected_names,
        f"OMR rows do not match the two real inputs: {sorted(actual_names)}",
    )
    for row in rows:
        require(row.get("Template Used") == "Main", f"Wrong template selection: {row}")
        missing_answers = [
            f"F{number:03d}"
            for number in range(1, 51)
            if not str(row.get(f"F{number:03d}", "")).strip()
        ]
        require(not missing_answers, f"Blank OMR answers in {row.get('FILENM')}: {missing_answers}")
        for contact_column in ("Parent_Name", "Mobile_No", "Email", "Whatsapp_Username"):
            require(
                str(row.get(contact_column, "")) == "",
                f"Gemini-off column {contact_column} was unexpectedly populated.",
            )

    java, jar = locate_bundled_access_tools(bundle)
    verified_rows = access_backend.verify_access_database(
        csv_path,
        accdb_path,
        access_backend.TABLE_NAME,
        headers,
        _access_field_mapping(headers),
        java_executable=java,
        helper_jar=jar,
        timeout_seconds=120,
    )
    require(
        verified_rows == len(rows),
        f"Jackcess verified {verified_rows} rows; CSV contains {len(rows)}.",
    )
    csv_bytes = csv_path.read_bytes()
    return OmrResult(
        csv_path=csv_path,
        accdb_path=accdb_path,
        csv_bytes=csv_bytes,
        csv_sha256=hashlib.sha256(csv_bytes).hexdigest(),
        headers=headers,
        rows=rows,
    )


def run_omr(
    client: ApiClient,
    *,
    bundle: Path,
    inputs_dir: Path,
    output_dir: Path,
    workers: int,
    timeout: float,
) -> tuple[str, OmrResult]:
    session_id = create_session(client)
    started = client.request(
        "POST",
        f"/session/{session_id}/run",
        form={
            "inputDirPath": inputs_dir,
            "outputDirPath": output_dir,
            "numThreads": workers,
            "extractContactInfo": "false",
            "contactInfoOnly": "false",
        },
    )
    require(started.get("started") is True, f"OMR did not start: {started}")
    require(
        int(started.get("numThreads", -1)) == workers,
        f"Requested {workers} OMR worker(s), API started {started.get('numThreads')}.",
    )
    wait_for_terminal_status(
        client,
        f"/session/{session_id}/status",
        timeout=timeout,
        label=f"{workers}-worker OMR run",
    )
    return session_id, validate_omr_output(
        output_dir,
        bundle=bundle,
        expected_names={"Input_1.jpeg", "Input_2.jpeg"},
    )


def verify_recent_logs(client: ApiClient, session_id: str) -> int:
    payload = client.request(
        "GET", f"/session/{session_id}/logs/tail?limit=100"
    )
    lines = payload.get("lines")
    require(isinstance(lines, list), f"Recent-log payload has no line list: {payload}")
    require(len(lines) <= 20, f"Recent-log endpoint returned {len(lines)} lines (maximum 20).")
    require(int(payload.get("limit", -1)) == 20, f"Recent-log limit was not capped: {payload}")
    return len(lines)


def run_jpg_compression(
    client: ApiClient,
    *,
    inputs_dir: Path,
    output_dir: Path,
    timeout: float,
) -> tuple[str, tuple[Path, ...]]:
    session_id = create_session(client)
    started = client.request(
        "POST",
        f"/session/{session_id}/compress/start",
        form={"inputDirPath": inputs_dir, "outputDirPath": output_dir},
    )
    require(started.get("state") in {"queued", "running"}, f"JPG did not start: {started}")
    final = wait_for_terminal_status(
        client,
        f"/session/{session_id}/compress/status?includeLogs=true",
        timeout=timeout,
        label="JPG compression",
    )
    progress = final.get("progress") or {}
    require(int(progress.get("total", -1)) == 2, f"Finder metadata was not filtered: {final}")
    require(int(progress.get("processed", -1)) == 2, f"JPG job did not process two files: {final}")
    require(not final.get("errors"), f"JPG compression reported errors: {final}")

    images = tuple(sorted(output_dir.rglob("*.jpg")))
    require(len(images) == 2, f"Expected two compressed JPGs, found {len(images)}.")
    try:
        from PIL import Image
    except ImportError as exc:
        raise SmokeFailure("Pillow is required to validate packaged JPG output.") from exc
    for image_path in images:
        with Image.open(image_path) as image:
            image.verify()
        require(image_path.stat().st_size > 0, f"Compressed JPG is empty: {image_path}")
    return session_id, images


def save_template_marker(client: ApiClient, home: Path) -> tuple[str, str]:
    current = client.request("GET", "/templates?kind=main")
    template_path = Path(str(current.get("path", ""))).resolve()
    support_root = (home / "Library" / "Application Support" / "CRATOR").resolve()
    try:
        template_path.relative_to(support_root)
    except ValueError as exc:
        raise SmokeFailure(
            f"Writable template escaped disposable Application Support: {template_path}"
        ) from exc
    require(template_path.is_file(), f"Writable main template is missing: {template_path}")
    require(os.access(template_path, os.W_OK), f"Writable main template is read-only: {template_path}")
    try:
        content = json.loads(str(current.get("content", "")))
    except json.JSONDecodeError as exc:
        raise SmokeFailure(f"Main template API returned invalid JSON: {exc}") from exc
    require(isinstance(content, dict), "Main template JSON is not an object.")
    marker = f"candidate-smoke-{uuid.uuid4().hex}"
    content["_candidateSmokePersistence"] = marker
    saved = client.request(
        "POST",
        "/templates",
        form={"kind": "main", "content": json.dumps(content)},
    )
    require(saved.get("ok") is True, f"Template save failed: {saved}")
    require(Path(str(saved.get("path", ""))).resolve() == template_path, "Template save changed path.")
    return marker, str(template_path)


def verify_template_marker(client: ApiClient, marker: str, expected_path: str) -> None:
    current = client.request("GET", "/templates?kind=main")
    require(str(Path(str(current.get("path", ""))).resolve()) == expected_path, "Template path changed after relaunch.")
    try:
        content = json.loads(str(current.get("content", "")))
    except json.JSONDecodeError as exc:
        raise SmokeFailure(f"Persisted main template is invalid JSON: {exc}") from exc
    require(
        isinstance(content, dict) and content.get("_candidateSmokePersistence") == marker,
        "User-edited template was overwritten during candidate relaunch.",
    )


def verify_updater_status(client: ApiClient) -> dict[str, Any]:
    status = client.request("GET", "/updater/status")
    require(status.get("supported") is True, f"Packaged Mac updater is disabled: {status}")
    require(status.get("platform") == "macos", f"Wrong updater platform: {status}")
    require(status.get("installMode") == "assisted", f"Wrong updater mode: {status}")
    require(status.get("assetName") == EXPECTED_MAC_ASSET, f"Wrong updater asset: {status}")
    return status


def verify_duplicate_launch(
    executable: Path,
    environment: Mapping[str, str],
    temp_root: Path,
    first: CandidateProcess,
    client: ApiClient,
) -> int:
    duplicate_log = temp_root / "duplicate-launch.log"
    with duplicate_log.open("wb") as handle:
        duplicate = subprocess.Popen(
            [str(executable)],
            cwd=str(temp_root),
            env=dict(environment),
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            return_code = int(duplicate.wait(timeout=30))
        except subprocess.TimeoutExpired as exc:
            try:
                os.killpg(duplicate.pid, signal.SIGTERM)
                duplicate.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    os.killpg(duplicate.pid, signal.SIGKILL)
                except OSError:
                    pass
            raise SmokeFailure("A duplicate CRATOR launch did not exit promptly.") from exc
    require(return_code == 0, f"Duplicate CRATOR launch exited with status {return_code}.")
    require(first.process is not None and first.process.poll() is None, "Duplicate launch stopped the first app.")
    first.wait_for_health(client, timeout=5)
    return duplicate.pid


def graceful_shutdown(client: ApiClient, candidate: CandidateProcess) -> None:
    response = client.request("POST", "/shutdown")
    require(response.get("ok") is True, f"Shutdown API did not acknowledge: {response}")
    return_code = candidate.wait_for_exit(timeout=30)
    require(return_code == 0, f"Candidate exited with status {return_code} after shutdown.")
    wait_for_port_release(timeout=30)


def log_tail(path: Path, line_count: int = 80) -> str:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-line_count:])


def run_smoke(app_argument: Path, job_timeout: float) -> dict[str, Any]:
    bundle, executable = candidate_paths(app_argument)
    source_inputs = (REPOSITORY_ROOT / "inputs" / "Input_1.jpeg", REPOSITORY_ROOT / "inputs" / "Input_2.jpeg")
    for source in source_inputs:
        require(source.is_file(), f"Baseline input is missing: {source}")
    source_hashes = {source: sha256_file(source) for source in source_inputs}

    assert_port_free()
    with tempfile.TemporaryDirectory(prefix="crator_macos_candidate_smoke_") as temp_name:
        temp_root = Path(temp_name).resolve()
        home = temp_root / "home"
        home.mkdir()
        (temp_root / "tmp").mkdir()
        environment = isolated_environment(home, temp_root / "tmp")
        client = ApiClient()
        first = CandidateProcess(executable, environment, temp_root / "candidate-first.log")
        second: CandidateProcess | None = None
        try:
            nested_inputs = temp_root / "omr-input"
            jpg_inputs = temp_root / "jpg-input"
            prepare_nested_inputs(source_inputs, nested_inputs)
            prepare_nested_inputs(source_inputs, jpg_inputs)

            first.start()
            health = first.wait_for_health(client)
            duplicate_pid = verify_duplicate_launch(
                executable, environment, temp_root, first, client
            )

            updater = verify_updater_status(client)
            session_one, one_worker = run_omr(
                client,
                bundle=bundle,
                inputs_dir=nested_inputs,
                output_dir=temp_root / "omr-one-worker",
                workers=1,
                timeout=job_timeout,
            )
            recent_log_lines = verify_recent_logs(client, session_one)
            _session_four, four_worker = run_omr(
                client,
                bundle=bundle,
                inputs_dir=nested_inputs,
                output_dir=temp_root / "omr-four-workers",
                workers=4,
                timeout=job_timeout,
            )
            require(
                one_worker.csv_bytes == four_worker.csv_bytes,
                "One-worker and four-worker CSV bytes differ "
                f"({one_worker.csv_sha256} != {four_worker.csv_sha256}).",
            )

            _jpg_session, jpg_images = run_jpg_compression(
                client,
                inputs_dir=jpg_inputs,
                output_dir=temp_root / "jpg-output",
                timeout=job_timeout,
            )
            marker, template_path = save_template_marker(client, home)
            first_pid = first.pid
            graceful_shutdown(client, first)

            # Relaunch with the same disposable HOME to prove user templates are
            # persistent, while the real user's Application Support remains untouched.
            second = CandidateProcess(executable, environment, temp_root / "candidate-second.log")
            second.start()
            second_health = second.wait_for_health(client)
            verify_template_marker(client, marker, template_path)
            second_pid = second.pid
            graceful_shutdown(client, second)

            normal_logs = "\n".join(
                (log_tail(first.log_path, 10000), log_tail(second.log_path, 10000))
            )
            require(
                "Matplotlib is building the font cache" not in normal_logs,
                "Normal packaged startup/OMR unexpectedly built the Matplotlib cache.",
            )
            matplotlib_cache = (
                home
                / "Library"
                / "Caches"
                / "org.crator.omr"
                / "matplotlib"
            )
            font_lists = tuple(matplotlib_cache.glob("fontlist-*.json"))
            require(
                not font_lists,
                "Normal packaged startup/OMR created a Matplotlib font list: "
                + ", ".join(str(path) for path in font_lists),
            )

            for source, original_hash in source_hashes.items():
                require(
                    sha256_file(source) == original_hash,
                    f"Source baseline input was modified: {source}",
                )
            return {
                "app": str(bundle),
                "health": health,
                "relaunchHealth": second_health,
                "firstPid": first_pid,
                "duplicatePid": duplicate_pid,
                "secondPid": second_pid,
                "omrRows": len(one_worker.rows),
                "omrColumns": len(one_worker.headers),
                "omrCsvSha256": one_worker.csv_sha256,
                "accessDatabasesVerified": 2,
                "recentLogLines": recent_log_lines,
                "jpgImagesVerified": len(jpg_images),
                "normalMatplotlibFontLists": len(font_lists),
                "templatePersistence": True,
                "updater": {
                    "platform": updater.get("platform"),
                    "installMode": updater.get("installMode"),
                    "assetName": updater.get("assetName"),
                },
                "portReleased": True,
            }
        except Exception as exc:
            first_tail = log_tail(first.log_path)
            second_tail = log_tail(second.log_path) if second is not None else ""
            diagnostic = ""
            if first_tail:
                diagnostic += f"\n\n--- first launch log tail ---\n{first_tail}"
            if second_tail:
                diagnostic += f"\n\n--- second launch log tail ---\n{second_tail}"
            if isinstance(exc, SmokeFailure):
                raise SmokeFailure(str(exc) + diagnostic) from exc
            raise SmokeFailure(f"Unexpected smoke-test error: {exc}{diagnostic}") from exc
        finally:
            if second is not None:
                second.best_effort_graceful_cleanup(client)
            first.best_effort_graceful_cleanup(client)
            if second is not None:
                second.force_cleanup()
            first.force_cleanup()
            try:
                wait_for_port_release(timeout=10)
            except SmokeFailure:
                # The primary exception, if any, is more useful.  A successful run
                # already asserts release through both graceful-shutdown calls.
                pass


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run isolated black-box smoke tests against a built CRATOR.app."
    )
    parser.add_argument(
        "--app",
        type=Path,
        default=REPOSITORY_ROOT / "macos" / "dist" / "CRATOR.app",
        help="Path to CRATOR.app (default: macos/dist/CRATOR.app).",
    )
    parser.add_argument(
        "--job-timeout",
        type=float,
        default=600.0,
        help="Timeout in seconds for each OMR/JPG job (default: 600).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parse_args(argv)
    try:
        require(arguments.job_timeout > 0, "--job-timeout must be positive.")
        result = run_smoke(arguments.app, arguments.job_timeout)
    except SmokeFailure as exc:
        print(f"CRATOR macOS candidate smoke FAILED: {exc}", file=sys.stderr)
        return 1
    print("CRATOR macOS candidate smoke PASSED")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
