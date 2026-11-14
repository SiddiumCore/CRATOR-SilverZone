"""'Do not read this value' (ADR-061): the value's box stays and is cut and analysed as before, so that every other
value's lines are batched as before (a line's reading depends on its batch's padded width), but the model never reads
it, AI is never asked about it, and it is never flagged. Every other value must read exactly as without the setting:
on the processor, on the graphics card (played by tests/fake_card.py), and when the card is dropped.

Invented words only (checked against the owner's readings)."""

from __future__ import annotations

import json
import random
import threading
import time
from concurrent.futures import Future
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import handwriting
from src.generic import handwriting_local as hl
from src.generic import hw_card
from src.generic.fields import compile_template, normalize_zone
from src.generic.handwriting_plan import (ai_boxes, ai_unsure_zones, asked_columns, batch_columns, not_read_columns,
                                          plan_zones, unsure_columns, without_not_read)

needs_reader = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")

# Lines of very different widths, so that a sheet's lines fall into several batches of different padded widths.
WORDS = ["Tolvane Brisk", "Zerith Quolm Vastemberg Orlu", "Vexmor", "Kestrine Wolde Penvast Dalin Orrimack", "77", "Quell"]
DIGITS = ["9183746250", "4402", "31", "580271"]
CHARSETS = ["name", "text", "digits", "text", "mobile", "name"]


def _crop(text: str, seed: int, width: int = 900) -> np.ndarray:
    rng = random.Random(seed)
    image = np.full((70, width), 255, np.uint8)
    cv2.rectangle(image, (4, 6), (width - 5, 62), 0, 2)
    cv2.putText(image, text, (14 + rng.randint(0, 20), 46), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, rng.uniform(0.8, 1.2), 30, 2, cv2.LINE_AA)
    noise = np.random.default_rng(seed).integers(0, 18, image.shape, dtype=np.uint8)
    return cv2.subtract(image, noise)


def _sheet(s: int):
    crops = []
    for k, charset in enumerate(CHARSETS):
        if (s + k) % 7 == 6:
            text = ""  # a blank box
        elif charset in ("digits", "mobile"):
            text = DIGITS[(s + k) % len(DIGITS)]
        else:
            text = WORDS[(s + k) % len(WORDS)]
        crops.append(_crop(text, s * 10 + k))
    return crops


@pytest.fixture(scope="module")
def reader():
    return hl.LocalTextReader.load()


@pytest.fixture(scope="module")
def sheets():
    return [_sheet(s) for s in range(6)]


@pytest.fixture(scope="module")
def expected(reader, sheets):
    return [reader.read(crops, CHARSETS) for crops in sheets]


def _strip(row):
    return {k: row[k] for k in ("text", "low", "blank", "crossed")}


PLACEHOLDER = {"text": "", "conf": 1.0, "low": False, "blank": True, "crossed": False, "skipped": True}


class _Counting:
    """An onnxruntime session that counts what the model is asked to read."""

    def __init__(self, inner):
        self.inner, self.calls, self.rows = inner, 0, 0

    def run(self, outputs, feed):
        self.calls += 1
        self.rows += next(iter(feed.values())).shape[0]
        return self.inner.run(outputs, feed)

    def get_inputs(self):
        return self.inner.get_inputs()

    def get_outputs(self):
        return self.inner.get_outputs()


# ---------------------------------------------------------------------------------------- the reader


@needs_reader
def test_each_value_left_unread_leaves_every_other_value_exactly_as_read_with_it(reader, sheets, expected):
    for crops, want in zip(sheets, expected):
        for k in range(len(crops)):
            skip = [i == k for i in range(len(crops))]
            rows = reader.read(crops, CHARSETS, skip=skip)
            assert rows[k] == PLACEHOLDER
            assert [r for i, r in enumerate(rows) if i != k] == [r for i, r in enumerate(want) if i != k]


@needs_reader
def test_any_set_of_values_left_unread_changes_none_of_the_others(reader, sheets, expected):
    rng = random.Random(5)
    for _ in range(20):
        s = rng.randrange(len(sheets))
        skip = [rng.random() < 0.4 for _ in CHARSETS]
        rows = reader.read(sheets[s], CHARSETS, skip=skip)
        for i, (row, want) in enumerate(zip(rows, expected[s])):
            assert row == (PLACEHOLDER if skip[i] else want)


@needs_reader
def test_the_batches_are_planned_with_the_lines_of_values_not_read(sheets):
    for crops in sheets:
        plain = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False)
        skip = [False, True, False, True, False, False]
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False, skip=skip)
        assert prep["groups"] == plain["groups"]  # every batch at production's padded width
        assert [len(line) for line in prep["lines"]] == [len(line) for line in plain["lines"]]
        assert prep["skip_lines"] == [k for k, owner in enumerate(prep["owners"]) if skip[owner]]
        assert "skip_lines" not in plain


@needs_reader
def test_the_model_never_reads_a_value_not_read(reader, sheets):
    counting = hl.LocalTextReader(_Counting(reader.session), reader.vocab)
    crops = sheets[0]
    plain = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False)
    skip = [False, True, False, False, True, False]
    counting.read(crops, CHARSETS, skip=skip)
    unread = sum(1 for owner in plain["owners"] if skip[owner])
    assert counting.session.rows == len(plain["lines"]) - unread and counting.skip_rereads == 0
    counting.session.calls = counting.session.rows = 0
    rows = counting.read(crops, CHARSETS, skip=[True] * len(crops))
    assert counting.session.calls == 0 and rows == [PLACEHOLDER] * len(crops)


@needs_reader
def test_a_line_near_a_decision_has_its_batch_read_again_whole_as_production(reader, sheets, expected):
    for crops, want in zip(sheets, expected):
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False, skip=[True, False, False, False, False, False])
        lines = dict(enumerate(prep["lines"]))
        charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
        skipped = set(prep["skip_lines"])
        before = reader.skip_rereads
        always = reader.read_groups_skipping(lines, prep["groups"], charsets, skipped, eps=2.0)  # every line is "near"
        never = reader.read_groups_skipping(lines, prep["groups"], charsets, skipped, eps=0.0)
        whole = reader.read_groups(lines, prep["groups"], charsets)
        lost = sum(1 for _w, members in prep["groups"] if any(i in skipped for i in members) and any(i not in skipped for i in members))
        assert reader.skip_rereads - before == lost
        assert always == {i: whole[i] for i in lines if i not in skipped}
        for i in always:  # without the guard the decisions are still the same here (the drift is ~1e-5)
            assert never[i][0] == whole[i][0]


@needs_reader
def test_quiet_and_not_read_together(reader, sheets, expected):
    quiet = [False, False, True, True, False, False]
    skip = [False, True, False, True, False, False]
    for crops, want in zip(sheets, expected):
        loud = reader.read(crops, CHARSETS, quiet=quiet)
        rows = reader.read(crops, CHARSETS, quiet=quiet, skip=skip)
        assert [r for i, r in enumerate(rows) if not skip[i]] == [r for i, r in enumerate(loud) if not skip[i]]


# ---------------------------------------------------------------------------------------- the graphics card


def _now(fn, *args) -> Future:
    future: Future = Future()
    try:
        future.set_result(fn(*args))
    except BaseException as exc:
        future.set_exception(exc)
    return future


def _card(reader, setup_extra=None):
    from fake_card import ThreadLink

    cols = hl.card_columns(reader.vocab)
    tables = hw_card.charset_tables(cols, {cs: reader._table(cs) for cs in hl.CHARSETS})
    record = hw_card.DeviceRecord(name="Test card")

    def prepare(crops, scales, skip=None):
        return _now(hl.analyse_crops, crops, CHARSETS, scales, None, True, skip)

    def read_groups(prep, groups):
        lines = {i: prep["lines"][i] for _w, members in groups for i in members}
        charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
        return _now(reader.read_groups, lines, groups, charsets)

    def check(packed, widths, rows):
        future = Future()

        def run():
            try:
                x = hw_card.build_batch(packed, widths, rows)
                start = time.perf_counter()
                probs = reader.session.run(None, {reader.input_name: x})[0]
                future.set_result((np.ascontiguousarray(probs[: len(widths)][:, :, np.asarray(cols)]), time.perf_counter() - start))
            except BaseException as exc:
                future.set_exception(exc)

        threading.Thread(target=run, daemon=True).start()
        return future

    card = hw_card.CardReader(setup={"cols": cols, **(setup_extra or {})}, tables=tables, prepare=prepare, read_groups=read_groups,
                              assemble=hl.assemble_rows, decode=hl.decode_merged, near=hl.near_decision, record=record,
                              on_change=lambda _r: None, audit=check, processes=lambda: 1, link_factory=ThreadLink)
    return card, record


SKIPS = [[False, True, False, False, False, False], [True, False, False, True, False, False], [False] * 6, [True] * 6]


def test_lines_for_the_model_leave_out_the_lines_not_read():
    prep = {"lines": [0, 1, 2, 3, 4], "skip_lines": [1, 3]}
    assert hw_card.lines_for_the_model(prep) == [0, 2, 4]
    assert hw_card.lines_for_the_model({"lines": [0, 1]}) == [0, 1]


@needs_reader
def test_the_card_never_gets_a_line_not_read_and_the_rest_read_as_on_the_processor(reader, sheets):
    card, record = _card(reader)
    assert card.start()
    try:
        cases = [(crops, SKIPS[s % len(SKIPS)]) for s, crops in enumerate(sheets * 2)]
        futures = [card.submit(crops, None, skip) for crops, skip in cases]
        rows = [f.result(timeout=120) for f in futures]
    finally:
        card.close()
    sent = 0
    for (crops, skip), got in zip(cases, rows):
        want = reader.read(crops, CHARSETS, skip=skip)
        assert [_strip(r) for r in got] == [_strip(r) for r in want]
        prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False, skip=skip)
        sent += len(hw_card.lines_for_the_model(prep))
    assert record.lines == sent and not record.dropped


@needs_reader
@pytest.mark.parametrize("knob", ["die_after", "error_after"])
def test_a_dropped_card_reads_the_rest_on_the_processor_still_without_the_values_not_read(reader, sheets, knob):
    card, record = _card(reader, {knob: 1})
    assert card.start()
    try:
        cases = [(crops, SKIPS[s % len(SKIPS)]) for s, crops in enumerate(sheets * 3)]
        rows = [f.result(timeout=120) for f in [card.submit(crops, None, skip) for crops, skip in cases]]
    finally:
        card.close()
    assert record.dropped and record.sheetsReread > 0
    # Only sheets with a line for the model are read again (WP-D's review, point 3).
    assert record.sheetsReread <= sum(1 for _crops, skip in cases if not all(skip))
    for (crops, skip), got in zip(cases, rows):
        assert [_strip(r) for r in got] == [_strip(r) for r in reader.read(crops, CHARSETS, skip=skip)]


@needs_reader
def test_the_guard_counts_only_the_lines_for_the_model_it_reads_again(reader, sheets, monkeypatch):
    """WP-D's review, point 3: with every line near a decision every batch holding a line for the model is read again
    on the processor; linesReread counts the lines for the model in them (as many as the card read), not the given
    batch mates read with them, so linesReread / lines stays the share of the card's lines read again (ADR-059)."""
    monkeypatch.setattr(hw_card, "EPS", 2.0)
    card, record = _card(reader)
    assert card.start()
    try:
        cases = [(crops, SKIPS[s % len(SKIPS)]) for s, crops in enumerate(sheets * 2)]
        rows = [f.result(timeout=120) for f in [card.submit(crops, None, skip) for crops, skip in cases]]
    finally:
        card.close()
    assert record.lines > 0 and record.linesReread == record.lines, (record.linesReread, record.lines)
    for (crops, skip), got in zip(cases, rows):
        assert [_strip(r) for r in got] == [_strip(r) for r in reader.read(crops, CHARSETS, skip=skip)]


# ---------------------------------------------------------------------------------------- the template and AI


def _zone(outputs, engine="local", zid="z_contact", name="Contact"):
    return {"id": zid, "kind": "handwriting", "name": name, "rect": [0, 0, 600, 100], "engine": engine, "outputs": outputs}


def test_the_template_keeps_the_setting_only_when_on():
    zone = normalize_zone(_zone([{"name": "A", "rect": [0, 0, 300, 50], "doNotRead": True},
                                 {"name": "B", "rect": [300, 0, 300, 50], "doNotRead": False},
                                 {"name": "C", "rect": [0, 50, 300, 50], "doNotRead": "yes"}]))
    assert [o.get("doNotRead") for o in zone["outputs"]] == [True, None, None]
    assert not_read_columns({"zones": [zone]}) == ["A"]


def test_no_ai_path_ever_asks_about_a_value_not_read():
    meta = {"zones": [
        normalize_zone(_zone([{"name": "Title", "doNotRead": True}], engine="local", zid="z_title", name="Title")),
        normalize_zone(_zone([{"name": "Pa", "rect": [0, 0, 300, 50]}, {"name": "Mo", "rect": [300, 0, 300, 50], "doNotRead": True}],
                             engine="gemini", zid="z_ai", name="Contact")),
        normalize_zone(_zone([{"name": "Only", "doNotRead": True}], engine="gemini", zid="z_only", name="Only")),
    ]}
    unsure = ai_unsure_zones(meta)
    assert [z["id"] for z in unsure] == ["z_ai"] and [o["name"] for o in unsure[0]["outputs"]] == ["Pa"]
    ai, offline, _skipped = plan_zones(meta, "template")
    assert [z["id"] for z in ai] == ["z_ai"] and [o["name"] for o in ai[0]["outputs"]] == ["Pa"]
    assert [z["id"] for z in offline] == ["z_title"]  # the offline reader cuts it (batches as before) and skips it
    _ai, offline, _skipped = plan_zones(meta, "local")
    assert {z["id"] for z in offline} == {"z_title", "z_ai", "z_only"}
    assert [z["id"] for z in ai_boxes(meta)] == ["z_ai"]
    # An earlier reading's flag on a value now set "Do not read" never sends it.
    sheet = {"issues": [{"col": "Title", "code": "hw_low"}, {"col": "Mo", "code": "hw_low"}, {"col": "Only", "code": "hw_crossed"}]}
    assert unsure_columns(sheet, unsure) == set()
    assert asked_columns(sheet, unsure) == set()
    assert batch_columns(sheet, unsure) == {"Pa"}
    assert without_not_read(meta["zones"][2]) is None


# ---------------------------------------------------------------------------------------- a whole reading


@needs_reader
def test_a_whole_reading_with_a_value_not_read_changes_no_other_value(tmp_path):
    from tests.test_generic_api import ROOT
    from tests.test_handwriting_offline import _template_folder

    scans = tmp_path / "scans"
    scans.mkdir()
    sources = sorted((ROOT / "inputs").glob("Input_*.jp*g"))
    for k in range(2):
        for source in sources:
            (scans / f"copy_{k}_{source.name}").write_bytes(source.read_bytes())
    plain = _template_folder(tmp_path / "plain")
    skipping = _template_folder(tmp_path / "skipping")
    document = json.loads(skipping.read_text(encoding="utf-8"))
    zone = next(z for z in document["crator"]["zones"] if z.get("id") == "hw_name")
    zone["outputs"] = [{"name": zone["name"], "doNotRead": True}]
    skipping.write_text(json.dumps(document), encoding="utf-8")
    compile_template(document)
    out_a, out_b = tmp_path / "a", tmp_path / "b"
    handwriting.run_handwriting_extraction(scans, out_a, plain, engine="local", local_processes=2, info_threads=2)
    handwriting.run_handwriting_extraction(scans, out_b, skipping, engine="local", local_processes=2, info_threads=2)
    rows_a = [json.loads(line) for line in (out_a / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    rows_b = [json.loads(line) for line in (out_b / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    name = zone["name"]
    assert len(rows_a) == len(rows_b) == len(sources) * 2
    for a, b in zip(rows_a, rows_b):
        assert b["notRead"] == [name] and "notRead" not in a
        assert b["values"][name] == "" and name not in b["uncertain"] and name not in b["crossed"]
        assert {k: v for k, v in b["values"].items() if k != name} == {k: v for k, v in a["values"].items() if k != name}
        assert [c for c in b["uncertain"] if c != name] == [c for c in a["uncertain"] if c != name]
        assert [c for c in b["crossed"] if c != name] == [c for c in a["crossed"] if c != name]


def test_a_value_not_read_in_a_box_set_to_ai_is_blank_marked_and_keeps_no_earlier_value(tmp_path):
    """A box set to AI asks only its other values; the value set "Do not read" is blank and marked on every row, and an
    earlier reading's value or flag for it (the run read before the setting) is not kept."""
    from tests.test_generic_api import ROOT
    from tests.test_handwriting_offline import COLUMNS, _template_folder

    scans = tmp_path / "scans"
    scans.mkdir()
    sources = sorted((ROOT / "inputs").glob("Input_*.jp*g"))[:2]
    for source in sources:
        (scans / source.name).write_bytes(source.read_bytes())
    template = _template_folder(tmp_path / "t")
    document = json.loads(template.read_text(encoding="utf-8"))
    zones = {z.get("id"): z for z in document["crator"]["zones"]}
    skipped, asked = COLUMNS["name"], COLUMNS["mobile"]
    zones["hw_name"].update(engine="gemini", outputs=[{"name": skipped, "doNotRead": True}])
    zones["hw_mobile"].update(engine="gemini", outputs=[{"name": asked}])
    zones["hw_mobile"].pop("charset", None)
    zones["hw_name"].pop("charset", None)
    template.write_text(json.dumps(document), encoding="utf-8")
    compile_template(document)
    out = tmp_path / "out"
    out.mkdir()
    earlier = [{"path": str(scans / source.name), "rel": source.name, "values": {skipped: "Vexmor", asked: "4402"},
                "uncertain": [skipped], "crossed": [skipped], "error": ""} for source in sources]
    (out / handwriting.FINAL_FILE).write_text("".join(json.dumps(row) + "\n" for row in earlier), encoding="utf-8")

    class FakeAI:
        calls = 0

        def extract(self, crops):
            assert len(crops) == 1  # only the box with a value to ask
            FakeAI.calls += 1
            return {asked: "9183746250"}, [asked]

    handwriting.run_handwriting_extraction(scans, out, template, engine="template", extractor=FakeAI(), local_processes=0, info_threads=1)
    rows = [json.loads(line) for line in (out / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    assert FakeAI.calls == len(sources) and len(rows) == len(sources)
    for row in rows:
        assert row["notRead"] == [skipped] and row["values"][skipped] == ""
        assert skipped not in row["uncertain"] and skipped not in row["crossed"]
        assert row["values"][asked] == "9183746250" and asked in row["uncertain"]
