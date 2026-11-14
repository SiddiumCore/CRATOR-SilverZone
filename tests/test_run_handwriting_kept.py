"""Review F2: the handwriting read during a run is never lost without a word. It reaches the record in the finish's first
step (from the reader's stage folder): that copy is whole or not at all; the stage is kept (out of the window's working
folder) until the step has succeeded; whatever finish comes next (Save result files as the agent's files job runs it,
any write of the files) does the step again from the stage; and if the stage really is gone, Results says so
("handwritingLost") instead of the files showing blanks as if they were readings. The kill points between the reader's
last row (WP-D's write_in_order) and the finish's first step are each tried."""

from __future__ import annotations

import errno
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.generic import export, finish, runstore
from src.generic.handwriting import CHECKPOINT_FILE
from tests.test_overlay import make_record

ROOT = Path(__file__).resolve().parents[1]


def batch_with_stage(tmp_path, seed=41, count=60):
    """A run's record before its finish: its handwriting only in the reader's stage (handwriting.jsonl and the
    checkpoint the reader keeps), as the run leaves them."""
    out = make_record(tmp_path, count, seed, "full")
    stage = tmp_path / "session" / "handwriting_stage"
    stage.mkdir(parents=True)
    rows = out / ".crator" / "handwriting.jsonl"
    shutil.copyfile(rows, stage / CHECKPOINT_FILE)
    shutil.move(str(rows), stage / "handwriting.jsonl")
    return out, stage


def record_rows(out):
    path = out / ".crator" / "handwriting.jsonl"
    return path.read_bytes() if path.exists() else None


def files_job(out):
    """Save result files as the agent's files job runs it (agent/finish_jobs.finish_command): no --handwritingFrom."""
    return subprocess.run([sys.executable, str(ROOT / "main.py"), "--finish", "--outputDir", str(out), "--formats", "csv,xlsx"],
                          cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")


@pytest.mark.parametrize("left", ["whole", "checkpoint only", "checkpoint and a half-written temporary file"])
def test_every_point_the_reader_can_stop_before_the_finish_keeps_what_it_read(tmp_path, left):
    """The reader killed after its last checkpoint row but before write_in_order (checkpoint only), in the middle of it
    (its temporary file half written), or after it (whole): the finish's first step keeps every row it read."""
    out, stage = batch_with_stage(tmp_path)
    expected = (stage / "handwriting.jsonl").read_bytes()
    if left != "whole":
        (stage / "handwriting.jsonl").unlink()
    if left.endswith("temporary file"):
        (stage / "handwriting.jsonl.tmp").write_bytes(expected[: len(expected) // 2])
    result = finish.run_finish(out, ["csv"], handwriting_from=stage, run_id="r1")
    kept = [json.loads(line) for line in record_rows(out).decode("utf-8").splitlines()]
    oracle = [json.loads(line) for line in expected.decode("utf-8").splitlines()]
    assert sorted(row["path"] for row in kept) == sorted(row["path"] for row in oracle)
    if left == "whole":
        assert record_rows(out) == expected
    state = finish.read_finish(out)
    assert state["state"] == "done" and state["handwritingKept"] is True and finish.pending_handwriting(out) is None
    assert result["written"]["csv"]


def test_a_finish_that_fails_in_its_first_step_leaves_the_record_whole_and_the_next_finish_does_that_step(tmp_path, monkeypatch):
    """The reviewer's case: the disk fills while handwriting.jsonl is copied. The copy was half done, the stage was
    deleted after the run, and Save result files then wrote files in which half the sheets had blank handwriting, marked
    the finish done and cleared the warning."""
    out, stage = batch_with_stage(tmp_path)
    expected = (stage / "handwriting.jsonl").read_bytes()
    real = shutil.copyfileobj

    def full_disk(source, target, length=0):
        data = source.read()
        target.write(data[: len(data) // 2])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "copyfileobj", full_disk)
    with pytest.raises(OSError):
        finish.run_finish(out, ["csv", "xlsx"], handwriting_from=stage, run_id="r1")
    monkeypatch.setattr(shutil, "copyfileobj", real)
    assert record_rows(out) is None and not list((out / ".crator").glob("*.tmp"))  # whole or not at all
    state = finish.finish_state(out)
    assert state["state"] == "failed" and state["step"] == "handwriting"
    # The run's end keeps the stage out of the window's folder, saying where and how many sheets it holds.
    kept = finish.keep_stage_until_kept(stage, out, tmp_path / "local" / finish.KEPT_STAGES)
    assert kept is not None and kept.is_dir() and not stage.exists()
    assert finish.read_finish(out)["handwritingRows"] == 60
    # Save result files, as the files job runs it: the handwriting step is done again from the stage, first.
    done = files_job(out)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    assert record_rows(out) == expected
    state = finish.finish_state(out)
    assert state["state"] == "done" and finish.read_finish(out)["handwritingKept"] is True and not kept.exists()


def test_a_stage_that_is_gone_is_said_never_written_as_blank_readings(tmp_path):
    out, stage = batch_with_stage(tmp_path)
    finish.write_finish_state(out, {"state": "failed", "step": "handwriting", "steps": ["handwriting", "check", "files"],
                                    "error": "The disk is full: free some space, then click Save result files.",
                                    "handwritingFrom": str(stage), "handwritingKept": False, "handwritingRows": 60})
    shutil.rmtree(stage)  # another PC opened the batch, the local data was cleared ...
    done = files_job(out)
    assert done.returncode == 0, done.stdout[-2000:]
    state = finish.finish_state(out)
    assert state["state"] == "done" and state["handwritingLost"] == {"rows": 60}
    # Said until the handwriting is read again (Results' Read handwriting).
    export.build_outputs(out, formats=["csv"])
    assert finish.finish_state(out)["handwritingLost"] == {"rows": 60}
    finish.handwriting_read_again(out)
    assert finish.finish_state(out)["handwritingLost"] is None


def test_a_record_put_in_place_before_its_finish_began_says_where_its_handwriting_waits(tmp_path):
    """CRATOR closed between the reader putting the record in place and the finish's start: the record says its
    handwriting waits in the stage (the runner writes that with the record), so Results says the files were not
    written whole and Save result files does that step first."""
    from src.generic.runner import GenericRun

    out, stage = batch_with_stage(tmp_path)
    expected = (stage / "handwriting.jsonl").read_bytes()
    staging = out / ".crator.new"
    shutil.copytree(out / ".crator", staging)
    runner = SimpleNamespace(output_dir=out, run_dir=staging, final_dir=out / ".crator", progress=lambda line: None,
                             hw_stage_home=stage, run_id="r2")
    GenericRun._commit_run_dir(runner)
    state = finish.finish_state(out)
    assert state["state"] == "interrupted" and state["step"] == "handwriting"
    assert files_job(out).returncode == 0
    assert record_rows(out) == expected and finish.finish_state(out)["state"] == "done"


def test_any_write_of_the_files_does_a_waiting_handwriting_step_first(tmp_path):
    """Not only Save result files: the Intelligence switch, a reading's files, a Google batch's (build_outputs in the
    agent) do the step a finish did not end, from its stage, before writing the files."""
    out, stage = batch_with_stage(tmp_path)
    expected = (stage / "handwriting.jsonl").read_bytes()
    finish.write_finish_state(out, {"state": "interrupted", "step": "handwriting", "steps": ["handwriting"],
                                    "handwritingFrom": str(stage), "handwritingKept": False})
    kept = finish.keep_stage_until_kept(stage, out, tmp_path / "local" / finish.KEPT_STAGES)
    export.build_outputs(out, formats=["csv"])
    assert record_rows(out) == expected and not kept.exists()
    state = finish.finish_state(out)
    assert state["state"] == "done" and finish.read_finish(out)["handwritingKept"] is True
    assert runstore.load_run(out)[1][0]["values"]


def test_while_the_run_still_holds_the_batch_its_handwriting_step_is_left_to_its_finish(tmp_path):
    """The record is in place while the run's handwriting is still being read: Results says so ("reading"), and a write
    of the files meanwhile (the Intelligence switch) leaves the step to the run's own finish."""
    from src.generic import batch_lock

    out, stage = batch_with_stage(tmp_path)
    expected = (stage / "handwriting.jsonl").read_bytes()
    finish.write_finish_state(out, {"state": "pending", "step": "handwriting", "steps": ["handwriting", "check", "files"],
                                    "handwritingFrom": str(stage), "handwritingKept": False})
    with batch_lock.run_lock(out):
        assert finish.finish_state(out)["state"] == "reading"
        export.build_outputs(out, formats=["csv"])
        assert record_rows(out) is None and finish.pending_handwriting(out) is not None
    assert finish.finish_state(out)["state"] == "interrupted"
    export.build_outputs(out, formats=["csv"])
    assert record_rows(out) == expected and finish.finish_state(out)["state"] == "done"


@pytest.mark.parametrize("read_again", [False, True])
def test_a_row_the_card_was_caught_wrong_on_never_reaches_the_record_or_the_index(tmp_path, read_again):
    """WP-D review 2: a graphics card caught giving a wrong answer revokes, in the reader's checkpoint, the rows it gave
    before the catch (a line {"crator": "revoked", "keys": [...]}); those sheets are read again on the processor.
    Killed between the revoke and the re-read (no handwriting.jsonl yet): the finish keeps the other rows and never
    the revoked one, the index shows no value from it, Results counts the sheet as still to read, a kept stage counts
    it out, and Save result files does the same. Read again before the kill: the new row is the one kept."""
    from src.generic import results_index as ri
    from src.generic.handwriting import _path_key
    from src.generic.hw_runloop import REVOKED

    out, stage = batch_with_stage(tmp_path)
    (stage / "handwriting.jsonl").unlink()  # killed before write_in_order
    checkpoint = stage / CHECKPOINT_FILE
    rows = [json.loads(line) for line in checkpoint.read_text(encoding="utf-8").splitlines()]
    read_sheets = {sheet["path"]: sheet["status"] for sheet in (json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines())}
    wrong = next(row for row in rows if row["values"].get("Mobile") and not row.get("error") and read_sheets[row["path"]] != "error")
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"crator": REVOKED, "keys": [_path_key(wrong["path"])]}) + "\n")
        if read_again:
            again = dict(wrong, values=dict(wrong["values"], Mobile="9000000001"))
            handle.write(json.dumps(again) + "\n")
    assert finish.stage_rows(stage) == len(rows) - (0 if read_again else 1)
    kept_stage = finish.keep_stage_until_kept(stage, out, tmp_path / "local" / finish.KEPT_STAGES) if not read_again else stage
    if not read_again:
        finish.write_finish_state(out, dict(finish.read_finish(out), state="failed", step="handwriting"))
        done = files_job(out)  # Save result files does the waiting step from the kept stage
        assert done.returncode == 0, done.stdout[-2000:]
    else:
        finish.run_finish(out, ["csv"], handwriting_from=kept_stage, run_id="r1")
    kept = {row["path"]: row for row in (json.loads(line) for line in record_rows(out).decode("utf-8").splitlines())}
    if read_again:
        assert kept[wrong["path"]]["values"]["Mobile"] == "9000000001" and len(kept) == len(rows)
    else:
        assert wrong["path"] not in kept and len(kept) == len(rows) - 1
    target = tmp_path / "index.sqlite"
    ri.build(out, target)
    index = ri.Index(out, ri.connect(target))
    sheets = runstore.load_run(out)[1]
    number = next(sheet["i"] for sheet in sheets if sheet.get("path") == wrong["path"] or sheet.get("file") == Path(wrong["path"]).name)
    shown = index.final(number)["values"]["Mobile"]
    assert shown == ("9000000001" if read_again else "") and shown == sheets[number]["values"]["Mobile"]
    progress, oracle = ri.handwriting_progress(index), runstore.handwriting_progress(out)
    assert progress == oracle
    if not read_again:
        assert progress["missing"] >= 1  # still to read: Continue reading handwriting reads it
    index.conn.close()
