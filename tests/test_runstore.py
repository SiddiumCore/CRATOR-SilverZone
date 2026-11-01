"""Run record layers: cached base layer, overlay isolation, handwriting matching."""

import json
import os
import time
from pathlib import Path

from src.generic import runstore
from src.generic.fields import normalize_crator


def _make_run(tmp_path: Path, sheet_paths):
    folder = tmp_path / "out" / ".crator"
    (folder / "template").mkdir(parents=True)
    (folder / "run.json").write_text(json.dumps({"total": len(sheet_paths)}), encoding="utf-8")
    roll = {"id": "roll", "kind": "id", "role": "identity", "rows": 10, "cols": 3, "origin": [10, 10], "bubble": [20, 20], "gap": [30, 30]}
    template = {"crator": normalize_crator({"fields": [roll], "zones": []}, [1000, 1400])}
    (folder / "template" / "template.json").write_text(json.dumps(template), encoding="utf-8")
    with (folder / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index, path in enumerate(sheet_paths, start=1):
            row = {
                "i": index,
                "file": Path(path).name,
                "rel": Path(path).name,
                "path": str(path),
                "status": "ok",
                "issues": [],
                "values": {"Q1": "A", "Name": "", "roll": str(index)},
                "stats": {"Q1": [1, 40, False]},
            }
            handle.write(json.dumps(row) + "\n")
    return tmp_path / "out"


def test_load_run_returns_independent_copies(tmp_path):
    out = _make_run(tmp_path, [tmp_path / "a.jpg", tmp_path / "b.jpg"])
    _summary, first = runstore.load_run(out)
    first[0]["values"]["Q1"] = "Z"
    first[0]["issues"].append({"col": "Q1", "code": "multi"})
    first[0]["status"] = "error"
    _summary, second = runstore.load_run(out)
    assert second[0]["values"]["Q1"] == "A"
    assert second[0]["issues"] == []
    assert second[0]["status"] == "ok"


def test_cache_refreshes_when_layers_change(tmp_path):
    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["values"]["Name"] == ""
    time.sleep(0.01)
    runstore.write_handwriting_results(out, [{"path": str(tmp_path / "a.jpg"), "values": {"Name": "ASHA"}}])
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["values"]["Name"] == "ASHA"


def test_handwriting_matches_differently_spelled_paths(tmp_path):
    sheet = tmp_path / "Scans" / "a.jpg"
    sheet.parent.mkdir()
    sheet.write_bytes(b"x")
    out = _make_run(tmp_path, [sheet])
    # Same file, different spelling (relative segment + case on Windows).
    spelled = str(tmp_path / "Scans" / ".." / "Scans" / "a.jpg")
    if os.name == "nt":
        spelled = spelled.upper()
    runstore.write_handwriting_results(out, [{"path": spelled, "values": {"Name": "RAVI"}, "uncertain": ["Name"]}])
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["values"]["Name"] == "RAVI"
    assert any(item["code"] == "icr_low" for item in sheets[0]["issues"])
    assert sheets[0]["status"] == "review"


def test_crossed_flags_keep_the_readers_order(tmp_path):
    # A set's order depends on the process's string hashing: the packaged app and the source wrote the same
    # batch's Review Notes in different orders (2.3.0 pre-signing check, MBDL001).
    out = _make_run(tmp_path, [tmp_path / "a.jpg"])
    columns = ["Zeta", "Name", "Mid", "Alpha", "Kappa", "Beta"]
    record = out / ".crator" / "sheets.jsonl"
    row = json.loads(record.read_text(encoding="utf-8"))
    row["values"].update({column: "" for column in columns})
    record.write_text(json.dumps(row) + "\n", encoding="utf-8")
    runstore.write_handwriting_results(out, [{
        "path": str(tmp_path / "a.jpg"), "values": {column: "x" for column in columns},
        "uncertain": ["Mid", "Beta"], "crossed": columns + ["Name"],
    }])
    _summary, sheets = runstore.load_run(out)
    issues = [(item["col"], item["code"]) for item in sheets[0]["issues"] if item["code"] in ("icr_low", "hw_crossed")]
    assert issues == [(column, "hw_crossed") for column in columns]  # once each; a crossed box is not also unclear


def test_edit_overlays_and_audit(tmp_path):
    out = _make_run(tmp_path, [tmp_path / "a.jpg", tmp_path / "b.jpg"])
    updated = runstore.save_edit(out, "a.jpg", values={"Q1": "C"})
    assert updated["values"]["Q1"] == "C"
    assert updated["edited"] == ["Q1"]
    _summary, sheets = runstore.load_run(out)
    assert sheets[0]["values"]["Q1"] == "C"
    assert sheets[1]["values"]["Q1"] == "A"
    audit = (out / ".crator" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(audit[-1])["to"] == "C"


def test_duplicate_identity_flagged_and_cleared_by_edit(tmp_path):
    out = _make_run(tmp_path, [tmp_path / "a.jpg", tmp_path / "b.jpg"])
    runstore.save_edit(out, "b.jpg", values={"roll": "1"})
    _summary, sheets = runstore.load_run(out)
    assert all(any(item["code"] == "duplicate" for item in sheet["issues"]) for sheet in sheets)
    runstore.save_edit(out, "b.jpg", values={"roll": "2"})
    _summary, sheets = runstore.load_run(out)
    assert not any(item["code"] == "duplicate" for sheet in sheets for item in sheet["issues"])
