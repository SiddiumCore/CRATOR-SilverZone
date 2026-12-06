"""A template with no handwriting box whose correction window is checked with AI: "corrections only" (ADR-070, SilverZone;
owner, 6 December 2026: Correction and the five corrected values for sheets read long ago, nothing else read again).

2.6.1 never sent such a template's windows to AI: the Process screen made a template without handwriting boxes "Don't
read" (``runPlan``), the agent fetched the AI key only for boxes set to AI, started the Google batch only after a reading
of boxes, and refused a batch of a template without handwriting zones. Now With AI check sends the windows the check on
this computer flags to AI as on a template with boxes: after the reading in a Google batch (its second round for the
values), or right after it ("During the reading"); Without AI and Don't read leave Correction to the check on this computer.
Nothing changes for a template with a box. Google is a local stand-in: no request leaves this computer. Names are invented.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np
import pytest

from src.generic.fields import normalize_crator
from src.generic.handwriting_plan import corrections_only
from ai_correction_seed import LOCAL, NO, PAGE, WINDOW, YES, _page
from test_ai_batch import BAND, ORIGIN, _envelope, _open, _seed, _until, client, fake_pack_worker, google, now_requests  # noqa: F401  (fixtures)
from test_ai_correction_values import VALUE_WINDOW, details, pack_worker  # noqa: F401  (fixture)

VALUE_COLUMNS = ["Name_Corrected", "Class_Corrected"]
BARCODE = {"id": "z_code", "kind": "barcode", "name": "Roll_Code", "rect": [20, 600, 300, 80]}


def test_which_templates_are_corrections_only():
    assert corrections_only(normalize_crator({"zones": [VALUE_WINDOW]}, PAGE))
    assert corrections_only(normalize_crator({"zones": [BARCODE, WINDOW]}, PAGE))  # barcodes are read by the bubble reading
    assert not corrections_only(normalize_crator({"zones": [BAND, VALUE_WINDOW]}, PAGE))  # a handwriting box: as before
    icr = {"id": "z_icr", "kind": "icr", "name": "Roll", "rect": [20, 700, 400, 60], "boxes": 6, "charset": "digits"}
    assert not corrections_only(normalize_crator({"zones": [icr, VALUE_WINDOW]}, PAGE))  # a boxed-character box: as before
    assert not corrections_only(normalize_crator({"zones": [dict(VALUE_WINDOW, ai=False)]}, PAGE))  # not checked with AI
    assert not corrections_only(normalize_crator({"zones": [BARCODE]}, PAGE)) and not corrections_only(None)


def _corrections_run(root: Path) -> Path:
    """A batch read with a corrections-only template (no handwriting box; the window's print boxes name two value
    columns): its record as the bubble reading writes it (the local check and the finder), no handwriting record."""
    from src.generic import export
    from src.generic.runner import scan_fingerprint

    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    inputs = root / "inputs"
    inputs.mkdir()
    meta = normalize_crator({"fields": [], "zones": [dict(VALUE_WINDOW)]}, PAGE)
    summary = {
        "format": 1, "app": "CRATOR", "created": "2026-12-06T10:00:00+00:00", "templateName": "Corrections", "templateId": "corrections",
        "inputDir": str(inputs), "outputDir": str(out), "columns": list(VALUE_COLUMNS), "pageDimensions": PAGE,
        "counts": {"total": len(LOCAL), "ok": len(LOCAL), "review": 0, "error": 0},
        "handwriting": {"choice": "template", "engine": "template", "offline": [], "ai": [], "skipped": [], "aiReadOffline": []},
    }
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets = []
    for index, (state, flagged) in enumerate(LOCAL):
        path = inputs / f"S{index}.jpg"
        cv2.imwrite(str(path), _page(index))
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "inputs", "status": "ok", "issues": [],
                       "values": {column: "" for column in VALUE_COLUMNS}, "M": [float(v) for v in np.eye(3).reshape(9)],
                       "scan": scan_fingerprint(path), "printedCheck": state, "printedFlag": flagged})
    (record / "sheets.jsonl").write_text("".join(json.dumps(sheet) + "\n" for sheet in sheets), encoding="utf-8")
    export.build_outputs(out, formats=["csv"])
    return out


def _csv(out: Path) -> List[Dict[str, str]]:
    with open(out / "results.csv", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def test_without_ai_its_files_have_correction_and_the_check_column(tmp_path):
    """The check on this computer decides (S1 marked); the five blank; Handwriting To Check is there (it names a corrected
    value AI could not read), empty."""
    rows = _csv(_corrections_run(tmp_path))
    assert {"Handwriting To Check", "Correction", "Name_Corrected", "Class_Corrected"} <= set(rows[0])
    assert [row["Correction"] for row in rows] == ["0", "1", "0", "0"]
    assert all(row["Handwriting To Check"] == "" and row["Name_Corrected"] == "" for row in rows)


def test_a_google_batch_checks_its_windows_then_reads_the_values(client, tmp_path, google, now_requests, pack_worker):
    """After the reading: only the windows the finder flagged go to Google (no sheet of boxes), then the values of those
    AI marked in a second round; Correction is AI's, the values in their columns, an unclear one named."""
    out = _corrections_run(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES, "s1c": NO, "s3c": YES,
                      "s0v": details(name=("ORVEN KESTRAL", True)), "s3v": details(**{"class": ("8", False)})}
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    _until(client, run, ("waiting",), check=True)
    google.finished = True
    batch = _until(client, run, ("done",), check=True)
    assert sorted(google.keys_seen) == ["s0c", "s0v", "s1c", "s3c", "s3v"]  # windows only (S2 not flagged), then values
    assert batch["sheets"] == 0 and batch["stages"]["checks"]["total"] == 3 and batch["result"]["checksMarked"] == 2
    rows = {row["File"]: row for row in _csv(out)}
    assert [rows[f"S{i}.jpg"]["Correction"] for i in range(4)] == ["1", "0", "0", "1"]
    assert rows["S0.jpg"]["Name_Corrected"] == "ORVEN KESTRAL" and rows["S3.jpg"]["Class_Corrected"] == ""
    assert rows["S3.jpg"]["Handwriting To Check"] == "Name_Corrected, Class_Corrected"  # the class unclear, the name YES named
    assert rows["S0.jpg"]["Handwriting To Check"] == "" and rows["S1.jpg"]["Handwriting To Check"] == ""


def test_during_the_reading_its_windows_are_read_at_once(client, tmp_path, google, now_requests, pack_worker):
    out = _corrections_run(tmp_path)
    run = _open(client, out)
    calls, answers = now_requests
    answers["all"] = dict(YES, **details(name=("ORVEN KESTRAL", True)))
    client.app.state.ai_batches.start(Path(run), ["csv"], 2, "process", mode="now")
    batch = _until(client, run, ("done",))  # read at once: nothing to check at Google
    assert google.batches == {} and batch["result"]["checksNow"] == 3 and batch["result"]["valuesNow"] == 3
    rows = _csv(out)
    assert [row["Correction"] for row in rows] == ["1", "1", "0", "1"]
    assert [row["Name_Corrected"] for row in rows] == ["ORVEN KESTRAL", "ORVEN KESTRAL", "", "ORVEN KESTRAL"]


def test_a_batch_with_no_window_flagged_sends_nothing_and_writes_the_files(client, tmp_path, google, now_requests, pack_worker):
    out = _corrections_run(tmp_path)
    sheets = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    for sheet in sheets:
        sheet["printedFlag"] = False
    (out / ".crator" / "sheets.jsonl").write_text("".join(json.dumps(sheet) + "\n" for sheet in sheets), encoding="utf-8")
    (out / "results.csv").unlink()
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("nothing",))  # nothing goes to Google: nothing to check there
    assert google.batches == {} and not batch.get("checks") and not batch.get("parts")
    assert [row["Correction"] for row in _csv(out)] == ["0", "1", "0", "0"]  # the check on this computer, files written


def _messages(client) -> List[str]:
    """Every message the batch's state is saved with (what the screens show), in order."""
    batches = client.app.state.ai_batches
    seen: List[str] = []
    real = batches._save

    def save(folder, state):
        seen.append(str(state.get("message") or ""))
        return real(folder, state)

    batches._save = save
    return seen


def test_its_batch_says_windows_from_the_start_never_sheets(client, tmp_path, google, now_requests, pack_worker):
    """Review F1, F3: the batch of a corrections-only template says it holds windows only (the screens count and name
    windows, not its 0 sheets), and its own words name the windows: never "Packing the sheets" or "Sending the sheets"."""
    out = _corrections_run(tmp_path)
    run = _open(client, out)
    seen = _messages(client)
    google.answers = {"s0c": NO, "s1c": NO, "s3c": NO}
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert started.json()["batch"]["windowsOnly"] is True
    assert started.json()["batch"]["message"] == "Packing the correction windows for Google"
    batch = _until(client, run, ("waiting",), check=True)
    assert batch["windowsOnly"] is True and batch["sheets"] == 0 and batch["checks"] == 3
    google.finished = True
    assert _until(client, run, ("done",), check=True)["windowsOnly"] is True
    assert "Sending the correction windows to Google" in seen and "Sending 3 correction windows to Google" in seen
    assert not [message for message in seen if message.startswith(("Packing the sheets", "Sending the sheets")) or " sheets to Google" in message]


def test_a_batch_of_a_template_with_boxes_says_what_2_6_1_said(client, tmp_path, google, now_requests, fake_pack_worker):
    """The same words as 2.6.1 for a batch of boxes, and no windowsOnly in what the screens get."""
    out = _seed(tmp_path)
    run = _open(client, out)
    seen = _messages(client)
    started = client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert "windowsOnly" not in started.json()["batch"] and started.json()["batch"]["message"] == "Packing the sheets for Google"
    assert "windowsOnly" not in _until(client, run, ("waiting",), check=True)
    google.finished = True
    assert "windowsOnly" not in _until(client, run, ("done",), check=True)
    assert "Sending the sheets to Google" in seen and "Sending 4 sheets to Google" in seen
    assert not [message for message in seen if "correction window" in message]


def test_flagged_windows_none_of_which_could_be_packed_are_told_to_the_screens(client, tmp_path, google, now_requests, pack_worker):
    """Review F2: every flagged window failed (here its scan is gone): nothing goes to Google, the files are written with
    the check on this computer, and the screens get what they need to say so (windowsOnly, 3 windows not sent: the run
    panel's line, web/tests/ProcessPlain.test.ts)."""
    out = _corrections_run(tmp_path)
    for index in (0, 1, 3):  # the flagged sheets' scans
        (tmp_path / "inputs" / f"S{index}.jpg").unlink()
    (out / "results.csv").unlink()
    run = _open(client, out)
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    batch = _until(client, run, ("nothing",))
    assert google.batches == {} and batch["windowsOnly"] is True and batch["checks"] == 0 and batch["checksNotSent"] == 3
    assert [row["Correction"] for row in _csv(out)] == ["0", "1", "0", "0"]
