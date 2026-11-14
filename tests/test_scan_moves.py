"""Moving a processed batch's scans to Processed_files / Error_files (SilverZone, ADR-057): the plan, the move, the
folders cut whole, the resolver, and every fault a move can meet. The invariant checked after each test: every file
is in exactly one place, with the bytes it had, and nothing was overwritten."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pytest

from src.generic import scan_moves, sheet_files
from src.generic.scan_moves import ERRORS, PROCESSED, Mover, read_state, request_move, retry
from src.generic.sheet_files import MARKER, REGISTRY, Locations, moves_folder, scan_fingerprint


# ------------------------------------------------------------------------------------------------ building a batch


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def picture(seed: int, size: int = 3000) -> bytes:
    rng = random.Random(seed)
    return b"\xff\xd8" + bytes(rng.getrandbits(8) for _ in range(size)) + b"\xff\xd9"


class Batch:
    """A scans folder and the record of a run that read it (``.crator/run.json`` and ``sheets.jsonl``)."""

    def __init__(self, base: Path, sheets: Dict[str, str], others: Optional[Dict[str, bytes]] = None,
                 scans_name: str = "Scans", seed: int = 0) -> None:
        self.base = base.resolve()
        self.scans = self.base / scans_name
        self.output = self.base / "Output" / "Batches" / "E2"
        self.rows: List[dict] = []
        self.data: Dict[str, bytes] = {}
        for number, (rel, status) in enumerate(sorted(sheets.items())):
            content = picture(seed * 10007 + number)
            path = self.scans / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            self.data[rel] = content
            self.rows.append({
                "i": number, "file": path.name, "rel": rel, "path": str(path), "folder": path.parent.name,
                "sha256": sha(content), "scan": scan_fingerprint(path), "status": status,
                "issues": [{"col": "", "code": "no_markers", "msg": "x"}] if status == "error" else [], "values": {},
            })
        for rel, content in (others or {}).items():
            path = self.scans / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        self.created = datetime.now(timezone.utc).isoformat()
        self.started = time.time()
        record = self.output / ".crator"
        record.mkdir(parents=True, exist_ok=True)
        (record / "run.json").write_text(json.dumps({"created": self.created, "inputDir": str(self.scans), "counts": {"total": len(self.rows)}}), encoding="utf-8")
        with (record / "sheets.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for row in self.rows:
                handle.write(json.dumps(row) + "\n")

    def request(self, processed: Optional[str] = None, errors: Optional[str] = None, started: Optional[float] = None) -> dict:
        return request_move(self.output, self.scans, processed, errors, self.created, started if started is not None else self.started)

    def move(self, **options) -> dict:
        options.setdefault("retry_waits", (0.0,))
        options.setdefault("sleep", lambda seconds: False)
        return Mover(self.output, **options).run()

    def where(self, row: dict) -> Path:
        return Locations(self.output).path(row)


def contents(*folders: Path) -> Counter:
    """Every file's bytes under these folders (CRATOR's own marker and record files left out)."""
    found: Counter = Counter()
    seen = set()
    for folder in folders:
        if not folder.exists():
            continue
        for current, directories, names in os.walk(folder):
            directories[:] = [name for name in directories if not name.startswith(".crator")]
            for name in names:
                path = os.path.normcase(os.path.join(current, name))
                if name in (MARKER, REGISTRY) or path in seen:
                    continue
                seen.add(path)
                found[sha(Path(current, name).read_bytes())] += 1
    return found


def check_one_place(batch: Batch) -> None:
    """Each sheet is in exactly one of its old and new places, and the resolver finds it with the read bytes."""
    where = Locations(batch.output)
    for row in batch.rows:
        target = where.moved_to(row)
        found = [path for path in (Path(row["path"]), target) if path is not None and path.exists()]
        if target is not None and Path(row["path"]).exists() and target.exists():
            assert sha(Path(row["path"]).read_bytes()) != row["sha256"], f"{row['rel']} is in two places"
        assert found, f"{row['rel']} is nowhere"
        current = where.path(row)
        assert current.is_file()
        assert sha(current.read_bytes()) == row["sha256"], f"{row['rel']}: the resolver finds other bytes"


def read_plan(batch: Batch):
    """The move's plan (header, lines), or None before it was written."""
    path = moves_folder(batch.output) / "plan.jsonl"
    if not path.is_file():
        return None
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return lines[0], lines[1:]


def no_leftovers(*folders: Path) -> None:
    for folder in folders:
        if folder.exists():
            assert not list(folder.rglob(f"*{scan_moves.TEMP_SUFFIX}")), "a temporary copy was left behind"


# ------------------------------------------------------------------------------------------------ the skip rule


def test_moved_scans_folders_are_left_out_of_a_listing(tmp_path):
    assert sheet_files.skip_dir("Processed_files", tmp_path / "Processed_files")
    assert sheet_files.skip_dir("error_FILES", tmp_path / "error_FILES")
    chosen = tmp_path / "Done"
    chosen.mkdir()
    assert not sheet_files.skip_dir("Done", chosen)
    scan_moves.mark_folder(chosen, PROCESSED)
    assert sheet_files.skip_dir("Done", chosen)
    assert sheet_files.crator_folder_of(tmp_path / "Processed_files" / "EBDL002") is not None
    assert sheet_files.crator_folder_of(chosen / "EBDL002") == chosen
    assert sheet_files.crator_folder_of(tmp_path / "Scans") is None


def test_the_predicate_for_a_listing_of_paths(tmp_path):
    """The form WP-A's one discovery takes: skip_dir(path) -> bool, with the run's chosen places."""
    chosen = tmp_path / "Scans" / "Done"
    skip = sheet_files.skip_rule([chosen, None])
    assert skip(tmp_path / "Scans" / "Processed_files") and skip(str(tmp_path / "Scans" / "EBDL002" / "error_files"))
    assert skip(chosen) and skip(str(chosen) + os.sep)
    assert not skip(tmp_path / "Scans" / "EBDL002")
    marked = tmp_path / "Scans" / "Elsewhere"
    scan_moves.mark_folder(marked, PROCESSED)
    assert skip(marked)


def test_the_reader_skips_them_at_any_depth(tmp_path):
    """Through the seam every listing of a scans folder takes (``run_hooks.skip_dir_for``, ADR-056)."""
    from src.generic.bundles import plan_batch_quick
    from src.generic.run_hooks import skip_dir_for
    from src.generic.runner import discover_sheets

    scans = tmp_path / "Scans"
    for rel in ("EBDL002/a.jpg", "EBDL002/Processed_files/EBDL002/b.jpg", "Processed_files/EBDL002/c.jpg",
                "Error_files/EBDL004/d.jpg", "EBDL004/e.jpg", "Done/EBDL004/f.jpg"):
        (scans / rel).parent.mkdir(parents=True, exist_ok=True)
        (scans / rel).write_bytes(b"x")
    scan_moves.mark_folder(scans / "Done", PROCESSED)
    found = sorted(path.relative_to(scans).as_posix() for path in discover_sheets(scans, skip_dir=skip_dir_for(scans)))
    assert found == ["EBDL002/a.jpg", "EBDL004/e.jpg"]
    plan = plan_batch_quick(scans, skip_dir_for(scans))
    assert plan.name == "E2_E4" and plan.problem is None
    # Chosen as the scans folder itself, Processed_files is read.
    inside = scans / "Processed_files"
    assert [path.name for path in discover_sheets(inside, skip_dir=skip_dir_for(inside))] == ["c.jpg"]
    # A caller that names no rule gets the seam's (the demo ticket's count in the reader and in the handwriting reader,
    # the agent's count, plan_batch without its sheets): they count what the run reads.
    from src.generic.bundles import plan_batch

    assert sorted(path.relative_to(scans).as_posix() for path in discover_sheets(scans)) == found
    full = plan_batch(scans)
    assert full.name == "E2_E4" and full.sheets == 2


@pytest.mark.skipif(os.name != "nt", reason="a junction is a Windows folder link")
def test_the_rule_answers_the_same_for_every_spelling_of_the_scans_folder(tmp_path, monkeypatch):
    """The run lists the scans folder resolved; the JPG walk, the plan and Test samples as the screen gave it (here a
    junction, and the real folder in upper case). The rule answers the same for each, with the folders resolved once
    when it is built and never per folder."""
    import _winapi

    from src.generic.run_hooks import skip_dir_for
    from src.generic.sheet_list import list_sheets

    real = tmp_path / "Real" / "Scans"
    for rel in ("EBDL002/a.jpg", "EBDL002/Processed_files/EBDL002/b.jpg", "Error_files/EBDL004/d.jpg", "EBDL004/e.jpg",
                "Done/EBDL004/f.jpg", "Chosen/EBDL004/g.jpg"):
        (real / rel).parent.mkdir(parents=True, exist_ok=True)
        (real / rel).write_bytes(b"x")
    scan_moves.mark_folder(real / "Done", PROCESSED)
    via = tmp_path / "Via"
    _winapi.CreateJunction(str(real), str(via))
    upper = Path(str(real).upper())
    spellings = (real, via, upper)
    for given in spellings:
        found = sorted(path.relative_to(given).as_posix().casefold() for path in list_sheets(given, skip_dir=skip_dir_for(given)))
        assert found == ["chosen/ebdl004/g.jpg", "ebdl002/a.jpg", "ebdl004/e.jpg"], given
    # A chosen place given one way, the scans folder listed another (each listing builds its rule for the folder as it
    # lists it): the place is left out all the same.
    calls = []
    resolve = os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda path, *a, **k: calls.append(path) or resolve(path, *a, **k))
    for root in spellings:
        for place in (real / "Chosen", via / "Chosen", Path(str(real / "Chosen").upper())):
            skip = sheet_files.skip_rule([place], root=root)
            built = len(calls)
            assert skip(root / "Chosen") and skip(Path(str(root / "Chosen").upper())), (root, place)
            assert not skip(root / "EBDL004") and not skip(root / "EBDL002")
            found = sorted(path.relative_to(root).as_posix().casefold() for path in list_sheets(root, skip_dir=skip))
            assert found == ["ebdl002/a.jpg", "ebdl004/e.jpg"], (root, place)
            assert len(calls) == built  # resolved when built, never per folder


@pytest.mark.skipif(os.name != "nt", reason="a junction is a Windows folder link")
def test_the_chosen_folders_and_a_move_in_progress_are_checked_on_the_resolved_scans_folder(tmp_path):
    """The check before the run (the scans folder as the screen gave it) and the move (as the run resolved it) agree;
    a move out of the folder holds back a run on it however the folder is spelled."""
    import _winapi

    from agent.file_moves import FileMoves
    from agent.jobs import JobManager

    real = tmp_path / "Real" / "Scans"
    (real / "EBDL002").mkdir(parents=True)
    via = tmp_path / "Via"
    _winapi.CreateJunction(str(real), str(via))
    deep = str(real / "EBDL002" / "Done")
    for given in (real, via, Path(str(real).upper())):
        assert "directly in" in scan_moves.location_problem(given, deep, None)
        assert "itself" in scan_moves.location_problem(given, str(via), None)
        assert scan_moves.location_problem(given, str(via / "Done"), None) is None
    batch = tmp_path / "Output" / "Batches" / "E2"
    (batch / ".crator" / "moves").mkdir(parents=True)
    scan_moves.write_json(batch / ".crator" / "moves" / "state.json", {"state": "moving", "scans": str(real), "total": 4, "moved": {"processed": 1, "errors": 0}})
    moves = FileMoves(jobs=JobManager(), index_path=tmp_path / "moves.json")
    moves._add(batch)
    lock = scan_moves.MoveLock(batch / ".crator" / "moves")  # someone at that move (another process)
    assert lock.acquire()
    try:
        for given in (real, via, Path(str(real).upper())):
            assert "still moving the scans of batch E2" in moves.busy_scans(given), given
    finally:
        lock.release()


def test_a_files_lock_met_in_a_scans_folder_is_left_alone(tmp_path):
    """The lock one writer of a batch's result files holds (finish.LOCK_FILE) lies in a batch folder, never in a scans
    folder; met there all the same, it is not a scan, not moved, and no reason to keep the folder's other files."""
    from src.generic.finish import LOCK_FILE

    assert scan_moves.FILES_LOCK == LOCK_FILE
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    folder = batch.scans / "EBDL002"
    (folder / "notes.txt").write_text("the scanner's notes", encoding="utf-8")
    (folder / LOCK_FILE).write_bytes(b"")
    old = time.time() - 3600
    for name in ("notes.txt", LOCK_FILE):
        os.utime(folder / name, (old, old))
    batch.request()
    state = batch.move()
    assert state["state"] == "done" and state["left"] == 0 and state["otherFiles"]["moved"] == 1, state
    assert (batch.scans / "Processed_files" / "EBDL002" / "notes.txt").is_file()  # cut whole all the same
    assert (folder / LOCK_FILE).is_file() and not (batch.scans / "Processed_files" / "EBDL002" / LOCK_FILE).exists()


def test_the_jpg_copies_skip_them_too(tmp_path):
    from src.tools.jpg_compressor import get_compression_tasks

    scans = tmp_path / "Scans"
    for rel in ("EBDL002/a.jpg", "Processed_files/EBDL002/c.jpg", "Error_files/EBDL002/d.jpg"):
        (scans / rel).parent.mkdir(parents=True, exist_ok=True)
        (scans / rel).write_bytes(b"x")
    from src.generic.run_hooks import skip_dir_for

    tasks = get_compression_tasks(scans, tmp_path / "Out" / "Compressed Files", skip_dir=skip_dir_for(scans))
    assert [Path(source).name for source, _ in tasks] == ["a.jpg"]


# ------------------------------------------------------------------------------------------------ where things go


def test_read_sheets_go_to_processed_files_and_errors_to_error_files(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "review", "EBDL002/A3.jpg": "error",
                             "EBDL004/B1.jpg": "ok"})
    before = contents(batch.scans)
    batch.request()
    state = batch.move()
    assert state["state"] == "done", state
    assert state["moved"] == {"processed": 3, "errors": 1}
    assert (batch.scans / "Processed_files" / "EBDL002" / "A1.jpg").is_file()
    assert (batch.scans / "Processed_files" / "EBDL002" / "A2.jpg").is_file()
    assert (batch.scans / "Error_files" / "EBDL002" / "A3.jpg").is_file()
    assert (batch.scans / "Processed_files" / "EBDL004" / "B1.jpg").is_file()
    assert not (batch.scans / "EBDL002").exists() and not (batch.scans / "EBDL004").exists()
    assert batch.scans.is_dir()  # never removed
    assert (batch.scans / "Processed_files" / MARKER).is_file() and (batch.scans / "Error_files" / MARKER).is_file()
    assert contents(batch.scans) == before
    check_one_place(batch)
    # The record is never rewritten.
    assert [json.loads(line) for line in (batch.output / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()] == batch.rows


def test_error_files_is_made_only_when_a_sheet_goes_there(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request()
    assert batch.move()["state"] == "done"
    assert not (batch.scans / "Error_files").exists()


def test_a_scans_folder_that_is_a_bundle_keeps_its_name_below(tmp_path):
    batch = Batch(tmp_path, {"A1.jpg": "ok", "Part 1/A2.jpg": "error"}, scans_name="EBDL002")
    outside = tmp_path / "Done"
    batch.request(processed=str(outside), errors=str(tmp_path / "Errors"))
    assert batch.move()["state"] == "done"
    assert (outside / "EBDL002" / "A1.jpg").is_file()
    assert (tmp_path / "Errors" / "EBDL002" / "Part 1" / "A2.jpg").is_file()
    check_one_place(batch)


def test_a_name_already_taken_gets_a_number_and_nothing_is_overwritten(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    earlier = batch.scans / "Processed_files" / "EBDL002"
    earlier.mkdir(parents=True)
    (earlier / "A1.jpg").write_bytes(b"an earlier run's scan")
    (earlier / "a2.JPG").write_bytes(b"another earlier scan")  # Windows names ignore case
    batch.request()
    state = batch.move()
    assert state["state"] == "done"
    assert (earlier / "A1.jpg").read_bytes() == b"an earlier run's scan"
    assert (earlier / "a2.JPG").read_bytes() == b"another earlier scan"
    assert (earlier / "A1 (2).jpg").read_bytes() == batch.data["EBDL002/A1.jpg"]
    assert (earlier / "A2 (2).jpg").read_bytes() == batch.data["EBDL002/A2.jpg"]
    check_one_place(batch)


def test_a_name_taken_after_the_plan_gets_a_number_too(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request()

    def intruder(point, path):
        if point == "rename" and not (batch.scans / "Processed_files" / "EBDL002" / "A1.jpg").exists():
            (batch.scans / "Processed_files" / "EBDL002").mkdir(parents=True, exist_ok=True)
            (batch.scans / "Processed_files" / "EBDL002" / "A1.jpg").write_bytes(b"someone else's")

    assert batch.move(fault=intruder)["state"] == "done"
    assert (batch.scans / "Processed_files" / "EBDL002" / "A1.jpg").read_bytes() == b"someone else's"
    assert (batch.scans / "Processed_files" / "EBDL002" / "A1 (2).jpg").read_bytes() == batch.data["EBDL002/A1.jpg"]
    assert batch.where(batch.rows[0]).name == "A1 (2).jpg"
    check_one_place(batch)


def _crash_after_the_plan(batch: Batch) -> None:
    """A move that planned and died before the first file moved."""
    def die(point, path):
        if point == "rename":
            raise Crash()

    with pytest.raises(Crash):
        batch.move(fault=die)


def _foreign_twin(row: dict, target: Path, content: bytes) -> None:
    """Another file at a scan's planned place: the same name, size and modification time, other bytes."""
    source = Path(row["path"])
    assert len(content) == source.stat().st_size
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    stat = source.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert scan_fingerprint(target) == row["scan"]


@pytest.mark.parametrize("claimed", [False, True])
def test_a_file_of_the_same_name_size_and_time_at_the_target_is_never_taken_for_the_scan(tmp_path, claimed):
    """Size and time are not identity (a bundle restored from a backup, Explorer's copies keep the time, a drive with
    2-second times): the scan is removed only when the bytes at its place are its own, compared in this pass. Also when
    the progress file says it was copied (``claimed``)."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    _crash_after_the_plan(batch)
    row = batch.rows[0]
    target = batch.scans / "Processed_files" / "EBDL002" / "A1.jpg"
    foreign = bytes(reversed(batch.data["EBDL002/A1.jpg"]))
    _foreign_twin(row, target, foreign)
    if claimed:
        with (moves_folder(batch.output) / "progress.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"i": row["i"], "s": "copied", "f": row["scan"]}) + "\n")
    before = contents(batch.scans)
    state = batch.move()
    assert state["state"] == "done" and state["left"] == 0, state
    assert target.read_bytes() == foreign  # somebody else's file: untouched
    assert (target.parent / "A1 (2).jpg").read_bytes() == batch.data["EBDL002/A1.jpg"]  # the scan, under a number
    assert contents(batch.scans) == before  # no file's bytes lost
    check_one_place(batch)


@pytest.mark.parametrize("claimed", [False, True])
def test_an_identical_file_at_the_target_lets_the_scan_go_only_after_the_bytes_are_compared(tmp_path, monkeypatch, claimed):
    """A copy whose progress line was lost (a crash between its rename and the line), or a true duplicate: the scan is
    removed once the target's bytes were read and found to be the run's; one file with the run's bytes is left."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request()
    _crash_after_the_plan(batch)
    row = batch.rows[0]
    target = batch.scans / "Processed_files" / "EBDL002" / "A1.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(row["path"], target)
    if claimed:
        with (moves_folder(batch.output) / "progress.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"i": row["i"], "s": "copied", "f": scan_fingerprint(target)}) + "\n")
    hashed, removed = [], []
    real_hash, real_unlink = scan_moves.sha256_file, os.unlink
    monkeypatch.setattr(scan_moves, "sha256_file", lambda path: hashed.append(Path(path)) or real_hash(path))

    def unlink(path, *args, **kwargs):
        removed.append((Path(path), list(hashed)))
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(scan_moves.os, "unlink", unlink)
    state = batch.move()
    assert state["state"] == "done" and state["left"] == 0
    assert not Path(row["path"]).exists() and target.read_bytes() == batch.data["EBDL002/A1.jpg"]
    assert not list(target.parent.glob("A1 (*"))
    gone = [seen for path, seen in removed if path == Path(row["path"])]
    assert gone and target in gone[0]  # the target's bytes were read before the scan was removed


def test_both_there_and_the_scan_no_longer_holds_the_bytes_read_it_stays(tmp_path, monkeypatch):
    """The new place holds the run's bytes (a copy whose scan was not removed yet) and the old place a file rescanned
    since, with the same name, size and time: the old file's bytes are compared too. It is not the scan that was read,
    so it stays where it is, as a changed scan stays ("changed since it was read"); the file at the new place is left
    as it is, and nothing is removed."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    _crash_after_the_plan(batch)
    row = batch.rows[0]
    source = Path(row["path"])
    target = batch.scans / "Processed_files" / "EBDL002" / "A1.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)  # the run's bytes at the new place
    rescanned = bytes(reversed(batch.data["EBDL002/A1.jpg"]))
    stat = source.stat()
    source.write_bytes(rescanned)
    os.utime(source, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert scan_fingerprint(source) == row["scan"]  # size and time say "the same file"; the bytes do not
    removed = []
    real_unlink = os.unlink
    monkeypatch.setattr(scan_moves.os, "unlink", lambda path, *a, **k: removed.append(Path(path)) or real_unlink(path, *a, **k))
    state = batch.move()
    assert state["state"] == "done" and state["keptReasons"] == {scan_moves.CHANGED: 1}, state
    assert source.read_bytes() == rescanned and target.read_bytes() == batch.data["EBDL002/A1.jpg"]
    assert source not in removed and target not in removed
    assert not list(target.parent.glob("A1 (*"))
    assert (batch.scans / "EBDL002").is_dir()  # it still holds a scan: not cut


def test_both_there_with_the_bytes_read_but_a_new_time_the_scan_goes(tmp_path):
    """The old file was touched (a new modification time) but still holds the bytes that were read, and the new place
    holds them too: the bytes decide, the old file goes and one file with the run's bytes is left."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request()
    _crash_after_the_plan(batch)
    row = batch.rows[0]
    source = Path(row["path"])
    target = batch.scans / "Processed_files" / "EBDL002" / "A1.jpg"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    later = time.time() + 120
    os.utime(source, (later, later))
    assert scan_fingerprint(source) != row["scan"]
    state = batch.move()
    assert state["state"] == "done" and state["left"] == 0, state
    assert not source.exists() and target.read_bytes() == batch.data["EBDL002/A1.jpg"]
    check_one_place(batch)


def test_a_scan_changed_after_its_copy_was_made_stays_and_the_copy_goes(tmp_path):
    """Another drive: the scan is rescanned between its checked copy and its removal. It stays, as a changed scan
    stays; the copy made in that call goes, as if nothing was moved."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))
    source = Path(batch.rows[0]["path"])

    def other_drive(source_path, target):
        raise OSError(errno.EXDEV, "different drive")

    def rescan(point, path):
        if point == "copied" and Path(path).name == "A1.jpg":
            source.write_bytes(b"rescanned while it was copied")

    state = batch.move(rename=other_drive, fault=rescan)
    assert state["state"] == "done" and state["keptReasons"] == {scan_moves.CHANGED: 1}, state
    assert source.read_bytes() == b"rescanned while it was copied"
    assert not (tmp_path / "Other" / "EBDL002" / "A1.jpg").exists()
    assert (tmp_path / "Other" / "EBDL002" / "A2.jpg").read_bytes() == batch.data["EBDL002/A2.jpg"]
    assert not list((tmp_path / "Other").rglob("*" + scan_moves.TEMP_SUFFIX))


def test_a_copy_that_cannot_remove_its_scan_removes_only_the_copy_it_made(tmp_path):
    """The other drive: the scan cannot be removed (read-only), so the copy made and checked in this very pass goes; a
    file that was already at the target (the scan's twin) is never removed for that reason."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))
    _crash_after_the_plan(batch)
    twin = tmp_path / "Other" / "EBDL002" / "A2.jpg"
    twin.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(batch.rows[1]["path"], twin)

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    def refuse(point, path):
        if point == "unlink":
            raise PermissionError(errno.EACCES, "read-only")

    state = batch.move(rename=other_drive, fault=refuse)
    assert state["keptReasons"] == {scan_moves.NOT_REMOVED: 2}
    assert Path(batch.rows[0]["path"]).is_file() and not (tmp_path / "Other" / "EBDL002" / "A1.jpg").exists()
    assert Path(batch.rows[1]["path"]).is_file() and twin.read_bytes() == batch.data["EBDL002/A2.jpg"]  # not ours: kept


def test_a_checked_copy_that_never_gets_a_name_never_lets_its_scan_go(tmp_path, monkeypatch):
    """Every free name taken at once (only a race could do it): the copy is removed, the scan stays where it is."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    def always_taken(source, target):
        raise FileExistsError(target)

    monkeypatch.setattr(scan_moves, "rename_no_overwrite", always_taken)
    state = batch.move(rename=other_drive)
    assert state["keptReasons"] == {scan_moves.NOT_REMOVED: 1}
    assert Path(batch.rows[0]["path"]).read_bytes() == batch.data["EBDL002/A1.jpg"]
    assert not [path for path in (tmp_path / "Other").rglob("*") if path.is_file() and path.name != MARKER]


def test_a_leftover_temporary_copy_is_removed_only_when_this_move_made_it(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))
    _crash_after_the_plan(batch)
    stranger = tmp_path / "Other" / "EBDL002" / ("A1.jpg" + scan_moves.TEMP_SUFFIX)
    stranger.parent.mkdir(parents=True, exist_ok=True)
    stranger.write_bytes(b"not made by this move")

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    state = batch.move(rename=other_drive)
    assert state["state"] == "done" and state["left"] == 0
    assert stranger.read_bytes() == b"not made by this move"
    assert (tmp_path / "Other" / "EBDL002" / "A1.jpg").read_bytes() == batch.data["EBDL002/A1.jpg"]


def test_a_destination_folder_removed_while_moving_is_made_again(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    removed = []

    def remove(point, path):
        target = batch.scans / "Processed_files" / "EBDL002"
        if point == "rename" and not removed and target.is_dir() and not any(target.iterdir()):
            target.rmdir()  # someone tidies the new folder just then
            removed.append(True)

    state = batch.move(fault=remove)
    assert removed and state["state"] == "done" and state["left"] == 0
    check_one_place(batch)


def test_a_scan_changed_since_it_was_read_stays(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    path = batch.scans / "EBDL002" / "A2.jpg"
    path.write_bytes(b"rescanned later")
    batch.request()
    state = batch.move()
    assert state["state"] == "done"
    assert path.read_bytes() == b"rescanned later"
    assert state["keptReasons"] == {scan_moves.CHANGED: 1}
    assert (batch.scans / "EBDL002").is_dir()  # it still holds a scan: not cut


def test_a_missing_scan_is_reported(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    (batch.scans / "EBDL002" / "A2.jpg").unlink()
    batch.request()
    state = batch.move()
    assert state["state"] == "done" and state["keptReasons"] == {scan_moves.NOT_FOUND: 1}


@pytest.mark.skipif(os.name != "nt", reason="Windows junction")
def test_a_sheet_reached_through_a_link_stays(tmp_path):
    import _winapi

    elsewhere = tmp_path / "Elsewhere"
    elsewhere.mkdir()
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    (elsewhere / "B1.jpg").write_bytes(b"not in the scans folder")
    _winapi.CreateJunction(str(elsewhere), str(batch.scans / "EBDL004"))
    rows = batch.rows + [{"i": 1, "rel": "EBDL004/B1.jpg", "path": str(batch.scans / "EBDL004" / "B1.jpg"), "status": "ok",
                          "scan": scan_fingerprint(elsewhere / "B1.jpg"), "sha256": sha(b"not in the scans folder")}]
    (batch.output / ".crator" / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    batch.request()
    state = batch.move()
    assert (elsewhere / "B1.jpg").is_file()
    assert state["keptReasons"] == {scan_moves.OUTSIDE: 1}
    assert (batch.scans / "EBDL004").exists()


@pytest.mark.skipif(os.name != "nt", reason="Windows path length")
def test_a_new_path_too_long_for_windows_stays(tmp_path):
    deep = "D" * 60
    batch = Batch(tmp_path, {f"EBDL002/{deep}/{deep}/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    far = tmp_path / ("F" * 60)
    assert len(str(far / "EBDL002" / deep / deep / "A1.jpg")) > 259 > len(str(far / "EBDL002" / "A2.jpg"))
    batch.request(processed=str(far))
    state = batch.move()
    assert state["keptReasons"] == {scan_moves.TOO_LONG: 1}
    check_one_place(batch)


# ------------------------------------------------------------------------------------------------ folders cut whole


def test_a_folder_whose_sheets_all_moved_is_cut_whole(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "error", "EBDL004/B1.jpg": "ok"},
                  others={"EBDL002/notes.txt": b"notes", "EBDL002/sub/log.txt": b"log", "EBDL004/readme.txt": b"r"})
    (batch.scans / "EBDL002" / "empty").mkdir()
    old = time.time() - 3600
    for rel in ("EBDL002/notes.txt", "EBDL002/sub/log.txt", "EBDL004/readme.txt"):
        os.utime(batch.scans / rel, (old, old))
    before = contents(batch.scans)
    batch.request()
    state = batch.move()
    assert state["state"] == "done", state
    processed = batch.scans / "Processed_files"
    assert (processed / "EBDL002" / "notes.txt").read_bytes() == b"notes"
    assert (processed / "EBDL002" / "sub" / "log.txt").read_bytes() == b"log"
    assert (processed / "EBDL002" / "empty").is_dir()
    assert (processed / "EBDL004" / "readme.txt").read_bytes() == b"r"
    assert sorted(path.name for path in batch.scans.iterdir()) == ["Error_files", "Processed_files"]
    assert state["otherFiles"] == {"moved": 3, "kept": 0}
    assert contents(batch.scans) == before


def test_a_folder_holding_a_sheet_that_did_not_move_keeps_its_files(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL004/B1.jpg": "ok"},
                  others={"EBDL002/notes.txt": b"n", "EBDL002/unread.jpg": b"arrived during the run", "EBDL004/r.txt": b"r"})
    old = time.time() - 3600
    for rel in ("EBDL002/notes.txt", "EBDL004/r.txt"):
        os.utime(batch.scans / rel, (old, old))
    batch.request()
    assert batch.move()["state"] == "done"
    assert (batch.scans / "EBDL002" / "notes.txt").is_file() and (batch.scans / "EBDL002" / "unread.jpg").is_file()
    assert not (batch.scans / "EBDL004").exists()
    assert (batch.scans / "Processed_files" / "EBDL004" / "r.txt").is_file()
    # The scans folder still holds an unread scan: its own files would stay too.


@pytest.mark.parametrize("name", ["rescans.pdf", "photo.heic", "batch.zip"])
def test_a_scan_crator_does_not_read_keeps_its_folder(tmp_path, name):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={f"EBDL002/{name}": b"x"})
    old = time.time() - 3600
    os.utime(batch.scans / "EBDL002" / name, (old, old))
    batch.request()
    assert batch.move()["state"] == "done"
    assert (batch.scans / "EBDL002" / name).is_file()


def test_a_file_new_since_the_run_started_keeps_its_folder(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={"EBDL002/new.txt": b"x", "EBDL002/Thumbs.db": b"t"})
    batch.request(started=time.time() - 60)
    assert batch.move()["state"] == "done"
    assert (batch.scans / "EBDL002" / "new.txt").is_file()


def test_windows_own_files_never_count_as_new(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={"EBDL002/Thumbs.db": b"t", "EBDL002/desktop.ini": b"d"})
    batch.request(started=time.time() - 60)
    assert batch.move()["state"] == "done"
    assert not (batch.scans / "EBDL002").exists()
    assert (batch.scans / "Processed_files" / "EBDL002" / "Thumbs.db").is_file()


def test_the_scans_folder_stays_its_files_follow_and_folders_made_for_later_stay(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={"list.txt": b"l"})
    old = time.time() - 3600
    os.utime(batch.scans / "list.txt", (old, old))
    (batch.scans / "EBDL009").mkdir()  # made for the next bundle
    batch.request()
    assert batch.move()["state"] == "done"
    assert (batch.scans / "Processed_files" / "list.txt").is_file()
    assert sorted(path.name for path in batch.scans.iterdir()) == ["EBDL009", "Processed_files"]


def test_files_of_the_scans_folder_stay_while_a_bundle_is_not_done(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={"list.txt": b"l", "EBDL004/B1.jpg": b"unread"})
    old = time.time() - 3600
    os.utime(batch.scans / "list.txt", (old, old))
    batch.request()
    assert batch.move()["state"] == "done"
    assert (batch.scans / "list.txt").is_file() and (batch.scans / "EBDL004" / "B1.jpg").is_file()
    assert not (batch.scans / "EBDL002").exists()


def test_a_folder_holding_moved_scans_of_an_earlier_run_is_not_cut(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, others={"EBDL002/Processed_files/old.jpg": b"o"})
    batch.request()
    assert batch.move()["state"] == "done"
    assert (batch.scans / "EBDL002" / "Processed_files" / "old.jpg").is_file()


# ------------------------------------------------------------------------------------------------ the resolver


def test_without_a_move_every_sheet_is_where_it_was_read(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    where = Locations(batch.output)
    assert where.path(batch.rows[0]) == Path(batch.rows[0]["path"])
    assert where.fingerprint(batch.rows[0]) == batch.rows[0]["scan"]
    assert not where.has_moves()


def test_the_resolver_follows_a_move_in_progress(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    seen = []
    reader = Locations(batch.output)

    def look(point, path):
        if point == "rename":
            for row in batch.rows:
                found = reader.path(row)
                seen.append(found.is_file() and sha(found.read_bytes()) == row["sha256"])

    batch.move(fault=look)
    assert seen and all(seen)
    assert reader.path(batch.rows[0]).parent.parent.name == "Processed_files"
    assert reader.fingerprint(batch.rows[0]) == batch.rows[0]["scan"]  # a rename keeps the time


def test_a_copy_on_another_drive_answers_the_fingerprint_it_was_read_with(tmp_path, monkeypatch):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))
    monkeypatch.setattr(scan_moves.shutil, "copystat", lambda source, target: None)  # a drive with coarser times

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    assert batch.move(rename=other_drive)["state"] == "done"
    where = Locations(batch.output)
    moved = where.path(batch.rows[0])
    assert moved.parent.parent.name == "Other"
    assert scan_fingerprint(moved) != batch.rows[0]["scan"]
    assert where.fingerprint(batch.rows[0]) == batch.rows[0]["scan"]
    assert not Path(batch.rows[0]["path"]).exists()
    check_one_place(batch)


def test_read_scan_finds_a_moved_picture(tmp_path):
    import cv2
    import numpy as np

    batch = Batch(tmp_path, {"EBDL002/A1.png": "ok"})
    path = Path(batch.rows[0]["path"])
    cv2.imwrite(str(path), np.full((20, 30), 128, dtype=np.uint8))
    batch.rows[0].update(scan=scan_fingerprint(path), sha256=sha(path.read_bytes()))
    (batch.output / ".crator" / "sheets.jsonl").write_text(json.dumps(batch.rows[0]) + "\n", encoding="utf-8")
    batch.request()
    assert batch.move()["state"] == "done"
    image = sheet_files.read_scan(batch.output, batch.rows[0], cv2.IMREAD_GRAYSCALE)
    assert image is not None and image.shape == (20, 30)


# ------------------------------------------------------------------------------------------------ faults


class Crash(BaseException):
    """The process dies here (what is only in memory is lost)."""


def test_a_crash_before_anything_moved_leaves_everything_in_place_and_resumes(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "error"})
    batch.request()

    def die(point, path):
        if point == "rename":
            raise Crash()

    with pytest.raises(Crash):
        batch.move(fault=die)
    assert (moves_folder(batch.output) / "plan.jsonl").is_file()
    assert read_state(batch.output)["state"] == "moving"
    assert all(Path(row["path"]).is_file() for row in batch.rows)
    assert batch.move()["state"] == "done"
    check_one_place(batch)


@pytest.mark.parametrize("point", ["copy", "copy_renamed", "copied", "unlink"])
def test_a_crash_in_each_step_of_a_copy_is_finished_on_resume(tmp_path, point):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok", "EBDL002/A3.jpg": "error"})
    before = contents(batch.scans)
    batch.request(processed=str(tmp_path / "Other" / "P"), errors=str(tmp_path / "Other" / "E"))

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    calls = {"n": 0}

    def die(where, path):
        if where == point:
            calls["n"] += 1
            if calls["n"] == 2:
                raise Crash()

    with pytest.raises(Crash):
        batch.move(rename=other_drive, fault=die)
    state = batch.move(rename=other_drive)
    assert state["state"] == "done", state
    assert state["moved"] == {"processed": 2, "errors": 1}
    assert contents(batch.scans, tmp_path / "Other") == before
    no_leftovers(tmp_path / "Other")
    check_one_place(batch)


def test_the_scan_stays_when_it_cannot_be_removed_and_the_copy_goes(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request(processed=str(tmp_path / "Other"))

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    def refuse(point, path):
        if point == "unlink":
            raise PermissionError(errno.EACCES, "read-only")

    state = batch.move(rename=other_drive, fault=refuse)
    assert state["keptReasons"] == {scan_moves.NOT_REMOVED: 1}
    assert Path(batch.rows[0]["path"]).is_file()
    assert not list((tmp_path / "Other").rglob("A1*.jpg"))
    check_one_place(batch)


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename an open file")
def test_a_scan_open_in_another_program_is_tried_again(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    handle = open(batch.rows[0]["path"], "rb")  # Python opens files without allowing a rename
    waits = []

    def wait(seconds):
        waits.append(seconds)
        handle.close()
        return False

    state = Mover(batch.output, retry_waits=(0.0,), sleep=wait).run()
    assert waits and state["state"] == "done" and state["left"] == 0
    check_one_place(batch)


@pytest.mark.skipif(os.name != "nt", reason="Windows refuses to rename an open file")
def test_a_scan_still_open_stays_with_its_reason_and_try_again_moves_it(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()
    with open(batch.rows[0]["path"], "rb"):
        state = batch.move()
    assert state["keptReasons"] == {scan_moves.IN_USE: 1}
    assert (batch.scans / "EBDL002").is_dir()
    retry(batch.output)
    state = batch.move()
    assert state["left"] == 0 and not (batch.scans / "EBDL002").exists()
    check_one_place(batch)


def test_a_full_disk_stops_the_move_and_nothing_is_lost(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/A{n}.jpg": "ok" for n in range(5)})
    before = contents(batch.scans)
    batch.request(processed=str(tmp_path / "Other"))
    count = {"n": 0}

    def other_drive(source, target):
        raise OSError(errno.EXDEV, "different drive")

    def full(point, path):
        if point == "copy":
            count["n"] += 1
            if count["n"] == 3:
                raise OSError(errno.ENOSPC, "disk full")

    state = batch.move(rename=other_drive, fault=full)
    assert state["state"] == "stopped" and "full" in state["message"]
    assert contents(batch.scans, tmp_path / "Other") == before
    no_leftovers(tmp_path / "Other")
    retry(batch.output)
    assert batch.move(rename=other_drive)["state"] == "done"
    check_one_place(batch)


def test_not_enough_space_is_found_before_the_first_copy(tmp_path, monkeypatch):
    batch = Batch(tmp_path, {f"EBDL002/A{n}.jpg": "ok" for n in range(3)})
    batch.request(processed=str(tmp_path / "Other"))
    monkeypatch.setattr(scan_moves, "same_drive", lambda first, second: False)
    monkeypatch.setattr(scan_moves, "free_space", lambda folder: 1000)
    state = batch.move()
    assert state["state"] == "stopped" and "Not enough space" in state["message"]
    assert all(Path(row["path"]).is_file() for row in batch.rows)


def test_a_drive_that_disappears_stops_the_move(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/A{n:02d}.jpg": "ok" for n in range(30)})
    batch.request()
    count = {"n": 0}

    def gone(source, target):
        count["n"] += 1
        if count["n"] > 3:
            raise OSError(errno.EIO, "device not ready")
        os.rename(source, target)

    state = batch.move(rename=gone)
    assert state["state"] == "stopped" and "not available" in state["message"]
    assert state["moved"]["processed"] == 3
    retry(batch.output)
    assert batch.move()["state"] == "done"
    check_one_place(batch)


def test_a_folder_that_cannot_be_changed_moves_nothing(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/A{n:02d}.jpg": "ok" for n in range(30)})
    batch.request()

    def refuse(source, target):
        raise PermissionError(errno.EACCES, "access denied")

    state = batch.move(rename=refuse)
    assert state["state"] == "stopped" and "cannot be changed" in state["message"]
    assert all(Path(row["path"]).is_file() for row in batch.rows)


def test_a_stop_between_two_files_and_a_resume(tmp_path):
    import threading

    batch = Batch(tmp_path, {f"EBDL002/A{n:02d}.jpg": "ok" for n in range(10)})
    batch.request()
    stop = threading.Event()
    count = {"n": 0}

    def halt(point, path):
        if point == "rename":
            count["n"] += 1
            if count["n"] == 4:
                stop.set()

    state = batch.move(stop=stop, fault=halt)
    assert state["state"] == "stopped"
    assert batch.move()["state"] == "done"
    check_one_place(batch)


def test_a_batch_processed_again_since_the_request_moves_nothing(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    request_move(batch.output, batch.scans, None, None, "2000-01-01T00:00:00+00:00")
    state = batch.move()
    assert state["state"] == "failed" and "processed again" in state["message"]
    assert Path(batch.rows[0]["path"]).is_file()


def test_a_scans_folder_inside_processed_files_moves_nothing(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"}, scans_name="Processed_files")
    batch.request()
    state = batch.move()
    assert state["state"] == "off" and "stay where they are" in state["message"]
    assert Path(batch.rows[0]["path"]).is_file()


def test_one_process_at_a_time(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok"})
    batch.request()
    lock = scan_moves.MoveLock(moves_folder(batch.output))
    assert lock.acquire()
    try:
        assert batch.move()["state"] == "busy"
        assert scan_moves.locked(batch.output)
    finally:
        lock.release()
    assert not scan_moves.locked(batch.output)
    assert batch.move()["state"] == "done"


# ------------------------------------------------------------------------------------------------ choices


def test_where_the_scans_may_go(tmp_path):
    scans = tmp_path / "Scans"
    (scans / "EBDL002").mkdir(parents=True)
    output = tmp_path / "Out"
    (output / "Batches").mkdir(parents=True)
    problem = scan_moves.location_problem
    assert problem(scans, None, None, output) is None
    assert problem(scans, str(tmp_path / "Done"), str(tmp_path / "Bad"), output) is None
    assert "itself" in problem(scans, str(scans), None)
    assert "directly in" in problem(scans, str(scans / "EBDL002" / "Done"), None)
    assert "hold the scanned" in problem(scans, str(tmp_path), None)
    assert "two different" in problem(scans, str(tmp_path / "X"), str(tmp_path / "X"))
    assert "one inside the other" in problem(scans, str(tmp_path / "X"), str(tmp_path / "X" / "E"))
    assert "CRATOR makes" in problem(scans, str(output / "CSV"), None)
    assert problem(scans, str(output / "Done"), None, output) is None
    assert "output folder" in problem(scans, str(output), None, output)
    (scans / "Done").mkdir()
    (scans / "Done" / "a.jpg").write_bytes(b"x")
    assert "already holds files" in problem(scans, str(scans / "Done"), None)
    assert "full path" in problem(scans, "Done", None)


# ------------------------------------------------------------------------------------------------ randomised faults


SEEDS = int(os.environ.get("CRATOR_MOVE_SEEDS", "120"))


def build_random(base: Path, rng: random.Random, seed: int) -> Batch:
    sheets = {}
    others = {}
    bundles = [f"EBDL{n:03d}" for n in rng.sample(range(1, 40), rng.randint(1, 4))]
    for bundle in bundles:
        parts = ["", "Part 1/", "Part 2/"][: rng.randint(1, 3)]
        for _ in range(rng.randint(1, 12)):
            part = rng.choice(parts)
            sheets[f"{bundle}/{part}S{rng.randint(1, 999):04d}.jpg"] = rng.choice(["ok", "ok", "review", "error"])
        if rng.random() < 0.5:
            others[f"{bundle}/notes{rng.randint(1, 3)}.txt"] = os.urandom(50)
    if rng.random() < 0.3:
        others["list.txt"] = os.urandom(20)
    batch = Batch(base, sheets, others, seed=seed)
    old = time.time() - 3600
    for rel in others:
        os.utime(batch.scans / rel, (old, old))
    # Earlier runs' scans already in the destination under the same names.
    for row in rng.sample(batch.rows, k=min(len(batch.rows), rng.randint(0, 3))):
        kind = "Error_files" if row["status"] == "error" else "Processed_files"
        target = batch.scans / kind / row["rel"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"an earlier run " + os.urandom(8))
    return batch


@pytest.mark.parametrize("seed", range(SEEDS))
def test_random_faults_never_lose_or_duplicate_a_file(tmp_path, seed):
    rng = random.Random(seed)
    batch = build_random(tmp_path, rng, seed)
    elsewhere = rng.random() < 0.4
    roots = (str(tmp_path / "Other" / "P"), str(tmp_path / "Other" / "E")) if elsewhere else (None, None)
    copies = rng.random() < 0.5
    before = contents(batch.scans)
    batch.request(*roots)
    points = ["plan", "rename", "copy", "copy_renamed", "copied", "unlink", "extra_plan", "rmdir"]

    def rename(source, target):
        if copies:
            raise OSError(errno.EXDEV, "different drive")
        scan_moves.rename_no_overwrite(source, target)

    foreign: Counter = Counter()

    def plant_foreign_files() -> None:
        """Somebody else's files appear at planned places between two passes: the same name, size and time as the
        scan, other bytes (a bundle restored from a backup, an Explorer copy). They must never be lost or taken."""
        plan = read_plan(batch)
        if not plan:
            return
        header, lines = plan
        for line in lines:
            if "r" not in line or rng.random() > 0.15:
                continue
            source = Path(line["p"])
            target = Path(header["roots"][line["k"]]) / Path(*line["r"].split("/"))
            if not source.is_file() or os.path.lexists(target) or line["k"] == ERRORS and rng.random() < 0.5:
                continue
            content = bytes(reversed(source.read_bytes()))
            if content == source.read_bytes():
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            stat = source.stat()
            os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            foreign[sha(content)] += 1

    for _attempt in range(rng.randint(1, 6)):
        if _attempt:
            plant_foreign_files()
        chance = rng.choice([0.02, 0.05, 0.2])

        def fault(point, path):
            roll = rng.random()
            if roll < chance:
                raise Crash()
            if point == "rename" and roll < chance * 2:
                raise OSError(None, "in use", None, 32) if os.name == "nt" else PermissionError(errno.EACCES, "in use")

        try:
            state = batch.move(rename=rename, fault=fault)
        except Crash:
            continue
        if state.get("state") == "done" and rng.random() < 0.5:
            retry(batch.output)
    retry(batch.output)
    state = batch.move(rename=rename)
    assert state["state"] == "done", state
    assert state["left"] == 0, state
    after = contents(batch.scans, tmp_path / "Other")
    assert after == before + foreign, "a file was lost, duplicated or changed"
    no_leftovers(batch.scans, tmp_path / "Other")
    check_one_place(batch)
    for row in batch.rows:
        assert Locations(batch.output).fingerprint(row) in (row["scan"], scan_fingerprint(Locations(batch.output).path(row)))


# ------------------------------------------------------------------------------------------------ two processes


MOVER_SCRIPT = """
import sys, time
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from src.generic import scan_moves

pause = float(sys.argv[3])

def slow(point, path):
    if point == "rename":
        time.sleep(pause)

state = scan_moves.Mover(Path(sys.argv[2]), retry_waits=(0.0,), sleep=lambda s: False, fault=slow).run()
print("STATE", state.get("state"), flush=True)
"""


def test_a_second_process_waits_while_the_first_one_still_runs_or_dies(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/A{n:03d}.jpg": "ok" for n in range(60)} | {f"EBDL004/B{n:03d}.jpg": "error" for n in range(20)})
    before = contents(batch.scans)
    batch.request()
    script = tmp_path / "mover.py"
    script.write_text(MOVER_SCRIPT, encoding="utf-8")
    root = str(Path(__file__).resolve().parents[1])
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    first = subprocess.Popen([sys.executable, str(script), root, str(batch.output), "0.05"], stdout=subprocess.PIPE, text=True, env=env)
    try:
        deadline = time.time() + 30
        while not (moves_folder(batch.output) / "progress.jsonl").exists() and time.time() < deadline:
            time.sleep(0.05)
        second = subprocess.run([sys.executable, str(script), root, str(batch.output), "0"], capture_output=True, text=True, env=env, timeout=60)
        assert "STATE busy" in second.stdout
        first.kill()  # the agent is stopped while it moves
        first.wait(timeout=30)
    finally:
        if first.poll() is None:
            first.kill()
    third = subprocess.run([sys.executable, str(script), root, str(batch.output), "0"], capture_output=True, text=True, env=env, timeout=120)
    assert "STATE done" in third.stdout, third.stdout + third.stderr
    assert contents(batch.scans) == before
    check_one_place(batch)


# ------------------------------------------------------------------------------------------------ review 1 (14 November)


def _in_use(names):
    """A rename that fails as an open file makes it fail (a sharing violation) for these file names."""

    def rename(source, target):
        if Path(source).name in names:
            error = PermissionError(errno.EACCES, "The process cannot access the file because it is being used by another process")
            error.winerror = 32
            raise error
        scan_moves.rename_no_overwrite(source, target)

    return rename


def test_f1_a_batch_never_answers_another_batchs_scan(tmp_path):
    """Two batches move to one chosen Processed folder and hold a sheet at the same place. A's sheet stays (open in
    another program); B's then goes to the place A's plan named. A's resolver answers A's own scan, at its old place;
    with that one gone, "not available", never B's."""
    chosen = tmp_path / "Done"
    a = Batch(tmp_path / "A", {"MBDL001/0001.jpg": "ok", "MBDL001/0002.jpg": "ok"}, seed=1)
    b = Batch(tmp_path / "B", {"MBDL001/0001.jpg": "ok"}, seed=2)
    a.request(str(chosen), str(tmp_path / "Unreadable"))
    state = a.move(rename=_in_use({"0001.jpg"}))
    assert state["keptReasons"] == {scan_moves.IN_USE: 1}
    b.request(str(chosen), str(tmp_path / "Unreadable"))
    assert b.move()["state"] == "done"
    target = chosen / "MBDL001" / "0001.jpg"
    assert sha(target.read_bytes()) == b.rows[0]["sha256"]  # B's sheet at the place A's plan named
    where = Locations(a.output)
    for sheet in (a.rows[0], a.rows[0]["path"]):  # a record row, or only its path
        assert where.locate(sheet) == Path(a.rows[0]["path"])
    Path(a.rows[0]["path"]).unlink()  # A's scan gone
    assert where.locate(a.rows[0]) is None and where.fingerprint(a.rows[0]) == ""
    assert not where.path(a.rows[0]).exists()
    assert sha(where.locate(a.rows[1]).read_bytes()) == a.rows[1]["sha256"]  # its other sheet moved: found


@pytest.mark.parametrize("seed", range(int(os.environ.get("CRATOR_RESOLVER_SEEDS", "25"))))
def test_f1_generated_batches_sharing_folders_each_reader_gets_its_own_bytes_or_nothing(tmp_path, seed):
    """Many batches, destination folders shared and overlapping, sheets left behind at random (open in another
    program), some batches reading the same scans, scans put back or removed afterwards: every reader of every batch
    gets the bytes its own record fingerprinted, or "not available"."""
    rng = random.Random(seed)
    roots = [tmp_path / f"Root{n}" for n in range(3)]
    batches: List[Batch] = []
    for number in range(rng.randint(3, 6)):
        names = {f"MBDL00{rng.randint(1, 2)}/{n:04d}.jpg": rng.choice(["ok", "ok", "review", "error"]) for n in rng.sample(range(1, 9), rng.randint(2, 6))}
        batches.append(Batch(tmp_path / f"B{number}", names, seed=seed * 101 + number))
    for batch in batches:
        if rng.random() < 0.3 and batch is not batches[0]:
            # A batch that read the same scans as the first one (Keep both): its own record of those files.
            other = batches[0]
            shutil.rmtree(batch.output / ".crator")
            shutil.copytree(other.output / ".crator", batch.output / ".crator")
            batch.scans, batch.rows, batch.data = other.scans, other.rows, other.data
    order = list(batches)
    rng.shuffle(order)
    for batch in order:
        processed = str(rng.choice(roots)) if rng.random() < 0.7 else None
        errors = str(rng.choice([root for root in roots if str(root) != processed])) if processed and rng.random() < 0.5 else None
        batch.request(processed, errors)
        held = {Path(row["path"]).name for row in batch.rows if rng.random() < 0.25}
        batch.move(rename=_in_use(held))
    for batch in batches:  # afterwards: a scan removed, or a new scan of that name put where a move took one away
        for row in batch.rows:
            path = Path(row["path"])
            if path.exists() and rng.random() < 0.2:
                path.unlink()
            elif not path.exists() and rng.random() < 0.3 and any(Locations(other.output).moved_away(path) for other in batches):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(picture(rng.randint(10**6, 10**7)))
    for batch in batches:
        where = Locations(batch.output)
        for row in batch.rows:
            for sheet in (row, row["path"]):
                found = where.locate(sheet)
                if found is not None:
                    assert sha(found.read_bytes()) == row["sha256"], (seed, batch.base.name, row["rel"], found)


def test_f7_an_older_batch_finds_its_scans_after_another_batch_moved_them(tmp_path):
    """E2 (the switch off, or made by 2.3.3) and E2 (2) read the same scans; E2 (2)'s move takes them. E2 finds each
    by its own fingerprint where that move put them (also renamed, in a chosen folder), its reachability says so, and
    a Move now of E2 would find nothing to move: it is told the scans went with E2 (2)."""
    from src.generic.sheet_files import batch_scans_found, moved_with

    old = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(1, 4)} | {"EBDL002/0009.jpg": "error"}, seed=11)
    new_out = old.output.parent / "E2 (2)"
    shutil.copytree(old.output / ".crator", new_out / ".crator")
    taken = tmp_path / "Chosen" / "EBDL002"
    taken.mkdir(parents=True)
    (taken / "0002.jpg").write_bytes(b"somebody else's file of that name")  # E2 (2)'s scan gets "0002 (2).jpg"
    state = request_move(new_out, old.scans, str(tmp_path / "Chosen"), None, old.created, old.started)
    assert Mover(new_out, retry_waits=(0.0,), sleep=lambda s: False).run()["state"] == "done"
    assert not any(Path(row["path"]).exists() for row in old.rows)
    where = Locations(old.output)
    for row in old.rows:
        found = where.locate(row)
        assert found is not None and sha(found.read_bytes()) == row["sha256"], row["rel"]
        assert where.locate(row["path"]) == found  # also given only the path (the record says its fingerprint)
    assert batch_scans_found(old.output) and moved_with(old.output) == "E2 (2)"
    assert state["roots"]["processed"] == str(tmp_path / "Chosen")


def test_f7_a_file_of_the_same_name_in_those_folders_is_never_taken(tmp_path):
    old = Batch(tmp_path, {"EBDL002/0001.jpg": "ok"}, seed=12)
    Path(old.rows[0]["path"]).unlink()  # gone, never moved
    elsewhere = old.scans / "Processed_files" / "EBDL002"
    elsewhere.mkdir(parents=True)
    (elsewhere / "0001.jpg").write_bytes(picture(99))  # another scan of that name (another batch's)
    assert Locations(old.output).locate(old.rows[0]) is None


def test_f3_the_plan_and_the_resolver_keep_little_in_memory(tmp_path):
    """The plan streams the record (the fields it needs from each line, one line at a time); the resolver keeps
    hashes and numbers, a few batches at most."""
    import tracemalloc

    from src.generic import sheet_files

    names = {f"MBDL{n // 500:03d}/{n:05d}.jpg": "ok" for n in range(3000)}
    batch = Batch(tmp_path, names, seed=3)
    with (batch.output / ".crator" / "sheets.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for row in batch.rows:  # the size of real lines: 3-4 KB of issues and values after the fields the plan needs
            handle.write(json.dumps(dict(row, values={f"F{n:03d}": "A" for n in range(120)}, issues=[{"col": "F001", "code": "multi", "msg": "x" * 40}] * 30)) + "\n")
    record_size = (batch.output / ".crator" / "sheets.jsonl").stat().st_size
    batch.request()
    tracemalloc.start()
    mover = Mover(batch.output)
    mover.state = read_state(batch.output)
    assert mover._make_plan(batch.scans) is None
    plan_peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert plan_peak < record_size / 4, (plan_peak, record_size)  # not the record: about the plan's own size
    Locations(batch.output).has_moves()  # the modules it uses, once
    tracemalloc.start()
    where = Locations(batch.output)
    assert where.has_moves()
    held = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert held < 3000 * 400, held  # well under 400 bytes a sheet
    assert sheet_files.CACHED_BATCHES <= 4


def test_f4_any_error_ends_the_move_with_a_truthful_state(tmp_path, monkeypatch):
    """A full or vanished drive for the record while the plan is written, or no memory while moving: the move ends
    "failed" (nothing planned) or "stopped" (planned), with the reason and Try again; nothing waits for ever."""
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok"})
    batch.request()

    def full(path, lines):
        raise OSError(errno.ENOSPC, "There is not enough space on the disk")

    with monkeypatch.context() as patched:  # (never monkeypatch.undo(): it would undo the test's own data folder too)
        patched.setattr(scan_moves, "write_lines_durably", full)
        state = batch.move()
    assert state["state"] == "failed" and "full" in state["message"] and "Try again" in state["message"], state
    assert read_state(batch.output)["state"] == "failed"
    batch.request()
    calls = {"n": 0}

    def out_of_memory(point, path):
        if point == "rename":
            calls["n"] += 1
            if calls["n"] == 2:
                raise MemoryError()

    state = batch.move(fault=out_of_memory)
    assert state["state"] == "stopped" and "out of memory" in state["message"] and "Try again" in state["message"], state
    assert retry(batch.output)["state"] == "waiting"
    assert batch.move()["state"] == "done"
    check_one_place(batch)


def test_f5_a_plan_without_a_readable_state_is_a_move_not_over(tmp_path):
    """After a power cut state.json can come back empty or zero-filled; the plan (flushed before anything moved)
    cannot. The move is then "stopped" (Try again goes on), and going on finishes it."""
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(10)})
    batch.request()
    count = {"n": 0}

    def cut(point, path):
        if point == "rename":
            count["n"] += 1
            if count["n"] == 5:
                raise Crash()

    with pytest.raises(Crash):
        batch.move(fault=cut)
    state_file = moves_folder(batch.output) / "state.json"
    state_file.write_bytes(b"\x00" * max(1, state_file.stat().st_size))
    state = read_state(batch.output)
    assert state["state"] == "stopped" and state["recovered"] and "cut short" in state["message"]
    assert scan_moves.unfinished(state)
    assert retry(batch.output)["state"] == "waiting"
    assert batch.move()["state"] == "done"
    check_one_place(batch)


def test_f5_the_state_is_written_durably(tmp_path, monkeypatch):
    synced = []
    real = os.fsync
    monkeypatch.setattr(scan_moves.os, "fsync", lambda fd: synced.append(fd) or real(fd))
    scan_moves.write_json(tmp_path / "state.json", {"state": "moving"})
    assert synced and json.loads((tmp_path / "state.json").read_text(encoding="utf-8")) == {"state": "moving"}


@pytest.mark.skipif(os.name != "nt", reason="Windows' path lengths")
def test_f6_a_folder_too_long_for_windows_keeps_its_sheets_and_the_rest_moves(tmp_path):
    base = tmp_path
    room = 250 - len(str((base / "S" / "Processed_files").resolve())) - 1
    bundle = ("EBDL002_" + "y" * max(0, room - 8))[:room]
    names = {f"{bundle}/{n:04d}.jpg": "ok" for n in range(1, 6)} | {f"MBDL005/{n:04d}.jpg": "ok" for n in range(1, 4)}
    batch = Batch(base, names, scans_name="S")
    assert len(str(batch.scans / "Processed_files" / bundle)) > scan_moves.MAX_DIR
    batch.request()
    state = batch.move()
    assert state["state"] == "done", state
    assert state["moved"] == {"processed": 3, "errors": 0} and state["keptReasons"] == {scan_moves.TOO_LONG: 5}
    assert not state.get("retryable")


def test_f8_a_read_only_scan_on_another_drive_is_moved_as_explorer_moves_it(tmp_path):
    import stat as stat_module

    batch = Batch(tmp_path, {"EBDL002/0001.jpg": "ok"})
    source = Path(batch.rows[0]["path"])
    os.chmod(source, stat_module.S_IREAD)

    def other_drive(source_path, target):
        raise OSError(errno.EXDEV, "different drive")

    batch.request(str(tmp_path / "Other"))
    try:
        state = batch.move(rename=other_drive)
        assert state["state"] == "done" and state["left"] == 0, state
        copy = tmp_path / "Other" / "EBDL002" / "0001.jpg"
        assert not source.exists() and sha(copy.read_bytes()) == batch.rows[0]["sha256"]
        assert not os.access(copy, os.W_OK)  # the copy keeps the attribute, as Explorer's does
    finally:
        for path in (tmp_path / "Other").rglob("*"):
            os.chmod(path, stat_module.S_IWRITE)


def test_f8_a_read_only_scan_that_cannot_be_removed_stays_and_its_copy_goes(tmp_path, monkeypatch):
    import stat as stat_module

    batch = Batch(tmp_path, {"EBDL002/0001.jpg": "ok"})
    source = Path(batch.rows[0]["path"])
    os.chmod(source, stat_module.S_IREAD)
    real_unlink = os.unlink

    def refuse(path, *args, **kwargs):
        if Path(path) == source:
            raise PermissionError(errno.EACCES, "Access is denied")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(scan_moves.os, "unlink", refuse)

    def other_drive(source_path, target):
        raise OSError(errno.EXDEV, "different drive")

    batch.request(str(tmp_path / "Other"))
    try:
        state = batch.move(rename=other_drive)
        assert state["keptReasons"] == {scan_moves.NOT_REMOVED: 1} and state["retryable"] == 1, state
        assert sha(source.read_bytes()) == batch.rows[0]["sha256"] and not os.access(source, os.W_OK)  # as it was
        assert not [path for path in (tmp_path / "Other").rglob("*") if path.is_file() and path.name != MARKER]
    finally:
        os.chmod(source, stat_module.S_IWRITE)


def test_f10_names_numbered_when_planned_are_counted_and_listed(tmp_path):
    first = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(1, 6)}, seed=9)
    first.request()
    assert first.move()["state"] == "done"
    again = Batch(tmp_path / "again", {f"EBDL002/{n:04d}.jpg": "ok" for n in range(1, 6)}, seed=10)
    again.scans = first.scans  # the same bundle scanned again into the emptied scans folder
    for row, rel in zip(again.rows, sorted(again.data)):
        path = first.scans / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(again.data[rel])
        row.update(path=str(path), scan=scan_fingerprint(path))
    (again.output / ".crator" / "run.json").write_text(json.dumps({"created": again.created, "inputDir": str(first.scans), "counts": {"total": 5}}), encoding="utf-8")
    with (again.output / ".crator" / "sheets.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for row in again.rows:
            handle.write(json.dumps(row) + "\n")
    (first.scans / "EBDL002" / "notes.txt").write_text("the scanner's notes", encoding="utf-8")
    old = time.time() - 3600
    os.utime(first.scans / "EBDL002" / "notes.txt", (old, old))
    request_move(again.output, first.scans, None, None, again.created, again.started)
    state = Mover(again.output, retry_waits=(0.0,), sleep=lambda s: False).run()
    assert state["state"] == "done" and state["renamed"] == 5 and state["otherFiles"]["moved"] == 1, state
    listed = Path(state["listFile"]).read_text(encoding="utf-8-sig")
    assert "notes.txt" in listed and "0001 (2).jpg" in listed and "0005 (2).jpg" in listed


def test_f10_a_scans_drive_that_disappears_stops_the_move(tmp_path, monkeypatch):
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(6)})
    batch.request()
    gone = {"now": False}

    def vanish(point, path):
        if point == "rename" and Path(path).name == "0002.jpg":
            gone["now"] = True

    real_lexists, real_isdir = os.path.lexists, os.path.isdir
    monkeypatch.setattr(scan_moves.os.path, "lexists", lambda path: False if gone["now"] and str(batch.scans) in str(path) else real_lexists(path))
    monkeypatch.setattr(scan_moves.os.path, "isdir", lambda path: False if gone["now"] and str(path).startswith(str(batch.scans)) else real_isdir(path))
    state = batch.move(fault=vanish)
    assert state["state"] == "stopped" and "not available" in state["message"], state
    assert scan_moves.NOT_FOUND not in (state.get("keptReasons") or {})


def test_f10_reasons_that_cannot_pass_offer_no_try_again(tmp_path):
    batch = Batch(tmp_path, {"EBDL002/A1.jpg": "ok", "EBDL002/A2.jpg": "ok", "EBDL002/A3.jpg": "ok"})
    path = batch.scans / "EBDL002" / "A2.jpg"
    path.write_bytes(b"rescanned later")
    batch.request()
    state = batch.move(rename=_in_use({"A3.jpg"}))
    assert state["keptReasons"] == {scan_moves.CHANGED: 1, scan_moves.IN_USE: 1} and state["retryable"] == 1, state