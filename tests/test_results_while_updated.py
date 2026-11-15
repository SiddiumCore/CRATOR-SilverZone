"""WINDOW2 item 3: when "Continue reading handwriting" ended with Results open, the batch's list was updated with the
reading and a picture asked at that moment was refused (409 "preparing"); the screen kept a broken picture. A picture
(and the sheet's file opened in Windows) needs only the sheet's record line, which folding a reading or corrections in
never changes: it is answered at once from the list as last committed. The list itself keeps its contract (a list read
during the update says how far it got) and the screen keeps its rows meanwhile (web: ResultsPage ``folding``).
Invented data only (tests/results_index_batches.py)."""

import threading
import time

from tests.results_index_batches import make_record, sheet_rows
from tests.test_results_index_review import ORIGIN, _hold_fold_in, _open, _rewrite_handwriting, _task, client  # noqa: F401


def _held_fold(client, tmp_path, monkeypatch, count=120):  # noqa: F811
    out = make_record(tmp_path, count, 21, hw=0.8)
    rows = sheet_rows(out)
    run = _open(client, out)
    release = threading.Event()
    _hold_fold_in(monkeypatch, release)
    _rewrite_handwriting(out)
    first = client.get("/api/runs/sheets", params={"dir": run})
    assert first.status_code == 409 and first.json()["code"] == "list_preparing"  # the list's contract is unchanged
    for _ in range(200):
        task = _task(client, run)
        if task is not None and task.places_ready.is_set():
            break
        time.sleep(0.05)
    assert _task(client, run) is not None and not _task(client, run).finished.is_set()
    return run, rows, release


def test_a_picture_asked_while_a_reading_is_folded_in_is_answered_at_once(client, tmp_path, monkeypatch):  # noqa: F811
    run, rows, release = _held_fold(client, tmp_path, monkeypatch)
    try:
        for row in rows[:5]:
            started = time.monotonic()
            answer = client.get("/api/runs/sheet/image", params={"dir": run, "i": row["i"]})
            took = time.monotonic() - started
            # The invented record has no scan files: "not available" (404), the sheet's own answer, never "preparing".
            assert answer.status_code == 404, answer.text
            assert "preparing" not in answer.text.lower()
            assert took < 0.5, took  # not held for the update's wait (a second) or its end
        unknown = client.get("/api/runs/sheet/image", params={"dir": run, "i": 10_000})
        assert unknown.status_code == 404 and "not found" in unknown.json()["detail"].lower()
        assert not _task(client, run).finished.is_set()  # all of it while the update went on
    finally:
        release.set()
    for _ in range(200):
        if client.get("/api/runs/sheets", params={"dir": run}).status_code == 200:
            break
        time.sleep(0.05)
    assert client.get("/api/runs/sheets", params={"dir": run}).status_code == 200


def test_a_sheet_and_the_list_still_say_preparing_while_a_reading_is_folded_in(client, tmp_path, monkeypatch):  # noqa: F811
    """What depends on the reading's rows (the open sheet's values, a list page) is not answered from the old rows:
    "preparing" (the screen asks again by itself and keeps what it shows), and the right answer after."""
    run, rows, release = _held_fold(client, tmp_path, monkeypatch)
    try:
        sheet = client.get("/api/runs/sheet", params={"dir": run, "i": rows[0]["i"]})
        assert sheet.status_code == 409 and sheet.json()["code"] == "list_preparing"
    finally:
        release.set()
    for _ in range(200):
        sheet = client.get("/api/runs/sheet", params={"dir": run, "i": rows[0]["i"]})
        if sheet.status_code == 200:
            break
        time.sleep(0.05)
    assert sheet.status_code == 200 and sheet.json()["i"] == rows[0]["i"]
