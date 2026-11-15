"""Each sheet's key worked out once in a handwriting reading (ADR-056, addendum of 16 November 2026).

A sheet's key is ``runstore.path_key``: its full path resolved, case and Unicode normalised (about 0.2 ms a sheet on
Windows). The reader worked it out three times for every sheet before it read the first one (on a run of 1,09,080
sheets the first handwriting sheet was read about 70 seconds after the click) and about seven times more while reading
it and writing handwriting.jsonl. Now: none before a new reading's first sheet, once a spelling of a path in all, and
the keys, the stage files and what a continued reading skips and counts are as before. Invented files only; the reader
is a stand-in (no model, no card)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from concurrent.futures import Future
from pathlib import Path

import numpy as np
import pytest

from src.generic import handwriting, hw_card, hw_runloop
from src.generic.runstore import path_key
from tests.test_handwriting_offline import _template_folder

N = 12  # sheets


class _Readings(list):
    card_unchecked = False


class _Reader:
    """LocalZoneReader's interface: every sheet is read at once. With ``device`` it plays a card whose readings are
    unchecked until ``wrong`` (then the sheets are read "on the processor"); ``submitted`` lists the sheets read."""

    instances: list = []

    def __init__(self, zones, processes, quiet=(), device=None, pending=0, on_device=None, hinted=()):
        self.processes = processes
        self.on_device = on_device
        self.card = type("Card", (), {"close": lambda self: None})() if device else None
        self.device = hw_card.DeviceRecord(used="card", name="Test Card 8GB") if device else None
        self.wrong = False
        _Reader.instances.append(self)

    def crops(self, image, page_to_original):
        return [np.zeros((4, 4), np.uint8)]

    def submit(self, crops, skip=None, processor=False, route=None):
        readings = _Readings(["card" if self.card is not None and not self.wrong else "processor"])
        readings.card_unchecked = readings[0] == "card"
        future = Future()
        future.set_result(readings)
        return future

    def values(self, readings):
        return {"Parent_Name": "Card value" if readings[0] == "card" else "Processor value"}, [], []

    def grow(self, total):
        return 0

    def close(self):
        pass


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A template, N invented sheets, the stand-in reader, every sheet read recorded, and the calls of the key
    function counted: before the first sheet is handed to the threads, and in all."""
    template = _template_folder(tmp_path)
    scans = tmp_path / "scans"
    scans.mkdir()
    sheets = [scans / f"MBDL9{k:06d}.jpg" for k in range(N)]
    for sheet in sheets:
        sheet.write_bytes(b"x")
    read = []
    page = np.full((1400, 1000), 255, np.uint8)
    monkeypatch.setattr(handwriting, "LocalZoneReader", _Reader)
    monkeypatch.setattr(handwriting._Aligner, "align", lambda self, path: read.append(str(path)) or (page, np.eye(3)))
    monkeypatch.setattr(handwriting.cv2, "imread", lambda path, *a: read.append(str(path)) or page)
    _Reader.instances.clear()
    calls = []
    marks = {}
    resolve = handwriting._path_key

    def counted(path):
        calls.append(str(path))
        return resolve(path)

    window, in_order = hw_runloop.completed_in_window, hw_runloop.write_in_order

    def first_window(*args, **kwargs):
        marks.setdefault("before first sheet", len(calls))
        return window(*args, **kwargs)

    def writing(*args, **kwargs):
        start = len(calls)
        in_order(*args, **kwargs)
        marks["write_in_order"] = len(calls) - start

    monkeypatch.setattr(hw_runloop, "completed_in_window", first_window)
    monkeypatch.setattr(hw_runloop, "write_in_order", writing)

    def count():
        """From now on (the next reading): every call counted, and where."""
        calls.clear()
        marks.clear()
        monkeypatch.setattr(handwriting, "_path_key", counted)

    return template, scans, sheets, read, calls, marks, count


def _run(template, scans, out, capsys, **options):
    capsys.readouterr()
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2, **options)
    lines = capsys.readouterr().out.splitlines()
    progress = [tuple(int(v) for v in re.search(r"processed=(\d+) total=(\d+) failed=(\d+)", line).groups())
                for line in lines if line.startswith("CRATOR_CONTACT_PROGRESS")]
    rows = [json.loads(line) for line in (out / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    return rows, progress, lines


def test_the_key_is_path_keys_own(tmp_path):
    keys = handwriting.SheetKeys()
    sheet = tmp_path / "MBDL9000001.jpg"
    sheet.write_bytes(b"x")
    for spelling in (sheet, str(sheet), str(sheet).upper(), str(tmp_path / "missing" / "MBDL9000002.jpg"), " " + str(sheet),
                     "relative.jpg", "", None):
        assert keys(spelling) == path_key(spelling)
    assert keys(sheet) == keys(str(sheet).upper())  # another spelling of the same sheet: the same key


def test_the_stage_file_is_named_as_before_with_or_without_the_key(tmp_path):
    sheet = tmp_path / "MBDL9000001.jpg"
    sheet.write_bytes(b"x")
    named = tmp_path / (hashlib.sha1(path_key(sheet).encode("utf-8")).hexdigest()[:24] + ".json")
    assert handwriting.stage_file(tmp_path, sheet) == handwriting.stage_file(tmp_path, str(sheet)) == named
    assert handwriting.stage_file(tmp_path, sheet, path_key(sheet)) == named
    # What a bubble worker leaves (keyed itself) is what the reader takes with the key it already has.
    stage = tmp_path / "stage"
    stage.mkdir()
    handwriting.write_stage(stage, sheet, [100, 100], np.diag([2.0, 3.0, 1.0]))
    (stage / handwriting.STAGE_DONE).write_text("done", encoding="utf-8")
    staged = handwriting.StagedMatrices(stage, [100, 100])
    try:
        assert np.array_equal(staged.take(sheet, path_key(sheet)), np.diag([2.0, 3.0, 1.0])) and staged.used == 1
    finally:
        staged.close()


def test_values_carried_by_no_row_need_no_key(tmp_path, monkeypatch):
    final = tmp_path / handwriting.FINAL_FILE
    final.write_text("".join(json.dumps({"path": str(tmp_path / f"s{k}.jpg"), "values": {"Parent_Name": "Read value"}}) + "\n"
                             for k in range(5)), encoding="utf-8")
    calls = []
    monkeypatch.setattr(handwriting, "_path_key", lambda path: calls.append(path) or path_key(path))
    assert handwriting.carried_values(final, {"Parent_Name"}) == {} and calls == []


def test_a_new_reading_works_out_no_key_before_its_first_sheet_and_each_once_in_all(setup, tmp_path, capsys):
    template, scans, sheets, read, calls, marks, count = setup
    stage = tmp_path / "stage"
    stage.mkdir()
    pages = json.loads(template.read_text(encoding="utf-8"))["pageDimensions"]
    handwriting.write_stage(stage, sheets[3], pages, np.eye(3))  # one sheet straightened by the bubble reading
    (stage / handwriting.STAGE_DONE).write_text("done", encoding="utf-8")
    count()
    rows, progress, lines = _run(template, scans, tmp_path / "out", capsys, crops_from=stage)
    assert marks == {"before first sheet": 0, "write_in_order": 0}
    assert sorted(calls) == sorted(str(sheet) for sheet in sheets)  # each sheet once, in its own thread
    assert sorted(read) == sorted(str(sheet) for sheet in sheets)
    assert "Handwriting sheets: 1 straightened by the bubble reading, 11 straightened here" in lines
    assert [row["path"] for row in rows] == [str(sheet) for sheet in sheets]
    assert progress[-1] == (N, N, 0)


def _carry(row, remark):
    return dict(row, values=dict(row["values"], Pupil_Remark=remark), aiBoxed=["Pupil_Remark"], uncertain=["Pupil_Remark"])


@pytest.mark.skipif(os.name != "nt", reason="another letter case is the same file on Windows only")
def test_a_continued_reading_works_out_each_key_once_and_skips_and_counts_as_before(setup, tmp_path, capsys):
    """Half the sheets read before (one row's path in capitals), and a value read by AI and boxed (aiBoxed: kept over
    the checkpoint's row) on a sheet read before and on one read now."""
    template, scans, sheets, read, calls, marks, count = setup
    out = tmp_path / "out"
    first, _progress, _lines = _run(template, scans, out, capsys)
    checkpoint = out / handwriting.CHECKPOINT_FILE
    earlier = [dict(row) for row in first[:6]]
    earlier[2]["path"] = str(sheets[2].with_name(sheets[2].name.upper()))
    checkpoint.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in earlier), encoding="utf-8")
    carried = [_carry(row, f"Boxed {k}") if k in (1, 8) else row for k, row in enumerate(first)]
    (out / handwriting.FINAL_FILE).write_text("".join(json.dumps(row) + "\n" for row in carried), encoding="utf-8")
    read.clear()
    count()
    rows, progress, _lines = _run(template, scans, out, capsys)
    # Each spelling of a path once: the 12 sheets (as the earlier handwriting.jsonl wrote them) and the capital one.
    assert marks["before first sheet"] == len(calls) == len(set(calls)) == N + 1 and marks["write_in_order"] == 0
    assert sorted(read) == sorted(str(sheet) for sheet in sheets[6:])  # the sheets read before are not read again
    assert progress[0] == (6, N, 0) and progress[-1] == (N, N, 0)  # counted as read at the start, as before
    assert [row["path"] for row in rows] == [row["path"] for row in earlier] + [str(sheet) for sheet in sheets[6:]]
    assert rows[1]["values"]["Pupil_Remark"] == "Boxed 1" and rows[1]["aiBoxed"] == ["Pupil_Remark"]
    assert rows[1]["uncertain"] == ["Pupil_Remark"] and rows[0] == earlier[0] and rows[2] == earlier[2]
    assert rows[8]["values"] == {"Parent_Name": "Processor value", "Pupil_Remark": "Boxed 8"} and rows[8]["aiBoxed"] == ["Pupil_Remark"]


def test_a_sheet_read_again_after_a_revocation_is_counted_once(setup, tmp_path, capsys, monkeypatch):
    """The card caught giving a wrong answer after two of its unchecked rows were written: those are revoked and read
    again, the rows held back are read again, each sheet counted once; still one key a sheet."""
    template, scans, sheets, read, calls, marks, count = setup
    add = hw_runloop.Revocation.add
    written = []

    def adding(self, writer, item, key, row):
        done = add(self, writer, item, key, row)
        if done and key in self._unchecked and not self.wrong:
            written.append(key)
            if len(written) == 2:
                reader = _Reader.instances[0]
                reader.wrong = True
                reader.device.wrong = reader.device.dropped = True
                reader.on_device(reader.device)
        return done

    monkeypatch.setattr(hw_runloop.Revocation, "add", adding)
    count()
    out = tmp_path / "out"
    rows, progress, lines = _run(template, scans, out, capsys, device="auto")
    assert marks["before first sheet"] == 0 and len(calls) == len(set(calls)) == N and marks["write_in_order"] == 0
    revoked = [key for line in (out / handwriting.CHECKPOINT_FILE).read_text(encoding="utf-8").splitlines()
               for key in hw_runloop.revoked_keys(line) or []]
    assert sorted(revoked) == sorted(written) and len(written) == 2
    assert progress[-1] == (N, N, 0) and max(processed for processed, _total, _failed in progress) == N
    assert all(row["values"]["Parent_Name"] == "Processor value" for row in rows) and len(rows) == N
    assert len(read) > N and set(read) == {str(sheet) for sheet in sheets}  # the card's sheets read again
