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
import threading
import zipfile
from pathlib import Path

import pytest

from src.generic.library import TemplateChanged, TemplateLibrary, file_revision, picture_revision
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


# ------------------------------------- review finding F3: a document and its revision from one read, never apart


def _olympiad(tmp_path, name="Race"):
    builtin = Path(__file__).resolve().parents[1] / "templates" / "library"
    library = TemplateLibrary(builtin, tmp_path / "templates")
    document = json.loads((builtin / "olympiad-50" / "template.json").read_text(encoding="utf-8"))
    document["crator"]["name"] = name
    return library, library.import_file("template.json", json.dumps(document).encode("utf-8"))["id"]


def _results_save(library, template_id, tag):
    document = library.load(template_id)
    document["crator"]["description"] = tag  # stands for the column order the Results screen saves
    library.save(document, template_id)


def test_a_save_landing_while_the_template_is_read_cannot_label_the_old_document_with_the_new_revision(tmp_path, monkeypatch):
    """The owner's bug as a race (GET /api/templates/{id} read the document, then its summary and revision apart): a
    Results save lands in between. The document and the revision now come from one read, so the drawer tab's next save
    is refused instead of writing the old column order back."""
    from src.generic import library as library_module

    library, template_id = _olympiad(tmp_path)
    original = library_module.compile_template
    landed = []

    def compile_while_a_save_lands(document, *args, **kwargs):
        if not landed:
            landed.append(True)
            thread = threading.Thread(target=_results_save, args=(library, template_id, "ORDER SAVED ON RESULTS"))
            thread.start()
            thread.join()
        return original(document, *args, **kwargs)

    monkeypatch.setattr(library_module, "compile_template", compile_while_a_save_lands)
    document, summary = library.load_with_summary(template_id)  # what GET /api/templates/{id} answers
    monkeypatch.setattr(library_module, "compile_template", original)
    assert landed and library.load(template_id)["crator"]["description"] == "ORDER SAVED ON RESULTS"
    assert document["crator"]["description"] != "ORDER SAVED ON RESULTS"  # read before the save
    document["crator"]["name"] = "Race x"  # the drawer tab's own edit
    with pytest.raises(TemplateChanged):
        library.save(document, template_id, base_revision=summary["revision"])
    assert library.load(template_id)["crator"]["description"] == "ORDER SAVED ON RESULTS"


def test_reads_racing_saves_with_real_threads_never_mismatch(tmp_path):
    """300 reads racing 300 saves on real threads: every document comes with the revision of its own bytes."""
    import hashlib
    import time

    library, template_id = _olympiad(tmp_path)
    folder = library.folder(template_id)
    wrong = 0
    for n in range(300):
        out = {}
        saver = threading.Thread(target=_results_save, args=(library, template_id, f"order {n}"))
        reader = threading.Thread(target=lambda: out.setdefault("r", library.load_with_summary(template_id)))
        saver.start()
        time.sleep(0.001 * (n % 40))
        reader.start()
        saver.join()
        reader.join()
        document, summary = out["r"]
        # The revision must be of bytes that hold this document's description: reproduce those bytes' document.
        current = (folder / "template.json").read_bytes()
        if hashlib.sha256(current).hexdigest()[:16] == summary["revision"]:
            if json.loads(current.decode("utf-8-sig"))["crator"].get("description") != document["crator"].get("description"):
                wrong += 1
    assert wrong == 0


def test_a_save_answers_with_the_revision_of_what_it_wrote_or_one_no_file_has(tmp_path, monkeypatch):
    """Written over at once (another program writes the file just after this save): the answer's revision is one no
    file has, so the tab's next save is refused and combined, never written over the newer file."""
    import src.generic.thumbnails as thumbnails

    library, template_id = _olympiad(tmp_path)
    own = library.save(library.load(template_id), template_id)
    assert own["revision"] == file_revision(library.template_path(template_id))  # nothing in between: the file's
    original = thumbnails.render_thumbnail
    other = library.load(template_id)
    other["crator"]["description"] = "written by another program"

    def thumbnail_and_a_write(folder):
        original(folder)
        from src.engine.template_documents import write_template

        write_template(Path(folder), other)  # another program writes the file

    monkeypatch.setattr(thumbnails, "render_thumbnail", thumbnail_and_a_write)
    mine = library.load(template_id)
    mine["crator"]["name"] = "Mine"
    answer = library.save(mine, template_id)
    monkeypatch.setattr(thumbnails, "render_thumbnail", original)
    assert answer["revision"] != file_revision(library.template_path(template_id))
    with pytest.raises(TemplateChanged):
        library.save(mine, template_id, base_revision=answer["revision"])


def test_the_results_screen_writes_its_order_only_over_the_template_it_read(client, tmp_path, monkeypatch):
    """/runs/columns' template save: a drawer save landing between its read and its write is not written over; the
    order is saved for the batch and the answer says to save it again for the template."""
    from src.generic import library as library_module

    template_id = _template(client)
    out = _seed_run(tmp_path, zones=())
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary.update(templateId=template_id, columns=["Top", "Code", "Q1", "Q2", "Q3"])
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    original = library_module.TemplateLibrary.load_with_summary

    def read_then_a_drawer_save(self, template_id_):
        answer = original(self, template_id_)
        document = self.load(template_id_)
        document["crator"]["description"] = "saved in the drawer meanwhile"
        self.save(document, template_id_)
        return answer

    monkeypatch.setattr(library_module.TemplateLibrary, "load_with_summary", read_then_a_drawer_save)
    layout = [F("path"), F("file"), "Q3", "Q2", "Q1", "Code", "Top", F("error"), F("status"), F("notes"), F("folder")]
    answer = client.post("/api/runs/columns", json={"dir": run, "layout": layout, "template": True}, headers=ORIGIN).json()
    monkeypatch.setattr(library_module.TemplateLibrary, "load_with_summary", original)
    assert answer["template"]["saved"] is False and "Save the order again" in answer["template"]["reason"]
    assert _get(client, template_id)["document"]["crator"]["description"] == "saved in the drawer meanwhile"
    assert json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["resultLayout"] == layout


def test_get_template_racing_a_results_save_gives_a_revision_the_tab_cannot_write_over(client, tmp_path, monkeypatch):
    """Through the agent: GET /api/templates/{id} while the Results screen saves the template (the save lands while the
    GET works on the document). The drawer tab's next save, with what GET answered, is refused (409)."""
    from src.generic import library as library_module

    template_id = _template(client)
    original = library_module.compile_template
    landed = []

    def compile_while_a_save_lands(document, *args, **kwargs):
        if not landed:
            landed.append(True)

            def results_save():
                saved = client.get(f"/api/templates/{template_id}").json()["document"]
                saved["crator"]["description"] = "ORDER SAVED ON RESULTS"
                assert client.post("/api/templates", json={"document": saved, "id": template_id}, headers=ORIGIN).status_code == 200

            thread = threading.Thread(target=results_save)
            thread.start()
            thread.join()
        return original(document, *args, **kwargs)

    monkeypatch.setattr(library_module, "compile_template", compile_while_a_save_lands)
    got = _get(client, template_id)
    monkeypatch.setattr(library_module, "compile_template", original)
    assert landed
    got["document"]["crator"]["name"] = "Drawer tab's edit"
    answer = _save(client, got["document"], template_id, got["summary"]["revision"])
    assert answer.status_code == 409 or got["document"]["crator"].get("description") == "ORDER SAVED ON RESULTS"
    assert _get(client, template_id)["document"]["crator"]["description"] == "ORDER SAVED ON RESULTS"


# ------------------------------- review finding F5: Replace all or nothing; a held file, a stop half-way, the repair


def _replace_setup(tmp_path):
    """A user template "Replace Test" and an export of it changed (another description)."""
    library, template_id = _olympiad(tmp_path, "Replace Test")
    other = TemplateLibrary(library.builtin_root, tmp_path / "other" / "templates")
    document = library.load(template_id)
    document["crator"].pop("id", None)
    document["crator"]["description"] = "the imported version"
    exported = other.export_zip(other.save(document)["id"])
    return library, template_id, exported


def _files_of(folder: Path):
    return {item.name: item.read_bytes() for item in folder.iterdir() if item.is_file()}


def _leftovers(library):
    return sorted(item.name for item in library.user_root.iterdir() if ".importing-" in item.name or ".replaced-" in item.name)


def test_replace_with_a_file_held_open_changes_nothing_and_says_why(tmp_path):
    """The reviewer's case: thumbnail.jpg held by a reader. Before: the folder was left with that file only and the
    template did not load. Now: refused with the reason, every file as it was, no backup and nothing left over."""
    library, template_id, exported = _replace_setup(tmp_path)
    folder = library.folder(template_id)
    before = _files_of(folder)
    with (folder / "thumbnail.jpg").open("rb"):
        with pytest.raises(Exception) as raised:
            library.import_file("x.crator-template.zip", exported, on_existing="replace", replace_id=template_id)
    assert "could not be replaced" in str(raised.value) and "open in another program" in str(raised.value)
    assert "nothing was changed" in str(raised.value)
    assert _files_of(folder) == before and library.load(template_id)["crator"]["description"] != "the imported version"
    assert _leftovers(library) == [] and not list((library.user_root.parent / "template-backups").glob("*"))
    # Once the file is let go, the same Replace goes through.
    summary = library.import_file("x.crator-template.zip", exported, on_existing="replace", replace_id=template_id)
    assert summary["replaced"] and library.load(template_id)["crator"]["description"] == "the imported version"


def test_replace_with_a_hold_released_half_way_is_all_old_or_all_new(tmp_path):
    """A reader that lets go at any moment while Replace runs: every time the template is the old one exactly or the
    new one, loads, and nothing is left over."""
    import time

    library, template_id, exported = _replace_setup(tmp_path)
    folder = library.folder(template_id)
    outcomes = set()
    for attempt in range(12):
        before = _files_of(folder)
        handle = (folder / "omr_marker.jpg").open("rb")
        releaser = threading.Timer(0.002 * attempt, handle.close)
        releaser.start()
        try:
            library.import_file("x.crator-template.zip", exported, on_existing="replace", replace_id=template_id)
            outcomes.add("new")
        except Exception as error:
            assert "nothing was changed" in str(error)
            assert _files_of(folder) == before
            outcomes.add("old")
        finally:
            releaser.join()
            handle.close()
            time.sleep(0.01)
        assert library.load(template_id)["crator"]["name"] == "Replace Test" and _leftovers(library) == []
    assert outcomes  # at least one of the two; which ones depends on the timing


@pytest.mark.parametrize("stop_at", ["while the new one is prepared", "after the old one is moved aside", "after the swap"])
def test_a_replace_stopped_half_way_is_put_right_at_the_next_start(tmp_path, monkeypatch, stop_at):
    """CRATOR stopped (killed) between the steps: the next start finds the template as it was (the swap did not finish)
    or the new one (it did), never none, and no folder left over."""
    from src.generic import library as library_module

    library, template_id, exported = _replace_setup(tmp_path)
    folder = library.folder(template_id)
    before = _files_of(folder)
    real_replace, real_rmtree = library_module.os.replace, library_module.shutil.rmtree
    calls = []

    def stop(*_args, **_kwargs):
        raise KeyboardInterrupt("CRATOR stopped")

    if stop_at == "while the new one is prepared":
        monkeypatch.setattr(library_module, "write_template", stop)
    elif stop_at == "after the old one is moved aside":
        def replace_once(source, target):
            calls.append(source)
            if len(calls) == 2:
                stop()
            return real_replace(source, target)
        monkeypatch.setattr(library_module.os, "replace", replace_once)
    else:
        def rmtree_parked(path, *args, **kwargs):
            if ".replaced-" in str(path):
                stop()
            return real_rmtree(path, *args, **kwargs)
        monkeypatch.setattr(library_module.shutil, "rmtree", rmtree_parked)
    with pytest.raises(KeyboardInterrupt):
        library.import_file("x.crator-template.zip", exported, on_existing="replace", replace_id=template_id)
    monkeypatch.undo()
    assert _leftovers(library)  # what the stop left
    started = TemplateLibrary(library.builtin_root, library.user_root)  # the next start
    assert started.repair()
    assert _leftovers(started) == []
    description = started.load(template_id)["crator"]["description"]
    if stop_at == "after the swap":
        assert description == "the imported version"
    else:
        assert _files_of(folder) == before and description != "the imported version"


def test_the_agent_repairs_an_unfinished_replace_when_it_starts(tmp_path, monkeypatch):
    """A leftover of a stopped Replace in the user's templates folder is put right when the agent starts."""
    import os as os_module

    from fastapi.testclient import TestClient

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    templates = tmp_path / "userdata" / "templates"
    library, template_id = _olympiad(tmp_path / "userdata", "Repair Me")
    assert library.user_root == templates
    folder = library.folder(template_id)
    before = _files_of(folder)
    os_module.replace(folder, templates / f"{template_id}.replaced-0123abcd")  # stopped after the old one moved aside
    (templates / f"{template_id}.importing-0123abcd").mkdir()
    from agent.app import create_app

    with TestClient(create_app()) as started:
        assert started.get(f"/api/templates/{template_id}").status_code == 200
    assert _files_of(folder) == before and _leftovers(library) == []


def test_a_normal_save_with_its_file_held_open_changes_nothing(tmp_path):
    """template.json held by a reader: the save is refused with the reason and the file is as it was."""
    library, template_id = _olympiad(tmp_path, "Held Save")
    folder = library.folder(template_id)
    before = _files_of(folder)
    document = library.load(template_id)
    document["crator"]["description"] = "not written"
    with (folder / "template.json").open("rb"):
        with pytest.raises(Exception) as raised:
            library.save(document, template_id)
    assert "open in another program" in str(raised.value) and "nothing was changed" in str(raised.value)
    assert _files_of(folder) == before


def test_a_save_with_a_new_picture_held_open_changes_nothing(tmp_path):
    """A new sheet picture (an asset) to write while the old picture is held: no file of the template changes."""
    library, template_id = _olympiad(tmp_path, "Held Picture")
    folder = library.folder(template_id)
    (folder / "reference.jpg").write_bytes(b"old picture")
    before = _files_of(folder)
    new_picture = tmp_path / "new.jpg"
    new_picture.write_bytes(b"new picture")
    document = library.load(template_id)
    document["crator"]["description"] = "with the new picture"
    win32file = pytest.importorskip("win32file")
    # Held as a program that shares nothing holds it (Excel, a viewer): it cannot be written while held.
    held = win32file.CreateFile(str(folder / "reference.jpg"), win32file.GENERIC_READ, 0, None, win32file.OPEN_EXISTING, 0, None)
    try:
        with pytest.raises(Exception) as raised:
            library.save(document, template_id, assets={"reference.jpg": new_picture})
    finally:
        held.Close()
    assert "open in another program" in str(raised.value)
    assert _files_of(folder) == before


def test_a_backup_that_cannot_be_made_whole_leaves_none_and_replaces_nothing(tmp_path, monkeypatch):
    from src.generic import library as library_module

    library, template_id, exported = _replace_setup(tmp_path)
    folder = library.folder(template_id)
    before = _files_of(folder)

    def half_a_copy(source, target, *args, **kwargs):
        Path(target).mkdir(parents=True)
        (Path(target) / "template.json").write_bytes(b"half")
        raise PermissionError(13, "Access is denied", str(Path(source) / "reference.jpg"))

    monkeypatch.setattr(library_module.shutil, "copytree", half_a_copy)
    with pytest.raises(Exception) as raised:
        library.import_file("x.crator-template.zip", exported, on_existing="replace", replace_id=template_id)
    monkeypatch.undo()
    assert "could not be backed up" in str(raised.value)
    assert not list((library.user_root.parent / "template-backups").glob("*"))
    assert _files_of(folder) == before and _leftovers(library) == []


# ------------------------------------------------------------------------------------ the sheet's pictures


def test_a_new_picture_changes_the_pictures_revision_and_a_save_without_one_does_not(tmp_path):
    """A new sheet picture can leave template.json as it was (the same page and rectangle): the summary's
    ``pictureRevision`` tells the drawer, so boxes moved in another tab are never combined with it (templateMerge.ts)."""
    library, template_id = _olympiad(tmp_path, "Pictures")
    folder = library.folder(template_id)
    (folder / "reference.jpg").write_bytes(b"first picture")
    document, summary = library.load_with_summary(template_id)
    first = summary["pictureRevision"]
    assert first and first == library.summary(template_id)["pictureRevision"]
    document["crator"]["description"] = "saved again, no new picture"
    assert library.save(document, template_id)["pictureRevision"] == first
    new_picture = tmp_path / "new.jpg"
    new_picture.write_bytes(b"second picture")
    saved = library.save(library.load(template_id), template_id, assets={"reference.jpg": new_picture})
    assert saved["pictureRevision"] not in (None, first)
    assert library.load_with_summary(template_id)[1]["pictureRevision"] == saved["pictureRevision"]
    # Written again with the same bytes (as a designer save renders the same picture): the same revision.
    (folder / "reference.jpg").write_bytes(b"second picture")
    assert library.summary(template_id)["pictureRevision"] == saved["pictureRevision"]
    (folder / "reference.jpg").write_bytes(b"third picture")
    assert library.summary(template_id)["pictureRevision"] != saved["pictureRevision"]


def test_the_drawer_is_told_the_pictures_revision_with_the_template(client):
    template_id = _template(client)
    got = _get(client, template_id)
    folder = _file(client, template_id).parent
    assert "pictureRevision" in got["summary"] and got["summary"]["pictureRevision"] == picture_revision(folder)


def test_a_new_picture_landing_while_the_template_is_read_is_not_said_with_the_old_document(tmp_path, monkeypatch):
    """As F3 for the file: the pictures' revision is read with the file, under the lock, so a picture written while the
    rest of the summary is made does not label the old document with the new picture (nor block that save)."""
    from src.generic import library as library_module

    library, template_id = _olympiad(tmp_path, "Picture Race")
    folder = library.folder(template_id)
    (folder / "reference.jpg").write_bytes(b"old picture")
    before = picture_revision(folder)
    original = library_module.compile_template

    def compile_while_a_picture_lands(document, *args, **kwargs):
        (folder / "reference.jpg").write_bytes(b"new picture, saved in another tab")
        return original(document, *args, **kwargs)

    monkeypatch.setattr(library_module, "compile_template", compile_while_a_picture_lands)
    _, summary = library.load_with_summary(template_id)
    monkeypatch.setattr(library_module, "compile_template", original)
    assert summary["pictureRevision"] == before != picture_revision(folder)
