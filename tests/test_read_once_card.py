"""ADR-059 item 35 (rule R, as ruled again: R2): printed values read once (ADR-061) only where the graphics card is
not in use. One question per new sheet, before it is planned: is the card in use (it reads the sheet, or a speed
probe's stretch reads it on the processor)? Yes: planned without the layer (every value read; nothing compared,
audited, taught or given). No (no card in the reading, or it was dropped): planned with it, as a processor run plans
it. The probe's verdict counts the layer by a factor (READ_ONCE_GAIN). The card played by tests/fake_card.py, the
invented sheets of tests/test_print_reuse.py."""

from __future__ import annotations

import hashlib
import json
import threading

import numpy as np
import pytest

from src.generic import handwriting, hw_card
from src.generic import handwriting_local as hl
from src.generic.print_library import CONFIRM, FIRST_AUDITS
from src.generic.print_reuse import PrintReuse, with_read_once
from tests.test_hw_reader import _fake, _watch_revocation
from tests.test_print_reuse import _read, _same_as_read, _sheets, _small_card_reading, _zone

pytestmark = pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")

needs_reader = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")

CARD_READ = "the graphics card was in use"  # why a sheet is planned without the layer (the reuse record)


def _watch(monkeypatch, before_submit=None):
    """Per sheet handed to the reader (``LocalZoneReader.submit``, in the sheet's own thread): whether it was planned
    with the layer (``PrintReuse.decide`` in that thread just before), whether the card took it (``CardReader.submit``
    inside), its route, and the values given. ``before_submit(reader, route, plan)`` runs first (a drop at that moment).
    Also every plan and the number of ``learned`` calls."""
    local = threading.local()
    lock = threading.Lock()
    seen = {"sheets": [], "plans": [], "learned": 0}
    decide, learned = PrintReuse.decide, PrintReuse.learned

    def deciding(self, *args, **kwargs):
        plan = decide(self, *args, **kwargs)
        local.plan = plan
        with lock:
            seen["plans"].append(plan)
        return plan

    def learning(self, plan, *args, **kwargs):
        with lock:
            seen["learned"] += 1
        return learned(self, plan, *args, **kwargs)

    card_submit = hw_card.CardReader.submit

    def card_submitting(self, *args, **kwargs):
        local.carded = True
        return card_submit(self, *args, **kwargs)

    submit = handwriting.LocalZoneReader.submit

    def submitting(self, crops, *args, **kwargs):
        local.carded = False
        plan, local.plan = getattr(local, "plan", None), None
        forced = before_submit(self, kwargs.get("route"), plan) if before_submit is not None else False
        try:
            return submit(self, crops, *args, **kwargs)
        finally:
            with lock:
                seen["sheets"].append({"planned": plan is not None, "carded": local.carded, "route": kwargs.get("route"),
                                       "given": sorted(plan.given) if plan is not None else [], "forced": bool(forced)})

    monkeypatch.setattr(PrintReuse, "decide", deciding)
    monkeypatch.setattr(PrintReuse, "learned", learning)
    monkeypatch.setattr(hw_card.CardReader, "submit", card_submitting)
    monkeypatch.setattr(handwriting.LocalZoneReader, "submit", submitting)
    return seen


def _never_both(seen):
    """The invariant (R2): a layer plan only on a processor ticket (no card in the reading, or it was dropped); so a
    sheet planned with the layer is never read by the card, and a sheet the card reads has no plan."""
    for sheet in seen["sheets"]:
        assert not (sheet["planned"] and sheet["carded"]), sheet
        assert not sheet["planned"] or sheet["route"] in (None, "processor"), sheet


def _device(folder):
    return json.loads((folder / hw_card.DEVICE_FILE).read_text(encoding="utf-8"))


def _first_given(plans):
    """For each value given at all: how many plans came before the first that gave it."""
    out = {}
    for i, plan in enumerate(plans):
        for column in plan.given:
            out.setdefault(column, i)
    return out


class _CountedProbe(hw_card.SpeedProbe):
    """The speed probe with the sheets handed out as its clock (one second a sheet): its stretch falls on the same
    sheets whatever the machine's speed. ``routes``: its answers in order."""

    routes: list = []

    def __init__(self, record, pending, clock=None):
        self._t = 0.0
        super().__init__(record, pending, clock=lambda: self._t)

    def route(self, waited=False):
        self._t += 1.0
        probing = super().route(waited)
        type(self).routes.append(probing)
        return probing


def _one_stretch(monkeypatch, start=20, measure=24):
    """One probe stretch, from the ``start``-th sheet handed out, about ``measure`` sheets long after its settle; never
    another, never a drop for speed."""
    _CountedProbe.routes = []
    monkeypatch.setattr(hw_card, "SpeedProbe", _CountedProbe)
    for name, value in (("PROBE_WARMUP", float(start)), ("CARD_WARM", 0.0), ("PROBE_ON", float(start)), ("PROBE_SETTLE", 2.0),
                        ("PROBE_MEASURE", float(measure)), ("PROBE_MEASURE_MAX", float(measure)), ("PROBE_SHEETS", 1),
                        ("PROBE_MIN_SHEETS", 1), ("PROBE_CONFIRM", 1e9), ("PROBE_AGAIN", 1e9), ("PROBE_LATER", 1e9)):
        monkeypatch.setattr(hw_card, name, value)


def _stretch(routes):
    """(first, last) index of the one run of True in ``routes``."""
    assert True in routes, routes
    first, last = routes.index(True), len(routes) - 1 - routes[::-1].index(True)
    assert all(routes[first:last + 1]) and not any(routes[:first]) and not any(routes[last + 1:]), routes
    return first, last


@needs_reader
def test_while_the_card_reads_every_sheet_is_planned_without_read_once_and_reads_as_if_unticked(tmp_path, monkeypatch):
    """Test a. The card reads every new sheet (no probe in this reading): no sheet has a plan; nothing compared,
    audited, taught or given; the readings are bit for bit those of the same template with "read it once" unticked;
    the reuse record, run.json's copy of it and the device record say so."""
    scans = _sheets(tmp_path / "scans", 24)
    _fake(monkeypatch, noise=1e-3)
    monkeypatch.setattr(hw_card, "PROBE_WARMUP", 1e9)
    card = dict(local_processes=2, info_threads=2, device="auto")
    unticked, _, _ = _read(tmp_path, scans, "unticked", _zone(read_once=()), monkeypatch, **card)
    seen = _watch(monkeypatch)
    once, record, _ = _read(tmp_path, scans, "once", _zone(), monkeypatch, **card)
    device = _device(tmp_path / "once")
    assert device["used"] == "card" and not device["dropped"], device
    assert len(seen["sheets"]) == 24 and any(sheet["carded"] for sheet in seen["sheets"])
    assert not seen["plans"] and seen["learned"] == 0, (len(seen["plans"]), seen["learned"])
    _never_both(seen)
    assert once == unticked
    assert not any(row.get("reused") for row in once.values())
    for column, counts in record["readOnce"].items():
        assert not any(counts.get(k) for k in ("reused", "audit", "read", "marked", "blank", "notTaughtByCard", "established")), (column, counts)
        assert counts["prints"] == 0, (column, counts)
    assert record["sheetsAuditedOnProcessor"] == 0
    assert record.get("sheets") == {"withReadOnce": 0, "withoutReadOnce": {CARD_READ: 24}}, record
    assert with_read_once({}, tmp_path / "once")["readOnce"].get("sheets") == record["sheets"]
    assert device.get("readOnce") is True and device.get("sheetsEveryValueRead") == 24, device


@needs_reader
@pytest.mark.parametrize("how", ["killed", "probe"])
def test_after_a_drop_the_rest_is_a_processor_run_with_read_once(tmp_path, monkeypatch, how):
    """Test b. The card is dropped mid-reading, by a kill or by the speed probe. Sheets planned after it use the layer;
    the sheets in flight (planned without it) are read whole and plain on the processor; every sheet is there exactly
    once; the counts add up; nothing is given before the layer learned what a processor run requires (its prints'
    readings and audits), and every value is the model's own reading (a value given differs in spaces at most)."""
    scans = _sheets(tmp_path / "scans", 60)
    plain, _, _ = _read(tmp_path, scans, "plain", _zone(read_once=()), monkeypatch)
    _small_card_reading(monkeypatch)
    monkeypatch.setattr(hw_card, "PROBE_WARMUP", 1e9)  # no probe stretch: the card reads until it is dropped
    if how == "killed":
        _fake(monkeypatch, noise=1e-3, die_after=6)
    else:
        _fake(monkeypatch, noise=1e-3)
        finished, ended = hw_card.SpeedProbe.finished, [0]

        def finishing(self):
            finished(self)
            ended[0] += 1
            if ended[0] == 12:
                self.slower = "slower in this test"  # as two probes in a row would find: the reader drops the card

        monkeypatch.setattr(hw_card.SpeedProbe, "finished", finishing)
    seen = _watch(monkeypatch)
    once, record, _ = _read(tmp_path, scans, "dropped", _zone(), monkeypatch, local_processes=2, info_threads=2, device="auto")
    device = _device(tmp_path / "dropped")
    assert device["dropped"] and (how == "killed" or device["reason"] == hw_card.SLOWER), device
    assert how == "probe" or device["sheetsReread"] > 0, device  # the sheets in flight at the kill, whole on the processor
    sheets = seen["sheets"]
    assert len(sheets) == 60 and set(once) == set(plain), (len(sheets), len(once))
    _never_both(seen)
    assert all(not sheet["planned"] for sheet in sheets if sheet["route"] == "card")
    after = [sheet for sheet in sheets if sheet["route"] == "processor"]
    assert after and all(sheet["planned"] for sheet in after), after
    assert any(row.get("reused") for row in once.values())  # the layer works after the drop
    _same_as_read(once, plain)
    first_given = _first_given(seen["plans"])  # a print's readings and its first audits come first, as on the processor
    assert first_given and all(first >= CONFIRM + FIRST_AUDITS for first in first_given.values()), first_given
    carded = sum(sheet["route"] == "card" for sheet in sheets)
    assert record["sheets"] == {"withReadOnce": len(after), "withoutReadOnce": {CARD_READ: carded}}, record
    assert len(after) + carded == 60 and len(seen["plans"]) == len(after) == seen["learned"]
    assert device["sheetsEveryValueRead"] == carded


@needs_reader
def test_a_probe_stretch_reads_plain_and_the_card_run_reads_as_if_unticked_on_every_sheet(tmp_path, monkeypatch):
    """Test c (R2). A speed probe's stretch: its sheets, read on the processor while the card is in use, have no plan,
    like every other sheet; the whole card run reads as the same template with "read it once" unticked, on EVERY sheet;
    no print learned; the probe's "without" rate is taken from the stretch's sheets and its verdict counts the layer by
    READ_ONCE_GAIN (recorded as the probe's factor; 1.0 for a template without values read once)."""
    scans = _sheets(tmp_path / "scans", 80)
    _small_card_reading(monkeypatch)
    _fake(monkeypatch, noise=1e-3)
    _one_stretch(monkeypatch)
    card = dict(local_processes=2, info_threads=2, device="auto")
    unticked, _, _ = _read(tmp_path, scans, "unticked", _zone(read_once=()), monkeypatch, **card)
    plain_probes = _device(tmp_path / "unticked")["probes"]
    _one_stretch(monkeypatch)
    seen = _watch(monkeypatch)
    once, record, _ = _read(tmp_path, scans, "stretch", _zone(), monkeypatch, **card)
    device = _device(tmp_path / "stretch")
    assert device["used"] == "card" and not device["dropped"], device
    routes = _CountedProbe.routes
    first, last = _stretch(routes)
    in_stretch = last - first + 1
    assert len(routes) == 80 and len(routes) - 1 - last >= 5, (len(routes), first, last)
    sheets = seen["sheets"]
    _never_both(seen)
    assert not any(sheet["planned"] for sheet in sheets) and not seen["plans"] and seen["learned"] == 0
    assert sum(sheet["route"] == "probe" for sheet in sheets) == in_stretch == device["sheetsProbe"]
    assert once == unticked  # every sheet, the stretch's too
    assert record["sheets"] == {"withReadOnce": 0, "withoutReadOnce": {CARD_READ: 80}}, record
    assert not any(counts.get("prints") for counts in record["readOnce"].values())
    probe = device["probes"][0]
    assert 0 < probe["sheetsWithout"] <= in_stretch and probe["factor"] == hw_card.READ_ONCE_GAIN, probe
    assert plain_probes and plain_probes[0]["factor"] == 1.0, plain_probes  # no value read once: as before
    assert device["sheetsRevoked"] == 0


@needs_reader
def test_never_both_at_the_edges_of_a_stretch_and_at_a_drop(tmp_path, monkeypatch):
    """The invariant on its own (R2): a layer plan only on a processor ticket, across a stretch's two edges and a drop;
    a sheet routed to the card whose card is dropped before it is read goes to the processor whole and plain; after the
    drop the layer works, learning as a processor run does (nothing was learned in the stretch)."""
    scans = _sheets(tmp_path / "scans", 80)
    plain, _, _ = _read(tmp_path, scans, "plain", _zone(read_once=()), monkeypatch)
    _small_card_reading(monkeypatch)
    _fake(monkeypatch, noise=1e-3)
    _one_stretch(monkeypatch)
    after_stretch = [0]

    def drop_at_the_eighth_card_sheet_after_the_stretch(reader, route, plan):
        if route == "card" and True in _CountedProbe.routes and reader.card is not None and not reader.card.failed:
            after_stretch[0] += 1
            if after_stretch[0] == 8:
                reader.card._fail("dropped by the test", "between the sheet's route and its reading")
                return True
        return False

    seen = _watch(monkeypatch, before_submit=drop_at_the_eighth_card_sheet_after_the_stretch)
    once, record, _ = _read(tmp_path, scans, "edges", _zone(), monkeypatch, local_processes=2, info_threads=2, device="auto")
    device = _device(tmp_path / "edges")
    assert device["dropped"] and device["reason"] == "dropped by the test", device
    _stretch(_CountedProbe.routes)
    sheets = seen["sheets"]
    assert len(sheets) == 80 and set(once) == set(plain)
    _never_both(seen)
    forced = [sheet for sheet in sheets if sheet["forced"]]
    assert len(forced) == 1 and not forced[0]["planned"] and not forced[0]["carded"], forced
    for sheet in sheets:
        assert sheet["planned"] == (sheet["route"] == "processor"), sheet
    after = [sheet for sheet in sheets if sheet["route"] == "processor"]
    assert after and any(sheet["given"] for sheet in after), after[:3]  # the layer works after the drop
    first_given = _first_given(seen["plans"])
    assert all(first >= CONFIRM + FIRST_AUDITS for first in first_given.values()), first_given  # learnt as a processor run
    _same_as_read(once, plain)
    in_use = sum(sheet["route"] in ("card", "probe") for sheet in sheets)
    assert record["sheets"] == {"withReadOnce": len(after), "withoutReadOnce": {CARD_READ: in_use}}, record


def _view(plan):
    return list(plan.skip), dict(plan.given), [(column, getattr(matched, "ident", None), audited) for column, _p, matched, audited in plan.pending]


@needs_reader
def test_without_a_card_the_plans_are_the_layer_s_own_in_the_sheets_order(tmp_path, monkeypatch):
    """Test d. No card (one sheet thread, no reader process): every sheet planned with the layer, in the sheets' order,
    and each plan exactly what a fresh layer gives when the same decisions and readings are replayed one after another
    (what the layer did before rule R: rule R changes nothing without a card). The reading keeps at least two sheet
    threads (readers + 2); one is made here so that the order is the sheets' own."""
    scans = _sheets(tmp_path / "scans", 24)
    calls, layers = [], []
    decide, learned = PrintReuse.decide, PrintReuse.learned
    pool = handwriting.ThreadPoolExecutor

    def one_sheet_thread(*args, **kwargs):
        if kwargs.get("thread_name_prefix") == "crator-handwriting":
            kwargs["max_workers"] = 1
        return pool(*args, **kwargs)

    monkeypatch.setattr(handwriting, "ThreadPoolExecutor", one_sheet_thread)

    def deciding(self, crops, page_to_original, streaks, marked, checked=True, page=None):
        layers.append(self)
        plan = decide(self, crops, page_to_original, streaks, marked, checked, page=page)
        calls.append(("decide", [np.array(c) for c in crops], np.array(page_to_original), list(marked), checked,
                      None if page is None else np.array(page), _view(plan)))
        return plan

    def learning(self, plan, values, unchecked_crops=()):
        calls.append(("learned", dict(values), list(unchecked_crops)))
        return learned(self, plan, values, unchecked_crops)

    monkeypatch.setattr(PrintReuse, "decide", deciding)
    monkeypatch.setattr(PrintReuse, "learned", learning)
    once, record, _ = _read(tmp_path, scans, "alone", _zone(), monkeypatch)
    assert [kind for kind, *_ in calls] == ["decide", "learned"] * 24
    layer = layers[0]
    targets = [("", [0, 0, 1, 1], "text")] * layer.count
    for column in layer.columns:
        targets[layer.index[column]] = (column, layer.rects[column], "text")
    monkeypatch.setattr(PrintReuse, "decide", decide)
    monkeypatch.setattr(PrintReuse, "learned", learned)
    fresh = PrintReuse(targets, layer.columns)
    plan = None
    for call in calls:
        if call[0] == "decide":
            _kind, crops, page_to_original, marked, checked, page, view = call
            plan = fresh.decide(crops, page_to_original, None, marked, checked, page=page)
            assert _view(plan) == view
        else:
            fresh.learned(plan, call[1], call[2])
    assert fresh.summary()["values"] == record["readOnce"]
    assert any(row.get("reused") for row in once.values())


def test_the_device_line_says_printed_values_are_read_on_every_sheet_while_the_card_reads():
    """Test e (the device's side; the reuse record's in tests a to c): the line and the record."""
    record = hw_card.DeviceRecord(used="card", name="Test Card 8GB")
    assert hw_card.device_line(record) == "Reading handwriting on the graphics card (Test Card 8GB)"
    assert "readOnce" not in record.as_dict()
    record.readOnce, record.sheetsEveryValueRead = True, 7
    assert hw_card.device_line(record) == ("Reading handwriting on the graphics card (Test Card 8GB); printed values are "
                                           "read on every sheet while the card is in use")
    assert record.as_dict()["readOnce"] is True and record.as_dict()["sheetsEveryValueRead"] == 7
    record.dropped, record.reason = True, hw_card.SLOWER
    assert hw_card.device_line(record) == f"The graphics card stopped ({hw_card.SLOWER}); reading continues on the processor"
    assert record.as_dict()["sheetsEveryValueRead"] == 7


@needs_reader
def test_a_wrong_card_s_sheets_are_decided_once_in_the_again_pass(tmp_path, monkeypatch):
    """WP-F's review of rule R (its condition 2 cannot occur): the sheets a card caught wrong read unchecked were routed
    to the card (no plan); the "again" pass reads them planned with the layer. No sheet decided twice, every plan taught
    once (as many as the record's withReadOnce), the record's documented double count (a sheet read again is counted
    again), nothing "not taught by the card", and every value the model's own reading of that sheet (a value given from
    a print differs in spaces at most)."""
    scans = _sheets(tmp_path / "scans", 40)
    plain, _, _ = _read(tmp_path, scans, "plain", _zone(read_once=()), monkeypatch)
    _small_card_reading(monkeypatch)
    monkeypatch.setattr(hw_card, "PROBE_WARMUP", 1e9)  # no probe stretch: the card reads every sheet until it is caught
    _fake(monkeypatch, bad_after=0, bad_noise=0.9, bad_seen_only=True)
    seen = _watch_revocation(monkeypatch, catch_after=2)
    decided, learned = [], [0]
    decide, learn = PrintReuse.decide, PrintReuse.learned

    def deciding(self, crops, *args, **kwargs):
        decided.append(hashlib.sha1(b"".join(np.ascontiguousarray(c).tobytes() for c in crops)).hexdigest())
        return decide(self, crops, *args, **kwargs)

    def learning(self, *args, **kwargs):
        learned[0] += 1
        return learn(self, *args, **kwargs)

    monkeypatch.setattr(PrintReuse, "decide", deciding)
    monkeypatch.setattr(PrintReuse, "learned", learning)
    once, record, _ = _read(tmp_path, scans, "wrong", _zone(), monkeypatch, local_processes=2, info_threads=2, device="auto")
    device = _device(tmp_path / "wrong")
    assert device["wrong"] and device["dropped"], device
    assert len(seen["written"]) >= 2 and device["sheetsRevoked"] >= len(seen["written"]), (seen["written"], device)
    assert len(decided) == len(set(decided)), "a sheet was decided twice"
    assert learned[0] == len(decided) == record["sheets"]["withReadOnce"], (learned[0], len(decided), record["sheets"])
    without = sum(record["sheets"]["withoutReadOnce"].values())
    assert without + record["sheets"]["withReadOnce"] == 40 + device["sheetsRevoked"], (record["sheets"], device)
    assert not any(v.get("notTaughtByCard") for v in record["readOnce"].values())
    _same_as_read(once, plain)


@needs_reader
def test_a_reader_with_a_card_that_cannot_be_asked_plans_no_sheet_with_read_once(tmp_path, monkeypatch):
    """Fail closed: a reader that has a card but no ``route`` (never the real one) plans every sheet without the layer."""
    scans = _sheets(tmp_path / "scans", 8)
    real = handwriting.LocalZoneReader

    class Card:  # a card in use, as far as the reading can see
        failed = False

        def close(self):
            pass

    class NoRoute:
        def __init__(self, *args, **kwargs):
            self._real, self.card = real(*args, **kwargs), Card()

        def __getattr__(self, name):
            if name in ("route", "release"):
                raise AttributeError(name)
            return getattr(self._real, name)

    seen = _watch(monkeypatch)  # on the real reader's class, which the stand-in hands its sheets to
    monkeypatch.setattr(handwriting, "LocalZoneReader", NoRoute)
    _rows, record, _ = _read(tmp_path, scans, "closed", _zone(), monkeypatch)
    assert len(seen["sheets"]) == 8 and not seen["plans"], (len(seen["sheets"]), len(seen["plans"]))
    assert record["sheets"] == {"withReadOnce": 0, "withoutReadOnce": {CARD_READ: 8}}, record
