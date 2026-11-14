"""The agent's Results indexes (agent/results_indexes.py, ADR-056 stage 2): the list prepared with its progress and
answered meanwhile, a build stopped when its screen is left (nothing half-built stays), a damaged index file rebuilt,
a disk that cannot hold one (memory, said once, no endless rebuild), a forgotten batch's index gone, a writer that dies
mid-update, several writers at once, and every Results endpoint equal to the old path."""

import json
import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from agent import results_indexes
from agent.api import select_sheets, status_stats
from src.generic import results_index as ri
from src.generic import runstore
from tests.test_overlay import PAGE
from tests.test_overlay import make_record as _make_record


def make_record(tmp_path, count, seed, handwriting):
    """The synthetic batch of test_overlay with the page size a summary needs (the picture's extent)."""
    out = _make_record(tmp_path, count, seed, handwriting)
    path = out / ".crator" / "run.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    summary["pageDimensions"] = PAGE
    path.write_text(json.dumps(summary), encoding="utf-8")
    return out
from tests.test_results_round3 import ORIGIN, client  # noqa: F401  (fixture)


def _open(client, out: Path) -> str:
    answer = client.post("/api/runs/open", json={"dir": str(out)}, headers=ORIGIN)
    assert answer.status_code == 200, answer.text
    return answer.json()["dir"]


def _ready(client, run: str, limit: float = 60.0):
    deadline = time.time() + limit
    while time.time() < deadline:
        summary = client.get("/api/runs/summary", params={"dir": run}).json()
        if not summary.get("preparing"):
            return summary
        time.sleep(0.1)
    raise AssertionError("the list was not prepared")


def _find_indexes(client) -> results_indexes.Indexes:
    for route in client.app.routes:
        endpoint = getattr(route, "endpoint", None)
        for cell in getattr(endpoint, "__closure__", None) or ():
            value = cell.cell_contents
            if isinstance(value, results_indexes.Indexes):
                return value
    raise AssertionError("no Indexes")


def test_every_results_endpoint_answers_what_the_old_path_answers(client, tmp_path):
    out = make_record(tmp_path, 300, 31, "part")
    run = _open(client, out)
    summary = _ready(client, run)
    old_summary, sheets = runstore.load_run(out)
    _document, meta = runstore.load_template_meta(out)
    bundle = {"sheets": sheets, "meta": meta}
    assert summary["summary"] == old_summary
    assert {key: summary[key] for key in ("statusCounts", "issueCounts", "reviewedCount")} == status_stats(sheets)
    for status, issue, q in [("", "", ""), ("review,error", "", ""), ("", "duplicate", ""), ("", "edited", ""), ("", "", "s01")]:
        expected = select_sheets(bundle, status, issue, q)
        page = client.get("/api/runs/sheets", params={"dir": run, "status": status, "issue": issue, "q": q, "offset": 5, "limit": 50}).json()
        assert page["total"] == len(expected)
        assert page["sheets"] == [ri.sheet_public(sheet) for sheet in expected[5:55]]
        ids = client.get("/api/runs/sheets/ids", params={"dir": run, "status": status, "issue": issue, "q": q}).json()
        assert ids["items"] == [sheet["i"] for sheet in expected]
        if expected:
            last = expected[-1]["i"]
            position = client.get("/api/runs/sheets/position", params={"dir": run, "i": last, "status": status, "issue": issue, "q": q}).json()
            assert position["position"] == len(expected) - 1
    one = client.get("/api/runs/sheet", params={"dir": run, "i": 7}).json()
    assert {key: one[key] for key in ("i", "status", "issues", "values", "edited", "verified", "path", "stats")} == {
        key: sheets[7].get(key, False if key == "verified" else None) for key in ("i", "status", "issues", "values", "edited", "verified", "path", "stats")}
    edit = client.post("/api/runs/sheet/edit", json={"dir": run, "i": 3, "values": {"roll": "555"}}, headers=ORIGIN).json()
    _summary, sheets = runstore.load_run(out)
    assert edit["sheet"] == ri.sheet_public(sheets[3])
    assert {key: edit[key] for key in ("statusCounts", "issueCounts", "reviewedCount")} == status_stats(sheets)
    bulk = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(10, 60))}, headers=ORIGIN).json()
    _summary, sheets = runstore.load_run(out)
    assert bulk["matched"] == 50 and bulk["changed"] > 0 and {key: bulk[key] for key in ("statusCounts", "issueCounts", "reviewedCount")} == status_stats(sheets)
    undone = client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "undo", "undo": bulk["undo"]}, headers=ORIGIN).json()
    _summary, sheets = runstore.load_run(out)
    assert undone["changed"] == bulk["changed"] and {key: undone[key] for key in ("statusCounts", "issueCounts", "reviewedCount")} == status_stats(sheets)
    assert edit["version"] < bulk["version"] < undone["version"]


def test_the_list_is_prepared_with_its_progress_and_a_left_screen_stops_it(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 120, 32, "none")
    run = _open(client, out)
    started = threading.Event()
    release = threading.Event()
    real = ri.build

    def slow(output_dir, target, progress=None, stop=None):
        def report(done, total):
            started.set()
            progress(done, total)
            release.wait(10)
            if stop and stop():
                raise ri.Cancelled()
        return real(output_dir, target, report, stop)

    monkeypatch.setattr(ri, "CHUNK", 10)
    monkeypatch.setattr(ri, "build", slow)
    first = client.get("/api/runs/summary", params={"dir": run})
    assert first.status_code == 200 and first.json()["preparing"] is not None and first.json()["statusCounts"] is None
    assert first.json()["summary"]["templateName"] == "Synthetic"  # everything that reads no sheet is there meanwhile
    assert started.wait(10)
    progress = client.get("/api/runs/index", params={"dir": run}).json()["preparing"]
    assert progress["total"] > 0 and progress["done"] > 0
    page = client.get("/api/runs/sheets", params={"dir": run})
    # Never a success status while nothing was done (review 4, F1): 409 with its own code and the progress.
    assert page.status_code == 409 and page.json()["code"] == "list_preparing" and page.json()["preparing"]["done"] > 0
    # The screen is left: the build stops and no index is left that could read as complete.
    client.post("/api/runs/index/cancel", json={"dir": run}, headers=ORIGIN)
    release.set()
    indexes = _find_indexes(client)
    for _ in range(100):
        if indexes.progress(Path(run)) is None:
            break
        time.sleep(0.05)
    root = ri.index_root()
    assert not list(root.glob("*.sqlite")) and not list(root.glob("*.building"))
    monkeypatch.setattr(ri, "build", real)
    assert _ready(client, run)["statusCounts"] is not None  # asked again: built again, whole


def test_a_damaged_index_is_built_again_and_a_full_disk_keeps_it_in_memory(client, tmp_path, monkeypatch):
    out = make_record(tmp_path, 80, 33, "part")
    run = _open(client, out)
    _ready(client, run)
    indexes = _find_indexes(client)
    files = list(ri.index_root().glob("*.sqlite"))
    assert len(files) == 1 and str(out.name) not in files[0].name and "out" not in files[0].name
    indexes.drop(Path(run))  # closes it
    files[0].parent.mkdir(exist_ok=True)
    files[0].write_bytes(b"not a database at all" * 100)
    assert _ready(client, run)["statusCounts"] == status_stats(runstore.load_run(out)[1])["statusCounts"]
    # A disk that cannot hold the index: the list is kept in memory, said once, and not tried again and again.
    indexes.drop(Path(run))
    blocked = tmp_path / "blocked"
    blocked.write_text("a file where the index folder would be", encoding="utf-8")
    monkeypatch.setattr(indexes, "_root", blocked / "results-index")
    summary = _ready(client, run)
    assert summary["indexNote"] and "kept in memory" in summary["indexNote"]
    assert summary["statusCounts"] == status_stats(runstore.load_run(out)[1])["statusCounts"]
    builds = []
    real = ri.build
    monkeypatch.setattr(ri, "build", lambda *a, **k: builds.append(1) or real(*a, **k))
    for _ in range(3):
        client.get("/api/runs/summary", params={"dir": run})
    assert not builds


def test_a_forgotten_batch_loses_its_index(client, tmp_path):
    out = make_record(tmp_path, 40, 34, "none")
    run = _open(client, out)
    _ready(client, run)
    assert list(ri.index_root().glob("*.sqlite"))
    client.post("/api/runs/forget", json={"dir": run}, headers=ORIGIN)
    assert not list(ri.index_root().glob("*.sqlite"))


def test_a_writer_that_dies_mid_update_leaves_the_index_as_it_was(tmp_path):
    out = make_record(tmp_path, 60, 35, "part")
    target = tmp_path / "index.sqlite"
    ri.build(out, target)
    before = ri.Index(out, ri.connect(target))
    stats = before.stats()
    before.conn.close()
    # A process that began an update and died: its transaction is never committed.
    dying = sqlite3.connect(str(target), isolation_level=None)
    dying.execute("BEGIN IMMEDIATE")
    dying.execute("UPDATE sheets SET status='ok'")
    dying.execute("DELETE FROM issues")
    dying.close()  # no COMMIT: as when the process is killed
    index = ri.Index(out, ri.connect(target))
    assert index.check() == "current" and index.stats() == stats


def test_several_writers_at_once_leave_the_index_equal_to_the_record(client, tmp_path):
    out = make_record(tmp_path, 200, 36, "part")
    run = _open(client, out)
    _ready(client, run)
    errors = []

    def edits(start):
        try:
            for i in range(start, 200, 4):
                answer = client.post("/api/runs/sheet/edit", json={"dir": run, "i": i, "values": {"Q1": "D"}}, headers=ORIGIN)
                assert answer.status_code == 200, answer.text
        except Exception as exc:  # pragma: no cover
            errors.append(exc)

    threads = [threading.Thread(target=edits, args=(start,)) for start in range(3)]
    for thread in threads:
        thread.start()
    # Meanwhile another tab's bulk action and a foreign write of edits.json (another PC) through the old path.
    client.post("/api/runs/sheets/bulk", json={"dir": run, "action": "verify", "items": list(range(3, 200, 4))}, headers=ORIGIN)
    runstore.save_edit(out, "scans/S0001.jpg", values={"Q2": "B"})
    for thread in threads:
        thread.join()
    assert not errors
    summary = _ready(client, run)
    _old, sheets = runstore.load_run(out)
    assert {key: summary[key] for key in ("statusCounts", "issueCounts", "reviewedCount")} == status_stats(sheets)
    page = client.get("/api/runs/sheets", params={"dir": run, "limit": 2000}).json()
    assert page["sheets"] == [ri.sheet_public(sheet) for sheet in sheets]
