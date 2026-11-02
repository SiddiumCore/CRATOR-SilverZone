"""Marker frames on sheets with marker-like print near the corners (1 November 2026).

The owner's MBDL001 batch (2,727 real sheets, kept out of the repository) showed two causes of
"Alignment markers not found" on sheets that do have markers:

- the legacy crop check measured the spread of all line angles, so an upright sheet with many
  vertical lines (0 and 90 degrees mixed) looked "inconsistent" (src/generic/crop_check.py);
- a dark filled bubble in a corner's search region beat the real marker; the frame was then
  refused or flagged (src/engine/steps.py MarkerCrop.repairs, src/generic/runner.py
  straighten_checked).

Here a copy of the marker pasted into a corner region plays the filled bubble.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.engine import SheetTemplate, marks
from src.engine.imaging import scale_to
from src.engine.steps import MarkerCrop
from src.generic.crop_check import is_valid_crop
from src.generic.frame_check import LazyReference
from src.generic.runner import build_tuning_config, straighten_checked

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "templates" / "library" / "olympiad-50"
SCAN = ROOT / "inputs" / "Input_2.jpeg"


def _template(folder: Path = LIBRARY) -> SheetTemplate:
    path = folder / "template.json"
    return SheetTemplate(path, build_tuning_config(folder, json.loads(path.read_text(encoding="utf-8"))))


def _checked(template: SheetTemplate, image: np.ndarray, folder: Path = LIBRARY):
    document = json.loads((folder / "template.json").read_text(encoding="utf-8"))
    return straighten_checked(
        template, image, "test", uses_markers=True, legacy=document["crator"].get("validation") == "legacy",
        page_dimensions=document["pageDimensions"], reference=LazyReference(folder, folder),
    )


def _decoy(template: SheetTemplate, image: np.ndarray) -> np.ndarray:
    """The scan with a sharp copy of the marker in the bottom-left corner region, away from the real one."""
    step = next(item for item in template.steps if isinstance(item, MarkerCrop))
    width, height = template.settings.dimensions.processing_width, template.settings.dimensions.processing_height
    _, _, hits, marker = step.best_size(scale_to(image, width, height))
    sx, sy = image.shape[1] / width, image.shape[0] / height
    x, y, _ = hits[2]  # bottom-left
    size = (int(round(marker.shape[1] * sx)), int(round(marker.shape[0] * sy)))
    copy = cv2.resize(cv2.imread(str(LIBRARY / "omr_marker.jpg"), cv2.IMREAD_GRAYSCALE), size, interpolation=cv2.INTER_AREA)
    left, top = int((x + 150) * sx), int((y - 40) * sy)
    out = image.copy()
    out[top:top + size[1], left:left + size[0]] = np.minimum(out[top:top + size[1], left:left + size[0]], copy)
    return out


def _answers(template: SheetTemplate, sheet) -> dict:
    return {label: value for label, value in marks.read_marks(template, sheet.page, {})[0].items() if label.startswith("F")}


def test_an_upright_sheet_with_many_vertical_lines_is_a_valid_crop():
    template = _template()
    page = template.straighten(cv2.imread(str(SCAN), cv2.IMREAD_GRAYSCALE), "Input_2").page.copy()
    assert is_valid_crop(page)
    height, width = page.shape[:2]
    for x in range(40, width - 40, 22):  # vertical rules, as box edges and long pen strokes give
        cv2.line(page, (x, height // 6), (x, height - height // 6), 30, 1)
    assert is_valid_crop(page)  # all line angles were measured together until 1 Nov 2026: refused
    turned = cv2.warpAffine(page, cv2.getRotationMatrix2D((width / 2, height / 2), 25, 1.0), (width, height), borderValue=255)
    assert not is_valid_crop(turned)


def test_a_marker_like_mark_in_a_corner_region_is_repaired():
    template = _template()
    clean = cv2.imread(str(SCAN), cv2.IMREAD_GRAYSCALE)
    expected, _, _ = _checked(template, clean)
    image = _decoy(template, clean)
    primary = template.straighten(image, "decoy")
    # The decoy wins the bottom-left corner and the frame is refused or flagged ...
    assert primary is None or np.abs(np.asarray(primary.marker_centres) - np.asarray(expected.marker_centres)).max() > 20
    sheet, action, _ = _checked(template, image)
    # ... and the repair puts that corner back on the real marker: the same frame and answers as the clean scan.
    assert action == "ok"
    assert np.abs(np.asarray(sheet.marker_centres) - np.asarray(expected.marker_centres)).max() <= 2
    assert _answers(template, sheet) == _answers(template, expected)


def test_no_repair_without_a_picture_of_the_sheet(tmp_path):
    """The template's print is what confirms a repair; without it the frame stays refused (a template that
    does not fit the sheet can square up on other marks, as the olympiad template did on junior sheets)."""
    folder = tmp_path / "olympiad-no-picture"
    shutil.copytree(LIBRARY, folder)
    (folder / "reference.jpg").unlink()
    template = _template(folder)
    image = _decoy(template, cv2.imread(str(SCAN), cv2.IMREAD_GRAYSCALE))
    sheet, action, _ = _checked(template, image, folder)
    assert sheet is None or action != "ok"


def test_ordinary_sheets_are_never_repaired():
    template = _template()
    for name in ("Input_1.jpeg", "Input_2.jpeg"):
        image = cv2.imread(str(ROOT / "inputs" / name), cv2.IMREAD_GRAYSCALE)
        primary = template.straighten(image, name)
        sheet, action, _ = _checked(template, image)
        assert action == "ok"
        assert np.array_equal(np.asarray(sheet.marker_centres), np.asarray(primary.marker_centres))


@pytest.mark.parametrize("repair", [1, 2, 3, 4])
def test_a_clean_frame_has_nothing_to_repair(repair):
    template = _template()
    assert template.straighten(cv2.imread(str(SCAN), cv2.IMREAD_GRAYSCALE), "Input_2", repair=repair) is None


def _count_searches(monkeypatch):
    calls = []
    original = MarkerCrop.best_size

    def counted(self, *args, **kwargs):
        calls.append(1)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(MarkerCrop, "best_size", counted)
    return calls


def test_a_refused_sheet_is_searched_once(monkeypatch):
    """A sheet the template does not fit is refused after one marker search: asking for repairs
    reuses it (2 November 2026; a second full search per refused sheet made a batch read with a
    template that did not fit it about 30% slower)."""
    template = _template()
    image = cv2.imread(str(ROOT / "tests" / "fixtures" / "ebsr" / "ebsr_filled.jpg"), cv2.IMREAD_GRAYSCALE)
    before = _checked(template, image)
    calls = _count_searches(monkeypatch)
    sheet, action, detail = _checked(template, image)
    assert sheet is None and (action, detail) == before[1:]
    assert len(calls) == 1


def test_a_repaired_sheet_is_searched_once_with_the_same_frame(monkeypatch):
    template = _template()
    image = _decoy(template, cv2.imread(str(SCAN), cv2.IMREAD_GRAYSCALE))
    fresh = [template.straighten(image, "decoy", repair=repair) for repair in range(1, 5)]
    memo = {}
    first = template.straighten(image, "decoy", memo=memo)
    plain = template.straighten(image, "decoy")
    assert (first is None) == (plain is None)
    if first is not None:
        assert np.array_equal(first.page, plain.page) and np.array_equal(first.matrix, plain.matrix)
    calls = _count_searches(monkeypatch)
    for repair, expected in enumerate(fresh, start=1):
        reused = template.straighten(image, "decoy", repair=repair, memo=memo)
        assert (reused is None) == (expected is None)
        if expected is not None:  # byte for byte the frame a fresh search gives
            assert np.array_equal(reused.page, expected.page)
            assert np.array_equal(reused.matrix, expected.matrix)
            assert reused.marker_centres == expected.marker_centres
    assert calls == []  # every repair reused the first search
    sheet, action, _ = _checked(template, image)
    assert action == "ok" and len(calls) == 1
