"""A stopped or failed re-run must never destroy the previous (reviewed) results."""

from __future__ import annotations

import shutil

import pytest

from src.generic import runstore
from src.generic.runner import GenericRun
from tests.test_generic_api import ROOT

TEMPLATE = ROOT / "templates" / "library" / "silverzone-olympiad" / "template.json"
CONFIG = ROOT / "templates" / "config.json"


def _inputs(folder):
    folder.mkdir()
    shutil.copy(ROOT / "inputs" / "Input_1.jpeg", folder / "Input_1.jpeg")
    return folder


def test_failed_rerun_keeps_previous_record(tmp_path):
    output = tmp_path / "out"
    GenericRun(_inputs(tmp_path / "in"), output, TEMPLATE, num_threads=1, resource_config=CONFIG).run()
    runstore.save_edit(output, "Input_1.jpeg", values={"F001": "D"})
    assert (output / ".crator" / "edits.json").is_file()

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(RuntimeError):
        GenericRun(empty, output, TEMPLATE, num_threads=1, resource_config=CONFIG).run()

    # The reviewed record is untouched; the partial new one is left aside.
    _summary, sheets = runstore.load_run(output)
    assert sheets[0]["values"]["F001"] == "D"
    assert not (output / ".crator.prev").exists()


def test_completed_rerun_keeps_one_backup(tmp_path):
    output = tmp_path / "out"
    inputs = _inputs(tmp_path / "in")
    GenericRun(inputs, output, TEMPLATE, num_threads=1, resource_config=CONFIG).run()
    runstore.save_edit(output, "Input_1.jpeg", values={"F001": "D"})
    GenericRun(inputs, output, TEMPLATE, num_threads=1, resource_config=CONFIG).run()
    _summary, sheets = runstore.load_run(output)
    assert sheets[0]["values"]["F001"] == "C"  # fresh read
    assert (output / ".crator.prev" / "edits.json").is_file()  # previous review kept as backup
    assert not (output / ".crator.new").exists()
