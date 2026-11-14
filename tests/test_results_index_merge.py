"""A Google batch part merged without the whole batch in the agent (ai_batch.merge_answers streams each sheet's state,
ADR-056 stage 2): on a recorded part the merge writes the same handwriting.jsonl and checkpoint, and counts the same,
as the old way through load_run (the oracle), with sheets corrected, verified and in error meanwhile, a scan replaced
since packing, and the batch's scans moved (ADR-057) before or after packing."""

import json
import os
import shutil

import pytest

from src.generic import ai_batch, runstore
from src.generic import handwriting as hw
from src.generic.fields import compile_template
from src.generic.runner import load_template_document
from tests.test_moved_scans_readers import _answers, _move, _processed, _record


def _both(tmp_path, template, out, manifest, answers):
    copies = {}
    for name in ("old", "new"):
        copy = tmp_path / f"merge-{name}" / out.name
        shutil.copytree(out, copy)
        counts = ai_batch.merge_answers(copy, manifest, answers, whole_record=(name == "old"))
        files = {path.name: path.read_bytes() for path in (copy / ".crator").glob("handwriting*.jsonl")}
        copies[name] = (counts, files)
    return copies


@pytest.mark.parametrize("moved", ["no", "before packing", "after packing"])
def test_a_merged_part_is_the_same_as_through_load_run(tmp_path, moved):
    template, scans, out = _processed(tmp_path)
    if moved == "before packing":
        _move(out, scans)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    if moved == "after packing":
        _move(out, scans)
    answers = _answers(manifest)
    assert answers
    # Meanwhile on Results: one sheet verified, a value corrected on the other, a checkpoint from a reading stopped.
    sheets = runstore.load_run(out)[1]
    runstore.save_edit(out, sheets[0].get("rel") or sheets[0]["path"], verified=True)
    asked = next(entry for entry in manifest["sheets"].values() if entry.get("asked"))
    target = next(sheet for sheet in sheets if sheet["path"] == asked["path"])
    runstore.save_edit(out, target.get("rel") or target["path"], values={asked["asked"][0]: "CORRECTED"})
    rows = hw.read_rows(out / ".crator" / hw.FINAL_FILE)
    (out / ".crator" / hw.CHECKPOINT_FILE).write_text("".join(json.dumps(row) + "\n" for row in rows[:1]), encoding="utf-8")
    result = _both(tmp_path, template, out, manifest, answers)
    assert result["old"][0] == result["new"][0]
    assert result["old"][1] == result["new"][1]


def test_a_scan_replaced_after_packing_is_left_out_both_ways(tmp_path):
    template, scans, out = _processed(tmp_path)
    document = compile_template(load_template_document(template))
    manifest = ai_batch.prepare_batch(out / ".crator", template, document, 1, None, _record(out), tmp_path / "batch")
    path = scans / "EBDL002" / "Input_1.jpeg"
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    result = _both(tmp_path, template, out, manifest, _answers(manifest))
    assert result["old"] == result["new"] and result["new"][0]["skipped"] == 1
