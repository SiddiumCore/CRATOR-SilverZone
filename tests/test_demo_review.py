"""Independent Phase 3 attacks, using only synthetic data and TEST signatures."""

import json
import os
import queue
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import numpy as np
import pytest

from licence_helpers import FP_A, FP_B, sign
from src.licensing.client import LicenceError, OfflineError
from src.licensing.demo import require_batch, sheet_records
from src.licensing.envelope import unb64url
from src.licensing.manager import LicenceManager
from src.licensing.store import atomic_json
from test_demo_batches import ORIGIN, ROOT, demo

PERMANENT_ERRORS = (
    "not_allowed", "ticket_not_found", "ticket_mismatch", "seal_mismatch", "key_revoked", "key_not_found",
)


def stop_background(manager):
    manager.close()
    if manager._thread:
        manager._thread.join(2)


def prepared_batch(demo, tmp_path, *, count=2, name="batch", seal=True):
    from src.generic.runner import run_generic

    _client, _server, manager = demo
    stop_background(manager)
    envelope = manager.demo_ticket(count, str(uuid.uuid4()))
    ticket_path = tmp_path / (name + "_ticket.json")
    atomic_json(ticket_path, envelope)
    output = tmp_path / name
    run_generic(
        ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad",
        num_threads=1, skip_export=True, ticket_path=ticket_path,
    )
    manager.finish_demo(output, envelope)
    if seal:
        manager.retry_pending_seals(force=True)
    return output, envelope


def file_bytes(folder):
    return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}


@pytest.mark.parametrize("code", PERMANENT_ERRORS)
@pytest.mark.parametrize("folder_state", ["current", "replaced", "moved"])
def test_permanent_seal_refusals_stop_and_survive_restart(demo, tmp_path, code, folder_state):
    client, server, manager = demo
    output, envelope = prepared_batch(demo, tmp_path, seal=False)
    ticket = json.loads(unb64url(envelope["payload"]))
    record = output / ".crator"
    if folder_state == "replaced":
        summary = json.loads((record / "run.json").read_text())
        summary["demo"]["runId"] = str(uuid.uuid4())
        atomic_json(record / "run.json", summary)
    elif folder_state == "moved":
        output.rename(tmp_path / "moved_batch")
    server.error = code
    before_calls = len(server.calls)
    manager.retry_pending_seals(force=True)
    assert not manager._state["pendingSeals"]
    assert ticket["ticketId"] not in manager._state["preparedDemo"]
    if folder_state == "current":
        failed = json.loads((record / "seal.failed.json").read_text())
        assert failed == {"code": code, "runId": ticket["runId"], "ticketId": ticket["ticketId"]}
        assert not (record / "seal.pending.json").exists()
        with pytest.raises(LicenceError) as caught:
            require_batch(manager, output)
        assert caught.value.code == "demo_seal_failed"
        client.post("/api/runs/open", json={"dir": str(output)}, headers=ORIGIN)
        summary = client.get("/api/runs/summary", params={"dir": str(output)}).json()
        assert not summary["sealPending"] and summary["sealFailure"] == code
    else:
        assert not (record / "seal.failed.json").exists()
    manager.retry_pending_seals(force=True)
    fresh = LicenceManager(tmp_path / "user", enforced=True)
    fresh.load_local()
    try:
        fresh.retry_pending_seals(force=True)
        assert not fresh._state["pendingSeals"]
        assert len(server.calls) == before_calls + 1
    finally:
        fresh.close()


@pytest.mark.parametrize("code", ["offline", "server_error", "rate_limited", "key_paused"])
def test_transient_seal_refusals_keep_backoff(demo, tmp_path, monkeypatch, code):
    _client, server, manager = demo
    output, _envelope = prepared_batch(demo, tmp_path, seal=False)
    if code == "offline":
        def offline(*_args):
            raise OfflineError()
        monkeypatch.setattr(manager._client, "post", offline)
    else:
        server.error = code
    manager.retry_pending_seals(force=True)
    pending = manager._state["pendingSeals"][0]
    assert pending["failures"] == 1 and pending["nextAttempt"] > manager._now()
    assert not (output / ".crator/seal.failed.json").exists()


def test_demo_final_summary_written_once_with_demo(demo, tmp_path, monkeypatch):
    from src.generic.runner import run_generic

    _client, _server, manager = demo
    stop_background(manager)
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    path = tmp_path / "ticket.json"
    atomic_json(path, envelope)
    writes = []
    original = Path.write_text

    def observe(path, data, *args, **kwargs):
        if path.name == "run.json":
            writes.append(json.loads(data))
        return original(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", observe)
    summary = run_generic(
        ROOT / "inputs", tmp_path / "once", ROOT / "templates/library/silverzone-olympiad",
        num_threads=1, skip_export=True, ticket_path=path,
    )
    assert len(writes) == 1 and writes[0] == summary and "demo" in writes[0]


def test_demo_mark_accepts_grayscale():
    from src.licensing.marks import mark_image

    original = np.full((600, 500), 255, np.uint8)
    marked = mark_image(original.copy(), [])
    assert marked.shape == original.shape and marked.dtype == original.dtype
    changed = marked != original
    assert changed.any() and marked[changed].min() >= 200
    colour = np.repeat(original[:, :, None], 3, axis=2)
    assert np.array_equal(mark_image(colour, [])[:, :, 0], marked)


@pytest.mark.parametrize("attack", [
    "removed", "index", "grant", "run", "ticket_id", "demo_type", "ticket_deleted", "seal_deleted",
    "seal_edited", "seal_ticket", "copied_seal", "other_pc", "handmade", "added", "hash",
])
def test_evaluate_attacks_refused_at_every_entry(demo, tmp_path, attack):
    from agent.eval_worker import evaluation_worker
    from src.scoring.pipeline import run_evaluation

    client, _server, manager = demo
    output, envelope = prepared_batch(demo, tmp_path)
    record = output / ".crator"
    summary = json.loads((record / "run.json").read_text())
    rows = sheet_records(record)
    expected_code = "demo_batch_invalid"
    if attack == "removed":
        rows.pop()
    elif attack == "index":
        rows[0]["i"] = 99
    elif attack == "added":
        rows.append({**rows[0], "i": 99})
    elif attack == "hash":
        rows[0]["sha256"] = "f" * 64
    elif attack == "grant":
        summary["demo"]["granted"] += 10000
    elif attack == "run":
        summary["demo"]["runId"] = str(uuid.uuid4())
    elif attack == "ticket_id":
        summary["demo"]["ticketId"] = "t_OTHER"
    elif attack == "demo_type":
        summary["demo"] = ["invalid"]
    elif attack == "ticket_deleted":
        (record / "ticket.json").unlink()
    elif attack == "seal_deleted":
        (record / "seal.json").unlink()
        expected_code = "demo_seal_pending"
    elif attack == "seal_edited":
        seal = json.loads((record / "seal.json").read_text())
        data = json.loads(unb64url(seal["payload"]))
        data["used"] = 0
        atomic_json(record / "seal.json", {**seal, "payload": sign(data)["payload"]})
    elif attack == "seal_ticket":
        atomic_json(record / "seal.json", envelope)
    elif attack == "copied_seal":
        other, _ = prepared_batch(demo, tmp_path, name="other")
        shutil.copyfile(other / ".crator/seal.json", record / "seal.json")
    elif attack == "other_pc":
        seal = json.loads((record / "seal.json").read_text())
        data = json.loads(unb64url(seal["payload"]))
        data["pcId"] = "p_OTHER"
        atomic_json(record / "seal.json", sign(data))
    elif attack == "handmade":
        (record / "seal.json").unlink()
        (record / "ticket.json").unlink()
        summary.pop("demo")
    atomic_json(record / "run.json", summary)
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    before = file_bytes(output)
    client.post("/api/runs/open", json={"dir": str(output)}, headers=ORIGIN)
    response = client.post("/api/eval/run", json={"dir": str(output)}, headers=ORIGIN)
    assert response.status_code == 403 and response.json()["code"] == expected_code, response.text
    with pytest.raises(LicenceError) as caught:
        run_evaluation(output, report=False)
    assert caught.value.code == expected_code
    messages = queue.Queue()
    evaluation_worker(str(output), None, [], False, False, messages)
    failure = messages.get_nowait()
    assert failure[0] == "error" and str(caught.value) in failure[1]
    assert file_bytes(output) == before


def test_pending_ticket_handwriting_refuses_handmade_and_edited_summary(demo, tmp_path):
    from src.generic.handwriting import run_handwriting_extraction

    _client, _server, manager = demo
    output, _ = prepared_batch(demo, tmp_path, seal=False)
    require_batch(manager, output, handwriting=True)
    record = output / ".crator"
    summary = json.loads((record / "run.json").read_text())
    summary["demo"]["granted"] += 1
    atomic_json(record / "run.json", summary)
    before = file_bytes(output)
    with pytest.raises(LicenceError):
        run_handwriting_extraction(
            ROOT / "inputs", record, record / "template", record_path=record / "sheets.jsonl",
        )
    assert file_bytes(output) == before
    summary.pop("demo")
    atomic_json(record / "run.json", summary)
    (record / "ticket.json").unlink()
    with pytest.raises(LicenceError):
        require_batch(manager, output, handwriting=True)


@pytest.mark.parametrize("attack", ["pc", "expired", "edited", "forged", "type", "key", "ended"])
def test_direct_runner_refuses_bad_tickets_without_touching_outputs(demo, tmp_path, attack):
    from src.generic.runner import run_generic
    from src.licensing.demo import DemoRunError

    _client, server, manager = demo
    stop_background(manager)
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    data = json.loads(unb64url(envelope["payload"]))
    if attack == "pc":
        data["pcId"] = "p_OTHER"
    elif attack == "expired":
        data["expires"] = server.now
    elif attack == "edited":
        data["granted"] = 10000
    elif attack == "type":
        data["t"] = "seal"
    elif attack == "key":
        data["keyId"] = "k_OTHER"
    elif attack == "ended":
        data["demoEndsAt"] = server.now
    envelope = sign(data) if attack not in ("edited", "forged") else {
        **envelope, "payload": sign(data)["payload"],
        "sig": "A" * 86 if attack == "forged" else envelope["sig"],
    }
    path = tmp_path / "bad_ticket.json"
    atomic_json(path, envelope)
    output = tmp_path / "preserve"
    atomic_json(output / ".crator/run.json", {"old": True})
    atomic_json(output / ".crator.new/run.json", {"staging": True})
    (output / "results.csv").write_bytes(b"synthetic saved results\n")
    before = file_bytes(output)
    with pytest.raises(DemoRunError) as caught:
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad", ticket_path=path)
    assert caught.value.exit_code == 25
    assert file_bytes(output) == before


def test_ten_sheet_ticket_refuses_eleven_after_counting(demo, tmp_path):
    from src.generic.runner import run_generic
    from src.licensing.demo import DemoRunError

    _client, _server, manager = demo
    stop_background(manager)
    scans = tmp_path / "scans"
    scans.mkdir()
    for index in range(10):
        shutil.copyfile(ROOT / "inputs/Input_1.jpeg", scans / f"sheet_{index}.jpeg")
    envelope = manager.demo_ticket(10, str(uuid.uuid4()))
    path = tmp_path / "ticket.json"
    atomic_json(path, envelope)
    shutil.copyfile(ROOT / "inputs/Input_1.jpeg", scans / "sheet_10.jpeg")
    output = tmp_path / "preserve"
    atomic_json(output / ".crator/run.json", {"old": True})
    atomic_json(output / ".crator.new/run.json", {"staging": True})
    before = file_bytes(output)
    with pytest.raises(DemoRunError) as caught:
        run_generic(scans, output, ROOT / "templates/library/silverzone-olympiad", ticket_path=path)
    assert caught.value.exit_code == 27
    assert file_bytes(output) == before


def test_killed_runner_seals_exact_journal_and_refunds(demo, tmp_path):
    from test_demo_batches import wait_for

    _client, server, manager = demo
    stop_background(manager)
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    path = tmp_path / "ticket.json"
    atomic_json(path, envelope)
    output = tmp_path / "killed"
    ready = tmp_path / "first_record_written"
    child = tmp_path / "kill_runner_TEST.py"
    child.write_text(
        "import sys, threading\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from src.generic.runner import GenericRun\n"
        "def progress(message):\n"
        "    if 'processed=1 ' in message:\n"
        "        Path(sys.argv[4]).touch()\n"
        "        threading.Event().wait()\n"
        "root = Path(sys.argv[1])\n"
        "GenericRun(root / 'inputs', Path(sys.argv[2]), root / 'templates/library/silverzone-olympiad',\n"
        "           num_threads=1, ticket_path=Path(sys.argv[3]), progress=progress).run()\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [sys.executable, str(child), str(ROOT), str(output), str(path), str(ready)],
        cwd=ROOT, env=os.environ.copy(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        wait_for(ready.exists)
        assert len(sheet_records(output / ".crator.new")) == 1
    finally:
        proc.kill()
        proc.wait(timeout=10)
    manager.finish_demo(output, envelope)
    pending = manager._state["pendingSeals"][0]
    assert pending["used"] == 1
    manager.retry_pending_seals(force=True)
    seal = json.loads(unb64url(json.loads((output / ".crator/seal.json").read_text())["payload"]))
    assert seal["used"] == len(sheet_records(output / ".crator")) == 1
    assert seal["digest"] == pending["digest"]
    assert server.scans_left == 9999
    require_batch(manager, output)


def test_seven_days_and_rollback_refuse_direct_scans(demo, tmp_path):
    from src.generic.runner import run_generic
    from src.licensing.clock import DAY

    _client, server, manager = demo
    stop_background(manager)
    original_now = manager._now
    near_end = server.now + 7 * DAY - 1
    manager._now = lambda: near_end
    # Obtain a signed ticket just before the cutoff; its six-hour expiry outlives the demo.
    server.now += 7 * DAY - 1
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    path = tmp_path / "ticket.json"
    atomic_json(path, envelope)
    manager._now = lambda: server.now + 1
    output = tmp_path / "preserve"
    atomic_json(output / ".crator/run.json", {"old": True})
    before = file_bytes(output)
    with pytest.raises(LicenceError):
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad", ticket_path=path)
    assert manager.status()["reason"] == "demo_ended"
    manager._now = lambda: server.now - 7 * DAY
    assert manager.status()["reason"] == "clock_behind"
    with pytest.raises(LicenceError):
        run_generic(ROOT / "inputs", output, ROOT / "templates/library/silverzone-olympiad", ticket_path=path)
    assert file_bytes(output) == before
    manager._now = original_now


@pytest.mark.parametrize("signed_hmac", [False, True])
def test_editing_state_balance_never_grants_scans(demo, tmp_path, signed_hmac):
    from src.generic.runner import run_generic
    from src.licensing.store import LicenceStore

    _client, server, manager = demo
    stop_background(manager)
    server.scans_left = 0
    manager.refresh()
    state_path = manager._store.folder / "state.json"
    state = json.loads(state_path.read_text())
    state["demoBalance"] = {"keyId": manager._lease["keyId"], "pcId": manager._lease["pcId"], "scansLeft": 1000000}
    if signed_hmac:
        state["hmac"] = LicenceStore._hmac(state, FP_A)
    atomic_json(state_path, state)
    fresh = LicenceManager(tmp_path / "user", enforced=True)
    fresh.load_local()
    try:
        with pytest.raises(LicenceError):
            fresh.demo_ticket(1, str(uuid.uuid4()))
        with pytest.raises(LicenceError):
            run_generic(ROOT / "inputs", tmp_path / "no_ticket", ROOT / "templates/library/silverzone-olympiad")
        assert not (tmp_path / "no_ticket").exists()
        assert server.scans_left == 0
    finally:
        fresh.close()


@pytest.mark.parametrize("damage", ["byte", "magic", "empty", "plain"])
@pytest.mark.parametrize("archive", [False, True])
def test_corrupt_template_imports_preserve_library(demo, tmp_path, damage, archive):
    import io
    import zipfile
    from src.engine.template_documents import registered_codec, TemplateLocked

    client, _server, manager = demo
    stop_background(manager)
    data = registered_codec().encode(b'{"synthetic":true}')
    if damage == "byte":
        data = data[:-1] + bytes([data[-1] ^ 1])
    elif damage == "magic":
        data = b"WRONG" + data[5:]
    elif damage == "empty":
        data = b""
    else:
        data = b'{"synthetic":true}'
    name = "template.locked"
    if archive:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zipped:
            zipped.writestr(name, data)
        data, name = buffer.getvalue(), "damaged.zip"
    library = tmp_path / "user/templates"
    library.mkdir(parents=True, exist_ok=True)
    (library / "keep.txt").write_bytes(b"existing template asset")
    before = file_bytes(library)
    response = client.post("/api/templates/import", files={"file": (name, data)}, headers=ORIGIN)
    message = "The uploaded file is empty." if damage == "empty" and not archive else str(TemplateLocked())
    assert response.status_code == 400 and response.json()["detail"] == message
    assert file_bytes(library) == before


@pytest.mark.parametrize("endpoint", ["/templates?kind=main", "/session/unused/open_template"])
def test_legacy_template_exports_refused_in_demo(demo, tmp_path, endpoint):
    client, _server, manager = demo
    stop_background(manager)
    before = file_bytes(tmp_path / "user")
    if endpoint.startswith("/templates?"):
        response = client.get(endpoint)
    else:
        response = client.post(endpoint, data={"kind": "main"}, headers=ORIGIN)
    assert response.status_code == 403 and response.json()["code"] == "template_export_demo", response.text
    # The read/export refusal does not change saved templates.
    assert file_bytes(tmp_path / "user/templates") == {
        name.removeprefix("templates/"): data for name, data in before.items() if name.startswith("templates/")
    }


def test_phase_two_and_three_lines_are_readable():
    paths = [*sorted((ROOT / "src/licensing").glob("*.py")), ROOT / "agent/licence.py",
             ROOT / "web/src/components/Licence.tsx"]
    violations = []
    for path in paths:
        for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if len(line) >= 140:
                violations.append(f"{path.relative_to(ROOT)}:{index}: {len(line)}")
    for name in ("src/generic/runner.py", "agent/app.py"):
        diff = subprocess.check_output(["git", "diff", "987e7a1", "--", name], cwd=ROOT).decode("utf-8")
        for line in diff.splitlines():
            if line.startswith("+") and not line.startswith("+++") and len(line[1:]) >= 140:
                violations.append(f"{name}: added line has {len(line[1:])} characters")
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize("name", [
    "src/licensing/client.py", "src/licensing/fingerprint.py", "src/licensing/store.py", "agent/licence.py",
])
def test_readability_only_python_edits_preserve_ast(name):
    import ast

    baseline = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=ROOT).decode("utf-8")
    current = (ROOT / name).read_text(encoding="utf-8")
    assert ast.dump(ast.parse(current)) == ast.dump(ast.parse(baseline))


def test_marks_leave_csv_access_input_and_zone_crops_unchanged(demo, tmp_path, monkeypatch):
    from src.engine.template_documents import read_template, write_template
    from src.generic.export import build_outputs
    from src.generic.runner import run_generic
    from src.tools import access_export

    _client, server, manager = demo
    stop_background(manager)
    document = read_template(ROOT / "templates/library/silverzone-olympiad")
    document["crator"]["zones"].append({
        "id": "crop_TEST", "kind": "image", "name": "Crop TEST", "rect": [100, 100, 150, 150],
    })
    source = tmp_path / "source"
    shutil.copytree(ROOT / "templates/library/silverzone-olympiad", source)
    write_template(source, document)
    envelope = manager.demo_ticket(2, str(uuid.uuid4()))
    ticket_path = tmp_path / "ticket.json"
    atomic_json(ticket_path, envelope)
    output = tmp_path / "crops"
    run_generic(ROOT / "inputs", output, source, ticket_path=ticket_path, skip_export=True)
    crops = file_bytes(output / "zone_images")
    assert len(crops) == 2
    exported = []

    def access_boundary(csv_path):
        path = Path(csv_path)
        data = path.read_bytes()
        exported.append(data)
        # Inspect the exact input to the unchanged native Access backend;
        # no Office installation or COM process is needed for this boundary test.
        database = path.with_suffix(".accdb")
        database.write_bytes(b"TEST Access input\n" + data)
        return access_export.AccessExportResult(True, path, database, "TEST", rows_exported=2)

    monkeypatch.setattr(access_export, "export_csv_to_access", access_boundary)
    outputs = []
    for mode in ("demo", "paid", "dev"):
        if mode == "paid":
            server.kind = "paid"
            manager.refresh()
        elif mode == "dev":
            monkeypatch.setenv("CRATOR_LICENSING", "off")
        result = build_outputs(output, formats=["csv", "xlsx", "accdb"])
        outputs.append((Path(result["csv"]).read_bytes(), Path(result["accdb"]).read_bytes()))
        assert file_bytes(output / "zone_images") == crops
    assert outputs[0] == outputs[1] == outputs[2]
    assert exported[0] == exported[1] == exported[2]


@pytest.mark.parametrize("endpoint", ["legacy", "library"])
def test_agent_new_template_save_without_lease_is_friendly(demo, tmp_path, monkeypatch, endpoint):
    from agent.app import create_app
    from fastapi.testclient import TestClient
    from src.engine.template_documents import read_template

    _client, _server, manager = demo
    stop_background(manager)
    document = read_template(ROOT / "templates/library/silverzone-olympiad")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "unlicensed"))
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(tmp_path / "resources"))
    with TestClient(create_app()) as client:
        client.app.state.licence_manager.load_local()
        if endpoint == "legacy":
            response = client.post("/templates", data={"content": json.dumps(document)}, headers=ORIGIN)
        else:
            response = client.post("/api/templates", json={"document": document}, headers=ORIGIN)
        assert response.status_code == 403 and response.json()["code"] == "template_activation", response.text
        assert response.json()["message"] == "Activate CRATOR or a demo to save templates."
    assert not list((tmp_path / "resources").rglob("template.json"))
    assert not list((tmp_path / "unlicensed/templates").rglob("template.json"))
