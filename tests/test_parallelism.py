"""How a worker budget becomes processes and threads (FINDINGS F36): every worker is used, also when the
budget does not divide evenly or is larger than two threads for each of the at most 12 processes."""

from __future__ import annotations

import multiprocessing

import pytest

from src.generic import runner
from src.generic.runner import MAX_PROCESSES, MIN_SHEETS_FOR_PROCESSES, plan_parallelism, thread_shares


@pytest.mark.parametrize("workers", [4, 5, 7, 8, 9, 13, 18, 24, 25, 27, 31, 40])
def test_every_worker_is_used(workers):
    processes, threads = plan_parallelism(workers, 1000)
    shares = thread_shares(processes, threads)
    assert processes == min(MAX_PROCESSES, workers // 2)
    assert sum(shares) == workers and len(shares) == processes
    assert max(shares) - min(shares) <= 1 and min(shares) >= 1


def test_the_old_even_splits_are_unchanged():
    # 8 workers were 4 x 2 and 24 were 12 x 2 before; they still are.
    assert thread_shares(*plan_parallelism(8, 1000)) == [2, 2, 2, 2]
    assert thread_shares(*plan_parallelism(24, 1000)) == [2] * 12
    assert thread_shares(*plan_parallelism(9, 1000)) == [3, 2, 2, 2]
    assert thread_shares(*plan_parallelism(27, 1000)) == [3, 3, 3] + [2] * 9


def test_small_budgets_and_batches_use_threads_in_one_process():
    assert plan_parallelism(3, 1000) == (1, 3)
    assert plan_parallelism(27, MIN_SHEETS_FOR_PROCESSES - 1) == (1, 27)
    assert thread_shares(1, 27) == [27]


def test_a_forced_process_count_gets_every_worker_and_at_least_one_thread_each():
    assert plan_parallelism(7, 1000, "3") == (3, 7) and thread_shares(3, 7) == [3, 2, 2]
    assert plan_parallelism(4, 1000, "8") == (8, 8) and thread_shares(8, 8) == [1] * 8
    assert plan_parallelism(7, 1000, "1") == (1, 7)
    assert plan_parallelism(7, 1000, "no") == plan_parallelism(7, 1000)


def test_each_worker_process_takes_the_next_share(monkeypatch):
    monkeypatch.setattr(runner, "SheetProcessor", lambda *args: "processor")
    slot = multiprocessing.get_context("spawn").Value("i", 0)
    taken = []
    try:
        for _ in range(4):  # the fourth is a worker the pool replaced: it gets the smallest share
            runner._worker_init((), [3, 2, 2], None, slot)
            taken.append(runner._WORKER_POOL._max_workers)
            runner._WORKER_POOL.shutdown(wait=False)
    finally:
        runner._WORKER_PROCESSOR = runner._WORKER_POOL = None
    assert taken == [3, 2, 2, 2]


def test_an_odd_budget_runs_whole_in_spawned_workers(tmp_path):
    import cv2
    import numpy as np

    from src.engine import template_documents as documents
    from src.generic.runner import GenericRun
    from tests.test_sheet_engine import BASE

    path = documents.write_template(tmp_path / "template", BASE)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    image = np.full((400, 300), 255, dtype=np.uint8)
    cv2.circle(image, (60, 30), 8, 0, -1)
    encoded = cv2.imencode(".png", image)[1].tobytes()
    for index in range(MIN_SHEETS_FOR_PROCESSES + 2):
        (inputs / f"sheet_{index:02d}.png").write_bytes(encoded)
    summary = GenericRun(inputs, tmp_path / "output", path, num_threads=5, progress=lambda *_: None).run()
    assert summary["workers"] == {"processes": 2, "threadsPerProcess": 2, "threads": 5}
    assert summary["counts"]["total"] == summary["counts"]["ok"] == MIN_SHEETS_FOR_PROCESSES + 2
