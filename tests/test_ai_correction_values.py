"""AI's corrected values of the printed details (SilverZone, ADR-068).

The owner, 29 November 2026: for a sheet whose window AI marked (its Correction 1, ADR-066), the WHOLE corrected value of
five details in five columns right after Correction (blank when not corrected); a correction AI cannot read for sure:
the column blank and named in Handwriting To Check. The task master's design (option B): the verdict's request stays
byte for byte the measured v3 one; a separate values request, made from the very same picture, goes only to the sheets
AI marked, in a second round (a second Google batch, or at once after the at-once verdicts); its answer never changes
the Correction.

Google is a local stand-in (test_ai_batch.FakeGoogle): no request leaves this computer. Names are invented.
"""

from __future__ import annotations

import base64
import csv
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic import ai_batch, ai_correction, correction
from src.generic.fields import PRINT_BOX_DETAILS, TemplateModelError, normalize_crator, output_columns, zone_columns
from src.generic.handwriting import HandwritingError
from src.generic.printed_check import page_crop
from ai_correction_seed import CONTACT, LOCAL, NO, PAGE, READINGS, WINDOW, YES, _page, _pack, _seed
from test_ai_batch import (  # noqa: F401  (fixtures: the stand-in Google, the agent)
    BAND, ORIGIN, FakeGoogle, _envelope, _open, _until, _until_true, _values, client, google, now_requests,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
VALUE_COLUMNS = ["Name_Corrected", "Class_Corrected"]
# Google's answers for the contact boxes: what the offline reader read (the stand-in answers "" for what it is not given).
CONTACT_ANSWERS = {f"s{i}": {"parent_name": r["Parent_Name"], "mobile_number": r["Mobile_Number"], "email_id": r["Email_ID"]}
                   for i, r in enumerate(READINGS)}
VALUE_WINDOW = dict(WINDOW, printBoxes=[
    {"name": "Name", "rect": [20, 200, 640, 50], "detail": "name", "column": "Name_Corrected"},
    {"name": "Class", "rect": [20, 290, 120, 50], "detail": "class", "column": "Class_Corrected"},
])


def details(**given: Any) -> Dict[str, Any]:
    """A values answer in the form AI gives it (``ai_correction.VALUE_ANSWER_KEYS``): every detail not given is "not
    corrected"; a given one is (value, clear), its handwriting the value."""
    out = {}
    for detail in PRINT_BOX_DETAILS:
        if detail in given:
            value, clear = given[detail]
            out[detail] = {"printed": "", "written": value, "corrected": True, "value": value, "clear": clear}
        else:
            out[detail] = {"printed": "", "written": "", "corrected": False, "value": "", "clear": True}
    return out


def _seed_values(root: Path, local=LOCAL) -> Path:
    """The ADR-066 seed with a window whose print boxes name two value columns: the run's columns and the record rows
    hold them, as a real run of such a template writes them (assemble: "" for every column)."""
    from src.generic import export

    out = _seed(root, window=VALUE_WINDOW, local=local)
    record = out / ".crator"
    summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
    summary["columns"] = list(CONTACT) + VALUE_COLUMNS
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    rows = [json.loads(line) for line in (record / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row["values"].update({column: "" for column in VALUE_COLUMNS})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def _csv(out: Path) -> List[Dict[str, str]]:
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _rows(out: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]


def _write_rows(out: Path, rows: List[Dict[str, Any]]) -> None:
    (out / ".crator" / "handwriting.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


# ---------------------------------------------------------------- the template


def test_a_print_box_names_the_column_of_its_corrected_value():
    meta = normalize_crator({"zones": [BAND, VALUE_WINDOW]}, PAGE)
    window = meta["zones"][1]
    assert [box.get("column") for box in window["printBoxes"]] == VALUE_COLUMNS
    # (page order: the window lies above the contact box; a template's own column order, ``columns``, decides in a run)
    assert zone_columns(window) == VALUE_COLUMNS and output_columns(meta) == VALUE_COLUMNS + CONTACT
    assert correction.value_columns(meta) == {"name": "Name_Corrected", "class": "Class_Corrected"}
    assert PRINT_BOX_DETAILS == ai_correction.DETAILS  # the template's words are the values request's
    # Two boxes may share a column for one detail (a detail printed on two lines): one column.
    two_lines = dict(VALUE_WINDOW, printBoxes=VALUE_WINDOW["printBoxes"] + [
        {"name": "Name, second line", "rect": [20, 250, 640, 30], "detail": "name", "column": "Name_Corrected"}])
    assert zone_columns(normalize_crator({"zones": [BAND, two_lines]}, PAGE)["zones"][1]) == VALUE_COLUMNS
    # Without them, the window is what it was: no column, its boxes a name and a rectangle.
    plain = normalize_crator({"zones": [BAND, WINDOW]}, PAGE)["zones"][1]
    assert zone_columns(plain) == [] and all(set(box) == {"name", "rect"} for box in plain["printBoxes"])
    assert correction.value_columns(normalize_crator({"zones": [BAND, WINDOW]}, PAGE)) == {}
    # A window not set "Check with AI" never gets values: its columns stay (blank), none is asked.
    assert correction.value_columns(normalize_crator({"zones": [BAND, dict(VALUE_WINDOW, ai=False)]}, PAGE)) == {}


@pytest.mark.parametrize("box, words", [
    ({"detail": "school", "column": "School_Corrected"}, "must be one of"),
    ({"detail": "name"}, "name the column"),
    ({"column": "Name_Corrected"}, "must be one of"),
    ({"detail": "name", "column": "Name.Corrected"}, "must not contain"),
    ({"detail": "name", "column": 'Name"Corrected'}, "cannot contain"),
    ({"detail": "class", "column": "Name_Corrected"}, "holds another detail"),
    ({"detail": "name", "column": "Other_Name"}, "goes into"),
    ({"detail": "name", "column": "Parent_Name"}, "is a column of 'Contact details' already"),  # the contact box's own
])
def test_a_value_column_that_cannot_be_is_refused(box, words):
    extra = dict({"name": "Third", "rect": [200, 290, 120, 50]}, **box)
    window = dict(VALUE_WINDOW, printBoxes=VALUE_WINDOW["printBoxes"][:1] + [extra])
    if words.startswith("is a column of"):
        window = dict(VALUE_WINDOW, printBoxes=[dict(VALUE_WINDOW["printBoxes"][0], column="Parent_Name")])
    with pytest.raises(TemplateModelError, match=words):
        normalize_crator({"zones": [BAND, window]}, PAGE)


def test_a_value_column_another_box_or_field_writes_is_refused(client):
    """WP-REL's review of 2.6.0: the Parent's name box given the contact box's own column saved, and AI's corrected value
    then replaced that reading on every marked sheet, nothing flagged (a template's column order merged the two names
    before the check). Refused now, by the template and by the agent's save, counted before any merging."""
    parent = {"name": "Parent's name", "rect": [700, 200, 500, 50], "detail": "parent", "column": CONTACT[0]}
    clash = dict(VALUE_WINDOW, printBoxes=VALUE_WINDOW["printBoxes"] + [parent])
    for columns in (None, CONTACT + VALUE_COLUMNS):  # without and with a saved column order
        meta = {"zones": [BAND, clash], **({"columns": columns} if columns else {})}
        with pytest.raises(TemplateModelError, match="Print box 'Parent's name': the column 'Parent_Name' of its corrected value is a column of 'Contact details' already"):
            normalize_crator(meta, PAGE)
    # Any other zone writing it counts too (a barcode named like the value column).
    code = {"id": "z_code", "kind": "barcode", "name": "Name_Corrected", "rect": [20, 600, 300, 80]}
    with pytest.raises(TemplateModelError, match="is a column of 'Name_Corrected' already"):
        normalize_crator({"zones": [BAND, VALUE_WINDOW, code], "columns": CONTACT + VALUE_COLUMNS}, PAGE)
    # The value columns of its own boxes (a detail on two lines shares one) are no clash.
    normalize_crator({"zones": [BAND, VALUE_WINDOW], "columns": CONTACT + VALUE_COLUMNS}, PAGE)
    document = {"pageDimensions": PAGE, "preProcessors": [],
                "crator": {"name": "Value column clash", "zones": [BAND, clash], "columns": CONTACT + VALUE_COLUMNS}}
    saved = client.post("/api/templates", json={"document": document}, headers=ORIGIN)
    assert saved.status_code != 200 and "is a column of 'Contact details' already" in saved.text
    fixed = json.loads(json.dumps(document))
    fixed["crator"]["zones"][1]["printBoxes"][-1]["column"] = "Parent_Name_Corrected"
    assert client.post("/api/templates", json={"document": fixed}, headers=ORIGIN).status_code == 200


# ---------------------------------------------------------------- the requests


def test_the_verdicts_request_is_still_the_measured_one_byte_for_byte():
    """Option B: the verdict's request (tests/fixtures/ai_correction_v3.json) is untouched by the values."""
    frozen = json.loads((FIXTURES / "ai_correction_v3.json").read_text(encoding="utf-8"))
    picture = page_crop(_page(1), np.eye(3), WINDOW["rect"])
    expected = json.loads(json.dumps(frozen["request"]))
    ok, encoded = cv2.imencode(".jpg", picture, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    expected["contents"][0]["parts"][1]["inlineData"]["data"] = base64.b64encode(encoded.tobytes()).decode("ascii")
    assert json.dumps(ai_correction.request(picture), separators=(",", ":")) == json.dumps(expected, separators=(",", ":"))


def test_the_values_request_is_the_frozen_one_with_the_verdicts_very_picture():
    """tests/fixtures/ai_correction_values.json: the values request as frozen (text, settings); its picture is the verdict
    request's, byte for byte (never cut or encoded again)."""
    frozen = json.loads((FIXTURES / "ai_correction_values.json").read_text(encoding="utf-8"))
    picture = page_crop(_page(1), np.eye(3), WINDOW["rect"])
    verdict = ai_correction.request(picture)
    body = ai_correction.values_request_from(verdict)
    assert body["contents"][0]["parts"][1] == verdict["contents"][0]["parts"][1]
    expected = json.loads(json.dumps(frozen["request"]))
    expected["contents"][0]["parts"][1]["inlineData"]["data"] = verdict["contents"][0]["parts"][1]["inlineData"]["data"]
    assert json.dumps(body, separators=(",", ":"), ensure_ascii=False) == json.dumps(expected, separators=(",", ":"), ensure_ascii=False)
    assert ai_correction.values_request(picture) == body
    assert frozen["model"] == "gemini-3.1-flash-lite" and frozen["jpegQuality"] == 88
    # values round 2, frozen as measured on the held-out sheets (WP-V's FROZEN_VALUES_R2.json)
    assert frozen["version"] == "values-r2" and frozen["sha256"] == "919e2c66ab9b219cd2d44b65b0b9e081870c12a8cae01cd49c3548d53d5de2fe"
    item = body["generationConfig"]["responseJsonSchema"]["properties"]["name"]
    assert list(item["properties"]) == item["required"] == ["printed", "written", "corrected", "value", "clear"]


# ---------------------------------------------------------------- the answers


def test_an_answer_gives_the_whole_values_and_what_was_not_clear():
    parsed = ai_correction.parse_values(_envelope(details(name=("  orven   kestral ", True), section=("B", False),
                                                          parent=("PARENT: MIRAVEL DONTE", True))))
    assert parsed == {"values": {"name": "ORVEN KESTRAL", "parent": "MIRAVEL DONTE"}, "unclear": ["section"], "found": 3}
    assert ai_correction.parse_values(_envelope(details())) == {"values": {}, "unclear": [], "found": 0}  # none of the five
    # A corrected detail without a value (a circle, a strike with nothing written) or a value too long: unclear.
    parsed = ai_correction.parse_values(_envelope(details(name=("", True), subject=("A" * 121, True))))
    assert parsed["values"] == {} and parsed["unclear"] == ["name", "subject"]


def test_an_answer_that_does_not_answer_every_detail_is_no_answer():
    """A part of an answer is no answer (the batch reads it again at once; then the columns stay blank, nothing named)."""
    full = details(name=("ORVEN KESTRAL", True))
    broken = [
        {k: v for k, v in full.items() if k != "parent"},  # a detail left out
        dict(full, **{"class": {"value": "8"}}),  # a detail without its true/false
        {"corrected": []},  # another form
    ]
    for payload in broken:
        with pytest.raises(HandwritingError, match="no corrected values"):
            ai_correction.parse_values(_envelope(payload))
    with pytest.raises(HandwritingError, match="no corrected values"):
        ai_correction.parse_values({"candidates": [{"content": {"parts": [{"text": "[]"}]}}]})
    with pytest.raises(HandwritingError, match="MAX_TOKENS"):
        ai_correction.parse_values({"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"name": {"corr'}]}}]})


def _text(text: str, reason: str = "STOP") -> Dict[str, Any]:
    return {"candidates": [{"finishReason": reason, "content": {"parts": [{"text": text}]}}]}


def test_an_answer_reads_the_same_with_or_without_ais_working():
    """values round 2: each detail's ``printed`` and ``written`` are AI's working, never taken. An answer without them (a
    values request of the build before, answered after the update) reads the same, and so does one where they hold
    anything else."""
    answer = details(name=("ORVEN KESTRAL", True), section=("B", False))
    expected = {"values": {"name": "ORVEN KESTRAL"}, "unclear": ["section"], "found": 2}
    assert ai_correction.parse_values(_envelope(answer)) == expected
    without = {d: {k: v for k, v in item.items() if k not in ("printed", "written")} for d, item in answer.items()}
    assert ai_correction.parse_values(_envelope(without)) == expected
    for odd in (None, 7, ["KESTRAL"], {"over": "the Y"}, "ORVEN over KORLAN"):
        changed = {d: dict(item, printed=odd, written=odd, note="AI's own") for d, item in answer.items()}
        assert ai_correction.parse_values(_envelope(changed)) == expected
    # A value that is a number is the same value written; a corrected detail without "clear" is not clear.
    assert ai_correction.parse_values(_envelope(dict(details(), **{"class": {"corrected": True, "value": 8, "clear": True}}))) == {
        "values": {"class": "8"}, "unclear": [], "found": 1}
    assert ai_correction.parse_values(_envelope(dict(details(), name={"corrected": True, "value": "ORVEN"}))) == {
        "values": {}, "unclear": ["name"], "found": 1}
    # An answer in a code block reads the same.
    fenced = _text("```json\n" + json.dumps(answer) + "\n```")
    assert ai_correction.parse_values(fenced) == expected


@pytest.mark.parametrize("envelope, words", [
    (_text('{"name": {"printed": "", "written": "ORV'), "unreadable answer"),  # cut, though Google said it had finished
    (_text('{"name": {"printed": "", "written": "ORV', "MAX_TOKENS"), "MAX_TOKENS"),  # cut at the output limit
    (_text(""), "unreadable answer"),
    (_text("ORVEN KESTRAL"), "unreadable answer"),  # words, not JSON
    ({"candidates": []}, "unreadable answer"),
    ({"candidates": [{"finishReason": "SAFETY"}]}, "unreadable answer"),
    (_text("null"), "no corrected values"),
    (_text(json.dumps(dict(details(), name="ORVEN KESTRAL"))), "no corrected values"),  # a detail that is not an answer
    (_text(json.dumps(dict(details(), name=dict(details()["name"], corrected="true")))), "no corrected values"),
    (_text(json.dumps({d: item for d, item in details().items() if d != "subject"})), "no corrected values"),  # a detail missing
    (_text(json.dumps({"name": details()["name"]})), "no corrected values"),  # a part of an answer
])
def test_a_bad_or_partial_answer_is_no_answer(envelope, words):
    """Nothing is laid from an answer that is not JSON, is cut, or does not say of every one of the five details whether
    it was corrected: the batch reads such a sheet again at once, and then the columns stay blank, nothing named."""
    with pytest.raises(HandwritingError, match=words):
        ai_correction.parse_values(envelope)


@pytest.mark.parametrize("flagged, verdict, values, expected_values, named, correction_1", [
    (True, {"state": "marked", "kind": "written", "values": {"name": "ORVEN KESTRAL"}, "unclear": ["class"], "valuesRead": True},
     None, ["ORVEN KESTRAL", ""], ["Class_Corrected"], True),
    (True, {"state": "marked", "kind": "note", "values": {}, "unclear": [], "valuesRead": True}, None, ["", ""], [], True),  # elsewhere
    (True, {"state": "marked", "kind": "written"}, None, ["", ""], [], True),  # values not read (no answer): blank, nothing named
    (True, {"state": "clean", "kind": "none", "values": {"name": "X"}}, None, ["", ""], [], False),  # AI said 0: never values
    (False, {"state": "marked", "values": {"name": "X"}}, None, ["", ""], [], False),  # never sent: the local check's 0
    (True, None, None, ["", ""], [], False),  # no AI: blank
])
def test_the_values_show_only_where_ais_verdict_made_the_correction_1(tmp_path, flagged, verdict, values, expected_values, named, correction_1):
    """One rule for Results, the finish's writer and every file (runstore.load_run, overlay): values only where AI's
    verdict made the Correction 1; an unclear detail: blank, named in Handwriting To Check, the sheet Needs review."""
    from src.generic import export, runstore
    from src.generic.overlay import iter_sheets

    out = _seed_values(tmp_path, local=[("clean", flagged)] + LOCAL[1:])
    rows = _rows(out)
    if verdict is not None:
        rows[0]["aiCorrection"] = verdict
    _write_rows(out, rows)
    summary, sheets = runstore.load_run(out)
    assert [sheets[0]["values"][c] for c in VALUE_COLUMNS] == expected_values
    assert [item["col"] for item in sheets[0]["issues"] if item["code"] == "cr_unclear"] == named
    assert sheets[0]["status"] == ("review" if named else "ok")
    assert "Name_Corrected" in summary["handwritingColumns"] and "Class_Corrected" in summary["handwritingColumns"]
    streamed = next(iter(iter_sheets(out)))
    assert [streamed["values"][c] for c in VALUE_COLUMNS] == expected_values and streamed["issues"] == sheets[0]["issues"]
    export.build_outputs(out, formats=["csv"])
    first = _csv(out)[0]
    assert [first[c] for c in VALUE_COLUMNS] == expected_values
    assert first["Correction"] == ("1" if correction_1 else "0")
    assert first["Handwriting To Check"] == ", ".join(named)


def test_a_reviewer_corrects_a_value_like_any_other(tmp_path):
    from src.generic import runstore

    out = _seed_values(tmp_path)
    rows = _rows(out)
    rows[0]["aiCorrection"] = {"state": "marked", "kind": "written", "values": {}, "unclear": ["name"], "valuesRead": True}
    _write_rows(out, rows)
    runstore.save_edit(out, "S0.jpg", {"Name_Corrected": "ORVEN KESTRAL"})
    sheet = runstore.load_run(out)[1][0]
    assert sheet["values"]["Name_Corrected"] == "ORVEN KESTRAL" and not [i for i in sheet["issues"] if i["code"] == "cr_unclear"]


# ---------------------------------------------------------------- packing and merging


def test_the_values_requests_are_made_from_the_packed_verdicts_for_the_marked_sheets_only(tmp_path):
    out = _seed_values(tmp_path)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    assert manifest["valueColumns"] == {"name": "Name_Corrected", "class": "Class_Corrected"}
    verdicts = {json.loads(raw)["key"]: json.loads(raw)["request"]
                for part in manifest["parts"] if part.get("kind") == "correction" for raw in (batch_dir / part["file"]).read_text(encoding="utf-8").splitlines()}
    new = ai_batch.pack_values(batch_dir, manifest, ["s0c", "s3c"])
    assert [part["kind"] for part in new] == ["correction-values"] and new[0]["sheets"] == 2
    lines = {json.loads(raw)["key"]: json.loads(raw)["request"] for raw in (batch_dir / new[0]["file"]).read_text(encoding="utf-8").splitlines()}
    assert sorted(lines) == ["s0v", "s3v"]
    for key in ("s0", "s3"):
        assert lines[f"{key}v"] == ai_correction.values_request_from(verdicts[f"{key}c"])
    saved = json.loads((batch_dir / ai_batch.MANIFEST_FILE).read_text(encoding="utf-8"))
    assert saved["values"] == 2 and saved["sheets"]["s0v"]["kind"] == "correction-values" and saved["parts"][-1] == new[0]
    assert ai_batch.pack_values(batch_dir, saved, ["s0c", "s3c"]) == []  # once only
    # A batch whose template names no value column asks for none (as before ADR-068).
    plain = _seed(tmp_path / "plain")
    plain_manifest = _pack(plain, tmp_path / "plain" / "batch")
    assert "valueColumns" not in plain_manifest and ai_batch.pack_values(tmp_path / "plain" / "batch", plain_manifest, ["s0c"]) == []


def test_the_contact_requests_stay_byte_for_byte_with_value_columns_in_the_template(tmp_path):
    """tests/fixtures/ai_correction_contact_lines.json (int-250's contact lines): unchanged by the value columns."""
    import hashlib

    fixture = json.loads((FIXTURES / "ai_correction_contact_lines.json").read_text(encoding="utf-8"))
    out = _seed_values(tmp_path)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    lines = {}
    for part in manifest["parts"]:
        if part.get("kind") is None:
            for raw in (batch_dir / part["file"]).read_text(encoding="utf-8").splitlines():
                lines[json.loads(raw)["key"]] = raw
    assert {key: hashlib.sha256(line.encode("utf-8")).hexdigest() for key, line in sorted(lines.items())} == fixture["lines"]


def test_values_go_in_only_beside_a_verdict_marked(tmp_path):
    out = _seed_values(tmp_path)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    read = {"s0c": ({"state": "marked", "kind": "written"}, []), "s1c": ({"state": "clean", "kind": "none"}, [])}
    merged = ai_batch.merge_answers(out, manifest, read, whole_record=True)
    assert merged["markedKeys"] == ["s0c"]
    ai_batch.pack_values(batch_dir, manifest, ["s0c", "s1c"])  # s1c is not marked: asked anyway here, never laid
    manifest = json.loads((batch_dir / ai_batch.MANIFEST_FILE).read_text(encoding="utf-8"))
    answers = {"s0v": {"envelope": _envelope(details(name=("ORVEN KESTRAL", True), **{"class": ("8", False)}))},
               "s1v": {"envelope": _envelope(details(name=("NOT SHOWN", True)))}}
    read, missing, _tokens = ai_batch.parse_answers(manifest, ["s0v", "s1v"], answers)
    assert not missing
    merged = ai_batch.merge_answers(out, manifest, read, whole_record=True)
    assert merged["valueSheets"] == 1 and merged["byKey"] == {"s0v": 1, "s1v": -1} and merged["valuesUnclearKeys"] == ["s0v"]
    rows = _rows(out)
    assert rows[0]["aiCorrection"] == {"state": "marked", "kind": "written", "values": {"name": "ORVEN KESTRAL"}, "unclear": ["class"], "valuesRead": True}
    assert rows[1]["aiCorrection"] == {"state": "clean", "kind": "none"}
    # The verdict laid over again (a stop before it was noted) keeps the values read for it.
    ai_batch.merge_answers(out, manifest, {"s0c": ({"state": "marked", "kind": "written"}, [])}, whole_record=True)
    assert _rows(out)[0]["aiCorrection"]["values"] == {"name": "ORVEN KESTRAL"}


def test_a_detail_the_verdict_names_but_the_values_request_does_not_read_is_named():
    """The verdict says the correction concerns the name and the school; the values request reads the class only: the
    name is named (not lost silently), the school has no column, the class is shown."""
    row = {"aiCorrection": {"state": "marked", "kind": "written", "fields": ["name", "school"]}}
    assert ai_correction.lay_values(row, {"values": {"class": "8"}, "unclear": [], "found": 1})
    assert row["aiCorrection"] == {"state": "marked", "kind": "written", "fields": ["name", "school"], "values": {"class": "8"},
                                   "unclear": ["name"], "unclearByVerdict": ["name"], "valuesRead": True}
    row = {"aiCorrection": {"state": "marked", "kind": "written", "fields": ["name"]}}
    ai_correction.lay_values(row, {"values": {"name": "ORVEN KESTRAL"}, "unclear": [], "found": 1})
    assert row["aiCorrection"]["unclear"] == [] and "unclearByVerdict" not in row["aiCorrection"]
    assert not ai_correction.lay_values({"aiCorrection": {"state": "clean", "kind": "none"}}, {"values": {"name": "X"}, "unclear": [], "found": 1})


# ---------------------------------------------------------------- the whole way, through the agent

PACK_WORKER = r"""
import pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template, batch_dir, record = map(pathlib.Path, sys.argv[1:6])
engine = sys.argv[6]

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        pass
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

handwriting._Aligner = Aligner
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine=engine, batch_dir=batch_dir, record_path=record)
"""


@pytest.fixture()
def pack_worker(monkeypatch):
    """The packing worker (both engines: a Google batch, or the windows only), the contact pictures made here."""
    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] not in ("ai-batch", "ai-batch-checks"):
            return real_popen(command, *args, **kwargs)
        return real_popen([
            sys.executable, "-c", PACK_WORKER, command[command.index("-i") + 1], command[command.index("--outputDir") + 1],
            command[command.index("--template") + 1], command[command.index("--aiBatchDir") + 1], command[command.index("--hwRecord") + 1],
            command[command.index("--hwEngine") + 1],
        ], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


def test_a_google_batch_asks_the_values_of_the_marked_sheets_in_a_second_round(client, tmp_path, google, now_requests, pack_worker):
    """The verdicts first (the measured request); the sheets AI marked then get a values request in a second Google
    batch; the batch and its clock end, and the files are written, only when those answers are in."""
    out = _seed_values(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES, "s1c": NO, "s3c": dict(YES, kind="filled"),
                      "s0v": details(name=("ORVEN KESTRAL", True)), "s3v": details(**{"class": ("8", False)}),
                      **CONTACT_ANSWERS}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("waiting",), check=True)
    assert batch["values"] == 0 and batch["stages"]["values"]["waiting"] is True
    google.finished = True
    batch = _until_true(client, run, lambda b: b["stages"]["checks"]["in"] == 3 and b["stages"].get("values", {}).get("total") == 2, check=True)
    assert batch["state"] != "done" and not batch["filesWritten"]  # the second round is still to come
    batch = _until(client, run, ("done",), check=True)
    keys = sorted(google.keys_seen)
    assert keys == ["s0", "s0c", "s0v", "s1", "s1c", "s2", "s3", "s3c", "s3v"]  # values only for the marked s0 and s3
    assert len(google.batches) == 3  # contact, windows, values
    assert batch["stages"]["values"] == {"total": 2, "sent": 2, "read": 2, "in": 2, "waiting": False}
    result = batch["result"]
    assert result["checksMarked"] == 2 and result["valueSheets"] == 2 and result["valuesUnclear"] == 1 and result["valuesNone"] == 0
    rows = {row["File"]: row for row in _csv(out)}
    assert [rows[f"S{i}.jpg"]["Correction"] for i in range(4)] == ["1", "0", "0", "1"]  # AI's verdicts, as before ADR-068
    assert [rows["S0.jpg"][c] for c in VALUE_COLUMNS] == ["ORVEN KESTRAL", ""]
    # s3: the class not read for sure, and the name its verdict says the correction concerns given no value: both named
    assert [rows["S3.jpg"][c] for c in VALUE_COLUMNS] == ["", ""] and rows["S3.jpg"]["Handwriting To Check"] == "Name_Corrected, Class_Corrected"
    record = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiBatch"]
    assert record["correctionValues"] == 2 and record["correctionValuesNone"] == 0 and record["correctionValuesUnclear"] == 1
    # the cost holds the values requests' tokens (the stand-in: 100 in, 10 out a request; 4 contact + 3 windows + 2 values)
    assert result["tokens"]["batchIn"] == 900


def test_values_google_gives_no_answer_for_are_read_now_and_else_name_the_verdicts_details(client, tmp_path, google, now_requests, pack_worker):
    """Values Google fails are read at once; when that fails too, the verdicts stand, the columns stay blank and the
    details AI's verdict named are named in Handwriting To Check (ADR-068 decision 10, WP-REL's review of 2.6.0: before,
    nothing was named)."""
    out = _seed_values(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES, "s3c": YES, **CONTACT_ANSWERS}
    google.fail = ["s0v", "s3v"]
    calls, answers = now_requests
    answers["all"] = {"name": {"value": "BROKEN"}}  # read now: still no answer
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["valuesFailed"] == 2 and "valueSheets" not in batch["result"] or batch["result"].get("valueSheets") == 0
    rows = _csv(out)
    assert [row["Correction"] for row in rows] == ["1", "1", "0", "1"]  # the verdicts stand (S1: no verdict, the local check)
    assert all(row[c] == "" for row in rows for c in VALUE_COLUMNS)
    assert [row["Handwriting To Check"] for row in rows] == ["Name_Corrected", "", "", "Name_Corrected"]  # YES names the name
    assert batch["result"]["valuesNotRead"] == 2
    record = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiBatch"]
    assert record["correctionValuesNotRead"] == 2
    verdict = next(row for row in _rows(out) if row["path"].endswith("S0.jpg"))["aiCorrection"]
    assert verdict["valuesRead"] is False and verdict["unclear"] == ["name"] and verdict["values"] == {}


def test_a_batch_cancelled_between_its_two_rounds_names_the_verdicts_details(client, tmp_path, google, now_requests, pack_worker, monkeypatch):
    """Cancelled after the verdicts are in, before the values round is sent: no values request goes; the marked sheets
    keep Correction 1, their columns blank, the details their verdict named named in Handwriting To Check."""
    import agent.ai_batches as batches

    out = _seed_values(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES, "s1c": NO, "s3c": YES, **CONTACT_ANSWERS}
    real_values_round = batches.AiBatches._values_round

    def cancel_before_values(self, folder, state, manifest):
        if any(p.get("kind") == "correction" and p.get("step") == "merged" and not p.get("valuesPacked") for p in state.get("parts") or []):
            state["cancelRequested"] = True  # as the cancel mark makes it, at the very moment the second round would start
            batches.cancel_path(folder).write_text("cancelled in the test", encoding="utf-8")
        return real_values_round(self, folder, state, manifest)

    monkeypatch.setattr(batches.AiBatches, "_values_round", cancel_before_values)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished = True
    batch = _until(client, run, ("cancelled",), check=True)
    assert not [key for key in google.keys_seen if key.endswith("v")]  # no values request was sent
    rows = {row["File"]: row for row in _csv(out)}
    assert [rows[f"S{i}.jpg"]["Correction"] for i in range(4)] == ["1", "0", "0", "1"]
    assert all(rows[f"S{i}.jpg"][c] == "" for i in range(4) for c in VALUE_COLUMNS)
    assert [rows[f"S{i}.jpg"]["Handwriting To Check"] for i in range(4)] == ["Name_Corrected", "", "", "Name_Corrected"]
    assert batch["result"]["valuesNotRead"] == 2


def test_no_answer_never_replaces_values_that_were_read():
    """``VALUES_NOT_READ`` names the verdict's details only where nothing was read; values read stay as they are."""
    read = {"aiCorrection": {"state": "marked", "kind": "written", "fields": ["name", "school"]}}
    assert ai_correction.lay_values(read, {"values": {"name": "ORVEN KESTRAL"}, "unclear": [], "found": 1})
    assert ai_correction.lay_values(read, ai_correction.VALUES_NOT_READ) is False
    assert read["aiCorrection"]["values"] == {"name": "ORVEN KESTRAL"} and read["aiCorrection"]["valuesRead"] is True
    missing = {"aiCorrection": {"state": "marked", "kind": "written", "fields": ["name", "school"]}}
    assert ai_correction.lay_values(missing, ai_correction.VALUES_NOT_READ)
    assert missing["aiCorrection"] == {"state": "marked", "kind": "written", "fields": ["name", "school"], "values": {}, "unclear": ["name"],
                                       "unclearByVerdict": ["name"], "valuesRead": False}
    assert ai_correction.lay_values({"aiCorrection": {"state": "clean", "kind": "none"}}, ai_correction.VALUES_NOT_READ) is False


def test_a_run_read_with_ai_while_reading_checks_its_windows_at_once_then_their_values(client, tmp_path, google, now_requests, pack_worker):
    """ADR-068, "During the reading": no Google batch at all; the windows only (the boxes were read already), their
    verdicts read at once, then the values of the marked sheets at once; the files written when those are in."""
    out = _seed_values(tmp_path)
    run = _open(client, out)
    calls, answers = now_requests
    answers["all"] = dict(YES, **details(name=("ORVEN KESTRAL", True)))
    state = client.app.state.ai_batches.start(Path(run), ["csv"], 2, "process", mode="now")
    assert state["state"] == "packing"
    batch = _until(client, run, ("done",), check=True)
    assert google.batches == {} and google.keys_seen == []  # nothing went to Google's batch service
    assert batch["mode"] == "now" and batch["sheets"] == 0 and batch["result"]["checksNow"] == 3 and batch["result"]["valuesNow"] == 3
    assert sorted(len(call["keys"]) for call in calls) == [3, 3, 3, 5, 5, 5]  # 3 verdicts (kind, correction, fields), then 3 values
    rows = _csv(out)
    assert [row["Correction"] for row in rows] == ["1", "1", "0", "1"]
    assert [row["Name_Corrected"] for row in rows] == ["ORVEN KESTRAL", "ORVEN KESTRAL", "", "ORVEN KESTRAL"]


def test_a_batch_stopped_between_the_two_rounds_goes_on_at_the_next_start(tmp_path, now_requests, pack_worker, monkeypatch):
    """The verdicts are in and laid over when CRATOR stops before the values round is sent: at the next start the values
    requests are made (once) from the verdict requests kept for them and sent; nothing is sent or paid twice."""
    import agent.ai_batches as batches
    from src.generic import gemini_batch

    fake = FakeGoogle()
    monkeypatch.setattr(gemini_batch, "API_BASE", f"http://127.0.0.1:{fake.port}")
    monkeypatch.setattr(batches, "CHECK_EVERY", 3600.0)
    monkeypatch.setattr(batches, "TICK", 0.05)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent-anywhere")
    from agent.app import create_app

    out = _seed_values(tmp_path)
    fake.answers = {"s0c": YES, "s1c": NO, "s3c": YES, "s0v": details(name=("ORVEN KESTRAL", True)), "s3v": details()}
    real_values_round = batches.AiBatches._values_round
    stopped = {"once": False}

    def stop_before_values(self, folder, state, manifest):  # the agent stops right after the verdicts are merged
        if not stopped["once"] and any(p.get("kind") == "correction" and p.get("step") == "merged" for p in state.get("parts") or []):
            stopped["once"] = True
            self._stop.set()
            return None
        return real_values_round(self, folder, state, manifest)

    monkeypatch.setattr(batches.AiBatches, "_values_round", stop_before_values)
    try:
        with TestClient(create_app()) as client:
            run = _open(client, out)
            assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
            _until(client, run, ("waiting",), check=True)
            fake.finished = True
            _until_true(client, run, lambda b: stopped["once"], check=True)
        state = json.loads((out / ".crator" / "ai-batch" / "state.json").read_text(encoding="utf-8"))
        windows = next(p for p in state["parts"] if p.get("kind") == "correction")
        assert windows["step"] == "merged" and not windows.get("valuesPacked")
        assert (out / ".crator" / "ai-batch" / state["id"] / windows["file"]).is_file()  # kept for the values round
        with TestClient(create_app()) as client:  # CRATOR starts again
            batch = _until(client, run, ("done",), check=True)
        assert len(fake.batches) == 3 and sorted(k for k in fake.keys_seen if k.endswith("v")) == ["s0v", "s3v"]
        assert batch["result"]["valueSheets"] == 2 and batch["result"]["valuesNone"] == 1
        assert [row["Name_Corrected"] for row in _csv(out)] == ["ORVEN KESTRAL", "", "", ""]
    finally:
        fake.close()


# ---------------------------------------------------------------- reading the handwriting again keeps AI's verdict


@pytest.mark.parametrize("again", [True, False])
def test_reading_the_handwriting_again_keeps_ais_verdict_and_values(tmp_path, again):
    """2.5.1 dropped AI's verdict when a batch's handwriting was read again: (a) Read handwriting again (every sheet,
    either reader) and (b) Retry/Continue of a sheet whose earlier row failed; the Correction then silently fell back to
    the local check's. Both keep it now (``handwriting.carried_values``)."""
    from src.generic import export, handwriting, runstore

    out = _seed_values(tmp_path)
    rows = _rows(out)
    rows[0]["aiCorrection"] = {"state": "marked", "kind": "written", "values": {"name": "ORVEN KESTRAL"}, "unclear": [], "valuesRead": True}
    rows[1]["aiCorrection"] = {"state": "clean", "kind": "none"}
    if not again:
        rows[0]["error"] = "The AI reader failed on this sheet"  # (b): its row failed, AI's verdict on it
    _write_rows(out, rows)
    export.build_outputs(out, formats=["csv"])
    assert [row["Correction"] for row in _csv(out)] == ["1", "0", "0", "0"]

    class Aligner:
        """The straightening the run recorded is reused; the boxes' pictures are made here."""
        page_dimensions = PAGE

        def __init__(self, snapshot_path, template_dir, document, resource_config):
            pass

        def zone_crops(self, image, matrix, zones):
            return [np.full((20, 80), 240, np.uint8) for _ in zones]

        def crops(self, path, zones):
            return self.zone_crops(None, None, zones)

    class Extractor:
        """AI reading the contact box again (the same values)."""

        def extract(self, crops):
            return dict(READINGS[0]), []

    record = out / ".crator"
    from src.generic.handwriting import CHECKPOINT_FILE

    if not again:  # Retry: the rows read before are the checkpoint; only the failed sheet is read again
        (record / CHECKPOINT_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    from unittest import mock

    with mock.patch.object(handwriting, "_Aligner", Aligner):
        handwriting.run_handwriting_extraction(tmp_path / "inputs", record, record / "template" / "template.json", info_threads=1,
                                               extractor=Extractor(), engine="template", record_path=record / "sheets.jsonl")
    after = _rows(out)
    assert not after[0].get("error")  # read again, this time well
    assert after[0]["aiCorrection"]["values"] == {"name": "ORVEN KESTRAL"} and after[1]["aiCorrection"]["state"] == "clean"
    export.build_outputs(out, formats=["csv"])
    assert [row["Correction"] for row in _csv(out)] == ["1", "0", "0", "0"]  # 2.5.1: ["0", "1", "0", "0"] (the local check's)
    assert _csv(out)[0]["Name_Corrected"] == "ORVEN KESTRAL"
    assert [sheet.get("correctionBy") for sheet in runstore.load_run(out)[1]] == ["ai", "ai", None, None]
