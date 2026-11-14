"""The Results index through the agent's Indexes (agent/results_indexes.py) against the old path, load_run, on nasty
batches (tests/results_index_batches.py): random sessions of corrections, verify, bulk actions by sheets and by filter,
undo of any earlier action, corrections written by another PC, handwriting rows changed, dropped, added, reordered,
spelled differently or gone, a new name and the Intelligence switch. After every step every answer of the index (each
sheet, the counts, every filter and search, places, unsure boxes, handwriting progress) equals load_run's, and edits.json
equals the old path's (review 4 of ADR-056 stage 2; more sessions with R4_FROM / R4_TO)."""

import copy
import json
import os
import random
import shutil
import time
from pathlib import Path

import pytest

from agent import results_indexes
from agent.api import select_sheets, status_stats
from src.generic import results_index as ri
from src.generic import runstore
from src.generic.handwriting_plan import ai_unsure_zones, unsure_columns
from tests.results_index_batches import WORDS, hw_row, hw_rows, make_record, sheet_rows

QUERIES = ["", "50%", "a_b", "%", "_", "élan", "ÉLAN", "छात्र", "101", " 101", "x'y", "s\"q", "dup.j", "1?", "*", "0042", "ünï"]


def filters(rng):
    out = [("", "", ""), ("review,error", "", ""), ("error", "", ""), ("ok", "", ""), ("", "duplicate", ""), ("", "icr_differs", ""),
           ("", "icr_low", ""), ("", "edited", ""), ("", "hw_crossed,hw_format", ""), ("", "icr_low,duplicate", ""), ("review,error", "edited", ""), ("", "no_markers", ""),
           ("", "pr_marked", ""), ("", "image_changed", "")]
    out += [("", "", q) for q in QUERIES]
    out += [(rng.choice(["", "review", "ok,review"]), rng.choice(["", "duplicate", "icr_low,duplicate"]), rng.choice(QUERIES))]
    return out


def use(indexes, out, wait=120.0):
    deadline = time.time() + 120
    while True:
        try:
            return indexes.use(out, wait=wait)
        except results_indexes.Preparing:
            if time.time() > deadline:
                raise
            time.sleep(0.05)


class Ready:
    """indexes.use() that retries while the list is prepared."""

    def __init__(self, indexes, out):
        self.indexes, self.out = indexes, out

    def __enter__(self):
        deadline = time.time() + 120
        while True:
            self.cm = self.indexes.use(self.out, wait=60.0)
            try:
                return self.cm.__enter__()
            except results_indexes.Preparing:
                if time.time() > deadline:
                    raise
                time.sleep(0.05)

    def __exit__(self, *exc):
        return self.cm.__exit__(*exc)


def compare(indexes, out, rng, full=True, label=""):
    summary, sheets = runstore.load_run(out)
    _document, meta = runstore.load_template_meta(out)
    bundle = {"sheets": sheets, "meta": meta}
    with Ready(indexes, out) as index:
        assert index.total() == len(sheets), label
        for sheet in sheets:
            assert index.final(sheet["i"]) == ri.compact(sheet), (label, sheet["i"], index.final(sheet["i"]), ri.compact(sheet))
            if full:
                assert index.full_sheet(sheet["i"]) == sheet, (label, sheet["i"])
        assert index.stats() == status_stats(sheets), label
        assert ri.summary_of(index) == summary, label
        for status, issue, q in filters(rng):
            expected = select_sheets(bundle, status, issue, q)
            assert index.count(status, issue, q) == len(expected), (label, status, issue, q)
            assert index.ids(status, issue, q) == [s["i"] for s in expected], (label, status, issue, q)
            assert [ri.sheet_public(r) for r in index.page(status, issue, q, 2, 9)] == [ri.sheet_public(s) for s in expected[2:11]], (label, status, issue, q)
            want = [s["i"] for s in expected]
            for sheet in sheets[:: max(1, len(sheets) // 15)]:
                assert index.position(sheet["i"], status, issue, q) == (want.index(sheet["i"]) if sheet["i"] in want else -1), (label, status, issue, q)
            sample = [s["i"] for s in rng.sample(sheets, min(30, len(sheets)))]
            assert index.matching(sample, status, issue, q) == [i for i in sample if i in set(want)], label
        zones = ai_unsure_zones(meta)
        flagged = {(s["i"], c) for s in sheets for c in unsure_columns(s, zones)}
        assert index.unsure() == (len(flagged), len({i for i, _ in flagged})), label
        assert ri.handwriting_progress(index) == runstore.handwriting_progress(out), label


def random_values(rng, sheet):
    column = rng.choice(["roll", "roll", "seat", "Date", "Date", "Centre", "Centre", "Q1", "School", "Mobile", "Participant_Name_Printed"])
    value = {"roll": rng.choice(["101", "102", "555", "", "1?4", "300", "301"]), "seat": rng.choice(["11", "12", ""]),
             "Date": rng.choice(["12112026", "13112026", "", "1?112026", "14112026"]), "Centre": rng.choice(["0042", "0043", "0044", ""]),
             "Q1": rng.choice("ABCD"), "School": rng.choice(WORDS), "Mobile": rng.choice(["9876543210", ""]),
             "Participant_Name_Printed": rng.choice(["MAPLE", ""])}[column]
    return {column: value}


def rewrite_handwriting(out, rng, sheets):
    rows = hw_rows(out)
    kind = rng.choice(["change", "drop", "add", "reorder", "spell", "error", "all-gone"])
    if kind == "change":
        for row in rng.sample(rows, min(len(rows), rng.randint(1, 10))):
            row["values"]["School"] = rng.choice(WORDS)
            row["uncertain"] = rng.sample(["Mobile", "Email", "School"], rng.randint(0, 2))
    elif kind == "drop" and rows:
        for row in rng.sample(rows, min(len(rows), rng.randint(1, 5))):
            rows.remove(row)
    elif kind == "add":
        have = {row["path"] for row in rows}
        for sheet in rng.sample(sheets, min(len(sheets), 8)):
            if sheet["path"] not in have:
                rows.append(hw_row(rng, sheet["path"], sheet["rel"]))
    elif kind == "reorder":
        rng.shuffle(rows)
    elif kind == "spell" and rows:
        row = rng.choice(rows)
        row["path"] = row["path"].upper()
    elif kind == "error" and rows:
        for row in rng.sample(rows, min(len(rows), 3)):
            row["error"] = "" if row.get("error") else "Unexpected handwriting extraction failure"
    elif kind == "all-gone":
        path = out / ".crator" / "handwriting.jsonl"
        if path.exists():
            path.unlink()
        return kind
    runstore.write_handwriting_results(out, rows)
    return kind


@pytest.mark.parametrize("seed", list(range(int(os.environ.get("R4_FROM", "101")), int(os.environ.get("R4_TO", "105")))))
def test_random_sessions_through_the_agent_indexes(tmp_path, seed):
    rng = random.Random(seed)
    out = make_record(tmp_path, rng.choice([60, 90, 140]), seed, hw=rng.choice([0.0, 0.5, 1.0]), spelled=rng.choice([0.0, 0.0, 0.1]))
    old = tmp_path / "old" / out.name
    shutil.copytree(out, old)
    indexes = results_indexes.Indexes(root=tmp_path / "idx")
    compare(indexes, out, rng, label="start")
    tokens = []  # (new record, old record)
    for step in range(45):
        sheets = runstore.load_run(out)[1]
        kind = rng.choice(["edit", "edit", "verify", "bulk", "bulk", "bulkf", "undo", "foreign", "hw", "label", "switch"])
        label = f"step {step} {kind}"
        if kind in ("edit", "verify"):
            sheet = rng.choice(sheets)
            values = random_values(rng, sheet) if kind == "edit" else None
            verified = (not sheet["verified"]) if kind == "verify" else None
            with Ready(indexes, out) as index:
                ri.edit(index, sheet["i"], values, verified)
            runstore.save_edit(old, sheet.get("rel") or sheet["path"], values=values, verified=verified)
        elif kind in ("bulk", "bulkf"):
            action = rng.choice(list(runstore.BULK_ACTIONS))
            if kind == "bulk":
                chosen = [s["i"] for s in rng.sample(sheets, rng.randint(1, max(1, len(sheets) // 2)))]
            else:
                _document, meta = runstore.load_template_meta(out)
                f = rng.choice(filters(rng))
                chosen = [s["i"] for s in select_sheets({"sheets": sheets, "meta": meta}, *f)]
                if not chosen:
                    continue
            values = random_values(rng, sheets[chosen[0]]) if action == "set" else None
            refs = [sheets[i].get("rel") or sheets[i]["path"] for i in chosen]
            with Ready(indexes, out) as index:
                new = ri.bulk(index, chosen, action, values)
            oldr = runstore.bulk_edit(old, refs, action, values)
            assert (new["matched"], new["changed"]) == (oldr["matched"], oldr["changed"]), label
            if new["changed"]:
                cols = list(values or {})
                tokens.append(({"action": action, "before": new["before"], "after": new["after"], "columns": cols},
                               {"action": action, "before": oldr["before"], "after": oldr["after"], "columns": cols}))
        elif kind == "undo" and tokens:
            pick = rng.randrange(len(tokens))  # not only the last one: undo after other edits
            new_rec, old_rec = tokens.pop(pick)
            with Ready(indexes, out) as index:
                a = ri.undo(index, new_rec)
            b = runstore.undo_bulk_edit(old, old_rec)
            assert (a["matched"], a["changed"]) == (b["matched"], b["changed"]), label
        elif kind == "foreign":
            sheet = rng.choice(sheets)
            values = random_values(rng, sheet)
            runstore.save_edit(out, sheet.get("rel") or sheet["path"], values=values)
            runstore.save_edit(old, sheet.get("rel") or sheet["path"], values=values)
        elif kind == "hw":
            what = rewrite_handwriting(out, rng, sheets)
            label += " " + what
            src = out / ".crator" / "handwriting.jsonl"
            dst = old / ".crator" / "handwriting.jsonl"
            if src.exists():
                shutil.copyfile(src, dst)
            elif dst.exists():
                dst.unlink()
        elif kind == "label":
            runstore.set_label(out, f"Name {step}")
            runstore.set_label(old, f"Name {step}")
        elif kind == "switch":
            on = not runstore.intelligence_on(runstore.read_summary(out))
            runstore.set_intelligence(out, on)
            runstore.set_intelligence(old, on)
        a = json.loads((out / ".crator" / "edits.json").read_text(encoding="utf-8")) if (out / ".crator" / "edits.json").exists() else {}
        b = json.loads((old / ".crator" / "edits.json").read_text(encoding="utf-8")) if (old / ".crator" / "edits.json").exists() else {}
        for d in (a, b):
            for entry in d.values():
                for change in (entry.get("values") or {}).values():
                    change.pop("at", None)
        assert a == b, label
        compare(indexes, out, rng, full=(step % 9 == 8), label=label)
