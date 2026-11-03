"""Demo batches, adversarial records and offline confirmation; loopback only."""

from telemetry_helpers import terms as terms_for_test
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from licence_helpers import FP_A, FP_B, VM, FakeServer, key, sign
from src.engine import template_documents as documents
from src.licensing import runtime
from src.licensing.client import LicenceError
from src.licensing.demo import DemoRunError, checked_ticket, require_batch, sheet_digest, sheet_records
from src.licensing.envelope import unb64url
from src.licensing.manager import LicenceManager
from src.licensing.store import atomic_json

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:18789"}


@pytest.fixture
def demo(tmp_path, monkeypatch):
    from agent.config import AgentConfig
    from agent.app import create_app

    previous = (documents.registered_codec(), runtime._manager, runtime._demo_mark)
    server = FakeServer()
    server.now, server.kind = int(time.time()), "demo"
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))
    monkeypatch.setenv("CRATOR_LICENCE_API", server.url)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "user"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("CRATOR_EVAL_INPROCESS", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")
    monkeypatch.setattr(AgentConfig, "allowed_origins", [ORIGIN["Origin"]])
    try:
        with TestClient(create_app()) as client:
            response = client.post("/api/licence/activate", json={"key": key(), "terms": terms_for_test()}, headers=ORIGIN)
            assert response.status_code == 200, response.text
            yield client, server, client.app.state.licence_manager
    finally:
        server.close()
        documents.register_codec(previous[0])
        runtime._manager, runtime._demo_mark = previous[1:]


def wait_for(check, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.05)
    pytest.fail("synthetic job did not finish")


def run_sample(client, output):
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    response = client.post(f"/session/{session}/run", data={"templateId": "olympiad-50", "inputDirPath": str(ROOT / "inputs"),
        "outputDirPath": str(output), "numThreads": 1, "outputFormats": "csv,xlsx"}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    def finished():
        status = client.get(f"/session/{session}/status").json()
        return status if status.get("state") in ("done", "error", "stopped") else None
    status = wait_for(finished)
    assert status["state"] == "done", status
    return session


def test_digest_identity_only_and_sorted():
    rows = [{"i": 2, "sha256": "a" * 64, "values": {"Q": "A"}}, {"i": 0, "sha256": ""}]
    assert sheet_digest(rows) == hashlib.sha256(("0:\n2:" + "a" * 64 + "\n").encode()).hexdigest()
    rows[0]["values"]["Q"] = "B"
    assert sheet_digest(rows) == sheet_digest(list(reversed(rows)))
    assert sheet_digest([]) == hashlib.sha256(b"").hexdigest()
    with pytest.raises(ValueError):
        sheet_digest(rows + [rows[0]])


@pytest.mark.parametrize("attack", ["forged", "pc", "expired", "run", "count", "type", "clock"])
def test_ticket_checks(demo, attack):
    _client, server, manager = demo
    run_id = str(uuid.uuid4())
    envelope = manager.demo_ticket(2, run_id)
    data = json.loads(unb64url(envelope["payload"]))
    now = server.now
    if attack == "forged":
        envelope = {**envelope, "sig": sign({"different": True})["sig"]}
    else:
        if attack == "pc": data["pcId"] = "another-PC"
        elif attack == "expired": data["expires"] = now
        elif attack == "run": data["runId"] = str(uuid.uuid4())
        elif attack == "count": data["granted"] = 0
        elif attack == "type": data["t"] = "seal"
        elif attack == "clock": now = data["expires"]
        envelope = sign(data)
    with pytest.raises(DemoRunError) as caught:
        checked_ticket(envelope, manager._lease, FP_A, now, run_id=run_id)
    assert caught.value.exit_code == 25
    with pytest.raises(DemoRunError):
        checked_ticket(sign(data), manager._lease, FP_B, now, run_id=run_id)


def test_agent_run_seal_and_evaluate(demo, tmp_path):
    client, server, manager = demo
    output = tmp_path / "sample"
    run_sample(client, output)
    wait_for(lambda: (output / ".crator/seal.json").exists())
    summary = json.loads((output / ".crator/run.json").read_text())
    assert summary["demo"]["granted"] == 2
    require_batch(manager, output)
    assert server.scans_left == 9998
    assert manager.status()["demo"]["scansLeft"] == 9998
    assert documents.template_file(output / ".crator/template").name == "template.locked"
    response = client.post("/api/eval/run", json={"dir": str(output), "formats": ["xlsx"], "report": False}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    wait_for(lambda: (output / ".crator/evaluation_result.json").exists())
    # Review changes the responses, never the signed image identities.
    edit = client.post("/api/runs/sheet/edit", json={"dir": str(output), "i": 0, "values": {"F001": "D"}}, headers=ORIGIN)
    assert edit.status_code == 200, edit.text
    require_batch(manager, output)
    assert client.get("/api/eval/result", params={"dir": str(output)}).status_code == 200


@pytest.mark.parametrize("attack", ["handmade", "added", "hash", "run", "pc", "forged"])
def test_seal_attacks_refused_in_agent_and_pipeline(demo, tmp_path, attack):
    client, _server, manager = demo
    output = tmp_path / "sample"
    run_sample(client, output)
    wait_for(lambda: (output / ".crator/seal.json").exists())
    record = output / ".crator"
    if attack in ("handmade", "added", "hash"):
        rows = sheet_records(record)
        if attack == "handmade":
            (record / "seal.json").unlink()
            (record / "ticket.json").unlink()
        elif attack == "added": rows.append({**rows[0], "i": 99})
        else: rows[0]["sha256"] = "f" * 64
        (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    else:
        seal = json.loads((record / "seal.json").read_text())
        data = json.loads(unb64url(seal["payload"]))
        if attack == "run": data["runId"] = str(uuid.uuid4())
        elif attack == "pc": data["pcId"] = "another-PC"
        else: data["digest"] = "0" * 64
        atomic_json(record / "seal.json", sign(data) if attack != "forged" else {**seal, "payload": sign(data)["payload"]})
    response = client.post("/api/eval/run", json={"dir": str(output)}, headers=ORIGIN)
    assert response.status_code == 403 and response.json()["code"] == "demo_batch_invalid", response.text
    from src.scoring.pipeline import run_evaluation
    with pytest.raises(LicenceError, match="not read by CRATOR"):
        run_evaluation(output, report=False)
    # A full licence accepts the same batch, including a former demo's records.
    _server.kind = "paid"
    assert client.post("/api/licence/refresh", headers=ORIGIN).json()["state"] == "licensed"
    require_batch(manager, output)


def test_pending_seal_survives_restart_and_returns_unused(demo, tmp_path):
    client, server, manager = demo
    manager.close()
    manager._thread.join(2)
    ticket = manager.demo_ticket(5, str(uuid.uuid4()))
    output = tmp_path / "stopped"
    from src.generic.runner import run_generic
    path = tmp_path / "ticket.json"
    atomic_json(path, ticket)
    run_generic(ROOT / "inputs", output, ROOT / "templates/library/olympiad-50", num_threads=1, skip_export=True, ticket_path=path)
    server.error = "server_error"
    manager.finish_demo(output, ticket)
    manager.retry_pending_seals(force=True)
    assert manager._state["pendingSeals"][0]["used"] == 2
    assert manager._state["pendingSeals"][0]["failures"] == 1
    assert server.scans_left == 9995
    with pytest.raises(LicenceError) as caught: require_batch(manager, output)
    assert caught.value.code == "demo_seal_pending"
    require_batch(manager, output, handwriting=True)
    client.post("/api/runs/open", json={"dir": str(output)}, headers=ORIGIN)
    assert client.get("/api/runs/summary", params={"dir": str(output)}).json()["sealPending"]
    fresh = LicenceManager(tmp_path / "user", enforced=True)
    fresh.load_local()
    assert fresh._state["pendingSeals"]
    server.error = None
    fresh.retry_pending_seals(force=True)
    assert not fresh._state["pendingSeals"] and server.scans_left == 9998
    require_batch(fresh, output)
    assert (output / ".crator/seal.json").exists()
    assert not (output / ".crator/seal.pending.json").exists()
    fresh.close()


@pytest.mark.parametrize("written", [0, 1])
def test_failed_or_stopped_run_seals_only_written_records(demo, tmp_path, written):
    _client, server, manager = demo
    manager.close()
    manager._thread.join(2)
    ticket = manager.demo_ticket(2, str(uuid.uuid4()))
    output = tmp_path / "partial"
    if written:
        from src.generic.runner import run_generic

        atomic_json(tmp_path / "ticket.json", ticket)
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/olympiad-50", num_threads=1,
                    skip_export=True, ticket_path=tmp_path / "ticket.json")
        rows = sheet_records(output / ".crator")[:written]
        (output / ".crator").rename(output / ".crator.new")
        # Simulate a terminated writer's final incomplete line.
        (output / ".crator.new/sheets.jsonl").write_text(json.dumps(rows[0]) + '\n{"i":', encoding="utf-8")
        atomic_json(output / ".crator/run.json", {"oldRun": True})
    manager.finish_demo(output, ticket)
    assert manager._state["pendingSeals"][0]["used"] == written
    manager.retry_pending_seals(force=True)
    assert server.scans_left == 10000 - written
    assert not manager._state["pendingSeals"]
    if written:
        assert json.loads((output / ".crator.prev/run.json").read_text()) == {"oldRun": True}
        assert len(sheet_records(output / ".crator")) == written
        require_batch(manager, output)


def test_seal_offline_backoff_and_worker_gate(demo, tmp_path, monkeypatch):
    import queue
    from agent.eval_worker import evaluation_worker
    from src.licensing.client import OfflineError

    client, _server, manager = demo
    output = tmp_path / "offline"
    manager.close()
    manager._thread.join(2)
    ticket = manager.demo_ticket(2, str(uuid.uuid4()))
    from src.generic.runner import run_generic

    atomic_json(tmp_path / "ticket.json", ticket)
    run_generic(ROOT / "inputs", output, ROOT / "templates/library/olympiad-50", num_threads=1,
                skip_export=True, ticket_path=tmp_path / "ticket.json")
    post = manager._client.post
    def offline(*args): raise OfflineError()
    monkeypatch.setattr(manager._client, "post", offline)
    manager.finish_demo(output, ticket)
    manager.retry_pending_seals(force=True)
    pending = manager._state["pendingSeals"][0]
    assert pending["failures"] == 1 and pending["nextAttempt"] >= int(time.time()) + 59
    manager.retry_pending_seals()
    assert pending["failures"] == 1
    messages = queue.Queue()
    evaluation_worker(str(output), None, [], False, False, messages)
    failure = messages.get_nowait()
    assert failure[0] == "error" and "waiting to be confirmed" in failure[1]
    monkeypatch.setattr(manager._client, "post", post)
    manager.retry_pending_seals(force=True)
    require_batch(manager, output)


def test_runner_distinct_codes_and_cross_output_reuse(demo, tmp_path):
    _client, _server, manager = demo
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    base = [
        sys.executable, str(ROOT / "main.py"), "-i", str(ROOT / "inputs"),
        "--template", str(ROOT / "templates/library/olympiad-50"), "--skipExport", "-t", "1",
    ]
    def run(output, ticket=None):
        command = base + ["-o", str(output)]
        if ticket:
            command += ["--ticket", str(ticket)]
        return subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, timeout=20)
    assert run(tmp_path / "no-ticket").returncode == 24
    path = tmp_path / "ticket.json"
    atomic_json(path, manager.demo_ticket(1, str(uuid.uuid4())))
    short = run(tmp_path / "too-few", path)
    assert short.returncode == 27 and "folder changed" in short.stderr
    atomic_json(path, manager.demo_ticket(2, str(uuid.uuid4())))
    result = run(tmp_path / "one", path)
    assert result.returncode == 0, result.stderr
    assert run(tmp_path / "one", path).returncode == 26
    assert run(tmp_path / "two", path).returncode == 26


@pytest.mark.parametrize("error,code", [
    ("no_scans_left", "demo_not_enough"), ("demo_ended", "demo_ended"),
    ("rate_limited", "rate_limited"), ("offline", "demo_offline"),
])
def test_agent_batch_refusals(demo, tmp_path, error, code, monkeypatch):
    client, server, manager = demo
    if error == "offline":
        monkeypatch.setattr(manager._client, "post", lambda *args: (_ for _ in ()).throw(LicenceError("offline")))
    else:
        server.error = error
        server.scans_left = 1
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    response = client.post(
        f"/session/{session}/run",
        data={"templateId": "olympiad-50", "inputDirPath": str(ROOT / "inputs"),
              "outputDirPath": str(tmp_path / "refused")},
        headers=ORIGIN,
    )
    assert response.status_code in (403, 409), response.text
    assert response.json()["code"] == code
    if error == "no_scans_left":
        assert response.json()["message"] == (
            "This batch has 2 sheets, but your demo has 1 scans left. Choose a smaller folder."
        )
    assert not (tmp_path / "refused/.crator").exists()


def test_zero_balance_gets_count_specific_message(demo, tmp_path):
    client, server, manager = demo
    server.scans_left = 0
    manager.refresh()
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    response = client.post(f"/session/{session}/run", data={"templateId": "olympiad-50",
        "inputDirPath": str(ROOT / "inputs"), "outputDirPath": str(tmp_path / "refused")}, headers=ORIGIN)
    assert response.status_code == 409
    assert response.json()["message"] == "This batch has 2 sheets, but your demo has 0 scans left. Choose a smaller folder."


def test_latest_ticket_balance_can_restore_a_cached_zero_balance(demo):
    _client, server, manager = demo
    server.scans_left = 0
    manager.refresh()
    assert manager.status()["reason"] == "demo_used_up"
    server.scans_left = 5  # another batch has returned its unused reservation
    manager.demo_ticket(2, str(uuid.uuid4()))
    status = manager.status()
    assert status["state"] == "demo" and status["demo"]["scansLeft"] == 3
    assert manager._lease["demo"]["scansLeft"] == 0  # original signed data stays intact


def test_combined_handwriting_and_bubbles_share_ticket_and_codec(demo, tmp_path, monkeypatch):
    from src.generic.runner import run_generic
    from src.generic import handwriting as hw, handwriting_local as local
    from test_handwriting_boxes import _template, _sheets

    _client, server, manager = demo
    manager.close()
    manager._thread.join(2)
    source, scans = _template(tmp_path), _sheets(tmp_path)
    output, stage = tmp_path / "combined", tmp_path / "stage"
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    ticket_path = tmp_path / "ticket.json"
    atomic_json(ticket_path, envelope)
    run_generic(scans, output, source, num_threads=1, hw_stage=stage, skip_export=True, ticket_path=ticket_path)
    codec = documents.registered_codec()
    class FakeLocal:
        def read(self, crops, charsets): return [{"text": "TEST school", "low": False} for _ in crops]
    class FakeAI:
        def extract(self, crops): return {}, []
    monkeypatch.setattr(local, "available", lambda: True)
    monkeypatch.setattr(local.LocalTextReader, "load", lambda: FakeLocal())
    hw.run_handwriting_extraction(scans, output / ".crator", source, extractor=FakeAI(), local_processes=0,
                                 crops_from=stage, ticket_path=ticket_path)
    assert documents.registered_codec() is codec
    assert documents.read_template(output / ".crator/template")
    manager.finish_demo(output, envelope)
    manager.retry_pending_seals(force=True)
    require_batch(manager, output)
    assert server.scans_left == 9998
    assert sum(route == "/v1/demo/ticket" for route, *_ in server.calls) == 1
    assert sum(route == "/v1/demo/seal" for route, *_ in server.calls) == 1


@pytest.mark.parametrize("engine", ["template", "ai-unsure"])
def test_handwriting_reread_skips_changed_image_and_new_files(demo, tmp_path, engine):
    import shutil
    from src.generic.runner import run_generic
    from src.generic import handwriting as hw
    from src.generic.runstore import load_run
    from test_handwriting_boxes import _template, _sheets

    _client, _server, manager = demo
    manager.close()
    manager._thread.join(2)
    source = _template(tmp_path, offline_box=False)
    scans = _sheets(tmp_path)
    output = tmp_path / "handwriting"
    ticket = manager.demo_ticket(2, str(uuid.uuid4()))
    atomic_json(tmp_path / "ticket.json", ticket)
    run_generic(scans, output, source, num_threads=1, skip_export=True, ticket_path=tmp_path / "ticket.json")
    manager.finish_demo(output, ticket)
    manager.retry_pending_seals(force=True)
    record = output / ".crator"
    balance = _server.scans_left
    ticket_calls = sum(route == "/v1/demo/ticket" for route, *_ in _server.calls)
    rows = sheet_records(record)
    changed = Path(rows[0]["path"])
    changed.write_bytes(changed.read_bytes() + b"synthetic changed image")
    shutil.copyfile(scans / "Input_2.jpeg", scans / "new_image.jpeg")
    class FakeAI:
        def __init__(self): self.calls = 0
        def extract(self, crops):
            self.calls += 1
            return {"Parent_Name": "SYNTHETIC"}, []
    reader = FakeAI()
    if engine == "ai-unsure":
        # A handwriting flag is in both readings of a Decide sheet (the batch opens with Intelligence on).
        for row in rows:
            row["values"]["Parent_Name"] = "TEST"
            for layer in (row, row.get("ai") or {"issues": []}):
                layer["issues"].append({"col": "Parent_Name", "code": "icr_low", "msg": "Handwriting unclear"})
        (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        # AI re-reads the template's actual handwriting fields.
        for row in rows:
            row["values"]["Mobile_No"] = "TEST"
            for layer in (row, row.get("ai") or {"issues": []}):
                layer["issues"].append({"col": "Mobile_No", "code": "icr_low", "msg": "Handwriting unclear"})
        (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    hw.run_handwriting_extraction(scans, record, record / "template", info_threads=1, extractor=reader,
        local_processes=0, engine=engine, record_path=record / "sheets.jsonl")
    assert reader.calls == 1
    written = {Path(row["path"]).name: row for row in hw.read_rows(record / hw.FINAL_FILE)}
    assert written[changed.name]["error"] == hw.IMAGE_CHANGED
    assert written[changed.name]["imageChanged"]
    assert "new_image.jpeg" not in written
    _summary, result = load_run(output)
    assert any(issue["msg"] == hw.IMAGE_CHANGED for row in result if row["path"] == str(changed) for issue in row["issues"])
    require_batch(manager, output)
    assert _server.scans_left == balance
    assert sum(route == "/v1/demo/ticket" for route, *_ in _server.calls) == ticket_calls
