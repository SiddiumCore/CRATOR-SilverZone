"""Values not read and values read once in Results (ADR-061): a batch whose template sets one value "Do not read" and one
printed value "read it once", with handwriting rows that hold given values (``reused``) and the value not read
(``notRead``, blank), answers through the Results index exactly as through ``runstore.load_run`` (the oracle), and both
say which columns are not read (``notReadColumns``)."""

from __future__ import annotations

import json
import random
from pathlib import Path

from src.generic import runstore
from src.generic.fields import normalize_crator
from tests.test_overlay import PAGE, ROLL, ZONES, make_record
from tests.test_results_index import assert_same, open_index


def _with_read_once(out: Path, seed: int) -> None:
    """The record's template: "School" not read, "Section_Printed" read once; its handwriting rows: the school blank and
    marked not read on every row, the section given from a print on some."""
    rng = random.Random(seed)
    folder = out / ".crator"
    zones = json.loads(json.dumps(ZONES))
    for zone in zones:
        if zone["id"] == "z_school":
            zone["outputs"] = [{"name": "School", "doNotRead": True}]
        if zone["id"] == "z_printed":
            for output in zone["outputs"]:
                if output["name"] == "Section_Printed":
                    output["readOnce"] = True
    meta = normalize_crator({"fields": [ROLL], "zones": zones}, PAGE)
    (folder / "template" / "template.json").write_text(json.dumps({"crator": meta}), encoding="utf-8")
    rows = [json.loads(line) for line in (folder / "handwriting.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    with (folder / "handwriting.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            row["values"]["School"] = ""
            row["uncertain"] = [c for c in row.get("uncertain") or [] if c != "School"]
            row["crossed"] = [c for c in row.get("crossed") or [] if c != "School"]
            row["notRead"] = ["School"]
            if rng.random() < 0.6:
                row["reused"] = ["Section_Printed"]
            handle.write(json.dumps(row) + "\n")


def test_values_not_read_and_read_once_answer_through_the_index_as_through_load_run(tmp_path):
    for seed in (1, 2):
        out = make_record(tmp_path, 120, seed, "full")
        _with_read_once(out, seed)
        assert_same(open_index(out, tmp_path), out)
        summary, sheets = runstore.load_run(out)
        assert summary["notReadColumns"] == ["School"]
        assert all(sheet["values"].get("School", "") == "" for sheet in sheets)
        assert not any(item.get("col") == "School" for sheet in sheets for item in sheet["issues"])


def test_a_template_without_the_settings_says_no_column_is_not_read(tmp_path):
    out = make_record(tmp_path, 30, 3, "part")
    summary, _sheets = runstore.load_run(out)
    assert summary["notReadColumns"] == []
    assert_same(open_index(out, tmp_path), out)
