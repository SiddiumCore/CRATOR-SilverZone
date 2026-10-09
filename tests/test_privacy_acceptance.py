import copy
import json
import shutil
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from licence_helpers import FP_A, NOW, VM, FakeServer, cache_lease, key, lease
from telemetry_helpers import COMPUTER, terms
from src.licensing.client import LicenceError
from src.licensing.legal import checked_terms, needs_acceptance, versions
from src.licensing.manager import LicenceManager
from src.licensing.store import LicenceStore
from src.licensing.usage import wire_bytes

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:18801"}


@pytest.fixture
def app_client(tmp_path, monkeypatch):
    from src.engine.template_documents import register_codec, registered_codec
    from src.licensing import runtime, metrics

    previous = registered_codec(), runtime._manager, runtime._demo_mark, metrics.recorder
    server = FakeServer()
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "user"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    monkeypatch.setenv("CRATOR_LICENCE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_LICENCE_API", server.url)
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_A, "vm": VM}))
    monkeypatch.setenv("CRATOR_DEV_ORIGINS", ORIGIN["Origin"])
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    from agent.app import create_app
    from agent.config import AgentConfig

    monkeypatch.setattr(AgentConfig, "allowed_origins", [ORIGIN["Origin"]])
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")

    def factory():
        return LicenceManager(tmp_path / "user", enforced=True, now=lambda: NOW, collect=lambda: {"fp": FP_A, "vm": VM})
    app = create_app(licence_factory=factory, usage_facts=lambda vm: copy.deepcopy(COMPUTER))
    manager = app.state.licence_manager
    manager._ready.wait(5)
    manager.close()
    manager._thread.join(5)
    manager.usage.discard()
    manager.usage.schedule = False
    try:
        with TestClient(app) as client:
            yield client, manager, server, tmp_path
    finally:
        manager.close()
        manager.usage.discard()
        server.close()
        register_codec(previous[0])
        runtime._manager, runtime._demo_mark, metrics.recorder = previous[1:]


def test_activation_requires_explicit_consent_and_carries_bundled_versions(app_client):
    client, manager, server, root = app_client
    assert client.post("/api/licence/activate", json={"key": key()}, headers=ORIGIN).status_code == 400
    assert not server.calls
    accepted = terms()
    response = client.post("/api/licence/activate", json={"key": key(), "terms": accepted}, headers=ORIGIN)
    assert response.status_code == 200
    assert server.calls[0][1]["terms"] == accepted
    assert accepted["version"] == versions()["version"]
    assert manager._state["terms"] == accepted and not response.json()["termsRequired"]
    assert manager.can_scan() == (True, None)


def test_missing_static_asset_stays_a_404_when_statistics_are_enabled(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    assert client.get("/assets/missing_PHASE4_TEST.png").status_code == 404
    manager.usage.flush()
    reports = list((root / "user" / "licence" / "usage").glob("????-??-??.json"))
    errors = json.loads(reports[0].read_text())["report"]["health"]["errors"]
    assert any(item["module"] == "starlette.staticfiles" for item in errors)


def test_offline_activation_link_requires_and_retains_explicit_consent(app_client, monkeypatch):
    from src.licensing.envelope import unb64url

    client, manager, server, root = app_client
    monkeypatch.setenv("CRATOR_SITE", "https://TEST.invalid")
    accepted = terms()
    assert client.post("/api/licence/offline-request", json={"key": key()}, headers=ORIGIN).status_code == 400
    response = client.post("/api/licence/offline-request", json={"key": key(), "terms": accepted}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    payload = json.loads(unb64url(response.json()["url"].split("#")[1]))
    assert payload["terms"] == accepted and manager._state["terms"] == accepted
    assert manager.can_scan()[0] is False  # A link alone does not activate the PC.
    assert server.calls == []


@pytest.mark.parametrize("field,bad", [
    ("institution", ""), ("institution", " "), ("institution", "x" * 121), ("institution", "School\nName"),
    ("version", "student"), ("version", "2026-10-2\n"), ("version", "2026-13-2"), ("version", "2026-10-0"),
    ("institution", "School\ud800"), ("privacyVersion", None), ("acceptedAt", True),
    ("acceptedAt", 0), ("acceptedAt", "today"),
])
def test_acceptance_is_strict(field, bad):
    value = terms()
    value[field] = bad
    with pytest.raises(LicenceError):
        checked_terms(value)


def test_reacceptance_blocks_scanning_but_keeps_results_and_renews_once(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    manager._state["terms"]["version"] = "2026-10-1"
    assert manager.can_scan() == (False, "terms_required")
    assert client.get("/api/runs").status_code == 200
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    blocked = client.post(f"/session/{session}/run", headers=ORIGIN)
    assert blocked.status_code == 403 and blocked.json()["code"] == "licence_terms_required"
    accepted = terms()
    assert client.post("/api/licence/terms", json=accepted, headers=ORIGIN).status_code == 200
    assert manager.can_scan() == (True, None)
    assert manager._state["pendingTerms"] == accepted
    manager.refresh()
    assert server.calls[-1][1]["terms"] == accepted
    assert "pendingTerms" not in manager._state
    manager.refresh()
    assert "terms" not in server.calls[-1][1]


def test_missing_or_modified_state_cannot_claim_consent(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    store = LicenceStore(root / "user")
    state = json.loads((store.folder / "state.json").read_text())
    state["terms"]["institution"] = "tampered"
    (store.folder / "state.json").write_text(json.dumps(state))
    loaded = store.load_state(FP_A, NOW)
    assert "terms" not in loaded and needs_acceptance(loaded)


def test_agreement_during_renewal_remains_queued_for_the_next_request(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    manager.accept_terms(terms())
    latest = {**terms(), "institution": "New TEST Institution", "acceptedAt": NOW + 1}
    post = manager._client.post
    first = [True]

    def delayed_post(route, body):
        if route == "renew" and first[0]:
            first[0] = False
            manager.accept_terms(latest)
        return post(route, body)
    manager._client.post = delayed_post
    manager.refresh()
    assert manager._state["terms"] == manager._state["pendingTerms"] == latest
    manager.refresh()
    assert server.calls[-1][1]["terms"] == latest and "pendingTerms" not in manager._state


def test_switch_paid_only_clears_queue_and_disabled_mode_records_nothing(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    usage = manager.usage
    usage.count("use.sheetsRead", 10)
    usage.flush()
    assert list(usage.folder.glob("????-??-??.json"))
    assert client.post("/api/usage", json={"enabled": False}, headers=ORIGIN).json()["enabled"] is False
    usage.count("use.sheetsRead", 10)
    assert not usage._pending and not list(usage.folder.glob("????-??-??.json"))
    assert client.get("/api/usage/preview").json()["reports"] == []
    assert client.post("/api/usage", json={"enabled": True}, headers=ORIGIN).status_code == 200
    server.kind = "demo"
    manager.activate(key(), terms=terms())
    assert client.get("/api/usage").json() == {"enabled": True, "required": True}
    refused = client.post("/api/usage", json={"enabled": False}, headers=ORIGIN)
    assert refused.status_code == 400 and refused.json()["code"] == "statistics_required"


def test_preview_bytes_match_wire_and_guide_rejects_private_text(app_client):
    client, manager, server, root = app_client
    manager.activate(key(), terms=terms())
    manager.usage.count("use.sheetsRead", 3)
    manager.usage.flush()
    manager.usage.now = lambda: NOW + 86400
    body = manager.usage.preview(manager.status()["installId"])
    assert client.get("/api/usage/preview").content == wire_bytes(body)
    assert client.post("/api/usage/guide", json={"chapter": "Rahul Sharma"}, headers=ORIGIN).status_code == 400
    assert client.post("/api/usage/guide", json={"chapter": "privacy"}, headers=ORIGIN).status_code == 200
    assert client.post("/api/usage/heartbeat", headers=ORIGIN).status_code == 200
    assert client.post("/api/usage/crash", headers=ORIGIN).status_code == 200


def test_full_batch_proves_student_school_paths_and_account_cannot_reach_report(app_client):
    client, manager, server, root = app_client
    server.now = int(time.time())
    manager._now = lambda: server.now
    manager.usage.now = lambda: server.now
    manager.activate(key(), terms=terms())
    # Every byte of scan data comes from the permitted synthetic repository sample.
    inputs = root / "Rahul Sharma 10B" / "Delhi Public School"
    inputs.mkdir(parents=True)
    sample = ROOT / "samples/community/UPSC-mock"
    shutil.copyfile(sample / "scan-angles/angle-1.jpg", inputs / "Rahul Sharma.jpeg")
    from src.generic.fields import import_legacy
    document = import_legacy(json.loads((sample / "template.json").read_text(encoding="utf-8")))
    document["crator"]["name"] = "Rahul Sharma Delhi Public School"
    saved = client.post("/api/templates", json={"document": document}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    template_id = saved.json()["template"]["id"]
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    output = root / "School Results"
    response = client.post(f"/session/{session}/run", data={
        "templateId": template_id, "inputDirPath": str(inputs), "outputDirPath": str(output),
        "numThreads": "1", "outputFormats": "csv", "handwriting": "false",
    }, headers=ORIGIN)
    assert response.status_code == 200, response.text
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        status = client.get(f"/session/{session}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            break
        time.sleep(.1)
    assert status["state"] == "done", json.dumps(status)
    sheets = client.get("/api/runs/sheets", params={"dir": str(output)}).json()["sheets"]
    column = next(iter(sheets[0]["values"]))
    edited = client.post("/api/runs/sheet/edit", json={"dir": str(output), "i": sheets[0]["i"],
                        "values": {column: "Rahul Sharma 10B Delhi Public School"}}, headers=ORIGIN)
    assert edited.status_code == 200, edited.text
    exported = client.post("/api/runs/export", json={"dir": str(output), "formats": ["csv", "xlsx"]}, headers=ORIGIN)
    assert exported.status_code == 200, exported.text
    # Wait for the watcher to record the completed batch, then move the injected day.
    while time.monotonic() < deadline and not any(
        name == "use.batches.finished" for events in manager.usage._pending.values() for _, name, _ in events
    ):
        time.sleep(.01)
    manager.usage.flush()
    manager.usage.now = lambda: server.now + 86400
    preview = client.get("/api/usage/preview")
    body = preview.json()
    assert body["reports"][0]["use"]["sheetsRead"] == 1
    assert body["reports"][0]["use"]["batches"]["finished"] == 1
    assert body["reports"][0]["use"]["reviewCorrections"] == 1
    assert body["reports"][0]["use"]["exports"]["xlsx"] == 1
    raw = preview.content + b"".join(file.read_bytes() for file in manager.usage.folder.glob("????-??-??.json"))
    text = raw.decode("utf-8").lower()
    for private in ("Rahul", "Sharma", "10B", "Delhi", "Public", "School", "Siddh", str(inputs), str(root), "D:", "C:"):
        assert private.lower() not in text
    assert "\\" not in text
    assert manager.usage.send(type("Client", (), {"post": lambda self, route, sent: {
        "ok": True, "accepted": len(sent["reports"])
    }})(), manager.status()["installId"]) == 1
