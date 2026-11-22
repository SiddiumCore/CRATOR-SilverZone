"""The correction window (SilverZone, ADR-064; owner, 22 November 2026: the printed details are not read any more, "we
only need the correction window").

* The template: a zone ``kind: "correction"`` with print boxes and areas left out, no column, never read; a
  printed-details zone saved before (ADR-055) is the same window.
* The check: one detector entry point (``correction.correction_marks``), the correction check of ADR-065
  (``correction_marks.marks``, policy "corrections"); made by the bubble reading on every straightened sheet
  (``runner.SheetProcessor``, which checks the check's model first), its verdict in the record row.
* The Correction column: 1 / 0 whenever the check ran (Handwriting Off too), blank when it could not; a batch read
  before keeps its own check's answer.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.generic import correction, printed_check
from src.generic.fields import TemplateModelError, normalize_crator, output_columns, zone_columns

PAGE = [700, 400]
WINDOW = {"id": "z_printed", "kind": "correction", "name": "Printed details", "rect": [0, 0, 700, 220],
          "printBoxes": [{"name": "Student's name", "rect": [10, 40, 420, 46]}, {"name": "Class", "rect": [10, 110, 70, 56]}],
          "ignore": [[500, 150, 150, 40]]}
OLD = {"id": "z_printed", "kind": "handwriting", "name": "Printed details", "engine": "local", "printed": True, "rect": [0, 0, 700, 220],
       "outputs": [{"name": "Participant_Name_Printed", "rect": [10, 40, 420, 46], "readOnce": True},
                   {"name": "Class_Printed", "rect": [10, 110, 70, 56], "label": "Class"}],
       "ignore": [[500, 150, 150, 40]]}
CONTACT = {"id": "z_contact", "kind": "handwriting", "name": "Contact", "engine": "local", "rect": [0, 300, 700, 80],
           "outputs": [{"name": "Mobile", "rect": [10, 310, 300, 50]}, {"name": "Email", "rect": [320, 310, 300, 50]}]}
BARCODE = {"id": "z_code", "kind": "barcode", "name": "Code", "rect": [450, 40, 200, 60]}


# ------------------------------------------------------------------------------------------ the template


def test_a_correction_window_has_no_column_and_keeps_its_print_boxes_and_areas_left_out():
    meta = normalize_crator({"zones": [WINDOW, CONTACT]}, PAGE)
    window = meta["zones"][0]
    assert window["kind"] == "correction" and window["required"] is False
    assert window["printBoxes"] == WINDOW["printBoxes"] and window["ignore"] == [[500, 150, 150, 40]]
    assert not {"outputs", "engine", "charset", "printed"} & window.keys()
    assert zone_columns(window) == [] and output_columns(meta) == ["Mobile", "Email"]


def test_a_print_box_must_lie_inside_its_window_an_area_left_out_outside_it_is_dropped():
    with pytest.raises(TemplateModelError, match="must lie inside the correction window"):
        normalize_crator({"zones": [dict(WINDOW, printBoxes=[{"name": "Far", "rect": [600, 300, 50, 50]}])]}, PAGE)
    window = normalize_crator({"zones": [dict(WINDOW, ignore=[[600, 300, 50, 50], [500, 150, 150, 40]])]}, PAGE)["zones"][0]
    assert window["ignore"] == [[500, 150, 150, 40]]
    unnamed = normalize_crator({"zones": [dict(WINDOW, printBoxes=[{"rect": [10, 40, 50, 20]}])]}, PAGE)["zones"][0]
    assert unnamed["printBoxes"] == [{"name": "Box 1", "rect": [10, 40, 50, 20]}]


def test_a_printed_details_zone_saved_before_is_a_correction_window_never_read():
    """ADR-064: a template or run snapshot made before (ADR-055) is read the new way: its values' boxes are the
    window's print boxes, nothing of it is read and it has no columns."""
    from src.generic.handwriting_plan import ai_unsure_zones, plan_zones, printed_columns

    meta = normalize_crator({"zones": [OLD, CONTACT]}, PAGE)
    window = meta["zones"][0]
    assert window["kind"] == "correction" and window["id"] == "z_printed" and window["ignore"] == OLD["ignore"]
    assert window["printBoxes"] == [{"name": "Participant_Name_Printed", "rect": [10, 40, 420, 46]}, {"name": "Class_Printed", "rect": [10, 110, 70, 56]}]
    assert output_columns(meta) == ["Mobile", "Email"] and printed_columns(meta) == []
    for engine in ("template", "local", "ai-unsure", "ai-batch"):
        ai, offline, _skipped = plan_zones(meta, engine)
        assert [zone["name"] for zone in ai + offline] in (["Contact"], [])
    assert [zone["name"] for zone in ai_unsure_zones(meta)] == ["Contact"]
    # A raw snapshot of an old batch (not normalised) is a window too, a legacy one (checked exactly as before).
    windows = correction.windows({"zones": [OLD, CONTACT]})
    assert len(windows) == 1 and windows[0]["legacy"] is True and windows[0]["printBoxes"] == window["printBoxes"]
    # A printed zone without a box for each value never was one: it stays a handwriting box.
    plain = dict(OLD, outputs=[{"name": "Name"}, {"name": "Class"}], engine="gemini")
    assert correction.from_printed_zone(plain) is None
    assert normalize_crator({"zones": [plain]}, PAGE)["zones"][0]["kind"] == "handwriting"


def test_the_library_gives_an_old_printed_zone_as_a_window(tmp_path):
    """The drawer and every screen get the window (library.load); the file is rewritten only by a save."""
    from src.generic.library import TemplateLibrary

    folder = tmp_path / "templates" / "printed-old"
    folder.mkdir(parents=True)
    raw = {"pageDimensions": PAGE, "crator": {"name": "Printed old", "zones": [OLD, CONTACT], "fields": []}}
    (folder / "template.json").write_text(json.dumps(raw), encoding="utf-8")
    library = TemplateLibrary(tmp_path / "builtin", tmp_path / "templates")
    zones = library.load("printed-old")["crator"]["zones"]
    assert zones[0]["kind"] == "correction" and zones[0]["printBoxes"][0]["name"] == "Participant_Name_Printed"
    assert zones[1] == CONTACT
    assert json.loads((folder / "template.json").read_text(encoding="utf-8"))["crator"]["zones"][0]["kind"] == "handwriting"


# ------------------------------------------------------------------------------------------ the check


def _page(blue_pen: bool = False, name: str = "NEVA KALOTE") -> np.ndarray:
    page = np.full((PAGE[1], PAGE[0], 3), 250, np.uint8)
    cv2.putText(page, name, (16, 74), cv2.FONT_HERSHEY_DUPLEX, 0.85, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.putText(page, "007", (18, 152), cv2.FONT_HERSHEY_DUPLEX, 0.9, (20, 20, 20), 2, cv2.LINE_AA)
    if blue_pen:
        cv2.line(page, (300, 185), (420, 190), (200, 80, 30), 3)  # blue pen below the name, outside every box
    return page


def _check(tmp_path, zones, picture=True):
    folder = tmp_path / "template"
    folder.mkdir(exist_ok=True)
    if picture:
        cv2.imwrite(str(folder / "reference.jpg"), _page(name="ORVA TELIN"))
    return correction.CorrectionCheck.for_template({"zones": zones}, folder)


def test_the_check_says_marked_clean_or_unchecked(tmp_path):
    check = _check(tmp_path, [WINDOW, CONTACT])
    clean, written = tmp_path / "clean.png", tmp_path / "written.png"
    cv2.imwrite(str(clean), _page())
    cv2.imwrite(str(written), _page(blue_pen=True))
    identity = np.eye(3)
    # ADR-066: the finder's own verdict (a mark of the size floor: the sheet goes to AI) whenever the check ran.
    assert check.state(clean, identity) == {"printedCheck": "clean", "printedFlag": False}
    assert check.state(written, identity) == {"printedCheck": "marked", "printedFlag": True}
    assert check.state(written, None) == {"printedCheck": "unchecked"}  # not straightened
    assert check.state(tmp_path / "missing.png", identity) == {"printedCheck": "unchecked"}
    assert correction.CorrectionCheck.for_template({"zones": [CONTACT]}, tmp_path) is None  # no window: nothing to check


def test_every_check_goes_through_the_one_detector_entry_point(tmp_path, monkeypatch):
    """ADR-064: the accurate detector replaces ``correction_marks`` (and ``correction_prepare``) and nothing else; they
    are ADR-065's ``correction_marks.marks`` (policy "corrections") and ``correction_marks.prepare``. Since ADR-066 the
    run's check takes the verdict and the finder's own one (policy "P1") from one pass, ``correction_verdicts``: equal to
    ``correction_marks`` and to ``marks`` under "P1" (below, and on many windows in test_ai_correction.py)."""
    from src.generic import correction_marks as finder

    calls = []
    real = correction.correction_marks
    real_verdicts = correction.correction_verdicts

    def spy(crop, value_rects, ignore_rects=(), reference=None, prepared=None):
        calls.append((crop.shape, [list(rect) for rect in value_rects], [list(rect) for rect in ignore_rects]))
        return real_verdicts(crop, value_rects, ignore_rects, reference, prepared)

    monkeypatch.setattr(correction, "correction_verdicts", spy)
    check = _check(tmp_path, [WINDOW, CONTACT, BARCODE])
    scan = tmp_path / "s.png"
    cv2.imwrite(str(scan), _page(blue_pen=True))
    assert check.state(scan, np.eye(3))["printedCheck"] == "marked"
    # the window's crop at one pixel per template unit; its print boxes; its own area left out and the barcode inside it
    assert calls == [((220, 700, 3), [[10, 40, 420, 46], [10, 110, 70, 56]], [[450, 40, 200, 60], [500, 150, 150, 40]])]
    crop = printed_check.page_crop(cv2.imread(str(scan)), np.eye(3), WINDOW["rect"])
    rects = [box["rect"] for box in WINDOW["printBoxes"]]
    assert real(crop, rects, [], None, None) == finder.marks(crop, rects, [], None, None, policy="corrections")
    reference = check.reference(0)
    prepared = correction.correction_prepare(reference, crop.shape[:2], rects)
    assert prepared.keys() == finder.prepare(reference, crop.shape[:2], rects).keys()
    assert real(crop, rects, [], None, prepared) == finder.marks(crop, rects, [], reference, None, policy="corrections")
    assert real_verdicts(crop, rects, [], None, prepared) == (
        finder.marks(crop, rects, [], reference, None, policy="corrections")["marked"],
        finder.marks(crop, rects, [], reference, None, policy="P1")["marked"])


def test_a_legacy_window_is_checked_against_the_page_picture_as_before(tmp_path):
    """A printed-details zone of a template or run snapshot made before: the same detector entry point, with the page
    picture as its template picture (white beyond the page, as before ADR-064). Since ADR-065 its verdict is the new
    check's; ADR-055's PrintedCheck answers only for batches read before (``sheet_state``)."""
    from src.generic import correction_marks as finder

    folder = tmp_path / "template"
    folder.mkdir()
    cv2.imwrite(str(folder / "reference.jpg"), _page(name="ORVA TELIN"))
    new = correction.CorrectionCheck.for_template({"zones": [OLD, CONTACT, BARCODE]}, folder)
    reference = printed_check.page_crop(cv2.imread(str(folder / "reference.jpg")), np.eye(3), OLD["rect"])
    assert np.array_equal(new.reference(0), reference)
    rects = [output["rect"] for output in OLD["outputs"]]
    for index, blue in enumerate((False, True)):
        scan = tmp_path / f"s{index}.png"
        cv2.imwrite(str(scan), _page(blue_pen=blue))
        crop = printed_check.page_crop(cv2.imread(str(scan)), np.eye(3), OLD["rect"])
        expected = finder.marks(crop, rects, [BARCODE["rect"], OLD["ignore"][0]], reference, None, policy="corrections")["marked"]
        assert (new.state(scan, np.eye(3))["printedCheck"] == "marked") == expected == blue


def test_a_new_window_takes_the_template_picture_beyond_the_page_from_reference_full(tmp_path):
    """Print right of the page (the owner's sheets: a black dot at the top right) is in reference_full.jpg only."""
    folder = tmp_path / "template"
    folder.mkdir()
    cv2.imwrite(str(folder / "reference.jpg"), np.full((PAGE[1], PAGE[0], 3), 250, np.uint8))
    full = np.full((PAGE[1] + 40, PAGE[0] + 60, 3), 250, np.uint8)
    cv2.circle(full, (30 + 720, 20 + 50), 9, (10, 10, 10), -1)  # page (720, 50): right of the page
    cv2.imwrite(str(folder / "reference_full.jpg"), full)
    meta = {"referenceFull": {"file": "reference_full.jpg", "rect": [-30, -20, PAGE[0] + 60, PAGE[1] + 40]},
            "zones": [dict(WINDOW, rect=[0, 0, 740, 220])]}
    check = correction.CorrectionCheck.for_template(meta, folder)
    reference = check.reference(0)
    assert reference.shape[:2] == (220, 740) and reference[50, 720].max() < 80 and reference[50, 100].min() > 200
    legacy = correction.CorrectionCheck.for_template({"referenceFull": meta["referenceFull"], "zones": [dict(OLD, rect=[0, 0, 740, 220])]}, folder)
    assert legacy.reference(0)[50, 720].min() > 200  # as before ADR-064: white beyond the page


def test_the_bubble_reading_checks_every_straightened_sheet(tmp_path, monkeypatch):
    """runner.SheetProcessor: the record row says the check's verdict (``printedCheck``); a template without a window
    gets no such key. A template with a window has the check's model checked first (ADR-065: in a release it is
    encrypted; a damaged or missing one stops the batch before any sheet is read)."""
    from src.engine import template_documents as documents
    from src.generic import model_assets
    from src.generic.runner import SheetProcessor

    groups = []
    real_validate = model_assets.validate_encrypted_models
    monkeypatch.setattr(model_assets, "validate_encrypted_models", lambda *, group=None: groups.append(group) or real_validate(group=group))

    def processor(zones):
        source = tmp_path / ("with" if zones else "without")
        document = {"pageDimensions": PAGE, "bubbleDimensions": [20, 20], "fieldBlocks": {}, "preProcessors": [],
                    "crator": {"name": "Window", "fields": [], "zones": zones}}
        from src.generic.fields import compile_template

        path = documents.write_template(source, compile_template(document))
        cv2.imwrite(str(source / "reference.jpg"), _page(name="ORVA TELIN"))
        return SheetProcessor(str(path), str(source), None, str(tmp_path), str(tmp_path / "out"))

    clean, written = tmp_path / "clean.png", tmp_path / "written.png"
    cv2.imwrite(str(clean), _page())
    cv2.imwrite(str(written), _page(blue_pen=True))
    with_window = processor([WINDOW, CONTACT])
    assert groups == ["correction"]
    assert with_window.process(0, clean)["printedCheck"] == "clean"
    assert with_window.process(1, written)["printedCheck"] == "marked"
    assert "printedCheck" not in processor([CONTACT]).process(0, written)
    assert groups == ["correction"]  # no window: no model to check


# ------------------------------------------------------------------------------------------ the Correction column


def test_what_the_correction_column_says():
    state = correction.sheet_state
    assert state({"printedCheck": "marked"}, None, [], True, {}) == "marked"
    assert state({"printedCheck": "clean"}, None, [], True, {}) == "clean"  # Handwriting Off: still checked
    assert state({"printedCheck": "unchecked"}, None, [], True, {}) == "unchecked"
    assert state({}, None, [], True, {}) == "unchecked"  # a sheet the bubble reading could not straighten
    assert state({}, None, [], False, {}) is None  # no window: no Correction column
    # a batch read before ADR-064: its handwriting reading's check, as before
    old = {"values": {"Name_Printed": "A"}, "marked": ["Name_Printed"], "error": ""}
    assert state({}, old, ["Name_Printed"], True, {"Name_Printed": ""}) == "marked"
    assert state({}, dict(old, marked=[]), ["Name_Printed"], True, {"Name_Printed": ""}) == "clean"
    assert state({}, None, ["Name_Printed"], True, {"Name_Printed": ""}) == "unchecked"  # Handwriting Off then


def _batch(root: Path, rows, handwriting=None, meta_zones=(WINDOW, CONTACT)) -> Path:
    out = root / "results"
    record = out / ".crator"
    (record / "template").mkdir(parents=True)
    columns = ["Q1", "Mobile", "Email"]
    summary = {"format": 1, "app": "CRATOR", "templateName": "W", "templateId": "w", "inputDir": str(root), "outputDir": str(out),
               "columns": columns, "pageDimensions": PAGE, "counts": {"total": len(rows)}}
    (record / "run.json").write_text(json.dumps(summary), encoding="utf-8")
    meta = normalize_crator({"zones": list(meta_zones), "fields": []}, PAGE)
    (record / "template" / "template.json").write_text(json.dumps({"pageDimensions": PAGE, "crator": meta}), encoding="utf-8")
    sheets = []
    for index, patch in enumerate(rows):
        path = root / f"S{index}.jpg"
        sheets.append({"i": index, "file": path.name, "rel": path.name, "path": str(path), "folder": "x", "status": "ok",
                       "issues": [], "values": {column: "" for column in columns}, **patch})
    (record / "sheets.jsonl").write_text("".join(json.dumps(row) + "\n" for row in sheets), encoding="utf-8")
    if handwriting is not None:
        (record / "handwriting.jsonl").write_text("".join(json.dumps(dict(row, path=str(root / f"S{i}.jpg"))) + "\n" for i, row in enumerate(handwriting)), encoding="utf-8")
    return out


def test_correction_comes_from_the_bubble_reading_also_with_handwriting_off(tmp_path):
    from src.generic.export import table_rows
    from src.generic.overlay import iter_sheets
    from src.generic.runstore import load_run

    rows = [{"printedCheck": "marked"}, {"printedCheck": "clean"}, {"status": "error", "M": None}, {"printedCheck": "unchecked"}]
    out = _batch(tmp_path, rows)  # no handwriting.jsonl: Handwriting Off
    summary, sheets = load_run(out)
    header, table = table_rows(summary, sheets)
    assert summary["correctionWindow"] is True and summary["printedColumns"] == []
    assert header[-2:] == ["Handwriting To Check", "Correction"]
    assert [row[-1] for row in table] == ["1", "0", "", ""]
    assert [[item["code"] for item in sheet["issues"]] for sheet in sheets][:2] == [["pr_marked"], []]
    assert sheets[0]["status"] == "ok"  # a note, not a problem
    assert [sheet.get("printedUnchecked", False) for sheet in sheets] == [False, False, True, True]
    # the streaming writer's overlay gives the same sheets (ADR-056)
    streamed = list(iter_sheets(out))
    assert [table_rows(summary, [sheet])[1][0][-1] for sheet in streamed] == ["1", "0", "", ""]
    # with handwriting read the verdict stays the bubble reading's
    hw = [{"values": {"Mobile": "9", "Email": "e"}, "uncertain": [], "crossed": [], "error": ""} for _ in rows]
    out2 = _batch(tmp_path / "hw", rows, hw)
    assert [row[-1] for row in table_rows(*load_run(out2))[1]] == ["1", "0", "", ""]


def test_a_template_without_a_window_has_no_correction_column(tmp_path):
    from src.generic.export import table_rows
    from src.generic.runstore import load_run

    out = _batch(tmp_path, [{}], meta_zones=(CONTACT,))
    summary, sheets = load_run(out)
    assert summary["correctionWindow"] is False and "Correction" not in table_rows(summary, sheets)[0]


def test_reading_an_old_batch_again_keeps_its_printed_values_and_its_checks_answer(tmp_path):
    """ADR-064: a batch read before (its printed values in handwriting.jsonl, its check's ``marked``) read again: the
    printed values are not read, they and the verdict are kept (handwriting.carried_values)."""
    from src.generic.handwriting import carried_values

    final = tmp_path / "handwriting.jsonl"
    rows = [{"path": "a.jpg", "values": {"Participant_Name_Printed": "ORVA TELIN", "Mobile": "9"}, "uncertain": [], "marked": ["Participant_Name_Printed"]},
            {"path": "b.jpg", "values": {"Participant_Name_Printed": "QUIVEN DARSOL", "Mobile": "8"}, "uncertain": []}]
    final.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    carried = carried_values(final, {"Mobile", "Email"}, lambda path: str(path))
    assert carried["a.jpg"] == {"values": {"Participant_Name_Printed": "ORVA TELIN"}, "uncertain": [], "marked": ["Participant_Name_Printed"]}
    assert "marked" not in carried["b.jpg"]
