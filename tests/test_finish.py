"""The finish (src/generic/finish.py, ADR-056): the result files written one sheet at a time are the files launch wrote
with the whole batch in memory; Excel past its row limit; Access past its limits; the steps, their record and a finish
that fails."""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from src.generic import export, finish, runstore
from tests.test_overlay import make_record


def launch_build_outputs(output_dir, formats):
    """export.build_outputs as launch (97f0290) wrote the CSV and the Excel workbook: the oracle."""
    summary, sheets = runstore.load_run(output_dir)
    shown = runstore.write_current_counts(output_dir, sheets)
    header, rows = export.table_rows(summary, sheets)
    csv_path = export.result_path(output_dir, "csv", summary)
    export.write_csv(csv_path, header, rows)
    if "xlsx" in formats:
        export.write_xlsx(export.result_path(output_dir, "xlsx", summary), header, rows, summary, sheets,
                          extra_info=export.reading_info(summary, export.intelligence_on(summary)))
    return shown


def workbook_parts(path):
    with zipfile.ZipFile(path) as book:
        return {name: book.read(name) for name in book.namelist() if name != "docProps/core.xml"}


@pytest.mark.parametrize("handwriting", ["full", "part", "none"])
def test_the_files_are_launchs_files(tmp_path, handwriting):
    old = make_record(tmp_path, 120, 11, handwriting, under="old")
    new = make_record(tmp_path, 120, 11, handwriting, under="new")
    shown = launch_build_outputs(old, ["csv", "xlsx"])
    written = export.build_outputs(new, formats=["csv", "xlsx"])
    name = new.name
    assert (new / f"{name}.csv").read_bytes() == (old / f"{name}.csv").read_bytes()
    assert workbook_parts(new / f"{name}.xlsx") == workbook_parts(old / f"{name}.xlsx")
    assert written["counts"] == {key: shown[key] for key in ("total", "ok", "review", "error")}
    assert (new / ".crator" / "counts.json").read_bytes() == (old / ".crator" / "counts.json").read_bytes()
    assert not list(new.glob("*.tmp*")) and not list(new.glob("*.finishing*"))


def test_excel_goes_on_in_a_second_worksheet_past_its_row_limit(tmp_path, monkeypatch):
    out = make_record(tmp_path, 25, 12, "none")
    monkeypatch.setattr(export, "XLSX_MAX_ROWS", 11)  # 10 sheets a worksheet
    export.build_outputs(out, formats=["csv", "xlsx"])
    import openpyxl

    book = openpyxl.load_workbook(out / f"{out.name}.xlsx")
    assert book.sheetnames == ["Results", "Results (2)", "Results (3)", "Run info"]
    assert [book[name].max_row for name in book.sheetnames[:3]] == [11, 11, 6]
    assert [cell.value for cell in book["Results (2)"][1]] == [cell.value for cell in book["Results"][1]]
    files = [book[name].cell(row, 1).value for name in book.sheetnames[:3] for row in range(2, book[name].max_row + 1)]
    assert files == [sheet["file"] for sheet in runstore.load_run(out)[1]]
    notes = {row[0].value: row[1].value for row in book["Run info"].iter_rows()}
    assert "Results (2), Results (3)" in notes["Note"] and notes["Sheets"] == 25


def test_access_limits_are_stated_not_tried():
    assert finish.access_problem(100_000, 80) is None
    assert "255 columns" in finish.access_problem(10, 300)
    assert "2 GB" in finish.access_problem(2_000_000, 80)


def test_a_csv_held_open_keeps_its_contents_and_is_reported(tmp_path, monkeypatch):
    out = make_record(tmp_path, 20, 13, "none")
    export.build_outputs(out, formats=["csv"])
    before = (out / f"{out.name}.csv").read_bytes()
    runstore.save_edit(out, "scans/S0001.jpg", values={"Q1": "D"})
    real = export.os.replace

    def held(source, target):
        if str(target).endswith(".csv"):
            raise PermissionError(13, "in use", str(target))
        return real(source, target)

    monkeypatch.setattr(export.os, "replace", held)
    with pytest.raises(export.LockedOutput):
        export.build_outputs(out, formats=["csv", "xlsx"])
    assert not (out / f"{out.name}.xlsx").exists()  # nothing replaced when the CSV could not be (as before)
    written = export.build_outputs(out, formats=["csv", "xlsx"], keep_locked=True)
    assert (out / f"{out.name}.csv").read_bytes() == before and "xlsx" in written
    assert written["fileWarnings"] and "open in another program" in written["fileWarnings"][0]


def test_the_steps_are_announced_and_recorded(tmp_path):
    out = make_record(tmp_path, 30, 14, "none")
    lines = []
    result = finish.run_finish(out, ["csv", "xlsx"], progress=lines.append, run_id="r1")
    steps = [line.split()[1] for line in lines if line.startswith("CRATOR_FINISH")]
    assert list(dict.fromkeys(steps)) == ["step=check", "step=files"]
    assert any("Writing the CSV and Excel files: 30 of 30 sheets (step 2 of 2)" in line for line in lines)
    state = finish.read_finish(out)
    assert state["state"] == "done" and state["runId"] == "r1" and state["written"]["csv"] == result["written"]["csv"]


def test_a_failed_step_is_recorded_and_leaves_the_record(tmp_path, monkeypatch):
    out = make_record(tmp_path, 30, 15, "none")
    record = (out / ".crator" / "sheets.jsonl").read_bytes()

    def full(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(export, "write_xlsx", full)
    with pytest.raises(OSError):
        finish.run_finish(out, ["csv", "xlsx"])
    state = finish.read_finish(out)
    assert state["state"] == "failed" and state["step"] == "files" and "disk is full" in state["error"]
    assert (out / ".crator" / "sheets.jsonl").read_bytes() == record
    assert not list(out.glob("*.csv")) and not list(out.glob("*.tmp"))


def test_the_handwriting_of_a_stopped_reading_is_kept(tmp_path):
    out = make_record(tmp_path, 20, 16, "none")
    stage = tmp_path / "stage"
    stage.mkdir()
    rows = [json.loads(line) for line in (make_record(tmp_path / "hw", 20, 16, "part") / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    from src.generic.handwriting import CHECKPOINT_FILE

    (stage / CHECKPOINT_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows[:5]) + '{"half', encoding="utf-8")
    result = finish.run_finish(out, ["csv"], handwriting_from=stage)
    assert result["handwritingStoppedNote"] and "stopped after 5 sheet(s)" in result["warnings"][0]
    assert len((out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()) == 5


def test_a_failure_is_said_in_words(tmp_path):
    assert "disk is full" in finish.failure_words(OSError(28, "No space left on device"))
    blocked = finish.failure_words(FileExistsError(17, "exists", str(tmp_path / "Excel")))
    assert blocked.startswith("“Excel” in") and "is a file where CRATOR puts a folder" in blocked
    assert "did not let CRATOR use" in finish.failure_words(PermissionError(13, "denied", str(tmp_path / "a.csv")))


ROOT = Path(__file__).resolve().parents[1]


def _finish_process(out, *extra):
    return subprocess.Popen([sys.executable, "main.py", "--finish", "--outputDir", str(out), "--formats", "csv,xlsx", *extra],
                            cwd=str(ROOT), env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def _holder(out):
    """Another CRATOR process holding the batch's files (as a run's finish or a second window would)."""
    code = ("import sys, time; from src.generic.finish import files_lock; held = files_lock(sys.argv[1]); held.__enter__(); "
            "print('held', flush=True); time.sleep(120)")
    process = subprocess.Popen([sys.executable, "-c", code, str(out)], cwd=str(ROOT), stdout=subprocess.PIPE,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    for line in process.stdout:  # after the modules' loading line
        if line.strip() == b"held":
            return process
    raise AssertionError("the holder did not take the lock")


def test_one_writer_at_a_time_and_a_dead_holder_lets_go(tmp_path):
    out = make_record(tmp_path, 40, 17, "part")
    export.build_outputs(out, formats=["csv", "xlsx"])

    def files():
        return {path.name: path.read_bytes() for path in out.iterdir() if path.is_file()}

    before = files()
    finish.write_finish_state(out, {"state": "failed", "step": "files", "error": "The disk is full: free some space, then click Save result files."})
    recorded = (out / ".crator" / "finish.json").read_bytes()
    holder = _holder(out)
    try:
        assert finish.files_busy(out)
        with pytest.raises(finish.FilesBusy, match="being written; try again when that is done"):
            export.build_outputs(out, formats=["csv", "xlsx"])  # Save result files, Save order, the Intelligence switch
        with pytest.raises(finish.FilesBusy):
            finish.run_finish(out, ["csv", "xlsx"])  # a files job
        loser = _finish_process(out)  # a files job's own process, or a second CRATOR's
        assert loser.wait(60) == 42 and b"try again when that is done" in loser.stdout.read()
        # Nothing was touched: the files, no temporary file, and finish.json is the holder's.
        assert files() == before
        assert (out / ".crator" / "finish.json").read_bytes() == recorded
        finish.write_finish_state(out, {"state": "running", "step": "files", "pid": holder.pid})
        assert finish.finish_state(out)["state"] == "running"
    finally:
        holder.kill()
        holder.wait(30)
    # The holder died: the system let the lock go, its finish reads as interrupted, and the next writer writes.
    assert not finish.files_busy(out)
    assert finish.finish_state(out)["state"] == "interrupted"
    written = export.build_outputs(out, formats=["csv", "xlsx"])
    assert written["csv"] and finish.read_finish(out)["state"] == "done"  # Results no longer reports the old finish


def test_a_writer_that_starts_while_a_finish_writes_is_answered_and_the_files_are_the_finishs(tmp_path):
    out = make_record(tmp_path, 3000, 18, "part")
    expected = make_record(tmp_path, 3000, 18, "part", under="expected")
    export.build_outputs(expected, formats=["csv", "xlsx"])
    running = _finish_process(out)
    try:
        for _ in range(600):
            state = finish.read_finish(out)
            if state and state.get("state") == "running":
                break
            assert running.poll() is None, running.stdout.read()
            time.sleep(0.02)
        with pytest.raises(finish.FilesBusy):
            export.build_outputs(out, formats=["csv", "xlsx"])
    finally:
        assert running.wait(120) == 0, running.stdout.read()
    assert finish.read_finish(out)["state"] == "done"
    name = out.name
    assert (out / f"{name}.csv").read_bytes() == (expected / f"{expected.name}.csv").read_bytes()
    assert workbook_parts(out / f"{name}.xlsx") == workbook_parts(expected / f"{expected.name}.xlsx")
    assert not list(out.glob("*.tmp*")) and not list(out.glob("*.finishing*"))


def test_the_runs_own_finish_waits_for_another_writer(tmp_path):
    out = make_record(tmp_path, 30, 19, "none")
    lines = []
    released = threading.Event()

    def hold():
        with finish.files_lock(out):
            released.wait(10)

    holder = threading.Thread(target=hold)
    holder.start()
    time.sleep(0.2)
    threading.Timer(1.0, released.set).start()
    result = finish.run_finish(out, ["csv"], progress=lines.append, wait=30)
    holder.join()
    assert any("Waiting: the result files of this batch are being written" in line for line in lines)
    assert result["written"]["csv"] and finish.read_finish(out)["state"] == "done"


def test_looking_whether_the_files_are_being_written_never_refuses_a_writer(tmp_path):
    """Review F13: every GET summary asks files_busy; that look took the lock for a moment, so a writer that does not
    wait was sometimes told "being written". Looks (a thread here and another process) while writers take the lock
    without waiting: no writer is refused; and a look still sees a holder, here and in another process."""
    from src.generic import batch_lock

    out = make_record(tmp_path, 3, 20, "none")
    stop = threading.Event()
    looks = {"n": 0}

    def look():
        while not stop.is_set():
            finish.files_busy(out)
            looks["n"] += 1

    looker = threading.Thread(target=look, daemon=True)
    ready = tmp_path / "looking"
    other = subprocess.Popen([sys.executable, "-c", (
        "import sys, time\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
        "from pathlib import Path\n"
        "from src.generic import finish\n"
        f"Path({str(ready)!r}).write_text('x')\n"
        "end = time.monotonic() + 4\n"
        "while time.monotonic() < end:\n"
        f"    finish.files_busy({str(out)!r})\n")])
    looker.start()
    refused = tries = 0
    try:
        deadline = time.monotonic() + 60
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        end = time.monotonic() + 2.5  # while the other process looks
        while time.monotonic() < end:
            tries += 1
            try:
                with finish.files_lock(out):  # no wait, as Save result files' own check did
                    pass
            except finish.FilesBusy:
                refused += 1
    finally:
        stop.set()
        looker.join(10)
        other.wait(30)
    assert looks["n"] > 100 and tries > 100 and refused == 0, (tries, refused)
    # A look still sees a holder: one in this process, one in another.
    with finish.files_lock(out):
        assert finish.files_busy(out)
        seen = subprocess.run([sys.executable, "-c", (
            f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
            f"from src.generic import finish; print(finish.files_busy({str(out)!r}))")], capture_output=True, text=True)
        assert seen.stdout.strip().splitlines()[-1] == "True"
    assert not finish.files_busy(out) and batch_lock.flag_of(batch_lock.FILES_AT) != batch_lock.SUMMARY_AT


def test_indian_grouping():
    assert [finish.indian(n) for n in (7, 999, 1000, 109080, 1500000, 12345678)] == ["7", "999", "1,000", "1,09,080", "15,00,000", "1,23,45,678"]


def test_a_run_json_writer_never_puts_the_old_record_over_the_new_one_when_a_run_swaps_its_record_in(tmp_path, monkeypatch):
    """Review R4-7: the runner's record swap held only the files lock; a name given at that moment (set_label read the
    old run.json) was written over the new record's run.json: the old runId, the old counts, no resultName. The swap
    now holds run.json's lock too (run_folders.swap_record, what GenericRun._commit_run_dir uses)."""
    from types import SimpleNamespace

    from src.generic import run_folders
    from src.generic.runner import GenericRun

    out = make_record(tmp_path, 10, 21, "none")
    old = runstore.read_summary(out)
    old["runId"] = "old-run"
    (out / ".crator" / "run.json").write_text(json.dumps(old), encoding="utf-8")
    staging = out / ".crator.new"
    shutil.copytree(out / ".crator", staging)
    new = dict(old, runId="new-run", counts={"total": 11}, resultName="batch_11")
    (staging / "run.json").write_text(json.dumps(new), encoding="utf-8")
    runner = SimpleNamespace(output_dir=out, run_dir=staging, final_dir=out / ".crator", progress=lambda line: None,
                             hw_stage_home=None, run_id="new-run")
    real = runstore.read_summary
    swapping = []

    def reading(output_dir):
        summary = real(output_dir)
        if not swapping:  # the run's reader puts its record in place while the name is being given
            thread = threading.Thread(target=GenericRun._commit_run_dir, args=(runner,))
            swapping.append(thread)
            thread.start()
            thread.join(2)
        return summary

    monkeypatch.setattr(runstore, "read_summary", reading)
    runstore.set_label(out, "Renamed on Results")
    monkeypatch.setattr(runstore, "read_summary", real)
    swapping[0].join(60)
    now = runstore.read_summary(out)
    assert (now.get("runId"), now.get("counts"), now.get("resultName")) == ("new-run", {"total": 11}, "batch_11")
    assert runner.run_dir == out / ".crator" and not staging.exists()
    assert run_folders.swap_record  # the one swap every record goes through
