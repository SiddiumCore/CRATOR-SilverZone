"""E-mail and mobile-number checks, value boxes in a box set to AI, and the Handwriting To Check column.

Owner, 8 November 2026: students run an e-mail address past its box, so the
offline reader reads only part of it. A value whose kind has a form (an e-mail
address, a mobile number) is flagged when its reading is not in that form; the
flagged value goes to AI with the picture of its whole zone; what AI cannot
read either stays flagged and is listed in the result files' last column.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.generic import export
from src.generic.fields import (
    CHECKED_KINDS,
    LOCAL_TEXT_CHARSETS,
    TemplateModelError,
    checked_columns,
    compile_template,
    local_text_targets,
    normalize_crator,
    normalize_zone,
)
from src.generic.handwriting_plan import as_offline_zone, asked_columns, plan_zones, readable_offline, readers_summary, unsure_columns
from src.generic.value_checks import as_dash, form_issues, form_problem, is_email, is_mobile, says_none

ORIGIN = {"Origin": "http://127.0.0.1:5757"}
PAGE = [1240, 1620]
# The contact box of the owner's olympiad sheet: four values, each with its own box, set to AI.
BAND = {
    "id": "z_contact", "kind": "handwriting", "name": "Contact details", "engine": "gemini", "rect": [20, 1484, 1225, 136],
    "outputs": [
        {"name": "Parent_Name", "hint": "", "rect": [306, 1490, 488, 54], "charset": "name"},
        {"name": "Mobile_Number", "hint": "", "rect": [911, 1492, 329, 50], "charset": "mobile", "check": True},
        {"name": "Email_ID", "hint": "", "rect": [121, 1546, 481, 65], "charset": "email", "check": True},
        {"name": "Whatsapp Username", "hint": "", "rect": [854, 1547, 391, 55]},
    ],
}
NAME = {"id": "z_name", "kind": "handwriting", "name": "Participant_Name", "engine": "local", "charset": "name", "rect": [11, 206, 1191, 59]}
CONTACT = [output["name"] for output in BAND["outputs"]]


# ---------------------------------------------------------------- the forms


@pytest.mark.parametrize("value", [
    "kriti98@gmail.com", "AshokAtri@gmail.com", "NEHA.VERMA@GMAIL.COM", "meena_rao@yahoo.co.in",
    "a1-b+c@school.edu.in", "rahul_@gmail.com", "x@y.io",
    "rahul.sharma @gmail.com",  # a gap the reader left between letters is not a character
])
def test_an_email_address(value):
    assert is_email(value) and form_problem("email", value) is None


@pytest.mark.parametrize("value", [
    "nehasinghverma@gmaii",  # the address ran past its box: ".com" is outside
    "rahul.sharma@gmail", "rahul98gmail.com", "rahul@", "@gmail.com", "rahul@gmail.c", "rahul..sharma@gmail.com",
    ".rahul@gmail.com", "rahul@@gmail.com", "rahul@gmail..com", "rahul@-gmail.com", "9876543210",
])
def test_not_an_email_address(value):
    assert not is_email(value) and form_problem("email", value) == "Not an e-mail address"


@pytest.mark.parametrize("value", [
    "9876543210", "7012345648", "6000000000", "98765 43210", "98765-43210", "(98765) 43210",
    "919876543210", "91 98765 43210", "+919876543210", "+91 98765 43210", "+91-9876543210",
    "09876543210",  # dialled with a 0 in front
    "+9101234567",  # a "+" written before the ten digits (MBDL001)
])
def test_a_mobile_number(value):
    assert is_mobile(value) and form_problem("mobile", value) is None


@pytest.mark.parametrize("value", [
    "987654321", "98765432101", "1234567890", "5876543210",  # 9 or 11 digits; a 10-digit number starting 0-5
    "+5876543210", "+91987654321", "911234567890", "0987654321", "+09876543210", "9876543210 9123456789", "98765O4321", "phone",
])
def test_not_a_mobile_number(value):
    assert not is_mobile(value) and form_problem("mobile", value) == "Not a mobile number"


@pytest.mark.parametrize("value", ["", "  ", "-", "--", "_", "NA", "N/A", "n.a.", "nil", "NONE", "No", "not applicable",
                                   "—", "– –", " — — — ", "−"])
def test_a_blank_or_none_is_never_flagged(value):
    """Dashes as AI types them too: a line drawn for "none" comes back as "—" (MBDL001, 8 November 2026)."""
    assert says_none(value)
    assert form_problem("email", value) is None and form_problem("mobile", value) is None


@pytest.mark.parametrize("value, expected", [
    ("—", "-"), ("– –", "-"), ("— — — — —", "-"), ("_", "-"), ("-", "-"),
    ("", ""), ("a-b", "a-b"), ("—x", "—x"), ("98765-43210", "98765-43210"),
])
def test_a_value_made_only_of_dashes_is_written_as_the_offline_reader_writes_it(value, expected):
    assert as_dash(value) == expected


def test_an_ai_answer_of_dashes_is_written_as_a_dash():
    """AI answers a drawn line with "—"; the result files get "-", as from the offline reader."""
    from src.generic.handwriting import GeminiZoneExtractor

    zone = {"id": "z", "kind": "handwriting", "name": "Contact", "rect": [0, 0, 10, 10], "engine": "gemini",
            "outputs": [{"name": "Email_ID", "hint": ""}, {"name": "Whatsapp", "hint": ""}]}
    reader = GeminiZoneExtractor("key", [zone])
    answer = {"email_id": "—", "whatsapp": "— — —", "uncertain_fields": []}
    body = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}, "finishReason": "STOP"}]})
    values, uncertain = reader.parse(body.encode("utf-8"))
    assert values == {"Email_ID": "-", "Whatsapp": "-"} and uncertain == []


def test_kinds_without_a_form_are_never_checked():
    assert CHECKED_KINDS == ("email", "mobile") and set(CHECKED_KINDS) < set(LOCAL_TEXT_CHARSETS)
    for kind in ("text", "name", "digits", "alnum", "unknown"):
        assert form_problem(kind, "@@@ not anything 123") is None


def test_form_issues_name_the_form_and_the_reading():
    checks = {"Email_ID": "email", "Mobile_Number": "mobile", "Missing": "email"}
    issues = form_issues({"Email_ID": "abc@gmaii", "Mobile_Number": "9876543210", "Other": "x"}, checks)
    assert issues == [{"col": "Email_ID", "code": "hw_format", "msg": "Not an e-mail address: abc@gmaii"}]


# ---------------------------------------------------------------- the template


def test_the_check_is_stored_only_on_for_a_kind_with_a_form():
    def zone(**extra):
        return normalize_zone({"id": "z1", "kind": "handwriting", "name": "V", "rect": [0, 0, 200, 40], **extra})

    assert zone(engine="local", charset="email", check=True)["check"] is True
    assert "check" not in zone(engine="local", charset="email", check=False)
    assert "check" not in zone(engine="local", charset="name", check=True)  # a name has no form
    assert zone(engine="local", charset="mobile")["charset"] == "mobile"
    # Set to AI: a chosen kind (and its check) is kept, none stays none, an unknown one is dropped (never refused).
    assert zone(engine="gemini", charset="email", check=True)["check"] is True
    assert "charset" not in zone(engine="gemini") and "check" not in zone(engine="gemini", check=True)
    assert "charset" not in zone(engine="gemini", charset="klingon")
    with pytest.raises(TemplateModelError, match="text kind"):
        zone(engine="local", charset="klingon")


def test_checked_columns_follow_each_value_or_its_zone():
    meta = normalize_crator({"fields": [], "zones": [
        BAND, NAME,
        {"id": "z_m", "kind": "handwriting", "name": "Mobile", "engine": "local", "charset": "mobile", "check": True, "rect": [0, 0, 300, 50]},
        {"id": "z_e", "kind": "handwriting", "name": "Mail", "engine": "gemini", "charset": "email", "check": True, "rect": [0, 60, 300, 50]},
        {"id": "z_off", "kind": "handwriting", "name": "Mail2", "engine": "local", "charset": "email", "rect": [0, 120, 300, 50]},
    ]}, PAGE)
    assert checked_columns(meta) == {"Mobile_Number": "mobile", "Email_ID": "email", "Mobile": "mobile", "Mail": "email"}
    # A value with its own kind does not take its zone's check.
    band = dict(BAND, charset="email", check=True, outputs=[dict(BAND["outputs"][0]), dict(BAND["outputs"][3])])
    assert checked_columns(normalize_crator({"fields": [], "zones": [band]}, PAGE)) == {"Whatsapp Username": "email"}


def test_value_boxes_lie_inside_their_zone():
    outside = dict(BAND, outputs=[dict(BAND["outputs"][0], rect=[0, 1490, 300, 54]), BAND["outputs"][1]])
    with pytest.raises(TemplateModelError, match="The box of 'Parent_Name' must lie inside the zone 'Contact details'"):
        normalize_zone(outside)
    assert normalize_zone(BAND)["outputs"][2] == {"name": "Email_ID", "hint": "", "rect": [121, 1546, 481, 65], "charset": "email", "check": True}


def test_a_box_set_to_ai_with_a_box_per_value_is_read_offline_value_by_value():
    meta = normalize_crator({"fields": [], "zones": [BAND, NAME]}, PAGE)
    assert readable_offline(meta["zones"][0])
    assert readers_summary(meta) == {"zones": 2, "offline": 2, "aiOnly": []}
    ai, offline, skipped = plan_zones(meta, "local")
    assert ai == [] and skipped == [] and [zone["name"] for zone in offline] == ["Contact details", "Participant_Name"]
    assert local_text_targets(offline[0]) == [
        ("Parent_Name", [306, 1490, 488, 54], "name"),
        ("Mobile_Number", [911, 1492, 329, 50], "mobile"),
        ("Email_ID", [121, 1546, 481, 65], "email"),
        ("Whatsapp Username", [854, 1547, 391, 55], "text"),
    ]
    # As set in the template, AI reads the whole box: all four values from one picture.
    ai, offline, _ = plan_zones(meta, "template")
    assert [zone["name"] for zone in ai] == ["Contact details"] and ai[0]["rect"] == BAND["rect"] and len(ai[0]["outputs"]) == 4
    # The offline form of the box is a valid offline zone, and the template is not changed.
    converted = as_offline_zone(meta["zones"][0])
    assert converted["engine"] == "local" and meta["zones"][0]["engine"] == "gemini"
    compile_template({"pageDimensions": PAGE, "crator": {"fields": [], "zones": [converted]}})
    # Without a box for each value it is still a box only AI can read.
    some = dict(BAND, outputs=[BAND["outputs"][0], {"name": "Other"}])
    assert not readable_offline(normalize_zone(some))


def test_a_one_value_box_set_to_ai_is_read_offline_with_its_kind():
    zone = normalize_zone({"id": "z", "kind": "handwriting", "name": "Email_ID", "engine": "gemini", "charset": "email", "check": True, "rect": [121, 1546, 481, 65]})
    converted = as_offline_zone(zone)
    assert local_text_targets(converted) == [("Email_ID", [121, 1546, 481, 65], "email")] and converted["check"] is True
    plain = normalize_zone({"id": "z", "kind": "handwriting", "name": "Class", "engine": "gemini", "rect": [0, 0, 100, 50]})
    assert local_text_targets(as_offline_zone(plain)) == [("Class", [0, 0, 100, 50], "text")]  # as before


def test_mobile_is_read_like_digits():
    from src.generic import handwriting_local as hw

    vocab = ["<blank>"] + list("0123456789+OolIZSBgabc@.") + [" "]
    assert [list(part) for part in hw._charset_table(vocab, "mobile")[:2]] == [list(part) for part in hw._charset_table(vocab, "digits")[:2]]
    assert hw.postfix("+91 98765 43210", "mobile") == hw.postfix("+91 98765 43210", "digits") == "+919876543210"
    assert hw.postfix("98765-43210", "mobile") == "9876543210"
    assert "mobile" in hw.CHARSETS


def test_the_designer_keeps_the_kind_and_check_of_a_handwriting_box():
    from src.design.model import normalize_element

    element = normalize_element({"type": "handwriting", "id": "e1", "name": "Email", "engine": "local", "charset": "email", "check": True})
    assert element["check"] is True
    assert "check" not in normalize_element({"type": "handwriting", "id": "e1", "name": "N", "engine": "local", "charset": "name", "check": True})
    assert normalize_element({"type": "handwriting", "id": "e1", "name": "M", "engine": "gemini", "charset": "mobile"})["charset"] == "mobile"


def test_a_designed_box_compiles_with_its_kind_and_check():
    from src.design.compile import compile_design
    from src.design.presets import PRESETS

    design = PRESETS["designer-quick-test-50"][0]()
    boxes = {element["id"]: element for element in design["elements"] if element["type"] == "handwriting"}
    boxes["name"].update(engine="local", charset="email", check=True)
    boxes["klass"].update(engine="gemini", charset="mobile", check=True)
    zones = {zone["name"]: zone for zone in compile_design(design)["crator"]["zones"]}
    assert (zones["Name"]["charset"], zones["Name"]["check"]) == ("email", True)
    assert (zones["Class"]["engine"], zones["Class"]["charset"], zones["Class"]["check"]) == ("gemini", "mobile", True)
    assert "charset" not in zones["Test_Date"] and "check" not in zones["Test_Date"]  # an AI box as before


# ---------------------------------------------------------------- a batch


def _seed(root: Path, readings, zones=(BAND, NAME)) -> Path:
    """A finished batch read offline: ``readings`` are the handwriting rows' values, one dict per sheet."""
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir(exist_ok=True)
    meta = normalize_crator({"fields": [], "zones": [dict(zone) for zone in zones]}, PAGE)
    columns = [column for zone in meta["zones"] for column in [output["name"] for output in zone["outputs"]]]
    summary = {
        "format": 1, "app": "CRATOR", "templateName": "Contact", "templateId": "contact",
        "inputDir": str(inputs), "outputDir": str(out), "columns": columns, "pageDimensions": PAGE,
        "counts": {"total": len(readings), "ok": len(readings), "review": 0, "error": 0},
        "handwriting": {"choice": "local", "engine": "local", "offline": ["Contact details", "Participant_Name"], "ai": [], "skipped": [], "aiReadOffline": ["Contact details"]},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets, rows = [], []
    for index, values in enumerate(readings):
        path = inputs / f"S{index}.jpg"
        path.write_bytes(b"not an image")
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
                       "values": {column: "" for column in columns}, "M": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]})
        rows.append({"path": str(path), "rel": path.name, "values": dict(values), "uncertain": [], "crossed": [], "error": ""})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    (record / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return out


READINGS = [
    {"Parent_Name": "NEHA VERMA", "Mobile_Number": "7012345648", "Email_ID": "nehasinghverma@gmaii", "Whatsapp Username": "VERMA NEHA", "Participant_Name": "ANYA"},
    {"Parent_Name": "RAVI", "Mobile_Number": "98765", "Email_ID": "ravi@gmail.com", "Whatsapp Username": "", "Participant_Name": "ASHA"},
    {"Parent_Name": "MEENA", "Mobile_Number": "+91 98765 43210", "Email_ID": "-", "Whatsapp Username": "meena", "Participant_Name": "ROHAN"},
]


def test_a_sheet_sent_to_ai_is_asked_every_value_of_its_ai_boxes():
    """Only a sheet with a flagged value is sent; it is then asked every value of the boxes set to AI, the
    flagged values of boxes set to Offline, and never a value corrected on Results (owner, 8 November 2026)."""
    zones = [BAND, NAME]

    def sheet(flags, edited=()):
        return {"issues": [{"col": column, "code": code} for column, code in flags], "edited": list(edited)}

    assert asked_columns(sheet([]), zones) == set()
    assert asked_columns(sheet([("Email_ID", "hw_format")]), zones) == set(CONTACT)
    # Sent for the Offline box alone: the box set to AI is asked whole too, the Offline box only for its flag.
    assert asked_columns(sheet([("Participant_Name", "icr_low")]), zones) == set(CONTACT) | {"Participant_Name"}
    assert asked_columns(sheet([("Email_ID", "icr_low")], edited=["Mobile_Number"]), zones) == set(CONTACT) - {"Mobile_Number"}
    # A flag AI cannot answer (a duplicate, a corrected sheet) sends nothing.
    assert asked_columns(sheet([("Email_ID", "duplicate")]), zones) == set()
    assert asked_columns(dict(sheet([("Email_ID", "icr_low")]), verified=True), zones) == set()
    # Boxes set to Offline only: the flagged values, as before.
    offline_band = dict(BAND, engine="local")
    assert asked_columns(sheet([("Email_ID", "icr_low")]), [offline_band, NAME]) == {"Email_ID"}


def test_a_batch_flags_values_not_in_their_form_and_a_correction_clears_the_flag(tmp_path):
    from src.generic import runstore

    out = _seed(tmp_path, READINGS)
    _summary, sheets = runstore.load_run(out)
    flags = [[(item["col"], item["code"], item["msg"]) for item in sheet["issues"]] for sheet in sheets]
    assert flags == [
        [("Email_ID", "hw_format", "Not an e-mail address: nehasinghverma@gmaii")],
        [("Mobile_Number", "hw_format", "Not a mobile number: 98765")],
        [],
    ]
    assert [sheet["status"] for sheet in sheets] == ["review", "review", "ok"]
    assert [sorted(unsure_columns(sheet, [BAND, NAME])) for sheet in sheets] == [["Email_ID"], ["Mobile_Number"], []]
    # A corrected value is the reviewer's: never flagged again, even when it is still not an address.
    runstore.save_edit(out, sheets[0]["rel"], {"Email_ID": "nehasinghverma@gmail.com"})
    runstore.save_edit(out, sheets[1]["rel"], {"Mobile_Number": "98765 (only these digits)"})
    _summary, sheets = runstore.load_run(out)
    assert [sheet["issues"] for sheet in sheets[:2]] == [[], []] and [sheet["status"] for sheet in sheets] == ["ok", "ok", "ok"]


def test_a_template_without_checks_flags_nothing_new(tmp_path):
    from src.generic import runstore

    plain = dict(BAND, outputs=[{key: value for key, value in output.items() if key != "check"} for output in BAND["outputs"]])
    _summary, sheets = runstore.load_run(_seed(tmp_path, READINGS, zones=(plain, NAME)))
    assert all(sheet["issues"] == [] for sheet in sheets)


def test_the_result_files_list_the_handwriting_still_to_check(tmp_path):
    import openpyxl

    from src.generic import runstore

    out = _seed(tmp_path, READINGS)
    written = export.build_outputs(out, formats=["csv", "xlsx"])
    with open(written["csv"], encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    header = list(rows[0])
    # Last: nothing else moves (Error, Status, Review Notes, Folder, File Path keep their places).
    assert header[-6:] == ["Error", "Status", "Review Notes", "Folder", "File Path", "Handwriting To Check"]
    assert [row["Handwriting To Check"] for row in rows] == ["Email_ID", "Mobile_Number", ""]
    assert rows[0]["Review Notes"] == "Email_ID: Not an e-mail address: nehasinghverma@gmaii"
    cells = openpyxl.load_workbook(written["xlsx"])["Results"]
    last = len(header)
    assert cells.cell(1, last).value == "Handwriting To Check" and cells.cell(2, last).value == "Email_ID"
    error_at = header.index("Error") + 1
    assert [cells.cell(row, error_at).value for row in (2, 3, 4)] == [0, 0, 0]  # still a number
    assert cells.cell(2, last).fill.fgColor.rgb.endswith("FEF3C7") and cells.cell(2, header.index("Status") + 1).fill.fgColor.rgb.endswith("FEF3C7")
    # Several values in the template's column order; a verified sheet lists none.
    _summary, sheets = runstore.load_run(out)
    sheet = dict(sheets[0], issues=sheets[0]["issues"] + [{"col": "Participant_Name", "code": "icr_low", "msg": "Handwriting unclear"},
                                                            {"col": "Parent_Name", "code": "icr_low", "msg": "Handwriting unclear"},
                                                            {"col": "", "code": "frame_check", "msg": "Alignment unsure"}])
    summary = runstore.load_run(out)[0]
    assert export.to_check(sheet, export.zone_columns_to_check(summary, summary["columns"])) == "Parent_Name, Email_ID, Participant_Name"
    runstore.save_edit(out, sheets[0]["rel"], {}, verified=True)
    with open(export.build_outputs(out, formats=["csv"])["csv"], encoding="utf-8-sig", newline="") as handle:
        assert [row["Handwriting To Check"] for row in csv.DictReader(handle)] == ["", "Mobile_Number", ""]


def test_a_template_without_handwriting_has_no_check_column():
    header, rows = export.table_rows({"columns": ["F001"], "handwritingColumns": []}, [{"file": "a", "status": "ok", "values": {"F001": "A"}, "issues": []}])
    assert header == ["File", "F001", "Error", "Status", "Review Notes", "Folder", "File Path"] and rows[0][-1] == ""


# ---------------------------------------------------------------- the AI pass


FAKE_AI_WORKER = r"""
import json, os, pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template = map(pathlib.Path, sys.argv[1:4])
calls_path = output_dir / "ai-calls.json"
calls = []

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        pass
    def crops(self, path, zones):
        calls.append({"sheet": pathlib.Path(str(path)).name, "zones": [[zone["name"], zone["rect"], [o["name"] for o in zone["outputs"]]] for zone in zones]})
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops("?", zones)

def extract(self, crops):
    calls_path.write_text(json.dumps(calls), encoding="utf-8")
    answers = json.loads(os.environ.get("FAKE_AI_ANSWERS", "{}"))
    answers = answers.get(calls[-1]["sheet"], answers)  # answers for each sheet, or the same for every sheet
    unsure = json.loads(os.environ.get("FAKE_AI_UNSURE", "[]"))  # values AI says it could not read well
    return ({name: answers.get(name, "") for name in self.key_to_name.values()}, [name for name in unsure if name in self.key_to_name.values()])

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


def _finish(client, job_id):
    deadline = time.time() + 60
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    raise AssertionError("the AI pass did not finish")


def _ai_pass(client, out):
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    started = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure", "formats": ["csv"], "infoThreads": 1}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _finish(client, started.json()["id"])["state"] == "done"
    calls = sorted(json.loads((out / ".crator" / "ai-calls.json").read_text(encoding="utf-8")), key=lambda call: call["sheet"])
    rows = {row["i"]: row for row in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    return calls, rows


def _flags(row):
    return sorted((item["col"], item["code"]) for item in row["issues"])


def test_a_sheet_sent_to_ai_takes_every_value_of_its_ai_box_and_what_it_cannot_fix_stays_flagged(client, tmp_path, monkeypatch, fake_ai_worker):
    """Owner, 8 November 2026 ("get all its values from AI"): a sheet sent to AI is one paid request and its
    picture is most of the price, so AI is asked every value of its box set to AI, not only the flagged one,
    and its answers are kept (on 1,000 MBDL001 sheets, 56 silent errors fell to 36). AI is sent the whole
    contact box (writing that ran past the e-mail box is in it); an answer not in its form stays flagged; a
    box set to Offline is not asked, and a sheet with nothing flagged is not sent."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps({
        "S0.jpg": {"Parent_Name": "NEHA VERMA", "Mobile_Number": "7012345643", "Email_ID": "NEHASINGHVERMA@GMAIL.COM", "Whatsapp Username": "VERMA NEHA"},
        "S1.jpg": {"Parent_Name": "RAVI KUMAR", "Mobile_Number": "98765 432", "Email_ID": "ravi@gmail.com"},  # WhatsApp blank, as offline
    }))
    out = _seed(tmp_path, READINGS)
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    block = client.get("/api/runs/summary", params={"dir": run}).json()["handwriting"]
    assert (block["unsureBoxes"], block["unsureSheets"]) == (2, 2)
    calls, rows = _ai_pass(client, out)
    assert calls == [
        {"sheet": "S0.jpg", "zones": [["Contact details", BAND["rect"], CONTACT]]},
        {"sheet": "S1.jpg", "zones": [["Contact details", BAND["rect"], CONTACT]]},
    ]
    # S0: the flagged e-mail and a mobile number the offline reader was sure of both take AI's reading; the
    # mobile number AI reads as another number is flagged with the offline reading (owner, 9 November 2026).
    assert rows[0]["values"] == {"Parent_Name": "NEHA VERMA", "Mobile_Number": "7012345643", "Email_ID": "NEHASINGHVERMA@GMAIL.COM",
                                 "Whatsapp Username": "VERMA NEHA", "Participant_Name": "ANYA"}
    assert rows[0]["issues"] == [{"col": "Mobile_Number", "code": "hw_disagree", "msg": "AI and the offline reader read different numbers: offline read 7012345648"}]
    assert rows[1]["values"] == {"Parent_Name": "RAVI KUMAR", "Mobile_Number": "98765 432", "Email_ID": "ravi@gmail.com",
                                 "Whatsapp Username": "", "Participant_Name": "ASHA"}
    assert _flags(rows[1]) == [("Mobile_Number", "hw_format")]
    assert rows[2]["values"] == dict(READINGS[2]) and rows[2]["issues"] == []  # nothing flagged: not sent
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        assert [row["Handwriting To Check"] for row in csv.DictReader(handle)] == ["Mobile_Number", "Mobile_Number", ""]
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert (reading["sheetsRead"], reading["boxesReplaced"]) == (2, 7)


def test_without_an_answer_the_offline_readings_stay_and_what_ai_saw_nothing_in_is_flagged(client, tmp_path, monkeypatch, fake_ai_worker):
    """AI answers nothing: every offline reading stays. The flagged values keep their flags; a value the
    offline reader was sure of, in which AI read nothing, is flagged too (the two readers disagree: never
    silently); a box both readers find blank is not."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_ANSWERS", "{}")
    out = _seed(tmp_path, READINGS)
    _calls, rows = _ai_pass(client, out)
    assert [rows[index]["values"] for index in range(3)] == [dict(values) for values in READINGS]
    assert _flags(rows[0]) == [("Email_ID", "hw_format"), ("Mobile_Number", "icr_low"), ("Parent_Name", "icr_low"), ("Whatsapp Username", "icr_low")]
    assert _flags(rows[1]) == [("Email_ID", "icr_low"), ("Mobile_Number", "hw_format"), ("Parent_Name", "icr_low")]  # WhatsApp blank in both
    assert rows[2]["issues"] == []
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        assert [row["Handwriting To Check"] for row in csv.DictReader(handle)] == [
            "Parent_Name, Mobile_Number, Email_ID, Whatsapp Username", "Parent_Name, Mobile_Number, Email_ID", ""]
    reading = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiUnsure"]
    assert reading["boxesReplaced"] == 0


def test_a_confident_value_ai_is_unsure_of_is_flagged_and_a_dash_ai_leaves_blank_stays(client, tmp_path, monkeypatch, fake_ai_worker):
    """AI unsure of its reading of a value the offline reader was sure of: AI's reading, flagged. A dash the
    offline reader read for "none", where AI reads nothing: the dash stays, not flagged (both mean none)."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent")
    monkeypatch.setenv("FAKE_AI_UNSURE", json.dumps(["Parent_Name"]))
    monkeypatch.setenv("FAKE_AI_ANSWERS", json.dumps({
        "S0.jpg": {"Parent_Name": "NEHA VERME", "Mobile_Number": "7012345648", "Email_ID": "nehasinghverma@gmail.com"},
        "S1.jpg": {"Parent_Name": "MEENA", "Mobile_Number": "9876543210", "Whatsapp Username": "meena"},
    }))
    readings = [dict(READINGS[0], **{"Whatsapp Username": "-"}), dict(READINGS[2], Mobile_Number="98765")]
    out = _seed(tmp_path, readings)
    calls, rows = _ai_pass(client, out)
    assert [call["zones"][0][2] for call in calls] == [CONTACT, CONTACT]
    assert rows[0]["values"]["Parent_Name"] == "NEHA VERME" and rows[0]["values"]["Whatsapp Username"] == "-"
    assert _flags(rows[0]) == [("Parent_Name", "icr_low")]
    # S1: the e-mail "-" (a dash, offline) and AI's blank both mean none: it stays "-", not flagged.
    assert rows[1]["values"]["Email_ID"] == "-" and rows[1]["values"]["Mobile_Number"] == "9876543210"
    assert _flags(rows[1]) == [("Parent_Name", "icr_low")]


# ---------------------------------------------------------------- a test in the drawer


def test_a_test_reading_flags_values_not_in_their_form(monkeypatch):
    from src.generic import review

    meta = normalize_crator({"fields": [], "zones": [BAND, NAME]}, PAGE)

    def offline(records, zones, quiet, *args):
        assert [zone["name"] for zone in zones] == ["Contact details", "Participant_Name"]
        for record, values in zip(records, READINGS):
            review._set_values(record, dict(values), [], quiet)

    monkeypatch.setattr(review, "_read_offline_handwriting", offline)
    records = [{"status": "ok", "issues": [], "values": {}} for _ in READINGS]
    info = review.read_test_handwriting(records, meta, PAGE, "local")
    assert info["offline"] == ["Contact details", "Participant_Name"] and info["skipped"] == []
    assert [[(item["col"], item["code"]) for item in record["issues"]] for record in records] == [[("Email_ID", "hw_format")], [("Mobile_Number", "hw_format")], []]
    assert [record["status"] for record in records] == ["review", "review", "ok"]
