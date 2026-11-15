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
