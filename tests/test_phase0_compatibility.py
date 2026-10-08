"""Characterized plain-document compatibility, without needing git in the tests."""

import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from src.engine import default_settings, SheetTemplate, TemplateError
from src.engine import template_documents as documents
from tests.test_generic_api import ORIGIN, ROOT


@pytest.fixture(autouse=True)
def plain_codec():
    documents.register_codec(None)
    yield
    documents.register_codec(None)


@pytest.mark.parametrize("content,detail", [
    ("[]", "Template JSON must be an object."),
    ("{", "Template JSON is invalid: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"),
])
def test_legacy_save_keeps_validation_messages(tmp_path, monkeypatch, content, detail):
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(tmp_path / "resources"))
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app
    with TestClient(create_app()) as client:
        result = client.post("/templates", data={"content": content}, headers=ORIGIN)
        assert result.status_code == 400 and result.json()["detail"] == detail


def test_legacy_get_preserves_bom_and_save_preserves_lf(tmp_path, monkeypatch):
    resources = tmp_path / "resources"
    folder = resources / "templates/main"
    folder.mkdir(parents=True)
    text = '\ufeff{\r\n  "pageDimensions": [300, 400],\r\n  "fieldBlocks": {}\r\n}\r\n'
    path = folder / "template.json"
    path.write_bytes(text.encode("utf-8"))
    monkeypatch.setenv("CRATOR_RESOURCE_ROOT", str(resources))
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app
    with TestClient(create_app()) as client:
        read = client.get("/templates")
        assert read.status_code == 200 and read.json()["content"] == text.replace("\r\n", "\n")
        saved = client.post("/templates", data={"content": '{"pageDimensions":[300,400],"fieldBlocks":{}}'}, headers=ORIGIN)
        assert saved.status_code == 200
        assert path.read_bytes() == saved.json()["content"].encode("utf-8")
        assert b"\r" not in path.read_bytes() and path.read_bytes().endswith(b"\n")


@pytest.mark.parametrize("content", ["{", "[]", '{"pageDimensions":[300]}'])
def test_engine_read_and_validation_messages_keep_original_context(tmp_path, content):
    path = tmp_path / "template.json"
    path.write_text(content, encoding="utf-8")
    if content == "{":
        expected = f"The template {path} could not be read: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"
    elif content == "[]":
        expected = f"The template {path} must contain a JSON object"
    else:
        expected = "'pageDimensions' must be two whole numbers, 0 or more"
    with pytest.raises(TemplateError) as error:
        SheetTemplate(path, default_settings())
    assert expected in str(error.value)


@pytest.mark.parametrize("script", ["src/design/build_presets.py", "src/tools/make_light_mark_examples.py"])
def test_template_tools_still_run_as_scripts_from_another_folder(tmp_path, script):
    result = subprocess.run([sys.executable, str(ROOT / script), "--help"], cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout
