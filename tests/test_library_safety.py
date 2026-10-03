"""Template library: a failed save changes nothing; names stay unique; BOM files load."""

from __future__ import annotations

import json
import shutil

import pytest

from src.generic.fields import TemplateModelError
from src.generic.library import TemplateLibrary
from tests.test_generic_api import ROOT


@pytest.fixture()
def library(tmp_path):
    return TemplateLibrary(ROOT / "templates" / "library", tmp_path / "user")


def test_failed_save_keeps_the_previous_template(library):
    saved = library.duplicate("silverzone-olympiad", "Safe copy")
    folder = library.folder(saved["id"])
    before = (folder / "template.json").read_bytes()
    document = library.load(saved["id"])
    document["preProcessors"] = [{"name": "BogusProcessor", "options": {}}]
    with pytest.raises(TemplateModelError):
        library.save(document, saved["id"])
    assert (folder / "template.json").read_bytes() == before


def test_failed_new_save_leaves_no_folder(library):
    document = library.load("silverzone-olympiad")
    document["crator"]["name"] = "Broken new"
    document["preProcessors"] = [{"name": "BogusProcessor", "options": {}}]
    with pytest.raises(TemplateModelError):
        library.save(document)
    assert not any(item["name"].startswith("Broken new") for item in library.list())


def test_new_templates_get_unique_names(library):
    first = library.duplicate("silverzone-olympiad", "Exam")
    document = library.load(first["id"])
    document["crator"].pop("id", None)
    second = library.save(document)
    assert second["name"] == "Exam (2)"


def test_template_with_bom_loads(library, tmp_path):
    saved = library.duplicate("silverzone-olympiad", "Bom copy")
    path = library.folder(saved["id"]) / "template.json"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert library.load(saved["id"])["crator"]["name"] == "Bom copy"


def test_template_json_cannot_be_overwritten_as_an_asset(library):
    saved = library.duplicate("silverzone-olympiad", "Asset copy")
    with pytest.raises(TemplateModelError):
        library.save_asset(saved["id"], "template.json", b"{}")
