"""AI's verdict on the correction window (SilverZone, ADR-066).

The owner, 23 November 2026, after the clean test: a sheet's Correction is Gemini's verdict on its printed-details
window for the sheets the local finder sends (a mark of the size floor in the window), 0 for the others, and the local
check's own answer when no AI is used or Google gives no answer. The window goes in a request of its own, the one
measured on the clean test byte for byte; the contact box's request stays exactly as it was.

Google is a local stand-in here (test_ai_batch.FakeGoogle): no request leaves this computer.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.generic import ai_batch, ai_correction, correction
from src.generic.fields import normalize_crator
from src.generic.handwriting import HandwritingError
from src.generic.printed_check import page_crop
from ai_correction_seed import CONTACT, LOCAL, NO, PAGE, READINGS, WINDOW, YES, _page, _pack, _seed
from test_ai_batch import (  # noqa: F401  (fixtures: the stand-in Google, the agent, the packing worker)
    BAND, ORIGIN, FakeGoogle, _envelope, _open, _until, _until_true, _values, client, google,
    now_requests,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# The packing worker of test_ai_batch with the run's record given, as the agent gives it (--hwRecord): the windows are
# cut with the straightening recorded there; the contact box's pictures are made here as in test_ai_batch.
PACK_WORKER = r"""
import pathlib, sys
import numpy as np
from src.generic import handwriting

input_dir, output_dir, template, batch_dir, record = map(pathlib.Path, sys.argv[1:6])

class Aligner:
    def __init__(self, snapshot_path, template_dir, document, resource_config):
        pass
    def crops(self, path, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]
    def zone_crops(self, image, matrix, zones):
        return self.crops(None, zones)

handwriting._Aligner = Aligner
handwriting.run_handwriting_extraction(input_dir, output_dir, template, info_threads=1, engine="ai-batch", batch_dir=batch_dir, record_path=record)
"""


@pytest.fixture()
def pack_worker(monkeypatch):
    import subprocess
    import sys

    real_popen = subprocess.Popen

    def popen(command, *args, **kwargs):
        if "--handwritingOnly" not in command or command[command.index("--hwEngine") + 1] != "ai-batch":
            return real_popen(command, *args, **kwargs)
        return real_popen([
            sys.executable, "-c", PACK_WORKER, command[command.index("-i") + 1], command[command.index("--outputDir") + 1],
            command[command.index("--template") + 1], command[command.index("--aiBatchDir") + 1], command[command.index("--hwRecord") + 1],
        ], *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)


def _lines(batch_dir: Path, manifest: Dict[str, Any], kind=None) -> Dict[str, str]:
    lines = {}
    for part in manifest["parts"]:
        if part.get("kind") != kind:
            continue
        for raw in (batch_dir / part["file"]).read_text(encoding="utf-8").splitlines():
            lines[json.loads(raw)["key"]] = raw
    return lines


def _correction_column(out: Path) -> List[str]:
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        return [row["Correction"] for row in csv.DictReader(handle)]


# ---------------------------------------------------------------- the request and the answer


def test_the_request_is_the_one_measured_on_the_clean_test_byte_for_byte():
    """WP-AI's frozen prompt v3 and settings (tests/fixtures/ai_correction_v3.json, the request measured once on the
    owner's clean test): the same text, answer form, temperature, thinking and output cap; the picture a JPEG of
    quality 88 of the window as cut."""
    frozen = json.loads((FIXTURES / "ai_correction_v3.json").read_text(encoding="utf-8"))
    picture = page_crop(_page(1), np.eye(3), WINDOW["rect"])
    body = ai_correction.request(picture)
    expected = json.loads(json.dumps(frozen["request"]))
    ok, encoded = cv2.imencode(".jpg", picture, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    assert ok
    expected["contents"][0]["parts"][1]["inlineData"]["data"] = base64.b64encode(encoded.tobytes()).decode("ascii")
    assert json.dumps(body, separators=(",", ":"), ensure_ascii=False) == json.dumps(expected, separators=(",", ":"), ensure_ascii=False)
    assert frozen["model"] == "gemini-3.1-flash-lite" and frozen["jpegQuality"] == ai_correction.JPEG_QUALITY == 88
    assert frozen["window"] == WINDOW["rect"]
    from src.generic.handwriting import GEMINI_MODEL

    assert GEMINI_MODEL == frozen["model"]  # the batch's model is the one measured


@pytest.mark.parametrize("payload, expected", [
    (YES, {"state": "marked", "kind": "written", "fields": ["name"]}),  # the details it concerns kept (ADR-068)
    (NO, {"state": "clean", "kind": "none"}),
    ({"kind": "strike", "correction": True, "fields": []}, {"state": "marked", "kind": "strike"}),
    ({"kind": "note", "correction": True, "fields": ["other", "nonsense"]}, {"state": "marked", "kind": "note", "fields": ["other"]}),
    ({"kind": "something else", "correction": False, "fields": ["name"]}, {"state": "clean", "kind": ""}),
])
def test_an_answer_gives_the_verdict(payload, expected):
    assert ai_correction.parse(_envelope(payload)) == expected


def test_an_answer_without_a_verdict_is_no_answer():
    fenced = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"thought": True, "text": "thinking"},
                                                                           {"text": "```json\n" + json.dumps(YES) + "\n```"}]}}]}
    assert ai_correction.parse(fenced) == {"state": "marked", "kind": "written", "fields": ["name"]}  # a thought part is not the answer
    for envelope, words in (
        (_envelope({"kind": "written", "correction": "", "fields": []}), "no verdict"),
        ({"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"kind": "wri'}]}}]}, "MAX_TOKENS"),
        ({"candidates": []}, "unreadable"),
        ({}, "unreadable"),
    ):
        with pytest.raises(HandwritingError, match=words):
            ai_correction.parse(envelope)


def test_only_a_correction_window_set_check_with_ai_is_sent():
    """Stored only when on; a printed-details zone of a template made before (a legacy window) never is: the prompt is
    written for the correction window."""
    meta = normalize_crator({"zones": [BAND, WINDOW]}, PAGE)
    assert meta["zones"][1]["ai"] is True and ai_correction.ai_window(meta)["name"] == "Printed details"
    off = normalize_crator({"zones": [BAND, dict(WINDOW, ai=False)]}, PAGE)
    assert "ai" not in off["zones"][1] and ai_correction.ai_window(off) is None
    assert ai_correction.ai_window(normalize_crator({"zones": [BAND, {k: v for k, v in WINDOW.items() if k != "ai"}]}, PAGE)) is None
    legacy = {"id": "z_old", "kind": "handwriting", "name": "Printed", "engine": "local", "printed": True, "rect": [0, 86, 1290, 378], "ai": True,
              "outputs": [{"name": "Name_Printed", "rect": [20, 200, 640, 50]}]}
    assert ai_correction.ai_window({"zones": [legacy]}) is None
    assert ai_correction.ai_window(None) is None


def test_which_sheets_are_sent():
    """The finder's own verdict decides (any mark of the size floor), on a sheet the check ran on, not verified and
    not an error."""
    asked = ai_correction.asked
    assert asked({"printedCheck": "clean", "printedFlag": True}) and asked({"printedCheck": "marked", "printedFlag": True})
    assert not asked({"printedCheck": "clean", "printedFlag": False})
    assert not asked({"printedCheck": "marked"})  # read before ADR-066: no finder verdict recorded
    assert not asked({"printedCheck": "unchecked"})
    assert not asked({"printedCheck": "clean", "printedFlag": True, "verified": True})
    assert not asked({"printedCheck": "clean", "printedFlag": True, "status": "error"})


def _windows() -> List[np.ndarray]:
    """Windows with nothing, a blue pen line, a black scrawl, a speck, a pencil trace, a tick."""
    base = page_crop(_page(0), np.eye(3), WINDOW["rect"])
    found = [base.copy()]
    pen = base.copy()
    cv2.line(pen, (400, 214), (700, 226), (200, 80, 30), 3)
    found.append(pen)
    scrawl = base.copy()
    cv2.putText(scrawl, "Rk", (760, 150), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.3, (30, 30, 30), 2, cv2.LINE_AA)
    found.append(scrawl)
    speck = base.copy()
    cv2.circle(speck, (900, 300), 2, (40, 40, 40), -1)
    found.append(speck)
    pencil = base.copy()
    cv2.line(pencil, (300, 80), (520, 70), (175, 175, 175), 2)
    found.append(pencil)
    tick = base.copy()
    cv2.line(tick, (1000, 150), (1012, 165), (30, 30, 30), 2)
    cv2.line(tick, (1012, 165), (1040, 120), (30, 30, 30), 2)
    found.append(tick)
    return found


def test_one_finder_pass_gives_the_checks_verdict_and_the_finders_own():
    """``correction_verdicts`` (one pass, ADR-066) equals the detector's ``marks`` under its policy and under "P1"; a
    sheet the check marks is always one the finder flags (so an unflagged sheet's Correction is 0 with or without AI)."""
    from src.generic import correction_marks as finder

    rects = [[box["rect"][0] - WINDOW["rect"][0], box["rect"][1] - WINDOW["rect"][1], box["rect"][2], box["rect"][3]] for box in WINDOW["printBoxes"]]
    reference = page_crop(_page(0), np.eye(3), WINDOW["rect"])
    prepared = correction.correction_prepare(reference, reference.shape[:2], rects)
    seen = set()
    for crop in _windows():
        for ignore in ([], [[1000, 20, 260, 60]]):
            marked, flagged = correction.correction_verdicts(crop, rects, ignore, None, prepared)
            assert marked == finder.marks(crop, rects, ignore, reference, None, policy=correction.POLICY)["marked"]
            assert flagged == finder.marks(crop, rects, ignore, reference, None, policy="P1")["marked"]
            assert flagged or not marked
            seen.add((marked, flagged))
    assert (False, False) in seen and (True, True) in seen  # the windows cover both ends


@pytest.mark.parametrize("local, flagged, ai, expected, by_ai", [
    ("clean", True, {"state": "marked", "kind": "written"}, "marked", True),  # AI's verdict decides
    ("marked", True, {"state": "clean", "kind": "none"}, "clean", True),
    ("marked", True, None, "marked", False),  # no answer of AI (no AI in the run, Google gave none): the local check's
    ("clean", True, None, "clean", False),
    ("clean", False, None, "clean", False),  # not sent: the local check's (clean: it found nothing either)
    ("clean", False, {"state": "marked", "kind": "note"}, "clean", False),  # never sent, so never AI's
    ("clean", None, {"state": "marked", "kind": "note"}, "clean", False),  # read before ADR-066
    ("unchecked", None, None, "unchecked", False),  # the check could not run: blank
    ("clean", True, {"state": "maybe"}, "clean", False),
])
def test_the_correction_column_takes_ais_verdict_where_it_answered(local, flagged, ai, expected, by_ai):
    row = {"printedCheck": local, **({"printedFlag": flagged} if flagged is not None else {})}
    written = {"values": {}, **({"aiCorrection": ai} if ai is not None else {})}
    assert correction.sheet_state(row, written, [], True, {}) == expected
    assert (correction.ai_state(row, written) is not None) == by_ai


# ---------------------------------------------------------------- packing


def test_the_flagged_sheets_windows_are_packed_in_parts_of_their_own(tmp_path):
    """One request per sheet the finder sent (not verified, not an error), its window cut from the scan in colour with
    the run's straightening; parts of their own, after the contact box's."""
    readings = READINGS + [dict(READINGS[0]), dict(READINGS[1])]
    local = LOCAL + [("clean", True), ("marked", True)]
    out = _seed(tmp_path, readings=readings, local=local)
    from src.generic import runstore

    rows = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    rows[5]["status"] = "error"
    (out / ".crator" / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    runstore.save_edit(out, "S4.jpg", verified=True)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    checks = {key: entry for key, entry in manifest["sheets"].items() if entry.get("kind") == "correction"}
    assert sorted(checks) == ["s0c", "s1c", "s3c"] and manifest["checks"] == 3 and manifest["checksNotSent"] == 0
    assert [part.get("kind") for part in manifest["parts"]] == [None, "correction"]
    assert manifest["total"] == 4 and manifest["notSent"] == 0  # the contact box: neither the verified sheet nor the error, as before
    lines = _lines(batch_dir, manifest, "correction")
    for key in checks:
        index = int(key[1:-1])
        picture = page_crop(cv2.imread(str(tmp_path / "inputs" / f"S{index}.jpg"), cv2.IMREAD_COLOR), np.eye(3), WINDOW["rect"])
        assert lines[key] == json.dumps({"key": key, "request": ai_correction.request(picture)}, separators=(",", ":"), ensure_ascii=False)
    # The bodies are found again for a reading now (Google did not answer): the same request.
    bodies = ai_batch.request_bodies(batch_dir, manifest, ["s1c"])
    assert bodies["s1c"] == json.dumps(json.loads(lines["s1c"])["request"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def test_the_contact_box_requests_are_byte_for_byte_those_of_int_250(tmp_path):
    """tests/fixtures/ai_correction_contact_lines.json: the contact parts' lines packed by int-250 (dede340, before this
    package) for this very batch, as sha256 of each line; with the window set to AI they are the same."""
    fixture = json.loads((FIXTURES / "ai_correction_contact_lines.json").read_text(encoding="utf-8"))
    out = _seed(tmp_path)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    lines = _lines(batch_dir, manifest)
    assert {key: hashlib.sha256(line.encode("utf-8")).hexdigest() for key, line in sorted(lines.items())} == fixture["lines"]
    assert len(_lines(batch_dir, manifest, "correction")) == 3
    entries = {key: {k: v for k, v in entry.items() if k not in ("fingerprint", "part", "path")} for key, entry in manifest["sheets"].items() if not key.endswith("c")}
    assert entries == fixture["entries"]


def test_an_upside_down_sheets_window_is_cut_upright(tmp_path):
    """The run's matrix holds the turn (ADR-063): the window sent is the upright one."""
    out = _seed(tmp_path, turned=(1,), suffix=".png")
    manifest = _pack(out, tmp_path / "batch")
    sent = json.loads(_lines(tmp_path / "batch", manifest, "correction")["s1c"])["request"]
    upright = page_crop(_page(1), np.eye(3), WINDOW["rect"])
    assert sent == ai_correction.request(upright)


def test_without_a_window_set_to_ai_or_a_finder_verdict_nothing_more_is_sent(tmp_path):
    """Old batches and templates: a window not set to AI, or a run recorded before ADR-066 (no finder verdict): the
    batch is what it was, no correction request, no "checks" in its list."""
    for name, kwargs in (("off", {"window": dict(WINDOW, ai=False)}), ("before", {"flag": False}), ("none", {"window": None})):
        out = _seed(tmp_path / name, **kwargs)
        manifest = _pack(out, tmp_path / name / "batch")
        assert "checks" not in manifest and all("kind" not in part for part in manifest["parts"])
        assert sorted(manifest["sheets"]) == ["s0", "s1", "s2", "s3"]


def test_a_scan_replaced_since_it_was_read_is_not_sent(tmp_path):
    out = _seed(tmp_path)
    scan = tmp_path / "inputs" / "S0.jpg"
    cv2.imwrite(str(scan), cv2.flip(_page(0), 1))  # another picture at the sheet's place
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["checksNotSent"] >= 1 and "part" not in manifest["sheets"]["s0c"]


# ---------------------------------------------------------------- answers laid over, the Correction column


def test_answers_are_laid_over_with_the_contact_answers_in_one_write(tmp_path):
    out = _seed(tmp_path)
    batch_dir = tmp_path / "batch"
    manifest = _pack(out, batch_dir)
    answers = {"s0": {"envelope": _envelope({"parent_name": "AI ZERO", "mobile_number": "", "email_id": ""})},
               "s0c": {"envelope": _envelope(YES)}, "s1c": {"envelope": _envelope(NO)},
               "s3c": {"error": "Google could not answer this sheet (500): internal"}}
    keys = list(manifest["sheets"])
    read, missing, tokens = ai_batch.parse_answers(manifest, keys, answers)
    assert read["s0c"] == ({"state": "marked", "kind": "written", "fields": ["name"]}, []) and read["s1c"] == ({"state": "clean", "kind": "none"}, [])
    assert set(missing) == {"s1", "s2", "s3", "s3c"} and tokens == {"in": 300, "out": 30}
    merged = ai_batch.merge_answers(out, manifest, read, whole_record=True)
    assert merged["sheets"] == 1 and merged["checks"] == 2 and merged["markedKeys"] == ["s0c"]
    part = next(part for part in manifest["parts"] if part.get("kind") == "correction")
    assert ai_batch.part_counts(merged, ai_batch.part_keys(manifest, part["part"])) == {"sheets": 2, "values": 2, "skipped": 0, "marked": 1,
                                                                                         "markedKeys": ["s0c"]}  # their values are asked next (ADR-068)
    rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0]["values"]["Parent_Name"] == "AI ZERO" and rows[0]["aiCorrection"] == {"state": "marked", "kind": "written", "fields": ["name"]}
    assert rows[1]["aiCorrection"] == {"state": "clean", "kind": "none"} and "aiCorrection" not in rows[3]
    from src.generic import export, runstore

    _summary, sheets = runstore.load_run(out)
    assert [sheet.get("correctionBy") for sheet in sheets] == ["ai", "ai", None, None]
    export.build_outputs(out, formats=["csv"])
    # s0: AI marked (local clean); s1: AI clean (local marked); s2: not sent; s3: Google gave no answer: the local check's.
    assert _correction_column(out) == ["1", "0", "0", "0"]
    # The streaming writer (overlay) agrees with load_run.
    from src.generic.overlay import iter_sheets

    assert [sheet.get("correctionBy") for sheet in iter_sheets(out)] == ["ai", "ai", None, None]
    # Laid over again (a stop before it was noted): the same rows.
    before = (out / ".crator" / "handwriting.jsonl").read_bytes()
    ai_batch.merge_answers(out, manifest, read, whole_record=True)
    assert (out / ".crator" / "handwriting.jsonl").read_bytes() == before


def test_a_sheet_verified_or_rescanned_meanwhile_keeps_the_local_verdict(tmp_path):
    from src.generic import runstore

    out = _seed(tmp_path)
    manifest = _pack(out, tmp_path / "batch")
    runstore.save_edit(out, "S0.jpg", {}, verified=True)
    read = {"s0c": ({"state": "marked", "kind": "written"}, []), "s1c": ({"state": "clean", "kind": "none"}, [])}
    merged = ai_batch.merge_answers(out, manifest, read, whole_record=True)
    assert merged["skipped"] == 1 and merged["byKey"] == {"s0c": -1, "s1c": 1}
    sheets = runstore.load_run(out)[1]
    assert sheets[0].get("correctionBy") is None and sheets[1]["correctionBy"] == "ai"


def test_a_run_without_ai_keeps_the_local_checks_verdict(tmp_path):
    """Offline only, no key, Handwriting Off: nothing is sent; the files say what the bubble reading's check said."""
    out = _seed(tmp_path)
    assert _correction_column(out) == ["0", "1", "0", "0"]
    from src.generic import runstore

    assert all(sheet.get("correctionBy") is None for sheet in runstore.load_run(out)[1])


# ---------------------------------------------------------------- the whole way, through the agent


def test_a_batch_sends_the_flagged_windows_and_their_verdicts_make_the_correction_column(client, tmp_path, google, now_requests, pack_worker):
    """Packed beside the contact box (parts of their own), sent, answered, laid over; a window Google did not answer is
    read at once (full price) with the same request; the files written once AI is in; counted apart from the sheets."""
    out = _seed(tmp_path)
    run = _open(client, out)
    google.answers = {"s0": {"parent_name": "AI ZERO"}, "s0c": YES, "s1c": NO}
    google.drop = ["s3c"]
    calls, answers = now_requests
    answers["all"] = {"kind": "note", "correction": True, "fields": ["other"]}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("waiting",), check=True)
    assert batch["sheets"] == 4 and batch["checks"] == 3 and batch["parts"] == 2
    assert batch["stages"]["total"] == 4 and batch["stages"]["checks"]["total"] == 3
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert sorted(google.keys_seen) == ["s0", "s0c", "s1", "s1c", "s2", "s3", "s3c"]
    assert [call["keys"] for call in calls] == [["kind", "correction", "fields"]]  # s3c read now, the same request
    result = batch["result"]
    assert result["sheets"] == 4 and result["now"] == 0 and result["checks"] == 3 and result["checksMarked"] == 2 and result["checksNow"] == 1
    assert batch["stages"]["checks"] == {"total": 3, "sent": 3, "read": 3, "in": 3} and batch["stages"]["in"] == 4
    # the cost holds the windows' tokens too (the stand-in: 100 in, 10 out a request)
    assert result["tokens"] == {"batchIn": 600, "batchOut": 60, "nowIn": 100, "nowOut": 10}
    assert _correction_column(out) == ["1", "0", "0", "1"]
    rows = _values(client, run)  # Results' list: the note of a marked sheet follows AI's verdict too
    assert [any(item["code"] == "pr_marked" for item in rows[index]["issues"]) for index in range(4)] == [True, False, False, True]
    assert rows[0]["values"]["Parent_Name"] == "AI ZERO"
    from src.generic import runstore

    assert [sheet.get("correctionBy") for sheet in runstore.load_run(out)[1]] == ["ai", "ai", None, "ai"]
    record = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))["handwriting"]["aiBatch"]
    assert record["correctionChecks"] == 3 and record["correctionMarked"] == 2


def test_a_window_google_gives_no_answer_for_keeps_the_local_verdict(client, tmp_path, google, now_requests, pack_worker):
    out = _seed(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES}
    google.fail = ["s1c", "s3c"]
    _calls, answers = now_requests
    answers["all"] = {"kind": "", "fields": []}  # read now, still no verdict
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert batch["result"]["checks"] == 1 and batch["result"]["checksFailed"] == 2
    assert _correction_column(out) == ["1", "1", "0", "0"]  # s1 and s3: the local check's (marked, clean)


class PartlyFinished(FakeGoogle):
    """Google finishes only the batches named in ``done`` (a part at a time)."""

    def __init__(self) -> None:
        super().__init__()
        self.done: set = set()
        handler = self.server.RequestHandlerClass
        original = handler.do_GET
        lock = threading.Lock()
        fake = self

        def do_get(request) -> None:
            if not request.path.startswith("/v1beta/batches/"):
                return original(request)
            with lock:
                fake.finished = request.path[len("/v1beta/"):] in fake.done
                return original(request)

        handler.do_GET = do_get

    def batches_with(self, keys) -> List[str]:
        return [name for name, batch in self.batches.items()
                if {json.loads(line)["key"] for line in self.files[batch["source"]].decode("utf-8").splitlines()} & set(keys)]


def test_a_batch_stopped_with_its_windows_half_in_goes_on_at_the_next_start(tmp_path, now_requests, pack_worker, monkeypatch):
    """Parts of one window each: the contact parts and one window part are in when CRATOR stops; at the next start the
    batch goes on from there: nothing sent or paid twice, every verdict laid over once."""
    import agent.ai_batches as batches
    from src.generic import gemini_batch

    fake = PartlyFinished()
    monkeypatch.setattr(gemini_batch, "API_BASE", f"http://127.0.0.1:{fake.port}")
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "2")
    monkeypatch.setattr(batches, "CHECK_EVERY", 3600.0)
    monkeypatch.setattr(batches, "TICK", 0.05)
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-that-is-never-sent-anywhere")
    from agent.app import create_app

    out = _seed(tmp_path)
    fake.answers = {"s0c": YES, "s1c": NO, "s3c": YES}
    try:
        with TestClient(create_app()) as client:
            run = _open(client, out)
            assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
            batch = _until(client, run, ("waiting",), check=True)
            assert batch["parts"] == 4 and len(fake.batches) == 4  # contact 2 + 2, windows 2 + 1
            first_window = fake.batches_with(["s0c"])
            fake.done = set(fake.batches_with(["s0", "s1", "s2", "s3"])) | set(first_window)
            batch = _until_true(client, run, lambda b: b["stages"]["in"] == 4 and b["stages"]["checks"]["in"] == 2, check=True)
            assert batch["state"] == "waiting" and batch["partsDone"] == 3
        assert _correction_column(out) == ["0", "1", "0", "0"]  # the files are written once AI is in, not before
        fake.done = set(fake.batches)
        with TestClient(create_app()) as client:  # CRATOR starts again: the batch is still on its list
            batch = _until(client, run, ("done",), check=True)
        assert len(fake.batches) == 4 and now_requests[0] == []
        assert sum(1 for call in fake.calls if call.startswith("POST /upload/")) == 4  # every part uploaded once
        assert batch["result"]["checks"] == 3 and batch["result"]["checksMarked"] == 2 and batch["result"]["sheets"] == 4
        assert _correction_column(out) == ["1", "0", "0", "1"]
        rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
        assert [row.get("aiCorrection", {}).get("state") for row in rows] == ["marked", "clean", None, "marked"]
    finally:
        fake.close()
