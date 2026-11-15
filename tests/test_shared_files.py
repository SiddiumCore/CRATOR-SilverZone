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
import time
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


def digest_of(path: Path) -> str:
    """The digest a kept answers file's name carries (patient_io.file_digest_hex: 16 hex digits of blake2b)."""
    import hashlib

    return hashlib.blake2b(Path(path).read_bytes(), digest_size=8).hexdigest()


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
        said = finish.handwriting_read_again(out)  # after the reading succeeded: never an error, words
    assert said and "nothing needs reading again" in said  # the reading's job says what is true
    assert not stage.exists()  # its older rows never go over this reading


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
    registry._parsed = None  # the list read again (it changed since it was last parsed)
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


# ------------------------------------------------------------------------------------------------ the screens' answers


@pytest.fixture()
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as client:
        yield client


def opened(api, tmp_path: Path) -> tuple:
    from tests.test_results_bulk import ORIGIN, _open, _seed_run

    out = _seed_run(tmp_path)
    run = _open(api, out)
    first = api.post("/api/runs/sheet/edit", json={"dir": run, "i": 1, "values": {"Q2": "C"}}, headers=ORIGIN)
    assert first.status_code == 200, first.text
    return out, run, ORIGIN


def test_a_correction_that_cannot_be_saved_just_now_is_answered_in_words_and_saves_nothing(api, tmp_path):
    out, run, origin = opened(api, tmp_path)
    edits = runstore.run_dir(out) / "edits.json"
    before = edits.read_bytes()
    with held(edits):
        single = api.post("/api/runs/sheet/edit", json={"dir": run, "i": 3, "values": {"Q2": "C"}}, headers=origin)
        bulk = api.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": [0, 2]}, headers=origin)
        peek = api.get("/api/runs/peek", params={"dir": str(out)})
    assert single.status_code == 409 and "nothing was saved" in single.json()["detail"]
    assert bulk.status_code == 409 and "nothing was changed" in bulk.json()["detail"]
    assert peek.status_code == 409 and "try again in a moment" in peek.json()["detail"]
    assert edits.read_bytes() == before


def test_a_template_save_never_keeps_the_editors_picture_place_when_the_template_cannot_be_read(api, monkeypatch):
    from tests.test_results_bulk import ORIGIN
    from src.generic import library as library_module

    def held_template(self, template_id):
        raise PermissionError(13, "TEST: held by another program", "template.json")

    saved = []
    monkeypatch.setattr(library_module.TemplateLibrary, "load", held_template)
    monkeypatch.setattr(library_module.TemplateLibrary, "save", lambda self, *args, **kwargs: saved.append(args))
    answer = api.post("/api/templates", json={"id": "olympiad-50", "document": {"crator": {"referenceFull": {"rect": [1, 2, 3, 4]}}}},
                      headers=ORIGIN)
    assert answer.status_code == 409 and "save again in a moment" in answer.json()["detail"]
    assert saved == []


def test_a_list_of_batches_held_at_that_instant_is_a_momentary_answer(api, tmp_path):
    from src.generic.library import local_data_dir

    out, run, origin = opened(api, tmp_path)
    listed = local_data_dir() / "recent_runs.json"
    stat = listed.stat()
    os.utime(listed, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10 ** 9))  # changed since it was parsed: read again
    with held(listed):
        runs = api.get("/api/runs")
        summary = api.get("/api/runs/summary", params={"dir": run})
    assert runs.status_code == 503 and "try again in a moment" in runs.json()["detail"]
    assert summary.status_code == 503  # never "not known to CRATOR" (403) for a list read at that instant
    assert api.get("/api/runs").status_code == 200


def test_a_finish_state_not_readable_for_a_look_keeps_the_last_answer(tmp_path):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "failed", "step": "files", "error": "x"})
    shown = finish.finish_state(out)
    with held(finish_file(out)):
        assert finish.finish_state(out) == shown  # never an error every 3 s, never "no finish"


def test_the_bookkeeping_after_written_files_never_fails_them(tmp_path, monkeypatch):
    from src.generic import finish

    short_write_waits(monkeypatch)
    out = finished_run(tmp_path, {"state": "failed", "step": "files", "error": "x"})
    with read_open(finish_file(out), seconds=2.0):  # finish.json held past the write's waits
        recorded = finish._record_written(out, ["csv"], {"csv": "x.csv"})
    assert recorded is False  # write_result_files then says UNRECORDED_WORDS with the files, never a failure
    lines = []
    steps = finish.Steps(out, ["files"], lines.append)
    with read_open(finish_file(out), seconds=2.0):
        steps.end({"written": {}})  # the files are written: never raises
    assert any(finish.UNRECORDED_WORDS in line for line in lines)


# ------------------------------------------------------------------------------------------------ AI batches


def ai_batches_of(tmp_path: Path):
    import re

    from agent.ai_batches import AiBatches

    return AiBatches(key=lambda: ("", "none"), worker_command=lambda: [], project_root=tmp_path, resource_config=lambda: tmp_path,
                     popen_options={}, terminate=lambda process: None, progress_pattern=re.compile("x"),
                     build_outputs=lambda folder, formats: {}, on_written=lambda written: None, registry=None,
                     invalidate=lambda folder: None, handwriting_busy=lambda folder: False, index_path=tmp_path / "ai_batches.json")


def waiting_batch(tmp_path: Path, name: str = "out") -> Path:
    from agent.ai_batches import state_path

    folder = tmp_path / name
    path = state_path(folder)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"state": "submitted", "id": "b1", "parts": [{"part": 1, "step": "submitted"}]}), encoding="utf-8")
    return folder


def test_a_waiting_google_batch_whose_state_cannot_be_read_is_never_dropped_nor_started_again(tmp_path):
    from agent.ai_batches import BatchBusy, state_path

    batches = ai_batches_of(tmp_path)
    folder = waiting_batch(tmp_path)
    batches._add_index(folder)
    shown = batches.state(folder)
    with held(state_path(folder)):
        batches._schedule(folder)  # the loop's look
        assert [Path(item) for item in batches.waiting_runs()] == [folder]  # never dropped: Google's answers kept
        with pytest.raises(BatchBusy):
            batches.is_active(folder)  # never a reading at full price on a state not read
        with pytest.raises(BatchBusy):
            batches.cancel(folder)
        assert batches.state(folder) == shown  # the screen keeps what it showed


def test_a_list_of_waiting_batches_not_read_is_never_written_back_short(tmp_path, monkeypatch):
    batches = ai_batches_of(tmp_path)
    first, second = waiting_batch(tmp_path, "a"), waiting_batch(tmp_path, "b")
    batches._add_index(first)
    with held(batches.index_path) as hold:
        released_at_the_next_replace(monkeypatch, hold)
        said = refused(lambda: batches._add_index(second))
    assert [Path(item) for item in batches.waiting_runs()] == [first]  # the other waiting batch is still on it
    assert said


def test_packed_sheets_not_readable_just_now_are_never_said_missing(tmp_path):
    from agent.ai_batches import RunLock, read_state
    from src.generic import ai_batch

    batches = ai_batches_of(tmp_path)
    folder = waiting_batch(tmp_path)
    manifest = ai_batch.batch_root(folder) / "b1" / ai_batch.MANIFEST_FILE
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    before = read_state(folder)
    with held(manifest):
        batches._advance(folder, RunLock(folder), forced=False)
    assert read_state(folder) == before  # never "packed sheets missing" (packed and sent again, paid twice)


# ------------------------------------------------------------------------------------------------ handwriting files


def stage_with_rows(tmp_path: Path) -> Path:
    from src.generic.handwriting import CHECKPOINT_FILE

    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / CHECKPOINT_FILE).write_text('{"path": "a.jpg", "values": {"Name": "B"}}\n', encoding="utf-8")
    return stage


def test_a_stopped_reading_is_kept_while_results_reads_the_handwriting(tmp_path):
    from src.generic.handwriting import FINAL_FILE, keep_partial_results

    record = tmp_path / "record"
    record.mkdir()
    (record / FINAL_FILE).write_text('{"path": "a.jpg", "values": {}}\n', encoding="utf-8")
    with read_open(record / FINAL_FILE, seconds=0.3):
        assert keep_partial_results(stage_with_rows(tmp_path), record) == (1, 0)
    assert '"B"' in (record / FINAL_FILE).read_text(encoding="utf-8")


def test_earlier_values_are_kept_while_results_reads_the_handwriting(tmp_path):
    from src.generic.handwriting import FINAL_FILE, keep_earlier_values

    record = tmp_path / "record"
    record.mkdir()
    (record / FINAL_FILE).write_text('{"path": "a.jpg", "values": {}, "error": "no answer"}\n', encoding="utf-8")
    earlier = [{"path": "a.jpg", "values": {"Name": "B"}}]
    with read_open(record / FINAL_FILE, seconds=0.3):
        assert keep_earlier_values(record, earlier) == 1
    assert '"B"' in (record / FINAL_FILE).read_text(encoding="utf-8")


def test_a_put_back_refused_for_good_is_logged_and_keeps_the_earlier_file(tmp_path, monkeypatch, caplog):
    from agent.api import put_back

    target, aside = tmp_path / "handwriting.jsonl", tmp_path / "handwriting.jsonl.previous"
    target.write_text("new", encoding="utf-8")
    aside.write_text("earlier", encoding="utf-8")
    with read_open(target, seconds=0.3):
        assert put_back(aside, target, tmp_path, "handwriting")  # waited for the reader
    assert target.read_text(encoding="utf-8") == "earlier"
    aside.write_text("earlier again", encoding="utf-8")
    short_write_waits(monkeypatch)
    with read_open(target, seconds=2.0):
        assert not put_back(aside, target, tmp_path, "handwriting")
    assert aside.read_text(encoding="utf-8") == "earlier again" and "could not be put back" in caplog.text


def test_paid_answers_whose_merge_could_not_go_in_are_put_in_place_by_the_job(tmp_path):
    from agent.api import put_kept_answers_in_place
    from src.generic.handwriting import FINAL_FILE

    record = tmp_path / "record"
    record.mkdir()
    (record / FINAL_FILE).write_text("old rows\n", encoding="utf-8")
    name = f"handwriting.ai-answers-1-{digest_of(record / FINAL_FILE)}.jsonl"  # the file the merge would have replaced
    (record / name).write_text("paid rows\n", encoding="utf-8")
    result = record / "ai_unsure.json"
    result.write_text(json.dumps({"keptAnswers": name}), encoding="utf-8")
    with read_open(record / FINAL_FILE, seconds=0.3):
        put_kept_answers_in_place(record, result)
    assert (record / FINAL_FILE).read_text(encoding="utf-8") == "paid rows\n"


def test_the_read_with_ai_merge_never_leaves_paid_answers_only_in_a_temp_file(tmp_path, monkeypatch):
    from src.generic import handwriting as hw
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.fields import zone_columns
    from tests.test_moved_scans_readers import _FakeAI, _processed, _record, compile_template, load_template_document

    short_write_waits(monkeypatch)
    template, scans, out = _processed(tmp_path)
    meta = compile_template(load_template_document(template))["crator"]
    columns = [column for zone in ai_unsure_zones(meta) for column in zone_columns(zone)]
    rows = [{"path": row["path"], "rel": row["rel"], "values": {column: "x" for column in columns}, "uncertain": list(columns),
             "crossed": [], "error": ""} for row in hw.read_rows(_record(out))]
    final = out / ".crator" / hw.FINAL_FILE
    final.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    with read_open(final, seconds=15.0):  # Results reads handwriting.jsonl past every wait
        said = refused(lambda: hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1,
                                                             extractor=_FakeAI(), engine="ai-unsure", record_path=_record(out)))
    kept = sorted((out / ".crator").glob("handwriting.ai-answers-*.jsonl"))
    assert kept and len(hw.read_rows(kept[0])) == len(rows)  # every sheet's row, with AI's answers, kept whole
    assert said


def test_paid_answers_are_never_laid_as_blanks_when_the_template_cannot_be_read(tmp_path):
    from src.generic import ai_batch
    from tests.test_moved_scans_readers import _answers, _processed, _record, compile_template, load_template_document

    template, scans, out = _processed(tmp_path)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    runstore.load_run(out)  # the batch's sheets as read before (kept): only the merge's own look at the template is held
    record_template = runstore.run_dir(out) / "template"
    held_file = next(path for path in (record_template / "template.json", record_template / "template.locked") if path.is_file())
    with held(held_file):
        with pytest.raises(PermissionError):
            ai_batch.merge_answers(out, manifest, _answers(manifest))


# ------------------------------------------------------------------------------------------------ the AI key file


@pytest.fixture()
def key_file(tmp_path, monkeypatch):
    """A test key file (never the owner's): no key in the environment, none from Windows' credential store."""
    from src.runtime_paths import RuntimePaths

    path = tmp_path / "keys" / "gemini_config.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"gemini_api_key": "test-not-a-key"}), encoding="utf-8")
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(RuntimePaths, "gemini_settings", lambda self: path)
    try:
        import win32cred  # type: ignore[import-not-found]

        monkeypatch.setattr(win32cred, "CredRead", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("no credential")))
    except ImportError:
        pass
    return path


def test_an_ai_key_file_that_cannot_be_read_just_now_never_lets_a_run_start_without_ai(key_file, api):
    assert api.get("/gemini/settings").json()["configured"] is True
    with held(key_file):
        answer = api.get("/gemini/settings")
    assert answer.status_code == 409 and "could not be read just now" in answer.json()["detail"]
    key_file.write_text('{"gemini_api_k', encoding="utf-8")  # half written by the daily rotation
    assert api.get("/gemini/settings").status_code == 409
    key_file.unlink()
    assert api.get("/gemini/settings").json()["configured"] is False  # only no file is no key


# ------------------------------------------------------------------------------------------------ a run's log and its moves


def test_a_run_log_held_at_start_is_emptied_never_a_refused_start(tmp_path):
    from agent.app import start_log

    log = tmp_path / "run.log"
    log.write_text("last run\n", encoding="utf-8")
    with read_open(log, seconds=1.0):  # the screen reading the last run's progress at that instant
        start_log(log)
    assert log.read_text(encoding="utf-8") == ""


def test_a_done_run_whose_move_cannot_be_recorded_says_so_with_try_again(tmp_path, monkeypatch):
    from agent import file_moves as moves_module
    from agent.file_moves import FileMoves
    from agent.jobs import JobManager
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    summary = json.loads((runstore.run_dir(out) / "run.json").read_text(encoding="utf-8"))
    summary.update(runId="r1", inputDir=str(tmp_path), created="2026-11-15T08:00:00+00:00")
    (runstore.run_dir(out) / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    moves = FileMoves(jobs=JobManager(), index_path=tmp_path / "file_moves.json")
    moves.index_path.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(moves_module.time, "sleep", lambda seconds: None)
    choice = {"on": True, "processed": str(tmp_path / "Done"), "errors": None}
    with held(moves.index_path):
        answer = moves.after_run(out, "r1", tmp_path, choice, "done")
    brief = moves.brief(out)
    assert answer and answer["state"] == "failed" and brief and brief["state"] == "failed"
    assert "The scans were not moved" in brief["message"] and moves.not_moved(out)["processed"] == str(tmp_path / "Done")


# ------------------------------------------------------------------------------------------------ small things


def test_counts_written_by_two_processes_never_share_a_temp_file(tmp_path, monkeypatch):
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    temps = []
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda source, target: (temps.append(Path(source).name), real(source, target))[1])
    runstore.write_counts(out, {"total": 1, "ok": 1})
    assert temps and temps[0] != "counts.json.tmp" and str(os.getpid()) in temps[0]


def test_the_template_list_never_leaves_out_a_template_a_replace_moved_aside_for_an_instant(tmp_path):
    from src.generic import library as library_module

    library = library_module.TemplateLibrary(Path(__file__).resolve().parents[1] / "templates" / "library", tmp_path / "user")
    copy = library.duplicate("olympiad-50", "Copied for the list")
    folder = library.folder(copy["id"])
    aside = folder.with_name(folder.name + ".replaced-test")
    moved = threading.Event()

    def replace_under_the_lock() -> None:
        with library_module._LOCK:
            os.replace(folder, aside)
            moved.set()
            threading.Event().wait(0.3)
            os.replace(aside, folder)

    worker = threading.Thread(target=replace_under_the_lock)
    worker.start()
    moved.wait(5)
    listed = [item["id"] for item in library.list()]
    worker.join()
    assert copy["id"] in listed


def test_a_refused_read_is_never_worded_as_a_write(tmp_path):
    from src.generic.finish import failure_words

    words = failure_words(PermissionError(13, "Access is denied", str(tmp_path / "template.json")))
    assert "writing" not in words and "held by another program" in words


def test_a_new_record_that_cannot_go_in_is_said_plainly(tmp_path):
    from src.generic.run_folders import swap_in_record

    staging, final, previous = tmp_path / ".crator.new", tmp_path / ".crator", tmp_path / ".crator.prev"
    for folder, words in ((staging, "new"), (final, "old")):
        folder.mkdir()
        (folder / "run.json").write_text(words, encoding="utf-8")
    now = [0.0]

    def pause(seconds):
        now[0] += seconds

    with held(staging / "run.json"):
        with pytest.raises(PermissionError) as raised:
            swap_in_record(staging, final, previous, seconds=1.0, sleep=pause, clock=lambda: now[0])
    words = str(raised.value)
    assert "still shows its earlier reading" in words and "process it again" in words and ".crator.new" in words


# ------------------------------------------------------------------------------------------------ patience and locks


def test_work_nobody_watches_waits_longer_than_a_screen(tmp_path):
    from src.generic import finish, patient_io

    out = finished_run(tmp_path, {"state": "done", "step": None})
    with held(finish_file(out), seconds=0.6):  # longer than a screen's 0.2 s, far less than ~10 s
        with pytest.raises(PermissionError):
            finish.read_finish(out)  # a screen's request: "try again in a moment"
    with held(finish_file(out), seconds=0.6):
        with patient_io.background():  # the finish, the run's watcher, a files job, an AI batch's loop
            assert finish.read_finish(out) == {"state": "done", "step": None}


def test_never_a_long_wait_while_holding_a_lock_a_screen_needs(tmp_path):
    from src.generic import patient_io
    from tests.test_runstore import _make_run

    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    assert patient_io.write_waits() == patient_io.WRITE_WAITS
    with runstore.summary_lock(out):
        assert patient_io.write_waits() == patient_io.LOCKED_WAITS  # about 1.4 s, never 9.5 s under run.json's lock
        with patient_io.background():
            assert patient_io.read_waits() == patient_io.LOCKED_WAITS  # never 10 s either
    assert sum(patient_io.LOCKED_WAITS) < 2.0 and sum(patient_io.BACKGROUND_WAITS) > 9.0


def test_a_background_change_to_the_list_of_batches_lets_its_lock_go_between_tries(tmp_path):
    from src.generic import patient_io

    registry = registry_of(tmp_path)
    took: list = []

    def screen() -> None:
        started = time.monotonic()
        with registry._lock:  # what every Results request asks for (is the batch on the list?)
            took.append(time.monotonic() - started)

    with held(registry.path, seconds=2.5):
        with patient_io.background():
            looker = threading.Timer(0.8, screen)
            looker.start()
            registry.add(tmp_path / "batch9")  # the run's watcher adding its batch while the list is held
            looker.join()
    assert took and took[0] < 1.6  # the screen never waited the whole hold
    assert len(registry.dirs()) == 4


def test_a_status_change_waits_for_another_change_of_the_same_window(tmp_path):
    from agent.app import status_lock, write_status_file

    status_file = tmp_path / "status.json"
    write_status_file(status_file, {"state": "running"})
    done = threading.Event()

    def watcher() -> None:
        with status_lock(status_file):  # a read-change-write of the run's watcher
            done.wait(0.3)
            write_status_file(status_file, {"state": "done"})

    other = threading.Thread(target=watcher)
    other.start()
    time.sleep(0.05)
    started = time.monotonic()
    write_status_file(status_file, {"state": "running", "contactState": "stopping"})  # the handwriting stop
    assert time.monotonic() - started >= 0.2  # it waited: never in the middle of the watcher's change
    other.join()


def test_a_record_file_held_during_the_lists_build_is_momentary_never_a_lasting_failure(tmp_path, monkeypatch):
    from agent import results_indexes
    from src.generic import patient_io
    from tests.test_overlay import make_record

    monkeypatch.setattr(patient_io, "BACKGROUND_WAITS", (0.01, 0.01), raising=False)
    out = make_record(tmp_path, 20, 13, "none")
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    answers = []
    with held(runstore.run_dir(out) / "sheets.jsonl"):
        for _ in range(40):
            try:
                with indexes.use(out, wait=2):
                    answers.append("ready")
                    break
            except results_indexes.Preparing:
                answers.append("preparing")
                time.sleep(0.05)
            except results_indexes.Failed as exc:
                answers.append(str(exc))
                break
    assert not [answer for answer in answers if "could not be read" in answer]  # never "Is its drive connected?"
    for _ in range(200):  # let go: the next requests build it
        try:
            with indexes.use(out, wait=2):
                break
        except results_indexes.Preparing:
            time.sleep(0.05)
    else:
        pytest.fail("the list was never built after the file was let go")
    indexes.close()


def test_a_summary_answer_with_the_template_held_is_momentary(api, tmp_path):
    out, run, origin = opened(api, tmp_path)
    template = runstore.run_dir(out) / "template" / "template.json"
    with held(template):
        answer = api.get("/api/runs/template-columns", params={"dir": run})
    assert answer.status_code == 503 and "try again in a moment" in answer.json()["detail"]


def test_a_stage_is_kept_out_of_the_windows_folder_even_when_finish_json_cannot_be_read(tmp_path):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "pending", "step": "handwriting", "runId": "r1"})
    stage = tmp_path / "window" / "handwriting_stage"
    stage.mkdir(parents=True)
    (stage / "handwriting.jsonl").write_text('{"path": "a.jpg", "values": {}}\n', encoding="utf-8")
    keep_root = tmp_path / "local" / finish.KEPT_STAGES
    with held(finish_file(out)):
        with pytest.raises(OSError) as raised:
            finish.keep_stage_until_kept(stage, out, keep_root)
    kept = list(keep_root.iterdir())
    assert not stage.exists() and len(kept) == 1 and str(kept[0]) in str(raised.value)  # kept, and said where


def test_a_change_the_note_cannot_take_is_still_said_until_a_later_write(tmp_path, monkeypatch):
    from src.generic import finish

    short_write_waits(monkeypatch)
    out = finished_run(tmp_path, {"state": "done", "step": None, "started": "2026-01-01T00:00:00+00:00"})
    finish.note_files_behind(out, "the first change")
    with read_open(runstore.run_dir(out) / finish.BEHIND_FILE, seconds=2.0):  # its replace refused past the waits
        finish.note_files_behind(out, "the second change")
    assert "the second change" in finish.files_behind(out)["what"]  # never dropped without a word
    finish.write_finish_state(out, {"state": "done", "step": None, "started": "2100-01-01T00:00:00+00:00"})
    finish._files_caught_up(out, finish._behind_seen(out))
    assert finish.files_behind(out) is None  # a write that began after it shows it


# ------------------------------------------------------------------------------------------------ WP-A's last review


def keep_stage(finish, stage: Path, out: Path, keep_root: Path, run_id: str):
    """``keep_stage_until_kept`` as the agent calls it (with its run's id; code before that took no ``run_id``)."""
    try:
        return finish.keep_stage_until_kept(stage, out, keep_root, run_id=run_id)
    except TypeError:
        return finish.keep_stage_until_kept(stage, out, keep_root)


def test_the_runs_handwriting_kept_where_finish_json_could_not_say_is_put_in_by_the_next_save(tmp_path):
    from src.generic import finish
    from src.generic.library import local_data_dir
    from tests.test_overlay import make_record

    out = make_record(tmp_path, 6, 13, "none")
    summary = json.loads((runstore.run_dir(out) / "run.json").read_text(encoding="utf-8"))
    (runstore.run_dir(out) / "run.json").write_text(json.dumps(dict(summary, runId="r1")), encoding="utf-8")
    stage = tmp_path / "window" / "handwriting_stage"
    stage.mkdir(parents=True)
    rows = "".join(json.dumps({"path": str(tmp_path / "scans" / f"S{index:04d}.jpg"), "rel": f"scans/S{index:04d}.jpg",
                               "values": {"School": "KEPT"}, "uncertain": [], "crossed": [], "error": ""}) + "\n" for index in range(6))
    (stage / "handwriting.jsonl").write_text(rows, encoding="utf-8")
    finish.write_finish_state(out, {"state": "pending", "step": "handwriting", "steps": ["handwriting", "check", "files"],
                                    "runId": "r1", "handwritingFrom": str(stage), "handwritingKept": False})
    with held(finish_file(out)):  # at the run's end: finish.json cannot be read to say where the stage goes
        with pytest.raises(OSError):
            keep_stage(finish, stage, out, local_data_dir() / finish.KEPT_STAGES, "r1")
    finish.write_result_files(out, ["csv"])  # Save result files, later
    assert (runstore.run_dir(out) / "handwriting.jsonl").read_text(encoding="utf-8") == rows  # the run's handwriting is in
    state = finish.read_finish(out)
    assert not state.get("handwritingLost") and state.get("handwritingKept")  # nothing says lost; nothing read again


def test_a_correction_bulk_action_and_undo_saved_while_the_audit_is_held_are_saved_and_audited_in_order(api, tmp_path):
    from tests.test_results_bulk import _audit

    out, run, origin = opened(api, tmp_path)
    audit = runstore.run_dir(out) / "audit.jsonl"
    with held(audit):
        single = api.post("/api/runs/sheet/edit", json={"dir": run, "i": 3, "values": {"Q2": "C"}}, headers=origin)
        bulk = api.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": [0, 2]}, headers=origin)
        undo = api.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": bulk.json().get("undo")}, headers=origin)
    assert [single.status_code, bulk.status_code, undo.status_code] == [200, 200, 200]  # saved: said saved
    last = api.post("/api/runs/sheet/edit", json={"dir": run, "i": 5, "values": {"Q2": "C"}}, headers=origin)
    assert last.status_code == 200
    lines = _audit(out)
    assert len(lines) == 1 + 1 + 2 + 2 + 1  # the first correction, then everything said while it was held, then the last
    assert [line.get("via") for line in lines[2:6]] == ["bulk", "bulk", "undo", "undo"]  # in order
    assert lines[-1]["sheet"].endswith("S005.jpg") and not (runstore.run_dir(out) / "audit.waiting.jsonl").exists()


def test_the_status_lock_never_waits_long(tmp_path):
    from agent.app import status_lock
    from src.generic import patient_io

    with patient_io.background(), status_lock(tmp_path / "status.json"):
        assert patient_io.read_waits() == patient_io.LOCKED_WAITS  # "Stop handwriting only" waits about 1.4 s at most
        assert patient_io.write_waits() == patient_io.LOCKED_WAITS


def test_a_handwriting_stop_after_the_run_ended_writes_nothing_and_beside_the_watcher_loses_nothing(tmp_path):
    from agent.app import mark_handwriting_stopping, read_status_file, status_lock, write_status_file

    status_file = tmp_path / "status.json"
    write_status_file(status_file, {"state": "done", "omrState": "done", "contactState": "done"})
    mark_handwriting_stopping(status_file, lambda: True)
    assert read_status_file(status_file) == {"state": "done", "omrState": "done", "contactState": "done"}  # its last word
    write_status_file(status_file, {"state": "running", "omrState": "running", "contactState": "running"})
    mark_handwriting_stopping(status_file, lambda: False)  # the window's run is another one now
    assert read_status_file(status_file)["contactState"] == "running"
    changing = threading.Event()

    def watcher() -> None:
        with status_lock(status_file):  # the watcher's read-change-write
            status = read_status_file(status_file)
            changing.set()
            threading.Event().wait(0.3)
            status["omrState"] = "done"
            write_status_file(status_file, status)

    other = threading.Thread(target=watcher)
    other.start()
    changing.wait(5)
    mark_handwriting_stopping(status_file, lambda: True)  # the stop arrives while the watcher writes
    other.join()
    final = read_status_file(status_file)
    assert final["omrState"] == "done" and final["contactState"] == "stopping"  # neither change lost


def test_an_ai_batch_start_never_waits_long_under_the_lock_the_screens_need(tmp_path, monkeypatch):
    from src.generic import patient_io

    batches = ai_batches_of(tmp_path)
    folder = tmp_path / "out"
    (folder / ".crator").mkdir(parents=True)
    waits = []
    monkeypatch.setattr(type(batches), "_save", lambda self, where, state: waits.append(patient_io.write_waits()))
    monkeypatch.setattr(threading.Thread, "start", lambda self: None)  # no packing in this test
    batches.start(folder, ["csv"], 1)
    assert waits == [patient_io.LOCKED_WAITS]


def test_a_summary_opens_while_its_google_batchs_state_cannot_be_read(api, tmp_path):
    from agent.ai_batches import state_path

    out, run, origin = opened(api, tmp_path)
    state = state_path(out)
    state.parent.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps({"state": "submitted", "id": "b1", "parts": []}), encoding="utf-8")
    with held(state):
        answer = api.get("/api/runs/summary", params={"dir": run})
    assert answer.status_code == 200 and answer.json()["aiBatch"] is None and answer.json()["aiBatchUnread"] is True


def test_paid_answers_kept_aside_go_in_before_another_reading_and_nothing_is_read_again(api, tmp_path, monkeypatch):
    import subprocess

    from tests.test_ai_batch import _open, _seed

    out = _seed(tmp_path)
    record = runstore.run_dir(out)
    kept_rows = [dict(json.loads(line), uncertain=[]) for line in (record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    kept = "".join(json.dumps(row) + "\n" for row in kept_rows)
    (record / f"handwriting.ai-answers-20261115-120000-{digest_of(record / 'handwriting.jsonl')}.jsonl").write_text(kept, encoding="utf-8")
    started = []
    real = subprocess.Popen

    def popen(command, *args, **kwargs):
        if any("--handwritingOnly" == str(part) for part in command):
            started.append(command)
            raise OSError("TEST: no reading is started here")
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    run = _open(api, out)
    answer = api.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure"}, headers={"Origin": "http://127.0.0.1:5757"})
    assert answer.status_code == 400 and "no unsure" in answer.json()["detail"]  # no reading starts: nothing left to read
    time.sleep(0.5)
    assert (record / "handwriting.jsonl").read_text(encoding="utf-8") == kept  # the paid answers are in the record
    assert started == []  # nothing read (or paid for) again
    assert not list(record.glob("handwriting.ai-answers-*.jsonl"))


def test_a_column_order_with_the_template_held_is_answered_in_words(api, tmp_path):
    out, run, origin = opened(api, tmp_path)
    with held(runstore.run_dir(out) / "template" / "template.json"):
        answer = api.post("/api/runs/columns", json={"dir": run, "layout": ["Q1"]}, headers=origin)
    assert answer.status_code == 409 and "Save it again in a moment" in answer.json()["detail"]


def test_a_first_look_at_a_finish_that_cannot_be_read_is_unknown_never_none(tmp_path):
    from src.generic import finish

    out = finished_run(tmp_path, {"state": "running", "step": "files"})
    with held(finish_file(out)):
        assert finish.finish_state(out)["state"] == "unknown"  # the screen polls on, never "no finish"


def test_a_note_kept_in_memory_is_written_into_its_file_at_the_next_look(tmp_path, monkeypatch):
    from src.generic import finish

    short_write_waits(monkeypatch)
    out = finished_run(tmp_path, {"state": "done", "step": None})
    finish.note_files_behind(out, "the first change")
    with read_open(runstore.run_dir(out) / finish.BEHIND_FILE, seconds=2.0):
        finish.note_files_behind(out, "the second change")
    assert finish._note_key(out) in finish._UNSAVED_NOTES  # kept in memory while its file was held
    finish.files_behind(out)  # Results' next look
    written = json.loads((runstore.run_dir(out) / finish.BEHIND_FILE).read_text(encoding="utf-8"))
    assert "the second change" in written["what"] and finish._note_key(out) not in finish._UNSAVED_NOTES  # survives a restart


def test_the_template_librarys_lock_never_waits_long(tmp_path):
    from src.generic import library as library_module
    from src.generic import patient_io

    with patient_io.background(), library_module._LOCK:  # a template import in a job: the list waits on this lock
        assert patient_io.read_waits() == patient_io.LOCKED_WAITS and patient_io.write_waits() == patient_io.LOCKED_WAITS


def test_a_batch_whose_record_is_held_stays_on_the_list_of_batches(tmp_path):
    from tests.test_runstore import _make_run

    registry = registry_of(tmp_path, 0)
    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    registry.add(out)
    assert [item["dir"] for item in registry.list()] == [str(out.resolve())]
    with held(runstore.run_dir(out) / "run.json"):
        listed = registry.list()
    assert [item["dir"] for item in listed] == [str(out.resolve())] and listed[0].get("unread")  # never left out


def test_opening_a_batch_while_the_list_of_batches_is_held_is_a_momentary_answer(api, tmp_path):
    from src.generic.library import local_data_dir

    out, run, origin = opened(api, tmp_path)
    listed = local_data_dir() / "recent_runs.json"
    stat = listed.stat()
    os.utime(listed, ns=(stat.st_atime_ns, stat.st_mtime_ns + 10 ** 9))
    with held(listed):
        answer = api.post("/api/runs/open", json={"dir": str(out)}, headers=origin)
    assert answer.status_code == 503 and "try again in a moment" in answer.json()["detail"]


# ------------------------------------------------------------------------------------------------ WP-A's re-check


def kept_for_run(tmp_path: Path):
    """A batch read again from Results while finish.json is held: its record holds the newer reading; the run's own
    handwriting sits in handwriting-kept as <runId>-<hex> (finish.json still names the window's stage, gone)."""
    from src.generic import finish
    from src.generic.library import local_data_dir
    from tests.test_overlay import make_record

    out = make_record(tmp_path, 4, 13, "none")
    summary = json.loads((runstore.run_dir(out) / "run.json").read_text(encoding="utf-8"))
    (runstore.run_dir(out) / "run.json").write_text(json.dumps(dict(summary, runId="r1")), encoding="utf-8")
    kept = local_data_dir() / finish.KEPT_STAGES / "r1-0123abcd"
    kept.mkdir(parents=True)
    paths = [str(tmp_path / "scans" / f"S{index:04d}.jpg") for index in range(4)]
    (kept / "handwriting.jsonl").write_text("".join(json.dumps({"path": path, "values": {"School": "OLDER"}}) + "\n"
                                                    for path in paths), encoding="utf-8")
    newer = "".join(json.dumps({"path": path, "values": {"School": "NEWER"}}) + "\n" for path in paths)
    (runstore.run_dir(out) / "handwriting.jsonl").write_text(newer, encoding="utf-8")
    finish.write_finish_state(out, {"state": "pending", "step": "handwriting", "runId": "r1",
                                    "handwritingFrom": str(tmp_path / "window" / "gone"), "handwritingKept": False})
    return out, kept, newer


@pytest.mark.parametrize("hold_inside", [False, True])
def test_a_newer_reading_is_never_written_over_by_the_runs_kept_rows(tmp_path, monkeypatch, hold_inside):
    from src.generic import finish

    import contextlib

    short_write_waits(monkeypatch)
    out, kept, newer = kept_for_run(tmp_path)
    holder = held(kept / "handwriting.jsonl") if hold_inside else contextlib.nullcontext()  # inside: it cannot be removed
    with held(finish_file(out)), holder:  # finish.json neither read nor written at the reading's end
        finish.handwriting_read_again(out)  # a Read handwriting from Results has ended
    finish.write_result_files(out, ["csv"])  # a later Save result files
    assert (runstore.run_dir(out) / "handwriting.jsonl").read_text(encoding="utf-8") == newer  # never the older rows


def test_kept_answers_never_go_in_over_rows_written_since(tmp_path):
    from agent.api import put_kept_answers_first

    out = tmp_path / "out"
    record = out / ".crator"
    record.mkdir(parents=True)
    final = record / "handwriting.jsonl"
    final.write_text('{"path": "a.jpg"}\n', encoding="utf-8")
    name = f"handwriting.ai-answers-20261115-120000-{digest_of(final)}.jsonl"
    (record / name).write_text('{"path": "a.jpg", "values": {"Name": "AI"}}\n', encoding="utf-8")
    final.write_text('{"path": "a.jpg"}\n{"path": "b.jpg", "values": {"Name": "RUN"}}\n', encoding="utf-8")  # a Save since
    with pytest.raises(RuntimeError) as raised:
        put_kept_answers_first(out)
    assert "written again since that reading began" in str(raised.value)  # said, never dropped silently
    assert '"b.jpg"' in final.read_text(encoding="utf-8") and (record / name).is_file()


def test_a_read_with_ai_never_goes_over_rows_written_while_it_read(tmp_path, monkeypatch):
    from src.generic import handwriting as hw
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.fields import zone_columns
    from tests.test_moved_scans_readers import _FakeAI, _processed, _record, compile_template, load_template_document

    template, scans, out = _processed(tmp_path)
    meta = compile_template(load_template_document(template))["crator"]
    columns = [column for zone in ai_unsure_zones(meta) for column in zone_columns(zone)]
    rows = [{"path": row["path"], "rel": row["rel"], "values": {column: "x" for column in columns}, "uncertain": list(columns),
             "crossed": [], "error": ""} for row in hw.read_rows(_record(out))]
    final = out / ".crator" / hw.FINAL_FILE
    final.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    started = digest_of(final)
    written = "".join(json.dumps(dict(row, values={column: "RUN" for column in columns}, uncertain=[])) + "\n" for row in rows)

    class SaveMeanwhile(_FakeAI):
        def extract(self, crops):  # while AI reads, Save result files puts the run's handwriting in
            final.write_text(written, encoding="utf-8")
            return super().extract(crops)

    try:
        hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=SaveMeanwhile(),
                                      engine="ai-unsure", record_path=_record(out))
        said = False
    except RuntimeError:
        said = True
    assert final.read_text(encoding="utf-8") == written  # never replaced by rows read before it was written
    kept = sorted((out / ".crator").glob("handwriting.ai-answers-*.jsonl"))
    assert len(kept) == 1 and kept[0].name.endswith(f"-{started}.jsonl")  # AI's answers kept, named after their base
    assert len(hw.read_rows(kept[0])) == len(rows) and said  # the job is told (agent/api.py says what to do)


def test_audit_lines_waiting_beside_are_copied_in_once(tmp_path):
    folder = tmp_path / ".crator"
    folder.mkdir()
    (folder / "audit.jsonl").write_text('{"n": 1}\n', encoding="utf-8")
    waiting = folder / "audit.waiting.jsonl"
    waiting.write_text('{"n": 2}\n{"n": 3}\n', encoding="utf-8")
    with read_open(waiting, seconds=1.0):  # it cannot be deleted just after its lines are copied in
        runstore._append_audit(folder, [{"n": 4}])
    runstore._append_audit(folder, [{"n": 5}])
    lines = [json.loads(line)["n"] for line in (folder / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines == [1, 2, 3, 4, 5]  # each line once, in order


def test_a_batch_never_shown_whose_record_is_held_is_listed_without_numbers(tmp_path):
    from tests.test_runstore import _make_run

    registry = registry_of(tmp_path, 0)
    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    registry.add(out)
    with held(runstore.run_dir(out) / "run.json"):
        listed = registry.list()  # never shown since the agent started
    assert listed and listed[0]["counts"]["total"] is None  # "-" on the screen, never a false 0


def test_the_record_swap_waits_for_a_held_file_up_to_three_minutes_and_says_so(tmp_path):
    from src.generic.run_folders import swap_in_record

    staging, final, previous = tmp_path / ".crator.new", tmp_path / ".crator", tmp_path / ".crator.prev"
    for folder, words in ((staging, "new"), (final, "old")):
        folder.mkdir()
        (folder / "run.json").write_text(words, encoding="utf-8")
    now, said = [0.0], []

    def pause(seconds):
        now[0] += seconds

    with held(final / "run.json"):  # the Results list's build of a 1-lakh batch holding a file of the record
        with pytest.raises(PermissionError):
            swap_in_record(staging, final, previous, sleep=pause, clock=lambda: now[0])
        assert now[0] >= 175.0  # waited about 3 minutes (30 s before)
        now[0] = 0.0
        with pytest.raises(PermissionError):
            swap_in_record(staging, final, previous, sleep=pause, clock=lambda: now[0], held=lambda: said.append(True))
    assert said == [True]  # said once that it waits
    assert (final / "run.json").read_text(encoding="utf-8") == "old" and (staging / "run.json").is_file()


# ------------------------------------------------------------------------------------------------ WP-A's read of 0c27c16


def save_meanwhile(monkeypatch, batch: Path, final: Path, rows: str) -> threading.Thread:
    """Save result files putting the run's handwriting in (under the batch's files lock, as the finish does), forced to
    come right after the check of handwriting.jsonl's digest that precedes a replace (the second digest of a Read with
    AI's merge, the first of a kept answers file put in): it waits for the files lock, else it is done at once."""
    from src.generic import patient_io
    from src.generic.finish import files_lock

    def save() -> None:
        with files_lock(batch, wait=60):
            temp = final.with_name("handwriting.jsonl.save-tmp")
            temp.write_text(rows, encoding="utf-8")
            os.replace(temp, final)

    finish = threading.Thread(target=save)
    real, seen = patient_io.file_digest_hex, []

    def digest(path):
        value = real(path)
        if Path(path) == final:
            seen.append(value)
            if len(seen) == finish.when and not finish.is_alive():
                finish.start()
                finish.join(timeout=1.5)  # lands at once, unless the check holds the files lock
        return value

    monkeypatch.setattr(patient_io, "file_digest_hex", digest)
    return finish


def test_the_runs_rows_saved_between_a_read_with_ais_check_and_its_replace_survive(tmp_path, monkeypatch):
    from src.generic import handwriting as hw
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.fields import zone_columns
    from tests.test_moved_scans_readers import _FakeAI, _processed, _record, compile_template, load_template_document

    template, scans, out = _processed(tmp_path)
    meta = compile_template(load_template_document(template))["crator"]
    columns = [column for zone in ai_unsure_zones(meta) for column in zone_columns(zone)]
    rows = [{"path": row["path"], "rel": row["rel"], "values": {column: "x" for column in columns}, "uncertain": list(columns),
             "crossed": [], "error": ""} for row in hw.read_rows(_record(out))]
    final = out / ".crator" / hw.FINAL_FILE
    final.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    run_rows = "".join(json.dumps(dict(row, values={column: "RUN" for column in columns}, uncertain=[])) + "\n" for row in rows)
    finish = save_meanwhile(monkeypatch, out, final, run_rows)
    finish.when = 2  # the merge's check (its first digest: before it reads its rows)
    try:
        hw.run_handwriting_extraction(scans, out / ".crator", template, info_threads=1, extractor=_FakeAI(),
                                      engine="ai-unsure", record_path=_record(out))
    finally:
        finish.join(timeout=60)
    assert final.read_text(encoding="utf-8") == run_rows  # never replaced by AI's rows read before the run's went in


def test_the_runs_rows_saved_between_a_kept_answers_check_and_its_replace_survive(tmp_path, monkeypatch):
    from agent.api import put_kept_answers_first

    out = tmp_path / "out"
    record = out / ".crator"
    record.mkdir(parents=True)
    final = record / "handwriting.jsonl"
    final.write_text('{"path": "a.jpg"}\n', encoding="utf-8")
    (record / f"handwriting.ai-answers-20261115-120000-{digest_of(final)}.jsonl").write_text(
        '{"path": "a.jpg", "values": {"Name": "AI"}}\n', encoding="utf-8")
    run_rows = '{"path": "a.jpg"}\n{"path": "b.jpg", "values": {"Name": "RUN"}}\n'
    finish = save_meanwhile(monkeypatch, out, final, run_rows)
    finish.when = 1
    try:
        put_kept_answers_first(out)
    finally:
        finish.join(timeout=60)
    assert final.read_text(encoding="utf-8") == run_rows  # never replaced by the kept answers after the check


def test_older_kept_answers_go_at_once_when_a_newer_one_is_there(tmp_path):
    from agent.api import put_kept_answers_first

    out = tmp_path / "out"
    record = out / ".crator"
    record.mkdir(parents=True)
    final = record / "handwriting.jsonl"
    final.write_text('{"path": "a.jpg"}\n', encoding="utf-8")
    older = record / f"handwriting.ai-answers-20261115-110000-{digest_of(final)}.jsonl"
    older.write_text('{"path": "a.jpg", "values": {"Name": "AI"}}\n', encoding="utf-8")
    newer = record / f"handwriting.ai-answers-20261115-120000-{'0' * 16}.jsonl"
    newer.write_text('{"path": "a.jpg", "values": {"Name": "AI"}}\n', encoding="utf-8")
    with pytest.raises(RuntimeError) as raised:
        put_kept_answers_first(out)
    assert newer.name in str(raised.value) and newer.is_file()  # the one file the words name
    assert not older.exists() and older.with_name(older.name + ".superseded").is_file()  # never refused next


def test_a_reading_that_went_in_is_never_failed_by_a_record_file_that_is_not_what_it_should_be(tmp_path):
    from src.generic import finish

    out = tmp_path / "out"
    record = out / ".crator"
    record.mkdir(parents=True)
    (record / "run.json").write_text("not JSON", encoding="utf-8")
    finish.handwriting_read_again(out)  # its kept stages cannot be looked for: logged, never raised
    (record / finish.BEHIND_FILE).write_text('{"n": "x", "what": []}', encoding="utf-8")
    finish.note_files_behind(out, "the handwriting read")  # a note that is not one: never raised, still said
    assert "the handwriting read" in finish.files_behind(out)["what"]


def test_a_saved_correction_is_never_failed_by_audit_lines_that_are_not_utf8(tmp_path):
    folder = tmp_path / ".crator"
    folder.mkdir()
    (folder / "audit.jsonl").write_text('{"n": 1}\n', encoding="utf-8")
    (folder / "audit.waiting.jsonl").write_bytes(b'{"n": 2, "by": "\xff"}\n')
    runstore._append_audit(folder, [{"n": 3}])  # never raised (the correction is saved)
    lines = [json.loads(line)["n"] for line in (folder / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert lines == [1, 2, 3]


def test_answers_left_merging_by_a_merge_that_died_go_in_and_nothing_is_read_again(api, tmp_path, monkeypatch):
    import subprocess

    from tests.test_ai_batch import _open, _seed

    out = _seed(tmp_path)
    record = runstore.run_dir(out)
    kept_rows = [dict(json.loads(line), uncertain=[]) for line in (record / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    kept = "".join(json.dumps(row) + "\n" for row in kept_rows)
    merging = record / f"handwriting.ai-answers-20261115-120000-{digest_of(record / 'handwriting.jsonl')}.jsonl.merging"
    merging.write_text(kept, encoding="utf-8")  # its merge waited for the files lock; the agent was closed meanwhile
    started = []
    real = subprocess.Popen

    def popen(command, *args, **kwargs):
        if any("--handwritingOnly" == str(part) for part in command):
            started.append(command)
            raise OSError("TEST: no reading is started here")
        return real(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", popen)
    run = _open(api, out)
    answer = api.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure"}, headers={"Origin": "http://127.0.0.1:5757"})
    assert answer.status_code == 400 and "no unsure" in answer.json()["detail"]  # nothing left to read
    time.sleep(0.5)
    assert (record / "handwriting.jsonl").read_text(encoding="utf-8") == kept  # the paid answers are in the record
    assert started == []  # nothing read (or paid for) again
    assert not list(record.glob("handwriting.ai-answers-*"))


def test_a_live_merges_answers_are_never_adopted(tmp_path):
    from agent.api import keep_merging, put_kept_answers_first
    from src.generic import batch_lock

    out = tmp_path / "out"
    record = out / ".crator"
    record.mkdir(parents=True)
    final = record / "handwriting.jsonl"
    final.write_text('{"path": "a.jpg"}\n', encoding="utf-8")
    merging = record / f"handwriting.ai-answers-20261115-120000-{digest_of(final)}.jsonl.merging"
    merging.write_text('{"path": "a.jpg", "values": {"Name": "AI"}}\n', encoding="utf-8")
    holding, release = threading.Event(), threading.Event()

    def live_merge() -> None:  # a merge waiting for the files lock holds its merge lock (another process in use)
        with batch_lock.hold(out, batch_lock.MERGE_AT):
            holding.set()
            release.wait(30)

    merge = threading.Thread(target=live_merge)
    merge.start()
    try:
        assert holding.wait(10)
        put_kept_answers_first(out)
        keep_merging(record)
        assert merging.is_file() and final.read_text(encoding="utf-8") == '{"path": "a.jpg"}\n'  # its own, untouched
    finally:
        release.set()
        merge.join(30)
    keep_merging(record)  # its merge has ended: adopted
    assert not merging.exists() and merging.with_suffix("").is_file()
