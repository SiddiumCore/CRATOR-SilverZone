"""Move now and Try again on a batch read by an older CRATOR (2.3.3 and earlier; review of 15 November 2026).

The owner's PC holds many batches read by 2.3.3 and older; Results offers Move now for each. A record of 2.2.0 to 2.3.3
holds, for every sheet, its path, rel, file, folder, status, "sha256" (the bytes as read; "" when the file could not
be opened) and "scan" (its size and time as read; missing when the file could not be looked at) - the proof the move
and the resolver rely on. The rule: no scan is moved, and no new place is shown for a sheet, without proof that the file
is that sheet's scan; a sheet whose record holds neither stays where it is, with the reason, and a batch whose record
holds no proof at all is not offered Move now and is refused it, with what to do (process it again)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from src.generic import scan_moves
from src.generic.scan_moves import Mover
from src.generic.sheet_files import Locations, batch_scans_found
from tests.test_moved_scans_readers import ORIGIN, _bundles, _moved, _session, _start, _wait_done, client  # noqa: F401  (fixture)
from tests.test_scan_moves import Batch, check_one_place, sha

# The keys of a sheet's line in a record of 2.3.3, in order (launch's E2, 15 November 2026).
LINE_KEYS_2_3_3 = ["i", "file", "rel", "path", "folder", "sha256", "scan", "status", "issues", "values", "raw", "stats",
                   "zones", "light", "M", "size", "ai"]


def as_2_3_3(batch: Batch) -> None:
    """The batch's record as 2.3.3 wrote it: its lines' keys in that order, run.json without runId or resultCount."""
    with (batch.output / ".crator" / "sheets.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
        for row in batch.rows:
            line = {key: row.get(key, {} if key in ("values", "raw", "stats", "zones", "ai") else []) for key in LINE_KEYS_2_3_3}
            line["M"], line["size"] = None, [1133, 1600]
            handle.write(json.dumps(line) + "\n")


def strip(batch: Batch, numbers, keys=("scan", "sha256")) -> None:
    """Lines of the record without these keys (a sheet whose file could not be looked at when it was read)."""
    path = batch.output / ".crator" / "sheets.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if row["i"] in numbers:
            for key in keys:
                row.pop(key, None)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8", newline="\n")


def test_a_record_as_2_3_3_wrote_it_moves_every_scan_on_its_proof_and_every_reader_finds_its_bytes(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": ("error" if n == 3 else "ok") for n in range(6)})
    as_2_3_3(batch)
    batch.request()
    state = batch.move()
    assert state["state"] == "done" and state["moved"] == {"processed": 5, "errors": 1} and state["left"] == 0, state
    check_one_place(batch)
    assert batch_scans_found(batch.output)
    where = Locations(batch.output)
    for row in batch.rows:  # the Results picture passes the record line; reading again may pass the path only
        assert sha(where.locate(row).read_bytes()) == row["sha256"]
        assert sha(where.locate(row["path"]).read_bytes()) == row["sha256"]


def test_a_sheet_whose_record_holds_no_proof_is_never_moved_on_its_name(tmp_path):
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": ("error" if n == 1 else "ok") for n in range(6)})
    as_2_3_3(batch)
    strip(batch, {0, 1})  # neither its size and time nor its bytes: nothing proves which file it was
    strip(batch, {2}, keys=("scan",))  # its bytes only: they decide
    strip(batch, {3}, keys=("sha256",))  # its size and time only: they decide (as for every rename on one drive)
    (Path(batch.rows[0]["path"])).write_bytes(b"another scan put there since" * 40)  # same name, other file
    batch.request()
    state = batch.move()
    assert state["state"] == "done", state
    assert state["moved"] == {"processed": 4, "errors": 0}, state
    assert state["keptReasons"] == {scan_moves.NO_PROOF: 2} and not state.get("retryable"), state
    for row in batch.rows[:2]:
        assert Path(row["path"]).is_file()  # stays where it was read
        assert Locations(batch.output).moved_to(row) is None
    assert Path(batch.rows[0]["path"]).read_bytes() != batch.data[batch.rows[0]["rel"]]  # the other file stayed too
    for row in batch.rows[2:]:
        assert not Path(row["path"]).exists() and Locations(batch.output).locate(row).parent.parent.name == "Processed_files"


def test_a_plan_made_before_this_rule_never_moves_a_line_without_proof(tmp_path):
    """A move planned by the code before (its line for such a sheet has a place but neither "s" nor "h"), tried again
    now: that sheet stays, with the reason; the rest moves."""
    batch = Batch(tmp_path, {f"EBDL002/{n:04d}.jpg": "ok" for n in range(3)})
    batch.request()
    mover = Mover(batch.output)
    mover.state = scan_moves.read_state(batch.output)
    assert mover._make_plan(batch.scans) is None
    plan = scan_moves.moves_folder(batch.output) / "plan.jsonl"
    lines = [json.loads(line) for line in plan.read_text(encoding="utf-8").splitlines()]
    lines[1].update(s="", h="")  # sheet 0, as the plan of a record without proof was made before
    plan.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8", newline="\n")
    state = batch.move()
    assert state["moved"] == {"processed": 2, "errors": 0} and state["keptReasons"] == {scan_moves.NO_PROOF: 1}, state
    assert Path(batch.rows[0]["path"]).is_file()


def test_a_run_asked_without_bundle_layout_moves_nothing_after_it_and_move_now_moves_it(client, tmp_path):
    """Only through the API (the screen always names batches after their bundles): such a run moves nothing after it,
    with the switch on; Results' Move now moves its scans like any batch's, on the same proof."""
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    session = _session(client)
    response = _start(client, session, scans, tmp_path / "Plain", bundleLayout="false", moveScans="true")
    assert response.status_code == 200, response.text
    assert _wait_done(client, session)["state"] == "done"
    run = response.json()["runDir"]
    answer = client.get("/api/runs/moves", params={"dir": run}).json()
    assert answer["moves"] is None and answer["canMove"] is True and answer["noMove"] is None, answer
    assert sorted(os.listdir(scans / "EBDL002")) == ["a.jpeg", "b.jpeg"]
    started = client.post("/api/runs/moves/retry", json={"dir": run}, headers=ORIGIN)
    assert started.status_code == 200, started.text
    assert _moved(client, run)["state"] == "done"
    assert sorted(os.listdir(scans / "Processed_files" / "EBDL002")) == ["a.jpeg", "b.jpeg"]
    for i in (0, 1):
        assert client.get("/api/runs/sheet/image", params={"dir": run, "i": i, "w": 300}).status_code == 200


def test_a_record_with_no_proof_at_all_is_not_offered_move_now_and_is_refused_it(client, tmp_path):
    scans = _bundles(tmp_path / "Scans", {"EBDL002": ["a.jpeg", "b.jpeg"]})
    session = _session(client)
    response = _start(client, session, scans, tmp_path / "Output")  # the switch off
    assert _wait_done(client, session)["state"] == "done"
    run = response.json()["runDir"]
    record = Path(run) / ".crator" / "sheets.jsonl"
    rows = [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines() if line.strip()]
    record.write_text("".join(json.dumps({k: v for k, v in row.items() if k not in ("scan", "sha256")}) + "\n" for row in rows),
                      encoding="utf-8", newline="\n")
    answer = client.get("/api/runs/moves", params={"dir": run}).json()
    assert answer["moves"] is None and answer["canMove"] is False, answer
    assert answer["noMove"] == scan_moves.OLD_RECORD and "process the batch again" in answer["noMove"]
    refused = client.post("/api/runs/moves/retry", json={"dir": run}, headers=ORIGIN)
    assert refused.status_code == 400 and refused.json()["detail"] == scan_moves.OLD_RECORD
    assert sorted(os.listdir(scans / "EBDL002")) == ["a.jpeg", "b.jpeg"] and scan_moves.read_state(Path(run)) is None
    # The pictures are still shown where the sheets were read, as before any move.
    for row in rows:
        assert client.get("/api/runs/sheet/image", params={"dir": run, "i": row["i"], "w": 300}).status_code == 200
