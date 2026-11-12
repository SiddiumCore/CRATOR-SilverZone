"""Printed details a student wrote on (SilverZone; owner, 11 November 2026).

* ``src/generic/printed_check.py``: a sheet counts as written on when the zone holds pen or pencil, or dark writing
  where nothing is printed (beside, above or below a printed value, or taller, thinner or struck through); print, the
  sheet's red labels, its printed boxes, the template's own print and areas left out never count.
* A printed label is left out of a reading ("Parent: TRIDEV MALKANI" -> "TRIDEV MALKANI").
* The template: a printed-details zone has a box for each value and is always read offline, never with AI (owner,
  11 November 2026 evening: "we could have just flagged the things which needs correction and showed it to the team").
* The result files: a Correction column, 1 for a sheet written on and 0 otherwise, like Error; the note changes neither
  the sheet's status nor Handwriting To Check (that column is for the handwriting), and verifying or editing keeps it.
* Through the agent: the AI pass of the unsure sheets (a stand-in AI) never asks for printed details.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic import printed_check
from src.generic.assemble import issue, sheet_status
from src.generic.fields import normalize_crator
from src.generic.handwriting_plan import ai_unsure_zones, asked_columns, batch_columns, plan_zones, printed_columns, unsure_columns
from src.generic.printed_check import clean_printed, marks, without_label

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1000, 1400]
NAME_BOX = [10, 40, 420, 46]
CLASS_BOX = [10, 110, 70, 56]

# ------------------------------------------------------------------ the check on synthetic sheets


def _sheet(name: str = "NEVA KALOTE") -> np.ndarray:
    """A printed-details zone: a bold printed name and a class in a printed box, on white."""
    crop = np.full((180, 700, 3), 250, np.uint8)
    cv2.putText(crop, name, (16, 74), cv2.FONT_HERSHEY_DUPLEX, 0.85, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.rectangle(crop, (12, 112), (78, 164), (30, 30, 30), 2)
    cv2.putText(crop, "007", (18, 152), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    return crop


def _marks(crop, reference=None, ignore=()):
    return marks(crop, [NAME_BOX, CLASS_BOX], list(ignore), reference)


def test_print_alone_is_not_writing():
    result = _marks(_sheet())
    assert result == {"pen": 0, "dark": 0, "marked": False}


def test_the_sheets_red_labels_do_not_count():
    crop = _sheet()
    cv2.putText(crop, "PARTICIPANT'S NAME", (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 60, 230), 1, cv2.LINE_AA)
    cv2.putText(crop, "CLASS  SECTION", (300, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 80, 235), 1, cv2.LINE_AA)
    assert not _marks(crop)["marked"]


def test_red_pen_on_blank_paper_is_writing_the_red_labels_are_not():
    """A teacher's red pen ("In Grade 2", "Absent" beside a name) is writing; the sheet's red labels are print, also
    where the template's picture shows part of one in another colour (owner, 12 November 2026: "what if the teacher
    did some correction in red ink?"). Without the template's picture, red is not looked at."""
    reference = _sheet()
    cv2.putText(reference, "CLASS  SECTION", (300, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 80, 235), 1, cv2.LINE_AA)
    assert not _marks(reference.copy(), reference)["marked"]
    crop = reference.copy()
    cv2.putText(crop, "Absent", (470, 75), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.0, (40, 40, 210), 2, cv2.LINE_AA)
    assert _marks(crop, reference)["marked"]
    assert not _marks(crop)["marked"]
    greyer = reference.copy()
    greyer[95:115, 300:360][(greyer[95:115, 300:360] < 245).any(axis=2)] = (120, 120, 120)
    assert not _marks(reference.copy(), greyer)["marked"]


def test_black_pen_close_after_the_print_is_writing():
    """Writing beside a printed name began 38 px after it on one of the owner's sheets; print's own words are at most
    17 px apart on 99 % of them (12 November 2026: the gap was 45 px). Words of plain letters, so that no other rule
    (taller, thinner, struck through) can take them."""
    from src.generic.printed_check import not_print

    def line(*gaps):
        ink, x = np.zeros((46, 420), dtype=bool), 10
        for gap in (0,) + gaps:
            x += gap
            for letter in range(4):
                ink[12:32, x + 9 * letter:x + 9 * letter + 6] = True
            x += 33
        return ink

    assert not not_print(line(17), 20.0).any()  # print: two words 17 px apart
    assert not_print(line(38), 20.0).any()  # a word 38 px after the print
    assert not not_print(line(38), 20.0, gap=45).any()  # the limit before missed it


def test_pencil_is_writing():
    crop = _sheet()
    cv2.putText(crop, "Vemi", (330, 70), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.9, (150, 150, 150), 1, cv2.LINE_AA)
    result = _marks(crop)
    assert result["marked"] and result["pen"] >= printed_check.PEN_TOTAL


def test_blue_pen_is_writing():
    crop = _sheet()
    cv2.line(crop, (14, 62), (200, 60), (170, 60, 30), 2)  # a blue stroke across the printed name
    assert _marks(crop)["pen"] >= printed_check.PEN_TOTAL


def test_black_pen_written_next_to_the_name_is_writing():
    crop = _sheet("TAANVIKA")
    # Taller and thinner than the print, a few pixels after it: no gap, so only its height tells.
    cv2.putText(crop, "TANVIKA", (190, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.35, (35, 35, 35), 1, cv2.LINE_AA)
    result = _marks(crop)
    assert result["marked"] and result["dark"] >= printed_check.DARK_TOTAL and result["pen"] == 0


def test_black_pen_after_a_gap_is_writing():
    crop = _sheet("TAVISH")
    cv2.putText(crop, "DUMAL", (300, 74), cv2.FONT_HERSHEY_DUPLEX, 0.85, (20, 20, 20), 2, cv2.LINE_AA)
    assert _marks(crop)["marked"]


def test_black_pen_where_nothing_is_printed_is_writing():
    crop = _sheet()
    cv2.putText(crop, "B 4", (480, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (25, 25, 25), 2, cv2.LINE_AA)
    assert _marks(crop)["marked"]


def test_the_templates_own_print_and_areas_left_out_do_not_count():
    crop = _sheet()
    cv2.putText(crop, "BB", (600, 130), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)  # printed on every sheet
    cv2.rectangle(crop, (500, 150), (690, 176), (10, 10, 10), -1)  # a barcode: another zone
    assert _marks(crop)["marked"]
    reference = np.full_like(crop, 250)
    cv2.putText(reference, "BB", (600, 130), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    assert not _marks(crop, reference, ignore=[[495, 145, 200, 35]])["marked"]


def test_a_value_printed_on_two_lines_is_print():
    # Print strokes as scanned (the owner's parent lines fill 0.32-0.41 of their words; OpenCV's thinnest font less),
    # letters apart as printed (smaller, OpenCV's bold letters touch, which no print on the owner's sheets does).
    crop = np.full((120, 560, 3), 250, np.uint8)
    cv2.putText(crop, "Parent: MR. HEMAL TARVEN", (10, 40), cv2.FONT_HERSHEY_DUPLEX, 0.85, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.putText(crop, "DIGHAVKAR", (10, 70), cv2.FONT_HERSHEY_DUPLEX, 0.85, (20, 20, 20), 2, cv2.LINE_AA)
    assert not marks(crop, [[0, 15, 540, 70]], [], None)["marked"]


def test_specks_are_not_writing():
    crop = _sheet()
    for x, y in ((300, 20), (520, 60), (640, 120)):
        cv2.circle(crop, (x, y), 1, (40, 40, 40), -1)
    assert not _marks(crop)["marked"]


def test_a_printed_word_struck_through_is_writing():
    """Owner's sheets 0738, 0908, 0912 (EBDL004): the word crossed out in black pen, the right one written above
    the print, small or outside the zone; the stroke through the print tells."""
    crop = _sheet("MIRALI KHANDOLAR")
    assert not _marks(crop)["marked"]
    cv2.line(crop, (12, 64), (118, 62), (30, 30, 30), 2)
    result = _marks(crop)
    assert result["marked"] and result["pen"] == 0 and result["dark"] >= printed_check.DARK_TOTAL


def test_pen_in_another_zone_or_an_area_left_out_does_not_count():
    """A circle round the printed paper type, colour at a barcode's bars, a school's name whose thin print scans
    grey like pencil: other zones and areas left out are not looked at (owner's sheets, 11 November 2026)."""
    crop = _sheet()
    cv2.ellipse(crop, (610, 130), (40, 22), 0, 0, 360, (170, 60, 30), 2)  # blue pen round "BB"
    cv2.putText(crop, "NEW DELHI DELHI INDIA", (300, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (130, 130, 130), 1, cv2.LINE_AA)
    assert _marks(crop)["marked"]
    assert not _marks(crop, ignore=[[560, 100, 110, 60], [290, 5, 260, 26]])["marked"]


def test_a_value_box_inside_an_area_left_out_is_not_looked_at_either():
    """The owner's printed paper type is a value with its own box inside the area left out round it: a speck at the
    box's left made the print "after a gap" (a sheet marked though nobody wrote on it; 12 November 2026). Areas left
    out are not looked at by either rule, also inside a value's box; the same box elsewhere still is."""
    crop = _sheet()
    paper = [520, 110, 150, 50]
    cv2.putText(crop, "BB", (600, 150), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.rectangle(crop, (524, 128), (527, 131), (20, 20, 20), -1)  # a speck, 70 px before the print
    reference = _sheet()
    cv2.putText(reference, "BB", (600, 150), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    boxes = [NAME_BOX, CLASS_BOX, paper]
    assert marks(crop, boxes, [], reference)["marked"]  # the speck makes the print "after a gap"
    assert not marks(crop, boxes, [[500, 100, 190, 70]], reference)["marked"]


def test_page_crop_is_one_pixel_per_template_unit():
    scan = np.full((400, 300, 3), 255, np.uint8)
    cv2.rectangle(scan, (40, 60), (60, 80), (0, 0, 0), -1)
    scale = np.array([[2.0, 0, 0], [0, 2.0, 0], [0, 0, 1]])  # the scan has twice the template's resolution
    crop = printed_check.page_crop(scan, scale, [10, 20, 40, 30])
    assert crop.shape[:2] == (30, 40)
    assert crop[20, 15].max() < 50 and crop[2, 2].min() > 200


# ------------------------------------------------------------------ a printed label left out


@pytest.mark.parametrize("read, expected", [
    ("Parent: TRIDEV MALKANI", "TRIDEV MALKANI"),
    ("Paent: TEJAL NAIKRE", "TEJAL NAIKRE"),
    ("PaIt. OVITA KHAMBO", "OVITA KHAMBO"),
    ("arent: HIRAK GOPA TALU", "HIRAK GOPA TALU"),
    ("Parent TRIDEV MALKANI", "TRIDEV MALKANI"),
    ("TRIDEV MALKANI", "TRIDEV MALKANI"),
    ("MR. LOKIT KR VAMA", "MR. LOKIT KR VAMA"),  # "MR." is not the label
    ("", ""),
])
def test_the_printed_label_is_left_out(read, expected):
    assert without_label(read, "Parent:") == expected


def test_a_printed_value_loses_stray_punctuation_at_its_start_only():
    assert clean_printed(": TRIDEV MALKANI") == "TRIDEV MALKANI"
    assert clean_printed("TARUNESH.K") == "TARUNESH.K"
    assert clean_printed("Parent: ELAVAN. R", "Parent:") == "ELAVAN. R"



# ------------------------------------------------------------------ the template


def _zone(**patch):
    zone = {
        "id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "local", "printed": True,
        "rect": [0, 180, 1000, 180],
        "outputs": [
            {"name": "Participant_Name_Printed", "rect": [10, 218, 600, 60]},
            {"name": "Section_Printed", "rect": [140, 294, 100, 58]},
            {"name": "Parent_name_Printed", "rect": [620, 187, 370, 69], "label": "Parent:"},
        ],
        "ignore": [[800, 262, 190, 38]],
    }
    zone.update(patch)
    return zone


CONTACT = {"id": "z_contact", "kind": "handwriting", "name": "Contact", "engine": "gemini", "rect": [0, 1100, 1000, 120],
           "outputs": [{"name": "Mobile", "rect": [10, 1110, 400, 50]}, {"name": "Email", "rect": [420, 1110, 500, 50]}]}
OFFLINE = {"id": "z_school", "kind": "handwriting", "name": "School", "engine": "local", "rect": [0, 100, 1000, 70]}


@pytest.mark.parametrize("engine", ["local", "gemini"])
def test_a_printed_zone_is_read_offline_and_keeps_its_labels_and_areas_left_out(engine):
    """Set to AI too (a template saved before AI was taken out of printed details): it is an offline zone."""
    zone = normalize_crator({"zones": [_zone(engine=engine)]}, PAGE)["zones"][0]
    assert zone["printed"] is True and zone["engine"] == "local" and zone["ignore"] == [[800.0, 262.0, 190.0, 38.0]]
    assert [output.get("label") for output in zone["outputs"]] == [None, None, "Parent:"]
    assert all(output.get("rect") for output in zone["outputs"])


def test_printed_needs_a_box_for_each_value():
    zone = normalize_crator({"zones": [_zone(engine="gemini", outputs=[{"name": "Name"}, {"name": "Class"}])]}, PAGE)["zones"][0]
    assert "printed" not in zone and "ignore" not in zone and zone["engine"] == "gemini"


def test_an_area_left_out_outside_the_zone_is_dropped():
    """The drawer has no tool for these areas yet: a zone moved or made smaller drops the ones it no longer holds
    instead of refusing to save."""
    zone = normalize_crator({"zones": [_zone(ignore=[[900, 100, 300, 30], [800, 262, 190, 38]])]}, PAGE)["zones"][0]
    assert zone["ignore"] == [[800.0, 262.0, 190.0, 38.0]]
    assert "ignore" not in normalize_crator({"zones": [_zone(ignore=[[900, 100, 300, 30]])]}, PAGE)["zones"][0]


@pytest.mark.parametrize("engine", ["template", "local", "ai-unsure", "ai-batch"])
def test_printed_details_are_read_offline_and_never_asked_of_ai(engine):
    meta = normalize_crator({"zones": [_zone(engine="gemini"), CONTACT, OFFLINE]}, PAGE)
    ai, offline, _skipped = plan_zones(meta, engine)
    assert "Printed details" not in [zone["name"] for zone in ai]
    if engine in ("template", "local"):
        printed = [zone for zone in offline if zone["name"] == "Printed details"][0]
        assert printed["engine"] == "local" and all(output.get("rect") for output in printed["outputs"])
    assert printed_columns(meta) == ["Participant_Name_Printed", "Section_Printed", "Parent_name_Printed"]
    zones = ai_unsure_zones(meta)
    assert [zone["name"] for zone in zones] == ["Contact", "School"]
    written = {"status": "ok", "issues": [issue("", "pr_marked")]}
    assert unsure_columns(written, zones) == set() and asked_columns(written, zones) == set()
    assert batch_columns(written, zones) == {"Email", "Mobile"}  # the contact box, as on every sheet; never the print
    # A flag left on a printed value by an older reading is never asked either.
    older = {"status": "review", "issues": [{"col": column, "code": "pr_marked"} for column in printed_columns(meta)]}
    assert unsure_columns(older, zones) == set() and batch_columns(older, zones) == {"Email", "Mobile"}


def test_ai_reads_nothing_of_printed_details():
    import src.generic.handwriting as handwriting

    assert not [name for name in ("PRINTED_MODEL", "_PRINTED_RULES", "printed_extractor", "AS_PRINTED") if hasattr(handwriting, name)]
    meta = normalize_crator({"zones": [_zone(engine="gemini"), CONTACT]}, PAGE)
    text = handwriting.ZoneRequest(ai_unsure_zones(meta)).request([np.full((40, 200), 250, np.uint8)])["contents"][0]["parts"][0]["text"]
    assert "Printed" not in text and "PRINTED" not in text


def test_a_test_in_the_drawer_reads_printed_details_as_a_run_does(tmp_path, monkeypatch):
    """The drawer's Test reads printed values as a run does: the label left out and none of the offline reader's
    doubts about print (owner, 12 November 2026: a printed code "possibly crossed out" in the Test, not in the run).
    Another offline value keeps its flag."""
    from src.generic import handwriting_local, review
    from src.generic.fields import local_text_targets

    meta = normalize_crator({"zones": [_zone(), OFFLINE]}, PAGE)
    answers = {
        "Participant_Name_Printed": {"text": "NEVA KALOTE", "low": True, "crossed": True},
        "Section_Printed": {"text": "-B", "low": True, "crossed": False},
        "Parent_name_Printed": {"text": "Parent: TRIDEV MALKANI", "low": False, "crossed": True},
        "School": {"text": "ORVALE SCHOOL", "low": True, "crossed": True},
    }
    _ai, offline, _skipped = plan_zones(meta, "local")
    order = [name for zone in offline for name, _rect, _kind in local_text_targets(zone)]

    class Reader:
        def read(self, crops, charsets, scales):
            assert len(crops) == len(order)
            return [dict(answers[name]) for name in order]

    monkeypatch.setattr(handwriting_local, "available", lambda: True)
    monkeypatch.setattr(review, "_TEST_READER", Reader())
    scan = tmp_path / "S0.jpg"
    cv2.imwrite(str(scan), np.full((PAGE[1], PAGE[0]), 250, np.uint8))
    record = {"path": str(scan), "M": [1, 0, 0, 0, 1, 0, 0, 0, 1], "status": "ok", "issues": [], "values": {}}
    info = review.read_test_handwriting([record], meta, PAGE, "local")
    assert info["offline"] == ["Printed details", "School"]
    assert record["values"] == {"Participant_Name_Printed": "NEVA KALOTE", "Section_Printed": "B",
                                "Parent_name_Printed": "TRIDEV MALKANI", "School": "ORVALE SCHOOL"}
    assert [(item["col"], item["code"]) for item in record["issues"]] == [("School", "hw_crossed")]
    assert record["status"] == "review"


def test_a_test_in_the_drawer_shows_a_sheet_written_on_as_a_run_does(tmp_path, monkeypatch):
    """The drawer's Test makes the run's check: a sample sheet a student wrote on in the printed details gets the run's
    note, the sheet still OK (owner, 12 November 2026: the Test said nothing about a name written beside the print);
    a sheet not written on, none. Without the template's picture there is no check (its print would count)."""
    from src.generic import review

    meta = normalize_crator({"zones": [_zone()]}, PAGE)

    def offline(records, zones, quiet, *args):
        for record in records:
            review._set_values(record, {"Participant_Name_Printed": "NEVA KALOTE"}, [], quiet)

    monkeypatch.setattr(review, "_read_offline_handwriting", offline)
    folder = tmp_path / "template"
    folder.mkdir()
    page = np.full((PAGE[1], PAGE[0], 3), 250, np.uint8)
    cv2.imwrite(str(folder / "reference.jpg"), page)
    written = page.copy()
    cv2.line(written, (300, 325), (420, 330), (200, 80, 30), 3)  # blue pen below the name, outside every box
    scans = []
    for name, picture in (("S0.png", page), ("S1.png", written)):
        cv2.imwrite(str(tmp_path / name), picture)
        scans.append(str(tmp_path / name))

    def test(template_dir):
        records = [{"path": scan, "M": [1, 0, 0, 0, 1, 0, 0, 0, 1], "status": "ok", "issues": [], "values": {}} for scan in scans]
        review.read_test_handwriting(records, meta, PAGE, "local", template_dir=template_dir)
        return [([(item["col"], item["code"]) for item in record["issues"]], record["status"]) for record in records]

    assert test(folder) == [([], "ok"), ([("", "pr_marked")], "ok")]
    assert test(None) == [([], "ok"), ([], "ok")]
    assert test(tmp_path / "no picture") == [([], "ok"), ([], "ok")]


def test_the_sheet_picture_knows_the_printed_details_zone():
    """The zones drawn on a sheet (Results and the drawer's Test) say which is printed details, so a sheet written on
    shows that zone as a problem (owner, 12 November 2026: it stayed green): the note is the sheet's, not a value's."""
    from src.generic.review import overlay_model

    zones = {zone["name"]: zone for zone in overlay_model(normalize_crator({"zones": [_zone(), OFFLINE, CONTACT]}, PAGE))["zones"]}
    assert zones["Printed details"]["printed"] is True
    assert "printed" not in zones["School"] and "printed" not in zones["Contact"]


# ------------------------------------------------------------------ the result files


def test_a_sheet_written_on_is_a_note_not_a_problem():
    assert sheet_status([issue("", "pr_marked")]) == "ok"
    assert sheet_status([issue("", "pr_marked"), issue("Email", "icr_low")]) == "review"


def _summary(**patch):
    summary = {"columns": ["Name", "Section", "Q1", "Email"], "handwritingColumns": ["Name", "Section", "Email"],
               "printedColumns": ["Name", "Section"], "answerColumns": ["Q1"]}
    summary.update(patch)
    return summary


def _sheets():
    return [
        {"file": "a.jpg", "path": "a.jpg", "folder": "x", "status": "review", "values": {"Name": "PIHUL MALKANI", "Section": "B", "Q1": "A", "Email": "e"},
         "issues": [issue("", "pr_marked"), issue("Email", "icr_low")]},
        {"file": "b.jpg", "path": "b.jpg", "folder": "x", "status": "ok", "values": {"Name": "TIYA", "Section": "C", "Q1": "B", "Email": ""},
         "issues": [issue("", "pr_marked")]},
        {"file": "c.jpg", "path": "c.jpg", "folder": "x", "status": "ok", "values": {"Name": "SAM", "Section": "A", "Q1": "C", "Email": ""}, "issues": []},
    ]


def test_the_correction_column_is_1_for_a_sheet_written_on_and_0_otherwise():
    from src.generic.export import table_rows

    header, rows = table_rows(_summary(resultTitles={"columns": {"Name": "Student"}}), _sheets())
    assert header[-2:] == ["Handwriting To Check", "Correction"]
    assert [row[-1] for row in rows] == ["1", "1", "0"]
    assert [row[-2] for row in rows] == ["Email", "", ""]  # Handwriting To Check: the handwriting only
    assert [row[header.index("Status")] for row in rows] == ["Needs review", "OK", "OK"]
    notes = [row[header.index("Review Notes")] for row in rows]
    assert notes[0].startswith("Email:") and notes[1:] == ["", ""] and not any("Printed" in note for note in notes)
    assert "Correction" not in table_rows(_summary(printedColumns=[]), _sheets())[0]


def test_correction_is_a_number_in_excel_its_1_orange(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from src.generic.export import table_rows, write_xlsx

    summary, sheets = _summary(), _sheets()
    header, rows = table_rows(summary, sheets)
    path = write_xlsx(tmp_path / "out.xlsx", header, rows, summary, sheets)
    book = openpyxl.load_workbook(path)
    sheet = book["Results"] if "Results" in book.sheetnames else book.worksheets[0]
    cell = lambda row, title: sheet.cell(row=row, column=header.index(title) + 1)  # noqa: E731
    fill = lambda row, title: (cell(row, title).fill.fgColor.rgb or "")[-6:].upper()  # noqa: E731
    assert [cell(row, "Correction").value for row in (2, 3, 4)] == [1, 1, 0]
    assert fill(2, "Correction") == "FED7AA" and fill(3, "Correction") == "FED7AA" and fill(4, "Correction") != "FED7AA"
    assert fill(2, "Name") not in ("FED7AA", "FEF3C7") and fill(3, "Name") not in ("FED7AA", "FEF3C7")  # the print is not coloured
    assert fill(2, "Email") == "FEF3C7"  # yellow: unclear handwriting


def test_correction_is_blank_in_excel_on_a_sheet_not_checked(tmp_path):
    """Blank, not 0 (owner, 12 November 2026): an empty cell, the others still numbers."""
    openpyxl = pytest.importorskip("openpyxl")
    from src.generic.export import correction, table_rows, write_xlsx

    summary, sheets = _summary(), _sheets()
    sheets[1]["printedUnchecked"] = sheets[2]["printedUnchecked"] = True
    assert [correction(sheet) for sheet in sheets] == ["1", "", ""]  # also with the note: not checked is not checked
    header, rows = table_rows(summary, sheets)
    assert [row[header.index("Correction")] for row in rows] == ["1", "", ""]
    book = openpyxl.load_workbook(write_xlsx(tmp_path / "out.xlsx", header, rows, summary, sheets))
    sheet = book["Results"] if "Results" in book.sheetnames else book.worksheets[0]
    assert [sheet.cell(row=row, column=header.index("Correction") + 1).value for row in (2, 3, 4)] == [1, None, None]


def test_correction_is_blank_on_a_sheet_the_check_did_not_look_at(client, tmp_path):
    """Handwriting Off (nothing read), a sheet that could not be aligned (no printed values in its row) or one the check
    failed on: Correction blank, not 0, which would say nothing was written (owner, 12 November 2026). The Results
    screen gets it too (printedUnchecked, for "In the result files")."""
    from src.generic.export import table_rows
    from src.generic.printed_check import CHECK_FAILED
    from src.generic.runstore import load_run, printed_checked

    printed = ["Participant_Name_Printed", "Section_Printed"]
    assert printed_checked({"values": {"Participant_Name_Printed": "", "Section_Printed": ""}, "error": ""}, printed)
    assert not printed_checked(None, printed)
    out = _seed(tmp_path)
    path = out / ".crator" / "handwriting.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[1] = {**rows[1], "values": {}, "error": "Alignment markers not found"}
    rows[2] = {**rows[2], "error": f"Something else; {CHECK_FAILED}"}
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    summary, sheets = load_run(out)
    header, table = table_rows(summary, sheets)
    assert [row[header.index("Correction")] for row in table] == ["1", "", ""]
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    listed = {row["i"]: row["printedUnchecked"] for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert listed == {0: False, 1: True, 2: True}
    assert client.get("/api/runs/sheet", params={"dir": run, "i": 1}).json()["printedUnchecked"] is True
    path.unlink()  # Handwriting Off: nothing was read
    summary, sheets = load_run(out)
    header, table = table_rows(summary, sheets)
    assert [row[header.index("Correction")] for row in table] == ["", "", ""]


def test_the_correction_column_can_be_moved_like_the_others():
    from src.generic import result_layout

    columns = ["Name", "Section"]
    assert result_layout.default_layout(columns, {"check", "correction"})[-2:] == [{"fixed": "check"}, {"fixed": "correction"}]
    moved = ["Name", {"fixed": "correction"}, "Section", {"fixed": "file"}]
    resolved = result_layout.resolve(moved, columns, {"correction"})
    assert resolved[:2] == ["Name", {"fixed": "correction"}] and {"fixed": "check"} not in resolved
    assert {"fixed": "correction"} not in result_layout.resolve(moved, columns, {"check"})
    assert result_layout.fixed_keys(True) == ["file", "error", "status", "notes", "folder", "path", "check"]


# ------------------------------------------------------------------ through the agent (a stand-in AI)


FAKE_AI_WORKER = r"""
import json, os, pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template = map(pathlib.Path, sys.argv[1:4])
calls_path = output_dir / "ai-calls.json"
calls = []

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        self.page_dimensions = document["pageDimensions"]
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

def extract(self, crops):
    calls.append({"fields": list(self.key_to_name.values()), "text": self.request(crops)["contents"][0]["parts"][0]["text"]})
    calls_path.write_text(json.dumps(calls), encoding="utf-8")
    answers = json.loads(os.environ.get("FAKE_AI_ANSWERS", "{}"))
    return ({name: answers.get(name, "") for name in self.key_to_name.values()}, [])

handwriting._Aligner = Aligner
handwriting.GeminiZoneExtractor.extract = extract
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-unsure")
"""


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture()
def fake_ai_worker(monkeypatch):
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-unsure":
            return real_popen(command, *args, **kwargs)
        return real_popen([sys.executable, "-c", FAKE_AI_WORKER, command[command.index("-i") + 1],
                           command[command.index("--outputDir") + 1], command[command.index("--template") + 1]], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


def _seed(root: Path) -> Path:
    """A batch read offline: sheet 0 written on in the printed details, its e-mail unclear; sheets 1 and 2 clean."""
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir()
    meta = normalize_crator({"zones": [_zone(), CONTACT]}, PAGE)
    columns = ["Participant_Name_Printed", "Section_Printed", "Parent_name_Printed", "Mobile", "Email"]
    summary = {"format": 1, "app": "CRATOR", "templateName": "Printed", "templateId": "printed", "inputDir": str(inputs),
               "outputDir": str(out), "columns": columns, "pageDimensions": PAGE, "counts": {"total": 3},
               "handwriting": {"choice": "local", "engine": "local", "offline": ["Printed details", "Contact"], "ai": [], "skipped": [], "aiReadOffline": ["Contact"]}}
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, handwriting = [], []
    for index in range(3):
        path = inputs / f"S{index}.jpg"
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok",
                       "issues": [], "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        handwriting.append({"path": str(path), "rel": path.name, "error": "", "uncertain": ["Email"] if index == 0 else [], "crossed": [],
                            "values": {"Participant_Name_Printed": f"PRINTED {index}", "Section_Printed": "A", "Parent_name_Printed": "PARENT",
                                       "Mobile": "9999999999", "Email": "x@y.in"},
                            **({"marked": ["Participant_Name_Printed", "Section_Printed", "Parent_name_Printed"]} if index == 0 else {})})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in handwriting), encoding="utf-8")
    return out


def _finish(client, job_id):
    deadline = time.time() + 60
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("the AI pass did not finish")


def test_a_sheet_written_on_has_1_in_correction_and_its_printed_details_never_go_to_ai(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps({"Participant_Name_Printed": "SOMETHING ELSE", "Mobile": "9999999999", "Email": "x@y.in"}))
    out = _seed(tmp_path)
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    before = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert sorted(item["code"] for item in before[0]["issues"]) == ["icr_low", "pr_marked"] and before[1]["issues"] == []
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    calls = json.loads((out / ".crator" / "ai-calls.json").read_text(encoding="utf-8"))
    # Sheet 0 went for its unclear e-mail: the contact box only, nothing of the printed details.
    assert len(calls) == 1 and set(calls[0]["fields"]) == {"Mobile", "Email"} and "Printed" not in calls[0]["text"]
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"]["Participant_Name_Printed"] == "PRINTED 0"  # the offline reading of the print stays
    assert [item["code"] for item in rows[0]["issues"]] == ["pr_marked"] and rows[0]["status"] == "ok"
    assert rows[1]["issues"] == [] and rows[1]["status"] == "ok"
    lines = next(out.glob("*.csv")).read_text(encoding="utf-8-sig").splitlines()
    assert lines[0].endswith('"Handwriting To Check","Correction"')
    assert lines[1].endswith('"","1"') and lines[2].endswith('"","0"') and lines[3].endswith('"","0"')
    assert '"OK"' in lines[1] and "Printed details" not in lines[1]

    def after_edit(body):
        assert client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, **body}, headers=ORIGIN).status_code == 200
        from src.generic.export import table_rows
        from src.generic.runstore import load_run

        summary, sheets = load_run(out)
        header, table = table_rows(summary, sheets)
        sheet = next(item for item in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"] if item["i"] == 0)
        return sheet, table[0][header.index("Correction")]

    # The team corrects the name and verifies the sheet: the 1 stays (the sheet had a correction to check).
    sheet, correction = after_edit({"values": {"Participant_Name_Printed": "PIHULI MALKANI"}})
    assert [item["code"] for item in sheet["issues"]] == ["pr_marked"] and correction == "1" and sheet["status"] == "ok"
    sheet, correction = after_edit({"verified": True})
    assert [item["code"] for item in sheet["issues"]] == ["pr_marked"] and correction == "1"
