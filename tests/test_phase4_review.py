"""Independent privacy attacks using synthetic scans and loopback transports only."""

import copy
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from licence_helpers import key
from telemetry_helpers import shipped_legal, terms
from test_privacy_acceptance import ORIGIN, ROOT, app_client
from test_licence_worker_e2e import real_worker

PRIVATE = [
    "Rahul Sharma 10B", "Delhi Public School", "WindowsUser_TEST",
    "आरव शर्मा", "दिल्ली विद्यालय", "தமிழ் மாணவர்", "李明 学校", "Zoë O'Neil 🧑‍🎓",
    'Class "Private"',
]


def evidence(name, raw):
    if os.environ.get("CRATOR_P4_REVIEW"):
        folder = Path(os.environ["CRATOR_P4_REVIEW"])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(raw)


def assert_private_absent(raw, root):
    text = raw.decode("utf-8").lower()
    for marker in [*PRIVATE, str(root), "Siddh"]:
        assert marker.lower() not in text
        assert json.dumps(marker, ensure_ascii=True)[1:-1].lower() not in text
    assert not re.search(r"[a-z]:[\\/]", text)
    assert "\\" not in text


def batch(client, root, name):
    inputs = root / name / "WindowsUser_TEST" / "Scans"
    output = root / name / "WindowsUser_TEST" / "Results"
    inputs.mkdir(parents=True)
    sample = ROOT / "samples/community/UPSC-mock"
    shutil.copyfile(sample / "scan-angles/angle-1.jpg", inputs / "Zoë O'Neil 🧑‍🎓.jpg")
    from src.generic.fields import import_legacy

    document = import_legacy(json.loads((sample / "template.json").read_text(encoding="utf-8")))
    document["crator"]["name"] = " | ".join(PRIVATE)
    saved = client.post("/api/templates", json={"document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    response = client.post(f"/session/{session}/run", data={
        "templateId": saved.json()["template"]["id"], "inputDirPath": str(inputs),
        "outputDirPath": str(output), "numThreads": "1", "outputFormats": "csv", "handwriting": "false",
    }, headers=ORIGIN)
    return session, output, response


def completed(client, session):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = client.get(f"/session/{session}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            return status
        time.sleep(.05)
    pytest.fail("Synthetic batch did not finish")


def capture_transport(server, upstream=None):
    captured = []
    original = server.http.RequestHandlerClass.do_POST

    def post(handler):
        if handler.path != "/v1/telemetry":
            return original(handler)
        raw = handler.rfile.read(int(handler.headers["Content-Length"]))
        captured.append(raw)
        if upstream:
            request = urllib.request.Request(upstream + handler.path, data=raw,
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=10) as reply:
                response = reply.read()
        else:
            response = json.dumps({"ok": True, "accepted": len(json.loads(raw)["reports"])}).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(response)

    server.http.RequestHandlerClass.do_POST = post
    return captured


def admin(base, route, body=None):
    request = urllib.request.Request(base + "/admin/api/" + route,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Host": "admin.test", "X-Dev-Admin": "owner@test.invalid"})
    with urllib.request.urlopen(request, timeout=10) as reply:
        return json.load(reply)


@pytest.mark.parametrize("transport", ["fake", pytest.param("worker", marks=[
    pytest.mark.worker_e2e,
    pytest.mark.skipif(os.environ.get("CRATOR_E2E_WORKER") != "1", reason="opt-in local Worker integration"),
])])
def test_full_batches_and_errors_cannot_leak_on_the_wire(app_client, monkeypatch, request, transport):
    client, manager, server, root = app_client
    server.now = int(time.time())
    manager._now = lambda: server.now
    manager.usage.now = lambda: server.now
    upstream = None
    if transport == "worker":
        upstream = request.getfixturevalue("real_worker")
        made = admin(upstream, "keys", {"type": "paid", "count": 1})["keys"][0]
        monkeypatch.setenv("CRATOR_LICENCE_API", upstream)
        manager.activate(made["key"], terms=terms())
        monkeypatch.setenv("CRATOR_LICENCE_API", server.url)
    else:
        manager.activate(key(), terms=terms())
    captured = capture_transport(server, upstream)
    for name in ["Rahul Sharma 10B Delhi Public School", "आरव शर्मा दिल्ली विद्यालय", "தமிழ் மாணவர் 李明 学校 Zoë O'Neil 🧑‍🎓"]:
        session, output, response = batch(client, root, name)
        assert response.status_code == 200, response.text
        assert completed(client, session)["state"] == "done"
        sheets = client.get("/api/runs/sheets", params={"dir": str(output)}).json()["sheets"]
        assert len(sheets) == 1
        column = next(iter(sheets[0]["values"]))
        assert client.post("/api/runs/sheet/edit", headers=ORIGIN, json={
            "dir": str(output), "i": sheets[0]["i"], "values": {column: " | ".join(PRIVATE)},
        }).status_code == 200

    import agent.app as agent_app

    original = subprocess.Popen
    message = str(root / "आरव शर्मा" / "WindowsUser_TEST") + " | " + " | ".join(PRIVATE)

    def failed_start(*args, **kwargs):
        raise OSError(message)

    monkeypatch.setattr(agent_app.subprocess, "Popen", failed_start)
    session, _, response = batch(client, root, "agent failure")
    # Start answers at once (ADR-056): a reader that cannot be started ends the run, with the reason, as an error.
    assert response.status_code == 200, response.text
    failed = completed(client, session)
    assert failed["state"] == "error" and "WindowsUser_TEST" in failed["error"]

    def failed_runner(command, *args, **kwargs):
        if any(str(part).endswith("main.py") for part in command):
            code = (
                "import sys,runpy; from src.generic import runner; "
                "runner.run_generic=lambda *a,**k: (_ for _ in ()).throw(RuntimeError(" + repr(message) + ")); "
                "sys.argv=" + repr(command[1:]) + "; runpy.run_path('main.py',run_name='__main__')"
            )
            return original([sys.executable, "-X", "utf8", "-c", code], *args, **kwargs)
        return original(command, *args, **kwargs)

    monkeypatch.setattr(agent_app.subprocess, "Popen", failed_runner)
    session, output, response = batch(client, root, "runner failure")
    assert response.status_code == 200, response.text
    assert completed(client, session)["state"] == "error"
    assert any("WindowsUser_TEST" in file.read_text(encoding="utf-8", errors="replace")
               for file in (root / "work").rglob("*.log"))
    monkeypatch.setattr(agent_app.subprocess, "Popen", original)
    manager.usage.flush(force=True)
    queued = b"".join(file.read_bytes() for file in manager.usage.folder.glob("????-??-??.json"))
    assert_private_absent(queued, root)
    manager.usage.now = lambda: server.now + 86400
    preview = client.get("/api/usage/preview").content
    report = json.loads(preview)["reports"][0]
    assert report["use"]["sheetsRead"] == 3
    assert report["use"]["batches"]["finished"] == 3
    assert report["use"]["batches"]["failed"] == 2
    assert report["health"]["errors"]
    assert manager.usage.send(manager._client, manager.status()["installId"]) == 1
    assert captured == [preview]
    assert_private_absent(preview, root)
    evidence(f"{transport}_queued_TEST.json", queued)
    evidence(f"{transport}_request_TEST.json", captured[0])
    if upstream:
        from test_licence_worker_e2e import WORKER

        env = {**os.environ, "WRANGLER_SEND_METRICS": "false", "WRANGLER_HIDE_BANNER": "true"}
        result = subprocess.run([
            "npx.cmd" if os.name == "nt" else "npx", "wrangler", "d1", "execute", "crator-licence-test",
            "--env", "test", "--local", "--persist-to", str(root / "d1_TEST_state"),
            "--command", "SELECT report_json FROM telemetry_daily", "--json",
        ], cwd=WORKER, env=env, check=True, capture_output=True, timeout=60)
        rows = json.loads(result.stdout)[0]["results"]
        assert len(rows) == 1 and json.loads(rows[0]["report_json"]) == report


@pytest.mark.parametrize("payload", [
    "unknown-chapter", "C:\\Users\\WindowsUser_TEST\\Rahul Sharma 10B", "x" * 20000,
    {"student": "आरव शर्मा"}, ["Zoë O'Neil 🧑‍🎓"], None,
])
def test_usage_endpoint_injections_and_repeats(app_client, payload):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    for _ in range(3):
        assert client.post("/api/usage/guide", json={"chapter": payload}, headers=ORIGIN).status_code == 400
        for route in ("heartbeat", "crash"):
            assert client.post("/api/usage/" + route, json=payload, headers=ORIGIN).status_code == 200
    manager.usage.flush(force=True)
    queued = b"".join(file.read_bytes() for file in manager.usage.folder.glob("????-??-??.json"))
    assert_private_absent(queued, root)
    report = json.loads(queued)["report"]
    assert report["use"]["minutesOpen"] == 1
    assert report["use"]["guideChapters"] == []
    assert sum(item["count"] for item in report["health"]["crashes"]) == 3
    assert "x" * 100 not in queued.decode()


@pytest.mark.parametrize("patch", [
    {"institution": ""}, {"institution": "   "}, {"institution": "x" * 121},
    {"institution": "School\x00Name"}, {"institution": "School\nName"}, {"institution": "School\x85Name"},
    {"version": "2026-10-1"}, {"privacyVersion": "2026-10-1"},
])
def test_activation_api_rejects_invalid_and_stale_acceptance(app_client, patch):
    client, manager, server, root = app_client
    for route in ("activate", "offline-request"):
        response = client.post("/api/licence/" + route, headers=ORIGIN,
                               json={"key": key(), "terms": {**terms(), **patch}})
        assert response.status_code == 400
    assert not server.calls
    assert manager.can_scan()[0] is False


def test_paid_switch_restarts_clean_and_ignores_all_events_while_off(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    usage = manager.usage
    usage.count("use.sheetsRead", 123)
    usage.flush(force=True)
    assert client.post("/api/usage", json={"enabled": False}, headers=ORIGIN).status_code == 200
    usage.facts = lambda: pytest.fail("Disabled statistics read computer details")
    for route, body in [("heartbeat", {}), ("guide", {"chapter": "privacy"}), ("crash", {})]:
        assert client.post("/api/usage/" + route, json=body, headers=ORIGIN).status_code == 200
    usage.count("use.sheetsRead", 999)
    usage.measure("health.startupMs", 999)
    usage.fault(ValueError(" | ".join(PRIVATE)), test_paid_switch_restarts_clean_and_ignores_all_events_while_off)
    assert not usage.flush(force=True)
    assert not usage._pending and not list(usage.folder.glob("*.json"))
    assert client.post("/api/usage", json={"enabled": True}, headers=ORIGIN).status_code == 200
    from telemetry_helpers import COMPUTER

    usage.facts = lambda: copy.deepcopy(COMPUTER)
    usage.count("use.sheetsRead", 7)
    usage.flush(force=True)
    saved = json.loads(next(usage.folder.glob("????-??-??.json")).read_text())
    assert saved["report"]["use"]["sheetsRead"] == 7
    assert saved["report"]["use"]["guideChapters"] == []
    assert saved["report"]["health"]["crashes"] == []


def test_shutdown_handler_forces_recent_counts_to_disk(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    usage = manager.usage
    usage.count("use.sheetsRead", 10)
    usage.flush(force=True)
    usage.count("use.sheetsRead", 5)
    assert not usage.flush()
    handlers = client.app.router.on_shutdown
    for handler in handlers:
        handler()
    saved = json.loads(next(usage.folder.glob("????-??-??.json")).read_text())
    assert saved["report"]["use"]["sheetsRead"] == 15


def test_app_exit_endpoint_flushes_counts_before_forced_exit(app_client, monkeypatch):
    import agent.app as agent_app

    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    usage = manager.usage
    usage.count("use.sheetsRead", 10)
    usage.flush(force=True)
    usage.count("use.sheetsRead", 5)
    assert not usage.flush()
    observed = []
    exited = threading.Event()

    def exit_process(code):
        saved = json.loads(next(usage.folder.glob("????-??-??.json")).read_text())
        observed.append((code, saved["report"]["use"]["sheetsRead"]))
        exited.set()

    monkeypatch.setattr(agent_app.os, "_exit", exit_process)
    assert client.post("/shutdown", headers=ORIGIN).status_code == 200
    assert exited.wait(5)
    assert observed == [(0, 15)]


def test_relative_account_path_cannot_be_recorded_as_a_time_zone():
    from src.licensing.computer import _text
    from src.licensing.telemetry import validate_telemetry
    from telemetry_helpers import maximal_report

    report = maximal_report()
    report["computer"]["timeZone"] = "Users/WindowsUser_TEST"
    assert validate_telemetry(report) == "report.computer.timeZone"
    assert _text("timeZone", "Users/WindowsUser_TEST", "UTC") == "UTC"
    assert _text("timeZone", "Asia/Kolkata", "UTC") == "Asia/Kolkata"


def test_raising_bundled_acceptance_requires_new_agreement(app_client, tmp_path, monkeypatch):
    from src.licensing import legal

    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    bundle = tmp_path / "bundled"
    (bundle / "legal").mkdir(parents=True)
    for name in ("terms", "privacy"):
        shutil.copyfile(ROOT / "legal" / f"{name}.md", bundle / "legal" / f"{name}.md")
    path = bundle / "legal/terms.md"
    content = path.read_text(encoding="utf-8")
    version, acceptance = shipped_legal("terms"), shipped_legal("terms", "acceptance")
    later = lambda value: re.sub(r"[0-9]+$", lambda number: str(int(number.group()) + 1), value)  # noqa: E731
    path.write_text(content.replace(f"version: {version}", f"version: {later(version)}"), encoding="utf-8")
    monkeypatch.setattr(legal, "resource_root", lambda: bundle)
    legal.versions.cache_clear()
    try:
        # A text-only version can be published without requiring another agreement.
        assert manager.can_scan()[0] is True
        # Raising acceptance to the new text's version requires agreement from anyone who accepted an older one.
        path.write_text(path.read_text(encoding="utf-8").replace(f"acceptance: {acceptance}",
                                                                 f"acceptance: {later(version)}"), encoding="utf-8")
        legal.versions.cache_clear()
        assert manager.can_scan() == (False, "terms_required")
        assert client.get("/api/runs").status_code == 200
        accepted = {**terms(), "version": later(version)}
        assert client.post("/api/licence/terms", json=accepted, headers=ORIGIN).status_code == 200
        manager.refresh()
        manager.refresh()
        renewals = [body for route, body, _ in server.calls if route == "/v1/renew"]
        assert sum("terms" in body for body in renewals) == 1
        assert manager.can_scan()[0] is True
    finally:
        legal.versions.cache_clear()
