"""The Intelligence switch (in-house; owner, 1 November 2026).

With Second mark "Decide" every sheet is read both the ordinary way (as "Flag if strong") and by the team's
marking rules, in one pass. Results shows the ordinary reading until Intelligence is turned on; the review,
the counts and grading follow the switch, a reviewer's correction stands in both, and the result files
hold both readings in the questions the rules answer, as "normal|intelligent" ("AB|B", also "B|B").
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.engine import marks
from src.generic import export, runstore
from src.generic.fields import intelligence_columns, normalize_crator
from tests import decide_cases as cases
from tests.test_results_round3 import ORIGIN, PAGE, _open, client  # noqa: F401  (fixture)

ORDER = list(cases.EXPECTED) + list(cases.EXTRA)
QUESTIONS = {"id": "q", "kind": "mcq", "name": "Q", "origin": [100, 200], "bubble": [20, 20], "rows": 3, "cols": 4,
             "labels": ["Q1", "Q2", "Q3"], "colGap": 40, "rowGap": 40}
ROLL = {"id": "roll", "kind": "id", "name": "roll", "origin": [500, 200], "bubble": [20, 20], "rows": 10, "cols": 2,
        "colGap": 30, "rowGap": 30}


def _use(template, mode):
    template.settings.second_mark = {"MODE": mode, "SINGLE_LABELS": [row[0].label for block in template.blocks for row in block.rows]}


def test_one_pass_gives_the_rules_answers_and_the_ordinary_reading():
    """The policy's answers exactly as Decide alone gives them, and the ordinary reading exactly as
    "Flag if strong" gives it, on the workbook's cases (two fills, light and erased fills, dots, ticks …)."""
    template = cases.load_template()
    clean = cases.clean_page(template)
    differ = 0
    for seed, harsh in ((4, False), (5, True)):
        for page, _placed in cases.build_pages(template, clean, ORDER, seed=seed, harsh=harsh, shift=0.0, cases_per_block=7):
            _use(template, "strong")
            strong_stats: dict = {}
            strong, _ = marks.read_marks(template, page, strong_stats)
            _use(template, "decide")
            plain_stats: dict = {}
            plain, _ = marks.read_marks(template, page, plain_stats)
            both_stats: dict = {}
            normal = {"answers": {}, "stats": {}}
            decided, _ = marks.read_marks(template, page, both_stats, normal=normal)
            assert decided == plain and both_stats == plain_stats
            assert normal["answers"] == strong and normal["stats"] == strong_stats
            differ += sum(1 for label in decided if decided[label] != normal["answers"][label])
    assert differ > 0  # the bench has questions the rules answer differently


def test_without_decide_there_is_one_reading():
    template = cases.load_template()
    page = cases.clean_page(template)
    _use(template, "strong")
    normal = {"answers": {}, "stats": {}}
    marks.read_marks(template, page, {}, normal=normal)
    assert normal == {"answers": {}, "stats": {}}


def test_the_columns_read_both_ways():
    meta = normalize_crator({"fields": [QUESTIONS, ROLL], "zones": []}, PAGE)
    assert intelligence_columns(meta) == ["Q1", "Q2", "Q3"]  # a roll number's positions keep the ordinary reading
    assert intelligence_columns(dict(meta, review={"secondMark": "strong"})) == []
    several = normalize_crator({"fields": [dict(QUESTIONS, multi=True), ROLL], "zones": []}, PAGE)
    assert intelligence_columns(several) == []
    grouped = normalize_crator({"fields": [QUESTIONS], "zones": [], "groups": [{"column": "Both", "labels": ["Q1", "Q2"]}]}, PAGE)
    assert intelligence_columns(grouped) == ["Both", "Q3"]
    assert intelligence_columns(None) == []


def _issue(column, code, msg):
    return {"col": column, "code": code, "msg": msg}


def _seed(root: Path, intelligence: bool = True) -> Path:
    """A run as the runner writes it: sheet 0 answers Q1 with two marks (AB, flagged) where the rules
    keep B; sheet 1 agrees in both readings; sheet 2 is an error sheet (no ai layer)."""
    out = root / "smart"
    folder = out / ".crator"
    (folder / "template").mkdir(parents=True)
    meta = normalize_crator({"fields": [QUESTIONS, ROLL], "zones": []}, PAGE)
    columns = ["Q1", "Q2", "Q3", "roll"]
    summary = {"format": 1, "app": "CRATOR", "templateName": "Smart", "templateId": "smart", "inputDir": str(root),
               "outputDir": str(out), "columns": columns, "pageDimensions": PAGE, "counts": {"total": 3, "ok": 1, "review": 1, "error": 1}}
    if intelligence:
        summary.update(intelligenceColumns=["Q1", "Q2", "Q3"], intelligenceOn=False)
    (folder / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (folder / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    rows = [
        {"i": 0, "file": "S0.jpg", "rel": "S0.jpg", "path": str(root / "S0.jpg"), "folder": "in", "status": "review",
         "issues": [_issue("Q1", "multi", "Multiple marks: AB")], "values": {"Q1": "AB", "Q2": "C", "Q3": "", "roll": "12"},
         "ai": {"values": {"Q1": "B", "Q2": "C", "Q3": ""}, "issues": [], "status": "ok", "light": []}},
        {"i": 1, "file": "S1.jpg", "rel": "S1.jpg", "path": str(root / "S1.jpg"), "folder": "in", "status": "ok",
         "issues": [], "values": {"Q1": "D", "Q2": "", "Q3": "A", "roll": "13"},
         "ai": {"values": {"Q1": "D", "Q2": "A", "Q3": "A"}, "issues": [], "status": "ok", "light": []}},
        {"i": 2, "file": "S2.jpg", "rel": "S2.jpg", "path": str(root / "S2.jpg"), "folder": "in", "status": "error",
         "issues": [_issue("", "no_markers", "Alignment markers not found")], "values": {"Q1": "", "Q2": "", "Q3": "", "roll": ""}},
    ]
    if not intelligence:
        for row in rows:
            row.pop("ai", None)
    (folder / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return out


def _by_index(sheets):
    return {sheet["i"]: sheet for sheet in sheets}


def test_the_review_shows_the_ordinary_reading_until_intelligence_is_on(tmp_path):
    out = _seed(tmp_path)
    _summary, sheets = runstore.load_run(out)
    first = _by_index(sheets)[0]
    assert first["values"]["Q1"] == "AB" and first["status"] == "review" and "ai" not in first
    assert runstore.set_intelligence(out, True) is True
    _summary, sheets = runstore.load_run(out)
    smart = _by_index(sheets)
    assert smart[0]["values"] == {"Q1": "B", "Q2": "C", "Q3": "", "roll": "12"} and smart[0]["status"] == "ok" and smart[0]["issues"] == []
    assert smart[1]["values"]["Q2"] == "A" and smart[2]["status"] == "error"
    # The other reading can still be asked for (the result files use both).
    assert _by_index(runstore.load_run(out, intelligent=False)[1])[0]["values"]["Q1"] == "AB"


def test_a_correction_stands_in_both_readings(tmp_path):
    out = _seed(tmp_path)
    runstore.save_edit(out, "S0.jpg", values={"Q1": "C"})
    for intelligent in (False, True):
        sheet = _by_index(runstore.load_run(out, intelligent=intelligent)[1])[0]
        assert sheet["values"]["Q1"] == "C" and sheet["status"] == "ok" and "Q1" in sheet["edited"]


def test_a_batch_read_once_has_no_switch(tmp_path):
    out = _seed(tmp_path, intelligence=False)
    with pytest.raises(ValueError, match="process it again"):
        runstore.set_intelligence(out, True)
    assert _by_index(runstore.load_run(out, intelligent=True)[1])[0]["values"]["Q1"] == "AB"


def _csv(out: Path):
    with (out / f"{out.name}.csv").open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def test_the_result_files_hold_both_readings(tmp_path):
    out = _seed(tmp_path)
    written = export.build_outputs(out, formats=["csv", "xlsx"])
    header, *rows = _csv(out)
    assert header[:6] == ["File", "Q1", "Q2", "Q3", "roll", "Error"]
    assert [row[1:5] for row in rows] == [["AB|B", "C|C", "", "12"], ["D|D", "|A", "A|A", "13"], ["", "", "", ""]]
    assert [row[header.index("Status")] for row in rows] == ["Needs review", "OK", "Error"]  # the ordinary reading
    assert written["counts"] == {"total": 3, "ok": 1, "review": 1, "error": 1}
    import openpyxl

    cells = openpyxl.load_workbook(written["xlsx"])["Results"]
    assert cells.cell(2, 2).value == "AB|B" and cells.cell(3, 3).value == "|A"
    # Turned on: the same files, the counts as the screen shows them.
    runstore.set_intelligence(out, True)
    written = export.build_outputs(out, formats=["csv"])
    assert [row[1] for row in _csv(out)[1:]] == ["AB|B", "D|D", ""]
    assert written["counts"] == {"total": 3, "ok": 2, "review": 0, "error": 1}


def test_a_selected_export_holds_both_readings(tmp_path):
    out = _seed(tmp_path)
    runstore.set_intelligence(out, True)
    summary, sheets = runstore.load_run(out)
    written = export.export_selected(out, summary, [_by_index(sheets)[0]], 3)
    with Path(written["csv"]).open(encoding="utf-8-sig", newline="") as handle:
        header, row = list(csv.reader(handle))
    assert row[1:4] == ["AB|B", "C|C", ""] and row[header.index("Status")] == "Needs review"


def test_the_switch_on_the_results_screen(client, tmp_path):  # noqa: F811
    out = _seed(tmp_path)
    run = _open(client, out)
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert summary["summary"]["intelligenceColumns"] == ["Q1", "Q2", "Q3"] and summary["summary"]["intelligenceOn"] is False
    assert summary["statusCounts"]["review"] == 1
    response = client.post("/api/runs/intelligence", json={"dir": run, "on": True}, headers=ORIGIN)
    assert response.status_code == 200 and response.json() == {"ok": True, "on": True}
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert summary["summary"]["intelligenceOn"] is True and summary["statusCounts"]["review"] == 0
    sheets = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert sheets[0]["values"]["Q1"] == "B" and sheets[1]["values"]["Q2"] == "A"
    detail = client.get("/api/runs/sheet", params={"dir": run, "i": 0}).json()
    assert detail["values"]["Q1"] == "B" and detail["marked"]["Q1"] == "B"
    client.post("/api/runs/intelligence", json={"dir": run, "on": False}, headers=ORIGIN)
    sheets = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert sheets[0]["values"]["Q1"] == "AB"


def test_the_switch_is_refused_for_a_batch_read_once(client, tmp_path):  # noqa: F811
    out = _seed(tmp_path, intelligence=False)
    run = _open(client, out)
    response = client.post("/api/runs/intelligence", json={"dir": run, "on": True}, headers=ORIGIN)
    assert response.status_code == 400 and "process it again" in response.json()["detail"]


def test_grading_follows_the_switch(tmp_path):
    """Grades use the reading the batch shows, and record which one (the Evaluate screen says so)."""
    from tests.test_eval_round3 import _make_run
    from src.scoring.pipeline import RESULT_FILE, run_evaluation

    folder = tmp_path / "Graded"
    folder.mkdir()
    config = _make_run(folder, count=6)
    key = config["sets"]["A"]["answers"]["Q1"]
    wrong = next(option for option in "ABCD" if option != key)
    record = folder / ".crator"
    rows = [json.loads(line) for line in (record / "sheets.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:  # the ordinary reading has two marks on Q1; the rules keep the right one
        row["values"]["Q1"] = "".join(sorted(key + wrong))
        row["ai"] = {"values": {"Q1": key}, "issues": [], "status": "ok", "light": []}
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
    summary.update(intelligenceColumns=["Q1"], intelligenceOn=False)
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")

    def graded():
        run_evaluation(folder, config=config, formats=[])
        data = json.loads((record / RESULT_FILE).read_text(encoding="utf-8"))
        return next(item for item in data["items"] if item["question"] == "Q1")["p"], data["meta"]["intelligence"]

    assert graded() == (0.0, False)
    runstore.set_intelligence(folder, True)
    assert graded() == (1.0, True)
