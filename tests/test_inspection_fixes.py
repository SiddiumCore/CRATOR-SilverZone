"""Fixes from the read-only inspection of 24 October 2026 (`inspection.md`, finding ids in each test)."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.test_generic_api import ORIGIN
from tests.test_demo_batches import demo  # noqa: F401  (the demo licence fixture: fake server, enforced licensing)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _where(calls):
    """Record whether the call runs on the event loop (blocking every request) or a worker thread."""
    try:
        asyncio.get_running_loop()
        calls.append("event loop")
    except RuntimeError:
        calls.append("worker")


# ---------------------------------------------------------------------------
# D3: the page plan is lazy
# ---------------------------------------------------------------------------


def test_page_plan_keeps_the_print_order_without_building_the_list():
    from src.design.render import page_plan

    rows = [{"Roll": "1"}, {"Roll": "2"}, {"Roll": "3"}]
    plan = page_plan(rows, 2)
    expected = [(row, copy) for row in rows for copy in range(2)]
    assert list(plan) == expected and plan == expected and len(plan) == 6
    assert [plan[i] for i in range(6)] == expected and plan[-1] == expected[-1] and plan[1:3] == expected[1:3]
    with pytest.raises(IndexError):
        plan[6]
    assert list(page_plan(None, 3)) == [(None, 0), (None, 1), (None, 2)]
    assert list(page_plan([], 0)) == [(None, 0)]
    # 200,000 rows x 100,000 copies: counted and indexed at once, no 20-billion-entry list.
    many = list(range(200_000))
    huge = page_plan(many, 100_000)
    assert len(huge) == 20_000_000_000 and huge[-1] == (many[-1], 99_999) and huge[100_001] == (many[1], 1)


# ---------------------------------------------------------------------------
# D1: a print-time serial step of 0 or below still prints, with a warning
# ---------------------------------------------------------------------------


def _serial_design():
    return {"elements": [{"id": "q", "type": "qr", "x": 30, "y": 30, "size": 20, "name": "Code",
                          "source": {"type": "serial", "prefix": "S", "start": 1, "digits": 4}}]}


def test_plan_warns_when_every_sheet_gets_the_same_serial():
    from src.design.print_jobs import plan_print

    plan = plan_print(_serial_design(), copies=4, serial={"step": 0})
    assert any("same serial number S0001" in w["message"] and w["level"] == "warning" for w in plan["warnings"])
    assert not [w for w in plan["warnings"] if w["level"] == "error"], plan["warnings"]
    # One sheet, or a normal step: no warning.
    for copies, serial in ((1, {"step": 0}), (4, None), (4, {"step": 3})):
        assert not any("same serial" in w["message"] for w in plan_print(_serial_design(), copies=copies, serial=serial)["warnings"])


def test_plan_warns_when_serials_go_below_zero():
    from src.design.print_jobs import plan_print

    plan = plan_print(_serial_design(), copies=4, serial={"start": 2, "step": -1})
    assert any("below zero" in w["message"] and w["level"] == "warning" for w in plan["warnings"]), plan["warnings"]
    counting_down = plan_print(_serial_design(), copies=4, serial={"start": 10, "step": -1})["warnings"]
    assert not any("below zero" in w["message"] for w in counting_down)


# ---------------------------------------------------------------------------
# A1, D2: slow work runs off the event loop
# ---------------------------------------------------------------------------


def test_template_save_duplicate_and_import_run_off_the_event_loop(client, monkeypatch):
    from src.generic.library import TemplateLibrary

    calls = []

    def fake(self, *args, **kwargs):
        _where(calls)
        return {"id": "probe"}

    for name in ("save", "duplicate", "import_file"):
        monkeypatch.setattr(TemplateLibrary, name, fake)
    assert client.post("/api/templates", json={"document": {}}, headers=ORIGIN).status_code == 200
    assert client.post("/api/templates/olympiad-50/duplicate", json={}, headers=ORIGIN).status_code == 200
    imported = client.post("/api/templates/import", files={"file": ("t.json", b"{}", "application/json")}, headers=ORIGIN)
    assert imported.status_code == 200, imported.text
    assert calls == ["worker", "worker", "worker"]


def test_print_data_and_plan_run_off_the_event_loop(client, monkeypatch):
    import src.design.print_jobs as print_jobs

    calls = []
    real_rows, real_plan = print_jobs.load_rows, print_jobs.plan_print

    def rows(*args, **kwargs):
        _where(calls)
        return real_rows(*args, **kwargs)

    def plan(*args, **kwargs):
        _where(calls)
        return real_plan(*args, **kwargs)

    monkeypatch.setattr(print_jobs, "load_rows", rows)
    monkeypatch.setattr(print_jobs, "plan_print", plan)
    uploaded = client.post("/api/print/data", files={"file": ("l.csv", b"Roll\n00012345\n", "text/csv")}, headers=ORIGIN)
    assert uploaded.status_code == 200, uploaded.text
    planned = client.post("/api/print/plan", json={"templateId": "designer-standard-exam-100", "dataId": uploaded.json()["dataId"]},
                          headers=ORIGIN)
    assert planned.status_code == 200, planned.text
    assert calls == ["worker", "worker"]


def test_result_export_and_key_import_run_off_the_event_loop(client, tmp_path, monkeypatch):
    from tests.test_eval_design_api import _run
    from tests.test_generic_api import _inputs
    import src.generic.export as export
    import src.scoring.keys as keys

    output = tmp_path / "results"
    _run(client, _inputs(tmp_path), output)
    calls = []
    real_outputs = export.build_outputs

    def outputs(*args, **kwargs):
        _where(calls)
        return real_outputs(*args, **kwargs)

    def import_key(*args, **kwargs):
        _where(calls)
        return {"answers": {}}

    monkeypatch.setattr(export, "build_outputs", outputs)
    monkeypatch.setattr(keys, "import_key", import_key)
    exported = client.post("/api/runs/export", json={"dir": str(output), "formats": ["csv"]}, headers=ORIGIN)
    assert exported.status_code == 200, exported.text
    imported = client.post("/api/eval/key-import", data={"dir": str(output)},
                           files={"file": ("key.xlsx", b"probe", "application/octet-stream")}, headers=ORIGIN)
    assert imported.status_code == 200, imported.text
    assert calls == ["worker", "worker"]


# ---------------------------------------------------------------------------
# A2, Lc2: a demo ticket the PC does not use gives its scans back
# ---------------------------------------------------------------------------


def _start(client, output, origin):
    from tests.test_demo_batches import ROOT

    session = client.post("/session", headers=origin).json()["sessionId"]
    return client.post(f"/session/{session}/run", data={"templateId": "olympiad-50", "inputDirPath": str(ROOT / "inputs"),
                       "outputDirPath": str(output), "numThreads": 1, "outputFormats": "csv"}, headers=origin)


def _refunded(manager, server):
    from tests.test_demo_batches import wait_for

    def done():
        manager.retry_pending_seals(force=True)
        return server.scans_left == 10000 and not manager._state["pendingSeals"]

    wait_for(done)


def test_refused_start_after_the_ticket_returns_the_scans(demo, tmp_path):
    from tests.test_demo_batches import ORIGIN as DEMO_ORIGIN

    client, server, manager = demo
    blocked = tmp_path / "a file, not a folder"
    blocked.write_text("x", encoding="utf-8")
    response = _start(client, blocked, DEMO_ORIGIN)
    assert response.status_code == 500 and "Failed to prepare the output folder" in response.json()["detail"], response.text
    assert len(server.tickets) == 1  # the ticket was issued and the scans reserved before the refusal
    _refunded(manager, server)
    assert blocked.read_text(encoding="utf-8") == "x"


def test_pc_clock_ahead_returns_the_scans_and_says_why(demo, tmp_path, monkeypatch):
    from tests.test_demo_batches import ORIGIN as DEMO_ORIGIN

    client, server, manager = demo
    monkeypatch.setattr(manager, "_now", lambda: server.now + 7 * 3600)  # the ticket lasts 6 hours
    response = _start(client, tmp_path / "ahead", DEMO_ORIGIN)
    assert response.status_code == 403, response.text
    assert response.json()["code"] == "demo_clock_ahead"
    assert "ahead of the real time" in response.json()["message"]
    assert len(server.tickets) == 1
    _refunded(manager, server)
    assert not (tmp_path / "ahead" / ".crator").exists()


def test_a_ticket_not_signed_for_this_run_is_never_sealed(demo, tmp_path, monkeypatch):
    from licence_helpers import sign
    from tests.test_demo_batches import ORIGIN as DEMO_ORIGIN

    client, server, manager = demo
    real_post = manager._client.post

    def forged(route, body):
        answer = real_post(route, body)
        if route == "demo/ticket":
            return {"ticket": {**answer["ticket"], "sig": sign({"different": True})["sig"]}}
        return answer

    monkeypatch.setattr(manager._client, "post", forged)
    response = _start(client, tmp_path / "forged", DEMO_ORIGIN)
    assert response.status_code == 403 and response.json()["code"] == "demo_ticket_invalid", response.text
    assert not manager._state.get("pendingSeals")


# ---------------------------------------------------------------------------
# E3: the end-of-run record swap waits for a reader instead of failing the run
# ---------------------------------------------------------------------------


def _record(folder, marker):
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(marker, encoding="utf-8")
    (folder / "sheets.jsonl").write_text(marker + "\n", encoding="utf-8")


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename a folder with an open file; macOS does not")
def test_record_swap_waits_while_a_reader_holds_a_file_open(tmp_path):
    import threading
    import time

    from src.generic.run_folders import swap_in_record

    staging, final, previous = tmp_path / ".crator.new", tmp_path / ".crator", tmp_path / ".crator.prev"
    _record(staging, "new")
    _record(final, "old")
    _record(previous, "older")
    reader = (final / "sheets.jsonl").open("r", encoding="utf-8")  # like the Results screen reading the last record
    released = threading.Timer(2.5, reader.close)  # longer than the old 5 x 0.4 s of retries
    released.start()
    started = time.monotonic()
    try:
        swap_in_record(staging, final, previous)
    finally:
        released.cancel()
        reader.close()
    assert time.monotonic() - started >= 2.0
    assert (final / "run.json").read_text(encoding="utf-8") == "new"
    assert (previous / "run.json").read_text(encoding="utf-8") == "old"
    assert not staging.exists()


def test_record_swap_still_gives_up_at_its_deadline(tmp_path, monkeypatch):
    from src.generic.run_folders import swap_in_record

    staging, final, previous = tmp_path / ".crator.new", tmp_path / ".crator", tmp_path / ".crator.prev"
    _record(staging, "new")
    _record(final, "old")
    real_rename = Path.rename

    def refused(self, target):
        if self == final:
            raise PermissionError(13, "TEST: a file inside is open")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", refused)
    now, pauses = [0.0], []

    def pause(seconds):
        pauses.append(seconds)
        now[0] += seconds

    with pytest.raises(PermissionError):
        swap_in_record(staging, final, previous, seconds=10.0, sleep=pause, clock=lambda: now[0])
    assert pauses == [0.1, 0.2, 0.4, 0.8, 1.6, 2.0, 2.0, 2.0]
    assert (final / "run.json").read_text(encoding="utf-8") == "old" and (staging / "run.json").is_file()


# ---------------------------------------------------------------------------
# E4: a result file open in Excel keeps its old contents; the run stays done
# ---------------------------------------------------------------------------


def _read_run(tmp_path):
    from tests.test_generic_api import _inputs
    from src.generic.runner import run_generic

    output = tmp_path / "Results"
    run_generic(_inputs(tmp_path), output, ROOT / "templates/library/olympiad-50", num_threads=1, skip_export=True)
    return output


def test_locked_result_file_keeps_its_old_contents_with_a_warning(tmp_path, monkeypatch):
    import src.generic.export as export

    output = _read_run(tmp_path)
    xlsx = output / "Results.xlsx"
    xlsx.write_bytes(b"previous workbook")
    real_replace = export.os.replace

    def held(source, target):
        if Path(target) == xlsx:
            raise PermissionError(13, "TEST: open in Excel", str(target))
        return real_replace(source, target)

    monkeypatch.setattr(export.os, "replace", held)
    progress = []
    written = export.build_outputs(output, formats=["csv", "xlsx"], progress=progress.append, keep_locked=True)
    assert written["fileWarnings"] == [
        "Results.xlsx is open in another program (Excel?), so it still has the previous results. "
        "Close it, then click Save result files on the Results screen."
    ]
    assert "xlsx" not in written and Path(written["csv"]).is_file()
    assert xlsx.read_bytes() == b"previous workbook"
    assert not [p.name for p in output.iterdir() if ".tmp" in p.name]
    assert any(line.startswith("CRATOR_WARNING message=Results.xlsx is open") for line in progress)
    # Save result files on the Results screen still answers "close it and try again".
    with pytest.raises(PermissionError):
        export.build_outputs(output, formats=["csv", "xlsx"])


def test_locked_csv_also_skips_the_access_database_built_from_it(tmp_path, monkeypatch):
    import src.generic.export as export

    output = _read_run(tmp_path)
    csv_path = output / "Results.csv"
    real_replace = export.os.replace
    monkeypatch.setattr(export.os, "replace", lambda s, t: (_ for _ in ()).throw(PermissionError(13, "TEST", str(t)))
                        if Path(t) == csv_path else real_replace(s, t))
    written = export.build_outputs(output, formats=["csv", "xlsx", "accdb"], keep_locked=True)
    assert written["accdb"] is None and "CSV file is open" in written["accessWarning"]
    assert Path(written["xlsx"]).is_file() and len(written["fileWarnings"]) == 1


@pytest.mark.skipif(os.name != "nt", reason="Excel's lock only exists on Windows")
def test_run_into_a_folder_whose_workbook_is_open_ends_done_with_a_warning(client, tmp_path):
    from tests.test_generic_api import _inputs, _wait_done

    output = tmp_path / "Results"
    output.mkdir()
    workbook = output / "Results.xlsx"
    workbook.write_bytes(b"previous workbook")
    session = client.post("/session", headers=ORIGIN).json()["sessionId"]
    holder = workbook.open("rb")  # held like Excel holds an open workbook
    try:
        started = client.post(f"/session/{session}/run", data={"templateId": "olympiad-50", "inputDirPath": str(_inputs(tmp_path)),
                              "outputDirPath": str(output), "numThreads": "1", "outputFormats": "csv,xlsx"}, headers=ORIGIN)
        assert started.status_code == 200, started.text
        status = _wait_done(client, session)
    finally:
        holder.close()
    assert status["state"] == "done", status
    assert any(w.startswith("Results.xlsx is open in another program") for w in status.get("warnings") or []), status
    assert workbook.read_bytes() == b"previous workbook" and (output / "Results.csv").is_file()


# ---------------------------------------------------------------------------
# U6: a reused process id does not hold an update until it rolls back
# ---------------------------------------------------------------------------


def _process_table(monkeypatch, tables):
    """Successive Windows process lists, the last one repeating."""
    import agent.update_processes as processes

    calls = []

    def rows():
        calls.append(1)
        return tables[min(len(calls), len(tables)) - 1]

    monkeypatch.setattr(processes, "windows_processes", rows)
    monkeypatch.setattr(processes.time, "sleep", lambda seconds: None)
    return calls


def test_update_wait_ignores_ids_windows_gave_to_other_programs(tmp_path, monkeypatch):
    from agent.update_processes import wait_installation_exit

    agent = str(tmp_path / "versions/old/CRATOR.exe")
    _process_table(monkeypatch, [
        [(100, 1, agent), (101, 100, "C:/Tools/worker.exe")],  # the old agent and a child run
        # Both exited between two checks and Windows gave both ids to other programs, one with a child.
        [(100, 8, "C:/Windows/explorer.exe"), (101, 7, "C:/Windows/notepad.exe"), (105, 100, "C:/Tools/other.exe")],
    ])
    alive = {100, 101, 105}
    wait_installation_exit(tmp_path, 100, [], lambda pid: pid in alive, timeout=5)


def test_update_wait_uses_the_programs_recorded_at_hand_over(tmp_path, monkeypatch):
    from agent.update_processes import process_programs, wait_installation_exit

    worker = str(tmp_path / "versions/old/CRATORRunner.exe")
    at_hand_over = [(100, 1, str(tmp_path / "versions/old/CRATOR.exe")), (102, 100, "C:/Tools/helper.exe")]
    programs = process_programs([100, 102], rows=at_hand_over)
    assert set(programs) == {"100", "102"}
    # By the first check both had exited and 102 now belongs to another program.
    _process_table(monkeypatch, [[(102, 9, "C:/Windows/svchost.exe")]])
    wait_installation_exit(tmp_path, 100, [100, 102], lambda pid: pid == 102, timeout=5, programs=programs)
    # A process still running from the installation is always waited for.
    _process_table(monkeypatch, [[(103, 1, worker)]])
    with pytest.raises(Exception, match="still running"):
        wait_installation_exit(tmp_path, 100, [], lambda pid: pid == 103, timeout=0, programs=programs)


def test_update_wait_keeps_waiting_for_the_same_program(tmp_path, monkeypatch):
    from agent.update_processes import wait_installation_exit

    child = "C:/Tools/worker.exe"
    calls = _process_table(monkeypatch, [[(101, 100, child)]] * 3 + [[]])
    states = iter([True, True, True, False])
    wait_installation_exit(tmp_path, 100, [101], lambda pid: pid == 101 and next(states), timeout=5)
    assert len(calls) == 4  # it waited while the same program ran, then returned


# ---------------------------------------------------------------------------
# U7: a copy ahead of the feed is "up to date"; U9: network install roots
# ---------------------------------------------------------------------------


def test_copy_ahead_of_the_feed_is_up_to_date_not_stale(tmp_path, monkeypatch):
    from release_helpers import ReleaseServer, manifest
    from tests.test_signed_updates import manager
    import agent.updater as updater

    server = ReleaseServer()
    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")
    monkeypatch.setenv("CRATOR_RELEASES_BASE", server.url)
    try:
        assert manager(tmp_path).check()["state"] == "available"  # 9.1.0 seen and remembered
        monkeypatch.setattr(updater, "APP_VERSION", "9.2.0")  # then installed from the website
        server.data = manifest(version="9.0.0")  # while the feed still lists an older release
        status = manager(tmp_path).check()
        assert status["state"] == "current" and not status["updateAvailable"], status
        monkeypatch.setattr(updater, "APP_VERSION", "2.0.0")
        assert manager(tmp_path).check()["state"] == "stale"  # replay protection unchanged
    finally:
        server.close()


@pytest.mark.parametrize("final_name,expected", [
    ("\\\\?\\C:\\CRATOR\\update.lock", "C:\\CRATOR\\update.lock"),
    ("\\\\?\\UNC\\server\\share\\CRATOR\\update.lock", "\\\\server\\share\\CRATOR\\update.lock"),
])
def test_final_path_of_a_network_install_is_an_ordinary_path(final_name, expected):
    from pathlib import PureWindowsPath

    from agent.update_files import dos_path

    assert PureWindowsPath(dos_path(final_name)) == PureWindowsPath(expected)


# ---------------------------------------------------------------------------
# E1: box sums on a page whose integral passes 2**31
# ---------------------------------------------------------------------------


def test_box_sums_stay_exact_when_the_integral_wraps():
    import cv2
    import numpy as np

    from src.engine.marks import _box_sums

    page = np.full((2900, 3000), 255, np.uint8)  # 8.7 million white pixels, like A4 at 300 dpi
    page[2840:2900, 2940:3000] = 40  # a filled bubble in the bottom-right corner
    integral = cv2.integral(page)
    assert integral.dtype == np.int32 and int(integral[-1, -1]) < 0  # the running sum wrapped
    # Boxes: one whose lower corners wrap and upper-left corner does not (the broken case),
    # one low on the left (no wrap), one at the top.
    top, left = np.array([2840, 2700, 10]), np.array([2940, 100, 10])
    bottom, right = top + 60, left + 60
    expected = [int(page[t:b, l:r].sum(dtype=np.int64)) for t, l, b, r in zip(top, left, bottom, right)]
    assert _box_sums(integral, top, left, bottom, right).tolist() == expected
    # The old arithmetic (one corner widened) was wrong for the box across the wrap.
    old = (integral[bottom, right].astype(np.int64) - integral[top, right] - integral[bottom, left]
           + integral[top, left])
    assert old.tolist()[0] != expected[0] and old.tolist()[1:] == expected[1:]


def test_box_sums_unchanged_on_normal_pages():
    import cv2
    import numpy as np

    from src.engine.marks import _box_sums

    rng = np.random.default_rng(7)
    page = rng.integers(0, 256, (1754, 1240), dtype=np.uint8)
    integral = cv2.integral(page)
    top, left = rng.integers(0, 1700, 500), rng.integers(0, 1180, 500)
    bottom, right = top + 40, left + 40
    old = (integral[bottom, right].astype(np.int64) - integral[top, right] - integral[bottom, left]
           + integral[top, left])
    new = _box_sums(integral, top, left, bottom, right)
    assert new.dtype == np.int64 and new.tolist() == old.tolist()


# ---------------------------------------------------------------------------
# E5: worker processes that fail late do not make the batch be read twice
# ---------------------------------------------------------------------------


def test_thread_fallback_reads_only_the_sheets_not_read_yet(tmp_path):
    from src.engine import template_documents as documents
    from src.generic import runner
    from tests.test_sheet_engine import BASE

    source = tmp_path / "template"
    template = documents.write_template(source, BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    sheets = [inputs / f"sheet_{index}.png" for index in range(5)]
    for index, path in enumerate(sheets):
        path.write_bytes(f"unreadable scan {index}".encode())
    run = runner.GenericRun(inputs, tmp_path / "output", template, allow_processes=False)
    processor = runner.SheetProcessor(str(template), str(source), None, str(inputs), str(run.output_dir))
    kept = {index: processor.process(index, sheets[index]) for index in (0, 3)}
    read = []
    original = processor.process

    def counting(index, path, *, image_hash=None):
        read.append(index)
        return original(index, path, image_hash=image_hash)

    processor.process = counting
    lines = []
    run.progress = lines.append
    for threads in (1, 3):
        read.clear()
        records = run._run_threads(processor, sheets, threads, dict(kept))
        assert sorted(read) == [1, 2, 4] and [record["i"] for record in records] == [0, 1, 2, 3, 4]
        assert records[0] is kept[0] and records[3] is kept[3]
    assert lines and all("total=5" in line for line in lines)


def test_pool_failure_keeps_what_the_workers_read(tmp_path, monkeypatch):
    from src.engine import template_documents as documents
    from src.generic import runner
    from tests.test_sheet_engine import BASE

    source = tmp_path / "template"
    template = documents.write_template(source, BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for index in range(4):
        (inputs / f"sheet_{index}.png").write_bytes(f"unreadable scan {index}".encode())
    run = runner.GenericRun(inputs, tmp_path / "output", template, num_threads=4, progress=lambda *_: None)
    read = []
    original = runner.SheetProcessor.process

    def counting(self, index, path, *, image_hash=None):
        read.append(index)
        return original(self, index, path, image_hash=image_hash)

    def pool_dies(processor, sheets, processes, threads):
        run._process_results = [original(processor, 0, sheets[0]), None, original(processor, 2, sheets[2]), None]
        raise RuntimeError("TEST: a worker process died")

    monkeypatch.setenv("CRATOR_RUNNER_PROCESSES", "2")
    monkeypatch.setattr(run, "_run_processes", pool_dies)
    monkeypatch.setattr(runner.SheetProcessor, "process", counting)
    summary = run.run()
    assert sorted(read) == [1, 3] and summary["counts"]["total"] == 4


# ---------------------------------------------------------------------------
# S3, S1: grading stops when asked; multiple marks and invalid answers are counted
# ---------------------------------------------------------------------------


from tests.test_checked_sheets import graded  # noqa: E402,F401  (a graded two-student run)


def test_stop_during_checked_sheets_ends_the_grading(graded):
    from agent.jobs import JobCancelled
    from src.scoring.pipeline import CHECKED_STAGE, run_evaluation

    output, _outcome, _result = graded

    def progress(message):
        if message.startswith(CHECKED_STAGE + ":"):
            raise JobCancelled()

    with pytest.raises(JobCancelled):
        run_evaluation(output, formats=[], checked_sheets=True, checked_workers=1, progress=progress)


def test_results_csv_ends_with_multiple_marks_and_invalid(graded, tmp_path):
    import csv

    from src.scoring.pipeline import write_results_csv

    _output, _outcome, result = graded
    path = write_results_csv(tmp_path / "results.csv", result)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    header = rows[0]
    assert header[-2:] == ["Multiple marks", "Invalid"]
    assert header[header.index("Correct"):header.index("Correct") + 4] == ["Correct", "Wrong", "Blank", "Total"]
    assert all(len(row) == len(header) and row[-2].isdigit() and row[-1].isdigit() for row in rows[1:])


def test_counted_columns_add_multiple_marks_and_invalid_only_when_present():
    from src.scoring.excel_results import counted_columns

    base = [("Correct", "correct"), ("Wrong", "wrong"), ("Blank", "blank")]
    assert counted_columns({"summary": {"verdicts": {"multi": 0, "invalid": 0}}}) == base
    assert counted_columns({"summary": {"verdicts": {"multi": 2, "invalid": 0}}}) == base + [("Multiple marks", "multi")]
    assert counted_columns({"summary": {"verdicts": {"multi": 1, "invalid": 3}}}) == base + [
        ("Multiple marks", "multi"), ("Invalid", "invalid")]


# ---------------------------------------------------------------------------
# S6: the percentage chart colours only bands wholly below the pass mark
# ---------------------------------------------------------------------------


def test_band_with_the_pass_mark_is_not_coloured_below_it():
    from src.scoring.engine import percent_bands
    from src.scoring.report_pdf import bands_below_pass

    bands = percent_bands([])
    assert bands_below_pass(bands, 33) == [True, True, True, False, False, False, False, False, False, False]
    assert bands_below_pass(bands, 40) == [True, True, True, True, False, False, False, False, False, False]
    assert bands_below_pass(bands, 100) == [True] * 9 + [False]  # 100% passes and is in the last band
    assert bands_below_pass(bands, None) == [False] * 10


# ---------------------------------------------------------------------------
# Lc4: the integrity banner does not flash "damaged" during a retry
# ---------------------------------------------------------------------------


def test_integrity_result_is_published_only_after_the_retries(tmp_path):
    import threading

    from src.licensing.integrity import IntegrityCheck, IntegrityResult

    first_failed, release = threading.Event(), threading.Event()
    answers = [IntegrityResult(False, "io_error"), IntegrityResult(True, "ok")]

    def verify(root, *, version=None, build=None):
        answer = answers.pop(0)
        if not answer.ok:
            first_failed.set()
        return answer

    check = IntegrityCheck(tmp_path, enabled=True, verify=verify, retry_pause=0.5)
    check.start()
    assert first_failed.wait(5)
    assert check.state == "pending" and check.result is None  # not "damaged" while retrying
    assert check.done.wait(5) and check.result.ok


# ---------------------------------------------------------------------------
# U2: a deleted "previous" version folder does not stop an intact installation
# ---------------------------------------------------------------------------


def test_missing_previous_version_still_starts_and_updates(tmp_path, monkeypatch):
    from agent import updater
    from agent.update_files import UpdateError, atomic_metadata, installed_root, read_pointer
    from versioned_helpers import fake_processes, staged_transaction

    monkeypatch.setenv("CRATOR_RELEASE_TEST_KEYS", "1")  # the TEST release key, as in test_versioned_updater
    root, _package, payload = staged_transaction(tmp_path)
    active = read_pointer(root)["active"]
    atomic_metadata(root / "current.json", {"active": active, "previous": "versions/1.9.0-deleted"})
    assert read_pointer(root)["previous"] == "versions/1.9.0-deleted"
    assert installed_root(root / active) == root
    launches = fake_processes(monkeypatch)
    assert updater.apply_staged_update(payload) == 0
    assert read_pointer(root) == {"active": "versions/9.1.0-new_TEST", "previous": active}
    assert [args for _folder, args, _nonce, _process in launches] == [["--updated-from", updater.APP_VERSION]]
    for unsafe in ("versions/../outside", "other/1.9.0", ""):
        atomic_metadata(root / "current.json", {"active": "versions/9.1.0-new_TEST", "previous": unsafe})
        with pytest.raises(UpdateError):
            read_pointer(root)


# ---------------------------------------------------------------------------
# U5: the launcher stays frozen from release to release
# ---------------------------------------------------------------------------


@pytest.fixture
def launcher_lab(tmp_path, monkeypatch):
    import hashlib
    import json

    from tools.nuitka import release_build as build

    frozen_bytes = b"TEST frozen launcher"
    pinned = hashlib.sha256(frozen_bytes).hexdigest()
    sources = {"build/launcher/crator_launcher.c": "a" * 64, "build/launcher/build_launcher.ps1": "b" * 64}
    lock = tmp_path / "launcher.lock.json"
    lock.write_text(json.dumps({"sha256": pinned, "sources": sources, "since": "2.0.0"}), encoding="utf-8")
    frozen = tmp_path / "frozen" / "CRATOR.exe"
    current = dict(sources)
    monkeypatch.setattr(build, "LAUNCHER_LOCK", lock)
    monkeypatch.setattr(build, "FROZEN_LAUNCHER", frozen)
    monkeypatch.setattr(build, "launcher_sources", lambda: dict(current))

    class Builder:
        def __init__(self):
            self.output, self.runs = frozen_bytes, 0

        def run(self, name, args):
            assert name == "launcher"
            self.runs += 1
            Path(args[-1]).write_bytes(self.output)

    return build, Builder(), frozen, lock, pinned, current, tmp_path


def test_frozen_launcher_is_reused_and_never_rebuilt(launcher_lab):
    build, builder, frozen, _lock, pinned, _current, tmp_path = launcher_lab
    frozen.parent.mkdir()
    frozen.write_bytes(b"TEST frozen launcher")
    target = tmp_path / "package" / "CRATOR.exe"
    target.parent.mkdir()
    assert build.place_launcher(builder, target, mode="production", version="2.0.1") == pinned
    assert builder.runs == 0 and target.read_bytes() == b"TEST frozen launcher"


def test_launcher_built_when_missing_is_kept_only_if_identical(launcher_lab):
    build, builder, frozen, _lock, pinned, _current, tmp_path = launcher_lab
    target = tmp_path / "CRATOR.exe"
    assert build.place_launcher(builder, target, mode="production", version="2.0.1") == pinned
    assert builder.runs == 1 and frozen.read_bytes() == b"TEST frozen launcher"
    frozen.unlink()
    builder.output = b"TEST other compiler"  # same source, other bytes
    with pytest.raises(ValueError, match="differs from the frozen one"):
        build.place_launcher(builder, target, mode="production", version="2.0.1")
    assert not frozen.exists()
    assert build.place_launcher(builder, target, mode="test", version="2.0.1") != pinned  # test build: warning


def test_changed_launcher_source_needs_new_launcher(launcher_lab):
    import json

    build, builder, frozen, lock, pinned, current, tmp_path = launcher_lab
    current["build/launcher/crator_launcher.c"] = "c" * 64
    target = tmp_path / "CRATOR.exe"
    with pytest.raises(ValueError, match="launcher source"):
        build.place_launcher(builder, target, mode="production", version="2.0.1")
    assert builder.runs == 0
    builder.output = b"TEST new launcher"
    actual = build.place_launcher(builder, target, mode="production", version="2.0.1", new_launcher=True)
    assert actual != pinned and frozen.read_bytes() == b"TEST new launcher"
    saved = json.loads(lock.read_text(encoding="utf-8"))
    assert saved["sha256"] == actual and saved["since"] == "2.0.1" and saved["sources"] == current
    # The next release reuses it without rebuilding.
    builder.runs = 0
    assert build.place_launcher(builder, target, mode="production", version="2.0.2") == actual and builder.runs == 0


def test_repository_launcher_lock_pins_the_shipped_launcher():
    import json

    from tools.nuitka import release_build as build

    lock = json.loads(build.LAUNCHER_LOCK.read_text(encoding="utf-8"))
    assert set(lock) >= {"sha256", "sources", "since"} and set(lock["sources"]) == set(build.LAUNCHER_SOURCES)
    assert len(lock["sha256"]) == 64 and all(len(value) == 64 for value in lock["sources"].values())
    assert lock["sources"] == build.launcher_sources()  # the committed source is the source of the pinned launcher


# ---------------------------------------------------------------------------
# App icon (owner, 25 October 2026): the root launcher carries the same icon as the app
# ---------------------------------------------------------------------------


def test_the_launcher_icon_is_the_app_icon_and_part_of_the_frozen_launcher():
    from tools.nuitka import release_build as build

    launcher = ROOT / "build/launcher"
    assert (launcher / "crator.ico").read_bytes() == (ROOT / "web/public/icon.ico").read_bytes()
    assert '1 ICON "crator.ico"' in (launcher / "crator_launcher.rc").read_text(encoding="utf-8")
    script = (launcher / "build_launcher.ps1").read_text(encoding="utf-8")
    assert "rc /nologo" in script and "crator_launcher.rc" in script
    # A new icon or resource file changes the launcher, so the frozen-launcher check must see it.
    assert {"build/launcher/crator_launcher.rc", "build/launcher/crator.ico"} <= set(build.LAUNCHER_SOURCES)


def test_the_launcher_icon_is_fingerprinted_byte_for_byte(tmp_path):
    from tools.nuitka import release_build as build

    for name in build.LAUNCHER_SOURCES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"line one\r\nline two\n")
    first = build.launcher_sources(tmp_path)
    # Text sources ignore line endings; the binary icon does not.
    (tmp_path / "build/launcher/crator_launcher.c").write_bytes(b"line one\nline two\n")
    (tmp_path / "build/launcher/crator.ico").write_bytes(b"line one\nline two\n")
    second = build.launcher_sources(tmp_path)
    assert second["build/launcher/crator_launcher.c"] == first["build/launcher/crator_launcher.c"]
    assert second["build/launcher/crator.ico"] != first["build/launcher/crator.ico"]


def test_the_release_harnesses_accept_the_current_terms():
    # The gate harness and the OMR smoke accepted a fixed "2026-10-2"; after the 13 October legal update the app
    # refused their batches with terms_required (found running the 2.1.0 release gates, 25 October 2026).
    from src.licensing.legal import current_terms as app_check, versions
    from tools.nuitka.smoke_release import current_terms

    terms = current_terms()
    assert (terms["version"], terms["privacyVersion"]) == (versions()["version"], versions()["privacyVersion"])
    assert app_check(terms) == terms  # the app's own check accepts it
    source = (ROOT / "tools/nuitka/release_gates.py").read_text(encoding="utf-8") + (
        ROOT / "tools/nuitka/smoke_release.py").read_text(encoding="utf-8")
    assert '"version": "20' not in source  # no fixed terms version left in either harness
    # The update gate expected a fixed "2.0.1" after updating; it now expects the version the feed offered.
    assert 'else "2.0.1"' not in source and 'checked["latestVersion"]' in source


def test_the_app_icon_files_have_every_windows_size_and_the_mac_tile():
    from PIL import Image

    sizes = {(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)}
    assert set(Image.open(ROOT / "web/public/icon.ico").info["sizes"]) == sizes
    tile = Image.open(ROOT / "web/public/icon.png")
    assert tile.size == (1024, 1024) and tile.mode == "RGBA"
    # Apple's grid: transparent outside the 824 px tile, which starts 100 px in (the Mac .icns is made from it).
    assert tile.getpixel((40, 512))[3] == 0 and tile.getpixel((512, 512))[3] == 255
    assert set(Image.open(ROOT / "website/assets/favicon.ico").info["sizes"]) >= {(16, 16), (32, 32)}
    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    assert 'rel="icon" href="/icon.ico"' in html and 'rel="apple-touch-icon" href="/icon.png"' in html


# ---------------------------------------------------------------------------
# U12: the recent-results registry keeps a damaged file and writes through its own temp file
# ---------------------------------------------------------------------------


def test_damaged_registry_is_kept_and_no_temp_file_is_left(tmp_path):
    from agent.registry import RunRegistry

    path = tmp_path / "recent_runs.json"
    path.write_text("{not json", encoding="utf-8")
    registry = RunRegistry(path)
    registry.add(tmp_path / "Unit Test 7")
    assert (tmp_path / "recent_runs.bad.json").read_text(encoding="utf-8") == "{not json"
    assert registry.is_known(tmp_path / "Unit Test 7")
    registry.add(tmp_path / "Unit Test 8")
    assert (tmp_path / "recent_runs.bad.json").read_text(encoding="utf-8") == "{not json"  # a good file is never moved
    assert sorted(p.name for p in tmp_path.iterdir()) == ["recent_runs.bad.json", "recent_runs.json"]


# ---------------------------------------------------------------------------
# D5: markers reaching past the band where reading looks for them get a warning (never an error)
# ---------------------------------------------------------------------------


def test_markers_outside_the_search_band_get_a_warning():
    from src.design.model import lint
    from src.design.print_jobs import plan_print

    a5 = {"page": {"size": "A5"}, "markers": {"size": 9, "inset": 34},
          "elements": [{"id": "m", "type": "mcq", "x": 50, "y": 60, "questions": 3}]}
    issues = [issue for issue in lint(a5) if issue.get("code") == "marker_reach"]
    assert len(issues) == 1 and issues[0]["level"] == "warning" and "Lower the marker Inset" in issues[0]["message"]
    planned = plan_print(a5)
    assert any("Corner markers reach" in w["message"] and w["level"] == "warning" for w in planned["warnings"])
    assert not [w for w in planned["warnings"] if w["level"] == "error"]
    a4 = dict(a5, page={"size": "A4"}, markers={"size": 9, "inset": 6})
    assert not [issue for issue in lint(a4) if issue.get("code") == "marker_reach"]


# ---------------------------------------------------------------------------
# D7, D8: the print preview shows its copy number; a "- " line in a box without bullets
# ---------------------------------------------------------------------------


def _pdf_text(pdf):
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(pdf)
    try:
        page = document[0].get_textpage()
        text = page.get_text_range()
        boxes = [page.get_charbox(index) for index in range(page.count_chars())]
        return text, boxes
    finally:
        document.close()


def test_preview_of_a_later_copy_shows_its_copy_number(monkeypatch):
    from src.design.render import render_pdf_bytes

    design = {"elements": [{"id": "t", "type": "text", "x": 30, "y": 40, "w": 80, "h": 10, "text": "Copy {copy} of row"},
                           {"id": "m", "type": "mcq", "x": 30, "y": 70, "questions": 3}]}
    assert "Copy 1 of row" in _pdf_text(render_pdf_bytes(design, copies=1))[0]
    assert "Copy 3 of row" in _pdf_text(render_pdf_bytes(design, copies=1, copy_offset=2))[0]


def test_print_preview_endpoint_passes_the_copy(client, monkeypatch):
    import numpy as np

    from src.design import render
    from src.design.model import normalize_design
    from tests.test_generic_api import ORIGIN

    design = normalize_design({"elements": [{"id": "m", "type": "mcq", "x": 30, "y": 90, "questions": 3}]})
    saved = client.post("/api/design/save", json={"design": design, "name": "Copy preview"}, headers=ORIGIN)
    assert saved.status_code == 200, saved.text
    seen = []

    def fake(document, **kwargs):
        seen.append((kwargs["page_index"], kwargs["copy_index"]))
        return np.full((20, 20, 3), 255, np.uint8)

    monkeypatch.setattr(render, "render_page_png", fake)
    body = {"templateId": saved.json()["template"]["id"], "copies": 3, "width": 300}
    for page in (0, 1, 2, 4):
        assert client.post("/api/print/preview", json={**body, "page": page}, headers=ORIGIN).status_code == 200
    assert seen == [(0, 0), (1, 1), (2, 2), (2, 2)]  # one blank row x 3 copies: page 4 is the last


def test_dash_line_in_a_box_without_bullets_is_not_printed_over_its_bullet():
    from src.design.render import render_pdf_bytes

    for bullets in (False, True):
        design = {"elements": [{"id": "i", "type": "instructions", "x": 30, "y": 40, "w": 120, "h": 30,
                                "text": "Plain line\n- Use a pen", "bullets": bullets},
                               {"id": "m", "type": "mcq", "x": 30, "y": 90, "questions": 3}]}
        text, boxes = _pdf_text(render_pdf_bytes(design))
        bullet = text.index("\u2022", text.index("Plain line") + 10) if not bullets else text.rindex("\u2022")
        letter = text.index("Use a pen")
        assert boxes[letter][0] > boxes[bullet][2] + 0.5, (bullets, boxes[bullet], boxes[letter])
        plain = text.index("Plain line")
        if not bullets:  # an ordinary line of a box without bullets keeps no indent
            assert abs(boxes[plain][0] - boxes[bullet][0]) < 1.0


# ---------------------------------------------------------------------------
# D9, D10: the design fallback thumbnail keeps the logo; editing keeps the created date
# ---------------------------------------------------------------------------


def test_design_thumbnail_fallback_uses_the_template_folder_for_logos(tmp_path, monkeypatch):
    import shutil

    import numpy as np

    from src.design import render
    from src.generic import thumbnails

    folder = tmp_path / "designer-quick-test-50"
    shutil.copytree(Path(__file__).resolve().parents[1] / "templates/library/designer-quick-test-50", folder)
    (folder / "reference.jpg").unlink()
    calls = []

    def fake(document, **kwargs):
        calls.append(kwargs.get("asset_dir"))
        return np.full((40, 30, 3), 255, np.uint8)

    monkeypatch.setattr(render, "render_page_png", fake)
    thumbnails.render_thumbnail(folder)
    assert calls == [folder]


def test_saving_a_template_again_keeps_the_date_it_was_created(client):
    from src.design.model import normalize_design
    from tests.test_generic_api import ORIGIN

    design = normalize_design({"elements": [{"id": "m", "type": "mcq", "x": 30, "y": 90, "questions": 3}]})
    first = client.post("/api/design/save", json={"design": design, "name": "Kept date"}, headers=ORIGIN)
    assert first.status_code == 200, first.text
    template_id = first.json()["template"]["id"]
    created = client.get(f"/api/templates/{template_id}").json()["document"]["crator"]["created"]
    again = client.post("/api/design/save", json={"design": design, "name": "Kept date", "templateId": template_id},
                        headers=ORIGIN)
    assert again.status_code == 200, again.text
    meta = client.get(f"/api/templates/{template_id}").json()["document"]["crator"]
    assert meta["created"] == created and meta["updated"] >= created


# ---------------------------------------------------------------------------
# D11: print check row numbers are the rows of the file (empty rows counted)
# ---------------------------------------------------------------------------


def test_print_check_names_rows_as_numbered_in_the_file(client):
    from src.design.model import normalize_design
    from src.design.print_jobs import load_rows, plan_print
    from tests.test_generic_api import ORIGIN

    data = b"Roll,Name\n1001,ASHA\n\n,,\n,RAVI\n1004,MEERA\n"
    columns, rows = load_rows(data, filename="list.csv")
    assert [row["Name"] for row in rows] == ["ASHA", "RAVI", "MEERA"] and rows.lines == [1, 4, 5]
    design = normalize_design({"elements": [
        {"id": "m", "type": "mcq", "x": 30, "y": 90, "questions": 3},
        {"id": "code", "type": "barcode", "x": 40, "y": 40, "w": 60, "h": 15, "name": "Code",
         "source": {"type": "column", "column": "Roll"}},
    ]})
    empty = [w for w in plan_print(design, rows=rows, columns=columns)["warnings"] if "empty 'Roll'" in w["message"]]
    assert empty and empty[0]["rows"] == [4]
    plain = [w for w in plan_print(design, rows=list(rows), columns=columns)["warnings"] if "empty 'Roll'" in w["message"]]
    assert plain[0]["rows"] == [2]  # a plain list keeps positions (lists uploaded before the change)
    # Through the app: the upload keeps the numbers for the check.
    saved = client.post("/api/design/save", json={"design": design, "name": "Row numbers"}, headers=ORIGIN)
    uploaded = client.post("/api/print/data", files={"file": ("list.csv", data, "text/csv")}, headers=ORIGIN).json()
    assert uploaded["count"] == 3
    planned = client.post("/api/print/plan", json={"templateId": saved.json()["template"]["id"],
                                                   "dataId": uploaded["dataId"]}, headers=ORIGIN).json()
    assert [w["rows"] for w in planned["warnings"] if "empty 'Roll'" in w["message"]] == [[4]]


# ---------------------------------------------------------------------------
# U2 in the native launcher: a deleted previous version folder does not stop CRATOR
# ---------------------------------------------------------------------------


if os.name == "nt":
    from tests.test_launcher import installation, journal, launch, native_binaries  # noqa: E402,F401


@pytest.mark.skipif(os.name != "nt", reason="Win32 launcher")
def test_native_launcher_carries_the_app_icon(native_binaries):
    import ctypes

    launcher, _payload = native_binaries
    assert ctypes.windll.shell32.ExtractIconExW(str(launcher), -1, None, None, 0) == 1


@pytest.mark.skipif(os.name != "nt", reason="Win32 launcher")
def test_native_launcher_starts_when_the_previous_version_folder_was_deleted(installation, tmp_path):
    from agent.update_files import atomic_metadata

    atomic_metadata(installation / "current.json", {"active": "versions/1.0.0-old", "previous": "versions/0.9.0-deleted"})
    result = launch(installation, tmp_path)
    assert Path(result["cwd"]).name == "1.0.0-old"


@pytest.mark.skipif(os.name != "nt", reason="Win32 launcher")
@pytest.mark.parametrize("previous", ["versions/../outside", "C:/outside", "versions/x\\child", "versions/"])
def test_native_launcher_still_refuses_an_unsafe_previous_reference(installation, tmp_path, previous):
    from agent.update_files import atomic_metadata

    atomic_metadata(installation / "current.json", {"active": "versions/1.0.0-old", "previous": previous})
    launch(installation, tmp_path, expect_error=True)


@pytest.mark.skipif(os.name != "nt", reason="Win32 launcher")
def test_native_recovery_works_when_the_old_previous_folder_was_deleted(installation, tmp_path):
    import json

    from agent.update_files import atomic_metadata

    journal(installation, "switched")
    state = json.loads((installation / "update-state.json").read_bytes())
    state["oldPrevious"] = "versions/0.9.0-deleted"
    atomic_metadata(installation / "update-state.json", state)
    result = launch(installation, tmp_path)
    assert Path(result["cwd"]).name == "1.0.0-old"
    assert json.loads((installation / "update-state.json").read_bytes())["phase"] == "rolled_back"
    assert json.loads((installation / "current.json").read_bytes()) == {
        "active": "versions/1.0.0-old", "previous": "versions/0.9.0-deleted"}


# ---------------------------------------------------------------------------
# Reading validation of 25 October 2026: P1 (the marker size search) and P4 (stage watcher)
# ---------------------------------------------------------------------------


def _main_marker_template():
    from src.engine import SheetTemplate, load_settings

    return SheetTemplate(ROOT / "templates" / "main" / "template.json", load_settings(ROOT / "templates" / "config.json"))


def _marker_step(template):
    from src.engine.steps import MarkerCrop

    return next(step for step in template.steps if isinstance(step, MarkerCrop))


def _scripted_scores(monkeypatch, step, scores):
    """Every size's four corner scores as given (index -> scores; others 0.1); returns the sizes measured."""
    measured = []

    def match(regions, offsets, marker):
        index = next(i for i, (_, m) in enumerate(step.sizes) if m is marker)
        measured.append(index)
        values = scores.get(index, (0.1, 0.1, 0.1, 0.1))
        return max(values), [(i, i, value) for i, value in enumerate(values)]

    monkeypatch.setattr(step, "_match", match)
    return measured


def _input_page(template):
    import cv2
    from src.engine.imaging import scale_to

    scan = cv2.imread(str(ROOT / "inputs" / "Input_1.jpeg"), cv2.IMREAD_GRAYSCALE)
    return scale_to(scan, template.settings.dimensions.processing_width, template.settings.dimensions.processing_height)


def test_the_marker_hint_is_kept_when_it_clearly_finds_all_four_markers(monkeypatch):
    # P1: the hint (40 %, the last size) and its one neighbour are measured; the hint beats it and
    # every corner clears the threshold by HINT_MARGIN, so no other size is measured.
    template = _main_marker_template()
    step = _marker_step(template)
    last = len(step.sizes) - 1
    measured = _scripted_scores(monkeypatch, step, {last: (0.7, 0.7, 0.7, 0.7), last - 1: (0.5,) * 4, 0: (0.9, 0.2, 0.2, 0.2)})
    found = step.best_size(_input_page(template), hint=step.sizes[last][0])
    assert found[0] == step.sizes[last][0] and sorted(measured) == [last - 1, last]


@pytest.mark.parametrize("hint_scores, other, expected", [
    ((0.35,) * 4, {5: (0.6,) * 4}, 5),  # the hint passes, but not by the margin: full search
    ((0.7,) * 4, {9: (0.8,) * 4}, 9),  # a neighbour beats the hint: full search
])
def test_a_marker_hint_that_is_not_clear_falls_back_to_the_full_search(monkeypatch, hint_scores, other, expected):
    template = _main_marker_template()
    step = _marker_step(template)
    last = len(step.sizes) - 1
    measured = _scripted_scores(monkeypatch, step, {last: hint_scores, **other})
    found = step.best_size(_input_page(template), hint=step.sizes[last][0])
    assert found[0] == step.sizes[expected][0]
    assert sorted(measured) == list(range(len(step.sizes)))  # every size once: nothing measured twice


def test_the_marker_hint_gives_the_full_search_answer_on_the_bundled_sheets():
    # P1 on every bundled marker design (main, UmarFarootAPS, sample1, sample5).
    import cv2
    from src.engine import SheetTemplate, load_settings
    from tests.test_sheet_engine import _marker_cases

    for template_path, scan_path in _marker_cases():
        config = template_path.parent / "config.json"
        settings = load_settings(config if config.exists() else None)
        template = SheetTemplate(template_path, settings)
        step = _marker_step(template)
        scan = cv2.imread(str(scan_path), cv2.IMREAD_GRAYSCALE)
        page = cv2.resize(scan, (settings.dimensions.processing_width, settings.dimensions.processing_height))
        for earlier in template.steps[: template.steps.index(step)]:
            page = earlier.apply(page, scan_path)[0]
        full = step.best_size(page.copy())
        hinted = step.best_size(page.copy(), hint=full[0])
        assert (hinted[0], hinted[2]) == (full[0], full[2]), scan_path.name


def test_a_batch_learns_its_marker_size_from_its_first_clear_sheet(tmp_path):
    # P1: the first sheet in file order that clearly shows its four markers gives the size every reader
    # tries first; an unreadable file is skipped; worker processes get the size through args.
    import shutil

    from src.generic import runner

    source = tmp_path / "main"
    shutil.copytree(ROOT / "templates" / "main", source)
    processor = runner.SheetProcessor(str(source / "template.json"), str(source), None, str(tmp_path), str(tmp_path / "out"))
    assert _marker_step(processor.template()).size_hint is None
    broken = tmp_path / "0_broken.jpg"
    broken.write_bytes(b"not an image")
    factor = processor.learn_marker_hint([broken, ROOT / "inputs" / "Input_1.jpeg"])
    assert factor == 0.4  # the main template's marker matches at 40 % on the bundled sheet
    assert _marker_step(processor.template()).size_hint == factor and processor.args[-1] == factor
    assert _marker_step(runner.SheetProcessor(*processor.args).template()).size_hint == factor


def test_the_stage_watcher_waits_longer_when_a_listing_is_slow(tmp_path, monkeypatch):
    # P4: listing costs about 1 ms per 1,000 files; the watcher waits at least 20 times as long as a
    # listing took, and a quick listing still repeats every 50 ms.
    import os as real_os
    import threading
    from types import SimpleNamespace

    from src.generic import handwriting

    clock = {"now": 1000.0, "cost": 0.010}
    waits = []

    def scandir(folder):
        clock["now"] += clock["cost"]
        return real_os.scandir(folder)

    def sleep(seconds):
        waits.append(round(seconds, 6))
        clock["cost"] = 0.001
        if len(waits) == 2:
            watcher._closed = True

    monkeypatch.setattr(handwriting, "os", SimpleNamespace(scandir=scandir))
    monkeypatch.setattr(handwriting, "time", SimpleNamespace(monotonic=lambda: clock["now"], sleep=sleep))
    monkeypatch.setattr(handwriting, "threading", SimpleNamespace(
        Condition=threading.Condition, Thread=lambda **kwargs: SimpleNamespace(start=lambda: None)))
    watcher = handwriting.StagedMatrices(tmp_path, [1240, 1760])
    watcher._watch()
    assert waits == [0.2, 0.05]
