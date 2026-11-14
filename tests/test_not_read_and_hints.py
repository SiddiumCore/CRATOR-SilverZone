"""Where "Do not read this value" (ADR-061) meets the e-mail hint (``hintFrom``, ADR-062): a value set not to be read
never gets doubtful letters and its hint is not taken; the skip side's guard (``read_groups_skipping``) sees the doubtful
letters' margin of the lines it still reads; the rows of every other value, doubtful letters included, are exactly as
read without the setting, on the processor and on the graphics card (tests/fake_card.py). Invented words only."""

from __future__ import annotations

import random
import threading
import time
from concurrent.futures import Future

import numpy as np
import pytest

from src.generic import handwriting_local as hl
from src.generic import hw_card
from src.generic.name_hint import HINTED_CHARSET, CharProbs
from tests.test_do_not_read import PLACEHOLDER, _crop

needs_reader = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")

# E-mail addresses with look-alike letters (n / m, l / i, u / v), so that the reader keeps doubtful letters.
EMAILS = ["velnora.quist88@gmail.com", "tolvane.brisk@yahoo.in", "zerith.mumol@gmail.com", "kestrine.wulde@outlook.com"]
WORDS = ["Velmora Quist", "Tolvane Brisk", "Zerith Quolm", "Kestrine Wolde"]
CHARSETS = ["name", HINTED_CHARSET, "text", HINTED_CHARSET, "mobile", "name"]


def _sheet(s: int):
    texts = [WORDS[s % 4], EMAILS[s % 4], "Penvast Dalin Orrimack", EMAILS[(s + 1) % 4], "9183746250", WORDS[(s + 2) % 4]]
    return [_crop(text, s * 10 + k) for k, text in enumerate(texts)]


@pytest.fixture(scope="module")
def reader():
    return hl.LocalTextReader.load()


@pytest.fixture(scope="module")
def sheets():
    return [_sheet(s) for s in range(6)]


@pytest.fixture(scope="module")
def expected(reader, sheets):
    return [reader.read(crops, CHARSETS) for crops in sheets]


@needs_reader
def test_the_crops_hold_doubtful_letters(expected):
    assert any("doubts" in row for rows in expected for row in rows)  # the setting below is exercised


@needs_reader
def test_a_value_not_read_has_no_doubts_and_every_other_row_is_as_read_without_it(reader, sheets, expected):
    """Rule 1 and 3: the e-mail value set not to be read is the blank placeholder (no ``doubts``); every other row,
    its doubtful letters included, is byte for byte the row read without the setting."""
    rng = random.Random(3)
    for crops, want in zip(sheets, expected):
        for skip in ([False, True, False, False, False, False], [False, False, False, True, False, False],
                     [True, False, True, False, False, True], [rng.random() < 0.4 for _ in CHARSETS]):
            rows = reader.read(crops, CHARSETS, skip=skip)
            for i, (row, full) in enumerate(zip(rows, want)):
                assert row == (PLACEHOLDER if skip[i] else full), (i, skip)
                if skip[i]:
                    assert "doubts" not in row


@needs_reader
def test_the_skip_sides_guard_sees_the_doubtful_letters_margin(reader, sheets, monkeypatch):
    """Rule 2: read_groups_skipping hands near_decision the e-mail lines' CharProbs, so a batch that lost lines and holds
    a line near a doubtful-letter decision is read again whole, as production reads it."""
    seen = []
    near = hl.near_decision

    def watching(merged, char_probs, eps):
        seen.append(isinstance(char_probs, CharProbs))
        return near(merged, char_probs, eps)

    monkeypatch.setattr(hl, "near_decision", watching)
    crops = sheets[0]
    prep = hl.analyse_crops(crops, CHARSETS, None, None, eager_empty=False, skip=[True, False, False, False, False, True])
    lines = dict(enumerate(prep["lines"]))
    charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
    skipped = set(prep["skip_lines"])
    whole = reader.read_groups(lines, prep["groups"], charsets)
    before = reader.skip_rereads
    calm = reader.read_groups_skipping(lines, prep["groups"], charsets, skipped, eps=0.0)
    assert reader.skip_rereads == before and any(seen)  # e-mail lines reach the guard with their doubtful letters
    real = hl.letter_doubts

    def on_the_edge(*args, **kwargs):  # every e-mail line right at a doubtful-letter decision; nothing else near
        out = real(*args, **kwargs)
        out.doubt_margin = 0.0
        return out

    monkeypatch.setattr(hl, "letter_doubts", on_the_edge)
    edged = reader.read_groups_skipping(lines, prep["groups"], charsets, skipped, eps=1e-9)
    lost = {gi for gi, (_w, members) in enumerate(prep["groups"])
            if any(i in skipped for i in members) and any(i not in skipped and charsets[i] == HINTED_CHARSET for i in members)}
    assert reader.skip_rereads - before >= len(lost) > 0
    assert {i: edged[i][0] for i in edged} == {i: whole[i][0] for i in lines if i not in skipped}
    assert {i: calm[i][0] for i in calm} == {i: whole[i][0] for i in lines if i not in skipped}


def _now(fn, *args) -> Future:
    future: Future = Future()
    try:
        future.set_result(fn(*args))
    except BaseException as exc:
        future.set_exception(exc)
    return future


def _card(reader):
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

    card = hw_card.CardReader(setup={"cols": cols}, tables=tables, prepare=prepare, read_groups=read_groups,
                              assemble=hl.assemble_rows, decode=hl.decode_merged, near=hl.near_decision, record=record,
                              on_change=lambda _r: None, audit=check, processes=lambda: 1, link_factory=ThreadLink)
    return card, record


@needs_reader
def test_on_the_card_an_e_mail_value_set_both_ways_gives_the_processors_row(reader, sheets):
    """Rule 1 on the card: an e-mail value that takes a hint and is set not to be read is the same blank placeholder as
    on the processor (no doubts); every other row, doubtful letters included, is the processor's."""
    card, record = _card(reader)
    assert card.start()
    skips = [[False, True, False, False, False, False], [False, False, False, True, False, False], [False] * 6]
    try:
        cases = [(crops, skips[s % len(skips)]) for s, crops in enumerate(sheets * 2)]
        rows = [f.result(timeout=120) for f in [card.submit(crops, None, skip) for crops, skip in cases]]
    finally:
        card.close()
    assert not record.dropped
    for (crops, skip), got in zip(cases, rows):
        want = reader.read(crops, CHARSETS, skip=skip)
        assert [dict(r) for r in got] == [dict(r) for r in want]
        assert all("doubts" not in r for r, s in zip(got, skip) if s)


def test_a_value_not_read_takes_no_hint_in_a_reading(tmp_path, monkeypatch):
    """Rule 1 in a reading: an e-mail value with ``hintFrom`` set not to be read is not given to the offline reader as a
    value that takes a hint (its lines keep no doubtful letters). (AI is never asked about it: test_do_not_read.)"""
    from tests.test_name_hint import EMAIL, PLAIN, _seed, _zone

    from src.generic import handwriting

    zone = _zone()
    zone["outputs"][2]["doNotRead"] = True
    out = _seed(tmp_path, [PLAIN], zones=(zone,))
    record = out / ".crator"
    built = []

    class Reader:
        processes = 0
        targets = []
        not_read_columns = [EMAIL]

        def __init__(self, *args, **kwargs):
            built.append((args, kwargs))

        def crops(self, *_):
            return []

        def submit(self, *_args, **_kwargs):
            future = Future()
            future.set_result([])
            return future

        def values(self, *_):
            return {}, [], []

        def close(self):
            pass

    class Aligner:
        def __init__(self, *_):
            pass

        def align(self, *_):
            return np.full((1620, 1240), 255, np.uint8), np.eye(3)

    monkeypatch.setattr(handwriting, "LocalZoneReader", Reader)
    monkeypatch.setattr(handwriting, "_Aligner", Aligner)
    monkeypatch.setattr(handwriting, "discover_sheets", lambda *_: [tmp_path / "inputs" / "S0.jpg"])
    handwriting.run_handwriting_extraction(tmp_path / "inputs", record, record / "template" / "template.json", engine="local",
                                           info_threads=1, local_processes=0)
    assert len(built) == 1 and "hinted" not in built[0][1]
