"""A template is never overwritten by an older copy, and an imported template can take the place of the one with its
name (owner, 14 November 2026).

* An Edit template tab opened before the Results screen saved a column order wrote its old copy over it with Save:
  the order, the titles and the Layers order were gone, and the tab said "Template saved". Every save from the drawer
  now says which revision it was read from (``baseRevision``); a template saved elsewhere since answers 409
  ``template_changed`` and nothing is written.
* Importing a template whose name is taken asks (``onExisting=ask``: 409 ``template_exists``); Replace keeps the
  existing id (batches and the Process page keep pointing at it) and puts the previous version in template-backups.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from src.generic.library import TemplateChanged, TemplateLibrary, file_revision
from tests.test_column_order import F, _meta, _template
from tests.test_results_round3 import ORIGIN, PAGE, _open, _seed_run, client  # noqa: F401  (fixture)


def _get(client, template_id):
    response = client.get(f"/api/templates/{template_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _file(client, template_id) -> Path:
    return Path(client.get("/api/meta").json()["userTemplatesDir"]) / template_id / "template.json"


def _save(client, document, template_id, base=None):
    body = {"document": document, "id": template_id}
    if base is not None:
        body["baseRevision"] = base
    return client.post("/api/templates", json=body, headers=ORIGIN)


# --------------------------------------------------------------------------------------- the revision


def test_a_template_says_its_revision_the_hash_of_its_file(client):
    template_id = _template(client)
    got = _get(client, template_id)
    path = _file(client, template_id)
    assert got["summary"]["revision"] == hashlib.sha256(path.read_bytes()).hexdigest()[:16] == file_revision(path)


def test_a_save_from_the_copy_last_read_writes_and_gives_the_new_revision(client):
    template_id = _template(client)
    got = _get(client, template_id)
    got["document"]["crator"]["description"] = "Second version"
    saved = _save(client, got["document"], template_id, got["summary"]["revision"])
    assert saved.status_code == 200, saved.text
    assert saved.json()["template"]["revision"] != got["summary"]["revision"]
    assert saved.json()["template"]["revision"] == _get(client, template_id)["summary"]["revision"]


def test_a_stale_copy_is_refused_and_nothing_is_written(client):
    template_id = _template(client)
    stale = _get(client, template_id)
    fresh = _get(client, template_id)
    fresh["document"]["crator"]["description"] = "Saved in another tab"
    assert _save(client, fresh["document"], template_id, fresh["summary"]["revision"]).status_code == 200
    before = _file(client, template_id).read_bytes()
    stale["document"]["crator"]["description"] = "The old tab"
    refused = _save(client, stale["document"], template_id, stale["summary"]["revision"])
    assert refused.status_code == 409
    body = refused.json()
    assert body["code"] == "template_changed" and body["revision"] == _get(client, template_id)["summary"]["revision"]
    assert "after you opened it" in body["message"]
    assert _file(client, template_id).read_bytes() == before


def test_without_a_revision_a_save_writes_as_before(client):
    """Older pages (and the designer, the Results screen) send none: nothing changes for them."""
    template_id = _template(client)
    stale = _get(client, template_id)
    fresh = _get(client, template_id)
    fresh["document"]["crator"]["description"] = "Newer"
    assert _save(client, fresh["document"], template_id).status_code == 200
    assert _save(client, stale["document"], template_id).status_code == 200


def test_the_owners_case_an_order_saved_on_results_is_not_undone_by_an_older_tab(client, tmp_path):
    """The drawer opened first; Results then saved a column order into the template; the drawer's Save (no edit made)
    is refused instead of writing the old copy over the order."""
    template_id = _template(client)
    drawer = _get(client, template_id)
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary.update(templateId=template_id, columns=["Top", "Code", "Q1", "Q2", "Q3"])
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    layout = [F("path"), F("file"), "Q3", "Q2", "Q1", "Code", "Top", F("error"), F("status"), F("notes"), F("folder")]
    body = {"dir": run, "layout": layout, "titles": {"fixed": {"path": "FILENM"}}, "template": True}
    assert client.post("/api/runs/columns", json=body, headers=ORIGIN).json()["template"]["saved"]
    refused = _save(client, drawer["document"], template_id, drawer["summary"]["revision"])
    assert refused.status_code == 409 and refused.json()["code"] == "template_changed"
    crator = _get(client, template_id)["document"]["crator"]
    assert crator["resultLayout"] == layout and crator["resultTitles"] == {"fixed": {"path": "FILENM"}}


def test_the_library_checks_the_revision_under_its_lock(tmp_path):
    library = TemplateLibrary(Path(__file__).resolve().parents[1] / "templates" / "library", tmp_path / "templates")
    template_id = library.save({"pageDimensions": PAGE, "preProcessors": [], "crator": _meta(name="Locked check")})["id"]
    first = library.summary(template_id)["revision"]
    document = library.load(template_id)
    library.save(dict(document, crator=dict(document["crator"], description="Two")), template_id, base_revision=first)
    with pytest.raises(TemplateChanged) as raised:
        library.save(document, template_id, base_revision=first)
    assert raised.value.revision == library.summary(template_id)["revision"] != first


# ------------------------------------------------------------------------------- import: replace or keep


def _export(client, template_id) -> bytes:
    response = client.get(f"/api/templates/{template_id}/export")
    assert response.status_code == 200
    return response.content


def _import(client, data: bytes, **fields):
    return client.post("/api/templates/import", files={"file": ("seed.crator-template.zip", data, "application/zip")}, data=fields, headers=ORIGIN)


def _with_order(client, template_id, layout, titles):
    got = _get(client, template_id)
    got["document"]["crator"].update(resultLayout=layout, resultTitles=titles, resultHidden={"fixed": ["notes"]})
    assert _save(client, got["document"], template_id).status_code == 200


def test_an_import_whose_name_is_taken_asks_and_keep_both_adds_a_copy(client):
    template_id = _template(client, name="Final check")
    data = _export(client, template_id)
    asked = _import(client, data, onExisting="ask")
    assert asked.status_code == 409
    assert asked.json()["code"] == "template_exists" and asked.json()["existing"]["id"] == template_id
    assert asked.json()["existing"]["name"] == "Final check"
    kept = _import(client, data, onExisting="keep")
    assert kept.status_code == 200 and kept.json()["template"]["name"] == "Final check (2)"
    assert kept.json()["template"]["id"] != template_id
    # Without the field: as before, a new copy.
    assert _import(client, data).json()["template"]["name"] == "Final check (3)"


def test_replace_keeps_the_id_takes_the_imported_template_and_keeps_a_backup(client, tmp_path):
    """The office PC: its Final_Template (no column order) is replaced by the one exported here (with the order)."""
    template_id = _template(client, name="Final check")
    office_before = _file(client, template_id).read_bytes()
    # The template as it is on the other PC: same name, now with an order, titles and a column left out.
    other = TemplateLibrary(Path(__file__).resolve().parents[1] / "templates" / "library", tmp_path / "other" / "templates")
    document = _get(client, template_id)["document"]
    layout = [F("path"), F("file"), "Q3", F("error")]
    document["crator"].update(resultLayout=layout, resultTitles={"fixed": {"path": "FILENM"}}, resultHidden={"fixed": ["notes"]}, description="From the main PC")
    document["crator"].pop("id", None)
    exported_id = other.save(document)["id"]
    data = other.export_zip(exported_id)
    replaced = _import(client, data, onExisting="replace", replaceId=template_id)
    assert replaced.status_code == 200, replaced.text
    summary = replaced.json()["template"]
    assert summary["id"] == template_id and summary["name"] == "Final check" and summary["replaced"] is True
    crator = _get(client, template_id)["document"]["crator"]
    assert crator["resultLayout"] == layout and crator["resultTitles"] == {"fixed": {"path": "FILENM"}}
    assert crator["resultHidden"] == {"fixed": ["notes"]} and crator["description"] == "From the main PC"
    backup = Path(summary["backup"])
    assert backup.parent.name == "template-backups" and backup.name.startswith(f"{template_id} before import (")
    assert (backup / "template.json").read_bytes() == office_before
    names = [item["name"] for item in client.get("/api/templates").json()["templates"]]
    assert names.count("Final check") == 1 and "Final check (2)" not in names


def test_replace_only_a_template_with_that_name(client):
    template_id = _template(client, name="Final check")
    other_id = _template(client, name="Something else")
    data = _export(client, template_id)
    refused = _import(client, data, onExisting="replace", replaceId=other_id)
    assert refused.status_code == 400 and "no template called" in refused.text
    assert _get(client, other_id)["document"]["crator"]["name"] == "Something else"


def test_a_built_in_template_is_never_replaced(client):
    """A file named like a built-in template is imported as a new one: built-ins are not asked about."""
    builtin = next(item for item in client.get("/api/templates").json()["templates"] if item["builtin"])
    document = _get(client, builtin["id"])["document"]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("template.json", json.dumps(document))
    imported = _import(client, buffer.getvalue(), onExisting="ask")
    assert imported.status_code == 200 and imported.json()["template"]["id"] != builtin["id"]


def test_a_replacement_that_does_not_save_leaves_the_template_as_it_was(client):
    template_id = _template(client, name="Final check")
    before = {item.name: item.read_bytes() for item in _file(client, template_id).parent.iterdir() if item.is_file()}
    document = _get(client, template_id)["document"]
    document["crator"]["fields"][0]["origin"] = [99999, 99999]  # outside the page: the save refuses it
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("template.json", json.dumps(document))
    refused = _import(client, buffer.getvalue(), onExisting="replace", replaceId=template_id)
    assert refused.status_code == 400
    after = {item.name: item.read_bytes() for item in _file(client, template_id).parent.iterdir() if item.is_file()}
    assert after == before


def test_the_order_titles_and_left_out_columns_travel_through_export_and_import(tmp_path):
    """One PC exports, another imports: everything Column order keeps arrives (two separate template folders)."""
    builtin = Path(__file__).resolve().parents[1] / "templates" / "library"
    here = TemplateLibrary(builtin, tmp_path / "here" / "templates")
    there = TemplateLibrary(builtin, tmp_path / "there" / "templates")
    layout = [F("path"), F("file"), "Q3", F("error")]
    titles = {"columns": {"Q3": "Last"}, "fixed": {"path": "FILENM", "file": "FILE"}}
    hidden = {"columns": ["Code"], "fixed": ["notes"]}
    template_id = here.save({"pageDimensions": PAGE, "preProcessors": [], "crator": _meta(name="Travels", resultLayout=layout, resultTitles=titles, resultHidden=hidden)})["id"]
    arrived = there.import_file("travels.crator-template.zip", here.export_zip(template_id))
    crator = there.load(arrived["id"])["crator"]
    assert crator["resultLayout"] == layout and crator["resultTitles"] == titles and crator["resultHidden"] == hidden
