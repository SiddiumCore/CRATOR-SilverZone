"""Offline-first handwriting: the run's Offline / AI / Off choice, and dated results folders.

* ``src/generic/handwriting_plan.py``: which reader reads each handwriting zone
  for a choice (the template is never edited), the run record in run.json, and
  the reader a later reading from Results keeps.
* ``POST /session/{id}/run``: ``handwritingEngine`` (local / ai / off) and the
  unchanged ``extractContactInfo`` contract when it is absent; ``newFolderPerRun``.
* ``POST /api/runs/handwriting``: ``engine``, defaulting to the run's own choice.

AI is never called: the handwriting worker is replaced by a tiny script, and the
key lookup is pointed away from any real key file.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from src.generic.fields import compile_template, normalize_crator
from src.generic.handwriting_plan import (
    as_ai_zone,
    as_offline_zone,
    normalize_engine,
    plan_zones,
    readable_offline,
    readers_summary,
    record_in_summary,
    recorded_engine,
    run_record,
    worker_engine,
)
from src.generic.run_folders import dated_folder_name, dated_run_folder, safe_folder_name
from tests.test_generic_api import ROOT, _inputs, _wait_done
from tests.test_results_round3 import ORIGIN, _finish, _open, _seed_run, _start, _summary, client  # noqa: F401  (fixture)

PAGE = [1000, 1400]
# One value per box, read offline (two values, each with its own box and text kind).
LOCAL_ONE = {"id": "hw_name", "kind": "handwriting", "name": "Name", "engine": "local", "charset": "name", "rect": [100, 300, 400, 60]}
LOCAL_TWO = {
    "id": "hw_contact",
    "kind": "handwriting",
    "name": "Contact",
    "engine": "local",
    "rect": [100, 400, 400, 60],
    "outputs": [{"name": "Phone", "rect": [100, 400, 200, 60], "charset": "digits"}, {"name": "Email", "rect": [320, 400, 300, 60], "charset": "email"}],
}
# Set to AI in the template: one value (readable offline too) and several values in one box (AI only).
AI_ONE = {"id": "hw_class", "kind": "handwriting", "name": "Class", "engine": "gemini", "rect": [100, 500, 300, 60], "outputs": [{"name": "Class", "hint": "the class"}]}
AI_MANY = {"id": "hw_band", "kind": "handwriting", "name": "Contact details", "engine": "gemini", "rect": [100, 600, 700, 120], "outputs": [{"name": "Parent_Name", "hint": "parent"}, {"name": "Mobile_No"}]}


def _meta(*zones):
    return normalize_crator({"fields": [], "zones": [dict(zone) for zone in zones]}, PAGE)


def _names(zones):
    return [zone["name"] for zone in zones]


# ---------------------------------------------------------------- the plan


def test_template_engine_keeps_each_zones_own_reader():
    meta = _meta(LOCAL_ONE, LOCAL_TWO, AI_ONE, AI_MANY)
    ai, offline, skipped = plan_zones(meta, "template")
    assert _names(ai) == ["Class", "Contact details"] and _names(offline) == ["Name", "Contact"] and skipped == []
    # The readers get the zones exactly as the template has them.
    assert offline[1] == meta["zones"][1] and ai[1] == meta["zones"][3]


def test_offline_reads_every_zone_it_can_and_skips_several_values_in_one_box():
    meta = _meta(LOCAL_ONE, LOCAL_TWO, AI_ONE, AI_MANY)
    ai, offline, skipped = plan_zones(meta, "local")
    assert ai == []
    assert _names(offline) == ["Name", "Contact", "Class"]
    assert _names(skipped) == ["Contact details"]
    converted = offline[2]
    assert converted["engine"] == "local" and converted["charset"] == "text"
    assert converted["outputs"] == [{"name": "Class", "hint": "the class"}] and converted["rect"] == AI_ONE["rect"]
    # The converted zone is valid for the offline reader (one value per box).
    assert compile_template({"pageDimensions": PAGE, "crator": {"fields": [], "zones": [converted]}})["crator"]["zones"][0]["engine"] == "local"
    assert [readable_offline(zone) for zone in meta["zones"]] == [True, True, True, False]


def test_ai_reads_every_zone_offline_zones_included():
    meta = _meta(LOCAL_ONE, LOCAL_TWO, AI_ONE, AI_MANY)
    ai, offline, skipped = plan_zones(meta, "gemini")
    assert offline == [] and skipped == []
    assert _names(ai) == ["Name", "Contact", "Class", "Contact details"]
    name, contact = ai[0], ai[1]
    # Offline text kinds become hints; the image covers every value's own box.
    assert name["engine"] == "gemini" and "charset" not in name
    assert name["outputs"] == [{"name": "Name", "hint": "a person's name"}]
    assert contact["outputs"] == [{"name": "Phone", "hint": "digits only"}, {"name": "Email", "hint": "an e-mail address"}]
    assert contact["rect"] == [100, 400, 520, 60]
    # A hint the author wrote wins over the text kind.
    hinted = as_ai_zone(dict(LOCAL_ONE, outputs=[{"name": "Name", "hint": "the pupil's full name"}]))
    assert hinted["outputs"][0]["hint"] == "the pupil's full name"
    # The request plan accepts the converted zones (keys = the value names).
    from src.generic.handwriting import build_request_plan

    key_to_name, schema, _text = build_request_plan(ai)
    assert sorted(key_to_name.values()) == sorted(["Class", "Email", "Name", "Parent_Name", "Phone", "Mobile_No"])
    assert "uncertain_fields" in schema["properties"]


def test_plan_never_changes_the_template():
    meta = _meta(LOCAL_TWO, AI_ONE, AI_MANY)
    before = json.dumps(meta, sort_keys=True)
    for engine in ("template", "local", "gemini", "ai"):
        plan_zones(meta, engine)
    as_offline_zone(meta["zones"][1])
    as_ai_zone(meta["zones"][0])
    assert json.dumps(meta, sort_keys=True) == before


def test_engine_names_and_choices():
    assert normalize_engine(None) == "template" and normalize_engine("AI") == "gemini" and normalize_engine(" local ") == "local"
    with pytest.raises(ValueError):
        normalize_engine("cloud")
    assert worker_engine("local") == "local" and worker_engine("ai") == "gemini" and worker_engine("off") is None
    with pytest.raises(ValueError):
        worker_engine("template")


def test_readers_summary_of_the_builtin_templates():
    def meta_of(template_id):
        path = ROOT / "templates" / "library" / template_id / "template.json"
        return compile_template(json.loads(path.read_text(encoding="utf-8")))["crator"]

    silverzone = readers_summary(meta_of("silverzone-olympiad"))
    assert silverzone["zones"] == 1 and silverzone["offline"] == 0
    assert silverzone["aiOnly"] == [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No", "Email", "Whatsapp_Username"]}]
    quick = readers_summary(meta_of("designer-quick-test-50"))
    assert quick == {"zones": 3, "offline": 3, "aiOnly": []}


def test_run_record_and_the_reader_results_keeps():
    meta = _meta(LOCAL_ONE, AI_ONE, AI_MANY)
    local = run_record(meta, "local")
    assert local == {"choice": "local", "offline": ["Name", "Class"], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]}
    assert run_record(meta, "ai")["ai"] == ["Name", "Class", "Contact details"]
    assert run_record(meta, "off") == {"choice": "off", "offline": [], "ai": [], "skipped": []}
    assert run_record(meta, "template") == {"choice": "template", "offline": ["Name"], "ai": ["Class", "Contact details"], "skipped": []}
    # Retry / Continue in Results keep the reader that ran: AI only after a run read with AI.
    assert recorded_engine({"handwriting": local}) == "local"
    assert recorded_engine({"handwriting": {"choice": "ai"}}) == "gemini"
    # Off reads offline later too (offline first: never a silent paid fallback).
    assert recorded_engine({"handwriting": {"choice": "off"}}) == "local"
    # An API caller that did not choose, or a run from before the choice: the template's engines, as before.
    assert recorded_engine({"handwriting": {"choice": "template"}}) == "template"
    assert recorded_engine({}) == "template" and recorded_engine(None) == "template"


def test_record_in_summary_keeps_the_rest_of_run_json(tmp_path):
    folder = tmp_path / "out" / ".crator"
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps({"format": 1, "counts": {"total": 3}}), encoding="utf-8")
    assert record_in_summary(tmp_path / "out", {"choice": "local", "offline": ["Name"], "ai": [], "skipped": []})
    summary = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    assert summary["counts"] == {"total": 3} and summary["handwriting"]["choice"] == "local"
    assert not list(folder.glob("*.tmp"))
    assert record_in_summary(tmp_path / "missing", {"choice": "off"}) is False


# ------------------------------------------------------------ dated folders


def test_dated_folder_is_made_atomically(tmp_path):
    from src.generic.run_folders import create_dated_run_folder

    when = datetime(2026, 10, 5, 9, 5)
    first = create_dated_run_folder(tmp_path / "base", "Exam", when)
    second = create_dated_run_folder(tmp_path / "base", "Exam", when)
    assert first.is_dir() and second.is_dir()
    assert (first.name, second.name) == ("Exam 2026-10-05 09.05", "Exam 2026-10-05 09.05 (2)")


def test_dated_folder_names_are_safe_and_unique(tmp_path):
    when = datetime(2026, 10, 5, 14, 30, 59)
    assert dated_folder_name("Final Exam", when) == "Final Exam 2026-10-05 14.30"
    assert safe_folder_name('Class 10: "A"/B?') == "Class 10_ _A__B_"
    assert safe_folder_name(" . ") == "Run" and safe_folder_name("Exam...") == "Exam"
    assert len(safe_folder_name("x" * 300)) == 80
    first = dated_run_folder(tmp_path, "Final Exam", when)
    assert first == tmp_path / "Final Exam 2026-10-05 14.30" and not first.exists()
    first.mkdir()
    second = dated_run_folder(tmp_path, "Final Exam", when)
    assert second.name == "Final Exam 2026-10-05 14.30 (2)"
    second.mkdir()
    assert dated_run_folder(tmp_path, "Final Exam", when).name == "Final Exam 2026-10-05 14.30 (3)"
    # A drive root has no folder name.
    assert dated_run_folder(tmp_path, "", when).name == "Run 2026-10-05 14.30"


# ------------------------------------------------------ through the agent

FAKE_WORKER = r"""
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
row = {"path": str(out / "not-a-sheet.jpg"), "rel": "not-a-sheet.jpg", "values": {}, "uncertain": [], "error": ""}
(out / "handwriting.jsonl").write_text(json.dumps(row) + chr(10), encoding="utf-8")
sys.exit(0)
"""


@pytest.fixture()
def no_ai_key(monkeypatch):
    """No AI key anywhere: no environment variable, no key file, no stored credential."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    real_read_text = pathlib.Path.read_text

    def read_text(self, *args, **kwargs):
        if self.name == "gemini_config.json":
            raise FileNotFoundError(str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    try:
        import win32cred  # type: ignore[import-not-found]

        def missing(*_args, **_kwargs):
            raise OSError("no credential")

        monkeypatch.setattr(win32cred, "CredRead", missing)
    except ImportError:
        pass


@pytest.fixture()
def fake_handwriting_worker(monkeypatch):
    """The handwriting worker is replaced by FAKE_WORKER; bubble reading runs for real."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    commands = []

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        commands.append(list(command))
        env = kwargs.get("env") or {}
        commands[-1].append(f"KEY={'set' if env.get('GEMINI_API_KEY') else 'none'}")
        return real_popen([sys.executable, "-c", FAKE_WORKER, command[command.index("--outputDir") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return commands


def _engine_of(command):
    return command[command.index("--hwEngine") + 1]


def _run(client, tmp_path, name, **data):
    (tmp_path / name).mkdir(parents=True, exist_ok=True)
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    form = {"templateId": "silverzone-olympiad", "inputDirPath": str(_inputs(tmp_path / name)), "outputDirPath": str(tmp_path / name / "results"), "numThreads": "2", "outputFormats": "csv"}
    form.update(data)
    return session_id, client.post(f"/session/{session_id}/run", data=form, headers=ORIGIN)


def _run_json(folder: Path) -> dict:
    return json.loads((folder / ".crator" / "run.json").read_text(encoding="utf-8"))


def test_offline_on_a_template_whose_only_box_needs_ai(client, tmp_path, fake_handwriting_worker, no_ai_key):
    """Silverzone's contact band holds four values in one box: Offline reads nothing and says so."""
    session_id, started = _run(client, tmp_path, "a", handwritingEngine="local")
    assert started.status_code == 200, started.text
    assert started.json()["mode"] == "omr" and started.json()["handwriting"]["skipped"][0]["name"] == "Contact details"
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert fake_handwriting_worker == []  # no handwriting process at all
    assert any("only AI can read" in warning for warning in status["warnings"]), status
    record = _run_json(tmp_path / "a" / "results")["handwriting"]
    assert record["choice"] == "local" and record["skipped"][0]["values"][0] == "Parent_Name"


def test_ai_without_a_key_is_refused_with_a_plain_message(client, tmp_path, no_ai_key):
    _session, started = _run(client, tmp_path, "b", handwritingEngine="ai")
    assert started.status_code == 400
    assert started.json()["detail"].startswith("Reading handwriting with AI needs an AI key")
    assert not (tmp_path / "b" / "results").exists()  # refused before anything was written


def test_ai_reads_every_box_with_the_ai_reader(client, tmp_path, fake_handwriting_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    session_id, started = _run(client, tmp_path, "c", handwritingEngine="ai")
    assert started.status_code == 200, started.text
    assert started.json()["mode"] == "combined"
    status = _wait_done(client, session_id)
    assert status["state"] == "done", status
    assert _engine_of(fake_handwriting_worker[0]) == "gemini" and fake_handwriting_worker[0][-1] == "KEY=set"
    assert _run_json(tmp_path / "c" / "results")["handwriting"]["ai"] == ["Contact details"]


def test_off_reads_no_handwriting(client, tmp_path, fake_handwriting_worker, no_ai_key):
    session_id, started = _run(client, tmp_path, "d", handwritingEngine="off", extractContactInfo="true")
    assert started.status_code == 200, started.text
    assert started.json()["mode"] == "omr"
    assert _wait_done(client, session_id)["state"] == "done"
    assert fake_handwriting_worker == []
    assert _run_json(tmp_path / "d" / "results")["handwriting"]["choice"] == "off"


def test_unknown_choice_is_refused(client, tmp_path):
    _session, started = _run(client, tmp_path, "e", handwritingEngine="cloud")
    assert started.status_code == 400 and "local, ai or off" in started.json()["detail"]


def test_without_the_choice_extract_contact_info_works_as_before(client, tmp_path, fake_handwriting_worker, monkeypatch):
    """Older UIs and API users send only extractContactInfo: the template's engines, as before."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    session_id, started = _run(client, tmp_path, "f", extractContactInfo="true")
    assert started.status_code == 200, started.text
    assert started.json()["mode"] == "combined"
    assert _wait_done(client, session_id)["state"] == "done"
    assert _engine_of(fake_handwriting_worker[0]) == "template"
    assert _run_json(tmp_path / "f" / "results")["handwriting"]["choice"] == "template"
    # ... and without extractContactInfo nothing is read.
    session_id, started = _run(client, tmp_path / "f", "again")
    assert started.status_code == 200 and started.json()["mode"] == "omr"
    assert _wait_done(client, session_id)["state"] == "done"
    assert len(fake_handwriting_worker) == 1


def test_without_the_choice_a_missing_key_is_still_refused(client, tmp_path, no_ai_key):
    _session, started = _run(client, tmp_path, "g", extractContactInfo="true")
    assert started.status_code == 400 and "AI key" in started.json()["detail"]


def test_new_dated_folder_for_each_run(client, tmp_path, no_ai_key):
    base = tmp_path / "h" / "results"
    first_session, first = _run(client, tmp_path, "h", newFolderPerRun="true", handwritingEngine="off")
    assert first.status_code == 200, first.text
    first_dir = Path(first.json()["runDir"])
    assert first_dir.parent == base and first_dir.name.startswith("sheets 20")
    assert _wait_done(client, first_session)["state"] == "done"
    assert (first_dir / f"{first_dir.name}.csv").is_file()  # result files are named after the folder
    # The next run gets its own folder; the first one is untouched and both are listed.
    second_session, second = _run(client, tmp_path / "h", "x", newFolderPerRun="true", handwritingEngine="off", inputDirPath=str(tmp_path / "h" / "sheets"), outputDirPath=str(base))
    assert second.status_code == 200, second.text
    second_dir = Path(second.json()["runDir"])
    assert second_dir != first_dir and second_dir.parent == base
    assert _wait_done(client, second_session)["state"] == "done"
    listed = {Path(item["dir"]) for item in client.get("/api/runs").json()["runs"]}
    assert {first_dir.resolve(), second_dir.resolve()} <= listed
    # The dated folder opens in Results like any other.
    assert client.get("/api/runs/summary", params={"dir": str(second_dir)}).status_code == 200


# ------------------------------------------------- reading later in Results

ONE_VALUE_AI = {"id": "hw_name", "kind": "handwriting", "name": "Name", "engine": "gemini", "rect": [100, 600, 500, 80]}


@pytest.fixture()
def results_worker(monkeypatch):
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real_popen = subprocess.Popen
    commands = []

    def fake_popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command:
            return real_popen(command, *args, **kwargs)
        commands.append(list(command))
        return real_popen([sys.executable, "-c", FAKE_WORKER, command[command.index("--outputDir") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    return commands


def _with_record(out: Path, record: dict) -> None:
    path = out / ".crator" / "run.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["handwriting"] = record
    path.write_text(json.dumps(summary), encoding="utf-8")


def test_results_reading_keeps_the_offline_reader_of_an_offline_run(client, tmp_path, results_worker, no_ai_key):
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI,))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": []})
    run = _open(client, out)
    block = _summary(client, run)["handwriting"]
    assert block["engines"] == ["local"] and block["choice"] == "local" and block["skipped"] == []
    response = _start(client, run)
    assert response.status_code == 200, response.text  # no AI key needed: read offline
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[0]) == "local"


def test_results_reading_of_an_older_run_uses_the_template(client, tmp_path, results_worker, no_ai_key):
    run = _open(client, _seed_run(tmp_path, zones=(ONE_VALUE_AI,)))
    block = _summary(client, run)["handwriting"]
    assert block["engines"] == ["gemini"] and block["choice"] is None
    response = _start(client, run)
    assert response.status_code == 400 and response.json()["detail"].startswith("No AI key is set up")
    # The caller can choose the offline reader explicitly.
    response = _start(client, run, engine="local")
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[0]) == "local"


def test_results_never_falls_back_to_ai_after_an_offline_or_off_run(client, tmp_path, results_worker, monkeypatch):
    """A box only AI can read stays unread until AI is chosen, even with a key set up (no silent cost)."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    out = _seed_run(tmp_path, zones=(AI_MANY,))
    _with_record(out, {"choice": "local", "offline": [], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]})
    run = _open(client, out)
    # Nothing the default (offline) reader can read: no handwriting command is offered (zones 0; the screen offers AI instead).
    block = _summary(client, run)["handwriting"]
    assert block["zones"] == 0 and block["engines"] == [] and block["reader"] == "local"
    for body in ({}, {"engine": "local"}):
        response = _start(client, run, **body)
        assert response.status_code == 400 and response.json()["detail"].startswith("No handwriting box of this run can be read offline")
    assert _start(client, run, engine="cloud").status_code == 400
    assert results_worker == []
    # Off behaves the same; a box that holds one value is read offline, not with AI.
    _with_record(out, {"choice": "off", "offline": [], "ai": [], "skipped": []})
    assert _start(client, run).status_code == 400


def test_results_reading_after_off_reads_offline(client, tmp_path, results_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI,))
    _with_record(out, {"choice": "off", "offline": [], "ai": [], "skipped": []})
    run = _open(client, out)
    block = _summary(client, run)["handwriting"]
    assert block["engines"] == ["local"] and block["choice"] == "off"
    response = _start(client, run)
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[0]) == "local"


def test_results_reading_explicit_ai(client, tmp_path, results_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    out = _seed_run(tmp_path, zones=(AI_MANY,))
    _with_record(out, {"choice": "local", "offline": [], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]})
    run = _open(client, out)
    response = _start(client, run, engine="ai")
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[0]) == "gemini"


# ------------------------------------------- phase 2: Results, test on samples, carried values


def test_carried_values_keep_the_columns_a_reading_does_not_read(tmp_path):
    from src.generic.handwriting import carried_values, planned_columns
    from src.generic.runstore import path_key

    meta = _meta(LOCAL_ONE, AI_MANY)
    _ai, offline, _skipped = plan_zones(meta, "local")
    planned = planned_columns(offline)
    assert planned == {"Name"}
    final = tmp_path / "handwriting.jsonl"
    rows = [
        {"path": str(tmp_path / "a.jpg"), "values": {"Name": "OLD", "Parent_Name": "P A", "Mobile_No": "98"}, "uncertain": ["Mobile_No", "Name"], "error": ""},
        {"path": str(tmp_path / "b.jpg"), "values": {"Name": "B"}, "uncertain": [], "error": ""},
    ]
    final.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    carried = carried_values(final, planned)
    assert carried == {path_key(tmp_path / "a.jpg"): {"values": {"Parent_Name": "P A", "Mobile_No": "98"}, "uncertain": ["Mobile_No"]}}
    assert carried_values(tmp_path / "missing.jsonl", planned) == {}
    assert carried_values(final, planned_columns(plan_zones(meta, "gemini")[0])) == {}


hw_local = pytest.importorskip("src.generic.handwriting_local")


@pytest.mark.skipif(not hw_local.available(), reason="onnxruntime or the PP-OCR model is not installed")
def test_reading_again_offline_keeps_values_only_ai_can_read(tmp_path):
    """Offline after AI: a box that holds several values is not read offline and keeps its AI values."""
    import shutil

    from src.generic.handwriting import CHECKPOINT_FILE, run_handwriting_extraction

    builtin = ROOT / "templates" / "library" / "silverzone-olympiad"
    folder = tmp_path / "template"
    shutil.copytree(builtin, folder)
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    document["crator"]["zones"].append({"id": "hw_school", "kind": "handwriting", "name": "School", "engine": "local", "charset": "text", "rect": [100, 120, 400, 50]})
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    sheets = _inputs(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    earlier = [
        {"path": str(path), "rel": path.name, "values": {"Parent_Name": f"AI {path.stem}", "Mobile_No": "9876543210", "Email": "", "Whatsapp_Username": "", "School": "x"}, "uncertain": ["Email"], "error": ""}
        for path in sorted(sheets.glob("*.jpeg"))
    ]
    (out / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in earlier), encoding="utf-8")
    result = run_handwriting_extraction(sheets, out, folder / "template.json", local_processes=0, engine="local")
    assert result["total"] == 2
    rows = [json.loads(line) for line in (out / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    for row in rows:
        assert row["values"]["Parent_Name"].startswith("AI ") and row["values"]["Mobile_No"] == "9876543210"
        assert "Email" in row["uncertain"]
        assert "School" in row["values"]  # read offline now
    # The checkpoint keeps them too, so a later retry cannot lose them.
    attempts = [json.loads(line) for line in (out / CHECKPOINT_FILE).read_text(encoding="utf-8").splitlines()]
    assert attempts and all(row["values"]["Mobile_No"] == "9876543210" for row in attempts)


def test_summary_block_describes_both_readers(client, tmp_path):
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI, AI_MANY))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]})
    run = _open(client, out)
    block = _summary(client, run)["handwriting"]
    assert block["reader"] == "local" and block["zones"] == 1 and block["engines"] == ["local"]
    assert block["total"] == 2 and block["offline"] == 1
    assert block["aiOnly"] == [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]
    # Nothing the offline reader can read: zones 0, but the block stays (the screen offers AI).
    out2 = _seed_run(tmp_path / "two", zones=(AI_MANY,))
    _with_record(out2, {"choice": "off", "offline": [], "ai": [], "skipped": []})
    block = _summary(client, _open(client, out2))["handwriting"]
    assert block["zones"] == 0 and block["reader"] == "local" and block["aiOnly"][0]["name"] == "Contact details"


def test_read_with_ai_becomes_the_batch_reader(client, tmp_path, results_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI, AI_MANY))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]})
    run = _open(client, out)
    response = _start(client, run, engine="ai", again=True)
    assert response.status_code == 200, response.text
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[-1]) == "gemini"
    record = _run_json(out)["handwriting"]
    assert record["choice"] == "ai" and record["skipped"] == [] and record["ai"] == ["Name", "Contact details"]
    block = _summary(client, run)["handwriting"]
    assert block["reader"] == "ai" and block["engines"] == ["gemini"]
    # Retry and Continue now use AI, without being told.
    response = _start(client, run)
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[-1]) == "gemini"


def test_a_failed_read_again_with_ai_keeps_the_batch_reader(client, tmp_path, monkeypatch):
    """A reading of every sheet with AI that fails is put back, and so is the batch's reader;
    a first reading that stops keeps what it read, so Continue goes on with AI."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real = subprocess.Popen

    def failing(command, *args, **kwargs):
        if "--handwritingOnly" in command:
            return real([sys.executable, "-c", "import sys; sys.exit(3)"], *args, **kwargs)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", failing)
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI,))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": []})
    run = _open(client, out)
    response = _start(client, run, engine="ai", again=True)
    assert _finish(client, response.json()["id"])["state"] == "error"
    assert _run_json(out)["handwriting"]["choice"] == "local"
    response = _start(client, run, engine="ai")
    assert _finish(client, response.json()["id"])["state"] == "error"
    assert _run_json(out)["handwriting"]["choice"] == "ai"


# ------------------------------------------------------------- test on samples


@pytest.fixture()
def fake_ai(monkeypatch):
    """GeminiZoneExtractor.extract answers locally (no network); counts the requests."""
    from src.generic import handwriting, review

    calls = []

    def extract(self, crops):
        calls.append(len(crops))
        names = list(self.key_to_name.values())
        return {name: f"AI-{name}" for name in names}, names[:1]

    monkeypatch.setattr(handwriting.GeminiZoneExtractor, "extract", extract)
    review._AI_TEST_CACHE.clear()
    yield calls
    review._AI_TEST_CACHE.clear()


def _silverzone():
    document = json.loads((ROOT / "templates" / "library" / "silverzone-olympiad" / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    return document


SAMPLES = [ROOT / "inputs" / "Input_1.jpeg", ROOT / "inputs" / "Input_2.jpeg"]
SILVERZONE = ROOT / "templates" / "library" / "silverzone-olympiad"


def _sample_test(engine, api_key):
    from src.generic.review import test_template_on_sheets

    return test_template_on_sheets(_silverzone(), SAMPLES, asset_dir=SILVERZONE, include_images=False, handwriting_engine=engine, api_key=api_key)


def test_sample_test_reads_offline_by_default_and_never_calls_ai(fake_ai):
    for engine in (None, "local"):
        result = _sample_test(engine, "test-not-a-real-key-0000")
        info = result["handwriting"]
        assert info["reader"] == "local" and info["skipped"] == ["Contact details"] and info["ai"] == []
        assert all(sheet["values"]["Parent_Name"] == "" for sheet in result["sheets"])
    off = _sample_test("off", "k")
    assert off["handwriting"]["reader"] == "off"
    assert fake_ai == []


def test_sample_test_with_ai_reads_once_per_sheet_and_reuses_the_answers(fake_ai):
    result = _sample_test("ai", "test-not-a-real-key-0000")
    info = result["handwriting"]
    assert info["reader"] == "ai" and info["ai"] == ["Contact details"] and info["failed"] == 0 and not info["noKey"]
    for sheet in result["sheets"]:
        assert sheet["values"]["Mobile_No"] == "AI-Mobile_No"
        assert any(item["code"] == "icr_low" and item["col"] == "Parent_Name" for item in sheet["issues"])
    assert fake_ai == [1, 1]  # one request per sheet, all of its boxes in it
    _sample_test("ai", "test-not-a-real-key-0000")
    assert fake_ai == [1, 1]  # a re-test (a calibration change) pays nothing


def test_sample_test_with_ai_but_no_key_reads_nothing(fake_ai):
    result = _sample_test("ai", "")
    assert result["handwriting"]["noKey"] is True and result["handwriting"]["ai"] == []
    assert fake_ai == []


def test_sample_test_api_takes_the_choice(client, fake_ai, no_ai_key):
    body = {"templateId": "silverzone-olympiad", "paths": [str(path) for path in SAMPLES], "imageWidth": 200}
    plain = client.post("/api/templates/test", json=body, headers=ORIGIN).json()
    assert plain["handwriting"]["reader"] == "local" and plain["handwriting"]["skipped"] == ["Contact details"]
    asked = client.post("/api/templates/test", json={**body, "handwritingEngine": "ai"}, headers=ORIGIN).json()
    assert asked["handwriting"]["noKey"] is True
    assert client.post("/api/templates/test", json={**body, "handwritingEngine": "cloud"}, headers=ORIGIN).status_code == 400
    assert fake_ai == []


ERROR_WORKER = r"""
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
row = {"path": str(out / "not-a-sheet.jpg"), "rel": "not-a-sheet.jpg", "values": {}, "uncertain": [], "error": "AI request timed out or the AI service was unavailable"}
(out / "handwriting.jsonl").write_text(json.dumps(row) + chr(10), encoding="utf-8")
"""


def test_a_read_with_ai_that_reads_nothing_keeps_the_batch_reader(client, tmp_path, monkeypatch):
    """No internet: every sheet failed with AI, so the batch stays offline (the AI line stays offered)."""
    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    real = subprocess.Popen

    def worker(command, *args, **kwargs):
        if "--handwritingOnly" in command:
            return real([sys.executable, "-c", ERROR_WORKER, command[command.index("--outputDir") + 1]], *args, **kwargs)
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", worker)
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI, AI_MANY))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": [{"name": "Contact details", "values": ["Parent_Name", "Mobile_No"]}]})
    run = _open(client, out)
    response = _start(client, run, engine="ai", again=True)
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _run_json(out)["handwriting"]["choice"] == "local"
    assert _summary(client, run)["handwriting"]["reader"] == "local"


def test_sample_test_keeps_ai_answers_while_calibrating_but_not_for_a_moved_zone(fake_ai):
    from src.generic.calibrate import apply_calibration
    from src.generic.review import test_template_on_sheets

    _sample_test("ai", "test-not-a-real-key-0000")
    assert fake_ai == [1, 1]
    nudged = apply_calibration(_silverzone(), {"dx": 4, "dy": -2})
    test_template_on_sheets(nudged, SAMPLES, asset_dir=SILVERZONE, include_images=False, handwriting_engine="ai", api_key="k", calibration_offset=(4, -2))
    assert fake_ai == [1, 1]  # moving every box while calibrating: the answers are reused
    moved = _silverzone()
    zone = next(zone for zone in moved["crator"]["zones"] if zone["kind"] == "handwriting")
    zone["rect"] = [zone["rect"][0] + 30, zone["rect"][1], zone["rect"][2], zone["rect"][3]]
    test_template_on_sheets(moved, SAMPLES, asset_dir=SILVERZONE, include_images=False, handwriting_engine="ai", api_key="k")
    assert fake_ai == [1, 1, 1, 1]  # the zone itself moved: read again


def test_sample_test_survives_any_ai_failure(monkeypatch):
    from src.generic import handwriting, review

    def broken(self, crops):
        raise ConnectionResetError("reset by peer")

    monkeypatch.setattr(handwriting.GeminiZoneExtractor, "extract", broken)
    review._AI_TEST_CACHE.clear()
    result = _sample_test("ai", "test-not-a-real-key-0000")
    info = result["handwriting"]
    assert info["failed"] == 2 and info["error"] == "AI reading failed on this sheet"
    assert all(sheet.get("hwError") for sheet in result["sheets"]) and len(result["sheets"]) == 2
    assert not review._AI_TEST_CACHE  # failures are not kept: the next test tries again


def test_an_empty_engine_means_the_batch_reader(client, tmp_path, results_worker, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    out = _seed_run(tmp_path, zones=(ONE_VALUE_AI,))
    _with_record(out, {"choice": "local", "offline": ["Name"], "ai": [], "skipped": []})
    run = _open(client, out)
    response = _start(client, run, engine="")
    assert _finish(client, response.json()["id"])["state"] == "done"
    assert _engine_of(results_worker[-1]) == "local" and _run_json(out)["handwriting"]["choice"] == "local"


@pytest.mark.skipif(os.name != "nt", reason="the 180-character limit applies on Windows")
def test_a_dated_folder_too_long_for_windows_says_what_the_folder_may_have(client, tmp_path, no_ai_key):
    session_id = client.post("/session", headers=ORIGIN).json()["sessionId"]
    sheets = _inputs(tmp_path)
    base = tmp_path / "r"
    # A results folder under 180 characters that the dated folder pushes over it.
    base = base / ("x" * max(1, 170 - len(str(base.resolve())) - 1))
    assert len(str(base.resolve())) < 180
    form = {"templateId": "silverzone-olympiad", "inputDirPath": str(sheets), "outputDirPath": str(base), "numThreads": "2", "outputFormats": "csv", "newFolderPerRun": "true", "handwritingEngine": "off"}
    response = client.post(f"/session/{session_id}/run", data=form, headers=ORIGIN)
    assert response.status_code == 400
    detail = response.json()["detail"]
    added = len(" sheets 2026-01-01 00.00")  # "<scans folder name> YYYY-MM-DD HH.MM"
    assert "once the new dated folder is added" in detail and f"adds {added} characters" in detail
    assert f"under {180 - added} characters (this one has {len(str(base.resolve()))})" in detail
    assert not base.exists()
    # Replacing the results (no dated folder) fits.
    form["newFolderPerRun"] = "false"
    assert client.post(f"/session/{session_id}/run", data=form, headers=ORIGIN).status_code == 200
    _wait_done(client, session_id)
