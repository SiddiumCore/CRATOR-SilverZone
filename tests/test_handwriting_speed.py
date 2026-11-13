"""Offline handwriting, faster on the processor with the same readings (ADR-059 step 1): one ink analysis per box,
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
