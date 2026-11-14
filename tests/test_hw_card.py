"""Handwriting on the graphics card (src/generic/hw_card.py, ADR-059): the readings must be the processor's, whatever
the card does. The card is played by tests/fake_card.py (the real recogniser on the processor, with noise, deaths,
hangs, slow-downs and refusals); the real card process is exercised by the acceptance runs on the owner's batches.

Invented words only (checked against the owner's readings)."""

from __future__ import annotations

import os
import random
import threading
import time
from concurrent.futures import Future
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import handwriting_local as hl
from src.generic import hw_adapters, hw_card, hw_runloop

pytestmark = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")

WORDS = ["Tolvane Brisk", "Zerith Quolm", "Vexmor Dalin", "Orlu Penvast", "Kestrine Wolde", "9183746250", "4402", "77"]
CHARSETS = ["name", "digits", "text", "mobile"]


def _crop(text: str, seed: int, box: bool = True) -> np.ndarray:
    rng = random.Random(seed)
    image = np.full((70, 520), 255, np.uint8)
    if box:
        cv2.rectangle(image, (4, 6), (515, 62), 0, 2)
    scale = rng.uniform(0.8, 1.2)
    cv2.putText(image, text, (14 + rng.randint(0, 20), 46), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, scale, 30, 2, cv2.LINE_AA)
    noise = np.random.default_rng(seed).integers(0, 18, image.shape, dtype=np.uint8)
    return cv2.subtract(image, noise)


def _sheets(count: int = 8):
    sheets = []
    for s in range(count):
        crops = []
        for k, charset in enumerate(CHARSETS):
            if (s + k) % 5 == 4:
                crops.append(_crop("", s * 10 + k))  # a blank box
            else:
                word = WORDS[(s + k) % len(WORDS)]
                crops.append(_crop(word if charset not in ("digits", "mobile") else word[:6] if word.isdigit() else "4402", s * 10 + k))
        sheets.append(crops)
    return sheets


@pytest.fixture(scope="module")
def reader():
    return hl.LocalTextReader.load()


@pytest.fixture(scope="module")
def sheets():
    return _sheets()


@pytest.fixture(scope="module")
def expected(reader, sheets):
    return [reader.read(crops, CHARSETS) for crops in sheets]


def _now(fn, *args) -> Future:
    future: Future = Future()
    try:
        future.set_result(fn(*args))
    except BaseException as exc:
        future.set_exception(exc)
    return future


def _card(reader, setup_extra=None, link=None, delay=0.0):
    from fake_card import ThreadLink

    vocab = reader.vocab
    cols = hl.card_columns(vocab)
    tables = hw_card.charset_tables(cols, {cs: reader._table(cs) for cs in hl.CHARSETS})
    setup = {"cols": cols, **(setup_extra or {})}
    record = hw_card.DeviceRecord(name="Test card")
    changes = []

    def prepare(crops, scales):
        if delay:
            time.sleep(delay)
        return _now(hl.analyse_crops, crops, CHARSETS, scales, None, True)

    def read_groups(prep, groups):
        lines = {i: prep["lines"][i] for _w, members in groups for i in members}
        charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
        return _now(reader.read_groups, lines, groups, charsets)

    card = hw_card.CardReader(setup=setup, tables=tables, prepare=prepare, read_groups=read_groups,
                              assemble=hl.assemble_rows, decode=hl.decode_merged, near=hl.near_decision,
                              record=record, on_change=changes.append, link_factory=link or ThreadLink)
    return card, record, changes


def _read_all(card, sheets, timeout=120):
    futures = [card.submit(crops, None) for crops in sheets]
    return [future.result(timeout=timeout) for future in futures]


def _strip(rows):
    """What the reading writes: text and the unclear / crossed flags ('conf' is not kept anywhere)."""
    return [[{k: r[k] for k in ("text", "low", "blank", "crossed")} for r in sheet] for sheet in rows]


# ---------------------------------------------------------------------------------------- the reader's own parts


def test_the_split_reader_gives_exactly_the_whole_readers_rows(reader, sheets, expected):
    for crops, want in zip(sheets, expected):
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False)
        lines = dict(enumerate(prep["lines"]))
        charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
        decoded = reader.read_groups(lines, prep["groups"], charsets)
        rows = hl.assemble_rows(prep, [decoded[i] for i in range(len(prep["lines"]))], crops, None)
        assert rows == want


def test_ctc_decode_is_the_merge_then_the_decode(reader):
    probs = np.random.default_rng(1).dirichlet(np.ones(len(reader.vocab)), size=30).astype(np.float32)
    for charset in hl.CHARSETS:
        table = reader._table(charset)
        assert hl.ctc_decode(probs, table) == hl.decode_merged(hl.merge_groups(probs, table), table)


def test_near_decision_sees_close_frames_and_the_unclear_threshold():
    clear = np.array([[0.9, 0.1], [0.05, 0.95]], np.float32)
    assert not hl.near_decision(clear, [0.95], 0.01)
    assert hl.near_decision(np.array([[0.502, 0.498]], np.float32), [0.95], 0.01)  # two groups 0.004 apart
    assert hl.near_decision(clear, [0.905], 0.01)  # a character 0.005 from 0.90


def test_quiet_values_keep_their_text_and_skip_only_the_flags(reader, sheets):
    for crops in sheets:
        loud = reader.read(crops, CHARSETS)
        quiet = reader.read(crops, CHARSETS, quiet=[True] * len(crops))
        assert [r["text"] for r in quiet] == [r["text"] for r in loud]
        assert not any(r["crossed"] for r in quiet)


# ---------------------------------------------------------------------------------------- the card, well and badly


def test_a_card_that_matches_the_processor_reads_exactly_what_it_reads(reader, sheets, expected):
    card, record, _ = _card(reader)
    assert card.start()
    try:
        assert _strip(_read_all(card, sheets)) == _strip(expected)
    finally:
        card.close()
    assert record.used == "card" and not record.dropped and record.lines > 0


def test_a_card_whose_numbers_differ_slightly_still_gives_the_processors_readings(reader, sheets, expected):
    # 3e-4 a column: at most about 1.5e-3 on a group of look-alikes, within the audit limit (2.5e-3); the card
    # measured on the owner's sheets differed by at most 9.6e-4.
    card, record, _ = _card(reader, {"noise": 3e-4, "seed": 7})
    assert card.start()
    try:
        assert _strip(_read_all(card, sheets)) == _strip(expected)
    finally:
        card.close()
    assert not record.dropped and record.largestDrift < hw_card.AUDIT_LIMIT


def test_a_card_that_drifts_is_caught_by_the_self_check_and_dropped(reader, sheets, expected):
    card, record, changes = _card(reader, {"audit_noise": 0.05})
    assert card.start()
    rows = _read_all(card, sheets)
    card.close()
    assert _strip(rows) == _strip(expected)
    assert record.dropped and "did not match" in record.reason and changes


@pytest.mark.parametrize("knob", ["die_after", "error_after"])
def test_a_card_that_dies_mid_run_loses_no_sheet_and_changes_no_reading(reader, sheets, expected, knob):
    card, record, _ = _card(reader, {knob: 1})
    assert card.start()
    rows = _read_all(card, sheets * 3)
    card.close()
    assert _strip(rows) == _strip(expected * 3)
    assert record.dropped and record.sheetsReread > 0
    assert hw_card.device_line(record).startswith("The graphics card stopped (")


def test_a_card_that_stops_answering_is_dropped_by_the_watchdog(reader, sheets, expected, monkeypatch):
    monkeypatch.setattr(hw_card, "BATCH_TIMEOUT", 1.0)
    monkeypatch.setattr(hw_card, "FIRST_SHAPE_TIMEOUT", 1.0)
    card, record, _ = _card(reader, {"hang_after": 2})
    assert card.start()
    start = time.monotonic()
    rows = _read_all(card, sheets * 2)
    card.close()
    assert _strip(rows) == _strip(expected * 2)
    assert record.dropped and "stopped answering" in record.reason
    assert time.monotonic() - start < 60


def test_a_card_that_spills_into_system_memory_is_dropped(reader, monkeypatch):
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    crops = [_crop("Tolvane Brisk", 1)] * 4
    sheets = [crops] * 160
    want = reader.read(crops, CHARSETS)
    card, record, _ = _card(reader, {"slow_after": 8})
    assert card.start()
    rows = _read_all(card, sheets, timeout=300)
    card.close()
    assert all(_strip([r])[0] == _strip([want])[0] for r in rows)
    assert record.dropped and "slower" in record.reason


def test_a_busy_card_or_one_that_runs_on_the_processor_is_refused_with_the_reason(reader):
    for knob, words in (("busy", "in use by another reading"), ("wrong_provider", "the graphics card could not be used")):
        card, record, _ = _card(reader, {knob: True})
        assert card.start() is False
        assert record.used == "processor" and words in record.reason
        assert hw_card.device_line(record) == f"Reading handwriting on the processor ({record.reason})"


def test_never_more_batches_wait_on_the_card_than_it_takes_at_once(reader, sheets, monkeypatch):
    seen = []
    in_flight = []
    card, record, _ = _card(reader)
    original = card._send

    def counting(width, items):
        in_flight.append(len(card._batches))
        original(width, items)

    card._send = counting
    assert card.start()
    _read_all(card, sheets * 3)
    card.close()
    assert in_flight and max(in_flight) <= hw_card.IN_FLIGHT - 1


def test_an_error_in_the_card_readers_own_code_falls_back_instead_of_hanging(reader, sheets, expected):
    card, record, _ = _card(reader)
    calls = []

    def broken(width, items):
        calls.append(width)
        raise RuntimeError("a fault in the sender")

    card._send = broken
    assert card.start()
    rows = _read_all(card, sheets * 2, timeout=120)
    card.close()
    assert calls and _strip(rows) == _strip(expected * 2)
    assert record.dropped and "failed" in record.reason


def test_a_real_card_process_killed_mid_run(reader, sheets, expected):
    """The card as a real child process, ended from outside (as Task Manager or a crash would) while sheets wait on it:
    it answers two batches, then holds the rest, and is killed."""
    from fake_card import fake_card

    made = {}

    def link(setup):
        made["link"] = hw_card.ProcessLink({**setup, "process": True, "hang_after": 2}, target=fake_card)
        return made["link"]

    card, record, _ = _card(reader, link=link)
    assert card.start()
    futures = [card.submit(crops, None) for crops in sheets * 4]
    deadline = time.monotonic() + 120
    while record.lines == 0 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert record.lines > 0  # the card was reading
    os.kill(made["link"].pid, 9)
    rows = [future.result(timeout=180) for future in futures]
    card.close()
    assert _strip(rows) == _strip(expected * 4)
    assert record.dropped and record.sheetsReread > 0


def test_the_card_lock_lets_one_reading_have_a_card(tmp_path):
    if os.name != "nt":
        pytest.skip("Windows named locks")
    held = hw_card._card_lock("test-card-lock-0001")
    assert held not in (None, True)
    import multiprocessing

    with multiprocessing.get_context("spawn").Pool(1) as pool:
        assert pool.apply(_other_reading_tries, ("test-card-lock-0001",)) is False
    import ctypes

    ctypes.WinDLL("kernel32").ReleaseMutex(ctypes.c_void_p(held))


def _other_reading_tries(luid):
    return hw_card._card_lock(luid) is not None


# ---------------------------------------------------------------------------------------- choosing the card


def _adapter(index, name, vendor, gib, software=False, luid=None):
    return hw_adapters.Adapter(index, name, vendor, int(gib * (1 << 30)), software, luid or f"{index:016x}")


def test_the_card_is_chosen_deliberately():
    rtx = [_adapter(0, "NVIDIA GeForce RTX 4060", 0x10DE, 8), _adapter(1, "NVIDIA GeForce RTX 4060", 0x10DE, 8),
           _adapter(2, "NVIDIA GeForce RTX 4060", 0x10DE, 8), _adapter(3, "Microsoft Basic Render Driver", 0x1414, 0, True)]
    assert hw_adapters.choose(rtx)[0].index == 0  # the virtual displays' second listings of the same card are not chosen
    assert hw_adapters.choose([_adapter(0, "Intel UHD Graphics 770", 0x8086, 0.125)])[0] is None  # integrated graphics
    assert hw_adapters.choose([rtx[3]])[0] is None
    assert hw_adapters.choose([])[1] == "no graphics card was found"
    both = [_adapter(0, "Intel UHD Graphics 770", 0x8086, 0.125), _adapter(1, "NVIDIA GeForce GTX 1650", 0x10DE, 4)]
    assert hw_adapters.choose(both)[0].index == 1


def test_the_card_list_is_read_without_error():
    for adapter in hw_adapters.list_adapters():  # empty off Windows
        assert isinstance(adapter.name, str) and adapter.index >= 0


def test_plain_onnxruntime_means_the_processor_without_a_fault(monkeypatch):
    import onnxruntime

    monkeypatch.setattr(onnxruntime, "get_available_providers", lambda: ["CPUExecutionProvider"])
    assert hw_card.provider_available() is False


# ---------------------------------------------------------------------------------------- the run loop


def test_a_sheet_is_reported_only_after_the_fsync_that_covers_it(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(hw_runloop.os, "fsync", lambda fd: events.append("fsync"))
    writer = hw_runloop.CheckpointWriter(tmp_path / "c.jsonl", lambda row: events.append(row["path"]), seconds=60, rows=3)
    for k in range(7):
        writer.add({"path": f"s{k}"})
    assert events == ["fsync", "s0", "s1", "s2", "fsync", "s3", "s4", "s5"]
    writer.close()
    assert events[-2:] == ["fsync", "s6"]
    assert len((tmp_path / "c.jsonl").read_text(encoding="utf-8").splitlines()) == 7


def test_a_quiet_moment_still_reports_within_the_fsync_interval(tmp_path):
    seen = []
    writer = hw_runloop.CheckpointWriter(tmp_path / "c.jsonl", lambda row: seen.append(row["path"]), seconds=0.2, rows=100)
    writer.add({"path": "only"})
    deadline = time.monotonic() + 3
    while not seen and time.monotonic() < deadline:
        time.sleep(0.05)
    writer.close()
    assert seen == ["only"]


def test_rows_are_on_disk_before_they_are_reported(tmp_path):
    path = tmp_path / "c.jsonl"
    checked = []

    def durable(row):
        checked.append(row["path"] in path.read_text(encoding="utf-8"))

    writer = hw_runloop.CheckpointWriter(path, durable, seconds=60, rows=2)
    for k in range(4):
        writer.add({"path": f"s{k}"})
    writer.close()
    assert checked == [True] * 4


def test_the_threads_get_a_bounded_window_of_sheets():
    from concurrent.futures import ThreadPoolExecutor

    running, peak, lock = [0], [0], threading.Lock()

    def work(item):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.002)
        with lock:
            running[0] -= 1
        return item * 2

    with ThreadPoolExecutor(16) as executor:
        out = {item: future.result() for item, future in hw_runloop.completed_in_window(executor, work, range(300), 5)}
    assert out == {item: item * 2 for item in range(300)} and peak[0] <= 5


# ---------------------------------------------------------------------------------------- the card's column output


def test_the_column_model_gives_the_full_outputs_columns_bit_for_bit(reader, sheets):
    """The model the card reads (hw_columns: the shipped model plus one Gather) gives exactly the columns of the full
    output; on the processor here, on the card in the card process's self-check."""
    import onnxruntime as ort

    from src.generic import hw_columns

    source = hl.model_source()
    model = bytes(source) if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
    cols = hl.card_columns(reader.vocab)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    full = ort.InferenceSession(model, options, providers=["CPUExecutionProvider"])
    columns = ort.InferenceSession(hw_columns.with_columns(model, cols), options, providers=["CPUExecutionProvider"])
    assert [o.name for o in columns.get_outputs()] == [hw_columns.first_output_name(model), hw_columns.OUTPUT]
    name = full.get_inputs()[0].name
    for crops in sheets[:3]:
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=True)
        for width, members in prep["groups"]:
            packed = np.zeros((len(members), 48, width), np.uint8)
            for j, i in enumerate(members):
                packed[j, :, : prep["lines"][i].shape[1]] = prep["lines"][i]
            x = hw_card.build_batch(packed, [prep["lines"][i].shape[1] for i in members], len(members))
            want = full.run(None, {name: x})[0][:, :, cols]
            got = columns.run([hw_columns.OUTPUT], {name: x})[0]
            assert got.dtype == want.dtype and np.array_equal(got, want)


def test_bytes_that_are_not_a_model_are_refused_so_the_card_reads_the_full_output():
    from src.generic import hw_columns

    for junk in (b"", b"not a model", bytes(range(256))):
        with pytest.raises(ValueError):
            hw_columns.with_columns(junk, [1, 2, 3])


def test_a_card_that_does_not_take_the_column_output_reads_the_full_output_and_says_why(reader, sheets, expected):
    card, record, _ = _card(reader, {"output": "full", "output_why": "the graphics card did not take the column output (Fail)"})
    assert card.start()
    try:
        assert _strip(_read_all(card, sheets)) == _strip(expected)
    finally:
        card.close()
    assert record.used == "card" and record.output == "full" and "did not take" in record.outputReason
    assert record.as_dict()["output"] == "full"


def test_the_self_check_moves_the_card_to_the_full_output(reader, sheets, expected):
    card, record, changes = _card(reader, {"output": "columns", "full_at": 2})
    assert card.start()
    assert record.output == "columns"
    try:
        assert _strip(_read_all(card, sheets * 2)) == _strip(expected * 2)
    finally:
        card.close()
    assert record.output == "full" and "not its full output" in record.outputReason and changes
    assert not record.dropped and hw_card.device_line(record).startswith("Reading handwriting on the graphics card")


# ---------------------------------------------------------------------------------------- the hybrid


def test_the_processor_reads_beside_the_card_with_a_quarter_of_the_readers_kept_for_it():
    assert [hw_card.processor_slots(n) for n in (0, 1, 2, 4, 7, 16)] == [0, 0, 1, 3, 5, 12]


def test_a_card_with_more_than_it_can_read_is_the_limit(reader, monkeypatch):
    monkeypatch.setattr(hw_card, "SATURATED_LINES", 8)
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    monkeypatch.setattr(hw_card, "IN_FLIGHT", 2)  # the fake card, in one thread, takes two from its pipe at once
    card, record, _ = _card(reader, {"sleep": 0.3})
    assert card.start()
    assert not card.saturated()  # nothing to read yet
    seen = []
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            seen.append(card.saturated())
            time.sleep(0.01)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        _read_all(card, _sheets(24))
    finally:
        stop.set()
        watcher.join()
        card.close()
    assert any(seen) and not card.saturated()
    assert not hw_card.processor_beside(card, 0, 16)  # closed: never the limit


def test_sheets_are_read_beside_the_card_only_while_it_keeps_its_speed(reader):
    card, record, _ = _card(reader)
    shape = (8, 320)
    for _ in range(hw_card.QUIET_RUNS):
        card._pace(shape, 0.010)  # the shape's quiet times
    assert card.beside_allowed == 0
    for _ in range(3 * hw_card.PACE_WINDOW):
        card._pace(shape, 0.0105)  # 5 % slower: calm
    assert card.beside_allowed == 3 and record.besideMost == 3
    for _ in range(hw_card.PACE_WINDOW):
        card._pace(shape, 0.0140)  # 40 % slower: the readers beside it take what the card process needs
    assert card.beside_allowed == 1
    assert not hw_card.processor_beside(card, 1, 16)  # one already beside it: no more
    for _ in range(hw_card.PACE_WINDOW):
        card._pace(shape, 0.0115)  # between: as it is
    assert card.beside_allowed == 1
