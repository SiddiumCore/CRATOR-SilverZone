"""End-to-end evaluation of a real CRATOR run record (copied to a temp folder)."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook

from src.generic.runstore import RunNotFound, load_run
from src.scoring.config import EvaluationConfigError
from src.scoring.pipeline import config_path, load_config, run_evaluation, save_config

REAL_RUN = Path(
    r"C:\Users\Siddh\AppData\Local\Temp\claude\d--AI-Models-OMR-CRATOR-GENERIC-MODE-OMR"
    r"\c5a55591-4a37-4fb2-b911-35d9d12f0e9a\scratchpad\ab_out_16"
)

pytestmark = pytest.mark.filterwarnings("ignore:.*extension is not supported:UserWarning")


@pytest.fixture()
def run_copy(tmp_path):
    if not (REAL_RUN / ".crator" / "run.json").is_file():
        pytest.skip("the sample run record is not available on this machine")
    target = tmp_path / "unit_test_run"
    shutil.copytree(REAL_RUN, target, ignore=shutil.ignore_patterns(".crator.prev"))
    return target


def _modal_key(output_dir):
    _summary, sheets = load_run(output_dir)
    columns = [f"F{index:03d}" for index in range(1, 51)]
    key = {}
    for column in columns:
        counts = Counter(sheet["values"].get(column, "") for sheet in sheets if sheet["values"].get(column))
        key[column] = counts.most_common(1)[0][0] if counts else "A"
    key["F007"] = "B|C"
    return key


def test_run_evaluation_end_to_end(run_copy):
    key = _modal_key(run_copy)
    config = {
        "name": "Olympiad round 1",
        "setColumn": "Test P1",
        "defaultSet": "A",
        "sets": {"A": {"answers": key}, "B": {"answers": key}, "C": {"answers": key}},
        "sections": [{"name": "Part 1", "questions": [f"F{index:03d}" for index in range(1, 26)],
                      "marks": {"correct": 2, "wrong": -0.5}},
                     {"name": "Part 2", "questions": [f"F{index:03d}" for index in range(26, 51)],
                      "marks": {"correct": 3, "wrong": -1}}],
        "overrides": {"F050": {"bonus": "all"}},
        "grading": {"bands": [{"min": 90, "grade": "A+"}, {"min": 60, "grade": "A"}, {"min": 0, "grade": "B"}]},
        "pass": {"percent": 40},
        "ranking": {"method": "dense", "tieBreak": ["section:Part 2"], "groupBy": "Stream IOS"},
    }
    saved = save_config(run_copy, config)
    assert config_path(run_copy).is_file()
    assert load_config(run_copy) == saved

    stages = []
    outcome = run_evaluation(run_copy, formats=("xlsx", "csv"), report=True, student_reports=True,
                             progress=stages.append)
    paths = outcome["paths"]
    stem = run_copy.name
    assert Path(paths["xlsx"]) == run_copy / f"{stem}_Results.xlsx"
    assert Path(paths["csv"]) == run_copy / f"{stem}_Results.csv"
    assert Path(paths["pdf"]) == run_copy / f"{stem}_Analysis.pdf"
    assert Path(paths["studentPdf"]) == run_copy / f"{stem}_Student_Reports.pdf"
    assert Path(paths["result"]) == run_copy / ".crator" / "evaluation_result.json"
    for name in ("xlsx", "csv", "pdf", "studentPdf", "result"):
        assert Path(paths[name]).is_file() and Path(paths[name]).stat().st_size > 0, name
    assert "Scoring answer sheets" in stages

    summary = outcome["summary"]
    assert summary["counts"]["sheets"] == 400
    assert summary["counts"]["evaluated"] == 400
    assert summary["maxMarks"] == 25 * 2 + 25 * 3
    assert summary["name"] == "Olympiad round 1"

    result = json.loads(Path(paths["result"]).read_text(encoding="utf-8"))
    assert len(result["students"]) == 400
    assert result["meta"]["templateName"] == "Silverzone Olympiad"
    assert {student["set"] for student in result["students"]} <= {"A", "B", "C"}
    assert all(student["questions"]["F050"]["v"] == "bonus" for student in result["students"])
    assert all(student["groupRank"] is not None for student in result["students"])
    assert len(result["items"]) == 50

    workbook = load_workbook(paths["xlsx"], read_only=True)
    assert workbook["Results"].max_row == 402
    workbook.close()
    assert len(Path(paths["csv"]).read_text(encoding="utf-8-sig").strip().splitlines()) == 401
    with pdfium.PdfDocument(paths["pdf"]) as document:
        assert len(document) >= 5
    with pdfium.PdfDocument(paths["studentPdf"]) as document:
        assert len(document) == 400


def test_run_evaluation_without_saved_config_uses_defaults(run_copy):
    outcome = run_evaluation(run_copy)
    assert set(outcome["paths"]) == {"xlsx", "result"}
    assert any("default settings" in message for message in outcome["warnings"])
    assert any("has no answers yet" in message for message in outcome["warnings"])
    # The template's set column is used; only set "A" exists in the default config.
    assert outcome["summary"]["counts"]["sheets"] == 400


def test_explicit_config_overrides_saved_one(run_copy):
    save_config(run_copy, {"name": "Saved"})
    outcome = run_evaluation(run_copy, config={"name": "Explicit", "sets": {"A": {"answers": {"F001": "C"}}}},
                             formats=())
    assert outcome["summary"]["name"] == "Explicit"
    assert set(outcome["paths"]) == {"result"}


def test_config_helpers_errors(run_copy, tmp_path):
    assert load_config(run_copy) is None
    with pytest.raises(RunNotFound):
        save_config(tmp_path / "not-a-run", {})
    with pytest.raises(EvaluationConfigError):
        save_config(run_copy, {"ranking": {"method": "olympic"}})
    config_path(run_copy).write_text("{broken", encoding="utf-8")
    with pytest.raises(EvaluationConfigError, match="damaged"):
        load_config(run_copy)
    warnings = []
    save_config(run_copy, {"sets": {"A": {"answers": {"F001": "E"}}}}, warnings=warnings)
    assert any("'E' is not a valid answer" in message for message in warnings)
