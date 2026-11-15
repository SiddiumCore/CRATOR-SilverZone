"""Readers of a move's record (its state, plan, progress and list, the batch's record, the list of moves) while the
scans move (ADR-057; WP-A's run of 15 November 2026: a status poll answered "stopped" while 10,000 scans were moved,
and the move was 3.5 times slower while Results was used).

On Windows a file that is being replaced, or that another program holds unshared, cannot be opened at that instant
(PermissionError); and a file that a reader holds open cannot be replaced. What a reader could not read at an instant
is never taken for "the computer stopped", never starts, refuses or allows anything, is never kept as if it had been
read; and the mover never waits for a reader."""

from __future__ import annotations

import ctypes
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from src.generic import scan_moves, sheet_files
from src.generic.scan_moves import Mover, read_state
from src.generic.sheet_files import Locations, moves_folder
from tests.test_scan_moves import Batch, check_one_place

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows' file sharing")


@contextmanager
def held(path: Path, seconds: float = 0.0):
    """Another program holds ``path`` unshared (nobody else may open it: what an open meets on Windows at the instant
    the file is replaced, or while a program holds it so). ``seconds``: let go after that long (else at the end)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                     ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)  # GENERIC_READ, unshared, existing
    assert handle not in (None, ctypes.c_void_p(-1).value), ctypes.get_last_error()
    closed = threading.Lock()
    done = {"closed": False}

    def close() -> None:
        with closed:
            if not done["closed"]:
                kernel32.CloseHandle(handle)
                done["closed"] = True

    timer = threading.Timer(seconds, close) if seconds else None
    if timer is not None:
        timer.start()
    try:
        yield
    finally:
        if timer is not None:
            timer.cancel()
        close()


@contextmanager
def read_open(path: Path, seconds: float):
    """A reader holds ``path`` open as Python's own open does (others read it; nobody replaces it) for ``seconds``."""
    handle = open(path, "rb")
    timer = threading.Timer(seconds, handle.close)
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        handle.close()


def moving(tmp_path: Path, count: int = 4) -> Batch:
    """A move planned and going on: the plan written, the state "moving" with its counts."""
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(count)})
    batch.request()
    mover = Mover(batch.output)
    mover.state = read_state(batch.output)
    assert mover._make_plan(batch.scans) is None
    scan_moves.write_json(moves_folder(batch.output) / "state.json",
                          dict(read_state(batch.output), state="moving", total=count, moved={"processed": 1, "errors": 0}))
    return batch


@contextmanager
def mover_at(batch: Batch):
    """Another process is at the move: it holds the move's lock."""
    lock = scan_moves.MoveLock(moves_folder(batch.output))
    assert lock.acquire()
    try:
        yield
    finally:
        lock.release()


def file_moves(tmp_path: Path, *batches: Batch):
    from agent.file_moves import FileMoves
    from agent.jobs import JobManager

    moves = FileMoves(jobs=JobManager(), index_path=tmp_path / "file_moves.json")
    for batch in batches:
        moves._add(batch.output)
    return moves


# ------------------------------------------------------------------ the move's state


def test_a_state_not_read_at_an_instant_is_never_a_move_cut_short(tmp_path):
    batch = moving(tmp_path)
    state_file = moves_folder(batch.output) / "state.json"
    with mover_at(batch):
        with held(state_file, seconds=0.03):  # the instant of a replace: read again, the state as it is
            state = read_state(batch.output)
        assert state["state"] == "moving" and state["moved"] == {"processed": 1, "errors": 0}, state
        with held(state_file):  # held longer than a reader waits: someone is at the move, so it is moving
            state = read_state(batch.output)
        assert state["state"] == "moving" and not state.get("recovered"), state
    with held(state_file):  # nobody at the move, and still not read: neither cut short nor going on
        state = read_state(batch.output)
    assert state["state"] not in ("stopped", "moving", "waiting") and not state.get("recovered"), state
    assert not scan_moves.unfinished(state)


def test_a_state_lost_for_good_with_nobody_at_the_move_is_cut_short(tmp_path):
    """What F5 rules stays: a state missing (or damaged) on disk, looked at again, with the move's lock free."""
    batch = moving(tmp_path)
    (moves_folder(batch.output) / "state.json").unlink()
    with mover_at(batch):
        assert read_state(batch.output)["state"] == "moving"  # someone is at it: never "cut short"
    state = read_state(batch.output)
    assert state["state"] == "stopped" and state["recovered"] and "cut short" in state["message"]


def test_while_a_mover_is_at_it_the_screens_and_the_checks_before_a_run_never_read_stopped(tmp_path):
    """The worse defect: a status poll that met the state being replaced turned into "stopped", and the same read in
    the check before a run (or JPG copies, or processing the batch again) let it start while its scans moved."""
    batch = moving(tmp_path)
    moves = file_moves(tmp_path, batch)
    with mover_at(batch), held(moves_folder(batch.output) / "state.json"):
        assert "still moving the scans of batch E2" in (moves.busy_scans(batch.scans) or "")
        assert moves.busy_batch(batch.output)
        assert moves.left_behind(batch.scans) is None
        brief = moves.brief(batch.output)
        assert brief["state"] == "moving" and brief["running"], brief


def test_the_screen_keeps_the_counts_it_read_last_while_the_state_is_not_read(tmp_path):
    batch = moving(tmp_path)
    moves = file_moves(tmp_path, batch)
    with mover_at(batch):
        assert moves.brief(batch.output)["moved"] == {"processed": 1, "errors": 0}
        with held(moves_folder(batch.output) / "state.json"):
            brief = moves.brief(batch.output)
    assert brief["state"] == "moving" and brief["running"] and brief["moved"] == {"processed": 1, "errors": 0}, brief


def test_at_start_a_state_not_read_starts_no_second_mover_and_writes_nothing(tmp_path, monkeypatch):
    batch = moving(tmp_path)
    moves = file_moves(tmp_path, batch)
    state_file = moves_folder(batch.output) / "state.json"
    before = state_file.read_bytes()
    started = []
    monkeypatch.setattr(moves, "start", lambda folder, wait_for=None: started.append(Path(folder)))

    def no_retry(output_dir):
        raise AssertionError("Try again written over a state that was not read")

    monkeypatch.setattr(scan_moves, "retry", no_retry)
    with mover_at(batch), held(state_file):
        moves.resume()
    assert state_file.read_bytes() == before
    assert [Path(item) for item in moves._index()] == [batch.output]
    # The job it starts meets the other process's lock and looks again later; it never moves beside it.
    assert started == [batch.output]


def test_try_again_never_writes_over_a_state_it_could_not_read(tmp_path):
    batch = moving(tmp_path)
    state_file = moves_folder(batch.output) / "state.json"
    before = state_file.read_bytes()
    with held(state_file, seconds=0.6):  # longer than a reader waits; shorter than a writer waits
        state = scan_moves.retry(batch.output)
    assert state is not None and state.get("unread"), state
    time.sleep(0.7)
    assert state_file.read_bytes() == before


# ------------------------------------------------------------------ the mover never waits for a reader


def test_the_movers_counts_never_wait_for_a_reader(tmp_path):
    batch = moving(tmp_path)
    mover = Mover(batch.output)
    mover.state = read_state(batch.output)
    state_file = moves_folder(batch.output) / "state.json"
    with read_open(state_file, 0.4):  # a reader holds the state (a replace of it is refused meanwhile)
        began = time.perf_counter()
        mover.state["moved"] = {"processed": 2, "errors": 0}
        mover._save_state()
        took = time.perf_counter() - began
    assert took < 0.1, took  # the counts go in with the next save; the mover moves on
    # A state the move depends on (moving, its end) waits for the reader, and is written.
    with read_open(state_file, 0.3):
        mover.state["moved"] = {"processed": 3, "errors": 0}
        mover._save_state(force=True)
    assert json.loads(state_file.read_text(encoding="utf-8"))["moved"] == {"processed": 3, "errors": 0}


def test_a_readers_look_at_the_lock_never_stalls_the_mover(tmp_path, monkeypatch):
    """``locked()`` takes the lock for an instant to see whether someone holds it; a mover starting at that instant
    tries again at once (it used to answer "Another CRATOR is moving these scans" and wait 30 seconds)."""
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(3)})
    batch.request()
    real = scan_moves.MoveLock.acquire
    calls = {"n": 0}

    def looked_at_once(self):
        calls["n"] += 1
        return False if calls["n"] == 1 else real(self)

    monkeypatch.setattr(scan_moves.MoveLock, "acquire", looked_at_once)
    assert batch.move()["state"] == "done"
    check_one_place(batch)


def test_a_plan_not_read_never_ends_the_move_done(tmp_path, monkeypatch):
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(5)})
    batch.request()
    mover = Mover(batch.output)
    mover.state = read_state(batch.output)
    assert mover._make_plan(batch.scans) is None
    with monkeypatch.context() as patched, held(moves_folder(batch.output) / "plan.jsonl"):
        patched.setattr(scan_moves, "MOVER_WAITS", (0.001,), raising=False)  # (the mover waits 5 s for its record)
        state = batch.move()
    assert state["state"] == "stopped" and "Try again" in state["message"], state
    assert all(Path(row["path"]).exists() for row in batch.rows)  # nothing moved on a plan not read
    assert scan_moves.retry(batch.output)["state"] == "waiting"
    assert batch.move()["state"] == "done"
    check_one_place(batch)


# ------------------------------------------------------------------ the resolver keeps only what it read


def two_batches_one_moved(tmp_path: Path):
    """Batches A and B read the same scans; B's move took them; a new scan of the same name is put where one was."""
    import shutil

    a = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(3)})
    b_output = a.output.parent / "E3"
    shutil.copytree(a.output, b_output)
    scan_moves.request_move(b_output, a.scans, None, None, a.created, a.started)
    assert Mover(b_output, retry_waits=(0.0,), sleep=lambda seconds: False).run()["state"] == "done"
    original = Path(a.rows[0]["path"])
    original.parent.mkdir(parents=True, exist_ok=True)
    original.write_bytes(b"another scan of that name" * 50)
    return a, b_output, original


def test_the_resolver_never_answers_another_file_when_the_record_is_not_read_at_an_instant(tmp_path):
    a, b_output, original = two_batches_one_moved(tmp_path)
    where = Locations(a.output)
    with held(a.output / ".crator" / "run.json"):
        found = where.locate(a.rows[0])
    assert found is None or found != original  # not available at that instant, never the other file
    found = where.locate(a.rows[0])  # read again once it can be: what B's move did
    assert found is not None and found != original and found.read_bytes() == a.data[a.rows[0]["rel"]]


def test_the_resolver_reads_the_plan_again_after_an_instant_it_could_not(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(3)})
    batch.request()
    assert batch.move()["state"] == "done"
    where = Locations(batch.output)
    with held(moves_folder(batch.output) / "plan.jsonl"):
        where.has_moves()
    assert where.has_moves()
    assert where.locate(batch.rows[1]).parent.parent.name == "Processed_files"


def test_the_resolver_reads_the_record_again_after_an_instant_it_could_not(tmp_path):
    a, b_output, _original = two_batches_one_moved(tmp_path)
    where = Locations(a.output)
    path_only = a.rows[1]["path"]  # a caller with only the path: the record says the sheet's fingerprint
    with held(a.output / ".crator" / "sheets.jsonl"):
        where.locate(path_only)
    found = where.locate(path_only)
    assert found is not None and found.read_bytes() == a.data[a.rows[1]["rel"]]


# ------------------------------------------------------------------ the list of moves


def test_the_list_of_moves_is_never_written_from_a_read_that_failed(tmp_path):
    first = moving(tmp_path / "one")
    second = moving(tmp_path / "two")
    moves = file_moves(tmp_path, first)
    with held(moves.index_path, seconds=0.05):
        moves._add(second.output)
    assert {Path(item) for item in moves._index()} == {first.output, second.output}


def test_a_list_of_moves_not_read_refuses_a_run_rather_than_allows_it(tmp_path):
    batch = moving(tmp_path)
    moves = file_moves(tmp_path, batch)
    with mover_at(batch), held(moves.index_path):
        assert moves.busy_scans(batch.scans)


# ------------------------------------------------------------------ the mover beside its readers


def _readers(batch: Batch, moves, stop: threading.Event, seen: dict) -> None:
    while not stop.is_set():
        state = read_state(batch.output)
        brief = moves.brief(batch.output)
        seen["looks"] += 1
        if state and (state.get("recovered") or state.get("state") == "stopped"):
            seen["stopped"].append(state.get("message"))
        if brief and brief.get("state") == "stopped":
            seen["stopped"].append(brief.get("message"))


@pytest.mark.parametrize("count", [int(os.environ.get("CRATOR_MOVE_READERS_STRESS") or 0) or 300])
def test_readers_looking_all_the_time_never_see_a_move_stopped(tmp_path, count):
    """A mover beside readers that look without a pause (state, brief, lock): none ever reads "stopped". With
    CRATOR_MOVE_READERS_STRESS=<scans> a large move (the slot's check)."""
    batch = Batch(tmp_path, {f"EBDL{n // 500:03d}/{n:05d}.jpg": "ok" for n in range(count)})
    moves = file_moves(tmp_path, batch)
    batch.request()
    stop = threading.Event()
    seen = {"looks": 0, "stopped": []}
    readers = [threading.Thread(target=_readers, args=(batch, moves, stop, seen), daemon=True) for _ in range(2)]
    for reader in readers:
        reader.start()
    try:
        moves.start(batch.output)  # as the agent runs it: a job (the screens see someone at it from the start)
        assert moves.wait_ended(batch.output, 600)
    finally:
        stop.set()
        for reader in readers:
            reader.join()
    state = read_state(batch.output)
    assert state["state"] == "done", state
    assert seen["looks"] > 10 and not seen["stopped"], seen["stopped"][:3]
    check_one_place(batch)
