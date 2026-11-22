"""Sheets scanned upside down (turned 180 degrees) are read as if scanned upright (ADR-063, src/generic/orientation.py).

Measured on the owner's batches (kept out of the repository): today such a sheet was read with every answer and every
barcode wrong, never refused. Here the repository's sample sheets play the owner's, turned in memory (``cv2.rotate``:
exact) or saved as lossless PNG, so the only difference from the upright scan is the turn:

* the test: an upright sheet is never turned, a turned one always is, a sheet of another design is "not clear";
* the turned scan is read from exactly the upright pixels: same page, same answers, same codes; its record differs
  only in the file, its fingerprint, its matrix (which takes the turn) and ``"turned": 1``; an upright record has no
  new key at all;
* every later cut from the scan file with the record's matrix (codes, handwriting, the printed check, Results,
  the AI crops) is the upright cut, pixel for pixel, on each way the handwriting reader takes the matrix;
* a record made before this change keeps what it holds;
* the JPG copy of such a sheet is made again upright, in one step, never seen half written, before the scans move.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from PIL import Image

from src.engine import SheetTemplate
from src.generic import geometry, orientation
from src.generic.frame_check import LazyReference
from src.generic.runner import GenericRun, SheetProcessor, _straighten_frame, build_tuning_config, straighten_checked
from tests.test_results_round3 import client  # noqa: F401  (fixture: the agent, in-process)

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "templates" / "library"
OLYMPIAD = LIBRARY / "olympiad-50"
SAMPLES = (ROOT / "inputs" / "Input_1.jpeg", ROOT / "inputs" / "Input_2.jpeg")


def _document(folder: Path = OLYMPIAD) -> dict:
    return json.loads((folder / "template.json").read_text(encoding="utf-8"))


def _template(folder: Path = OLYMPIAD) -> SheetTemplate:
    return SheetTemplate(folder / "template.json", build_tuning_config(folder, _document(folder)))


def _straighten(template, image, folder: Path = OLYMPIAD, frame_only: bool = False):
    document = _document(folder)
    how = _straighten_frame if frame_only else straighten_checked
    return how(template, image, "test", uses_markers=True, legacy=document["crator"].get("validation") == "legacy",
               page_dimensions=document["pageDimensions"], reference=LazyReference(folder, folder))


def _grey(path: Path) -> np.ndarray:
    return cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)


def _page_to_scan(sheet, folder: Path = OLYMPIAD) -> np.ndarray:
    return geometry.invert(geometry.original_to_page(sheet.matrix, sheet.shape, _document(folder)["pageDimensions"]))


# ------------------------------------------------------------------ the test itself


def test_the_rule_and_its_measured_basis():
    # Named constants (ADR-063): turned only on a clear win, upright or turned.
    assert (orientation.TURN_MARGIN, orientation.TURN_FLOOR) == (0.15, 0.40)
    assert orientation.clearly(0.55, 0.36) and orientation.clearly(0.502, 0.343)  # the measured extremes, met
    assert not orientation.clearly(0.50, 0.36)  # a win of 0.14
    assert not orientation.clearly(0.39, 0.10)  # below the floor
    assert not orientation.clearly(0.30, 0.25)  # neither clear: another design (EBSR002-like)


def test_a_missing_or_blank_picture_gives_no_test():
    assert orientation.prepare(None) is None
    assert orientation.prepare(np.full((900, 700), 255, np.uint8)) is None
    assert orientation.prepare(np.zeros((40, 40), np.uint8)) is None
    picture = _grey(OLYMPIAD / "reference.jpg")
    upright, turned = orientation.prepare(picture)
    assert len(upright) == len(turned) >= orientation.MIN_PRINT


@pytest.mark.parametrize("sample", SAMPLES, ids=lambda path: path.stem)
def test_an_upright_sheet_is_never_turned_and_a_turned_one_is_read_from_the_upright_pixels(sample):
    template = _template()
    image = _grey(sample)
    upright, action, _ = _straighten(template, image)
    assert upright is not None and action == "ok"
    assert not upright.turned and upright.orient is None
    # Exactly today's frame for an upright sheet.
    today, _, _ = _straighten(template, image, frame_only=True)
    assert np.array_equal(today.page, upright.page) and np.array_equal(today.matrix, upright.matrix)

    turned_scan = cv2.rotate(image, cv2.ROTATE_180)
    turned, action, _ = _straighten(template, turned_scan)
    assert turned is not None and action == "ok" and turned.turned
    assert np.array_equal(turned.page, upright.page)  # the same page, so the same answers
    height, width = image.shape
    turn = orientation.turn_matrix(width, height)
    assert np.allclose(turned.matrix, upright.matrix @ turn)
    # The marker centres are where they are on the turned scan.
    expected = np.asarray(upright.marker_centres_original) * -1 + [width - 1, height - 1]
    assert np.allclose(turned.marker_centres_original, expected)
    # Today the turned scan straightens onto an upside-down page (the markers are the same in every corner).
    old, old_action, _ = _straighten(template, turned_scan, frame_only=True)
    assert old is not None and old_action == "ok" and not np.array_equal(old.page, upright.page)


def test_the_matrix_of_the_turned_scan_cuts_the_upright_pixels_everywhere():
    from src.generic.icr import crop_comb
    from src.generic.printed_check import page_crop
    from src.generic.zones import crop_zone

    template = _template()
    image = _grey(SAMPLES[0])
    colour = cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR)
    turned_grey, turned_colour = cv2.rotate(image, cv2.ROTATE_180), cv2.rotate(colour, cv2.ROTATE_180)
    up = _page_to_scan(_straighten(template, image)[0])
    down = _page_to_scan(_straighten(template, turned_grey)[0])
    page = _document()["pageDimensions"]
    rects = [[30, 40, 400, 90], [700, 1200, 300, 120], [-20, -15, 200, 60], [5, 5, page[0] - 10, page[1] - 10]]
    for rect in rects:
        assert np.array_equal(geometry.warp_page_rect(image, up, rect), geometry.warp_page_rect(turned_grey, down, rect))
        zone = {"rect": rect, "kind": "barcode"}
        assert np.array_equal(crop_zone(image, up, zone, page), crop_zone(turned_grey, down, zone, page))
        assert np.array_equal(page_crop(colour, up, rect), page_crop(turned_colour, down, rect))
        assert np.array_equal(crop_comb(image, up, rect, 4)[0], crop_comb(turned_grey, down, rect, 4)[0])
        assert np.array_equal(geometry.aligned_region_image(colour, up, rect, 300),
                              geometry.aligned_region_image(turned_colour, down, rect, 300))
    assert np.array_equal(geometry.aligned_page_image(colour, up, page, 900), geometry.aligned_page_image(turned_colour, down, page, 900))
    # The drawer's picture around the frame ends where the scan ends: turned, that edge can fall one pixel further
    # (the scan's outline maps to whole pixels either side); inside it every pixel is the same.
    a, (ax, ay, aw, ah) = geometry.full_page_image(colour, up, page, 0.05)
    b, (bx, by, bw, bh) = geometry.full_page_image(turned_colour, down, page, 0.05)
    x0, y0, x1, y1 = max(ax, bx), max(ay, by), min(ax + aw, bx + bw), min(ay + ah, by + bh)
    assert abs(aw - bw) <= 1 and abs(ah - bh) <= 1 and (x1 - x0) * (y1 - y0) > 0.99 * aw * ah
    assert np.array_equal(a[y0 - ay:y1 - ay, x0 - ax:x1 - ax], b[y0 - by:y1 - by, x0 - bx:x1 - bx])


def test_a_sheet_of_another_design_is_not_clear_and_read_as_scanned(tmp_path):
    folder = tmp_path / "other"
    shutil.copytree(OLYMPIAD, folder)
    # The template's picture is of another sheet design: nothing lines up either way.
    shutil.copy(LIBRARY / "designer-survey-20" / "reference.jpg", folder / "reference.jpg")
    template = _template(folder)
    image = _grey(SAMPLES[0])
    for scan in (image, cv2.rotate(image, cv2.ROTATE_180)):
        sheet, _, _ = _straighten(template, scan, folder)
        today, _, _ = _straighten(template, scan, folder, frame_only=True)
        assert not sheet.turned and sheet.orient is not None and len(sheet.orient) == 2
        assert np.array_equal(sheet.page, today.page) and np.array_equal(sheet.matrix, today.matrix)


def test_a_template_without_a_picture_is_not_tested(tmp_path):
    folder = tmp_path / "bare"
    shutil.copytree(OLYMPIAD, folder)
    (folder / "reference.jpg").unlink()
    template = _template(folder)
    turned_scan = cv2.rotate(_grey(SAMPLES[0]), cv2.ROTATE_180)
    sheet, _, _ = _straighten(template, turned_scan, folder)
    today, _, _ = _straighten(template, turned_scan, folder, frame_only=True)
    assert not sheet.turned and sheet.orient is None and np.array_equal(sheet.page, today.page)


class _Sheet:
    def __init__(self, page):
        self.page, self.matrix, self.marker_centres_original = page, np.eye(3), None
        self.turned, self.orient = False, None


def test_a_refused_frame_that_looks_turned_tries_the_turned_scan_and_others_are_searched_once():
    template = _template()
    image = _grey(SAMPLES[0])
    prepared = LazyReference(OLYMPIAD, OLYMPIAD).orientation()
    turned_scan = cv2.rotate(image, cv2.ROTATE_180)
    refused = (None, "refuse", "the marks found in the corners do not line up the sheet with its template")
    # The frame found on the turned scan, refused by the checks (the owner's EBDL0040098 turned: a frame far from
    # square): its page lines up better turned, so the turned scan is straightened, and read.
    frame_found = _straighten(template, turned_scan, frame_only=True)[0]
    calls = []

    def again(picture):
        calls.append(1)
        return _straighten(template, picture, frame_only=True)

    sheet, action, _ = orientation.settle(refused, turned_scan, again, prepared, frame_found)
    assert sheet is not None and sheet.turned and action == "ok" and calls == [1]
    # A refused frame that lines up no better turned (an upright sheet, a template that does not fit): searched once.
    upright_frame = _straighten(template, image, frame_only=True)[0]
    calls.clear()
    assert orientation.settle(refused, image, again, prepared, upright_frame) == refused and calls == []
    # Nothing found at all: as before, nothing else is tried.
    assert orientation.settle((None, "ok", ""), image, again, prepared, None) == (None, "ok", "") and calls == []


def test_a_turned_page_not_confirmed_after_turning_is_read_as_scanned():
    prepared = LazyReference(OLYMPIAD, OLYMPIAD).orientation()
    template = _template()
    turned_scan = cv2.rotate(_grey(SAMPLES[0]), cv2.ROTATE_180)
    first = _straighten(template, turned_scan, frame_only=True)
    blank = (_Sheet(np.full((942, 666), 255, np.uint8)), "ok", "")
    kept = orientation.settle(first, turned_scan, lambda picture: blank, prepared)
    assert kept[0] is first[0] and not kept[0].turned and kept[0].orient is not None


# ------------------------------------------------------------------ the records


def _write(path: Path, image: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), image)
    return path


def _pair(tmp_path: Path):
    """The same colour pixels upright and turned, lossless (PNG), in two folders, under the same name."""
    colour = cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR)
    up = _write(tmp_path / "up" / "sheet.png", colour)
    down = _write(tmp_path / "down" / "sheet.png", cv2.rotate(colour, cv2.ROTATE_180))
    return up, down


def _processor(tmp_path: Path, folder: Path) -> SheetProcessor:
    return SheetProcessor(str(OLYMPIAD / "template.json"), str(OLYMPIAD), None, str(folder), str(tmp_path / "out"), local_icr=False)


def test_the_record_of_a_turned_sheet_is_the_upright_record_with_the_turn(tmp_path):
    up, down = _pair(tmp_path)
    upright = _processor(tmp_path, up.parent).process(0, up)
    turned = _processor(tmp_path, down.parent).process(0, down)
    assert "turned" not in upright and "orient" not in upright
    assert turned["turned"] == 1
    differ = {key for key in set(upright) | set(turned) if upright.get(key) != turned.get(key)}
    assert differ == {"path", "folder", "sha256", "scan", "M", "turned"}
    height, width = cv2.imread(str(up), cv2.IMREAD_GRAYSCALE).shape
    expected = orientation.turn_matrix(width, height) @ geometry.matrix_from_list(upright["M"])
    assert np.allclose(geometry.matrix_from_list(turned["M"]), expected)
    assert upright["status"] == turned["status"] and upright["values"] == turned["values"]


def test_a_run_counts_its_turned_and_unclear_sheets(tmp_path):
    colour = cv2.imread(str(SAMPLES[1]), cv2.IMREAD_COLOR)
    scans = tmp_path / "scans"
    _write(scans / "a.png", colour)
    _write(scans / "b.png", cv2.rotate(colour, cv2.ROTATE_180))
    _write(scans / "c.png", cv2.rotate(cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR), cv2.ROTATE_180))
    summary = GenericRun(scans, tmp_path / "out", OLYMPIAD / "template.json", num_threads=2, read_zones=False,
                         local_icr=False, progress=lambda line: None).run()
    assert summary["turned"] == 2 and "orientUnsure" not in summary
    rows = [json.loads(line) for line in (tmp_path / "out" / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [row.get("turned") for row in rows] == [None, 1, 1]
    assert rows[0]["values"] == rows[1]["values"]
    # Read with a template whose picture is of another design: nothing turned, every sheet counted "not clear".
    other = tmp_path / "other"
    shutil.copytree(OLYMPIAD, other)
    shutil.copy(LIBRARY / "designer-survey-20" / "reference.jpg", other / "reference.jpg")
    summary = GenericRun(scans, tmp_path / "out2", other / "template.json", num_threads=1, read_zones=False,
                         local_icr=False, progress=lambda line: None).run()
    assert "turned" not in summary and summary["orientUnsure"] == 3


def test_an_upright_run_writes_the_record_it_wrote_before(tmp_path, monkeypatch):
    """With no sheet turned the record is byte for byte the one written without the test (frame only)."""
    scans = tmp_path / "scans"
    scans.mkdir()
    for index, sample in enumerate(SAMPLES):
        shutil.copy(sample, scans / f"{index}.jpeg")
    GenericRun(scans, tmp_path / "new", OLYMPIAD / "template.json", num_threads=1, progress=lambda line: None).run()
    from src.generic import runner

    monkeypatch.setattr(runner, "straighten_checked", runner._straighten_frame)
    GenericRun(scans, tmp_path / "old", OLYMPIAD / "template.json", num_threads=1, progress=lambda line: None).run()
    new = (tmp_path / "new" / ".crator" / "sheets.jsonl").read_bytes()
    assert new == (tmp_path / "old" / ".crator" / "sheets.jsonl").read_bytes()
    assert b'"turned"' not in new and b'"orient"' not in new


# ------------------------------------------------------------------ the readers that cut from the scan later


def test_handwriting_cuts_are_upright_on_every_way_the_reader_takes_the_matrix(tmp_path):
    from src.generic import handwriting as hw

    up, down = _pair(tmp_path)
    upright = _processor(tmp_path, up.parent).process(0, up)
    turned = _processor(tmp_path, down.parent).process(0, down)
    document = _document()
    zones = [{"id": "z", "kind": "handwriting", "name": "Box", "rect": [40, 1450, 900, 120], "outputs": [{"name": "Box"}]}]
    aligner = hw._Aligner(OLYMPIAD / "template.json", OLYMPIAD, document, None)
    reference = aligner.zone_crops(cv2.imread(str(up), cv2.IMREAD_GRAYSCALE), geometry.matrix_from_list(upright["M"]), zones)
    grey = cv2.imread(str(down), cv2.IMREAD_GRAYSCALE)
    # 1. The run's stage (the bubble worker hands its matrix over).
    stage = tmp_path / "stage"
    stage.mkdir()
    hw.write_stage(stage, down, document["pageDimensions"], geometry.matrix_from_list(turned["M"]))
    hw.mark_stage_done(stage)
    staged = hw.StagedMatrices(stage, document["pageDimensions"])
    try:
        from_stage = staged.take(down)
    finally:
        staged.close()
    # 2. The record (Results: Read handwriting again).
    record = tmp_path / "sheets.jsonl"
    record.write_text(json.dumps(turned) + "\n", encoding="utf-8")
    fingerprint, from_record = hw.recorded_matrices(record)[hw._path_key(down)]
    assert fingerprint == turned["scan"]
    # 3. The reader straightens the sheet itself.
    scan, from_aligner = aligner.align(down)
    for matrix in (from_stage, from_record, from_aligner):
        crops = aligner.zone_crops(grey, matrix, zones)
        assert all(np.array_equal(a, b) for a, b in zip(crops, reference))


def test_results_shows_the_turned_sheet_upright(tmp_path):
    from src.generic.review import sheet_image, view_extent

    up, down = _pair(tmp_path)
    upright = _processor(tmp_path, up.parent).process(0, up)
    turned = _processor(tmp_path, down.parent).process(0, down)
    document = _document()
    page = document["pageDimensions"]
    extent = view_extent(document["crator"], page)
    assert np.array_equal(sheet_image(upright, page), sheet_image(turned, page))
    assert np.array_equal(sheet_image(upright, page, extent=extent), sheet_image(turned, page, extent=extent))


def test_a_record_made_before_this_change_keeps_what_it_holds(tmp_path):
    """A batch read before ADR-063 holds an upside-down sheet with today's matrix: Results and Read handwriting again
    use that matrix as it is (the batch must be processed again); nothing turns it silently."""
    from src.generic import handwriting as hw
    from src.generic.review import sheet_image

    _up, down = _pair(tmp_path)
    old_sheet = _straighten(_template(), cv2.imread(str(down), cv2.IMREAD_GRAYSCALE), frame_only=True)[0]
    old = _processor(tmp_path, down.parent).process(0, down)
    old.pop("turned")
    old["M"] = geometry.matrix_to_list(_page_to_scan(old_sheet), digits=None)
    record = tmp_path / "sheets.jsonl"
    record.write_text(json.dumps(old) + "\n", encoding="utf-8")
    _fingerprint, matrix = hw.recorded_matrices(record)[hw._path_key(down)]
    assert np.array_equal(matrix, geometry.matrix_from_list(old["M"]))
    page = _document()["pageDimensions"]
    shown = sheet_image(old, page)
    assert np.array_equal(shown, geometry.aligned_page_image(cv2.imread(str(down), cv2.IMREAD_COLOR), matrix, page, 1240))


# ------------------------------------------------------------------ the JPG copies


def _jpeg(path: Path, image: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB)).save(path, "JPEG", quality=97, dpi=(150, 150))
    return path


def test_the_copy_of_a_turned_scan_is_made_upright_with_the_same_rules(tmp_path):
    from src.tools.jpg_compressor import compress_image_file

    colour = cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR)
    up = _jpeg(tmp_path / "up.jpeg", colour)
    down = _jpeg(tmp_path / "down.jpeg", cv2.rotate(colour, cv2.ROTATE_180))
    compress_image_file(str(up), str(tmp_path / "copies" / "up.jpg"))
    compress_image_file(str(down), str(tmp_path / "copies" / "down.jpg"), turn=True)
    with Image.open(tmp_path / "copies" / "up.jpg") as a, Image.open(tmp_path / "copies" / "down.jpg") as b:
        assert a.size == b.size and a.info.get("dpi") == b.info.get("dpi")
        difference = np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16))
    assert difference.mean() < 2.5  # the same picture (two JPEG saves apart); turned it would differ by ~60
    assert sorted(path.name for path in (tmp_path / "copies").iterdir()) == ["down.jpg", "up.jpg"]


def test_a_copy_made_again_while_the_folder_is_read_is_never_seen_broken(tmp_path):
    from src.generic.turned_copies import remake
    from src.tools.jpg_compressor import compress_image_file

    colour = cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR)
    down = _jpeg(tmp_path / "scans" / "down.jpeg", cv2.rotate(colour, cv2.ROTATE_180))
    folder = tmp_path / "copies"
    target = folder / "down.jpg"
    compress_image_file(str(down), str(target))
    seen, broken, stop = [0], [], threading.Event()

    def reader():
        while not stop.is_set():
            for path in folder.iterdir():
                if path.name != "down.jpg":
                    continue  # the temporary file under its own name: never the copy's name
                try:
                    with Image.open(path) as image:
                        image.load()  # the whole picture decodes
                    seen[0] += 1
                except FileNotFoundError:
                    broken.append("missing")  # the name must always be there
                except PermissionError:
                    pass  # opened at the instant of the replace (Windows): the reader tries again
                except Exception as error:
                    broken.append(repr(error))

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        for _ in range(15):
            made, errors = remake([(str(down), str(target))])
            assert (made, errors) == (1, [])
    finally:
        stop.set()
        thread.join()
    assert not broken and seen[0] > 0
    # A reader holding the copy open: the copy is put in place as soon as it lets go, never half written.
    handle = open(target, "rb")
    releaser = threading.Timer(0.6, handle.close)
    releaser.start()
    started = time.monotonic()
    assert remake([(str(down), str(target))]) == (1, [])
    releaser.join()
    assert time.monotonic() - started >= 0.5 or not handle.closed
    with Image.open(target) as image:
        image.load()
    assert [path.name for path in folder.iterdir()] == ["down.jpg"]


def test_the_turned_sheets_of_a_record_and_their_copies(tmp_path):
    from src.generic.turned_copies import copies_to_turn, turned_scans

    record = tmp_path / ".crator"
    record.mkdir()
    scans = tmp_path / "Scans" / "EBDL002"
    lines = [{"i": 0, "path": str(scans / "a.jpeg"), "values": {"Name": 'he wrote "turned":1'}},
             {"i": 1, "path": str(scans / "b.jpeg"), "turned": 1}]
    (record / "sheets.jsonl").write_text("".join(json.dumps(line, separators=(",", ":")) + "\n" for line in lines), encoding="utf-8")
    (record / "run.json").write_text(json.dumps({"runId": "r1", "turned": 1}), encoding="utf-8")
    assert turned_scans(record, "r1") == [str(scans / "b.jpeg")]
    assert turned_scans(record, "another run") == []  # a stopped run: the record in place is not its own
    (record / "run.json").write_text(json.dumps({"runId": "r1"}), encoding="utf-8")
    assert turned_scans(record, "r1") == []
    tasks = [(str(scans / "a.jpeg"), "copies/a.jpg"), (str(scans / "b.jpeg"), "copies/b.jpg"),
             (str(tmp_path / "Scans" / "MBDL005" / "b.jpeg"), "copies/b_2.jpg")]
    assert copies_to_turn(tasks, [str(scans / "B.JPEG")]) == [(str(scans / "b.jpeg"), "copies/b.jpg")]
    assert copies_to_turn(tasks, []) == []


# ------------------------------------------------------------------ through the agent


def test_a_run_reads_a_turned_sheet_upright_and_its_copy_is_turned_before_the_scans_move(client, tmp_path, monkeypatch):
    from src.generic.result_files import COMPRESSED_FOLDER
    from src.tools import jpg_compressor
    from tests.test_bundle_batches import _copies_done, _session, _start
    from tests.test_generic_api import _wait_done
    from tests.test_moved_scans_readers import _moved

    colour = cv2.imread(str(SAMPLES[0]), cv2.IMREAD_COLOR)
    scans = tmp_path / "Scans"
    _jpeg(scans / "EBDL002" / "a.jpeg", colour)
    _jpeg(scans / "EBDL002" / "b.jpeg", cv2.rotate(colour, cv2.ROTATE_180))
    root = tmp_path / "Output"
    made_again = []
    real = jpg_compressor.compress_image_file

    def slow_when_turned(source, dest, cancel_event=None, turn=False):
        if turn:
            time.sleep(1.5)  # the scans move must still be waiting
            made_again.append((Path(source).name, (scans / "EBDL002" / "b.jpeg").is_file(), (scans / "EBDL002" / "a.jpeg").is_file()))
        return real(source, dest, cancel_event, turn=turn)

    monkeypatch.setattr(jpg_compressor, "compress_image_file", slow_when_turned)
    session_id = _session(client)
    response = _start(client, session_id, scans, root, compressJpg="true", moveScans="true")
    assert response.status_code == 200, response.text
    run = response.json()["runDir"]
    status = _wait_done(client, session_id)
    assert status["state"] == "done" and status["turned"] == 1, status
    copies = _copies_done(client, session_id)
    assert copies["state"] == "done", copies
    assert made_again == [("b.jpeg", True, True)]  # made again once, both scans still in place
    moves = _moved(client, run)
    assert moves["state"] == "done" and moves["moved"]["processed"] == 2
    assert (scans / "Processed_files" / "EBDL002" / "b.jpeg").is_file()
    with Image.open(root / COMPRESSED_FOLDER / "EBDL002" / "a.jpg") as a, Image.open(root / COMPRESSED_FOLDER / "EBDL002" / "b.jpg") as b:
        assert np.abs(np.asarray(a, np.int16) - np.asarray(b, np.int16)).mean() < 2.5
    sheets = {sheet["file"]: sheet for sheet in client.get("/api/runs/sheets", params={"dir": run}).json()["sheets"]}
    details = {name: client.get("/api/runs/sheet", params={"dir": run, "i": sheet["i"]}).json() for name, sheet in sheets.items()}
    assert details["b.jpeg"]["turned"] is True and details["a.jpeg"]["turned"] is False
    assert details["a.jpeg"]["values"] == details["b.jpeg"]["values"]
    pictures = {}
    for name, sheet in sheets.items():
        response = client.get("/api/runs/sheet/image", params={"dir": run, "i": sheet["i"], "w": 600})
        assert response.status_code == 200
        pictures[name] = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_GRAYSCALE)
    assert np.abs(pictures["a.jpeg"].astype(np.int16) - pictures["b.jpeg"].astype(np.int16)).mean() < 2.5
