"""Files one part of CRATOR writes while another reads them (review of 15 November 2026, after WP-B's readers of the
move's record): on Windows a file cannot be opened at the instant it is replaced, nor while another program holds it
unshared (PermissionError); and a file that a reader holds open cannot be replaced. What could not be read at an
instant is never taken for "missing" or "empty", never written back, never kept; and a writer refused by a reader tries
again and never loses its write unsaid."""

from __future__ import annotations

import ctypes
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

from src.generic import runstore

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows' file sharing")


class Hold:
    """Another program holds a file unshared: nobody may open or replace it until ``release`` (or the end)."""

    def __init__(self, path: Path) -> None:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                         ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self._close = kernel32.CloseHandle
        self._handle = kernel32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)  # GENERIC_READ, unshared
        assert self._handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
        self._lock = threading.Lock()
        self._open = True

    def release(self) -> None:
        with self._lock:
            if self._open:
                self._close(self._handle)
                self._open = False


@contextmanager
def held(path: Path, seconds: float = 0.0):
    """``path`` held unshared; ``seconds``: let go after that long (else at the end). Yields the ``Hold``."""
    hold = Hold(path)
    timer = threading.Timer(seconds, hold.release) if seconds else None
    if timer is not None:
        timer.start()
    try:
        yield hold
    finally:
        if timer is not None:
            timer.cancel()
        hold.release()


@contextmanager
def read_open(path: Path, seconds: float):
    """A reader holds ``path`` open as Python's own open does (others may read it, nobody may replace it)."""
    handle = open(path, "rb")
    timer = threading.Timer(seconds, handle.close)
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        handle.close()


def released_at_the_next_replace(monkeypatch, hold: Hold) -> None:
    """The other program lets go just before the next replace (the instant was over by the time of the write)."""
    replace = os.replace

    def replacing(source, target):
        hold.release()
        return replace(source, target)

    monkeypatch.setattr(os, "replace", replacing)


def short_write_waits(monkeypatch) -> None:
    """The writers' waits made short (about 9.5 s in use); nothing to shorten in code from before them."""
    try:
        from src.generic import patient_io
    except ImportError:
        return
    monkeypatch.setattr(patient_io, "WRITE_WAITS", (0.01, 0.01))


def refused(action) -> bool:
    """Whether ``action`` said PermissionError (its consequences are checked first, so a test failing on the old code
    shows what was lost)."""
    try:
        action()
    except PermissionError:
        return True
    return False


# ------------------------------------------------------------------------------------------------ edits.json


def corrected_run(tmp_path: Path) -> Path:
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg", tmp_path / "b.jpg"])
    runstore.save_edit(out, "a.jpg", values={"Q1": "B"})
    return out


def corrections(out: Path) -> dict:
    return json.loads((runstore.run_dir(out) / "edits.json").read_text(encoding="utf-8"))


def test_a_correction_never_drops_the_others_when_edits_json_cannot_be_read_at_that_instant(tmp_path, monkeypatch):
    out = corrected_run(tmp_path)
    edits = runstore.run_dir(out) / "edits.json"
    before = corrections(out)
    with held(edits) as hold:
        released_at_the_next_replace(monkeypatch, hold)
        said = refused(lambda: runstore.save_edit(out, "b.jpg", values={"Q1": "C"}))
    assert corrections(out) == before  # the correction of a.jpg is still there: nothing was written from that read
    assert said  # and the correction of b.jpg was said not saved


def test_a_correction_waits_out_an_instant_edits_json_cannot_be_read(tmp_path):
    out = corrected_run(tmp_path)
    with held(runstore.run_dir(out) / "edits.json", seconds=0.05):
        runstore.save_edit(out, "b.jpg", values={"Q1": "C"})
    _summary, sheets = runstore.load_run(out)
    assert [sheet["values"]["Q1"] for sheet in sheets] == ["B", "C"]


@pytest.mark.parametrize("action", ["bulk", "undo"])
def test_a_bulk_action_or_its_undo_never_writes_edits_json_from_a_read_that_failed(tmp_path, monkeypatch, action):
    out = corrected_run(tmp_path)
    runstore.bulk_edit(out, ["b.jpg"], "verify")
    unverified = runstore.bulk_edit(out, ["b.jpg"], "unverify")
    record = {"action": "unverify", "before": unverified["before"], "after": unverified["after"]}
    before = corrections(out)
    with held(runstore.run_dir(out) / "edits.json") as hold:
        released_at_the_next_replace(monkeypatch, hold)
        if action == "bulk":
            said = refused(lambda: runstore.bulk_edit(out, ["a.jpg"], "verify"))
        else:
            said = refused(lambda: runstore.undo_bulk_edit(out, record))  # b.jpg verified again
    assert corrections(out) == before
    assert said


def test_a_reader_holding_edits_json_never_refuses_a_correction(tmp_path):
    out = corrected_run(tmp_path)
    with read_open(runstore.run_dir(out) / "edits.json", seconds=0.3):
        runstore.save_edit(out, "b.jpg", values={"Q1": "C"})
    assert set(corrections(out)) == {"a.jpg", "b.jpg"}


def test_result_files_and_lists_never_leave_the_corrections_out_when_edits_json_cannot_be_read(tmp_path):
    from src.generic import overlay

    out = corrected_run(tmp_path)
    edits = runstore.run_dir(out) / "edits.json"
    with held(edits):
        with pytest.raises(PermissionError):
            runstore.load_run(out)
        with pytest.raises(PermissionError):
            overlay.Layers(out)  # what the finish writes the result files from
        with pytest.raises(PermissionError):
            runstore.read_edits_digest(out)  # what the Results list is built and folded in from
    with held(edits, seconds=0.05):
        _summary, sheets = runstore.load_run(out)
    assert sheets[0]["values"]["Q1"] == "B"


def test_a_batch_summary_replaced_at_that_instant_is_read_never_an_error(tmp_path):
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    summary = runstore.read_summary(out)
    with held(runstore.run_dir(out) / "run.json", seconds=0.05):  # its name written at that instant
        assert runstore.read_summary(out) == summary  # never a run's scans left unmoved, a Results error


def test_no_edits_json_is_still_no_corrections(tmp_path):
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    assert runstore.read_edits(out) == {}
    assert runstore.read_edits_digest(out) == ({}, 0)


# ------------------------------------------------------------------------------------------------ a window's status.json


def test_a_status_poll_never_reads_half_a_status_and_never_refuses_its_writer(tmp_path):
    from agent.app import read_status_file, write_status_file

    status_file = tmp_path / "status.json"
    write_status_file(status_file, {"state": "running", "n": 0})
    broken, stop = [], threading.Event()

    def poll() -> None:
        while not stop.is_set():
            try:
                state = read_status_file(status_file)
            except ValueError:  # empty or half written: the screen said "Nothing is running"
                broken.append(True)
                continue
            assert state["state"] in ("running", "done")

    reader = threading.Thread(target=poll)
    reader.start()
    try:
        for n in range(400):
            write_status_file(status_file, {"state": "running", "n": n, "warnings": ["x" * 2000]})
        write_status_file(status_file, {"state": "done", "warnings": ["The result files were not written."]})
    finally:
        stop.set()
        reader.join()
    assert not broken
    assert read_status_file(status_file)["state"] == "done"
    assert not [item.name for item in tmp_path.iterdir() if item.name.endswith(".tmp")]


# ------------------------------------------------------------------------------------------------ finish.json


def finished_run(tmp_path: Path, state: dict) -> Path:
    from src.generic.finish import write_finish_state
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg", tmp_path / "b.jpg"])
    write_finish_state(out, state)
    return out


def finish_file(out: Path) -> Path:
    from src.generic.finish import FINISH_FILE

    return runstore.run_dir(out) / FINISH_FILE


def test_a_finish_never_drops_what_was_lost_of_the_runs_handwriting_on_a_read_that_failed(tmp_path, monkeypatch):
    from src.generic import finish

    lost = {"state": "failed", "step": "files", "handwritingLost": {"rows": 2}}
    out = finished_run(tmp_path, lost)
    with held(finish_file(out)) as hold:
        released_at_the_next_replace(monkeypatch, hold)
        said = refused(lambda: finish.run_finish(out, files=False))
    assert finish.read_finish(out) == lost  # still said: the user is told to read the handwriting again
    assert said


def test_a_finish_record_cannot_be_read_just_now_is_never_no_finish(tmp_path):
    from src.generic import finish

    state = {"state": "done", "step": None, "handwritingFrom": str(tmp_path / "stage"), "handwritingKept": False}
    out = finished_run(tmp_path, state)
    with held(finish_file(out)):
        with pytest.raises(PermissionError):
            finish.read_finish(out)
        with pytest.raises(PermissionError):
            finish.pending_handwriting(out)  # the watcher keeps the stage aside when it cannot tell (never deletes it)
    with held(finish_file(out), seconds=0.05):
        assert finish.read_finish(out) == state


def test_a_reader_of_finish_json_never_makes_a_finish_lose_its_state(tmp_path):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "running", "step": "files"})
    done = {"state": "done", "step": None}
    with read_open(finish_file(out), seconds=0.3):  # the Results screen's look at it
        finish.write_finish_state(out, done)
    assert finish.read_finish(out) == done


def test_a_finish_state_refused_for_good_is_said_never_dropped(tmp_path, monkeypatch):
    from src.generic import finish

    short_write_waits(monkeypatch)
    running = {"state": "running", "step": "files"}
    out = finished_run(tmp_path, running)
    with held(finish_file(out)):
        with pytest.raises(PermissionError):
            finish.write_finish_state(out, {"state": "done", "step": None})
    assert finish.read_finish(out) == running
    assert not [item.name for item in runstore.run_dir(out).iterdir() if item.name.endswith(".tmp")]


def test_a_reading_from_results_whose_finish_note_cannot_be_written_says_so_and_never_keeps_the_older_stage(tmp_path, monkeypatch):
    from src.generic import finish

    short_write_waits(monkeypatch)
    stage = tmp_path / "local" / finish.KEPT_STAGES / "r1-0000"
    stage.mkdir(parents=True)
    (stage / "handwriting.jsonl").write_text('{"path": "a.jpg", "values": {}}\n', encoding="utf-8")
    pending = {"state": "failed", "step": "handwriting", "handwritingFrom": str(stage), "handwritingKept": False}
    out = finished_run(tmp_path, pending)
    with read_open(finish_file(out), seconds=2.0):  # read past the write's waits: the note cannot go in
        said = refused(lambda: finish.handwriting_read_again(out))
    assert said  # the reading's job says it; finish.json still names the stage ...
    assert not stage.exists()  # ... which is gone, so its older rows never go over this reading (the next finish says so)


def test_a_change_noted_while_the_note_cannot_be_read_is_never_cleared_by_an_older_write(tmp_path, monkeypatch):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "done", "step": None})
    finish.note_files_behind(out, "the first change")
    seen = finish._behind_seen(out)  # a write of the files begins: it will show the first change
    with held(runstore.run_dir(out) / finish.BEHIND_FILE) as hold:
        released_at_the_next_replace(monkeypatch, hold)
        finish.note_files_behind(out, "the second change")  # the Results summary reading the note at that instant
    finish._files_caught_up(out, seen)  # that write ends: it does not show the second change
    behind = finish.files_behind(out)
    assert behind is not None and "the second change" in behind["what"]  # never "the files show everything"


def test_a_stage_held_for_a_moment_is_still_kept_out_of_the_windows_folder(tmp_path):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "pending", "step": "handwriting", "runId": "r1"})
    stage = tmp_path / "window" / "handwriting_stage"
    stage.mkdir(parents=True)
    (stage / "handwriting.jsonl").write_text('{"path": "a.jpg", "values": {}}\n', encoding="utf-8")
    with held(stage / "handwriting.jsonl", seconds=0.2):  # antivirus looking at the reader's last file
        kept = finish.keep_stage_until_kept(stage, out, tmp_path / "local" / finish.KEPT_STAGES)
    assert kept is not None and kept.parent == tmp_path / "local" / finish.KEPT_STAGES
    assert not stage.exists() and (kept / "handwriting.jsonl").is_file()
    assert finish.read_finish(out)["handwritingFrom"] == str(kept)


def test_the_finish_puts_the_handwriting_in_the_record_while_the_list_reads_it(tmp_path):
    from src.generic.finish import copy_whole

    source, target = tmp_path / "stage.jsonl", tmp_path / "record.jsonl"
    source.write_text('{"path": "a.jpg"}\n', encoding="utf-8")
    target.write_text('{"path": "old"}\n', encoding="utf-8")
    with read_open(target, seconds=0.3):
        copy_whole(source, target)
    assert target.read_text(encoding="utf-8") == '{"path": "a.jpg"}\n'


# ------------------------------------------------------------------------------------------------ the list of batches


def registry_of(tmp_path: Path, count: int = 3):
    from agent.registry import RunRegistry

    registry = RunRegistry(tmp_path / "local" / "recent_runs.json")
    for n in range(count):
        registry.add(tmp_path / f"batch{n}")
    return registry


def test_a_batch_added_never_wipes_the_list_when_it_cannot_be_read_at_that_instant(tmp_path, monkeypatch):
    registry = registry_of(tmp_path)
    before = registry.dirs()
    short_write_waits(monkeypatch)
    with held(registry.path) as hold:
        released_at_the_next_replace(monkeypatch, hold)
        said = refused(lambda: registry.add(tmp_path / "batch9"))
    assert registry.dirs() == before
    assert not registry.path.with_name("recent_runs.bad.json").exists()  # a list not read is never "damaged"
    assert said


def test_the_list_waits_out_an_instant_it_cannot_be_read(tmp_path):
    registry = registry_of(tmp_path)
    with held(registry.path, seconds=0.05):
        assert registry.is_known(tmp_path / "batch1")  # never a false "not a known batch"
    with held(registry.path, seconds=0.05):
        registry.add(tmp_path / "batch9")
    assert len(registry.dirs()) == 4


def test_a_batch_waiting_for_google_past_the_lists_length_stays_when_its_state_cannot_be_read(tmp_path, monkeypatch):
    from agent import ai_batches, registry as registry_module

    monkeypatch.setattr(registry_module, "MAX_ENTRIES", 2)
    waiting = tmp_path / "batch0"
    state = ai_batches.state_path(waiting)
    state.parent.mkdir(parents=True)
    state.write_text(json.dumps({"state": "submitted"}), encoding="utf-8")
    registry = registry_of(tmp_path, 3)  # batch0 is now the oldest, past the list's length, kept while it waits
    assert str(waiting.resolve()) in registry.dirs()
    with held(state):
        registry.add(tmp_path / "batch9")
    assert str(waiting.resolve()) in registry.dirs()  # never dropped (Results: "not a known batch") for a read refused


def test_a_list_not_read_is_never_said_to_hold_no_batch(tmp_path):
    registry = registry_of(tmp_path)
    with held(registry.path):
        with pytest.raises(PermissionError):
            registry.is_known(tmp_path / "batch1")
        with pytest.raises(PermissionError):
            registry.dirs()


# ------------------------------------------------------------------------------------------------ templates


def test_result_files_never_lose_the_templates_columns_when_its_copy_cannot_be_read_just_now(tmp_path):
    from src.generic import overlay
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    template = runstore.run_dir(out) / "template" / "template.json"
    _summary, sheets = runstore.load_run(out)
    identity = list(overlay.Layers(out).identity)
    assert identity  # the template's roll number field
    with held(template):
        with pytest.raises(PermissionError):
            overlay.Layers(out)  # never a finish's files without the template's columns and checks
    runstore._BASE_CACHE.clear()
    with held(template):
        with pytest.raises(PermissionError):
            runstore.load_run(out)
    with held(template, seconds=0.05):
        assert list(overlay.Layers(out).identity) == identity
    assert list(runstore._base_layer(out)[3]) == identity  # what was kept is the template as it is


def test_a_template_saved_while_a_reader_has_it_open_is_saved(tmp_path):
    from src.engine.template_documents import read_template, write_template

    folder = tmp_path / "template"
    write_template(folder, {"name": "one"}, protect=False)
    with read_open(folder / "template.json", seconds=0.3):  # a run's checks reading it at that instant
        write_template(folder, {"name": "two"}, protect=False)
    assert read_template(folder) == {"name": "two"}
    with held(folder / "template.json", seconds=0.05):
        assert read_template(folder) == {"name": "two"}


# ------------------------------------------------------------------------------------------------ the Results list's reads


def test_the_results_list_waits_out_an_instant_a_record_file_cannot_be_read(tmp_path):
    from src.generic import results_index as ri

    out = corrected_run(tmp_path)
    sheets = runstore.run_dir(out) / "sheets.jsonl"
    data = sheets.read_bytes()
    first = data.split(b"\n")[0] + b"\n"
    place = (0, len(first), ri._hash(first))
    digest, whole = ri.edits_file_digest(out), ri.file_digest(sheets)
    with held(sheets, seconds=0.05):
        assert ri._read_at(sheets, *place)["file"] == "a.jpg"  # never "the record changed": the list built again
    with held(sheets, seconds=0.05):
        assert ri._read_many(sheets, {"a": place})["a"]["file"] == "a.jpg"
    with held(runstore.run_dir(out) / "edits.json", seconds=0.05):
        assert ri.edits_file_digest(out) == digest  # never "could not be read" on the screen
    with held(sheets, seconds=0.05):
        assert ri.file_digest(sheets) == whole


# ------------------------------------------------------------------------------------------------ the record swap


def test_a_new_record_that_cannot_go_in_never_leaves_the_batch_without_one(tmp_path):
    from src.generic.run_folders import swap_in_record

    staging, final, previous = tmp_path / ".crator.new", tmp_path / ".crator", tmp_path / ".crator.prev"
    for folder, words in ((staging, "new"), (final, "old")):
        folder.mkdir()
        (folder / "run.json").write_text(words, encoding="utf-8")
    now = [0.0]

    def pause(seconds):
        now[0] += seconds

    with held(staging / "run.json"):  # a file of the new record held (the indexer, a backup) past the deadline
        with pytest.raises(PermissionError):
            swap_in_record(staging, final, previous, seconds=1.0, sleep=pause, clock=lambda: now[0])
    assert (final / "run.json").read_text(encoding="utf-8") == "old"  # the batch still has its record
    assert (staging / "run.json").read_text(encoding="utf-8") == "new"


# ------------------------------------------------------------------------------------------------ the grading record


def test_a_grading_record_read_by_evaluate_at_that_instant_is_still_saved(tmp_path):
    from src.scoring.pipeline import _write_json_atomic

    record = tmp_path / "evaluation_result.json"
    record.write_text("{}", encoding="utf-8")
    with read_open(record, seconds=0.3):  # Evaluate's screen reading the last grading
        _write_json_atomic(record, {"students": 2})
    assert json.loads(record.read_text(encoding="utf-8")) == {"students": 2}
