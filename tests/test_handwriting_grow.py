"""The offline reader grows once the bubble reading of the same run is done (owner, 1 November 2026:
"OMR is getting processed very fast and we have to wait for the writing part"). Measured on the owner's
EBSR002 (1,289 sheets, five offline boxes, 28 logical processors): 30.8 s to 27.5 s, identical values."""

from __future__ import annotations

import threading
from concurrent.futures import Future
from types import SimpleNamespace

from src.generic import handwriting


class FakePool:
    def __init__(self, size):
        self.size, self.futures, self.shut = size, [], False

    def submit(self, *_args):
        future = Future()
        self.futures.append(future)
        return future

    def shutdown(self, **_kwargs):
        self.shut = True


def _reader(processes=2):
    reader = handwriting.LocalZoneReader.__new__(handwriting.LocalZoneReader)
    reader.targets, reader.charsets = [], []
    reader.processes = processes
    reader._pools, reader._sizes, reader._load = [], [], []
    reader._closed, reader._lock = False, threading.Lock()
    pools = []

    def add_pool(size):
        pool = FakePool(size)
        pools.append(pool)
        reader._pools.append(pool)
        reader._sizes.append(size)
        reader._load.append(0)

    reader._add_pool = add_pool
    add_pool(processes)
    return reader, pools


def test_the_reader_grows_into_a_second_pool_and_shares_the_work_by_load():
    reader, pools = _reader(2)
    first = [reader.submit([]) for _ in range(2)]
    assert len(pools[0].futures) == 2 and reader._load == [2]
    assert reader.grow(5) == 3 and reader.processes == 5 and [pool.size for pool in pools] == [2, 3]
    assert reader.grow(4) == 0  # never shrinks, never grows twice to the same size
    for _ in range(3):
        reader.submit([])
    assert reader._load == [2, 3] and len(pools[1].futures) == 3  # the new pool, still empty, filled up first
    reader.submit([])
    assert reader._load == [3, 3]  # 2/2 against 3/3: the first pool
    for future in first:
        future.set_result([])
    assert reader._load == [1, 3]
    reader.close()
    assert all(pool.shut for pool in pools) and reader.grow(9) == 0


def test_a_reader_in_this_process_never_grows():
    reader, pools = _reader(2)
    reader._pools, reader._sizes, reader._load = [], [], []
    assert reader.grow(8) == 0


def test_waiting_for_the_bubble_reading(tmp_path):
    staged = handwriting.StagedMatrices(tmp_path, [1240, 1760])
    (tmp_path / handwriting.STAGE_DONE).write_text("done", encoding="utf-8")
    assert staged.wait_done() is True
    staged.close()
    closed = handwriting.StagedMatrices(tmp_path / "missing", [1240, 1760])
    closed.close()
    assert closed.wait_done() is False


def test_more_readers_are_added_only_when_enough_sheets_are_left():
    assert handwriting.GROW_MIN_SHEETS_PER_PROCESS >= 4  # starting a reader process takes about a second
