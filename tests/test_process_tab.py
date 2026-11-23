"""The Process tab made plain (ADR-067): the agent's side.

* "Save JPG copies in": a chosen folder holds the bundle folders itself (with a run and alone), the folders it may not
  be refused by one rule (``result_files.copies_folder_problem``) in the plan, the run and the copies alone; without a
  choice the copies go to Compressed Files exactly as before.
* The run panel's clock and rows: status.json carries when each part started and ended (``times``), the JPG job says
  what it does without its logs (``stage``, ``started``, ``made``, ``ended``), the reader says "Saving the readings"
  between its last sheet and its record, and a finish that writes no file (the Google batch writes them) no longer says
  "Result files written".
* The template list says whether a correction window is set to Check with AI (``correctionAi``).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from src.generic.result_files import BATCHES_FOLDER, COMPRESSED_FOLDER, copies_folder_problem
from tests.test_bundle_batches import _bundles, _copies_done, _session, _start
from tests.test_finish import _finish_process
from tests.test_generic_api import _wait_done
from tests.test_handwriting_choice import AI_ONE, _mixed_template, _run, fake_handwriting_worker  # noqa: F401  (fixture)
from tests.test_overlay import make_record
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


# ------------------------------------------------------------------ the rule

def test_a_chosen_folder_for_the_copies_and_the_folders_it_may_not_be(tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    (root / BATCHES_FOLDER).mkdir(parents=True)
    (root / "CSV").mkdir()
    # Good places: another drive's folder, the output folder's Compressed Files, a folder beside the output folder.
    assert copies_folder_problem(tmp_path / "JPG", scans, root) is None
    assert copies_folder_problem(root / COMPRESSED_FOLDER, scans, root) is None
    assert copies_folder_problem(root / COMPRESSED_FOLDER / "November", scans, root) is None
    assert copies_folder_problem(tmp_path / "3. Output" / COMPRESSED_FOLDER, scans, root) is None
    # Refused, each with its reason.
    assert "Choose a folder" in copies_folder_problem("", scans, root)
    assert "full folder path" in copies_folder_problem("JPG copies", scans, root)
    assert "read as scans next time" in copies_folder_problem(scans, scans, root)
    assert "read as scans next time" in copies_folder_problem(scans / "EBDL002" / "copies", scans, root)
    assert "is inside “1. Input”" in copies_folder_problem(tmp_path / "1. Input", scans / "EBDL002", root)
    assert "is the output folder" in copies_folder_problem(root, scans, root)
    assert "result files" in copies_folder_problem(root / "CSV", scans, root)
    assert "result files" in copies_folder_problem(root / BATCHES_FOLDER / "E2", scans, root)
    assert "record of a batch" in copies_folder_problem(tmp_path / "x" / ".crator", scans, root)
    assert "moved after reading" in copies_folder_problem(tmp_path / "Processed_files" / "jpg", scans, root)
    moved = tmp_path / "Archive"
    assert "moved after reading" in copies_folder_problem(moved / "jpg", scans, root, [moved, tmp_path / "Errors"])
    assert copies_folder_problem(tmp_path / "JPG", scans, root, [moved, tmp_path / "Errors"]) is None


# ------------------------------------------------------------------ through the agent

def test_the_plan_says_where_the_copies_go_and_why_not(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    plain = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    assert plain["compressDir"] == str(root / COMPRESSED_FOLDER) and "copiesProblem" not in plain
    chosen = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root), "copies": str(tmp_path / "JPG")}).json()
    assert chosen["compressDir"] == str(tmp_path / "JPG") and chosen["copiesProblem"] is None
    wrong = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root), "copies": str(scans / "x")}).json()
    assert "read as scans next time" in wrong["copiesProblem"]
    moved = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root), "copies": str(tmp_path / "Archive" / "jpg"),
                                                     "move": 1, "processed": str(tmp_path / "Archive")}).json()
    assert "moved after reading" in moved["copiesProblem"]


def test_copies_made_with_the_run_go_to_the_chosen_folder(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    chosen = tmp_path / "D" / "JPG copies"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true", copiesDir=str(chosen))
    assert response.status_code == 200, response.text
    assert Path(response.json()["compression"]["outputPath"]) == chosen
    copies = _copies_done(client, session_id)
    assert copies["state"] == "done", copies
    assert (chosen / "EBDL002" / "a.jpg").is_file() and (chosen / "MBDL005" / "b.jpg").is_file()
    assert not (root / COMPRESSED_FOLDER).exists()  # nothing in the default folder
    # What the job did, said without its logs (the Process screen never asks for them), and when.
    quiet = client.get(f"/session/{session_id}/compress/status", params={"includeLogs": "false"}).json()
    assert quiet["messages"] == [] and quiet["stage"] is None and quiet["state"] == "done"
    assert quiet["started"] <= quiet["made"] <= quiet["ended"]
    assert _wait_done(client, session_id)["state"] == "done"
    assert (root / "CSV" / "E2_M5_2.csv").is_file()


def test_a_refused_folder_for_the_copies_starts_nothing(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    for chosen, words in ((scans / "jpg", "read as scans next time"), (root, "is the output folder"),
                          (tmp_path / "Archive" / "jpg", "moved after reading")):
        response = _start(client, _session(client), scans, root, compressJpg="true", copiesDir=str(chosen),
                          moveScans="true", processedDir=str(tmp_path / "Archive"))
        assert response.status_code == 400 and words in response.json()["detail"], (chosen, response.text)
    assert not (root / BATCHES_FOLDER).exists()


def test_without_a_choice_the_copies_go_to_compressed_files_as_before(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true", copiesDir="")
    assert response.status_code == 200, response.text
    assert Path(response.json()["compression"]["outputPath"]) == root / COMPRESSED_FOLDER
    assert _copies_done(client, session_id)["state"] == "done"
    assert (root / COMPRESSED_FOLDER / "EBDL002" / "a.jpg").is_file()
    assert _wait_done(client, session_id)["state"] == "done"


def test_copies_alone_into_a_chosen_folder_need_no_output_folder(client, tmp_path):
    scans = _bundles(tmp_path / "EBDL002", {"": ["a.jpeg", "b.jpeg"]})
    chosen = tmp_path / "JPG copies"
    session_id = _session(client)
    response = client.post(f"/session/{session_id}/compress/start", headers=ORIGIN,
                           data={"inputDirPath": str(scans), "bundleLayout": "true", "copiesDir": str(chosen)})
    assert response.status_code == 200, response.text
    assert _copies_done(client, session_id)["state"] == "done"
    assert sorted(path.name for path in (chosen / "EBDL002").iterdir()) == ["a.jpg", "b.jpg"]
    refused = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                          data={"inputDirPath": str(scans), "bundleLayout": "true", "copiesDir": str(scans / "jpg")})
    assert refused.status_code == 400 and "read as scans next time" in refused.json()["detail"]


def test_status_says_when_each_part_started_and_ended(client, tmp_path):
    scans = _bundles(tmp_path / "1. Input", {"EBDL002": ["a.jpeg"], "MBDL005": ["b.jpeg"]})
    root = tmp_path / "2. Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true")
    assert response.status_code == 200, response.text
    done = _wait_done(client, session_id)
    assert done["state"] == "done", done
    times = done["times"]
    assert times["start"] <= times["reading"] <= times["readEnd"] <= times["finishStart"] <= times["finishEnd"] <= times["end"]
    assert "aiStart" not in times  # no Google batch in this run
    copies = _copies_done(client, session_id)
    assert copies["started"] >= times["start"] and copies["ended"] >= copies["made"]
    # The reader said it was saving its readings after its last sheet, before its summary.
    lines = client.get(f"/session/{session_id}/logs/tail", params={"limit": 400}).json()["lines"]
    saving = [index for index, line in enumerate(lines) if "status=saving_readings message=Saving the readings" in line]
    summary = [index for index, line in enumerate(lines) if "CRATOR_SUMMARY" in line]
    assert saving and summary and saving[0] < summary[0], lines


def test_a_finish_that_writes_no_file_does_not_say_they_were_written(tmp_path):
    out = make_record(tmp_path, 6, 3)
    process = _finish_process(out, "--noFiles")
    output = process.communicate(timeout=120)[0].decode("utf-8", "replace")
    assert process.returncode == 0, output
    assert "message=Checked; the result files are written when AI's answers are in" in output
    assert "Result files written" not in output
    process = _finish_process(out)
    output = process.communicate(timeout=120)[0].decode("utf-8", "replace")
    assert process.returncode == 0 and "message=Result files written" in output


def test_the_template_list_says_whether_corrections_are_checked_with_ai(tmp_path):
    from src.generic.library import TemplateLibrary
    from tests.ai_correction_seed import PAGE, WINDOW

    for name, window in (("with-ai", WINDOW), ("without-ai", {key: value for key, value in WINDOW.items() if key != "ai"}), ("no-window", None)):
        folder = tmp_path / "templates" / name
        folder.mkdir(parents=True)
        raw = {"pageDimensions": PAGE, "crator": {"name": name, "zones": [window] if window else [], "fields": []}}
        (folder / "template.json").write_text(json.dumps(raw), encoding="utf-8")
    library = TemplateLibrary(tmp_path / "builtin", tmp_path / "templates")
    assert library.summary("with-ai")["correctionAi"] is True
    assert library.summary("without-ai")["correctionAi"] is False
    assert library.summary("no-window")["correctionAi"] is False


@pytest.mark.parametrize("processors", [6, 8, 12, 16])
def test_the_owners_mode_gets_the_offline_split(client, tmp_path, fake_handwriting_worker, monkeypatch, processors):
    """With AI check (the Google batch after the reading) reads every box on this computer first: the run asks for, and
    gets, the worker split of an offline reading, never the one of a reading with AI (ADR-067; on 6, 8 and 12 processors
    the two differ). The screen builds the request and the budget question from one plan (web/src/lib/handwriting.ts runPlan)."""
    import agent.cpu_budget as cpu_budget

    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-0000")
    monkeypatch.setattr(cpu_budget.os, "cpu_count", lambda: processors)
    offline = client.get("/system/paths", params={"geminiEnabled": "false", "jpgEnabled": "false", "offlineHandwriting": "true"}).json()
    with_ai = client.get("/system/paths", params={"geminiEnabled": "true", "jpgEnabled": "false", "offlineHandwriting": "false"}).json()
    if processors < 16:  # the cases the old screen got wrong (the agent's clamp hid it from 16 on)
        assert offline["recommended_omr_threads"] != with_ai["recommended_omr_threads"]
    template_id = _mixed_template(client, (AI_ONE,), name="Owner like")
    # The screen sends the offline recommendation (Balanced); the agent keeps it and keeps the readers' processors.
    session_id, started = _run(client, tmp_path, "owner", handwritingEngine="local", templateId=template_id,
                               numThreads=str(offline["recommended_omr_threads"]))
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["numThreads"] == offline["recommended_omr_threads"]
    assert body["cpuBudget"]["offline_handwriting_reserve"] == offline["offline_handwriting_reserve"] > 0
    assert body["handwriting"]["offline"] == ["Class"] and body["handwriting"]["ai"] == []
    assert _wait_done(client, session_id)["state"] == "done"
