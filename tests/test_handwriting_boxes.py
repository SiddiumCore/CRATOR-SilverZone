"""Sheets straightened by the bubble workers (src/generic/handwriting.py, "Sheets straightened by the bubble workers").

In a run with handwriting the bubble workers already straighten every sheet; they
leave how (the page -> scan matrix) in a stage folder, so the handwriting reader
only opens the scan and cuts its boxes. Without it, it straightens as before.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.generic import handwriting as hw  # noqa: E402
from src.generic.fields import compile_template  # noqa: E402
from src.generic.runner import GenericRun, load_template_document, scan_fingerprint  # noqa: E402

hw_local = pytest.importorskip("src.generic.handwriting_local")
OFFLINE = hw_local.available()


def _template(tmp_path: Path, offline_box: bool = True, handwriting: bool = True) -> Path:
    folder = tmp_path / "template"
    shutil.copytree(ROOT / "templates" / "library" / "silverzone-olympiad", folder)
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    document["crator"].pop("builtin", None)
    if not handwriting:
        document["crator"]["zones"] = [zone for zone in document["crator"]["zones"] if zone["kind"] != "handwriting"]
    elif offline_box:
        document["crator"]["zones"].append({"id": "hw_school", "kind": "handwriting", "name": "School", "engine": "local", "charset": "text", "rect": [100, 120, 400, 50]})
    (folder / "template.json").write_text(json.dumps(document), encoding="utf-8")
    return folder / "template.json"


def _sheets(tmp_path: Path, blank: bool = False) -> Path:
    folder = tmp_path / "sheets"
    folder.mkdir()
    for name in ("Input_1.jpeg", "Input_2.jpeg"):
        shutil.copy(ROOT / "inputs" / name, folder / name)
    if blank:  # no markers: the bubble reading cannot straighten it
        cv2.imwrite(str(folder / "Blank.jpeg"), np.full((1600, 1133), 255, np.uint8))
    return folder


def _bubbles(sheets: Path, template: Path, out: Path, stage: Path) -> None:
    GenericRun(sheets, out, template, num_threads=2, allow_processes=False, hw_stage=stage).run()


def _rows(folder: Path):
    return {Path(row["path"]).name: row for row in (json.loads(line) for line in (folder / hw.FINAL_FILE).read_text(encoding="utf-8").splitlines())}


class _FakeAI:
    def __init__(self):
        self.crops = []

    def extract(self, crops):
        self.crops.append([crop.copy() for crop in crops])
        return {}, []


class _CountAlign:
    def __init__(self, monkeypatch):
        self.calls = 0
        real = hw._Aligner.align

        def align(aligner, path):
            self.calls += 1
            return real(aligner, path)

        monkeypatch.setattr(hw._Aligner, "align", align)


def test_the_bubble_reading_hands_over_exactly_how_it_straightened_each_sheet(tmp_path):
    template, sheets, stage = _template(tmp_path), _sheets(tmp_path), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    assert (stage / hw.STAGE_DONE).exists()
    compiled = compile_template(load_template_document(template))
    snapshot = tmp_path / "snapshot"
    shutil.copytree(template.parent, snapshot)
    (snapshot / "template.json").write_text(json.dumps(compiled), encoding="utf-8")
    aligner = hw._Aligner(snapshot / "template.json", template.parent, compiled, None)
    record = {Path(r["path"]).name: r for r in (json.loads(line) for line in (tmp_path / "out" / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines())}
    for path in sorted(sheets.iterdir()):
        _image, own = aligner.align(path)
        data = json.loads(hw.stage_file(stage, path).read_text(encoding="utf-8"))
        handed = np.asarray(data["M"], dtype=np.float64).reshape(3, 3)
        assert np.array_equal(handed, own), path.name  # full precision: the same boxes are cut
        assert np.array_equal(handed.reshape(-1), np.asarray(record[path.name]["M"]))  # the run record keeps it exactly too
        assert record[path.name]["scan"] == scan_fingerprint(path)


@pytest.mark.skipif(not OFFLINE, reason="onnxruntime or the PP-OCR model is not installed")
def test_the_reader_never_straightens_a_sheet_again(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path), _sheets(tmp_path), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    count = _CountAlign(monkeypatch)
    ai = _FakeAI()
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=4, extractor=ai, local_processes=0, crops_from=stage)
    assert result == {"total": 2, "failed": 0}
    assert count.calls == 0 and len(ai.crops) == 2
    assert all("School" in row["values"] and not row["error"] for row in _rows(tmp_path / "hw").values())  # offline box read too
    assert not stage.exists()  # cleaned up once the bubble reading was done


@pytest.mark.skipif(not OFFLINE, reason="onnxruntime or the PP-OCR model is not installed")
def test_same_pictures_and_values_with_and_without_the_bubble_reading(tmp_path):
    template, sheets, stage = _template(tmp_path), _sheets(tmp_path), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    with_matrices, without = _FakeAI(), _FakeAI()
    hw.run_handwriting_extraction(sheets, tmp_path / "a", template, info_threads=1, extractor=with_matrices, local_processes=0, crops_from=stage)
    hw.run_handwriting_extraction(sheets, tmp_path / "b", template, info_threads=1, extractor=without, local_processes=0)
    a, b = _rows(tmp_path / "a"), _rows(tmp_path / "b")
    assert {k: (v["values"], v["uncertain"], v["error"]) for k, v in a.items()} == {k: (v["values"], v["uncertain"], v["error"]) for k, v in b.items()}
    sent = [sorted((crop.shape, crop.tobytes()) for crops in fake.crops for crop in crops) for fake in (with_matrices, without)]
    assert sent[0] == sent[1]  # the AI gets the very same pictures


def test_without_a_handover_the_reader_straightens_as_before(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path, offline_box=False), _sheets(tmp_path), tmp_path / "stage"
    hw.mark_stage_done(stage)  # the bubble reading finished without handing anything over
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), crops_from=stage)
    assert result == {"total": 2, "failed": 0} and count.calls == 2


def test_a_sheet_without_markers_is_reported_as_before(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path, offline_box=False), _sheets(tmp_path, blank=True), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    assert hw.stage_file(stage, sheets / "Blank.jpeg").with_suffix(".fail").exists()
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), crops_from=stage)
    assert result == {"total": 3, "failed": 1} and count.calls == 1  # only the blank sheet is tried here
    rows = _rows(tmp_path / "hw")
    assert rows["Blank.jpeg"]["error"] == "Alignment markers not found" and not rows["Input_1.jpeg"]["error"]


def test_a_handover_for_another_page_size_is_not_used(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path, offline_box=False), _sheets(tmp_path), tmp_path / "stage"
    stage.mkdir()
    for path in sheets.iterdir():
        hw.write_stage(stage, path, [100, 100], np.eye(3))
    hw.mark_stage_done(stage)
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), crops_from=stage)
    assert result == {"total": 2, "failed": 0} and count.calls == 2


def test_the_reader_never_waits_forever(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path, offline_box=False), _sheets(tmp_path), tmp_path / "stage"
    stage.mkdir()  # nothing arrives and the bubble reading never says it is done (it crashed)
    monkeypatch.setattr(hw, "STAGE_FIRST_WAIT", 0.3)
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), crops_from=stage)
    assert result == {"total": 2, "failed": 0} and count.calls == 2


def test_after_a_quiet_spell_the_rest_are_straightened_here(tmp_path, monkeypatch):
    template, sheets, stage = _template(tmp_path, offline_box=False), _sheets(tmp_path), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    (stage / hw.STAGE_DONE).unlink()  # the bubble run was killed: one sheet handed over, then nothing
    hw.stage_file(stage, sheets / "Input_2.jpeg").unlink()
    monkeypatch.setattr(hw, "STAGE_IDLE_WAIT", 0.3)
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), crops_from=stage)
    assert result == {"total": 2, "failed": 0} and count.calls == 1  # Input_1 from the handover, Input_2 here
    assert stage.exists()  # no .done: the bubble run might still write, so the folder is left to the next run's clean-up


def test_the_bubble_reading_says_done_even_when_it_fails(tmp_path):
    empty, stage = tmp_path / "empty", tmp_path / "stage"
    empty.mkdir()
    with pytest.raises(RuntimeError):
        GenericRun(empty, tmp_path / "out", _template(tmp_path), num_threads=1, allow_processes=False, hw_stage=stage).run()
    assert (stage / hw.STAGE_DONE).exists()


def test_templates_without_handwriting_hand_over_nothing(tmp_path):
    template, sheets, stage = _template(tmp_path, handwriting=False), _sheets(tmp_path), tmp_path / "stage"
    _bubbles(sheets, template, tmp_path / "out", stage)
    assert [p.name for p in stage.iterdir()] == [hw.STAGE_DONE]


# -- reading a processed batch again (Results): the straightening saved in the run record


def _record(tmp_path: Path) -> Path:
    return tmp_path / "out" / ".crator" / "sheets.jsonl"


@pytest.mark.skipif(not OFFLINE, reason="onnxruntime or the PP-OCR model is not installed")
def test_reading_again_reuses_the_saved_straightening_of_unchanged_scans(tmp_path, monkeypatch):
    template, sheets = _template(tmp_path), _sheets(tmp_path)
    GenericRun(sheets, tmp_path / "out", template, num_threads=2, allow_processes=False).run()
    fresh, again = _FakeAI(), _FakeAI()
    hw.run_handwriting_extraction(sheets, tmp_path / "a", template, info_threads=1, extractor=fresh, local_processes=0)
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "b", template, info_threads=1, extractor=again, local_processes=0,
                                           record_path=_record(tmp_path))
    assert result == {"total": 2, "failed": 0} and count.calls == 0
    a, b = _rows(tmp_path / "a"), _rows(tmp_path / "b")
    assert {k: (v["values"], v["uncertain"], v["error"]) for k, v in a.items()} == {k: (v["values"], v["uncertain"], v["error"]) for k, v in b.items()}
    sent = [sorted((crop.shape, crop.tobytes()) for crops in fake.crops for crop in crops) for fake in (fresh, again)]
    assert sent[0] == sent[1]  # the very same pictures


def test_a_scan_changed_since_processing_is_straightened_again(tmp_path, monkeypatch):
    import os

    template, sheets = _template(tmp_path, offline_box=False), _sheets(tmp_path)
    GenericRun(sheets, tmp_path / "out", template, num_threads=2, allow_processes=False).run()
    changed = sheets / "Input_2.jpeg"
    stat = changed.stat()
    os.utime(changed, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))  # re-saved (re-scanned, edited) later
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), record_path=_record(tmp_path))
    assert result == {"total": 2, "failed": 0} and count.calls == 1  # only the changed scan


def test_older_records_without_a_scan_fingerprint_are_straightened_again(tmp_path, monkeypatch):
    template, sheets = _template(tmp_path, offline_box=False), _sheets(tmp_path)
    GenericRun(sheets, tmp_path / "out", template, num_threads=2, allow_processes=False).run()
    rows = [json.loads(line) for line in _record(tmp_path).read_text(encoding="utf-8").splitlines()]
    _record(tmp_path).write_text("".join(json.dumps({k: v for k, v in row.items() if k != "scan"}) + "\n" for row in rows), encoding="utf-8")
    count = _CountAlign(monkeypatch)
    result = hw.run_handwriting_extraction(sheets, tmp_path / "hw", template, info_threads=2, extractor=_FakeAI(), record_path=_record(tmp_path))
    assert result == {"total": 2, "failed": 0} and count.calls == 2
