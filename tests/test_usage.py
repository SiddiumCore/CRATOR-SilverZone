import copy
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from telemetry_helpers import APP, COMPUTER, maximal_report
from src.licensing.telemetry import SCHEMA, NUMBERS, validate_telemetry
from src.licensing.usage import UsageRecorder, fault_identity, wire_bytes

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2027, 1, 16, tzinfo=timezone.utc).timestamp()


def recorder(folder, **options):
    return UsageRecorder(folder, enabled=options.pop("enabled", lambda: True), app=APP,
                         facts=lambda: copy.deepcopy(COMPUTER), schedule=False, now=lambda: NOW - 86400, **options)


def test_maximal_report_is_the_shared_worker_fixture():
    report = maximal_report()
    assert validate_telemetry(report) is None
    path = ROOT / "tests/fixtures/licensing/telemetry_full_TEST.json"
    assert json.loads(path.read_text(encoding="utf-8")) == report
    assert len(wire_bytes({"install": "123e4567-e89b-42d3-a456-426614174000", "reports": [report]})) < 65536


def test_legal_copies_are_identical_and_chapters_are_allowlisted():
    import re
    from src.licensing.usage import GUIDE_CHAPTERS

    for name in ("privacy", "terms", "refund", "contact"):
        assert (ROOT / f"legal/{name}.md").read_bytes() == (ROOT / f"web/src/legal/{name}.md").read_bytes()
    chapters = {re.search(r"^id: (.+)$", file.read_text(encoding="utf-8"), re.M)[1]
                for file in (ROOT / "web/src/guide/content").glob("*.md")}
    assert chapters == GUIDE_CHAPTERS


def test_frozen_legal_and_schema_use_bundle_not_writable_mac_resource_cache(tmp_path, monkeypatch):
    from src.licensing.telemetry import resource_root

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle_TEST"), raising=False)
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(tmp_path / "writable_runtime_TEST"))
    assert resource_root() == tmp_path / "bundle_TEST"


@pytest.mark.parametrize("method,args", [
    ("count", ("Rahul Sharma",)), ("count", ("use.sheetsRead", "10")), ("count", ("use.sheetsRead", True)),
    ("count", ("use.sheetsRead", -1)), ("count", ("computer.cores", 3)), ("count", ("health.startupMs",)),
    ("measure", ("use.sheetsRead", 1)), ("measure", ("health.startupMs", float("nan"))),
    ("measure", ("health.startupMs", "C:/student")), ("guide", ("rahul-sharma",)),
])
def test_user_text_unknown_names_and_invalid_numbers_are_refused(tmp_path, method, args):
    value = recorder(tmp_path)
    with pytest.raises(ValueError):
        getattr(value, method)(*args)
    assert not list(tmp_path.iterdir())


def test_unknown_names_are_ignored_only_in_frozen_builds(tmp_path, monkeypatch):
    value = recorder(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    value.count("studentName")
    assert not value._pending


def test_off_records_nothing_and_reads_no_facts(tmp_path):
    value = recorder(tmp_path / "usage", enabled=lambda: False)
    value.facts = lambda: pytest.fail("No computer facts when off")
    value.count("use.appStarts")
    value.guide("privacy")
    value.measure("health.startupMs", 100)
    value.fault(ValueError("private"), test_off_records_nothing_and_reads_no_facts)
    assert not value.flush()
    assert value.preview("TEST")["reports"] == []
    assert not value.folder.exists()


def test_forced_flush_on_exit_writes_every_pending_day_despite_the_throttle(tmp_path):
    clock = [0]
    now = [datetime(2027, 1, 15, 23, 59, tzinfo=timezone.utc).timestamp()]
    value = UsageRecorder(tmp_path, enabled=lambda: True, app=APP, facts=lambda: copy.deepcopy(COMPUTER),
                          schedule=False, now=lambda: now[0], monotonic=lambda: clock[0])
    value.count("use.sheetsRead", 10)
    assert value.flush()
    value.count("use.sheetsRead", 5)
    now[0] += 120  # the next UTC day
    value.count("use.sheetsRead", 7)
    clock[0] = 1
    assert not value.flush()  # throttled during normal running
    assert value.flush(force=True)  # the app is closing: nothing may be lost
    first = json.loads((tmp_path / "2027-01-15.json").read_text())["report"]
    second = json.loads((tmp_path / "2027-01-16.json").read_text())["report"]
    assert (first["use"]["sheetsRead"], second["use"]["sheetsRead"]) == (15, 7)


def test_thirty_second_throttle_and_median_across_recorders(tmp_path):
    clock = [0]
    a = recorder(tmp_path, monotonic=lambda: clock[0])
    b = recorder(tmp_path, monotonic=lambda: clock[0])
    a.count("use.sheetsRead", 10)
    a.measure("use.sheetsPerMinuteMedian", 20)
    assert a.flush()
    a.count("use.sheetsRead", 5)
    clock[0] = 29.99
    assert not a.flush()
    b.count("use.sheetsRead", 20)
    b.measure("use.sheetsPerMinuteMedian", 100)
    assert b.flush()
    clock[0] = 30
    a.measure("use.sheetsPerMinuteMedian", 40)
    assert a.flush()
    report = json.loads((tmp_path / "2027-01-15.json").read_text())["report"]
    assert report["use"]["sheetsRead"] == 35
    assert report["use"]["sheetsPerMinuteMedian"] == 40


def test_cross_process_merge(tmp_path):
    code = """
import sys
from pathlib import Path
from telemetry_helpers import APP, COMPUTER
from src.licensing.usage import UsageRecorder
r = UsageRecorder(Path(sys.argv[1]), enabled=lambda: True, app=APP, facts=lambda: COMPUTER,
                  now=lambda: 1800057600, schedule=False)
r.count('use.sheetsRead', 7)
r.flush()
"""
    env = {**os.environ, "PYTHONPATH": str(ROOT) + os.pathsep + str(ROOT / "tests")}
    children = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                for _ in range(4)]
    for child in children:
        stdout, stderr = child.communicate(timeout=30)
        assert child.returncode == 0, stderr.decode()
    files = list(tmp_path.glob("????-??-??.json"))
    assert len(files) == 1
    assert json.loads(files[0].read_text())["report"]["use"]["sheetsRead"] == 28


def test_recording_does_not_wait_for_computer_facts_or_disk_io(tmp_path):
    import threading

    started, release, recorded = threading.Event(), threading.Event(), threading.Event()
    value = recorder(tmp_path)

    def facts():
        started.set()
        assert release.wait(5)
        return copy.deepcopy(COMPUTER)
    value.facts = facts
    value.count("use.appStarts")
    writer = threading.Thread(target=value.flush)
    writer.start()
    try:
        assert started.wait(5)
        counter = threading.Thread(target=lambda: (value.count("use.sheetsRead", 10), recorded.set()))
        counter.start()
        assert recorded.wait(2), "The event sink must not wait for optional IO"
        counter.join(2)
    finally:
        release.set()
        writer.join(5)
    assert any(name == "use.sheetsRead" for events in value._pending.values() for _, name, _ in events)


def test_preview_cannot_replay_events_flushed_while_it_waits_for_disk_lock(tmp_path, monkeypatch):
    import threading
    from contextlib import contextmanager
    from src.licensing import usage

    waiting, release = threading.Event(), threading.Event()
    value = recorder(tmp_path)
    value.count("use.sheetsRead", 3)
    value.now = lambda: NOW
    original_lock = usage.file_lock

    @contextmanager
    def delayed_lock(folder):
        if threading.current_thread().name == "preview_TEST":
            waiting.set()
            assert release.wait(5)
        with original_lock(folder):
            yield
    monkeypatch.setattr(usage, "file_lock", delayed_lock)
    reports = []
    reader = threading.Thread(target=lambda: reports.append(value.preview("TEST")), name="preview_TEST")
    reader.start()
    try:
        assert waiting.wait(5)
        assert value.flush()
    finally:
        release.set()
        reader.join(5)
    assert reports[0]["reports"][0]["use"]["sheetsRead"] == 3


def test_telemetry_http_body_is_exactly_the_preview_serialization(tmp_path, monkeypatch):
    from src.licensing import client
    from types import SimpleNamespace

    value = recorder(tmp_path)
    value.count("use.sheetsRead", 3)
    value.now = lambda: NOW
    body = value.preview("123e4567-e89b-42d3-a456-426614174000")
    captured = []

    class Reply:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, limit):
            return b'{"ok":true,"accepted":1}'

    def opened(request, timeout):
        captured.append(request.data)
        assert request.full_url == "http://127.0.0.1:18804/v1/telemetry"
        return Reply()
    monkeypatch.setenv("CRATOR_LICENCE_API", "http://127.0.0.1:18804")
    monkeypatch.setattr(client.urllib.request, "build_opener", lambda *args: SimpleNamespace(open=opened))
    assert client.LicenceClient().post("telemetry", body) == {"ok": True, "accepted": 1}
    assert captured == [wire_bytes(body)]


def test_midnight_flush_writes_one_day_per_30_seconds_and_retry_preserves_counts(tmp_path, monkeypatch):
    from src.licensing import usage

    clock = [0]
    value = recorder(tmp_path, monotonic=lambda: clock[0])
    value.count("use.sheetsRead", 3)
    value.now = lambda: NOW
    value.count("use.sheetsRead", 5)
    write = usage.atomic_json

    def fail_second(path, body):
        if path.stem == "2027-01-16":
            raise OSError("TEST disk failure")
        write(path, body)
    monkeypatch.setattr(usage, "atomic_json", fail_second)
    assert value.flush()
    assert not (tmp_path / "2027-01-16.json").exists()
    assert not value.flush()
    clock[0] = 30
    with pytest.raises(OSError):
        value.flush()
    assert set(value._pending) == {"2027-01-16"}
    monkeypatch.setattr(usage, "atomic_json", write)
    clock[0] = 60
    assert value.flush()
    assert json.loads((tmp_path / "2027-01-15.json").read_text())["report"]["use"]["sheetsRead"] == 3
    assert json.loads((tmp_path / "2027-01-16.json").read_text())["report"]["use"]["sheetsRead"] == 5


def test_disk_retry_does_not_mutate_fault_events_and_buffered_accepted_counts_are_deleted(tmp_path, monkeypatch):
    from src.licensing import usage

    clock = [0]
    value = recorder(tmp_path, monotonic=lambda: clock[0])
    value.fault(ValueError(), test_cross_process_merge)
    value.fault(ValueError(), test_cross_process_merge)
    write = usage.atomic_json

    def failed_write(*args):
        raise OSError("TEST write failure")
    monkeypatch.setattr(usage, "atomic_json", failed_write)
    with pytest.raises(OSError):
        value.flush()
    monkeypatch.setattr(usage, "atomic_json", write)
    clock[0] = 30
    assert value.flush()
    value.count("use.sheetsRead", 2)
    value.now = lambda: NOW
    body = value.preview("TEST")
    assert body["reports"][0]["health"]["errors"][0]["count"] == 2
    assert body["reports"][0]["use"]["sheetsRead"] == 2

    class Client:
        def post(self, route, sent):
            assert sent == body
            return {"ok": True, "accepted": 1}
    assert value.send(Client(), "TEST") == 1
    assert not value.preview("TEST")["reports"] and not value._pending
    assert not list(tmp_path.glob("????-??-??.json"))


def test_exception_hooks_preserve_previous_hooks_even_if_optional_recording_fails(monkeypatch):
    import threading
    from types import SimpleNamespace
    from src.licensing import crashes

    calls = []
    system = lambda *args: calls.append("system")
    thread = lambda args: calls.append("thread")
    monkeypatch.setattr(sys, "excepthook", system)
    monkeypatch.setattr(threading, "excepthook", thread)

    class Sink:
        def fault(self, error, location, *, crash):
            assert location.__module__ == __name__ and crash is True
            assert "student" not in location.__qualname__
            raise OSError("TEST optional recorder error")
    restore = crashes.install(Sink())
    try:
        try:
            raise RuntimeError("Rahul Sharma C:\\Users\\student")
        except RuntimeError as error:
            sys.excepthook(type(error), error, error.__traceback__)
            threading.excepthook(SimpleNamespace(exc_value=error, exc_traceback=error.__traceback__))
        assert calls == ["system", "thread"]
    finally:
        restore()
    assert sys.excepthook is system and threading.excepthook is thread


def test_agent_counts_only_numeric_template_and_result_summaries(tmp_path, monkeypatch):
    from src.licensing import metrics
    from agent.usage_events import batch_started, batch_finished, exported, handwriting_counts
    from src.licensing.store import atomic_json

    value = recorder(tmp_path / "usage")
    monkeypatch.setattr(metrics, "recorder", value)
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    batch_started({"name": "Rahul Sharma", "crator": {"fields": [{}, {}], "zones": [
        {"kind": "barcode"}, {"kind": "qr"}, {"kind": "icr"}, {"kind": "handwriting"}, {"kind": "image"},
    ]}})
    batch_finished("done", {"counts": {"total": 100}, "rate": 40})
    batch_finished("error", {"counts": {"total": 5}})
    batch_finished("stopped", {"counts": {"total": 3}})
    exported(["xlsx", "csv", "pdf", "images", "Rahul Sharma"])
    atomic_json(tmp_path / "run/reading-counts.json", {"offline": 3, "ai": 2, "name": "Student"})
    handwriting_counts(tmp_path / "run")
    assert value.flush()
    report = json.loads((value.folder / "2027-01-15.json").read_text())["report"]
    assert report["use"]["fieldKinds"] == {"bubbleGroups": 2, "codes": 2, "boxedDigits": 1, "handwritingBoxes": 1}
    assert report["use"]["batches"] == {"started": 1, "finished": 1, "failed": 1, "cancelled": 1}
    assert report["use"]["sheetsRead"] == 108 and report["use"]["sheetsPerMinuteMedian"] == 40
    assert report["use"]["exports"] == {"xlsx": 1, "csv": 1, "pdf": 1, "images": 1}
    assert report["use"]["handwritingOfflineBoxes"] == 3 and report["use"]["readWithAiBoxes"] == 2
    assert report["health"]["errors"][0]["type"] == "ChildProcessError"
    assert "Rahul" not in json.dumps(report) and "Student" not in json.dumps(report)


def test_visible_minute_heartbeat_is_throttled_and_browser_crash_text_is_never_read(tmp_path):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from agent.usage import build_usage_router

    clock = [0]
    value = recorder(tmp_path)
    manager = SimpleNamespace(usage=value, statistics_enabled=lambda: True)
    app = FastAPI()
    app.include_router(build_usage_router(lambda: manager, monotonic=lambda: clock[0]))
    with TestClient(app) as client:
        assert client.post("/api/usage/heartbeat").status_code == 200
        assert client.post("/api/usage/heartbeat").status_code == 200
        clock[0] = 59
        client.post("/api/usage/heartbeat")
        clock[0] = 60
        client.post("/api/usage/heartbeat")
        client.post("/api/usage/crash", json={"message": "Rahul Sharma C:\\Users\\student"})
    value.flush()
    report = json.loads((value.folder / "2027-01-15.json").read_text())["report"]
    assert report["use"]["minutesOpen"] == 2 and report["health"]["crashes"][0]["count"] == 1
    assert "Rahul" not in json.dumps(report) and "student" not in json.dumps(report)


@pytest.mark.parametrize("state,current,outcome", [
    ("updated", True, "ok"), ("failed", True, "failed"), ("rolled_back", True, "failed"),
    ("downloaded", True, "ok"), ("downloaded", False, None),
])
def test_update_outcomes_wait_for_ready_statistics_and_record_once(tmp_path, monkeypatch, state, current, outcome):
    from agent.updater import APP_VERSION, UpdateManager
    from src.licensing import metrics
    from src.licensing.store import atomic_json

    enabled = [False]
    value = recorder(tmp_path / "usage", enabled=lambda: enabled[0])
    monkeypatch.setattr(metrics, "recorder", value)
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    status_path = tmp_path / "status_TEST.json"
    atomic_json(status_path, {"state": state, "latestVersion": APP_VERSION if current else "99.99.99"})
    manager = UpdateManager(lambda: False, supported=False, status_path=status_path, registry_reader=lambda: False)
    assert not value._pending
    enabled[0] = True
    manager.status()
    manager.status()
    if outcome:
        assert value.flush()
        report = json.loads((value.folder / "2027-01-15.json").read_text())["report"]
        assert report["health"]["updateInstalls"][outcome] == 1
        assert json.loads(status_path.read_text())["usageRecorded"] is True
    else:
        assert not value._pending


def test_every_schema_number_validates_and_caps(tmp_path):
    value = recorder(tmp_path)
    from src.licensing.usage import MEASUREMENTS

    for name, rule in NUMBERS.items():
        if name.startswith(("use.", "health.")):
            method = value.measure if name in MEASUREMENTS else value.count
            method(name, rule["maximum"] + 1)
    value.flush()
    report = json.loads((tmp_path / "2027-01-15.json").read_text())["report"]
    assert validate_telemetry(report) is None


@pytest.mark.parametrize("field,bad", [
    ("day", "2027-01-15/student"), ("app.channel", "custom"), ("computer.cpu", "C:\\Users\\Rahul"),
    ("computer.timeZone", "India Standard Time"), ("computer.cores", True), ("use.sheetsRead", float("inf")),
    ("use.guideChapters", ["rahul-sharma"]), ("health.errors", [{"message": "student"}]),
])
def test_validator_rejects_private_or_invalid_fields(field, bad):
    from src.licensing.usage import _set
    report = maximal_report()
    _set(report, field, bad)
    assert validate_telemetry(report).startswith("report." + field)


def test_validator_does_not_echo_unknown_names():
    report = maximal_report()
    report["use"]["Rahul Sharma"] = "secret"
    assert validate_telemetry(report) == "report.use.additionalProperties"


def test_validator_matches_json_schema_for_numeric_boundaries():
    from jsonschema import Draft202012Validator
    from src.licensing.usage import _set

    validator = Draft202012Validator(SCHEMA)
    for name, rule in NUMBERS.items():
        for number in (rule["minimum"], rule["maximum"], rule["minimum"] - 1, rule["maximum"] + 1, True, "student"):
            report = maximal_report()
            _set(report, name, number)
            assert (validate_telemetry(report) is None) == validator.is_valid(report), (name, number)


def test_native_facts_have_an_explicit_seam_and_unsafe_strings_are_removed():
    from src.licensing.computer import computer_facts, WINDOWS_ZONES
    from src.licensing.usage import _set

    value = computer_facts({"is": True, "vendor": "VMware"}, collect=lambda: {
        **COMPUTER, "cpu": "C:\\Users\\student", "gpu": "GPU\nprivate", "timeZone": "Asia/Kolkata",
    })
    assert value["cpu"] == value["gpu"] == "Unknown"
    assert value["vm"] is True and value["vmVendor"] == "VMware"
    for zone in WINDOWS_ZONES.values():
        report = maximal_report()
        _set(report, "computer.timeZone", zone)
        assert validate_telemetry(report) is None


def test_computer_facts_read_once_a_day_and_upload_keeps_concurrent_updates(tmp_path):
    value = recorder(tmp_path)
    reads = []
    value.facts = lambda: reads.append(1) or copy.deepcopy(COMPUTER)
    value.count("use.sheetsRead", 1)
    value.now = lambda: NOW
    assert value.preview("TEST")["reports"][0]["use"]["sheetsRead"] == 1
    assert value.preview("TEST")["reports"][0]["use"]["sheetsRead"] == 1
    assert reads == [1]
    value.flush()
    other = recorder(tmp_path)

    class Client:
        def post(self, route, body):
            other.count("use.sheetsRead", 2)
            other.flush()
            return {"ok": True, "accepted": 1}
    assert value.send(Client(), "TEST") == 1
    assert value.preview("TEST")["reports"][0]["use"]["sheetsRead"] == 3


def test_callable_fault_metadata():
    class Endpoint:
        name = "Rahul Sharma"

        def __call__(self):
            pass

    fault = fault_identity(ValueError("Delhi Public School"), Endpoint())
    assert fault["module"] == __name__
    assert fault["function"].endswith("Endpoint___call__")
    assert "Rahul" not in json.dumps(fault) and "Delhi" not in json.dumps(fault)


def test_faults_contain_metadata_only_and_count_errors_and_crashes(tmp_path):
    a = fault_identity(ValueError("C:\\Users\\Rahul Sharma\\student.jpeg"), test_faults_contain_metadata_only_and_count_errors_and_crashes)
    b = fault_identity(ValueError("a different message"), test_faults_contain_metadata_only_and_count_errors_and_crashes)
    assert a == b
    assert "Rahul" not in json.dumps(a)
    value = recorder(tmp_path)
    value.fault(ValueError("private"), test_cross_process_merge)
    value.fault(ValueError("different"), test_cross_process_merge)
    value.fault(RuntimeError("student"), test_cross_process_merge, crash=True)
    value.flush()
    report = json.loads((tmp_path / "2027-01-15.json").read_text())["report"]
    assert report["health"]["errors"][0]["count"] == 2
    assert report["health"]["crashes"][0]["count"] == 1
    assert validate_telemetry(report) is None


def test_queue_trim_completed_days_31_limit_and_daily_retry(tmp_path):
    value = recorder(tmp_path)
    value.now = lambda: NOW
    today = datetime.fromtimestamp(NOW, timezone.utc).date()
    from datetime import timedelta
    from src.licensing.store import atomic_json
    for age in range(45):
        day = (today - timedelta(days=age)).isoformat()
        report = maximal_report()
        report["day"] = day
        atomic_json(tmp_path / f"{day}.json", {"report": report, "rates": []})
    # A full report fits; queue splits by both day count and UTF-8 byte count.
    body = value.preview("TEST")
    assert 1 <= len(body["reports"]) <= 31
    assert all(item["day"] < today.isoformat() for item in body["reports"])
    assert len(list(tmp_path.glob("????-??-??.json"))) == 41
    assert len(wire_bytes(body)) <= 65536

    class Client:
        calls = 0
        accepted = 0
        def post(self, route, sent):
            self.calls += 1
            assert route == "telemetry" and sent == body
            if self.calls == 1:
                raise OSError("offline")
            return {"ok": True, "accepted": len(sent["reports"])}
    client = Client()
    assert value.send(client, "TEST") == 0
    assert value.send(client, "TEST") == 0 and client.calls == 1
    value.now = lambda: NOW + 86400
    body = value.preview("TEST")
    accepted = value.send(client, "TEST")
    assert accepted == len(body["reports"])
    assert all(not (tmp_path / f"{report['day']}.json").exists() for report in body["reports"])
