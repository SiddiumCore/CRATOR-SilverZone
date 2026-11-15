"""Handwriting on the graphics card (src/generic/hw_card.py, ADR-059): the readings must be the processor's, whatever
the card does. The card is played by tests/fake_card.py (the real recogniser on the processor, with noise, deaths,
hangs, slow-downs and refusals); the real card process is exercised by the acceptance runs on the owner's batches.

Invented words only (checked against the owner's readings)."""

from __future__ import annotations

import math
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


def _card(reader, setup_extra=None, link=None, delay=0.0, audit=True, check_delay=0.0, processes=1, reread_delay=0.0):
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
        if not reread_delay:
            return _now(reader.read_groups, lines, groups, charsets)
        future = Future()  # back later, from another thread (as a reader process's answer comes back)

        def run():
            time.sleep(reread_delay)
            try:
                future.set_result(reader.read_groups(lines, groups, charsets))
            except BaseException as exc:
                future.set_exception(exc)

        threading.Thread(target=run, daemon=True).start()
        return future

    def check(packed, widths, rows):
        """The processor's columns for the very batch the card read (as hw_card.audit_in_worker), in a thread."""
        future = Future()

        def run():
            try:
                if check_delay:
                    time.sleep(check_delay)
                x = hw_card.build_batch(packed, widths, rows)
                start = time.perf_counter()
                probs = reader.session.run(None, {reader.input_name: x})[0]
                future.set_result((np.ascontiguousarray(probs[: len(widths)][:, :, np.asarray(cols)]), time.perf_counter() - start))
            except BaseException as exc:
                future.set_exception(exc)

        threading.Thread(target=run, daemon=True).start()
        return future

    card = hw_card.CardReader(setup=setup, tables=tables, prepare=prepare, read_groups=read_groups,
                              assemble=hl.assemble_rows, decode=hl.decode_merged, near=hl.near_decision,
                              record=record, on_change=changes.append, audit=check if audit else None,
                              processes=lambda: processes, link_factory=link or ThreadLink)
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
    assert not hl.near_decision(clear, [0.95], hw_card.EPS)
    assert hl.near_decision(np.array([[0.502, 0.498]], np.float32), [0.95], hw_card.EPS)  # two groups 0.004 apart
    assert hl.near_decision(clear, [0.905], hw_card.EPS)  # a character 0.005 from 0.90
    # At the guard's eps since window 1 (0.016): 0.015 apart is near, as is a character 0.015 from 0.90 (not at 0.01).
    assert hw_card.EPS == 0.016
    assert hl.near_decision(np.array([[0.5075, 0.4925]], np.float32), [0.95], hw_card.EPS)
    assert not hl.near_decision(np.array([[0.5075, 0.4925]], np.float32), [0.95], 0.01)
    assert hl.near_decision(clear, [0.915], hw_card.EPS) and not hl.near_decision(clear, [0.915], 0.01)
    assert not hl.near_decision(np.array([[0.509, 0.491]], np.float32), [0.95], hw_card.EPS)  # 0.018 apart


def test_the_guard_covers_what_the_limit_lets_through_plus_the_gap_to_the_unchecked_lines():
    """Window 1 (ADR-059 item 32). The checks bound the drift of the CHECKED lines; the unchecked ones are about 20
    times as many, and by the fit over 73 readings (largest ~ 2.9e-4 ln(checks) + c) their largest drift lies about
    2.9e-4 x ln 20 = 8.7e-4 above: an additive gap. A decision changes only at a drift of EPS / 2. A card drifting k
    times this one scales both; the limit keeps it up to k = AUDIT_LIMIT / 1.48e-3 (the largest checked drift seen in
    a reading), and its largest unchecked drift must then still be under EPS / 2: 7.9e-3 against 8e-3, thin by
    construction (beyond it the limit drops the card). The limit holds the checked maximum projected for 15 lakh
    sheets (2.5e-3) twice."""
    largest_checked = 1.48e-3  # measured: window 1, NVIDIA GeForce RTX 4060, DirectML 1.15.4
    gap = 2.9e-4 * math.log(20)  # measured: the fit's slope, times ln of unchecked lines over checked ones
    k = hw_card.AUDIT_LIMIT / largest_checked
    assert k * (largest_checked + gap) <= hw_card.EPS / 2
    assert hw_card.AUDIT_LIMIT >= 2 * 2.5e-3
    assert hw_card.WATCH_DRIFT < hw_card.AUDIT_LIMIT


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
    # 0.1 % of each probability, the distribution summing to 1 again: within the check's limit (5e-3) on a group
    # of look-alikes; the card measured on the owner's sheets differed by at most 1.5e-3.
    card, record, _ = _card(reader, {"noise": 1e-3, "seed": 7})
    assert card.start()
    try:
        assert _strip(_read_all(card, sheets)) == _strip(expected)
    finally:
        card.close()
    assert not record.dropped and record.largestDrift < hw_card.AUDIT_LIMIT


def test_a_card_that_drifts_is_caught_before_any_of_its_values_is_used(reader, sheets, expected):
    """Off by up to 0.05 on every batch: the first batch of every shape is checked before any value of it is used."""
    card, record, changes = _card(reader, {"bad_after": 0, "bad_noise": 0.05})
    assert card.start()
    rows = _read_all(card, sheets)
    card.close()
    assert _strip(rows) == _strip(expected)
    assert record.dropped and record.wrong and "did not match" in record.reason and changes
    assert not any(getattr(r, "card_unchecked", False) for r in rows) and record.lines == 0


def test_a_card_off_by_0_004_on_its_checked_batches_is_kept_and_changes_no_reading(reader, sheets, expected, monkeypatch):
    """Window 1: 0.004 on every frame of every batch (over the watch level 0.0025, under the limit 0.005). The card
    is not dropped; the checks over the watch level are counted; every reading is the processor's (a decision can
    change only at EPS / 2, and the guard reads again what lies within EPS)."""
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)  # every batch checked: each sees the 0.004
    card, record, _ = _card(reader, {"bad_after": 0, "bad_shift": 0.004})
    assert card.start()
    rows = _read_all(card, sheets * 2)
    card.close()
    assert _strip(rows) == _strip(expected * 2)
    assert record.used == "card" and not record.dropped and not record.wrong and record.lines > 0
    assert 0.0035 < record.largestDrift <= hw_card.AUDIT_LIMIT and 0 < record.auditsOverWatch <= record.audits
    assert "0.0025" in hw_card.checks_line(record) and f"{record.auditsOverWatch} over the watch level" in hw_card.checks_line(record)


def test_a_card_off_by_0_006_is_dropped_as_wrong_and_marks_what_it_read_unchecked(reader, sheets, expected, monkeypatch):
    """Window 1: right on every shape's first (checked) batch, then 0.006 on every frame (over the limit 0.005). A
    check catches it: dropped as wrong; the sheets it read before without their own batch checked are marked, so the
    reading reads them again (tests/test_hw_reader.py follows it to the end)."""
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    card, record, _ = _card(reader, {"bad_after": 0, "bad_shift": 0.006, "bad_seen_only": True})
    assert card.start()
    rows = []
    for k, crops in enumerate(sheets * 6):  # one sheet at a time: the same batch shapes again and again
        if k == 24:
            monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)  # from here every batch is checked
        rows.append(card.submit(crops, None).result(timeout=60))
    card.close()
    assert _strip(rows) == _strip(expected * 6)
    assert record.dropped and record.wrong and "did not match" in record.reason and record.largestDrift > hw_card.AUDIT_LIMIT
    assert any(getattr(r, "card_unchecked", False) for r in rows[:24])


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
    # Graphics built into the processor is tried when it is all there is: the floor keeps it only if it is faster.
    assert hw_adapters.choose([_adapter(0, "Intel UHD Graphics 770", 0x8086, 0.125)])[0].index == 0
    # Only the Basic Render Driver: no card, no driver, or a remote desktop session.
    assert hw_adapters.choose([rtx[3]]) == (None, "no graphics card this reader can use was found")
    assert hw_adapters.choose([])[1] == "no graphics card this reader can use was found"
    both = [_adapter(0, "Intel UHD Graphics 770", 0x8086, 0.125), _adapter(1, "NVIDIA GeForce GTX 1650", 0x10DE, 4)]
    assert hw_adapters.choose(both)[0].index == 1
    small = [_adapter(0, "Intel UHD Graphics 770", 0x8086, 0.125), _adapter(1, "NVIDIA GeForce GT 710", 0x10DE, 1)]
    assert hw_adapters.choose(small)[0].index == 1  # below 2 GiB: tried as built-in graphics is, the most memory first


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
    assert [o.name for o in columns.get_outputs()] == [hw_columns.first_output_name(model), hw_columns.OUTPUT, hw_columns.MASS]
    name = full.get_inputs()[0].name
    for crops in sheets[:3]:
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=True)
        for width, members in prep["groups"]:
            packed = np.zeros((len(members), 48, width), np.uint8)
            for j, i in enumerate(members):
                packed[j, :, : prep["lines"][i].shape[1]] = prep["lines"][i]
            x = hw_card.build_batch(packed, [prep["lines"][i].shape[1] for i in members], len(members))
            whole = full.run(None, {name: x})[0]
            got, mass = columns.run([hw_columns.OUTPUT, hw_columns.MASS], {name: x})
            assert got.dtype == whole.dtype and np.array_equal(got, whole[:, :, cols])
            assert np.abs(mass - 1).max() < 1e-4 and np.abs(mass - whole.sum(axis=2)).max() < 1e-4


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


# ---------------------------------------------------------------------------------------- wrong answers (review 2)


@pytest.mark.parametrize("knob", ["nan_at", "inf_at", "zeros_at", "shape_at", "dtype_at", "mass_at", "id_at", "garbage_at"])
def test_an_answer_that_is_not_right_in_form_drops_the_card_and_changes_no_reading(reader, sheets, expected, knob):
    """Not a number, infinite, all zero, the wrong shape or type, probabilities not summing to 1, another batch's id, or
    not an answer at all: a wrong answer, at once, whichever batch it is (the card cannot know which are checked)."""
    card, record, _ = _card(reader, {knob: 3, knob.replace("_at", "_every"): True})
    assert card.start()
    rows = _read_all(card, sheets * 2)
    card.close()
    assert _strip(rows) == _strip(expected * 2)
    assert record.dropped and record.wrong, (knob, record.reason)
    assert hw_card.device_line(record).startswith("The graphics card gave a wrong answer (")


def test_nan_from_the_card_never_reaches_a_reading(reader, sheets, expected):
    """Review 2, F1: NaN frames in every batch passed the guard, the unclear flag and the audit (3 of 24 values changed,
    none flagged, the card never dropped)."""
    card, record, _ = _card(reader, {"nan_at": 0, "nan_every": True})
    assert card.start()
    rows = _read_all(card, sheets)
    card.close()
    assert _strip(rows) == _strip(expected)
    assert record.wrong and record.lines == 0


def test_the_guard_counts_a_value_that_is_not_a_number_as_near():
    clear = np.array([[0.9, 0.1], [0.05, 0.95]], np.float32)
    assert hl.near_decision(np.array([[np.nan, 0.1], [0.05, 0.95]], np.float32), [0.95], 0.01)
    assert hl.near_decision(clear, [float("nan")], 0.01)
    assert hl.near_decision(np.array([[np.inf, 0.1]], np.float32), [0.95], 0.01)
    assert not hl.near_decision(clear, [0.95], 0.01)


def test_an_answer_check_spells_out_what_is_wrong():
    good = np.full((2, 20, 4), 0.1, np.float32)
    mass = np.ones((2, 20), np.float32)
    assert hw_card.answer_problem(good, mass, 2, 160, 4) == ""
    bad = good.copy()
    bad[0, 0, 0] = np.nan
    assert "not numbers" in hw_card.answer_problem(bad, mass, 2, 160, 4)
    assert "shape" in hw_card.answer_problem(good[:, :-1], mass, 2, 160, 4)
    assert "shape" in hw_card.answer_problem(good.astype(np.float64), mass, 2, 160, 4)
    assert "sum to 1" in hw_card.answer_problem(good, mass * 0.5, 2, 160, 4)
    assert "outside 0..1" in hw_card.answer_problem(good + 1.0, mass, 2, 160, 4)
    assert "add up" in hw_card.answer_problem(np.full((2, 20, 4), 0.3, np.float32), mass, 2, 160, 4)
    assert np.isnan(hw_card.audit_drift(bad, good, [(np.arange(4), np.array([0, 2]))] * 2))


def test_no_value_of_a_batch_shape_is_used_before_the_processor_has_checked_that_shape(reader, sheets, expected):
    """Review 2, F2a: every batch shape (rows x width) is checked against the processor before any of its values counts."""
    used_before_check = []
    card, record, _ = _card(reader, check_delay=0.5)
    original = card._apply

    def watching(batch, cols, checked):
        if batch.shape not in card._proven:
            used_before_check.append(batch.shape)
        original(batch, cols, checked)

    card._apply = watching
    assert card.start()
    rows = _read_all(card, sheets * 2)
    card.close()
    assert _strip(rows) == _strip(expected * 2)
    assert not used_before_check and record.audits >= record.shapes >= 1 and not record.dropped


def test_a_card_going_wrong_after_its_checks_marks_what_it_read_unchecked(reader, sheets, expected, monkeypatch):
    """Review 2, F2b: right for its first batches, then off by up to 0.3 on every batch. Values it gave in batches
    not themselves checked are marked: when a check (here: one of the random ones, after a while) catches the card,
    the reading reads those sheets again on the processor (tests/test_hw_reader.py follows it to the end)."""
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    card, record, _ = _card(reader, {"bad_after": 12, "bad_noise": 0.9})
    assert card.start()
    rows = []
    for k, crops in enumerate(sheets * 10):
        if k == 60:
            monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)  # from here every batch is checked: the card is caught
        rows.append(card.submit(crops, None).result(timeout=60))
    card.close()
    want = _strip(expected * 10)
    got = _strip(rows)
    changed = [s for s in range(len(want)) if want[s] != got[s]]
    assert record.wrong and "did not match" in record.reason
    assert changed and all(getattr(rows[s], "card_unchecked", False) for s in changed)


def test_a_card_spilling_on_some_batch_shapes_only_is_dropped(reader, monkeypatch):
    """Review 2, F3: 51 times slower on its wide batches only, its short ones as fast as ever (the strikes were reset
    by any normal batch: the card was never dropped)."""
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    long = _crop("Tolvane Brisk Zerith Quolm Vexmor", 1)
    short = _crop("77", 2, box=False)
    crops = [long, short, long, short]
    want = reader.read(crops, CHARSETS)
    card, record, _ = _card(reader, {"slow_after": 12, "slow_width": 300})
    assert card.start()
    rows = [card.submit(crops, None).result(timeout=120) for _ in range(80)]
    card.close()
    assert all(_strip([r])[0] == _strip([want])[0] for r in rows)
    assert record.dropped and "slower" in record.reason


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _simulate(rates, minutes=30.0, pending=10 ** 6, in_flight=40, step=0.05, gain=1.0, feed=None):
    """The speed probe in a simulated run: ``rates(t)`` gives (sheets a second with the card, without it) at t seconds
    after the card's start; sheets finish at the rate of the path they took (the card's, or the processor's during a
    probe once the pipeline has turned over). ``feed(t)``: how fast the bubble reading straightens sheets; when it is
    the slower, sheets finish at its rate and are handed out having waited for it (a reading starved by its feed).
    Returns the record, the probe and when the card was found slower."""
    clock = _Clock()
    record = hw_card.DeviceRecord(name="Test card")
    probe = hw_card.SpeedProbe(record, pending, clock=clock)
    probe.gain = gain  # a reading with values read once: hw_card.READ_ONCE_GAIN

    def hand(waited):
        try:
            return probe.route(waited)
        except TypeError:  # the probe before the fed-run rules is not told
            return probe.route()

    for _ in range(in_flight):
        hand(False)
    owed, slower_at = 0.0, None
    while clock.now - 1000.0 < minutes * 60:
        t = clock.now - 1000.0
        with_card, without = rates(t)
        under_way = probe._probe is not None and clock.now >= probe._probe + 2.0
        rate, waited = (without if under_way else with_card), False
        if feed is not None and feed(t) < rate:
            rate, waited = feed(t), True
        owed += rate * step
        while owed >= 1.0:
            owed -= 1.0
            probe.finished()
            hand(waited)
        if probe.slower and slower_at is None:
            slower_at = t
            break
        clock.now += step
    return record, probe, slower_at


def test_a_card_that_slows_the_run_from_its_start_is_dropped_within_about_three_minutes():
    record, probe, slower_at = _simulate(lambda t: (10.0, 20.0))
    assert slower_at is not None and slower_at <= 4 * 60, slower_at
    verdicts = [p["verdict"] for p in record.probes]
    assert verdicts == ["slower with the card", "slower with the card"]
    assert "10.0 sheets a second with the card against 20.0 without it" in probe.slower


def test_a_card_that_makes_the_run_faster_is_kept_and_probed_ever_more_rarely():
    record, probe, slower_at = _simulate(lambda t: (30.0, 15.0), minutes=40)
    assert slower_at is None and not probe.slower
    at = [p["at"] for p in record.probes]
    assert all(p["verdict"] == "faster with the card" for p in record.probes)
    # The first probe after the card's steady reading (its first sheet back, CARD_WARM, PROBE_WARMUP); clearly faster:
    # the next ones 15 minutes apart.
    assert at[0] < hw_card.CARD_WARM + hw_card.PROBE_WARMUP + 10 and all(b - a >= hw_card.PROBE_LATER for a, b in zip(at, at[1:]))
    lost = sum(p["seconds"] * (1 - p["without"] / p["withCard"]) for p in record.probes)
    assert lost / (40 * 60) <= 0.03  # the price: the time the probes cost, at most 3% of a 40-minute run


BOUND = hw_card.PROBE_SETTLE_MAX + hw_card.PROBE_MEASURE_MAX if hasattr(hw_card, "PROBE_SETTLE_MAX") else 100.0


def test_a_run_fed_slowly_at_its_start_probes_only_after_the_card_reads_steadily():
    """ADR-059 item 33, fed runs (the 1-lakh run's finding): the handwriting is fed by the bubble reading and its first sheets come
    back late (nothing for 120 s). The first probe starts only after the card has read steadily (its first sheet back,
    CARD_WARM, PROBE_WARMUP), its stretch stays within the bound, it finds the card faster, and the record says why it
    started then. (Before: a probe at 60 s with no sheet back, a settle of 1.5 x in flight / 0.1, a stretch of minutes.)"""
    record, probe, slower_at = _simulate(lambda t: (0.0, 0.0) if t < 120 else (30.0, 15.0), minutes=8)
    assert slower_at is None and record.probes, record.probes
    first = record.probes[0]
    assert first["at"] >= 120 + 30 + 60 - 1, first
    assert all(p["seconds"] <= BOUND for p in record.probes), record.probes
    assert first["verdict"] == "faster with the card" and "steady reading" in first.get("why", ""), first


def test_a_probe_s_stretch_never_lasts_longer_than_its_bound_and_no_verdict_is_no_failure():
    """Many sheets in flight and a slow card (5 a second) give a settle of minutes by 1.5 x in flight / rate: capped at
    PROBE_SETTLE_MAX, settle + measure at most 100 s. The processor reads almost nothing meanwhile (0.2 a second): too
    few sheets for a verdict: "no verdict", never a failure, and the card reads on."""
    record, probe, slower_at = _simulate(lambda t: (5.0, 0.2), minutes=20, in_flight=400)
    assert record.probes and all(p["seconds"] <= BOUND for p in record.probes), record.probes
    assert all(p["verdict"] == "no verdict" for p in record.probes), record.probes
    assert slower_at is None and not probe.slower


def test_the_card_s_window_holds_no_dead_time():
    """Nothing comes back for 50 s, then the card reads 10 sheets a second against the processor's 9. The "with" rate is
    the card's steady 10 (its window begins after the first sheet back and CARD_WARM), never diluted by the start's dead
    time into a "slower" verdict."""
    record, probe, slower_at = _simulate(lambda t: (0.0, 0.0) if t < 50 else (10.0, 9.0), minutes=6)
    assert record.probes, record.probes
    first = record.probes[0]
    assert first["withCard"] >= 9.5 and first["verdict"] != "slower with the card", record.probes
    assert all(p["verdict"] != "slower with the card" for p in record.probes) and slower_at is None


def test_a_reading_starved_by_its_feed_keeps_a_faster_card():
    """The bubble reading straightens 10 sheets a second; the card could read 30, the processor 25: both windows show
    only the feed's 10. With values read once the stretch counts x 1.13, so 10 against 11.3 would read as "slower" twice
    and drop a card that is faster. The sheets handed out had waited for their straightening: no verdict, the card kept."""
    record, probe, slower_at = _simulate(lambda t: (30.0, 25.0), minutes=12, gain=hw_card.READ_ONCE_GAIN, feed=lambda t: 10.0)
    assert slower_at is None and not probe.slower, record.probes
    assert all(p["verdict"] != "slower with the card" for p in record.probes), record.probes


def test_several_probes_in_a_row_each_from_a_steady_window_and_within_the_bound():
    """The 1-lakh run's loop: after a probe the card's window restarts at its end plus its settle; with a settle of
    minutes the next probe's window began in the future, its rate was 0 and its settle minutes again. A run fed slowly at
    its start (nothing for 120 s), the card 1.2 times the processor (so a probe every 5 minutes): every probe's window
    with the card lies in the past (never in the future), holds 50 sheets or more, its stretch stays within the bound,
    and every verdict is the card's."""
    record, probe, slower_at = _simulate(lambda t: (0.0, 0.0) if t < 120 else (18.0, 15.0), minutes=25)
    assert len(record.probes) >= 3, record.probes
    for p in record.probes:
        assert p.get("withWindow", 0) > 0 and p["sheetsWithCard"] >= hw_card.PROBE_MIN_SHEETS, p
        assert p["seconds"] <= BOUND and p["verdict"] == "faster with the card", p
    assert slower_at is None


def test_with_values_read_once_the_probe_counts_the_layer_by_its_factor():
    """R2 (ADR-059 item 35): a probe's stretch is read plain; with values read once the processor run that would replace
    the card is READ_ONCE_GAIN (1.13) times the stretch. A card 1.05 times the stretch passes without values read once
    and fails with them (under 0.95 x 1.13), twice in a row: dropped, the corrected figure in its reason; 1.10 times
    passes. Each probe records the factor it applied."""
    record, probe, slower_at = _simulate(lambda t: (21.0, 20.0), minutes=12)
    assert slower_at is None and not probe.slower and record.probes and all(p["factor"] == 1.0 for p in record.probes)
    record, probe, slower_at = _simulate(lambda t: (21.0, 20.0), minutes=12, gain=hw_card.READ_ONCE_GAIN)
    assert slower_at is not None and slower_at <= 4 * 60, slower_at
    assert [p["verdict"] for p in record.probes] == ["slower with the card", "slower with the card"]
    assert all(p["factor"] == hw_card.READ_ONCE_GAIN and abs(p["without"] - 20.0) < 1.5 for p in record.probes), record.probes
    assert "measured x 1.13 for the values read once), in two probes in a row" in probe.slower, probe.slower
    record, probe, slower_at = _simulate(lambda t: (22.0, 20.0), minutes=12, gain=hw_card.READ_ONCE_GAIN)
    assert slower_at is None and not probe.slower, record.probes
    assert all(p["verdict"] != "slower with the card" for p in record.probes), record.probes


def test_a_card_merely_short_of_work_is_kept():
    """The sheet threads are the limit: as many sheets finish with the card as without it. Never dropped."""
    record, probe, slower_at = _simulate(lambda t: (25.0, 25.0), minutes=30)
    assert slower_at is None and record.probes and all(p["verdict"] == "as fast with the card" for p in record.probes)
    at = [p["at"] for p in record.probes]
    assert all(b - a >= hw_card.PROBE_AGAIN for a, b in zip(at, at[1:]))  # not clearly faster: every 5 minutes


def test_a_card_that_turns_slow_in_mid_run_is_dropped_by_the_next_probes():
    record, probe, slower_at = _simulate(lambda t: (30.0, 20.0) if t < 600 else (12.0, 20.0), minutes=60)
    assert slower_at is not None and 600 < slower_at <= 600 + hw_card.PROBE_AGAIN + 4 * 60, slower_at
    assert record.probes[0]["verdict"] == "faster with the card" and record.probes[-1]["verdict"] == "slower with the card"


def test_no_verdict_with_too_few_sheets_left_or_in_a_window():
    record, probe, slower_at = _simulate(lambda t: (10.0, 20.0), pending=60, in_flight=40)  # 2 x in flight not left
    assert not record.probes and slower_at is None
    # Under 50 sheets in the card's window: since the fed-run rules no probe even starts (no stretch to read on the
    # processor for nothing); the card reads on.
    record, probe, slower_at = _simulate(lambda t: (0.5, 1.0), minutes=20)
    assert not record.probes and slower_at is None


def test_a_run_found_slower_with_the_card_drops_it_with_the_measured_reason(reader, sheets, expected, monkeypatch):
    """The reader's side: once the probe finds the run slower with the card (twice), the card is dropped, in its own
    thread, with the measured reason on screen and the figures in run.json; with PROBE_ACT off (measurements) it stays."""
    from concurrent.futures import ThreadPoolExecutor

    from src.generic import handwriting

    for act in (False, True):
        monkeypatch.setattr(hw_card, "PROBE_ACT", act)
        card, record, changes = _card(reader)
        assert card.start()
        zone = handwriting.LocalZoneReader.__new__(handwriting.LocalZoneReader)
        zone.targets = [(f"v{k}", [0, 0, 520, 70], cs) for k, cs in enumerate(CHARSETS)]
        zone.charsets, zone.quiet, zone.not_read, zone.processes = list(CHARSETS), None, None, 4
        zone._pools, zone._sizes, zone._load = [ThreadPoolExecutor(2)], [2], [0]
        zone._lock, zone._closed, zone.card, zone.device = threading.Lock(), False, card, record
        zone.probe = hw_card.SpeedProbe(record, 10 ** 6)
        zone.probe.slower = "12.0 sheets a second with the card against 20.0 without it, in two probes in a row"
        rows = [zone.submit(crops).result(timeout=60) for crops in sheets[:2]]
        deadline = time.monotonic() + 10
        while act and not record.dropped and time.monotonic() < deadline:
            time.sleep(0.05)
        card.close()
        zone._pools[0].shutdown()
        assert _strip(rows) == _strip(expected[:2])
        if act:
            assert record.dropped and record.reason == hw_card.SLOWER and "12.0 sheets a second" in record.detail
            assert hw_card.device_line(record) == ("The graphics card stopped (this run was slower with the card than "
                                                   "without it); reading continues on the processor")
        else:
            assert not record.dropped


def test_the_probe_changes_no_check(reader, sheets, expected, monkeypatch):
    """Probes send some sheets to the processor; the card's own checks go on exactly as without them: every batch of a
    shape not yet checked is checked before its values are used, and (AUDIT_RATE 1 here) every other batch too."""
    from concurrent.futures import ThreadPoolExecutor

    from src.generic import handwriting

    monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    for name, value in (("PROBE_WARMUP", 0.3), ("PROBE_SETTLE", 0.1), ("PROBE_MEASURE", 0.4), ("PROBE_MEASURE_MAX", 0.5),
                        ("PROBE_ON", 0.6), ("CARD_WARM", 0.1), ("PROBE_AGAIN", 0.3), ("PROBE_LATER", 0.3),
                        ("PROBE_CONFIRM", 0.3), ("PROBE_MIN_SHEETS", 1)):
        monkeypatch.setattr(hw_card, name, value)
    monkeypatch.setattr(hw_card, "PROBE_ACT", False)  # probes measured, the card kept: the checks are what is looked at

    def reading(with_probes):
        card, record, _ = _card(reader)
        answered, used_unproven = [], []
        apply, answer = card._apply, card._answer

        def applying(batch, cols, checked):
            if batch.shape not in card._proven:
                used_unproven.append(batch.shape)
            apply(batch, cols, checked)

        def answering(bid, cols, mass, seconds):
            answered.append(bid)
            answer(bid, cols, mass, seconds)

        card._apply, card._answer = applying, answering
        assert card.start()
        zone = handwriting.LocalZoneReader.__new__(handwriting.LocalZoneReader)
        zone.targets = [(f"v{k}", [0, 0, 520, 70], cs) for k, cs in enumerate(CHARSETS)]
        zone.charsets, zone.quiet, zone.not_read, zone.processes = list(CHARSETS), None, None, 4
        zone._pools, zone._sizes, zone._load = [ThreadPoolExecutor(2)], [2], [0]
        zone._lock, zone._closed, zone.card, zone.device = threading.Lock(), False, card, record
        zone.probe = hw_card.SpeedProbe(record, 10 ** 6) if with_probes else None
        work = sheets * 3
        rows = [zone.submit(crops).result(timeout=60) for crops in work]  # one at a time: the run lasts, probes come
        card.close()
        zone._pools[0].shutdown()
        assert _strip(rows) == _strip(expected * 3)
        return record, answered, used_unproven

    plain, plain_answered, plain_unproven = reading(False)
    probed, probed_answered, probed_unproven = reading(True)
    assert not plain_unproven and not probed_unproven
    assert plain.audits == len(plain_answered) and probed.audits == len(probed_answered)
    assert probed.sheetsProbe > 0 and probed.probes and plain.sheetsProbe == 0


def test_the_processors_check_of_a_batch_is_not_the_cards_silence(reader, sheets, expected, monkeypatch):
    """Review 2, F5: the card answers at once; the processor's check of a batch may take long (a slow processor) and
    does not count against the card's answering time."""
    monkeypatch.setattr(hw_card, "BATCH_TIMEOUT", 1.5)  # the processor's checks take 3 s each here
    card, record, _ = _card(reader, check_delay=3.0)
    assert card.start()
    rows = _read_all(card, sheets * 2)
    card.close()
    assert _strip(rows) == _strip(expected * 2)
    assert not record.dropped and record.audits > 0


def test_a_check_that_never_comes_back_does_not_leave_sheets_waiting(reader, sheets, expected, monkeypatch):
    """A reader process stuck on a check: the batches held for it would wait for ever. The card is dropped and the
    sheets are read on the processor."""
    monkeypatch.setattr(hw_card, "CHECK_TIMEOUT", 1.0)
    card, record, _ = _card(reader, check_delay=3600)
    assert card.start()
    rows = _read_all(card, sheets, timeout=60)
    card.close()
    assert _strip(rows) == _strip(expected)
    assert record.dropped and "did not come back" in record.reason and not record.wrong


# ---------------------------------------------------------------------------------------- the diff read again


def test_a_check_whose_reader_process_died_drops_the_card_and_leaves_no_sheet_waiting(reader, sheets, expected):
    """The reader process running a check killed (its future fails, as a broken process pool's does)."""
    card, record, _ = _card(reader)

    def dead(packed, widths, rows):
        future = Future()
        future.set_exception(RuntimeError("A process in the process pool was terminated abruptly"))
        return future

    card._audit = dead
    assert card.start()
    rows = _read_all(card, sheets, timeout=60)
    card.close()
    card.close()  # twice: nothing
    assert _strip(rows) == _strip(expected)
    assert record.dropped and "could not check" in record.reason and not record.wrong


def test_the_card_cannot_tell_a_checked_batch_from_another(reader, sheets, monkeypatch):
    """What the card is sent has no flag; whether a batch is checked is drawn after it answered, from a generator seeded
    by the operating system (two readings draw differently)."""
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)  # every batch of a known shape checked too: all look the same
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)
    sent = []
    card, record, _ = _card(reader)
    original = card._link_factory

    def recording(setup):
        link = original(setup)
        send = link.send

        def spy(message):
            sent.append(message)
            send(message)

        link.send = spy
        return link

    card._link_factory = recording
    assert card.start()
    for crops in sheets * 3:  # one sheet at a time: the same batch shapes again and again
        card.submit(crops, None).result(timeout=60)
    card.close()
    batches = [m for m in sent if m[0] == "batch"]
    assert batches and all(len(m) == 5 for m in batches)  # ("batch", id, packed, widths, rows): nothing else
    assert record.audits > record.shapes  # random checks beyond each shape's first happened
    other, _r, _c = _card(reader)
    assert [card._random.random() for _ in range(8)] != [other._random.random() for _ in range(8)]


# ---------------------------------------------------------------------------------------- the merge's run under load


def test_a_card_dropped_while_a_sheet_finishes_gives_that_sheet_the_processors_reading(reader, sheets, expected):
    """A sheet's last values had come from the card and its finish was under way when the card was dropped (another
    thread: a wrong answer, a check). The drop sends the sheet to the processor whole; the finish must then wait for
    that reading, not hand over the card's values as if they were the processor's (and as checked)."""
    card, record, _ = _card(reader, {"bad_after": 0, "bad_noise": 0.9}, audit=False, reread_delay=0.5)
    original, assemble = card._finish, card._assemble
    dropped, from_processor = [], []

    def finishing(sheet):
        if not dropped:  # the first finish: the card is dropped right before it takes the lock
            dropped.append(sheet)
            card._fail("the graphics card stopped answering")
        original(sheet)

    def assembling(prep, decoded):  # where each line's value comes from (the text alone may happen to agree)
        cpu = dropped[0].cpu
        from_processor.append(all(i in cpu and decoded[i] is cpu[i] for i in range(len(decoded))))
        return assemble(prep, decoded)

    card._finish, card._assemble = finishing, assembling
    assert card.start()
    rows = card.submit(sheets[0], None).result(timeout=60)
    card.close()
    assert dropped and record.dropped and record.sheetsReread == 1
    assert from_processor == [True]  # once, and every line the processor's
    assert _strip([rows]) == _strip([expected[0]]) and not getattr(rows, "card_unchecked", False)


def test_a_check_under_way_when_the_card_is_dropped_still_catches_a_wrong_card(reader, sheets, monkeypatch):
    """The card read a sheet unchecked (its shapes were proven), then a check was under way when the card was dropped
    for another reason. That check still counts: it finds the card wrong after the drop, and the reading (which closes
    the card before it takes the list of sheets to read again) reads what the card read unchecked again."""
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    card, record, changes = _card(reader, {"bad_after": 0, "bad_noise": 0.9, "bad_seen_only": True})
    assert card.start()
    card.submit(sheets[0], None).result(timeout=60)  # each shape's first batch: checked, and right
    unchecked = card.submit(sheets[0], None).result(timeout=60)  # the same shapes: used unchecked (and wrong)
    assert getattr(unchecked, "card_unchecked", False) and not record.wrong
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 1.0)
    check, started = card._audit, threading.Event()

    def slow_check(packed, widths, rows):
        future = Future()

        def run():
            started.set()
            time.sleep(1.0)
            try:
                future.set_result(check(packed, widths, rows).result())
            except BaseException as exc:
                future.set_exception(exc)

        threading.Thread(target=run, daemon=True).start()
        return future

    card._audit = slow_check
    third = card.submit(sheets[0], None)
    assert started.wait(30)
    card._fail("the graphics card stopped answering")  # dropped for another reason while that check is under way
    third.result(timeout=60)
    told = len(changes)
    card.close()  # waits for the check under way
    assert record.wrong and "did not match" in record.reason and len(changes) == told + 1


def test_a_small_reading_is_read_on_the_processor_and_says_from_when_the_card_pays_off(monkeypatch):
    """Review 2 (small runs): with every batch shape checked before its first use, a reading of a few hundred sheets
    gains nothing from the card; a re-read of a few sheets from Results must never wait for it."""
    monkeypatch.setattr(hw_card, "provider_available", lambda: True)
    monkeypatch.setattr(hw_adapters, "list_adapters", lambda: [_adapter(0, "NVIDIA GeForce RTX 4060", 0x10DE, 8)])
    setup, record = hw_card.decide("auto", 12)
    assert setup is None and record.used == "processor"
    assert hw_card.device_line(record) == f"Reading handwriting on the processor (12 sheets: the graphics card pays off from about {hw_card.MIN_SHEETS} sheets)"
    setup, record = hw_card.decide("auto", hw_card.MIN_SHEETS)
    assert setup is not None and record.name == "NVIDIA GeForce RTX 4060"
    monkeypatch.setattr(hw_card, "provider_available", lambda: False)  # no card part installed: nothing to explain
    assert hw_card.decide("auto", 12)[1].reason == ""
