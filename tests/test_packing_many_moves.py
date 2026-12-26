"""Finding scans when many other batches moved scans out of the same folder (ADR-074, 26 December 2026).

A batch of 2.8 lakh sheets was packed for Google at about 2 sheets a second: for every scan that was not where its batch
said, each of the 12 other batches' lists of moved scans was read again, whole (``CACHED_BATCHES`` = 4). Counted here:
how often a list is read, never the time.
"""

from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from pathlib import Path
from typing import Dict, List

import pytest

from ai_correction_seed import LOCAL, READINGS, _pack, _seed
from src.generic import sheet_files
from src.generic.sheet_files import Locations, registry_path, scan_fingerprint, scans_key

OTHERS = 6


def _other_batches(scans: Path, root: Path, taken: Dict[str, Path] = {}, count: int = OTHERS) -> List[Path]:
    """``count`` batches that moved scans of their own out of ``scans``; the last one also those of ``taken`` ({name: where})."""
    lines, batches = [], []
    for number in range(count):
        batch = root / f"OLD{number}"
        moves = batch / ".crator" / "moves"
        moves.mkdir(parents=True)
        away = root / "taken" if number == count - 1 else scans / "Processed_files"
        items = [(str(scans / f"O{number}" / f"{n}.jpg"), f"O{number}/{n}.jpg", "9-9") for n in range(5)]
        if number == count - 1:
            items += [(str(scans / name), name, scan_fingerprint(place)) for name, place in taken.items()]
        header = {"format": 1, "scans": str(scans), "roots": {"p": str(away), "e": str(scans / "Error_files")}, "prefix": None}
        plan = [header] + [{"i": n, "p": path, "k": "p", "r": rel, "s": scan} for n, (path, rel, scan) in enumerate(items)]
        (moves / "plan.jsonl").write_text("".join(json.dumps(item) + "\n" for item in plan), encoding="utf-8")
        (moves / "progress.jsonl").write_text("".join(json.dumps({"i": n, "s": "moved"}) + "\n" for n in range(len(items))), encoding="utf-8")
        lines.append({"key": scans_key(scans), "scans": str(scans), "batch": str(batch), "processed": str(away), "errors": str(scans / "Error_files"), "prefix": None})
        batches.append(batch)
    registry_path().parent.mkdir(parents=True, exist_ok=True)
    registry_path().write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return batches


@pytest.fixture()
def plans_read(monkeypatch):
    """How often each batch's list of moved scans was read from its first line."""
    read: Counter = Counter()
    real = Locations._load_plan

    def load(self, plan, stamp):
        if stamp is not None:
            read[self.output_dir.name] += 1
        return real(self, plan, stamp)

    monkeypatch.setattr(Locations, "_load_plan", load)
    monkeypatch.setattr(sheet_files, "_CACHE", {})
    return read


def _batch(tmp_path: Path, sheets: int) -> Path:
    return _seed(tmp_path, readings=[dict(READINGS[n % 4]) for n in range(sheets)], local=[LOCAL[n % 4] for n in range(sheets)])


def test_scans_at_their_place_ask_no_other_batch(tmp_path, plans_read):
    out = _batch(tmp_path, 24)
    _other_batches(tmp_path / "inputs", tmp_path)
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["notSent"] == 0 and len(manifest["sheets"]) == 24 + 18
    assert not plans_read


def test_scans_that_are_gone_read_each_batchs_list_once(tmp_path, plans_read):
    """Ten of 24 scans gone: each needs the answer of every other batch, whose lists are read once for all of them."""
    out = _batch(tmp_path, 24)
    batches = _other_batches(tmp_path / "inputs", tmp_path)
    for number in range(0, 20, 2):
        (tmp_path / "inputs" / f"S{number}.jpg").unlink()
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["notSent"] == 10
    assert plans_read == {batch.name: 1 for batch in batches}
    assert len(sheet_files._CACHE) <= sheet_files.CACHED_BATCHES <= 4  # let go when the packing has ended


def test_scans_another_batch_moved_are_packed_from_there(tmp_path, plans_read):
    out = _batch(tmp_path, 24)
    taken = {}
    for number in range(5):
        name = f"S{number}.jpg"
        place = tmp_path / "taken" / name
        place.parent.mkdir(exist_ok=True)
        shutil.move(tmp_path / "inputs" / name, place)
        taken[name] = place
    _other_batches(tmp_path / "inputs", tmp_path, taken)
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["notSent"] == 0 and max(plans_read.values()) == 1


# ------------------------------------------------------------------ the answers are the ones they were


def _case(name: str, tmp_path: Path):
    """(the answer of ``find`` for sheet S1 of a batch with six other batches beside it, what it must be)."""
    out = _batch(tmp_path, 3)
    scans = tmp_path / "inputs"
    rows = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    row, place = rows[1], scans / "S1.jpg"
    row["sha256"] = sheet_files._sha256(place)
    asked, expected, taken = row, None, {}
    if name in ("in place", "in place, the list of moves not readable", "in place, no record"):
        expected = (place, row["scan"])
    elif name == "in place, only the path given":
        asked, expected = row["path"], (place, row["scan"])
    elif name in ("touched, the same bytes", "touched, the same bytes, moved by another batch before"):
        os.utime(place, ns=(10**18, 10**18))
        # not known to have left: the file at its place, as it is now; known to have left: proven by its bytes, as it was read
        expected = (place, scan_fingerprint(place) if name == "touched, the same bytes" else row["scan"])
        if name.endswith("before"):
            taken = {"S1.jpg": place}
    elif name == "changed":
        place.write_bytes(place.read_bytes() + b"\0")
        expected = (place, scan_fingerprint(place))
    elif name == "changed, moved by another batch before":  # another scan of that name put there since: never this one
        place.write_bytes(place.read_bytes() + b"\0")
        taken = {"S1.jpg": place}
    elif name == "gone":
        place.unlink()
    elif name in ("moved by another batch", "moved by another batch, the list of moves not readable"):
        there = tmp_path / "taken" / "S1.jpg"
        there.parent.mkdir()
        shutil.move(place, there)
        taken = {"S1.jpg": there}
        expected = (there, row["scan"]) if name == "moved by another batch" else None
    batches = _other_batches(scans, tmp_path, taken)
    if name == "in place, no record":
        (out / ".crator" / "run.json").unlink()
    if name.startswith("changed, moved") or name.endswith("batch before"):
        plan = batches[-1] / ".crator" / "moves" / "plan.jsonl"
        plan.write_text(plan.read_text(encoding="utf-8").replace(scan_fingerprint(place), row["scan"]), encoding="utf-8")
    return out, asked, expected


@pytest.mark.parametrize("kept", [False, True])
@pytest.mark.parametrize("name", [
    "in place", "in place, only the path given", "in place, the list of moves not readable", "in place, no record",
    "touched, the same bytes", "touched, the same bytes, moved by another batch before", "changed",
    "changed, moved by another batch before", "gone", "moved by another batch", "moved by another batch, the list of moves not readable",
])
def test_every_answer_is_the_one_it_was(name, kept, tmp_path, monkeypatch):
    """Passes on 2.8.0 too (without ``every_batch_kept``): the answers did not change, only what is read for them."""
    out, asked, expected = _case(name, tmp_path)
    if name.endswith("not readable"):
        def refused(scans, strict=False):
            raise PermissionError("held by another program")
        monkeypatch.setattr(sheet_files, "registry_lines", refused)
    where = Locations(out)
    if kept:
        if not hasattr(sheet_files, "every_batch_kept"):
            pytest.skip("2.8.0")
        with sheet_files.every_batch_kept():
            assert where.find(asked) == expected
    else:
        assert where.find(asked) == expected


def test_the_record_is_not_read_for_a_sheet_given_with_its_row(tmp_path, monkeypatch):
    """The record (0.9 GB at 2.8 lakh sheets) is only read for a caller that gives a path alone."""
    out, row, expected = _case("in place", tmp_path)
    monkeypatch.setattr(Locations, "_record_fingerprint", lambda self, text: pytest.fail("the record was read"))
    assert Locations(out).find(row) == expected


def test_only_a_few_batches_are_kept_outside_such_work(tmp_path, monkeypatch):
    """The agent runs for weeks: nested work keeps every batch, and the last one to end lets them go."""
    monkeypatch.setattr(sheet_files, "_CACHE", {})
    with sheet_files.every_batch_kept():
        with sheet_files.every_batch_kept():
            for number in range(9):
                sheet_files.locations(tmp_path / f"B{number}")
        assert len(sheet_files._CACHE) == 9
    assert len(sheet_files._CACHE) == sheet_files.CACHED_BATCHES
    sheet_files.locations(tmp_path / "B99")
    assert len(sheet_files._CACHE) == sheet_files.CACHED_BATCHES


# ------------------------------------------------------------------ most scans are not there: said, not ground through


def test_a_batch_whose_scans_are_not_there_stops_before_the_first_sheet(tmp_path, capfd):
    from src.generic import ai_batch

    out = _batch(tmp_path, 30)
    shutil.move(tmp_path / "inputs", tmp_path / "away")
    with pytest.raises(ai_batch.ScansMissing) as stopped:
        _pack(out, tmp_path / "batch")
    words = str(stopped.value)
    assert "30 of 30 sheets looked at were not found" in words and str(tmp_path / "inputs") in words and "Try again" in words
    said = capfd.readouterr().out
    assert "CRATOR_PACKING error=The scans are not where they should be" in said and "CRATOR_CONTACT_PROGRESS" not in said
    assert not (tmp_path / "batch" / ai_batch.MANIFEST_FILE).exists()
    shutil.move(tmp_path / "away", tmp_path / "inputs")  # put back, Try again
    assert _pack(out, tmp_path / "batch")["notSent"] == 0


def test_the_folder_named_is_where_the_batchs_own_move_put_the_scans(tmp_path):
    from src.generic import ai_batch

    out = _batch(tmp_path, 20)
    rows = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    moves = out / ".crator" / "moves"
    moves.mkdir()
    processed = tmp_path / "inputs" / "Processed_files"
    plan = [{"format": 1, "roots": {"p": str(processed), "e": str(tmp_path / "inputs" / "Error_files")}}]
    plan += [{"i": row["i"], "p": row["path"], "k": "p", "r": f"DBDL001/{row['file']}", "s": row["scan"]} for row in rows]
    (moves / "plan.jsonl").write_text("".join(json.dumps(item) + "\n" for item in plan), encoding="utf-8")
    (moves / "progress.jsonl").write_text("".join(json.dumps({"i": row["i"], "s": "moved"}) + "\n" for row in rows), encoding="utf-8")
    for row in rows:
        Path(row["path"]).unlink()
    with pytest.raises(ai_batch.ScansMissing, match="CRATOR looked in ") as stopped:
        _pack(out, tmp_path / "batch")
    assert f"CRATOR looked in {processed / 'DBDL001'}." in str(stopped.value)


@pytest.mark.parametrize("sheets, gone", [(30, 15), (19, 19), (4, 3)])
def test_fewer_missing_scans_or_a_small_batch_are_packed_without_them(sheets, gone, tmp_path, capfd):
    """Half of them, or a batch of a few sheets: as before, with the reason in the log and its count."""
    out = _batch(tmp_path, sheets)
    for number in range(gone):
        (tmp_path / "inputs" / f"S{number}.jpg").unlink()
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["notSent"] == gone and manifest["total"] == sheets
    assert sum("part" in entry for key, entry in manifest["sheets"].items() if not key.endswith("c")) == sheets - gone
    windows = sum("part" not in entry for key, entry in manifest["sheets"].items() if key.endswith("c"))
    assert f"CRATOR_PACKING notPackedInAll={gone + windows} reason=The scan of this sheet is not available" in capfd.readouterr().out


def test_a_drive_that_goes_away_while_packing_stops_it_and_what_is_packed_is_kept(tmp_path, monkeypatch):
    from src.generic import ai_batch

    monkeypatch.setattr(ai_batch, "SCANS_LOOKED_AT", 10)
    out = _batch(tmp_path, 60)
    real, packed = ai_batch._BoxRequests.build, []

    def build(self, item):
        if len(packed) == 20 and (tmp_path / "inputs").exists():
            shutil.move(tmp_path / "inputs", tmp_path / "away")
        packed.append(1)
        return real(self, item)

    monkeypatch.setattr(ai_batch._BoxRequests, "build", build)
    with pytest.raises(ai_batch.ScansMissing):
        _pack(out, tmp_path / "batch")
    assert 20 < len(packed) < 40
    with pytest.raises(ai_batch.ScansMissing):  # Try again too soon: nothing packed is lost by it
        _pack(out, tmp_path / "batch")
    shutil.move(tmp_path / "away", tmp_path / "inputs")
    before = len(packed)
    manifest = _pack(out, tmp_path / "batch")
    assert manifest["notSent"] == 0 and len(packed) - before == 40
    monkeypatch.undo()
    assert {k: v for k, v in manifest["sheets"].items()}.keys() == _pack(out, tmp_path / "again")["sheets"].keys()


def test_one_folder_of_many_missing_never_stops_the_packing(tmp_path, monkeypatch):
    """A long row of missing scans (one folder was removed) is looked at, and the rest of the batch is there."""
    from src.generic import ai_batch

    monkeypatch.setattr(ai_batch, "SCANS_LOOKED_AT", 10)
    out = _batch(tmp_path, 60)
    for number in range(10, 35):
        (tmp_path / "inputs" / f"S{number}.jpg").unlink()
    assert _pack(out, tmp_path / "batch")["notSent"] == 25
