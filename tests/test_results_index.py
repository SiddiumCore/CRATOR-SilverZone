"""The Results index (src/generic/results_index.py, ADR-056 stage 2) against the old path, the oracle: ``runstore.load_run``
with ``api.status_stats`` / ``api.select_sheets``. Every sheet key for key, the counts, every filter, positions and the
handwriting progress; then random sequences of corrections, verify, bulk actions, undo, corrections written by the old
path (another tab or PC), a handwriting reading written again and the Intelligence switch; and every read by offset
checked against a record replaced, restored or rewritten under it."""

import copy
import json
import os
import random
import shutil
from pathlib import Path

import pytest

from agent.api import select_sheets, status_stats
from src.generic import results_index as ri
from src.generic import runstore
from src.generic.handwriting_plan import ai_unsure_zones, unsure_columns
from tests.test_overlay import make_record

FILTERS = [("", "", ""), ("review,error", "", ""), ("error", "", ""), ("ok", "", ""), ("", "duplicate", ""), ("", "icr_differs", ""),
           ("", "icr_low", ""), ("", "multi", ""), ("", "edited", ""), ("", "hw_crossed,hw_format", ""), ("review,error", "edited", ""),
           ("", "", "s00"), ("", "", "10"), ("", "", "S001"), ("review", "duplicate", "1")]


def open_index(out: Path, where: Path) -> ri.Index:
    target = where / f"{out.name}.sqlite"
    if target.exists():
        target.unlink()
    ri.build(out, target)
    return ri.Index(out, ri.connect(target))


def oracle(out: Path):
    summary, sheets = runstore.load_run(out)
    _document, meta = runstore.load_template_meta(out)
    return summary, sheets, {"sheets": sheets, "meta": meta}


def assert_same(index: ri.Index, out: Path, full: bool = True) -> None:
    summary, sheets, bundle = oracle(out)
    assert index.check() == "current"
    assert index.total() == len(sheets)
    for sheet in sheets:
        assert index.final(sheet["i"]) == ri.compact(sheet), sheet["i"]
        if full:
            assert index.full_sheet(sheet["i"]) == sheet, sheet["i"]
    assert index.stats() == status_stats(sheets)
    assert ri.summary_of(index) == summary
    for status, issue, q in FILTERS:
        expected = select_sheets(bundle, status, issue, q)
        assert index.count(status, issue, q) == len(expected), (status, issue, q)
        assert index.ids(status, issue, q) == [sheet["i"] for sheet in expected]
        assert [ri.sheet_public(row) for row in index.page(status, issue, q, 3, 7)] == [ri.sheet_public(sheet) for sheet in expected[3:10]]
        for position, sheet in list(enumerate(expected))[::5]:
            assert index.position(sheet["i"], status, issue, q) == position
    zones = ai_unsure_zones(bundle["meta"])
    flagged = {(sheet["i"], column) for sheet in sheets for column in unsure_columns(sheet, zones)}
    assert index.unsure() == (len(flagged), len({i for i, _c in flagged}))
    assert ri.handwriting_progress(index) == runstore.handwriting_progress(out)


@pytest.mark.parametrize("handwriting", ["full", "part", "none"])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_index_answers_what_load_run_answers(tmp_path, seed, handwriting):
    out = make_record(tmp_path, 160, seed, handwriting)
    assert_same(open_index(out, tmp_path), out)


def test_a_handwriting_row_spelled_differently_is_found_as_before(tmp_path):
    out = make_record(tmp_path, 40, 5, "full", spelled=True)
    assert_same(open_index(out, tmp_path), out)


def _random_values(rng, sheet_values):
    column = rng.choice(["roll", "roll", "Date", "Date", "Q1", "Q2", "School"])
    if column not in sheet_values:
        column = "Q1"
    value = {"roll": rng.choice(["101", "102", "555", "", "1?4"]), "Date": rng.choice(["12112026", "13112026", "", "1?112026"]),
             "Q1": rng.choice("ABCD"), "Q2": rng.choice(["A", "B", "AB", ""]), "School": rng.choice(["MAPLE", "RIVER", ""])}[column]
    return {column: value}


def _without_times(path: Path):
    if not path.exists():
        return None
    if path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data.values():
            for change in (entry.get("values") or {}).values():
                change.pop("at", None)
        return data
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for row in rows:
        row.pop("at", None)
    return rows


@pytest.mark.parametrize("seed", [11, 12, 13, 14])
def test_random_corrections_bulk_actions_and_undo_match_the_old_path(tmp_path, seed):
    """The same random session on two copies: the old path (runstore with load_run) on one, the index on the other.
    edits.json and audit.jsonl end the same; after every step the index answers what load_run answers."""
    rng = random.Random(seed)
    new = make_record(tmp_path / "new", 120, seed, rng.choice(["full", "part", "none"]))
    old = tmp_path / "old" / new.name
    shutil.copytree(new, old)
    index = open_index(new, tmp_path)
    undo_new, undo_old = [], []
    for step in range(40):
        kind = rng.choice(["edit", "edit", "verify", "bulk", "bulk", "undo", "foreign"])
        sheets = runstore.load_run(old)[1]
        if kind in ("edit", "verify"):
            sheet = rng.choice(sheets)
            values = _random_values(rng, sheet["values"]) if kind == "edit" else None
            verified = (not sheet["verified"]) if kind == "verify" else None
            ri.edit(index, sheet["i"], values, verified)
            runstore.save_edit(old, sheet.get("rel") or sheet["path"], values=values, verified=verified)
        elif kind == "bulk":
            chosen = rng.sample(sheets, rng.randint(1, 30))
            action = rng.choice(list(runstore.BULK_ACTIONS))
            values = _random_values(rng, chosen[0]["values"]) if action == "set" else None
            result_new = ri.bulk(index, [sheet["i"] for sheet in chosen], action, values)
            result_old = runstore.bulk_edit(old, [sheet.get("rel") or sheet["path"] for sheet in chosen], action, values)
            assert (result_new["matched"], result_new["changed"]) == (result_old["matched"], result_old["changed"])
            if result_new["changed"]:
                columns = list(values or {})
                undo_new.append({"action": action, "before": result_new["before"], "after": result_new["after"], "columns": columns})
                undo_old.append({"action": action, "before": result_old["before"], "after": result_old["after"], "columns": columns})
        elif kind == "undo" and undo_new:
            ri.undo(index, undo_new.pop())
            runstore.undo_bulk_edit(old, undo_old.pop())
        elif kind == "foreign":
            # Another tab or PC corrects the same batch through the old path: seen on the next request and folded in.
            sheet = rng.choice(sheets)
            values = _random_values(rng, sheet["values"])
            before = ri._stat(new / ".crator" / "edits.json")
            runstore.save_edit(new, sheet.get("rel") or sheet["path"], values=values)
            runstore.save_edit(old, sheet.get("rel") or sheet["path"], values=values)
            changed = ri._stat(new / ".crator" / "edits.json") != before
            assert index.check() == ("edits" if changed else "current")
            if changed:
                index.fold_in_edits()
        assert _without_times(new / ".crator" / "edits.json") == _without_times(old / ".crator" / "edits.json"), step
        assert_same(index, new, full=step % 10 == 9)
    assert _without_times(new / ".crator" / "audit.jsonl") == _without_times(old / ".crator" / "audit.jsonl")


def test_a_handwriting_reading_written_again_is_folded_in(tmp_path):
    out = make_record(tmp_path, 120, 21, "part")
    index = open_index(out, tmp_path)
    rows = [json.loads(line) for line in (out / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    rng = random.Random(21)
    for row in rows[::3]:
        row["values"]["School"] = rng.choice(["MAPLE", "STONE"])
        row["uncertain"] = ["School"] if rng.random() < 0.5 else []
    extra = make_record(tmp_path / "more", 120, 21, "full")
    more = [json.loads(line) for line in (extra / ".crator" / "handwriting.jsonl").read_text(encoding="utf-8").splitlines()]
    known = {row["path"] for row in rows}
    rows += [row for row in more if row["path"] not in known][:20]  # sheets read since, as a reading from Results adds
    runstore.write_handwriting_results(out, rows)
    assert index.check() == "handwriting"
    index.fold_in_handwriting()
    assert_same(index, out)


def test_the_intelligence_switch_and_a_new_record_rebuild(tmp_path):
    out = make_record(tmp_path, 60, 22, "part")
    index = open_index(out, tmp_path)
    runstore.set_intelligence(out, not runstore.read_summary(out).get("intelligenceOn"))
    assert index.check() == "rebuild"
    runstore.set_label(out, "Renamed")  # run.json changed in a way the sheets do not show
    index.conn.close()
    index = open_index(out, tmp_path)
    assert_same(index, out)
    runstore.set_label(out, "Again")
    assert index.check() == "run"
    index.note_run_json()
    assert index.check() == "current"


def test_a_line_read_by_its_offset_is_the_line_expected(tmp_path):
    out = make_record(tmp_path, 40, 23, "full")
    index = open_index(out, tmp_path)
    record = out / ".crator" / "sheets.jsonl"
    lines = record.read_bytes().splitlines(keepends=True)
    # The batch processed again with Replace: another record in its place.
    other = make_record(tmp_path / "other", 40, 24, "full")
    stat = record.stat()
    shutil.copyfile(other / ".crator" / "sheets.jsonl", record)
    assert index.check() == "rebuild"
    with pytest.raises(ri.Stale):
        index.full_sheet(5)
    # A record restored from .crator.prev with the same size and time as the one indexed: still never another sheet.
    swapped = lines[:]
    swapped[3], swapped[4] = swapped[4], swapped[3]
    record.write_bytes(b"".join(swapped))
    os.utime(record, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    if record.stat().st_size == stat.st_size:
        assert index.check() == "current"  # the stat cannot tell...
    with pytest.raises(ri.Stale):
        index.base_row(3)  # ...the line can
    record.write_bytes(b"".join(lines))
    os.utime(record, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert index.base_row(3)["i"] == 3
    # handwriting.jsonl rewritten between the check and the read of a row.
    hw = out / ".crator" / "handwriting.jsonl"
    rows = [json.loads(line) for line in hw.read_text(encoding="utf-8").splitlines()]
    rows[2]["values"]["School"] = "CHANGED"
    hw.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    sheet = next(i for i in range(40) if ri.Index.final(index, i)["path"] == rows[2]["path"])
    with pytest.raises(ri.Stale):
        index.full_sheet(sheet)
    assert index.check() == "handwriting"
    index.fold_in_handwriting()
    assert index.full_sheet(sheet)["values"]["School"] == "CHANGED"


def test_a_correction_written_on_top_of_another_writers_folds_that_one_in_too(tmp_path):
    """Another PC corrected a sheet just before this agent's correction of another one (no request saw it between):
    the index must not record edits.json as its own and miss the other sheet."""
    out = make_record(tmp_path, 60, 41, "part")
    index = open_index(out, tmp_path)
    sheets = runstore.load_run(out)[1]
    runstore.save_edit(out, sheets[2].get("rel") or sheets[2]["path"], values={"roll": "777"})  # the other writer
    ri.edit(index, 5, {"roll": "777"})  # this agent, on top of it (both now read 777: a duplicate on both sheets)
    assert_same(index, out)