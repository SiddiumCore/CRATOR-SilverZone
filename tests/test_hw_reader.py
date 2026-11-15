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
    _fake(monkeypatch, noise=1e-3)  # within the check's limit on look-alike groups (see test_hw_card)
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
    _fake(monkeypatch, noise=1e-3)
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
    assert summary["handwriting"]["engine"] == "local" and summary["handwriting"]["device"] == {**device.as_dict(), "reading": "Results"}


def test_run_json_says_what_each_reading_of_a_batch_used(tmp_path):
    """Review 2, F6b: a run read on the card and finished by a later small reading on the processor said "processor"
    only. Every reading is kept (the run's and each re-read), the latest as ``device``."""
    stage, record_dir = tmp_path / "stage", tmp_path / ".crator"
    stage.mkdir()
    record_dir.mkdir()
    hw_card.write_device_file(stage, hw_card.DeviceRecord(used="card", name="Test Card 8GB", lines=900, output="columns"))
    run_record = hw_card.with_device({"engine": "local"}, stage, history=tmp_path)
    (record_dir / "run.json").write_text(json.dumps({"handwriting": run_record}), encoding="utf-8")
    hw_card.write_device_file(record_dir, hw_card.DeviceRecord(used="processor"))  # the rest, read from Results
    assert hw_card.record_device(tmp_path)
    handwriting = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))["handwriting"]
    assert [(d["reading"], d["used"]) for d in handwriting["devices"]] == [("run", "card"), ("Results", "processor")]
    assert handwriting["device"]["used"] == "processor" and handwriting["devices"][0]["lines"] == 900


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


@pytest.fixture(scope="module")
def many(tmp_path_factory, template):
    """48 sheets (more batches, the same batch shapes again and again) and their reading on the processor."""
    folder = tmp_path_factory.mktemp("many")
    for k in range(24):
        for source in sorted((ROOT / "inputs").glob("Input_*.jp*g")):
            shutil.copyfile(source, folder / f"copy_{k}_{source.name}")
    out = tmp_path_factory.mktemp("many_cpu")
    handwriting.run_handwriting_extraction(folder, out, template, engine="local", local_processes=2, info_threads=2)
    return folder, (out / handwriting.FINAL_FILE).read_bytes()


def _watch_revocation(monkeypatch, catch_after=None, check_after=None, then=None):
    """The sheets the card read unchecked (noted) and those of them written before the card was caught. With
    ``catch_after``, the card is caught (a check finding it wrong) right after that many of them were written; with
    ``check_after``, from then on every batch is checked, ``then()`` is called (it lets more sheets go to the card),
    and the reading waits until a check has caught the card."""
    import time

    from src.generic import hw_runloop

    seen = {"unchecked": set(), "written": [], "cards": []}
    note, add, start = hw_runloop.Revocation.note, hw_runloop.Revocation.add, hw_card.CardReader.start

    def noting(self, key, readings):
        if getattr(readings, "card_unchecked", False):
            seen["unchecked"].add(key)
        note(self, key, readings)

    def adding(self, writer, item, key, row):
        written = add(self, writer, item, key, row)
        if written and key in seen["unchecked"] and not self.wrong:
            seen["written"].append(key)
            if catch_after is not None and len(seen["written"]) == catch_after:
                seen["cards"][0]._wrong("its results did not match the processor's closely enough")
            if check_after is not None and len(seen["written"]) == check_after:
                monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)
                if then is not None:
                    then()
                deadline = time.monotonic() + 60
                while not seen["cards"][0].failed and time.monotonic() < deadline:
                    time.sleep(0.05)  # the other sheets are all under way: their next batch is checked
        return written

    def starting(self):
        seen["cards"].append(self)
        return start(self)

    monkeypatch.setattr(hw_runloop.Revocation, "note", noting)
    monkeypatch.setattr(hw_runloop.Revocation, "add", adding)
    monkeypatch.setattr(hw_card.CardReader, "start", starting)
    return seen


def test_a_card_caught_after_giving_wrong_answers_has_what_it_read_unchecked_read_again(many, template, tmp_path, monkeypatch, capsys):
    """Review 2, F2b: a card right on every batch shape's first (checked) batch and wrong after it; no random check
    catches it; then an answer that is not a number does. Every sheet it read without its own batch checked is read
    again on the processor and its row replaced: handwriting.jsonl is the processor's, byte for byte.

    How many such sheets there are when the not-a-number comes depends on the machine: on a busy one the shapes' first
    checks may not be back yet, so none (the merge's run under load: sheetsRevoked 0, rightly). What must hold is that
    every one of them is read again; the next test makes sure there are some."""
    scans, baseline = many
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    _fake(monkeypatch, bad_after=0, bad_noise=0.9, bad_seen_only=True, nan_at=5)
    seen = _watch_revocation(monkeypatch)
    rows, lines, record = _run(scans, template, tmp_path / "wrong", "auto", capsys)
    assert rows == baseline
    assert record["wrong"] and record["sheetsRevoked"] == len(seen["unchecked"]), (record, len(seen["unchecked"]))
    assert any("gave a wrong answer" in line for line in lines)
    checkpoint = (tmp_path / "wrong" / handwriting.CHECKPOINT_FILE).read_text(encoding="utf-8")
    assert ('{"crator": "revoked"' in checkpoint) == bool(seen["written"])


def _run_all(scans, template, out, capsys):
    """The reading with the card, its whole output (the log's lines) and the device record."""
    capsys.readouterr()
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2, device="auto")
    output = capsys.readouterr().out.splitlines()
    record = json.loads((out / hw_card.DEVICE_FILE).read_text(encoding="utf-8"))
    return (out / handwriting.FINAL_FILE).read_bytes(), output, record


def test_a_card_off_by_0_004_is_kept_changes_nothing_and_the_log_says_its_checks(many, template, tmp_path, monkeypatch, capsys):
    """Window 1: 0.004 on every frame of every batch (over the watch level, under the limit): not dropped, the
    processor's handwriting.jsonl byte for byte, and run.json's record and the log say the checks over the watch level."""
    scans, baseline = many
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.5)
    _fake(monkeypatch, bad_after=0, bad_shift=0.004)
    rows, output, record = _run_all(scans, template, tmp_path / "watched", capsys)
    assert rows == baseline
    assert record["used"] == "card" and not record["dropped"] and not record["wrong"]
    assert 0 < record["auditsOverWatch"] <= record["audits"] and record["largestDrift"] <= hw_card.AUDIT_LIMIT
    said = [line for line in output if line.startswith("Handwriting checks against the processor: ")]
    assert said == [f"Handwriting checks against the processor: {record['audits']} checks, largest difference "
                    f"{record['largestDrift']:.3g} (wrong over 0.005), {record['auditsOverWatch']} over the watch level 0.0025"]


def test_a_card_off_by_0_006_is_caught_and_what_it_read_unchecked_is_read_again(many, template, tmp_path, monkeypatch, capsys):
    """Window 1: right on every shape's first batch, then 0.006 on every frame (over the limit, under EPS / 2). No
    random check while the first 24 sheets are read (the other 24 wait); once two rows it read unchecked are written,
    every batch is checked and the other sheets go: the first check of a known shape catches it. Dropped as wrong,
    every sheet it read unchecked read again (those two revoked), the processor's handwriting.jsonl byte for byte.

    The first 24 go to the card one after another (each once the one before is answered): every batch then holds one
    sheet's lines, so from the second sheet on its shapes are known and read unchecked. (All 24 at once, as before,
    their lines shared a few batches of shapes mostly new, all checked: on a busy machine fewer than two unchecked rows,
    the gate waited its 120 s, and on cdf0c7d the speed probe, due by then, read the rest on the processor.) No speed
    probe: every sheet is the card's."""
    import threading

    scans, baseline = many
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)  # small batches: the same shapes again and again
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    monkeypatch.setattr(hw_card, "PROBE_WARMUP", 1e9)
    _fake(monkeypatch, bad_after=0, bad_shift=0.006, bad_seen_only=True)
    gate, lock, count = threading.Event(), threading.Lock(), [0]
    answered = {0: threading.Event()}
    answered[0].set()
    submit = handwriting.LocalZoneReader.submit

    def gated(self, crops, *args, **kwargs):
        with lock:
            count[0] += 1
            n = count[0]
            answered[n] = threading.Event()
        if n > 24:
            gate.wait(120)
            return submit(self, crops, *args, **kwargs)
        assert answered[n - 1].wait(60), n  # one after another
        future = submit(self, crops, *args, **kwargs)
        future.add_done_callback(lambda _future: answered[n].set())
        return future

    monkeypatch.setattr(handwriting.LocalZoneReader, "submit", gated)
    seen = _watch_revocation(monkeypatch, check_after=2, then=gate.set)
    rows, output, record = _run_all(scans, template, tmp_path / "off", capsys)
    assert len(seen["written"]) == 2 and rows == baseline
    assert record["wrong"] and record["dropped"] and "did not match" in record["reason"] and record["largestDrift"] > hw_card.AUDIT_LIMIT
    assert record["sheetsRevoked"] == len(seen["unchecked"]) >= 2, record
    assert any("gave a wrong answer (its results did not match" in line for line in output)
    from src.generic.hw_runloop import revoked_keys

    revoked = set()
    for line in (tmp_path / "off" / handwriting.CHECKPOINT_FILE).read_text(encoding="utf-8").splitlines():
        revoked.update(revoked_keys(line) or [])
    assert set(seen["written"]) <= revoked


def test_rows_the_card_read_unchecked_are_taken_back_when_it_is_caught_after_they_were_written(many, template, tmp_path, monkeypatch, capsys):
    """The order a busy machine may not reach in the test above, made certain: two rows the card read unchecked are in
    the checkpoint (counted as read) when a check catches the card. They are taken back by a revoke line, read again
    on the processor, and the reading ends with the processor's handwriting.jsonl."""
    scans, baseline = many
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    _fake(monkeypatch, bad_after=0, bad_noise=0.9, bad_seen_only=True)
    seen = _watch_revocation(monkeypatch, catch_after=2)
    rows, lines, record = _run(scans, template, tmp_path / "caught", "auto", capsys)
    assert len(seen["written"]) == 2 and rows == baseline
    assert record["wrong"] and record["sheetsRevoked"] == len(seen["unchecked"]) >= 2, record
    from src.generic.hw_runloop import revoked_keys

    revoked = set()
    for line in (tmp_path / "caught" / handwriting.CHECKPOINT_FILE).read_text(encoding="utf-8").splitlines():
        revoked.update(revoked_keys(line) or [])
    assert set(seen["written"]) <= revoked


def test_revoked_rows_do_not_count_after_a_crash_on_continue_or_in_a_partial_keep(scans, template, baseline, tmp_path):
    """Review 2, F2b: a crash right after the revocation: the continue reads the revoked sheets again, and a reading
    stopped there keeps only the rows that still count."""
    from src.generic.runstore import path_key

    out = tmp_path / "crashed"
    out.mkdir()
    good = [json.loads(line) for line in baseline.decode("utf-8").splitlines()]
    wrong = [dict(row, values={k: "Wrongly read" for k in row["values"]}) for row in good[:3]]
    with (out / handwriting.CHECKPOINT_FILE).open("w", encoding="utf-8") as handle:
        for row in wrong + good[3:]:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.write(json.dumps({"crator": "revoked", "keys": [path_key(row["path"]) for row in wrong]}) + "\n")
    assert set(handwriting.load_checkpoint(out / handwriting.CHECKPOINT_FILE)) == {path_key(row["path"]) for row in good[3:]}
    kept, _failed = handwriting.keep_partial_results(out, tmp_path / "partial")
    assert kept == len(good) - 3
    assert "Wrongly read" not in (tmp_path / "partial" / handwriting.FINAL_FILE).read_text(encoding="utf-8")
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2)
    assert (out / handwriting.FINAL_FILE).read_bytes() == baseline


def test_a_continue_reads_each_revoked_sheet_exactly_once(scans, template, baseline, tmp_path, monkeypatch):
    """A checkpoint with a revoke line and, after it, the processor's row of one of the revoked sheets (a crash in the
    middle of the re-reads): the continue reads the other revoked sheets, each once, and nothing else."""
    from src.generic.runstore import path_key

    out = tmp_path / "continue"
    out.mkdir()
    good = [json.loads(line) for line in baseline.decode("utf-8").splitlines()]
    wrong = [dict(row, values={k: "Wrongly read" for k in row["values"]}) for row in good[:3]]
    with (out / handwriting.CHECKPOINT_FILE).open("w", encoding="utf-8") as handle:
        for row in wrong + good[3:]:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.write(json.dumps({"crator": "revoked", "keys": [path_key(row["path"]) for row in wrong]}) + "\n")
        handle.write(json.dumps(good[1], ensure_ascii=False) + "\n")  # read again before the crash
    read = []
    original = handwriting.LocalZoneReader.submit

    def counting(self, crops, *args, **kwargs):
        read.append(len(crops))
        return original(self, crops, *args, **kwargs)

    monkeypatch.setattr(handwriting.LocalZoneReader, "submit", counting)
    handwriting.run_handwriting_extraction(scans, out, template, engine="local", local_processes=2, info_threads=2)
    assert len(read) == 2  # good[0] and good[2]: each once
    assert (out / handwriting.FINAL_FILE).read_bytes() == baseline
