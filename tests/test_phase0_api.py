"""Protected templates through the real API and real spawned source runners."""

import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import time
import zipfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest

from src.engine import template_documents as documents
from src.generic import runstore
from tests.test_generic_api import ORIGIN, ROOT, _inputs
from tests.test_template_documents import XorCodec


@pytest.fixture
def client(tmp_path, monkeypatch):
    documents.register_codec(None)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GOOGLE_API_KEY", "")
    # The source runner is a fresh interpreter, like the packaged executable.
    # Register the fake codec there explicitly; keep Popen, main, and spawn real.
    original = subprocess.Popen

    def launch(command, *args, **kwargs):
        if isinstance(command, list) and len(command) > 1 and Path(command[1]).name == "main.py":
            codec = documents.registered_codec()
            policy = "locked" if codec and codec.protect_new() else "plain"
            command = command[:1] + ["-m", "tests.codec_worker", policy] + command[2:]
        return original(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", launch)
    from agent.app import create_app

    with TestClient(create_app()) as api:
        yield api
    documents.register_codec(None)


def _post(client, route, **kwargs):
    result = client.post(route, headers=ORIGIN, **kwargs)
    assert result.status_code == 200, result.text
    return result.json()


def _job(client, job):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        status = client.get(f"/api/jobs/{job['id']}").json()
        if status["state"] not in ("running", "queued"):
            assert status["state"] == "done", status
            return status["result"]
        time.sleep(0.05)
    pytest.fail(f"Job timed out: {status}")


def _run(client, inputs, output, template_id):
    session = _post(client, "/session")["sessionId"]
    _post(client, f"/session/{session}/run", data={"templateId": template_id, "inputDirPath": str(inputs),
          "outputDirPath": str(output), "numThreads": "4", "outputFormats": "csv,xlsx"})
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        status = client.get(f"/session/{session}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            assert status["state"] == "done", status
            return runstore.read_summary(output)
        time.sleep(0.05)
    pytest.fail(f"Run timed out: {status}")


def _path(tmp_path, template_id):
    return documents.template_file(tmp_path / "userdata/templates" / template_id)


def test_locked_library_test_calibration_designer_and_drawer(client, tmp_path, monkeypatch):
    documents.register_codec(XorCodec())
    first = _post(client, "/api/templates/silverzone-olympiad/duplicate", json={"name": "Protected exam"})["template"]
    ident = first["id"]
    assert _path(tmp_path, ident).name == documents.LOCKED_NAME
    assert ident in [item["id"] for item in client.get("/api/templates").json()["templates"]]
    document = client.get(f"/api/templates/{ident}").json()["document"]
    document["crator"]["description"] = "saved through API"
    _post(client, "/api/templates", json={"id": ident, "document": document})
    assert documents.read_template(_path(tmp_path, ident))["crator"]["description"] == "saved through API"
    copy_id = _post(client, f"/api/templates/{ident}/duplicate", json={})["template"]["id"]
    assert _path(tmp_path, copy_id).name == documents.LOCKED_NAME
    raw = _path(tmp_path, ident).read_bytes()
    imported = _post(client, "/api/templates/import", files={"file": ("template.locked", raw)})["template"]["id"]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in _path(tmp_path, ident).parent.iterdir():
            archive.write(path, path.name)
    zipped = _post(client, "/api/templates/import", files={"file": ("protected.zip", buffer.getvalue())})["template"]["id"]
    for tid in (imported, zipped):
        assert _path(tmp_path, tid).name == documents.LOCKED_NAME
    # Refusal must happen before any ZIP can be constructed.
    def forbidden(*args, **kwargs):
        pytest.fail("Protected export attempted to construct a ZIP")
    with monkeypatch.context() as patch:
        patch.setattr(zipfile, "ZipFile", forbidden)
        response = client.get(f"/api/templates/{ident}/export")
    assert response.status_code == 400
    assert response.json()["detail"] == str(documents.TemplateLocked())
    assert not response.content.startswith(b"PK") and str(tmp_path) not in response.text
    for name in (documents.PLAIN_NAME, documents.LOCKED_NAME):
        assert client.get(f"/api/templates/{ident}/asset/{name}").status_code == 404
    inputs = _inputs(tmp_path)
    tested = _post(client, "/api/templates/test", json={"templateId": ident, "inputDir": str(inputs), "count": 2})
    plain = _post(client, "/api/templates/test", json={"templateId": "silverzone-olympiad", "inputDir": str(inputs), "count": 2})
    assert [s["values"] for s in tested["sheets"]] == [s["values"] for s in plain["sheets"]]
    auto = _post(client, "/api/templates/calibrate/auto", json={"templateId": ident, "inputDir": str(inputs)})
    assert auto["aligned"] and (auto["dx"], auto["dy"]) == (0, 0)
    calibrated = _post(client, f"/api/templates/{ident}/calibrate", json={"dx": 1, "dy": -1})
    assert not calibrated["copied"] and _path(tmp_path, ident).name == documents.LOCKED_NAME
    design = client.get("/api/design/start", params={"preset": "designer-standard-exam-100"}).json()["design"]
    designed = _post(client, "/api/design/save", json={"design": design, "name": "Protected design"})["template"]["id"]
    reopened = client.get("/api/design/start", params={"templateId": designed}).json()
    _post(client, "/api/design/save", json={"design": reopened["design"], "templateId": designed, "name": "Protected design"})
    assert _path(tmp_path, designed).name == documents.LOCKED_NAME
    from tests.test_drawer_api import _document
    sample = ROOT / "inputs/Input_1.jpeg"
    draft = _post(client, "/api/drawer/document", files={"file": (sample.name, sample.read_bytes(), "image/jpeg")})["draftId"]
    aligned = _post(client, f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"})
    detected = _post(client, "/api/drawer/autodetect", json={"draftId": draft})
    drawn = _post(client, "/api/drawer/save", json={"draftId": draft, "document": _document(aligned, detected, "Protected drawer")})["template"]["id"]
    assert _path(tmp_path, drawn).name == documents.LOCKED_NAME
    assert client.get(f"/api/templates/{drawn}").json()["document"]["crator"]["source"] == "drawer"
    for tid in (ident, copy_id, imported, zipped, designed, drawn):
        assert client.delete(f"/api/templates/{tid}", headers=ORIGIN).status_code == 200
        assert not (tmp_path / "userdata/templates" / tid).exists()


def test_protected_api_actions_without_codec_return_friendly_refusal(client, tmp_path):
    documents.register_codec(XorCodec())
    ident = _post(client, "/api/templates/silverzone-olympiad/duplicate", json={"name": "Unavailable protection"})["template"]["id"]
    documents.register_codec(None)
    requests = [
        ("get", f"/api/templates/{ident}", {}),
        ("post", f"/api/templates/{ident}/duplicate", {"json": {}}),
        ("get", f"/api/templates/{ident}/export", {}),
        ("post", f"/api/templates/{ident}/calibrate", {"json": {"dx": 1}}),
        ("get", "/api/design/start", {"params": {"templateId": ident}}),
    ]
    for method, route, options in requests:
        response = getattr(client, method)(route, headers=ORIGIN, **options)
        assert response.status_code == 400, response.text
        assert str(documents.TemplateLocked()) in response.json()["detail"]
        assert str(tmp_path) not in response.text and not response.content.startswith(b"PK")


@pytest.mark.parametrize("processes", [0, 2])
def test_locked_api_run_spawn_evaluate_hash_and_edit_layers(client, tmp_path, monkeypatch, processes):
    monkeypatch.setenv("CRATOR_RUNNER_PROCESSES", str(processes))
    inputs = _inputs(tmp_path)
    template = _post(client, "/api/templates/silverzone-olympiad/duplicate", json={"name": "Compare"})["template"]["id"]
    plain, locked = tmp_path / "plain/run", tmp_path / "locked/run"
    before = _run(client, inputs, plain, template)
    document = documents.read_template(_path(tmp_path, template))
    documents.register_codec(XorCodec())
    documents.write_template(_path(tmp_path, template).parent, document)
    after = _run(client, inputs, locked, template)
    assert before["workers"]["processes"] == after["workers"]["processes"] == (processes or 1)
    snapshot = locked / ".crator/template"
    assert documents.template_file(snapshot).name == documents.LOCKED_NAME
    assert documents.read_template(snapshot) == documents.read_template(plain / ".crator/template")
    read = lambda out: [json.loads(line) for line in (out / ".crator/sheets.jsonl").read_text().splitlines()]
    assert read(plain) == read(locked)
    assert (plain / "run.csv").read_bytes() == (locked / "run.csv").read_bytes()
    for out in (plain, locked):
        with (out / "run.csv").open(encoding="utf-8-sig") as stream:
            assert "sha256" not in next(csv.reader(stream))
        book = load_workbook(out / "run.xlsx", read_only=True)
        assert "sha256" not in next(book["Results"].values)
        book.close()
    rows = read(locked)
    assert all(row["sha256"] == hashlib.sha256(Path(row["path"]).read_bytes()).hexdigest() for row in rows)
    # Access receives the same CSV header, with no extra record metadata.
    from types import SimpleNamespace
    from src.generic.export import build_outputs
    import src.tools.access_export as access
    received = []
    def export_access(path):
        with Path(path).open(encoding="utf-8-sig") as stream:
            received.append(next(csv.reader(stream)))
        return SimpleNamespace(ok=True, accdb_path=locked / "run.accdb")
    monkeypatch.setattr(access, "export_csv_to_access", export_access)
    build_outputs(locked, formats=["accdb"])
    assert received and "sha256" not in received[0]
    params = {"dir": str(locked)}
    listed = client.get("/api/runs/sheets", params=params).json()
    assert "sha256" not in listed["columns"] and all("sha256" not in s for s in listed["sheets"])
    # Both runstore and the API cache refresh when only the snapshot changes.
    from agent.api import RunCache
    cache = RunCache()
    original = cache.load(locked)[1]
    updated = documents.read_template(snapshot)
    updated["crator"]["description"] = "snapshot changed"
    documents.write_template(snapshot, updated)
    assert cache.load(locked)[1]["meta"]["description"] == "snapshot changed"
    assert cache.load(locked)[1] is not original
    assert runstore.load_template_meta(locked)[1]["description"] == "snapshot changed"
    # Priming after a single edit must not carry old metadata under a new stamp.
    updated["crator"]["description"] = "changed before edit"
    documents.write_template(snapshot, updated)
    stamp = cache.signature(locked)
    current_summary, current_sheets = runstore.load_run(locked)
    cache.prime(locked, current_summary, current_sheets, stamp, None)
    assert cache.load(locked)[1]["meta"]["description"] == "changed before edit"
    # Converting a stored snapshot path also invalidates both cache signatures.
    old_path = documents.template_file(snapshot)
    documents.write_template(snapshot, updated, protect=False)
    assert documents.read_template(old_path) == updated
    assert cache.load(locked)[1]["document"] == updated
    documents.write_template(snapshot, updated, protect=True)
    assert cache.load(locked)[1]["document"] == updated
    bulk = _post(client, "/api/runs/sheets/bulk", json={**params, "action": "set", "items": [0, 1], "values": {"F001": "D"}})
    assert bulk["changed"] >= 1
    _post(client, "/api/runs/sheets/bulk", json={**params, "action": "undo", "undo": bulk["undo"]})
    assert [s["sha256"] for s in runstore.load_run(locked)[1]] == [r["sha256"] for r in rows]
    context = client.get("/api/eval/context", params=params).json()
    key = _post(client, "/api/eval/key-from-sheet", json={**params, "file": "Input_1.jpeg"})
    config = context["config"]
    value = listed["sheets"][0]["values"]["Test P1"] or "A"
    config["sets"] = {value: {"answers": key["answers"], "map": {}}}
    config["defaultSet"] = value
    # Evaluate actually spawns, so a forgotten codec cannot hide behind inline fallback.
    result = _job(client, _post(client, "/api/eval/run", json={**params, "config": config, "formats": ["csv"], "report": False}))
    assert Path(result["paths"]["csv"]).is_file()
    students = client.get("/api/eval/students", params=params).json()["students"]
    assert students[0]["total"] == students[0]["max"]
    checked = client.get("/api/eval/checked-sheet", params={**params, "index": students[0]["index"]})
    assert checked.status_code == 200 and checked.content.startswith(b"\xff\xd8")
    again = client.get("/api/eval/checked-sheet", params={**params, "index": students[0]["index"]}, headers={"If-None-Match": checked.headers["etag"]})
    assert again.status_code == 304
    header = client.get("/api/eval/checked-header-preview", params={**params, "columns": "[]"})
    assert header.status_code == 200
    _post(client, "/api/runs/sheet/edit", json={**params, "i": 0, "values": {"F001": "D"}})
    assert client.get("/api/eval/checked-sheet", params={**params, "index": students[0]["index"]}, headers={"If-None-Match": checked.headers["etag"]}).status_code == 200
    assert client.get("/api/eval/checked-header-preview", params={**params, "columns": "[]"}, headers={"If-None-Match": header.headers["etag"]}).status_code == 200


def test_handwriting_only_rerun_reads_locked_snapshot_and_keeps_hashes(client, tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_RUNNER_PROCESSES", "0")
    inputs = _inputs(tmp_path)
    output = tmp_path / "run"
    documents.register_codec(XorCodec())
    template = _post(client, "/api/templates/silverzone-olympiad/duplicate", json={"name": "Handwriting"})["template"]["id"]
    document = client.get(f"/api/templates/{template}").json()["document"]
    # One real offline box from the repository's demo sheet; no AI request.
    from tests.test_icr_real_sheet import CONTACT
    document["crator"]["zones"] = [z for z in document["crator"]["zones"] if z["kind"] != "handwriting"]
    document["crator"]["zones"].append({"id": "hw_name", "kind": "handwriting", "name": "Name", "rect": list(CONTACT["name"][0]), "engine": "local", "charset": "name"})
    _post(client, "/api/templates", json={"id": template, "document": document})
    _run(client, inputs, output, template)
    assert documents.template_file(output / ".crator/template").name == documents.LOCKED_NAME
    before = [s["sha256"] for s in runstore.load_run(output)[1]]
    for again in (False, True):
        _job(client, _post(client, "/api/runs/handwriting", json={"dir": str(output), "engine": "local", "again": again, "formats": ["csv"]}))
        assert documents.template_file(output / ".crator/handwriting_template").name == documents.LOCKED_NAME
        assert [s["sha256"] for s in runstore.load_run(output)[1]] == before
        from src.generic.handwriting import read_rows
        handwriting = {row["path"]: row for row in read_rows(output / ".crator/handwriting.jsonl")}
        assert len(handwriting) == 2 and all(not row["error"] for row in handwriting.values())
        assert any(row["values"]["Name"] for row in handwriting.values())
        assert all(sheet["values"]["Name"] == handwriting[sheet["path"]]["values"]["Name"] for sheet in runstore.load_run(output)[1])
