"""The in-house marking policy: Second mark "Decide" (src/engine/decide.py) and the Error column.

The policy is the team's decision workbook (OMR_Junior_Senior_Decision_Workbook_Final.xlsx,
"Decision Review", Final Decision) plus the owner's answers of 27 October 2026 (a full fill
beside a dot or a thin slash keeps only the fill), 1 November 2026 (three or more marks at
least half as dark as the darkest all count), 4 November 2026 (a cross that is the question's
only mark is its answer), 7 November 2026 (no review: a mark nearly as dark as the answer
counts when its pencil lines are sharp, no flags) and 22 December 2026 (a crossed-out fill does
not count beside another real mark; the dark mark wins, which replaces the rule of 1 November; a
tick belongs to the bubble that holds its corner). tests/decide_cases.py draws every case on the
built-in olympiad-50 sheet.
"""

import collections
import csv
import json
from pathlib import Path

import cv2
import pytest

from src.engine import marks
from src.engine.decide import CROSSED, EVERY_OPTION, LIGHTER, NONE, SPOILT, Mark, _choose
from src.generic import export
from src.generic.assemble import assemble_values
from src.generic.calibrate import apply_calibration
from src.generic.fields import DEFAULT_SECOND_MARK, answer_columns, compile_template, normalize_crator, second_mark
from tests import decide_cases as cases

ROOT = Path(__file__).resolve().parents[1]
ORDER = list(cases.EXPECTED) + list(cases.EXTRA) + list(cases.DECEMBER) + list(cases.CHECKED)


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
    4 and 7 Nov 2026: a cross that is the only mark is the answer (D05, D10); beside a fill it cancels (D19).
    22 Dec 2026, with the owner's new rules (D25, X10, X11, S, L and T cases), every case 18 times: 2,240 of 2,250
    right; the same pages under 2.6.3 1,989, every new kind of answer wrong nearly every time. The weakest case:
    a small thin tick beside a dark fill (D18, 13 of 18; 2.6.3 14).
    23 Dec 2026, with the H and K cases and T06, every case 18 times: 2,218 of 2,250 right; the same pages under the rules
    of 22 December 2,132, under 2.6.3 1,909. D18 and D28 13 of 18, D17, H03 and H05 15. A squiggle above a fill (H09) and a
    ring round the printed number (H10), 18 of 18, were taken for small crosses at first (5 and 8 of 18)."""
    template, clean = bench
    _use(template, "decide")
    score = collections.defaultdict(lambda: [0, 0])
    for page, placed in cases.build_pages(template, clean, ORDER * 3, seed=seed, harsh=harsh, shift=shift, cases_per_block=7):
        stats = {}
        answers, _ = marks.read_marks(template, page, stats)
        for label, case, expected in placed:
            score[case][1] += 1
            score[case][0] += answers.get(label, "") == expected
            assert stats[label][6] is True and stats[label][4] is False, (case, label)  # decided: no flag of any kind
    assert score["fill"][0] == score["fill"][1] and score["blank"][0] == score["blank"][1]
    assert sum(good for good, _ in score.values()) >= 0.97 * sum(count for _, count in score.values())
    for case in ORDER:
        good, count = score[case]
        assert good >= (1 if case == "D10" else 2) * count / 3, (case, good, count)


def _fill(strength, peak=None):
    return Mark("fill", "", strength, strength, peak or strength * 1.1)


def _drawn(strength):
    return Mark("stroke", "drawn", strength, strength, strength * 1.6, strength * 0.4)


def _letters(row, struck=(), passing=()):
    return "".join(letter for letter, keep in zip("ABCDE", _choose(row, struck, passing)) if keep)


def test_the_dark_mark_wins():
    """Owner, 22 December 2026: under LIGHTER (0.67) as filled as the darkest mark does not count, however many lighter
    ones there are (the owner's pictures: 69% counts, 65% does not); alike marks all count. From 1 to 22 December the
    third row read ABCD."""
    assert LIGHTER == 0.67
    assert _letters([_fill(200), _fill(138), NONE, NONE]) == "AB"
    assert _letters([_fill(200), _fill(130), NONE, NONE]) == "A"
    assert _letters([_fill(200), _fill(110), _fill(120), _fill(130)]) == "A"  # all more than half as dark
    assert _letters([_fill(200), _fill(130), _fill(130), _fill(196)]) == "ABCD"  # every option, two of them alike
    assert _letters([_fill(200), _fill(EVERY_OPTION * 200 - 2), _fill(130), _fill(196)]) == "AD"
    assert _letters([_drawn(60), _drawn(55), _drawn(50), _drawn(58)]) == "ABCD"  # squiggles
    # How filled, not how dark: a small black blot beside a full light fill, and a full light fill beside a dark one.
    assert _letters([_fill(100, 115), _fill(60, 220), NONE, NONE]) == "A"
    assert _letters([_fill(100, 115), _fill(120, 220), NONE, NONE]) == "AB"


def test_a_crossed_out_fill_does_not_count_beside_another_mark():
    """Owner, 22 December 2026 (the workbook: a cross over a fill still counts)."""
    fill, tick = _fill(200), Mark("stroke", "tick", 40, 120, 150, 40)
    speck, spot = Mark("stroke", "dot", 4, 60, 90, 4), Mark("stroke", "dot", 28, 180, 200, 11)
    assert _letters([fill, fill, NONE, NONE], [CROSSED, 0, 0, 0]) == "B"
    assert _letters([fill, tick, NONE, NONE], [CROSSED, 0, 0, 0]) == "B"
    assert _letters([fill, _fill(110), NONE, NONE], [CROSSED, 0, 0, 0]) == "B"  # the new answer may be lighter
    assert _letters([fill, spot, NONE, NONE], [CROSSED, 0, 0, 0]) == "B"
    assert _letters([fill, speck, NONE, NONE], [CROSSED, 0, 0, 0]) == "A"  # where the pen rested
    assert _letters([fill, NONE, NONE, NONE], [CROSSED, 0, 0, 0]) == "A"  # the only mark
    assert _letters([fill, fill, NONE, NONE], [CROSSED, CROSSED, 0, 0]) == "AB"
    assert _letters([fill, fill, NONE, NONE], [CROSSED, SPOILT, 0, 0]) == "B"  # the less plainly crossed one
    assert _letters([fill, _fill(110), NONE, NONE], [SPOILT, 0, 0, 0]) == "A"  # not plainly crossed: darkness decides
    # Lines leave light squiggles too: such a fill is neither left out nor the new answer beside a crossed one.
    assert _letters([_fill(80), _fill(78), NONE, NONE], [CROSSED, 0, 0, 0]) == "AB"
    assert _letters([fill, _fill(62), NONE, NONE], [CROSSED, CROSSED, 0, 0]) == "A"
    assert _letters([fill, fill, NONE, NONE], [0, 0, 0, 0]) == "AB"


def test_a_rest_or_a_line_running_past_is_no_answer_beside_a_crossed_fill():
    """23 December 2026, every changed answer of 22 batches looked at: the crossed fill was left out for what an eraser left
    of another (EBDL0040177 Q13) or for a long line on its way elsewhere (IBDL0010667 Q45), a wrong letter for a right one."""
    fill, line = _fill(200, 220), Mark("stroke", "drawn", 49, 120, 174, 57)
    assert _letters([fill, _fill(70, 104), NONE, NONE], [CROSSED, 0, 0, 0]) == "A"
    assert _letters([fill, _fill(75, 115), NONE, NONE], [CROSSED, 0, 0, 0]) == "B"
    assert _letters([fill, NONE, line, NONE], [CROSSED, 0, 0, 0], passing={2}) == "A"
    assert _letters([fill, NONE, line, NONE], [CROSSED, 0, 0, 0]) == "C"


def test_small_marks_beside_a_fill():
    """23 December 2026: a small ring, loop or blob counts beside a fill from 0.75 of its shading as before, or from 0.67 when
    it shades the whole bubble as much too. A bold tick is no fill (EBDL0071125 Q2), a dot beside a light mark no answer."""
    fill = _fill(200, 220)._replace(cover=180)
    ring = Mark("stroke", "drawn", 140, 150, 215, 40, cover=70)
    assert _letters([fill, ring, NONE, NONE]) == "A"
    assert _letters([fill, ring._replace(cover=130), NONE, NONE]) == "AB"
    assert _letters([fill, ring._replace(strength=152), NONE, NONE]) == "AB"
    tick = Mark("stroke", "tick", 65, 100, 123, 30, cover=30)
    assert _letters([NONE, tick._replace(strength=88, peak=168), NONE, tick]) == "BD"
    light, dot = Mark("stroke", "drawn", 30, 50, 65, 12), Mark("stroke", "dot", 4, 50, 58, 1)
    assert _letters([NONE, light, NONE, dot]) == "B"
    assert _letters([NONE, light._replace(shape="line"), NONE, dot]) == "BD"


@pytest.mark.parametrize("untidy,expected", [(False, "B"), (True, "AB")])
def test_short_ends_are_a_cross_unless_the_student_fills_that_way(bench, untidy, expected):
    """23 December 2026: a pen X over a fill in the same pen shows only its ends (EBDL0042119 Q12), and so does the careless
    fill of a student whose other answers show them too (EBDL0040764 Q4). A lost second answer is worse than a kept cross."""
    import random

    template, clean = bench
    _use(template, "decide")
    rings = cases.block_geometry(template, clean)
    for seed in range(3):
        rng, img, rows = random.Random(seed), clean.copy(), []
        for block in (b for b in template.blocks if b.name in rings):
            g = rings[block.name]
            for row in range(10):
                two = row in (3, 7)
                for option in ((0, 1) if two else (rng.randrange(4),)):
                    cases.full_fill(img, g.centre(row, option), g, rng, value=15, scale=1.0)
                    if untidy or two and option == 0:
                        cases.strike(img, g.centre(row, option), g, rng, 15, 2, reach=(1.18, 1.22), width=2)
                rows += [block.rows[row][0].label] if two else []
        answers, _ = marks.read_marks(template, cases.scan(img, rng), {})
        read = [answers[label] for label in rows]
        assert read.count(expected) >= 0.9 * len(read), read


def test_a_ring_round_the_printed_number_is_no_cross(bench):
    """23 December 2026 (EBDL0060142, paper type): a ring round the letter or number printed beside a filled bubble meets the
    print in four strokes, like a small X. The print outside the bubbles' windows is unknown, so nothing is looked for there."""
    import random

    template, clean = bench
    _use(template, "decide")
    rings = cases.block_geometry(template, clean)
    read = []
    for seed in range(4):
        rng, img, rows = random.Random(seed), clean.copy(), []
        for block in [b for b in template.blocks if b.name in rings][1:]:  # the numbers from 11, two digits wide
            g = rings[block.name]
            for row in range(10):
                two = row in (2, 5, 8)
                for option in ((0, 1) if two else (rng.randrange(4),)):
                    cases.full_fill(img, g.centre(row, option), g, rng, value=15, scale=rng.uniform(0.85, 1.0))
                if two:
                    (x, y), r = g.centre(row, 0), g.r_out
                    axes = int(rng.uniform(0.6, 0.95) * r * 8), int(rng.uniform(0.8, 1.0) * r * 8)
                    cv2.ellipse(img, (int((x - rng.uniform(2.0, 2.15) * r) * 8), int((y + 1) * 8)), axes, rng.uniform(-15, 15),
                                0, 360, 15, rng.choice((2, 3)), cv2.LINE_AA, shift=3)
                    rows.append(block.rows[row][0].label)
        answers, _ = marks.read_marks(template, cases.scan(img, rng), {})
        read += [answers[label] for label in rows]
    assert read.count("AB") >= 0.95 * len(read), read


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
