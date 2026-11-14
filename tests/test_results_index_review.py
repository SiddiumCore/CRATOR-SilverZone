"""Review 4 of ADR-056 stage 2 (the Results index), each finding as a test of the right behaviour: nothing answered
"preparing" is taken for done, a range is resolved against the list the user saw, a damaged or unwritable index is
dealt with, a written correction is never reported unsaved, a file rewritten with the same size and time is seen,
leftovers go, the issue filter lists each sheet once on every SQLite, Evaluate's lookups as before, a record that
cannot be read is said as that, a big bulk action is quick and holds no batch, and the build's memory stays flat.
Invented data only (tests/results_index_batches.py)."""

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import tracemalloc
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import results_indexes
from agent.api import select_sheets, status_stats
from src.generic import results_index as ri
from src.generic import runstore
from tests.results_index_batches import make_record, sheet_rows
from tests.test_results_index_sessions import Ready, compare

ORIGIN = {"Origin": "http://127.0.0.1:5757"}


def oracle_ids(out, status="", issue="", q=""):
    _summary, sheets = runstore.load_run(out)
    _d, meta = runstore.load_template_meta(out)
    return [s["i"] for s in select_sheets({"sheets": sheets, "meta": meta}, status, issue, q)]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    from agent.app import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


def _indexes(client) -> results_indexes.Indexes:
    for route in client.app.routes:
        for cell in getattr(getattr(route, "endpoint", None), "__closure__", None) or ():
            if isinstance(cell.cell_contents, results_indexes.Indexes):
                return cell.cell_contents
    raise AssertionError("no Indexes")


def _open(client, out: Path) -> str:
    run = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN).json()["dir"]
    for _ in range(400):
        if not client.get("/api/runs/summary", params={"dir": run}).json().get("preparing"):
            return run
        time.sleep(0.05)
    raise AssertionError("the list was not prepared")


def _hold_fold_in(monkeypatch, release: threading.Event):
    """A reading's rows found, then its update of the list held until ``release`` (as a long one at 1 lakh)."""
    real = ri.Index.refresh

    def slow(self, *args, **kwargs):
        if kwargs.get("rebase"):
            release.wait(30)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(ri.Index, "refresh", slow)


def _hold_build(monkeypatch, release: threading.Event):
    real = ri.build

    def slow(output_dir, target, progress=None, stop=None):
        def report(done, total):
            if progress:
                progress(done, total)
            release.wait(30)
        return real(output_dir, target, report, stop)

    monkeypatch.setattr(ri, "CHUNK", 10)
    monkeypatch.setattr(ri, "build", slow)


def _rewrite_handwriting(out: Path, word: str = "STONE2") -> None:
    rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    for row in rows[:10]:
        row["values"]["School"] = word
    runstore.write_handwriting_results(out, rows)


def _task(client, run):
    return _indexes(client)._entry(Path(run)).task


# ---------------------------------------------------------------- F1: "preparing" is never an answer that something was done

def test_a_change_made_while_a_reading_is_folded_in_is_written_at_once_as_the_old_path_writes_it(client, tmp_path, monkeypatch):
    """WP-A measured a correction waiting 3.9-7.1 s behind a reading's update of the list at 10,000 sheets: it is
    written beside that work, from the reading's new rows, and the list folds it in after."""
    import shutil

    out = make_record(tmp_path, 120, 9, hw=0.8)
    old = tmp_path / "old" / out.name
    shutil.copytree(out, old)  # the old path's copy: the same actions through runstore with load_run
    rows = sheet_rows(out)
    run = _open(client, out)
    verify = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(0, 40))}, headers=ORIGIN).json()
    assert verify["undo"]
    old_verify = runstore.bulk_edit(old, [row["rel"] for row in rows[0:40]], "verify")
    release = threading.Event()
    _hold_fold_in(monkeypatch, release)
    _rewrite_handwriting(out)
    shutil.copyfile(out / ".crator" / "handwriting.jsonl", old / ".crator" / "handwriting.jsonl")
    first = client.get("/api/runs/sheets", params={"dir": run})
    assert first.status_code == 409 and first.json()["code"] == "list_preparing"  # a list read: the progress, not 2xx
    for _ in range(100):
        task = _task(client, run)
        if task is not None and task.places_ready.is_set():
            break
        time.sleep(0.05)
    names = client.post("/api/runs/sheets/names", json={"dir": run, "items": [1, 2]}, headers=ORIGIN)
    assert names.status_code == 409 and names.json()["code"] == "list_preparing"  # copying names is refused, said so
    hw_sheet = next(row for row in rows if row["path"] in {json.loads(line)["path"] for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()[:10]})
    started = time.monotonic()
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": hw_sheet["i"], "values": {"School": "CLOUD9"}}, headers=ORIGIN)
    bulk = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(50, 60))}, headers=ORIGIN)
    undo = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": verify["undo"]}, headers=ORIGIN)
    took = time.monotonic() - started
    assert edit.status_code == 200 and edit.json()["ok"] and edit.json()["listChanged"], edit.text
    assert bulk.status_code == 200 and bulk.json()["undo"] and bulk.json().get("listChanged")
    assert undo.status_code == 200 and undo.json()["changed"] == verify["changed"]
    assert took < 3, took  # not held up by the update of the list
    assert _task(client, run) is not None and not _task(client, run).finished.is_set()  # it was still going on
    # the old path, the same changes: the same edits.json (its "from" values from the new reading)
    runstore.save_edit(old, hw_sheet["rel"], values={"School": "CLOUD9"})
    runstore.bulk_edit(old, [row["rel"] for row in rows[50:60]], "verify")
    runstore.undo_bulk_edit(old, {"action": "verify", "before": old_verify["before"], "after": old_verify["after"], "columns": []})

    def without_times(path):
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data.values():
            for change in (entry.get("values") or {}).values():
                change.pop("at", None)
        return data

    assert without_times(out / ".crator" / "edits.json") == without_times(old / ".crator" / "edits.json")
    release.set()
    _open(client, out)
    _summary, sheets = runstore.load_run(out)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in sheets]


def test_a_change_waits_for_a_build_and_is_refused_past_the_limit_with_the_undo_kept(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 60, 11, hw=0.5)
    run = _open(client, out)
    verify = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(0, 20))}, headers=ORIGIN).json()
    release = threading.Event()
    _hold_build(monkeypatch, release)
    runstore.set_intelligence(out, not runstore.intelligence_on(runstore.read_summary(out)))  # the list is built again
    assert client.get("/api/runs/sheets", params={"dir": run}).json()["code"] == "list_preparing"
    answers = {}
    thread = threading.Thread(target=lambda: answers.setdefault("edit", client.post(
        "/api/runs/sheet/edit", json={"dir": run, "i": 3, "values": {"roll": "777"}}, headers=ORIGIN)))
    thread.start()
    time.sleep(1.5)
    assert thread.is_alive()  # it waits for the list while it is built
    release.set()
    thread.join(30)
    assert answers["edit"].status_code == 200 and answers["edit"].json()["sheet"]["values"]["roll"] == "777"
    # past the limit: refused with the words, nothing done, the undo kept
    release.clear()
    monkeypatch.setattr(results_indexes, "ACTION_WAIT_S", 0.6)
    import agent.api as api

    monkeypatch.setattr(api, "ACTION_WAIT_S", 0.6)
    monkeypatch.setattr(results_indexes, "ACTION_WAIT_S", 0.6)
    runstore.set_intelligence(out, not runstore.intelligence_on(runstore.read_summary(out)))
    client.get("/api/runs/sheets", params={"dir": run})
    try:
        for body in ({"dir": run, "action": "verify", "items": [30, 31]}, {"dir": run, "action": "undo", "undo": verify["undo"]}):
            answer = client.post("/api/runs/sheets/bulk", json=body, headers=ORIGIN)
            assert answer.status_code == 409 and answer.json()["code"] == "list_preparing", answer.text
        edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 4, "values": {"roll": "778"}}, headers=ORIGIN)
        assert edit.status_code == 409 and edit.json()["code"] == "list_preparing"
    finally:
        release.set()
    sheets = runstore.load_run(out)[1]
    assert not sheets[30]["verified"] and sheets[4]["values"]["roll"] != "778" and sheets[0]["verified"]  # nothing done
    _open(client, out)
    undo = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": verify["undo"]}, headers=ORIGIN)
    assert undo.status_code == 200 and undo.json()["changed"] == verify["changed"]  # the undo was kept


# ---------------------------------------------------------------- F2: a range by position is resolved against the list seen

def test_a_range_by_position_is_refused_on_a_list_that_changed(client, tmp_path):
    out = make_record(tmp_path, 300, 13, hw=0.5)
    run = _open(client, out)
    seen = client.get("/api/runs/sheets/ids", params={"dir": run, "status": "review,error"}).json()
    shown, version = seen["items"], seen["version"]
    same = client.get("/api/runs/sheets/ids", params={"dir": run, "status": "review,error", "offset": 150, "limit": 11, "version": version}).json()
    assert same["items"] == shown[150:161]
    first = sheet_rows(out)[shown[1]]
    runstore.save_edit(out, first["rel"], verified=True)  # another tab or PC: a sheet near the top leaves the list
    moved = client.get("/api/runs/sheets/ids", params={"dir": run, "status": "review,error", "offset": 150, "limit": 11, "version": version})
    assert moved.status_code == 409 and moved.json()["code"] == "list_changed"
    whole = client.get("/api/runs/sheets/ids", params={"dir": run, "status": "review,error", "version": version})
    assert whole.status_code == 409  # Ctrl+A too


# ---------------------------------------------------------------- F3: a damaged index is built again, once; a finished build is durable

def _damage(path: Path) -> None:
    data = bytearray(path.read_bytes())
    page = 4096
    pages = len(data) // page
    for k in range(pages // 3, pages // 3 + 20):
        data[k * page:(k + 1) * page] = bytes(page)
    path.write_bytes(bytes(data))


def test_a_damaged_index_is_built_again_once_then_kept_in_memory(tmp_path, monkeypatch):
    out = make_record(tmp_path, 3000, 21, hw=0.7)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    with Ready(indexes, out) as index:
        index.total()
    entry = indexes._entry(out)
    for round_ in (1, 2):
        path = entry.path
        with entry.lock:
            indexes._close(entry)
        _damage(path)
        answers = []
        for _ in range(2):
            try:
                with indexes.use(out) as index:
                    answers.append(len(index.page(offset=0, limit=3000)))
            except results_indexes.Preparing:
                answers.append("preparing")
        assert "preparing" in answers or answers[-1] == 3000
        compare(indexes, out, __import__("random").Random(round_), full=False, label=f"damaged {round_}")
        if round_ == 1:
            assert entry.path is not None and entry.path != path and not path.exists()  # built again on the disk
            entry.damaged = 1  # a second failure in a row follows: no loop of rebuilds
    assert entry.memory and "kept in memory" in (indexes.note(out) or "")


def test_a_finished_build_is_on_the_disk_before_it_becomes_the_index(tmp_path, monkeypatch):
    out = make_record(tmp_path, 40, 22, hw=0.5)
    order = []
    real_sync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(ri.os, "fsync", lambda fd: (order.append("fsync"), real_sync(fd))[1])
    monkeypatch.setattr(results_indexes.os, "replace", lambda a, b: (order.append("replace" if str(a).endswith(".building") else "other"), real_replace(a, b))[1])
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    with Ready(indexes, out):
        pass
    assert order.index("fsync") < order.index("replace")


# ---------------------------------------------------------------- F4: a bulk action of many sheets: quick, in the background, no batch held

def test_a_big_bulk_action_reads_no_record_line_and_updates_the_list_in_the_background(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 400, 31, hw=0.6)
    run = _open(client, out)
    monkeypatch.setattr(ri, "SYNC_LIMIT", 50)
    reads = []
    real = ri._read_many
    monkeypatch.setattr(ri, "_read_many", lambda path, places: (reads.append(path.name), real(path, places))[1])
    real_at = ri._read_at
    monkeypatch.setattr(ri, "_read_at", lambda path, *a: (reads.append(path.name), real_at(path, *a))[1])
    answer = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(0, 400))}, headers=ORIGIN).json()
    assert answer["ok"] and answer["changed"] > 50 and answer["undo"] and answer.get("listChanged")
    assert "sheets.jsonl" not in reads  # verifying reads no record line
    summary = _open(client, out)  # the list follows in the background
    assert summary
    _summary, sheets = runstore.load_run(out)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in sheets]
    undo = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": answer["undo"]}, headers=ORIGIN).json()
    assert undo["changed"] == answer["changed"]
    _open(client, out)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in runstore.load_run(out)[1]]


# ---------------------------------------------------------------- F5 + F12: a correction in edits.json is reported saved

def test_a_full_disk_never_reports_a_saved_correction_unsaved_and_the_batch_keeps_working(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 60, 11, hw=0.5)
    run = _open(client, out)
    indexes = _indexes(client)
    entry = indexes._entry(Path(run))
    with entry.lock:
        indexes._close(entry)
    real_connect = ri.connect

    def full(path):
        conn = real_connect(path)
        if str(path) != ":memory:":
            pages = conn.execute("PRAGMA page_count").fetchone()[0]
            conn.execute(f"PRAGMA max_page_count={pages}")  # this computer's disk is full: the file cannot grow
        return conn

    monkeypatch.setattr(ri, "connect", full)
    answers = []
    for k in range(40):
        edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": k, "values": {"School": "A LONGER INVENTED VALUE " * 20}}, headers=ORIGIN)
        if edit.status_code == 409 and edit.json().get("code") == "list_preparing":
            time.sleep(0.2)
            edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": k, "values": {"School": "A LONGER INVENTED VALUE " * 20}}, headers=ORIGIN)
        answers.append((edit.status_code, edit.json().get("ok")))
    assert all(code == 200 and ok for code, ok in answers), answers
    assert len([key for key, entry_ in runstore.read_edits(out).items() if (entry_.get("values") or {}).get("School")]) == 40
    summary = client.get("/api/runs/summary", params={"dir": run}).json()
    for _ in range(100):
        if not summary.get("preparing"):
            break
        time.sleep(0.05)
        summary = client.get("/api/runs/summary", params={"dir": run}).json()
    assert "kept in memory" in (summary.get("indexNote") or "") and "full" in summary["indexNote"]
    _summary, sheets = runstore.load_run(out)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in sheets]


def test_a_correction_written_while_the_record_changed_is_reported_saved(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 60, 12, hw=1.0)
    run = _open(client, out)
    real = ri.Index.refresh

    def stale(self, *args, **kwargs):
        raise ri.Stale("handwriting.jsonl changed")

    monkeypatch.setattr(ri.Index, "refresh", stale)
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 4, "values": {"roll": "888"}}, headers=ORIGIN)
    assert edit.status_code == 200 and edit.json()["ok"] and edit.json()["listChanged"]
    monkeypatch.setattr(ri, "SYNC_LIMIT", 0)
    bulk = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": [1, 2, 3]}, headers=ORIGIN)
    assert bulk.status_code == 200 and bulk.json()["undo"]  # written: the undo is given
    monkeypatch.setattr(ri.Index, "refresh", real)
    monkeypatch.setattr(ri, "SYNC_LIMIT", 2000)
    _open(client, out)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in runstore.load_run(out)[1]]


# ---------------------------------------------------------------- F6: edits.json rewritten with the same size and time

def test_a_foreign_correction_with_the_same_size_and_time_is_seen(tmp_path, monkeypatch):
    out = make_record(tmp_path, 80, 5, hw=0.5)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    sheet = sheet_rows(out)[10]
    with Ready(indexes, out) as index:
        ri.edit(index, 10, {"roll": "555"})
    edits = out / ".crator" / "edits.json"
    before = edits.stat()
    runstore.save_edit(out, sheet["rel"], values={"roll": "556"})  # another PC, the same size
    assert edits.stat().st_size == before.st_size
    os.utime(edits, ns=(before.st_atime_ns, before.st_mtime_ns))  # a 2-second clock (FAT32) keeps the time
    with indexes.use(out, verify=True) as index:  # Results opens the batch: the bytes are compared
        assert index.final(10)["values"]["roll"] == "556"
    # A third write by this agent on top of another such write never adopts the foreign one as its own.
    before = edits.stat()
    runstore.save_edit(out, sheet_rows(out)[11]["rel"], values={"roll": "557"})
    other = edits.stat()
    os.utime(edits, ns=(before.st_atime_ns, before.st_mtime_ns))
    if other.st_size == before.st_size:
        with Ready(indexes, out) as index:
            ri.edit(index, 12, {"roll": "558"})
    compare(indexes, out, __import__("random").Random(6), full=False, label="same stat")


def test_the_bytes_are_compared_at_most_every_minute(tmp_path, monkeypatch):
    out = make_record(tmp_path, 30, 6, hw=0.5)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    with Ready(indexes, out):
        pass
    reads = []
    real = ri.edits_file_digest
    monkeypatch.setattr(ri, "edits_file_digest", lambda folder: (reads.append(1), real(folder))[1])
    for _ in range(5):
        with indexes.use(out):
            pass
    assert len(reads) == 0  # just compared (the first look)
    indexes._entry(out).index._content_checked -= ri.CONTENT_CHECK_S + 1
    for _ in range(5):
        with indexes.use(out):
            pass
    assert len(reads) == 1


# ---------------------------------------------------------------- F9 / F15: leftovers go and count against the cap

KILL = r'''
import sys, time
sys.path.insert(0, sys.argv[3])
from src.generic import results_index as ri
from agent import results_indexes
from pathlib import Path
real = ri.build
def build(o, t, progress=None, stop=None):
    return real(o, t, lambda d, n: time.sleep(0.2), stop)
ri.CHUNK = 20
ri.build = build
idx = results_indexes.Indexes(root=Path(sys.argv[2]))
try:
    with idx.use(Path(sys.argv[1]), wait=0.1):
        pass
except results_indexes.Preparing:
    pass
time.sleep(60)
'''


def test_leftovers_of_a_stopped_build_and_journals_go_and_count(tmp_path):
    out = make_record(tmp_path, 400, 7, hw=0.5)
    root = tmp_path / "idx"
    script = tmp_path / "kill.py"
    script.write_text(KILL, encoding="utf-8")
    proc = subprocess.Popen([sys.executable, str(script), str(out), str(root), str(Path(__file__).resolve().parents[1])],
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        for _ in range(200):
            if root.exists() and list(root.glob("*.building")):
                break
            time.sleep(0.1)
        time.sleep(0.5)
    finally:
        proc.kill()  # CRATOR closed while the list was prepared
        proc.wait()
    assert list(root.glob("*.building"))
    orphan = root / ("0" * 40 + ".1.sqlite-journal")
    orphan.write_bytes(b"x" * 1000)
    indexes = results_indexes.Indexes(root=root)
    with Ready(indexes, out) as index:
        assert index.total() == 400
    assert not list(root.glob("*.building")) and not orphan.exists()
    # the cap counts every file: a big leftover of another batch is let go first
    other = root / ("1" * 40 + ".2.building")
    other.write_bytes(b"x" * 10_000)
    ri.prune(root, keep_bytes=10 ** 9, keep=[indexes._entry(out).path])
    assert not other.exists()
    indexes.drop(out.resolve())
    assert not list(root.iterdir())


def test_the_index_of_a_batch_that_no_longer_exists_goes(tmp_path):
    out = make_record(tmp_path, 30, 8, hw=0.5)
    root = tmp_path / "idx"
    indexes = results_indexes.Indexes(root=root)
    with Ready(indexes, out):
        pass
    entry = indexes._entry(out)
    with entry.lock:
        indexes._close(entry)
    import shutil

    shutil.rmtree(out)
    assert list(root.glob("*.sqlite"))
    results_indexes.Indexes(root=root).clean()  # the next CRATOR (whether a batch exists is looked at in the background)
    for _ in range(100):
        if not list(root.glob("*.sqlite")):
            break
        time.sleep(0.05)
    assert not list(root.glob("*.sqlite"))


# ---------------------------------------------------------------- F10: the issue filter lists each sheet once (SQLite 3.51 and 3.53)

def test_issue_filter_with_two_codes_lists_each_sheet_once(tmp_path):
    out = make_record(tmp_path, 200, 3, hw=0.8)
    target = tmp_path / "i.sqlite"
    ri.build(out, target)
    index = ri.Index(out, ri.connect(target))
    for issue in ("icr_low,duplicate", "duplicate,icr_differs,no_markers", "edited,duplicate"):
        expected = oracle_ids(out, "", issue, "")
        assert index.ids("", issue, "") == expected, (sqlite3.sqlite_version, issue)
        assert index.count("", issue, "") == len(expected)
        assert index.ids("review,error", issue, "s0") == oracle_ids(out, "review,error", issue, "s0")


# ---------------------------------------------------------------- F11: Evaluate as before

def test_key_from_sheet_finds_a_non_ascii_name_as_before(client, tmp_path):
    out = make_record(tmp_path, 120, 17, hw=0.0)
    run = _open(client, out)
    rows = sheet_rows(out)
    named = next(row for row in rows if row["file"] != row["file"].lower() and not row["file"].isascii())
    answer = client.post("/api/eval/key-from-sheet", json={"dir": run, "file": named["file"].upper()}, headers=ORIGIN)
    wanted = named["file"].upper().strip().lower()
    old = next(s["i"] for s in runstore.load_run(out)[1] if str(s.get("file", "")).lower() == wanted)
    assert answer.status_code == 200 and answer.json()["i"] == old


def test_evaluate_sheets_carry_raw_and_size_when_matched_by_id(tmp_path):
    from src.scoring.checked_sheets import locate_sheet

    out = make_record(tmp_path, 80, 18, hw=0.3)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    _summary, sheets = runstore.load_run(out)
    with Ready(indexes, out) as index:
        listed = list(ri.IndexSheets(index))
        for old, new in zip(sheets, listed):
            assert (old.get("raw"), old.get("size"), old.get("M")) == (new.get("raw"), new.get("size"), new.get("M"))
        target = next(s for s in sheets if s.get("raw"))
        found = locate_sheet({"index": 10_000, "id": target["rel"]}, ri.IndexSheets(index))  # by id: iterated
        assert found["raw"] == target["raw"] and found["size"] == target["size"]


# ---------------------------------------------------------------- F13: a record that cannot be read is not this computer's disk

def test_a_record_that_cannot_be_read_is_said_as_that(tmp_path, monkeypatch):
    out = make_record(tmp_path, 40, 19, hw=0.5)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    real = ri._lines_with_offsets

    def gone(path, errors="strict", hasher=None):
        if path.name == "sheets.jsonl":
            raise OSError(64, "The specified network name is no longer available")
        return real(path, errors, hasher)

    monkeypatch.setattr(ri, "_lines_with_offsets", gone)
    with pytest.raises((results_indexes.Failed, results_indexes.Preparing)):
        with indexes.use(out, wait=5):
            pass
    for _ in range(100):
        try:
            with indexes.use(out, wait=5):
                pass
        except results_indexes.Failed as exc:
            message = str(exc)
            break
        except results_indexes.Preparing:
            time.sleep(0.05)
    assert "record of this batch could not be read" in message and "network" in message
    assert indexes._disk_failed_at == 0 and not indexes.note(out)  # never blamed on this computer's disk
    monkeypatch.setattr(ri, "_lines_with_offsets", real)
    os.utime(out / ".crator" / "sheets.jsonl")  # the share is back: the record changed for the index
    with Ready(indexes, out) as index:
        assert index.total() == 40


# ---------------------------------------------------------------- F8b: the build never holds the handwriting rows

def _build_peak(root: Path, count: int, seed: int, big: bool):
    out = make_record(root, count, seed, hw=1.0)
    if big:
        rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
        for row in rows:
            row["values"].update({f"Note_{k}": "INVENTED TEXT " * 20 for k in range(10)})  # big rows: ~3 KB each
        runstore.write_handwriting_results(out, rows)
    size = (out / ".crator" / "handwriting.jsonl").stat().st_size
    tracemalloc.start()
    ri.build(out, root / "i.sqlite")
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return size, peak


def test_the_build_holds_no_handwriting_rows(tmp_path):
    """The same sheets with small and with big handwriting rows: the build's peak grows by a small part of what the
    rows grow by (it keeps their places and one chunk of them at a time, never all of them)."""
    small_size, small_peak = _build_peak(tmp_path / "a", 8000, 23, big=False)
    big_size, big_peak = _build_peak(tmp_path / "b", 8000, 23, big=True)
    assert big_peak - small_peak < (big_size - small_size) / 3, (small_peak, big_peak, small_size, big_size)


# ---------------------------------------------------------------- F5 (WP-A's note): the app's words, a bounded memory copy

def test_a_folder_that_cannot_be_written_is_said_in_the_apps_words_and_the_memory_copy_is_bounded(tmp_path, monkeypatch):
    first = make_record(tmp_path / "a", 60, 25, hw=0.5)
    second = make_record(tmp_path / "b", 60, 26, hw=0.5)
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the index folder would be", encoding="utf-8")
    indexes = results_indexes.Indexes(root=blocked / "results-index")  # this computer's folder for it cannot be written
    with Ready(indexes, first) as index:
        assert index.total() == 60
    note = indexes.note(first)
    assert note.startswith("Results could not keep this batch's list on this computer's disk (the folder that keeps it on this computer cannot be written)")
    assert "kept in memory while CRATOR runs (about 1 MB)" in note and "sqlite" not in note.lower() and "database" not in note
    # Room for one list only: opening the second lets the first go (it is prepared again when it is opened).
    monkeypatch.setattr(results_indexes, "MEMORY_BUDGET", 60 * results_indexes.MEMORY_PER_SHEET + 1000)
    with Ready(indexes, second) as index:
        assert index.total() == 60
    assert indexes._entry(first).index is None and indexes._memory_used() <= results_indexes.MEMORY_BUDGET
    # A batch too big for the room left: said, never kept in memory.
    monkeypatch.setattr(results_indexes, "MEMORY_BUDGET", 10 * results_indexes.MEMORY_PER_SHEET)
    big = make_record(tmp_path / "c", 60, 27, hw=0.5)
    with pytest.raises(results_indexes.Failed) as failed:
        for _ in range(200):
            try:
                with indexes.use(big, wait=5):
                    break
            except results_indexes.Preparing:
                time.sleep(0.05)
    assert "too big to keep in memory" in str(failed.value) and "cannot be written" in str(failed.value)


def test_disk_words():
    assert results_indexes.disk_words(sqlite3.OperationalError("unable to open database file")) == "the folder that keeps it on this computer cannot be written"
    assert results_indexes.disk_words(sqlite3.OperationalError("database or disk is full")) == "this computer's disk is full"
    assert results_indexes.disk_words(sqlite3.OperationalError("attempt to write a readonly database")) == "the folder that keeps it on this computer cannot be written"
    assert results_indexes.disk_words(sqlite3.OperationalError("disk I/O error")) == "this computer's disk reported an error"
    assert results_indexes.disk_words(PermissionError(13, "Access is denied")) == "the folder that keeps it on this computer cannot be written"


# ---------------------------------------------------------------- handwriting.jsonl rewritten with the same size and time

def test_a_reading_rewritten_with_the_same_size_and_time_on_a_coarse_clock_is_seen(tmp_path, monkeypatch):
    """Another PC sharing the batch's folder reads the handwriting again (or merges a Google batch part) on a USB drive
    whose clock keeps 2 s: same size, same time. The bytes are compared on such a drive (not on NTFS: no cost there)."""
    out = make_record(tmp_path, 80, 28, hw=1.0)
    hw = out / ".crator" / "handwriting.jsonl"
    coarse = 1_794_000_000 * 10 ** 9  # a whole number of seconds, as FAT32 keeps it
    os.utime(hw, ns=(coarse, coarse))
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    with Ready(indexes, out):
        pass
    rows = [json.loads(line) for line in hw.read_text(encoding="utf-8").splitlines()]
    target = next(row for row in rows if row["values"].get("School") == "MAPLE")
    target["values"]["School"] = "RIVER"  # the same length
    runstore.write_handwriting_results(out, rows)
    os.utime(hw, ns=(coarse, coarse))
    indexes._entry(out).verify = True  # Results opens the batch
    compare(indexes, out, __import__("random").Random(28), full=True, label="same stat reading")
    # On a fine clock the reading's bytes are never read for this (the time shows any rewrite).
    os.utime(hw, ns=(coarse + 123_456, coarse + 123_456))
    with Ready(indexes, out):
        pass
    reads = []
    real = ri.file_digest
    monkeypatch.setattr(ri, "file_digest", lambda path: (reads.append(path.name), real(path))[1])
    indexes._entry(out).verify = True
    with Ready(indexes, out):
        pass
    assert "handwriting.jsonl" not in reads


# ---------------------------------------------------------------- WP-A's AI start checks: never "done" without the list

def test_the_ai_starts_wait_for_a_list_being_built_and_are_refused_with_the_words_past_the_limit(client, tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-key")
    out = make_record(tmp_path, 60, 29, hw=0.8)
    (tmp_path / "scans").mkdir(exist_ok=True)
    summary = json.loads((out / ".crator" / "run.json").read_text(encoding="utf-8"))
    summary["inputDir"] = str(tmp_path / "scans")
    (out / ".crator" / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    run = _open(client, out)
    started = []
    from agent.ai_batches import AiBatches

    monkeypatch.setattr(AiBatches, "start", lambda self, *args, **kwargs: started.append(args) or {"state": "packing"})  # never Google
    release = threading.Event()
    _hold_build(monkeypatch, release)
    import agent.api as api

    monkeypatch.setattr(api, "ACTION_WAIT_S", 0.6)
    runstore.set_intelligence(out, not runstore.intelligence_on(runstore.read_summary(out)))  # the list is built again
    client.get("/api/runs/sheets", params={"dir": run})
    try:
        batch = client.post("/api/runs/ai-batch", json={"dir": run}, headers=ORIGIN)
        unsure = client.post("/api/runs/handwriting", json={"dir": run, "engine": "ai-unsure"}, headers=ORIGIN)
    finally:
        release.set()
    for answer in (batch, unsure):
        assert answer.status_code == 409 and answer.json()["code"] == "list_preparing", answer.text
        assert "being prepared" in answer.json()["detail"]
    assert not started  # nothing went to Google
    # with the action's wait (the list built meanwhile), the Google batch goes
    monkeypatch.setattr(api, "ACTION_WAIT_S", 60.0)
    _open(client, out)
    batch = client.post("/api/runs/ai-batch", json={"dir": run}, headers=ORIGIN)
    assert batch.status_code == 200 and started, batch.text
