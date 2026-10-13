"""TEST keys and synthetic templates only."""

import io
import json
import zipfile
from pathlib import Path

import pytest

from src.engine import template_documents as documents
from src.generic.library import TemplateLibrary
from src.licensing.template_codec import LeaseTemplateCodec
from src.licensing.template_conversion import convert_templates


@pytest.fixture(autouse=True)
def restore_codec():
    previous = documents.registered_codec()
    yield
    documents.register_codec(previous)


@pytest.mark.parametrize("failure", ["key", "byte", "magic", "short"])
def test_authenticated_codec_refuses_damage(failure):
    codec = LeaseTemplateCodec(b"T" * 32)
    data = codec.encode(b'{"synthetic":true}')
    assert data[:5] == b"CRTL1" and codec.decode(data) == b'{"synthetic":true}'
    if failure == "key":
        codec = LeaseTemplateCodec(b"U" * 32)
    elif failure == "byte":
        data = data[:-1] + bytes([data[-1] ^ 1])
    elif failure == "magic":
        data = b"WRONG" + data[5:]
    else:
        data = data[:15]
    with pytest.raises(documents.TemplateLocked, match="only be opened by CRATOR"):
        codec.decode(data)


def test_template_key_encoding_and_disk_independence():
    import base64

    raw = bytes(range(32))
    standard = base64.b64encode(raw).decode()
    legacy = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    first = LeaseTemplateCodec.from_lease({"templateKey": standard, "fp": {"disk": "old"}})
    replacement_disk = LeaseTemplateCodec.from_lease({"templateKey": legacy, "fp": {"disk": "replacement"}})
    assert replacement_disk.decode(first.encode(b"TEST document")) == b"TEST document"


@pytest.mark.parametrize("archive", [False, True])
def test_locked_import_is_friendly(tmp_path, monkeypatch, archive):
    from fastapi.testclient import TestClient
    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "user"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    documents.register_codec(LeaseTemplateCodec(b"U" * 32))
    data = LeaseTemplateCodec(b"T" * 32).encode(b'{"synthetic":true}')
    name = "template.locked"
    if archive:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zipped:
            zipped.writestr(name, data)
        name, data = "copied.zip", buffer.getvalue()
    library = TemplateLibrary(tmp_path / "builtin", tmp_path / "templates")
    with pytest.raises(documents.TemplateLocked):
        library.import_file(name, data)
    with TestClient(create_app()) as client:
        response = client.post("/api/templates/import", files={"file": (name, data)}, headers={"Origin": "http://127.0.0.1:5757"})
    assert response.status_code == 400
    assert response.json()["detail"] == str(documents.TemplateLocked())


def test_form_is_kept_and_unlicensed_new_save_is_refused(tmp_path, monkeypatch):
    from src.licensing.client import LicenceError

    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    documents.register_codec(LeaseTemplateCodec(b"T" * 32))
    plain = documents.write_template(tmp_path / "plain", {"test": 1}, protect=False)
    assert documents.write_template(plain.parent, {"test": 2}).name == documents.PLAIN_NAME
    locked = documents.write_template(tmp_path / "locked", {"test": 1})
    documents.register_codec(LeaseTemplateCodec(b"T" * 32, protected=False))
    assert documents.write_template(locked.parent, {"test": 2}).name == documents.LOCKED_NAME
    documents.register_codec(LeaseTemplateCodec(None))
    with pytest.raises(LicenceError, match="Activate CRATOR or a demo to save templates"):
        documents.write_template(tmp_path / "new", {"test": 1})
    assert documents.read_template(plain) == {"test": 2}
    assert documents.write_template(plain.parent, {"test": 3}) == plain


def test_checking_without_codec_refuses_new_save(tmp_path, monkeypatch):
    from src.licensing.client import LicenceError

    monkeypatch.setenv("CRATOR_LICENSING", "enforce")
    documents.register_codec(None)
    with pytest.raises(LicenceError, match="Activate CRATOR or a demo"):
        documents.write_template(tmp_path / "new", {"test": 1})


def test_licence_state_change_updates_new_template_policy(demo, tmp_path):
    from src.licensing.client import LicenceError
    from src.licensing.clock import DAY

    client, server, manager = demo
    server.kind = "paid"
    assert client.post("/api/licence/refresh", headers={"Origin": "http://127.0.0.1:18789"}).json()["state"] == "licensed"
    assert documents.write_template(tmp_path / "paid", {"test": 1}).name == documents.PLAIN_NAME
    # A paid licence is lifetime (ADR-029): it turns read-only only after its signed expiry.
    manager._now = lambda: server.now + 36501 * DAY
    assert documents.write_template(tmp_path / "expired", {"test": 1}).name == documents.LOCKED_NAME
    manager._now = lambda: server.now
    # A template created while read-only is converted at the next full activation.
    manager._lease["expires"] = server.now
    user_locked = documents.write_template(tmp_path / "user/templates/expired", {"test": 1})
    assert user_locked.name == documents.LOCKED_NAME
    manager.refresh()
    assert documents.template_file(user_locked.parent).name == documents.PLAIN_NAME
    manager.deactivate()
    with pytest.raises(LicenceError, match="Activate CRATOR or a demo"):
        documents.write_template(tmp_path / "deactivated", {"test": 1})


@pytest.mark.parametrize("archive", [False, True])
def test_another_pcs_verified_lease_refuses_copied_template(demo, tmp_path, monkeypatch, archive):
    import base64
    import os
    import subprocess
    import sys
    import time
    from fastapi.testclient import TestClient
    from agent.app import create_app
    from licence_helpers import FP_B, VM, cache_lease, lease

    _client, _server, manager = demo
    library = TemplateLibrary(Path(__file__).resolve().parents[1] / "templates/library", tmp_path / "user/templates")
    saved = library.duplicate("olympiad-50", "PC A TEST")
    copied = library.template_path(saved["id"]).read_bytes()
    root = tmp_path / "other_pc"
    cache_lease(root, lease(fp=FP_B, now=int(time.time()), pcId="p_OTHERTEST", templateKey=base64.b64encode(b"B" * 32).decode()), fp=FP_B)
    monkeypatch.setenv("CRATOR_USER_DATA", str(root))
    monkeypatch.setenv("CRATOR_FAKE_FINGERPRINT", json.dumps({"fp": FP_B, "vm": VM}))
    # A copied folder is listed politely; opening/importing still refuses.
    folder = root / "templates/copied"
    folder.mkdir(parents=True)
    (folder / "template.locked").write_bytes(copied)
    with TestClient(create_app()) as client:
        client.app.state.licence_manager.load_local()
        listing = client.get("/api/templates").json()["templates"]
        item = next(item for item in listing if item["id"] == "copied")
        assert item["problem"] == str(documents.TemplateLocked())
        assert client.get("/api/templates/copied").status_code == 400
        name, data = "template.locked", copied
        if archive:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zipped:
                zipped.writestr(name, data)
            name, data = "copied.zip", buffer.getvalue()
        response = client.post("/api/templates/import", files={"file": (name, data)},
                               headers={"Origin": "http://127.0.0.1:18789"})
        assert response.status_code == 400 and response.json()["detail"] == str(documents.TemplateLocked())
    result = subprocess.run([sys.executable, "main.py", "-i", "inputs", "-o", str(tmp_path / "run"),
        "--template", str(folder), "--skipExport"], env=os.environ.copy(), cwd=Path(__file__).resolve().parents[1],
        capture_output=True, text=True, timeout=20)
    assert result.returncode == 28 and str(documents.TemplateLocked()) in result.stderr


@pytest.mark.parametrize("failure", [None, "backup", "plain", "verify", "delete"])
def test_conversion_order_and_restart(tmp_path, monkeypatch, failure):
    import src.licensing.template_conversion as conversion

    documents.register_codec(LeaseTemplateCodec(b"T" * 32))
    root = tmp_path / "templates"
    locked = documents.write_template(root / "exam", {"synthetic": [1, 2, 3]}, protect=True)
    original = locked.read_bytes()
    events = []
    write = conversion._write_bytes
    unlink = type(locked).unlink
    def failing_write(path, data):
        events.append(path.name)
        if (failure == "backup" and path.suffix == ".bak") or (failure == "plain" and path.name == documents.PLAIN_NAME):
            raise OSError("synthetic disk failure")
        write(path, b'{}' if failure == "verify" and path.name == documents.PLAIN_NAME else data)
    def failing_unlink(path, *args, **kwargs):
        if path == locked:
            events.append("remove locked")
            if failure == "delete": raise OSError("synthetic delete failure")
        return unlink(path, *args, **kwargs)
    monkeypatch.setattr(conversion, "_write_bytes", failing_write)
    monkeypatch.setattr(type(locked), "unlink", failing_unlink)
    assert convert_templates(root, documents.registered_codec()) == (failure is None)
    assert events[0] == "template.locked.bak"
    if failure:
        assert locked.read_bytes() == original
        monkeypatch.setattr(conversion, "_write_bytes", write)
        monkeypatch.setattr(type(locked), "unlink", unlink)
        assert convert_templates(root, documents.registered_codec())
    else:
        assert events.index("template.json") < events.index("remove locked")
    assert not locked.exists()
    assert locked.with_name("template.locked.bak").read_bytes() == original
    assert documents.read_template(root / "exam") == {"synthetic": [1, 2, 3]}


def test_demo_export_conversion_and_locked_snapshot(demo, tmp_path):
    from src.generic.runner import snapshot_template

    client, server, manager = demo
    library = TemplateLibrary(Path(__file__).resolve().parents[1] / "templates/library", tmp_path / "user/templates")
    saved = library.duplicate("olympiad-50", "Synthetic protected exam")
    template = library.template_path(saved["id"])
    original = template.read_bytes()
    assert template.name == documents.LOCKED_NAME and saved["locked"]
    snapshot = snapshot_template(template, tmp_path / "run/.crator/template")
    assert snapshot.name == documents.LOCKED_NAME
    for template_id in (saved["id"], "olympiad-50"):
        response = client.get(f"/api/templates/{template_id}/export")
        assert response.status_code == 403 and response.json()["message"] == "Exporting templates needs a full licence."
    imported = library.import_file("plain.json", json.dumps(library.load("olympiad-50")).encode())
    assert library.template_path(imported["id"]).name == documents.LOCKED_NAME
    server.kind = "paid"
    assert client.post("/api/licence/refresh", headers={"Origin": "http://127.0.0.1:18789"}).json()["state"] == "licensed"
    assert library.template_path(saved["id"]).name == documents.PLAIN_NAME
    assert template.with_name("template.locked.bak").read_bytes() == original
    assert manager._state["templatesConverted"]
    assert documents.read_template(snapshot)
    assert snapshot.exists()


# Reuse the loopback-only application fixture; it restores process-local rights.
from test_demo_batches import demo
