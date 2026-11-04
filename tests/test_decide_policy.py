"""The in-house marking policy: Second mark "Decide" (src/engine/decide.py) and the Error column.

The policy is the team's decision workbook (OMR_Junior_Senior_Decision_Workbook_Final.xlsx,
"Decision Review", Final Decision) plus the owner's answers of 27 October 2026 (a full fill
beside a dot or a thin slash keeps only the fill), 1 November 2026 (three or more marks at
least half as dark as the darkest all count) and 4 November 2026 (a cross counts; a lighter
mark nearly as dark as the answer is written with it). tests/decide_cases.py draws every case
on the built-in olympiad-50 sheet.
"""

import collections
import csv
import json
from pathlib import Path

import cv2
import pytest

from src.engine import marks
from src.generic import export
from src.generic.assemble import assemble_values
from src.generic.calibrate import apply_calibration
from src.generic.fields import DEFAULT_SECOND_MARK, answer_columns, compile_template, normalize_crator, second_mark
from tests import decide_cases as cases

ROOT = Path(__file__).resolve().parents[1]
ORDER = list(cases.EXPECTED) + list(cases.EXTRA)


@pytest.fixture(scope="module")
def bench():
    template = cases.load_template()
    return template, cases.clean_page(template)


def _use(template, mode):
    template.settings.second_mark = {"MODE": mode, "SINGLE_LABELS": [row[0].label for block in template.blocks for row in block.rows]}


def test_decide_is_the_default_for_every_template():
    assert DEFAULT_SECOND_MARK == "decide"
    assert second_mark(None) == second_mark({}) == second_mark({"review": {"secondMark": "bad"}}) == "decide"
    meta = normalize_crator({"name": "T", "fields": [], "zones": [], "review": {"secondMark": "decide"}}, [300, 300])
    assert "secondMark" not in meta["review"]
    kept = normalize_crator({"name": "T", "fields": [], "zones": [], "review": {"secondMark": "strong"}}, [300, 300])
    assert kept["review"]["secondMark"] == "strong"
    compiled = compile_template({"pageDimensions": [300, 300], "crator": {"name": "T", "fields": [], "zones": [], "review": {"secondMark": "strong"}}})
    assert "secondMark" not in apply_calibration(compiled, {"secondMark": "decide"})["crator"]["review"]
    with pytest.raises(ValueError, match="decide, ignore, strong or always"):
        apply_calibration(compiled, {"secondMark": "maybe"})
    assert cases.load_template().settings.second_mark["MODE"] == "decide"


@pytest.mark.parametrize("seed,harsh,shift", [(1, False, 0.0), (2, True, 0.0), (3, False, 2.5)])
def test_every_workbook_case_is_decided_as_the_team_decided(bench, seed, harsh, shift):
    """Measured 27 Oct 2026, after the owner's real batches, with five seeds per scan kind: 2,986 of 3,000
    rows right, ordinary fills and blanks all right. The weak cases: a bold tick drawn over a cross (D10)
    and two ticks joined by a line ending at a ring beside printed text (D28), each 42-43 of 45.
    1 Nov 2026, every case 60 times (seeds 1-5, plain, harsh and shifted scans): 2,783 of 2,820 right; the
    same pages under the earlier rule 2,666, every case the same except X10 (0 of 60) and X11 (0 of 60).
    4 Nov 2026: a cross counts (D05, D10, D19); a mark the rules leave out though nearly as dark as their answer is
    written with it and flagged (DOUBT_SHARE: some dense small loops beside a fill, X09, and dense erasures beside
    a light fill, D32), which counts as right: the rules' answer is there and the extra letter is flagged."""
    template, clean = bench
    _use(template, "decide")
    score = collections.defaultdict(lambda: [0, 0])
    for page, placed in cases.build_pages(template, clean, ORDER * 3, seed=seed, harsh=harsh, shift=shift, cases_per_block=7):
        stats = {}
        answers, _ = marks.read_marks(template, page, stats)
        for label, case, expected in placed:
            got = answers.get(label, "")
            lighter = (stats[label][8] or {}).get("lighter", "") if len(stats[label]) > 8 else ""
            score[case][1] += 1
            score[case][0] += got == expected or bool(lighter and "".join(sorted(expected + lighter)) == got)
            assert stats[label][6] is True, (case, label)  # decided: no flag but a lighter mark or a cross
    assert score["fill"][0] == score["fill"][1] and score["blank"][0] == score["blank"][1]
    assert sum(good for good, _ in score.values()) >= 0.97 * sum(count for _, count in score.values())
    for case in ORDER:
        good, count = score[case]
        assert good >= (1 if case == "D10" else 2) * count / 3, (case, good, count)


def test_ordinary_sheets_read_exactly_as_before(bench):
    """One fill or nothing per question: Decide leaves every row to the ordinary reader."""
    import random

    template, clean = bench
    rng = random.Random(8)
    rings = cases.block_geometry(template, clean)
    for _ in range(6):
        image = clean.copy()
        for block in template.blocks:
            if block.name in rings:
                for row in range(len(block.rows)):
                    if rng.random() < 0.9:
                        cases.full_fill(image, rings[block.name].centre(row, rng.randrange(4)), rings[block.name], rng)
        page = cases.scan(cv2.min(image, clean), rng)
        _use(template, "strong")
        before, _ = marks.read_marks(template, page, {})
        _use(template, "decide")
        details = {"decide": []}
        after, _ = marks.read_marks(template, page, {}, details)
        assert after == before
        assert details["decide"] == []  # no row needed the policy's own look


def _straight(template, name):
    image = cv2.imread(str(ROOT / "inputs" / name), cv2.IMREAD_GRAYSCALE)
    return template.straighten(image, ROOT / "inputs" / name).page


def test_real_crosses_and_real_scribbles_count():
    """inputs/Input_2.jpeg: questions 11-19 carry a cross over an empty bubble (a mark since 4 November 2026;
    the workbook cancelled it); 20 a small x inside the bubble; 21-30 scribbles, 31-40 hashes, 41-50 loops.
    inputs/Input_1.jpeg (stars, scribbles, double slashes) reads exactly as the ordinary reader."""
    template = cases.load_template()
    page = _straight(template, "Input_2.jpeg")
    answers, _ = marks.read_marks(template, page, {})
    read = "".join(answers[f"F{q:03d}"] or "-" for q in range(1, 51))
    assert read == "DDCCBBAADD" + "A" * 9 + "A" + "ABCDABCDAB" + "BBBBBCCCCC" + "C" * 10
    page = _straight(template, "Input_1.jpeg")
    decided, _ = marks.read_marks(template, page, {})
    _use(template, "strong")
    ordinary, _ = marks.read_marks(template, page, {})
    assert {k: v for k, v in decided.items() if k.startswith("F")} == {k: v for k, v in ordinary.items() if k.startswith("F")}


def _meta(**field):
    base = {"id": "q", "kind": "mcq", "origin": [20, 20], "bubble": [20, 20], "rows": 1, "cols": 4,
            "labels": ["Q1"], "colGap": 30, "rowGap": 30}
    base.update(field)
    return normalize_crator({"name": "T", "fields": [base], "zones": []}, [300, 300])


def test_a_decided_answer_raises_no_flag():
    meta = _meta()
    # Two marks, a near-threshold margin, a light look and a centre look: all ignored when decided.
    values, issues, _ = assemble_values(meta, {"Q1": "AB"}, {"Q1": (2, 1.0, True, True, False, True, True)})
    assert values["Q1"] == "AB" and issues == []
    # ...but an answer holding a lighter mark or a cross for a person to check is shown (4 November 2026).
    stats = {"Q1": (2, 1.0, True, True, True, True, True, False, {"lighter": "A", "crossed": ""})}
    values, issues, _ = assemble_values(meta, {"Q1": "AB"}, stats)
    assert values["Q1"] == "AB" and issues == [{"col": "Q1", "code": "multi", "msg": "Multiple marks: AB; A is lighter and may have been erased"}]
    values, issues, _ = assemble_values(meta, {"Q1": "AB"}, {"Q1": (2, 1.0, False, False, False, False)})
    assert [item["code"] for item in issues] == ["multi"]  # the other modes still flag
    required = _meta(required=True)
    _, issues, _ = assemble_values(required, {"Q1": ""}, {"Q1": (0, 50.0, False, False, False, False, True)})
    assert [item["code"] for item in issues] == ["blank"]


def test_an_id_position_with_two_marks_is_still_flagged():
    meta = normalize_crator({"name": "T", "zones": [], "fields": [
        {"id": "roll", "kind": "id", "origin": [20, 20], "bubble": [20, 20], "rows": 10, "cols": 2, "colGap": 30, "rowGap": 30},
    ]}, [300, 400])
    stats = {"roll_1": (1, 40.0, False, False, False, False, True), "roll_2": (2, 40.0, False, False, False, False, True)}
    values, issues, _ = assemble_values(meta, {"roll_1": "4", "roll_2": "37"}, stats)
    assert list(values.values()) == ["4*"]
    assert [item["code"] for item in issues] == ["multi"]


def test_decide_leaves_code_positions_to_the_ordinary_reader(tmp_path):
    """A roll number's or paper type's positions are a code (joined into one column): under Decide they keep
    the ordinary reading, where two marks are flagged for a person (the owner's EBSR002 paper type: a
    handwritten box above option A, read as a second mark by the policy's look)."""
    from src.generic.runner import build_tuning_config

    meta = normalize_crator({"name": "T", "zones": [], "fields": [
        {"id": "q", "kind": "mcq", "origin": [20, 20], "bubble": [20, 20], "rows": 2, "cols": 4, "labels": ["Q1", "Q2"],
         "colGap": 30, "rowGap": 30},
        {"id": "roll", "kind": "id", "origin": [200, 20], "bubble": [20, 20], "rows": 10, "cols": 2, "colGap": 30, "rowGap": 30},
    ]}, [400, 400])
    assert [field["id"] for field in meta["fields"] if field.get("join") is not None] == ["roll"]
    for mode, labels in (("decide", ["Q1", "Q2"]), ("strong", ["Q1", "Q2", "roll_1", "roll_2"])):
        document = {"crator": dict(meta, review={"secondMark": mode})}
        assert build_tuning_config(tmp_path, document).second_mark == {"MODE": mode, "SINGLE_LABELS": labels}


def _sheet(status, values, issues=()):
    return {"file": "a.jpg", "status": status, "values": values, "issues": list(issues), "folder": "", "path": "a.jpg"}


def test_error_column_blanks_the_answers_of_error_sheets(tmp_path):
    summary = {"columns": ["F001", "F002", "Paper Type"], "answerColumns": ["F001", "F002"]}
    sheets = [
        _sheet("ok", {"F001": "A", "F002": "AB", "Paper Type": "P1"}),
        _sheet("review", {"F001": "C", "F002": "", "Paper Type": "P2"}, [{"col": "Paper Type", "code": "unread", "msg": "Code not read"}]),
        _sheet("error", {"F001": "D", "F002": "B", "Paper Type": "P3"}, [{"col": "", "code": "frame_check", "msg": "Alignment unsure"}]),
    ]
    header, rows = export.table_rows(summary, sheets)
    assert header == ["File", "F001", "F002", "Paper Type", "Error", "Status", "Review Notes", "Folder", "File Path"]
    assert [row[1:5] for row in rows] == [["A", "AB", "P1", "0"], ["C", "", "P2", "0"], ["", "", "P3", "1"]]
    path = export.write_csv(tmp_path / "r.csv", header, rows)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        assert list(csv.reader(handle))[3][4] == "1"
    import openpyxl

    workbook = export.write_xlsx(tmp_path / "r.xlsx", header, rows, summary, sheets)
    cells = openpyxl.load_workbook(workbook)["Results"]
    assert [cells.cell(row, 5).value for row in (1, 2, 3, 4)] == ["Error", 0, 0, 1]
    assert cells.cell(4, 2).value in ("", None) and cells.cell(4, 4).value == "P3"


def test_without_template_columns_every_column_counts_as_an_answer():
    header, rows = export.table_rows({"columns": ["F001", "Name"]}, [_sheet("error", {"F001": "A", "Name": "X"})])
    assert rows[0][1:4] == ["", "", "1"]


def test_answer_columns_leave_out_codes_and_handwriting():
    document = json.loads((ROOT / "templates/library/olympiad-50/template.json").read_text(encoding="utf-8"))
    columns = answer_columns(compile_template(document)["crator"])
    assert columns[:50] == [f"F{q:03d}" for q in range(1, 51)]
    assert columns[50:] == ["Test P1", "Test P2", "Stream IOS", "Stream IIO", "Absent"]


def test_a_row_without_clean_references_keeps_the_ordinary_answer(bench):
    """The single Absent bubble has no clean neighbour to compare with: the ordinary reader answers, with its
    flags (4 November 2026: before, without; a filled bubble compared only with itself also passed as blank).
    A clear fill raises none."""
    import random

    template, clean = bench
    _use(template, "decide")
    absent = next(block for block in template.blocks if block.name == "absent")
    image = clean.copy()
    cases.full_fill(image, cases.Geo(absent, None).centre(0, 0), cases.Geo(absent, None), random.Random(3), value=40)
    stats = {}
    answers, _ = marks.read_marks(template, cases.scan(image, random.Random(4)), stats)
    assert answers["Absent"] == "1" and not (len(stats["Absent"]) > 6 and stats["Absent"][6])  # not "decided"
    document = json.loads((ROOT / "templates/library/olympiad-50/template.json").read_text(encoding="utf-8"))
    values, issues, _ = assemble_values(compile_template(document)["crator"], answers, stats)
    assert values["Absent"] == "1" and not [item for item in issues if item["col"] == "Absent"]


def test_no_real_mark_is_lost_on_drawn_templates_or_skewed_scans(tmp_path, monkeypatch):
    """Templates drawn on either repository scan (other page aspect and boxes) read both scans
    straight and skewed up to 6 degrees: every mark (scribbles, stars, hashes, loops, double
    slashes, fills, and since 4 November 2026 the crosses of Input_2 questions 11-19) counts and
    nothing extra is read."""
    from fastapi.testclient import TestClient

    from tests.test_drawer_api import INPUTS, ORIGIN, _document, _rotated

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    want = {0: "CBCBBDABCABABBCABACABACBACBCBDBCBCBCBBCBACACABACAC",
            1: "DDCCBBAADD" + "A" * 9 + "A" + "ABCDABCDAB" + "BBBBBCCCCC" + "C" * 10}
    with TestClient(create_app()) as client:
        drawn = []
        for source in (0, 1):
            draft = client.post("/api/drawer/document", files={"file": (INPUTS[source].name, INPUTS[source].read_bytes(), "image/jpeg")}, headers=ORIGIN).json()["draftId"]
            aligned = client.post(f"/api/drawer/{draft}/align", json={"page": 0, "mode": "markers"}, headers=ORIGIN).json()
            detected = client.post("/api/drawer/autodetect", json={"draftId": draft}, headers=ORIGIN).json()
            drawn.append(client.post("/api/drawer/save", json={"draftId": draft, "document": _document(aligned, detected, f"Drawn {source}")}, headers=ORIGIN).json()["template"]["id"])
        for source in (0, 1):
            image = cv2.imread(str(INPUTS[source]))
            paths = [str(INPUTS[source])]
            for angle in (3, -3, 6, -6):
                path = tmp_path / f"scan{source}_{angle}.jpg"
                cv2.imwrite(str(path), _rotated(image, angle))
                paths.append(str(path))
            for template_id in drawn:
                result = client.post("/api/templates/test", json={"templateId": template_id, "paths": paths, "imageWidth": 200}, headers=ORIGIN).json()
                for sheet in result["sheets"]:
                    read = "".join(sheet["values"][f"Q{q}"] or "-" for q in range(1, 51))
                    assert read == want[source], (source, sheet["file"], read)
