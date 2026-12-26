"""Scans on a network folder or a drive that goes away (ADR-074, 26 December 2026: a batch's 2.8 lakh scans were taken to
several places, a network drive among them, and links to them put at their places).

A scan that cannot be REACHED is not a scan that is not THERE: the packing waits for it, then stops with words, and never
leaves its sheets out. And an answer that was paid for is never thrown away because the scan is out of reach when it comes.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List

import pytest

from ai_correction_seed import LOCAL, READINGS, _pack, _seed
from src.generic import ai_batch, runstore
from test_ai_batch import ORIGIN, FakeGoogle, _open, _until, client, google, now_requests  # noqa: F401  (fixtures)
from test_ai_correction_values import CONTACT_ANSWERS, NO, YES, VALUE_COLUMNS, _csv, _seed_values, details, pack_worker  # noqa: F401
from test_packing_goes_on import _same, built  # noqa: F401  (built: the requests made)

WINDOWS = pytest.mark.skipif(os.name != "nt", reason="Windows says which drive is away")
NO_SHARE = r"\\127.0.0.1\crator-test-no-such-share\scans"  # this computer: Windows says "The network name cannot be found"


@pytest.fixture(autouse=True)
def small_and_quick(monkeypatch):
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "4")
    monkeypatch.setattr(ai_batch, "REACH_FOR", 0.2, raising=False)
    monkeypatch.setattr(ai_batch, "REACH_PAUSES", (0.01, 0.05), raising=False)
    if hasattr(ai_batch, "_telling"):
        monkeypatch.setattr(ai_batch._telling, "__defaults__", (0.0,))  # everything it says, not once a second


def _moved(tmp_path: Path, sheets: int = 24, away: range = range(0), root: str = "") -> Path:
    """A batch whose scans were moved to Processed_files; those of ``away`` to ``root``."""
    out = _seed(tmp_path, readings=[dict(READINGS[n % 4]) for n in range(sheets)], local=[LOCAL[n % 4] for n in range(sheets)])
    rows = [json.loads(line) for line in (out / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    moves, processed = out / ".crator" / "moves", tmp_path / "inputs" / "Processed_files"
    moves.mkdir()
    processed.mkdir()
    (tmp_path / "taken").mkdir()
    plan: List[Dict[str, Any]] = [{"format": 1, "roots": {"p": str(processed), "e": root or str(tmp_path / "inputs" / "Error_files")}}]
    for row in rows:
        gone = row["i"] in away
        shutil.move(row["path"], (tmp_path / "taken" if gone else processed) / row["file"])
        plan.append({"i": row["i"], "p": row["path"], "k": "e" if gone else "p", "r": row["file"], "s": row["scan"]})
    (moves / "plan.jsonl").write_text("".join(json.dumps(item) + "\n" for item in plan), encoding="utf-8")
    (moves / "progress.jsonl").write_text("".join(json.dumps({"i": row["i"], "s": "moved"}) + "\n" for row in rows), encoding="utf-8")
    return out


def _connect(out: Path, root: Path) -> None:
    """The place of the scans that were away is there now."""
    plan = out / ".crator" / "moves" / "plan.jsonl"
    lines = plan.read_text(encoding="utf-8").splitlines()
    header = json.loads(lines[0])
    header["roots"]["e"] = str(root)
    plan.write_text("\n".join([json.dumps(header), *lines[1:]]) + "\n", encoding="utf-8")


@pytest.fixture()
def share(monkeypatch):
    """A folder that can be away: ``share["away"]`` is how many more looks at a file in it Windows answers with "The
    specified network name is no longer available"."""
    state: Dict[str, Any] = {"folder": None, "away": 0}
    real = os.stat

    def stat(path, *args, **kwargs):
        if state["folder"] is not None and state["away"] > 0 and str(path).startswith(str(state["folder"]) + os.sep):
            state["away"] -= 1
            raise OSError(22, "The specified network name is no longer available", str(path), 64)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "stat", stat)
    return state


# ------------------------------------------------------------------ links are the scans they lead to


@pytest.mark.parametrize("kind", ["hard", "symbolic"])
def test_links_at_the_scans_places_are_packed_as_the_scans(kind, tmp_path):
    out = _moved(tmp_path)
    _pack(out, tmp_path / "whole")
    processed, elsewhere = tmp_path / "inputs" / "Processed_files", tmp_path / "Drive" / "Computer 1"
    elsewhere.mkdir(parents=True)
    for scan in list(processed.glob("*.jpg")):
        shutil.move(scan, elsewhere / scan.name)
        try:
            (os.link if kind == "hard" else os.symlink)(elsewhere / scan.name, scan)
        except OSError as error:
            pytest.skip(f"links are not allowed here: {error}")
    assert _pack(out, tmp_path / "batch")["notSent"] == 0
    _same(tmp_path / "batch", tmp_path / "whole")


# ------------------------------------------------------------------ the packing


@WINDOWS
def test_a_quarter_of_the_scans_out_of_reach_stops_with_words_and_goes_on(tmp_path, capfd):
    """Fewer than half: packed without them, they would have been left out of the batch, thousands of them."""
    out = _moved(tmp_path, away=range(16, 22), root=NO_SHARE)
    for _attempt in range(2):  # Try again too soon loses nothing of what is packed
        with pytest.raises(ai_batch.ScansMissing) as stopped:
            _pack(out, tmp_path / "batch")
        words = str(stopped.value)
        assert f"The scans in {NO_SHARE} cannot be reached (" in words and "Try again" in words and "is kept" in words
    said = capfd.readouterr().out
    assert "CRATOR_PACKING error=The scans in" in said and f"CRATOR_PACKING message=Waiting for the scans in {NO_SHARE}" in said
    assert not (tmp_path / "batch" / ai_batch.MANIFEST_FILE).exists()
    _connect(out, tmp_path / "taken")
    assert _pack(out, tmp_path / "batch")["notSent"] == 0
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


@WINDOWS
def test_out_of_reach_while_packing_or_going_on_loses_nothing_packed(tmp_path, built, share, monkeypatch):
    """The network goes away after 16 sheets, and is still away at the first Try again."""
    out = _moved(tmp_path, away=range(16, 24), root=str(tmp_path / "taken"))
    real = ai_batch._BoxRequests.build

    def build(self, item):
        if len(built) == 16:
            share.update(folder=tmp_path / "taken", away=10**9)
        return real(self, item)

    monkeypatch.setattr(ai_batch._BoxRequests, "build", build)
    with pytest.raises(ai_batch.ScansMissing, match="no longer available"):
        _pack(out, tmp_path / "batch")
    record = (tmp_path / "batch" / "packed.jsonl").read_bytes()
    assert record.count(b"\n") == 1 + 16
    with pytest.raises(ai_batch.ScansMissing, match="no longer available"):
        _pack(out, tmp_path / "batch")
    assert (tmp_path / "batch" / "packed.jsonl").read_bytes() == record
    share.update(away=0)
    built.clear()
    monkeypatch.setattr(ai_batch._BoxRequests, "build", real)
    assert _pack(out, tmp_path / "batch")["notSent"] == 0 and len(built) == (24 - 16) + 18
    _pack(out, tmp_path / "whole")
    _same(tmp_path / "batch", tmp_path / "whole")


@WINDOWS
@pytest.mark.parametrize("sheets_first", [0, 6])
def test_away_for_a_moment_is_waited_for(sheets_first, tmp_path, built, share, monkeypatch, capfd):
    """Before the first sheet, and between two sheets: then the message of the wait ends with it."""
    monkeypatch.setattr(ai_batch, "REACH_FOR", 30.0)
    out = _moved(tmp_path, away=range(4, 24), root=str(tmp_path / "taken"))
    _pack(out, tmp_path / "whole")
    built.clear()
    real = ai_batch._BoxRequests.build

    def build(self, item):
        if len(built) == sheets_first and share["folder"] is None:
            share.update(folder=tmp_path / "taken", away=9)
        return real(self, item)

    monkeypatch.setattr(ai_batch._BoxRequests, "build", build)
    if not sheets_first:
        share.update(folder=tmp_path / "taken", away=9)
    capfd.readouterr()
    assert _pack(out, tmp_path / "batch")["notSent"] == 0 and share["away"] == 0
    said = capfd.readouterr().out.splitlines()
    waited = [number for number, line in enumerate(said) if "message=Waiting for the scans in" in line]
    assert waited and "CRATOR_PACKING message=" in said[waited[-1]:]
    if sheets_first:
        assert said[waited[-1]:].index("CRATOR_PACKING message=") < len(said) - waited[-1] - 3  # before the last sheets, not at the end
    _same(tmp_path / "batch", tmp_path / "whole")


def test_a_connection_lost_half_way_through_a_scan_never_packs_half_a_page(tmp_path, monkeypatch):
    """OpenCV makes a page that is grey from there on of a file cut short, without an error."""
    out = _moved(tmp_path)
    _pack(out, tmp_path / "whole")
    real, lost = Path.read_bytes, []

    def read(self):
        if self.suffix == ".jpg" and self.name in ("S1.jpg", "S5.jpg") and self.name not in lost:
            lost.append(self.name)
            raise OSError(22, "The specified network name is no longer available", str(self), 64)
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", read)
    assert _pack(out, tmp_path / "batch")["notSent"] == 0 and lost == ["S1.jpg", "S5.jpg"]
    monkeypatch.undo()
    monkeypatch.setenv("CRATOR_AI_BATCH_PART_SHEETS", "4")
    _same(tmp_path / "batch", tmp_path / "whole")


def test_a_scan_that_is_not_there_is_left_out_at_once(tmp_path, monkeypatch):
    """Not found is not out of reach: nothing is waited for."""
    monkeypatch.setattr(ai_batch.time, "sleep", lambda seconds: pytest.fail("it waited"))
    out = _moved(tmp_path)
    (tmp_path / "inputs" / "Processed_files" / "S2.jpg").unlink()
    assert _pack(out, tmp_path / "batch")["notSent"] == 1


# ------------------------------------------------------------------ the answers


VERDICT = ({"state": "marked", "kind": "written", "fields": ["name"]}, [])


def _answers(manifest: Dict[str, Any]) -> Dict[str, Any]:
    return {key: (VERDICT if entry.get("kind") == "correction" else ({name: "ANSWER" for name in entry["asked"]}, []))
            for key, entry in manifest["sheets"].items() if entry.get("part")}


def _readings(out: Path) -> Dict[str, Any]:
    return {row["rel"]: row for row in (json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines())}


@pytest.mark.parametrize("away", ["moved away", "out of reach"])
def test_answers_are_laid_while_the_scans_are_away(away, tmp_path, share, caplog, monkeypatch):
    """They were counted as skipped, and paid for. A sheet verified, in error or corrected meanwhile keeps what it has.
    A folder out of reach is looked at once a minute, not for each of 2.8 lakh answers: a look can take Windows seconds."""
    monkeypatch.setattr(ai_batch, "REACH_FOR", 60.0)
    out = _moved(tmp_path, 8)
    manifest = _pack(out, tmp_path / "batch")
    runstore.save_edit(out, "S0.jpg", verified=True)
    runstore.save_edit(out, "S4.jpg", {"Parent_Name": "TELMAR"})
    if away == "moved away":
        shutil.move(tmp_path / "inputs" / "Processed_files", tmp_path / "cut and pasted")
    else:
        share.update(folder=tmp_path / "inputs" / "Processed_files", away=10**9)
    with caplog.at_level("INFO"):
        counts = ai_batch.merge_answers(out, manifest, _answers(manifest))
    assert (counts["sheets"], counts["checks"], counts["skipped"], counts["scanAway"]) == (7, 5, 2, 12)
    assert away == "moved away" and share["away"] == 0 or 0 < 10**9 - share["away"] <= 6
    assert sum("whose scan is not found or not reached" in record.getMessage() for record in caplog.records) == 1
    rows = _readings(out)
    assert rows["S0.jpg"]["values"]["Parent_Name"] != "ANSWER" and "aiCorrection" not in rows["S0.jpg"]
    assert rows["S4.jpg"]["values"]["Parent_Name"] != "ANSWER" and rows["S4.jpg"]["values"]["Email_ID"] == "ANSWER"
    assert rows["S1.jpg"]["values"]["Parent_Name"] == "ANSWER" and rows["S1.jpg"]["aiCorrection"]["state"] == "marked"
    # the corrected values (ADR-068), the third kind of answer
    values = {**manifest, "sheets": {"s1v": {**{k: v for k, v in manifest["sheets"]["s1c"].items() if k != "part"}, "kind": "correction-values", "part": 9}}}
    counts = ai_batch.merge_answers(out, values, {"s1v": ({"values": {"name": "ORVEN KESTRAL"}, "unclear": [], "found": 1}, [])})
    assert counts["valueSheets"] == 1 and counts["scanAway"] == 1
    assert _readings(out)["S1.jpg"]["aiCorrection"]["values"] == {"name": "ORVEN KESTRAL"}


def test_another_scan_or_a_row_read_again_is_still_left_out(tmp_path):
    out = _moved(tmp_path, 6)
    manifest = _pack(out, tmp_path / "batch")
    processed = tmp_path / "inputs" / "Processed_files"
    (processed / "S0.jpg").write_bytes((processed / "S0.jpg").read_bytes() + b"\0")  # another scan at the sheet's place
    path = out / ".crator" / "sheets.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    rows[1]["scan"] = "1-2"  # the sheet was read again from another scan, and that one is away
    del rows[2]["scan"]  # nothing says which scan the row was read from
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    for name in ("S1.jpg", "S2.jpg", "S3.jpg"):
        (processed / name).unlink()
    counts = ai_batch.merge_answers(out, manifest, {f"s{n}": ({"Parent_Name": "ANSWER"}, []) for n in range(6)})
    assert counts["sheets"] == 3 and counts["skipped"] == 3 and counts["scanAway"] == 1
    assert [key for key, value in sorted(counts["byKey"].items()) if value == -1] == ["s0", "s1", "s2"]


def test_an_answer_for_a_scan_changed_before_the_packing_is_left_out_once_it_is_gone(tmp_path):
    """Packed from the file as it was then, not from the scan the row was read from: the row does not vouch for it."""
    out = _moved(tmp_path, 4)
    scan = tmp_path / "inputs" / "Processed_files" / "S2.jpg"
    scan.write_bytes(scan.read_bytes() + b"\0")
    manifest = _pack(out, tmp_path / "batch")
    if "part" not in manifest["sheets"]["s2"]:
        pytest.skip("this page cannot be straightened again")
    scan.unlink()
    counts = ai_batch.merge_answers(out, manifest, {"s2": ({"Parent_Name": "ANSWER"}, [])})
    assert counts["skipped"] == 1 and "scanAway" not in counts


def test_every_step_after_the_packing_goes_on_without_the_scans(client, tmp_path, google, now_requests, pack_worker):  # noqa: F811
    """The scans go away as soon as the batch is packed: the answers, the second round (the corrected values, made from the
    packed requests) and the sheets Google failed (read at once, from the packed requests) all need no scan. Each request
    goes to Google once."""
    out = _seed_values(tmp_path)
    run = _open(client, out)
    google.answers = {"s0c": YES, "s1c": NO, "s3c": dict(YES, kind="filled"), "s0v": details(name=("ORVEN KESTRAL", True)),
                      "s3v": details(**{"class": ("8", True)}), **CONTACT_ANSWERS}
    google.fail = ["s2"]
    now_requests[1]["all"] = {"parent_name": "TELMAR"}
    assert client.post("/api/runs/ai-batch", json={"dir": run, "formats": ["csv"]}, headers=ORIGIN).status_code == 200
    _until(client, run, ("waiting",), check=True)
    for scan in (tmp_path / "inputs").glob("*.jpg"):
        scan.unlink()
    google.finished = True
    result = _until(client, run, ("done",), check=True)["result"]
    assert (result["sheets"], result["checks"], result["valueSheets"], result["skipped"], result["failed"]) == (4, 3, 2, 0, 0)
    assert sorted(google.keys_seen) == ["s0", "s0c", "s0v", "s1", "s1c", "s2", "s3", "s3c", "s3v"] and len(now_requests[0]) == 1
    rows = {row["File"]: row for row in _csv(out)}
    assert [rows["S0.jpg"][column] for column in VALUE_COLUMNS] == ["ORVEN KESTRAL", ""] and rows["S2.jpg"]["Parent_Name"] == "TELMAR"
