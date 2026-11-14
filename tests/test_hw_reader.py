"""A whole offline handwriting pass with the graphics card (ADR-059 step 2), the card played by tests/fake_card.py:
the same handwriting.jsonl as the processor alone, whatever the card does; what was used is said and recorded."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from src.generic import handwriting, handwriting_local, hw_card
from tests.test_generic_api import ROOT
from tests.test_handwriting_offline import _template_folder

pytestmark = pytest.mark.skipif(not handwriting_local.available(), reason="the offline reader is not installed")


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    folder = tmp_path_factory.mktemp("scans")
    sources = sorted((ROOT / "inputs").glob("Input_*.jp*g"))
    assert sources
    for k in range(6):
        for source in sources:
            shutil.copyfile(source, folder / f"copy_{k}_{source.name}")
    return folder


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    return _template_folder(tmp_path_factory.mktemp("template"))


@pytest.fixture(scope="module")
def baseline(scans, template, tmp_path_factory):
    out = tmp_path_factory.mktemp("cpu")
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2)
    return (out / handwriting.FINAL_FILE).read_bytes()


def _fake(monkeypatch, **knobs):
    from fake_card import ThreadLink

    monkeypatch.setattr(hw_card, "MIN_SHEETS", 1)
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_card, "ProcessLink", lambda setup: ThreadLink({**setup, **knobs}))
    import src.generic.hw_adapters as adapters

    card = adapters.Adapter(0, "Test Card 8GB", 0x10DE, 8 << 30, False, "00000000000test1")
    monkeypatch.setattr(adapters, "list_adapters", lambda: [card])


def _run(scans, template, out, device, capsys):
    capsys.readouterr()
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2, device=device)
    lines = [line for line in capsys.readouterr().out.splitlines() if "CRATOR_HW_DEVICE" in line]
    record = json.loads((out / hw_card.DEVICE_FILE).read_text(encoding="utf-8"))
    return (out / handwriting.FINAL_FILE).read_bytes(), lines, record


def test_read_on_the_card_the_rows_are_byte_for_byte_the_processors(scans, template, baseline, tmp_path, monkeypatch, capsys):
    _fake(monkeypatch, noise=3e-4)  # within the audit limit on look-alike groups (see test_hw_card)
    rows, lines, record = _run(scans, template, tmp_path / "card", "auto", capsys)
    assert rows == baseline
    assert lines[0].endswith("message=Reading handwriting on the graphics card (Test Card 8GB)")
    assert record["used"] == "card" and record["name"] == "Test Card 8GB" and record["lines"] > 0 and not record["dropped"]


def test_a_card_that_dies_in_the_middle_changes_nothing_and_says_so(scans, template, baseline, tmp_path, monkeypatch, capsys):
    _fake(monkeypatch, die_after=2)
    rows, lines, record = _run(scans, template, tmp_path / "dies", "auto", capsys)
    assert rows == baseline
    assert any("The graphics card stopped (" in line and "reading continues on the processor" in line for line in lines)
    assert record["dropped"] and record["sheetsReread"] > 0


def test_off_in_settings_reads_on_the_processor_and_says_why(scans, template, baseline, tmp_path, capsys):
    rows, lines, record = _run(scans, template, tmp_path / "off", "off", capsys)
    assert rows == baseline
    assert lines == ["CRATOR_HW_DEVICE message=Reading handwriting on the processor (turned off in Settings)"]
    assert record == {"used": "processor", "name": "", "reason": "turned off in Settings"}


def test_plain_onnxruntime_reads_on_the_processor_without_a_fault(scans, template, baseline, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(hw_card, "MIN_SHEETS", 1)
    monkeypatch.setattr(hw_card, "provider_available", lambda: False)  # onnxruntime without DirectML
    rows, lines, record = _run(scans, template, tmp_path / "plain", "auto", capsys)
    assert rows == baseline
    assert lines == ["CRATOR_HW_DEVICE message=Reading handwriting on the processor"]
    assert record["used"] == "processor" and record["reason"] == ""


def test_without_a_device_choice_nothing_changes(scans, template, baseline, tmp_path, capsys):
    out = tmp_path / "none"
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2)
    assert (out / handwriting.FINAL_FILE).read_bytes() == baseline
    assert not (out / hw_card.DEVICE_FILE).exists()


def test_sheets_read_beside_a_busy_card_change_nothing_and_are_counted(scans, template, baseline, tmp_path, monkeypatch, capsys):
    """The hybrid: while the card is the limit, a free reader process reads a sheet whole, exactly as without the card.
    Every other sheet is sent beside it here (whatever the card's load), the rest to the card."""
    _fake(monkeypatch, noise=3e-4)
    turns = []

    def alternate(card, beside, processes):
        turns.append(beside)
        return len(turns) % 2 == 0 and beside < hw_card.processor_slots(processes)

    monkeypatch.setattr(hw_card, "processor_beside", alternate)
    rows, lines, record = _run(scans, template, tmp_path / "beside", "auto", capsys)
    assert rows == baseline
    assert record["used"] == "card" and record["sheetsProcessor"] > 0 and record["lines"] > 0
    assert max(turns) <= hw_card.processor_slots(2)


def test_asking_the_card_whether_it_is_the_limit_never_waits_under_the_readers_lock():
    """The card hands sheets to the reader pools while it holds its own lock (when it is dropped); the hybrid asks the
    card whether it is the limit. Asked under the reader's lock, the two would wait for each other for ever."""
    import threading
    from concurrent.futures import Future

    import numpy as np

    card_lock = threading.Lock()
    asked = threading.Event()

    class Card:
        failed = False

        def saturated(self):
            asked.set()
            with card_lock:  # the card's lock, held below while it hands a sheet to the pools
                return False

        def submit(self, crops, scales):
            future = Future()
            future.set_result([{"text": "", "low": False, "blank": True, "crossed": False}])
            return future

    class Pool:
        def submit(self, fn, *args):
            future = Future()
            future.set_result(None)
            return future

    reader = handwriting.LocalZoneReader.__new__(handwriting.LocalZoneReader)
    reader.targets = [("Name", [0, 0, 100, 20], "text")]
    reader.charsets = ["text"]
    reader.quiet = None
    reader.processes = 4
    reader._pools, reader._sizes, reader._load = [Pool()], [4], [0]
    reader._lock = threading.Lock()
    reader._closed = False
    reader.card = Card()
    reader.device = hw_card.DeviceRecord()
    handed = threading.Event()

    def card_drops_and_hands_a_sheet_back():
        with card_lock:
            asked.wait(5.0)
            reader._pool_submit(len, [])  # what the card's fallback does through LocalZoneReader._card_groups
            handed.set()

    dropping = threading.Thread(target=card_drops_and_hands_a_sheet_back, daemon=True)
    dropping.start()
    submitting = threading.Thread(target=reader.submit, args=([np.zeros((20, 100), np.uint8)],), daemon=True)
    submitting.start()
    dropping.join(10.0)
    submitting.join(10.0)
    assert handed.is_set() and not dropping.is_alive() and not submitting.is_alive()


def test_results_read_handwriting_records_what_read_it_in_run_json(tmp_path):
    record_dir = tmp_path / ".crator"
    record_dir.mkdir()
    (record_dir / "run.json").write_text(json.dumps({"handwriting": {"engine": "local", "choice": "offline"}}), encoding="utf-8")
    assert not hw_card.record_device(tmp_path)  # the reading left nothing to record
    device = hw_card.DeviceRecord(used="card", name="Test Card 8GB", lines=12, output="columns")
    hw_card.write_device_file(record_dir, device)
    assert hw_card.record_device(tmp_path)
    summary = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))
    assert summary["handwriting"]["engine"] == "local" and summary["handwriting"]["device"] == device.as_dict()


def test_results_device_record_waits_for_another_writer_of_run_json_and_keeps_its_change(tmp_path):
    """record_device reads, changes and writes run.json under runstore.summary_lock (ADR-056 C11): another process that
    holds the lock and changes run.json meanwhile (a files job's counts, another reading's record) keeps its change."""
    import subprocess
    import sys
    import threading
    import time

    record_dir = tmp_path / ".crator"
    record_dir.mkdir()
    (record_dir / "run.json").write_text(json.dumps({"handwriting": {"engine": "local"}}), encoding="utf-8")
    hw_card.write_device_file(record_dir, hw_card.DeviceRecord(used="card", name="Test Card 8GB", lines=3))
    held = tmp_path / "held"
    writer = subprocess.Popen([sys.executable, "-c", (
        "import json, sys, time\n"
        f"sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})\n"
        "from pathlib import Path\n"
        "from src.generic.runstore import summary_lock\n"
        f"folder = Path({str(tmp_path)!r})\n"
        "with summary_lock(folder):\n"
        f"    Path({str(held)!r}).write_text('x')\n"
        "    time.sleep(1.5)\n"
        "    path = folder / '.crator' / 'run.json'\n"
        "    summary = json.loads(path.read_text(encoding='utf-8'))\n"
        "    summary['counts'] = {'total': 7}\n"
        "    summary['handwriting']['engine'] = 'ai-unsure'\n"
        "    path.write_text(json.dumps(summary), encoding='utf-8')\n")])
    try:
        deadline = time.monotonic() + 30
        while not held.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        answer = []
        recording = threading.Thread(target=lambda: answer.append(hw_card.record_device(tmp_path)))
        recording.start()
        time.sleep(0.5)
        assert recording.is_alive()  # waits for the other writer
        recording.join(30)
        assert answer == [True]
    finally:
        writer.wait(30)
    summary = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))
    assert summary["counts"] == {"total": 7} and summary["handwriting"]["engine"] == "ai-unsure"
    assert summary["handwriting"]["device"]["name"] == "Test Card 8GB"


def test_an_earlier_readings_device_record_is_not_taken_for_this_one(scans, template, tmp_path, monkeypatch, capsys):
    out = tmp_path / "again"
    out.mkdir()
    hw_card.write_device_file(out, hw_card.DeviceRecord(used="card", name="An earlier card", lines=5))
    monkeypatch.setattr(hw_card, "provider_available", lambda: False)
    _rows, _lines, record = _run(scans, template, out, "auto", capsys)
    assert record["used"] == "processor" and record["name"] == ""
