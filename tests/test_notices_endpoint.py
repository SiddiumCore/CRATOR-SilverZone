import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from agent.notices import build_notices_router, notice_root


@pytest.fixture
def notices_client(tmp_path):
    folder = tmp_path / "notices"
    component = folder / "widget-1.0"
    component.mkdir(parents=True)
    (component / "LICENSE").write_bytes(b"Exact upstream notice\r\n")
    (folder / "index.json").write_text(json.dumps({"components": [
        {"id": "widget-1.0", "name": "widget", "version": "1.0", "files": ["LICENSE"]},
    ]}))
    (tmp_path / "private.txt").write_text("must stay private")
    app = FastAPI()
    app.include_router(build_notices_router(folder))
    with TestClient(app) as client:
        yield client, folder


def test_notice_list_and_exact_read_only_text(notices_client):
    client, folder = notices_client
    assert client.get("/api/notices").json()["components"][0]["name"] == "widget"
    response = client.get("/api/notices/text", params={"component": "widget-1.0", "file": "LICENSE"})
    assert response.content == b"Exact upstream notice\r\n"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.post("/api/notices/text").status_code == 405
    assert (folder / "widget-1.0/LICENSE").read_bytes() == response.content


@pytest.mark.parametrize("component,file", [
    ("../widget-1.0", "LICENSE"), ("widget-1.0", "../../private.txt"),
    ("widget-1.0", "..\\..\\private.txt"), ("widget-1.0", "/private.txt"),
    ("widget-1.0", "C:/private.txt"), ("widget-1.0", "%2e%2e/private.txt"),
    ("widget-1.0", "LICENSE:secret"), ("unknown", "LICENSE"), ("widget-1.0", "unlisted.txt"),
])
def test_notice_traversal_and_unlisted_files_are_refused(notices_client, component, file):
    client, _ = notices_client
    response = client.get("/api/notices/text", params={"component": component, "file": file})
    assert response.status_code == 404
    assert "must stay private" not in response.text


def test_notice_root_source_and_packaged(monkeypatch, tmp_path):
    import agent.notices as notices
    monkeypatch.setattr(notices, "is_packaged", lambda: False)
    assert notice_root().name == "third_party" and notice_root().parent.name == "legal"
    monkeypatch.setattr(notices, "is_packaged", lambda: True)
    monkeypatch.setattr(notices, "resource_root", lambda: tmp_path / "CRATOR_Files")
    assert notice_root() == tmp_path / "CRATOR_Files/legal/third_party"


def test_notice_resolved_path_cannot_escape_component(notices_client, monkeypatch):
    from pathlib import Path
    client, folder = notices_client
    original = Path.resolve
    def resolve(path, *args, **kwargs):
        if path == folder / "widget-1.0/LICENSE":
            return folder.parent / "private.txt"
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "resolve", resolve)
    response = client.get("/api/notices/text", params={"component": "widget-1.0", "file": "LICENSE"})
    assert response.status_code == 404
    assert "must stay private" not in response.text


def test_compact_notice_paths_keep_public_names_and_exact_bytes(notices_client):
    client, folder = notices_client
    directory = folder / "c-compact"
    directory.mkdir()
    (directory / "n-compact").write_bytes(b"Exact upstream notice\r\n")
    (folder / "index.json").write_text(json.dumps({"components": [
        {"id": "widget-1.0", "files": ["LICENSE"], "bundleDirectory": "c-compact",
         "sources": {"LICENSE": {"bundleFile": "n-compact"}}},
    ]}))
    response = client.get("/api/notices/text", params={"component": "widget-1.0", "file": "LICENSE"})
    assert response.status_code == 200 and response.content == b"Exact upstream notice\r\n"
    assert client.get("/api/notices/text", params={"component": "widget-1.0", "file": "n-compact"}).status_code == 404


@pytest.mark.parametrize("directory,file", [("..", "private.txt"), ("widget-1.0", "../../private.txt"),
                                           ("widget-1.0", "LICENSE:secret"), ("C:/private", "LICENSE")])
def test_compact_notice_metadata_cannot_escape_root(notices_client, directory, file):
    client, folder = notices_client
    (folder / "index.json").write_text(json.dumps({"components": [
        {"id": "widget-1.0", "files": ["LICENSE"], "bundleDirectory": directory,
         "sources": {"LICENSE": {"bundleFile": file}}},
    ]}))
    response = client.get("/api/notices/text", params={"component": "widget-1.0", "file": "LICENSE"})
    assert response.status_code == 404 and "must stay private" not in response.text
