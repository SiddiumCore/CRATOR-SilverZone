"""A sheet printed on another form becomes an error sheet, and no sheet of the right form does (src/generic/form_check.py;
owner, 22 December 2026).

The built-in designs play the forms: the 50-question quick test, the 100-question exam and the JEE pattern carry the
same corner marks on the same page, so a sheet of one straightens to a square frame with the template of another. Before
this change it was read, with answers taken from whatever is printed there. Everything here is drawn by the test.
"""

from __future__ import annotations

import csv
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.engine import SheetTemplate
from src.engine.template_documents import write_template
from src.generic import form_check, geometry, runner
from src.generic.calibrate import apply_calibration
from src.generic.frame_check import FRAME_ANGLE_LIMIT, FRAME_EDGE_LIMIT, LazyReference, frame_geometry
from src.generic.runner import GenericRun, SheetProcessor, build_tuning_config, straighten_checked
from src.generic.scan_moves import plan_rows

LIBRARY = Path(__file__).resolve().parents[1] / "templates" / "library"
QUICK, EXAM, JEE, SURVEY = ("designer-quick-test-50", "designer-standard-exam-100", "designer-jee-pattern", "designer-survey-20")
PAIRS = [(own, other) for own in (QUICK, EXAM, JEE) for other in (QUICK, EXAM, JEE) if own != other]  # (template, printed form)
NOTE = "Alignment unsure: " + form_check.OTHER_FORM_DETAIL


def _document(folder: Path) -> dict:
    return json.loads((folder / "template.json").read_text(encoding="utf-8"))


def _straighten(folder: Path, image: np.ndarray, reference=None):
    document = _document(folder)
    template = SheetTemplate(folder / "template.json", build_tuning_config(folder, document))
    return template, straighten_checked(template, image, "test", uses_markers=True, legacy=False, page_dimensions=document["pageDimensions"],
                                        reference=reference or LazyReference(folder, folder))


@pytest.fixture(scope="module")
def forms():
    """Each design as a filled sheet: one option of every question marked, on a scan at 120 dpi."""
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes

    made = {}
    for name in (QUICK, EXAM, JEE):
        image = rasterize(render_pdf_bytes(PRESETS[name][0]()), dpi=120, grayscale=True)[0].copy()
        folder = LIBRARY / name
        template, (sheet, action, _) = _straighten(folder, image)
        assert action == "ok" and sheet.orient is None
        back = geometry.invert(geometry.original_to_page(sheet.matrix, sheet.shape, _document(folder)["pageDimensions"]))
        for block in template.blocks:
            width, height = block.bubble_size
            for index, row in enumerate(block.rows):
                bubble = row[index % len(row)]
                point = np.float64([[[bubble.x + width / 2, bubble.y + height / 2]]])
                x, y = cv2.perspectiveTransform(point, back)[0, 0]
                cv2.circle(image, (round(x), round(y)), 6, 40, -1)
        made[name] = image
    return made


def _processor(folder: Path, tmp_path: Path) -> SheetProcessor:
    return SheetProcessor(str(folder / "template.json"), str(folder), None, str(tmp_path), str(tmp_path / "out"), local_icr=False)


def _read(folder: Path, image: np.ndarray, tmp_path: Path, processor=None) -> dict:
    path = tmp_path / "scan.png"
    cv2.imwrite(str(path), image)
    record = (processor or _processor(folder, tmp_path)).process(0, path)
    record.pop("scan")  # the time the file was written
    return record


def _without_the_check(monkeypatch):
    """The reader as it was before this change."""
    monkeypatch.setattr(runner, "check_form", lambda *args: ("ok", ""))


def _same_but_the_error(new: dict, old: dict) -> bool:
    """The same record, but for the error status and its note in both readings: every value read is kept."""
    note = {"col": "", "code": "frame_check", "msg": NOTE}
    new, old = json.loads(json.dumps(new)), json.loads(json.dumps(old))
    for reading, before in ((new, old), (new.get("ai"), old.get("ai"))):
        if reading is None:
            continue
        assert reading["status"] == "error" and before["status"] != "error"
        assert reading["issues"].count(note) == 1 and note not in before["issues"]
        reading["issues"].remove(note)
        before["status"] = "error"
    return new == old


# ------------------------------------------------------------------ another form


@pytest.mark.parametrize("own, other", PAIRS)
def test_a_sheet_of_another_form_is_an_error_and_keeps_what_was_read(forms, tmp_path, monkeypatch, own, other):
    folder = LIBRARY / own
    # Why it passed: its corner marks are the template's, so the frame is square and its print was never compared.
    _, (sheet, action, _) = _straighten(folder, forms[other])
    angle, edge = frame_geometry(sheet.marker_centres_original)
    assert action == "ok" and angle < FRAME_ANGLE_LIMIT / 5 and edge < FRAME_EDGE_LIMIT / 5
    record = _read(folder, forms[other], tmp_path)
    assert record["status"] == "error" and record["M"] is not None and record["orient"]
    _without_the_check(monkeypatch)
    before = _read(folder, forms[other], tmp_path)
    assert any(before["values"].values())  # answers "read" from another form's print, exported until now
    assert _same_but_the_error(record, before)


def test_a_template_without_the_generic_metadata_gets_the_error_too(forms, tmp_path):
    folder = tmp_path / "plain"
    shutil.copytree(LIBRARY / QUICK, folder)
    document = _document(folder)
    document.pop("crator")
    write_template(folder, document)
    assert _read(folder, forms[EXAM], tmp_path)["issues"][-1] == {"col": "", "code": "frame_check", "msg": NOTE}
    assert _read(folder, forms[QUICK], tmp_path)["status"] != "error"


def test_the_result_files_leave_its_answers_blank_and_its_scan_goes_with_the_error_sheets(forms, tmp_path):
    scans, out = tmp_path / "scans", tmp_path / "out"
    scans.mkdir()
    cv2.imwrite(str(scans / "a.png"), forms[QUICK])
    cv2.imwrite(str(scans / "b.png"), forms[EXAM])
    cv2.imwrite(str(scans / "c.png"), cv2.rotate(forms[QUICK], cv2.ROTATE_180))
    summary = GenericRun(scans, out, LIBRARY / QUICK / "template.json", num_threads=1, allow_processes=False, local_icr=False,
                         progress=lambda line: None).run()
    assert summary["orientUnsure"] == 1 and summary["turned"] == 1
    from src.generic.export import build_outputs

    build_outputs(out, ("csv",))
    files = [path for path in out.rglob("*.csv")]
    assert files
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = {row["File"]: row for row in csv.DictReader(handle)}
        answers = [column for column in summary["columns"] if column in rows["b.png"]]
        assert len(answers) >= 50
        assert rows["b.png"]["Error"] == "1" and rows["b.png"]["Review Notes"].count(NOTE) == 1
        assert all(rows["b.png"][column] == "" for column in answers)
        for right in ("a.png", "c.png"):
            assert rows[right]["Error"] == "0" and any(rows[right][column] for column in answers)
            assert "Alignment" not in rows[right]["Review Notes"]
    # The plan of the scan moves puts every error sheet with the error sheets (scan_moves).
    status = {row["rel"]: row["status"] for row in plan_rows(out / ".crator" / "sheets.jsonl")}
    assert status["b.png"] == "error" and "error" not in (status["a.png"], status["c.png"])


def test_the_note_says_what_to_do():
    assert "another form" in NOTE and "type them from the scan" in NOTE and "its own form's template" in NOTE
    assert not NOTE.endswith(".")  # Results adds a full stop and what happens to the answers


# ------------------------------------------------------------------ sheets of the right form, however they look


def _faint(image, share):
    return np.clip(245 - (245 - image.astype(np.float32)) * share, 0, 255).astype(np.uint8)


def _skewed(image):
    height, width = image.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), 2.5, 1)
    matrix[:, 2] += 40
    return cv2.warpAffine(image, matrix, (width + 80, height + 80), borderValue=235)


def _folded(image):
    """A crease at 55 % of the sheet: the print below it creeps up, by nothing at the foot."""
    height, width = image.shape
    rows = np.arange(height, dtype=np.float32)
    crease = height * 0.55
    rows += np.where(rows > crease, 10 * (height - rows) / (height - crease), 0).astype(np.float32)
    return cv2.remap(image, np.tile(np.arange(width, dtype=np.float32), (height, 1)), np.tile(rows[:, None], (1, width)),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _written_on(image, lines):
    image, random = image.copy(), np.random.default_rng(5)
    height, width = image.shape
    margin = height // 12
    for _ in range(lines):
        ends = random.integers(margin, [width - margin, height - margin], size=(2, 2))
        cv2.line(image, tuple(int(v) for v in ends[0]), tuple(int(v) for v in ends[1]), 70, 1)
    return image


def _covered(image, top, bottom):
    image = image.copy()
    height, width = image.shape
    image[int(height * top):int(height * bottom), int(width * 0.12):int(width * 0.88)] = 250
    return image


RIGHT = {
    "as printed": lambda image: image,
    "skewed": _skewed,
    "folded": _folded,
    "faint": lambda image: _faint(image, 0.45),
    "very faint": lambda image: _faint(image, 0.3),
    "dark": lambda image: (255 * (image / 255.0) ** 2.5).astype(np.uint8),
    "shaded": lambda image: (image * np.linspace(0.4, 1, image.shape[1])[None]).astype(np.uint8),
    "grainy": lambda image: np.clip(image + np.random.default_rng(1).normal(0, 20, image.shape), 0, 255).astype(np.uint8),
    "blurred": lambda image: cv2.GaussianBlur(image, (0, 0), 1.5),
    "black and white": lambda image: np.where(image > 150, 255, 0).astype(np.uint8),
    "written all over": lambda image: _written_on(image, 60),
    "heading covered": lambda image: _covered(image, 0.08, 0.3),
    "foot covered": lambda image: _covered(image, 0.7, 0.92),
    "upside down": lambda image: cv2.rotate(image, cv2.ROTATE_180),
    "other print colour": lambda image: np.where(image > 100, 255 - (255 - image.astype(int)) // 3, image).astype(np.uint8),
}


@pytest.mark.parametrize("look", RIGHT)
@pytest.mark.parametrize("own", [QUICK, EXAM, JEE])
def test_a_sheet_of_the_right_form_reads_exactly_as_before(forms, tmp_path, monkeypatch, own, look):
    image = RIGHT[look](forms[own])
    record = _read(LIBRARY / own, image, tmp_path)
    assert not any(NOTE == item["msg"] for item in record["issues"])
    if look == "very faint" and own != QUICK:  # the one look here that the upside-down test cannot decide
        assert record["orient"] and record["status"] != "error" and any(record["values"].values())
    _without_the_check(monkeypatch)
    assert record == _read(LIBRARY / own, image, tmp_path)


def _page(folder: Path, image: np.ndarray):
    template, (sheet, action, _) = _straighten(folder, image)
    assert sheet is not None and action == "ok"
    return template, sheet


def _verdict(folder: Path, template, page: np.ndarray, reference=None) -> str:
    """The check on a page that the upside-down test did not find clear, whatever it really scored."""
    return form_check.check_form(SimpleNamespace(page=page, orient=[0.3, 0.25]), reference or LazyReference(folder, folder), template)[0]


@pytest.mark.parametrize("own", [QUICK, EXAM, JEE])
def test_a_page_that_is_not_clear_is_left_alone_when_its_bubbles_are_in_place(forms, own):
    folder = LIBRARY / own
    template, sheet = _page(folder, forms[own])
    page = sheet.page
    assert _verdict(folder, template, page) == "ok"
    # A new edition of the form: every other print is another one, the bubbles are where they were.
    height, width = page.shape
    keep = np.zeros(page.shape, bool)
    for block in template.blocks:
        w, h = block.bubble_size
        for row in block.rows:
            for bubble in row:
                x, y = bubble.x * width / template.page_size[0], bubble.y * height / template.page_size[1]
                keep[int(y - h * 0.2):int(y + h * 1.2) + 1, int(x - w * 0.2):int(x + w * 1.2) + 1] = True
    edition = np.where(keep, page, page[::-1, ::-1])
    assert _verdict(folder, template, edition) == "ok"
    # The bubbles a little off their places, as after a fold: they are still read.
    for shift in ((2, 0), (0, -2)):
        assert _verdict(folder, template, np.roll(page, shift, axis=(0, 1))) == "ok"
    # Hardly any print, or none at all: a faint copy cannot be told, so nothing is said.
    assert _verdict(folder, template, _faint(page, 0.05)) == "ok"
    assert _verdict(folder, template, np.full_like(page, 250)) == "ok"
    specks = np.full_like(page, 250)  # too pale to be ink, and nothing like the bubbles
    for block in template.blocks:
        w, h = block.bubble_size
        for row in block.rows:
            for bubble in row:
                x, y = (bubble.x + w / 2) * width / template.page_size[0], (bubble.y + h / 2) * height / template.page_size[1]
                cv2.circle(specks, (round(x), round(y)), 3, 236, -1)
    bubbles = LazyReference(folder, folder).bubbles(template)
    box, shows = form_check.median_box(specks, bubbles.boxes, bubbles.page)
    assert shows >= form_check.BOX_SHOWS and form_check.likeness(box, bubbles.cell, form_check.SHIFT) < form_check.BUBBLES_ALIKE
    assert _verdict(folder, template, specks) == "ok"


def test_the_same_page_with_its_bubbles_elsewhere_is_not_left_alone(forms):
    folder = LIBRARY / QUICK
    template, sheet = _page(folder, forms[QUICK])
    pitch = round(template.blocks[0].bubble_size[1] * sheet.page.shape[0] / template.page_size[1] * 0.7)
    assert _verdict(folder, template, np.roll(sheet.page, pitch, axis=0)) == "flag"
    # Print clear enough to be upright is never asked, whatever its bubbles look like.
    clear = SimpleNamespace(page=np.roll(sheet.page, pitch, axis=0), orient=None)
    assert form_check.check_form(clear, LazyReference(folder, folder), template) == ("ok", "")


# ------------------------------------------------------------------ a calibrated template


def _print_moved(folder: Path, image: np.ndarray, across: int, down: int) -> np.ndarray:
    """The sheet with everything but its corner marks printed further on (template pixels): what calibration is for."""
    page, (_, (sheet, _, _)) = _document(folder)["pageDimensions"], _straighten(folder, image)
    back = geometry.invert(geometry.original_to_page(sheet.matrix, sheet.shape, page))
    corners = cv2.perspectiveTransform(np.float64([[[x, y]] for y in (0, page[1]) for x in (0, page[0])]), back)[:, 0]
    scale, width = float(np.linalg.norm(back[:2, 0])), image.shape[1]
    (left, top), (right, bottom) = (corners.min(0) + 0.035 * width).astype(int), (corners.max(0) - 0.035 * width).astype(int)
    dx, dy = round(across * scale), round(down * scale)
    moved = np.full_like(image, 255)
    moved[top + dy:bottom + dy, left + dx:right + dx] = image[top:bottom, left:right]
    mark = int(0.06 * width)
    for x, y in corners.astype(int):
        place = np.s_[max(0, y - mark):y + mark, max(0, x - mark):x + mark]
        moved[place] = image[place]
    return moved


@pytest.mark.parametrize("own, move", [(QUICK, (12, 12)), (QUICK, (0, -32)), (EXAM, (-14, 0)), (EXAM, (20, 20)), (JEE, (20, 0)), (JEE, (-10, 10))])
def test_a_calibrated_template_reads_its_sheets_as_before(forms, tmp_path, monkeypatch, own, move):
    """Calibration moves the boxes to where the sheets have their bubbles; the picture stays, with its bubbles beside them."""
    folder = tmp_path / "template"
    shutil.copytree(LIBRARY / own, folder)
    write_template(folder, apply_calibration(_document(folder), {"dx": move[0], "dy": move[1]}))
    moved = _print_moved(LIBRARY / own, forms[own], *move)
    records = {look: _read(folder, RIGHT[look](moved), tmp_path) for look in ("as printed", "blurred", "shaded", "written all over", "foot covered")}
    assert all(record["status"] != "error" for record in records.values())
    assert sum("orient" in record for record in records.values()) >= 2  # those the check was asked about
    # Another form is an error all the same, and so are these sheets when the template is not calibrated for them.
    assert all(_read(folder, forms[other], tmp_path)["status"] == "error" for other in (QUICK, EXAM, JEE) if other != own)
    assert _read(LIBRARY / own, RIGHT["written all over"](moved), tmp_path)["status"] == "error"
    _without_the_check(monkeypatch)
    for look, record in records.items():
        assert record == _read(folder, RIGHT[look](moved), tmp_path), look


# ------------------------------------------------------------------ templates that cannot tell


def test_a_template_without_a_picture_or_with_a_wrong_one_makes_no_errors(forms, tmp_path):
    folder = tmp_path / "template"
    shutil.copytree(LIBRARY / QUICK, folder)
    (folder / "reference.jpg").unlink()
    for image in (forms[QUICK], forms[EXAM]):
        assert _read(folder, image, tmp_path)["status"] != "error"
    # The picture of another form: no sheet of the batch lines up with it, and none becomes an error.
    for wrong in (EXAM, JEE, SURVEY):
        shutil.copy(LIBRARY / wrong / "reference.jpg", folder / "reference.jpg")
        assert LazyReference(folder, folder).bubbles(_page(LIBRARY / QUICK, forms[QUICK])[0]) is None
        record = _read(folder, forms[QUICK], tmp_path)
        assert record["orient"] and record["status"] != "error"


def test_a_template_with_hardly_any_bubbles_or_without_corner_marks_is_not_checked(forms, tmp_path, monkeypatch):
    template, _ = _page(LIBRARY / QUICK, forms[QUICK])
    picture = cv2.imread(str(LIBRARY / QUICK / "reference.jpg"), cv2.IMREAD_GRAYSCALE)
    assert form_check.prepare(picture, template) is not None
    few = SimpleNamespace(page_size=template.page_size, blocks=[
        SimpleNamespace(bubble_size=block.bubble_size, rows=[row[:9] for row in block.rows[:2]]) for block in template.blocks[:1]])
    assert form_check.prepare(picture, few) is None
    assert form_check.prepare(picture, SimpleNamespace(page_size=template.page_size, blocks=[])) is None
    assert form_check.prepare(None, template) is None
    folder = tmp_path / "unmarked"
    shutil.copytree(LIBRARY / QUICK, folder)
    document = _document(folder)
    document["preProcessors"] = []
    write_template(folder, document)
    monkeypatch.setattr(runner, "check_form", lambda *args: pytest.fail("a template without corner marks was checked"))
    assert _read(folder, forms[EXAM], tmp_path)["status"] != "error"


# ------------------------------------------------------------------ cost, and the other readers


def test_the_picture_is_opened_again_only_for_the_first_unusual_sheet(forms, tmp_path, monkeypatch):
    real, opened = cv2.imread, []

    def counting(name, *args, **kwargs):
        if Path(name).name == "reference.jpg":
            opened.append(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(cv2, "imread", counting)
    processor = _processor(LIBRARY / QUICK, tmp_path)
    for _ in range(3):
        assert _read(LIBRARY / QUICK, forms[QUICK], tmp_path, processor)["status"] != "error"
    assert len(opened) == 1  # the upside-down test's, as before
    for _ in range(3):
        assert _read(LIBRARY / QUICK, forms[JEE], tmp_path, processor)["status"] == "error"
    assert len(opened) == 2
    reference = LazyReference(LIBRARY / QUICK, LIBRARY / QUICK)
    with ThreadPoolExecutor(max_workers=8) as pool:
        found = list(pool.map(lambda _: reference.bubbles(processor.template()), range(24)))
    assert len(opened) == 3 and all(item is found[0] for item in found)


def test_the_straightening_itself_and_a_new_picture_for_the_template_are_as_before(forms):
    """The check belongs to reading a batch: handwriting cuts and the drawer's "another sheet" get the frame as before."""
    from src.drawer.template_sheet import sheet_in_template

    _, (sheet, action, detail) = _straighten(LIBRARY / QUICK, forms[EXAM])
    assert (action, detail) == ("ok", "") and sheet.orient is not None
    found = sheet_in_template(forms[EXAM], LIBRARY / QUICK)
    assert found["frame"] == "ok"


def test_what_the_check_cannot_tell(forms):
    """Kept here so the limit is known: the template's own form with only one block of answers printed a line lower still
    looks like the template's picture, and is read as before."""
    template, sheet = _page(LIBRARY / QUICK, forms[QUICK])
    block = max(template.blocks, key=lambda item: len(item.rows))
    height, width = sheet.page.shape
    down, across = height / template.page_size[1], width / template.page_size[0]
    top, left = int((block.origin[1] - 10) * down), int((block.origin[0] - 10) * across)
    bottom, right = int((block.origin[1] + block.size[1] + 10) * down), int((block.origin[0] + block.size[0] + 10) * across)
    line = round((block.rows[1][0].y - block.rows[0][0].y) * down)
    page = sheet.page.copy()
    page[top + line:bottom + line, left:right] = sheet.page[top:bottom, left:right]
    from src.generic import orientation

    prepared = LazyReference(LIBRARY / QUICK, LIBRARY / QUICK).orientation()
    assert orientation.clearly(*orientation.scores(page, prepared))
