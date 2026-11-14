"""Everything that opens a processed batch's scans finds them after they moved to Processed_files / Error_files, and
nothing that writes result files shows the new place (ADR-057; owner, 14 November 2026: File Path and Folder keep
where the sheet was scanned).

Two bugs found on the way are tested here too (they fail on launch at 97f0290):
- reading handwriting again from Results listed the scans folder as it is now instead of the batch's own sheets;
- a Google batch threw away the answers of every sheet whose scan was no longer where it was packed.
"""

from __future__ import annotations

import csv
import errno
import json
import os
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generic import ai_batch, handwriting as hw, scan_moves  # noqa: E402
from src.generic.fields import compile_template  # noqa: E402
from src.generic.runner import GenericRun, load_template_document  # noqa: E402
from src.generic.sheet_files import Locations, locations  # noqa: E402

SAMPLES = (ROOT / "inputs" / "Input_1.jpeg", ROOT / "inputs" / "Input_2.jpeg")
ORIGIN = {"Origin": "http://127.0.0.1:5757"}


def _template(tmp_path: Path) -> Path:
    folder = tmp_path / "template"
    shutil.copytree(ROOT / "templates" / "library" / "olympiad-50", folder)
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    return folder / "template.json"


def _processed(tmp_path: Path):
    """Two sample sheets read by the runner: (template, scans folder, batch folder)."""
    template = _template(tmp_path)
    scans = tmp_path / "Scans" / "EBDL002"
    scans.mkdir(parents=True)
    for sample in SAMPLES:
        shutil.copy(sample, scans / sample.name)
    out = tmp_path / "out"
    GenericRun(scans.parent, out, template, num_threads=2, allow_processes=False).run()
    return template, scans.parent, out


def _move(out: Path, scans: Path, **options) -> dict:
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    scan_moves.request_move(out, Path(summary["inputDir"]), options.pop("processed", None), None, summary["created"], time.time() - 60)
    state = scan_moves.Mover(out, retry_waits=(0.0,), sleep=lambda seconds: False, **options).run()
    assert state["state"] == "done", state
    return state


def _rows(folder: Path):
    return {Path(row["path"]).name: row for row in hw.read_rows(folder / hw.FINAL_FILE)}


class _FakeAI:
    def __init__(self):
        self.crops = []

    def extract(self, crops):
        self.crops.append([crop.copy() for crop in crops])
        return {}, []


class _CountAlign:
    def __init__(self, monkeypatch):
        self.calls = 0
        real = hw._Aligner.align

        def align(aligner, path):
            self.calls += 1
            return real(aligner, path)

        monkeypatch.setattr(hw._Aligner, "align", align)


def _record(out: Path) -> Path:
    return out / ".crator" / "sheets.jsonl"


# ------------------------------------------------------------------ reading handwriting again (Results)


def test_reading_handwriting_again_reads_the_batch_not_the_scans_folder(tmp_path):
    """Bug on launch: a new scan dropped into the scans folder after the run was read (and paid for) as part of
    the old batch."""
    template, scans, out = _processed(tmp_path)
    shutil.copy(SAMPLES[0], scans / "EBDL002" / "Later.jpeg")  # scanned after the batch was processed
    ai = _FakeAI()
    result = hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=ai, local_processes=0,
                                           record_path=_record(out))
    assert result["total"] == 2
    assert sorted(_rows(out / ".crator")) == ["Input_1.jpeg", "Input_2.jpeg"]
    assert len(ai.crops) == 2


def test_a_sheet_no_longer_in_the_folder_keeps_its_handwriting_row(tmp_path):
    """Bug on launch: Continue reading rewrote handwriting.jsonl with only the scans it found in the folder."""
    template, scans, out = _processed(tmp_path)
    hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=_FakeAI(), local_processes=0,
                                  record_path=_record(out))
    shutil.copyfile(out / ".crator" / hw.FINAL_FILE, out / ".crator" / hw.CHECKPOINT_FILE)  # as Continue starts
    (scans / "EBDL002" / "Input_2.jpeg").unlink()
    hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=_FakeAI(), local_processes=0,
                                  record_path=_record(out))
    assert sorted(_rows(out / ".crator")) == ["Input_1.jpeg", "Input_2.jpeg"]


def test_reading_handwriting_after_the_move_uses_the_moved_scans_and_their_straightening(tmp_path, monkeypatch):
    template, scans, out = _processed(tmp_path)
    before = _FakeAI()
    hw.run_handwriting_extraction(scans, tmp_path / "before", template, info_threads=1, extractor=before, local_processes=0,
                                  record_path=_record(out))
    _move(out, scans)
    assert not (scans / "EBDL002").exists()
    count = _CountAlign(monkeypatch)
    after = _FakeAI()
    result = hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=after, local_processes=0,
                                           record_path=_record(out))
    assert result == {"total": 2, "failed": 0} and count.calls == 0  # found, unchanged: not straightened again
    rows = _rows(out / ".crator")
    # The rows keep the place the sheet was read at: the key of every reading and edit.
    assert {Path(row["path"]).parent for row in rows.values()} == {scans / "EBDL002"}
    sent = [sorted((crop.shape, crop.tobytes()) for crops in fake.crops for crop in crops) for fake in (before, after)]
    assert sent[0] == sent[1]  # the very same pictures


def test_reading_handwriting_after_a_copy_to_another_drive_with_coarser_times(tmp_path, monkeypatch):
    template, scans, out = _processed(tmp_path)
    monkeypatch.setattr(scan_moves.shutil, "copystat", lambda source, target: None)

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    _move(out, scans, processed=str(tmp_path / "Elsewhere"), rename=other_drive)
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=_FakeAI(), local_processes=0,
                                           record_path=_record(out))
    assert result == {"total": 2, "failed": 0} and count.calls == 0  # the checked copy counts as the scan read


def test_the_unsure_ai_pass_reads_the_moved_scans(tmp_path):
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.fields import zone_columns

    template, scans, out = _processed(tmp_path)
    meta = compile_template(load_template_document(template))["crator"]
    columns = [column for zone in ai_unsure_zones(meta) for column in zone_columns(zone)]
    assert columns
    rows = [{"path": row["path"], "rel": row["rel"], "values": {column: "x" for column in columns}, "uncertain": list(columns), "crossed": [], "error": ""}
            for row in hw.read_rows(_record(out))]
    (out / ".crator" / hw.FINAL_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    _move(out, scans)
    ai = _FakeAI()
    result = hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=ai, engine="ai-unsure",
                                           record_path=_record(out))
    assert result["sheetsRead"] == 2 and result["failed"] == 0
    assert len(ai.crops) == 2


# ------------------------------------------------------------------ a Google batch


def _answers(manifest: dict) -> dict:
    return {key: ({name: "ANSWER" for name in entry.get("asked") or []}, []) for key, entry in manifest["sheets"].items() if entry.get("part")}


def test_a_google_batch_packed_before_the_move_keeps_every_answer_after_it(tmp_path):
    """Bug on launch: the answers of a sheet no longer at its packed place were thrown away ("skipped")."""
    template, scans, out = _processed(tmp_path)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    assert manifest["total"] == 2 and manifest["notSent"] == 0
    _move(out, scans)  # the answers come hours later
    counts = ai_batch.merge_answers(out, manifest, _answers(manifest))
    assert counts["sheets"] == 2 and counts["skipped"] == 0


def test_a_google_batch_packed_after_the_move(tmp_path, monkeypatch):
    template, scans, out = _processed(tmp_path)
    monkeypatch.setattr(scan_moves.shutil, "copystat", lambda source, target: None)

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    _move(out, scans, processed=str(tmp_path / "Elsewhere"), rename=other_drive)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    assert manifest["total"] == 2 and manifest["notSent"] == 0
    counts = ai_batch.merge_answers(out, manifest, _answers(manifest))
    assert counts["sheets"] == 2 and counts["skipped"] == 0


def test_a_scan_replaced_after_packing_is_still_left_out(tmp_path):
    template, scans, out = _processed(tmp_path)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    path = scans / "EBDL002" / "Input_1.jpeg"
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))  # re-saved since
    counts = ai_batch.merge_answers(out, manifest, _answers(manifest))
    assert counts["sheets"] == 1 and counts["skipped"] == 1


# ------------------------------------------------------------------ the reverse: nothing opens the old place


def test_nothing_opens_a_picture_at_its_old_place_after_the_move(tmp_path, monkeypatch, client):
    """Every reader of a moved batch, with a spy on cv2.imread: no picture is asked for where it was scanned."""
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.fields import zone_columns
    from src.generic.runstore import load_run
    from src.scoring.checked_sheets import InkMap, located_sheets

    template, scans, out = _processed(tmp_path)
    old = {str(Path(row["path"])) for row in hw.read_rows(_record(out))}
    meta = compile_template(load_template_document(template))["crator"]
    columns = [column for zone in ai_unsure_zones(meta) for column in zone_columns(zone)]
    rows = [{"path": row["path"], "rel": row["rel"], "values": {column: "x" for column in columns}, "uncertain": list(columns), "crossed": [], "error": ""}
            for row in hw.read_rows(_record(out))]
    (out / ".crator" / hw.FINAL_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    _move(out, scans)
    opened = []
    real = cv2.imread

    def spy(path, *args, **kwargs):
        opened.append(str(Path(path)))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(cv2, "imread", spy)
    hw.run_handwriting_extraction(scans, tmp_path / "again", template, info_threads=1, extractor=_FakeAI(), local_processes=0, record_path=_record(out))
    hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=_FakeAI(), engine="ai-unsure", record_path=_record(out))
    document = compile_template(load_template_document(template))
    ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    _summary, sheets = load_run(out)
    InkMap.from_sheets(located_sheets(out, sheets), [0, 0, 100, 100])
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    for sheet in sheets:
        assert client.get("/api/runs/sheet/image", params={"dir": run, "i": sheet["i"], "w": 300}).status_code == 200
    assert opened, "nothing was opened"
    assert not [path for path in opened if path in old], "a picture was asked for at its old place"
    assert all("Processed_files" in path or "template" in path.lower() or path.endswith(("omr_marker.jpg", "reference.jpg")) for path in opened), opened[:5]


# ------------------------------------------------------------------ grading's checked sheets


def test_checked_sheets_find_the_moved_scans(tmp_path):
    from src.generic.runstore import load_run
    from src.scoring.checked_sheets import located_sheets, scan_file

    _template_path, scans, out = _processed(tmp_path)
    _summary, sheets = load_run(out)
    assert located_sheets(out, sheets) is sheets  # nothing moved: the sheets as they are
    _move(out, scans)
    found = located_sheets(out, sheets)
    for sheet in found:
        assert Path(scan_file(sheet)).parent.parent.name == "Processed_files"
        assert sheet["path"] == next(item["path"] for item in sheets if item["i"] == sheet["i"])  # unchanged key


# ------------------------------------------------------------------ through the agent


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    opened = []
    monkeypatch.setattr(os, "startfile", lambda path, *args: opened.append(Path(path)), raising=False)
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        test_client.opened = opened  # type: ignore[attr-defined]
        yield test_client


def _bundles(base: Path, layout: dict) -> Path:
    for folder, names in layout.items():
        target = base / folder
        target.mkdir(parents=True, exist_ok=True)
        for index, name in enumerate(names):
            if name.startswith("blank"):
                cv2.imwrite(str(target / name), np.full((1600, 1133), 255, np.uint8))  # no corner marks: an error sheet
            else:
                shutil.copy(SAMPLES[index % 2], target / name)
    return base


def _start(client, session_id: str, scans: Path, root: Path, **data):
    form = {"templateId": "olympiad-50", "inputDirPath": str(scans), "outputDirPath": str(root), "numThreads": "2",
            "outputFormats": "csv,xlsx", "handwritingEngine": "off", "bundleLayout": "true"}
    form.update(data)
    return client.post(f"/session/{session_id}/run", data=form, headers=ORIGIN)


def _session(client) -> str:
    return client.post("/session", headers=ORIGIN).json()["sessionId"]


def _wait_done(client, session_id: str, timeout: float = 120.0) -> dict:
    deadline = time.time() + timeout
    status = {}
    while time.time() < deadline:
        status = client.get(f"/session/{session_id}/status").json()
        if status.get("state") in ("done", "error", "stopped"):
            return status
        time.sleep(0.2)
    raise AssertionError(f"the run did not finish: {status}")


def _moved(client, run: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    moves = None
    while time.time() < deadline:
        moves = client.get("/api/runs/moves", params={"dir": run}).json()["moves"]
        if moves and moves["state"] in ("done", "stopped", "failed", "off") and not moves["running"]:
            return moves
        time.sleep(0.1)
    raise AssertionError(f"the scans were not moved: {moves}")


def _csv_rows(path: Path):
    with open(path, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _xlsx_rows(path: Path):
    import openpyxl

    book = openpyxl.load_workbook(path, read_only=True)
    try:
        rows = list(book["Results"].iter_rows(values_only=True))
    finally:
        book.close()  # a workbook read this way keeps its file open until closed
    return [dict(zip(rows[0], row)) for row in rows[1:]]


def _places(rows):
    return sorted((row["File"], row["Folder"], row["File Path"]) for row in rows)


def test_a_batch_moves_its_scans_and_every_screen_finds_them_while_the_files_keep_the_scanned_place(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg", "blank1.jpeg"], "MBDL005": ["c.jpeg"]})
    (scans / "EBDL002" / "notes.txt").write_text("the scanner's notes", encoding="utf-8")
    old = time.time() - 3600
    os.utime(scans / "EBDL002" / "notes.txt", (old, old))
    original = {path.name: path for path in scans.rglob("*.jpeg")}
    root = tmp_path / "Output"
    session_id = _session(client)
    response = _start(client, session_id, scans, root, moveScans="true")
    assert response.status_code == 200, response.text
    run = response.json()["runDir"]
    assert _wait_done(client, session_id)["state"] == "done"
    moves = _moved(client, run)
    assert moves["state"] == "done" and moves["moved"] == {"processed": 3, "errors": 1} and moves["left"] == 0
    assert moves["otherFiles"]["moved"] == 1
    processed, errors = scans / "Processed_files", scans / "Error_files"
    assert (processed / "EBDL002" / "a.jpeg").is_file() and (processed / "MBDL005" / "c.jpeg").is_file()
    assert (errors / "EBDL002" / "blank1.jpeg").is_file()
    assert (processed / "EBDL002" / "notes.txt").read_text(encoding="utf-8") == "the scanner's notes"
    assert sorted(path.name for path in scans.iterdir()) == ["Error_files", "Processed_files"]
    assert not any(path.exists() for path in original.values())

    # Every picture is found where it is now.
    sheets = client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]
    assert len(sheets) == 4
    for sheet in sheets:
        image = client.get("/api/runs/sheet/image", params={"dir": run, "i": sheet["i"], "w": 400})
        assert image.status_code == 200 and image.headers["content-type"] == "image/jpeg"
    assert client.post("/api/runs/open-path", json={"dir": run, "which": "sheet", "i": sheets[0]["i"]}, headers=ORIGIN).status_code == 200
    assert client.opened[-1].parent.parent.name in ("Processed_files", "Error_files")

    # The result files keep the place each sheet was scanned at, after every later action.
    csv_path = root / "CSV" / "E2_M5_4.csv"
    xlsx_path = root / "Excel" / "E2_M5_4.xlsx"
    expected = sorted((name, path.parent.name, str(path)) for name, path in original.items())

    def check() -> None:
        assert _places(_csv_rows(csv_path)) == expected
        assert _places(_xlsx_rows(xlsx_path)) == expected

    check()
    assert client.post("/api/runs/export", json={"dir": run, "formats": ["csv", "xlsx"]}, headers=ORIGIN).status_code == 200
    check()
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    layout = [item["name"] if not item["fixed"] else {"fixed": item["fixed"]} for item in summary["resultColumns"]]
    layout = layout[-1:] + layout[:-1]  # the last column first
    ordered = client.post("/api/runs/columns", json={"dir": run, "layout": layout}, headers=ORIGIN)
    assert ordered.status_code == 200, ordered.text
    check()
    # Save order as the Results screen sends it now (ADR-058): the files written by ADR-056's job, a column left out.
    left_out = next(item["name"] for item in summary["resultColumns"] if not item["fixed"])
    ordered = client.post("/api/runs/columns", headers=ORIGIN, json={
        "dir": run, "layout": layout, "hidden": {"columns": [left_out], "fixed": []}, "background": True})
    assert ordered.status_code == 200, ordered.text
    job = ordered.json()["job"]
    for _ in range(300):
        job = client.get(f"/api/jobs/{job['id']}").json()
        if job["state"] not in ("queued", "running"):
            break
        time.sleep(0.1)
    assert job["state"] == "done", job
    assert left_out not in _csv_rows(csv_path)[0] and left_out not in _xlsx_rows(xlsx_path)[0]
    check()
    selected = client.post("/api/runs/export-selected", json={"dir": run, "items": [sheet["i"] for sheet in sheets]}, headers=ORIGIN)
    assert selected.status_code == 200, selected.text
    assert Path(selected.json()["files"]["csv"]).name.startswith("E2_M5 - 4 selected - ")  # its own count, not the suffix
    assert _places(_csv_rows(Path(selected.json()["files"]["csv"]))) == expected
    assert _places(_xlsx_rows(Path(selected.json()["files"]["xlsx"]))) == expected
    # The record was never rewritten.
    record = [json.loads(line) for line in (Path(run) / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    assert sorted(row["path"] for row in record) == sorted(str(path) for path in original.values())


def test_with_the_switch_off_nothing_moves(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg"]})
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output")
    assert response.status_code == 200, response.text
    assert _wait_done(client, session_id)["state"] == "done"
    run = response.json()["runDir"]
    assert client.get("/api/runs/moves", params={"dir": run}).json()["moves"] is None
    assert (scans / "EBDL002" / "a.jpeg").is_file() and not (scans / "Processed_files").exists()


def test_chosen_folders_outside_the_scans_folder(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "blank1.jpeg"]})
    done, failed = tmp_path / "Done", tmp_path / "Failed"
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output", moveScans="true", processedDir=str(done), errorDir=str(failed))
    assert response.status_code == 200, response.text
    assert _wait_done(client, session_id)["state"] == "done"
    assert _moved(client, response.json()["runDir"])["state"] == "done"
    assert (done / "EBDL002" / "a.jpeg").is_file() and (failed / "EBDL002" / "blank1.jpeg").is_file()
    assert (done / ".crator-folder").is_file()


def test_folders_that_cannot_hold_the_moved_scans_are_refused_before_anything_starts(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg"]})
    for processed, errors, words in (
        (str(scans), None, "itself"),
        (str(scans / "EBDL002" / "Done"), None, "directly in"),
        (str(tmp_path / "X"), str(tmp_path / "X"), "two different"),
        ("relative", None, "full path"),
    ):
        response = _start(client, _session(client), scans, tmp_path / "Output", moveScans="true", processedDir=processed, errorDir=errors or "")
        assert response.status_code == 400 and words in response.json()["detail"], (processed, response.text)
    assert not (tmp_path / "Output").exists()


def test_a_scans_folder_inside_processed_files_is_read_and_nothing_moves(client, tmp_path):
    scans = _bundles(tmp_path / "Scans" / "Processed_files", {"EBDL002": ["a.jpeg"]})
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output")}).json()
    assert plan["name"] == "E2" and "stay where they are" in plan["movesOff"]
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output", moveScans="true")
    assert response.status_code == 200, response.text
    assert _wait_done(client, session_id)["state"] == "done"
    moves = _moved(client, response.json()["runDir"])
    assert moves["state"] == "off" and (scans / "EBDL002" / "a.jpeg").is_file()


def test_the_plan_names_the_files_and_where_the_scans_go(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output"), "move": 1}).json()
    assert plan["name"] == "E2" and plan["moveProblem"] is None and plan["movesOff"] is None
    assert plan["processedDir"] == str(scans / "Processed_files") and plan["errorDir"] == str(scans / "Error_files")
    bad = client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output"), "move": 1, "processed": str(scans)}).json()
    assert "itself" in bad["moveProblem"]


def test_a_second_window_cannot_read_the_same_scans(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": [f"s{n:02d}.jpeg" for n in range(40)]})
    first = _session(client)
    assert _start(client, first, scans, tmp_path / "Output", numThreads="1").status_code == 200
    second = _start(client, _session(client), scans, tmp_path / "Other")
    copies = client.post(f"/session/{_session(client)}/compress/start", headers=ORIGIN,
                         data={"inputDirPath": str(scans), "outputDirPath": str(tmp_path / "Other"), "bundleLayout": "true"})
    state = client.get(f"/session/{first}/status").json()["state"]
    client.post(f"/session/{first}/stop", headers=ORIGIN)
    _wait_done(client, first)
    assert state in ("running", "finalizing"), state
    assert second.status_code == 409 and "another CRATOR window" in second.json()["detail"]
    assert copies.status_code == 409 and "another CRATOR window" in copies.json()["detail"]


def test_a_stopped_run_moves_nothing(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": [f"s{n:02d}.jpeg" for n in range(40)]})
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output", numThreads="1", moveScans="true")
    assert response.status_code == 200
    time.sleep(0.5)
    client.post(f"/session/{session_id}/stop", headers=ORIGIN)
    assert _wait_done(client, session_id)["state"] == "stopped"
    time.sleep(0.5)
    assert len(list((scans / "EBDL002").glob("*.jpeg"))) == 40 and not (scans / "Processed_files").exists()


def _nothing_planned(client, scans: Path, batch: Path, names) -> None:
    """No move asked for or made: no plan, no Processed_files / Error_files, every scan where it was."""
    time.sleep(0.5)  # the run's last act (after_run) has had its chance
    assert not (batch / ".crator" / "moves").exists()
    assert not (scans / "Processed_files").exists() and not (scans / "Error_files").exists()
    assert sorted(path.name for path in (scans / "EBDL002").iterdir()) == sorted(names)
    assert client.app.state.file_moves._index() == []
    if batch.is_dir():
        assert client.get("/api/runs/moves", params={"dir": str(batch)}).json()["moves"] is None


def test_stop_while_preparing_plans_no_move(client, tmp_path, monkeypatch):
    """Stop while the sheets are listed ("Preparing", ADR-056), switch on: no record, no move planned, nothing moved."""
    from src.generic import sheet_list

    names = ["a.jpeg", "b.jpeg"]
    scans = _bundles(tmp_path / "Scans", {"EBDL002": names})
    root = tmp_path / "Output"
    listing = sheet_list.list_sheets
    started = {"listing": False}

    def endless(*args, **kwargs):
        started["listing"] = True
        while not kwargs["stop"]():
            time.sleep(0.02)
        return listing(*args, **kwargs)  # its own stop() ends it

    monkeypatch.setattr(sheet_list, "list_sheets", endless)
    session_id = _session(client)
    response = _start(client, session_id, scans, root, moveScans="true")
    assert response.status_code == 200, response.text
    for _ in range(200):
        if started["listing"]:
            break
        time.sleep(0.02)
    assert client.get(f"/session/{session_id}/status").json()["omrState"] == "preparing"
    client.post(f"/session/{session_id}/stop", headers=ORIGIN)
    assert _wait_done(client, session_id)["state"] == "stopped"
    _nothing_planned(client, scans, root / "Batches" / "E2", names)
    assert not (root / "Batches").exists()


def test_stop_while_finishing_plans_no_move(client, tmp_path, monkeypatch):
    """Stop while the result files are written ("Finishing"), switch on: the sheets are read and the batch is in
    Results, its files were not written, and no move is planned: its scans stay where they are."""
    import subprocess

    names = ["a.jpeg", "b.jpeg", "blank1.jpeg"]
    scans = _bundles(tmp_path / "Scans", {"EBDL002": names})
    root = tmp_path / "Output"
    popen = subprocess.Popen
    finishing = {"now": False}

    def slow_finish(args, *rest, **kwargs):
        if "--finish" in list(args):
            finishing["now"] = True  # a finish that takes its time: Stop lands in it
            args = [sys.executable, "-c", "import time; time.sleep(60)"]
        return popen(args, *rest, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", slow_finish)
    session_id = _session(client)
    response = _start(client, session_id, scans, root, moveScans="true")
    assert response.status_code == 200, response.text
    deadline = time.time() + 120
    while not finishing["now"] and time.time() < deadline:
        time.sleep(0.05)
    assert finishing["now"]
    assert client.get(f"/session/{session_id}/status").json()["state"] == "finalizing"
    client.post(f"/session/{session_id}/stop", headers=ORIGIN)
    final = _wait_done(client, session_id)
    assert final.get("finishError"), final  # the files were not written: the run did not end "done"
    batch = root / "Batches" / "E2"
    assert (batch / ".crator" / "run.json").is_file()  # the sheets were read and kept
    _nothing_planned(client, scans, batch, names)
    assert any("The scans were not moved" in line for line in final.get("warnings") or []), final


def test_a_file_put_in_while_the_sheets_are_listed_is_new_work(client, tmp_path, monkeypatch):
    """The run begins when Start is pressed, before the sheets are listed (ADR-056): a file put into a bundle folder
    while they are listed is new since the run began, so that folder is not cut whole and the file stays."""
    from src.generic import sheet_list

    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"], "MBDL005": ["c.jpeg"]})
    listing = sheet_list.list_sheets

    def slow(*args, **kwargs):
        (scans / "EBDL002" / "notes.txt").write_text("written while the sheets were listed", encoding="utf-8")
        time.sleep(6.5)  # longer than the slack for clock steps (scan_moves.RECENT_SLACK)
        return listing(*args, **kwargs)

    monkeypatch.setattr(sheet_list, "list_sheets", slow)
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output", moveScans="true")
    assert response.status_code == 200, response.text
    assert _wait_done(client, session_id)["state"] == "done"
    moves = _moved(client, response.json()["runDir"])
    assert moves["state"] == "done" and moves["moved"] == {"processed": 3, "errors": 0}
    assert (scans / "EBDL002" / "notes.txt").is_file() and not (scans / "Processed_files" / "EBDL002" / "notes.txt").exists()
    assert (scans / "Processed_files" / "EBDL002" / "a.jpeg").is_file()
    assert not (scans / "MBDL005").exists()  # a folder with nothing new is cut whole


def test_after_run_moves_only_this_runs_record_and_only_after_done(tmp_path):
    from agent.file_moves import FileMoves
    from agent.jobs import JobManager

    _template_path, scans, out = _processed(tmp_path)
    moves = FileMoves(jobs=JobManager(), index_path=tmp_path / "moves.json")
    choice = {"on": True, "processed": None, "errors": None}
    started = time.time() - 600
    assert moves.after_run(out, started, scans, choice, "stopped") is None
    assert moves.after_run(out, started, scans, choice, "error") is None
    assert moves.after_run(out, started, scans, None, "done") is None
    assert moves.after_run(out, time.time() + 600, scans, choice, "done") is None  # an earlier run's record
    assert moves.after_run(out, "another-run-id", scans, choice, "done") is None  # WP-A's runId, not this record's
    assert scan_moves.read_state(out) is None
    assert moves.after_run(out, started, scans, choice, "done")["state"] == "waiting"
    deadline = time.time() + 30
    while (scan_moves.read_state(out) or {}).get("state") != "done" and time.time() < deadline:
        time.sleep(0.05)
    assert scan_moves.read_state(out)["state"] == "done"
    # The state is the truth and says "done" first; the job then takes the batch off the list of moves, and ends.
    assert moves.busy_scans(scans) is None and moves.busy_batch(out) is None and not moves.brief(out)["running"]
    assert moves.wait_ended(out, 30)
    assert json.loads((tmp_path / "moves.json").read_text(encoding="utf-8")) == []


def test_between_the_move_saying_done_and_the_list_of_moves_every_observer_reads_done(client, tmp_path):
    """The job is held after the move's state says "done" and before it takes the batch off the list of moves (the
    moment a crash could also leave it there). Every observer reads the state: the screens see it done and not
    running, the plan neither busy nor left, a run on the same scans folder starts, and an agent starting now (a new
    FileMoves on the same list) starts no move and drops the entry."""
    import threading

    from agent.file_moves import FileMoves
    from agent.jobs import JobManager

    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    moves = client.app.state.file_moves
    paused, release = threading.Event(), threading.Event()
    real_drop = moves._drop

    def held_drop(folder):
        paused.set()
        assert release.wait(60)
        real_drop(folder)

    moves._drop = held_drop
    try:
        session_id = _session(client)
        response = _start(client, session_id, scans, tmp_path / "Output", moveScans="true")
        assert response.status_code == 200, response.text
        run = Path(response.json()["runDir"])
        assert _wait_done(client, session_id)["state"] == "done"
        assert paused.wait(60)
        assert scan_moves.read_state(run)["state"] == "done"
        assert [Path(item) for item in moves._index()] == [run] and moves.running(run)  # the instant itself

        brief = client.get("/api/runs/moves", params={"dir": str(run)}).json()["moves"]
        assert brief["state"] == "done" and brief["running"] is False
        plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output2")}).json()
        assert plan["scansBusy"] is None and plan["scansLeft"] is None
        (scans / "EBDL002").mkdir()  # the bundle folder was cut whole: new scans for it in the same scans folder
        shutil.copy(SAMPLES[0], scans / "EBDL002" / "c.jpeg")
        again = _session(client)
        started = _start(client, again, scans, tmp_path / "Output2")
        assert started.status_code == 200, started.text

        fresh = FileMoves(jobs=JobManager(), index_path=moves.index_path)  # the agent started again just now
        fresh.resume()
        assert fresh.jobs.list("move") == [] and scan_moves.read_state(run)["state"] == "done"
        assert fresh._index() == []
    finally:
        release.set()
        moves._drop = real_drop
    assert moves.wait_ended(run, 30) and moves._index() == []
    assert _wait_done(client, again)["state"] == "done"
    assert (scans / "Processed_files" / "EBDL002" / "a.jpeg").is_file() and (scans / "EBDL002" / "c.jpeg").is_file()


def test_a_run_waits_while_the_last_batchs_scans_are_moved_out(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg"]})
    batch = tmp_path / "Output" / "Batches" / "E2"
    (batch / ".crator" / "moves").mkdir(parents=True)
    scan_moves.write_json(batch / ".crator" / "moves" / "state.json", {"state": "moving", "scans": str(scans), "total": 100, "moved": {"processed": 40, "errors": 0}})
    client.app.state.file_moves._add(batch)
    response = _start(client, _session(client), scans, tmp_path / "Output2")
    assert response.status_code == 409 and "still moving the scans of batch E2" in response.json()["detail"] and "(40 of 100)" in response.json()["detail"]
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(tmp_path / "Output2")}).json()
    assert "still moving" in plan["scansBusy"]


def test_a_move_cut_short_goes_on_when_crator_starts_again(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    _template_path, scans, out = _processed(tmp_path)
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    scan_moves.request_move(out, Path(summary["inputDir"]), None, None, summary["created"], time.time() - 60)

    class Crash(BaseException):
        pass

    def die(point, path):
        if point == "rename":
            raise Crash()

    with pytest.raises(Crash):
        scan_moves.Mover(out, fault=die).run()
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from src.generic.library import local_data_dir

    local_data_dir().mkdir(parents=True, exist_ok=True)
    (local_data_dir() / "file_moves.json").write_text(json.dumps([str(out)]), encoding="utf-8")
    from agent.app import create_app

    with TestClient(create_app()):
        deadline = time.time() + 30
        while (scan_moves.read_state(out) or {}).get("state") != "done" and time.time() < deadline:
            time.sleep(0.05)
    assert scan_moves.read_state(out)["state"] == "done"
    assert all(Locations(out).path(row).parent.parent.name == "Processed_files" for row in hw.read_rows(_record(out)))


def test_try_again_and_move_now_from_results(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output")  # switch off
    assert _wait_done(client, session_id)["state"] == "done"
    run = response.json()["runDir"]
    bad = client.post("/api/runs/moves/retry", json={"dir": run, "processedDir": str(scans)}, headers=ORIGIN)
    assert bad.status_code == 400 and "itself" in bad.json()["detail"]
    started = client.post("/api/runs/moves/retry", json={"dir": run}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _moved(client, run)["state"] == "done"
    assert (scans / "Processed_files" / "EBDL002" / "a.jpeg").is_file()


# ------------------------------------------------------------------ the count in the result files' names


def test_replace_with_another_count_leaves_only_the_new_files(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "Output"
    first = _session(client)
    assert _start(client, first, scans, root).status_code == 200
    assert _wait_done(client, first)["state"] == "done"
    assert (root / "CSV" / "E2_2.csv").is_file() and (root / "Excel" / "E2_2.xlsx").is_file()
    shutil.copy(SAMPLES[0], scans / "EBDL002" / "c.jpeg")
    plan = client.get("/api/batches/plan", params={"input": str(scans), "output": str(root)}).json()
    assert plan["existing"]["exists"] and plan["existing"]["suggestionName"] == "E2 (2)"
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2").status_code == 200  # Replace it
    status = _wait_done(client, again)
    assert status["state"] == "done"
    assert sorted(path.name for path in (root / "CSV").iterdir()) == ["E2_3.csv"]
    assert sorted(path.name for path in (root / "Excel").iterdir()) == ["E2_3.xlsx"]
    # Keep both: the copy's files carry their own count.
    third = _session(client)
    assert _start(client, third, scans, root, batchName="E2 (2)").status_code == 200
    assert _wait_done(client, third)["state"] == "done"
    assert (root / "CSV" / "E2 (2)_3.csv").is_file() and (root / "CSV" / "E2_3.csv").is_file()
    # Open Excel from Results (no file named) opens the file with the count.
    run = str(root / "Batches" / "E2")
    opened = client.post("/api/runs/open-path", json={"dir": run, "which": "xlsx"}, headers=ORIGIN)
    assert opened.status_code == 200, opened.text
    assert client.opened[-1] == root / "Excel" / "E2_3.xlsx"


# ------------------------------------------------------------------ with WP-A's one writer of a batch's files (finish.files_lock)


def _two_then_three(client, tmp_path):
    """A batch of 2 sheets processed (E2_2.*), then a third scan added: the same bundles with another count."""
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "Output"
    first = _session(client)
    assert _start(client, first, scans, root).status_code == 200
    assert _wait_done(client, first)["state"] == "done"
    assert (root / "CSV" / "E2_2.csv").is_file()
    shutil.copy(SAMPLES[0], scans / "EBDL002" / "c.jpeg")
    return scans, root, root / "Batches" / "E2"


def _another_writer_after_the_finish(monkeypatch, batch: Path, seconds: float) -> dict:
    """Another writer (Save result files from another window) takes the batch's files the moment the run's finish
    exited, and holds them ``seconds``."""
    import inspect
    import threading

    from src.generic import finish

    real = finish.read_finish
    state = {"armed": True, "released": None}
    held = threading.Event()

    def holder() -> None:
        with finish.files_lock(batch):
            held.set()
            time.sleep(seconds)
            state["released"] = time.time()

    def spy(folder, *args, **kwargs):
        if state["armed"] and inspect.stack()[1].function == "run_finish_process":
            state["armed"] = False
            threading.Thread(target=holder, daemon=True).start()
            assert held.wait(10)
        return real(folder, *args, **kwargs)

    monkeypatch.setattr(finish, "read_finish", spy)
    return state


def test_replace_removes_the_old_files_only_after_another_writer_let_them_go(client, tmp_path, monkeypatch):
    scans, root, batch = _two_then_three(client, tmp_path)
    holding = _another_writer_after_the_finish(monkeypatch, batch, 2.0)
    removed = []
    unlink = Path.unlink

    def spy(self, *args, **kwargs):
        if self.name.startswith("E2_2."):
            removed.append(time.time())
        return unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", spy)
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2").status_code == 200  # Replace it
    assert _wait_done(client, again)["state"] == "done"
    assert holding["released"] and removed and min(removed) >= holding["released"]
    assert sorted(path.name for path in (root / "CSV").iterdir()) == ["E2_3.csv"]
    assert sorted(path.name for path in (root / "Excel").iterdir()) == ["E2_3.xlsx"]


def test_replace_leaves_the_old_files_while_another_writer_keeps_them(client, tmp_path, monkeypatch):
    import agent.app

    monkeypatch.setattr(agent.app, "REPLACED_FILES_WAIT", 0.5)
    scans, root, batch = _two_then_three(client, tmp_path)
    _another_writer_after_the_finish(monkeypatch, batch, 4.0)
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2").status_code == 200
    status = _wait_done(client, again)
    assert status["state"] == "done" and not status.get("finishError")
    assert any("were not removed: the result files were being written" in line for line in status.get("warnings") or []), status
    assert sorted(path.name for path in (root / "CSV").iterdir()) == ["E2_2.csv", "E2_3.csv"]


@pytest.mark.parametrize("code", [41, 42])  # the finish failed; the finish was refused (another writer, FINISH_BUSY_EXIT)
def test_replace_removes_nothing_when_the_finish_did_not_write(client, tmp_path, monkeypatch, code):
    import subprocess

    scans, root, batch = _two_then_three(client, tmp_path)
    popen = subprocess.Popen

    def finish_exits(args, *rest, **kwargs):
        if "--finish" in list(args):
            args = [sys.executable, "-c", f"raise SystemExit({code})"]
        return popen(args, *rest, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", finish_exits)
    again = _session(client)
    assert _start(client, again, scans, root, batchName="E2", moveScans="true").status_code == 200
    status = _wait_done(client, again)
    assert status.get("finishError"), status
    if code == 42:
        assert "being written; try again when that is done" in status["finishError"]["error"]
    assert sorted(path.name for path in (root / "CSV").iterdir()) == ["E2_2.csv"]  # the replaced batch's files stay
    time.sleep(0.5)
    assert not (scans / "Processed_files").exists()  # and its scans did not move


def test_save_readings_open_excel_and_move_now_while_another_writer_holds_the_files(client, tmp_path):
    """Neither waits for the files lock nor takes it: Save readings writes files of its own names (with the count),
    Open Excel opens the file there, Move now moves scans (no result file); the lock file is left as it is."""
    import threading

    from src.generic import finish

    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    root = tmp_path / "Output"
    session_id = _session(client)
    assert _start(client, session_id, scans, root).status_code == 200  # the switch off
    assert _wait_done(client, session_id)["state"] == "done"
    batch = root / "Batches" / "E2"
    run_json = batch / ".crator" / "run.json"
    summary = json.loads(run_json.read_text(encoding="utf-8"))
    summary.update(intelligenceColumns=["Q1"], intelligenceOn=True)  # read both ways, so Save readings has two
    run_json.write_text(json.dumps(summary), encoding="utf-8")
    release, held = threading.Event(), threading.Event()

    def hold() -> None:
        with finish.files_lock(batch):
            held.set()
            release.wait(60)

    holder = threading.Thread(target=hold)
    holder.start()
    assert held.wait(10)
    try:
        assert finish.files_busy(batch)
        saved = client.post("/api/runs/export-readings", headers=ORIGIN,
                            json={"dir": str(batch), "readings": ["intelligent"], "formats": ["csv"]})
        assert saved.status_code == 200, saved.text
        assert [Path(path).name.split(" - ")[:2] for path in saved.json()["files"]] == [["E2_2", "Intelligent"]]
        opened = client.post("/api/runs/open-path", json={"dir": str(batch), "which": "xlsx"}, headers=ORIGIN)
        assert opened.status_code == 200, opened.text
        assert client.opened[-1] == root / "Excel" / "E2_2.xlsx"
        moved = client.post("/api/runs/moves/retry", json={"dir": str(batch)}, headers=ORIGIN)  # Move now
        assert moved.status_code == 200, moved.text
        assert _moved(client, str(batch))["state"] == "done"
        assert (scans / "Processed_files" / "EBDL002" / "a.jpeg").is_file()
        assert finish.files_busy(batch)  # still the other writer's
    finally:
        release.set()
        holder.join()
    assert (batch / finish.LOCK_FILE).is_file()
    assert not any(path.name == finish.LOCK_FILE for path in scans.rglob("*"))


def test_the_count_of_a_scans_folder_is_taken_again_once_its_scans_moved(client, tmp_path):
    """ADR-056's count of a scans folder is reused for 30 s; a move out of it drops it, so the Process screen's line
    (and the result files' name) says what the folder holds now."""
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})

    def counted() -> dict:
        for _ in range(200):
            answer = client.get("/api/batches/count", params={"input": str(scans)}).json()
            if answer["state"] != "counting":
                return answer
            time.sleep(0.05)
        raise AssertionError(answer)

    assert counted()["sheets"] == 2
    session_id = _session(client)
    response = _start(client, session_id, scans, tmp_path / "Output", moveScans="true")
    assert response.status_code == 200, response.text
    assert _wait_done(client, session_id)["state"] == "done"
    assert _moved(client, response.json()["runDir"])["state"] == "done"
    assert counted()["sheets"] == 0  # not the 2 counted before the move


def test_files_with_a_count_still_mark_the_batch_as_there(tmp_path):
    from src.generic.result_files import batch_files, batch_taken, free_batch_name

    root = tmp_path / "Output"
    (root / "CSV").mkdir(parents=True)
    (root / "Access").mkdir()
    (root / "CSV" / "E2_1928.csv").write_text("x", encoding="utf-8")
    (root / "CSV" / "E2 (2)_12.csv").write_text("x", encoding="utf-8")
    (root / "CSV" / "E2_M3_500.csv").write_text("x", encoding="utf-8")
    (root / "Access" / "E2_1928_ACCESS_EXPORT_WARNING.txt").write_text("x", encoding="utf-8")
    assert [path.name for path in batch_files(root, "E2")] == ["E2_1928_ACCESS_EXPORT_WARNING.txt", "E2_1928.csv"]
    assert [path.name for path in batch_files(root, "E2 (2)")] == ["E2 (2)_12.csv"]
    assert batch_taken(root, "E2") and batch_taken(root, "E2 (2)") and not batch_taken(root, "E3")
    assert free_batch_name(root, "E2") == "E2 (3)"
    assert [path.name for path in batch_files(root, "E2_M3")] == ["E2_M3_500.csv"]


def test_save_readings_carry_the_count_and_export_selected_keeps_its_own(tmp_path):
    from src.generic.export import export_readings, export_selected
    from src.generic.runstore import load_run
    from tests.test_bundle_batches import _shared_record

    root, record = _shared_record(tmp_path, "E2")
    path = record / ".crator" / "run.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary.update(resultName="E2_6", intelligenceColumns=["Q1"], intelligenceOn=True)
    path.write_text(json.dumps(summary), encoding="utf-8")
    written = export_readings(record, ["intelligent"], ["csv"])
    assert [Path(file).name.split(" - ")[:2] for file in written["files"]] == [["E2_6", "Intelligent"]]
    summary, sheets = load_run(record)
    selected = export_selected(record, summary, sheets[:2], len(sheets))
    assert selected["name"].startswith("E2 - 2 selected - ")


def test_save_readings_files_carry_the_count_and_older_batches_keep_their_names(tmp_path):
    from src.generic.result_files import result_name, result_path

    _template_path, _scans, out = _processed(tmp_path)
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    assert "resultName" not in summary  # not a shared batch: named as before
    assert result_name(out) == "out" and result_path(out, "csv") == out / "out.csv"
    summary.update(resultFiles="shared", resultName="E2_2")
    batch = tmp_path / "Output" / "Batches" / "E2"
    batch.parent.mkdir(parents=True)
    shutil.move(str(out), str(batch))
    (batch / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    assert result_name(batch) == "E2_2"
    assert result_path(batch, "accdb") == tmp_path / "Output" / "Access" / "E2_2.accdb"
