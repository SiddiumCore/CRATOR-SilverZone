"""An index is never built after its agent has gone, nor anywhere but the folder named when the agent started (14
November 2026: a test's run left a batch's list in the real %LOCALAPPDATA%\\CRATOR\\results-index after its environment
was put back)."""

from __future__ import annotations

import threading
import time

from agent import results_indexes
from agent.results_indexes import Indexes
from src.generic import results_index as ri
from tests.test_overlay import make_record


def _settled(indexes, folder, seconds=60.0):
    entry = indexes._entry(folder)
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        task = entry.task
        if task is None or task.finished.is_set():
            return
        time.sleep(0.02)
    raise AssertionError("the build did not end")


def test_the_folder_is_named_when_the_agent_starts_never_later(tmp_path, monkeypatch):
    out = make_record(tmp_path, 40, 61, "part")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "agent-data"))
    indexes = Indexes()
    root = indexes.root
    assert root == tmp_path / "agent-data" / ri.INDEX_FOLDER
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "other-data"))  # the environment put back, as after a test
    indexes.prebuild(out)
    _settled(indexes, out)
    assert list(root.glob("*.sqlite")) and not (tmp_path / "other-data").exists()
    indexes.close()


def test_after_close_nothing_is_built_and_a_build_going_is_stopped_and_cleared(tmp_path, monkeypatch):
    out = make_record(tmp_path, 40, 62, "part")
    indexes = Indexes(root=tmp_path / "indexes")
    began, real = threading.Event(), ri.build

    def slow_build(folder, target, progress=None, stop=None):
        target.write_bytes(b"half-built")
        began.set()
        while not (stop and stop()):
            time.sleep(0.01)
        raise ri.Cancelled()

    monkeypatch.setattr(results_indexes.ri, "build", slow_build)
    indexes.prebuild(out)
    assert began.wait(10)
    started = time.monotonic()
    indexes.close()
    assert time.monotonic() - started < 10
    task = indexes._entry(out).task
    assert task.finished.is_set() and not task.thread.is_alive()
    assert not list((tmp_path / "indexes").glob("*"))  # its half-built file went with it
    monkeypatch.setattr(results_indexes.ri, "build", real)
    indexes.prebuild(out)  # a watcher still finishing after the agent closed
    time.sleep(0.3)
    assert not list((tmp_path / "indexes").glob("*.sqlite")) and indexes._entry(out).task.thread is None


def test_the_agent_closes_its_indexes_when_it_shuts_down(tmp_path):
    from fastapi.testclient import TestClient

    from agent.app import create_app

    app = create_app()
    with TestClient(app):
        indexes = app.state.api_context.results_indexes if hasattr(app.state, "api_context") else None
    if indexes is None:  # where the agent keeps it
        import gc

        indexes = next(item for item in gc.get_objects() if isinstance(item, Indexes) and item.root.is_relative_to(tmp_path))
    assert indexes._closed
    assert indexes.root.is_relative_to(tmp_path)  # this test's own data folder
