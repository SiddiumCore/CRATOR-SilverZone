"""Printed values read once in a whole reading (src/generic/print_reuse.py, handwriting.py; ADR-061). Invented sheets:
the same printed class and subject on every sheet (re-scanned), a printed name that differs, one sheet with another
class, one with a pen stroke on its subject. The sheets are straight (a stand-in aligner), the offline reader is the
real one, read in this process so that what it is asked can be seen."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import handwriting
from src.generic import handwriting_local as hl
from src.generic.fields import normalize_crator
from src.generic.print_reuse import RECORD_FILE, PrintReuse
from tests.test_print_compare import BIG, TITLE, render, rescan

needs_reader = pytest.mark.skipif(not hl.available(), reason="the offline reader is not installed")

PAGE = [1000, 700]
CLASS = [20, 200, 120, 60]
SUBJECT = [20, 300, 760, 42]
NAME = [20, 380, 600, 50]
NAMES = ["TOLVANE BRISK", "ZERITH QUOLM", "KESTRINE WOLDE", "PENVAST DALIN", "ORRIMACK VEX", "QUELL MARDO", "BRISK TOLVANE"]
TITLE_TEXT = "ZOLVIC-BRANDEL OLYMPIAD OF TESTING"


def _zone(read_once=("Class_Printed", "Subject_Printed")):
    outputs = [{"name": "Class_Printed", "rect": CLASS}, {"name": "Subject_Printed", "rect": SUBJECT},
               {"name": "Participant_Name_Printed", "rect": NAME}]
    for output in outputs:
        if output["name"] in read_once:
            output["readOnce"] = True
    return {"id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "local", "printed": True,
            "rect": [0, 180, 1000, 270], "outputs": outputs}


def _place(page, picture, rect):
    x, y, w, h = rect
    page[y:y + h, x:x + w] = np.minimum(page[y:y + h, x:x + w], picture[:h, :w])


def _page(seed, klass="006", name=NAMES[0], pen=False):
    page = np.full((PAGE[1], PAGE[0]), 250, np.uint8)
    _place(page, rescan(render(klass, BIG), seed, move=3), CLASS)
    _place(page, rescan(render(TITLE_TEXT, TITLE), seed + 100, move=3), SUBJECT)
    _place(page, rescan(render(name, dict(TITLE, size=(50, 600))), seed + 200, move=3), NAME)
    if pen:
        x, y, w, h = SUBJECT
        cv2.line(page, (x + 200, y + 22), (x + 360, y + 24), 60, 2)  # a pen stroke through the subject
    return page


def _template(folder: Path, zone) -> Path:
    folder.mkdir(parents=True)
    meta = normalize_crator({"zones": [zone]}, PAGE)
    reference = np.full((PAGE[1], PAGE[0], 3), 250, np.uint8)  # the template made from a sheet: its print shows
    reference[...] = cv2.cvtColor(_page(999), cv2.COLOR_GRAY2BGR)
    cv2.imwrite(str(folder / "reference.jpg"), reference)
    path = folder / "template.json"
    path.write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    return path


class _Straight:
    """The sheets are made straight: page = scan."""

    def __init__(self, snapshot_path, template_dir, document, resource_config):
        self.page_dimensions = list(document["pageDimensions"])

    def align(self, path):
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise handwriting.HandwritingError("Image could not be opened")
        return image, np.eye(3)

    def zone_crops(self, image, matrix, zones):
        return [np.full((20, 80), 240, np.uint8) for _ in zones]


def _sheets(folder: Path, count: int) -> Path:
    folder.mkdir()
    for k in range(count):
        other = k == 11
        page = _page(k + 1, klass="008" if other else "006", name=NAMES[k % len(NAMES)], pen=k == 13)
        cv2.imwrite(str(folder / f"S{k:02d}.png"), page)
    return folder


@pytest.fixture()
def sheets(tmp_path):
    return _sheets(tmp_path / "scans", 16)


def _read(tmp_path, sheets, name, zone, monkeypatch, read_once=True, **reading):
    monkeypatch.setattr(handwriting, "_Aligner", _Straight)
    asked = []
    real = hl.LocalTextReader.read

    def read(self, crops, charsets, scales=None, quiet=None, skip=None):
        asked.append(list(skip) if skip is not None else [False] * len(crops))
        return real(self, crops, charsets, scales, quiet=quiet, skip=skip) if skip is not None else real(self, crops, charsets, scales, quiet=quiet)

    monkeypatch.setattr(hl.LocalTextReader, "read", read)
    out = tmp_path / name
    template = _template(tmp_path / f"t_{name}", zone)
    options = {"local_processes": 0, "info_threads": 1, **reading}
    handwriting.run_handwriting_extraction(sheets, out, template, engine="local", read_once=read_once, **options)
    rows = [json.loads(line) for line in (out / handwriting.FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    record = json.loads((out / RECORD_FILE).read_text(encoding="utf-8")) if (out / RECORD_FILE).exists() else None
    return {Path(row["path"]).name: row for row in rows}, record, asked


@needs_reader
@pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
def test_a_print_read_once_gives_every_sheet_the_model_s_own_reading_and_spares_the_model(tmp_path, sheets, monkeypatch):
    plain, none, _ = _read(tmp_path, sheets, "plain", _zone(read_once=()), monkeypatch)
    once, record, asked = _read(tmp_path, sheets, "once", _zone(), monkeypatch)
    assert none is None
    reused = {name: row.get("reused", []) for name, row in once.items()}
    assert any(reused.values())
    # Every value read as the model reads it on that very sheet; one given differs from it in spaces at most (the
    # model drops a space now and then: the print's reading is the one most of its boxes got).
    assert set(once) == set(plain)
    for name, row in once.items():
        for column, value in plain[name]["values"].items():
            if column in reused[name]:
                assert row["values"][column].replace(" ", "") == value.replace(" ", ""), (name, column)
            else:
                assert row["values"][column] == value, (name, column)
    # The model was spared exactly the boxes given (one sheet at a time: info_threads=1).
    assert sum(sum(skip) for skip in asked) == sum(len(columns) for columns in reused.values())
    # The sheet with another class and the one written on: never given what they do not show.
    assert "Class_Printed" not in reused["S11.png"]
    assert reused["S13.png"] == [] and once["S13.png"].get("marked")
    assert all("Participant_Name_Printed" not in columns for columns in reused.values())
    counts = record["readOnce"]
    assert set(counts) == {"Class_Printed", "Subject_Printed"}
    assert counts["Subject_Printed"]["reused"] == sum("Subject_Printed" in c for c in reused.values())
    assert counts["Subject_Printed"]["marked"] == 1 and counts["Class_Printed"]["marked"] == 1


@needs_reader
@pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
def test_the_settings_switch_off_reads_every_value(tmp_path, sheets, monkeypatch):
    rows, record, asked = _read(tmp_path, sheets, "off", _zone(), monkeypatch, read_once=False)
    assert not any(row.get("reused") for row in rows.values())
    assert not any(any(skip) for skip in asked)
    assert record["readOnce"] == {} and set(record["refused"]) == {"Class_Printed", "Subject_Printed"}
    assert "Settings" in record["refused"]["Class_Printed"]


def test_only_admitted_printed_values_are_read_once():
    targets = [("Class_Printed", CLASS, "text"), ("Subject_Printed", SUBJECT, "text"), ("Participant_Name_Printed", NAME, "name"),
               ("Code_Printed", [20, 460, 170, 46], "text"), ("Mobile", [20, 600, 400, 50], "mobile")]
    zone = _zone(read_once=("Class_Printed", "Subject_Printed", "Participant_Name_Printed"))
    zone["outputs"].append({"name": "Code_Printed", "rect": [20, 460, 170, 46], "readOnce": True})
    other = {"id": "z_contact", "kind": "handwriting", "name": "Contact", "engine": "local", "rect": [0, 590, 1000, 70],
             "outputs": [{"name": "Mobile", "rect": [20, 600, 400, 50], "readOnce": True}]}
    meta = {"zones": [zone, other]}
    reference = _page(5)
    from tests.test_print_compare import CODE

    _place(reference, rescan(render("M26875", CODE), 3, move=0), [20, 460, 170, 46])
    reuse, refused = PrintReuse.for_reading(meta, targets, ["Class_Printed", "Subject_Printed", "Participant_Name_Printed", "Code_Printed"], reference)
    assert reuse is not None and reuse.columns == ["Class_Printed", "Subject_Printed"]
    assert set(refused) == {"Participant_Name_Printed", "Code_Printed", "Mobile"}
    assert "Names" in refused["Participant_Name_Printed"] and "too small" in refused["Code_Printed"]
    assert "printed-details check" in refused["Mobile"]
    zone["outputs"][0]["doNotRead"] = True
    reuse, refused = PrintReuse.for_reading(meta, targets, ["Class_Printed", "Subject_Printed"], reference)
    assert reuse.columns == ["Subject_Printed"] and "not to be read" in refused["Class_Printed"]


@pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
def test_the_template_keeps_read_once_only_when_on():
    zone = _zone()
    zone["outputs"][2]["readOnce"] = "yes"
    meta = normalize_crator({"zones": [zone]}, PAGE)
    assert [o.get("readOnce") for o in meta["zones"][0]["outputs"]] == [True, True, None]


def _same_as_read(once, plain):
    """Every value as the model reads it on that sheet; one given from a print differs in spaces at most."""
    assert set(once) == set(plain)
    for name, row in once.items():
        for column, value in plain[name]["values"].items():
            if column in (row.get("reused") or []):
                assert row["values"][column].replace(" ", "") == value.replace(" ", ""), (name, column)
            else:
                assert row["values"][column] == value, (name, column)


def _small_card_reading(monkeypatch):
    """A few sheets in flight (a reading of a few hundred has some 270 with the card), small batches of the same shapes
    again and again, no random checks: only every batch shape's first batch is checked."""
    from src.generic import hw_card, hw_runloop

    window = hw_runloop.completed_in_window
    monkeypatch.setattr(hw_runloop, "completed_in_window", lambda executor, work, items, _window: window(executor, work, items, 6))
    monkeypatch.setattr(hw_card, "AUDIT_RATE", 0.0)
    monkeypatch.setattr(hw_card, "MAX_WAIT", 0.01)


def _noted(monkeypatch):
    """The sheets the reading notes as read by the card unchecked (hw_runloop.Revocation.note)."""
    from src.generic import hw_runloop

    noted = set()
    note = hw_runloop.Revocation.note

    def noting(self, key, readings):
        if getattr(readings, "card_unchecked", False):
            noted.add(key)
        return note(self, key, readings)

    monkeypatch.setattr(hw_runloop.Revocation, "note", noting)
    return noted


@needs_reader
@pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
def test_a_card_wrong_on_unchecked_batches_never_teaches_a_print(tmp_path, monkeypatch):
    """Under rule R (ADR-059 item 35) nothing the card reads comes near a print. A card right on every batch shape's
    first (checked) batch and wrong after it (its wrong answers change the text), never caught, reads every sheet, and
    every sheet it reads is planned without the layer: no print learned, no value given, nothing counted as "not taught
    by the card" (the values the card itself read unchecked are ADR-059's bound, not this layer's). (WP-D's review,
    point 1, before rule R: what the card read unchecked taught no print.)"""
    from src.generic import hw_card
    from tests.test_hw_reader import _fake

    scans = _sheets(tmp_path / "many", 60)
    _small_card_reading(monkeypatch)
    monkeypatch.setattr(hw_card, "BATCH_LINES", 2)  # tiny batches: every shape comes back, most batches unchecked
    _fake(monkeypatch, bad_after=0, bad_shift=0.6, bad_seen_only=True)
    once, record, _ = _read(tmp_path, scans, "card", _zone(), monkeypatch, local_processes=2, info_threads=2, device="auto")
    device = json.loads((tmp_path / "card" / hw_card.DEVICE_FILE).read_text(encoding="utf-8"))
    assert device["used"] == "card" and not device["wrong"], device
    counts = record["readOnce"]
    assert sum(v.get("notTaughtByCard", 0) for v in counts.values()) == 0
    assert not any(v.get("prints") for v in counts.values())
    assert record["sheets"]["withReadOnce"] == 0 and not any(row.get("reused") for row in once.values())


@needs_reader
@pytest.mark.skip(reason="ADR-064: printed values are not read any more, so nothing is read once; the read-once layer is unreachable and is deleted with this test in a later cleanup")
@pytest.mark.parametrize("late", [0.0, 3.0])
def test_a_card_caught_giving_wrong_answers_leaves_every_value_as_the_processor_reads_it(tmp_path, monkeypatch, late):
    """A card right on each batch shape's first, checked, batch and wrong after it (its wrong answers change the text),
    until an answer that is not a number catches it; once more with the processor's checks 3 s late (a busy machine).
    Whatever the timing: the sheets read again are exactly the sheets the card read unchecked, and every value ends as
    the processor reads it (a value given differs in spaces at most)."""
    import threading
    import time
    from concurrent.futures import Future

    from src.generic import hw_card
    from tests.test_hw_reader import _fake

    scans = _sheets(tmp_path / "many", 60)
    plain, _, _ = _read(tmp_path, scans, "plain", _zone(read_once=()), monkeypatch)
    _small_card_reading(monkeypatch)
    _fake(monkeypatch, bad_after=0, bad_shift=0.6, bad_seen_only=True, nan_at=30)
    if late:
        audit = handwriting.LocalZoneReader._card_audit

        def late_check(self, packed, widths, rows, cols):
            inner, outer = audit(self, packed, widths, rows, cols), Future()

            def back():
                time.sleep(late)
                try:
                    outer.set_result(inner.result())
                except BaseException as exc:
                    outer.set_exception(exc)

            threading.Thread(target=back, daemon=True).start()
            return outer

        monkeypatch.setattr(handwriting.LocalZoneReader, "_card_audit", late_check)
    noted = _noted(monkeypatch)
    once, record, _ = _read(tmp_path, scans, "card", _zone(), monkeypatch, local_processes=2, info_threads=2, device="auto")
    device = json.loads((tmp_path / "card" / hw_card.DEVICE_FILE).read_text(encoding="utf-8"))
    assert device["wrong"], device
    assert device["sheetsRevoked"] == len(noted), (device["sheetsRevoked"], len(noted))
    _same_as_read(once, plain)


def test_the_page_streak_map_made_only_when_needed_gives_the_same_decisions():
    """decide(page=...) makes the page's streak map only for a box that is not the same as the first print of its
    shortlist without it: the same decisions as with the map always made (it only leaves pixels out)."""
    targets = [("Class_Printed", CLASS, "text"), ("Subject_Printed", SUBJECT, "text")]
    always, needed = PrintReuse(targets, ["Class_Printed", "Subject_Printed"]), PrintReuse(targets, ["Class_Printed", "Subject_Printed"])
    for k in range(24):
        page = _page(k + 1, klass="008" if k % 7 == 3 else "006", name=NAMES[k % len(NAMES)], pen=k == 13)
        page[:, 333] = np.clip(page[:, 333].astype(int) - 9, 0, 255).astype(np.uint8)  # a streak down the page
        crops = handwriting.offline_target_crops(page, np.eye(3), targets)
        a = always.decide(crops, np.eye(3), always.page(page), [], True)
        b = needed.decide(crops, np.eye(3), None, [], True, page=page)
        assert (a.skip, a.given) == (b.skip, b.given)
        assert [(c, getattr(p, "ident", None), au) for c, _x, p, au in a.pending] == [(c, getattr(p, "ident", None), au) for c, _x, p, au in b.pending]
        values = {"Class_Printed": "008" if k % 7 == 3 else "006", "Subject_Printed": TITLE_TEXT}
        always.learned(a, values)
        needed.learned(b, values)
    assert always.summary() == needed.summary() and always.summary()["values"]["Subject_Printed"].get("reused", 0) > 0


def test_readings_the_card_gave_unchecked_never_teach_a_print():
    """WP-D's review, point 1, at the layer: a card wrong the same way on every sheet in batches the processor did not
    check (it agrees with itself) cannot establish a print, so nothing is ever given from it; readings equal to the
    processor's then teach the print as usual."""
    targets = [("Class_Printed", CLASS, "text"), ("Subject_Printed", SUBJECT, "text")]
    reuse = PrintReuse(targets, ["Class_Printed", "Subject_Printed"])
    wrong = {"Class_Printed": "008", "Subject_Printed": "ZOLVIC-BRANDEL OLYMPIAD OF TRIALS"}
    for k in range(12):
        page = _page(k + 1)
        crops = handwriting.offline_target_crops(page, np.eye(3), targets)
        plan = reuse.decide(crops, np.eye(3), None, [], True, page=page)
        assert not plan.given, k
        reuse.learned(plan, wrong, [0, 1])  # both values from the card, unchecked
    assert all(not prints for prints in reuse.library.prints.values())
    right = {"Class_Printed": "006", "Subject_Printed": TITLE_TEXT}
    given = []
    for k in range(12, 24):
        page = _page(k + 1)
        crops = handwriting.offline_target_crops(page, np.eye(3), targets)
        plan = reuse.decide(crops, np.eye(3), None, [], True, page=page)
        given += list(plan.given.values())
        reuse.learned(plan, right, ())  # read on the processor
    assert given and set(given) <= set(right.values())
