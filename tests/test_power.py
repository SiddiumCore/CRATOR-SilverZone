"""Worker processes opt out of Windows background throttling (src/utils/power.py)."""

import sys

import pytest

from src.utils import power


@pytest.mark.skipif(sys.platform != "win32", reason="Windows power throttling API")
def test_keep_full_speed_opts_this_process_out_of_throttling():
    assert power.keep_full_speed() is True
    assert power.full_speed_requested() is True


def test_keep_full_speed_is_a_no_op_elsewhere(monkeypatch):
    monkeypatch.setattr(power.sys, "platform", "darwin")
    assert power.keep_full_speed() is False
    assert power.full_speed_requested() is False


def test_worker_initialisers_ask_for_full_speed(monkeypatch):
    calls = []
    monkeypatch.setattr(power, "keep_full_speed", lambda: calls.append("called") or True)

    from src.generic import handwriting, runner

    class Reader:
        @staticmethod
        def load():
            return "reader"

    import src.generic.handwriting_local as handwriting_local

    monkeypatch.setattr(handwriting_local, "LocalTextReader", Reader)
    handwriting._local_init()
    assert calls == ["called"]

    monkeypatch.setattr(runner, "SheetProcessor", lambda *args: "processor")
    runner._worker_init((), 1)
    assert calls == ["called", "called"]
    runner._WORKER_POOL.shutdown(wait=False)
    runner._WORKER_PROCESSOR = runner._WORKER_POOL = None
    handwriting._LOCAL_READER = None
