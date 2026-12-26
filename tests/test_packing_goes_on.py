"""A packing for Google that was cut short goes on from what it packed (ADR-074, 26 December 2026).

A batch of 2.8 lakh sheets was packed for 5 hours when the computer went down, then again from its first sheet for 8 hours
until an error, then again from its first sheet. Here the packing worker is ended at every kind of instant and the batch is
packed again: each sheet is in the parts once, none is missing, and the parts say what an uninterrupted packing says.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import cv2
import pytest

from ai_correction_seed import LOCAL, READINGS, _pack, _page, _seed
from src.generic import ai_batch, ai_correction

ROOT = Path(__file__).resolve().parents[1]
SHEETS = 22  # with 17 correction windows: 6 parts of 4 boxes, 5 of 4 windows

# The packing as its worker runs it, ended (as a kill: nothing is closed, flushed or tidied) at the n-th instant of a kind.
WORKER = r"""
import os, sys
root, out, batch_dir, instant, count = sys.argv[1:6]
sys.path[:0] = [root, os.path.join(root, "tests")]
from pathlib import Path
from ai_correction_seed import _pack
from src.generic import ai_batch, packed_parts

left = [int(count)]

def passes(kind):
    if kind == instant:
        left[0] -= 1
        if not left[0]:
            os._exit(9)

class Record:
    def __init__(self, handle):
        self.handle = handle
    def write(self, data):
        passes("a line without its record")
        if instant == "half a record":
            self.handle.write(data[:25]); self.handle.flush()
            passes("half a record")
            self.handle.write(data[25:])
        else:
            self.handle.write(data)
    def __getattr__(self, name):
        return getattr(self.handle, name)

settle, add, write_json = packed_parts.PackedParts.settle, packed_parts.PackedParts.add, ai_batch.write_json
replace, durably = packed_parts.replace_patiently, packed_parts.write_durably

def settled(self, *args, **kwargs):
    settle(self, *args, **kwargs)
    self._record = Record(self._record)
    passes("settled")

def added(self, *args, **kwargs):
    number = add(self, *args, **kwargs)
    passes("sheets packed")
    return number

def written(path, payload, durable=False):
    if Path(path).name == ai_batch.MANIFEST_FILE:
        passes("before the manifest")
    write_json(path, payload, durable)
    if Path(path).name == ai_batch.MANIFEST_FILE:
        passes("after the manifest")

def replaced(old, new):
    passes("before a file of the settling is replaced")
    replace(old, new)
    passes("after a file of the settling is replaced")

packed_parts.PackedParts.settle, packed_parts.PackedParts.add = settled, added
ai_batch.write_json, packed_parts.replace_patiently = written, replaced
_pack(Path(out), Path(batch_dir))
"""


@pytest.fixture(autouse=True)
def small_parts(monkeypatch):
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "4")


@pytest.fixture()
def built(monkeypatch):
    """The requests made (not kept) by packings in this process."""
    made: List[str] = []
    for kind in (ai_batch._BoxRequests, ai_batch._WindowRequests):
        def build(self, item, real=kind.build):
            made.append(self.key(item))
            return real(self, item)
        monkeypatch.setattr(kind, "build", build)
    return made


def _batch(root: Path, sheets: int = SHEETS) -> Path:
    return _seed(root, readings=[dict(READINGS[n % 4]) for n in range(sheets)], local=[LOCAL[n % 4] for n in range(sheets)])


def _cut_short(out: Path, batch_dir: Path, instant: str, count: int = 1) -> None:
    ended = subprocess.run([sys.executable, "-c", WORKER, str(ROOT), str(out), str(batch_dir), instant, str(count)], capture_output=True, text=True)
    assert ended.returncode == 9, (instant, ended.returncode, ended.stdout[-500:], ended.stderr[-1500:])


def _read(batch_dir: Path) -> Tuple[Dict[str, Any], Dict[str, bytes]]:
    """The manifest and every request line by key; each key once, in the part the manifest says, each part as counted."""
    manifest = json.loads((batch_dir / ai_batch.MANIFEST_FILE).read_text(encoding="utf-8"))
    lines: Dict[str, bytes] = {}
    for part in manifest["parts"]:
        data = (batch_dir / part["file"]).read_bytes()
        found = data.split(b"\n")
        assert found.pop() == b"" and len(found) == part["sheets"] <= 4 and len(data) == part["bytes"]
        for line in found:
            key = json.loads(line)["key"]
            assert key not in lines and manifest["sheets"][key]["part"] == part["part"]
            assert key.endswith("c") == (part.get("kind") == ai_correction.KIND)
            lines[key] = line
    assert {key for key, entry in manifest["sheets"].items() if "part" in entry} == set(lines)
    assert {path.name for path in batch_dir.glob("part-*.jsonl")} == {part["file"] for part in manifest["parts"]}
    assert not list(batch_dir.glob("*.tmp"))
    return manifest, lines


def _same(batch_dir: Path, whole: Path) -> None:
    """What was packed in pieces is what an uninterrupted packing says."""
    (one, lines), (other, others) = _read(batch_dir), _read(whole)
    assert lines == others

    def bare(manifest):
        return {key: {name: value for name, value in entry.items() if name != "part"} for key, entry in manifest["sheets"].items()}

    assert bare(one) == bare(other)
    assert {k: v for k, v in one.items() if k not in ("created", "sheets", "parts")} == {k: v for k, v in other.items() if k not in ("created", "sheets", "parts")}


# ------------------------------------------------------------------ ended at every kind of instant


@pytest.mark.parametrize("instant, count, kept", [
    ("settled", 1, 0), ("sheets packed", 1, 1), ("sheets packed", 11, 11), ("sheets packed", 22, 22), ("sheets packed", 30, 30),
    ("a line without its record", 1, 0), ("a line without its record", 10, 9), ("a line without its record", 27, 26),
    ("half a record", 4, 3), ("half a record", 28, 27), ("before the manifest", 1, 39), ("after the manifest", 1, 39),
])
def test_a_packing_ended_at_any_instant_goes_on(instant, count, kept, tmp_path, built):
    out = _batch(tmp_path)
    _cut_short(out, tmp_path / "batch", instant, count)
    _pack(out, tmp_path / "batch")
    assert len(built) == len(set(built)) == 39 - kept  # only what was not packed whole is packed
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


@pytest.mark.parametrize("instant, count", [("before a file of the settling is replaced", n) for n in (1, 2, 3)]
                         + [("after a file of the settling is replaced", n) for n in (1, 2, 3)] + [("settled", 1)])
def test_ended_again_while_it_looks_at_what_is_packed(instant, count, tmp_path, built):
    """Ended while the kept parts are being put in order: sheets verified and corrected in between empty one part and thin
    another, so files are written anew and renamed."""
    from src.generic import runstore

    out = _batch(tmp_path)
    _cut_short(out, tmp_path / "batch", "sheets packed", 30)
    for number in (0, 1, 2, 3, 9):
        runstore.save_edit(out, f"S{number}.jpg", verified=True)
    _cut_short(out, tmp_path / "batch", instant, count)
    _pack(out, tmp_path / "batch")
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


def test_ended_five_times_in_a_row(tmp_path, built):
    out = _batch(tmp_path)
    for instant, count in (("sheets packed", 5), ("a line without its record", 6), ("half a record", 7), ("sheets packed", 8), ("before the manifest", 1)):
        _cut_short(out, tmp_path / "batch", instant, count)
    _pack(out, tmp_path / "batch")
    assert built == []  # the fifth had packed the rest
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


def _spoil_cut(folder: Path) -> None:  # half of the last line reached the disk
    path = sorted(folder.glob("part-*.jsonl"))[-1]
    path.write_bytes(path.read_bytes()[:-400])


def _spoil_zeros(folder: Path) -> None:  # NTFS after a power cut: the length is there, the bytes are not
    for path in (sorted(folder.glob("part-*.jsonl"))[-1], folder / "packed.jsonl"):
        data = path.read_bytes()
        path.write_bytes(data[:-900] + b"\0" * 900)


def _spoil_record(folder: Path) -> None:  # the record lost its end, its lines are in the parts
    path = folder / "packed.jsonl"
    path.write_bytes(b"\n".join(path.read_bytes().split(b"\n")[:6]) + b"\n")


def _spoil_line(folder: Path) -> None:  # other bytes in the middle of a line
    path = sorted(folder.glob("part-*.jsonl"))[1]
    data = bytearray(path.read_bytes())
    data[3000:3010] = b"AAAAAAAAAA"
    path.write_bytes(bytes(data))


def _spoil_twice(folder: Path) -> None:  # a part's copy left beside it
    (folder / "part-009.jsonl").write_bytes((folder / "part-001.jsonl").read_bytes())


def _spoil_part(folder: Path) -> None:
    (folder / "part-002.jsonl").unlink()


def _spoil_empty_record(folder: Path) -> None:
    (folder / "packed.jsonl").write_bytes(b"")


@pytest.mark.parametrize("spoil", [_spoil_cut, _spoil_zeros, _spoil_record, _spoil_line, _spoil_twice, _spoil_part, _spoil_empty_record])
def test_whatever_a_power_cut_left_is_never_trusted(spoil, tmp_path, built):
    out = _batch(tmp_path)
    _cut_short(out, tmp_path / "batch", "sheets packed", 15)
    spoil(tmp_path / "batch")
    _pack(out, tmp_path / "batch")
    assert 39 - 15 <= len(built) <= 39 and len(built) == len(set(built))
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


def test_a_worker_killed_from_outside_goes_on(tmp_path):
    out = _batch(tmp_path)
    process = subprocess.Popen([sys.executable, "-c", WORKER, str(ROOT), str(out), str(tmp_path / "batch"), "", "0"], stdout=subprocess.DEVNULL)
    deadline = time.time() + 60
    while time.time() < deadline and process.poll() is None and not (tmp_path / "batch" / "part-002.jsonl").exists():
        time.sleep(0.005)
    process.kill()
    process.wait(10)
    _pack(out, tmp_path / "batch")
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


# ------------------------------------------------------------------ what may be kept


def test_what_was_corrected_verified_or_rescanned_meanwhile_is_respected(tmp_path, built):
    from src.generic import runstore

    out = _batch(tmp_path)
    _cut_short(out, tmp_path / "batch", "before the manifest")
    runstore.save_edit(out, "S1.jpg", verified=True)  # not asked any more, neither its boxes nor its window
    runstore.save_edit(out, "S4.jpg", {"Parent_Name": "TELMAR"})  # one value fewer to ask
    cv2.imwrite(str(tmp_path / "inputs" / "S8.jpg"), cv2.flip(_page(8), 1))  # scanned again
    (tmp_path / "inputs" / "S9.jpg").unlink()  # gone
    manifest = _pack(out, tmp_path / "batch")
    # the window of S8 is not sent (its straightening is of the first scan) and S9 has no scan: tried, not packed
    assert sorted(built) == ["s4", "s8", "s8c", "s9", "s9c"]
    assert "s1" not in manifest["sheets"] and "s1c" not in manifest["sheets"] and "Parent_Name" not in manifest["sheets"]["s4"]["asked"]
    assert manifest["notSent"] == 1 and manifest["checksNotSent"] == 2
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


def test_a_sheet_that_failed_is_tried_again(tmp_path, built):
    """L: only a packed request is kept: a sheet whose scan was away for a while, or that met an error, is packed later."""
    out = _batch(tmp_path)
    away = tmp_path / "S2.jpg"
    os.replace(tmp_path / "inputs" / "S2.jpg", away)
    assert _pack(out, tmp_path / "batch")["notSent"] == 1
    assert '"s2"' not in (tmp_path / "batch" / "packed.jsonl").read_text(encoding="utf-8")
    os.replace(away, tmp_path / "inputs" / "S2.jpg")
    built.clear()
    assert _pack(out, tmp_path / "batch")["notSent"] == 0 and built == ["s2"]
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


@pytest.mark.parametrize("change", ["the run", "the template", "a file beside the template", "the version", "a packing of 2.8.0"])
def test_another_recipe_starts_from_the_first_sheet(change, tmp_path, built, monkeypatch):
    out = _batch(tmp_path)
    record = out / ".crator"
    _cut_short(out, tmp_path / "batch", "sheets packed", 20)
    if change == "the run":
        summary = json.loads((record / "run.json").read_text(encoding="utf-8"))
        (record / "run.json").write_text(json.dumps(dict(summary, created="2026-12-26T10:00:00+00:00")), encoding="utf-8")
    elif change == "the template":
        path = record / "template" / "template.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["crator"]["zones"][0]["outputs"][0]["hint"] = "in capitals"
        path.write_text(json.dumps(document), encoding="utf-8")
    elif change == "a file beside the template":
        (record / "template" / "marker.png").write_bytes(b"another marker")
    elif change == "the version":
        monkeypatch.setattr("agent.version.APP_VERSION", "99.0.0")
    else:
        (tmp_path / "batch" / "packed.jsonl").unlink()
    _pack(out, tmp_path / "batch")
    assert len(built) == 39
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


def test_only_some_sheets_and_windows_alone_go_on_too(tmp_path, built):
    """A batch of the sheets a finished one could not read (``ONLY_FILE``, ADR-071), and one of windows alone (ADR-068)."""
    from src.generic.fields import compile_template
    from src.generic.runner import load_template_document

    out = _batch(tmp_path)
    for folder in ("batch", "whole"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / ai_batch.ONLY_FILE).write_text(json.dumps({"boxes": [1, 2, 3, 5, 8, 13], "windows": [0, 1, 7]}), encoding="utf-8")
    _cut_short(out, tmp_path / "batch", "sheets packed", 7)
    _pack(out, tmp_path / "batch")
    assert len(built) == 2
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")
    template = out / ".crator" / "template" / "template.json"
    document = compile_template(load_template_document(template))

    def windows(folder: str) -> None:
        ai_batch.prepare_batch(out / ".crator", template, document, 2, None, out / ".crator" / "sheets.jsonl", tmp_path / folder, checks_only=True)

    windows("checks")
    (tmp_path / "checks" / ai_batch.MANIFEST_FILE).unlink()
    (tmp_path / "checks" / "part-003.jsonl").unlink()
    built.clear()
    windows("checks")
    assert len(built) == 4
    windows("checks whole")
    _same(tmp_path / "checks", tmp_path / "checks whole")


# ------------------------------------------------------------------ what it says, and what it holds


def _said(text: str) -> List[Tuple[int, int]]:
    return [tuple(int(part.split("=")[1]) for part in line.split()[1:3]) for line in text.splitlines() if line.startswith("CRATOR_CONTACT_PROGRESS")]


def test_the_count_starts_from_what_is_packed_and_ends_with_the_windows(tmp_path, capfd):
    """H: the count is of sheets, one packed when its boxes and its window are: it stood at the end while the windows were
    still being packed. A packing that goes on starts from what is packed; what is done before the first sheet is said."""
    out = _batch(tmp_path)
    capfd.readouterr()
    _pack(out, tmp_path / "whole")
    text = capfd.readouterr().out
    said = _said(text)
    assert said[0] == (0, 22) and said[-1] == (22, 22) and [done for done, _total in said] == sorted(done for done, _total in said)
    assert len(said) == 1 + 39 and [done for done, _total in said].count(22) == 1  # only the last request ends the last sheet
    assert text.index("CRATOR_PACKING message=Looking through the batch before packing: 0%") < text.index("CRATOR_CONTACT_PROGRESS")
    _cut_short(out, tmp_path / "batch", "sheets packed", 30)
    _pack(out, tmp_path / "batch")
    assert _said(capfd.readouterr().out)[0] == (22 - 9, 22)  # nine of the 17 windows were left


def test_only_a_few_requests_wait_to_be_written(tmp_path, monkeypatch):
    """B: the requests not written yet are bounded (all 2.8 lakh of them, about 14 GB, were kept until the last one)."""
    from src.generic import packed_parts

    out = _batch(tmp_path, 60)
    lock, waiting, most = threading.Lock(), [0], [0]
    for kind in (ai_batch._BoxRequests, ai_batch._WindowRequests):
        def build(self, item, real=kind.build):
            result = real(self, item)
            with lock:
                waiting[0] += 1
                most[0] = max(most[0], waiting[0])
            return result
        monkeypatch.setattr(kind, "build", build)
    real_add = packed_parts.PackedParts.add

    def add(self, *args, **kwargs):
        time.sleep(0.01)  # a slow disk
        with lock:
            waiting[0] -= 1
        return real_add(self, *args, **kwargs)

    monkeypatch.setattr(packed_parts.PackedParts, "add", add)
    _pack(out, tmp_path / "batch")
    assert 0 < most[0] <= ai_batch.PACK_AHEAD + 1


def test_results_are_let_go_as_they_are_taken():
    import gc
    import weakref
    from concurrent.futures import ThreadPoolExecutor

    class Result:
        pass

    asked, alive = [0], []

    def items():
        for number in range(500):
            asked[0] += 1
            yield number

    def work(number):
        result = Result()
        alive.append(weakref.ref(result))
        return result

    with ThreadPoolExecutor(3) as executor:
        for taken, result in enumerate(ai_batch.bounded_results(executor, work, items(), 7), 1):
            del result
            assert asked[0] <= taken + 7
            if taken % 100 == 0:
                gc.collect()
                assert sum(ref() is not None for ref in list(alive)) <= 9
    assert taken == asked[0] == 500


def test_the_sheets_to_pack_are_those_of_the_whole_record(tmp_path):
    """C: the record read a sheet at a time asks the same values of the same sheets as the record in memory."""
    import numpy as np

    from src.generic import handwriting, runstore
    from src.generic.handwriting_plan import ai_unsure_zones, batch_columns, unsure_columns

    out = _batch(tmp_path)
    runstore.save_edit(out, "S1.jpg", verified=True)
    runstore.save_edit(out, "S4.jpg", {"Parent_Name": "TELMAR"})
    path = out / ".crator" / "sheets.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    rows[6]["status"] = "error"
    rows[7].pop("M")
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    summary, sheets = runstore.load_run(out)
    zones = ai_unsure_zones(json.loads((out / ".crator" / "template" / "template.json").read_text(encoding="utf-8"))["crator"])
    window = {"rect": [0, 0, 1, 1]}
    found, boxes, windows = ai_batch._sheets_to_pack(out, path, zones, window, None, False, lambda words: None)
    assert found["created"] == summary["created"]
    expected = [(sheet["i"], sorted(batch_columns(sheet, zones)), sorted(unsure_columns(sheet, zones))) for sheet in sheets if batch_columns(sheet, zones)]
    assert [(sheet["i"], asked, flagged) for sheet, asked, flagged in boxes] == expected
    assert [sheet["i"] for sheet in windows] == [sheet["i"] for sheet in sheets if ai_correction.asked(sheet)]
    matrices = handwriting.recorded_matrices(path)
    copy = tmp_path / "elsewhere" / "sheets.jsonl"
    copy.parent.mkdir()
    copy.write_bytes(path.read_bytes())
    _summary, others, _windows = ai_batch._sheets_to_pack(out, copy, zones, window, None, False, lambda words: None)
    for (sheet, *_), (other, *_) in zip(boxes, others):
        saved = matrices.get(runstore.path_key(sheet["path"]))
        for recorded in (sheet["recorded"], other["recorded"]):
            assert (recorded is None) == (saved is None)
            assert saved is None or (recorded[0] == saved[0] and np.array_equal(recorded[1], saved[1]))
    assert any(sheet["recorded"] is None for sheet, *_ in boxes)


def test_a_second_packing_waits_for_the_first(tmp_path):
    """K: two packers in one batch folder: the second begins when the first has ended, and goes on from its parts."""
    from src.generic import batch_lock

    out = _batch(tmp_path)
    batch_dir = tmp_path / "batch"
    batch_dir.mkdir()
    ended = []
    with batch_lock.hold(batch_dir, ai_batch.PACK_AT):
        process = subprocess.Popen([sys.executable, "-c", WORKER, str(ROOT), str(out), str(batch_dir), "", "0"], stdout=subprocess.PIPE, text=True)
        said = ""
        while "Waiting for an earlier packing" not in said:
            said = process.stdout.readline()
            assert said, "the second packing did not wait"
        time.sleep(0.5)
        ended.append(process.poll())
        assert ended == [None] and not list(batch_dir.glob("part-*.jsonl"))
    process.communicate(timeout=60)
    assert process.returncode == 0
    _pack(out, tmp_path / "whole")
    _same(batch_dir, tmp_path / "whole")


@pytest.mark.parametrize("error", [MemoryError(), cv2.error("OpenCV(4.10.0) error: (-4:Insufficient memory) Failed to allocate 6220800 bytes")])
def test_out_of_memory_stops_the_packing_and_leaves_no_sheet_out(error, tmp_path, monkeypatch, capfd):
    """It was a failure of each sheet it met: left out of the batch, one after the other, without a word."""
    out = _batch(tmp_path)
    if isinstance(error, cv2.error):
        error.code = -4
    real, calls = ai_batch._request_line, [0]

    def line(key, body):
        calls[0] += 1
        if calls[0] == 10:
            raise error
        return real(key, body)

    monkeypatch.setattr(ai_batch, "_request_line", line)
    with pytest.raises(type(error)):
        _pack(out, tmp_path / "batch")
    assert "CRATOR_PACKING error=The computer ran out of memory" in capfd.readouterr().out
    assert _pack(out, tmp_path / "batch")["notSent"] == 0
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")
