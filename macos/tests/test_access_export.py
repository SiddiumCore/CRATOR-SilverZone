from __future__ import annotations

import base64
import csv
import os
import signal
import subprocess
import threading
from pathlib import Path

import pytest

from macos.access_export import backend


def _write_csv(path: Path, headers, rows) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def _mapping_rows(path: Path):
    lines = path.read_text(encoding="ascii").splitlines()
    assert lines[0] == backend.MAPPING_FORMAT_HEADER
    return [
        tuple(base64.b64decode(value).decode("utf-8") for value in line.split("\t"))
        for line in lines[1:]
    ]


def test_runtime_lookup_prefers_bundled_java_and_probes_it(tmp_path, monkeypatch):
    bundled = tmp_path / "runtime" / "Contents" / "Home" / "bin" / "java"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("placeholder", encoding="utf-8")
    bundled.chmod(0o755)
    probes = []

    def fake_probe(path):
        probes.append(path)
        return path == bundled.resolve()

    monkeypatch.setattr(backend, "_probe_java_executable", fake_probe)
    monkeypatch.setattr(backend, "_registered_macos_java", lambda: None)

    resolved = backend.resolve_java_executable(environ={}, search_roots=[tmp_path])

    assert resolved == bundled.resolve()
    assert probes == [bundled.resolve()]


def test_runtime_lookup_rejects_explicit_unusable_java(tmp_path, monkeypatch):
    candidate = tmp_path / "java"
    candidate.write_text("placeholder", encoding="utf-8")
    candidate.chmod(0o755)
    monkeypatch.setattr(backend, "_probe_java_executable", lambda _path: False)

    with pytest.raises(backend.AccessExportDependencyError, match="unusable"):
        backend.resolve_java_executable(candidate, environ={}, search_roots=[])


def test_helper_lookup_supports_bundled_resource_layout(tmp_path):
    jar = (
        tmp_path
        / "macos"
        / "access_export"
        / "lib"
        / backend.HELPER_JAR_NAME
    )
    jar.parent.mkdir(parents=True)
    jar.write_bytes(b"jar")

    assert backend.resolve_helper_jar(environ={}, search_roots=[tmp_path]) == jar.resolve()


def test_helper_lookup_supports_standard_app_bundle_layout(tmp_path):
    contents = tmp_path / "CRATOR.app" / "Contents"
    jar = (
        contents
        / "Resources"
        / "macos"
        / "access_export"
        / "lib"
        / backend.HELPER_JAR_NAME
    )
    jar.parent.mkdir(parents=True)
    jar.write_bytes(b"jar")

    assert backend.resolve_helper_jar(environ={}, search_roots=[contents]) == jar.resolve()



def test_low_level_adapter_forwards_exact_caller_mapping(tmp_path, monkeypatch):
    csv_path = tmp_path / "results with spaces.csv"
    output_path = tmp_path / ".results.tmp.accdb"
    headers = ["Student ID", "A.B", "Unicode"]
    mapping = {
        "Student ID": "Student ID",
        "A.B": "A_B",
        "Unicode": "Name_字段",
    }
    _write_csv(csv_path, headers, [["001F04", "00AA", "नमस्ते"]])
    fake_java = tmp_path / "java"
    fake_jar = tmp_path / "helper.jar"
    fake_java.touch()
    fake_jar.touch()

    monkeypatch.setattr(backend, "resolve_java_executable", lambda _value=None: fake_java)
    monkeypatch.setattr(backend, "resolve_helper_jar", lambda _value=None: fake_jar)

    seen = {}

    def fake_run(command, **kwargs):
        assert kwargs["stdin"] is subprocess.DEVNULL
        assert kwargs["check"] is False
        assert command[:5] == [
            str(fake_java),
            "-Djava.awt.headless=true",
            "-Dfile.encoding=UTF-8",
            "-jar",
            str(fake_jar),
        ]
        arguments = dict(zip(command[6::2], command[7::2]))
        seen["mapping"] = _mapping_rows(Path(arguments["--mapping"]))
        seen["table"] = arguments["--table"]
        Path(arguments["--database"]).write_bytes(b"mock accdb")
        return subprocess.CompletedProcess(
            command, returncode=0, stdout="CRATOR_ACCESS_EXPORT_OK rows=1\n", stderr=""
        )

    monkeypatch.setattr(backend.subprocess, "run", fake_run)

    rows = backend.create_access_database(
        csv_path,
        output_path,
        "FRMDATA",
        headers,
        mapping,
    )

    assert rows == 1
    assert output_path.read_bytes() == b"mock accdb"
    assert seen == {
        "mapping": list(mapping.items()),
        "table": "FRMDATA",
    }


def test_cancellable_adapter_terminates_the_java_process_group(tmp_path, monkeypatch):
    csv_path = tmp_path / "results.csv"
    output_path = tmp_path / ".results.tmp.accdb"
    _write_csv(csv_path, ["ID"], [["001F04"]])
    fake_java = tmp_path / "java"
    fake_jar = tmp_path / "helper.jar"
    fake_java.touch()
    fake_jar.touch()
    cancel_event = threading.Event()
    signals = []
    popen_options = []
    mapping_paths = []

    monkeypatch.setattr(backend, "resolve_java_executable", lambda _value=None: fake_java)
    monkeypatch.setattr(backend, "resolve_helper_jar", lambda _value=None: fake_jar)

    class ControlledJavaProcess:
        pid = 81818
        returncode = None

        def __init__(self, command):
            self.command = command
            self.communicate_calls = 0
            arguments = dict(zip(command[6::2], command[7::2]))
            mapping_paths.append(Path(arguments["--mapping"]))

        def poll(self):
            return self.returncode

        def communicate(self, timeout=None):
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                cancel_event.set()
                raise subprocess.TimeoutExpired(self.command, timeout)
            if self.communicate_calls == 2:
                raise subprocess.TimeoutExpired(self.command, timeout)
            return "", ""

        def terminate(self):
            raise AssertionError("the isolated Java process group must be signalled")

        def kill(self):
            raise AssertionError("the isolated Java process group must be signalled")

    def fake_popen(command, **kwargs):
        popen_options.append(kwargs)
        return ControlledJavaProcess(command)

    def fake_killpg(process_group, sig):
        signals.append((process_group, sig))

    monkeypatch.setattr(backend.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(backend.os, "killpg", fake_killpg)

    with pytest.raises(InterruptedError, match="cancelled"):
        backend.create_access_database(
            csv_path,
            output_path,
            "FRMDATA",
            ["ID"],
            {"ID": "ID"},
            cancel_event=cancel_event,
        )

    assert popen_options and popen_options[0]["start_new_session"] is True
    assert signals == [
        (ControlledJavaProcess.pid, signal.SIGTERM),
        (ControlledJavaProcess.pid, signal.SIGKILL),
    ]
    assert mapping_paths and not mapping_paths[0].exists()
    assert not output_path.exists()


def test_mapping_is_validated_before_java_is_started(tmp_path, monkeypatch):
    csv_path = tmp_path / "results.csv"
    _write_csv(csv_path, ["ID", "Answer"], [["001", "A"]])
    called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("Java must not be started")

    monkeypatch.setattr(backend, "_invoke_helper", fail_if_called)

    with pytest.raises(ValueError, match="Answer"):
        backend.create_access_database(
            csv_path,
            tmp_path / "result.accdb",
            "FRMDATA",
            ["ID", "Answer"],
            {"ID": "ID"},
        )
    assert called is False


def test_duplicate_mapped_names_are_rejected_case_insensitively(tmp_path):
    csv_path = tmp_path / "results.csv"
    _write_csv(csv_path, ["One", "Two"], [["1", "2"]])

    with pytest.raises(ValueError, match="Duplicate"):
        backend.create_access_database(
            csv_path,
            tmp_path / "result.accdb",
            "FRMDATA",
            ["One", "Two"],
            {"One": "Field", "Two": "field"},
        )


def test_atomic_wrapper_preserves_existing_database_on_helper_failure(tmp_path, monkeypatch):
    csv_path = tmp_path / "results.csv"
    accdb_path = tmp_path / "results.accdb"
    _write_csv(csv_path, ["ID"], [["001F04"]])
    accdb_path.write_bytes(b"previous database")

    def fail(*_args, **_kwargs):
        raise backend.AccessExportError("simulated Jackcess failure")

    monkeypatch.setattr(backend, "create_access_database", fail)

    result = backend.export_csv_to_access(csv_path, {"ID": "ID"}, accdb_path)

    assert result.ok is False
    assert accdb_path.read_bytes() == b"previous database"
    assert result.warning_path is not None
    assert "simulated Jackcess failure" in result.warning_path.read_text(encoding="utf-8")
    assert not list(tmp_path.glob(".*.tmp.accdb"))


def test_atomic_wrapper_replaces_output_and_removes_stale_warning(tmp_path, monkeypatch):
    csv_path = tmp_path / "results.csv"
    accdb_path = tmp_path / "results.accdb"
    warning_path = tmp_path / "results_ACCESS_EXPORT_WARNING.txt"
    _write_csv(csv_path, ["ID"], [["0001"], ["0002"]])
    accdb_path.write_bytes(b"old")
    warning_path.write_text("stale", encoding="utf-8")

    def succeed(_csv, target, _table, _headers, _mapping, **_kwargs):
        Path(target).write_bytes(b"new")
        return 2

    monkeypatch.setattr(backend, "create_access_database", succeed)

    result = backend.export_csv_to_access(csv_path, {"ID": "ID"}, accdb_path)

    assert result.ok is True
    assert result.rows_exported == 2
    assert accdb_path.read_bytes() == b"new"
    assert not warning_path.exists()


def test_real_jackcess_round_trip_when_runtime_and_jar_are_available(tmp_path):
    """Automatically becomes an integration test in a built macOS workspace."""

    try:
        java = backend.resolve_java_executable()
        jar = backend.resolve_helper_jar()
    except backend.AccessExportDependencyError as exc:
        pytest.skip(str(exc))

    csv_path = tmp_path / "roundtrip.csv"
    accdb_path = tmp_path / "roundtrip.accdb"
    headers = ["Student.ID", "Code", "Contact", "Notes"]
    mapping = {
        "Student.ID": "Student_ID",
        "Code": "Code",
        "Contact": "Contact",
        "Notes": "Notes",
    }
    _write_csv(
        csv_path,
        headers,
        [
            ["001F04", "00AA", "नमस्ते@example.test", "comma, quote \" and\nnewline"],
            [],  # A physically blank line is ignored, matching csv.DictReader.
            ["000000", "S93400", "", "emoji 😀"],
        ],
    )

    assert backend.create_access_database(
        csv_path,
        accdb_path,
        "FRMDATA",
        headers,
        mapping,
        java_executable=java,
        helper_jar=jar,
        cancel_event=threading.Event(),
    ) == 2
    assert accdb_path.stat().st_size > 0
    assert backend.verify_access_database(
        csv_path,
        accdb_path,
        "FRMDATA",
        headers,
        mapping,
        java_executable=java,
        helper_jar=jar,
    ) == 2
