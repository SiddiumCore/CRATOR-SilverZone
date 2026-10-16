"""Evaluation round 3: one scoring choice per question, the folder for the
result files (``outputDir``) and opening only the files a grading recorded."""

from __future__ import annotations

import json
import os
import random
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.scoring.config import normalize_config
from src.scoring.engine import evaluate
from src.scoring.pipeline import OutputFolderError, RESULT_FILE, config_path, load_config, resolve_files_dir, run_evaluation

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = {"Origin": "http://127.0.0.1:5757"}
TEMPLATE_ID = "designer-standard-exam-100"

pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")


def _meta(*columns, options="ABCD"):
    return [{"column": column, "kind": "mcq", "options": list(options), "multi": False} for column in columns]


def _sheet(values, index=0):
    return {"i": index, "file": f"s{index}.jpg", "rel": f"s{index}.jpg", "status": "ok", "issues": [], "values": dict(values)}


# ---------------------------------------------------------------------------
# One scoring choice per question
# ---------------------------------------------------------------------------


def test_dropped_and_bonus_keeps_drop():
    warnings = []
    config = normalize_config(
        {"sets": {"A": {"answers": {"Q1": "A", "Q2": "B"}}},
         "overrides": {"Q1": {"drop": True, "bonus": "all", "weight": 2}, "Q2": {"bonus": "attempted"}}},
        _meta("Q1", "Q2"),
        warnings,
    )
    assert config["overrides"]["Q1"] == {"marks": None, "bonus": None, "drop": True, "weight": 2.0}
    assert config["overrides"]["Q2"]["bonus"] == "attempted" and config["overrides"]["Q2"]["drop"] is False
    assert warnings == []


def test_any_answer_key_is_removed_from_dropped_and_bonus_questions_in_every_set():
    raw = {
        "sets": {
            "A": {"answers": {"Q1": "*", "Q2": "*", "Q3": "*", "Q4": "C"}},
            "B": {"answers": {"Q1": "*", "Q2": "B", "Q4": "BONUS"}},
            # Shuffled set: column Q3 holds master question Q1 here.
            "C": {"answers": {"Q3": "*", "Q1": "D", "Q4": "A"}, "map": {"Q3": "Q1", "Q1": "Q3"}},
        },
        "overrides": {"Q1": {"drop": True}, "Q2": {"bonus": "all"}},
    }
    warnings = []
    config = normalize_config(raw, _meta("Q1", "Q2", "Q3", "Q4"), warnings)
    assert config["sets"]["A"]["answers"] == {"Q3": "*", "Q4": "C"}  # Q3 has no bonus/drop: its "*" stays
    assert config["sets"]["B"]["answers"] == {"Q2": "B", "Q4": "*"}  # a real key on a bonus question stays
    assert config["sets"]["C"]["answers"] == {"Q1": "D", "Q4": "A"}  # mapped column of the dropped question
    assert warnings == []
    # Normalising again changes nothing.
    assert normalize_config(json.loads(json.dumps(config)), _meta("Q1", "Q2", "Q3", "Q4")) == config


def test_any_answer_key_that_is_a_sets_only_answer_is_kept_with_a_warning():
    warnings = []
    config = normalize_config(
        {"sets": {"A": {"answers": {"Q1": "A", "Q2": "B"}}, "B": {"answers": {"Q2": "*"}}},
         "overrides": {"Q2": {"drop": True}}},
        _meta("Q1", "Q2"),
        warnings,
    )
    assert config["sets"]["B"]["answers"] == {"Q2": "*"}
    assert any("Set B: Q2 is dropped" in message and "not used" in message for message in warnings)


def test_conflicting_scoring_choices_score_as_worked_out_by_hand():
    """Drop wins over bonus and "*", bonus wins over "*" (marks +4 / -1 / 0 for a blank).

    Q1 dropped + bonus for everyone + "*": 0 for everyone, left out of the maximum.
    Q2 bonus if attempted + "*": +4 for any answer, 0 for a blank.
    Q3 dropped + "*": 0 for everyone, left out of the maximum.
    Q4 key C: +4 right, -1 wrong, 0 blank.
    Q5 bonus for everyone + "*": +4 for everyone, a blank too.
    Maximum: Q2 + Q4 + Q5 = 12.
    """
    meta = _meta("Q1", "Q2", "Q3", "Q4", "Q5")
    raw = {
        "sets": {"A": {"answers": {"Q1": "*", "Q2": "*", "Q3": "*", "Q4": "C", "Q5": "*"}}},
        "sections": [{"name": "S", "questions": ["Q1", "Q2", "Q3", "Q4", "Q5"], "marks": {"correct": 4, "wrong": -1}}],
        "overrides": {"Q1": {"drop": True, "bonus": "all"}, "Q2": {"bonus": "attempted"}, "Q3": {"drop": True}, "Q5": {"bonus": "all"}},
    }
    sheets = [
        _sheet({"Q1": "A", "Q2": "", "Q3": "B", "Q4": "C", "Q5": ""}, 0),
        _sheet({"Q1": "", "Q2": "B", "Q3": "", "Q4": "D", "Q5": "A"}, 1),
        _sheet({"Q1": "C", "Q2": "A", "Q3": "D", "Q4": "", "Q5": "B"}, 2),
        _sheet({"Q1": "", "Q2": "", "Q3": "", "Q4": "", "Q5": ""}, 3),
    ]
    marks = [  # Q1, Q2, Q3, Q4, Q5 per sheet
        [0, 0, 0, 4, 4],
        [0, 4, 0, -1, 4],
        [0, 4, 0, 0, 4],
        [0, 0, 0, 0, 4],
    ]
    normalized = normalize_config(raw, meta)
    # The "*" keys of the dropped and bonus questions are removed (set A keeps a real answer).
    assert normalized["sets"]["A"]["answers"] == {"Q4": "C"}
    for config in (raw, normalized):
        result = evaluate(sheets, config, meta)
        students = sorted(result["students"], key=lambda student: student["index"])
        assert [[student["questions"][q]["m"] for q in ("Q1", "Q2", "Q3", "Q4", "Q5")] for student in students] == marks
        assert [student["total"] for student in students] == [8.0, 7.0, 8.0, 4.0]
        assert [student["max"] for student in students] == [12.0] * 4
        assert [student["questions"]["Q1"]["v"] for student in students] == ["dropped"] * 4
        assert [student["questions"]["Q3"]["v"] for student in students] == ["dropped"] * 4
    item = evaluate(sheets, normalized, meta)["items"][0]
    assert item["dropped"] is True and item["bonus"] is None
    # A dropped question without a key is reported as dropped, not also as "No answer key".
    assert "dropped" in item["flags"] and "unkeyed" not in item["flags"]


# ---------------------------------------------------------------------------
# A synthetic graded-exam run (no images)
# ---------------------------------------------------------------------------


def _make_run(folder: Path, count: int = 24) -> dict:
    from src.generic.fields import compile_template, output_columns
    from src.generic.library import TemplateLibrary

    library = TemplateLibrary(ROOT / "templates" / "library", folder.parent / "_no_user_templates")
    document = compile_template(library.load(TEMPLATE_ID))
    columns = output_columns(document["crator"])
    template_dir = folder / ".crator" / "template"
    template_dir.mkdir(parents=True)
    for item in library.folder(TEMPLATE_ID).iterdir():
        if item.is_file():
            shutil.copy(item, template_dir / item.name)
    (template_dir / "template.json").write_text(json.dumps(document), encoding="utf-8")
    rng = random.Random(3)
    key = [rng.choice("ABCD") for _ in range(100)]
    with (folder / ".crator" / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index in range(count):
            values = {column: "" for column in columns}
            values.update({"Name": f"Student {index + 1}", "Roll": f"{1000 + index}", "Set": "A"})
            for q in range(100):
                values[f"Q{q + 1}"] = key[q] if rng.random() < 0.3 + index / (count * 1.5) else rng.choice("ABCD")
            handle.write(json.dumps({"i": index + 1, "file": f"S{index + 1:03d}.jpg", "rel": f"S{index + 1:03d}.jpg",
                                     "path": str(folder / "scans" / f"S{index + 1:03d}.jpg"), "status": "ok",
                                     "issues": [], "values": values}) + "\n")
    now = datetime.now(timezone.utc).isoformat()
    summary = {"format": 1, "app": "CRATOR", "created": now, "finished": now, "inputDir": str(folder / "scans"),
               "outputDir": str(folder), "templateName": "Standard exam", "templateId": TEMPLATE_ID, "columns": columns,
               "pageDimensions": document["pageDimensions"], "counts": {"total": count, "ok": count, "review": 0, "error": 0}}
    (folder / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    return {"sets": {"A": {"answers": {f"Q{q + 1}": key[q] for q in range(100)}, "map": {}}}, "setColumn": "Set"}


@pytest.fixture()
def graded_run(tmp_path):
    folder = tmp_path / "Unit test 4"
    folder.mkdir()
    config = _make_run(folder)
    return folder, config


def test_saved_config_with_conflicting_settings_still_loads(graded_run):
    folder, config = graded_run
    config["sets"]["A"]["answers"]["Q5"] = "*"
    config["overrides"] = {"Q5": {"drop": True, "bonus": "all"}, "Q6": {"bonus": "attempted"}}
    config_path(folder).write_text(json.dumps(config), encoding="utf-8")
    loaded = load_config(folder, warnings=[])
    assert "Q5" not in loaded["sets"]["A"]["answers"]
    assert loaded["overrides"]["Q5"]["drop"] is True and loaded["overrides"]["Q5"]["bonus"] is None
    assert loaded["overrides"]["Q6"]["bonus"] == "attempted"


# ---------------------------------------------------------------------------
# The folder for the result files
# ---------------------------------------------------------------------------


def test_run_evaluation_writes_files_to_the_chosen_folder(graded_run, tmp_path):
    folder, config = graded_run
    chosen = tmp_path / "Grading files"  # created: its parent exists
    outcome = run_evaluation(folder, config=config, formats=["xlsx", "csv"], report=True, files_dir=chosen)
    paths = outcome["paths"]
    for which, suffix in (("xlsx", "_Results.xlsx"), ("csv", "_Results.csv"), ("pdf", "_Analysis.pdf")):
        assert Path(paths[which]) == chosen.resolve() / f"Unit test 4{suffix}"
        assert Path(paths[which]).is_file()
        assert not (folder / f"Unit test 4{suffix}").exists()
    assert Path(paths["result"]).resolve() == (folder / ".crator" / RESULT_FILE).resolve()
    assert (folder / ".crator" / RESULT_FILE).is_file()
    assert not (chosen / ".crator").exists()


def test_files_dir_rules(graded_run, tmp_path):
    folder, _config = graded_run
    assert resolve_files_dir(folder, None) is None
    assert resolve_files_dir(folder, "  ") is None
    assert resolve_files_dir(folder, str(folder)) is None  # the results folder itself is the default
    for bad, message in (
        (folder / ".crator", ".crator folder"),
        (folder / ".crator" / "out", ".crator folder"),
        (tmp_path / "other" / ".CRATOR", ".crator folder"),
        ("relative\\folder", "full folder path"),
        (tmp_path / "missing" / "deeper", "does not exist"),
    ):
        with pytest.raises(OutputFolderError, match=message):
            resolve_files_dir(folder, str(bad))
    a_file = tmp_path / "notes.txt"
    a_file.write_text("x", encoding="utf-8")
    with pytest.raises(OutputFolderError, match="is a file"):
        resolve_files_dir(folder, str(a_file))
    assert not (folder / ".crator" / "out").exists() and not (tmp_path / "missing").exists()


# ---------------------------------------------------------------------------
# API: /api/eval/run with outputDir and /api/eval/open
# ---------------------------------------------------------------------------


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture()
def opened(monkeypatch):
    """Record what would be opened with the default application (nothing is opened)."""
    calls = []
    monkeypatch.setattr(os, "startfile", lambda path, *args: calls.append(Path(path)), raising=False)
    return calls


def _wait_job(client, job: dict, timeout: float = 180.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        current = client.get(f"/api/jobs/{job['id']}").json()
        if current["state"] not in ("queued", "running"):
            return current
        time.sleep(0.2)
    raise AssertionError(f"job did not finish: {job}")


def test_api_grades_into_the_chosen_folder_and_opens_only_recorded_files(client, graded_run, tmp_path, opened, monkeypatch):
    folder, config = graded_run
    monkeypatch.delenv("CRATOR_EVAL_INPROCESS", raising=False)  # the first gradings run in a child process
    assert client.post("/api/runs/open", json={"dir": str(folder)}, headers=ORIGIN).status_code == 200
    chosen = tmp_path / "Exports"

    # Refused before anything starts: inside .crator, a file, a relative path.
    for bad in (str(folder / ".crator" / "files"), "results", 12):
        refused = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "outputDir": bad}, headers=ORIGIN)
        assert refused.status_code == 400, refused.text
    assert not (folder / ".crator" / "files").exists()
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "xlsx"}, headers=ORIGIN).status_code == 404

    # Grading in the child process writes the files to the chosen folder (the
    # agent's own run_evaluation is broken here, so success proves the worker did it).
    import src.scoring.pipeline as pipeline

    def not_in_this_process(*args, **kwargs):
        raise AssertionError("grading ran in the agent process")

    monkeypatch.setattr(pipeline, "run_evaluation", not_in_this_process)
    job = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "formats": ["xlsx"], "report": True,
                                             "outputDir": str(chosen)}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    monkeypatch.setattr(pipeline, "run_evaluation", run_evaluation)
    assert done["state"] == "done", done
    paths = done["result"]["paths"]
    assert Path(paths["xlsx"]).parent == chosen.resolve() and Path(paths["xlsx"]).is_file()
    assert Path(paths["pdf"]).parent == chosen.resolve() and Path(paths["pdf"]).is_file()
    assert done["result"]["outputDir"] == str(chosen.resolve())
    assert (folder / ".crator" / RESULT_FILE).is_file() and not (folder / "Unit test 4_Results.xlsx").exists()

    # The choice is remembered for the next visit.
    context = client.get("/api/eval/context", params={"dir": str(folder)}).json()
    assert context["last"]["outputDir"] == str(chosen.resolve())
    assert client.get("/api/eval/result", params={"dir": str(folder)}).json()["last"]["outputDir"] == str(chosen.resolve())

    # Open: only the recorded files and their folder; a path in the request is ignored.
    response = client.post("/api/eval/open", json={"dir": str(folder), "which": "xlsx", "path": str(folder / ".crator" / "run.json")}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert response.json()["path"] == paths["xlsx"]
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "pdf"}, headers=ORIGIN).status_code == 200
    folder_open = client.post("/api/eval/open", json={"dir": str(folder), "which": "folder"}, headers=ORIGIN)
    assert folder_open.status_code == 200 and Path(folder_open.json()["path"]) == chosen.resolve()
    assert opened == [Path(paths["xlsx"]), Path(paths["pdf"]), chosen.resolve()]

    # Not written by this grading, unknown, or tampered with: refused, nothing opened.
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "csv"}, headers=ORIGIN).status_code == 404
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "studentPdf"}, headers=ORIGIN).status_code == 404
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "result"}, headers=ORIGIN).status_code == 400
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "../run.json"}, headers=ORIGIN).status_code == 400
    record_path = folder / ".crator" / "evaluation_summary.json"
    record = json.loads(record_path.read_text(encoding="utf-8"))
    record["paths"]["xlsx"] = str(folder / ".crator" / "run.json")
    record_path.write_text(json.dumps(record), encoding="utf-8")
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "xlsx"}, headers=ORIGIN).status_code == 400
    Path(paths["pdf"]).unlink()
    assert client.post("/api/eval/open", json={"dir": str(folder), "which": "pdf"}, headers=ORIGIN).status_code == 404
    assert len(opened) == 3

    # An unknown results folder is refused.
    stranger = client.post("/api/eval/open", json={"dir": str(tmp_path), "which": "folder"}, headers=ORIGIN)
    assert stranger.status_code == 403

    # Grading in the agent process (no child process) uses the chosen folder too.
    monkeypatch.setenv("CRATOR_EVAL_INPROCESS", "1")
    inline = tmp_path / "Inline"
    job = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "formats": ["csv"], "report": False,
                                             "outputDir": str(inline)}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    assert Path(done["result"]["paths"]["csv"]).parent == inline.resolve() and done["result"]["outputDir"] == str(inline.resolve())

    # Grading again without a folder writes into the results folder and forgets the choice.
    job = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "formats": ["csv"], "report": False}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    assert Path(done["result"]["paths"]["csv"]).parent == folder.resolve()
    assert done["result"]["outputDir"] is None
    folder_open = client.post("/api/eval/open", json={"dir": str(folder), "which": "folder"}, headers=ORIGIN)
    assert Path(folder_open.json()["path"]) == folder.resolve()


def test_api_writes_no_workbook_when_no_file_is_ticked(client, graded_run, monkeypatch):
    # FINDINGS F22: an empty "formats" list is a choice; only a request without it means Excel.
    folder, config = graded_run
    monkeypatch.setenv("CRATOR_EVAL_INPROCESS", "1")
    assert client.post("/api/runs/open", json={"dir": str(folder)}, headers=ORIGIN).status_code == 200
    workbook, table = folder / "Unit test 4_Results.xlsx", folder / "Unit test 4_Results.csv"
    job = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "formats": [], "report": False}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    assert "xlsx" not in done["result"]["paths"] and "csv" not in done["result"]["paths"]
    assert not workbook.exists() and not table.exists()
    assert (folder / ".crator" / RESULT_FILE).is_file()  # the dashboard still has its record

    job = client.post("/api/eval/run", json={"dir": str(folder), "config": config, "report": False}, headers=ORIGIN).json()
    done = _wait_job(client, job)
    assert done["state"] == "done", done
    assert Path(done["result"]["paths"]["xlsx"]) == workbook.resolve() and workbook.is_file() and not table.exists()


def test_key_template_is_filled_from_the_key_on_screen(client, graded_run):
    folder, config = graded_run
    assert client.post("/api/runs/open", json={"dir": str(folder)}, headers=ORIGIN).status_code == 200
    on_screen = json.loads(json.dumps(config))
    on_screen["sets"]["A"]["answers"]["Q1"] = "D" if config["sets"]["A"]["answers"]["Q1"] != "D" else "C"
    on_screen["sets"]["B"] = {"answers": {"Q2": "C"}, "map": {}}
    response = client.post("/api/eval/key-template", json={"dir": str(folder), "sets": ["A", "B"], "config": on_screen}, headers=ORIGIN)
    assert response.status_code == 200 and response.content[:2] == b"PK"
    imported = client.post("/api/eval/key-import", data={"dir": str(folder)},
                           files={"file": ("key.xlsx", response.content, "application/octet-stream")}, headers=ORIGIN)
    assert imported.status_code == 200, imported.text
    sets = imported.json()["sets"]
    assert sets["A"]["answers"]["Q1"] == on_screen["sets"]["A"]["answers"]["Q1"]
    assert sets["B"]["answers"]["Q2"] == "C"
    assert not config_path(folder).exists()  # nothing was saved
    bad = client.post("/api/eval/key-template", json={"dir": str(folder), "config": {"version": 99}}, headers=ORIGIN)
    assert bad.status_code == 400 and "newer CRATOR" in bad.json()["detail"]
    # The saved-key download still works.
    assert client.get("/api/eval/key-template", params={"dir": str(folder)}).content[:2] == b"PK"


def test_tie_breaks_read_as_words_in_the_settings_summary():
    from src.scoring.config import scheme_summary

    config = normalize_config({"sections": [{"name": "Maths", "questions": ["Q1"]}],
                               "ranking": {"tieBreak": ["section:Maths", "fewerWrong", "id"]}}, _meta("Q1", "Q2"))
    lines = dict(scheme_summary(config))
    assert lines["Tie-breaks"] == "higher Maths marks > fewer wrong answers > file name (stable order)"
