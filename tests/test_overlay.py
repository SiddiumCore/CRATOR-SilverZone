"""The sheets one at a time (src/generic/overlay.py, ADR-056) against runstore.load_run, the oracle: every key of every
sheet and the summary, on records with both readings, handwriting read in full, part-way or not at all, corrections,
verified sheets, duplicate identity values, "Same on every sheet" values, error sheets and printed details."""

import json
import random
from pathlib import Path

import pytest

from src.generic import overlay, runstore
from src.generic.assemble import issue
from src.generic.fields import normalize_crator

PAGE = [1000, 1400]
ROLL = {"id": "roll", "kind": "id", "role": "identity", "rows": 10, "cols": 3, "origin": [10, 10], "bubble": [20, 20], "gap": [30, 30]}
ZONES = [
    {"id": "date", "kind": "icr", "name": "Date", "boxes": 8, "charset": "digits", "format": "date-dmy", "rect": [100, 900, 400, 50], "same": True},
    {"id": "z_contact", "kind": "handwriting", "name": "Contact", "engine": "local", "rect": [0, 1100, 1000, 120],
     "outputs": [{"name": "Mobile", "rect": [10, 1110, 400, 50]}, {"name": "Email", "rect": [420, 1110, 500, 50]}]},
    {"id": "z_school", "kind": "handwriting", "name": "School", "engine": "local", "rect": [0, 100, 1000, 70], "flagUnclear": False},
    {"id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "local", "printed": True, "rect": [0, 180, 1000, 180],
     "outputs": [{"name": "Participant_Name_Printed", "rect": [10, 218, 600, 60]}, {"name": "Section_Printed", "rect": [140, 294, 100, 58]}]},
]
# A batch read before ADR-064 keeps its printed-details zone as that version compiled it (its run snapshot is raw):
# its printed values are columns of the batch, its check's answer is in its handwriting rows.
OLD_PRINTED = {"id": "z_printed", "kind": "handwriting", "name": "Printed details", "rect": [0, 180, 1000, 180], "required": False,
               "engine": "local", "charset": "text", "printed": True,
               "outputs": [{"name": "Participant_Name_Printed", "hint": "", "rect": [10, 218, 600, 60]},
                           {"name": "Section_Printed", "hint": "", "rect": [140, 294, 100, 58]}]}
WORDS = ["MAPLE", "RIVER", "STONE", "CLOUD", "?", "", "LEAF*", "1"]


def make_record(tmp_path: Path, count: int, seed: int, handwriting: str = "part", spelled: bool = False, under: str = "") -> Path:
    rng = random.Random(seed)
    out = tmp_path / under / f"out{seed}{handwriting}"
    folder = out / ".crator"
    (folder / "template").mkdir(parents=True)
    meta = normalize_crator({"fields": [ROLL], "zones": ZONES}, PAGE)
    meta["zones"] = [OLD_PRINTED if zone["id"] == "z_printed" else zone for zone in meta["zones"]]  # as read before ADR-064
    (folder / "template" / "template.json").write_text(json.dumps({"crator": meta}), encoding="utf-8")
    columns = ["Q1", "Q2", "roll", "Date", "Mobile", "Email", "School", "Participant_Name_Printed", "Section_Printed"]
    (folder / "run.json").write_text(json.dumps({"columns": columns, "counts": {"total": count}, "intelligenceColumns": ["Q1", "Q2"],
                                                 "intelligenceOn": bool(seed % 2), "templateName": "Synthetic"}), encoding="utf-8")
    hw_rows, edits = [], {}
    with (folder / "sheets.jsonl").open("w", encoding="utf-8") as handle:
        for index in range(count):
            path = tmp_path / "scans" / f"S{index:04d}.jpg"
            status = rng.choice(["ok", "ok", "review", "error"])
            values = {"Q1": rng.choice("ABCD"), "Q2": rng.choice(["A", "B", "AB", ""]), "roll": rng.choice(["101", "102", "103", "1?4", str(200 + index)]),
                      "Date": rng.choice(["12112026", "12112026", "12112026", "13112026", "1?112026", ""]), "Mobile": "", "Email": "", "School": "",
                      "Participant_Name_Printed": "", "Section_Printed": ""}
            issues = [issue(rng.choice(["Q1", "Q2", "Date"]), rng.choice(["multi", "low_conf", "icr_low"]))] if status != "ok" else []
            row = {"i": index, "file": path.name, "rel": f"scans/{path.name}", "path": str(path), "folder": "scans", "status": status,
                   "issues": issues, "values": values, "stats": {"Q1": [1, 40.0, 0]}}
            if rng.random() < 0.7:
                smart_status = rng.choice(["ok", "review", "error"])
                row["ai"] = {"values": {"Q1": rng.choice("ABCD"), "Q2": rng.choice("AB")}, "issues": [issue("Q2", "multi")] if smart_status != "ok" else [],
                             "status": smart_status, "light": []}
            handle.write(json.dumps(row) + "\n")
            read = {"full": True, "none": False, "part": index < count * 0.4}[handwriting]
            if read:
                written = {"path": (str(path).upper() if spelled and index == 0 else str(path)), "rel": f"scans/{path.name}",
                           "values": {"Mobile": rng.choice(["9876543210", "98765", ""]), "Email": rng.choice(["a@b.in", "ab", ""]),
                                      "School": rng.choice(WORDS[:4]), "Participant_Name_Printed": rng.choice(WORDS[:4]), "Section_Printed": "B"},
                           "uncertain": rng.sample(["Mobile", "Email", "School"], rng.randint(0, 2)), "crossed": rng.sample(["Email", "School"], rng.randint(0, 1)),
                           "error": rng.choice(["", "", "", "Unexpected handwriting extraction failure"])}
                if rng.random() < 0.3:
                    written["marked"] = ["Participant_Name_Printed"]
                if rng.random() < 0.2:
                    written["disagree"] = {"Mobile": "9876500000"}
                if rng.random() < 0.1:
                    written["imageChanged"] = True
                if rng.random() < 0.2:
                    written["aiBoxed"] = ["Date"]
                hw_rows.append(written)
            if rng.random() < 0.15:
                entry = {}
                if rng.random() < 0.6:
                    entry["values"] = {rng.choice(["Q1", "roll", "Date"]): {"v": rng.choice(["A", "101", "12112026"]), "at": "x", "from": "", "by": "t"}}
                if rng.random() < 0.5:
                    entry["verified"] = True
                edits[row["rel"]] = entry
    if hw_rows:
        runstore.write_handwriting_results(out, hw_rows)
    (folder / "edits.json").write_text(json.dumps(edits), encoding="utf-8")
    return out


@pytest.mark.parametrize("handwriting", ["full", "part", "none"])
@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_iter_sheets_equals_load_run(tmp_path, seed, handwriting):
    out = make_record(tmp_path, 80, seed, handwriting)
    for intelligent in (None, True, False):
        summary, sheets = runstore.load_run(out, intelligent=intelligent)
        layers = overlay.Layers(out, intelligent)
        assert layers.summary == summary
        assert list(overlay.iter_sheets(out, intelligent)) == sheets
    flagged = {item["code"] for sheet in sheets for item in sheet["issues"]}
    assert {"duplicate", "icr_differs"} <= flagged  # the record exercises the checks across sheets


def test_a_handwriting_row_spelled_differently_is_still_found(tmp_path):
    out = make_record(tmp_path, 30, 7, "part", spelled=True)
    _summary, sheets = runstore.load_run(out)
    assert list(overlay.iter_sheets(out)) == sheets


def test_no_path_is_resolved_when_every_handwriting_row_is_matched(tmp_path, monkeypatch):
    out = make_record(tmp_path, 40, 5, "part")
    calls = []
    original = runstore.path_key
    monkeypatch.setattr(runstore, "path_key", lambda path: calls.append(path) or original(path))
    monkeypatch.setattr(overlay, "path_key", lambda path: calls.append(path) or original(path))
    runstore._BASE_CACHE.clear()
    runstore.load_run(out)
    runstore.handwriting_progress(out)
    list(overlay.iter_sheets(out))
    assert calls == []


def test_a_large_batch_is_never_kept_after_load_run(tmp_path, monkeypatch):
    """Review R4-8: the parsed rows of up to 250,000 sheets stayed in the agent after a load_run. Only small batches
    are kept now; a larger one is read again by the next load_run (the same answer)."""
    monkeypatch.setattr(runstore, "_BASE_CACHE_ONE", 50)
    monkeypatch.setattr(runstore, "_BASE_CACHE_SHEETS", 120)
    runstore._BASE_CACHE.clear()
    small = make_record(tmp_path, 40, 6, "none", under="small")
    large = make_record(tmp_path, 60, 7, "part", under="large")
    first = runstore.load_run(large)
    assert str(runstore.run_dir(large)) not in runstore._BASE_CACHE
    assert runstore.load_run(large) == first
    runstore.load_run(small)
    assert list(runstore._BASE_CACHE) == [str(runstore.run_dir(small))]
    others = [make_record(tmp_path, 40, 9 + n, "none", under=f"other{n}") for n in range(3)]
    for other in others:
        runstore.load_run(other)
    assert sum(len(item[2]) for item in runstore._BASE_CACHE.values()) <= 120 and len(runstore._BASE_CACHE) <= 3


def test_a_changed_record_is_let_go_before_it_is_read_again(tmp_path, monkeypatch):
    out = make_record(tmp_path, 10, 8, "none")
    runstore.load_run(out)
    key = str(runstore.run_dir(out))
    assert key in runstore._BASE_CACHE
    seen = []
    original = runstore._read_jsonl

    def reading(path, errors="strict"):
        seen.append(key in runstore._BASE_CACHE)
        return original(path, errors)

    monkeypatch.setattr(runstore, "_read_jsonl", reading)
    run_json = runstore.run_dir(out) / "run.json"
    run_json.write_text(run_json.read_text(encoding="utf-8").replace("Synthetic", "Synthetic 2"), encoding="utf-8")
    runstore.load_run(out)
    assert seen and not any(seen)  # the old entry was gone while the record was read again
