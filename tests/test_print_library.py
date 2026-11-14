"""The prints of a reading and what the model read on them (src/generic/print_library.py, ADR-061). Invented prints only
(tests/test_print_compare.py's rendering and re-scans)."""

from __future__ import annotations

import threading

import cv2
import numpy as np

from src.generic import print_compare as pc
from src.generic import print_library as pl
from tests.test_print_compare import BIG, INKS, TITLE, render, rescan

SERIAL = "Serial"
SUBJECT = "Subject"


def box(text, seed, style=BIG):
    return pc.prepare(rescan(render(text, style), seed))


def read_through(lib, column, text, seeds, reading=None, style=BIG):
    """Boxes of ``text`` decided and, when read, learned with the model's reading (``reading`` or ``text``)."""
    out = []
    for seed in seeds:
        prepared = box(text, seed, style)
        matched = lib.match(column, prepared)
        how, given = lib.plan(column, matched)
        if how != pl.REUSE:
            lib.learn(column, prepared, reading if reading is not None else text, matched, audited=how == pl.AUDIT)
        out.append((how, given))
    return out


def test_a_print_is_reused_once_established_and_audited_first_twice_then_every_twentieth():
    lib = pl.PrintLibrary([SERIAL])
    got = read_through(lib, SERIAL, "006", range(1, 60))
    hows = [how for how, _ in got]
    # The first box is new, the next CONFIRM - 1 count for it: read; then two audits; then reused, an audit every 20th.
    assert hows[:pl.CONFIRM] == [pl.READ] * pl.CONFIRM
    assert hows[pl.CONFIRM:pl.CONFIRM + pl.FIRST_AUDITS] == [pl.AUDIT] * pl.FIRST_AUDITS
    reused = [given for how, given in got if how == pl.REUSE]
    assert reused and set(reused) == {"006"}
    nth = [k for k, how in enumerate(hows[pl.CONFIRM:], 1) if how == pl.AUDIT]
    assert nth == [1, 2, 20, 40]
    assert len(lib.prints[SERIAL]) == 1


def test_another_print_never_gets_a_print_s_reading():
    lib = pl.PrintLibrary([SERIAL])
    read_through(lib, SERIAL, "006", range(1, 12))
    for seed in range(20, 30):
        prepared = box("008", seed)
        matched = lib.match(SERIAL, prepared)
        assert matched is None or matched.reading()[0] == "008"
        how, given = lib.plan(SERIAL, matched)
        assert given != "006"
        if how != pl.REUSE:
            lib.learn(SERIAL, prepared, "008", matched)
    texts = sorted(p.reading()[0] for p in lib.prints[SERIAL])
    assert texts == ["006", "008"]


def test_a_box_with_writing_on_it_is_never_given_the_print_s_reading():
    lib = pl.PrintLibrary([SERIAL])
    read_through(lib, SERIAL, "006", range(1, 12))
    for ink in INKS.values():
        marked = rescan(render("006", BIG), 50)
        cv2.line(marked, (20, 30), (90, 32), ink, 2)
        assert lib.match(SERIAL, pc.prepare(marked)) is None


def test_a_letter_read_otherwise_retires_the_print_and_it_is_learned_again():
    lib = pl.PrintLibrary([SERIAL])
    read_through(lib, SERIAL, "006", range(1, 9))  # established by the 5th box; the 6th and 7th were audits
    first = lib.prints[SERIAL][0]
    assert first.established()
    # an audit where the model reads another digit: the print goes at once
    prepared = box("006", 70)
    matched = lib.match(SERIAL, prepared)
    assert matched is first
    assert lib.learn(SERIAL, prepared, "008", matched, audited=True) == "retired"
    assert first.retired and first not in lib.prints[SERIAL]
    assert lib.counts[SERIAL]["retired_letters"] == 1 and lib.counts[SERIAL]["audit_disagree"] == 1
    # the next boxes of that print are read and make a new print
    how, _given = read_through(lib, SERIAL, "006", [71])[0]
    assert how == pl.READ and lib.prints[SERIAL][0] is not first


def test_spaces_only_are_counted_and_an_unstable_print_is_retired():
    lib = pl.PrintLibrary([SUBJECT])
    title = "ZOLVIC-BRANDEL OLYMPIAD OF TESTING"
    for k, seed in enumerate(range(1, 12)):
        reading = "ZOLVIC-BRANDEL OLYMPIAD OF TESTING" if k % 2 == 0 else "ZOLVIC-BRANDEL OLYMPIAD OFTESTING"
        prepared = box(title, seed, TITLE)
        matched = lib.match(SUBJECT, prepared)
        how, _ = lib.plan(SUBJECT, matched)
        assert how == pl.READ  # never established: half and half is under SHARE
        result = lib.learn(SUBJECT, prepared, reading, matched)
        if result == "retired":
            break
    assert lib.counts[SUBJECT]["spaces"] >= 3
    assert lib.counts[SUBJECT]["retired_unstable"] == 1


def test_an_empty_reading_is_never_established():
    lib = pl.PrintLibrary([SERIAL])
    got = read_through(lib, SERIAL, "006", range(1, 20), reading="")
    assert {how for how, _ in got} == {pl.READ}


def test_a_box_read_meanwhile_does_not_make_the_same_print_twice():
    lib = pl.PrintLibrary([SERIAL])
    boxes = [box("006", seed) for seed in range(1, 9)]
    plans = [lib.plan(SERIAL, lib.match(SERIAL, b)) for b in boxes]  # all in flight before any reading is back
    assert all(how == pl.READ for how, _ in plans)
    for b in boxes:
        lib.learn(SERIAL, b, "006", None)
    assert len(lib.prints[SERIAL]) == 1 and sum(lib.prints[SERIAL][0].reads.values()) == 8


def test_a_reading_the_card_gave_unchecked_teaches_nothing():
    """Only readings equal to the processor's teach (task master, after WP-D's review): one the card gave in a batch
    the processor did not check neither makes a print nor counts for one, nor retires one."""
    lib = pl.PrintLibrary([SERIAL])
    for seed in range(1, 9):
        assert lib.learn(SERIAL, box("006", seed), "008", None, unchecked=True) == "ignored"
    assert lib.prints[SERIAL] == [] and lib.counts[SERIAL]["notTaughtByCard"] == 8
    read_through(lib, SERIAL, "006", range(1, 9))
    first = lib.prints[SERIAL][0]
    assert first.established()
    assert lib.learn(SERIAL, box("006", 40), "008", first, unchecked=True, audited=True) == "ignored"
    assert not first.retired and first.reading()[0] == "006"


def test_the_library_keeps_at_most_limit_prints(monkeypatch):
    monkeypatch.setattr(pl, "LIMIT", 3)
    lib = pl.PrintLibrary([SERIAL])
    for k, text in enumerate(["001", "004", "006", "008", "009"]):
        lib.learn(SERIAL, box(text, k + 1), text, None)
    assert [p.reading()[0] for p in lib.prints[SERIAL]] == ["009", "008", "006"]


def test_a_box_without_print_is_not_learned():
    lib = pl.PrintLibrary([SERIAL])
    blank = pc.prepare(np.full((60, 120), 250, np.uint8))
    assert lib.match(SERIAL, blank) is None
    assert lib.learn(SERIAL, blank, "", None) == "nothing"
    assert lib.prints[SERIAL] == []


def test_many_threads_at_once():
    lib = pl.PrintLibrary([SERIAL, SUBJECT])
    errors = []
    texts = ["006", "008", "12", "A"]

    def run(k):
        try:
            for j in range(12):
                text = texts[(k + j) % len(texts)]
                prepared = box(text, 100 * k + j)
                matched = lib.match(SERIAL, prepared)
                how, given = lib.plan(SERIAL, matched)
                if how == pl.REUSE:
                    assert given == text
                else:
                    lib.learn(SERIAL, prepared, text, matched, audited=how == pl.AUDIT)
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(k,)) for k in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    summary = lib.summary()[SERIAL]
    assert summary["reused"] + summary["audit"] + summary["read"] == 72
    assert sorted({p.reading()[0] for p in lib.prints[SERIAL]}) == sorted(texts)
