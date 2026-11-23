"""Offline handwriting, faster on the processor with launch's readings (ADR-059 step 1): one ink analysis per box,
printed details' text only, the printed check's template part made once per zone, the checkpoint fsynced for many
rows at once, a bounded window of sheets, and every processor but one or two once the bubbles and JPG copies are done.

The readings themselves were compared on the owner's four batches (8,427 sheets, ADR-059); these tests keep the
pieces honest. Invented words only."""

from __future__ import annotations

import random
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pytest

from agent.cpu_budget import calculate_cpu_budget, handwriting_processes_final
from src.generic import handwriting, hw_runloop
from src.generic import printed_check as pc

# ------------------------------------------------------------------------------------- the printed check


def _zone(seed: int, pen: bool):
    rng = random.Random(seed)
    reference = np.full((180, 760, 3), 250, np.uint8)
    cv2.putText(reference, "TOLVANE BRISK", (20, 60), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.putText(reference, "CLASS", (20, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 80, 235), 1, cv2.LINE_AA)
    crop = reference.copy()
    if pen:
        x = rng.randint(300, 600)
        cv2.putText(crop, "Zerith", (x, 110), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.1, (150, 60, 30), 2, cv2.LINE_AA)
    noise = np.random.default_rng(seed).integers(0, 12, crop.shape, dtype=np.uint8)
    return cv2.subtract(crop, noise), reference


@pytest.mark.parametrize("seed", range(8))
def test_the_template_part_made_once_gives_the_same_check(seed):
    rects = [[10, 25, 500, 50], [10, 120, 120, 40]]
    for pen in (False, True):
        crop, reference = _zone(seed, pen)
        part = pc.template_part(reference, crop.shape[:2], rects)
        assert pc.marks(crop, rects, [[600, 150, 100, 20]], None, part) == pc.marks(crop, rects, [[600, 150, 100, 20]], reference)
    assert pc.template_part(None, (10, 10), rects) is None


def test_the_run_check_keeps_one_template_part_per_zone(tmp_path, monkeypatch):
    zone = {"kind": "handwriting", "printed": True, "rect": [0, 0, 760, 180],
            "outputs": [{"name": "Name", "rect": [10, 25, 500, 50]}, {"name": "Class", "rect": [10, 120, 120, 40]}]}
    check = handwriting.PrintedCheck({"crator": {"zones": [zone]}}, tmp_path)
    crop, reference = _zone(3, True)
    check.reference = reference
    calls = []
    original = pc.template_part
    monkeypatch.setattr(pc, "template_part", lambda *a: calls.append(1) or original(*a))
    scan = tmp_path / "scan.png"
    cv2.imwrite(str(scan), crop)
    first = check.marked(scan, np.eye(3))
    second = check.marked(scan, np.eye(3))
    assert first == second == ["Name", "Class"] and len(calls) == 1


# ------------------------------------------------------------------------------------- the checkpoint


def test_a_sheet_is_reported_only_after_the_fsync_that_covers_it(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(hw_runloop.os, "fsync", lambda fd: events.append("fsync"))
    writer = hw_runloop.CheckpointWriter(tmp_path / "c.jsonl", lambda row: events.append(row["path"]), seconds=60, rows=3)
    for k in range(7):
        writer.add({"path": f"s{k}"})
    assert events == ["fsync", "s0", "s1", "s2", "fsync", "s3", "s4", "s5"]
    writer.close()
    assert events[-2:] == ["fsync", "s6"]
    assert len((tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()) == 7


def test_a_quiet_moment_still_reports_within_the_fsync_interval(tmp_path):
    seen = []
    writer = hw_runloop.CheckpointWriter(tmp_path / "c.jsonl", lambda row: seen.append(row["path"]), seconds=0.2, rows=100)
    writer.add({"path": "only"})
    deadline = time.monotonic() + 5
    while not seen and time.monotonic() < deadline:
        time.sleep(0.05)
    writer.close()
    assert seen == ["only"]


def test_rows_are_on_disk_before_they_are_reported(tmp_path):
    path = tmp_path / "c.jsonl"
    checked = []
    writer = hw_runloop.CheckpointWriter(path, lambda row: checked.append(row["path"] in path.read_text(encoding="utf-8")), seconds=60, rows=2)
    for k in range(5):
        writer.add({"path": f"s{k}"})
    writer.close()
    assert checked == [True] * 5


def test_the_threads_get_a_bounded_window_of_sheets():
    running, peak, lock = [0], [0], threading.Lock()

    def work(item):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.002)
        with lock:
            running[0] -= 1
        return item * 2

    with ThreadPoolExecutor(16) as executor:
        out = {item: future.result() for item, future in hw_runloop.completed_in_window(executor, work, range(300), 5)}
    assert out == {item: item * 2 for item in range(300)} and peak[0] <= 5


# ------------------------------------------------------------------------------------- the reader processes


@pytest.mark.parametrize("logical, jpg, mode, want", [
    (4, True, "balanced", 2), (6, True, "balanced", 4), (8, True, "balanced", 6), (12, True, "balanced", 10),
    (16, True, "balanced", 14), (28, True, "balanced", 16), (28, True, "maximum", 16),
    (14, False, "balanced", 12),
    # With offline handwriting Maximum is Balanced (ADR-059 addendum of 23 November 2026): taken as Balanced
    (14, False, "maximum", 12), (16, True, "maximum", 14),
    (6, True, "maximum", 4),  # Balanced and Maximum are the same workers here: taken as Balanced
])
def test_after_the_bubbles_and_jpg_copies_the_reader_takes_all_but_one_or_two(logical, jpg, mode, want):
    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=jpg, logical_processors=logical, offline_handwriting=True)
    threads = budget.max_omr_threads if mode == "maximum" else budget.recommended_omr_threads
    final = handwriting_processes_final(budget, threads)
    assert final == want and final >= budget.offline_handwriting_reserve


class _Reader:
    """LocalZoneReader's interface; every sheet answers after a short while."""

    instances = []

    def __init__(self, zones, processes, quiet=()):
        self.processes, self.grown = processes, []
        _Reader.instances.append(self)

    def crops(self, *_):
        return []

    def submit(self, *_):
        future = Future()
        threading.Timer(0.03, future.set_result, ([],)).start()
        return future

    def values(self, *_):
        return {}, [], []

    def grow(self, total):
        self.grown.append(total)
        added, self.processes = total - self.processes, total
        return added

    def close(self):
        pass


def test_the_reader_grows_after_the_bubbles_and_again_after_the_jpg_copies(tmp_path, monkeypatch):
    from tests.test_handwriting_offline import _template_folder

    template = _template_folder(tmp_path)
    scans = tmp_path / "scans"
    scans.mkdir()
    for k in range(240):
        (scans / f"s{k:03d}.jpg").write_bytes(b"x")
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / handwriting.STAGE_DONE).write_text("done", encoding="utf-8")
    marker = tmp_path / "jpg.done"
    monkeypatch.setattr(handwriting, "LocalZoneReader", _Reader)
    monkeypatch.setattr(handwriting._Aligner, "align", lambda *_: (np.full((1400, 1000), 255, np.uint8), np.eye(3)))
    monkeypatch.setattr(handwriting.cv2, "imread", lambda *a, **k: np.full((1400, 1000), 255, np.uint8))
    threading.Timer(1.0, marker.write_text, ("done",)).start()
    _Reader.instances.clear()
    handwriting.run_handwriting_extraction(scans, tmp_path / "out", template, engine="local", local_processes=2, info_threads=1,
                                           crops_from=stage, local_processes_after=4, local_processes_final=6, wait_for=marker)
    assert _Reader.instances[0].grown == [4, 6]


def test_the_agent_passes_the_final_reader_count_and_the_jpg_marker():
    from agent import app as agent_app

    assert agent_app.JPG_DONE == "jpg.done"
    agent_app.mark_done(Path("Z:/no/such/folder/jpg.done"))  # a missing folder is not an error


# ---------------------------------------------------------------------------------------- flat memory (ADR-059)


def _old_final(rows_in_order):
    """handwriting.jsonl as the reader wrote it before: every row held in memory, dumped in the sheets' order."""
    import json

    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows_in_order).encode("utf-8")


def test_handwriting_jsonl_from_the_checkpoint_is_byte_for_byte_what_was_held_in_memory(tmp_path):
    import json

    from src.generic.runstore import path_key

    checkpoint = tmp_path / handwriting.CHECKPOINT_FILE
    earlier_error = {"path": str(tmp_path / "s3.jpg"), "rel": "s3.jpg", "values": {}, "uncertain": [], "crossed": [], "error": "Image could not be opened"}
    kept = {"path": str(tmp_path / "s1.jpg"), "rel": "s1.jpg", "values": {"Name": "Vexmor Dalin"}, "uncertain": [], "crossed": [], "error": ""}
    with checkpoint.open("a", encoding="utf-8") as handle:  # an earlier, stopped reading (written as the writer writes)
        for row in (kept, earlier_error):
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    names = [f"s{k}.jpg" for k in range(6)]
    fresh = {}
    writer = hw_runloop.CheckpointWriter(checkpoint, lambda row: None)
    for k in (4, 3, 0, 2):  # this reading, in the order the sheets finished (s5 never read: left out, as before)
        row = {"path": str(tmp_path / names[k]), "rel": names[k], "values": {"Name": f"Orlu Penvast {k}", "Note": "Zerith \u00e9 \u2028 \"q\""},
               "uncertain": ["Name"] if k % 2 else [], "crossed": [], "error": ""}
        fresh[path_key(str(tmp_path / names[k]))] = row
        writer.add(row)
    writer.close()
    final = tmp_path / handwriting.FINAL_FILE
    keys = [path_key(str(tmp_path / name)) for name in names]
    hw_runloop.write_in_order(final, iter(keys), {keys[1]: kept}, checkpoint, writer.start, path_key)
    expected = [kept if key == keys[1] else fresh[key] for key in keys if key == keys[1] or key in fresh]
    assert final.read_bytes() == _old_final(expected)
    assert writer.start > 0 and not (tmp_path / (handwriting.FINAL_FILE + ".tmp")).exists()


def test_a_whole_reading_keeps_no_rows_in_memory_and_writes_the_same_file(tmp_path, monkeypatch):
    """The reader's handwriting.jsonl, with the rows no longer held, is what the held rows gave (compared here by
    holding them in a test double of the writer)."""
    import json

    held = []
    original = hw_runloop.CheckpointWriter.add

    def add(self, row):
        held.append(json.loads(json.dumps(row)))
        original(self, row)

    monkeypatch.setattr(hw_runloop.CheckpointWriter, "add", add)
    from tests.test_generic_api import ROOT
    from tests.test_handwriting_offline import _template_folder

    scans = tmp_path / "scans"
    scans.mkdir()
    for k, source in enumerate(sorted((ROOT / "inputs").glob("Input_*.jp*g")) * 2):
        (scans / f"c{k}_{source.name}").write_bytes(source.read_bytes())
    out = tmp_path / "out"
    handwriting.run_handwriting_extraction(scans, out, _template_folder(tmp_path / "template"), engine="local", local_processes=0, info_threads=2)
    order = [json.loads(line)["path"] for line in (out / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    by_path = {row["path"]: row for row in held}
    assert sorted(order) == sorted(by_path) and len(order) == len(list(scans.iterdir()))
    assert (out / handwriting.FINAL_FILE).read_bytes() == _old_final([by_path[path] for path in order])


def test_the_revoke_line_is_on_disk_before_any_sheet_is_read_again(tmp_path):
    """The card is caught wrong in one thread while the reading's main loop ends in another: the re-reads must come
    after the line that takes back the earlier rows (else the line would take back the re-reads too)."""
    order = []
    started = threading.Event()

    class Writer:
        def add(self, row):
            order.append(("row", row["path"]))

        def revoke(self, keys):
            started.set()
            time.sleep(0.3)  # a slow disk
            order.append(("revoke", tuple(keys)))

    revocation = hw_runloop.Revocation()
    revocation.writer = Writer()
    for k in range(3):
        revocation.note(f"k{k}", type("Rows", (list,), {"card_unchecked": True})())
        assert revocation.add(revocation.writer, f"p{k}", f"k{k}", {"path": f"p{k}"})
    caught = threading.Thread(target=revocation.card_wrong)
    caught.start()
    started.wait(5)
    held, revoked = revocation.again()  # waits for the line
    for path in held + revoked:
        revocation.writer.add({"path": path + "-again"})
    caught.join()
    assert order.index(("revoke", ("k0", "k1", "k2"))) < order.index(("row", "p0-again"))
    assert revoked == ["p0", "p1", "p2"] and held == []
    assert revocation.counted_before("k1") and not revocation.counted_before("k1")  # counted once
