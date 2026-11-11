"""Printed details a student corrected by hand (SilverZone; owner, 11 November 2026).

* ``src/generic/printed_check.py``: a sheet is sent to AI when the zone holds pen or pencil, or dark writing where
  nothing is printed (beside, above or below a printed value, or taller or thinner than its print); print, the
  sheet's red labels, its printed boxes, the template's own print and areas left out never count.
* A printed label is left out of a reading ("Parent: TRIDEV MALKANI" -> "TRIDEV MALKANI").
* The template: a printed-details zone is set to AI with a box for each value; it is read offline, and asked of AI
  only on a sheet a student wrote on (never on every sheet, not even in a Google batch).
* AI's request names the printed zone and asks for ``corrected_fields``; a value AI says was corrected takes what
  the student wrote and is listed in the Correction column (orange in Excel); any other keeps the print.
* Through the agent: the AI pass of the unsure sheets with a stand-in AI (nothing is sent).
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
from src.generic.fields import normalize_crator, TemplateModelError
from src.generic.handwriting import (
    AS_PRINTED, PRINTED_MODEL, ZoneRequest, answer_values, build_request_plan, merge_ai_answer, printed_extractor, printed_request,
)
from src.generic.handwriting_plan import asked_columns, batch_columns, plan_zones, printed_columns, unsure_columns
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
        "id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "gemini", "printed": True,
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


def test_a_printed_zone_keeps_its_setting_labels_and_areas_left_out():
    zone = normalize_crator({"zones": [_zone()]}, PAGE)["zones"][0]
    assert zone["printed"] is True and zone["ignore"] == [[800.0, 262.0, 190.0, 38.0]]
    assert [output.get("label") for output in zone["outputs"]] == [None, None, "Parent:"]


@pytest.mark.parametrize("patch", [
    {"engine": "local"},  # read offline: no AI to say what was corrected
    {"outputs": [{"name": "Name"}, {"name": "Class"}]},  # no box for each value
])
def test_printed_needs_ai_and_a_box_for_each_value(patch):
    zone = normalize_crator({"zones": [_zone(**patch)]}, PAGE)["zones"][0]
    assert "printed" not in zone and "ignore" not in zone


def test_an_area_left_out_outside_the_zone_is_dropped():
    """The drawer has no tool for these areas yet: a zone moved or made smaller drops the ones it no longer holds
    instead of refusing to save."""
    zone = normalize_crator({"zones": [_zone(ignore=[[900, 100, 300, 30], [800, 262, 190, 38]])]}, PAGE)["zones"][0]
    assert zone["ignore"] == [[800.0, 262.0, 190.0, 38.0]]
    assert "ignore" not in normalize_crator({"zones": [_zone(ignore=[[900, 100, 300, 30]])]}, PAGE)["zones"][0]


def test_printed_details_are_read_offline_and_asked_of_ai_only_on_a_sheet_written_on():
    meta = normalize_crator({"zones": [_zone(), CONTACT, OFFLINE]}, PAGE)
    ai, offline, skipped = plan_zones(meta, "template")
    assert [zone["name"] for zone in ai] == ["Contact"]
    assert sorted(zone["name"] for zone in offline) == ["Printed details", "School"] and not skipped
    printed = [zone for zone in offline if zone["name"] == "Printed details"][0]
    assert printed["engine"] == "local" and all(output.get("rect") for output in printed["outputs"])
    assert printed_columns(meta) == ["Participant_Name_Printed", "Section_Printed", "Parent_name_Printed"]
    zones = [zone for zone in meta["zones"]]
    clean = {"status": "review", "issues": [{"col": "Email", "code": "icr_low"}], "values": {}}
    assert asked_columns(clean, zones) == {"Email", "Mobile"}  # the printed details are not asked
    assert batch_columns({"status": "ok", "issues": []}, zones) == {"Email", "Mobile"}  # nor on every sheet in a batch
    written = {"status": "review", "issues": [{"col": column, "code": "pr_marked"} for column in printed_columns(meta)]}
    assert unsure_columns(written, zones) == set(printed_columns(meta))
    assert asked_columns(written, zones) == set(printed_columns(meta)) | {"Email", "Mobile"}
    assert batch_columns(written, zones) == set(printed_columns(meta)) | {"Email", "Mobile"}


# ------------------------------------------------------------------ AI's request and answer


def test_the_request_names_the_printed_zone_and_asks_what_was_corrected():
    meta = normalize_crator({"zones": [_zone(), CONTACT]}, PAGE)
    key_to_name, schema, text = build_request_plan(meta["zones"])
    assert "corrected_fields" in schema["properties"] and "corrected_fields" in schema["required"]
    assert "zone 'Printed details' (PRINTED)" in text and "without the printed label 'Parent:'" in text
    # Each printed value has its twin, what is printed there: last in the answer, as tested with the real AI.
    twins = ["participant_name_printed_as_printed", "section_printed_as_printed", "parent_name_printed_as_printed"]
    assert list(schema["properties"])[-4:] == ["corrected_fields"] + twins and set(twins) <= set(schema["required"])
    assert key_to_name["section_printed_as_printed"] == "Section_Printed" + AS_PRINTED and "mobile_as_printed" not in key_to_name
    body = ZoneRequest(meta["zones"]).request([np.full((40, 200), 250, np.uint8), np.full((40, 200), 250, np.uint8)])
    prompt = body["contents"][0]["parts"][0]["text"]
    assert "Zones marked PRINTED" in prompt and "in full, as the student means it" in prompt and '"corrected_fields"' in prompt
    assert '"_as_printed"' in prompt and "Never use the serial number" in prompt
    assert "thinkingConfig" not in body["generationConfig"]
    plain_key_to_name, plain_schema, _ = build_request_plan([CONTACT])
    assert "corrected_fields" not in plain_schema["properties"] and not any(key.endswith("_as_printed") for key in plain_key_to_name)
    assert "Zones marked PRINTED" not in ZoneRequest([CONTACT]).request([np.full((40, 200), 250, np.uint8)])["contents"][0]["parts"][0]["text"]


def test_printed_details_are_asked_of_the_stronger_model_with_room_to_think():
    """Owner's 213 sheets written on, real AI, checked by eye (ADR-055): gemini-3.8-flash with low thinking left a wrong
    value on 10, the default model on 36. Thinking counts against the answer's length: the room is made bigger."""
    meta = normalize_crator({"zones": [_zone()]}, PAGE)
    request = printed_request(meta["zones"], "")
    assert request.model == PRINTED_MODEL == "gemini-3.8-flash"
    config = request.request([np.full((40, 200), 250, np.uint8)])["generationConfig"]
    assert config["thinkingConfig"] == {"thinkingLevel": "low"} and config["maxOutputTokens"] >= 8192 and config["temperature"] == 0
    extractor = printed_extractor("test-key-that-is-never-sent", meta["zones"], "")
    assert extractor.model == PRINTED_MODEL and extractor.thinking == "low" and extractor.timeout_seconds >= 90


def _envelope(payload):
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": json.dumps(payload)}]}}]}


def test_the_answer_says_which_printed_values_were_corrected():
    names = {"participant_name_printed": "Participant_Name_Printed", "section_printed": "Section_Printed"}
    corrected = []
    values, uncertain = answer_values(_envelope({
        "participant_name_printed": "Pihuli Malkani", "section_printed": "A", "uncertain_fields": [],
        "corrected_fields": ["participant_name_printed", "not_a_key"],
    }), names, corrected)
    assert values == {"Participant_Name_Printed": "Pihuli Malkani", "Section_Printed": "A"} and uncertain == []
    assert corrected == ["Participant_Name_Printed"]
    assert answer_values(_envelope({"participant_name_printed": "X", "uncertain_fields": []}), names) == (
        {"Participant_Name_Printed": "X", "Section_Printed": ""}, [])


# ------------------------------------------------------------------ merging AI's answer


def _row():
    return {"path": "S.jpg", "values": {"Name": "PIHUL MALKANI", "Section": "A", "Parent": "TRIDEV MALKANI", "Email": "a@b"},
            "uncertain": ["Email"], "crossed": [], "marked": ["Name", "Section", "Parent"], "error": ""}


def _answer(**pairs):
    """AI's answer: each printed value as the student means it, and (``(value, print)``) as printed (its twin)."""
    values = {}
    for column, value in pairs.items():
        if isinstance(value, tuple):
            values[column], values[column + AS_PRINTED] = value
        else:
            values[column] = value
    return values


ASKED = ["Name", "Section", "Parent"]


def test_a_corrected_value_takes_what_the_student_wrote_and_is_listed():
    row = _row()
    answer = _answer(Name=("Pihuli Malkani", "PIHUL MALKANI"), Section=("A", "A"), Parent=("TRIDEV MALKANI", "TRIDEV MALKANI"))
    resolved = merge_ai_answer(row, answer, [], ASKED, set(ASKED), printed=ASKED, corrected=["Name"])
    assert set(resolved) == set(ASKED)
    assert row["values"] == {"Name": "Pihuli Malkani", "Section": "A", "Parent": "TRIDEV MALKANI", "Email": "a@b"}
    assert row["corrected"] == ["Name"] and row["printedWas"] == {"Name": "PIHUL MALKANI"}
    assert "marked" not in row and row["uncertain"] == ["Email"]


def test_the_correction_column_names_what_differs_from_the_print_whatever_ai_lists():
    """AI's two readings decide (owner's sheets: 155 of 162 corrections named, its own list 109): a section written over
    a printed "-" is named though AI did not list it; a name written again the same is not, though AI listed it."""
    row = _row()
    answer = _answer(Name=("Pihul Malkani", "PIHUL MALKANI"), Section=("C", "-"), Parent=("TRIDEV MALKANI", "TRIDEV MALKANI"))
    merge_ai_answer(row, answer, [], ASKED, set(ASKED), printed=ASKED, corrected=["Name"])
    assert row["values"]["Name"] == "Pihul Malkani" and row["values"]["Section"] == "C"
    assert row["corrected"] == ["Section"] and row["printedWas"] == {"Section": "-"}


def test_ais_reading_of_the_print_replaces_an_offline_reading_that_took_in_a_note():
    """Owner's sheets: "Absent" or a number written beside the name was read into it offline ("...DASSERIALNOAS")."""
    row = _row()
    row["values"].update(Name="PIHULMALKANISERIALNOAS", Parent="28")
    answer = _answer(Name=("PIHUL MALKANI", "PIHUL MALKANI"), Section=("A", "A"), Parent=("", ""))
    merge_ai_answer(row, answer, [], ASKED, set(ASKED), printed=ASKED, corrected=[])
    assert row["values"]["Name"] == "PIHUL MALKANI" and row["values"]["Parent"] == "" and "corrected" not in row


def test_a_class_written_as_a_number_is_the_print():
    row = {"path": "S.jpg", "values": {"Class": "003"}, "uncertain": [], "crossed": [], "marked": ["Class"], "error": ""}
    merge_ai_answer(row, _answer(Class=("3", "003")), [], ["Class"], {"Class"}, printed=["Class"], corrected=["Class"])
    assert row["values"]["Class"] == "003" and "corrected" not in row


def test_no_correction_clears_the_mark():
    row = _row()
    answer = _answer(Name=("PIHUL MALKANI", "PIHUL MALKANI"), Section=("A", "A"), Parent=("TRIDEV MALKANI", "TRIDEV MALKANI"))
    merge_ai_answer(row, answer, [], ASKED, set(ASKED), printed=ASKED, corrected=[])
    assert row["values"]["Name"] == "PIHUL MALKANI" and "corrected" not in row and "marked" not in row and "printedWas" not in row


def test_a_correction_ai_could_not_read_keeps_the_offline_reading_flagged():
    row = _row()
    answer = _answer(Name=("", "PIHUL MALKANI"), Section=("B", "A"))
    merge_ai_answer(row, answer, ["Section"], ["Name", "Section"], {"Name", "Section"}, printed=ASKED, corrected=["Name", "Section"])
    assert row["values"]["Name"] == "PIHUL MALKANI"  # no value: the offline reading, flagged
    assert row["values"]["Section"] == "B" and row["corrected"] == ["Section"]  # AI unsure of its value: kept, flagged
    assert set(row["uncertain"]) == {"Email", "Name", "Section"}
    assert row["marked"] == ["Parent"]  # not asked this time


def test_a_value_asked_again_is_decided_again():
    row = _row()
    merge_ai_answer(row, _answer(Name=("Pihuli Malkani", "PIHUL MALKANI")), [], ["Name"], {"Name"}, printed=["Name"], corrected=["Name"])
    assert row["values"]["Name"] == "Pihuli Malkani" and row["printedWas"] == {"Name": "PIHUL MALKANI"}
    merge_ai_answer(row, _answer(Name=("PIHUL MALKANI", "PIHUL MALKANI")), [], ["Name"], {"Name"}, printed=["Name"], corrected=[])
    assert row["values"]["Name"] == "PIHUL MALKANI" and "corrected" not in row and "printedWas" not in row


def test_a_value_not_printed_and_written_by_hand_is_a_correction():
    row = {"path": "S.jpg", "values": {"Name": "CLASS3SECTION"}, "uncertain": [], "crossed": [], "marked": ["Name"], "error": ""}
    merge_ai_answer(row, _answer(Name=("MUNIBUL ZAHED", "")), [], ["Name"], {"Name"}, printed=["Name"], corrected=["Name"])
    assert row["values"]["Name"] == "MUNIBUL ZAHED" and row["corrected"] == ["Name"]


def test_an_answer_without_the_print_names_only_what_ai_says_it_corrected():
    """A reader that gives no twin (an older or a stand-in reader): its own list decides, nothing is named by mistake."""
    row = _row()
    merge_ai_answer(row, {"Name": "Pihuli Malkani", "Section": "A", "Parent": "TRIDEV MALKANI"}, [], ASKED, set(ASKED),
                    printed=ASKED, corrected=["Name"])
    assert row["values"]["Name"] == "Pihuli Malkani" and row["corrected"] == ["Name"]
    assert row["printedWas"] == {"Name": "PIHUL MALKANI"}  # the offline reading stands for the print


# ------------------------------------------------------------------ the Correction column


def _summary(**patch):
    summary = {"columns": ["Name", "Section", "Q1", "Email"], "handwritingColumns": ["Name", "Section", "Email"],
               "printedColumns": ["Name", "Section"], "answerColumns": ["Q1"]}
    summary.update(patch)
    return summary


def _sheets():
    from src.generic.assemble import issue

    return [
        {"file": "a.jpg", "path": "a.jpg", "folder": "x", "status": "review", "values": {"Name": "Pihuli Malkani", "Section": "B", "Q1": "A", "Email": "e"},
         "issues": [issue("Name", "hw_corrected"), issue("Section", "hw_corrected"), issue("Email", "icr_low")]},
        {"file": "b.jpg", "path": "b.jpg", "folder": "x", "status": "review", "values": {"Name": "TIYA", "Section": "C", "Q1": "B", "Email": ""},
         "issues": [issue("Name", "pr_marked"), issue("Section", "pr_marked")]},
        {"file": "c.jpg", "path": "c.jpg", "folder": "x", "status": "ok", "values": {"Name": "SAM", "Section": "A", "Q1": "C", "Email": ""}, "issues": []},
    ]


def test_the_correction_column_lists_the_corrected_values_by_their_titles():
    from src.generic.export import table_rows

    header, rows = table_rows(_summary(resultTitles={"columns": {"Name": "Student"}}), _sheets())
    assert header[-2:] == ["Handwriting To Check", "Correction"]
    assert [row[-1] for row in rows] == ["Student, Section", "", ""]
    assert [row[-2] for row in rows] == ["Email", "Name, Section", ""]  # a correction is not "to check"; a mark is
    assert rows[0][header.index("Student")] == "Pihuli Malkani"
    assert "Correction" not in table_rows(_summary(printedColumns=[]), _sheets())[0]


def test_corrected_cells_are_orange_in_excel(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    from src.generic.export import table_rows, write_xlsx

    summary, sheets = _summary(), _sheets()
    header, rows = table_rows(summary, sheets)
    path = write_xlsx(tmp_path / "out.xlsx", header, rows, summary, sheets)
    sheet = openpyxl.load_workbook(path)["Results"] if "Results" in openpyxl.load_workbook(path).sheetnames else openpyxl.load_workbook(path).worksheets[0]
    fill = lambda row, title: (sheet.cell(row=row, column=header.index(title) + 1).fill.fgColor.rgb or "")[-6:].upper()  # noqa: E731
    assert fill(2, "Name") == "FED7AA" and fill(2, "Section") == "FED7AA" and fill(2, "Correction") == "FED7AA"
    assert fill(2, "Email") == "FEF3C7"  # still yellow: unclear
    assert fill(3, "Name") == "FEF3C7"  # marked, AI has not read it: yellow
    assert fill(4, "Name") not in ("FED7AA", "FEF3C7")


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
calls_path = output_dir / "printed-calls.json"
calls = []

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        self.page_dimensions = document["pageDimensions"]
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

def extract(self, crops, corrected=None):
    calls.append({"fields": list(self.key_to_name.values()), "printed": "Zones marked PRINTED" in self.instructions,
                  "model": self.model, "thinking": self.thinking})
    calls_path.write_text(json.dumps(calls), encoding="utf-8")
    answers = json.loads(os.environ.get("FAKE_AI_ANSWERS", "{}"))
    if corrected is not None:
        corrected.extend(json.loads(os.environ.get("FAKE_AI_CORRECTED", "[]")))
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
        handwriting.append({"path": str(path), "rel": path.name, "error": "", "uncertain": [], "crossed": [],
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


def test_only_the_sheet_written_on_goes_to_ai_and_its_correction_is_listed(client, tmp_path, monkeypatch, fake_ai_worker):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps({"Participant_Name_Printed": "Pihuli Malkani", "Section_Printed": "A",
                                                      "Parent_name_Printed": "PARENT", "Mobile": "9999999999", "Email": "x@y.in"}))
    monkeypatch.setenv("FAKE_AI_CORRECTED", json.dumps(["Participant_Name_Printed"]))
    out = _seed(tmp_path)
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    before = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert {item["code"] for item in before[0]["issues"]} == {"pr_marked"} and before[1]["issues"] == []
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    calls = sorted(json.loads((out / ".crator" / "printed-calls.json").read_text(encoding="utf-8")), key=lambda call: call["printed"])
    # One sheet, two requests: its contact box as before, its printed details alone with the stronger model.
    assert len(calls) == 2 and [call["printed"] for call in calls] == [False, True]
    assert set(calls[0]["fields"]) == {"Mobile", "Email"} and calls[0]["model"] == "gemini-3.1-flash-lite" and calls[0]["thinking"] == ""
    printed = ["Participant_Name_Printed", "Section_Printed", "Parent_name_Printed"]
    assert set(calls[1]["fields"]) == set(printed) | {column + AS_PRINTED for column in printed}
    assert calls[1]["model"] == PRINTED_MODEL and calls[1]["thinking"] == "low"
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    assert rows[0]["values"]["Participant_Name_Printed"] == "Pihuli Malkani"
    assert [item["code"] for item in rows[0]["issues"]] == ["hw_corrected"]
    assert rows[1]["values"]["Participant_Name_Printed"] == "PRINTED 1" and rows[1]["issues"] == []
    csv_text = next((out).glob("*.csv")).read_text(encoding="utf-8-sig")
    lines = csv_text.splitlines()
    assert lines[0].endswith('"Handwriting To Check","Correction"')
    assert lines[1].endswith('"","Participant_Name_Printed"') and lines[2].endswith('"",""')
    # A correction is a note, not a problem: the sheet is OK, and verifying it or editing the value keeps it in the
    # Correction column; only a value put back to its print is no correction.
    assert rows[0]["status"] == "ok" and '"OK"' in lines[1]

    def after_edit(body):
        assert client.post("/api/runs/sheet/edit", json={"dir": run, "i": 0, **body}, headers=ORIGIN).status_code == 200
        from src.generic.export import table_rows
        from src.generic.runstore import load_run

        summary, sheets = load_run(out)
        header, table = table_rows(summary, sheets)
        sheet = next(item for item in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"] if item["i"] == 0)
        return sheet, table[0][header.index("Correction")]

    sheet, correction = after_edit({"verified": True})
    assert [item["code"] for item in sheet["issues"]] == ["hw_corrected"] and correction == "Participant_Name_Printed"
    sheet, correction = after_edit({"values": {"Participant_Name_Printed": "PIHULI MALKANI"}})
    assert [item["code"] for item in sheet["issues"]] == ["hw_corrected"] and correction == "Participant_Name_Printed"
    sheet, correction = after_edit({"values": {"Participant_Name_Printed": "printed 0 "}})  # back to the print
    assert sheet["issues"] == [] and correction == "" and sheet["status"] == "ok"
