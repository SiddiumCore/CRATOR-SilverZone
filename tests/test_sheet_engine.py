"""CRATOR's sheet engine (src/engine, ADR-024): template and settings checks,
bubble layout, reading, and the speed-ups that must not change any result."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.engine import SettingsError, SheetTemplate, TemplateError, default_settings, load_settings
from src.engine.marks import _measure_block
from src.engine.steps import MarkerCrop

ROOT = Path(__file__).resolve().parents[1]

# Five four-option questions (q1..q5), one row of bubbles each, 30 px apart.
BASE = {
    "pageDimensions": [300, 400],
    "bubbleDimensions": [20, 20],
    "fieldBlocks": {
        "MCQ": {"fieldType": "QTYPE_MCQ4", "origin": [20, 20], "bubblesGap": 30, "labelsGap": 30, "fieldLabels": ["q1..5"]},
    },
}


def _write(tmp_path, document, encoding="utf-8"):
    path = tmp_path / "template.json"
    path.write_text(json.dumps(document), encoding=encoding)
    return path


def _template(tmp_path, **changes):
    document = {**json.loads(json.dumps(BASE)), **changes}
    return SheetTemplate(_write(tmp_path, document), default_settings())


def _block(**changes):
    return {"MCQ": {**BASE["fieldBlocks"]["MCQ"], **changes}}


def _problem(tmp_path, **changes):
    with pytest.raises(TemplateError) as error:
        _template(tmp_path, **changes)
    return str(error.value)


# --- templates -------------------------------------------------------------


def test_a_minimal_template_loads_with_defaults(tmp_path):
    template = _template(tmp_path)
    assert template.output_columns == ["q1", "q2", "q3", "q4", "q5"]
    assert template.steps == [] and template.empty_value == "" and template.joined == {}
    assert template.blocks[0].size == [110, 140]  # 3 gaps of 30 + one bubble; 4 gaps + one bubble
    assert template.excluded_files() == []


def test_a_byte_order_mark_is_allowed(tmp_path):
    path = _write(tmp_path, BASE, encoding="utf-8-sig")
    assert path.read_bytes()[:3] == b"\xef\xbb\xbf"
    assert SheetTemplate(path, default_settings()).output_columns[0] == "q1"


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"pageDimensions": [300]}, "'pageDimensions' must be two whole numbers, 0 or more"),
        ({"fieldblocks": {}}, "'fieldblocks' is not a template setting"),
        ({"fieldBlocks": _block(fieldType="X")}, "unknown fieldType 'X'"),
        (
            {"fieldBlocks": {"MCQ": {"origin": [20, 20], "bubblesGap": 30, "labelsGap": 30, "fieldLabels": ["q1..5"], "direction": "vertical"}}},
            "needs either 'fieldType' or both 'bubbleValues' and 'direction'",
        ),
        ({"preProcessors": [{"name": "Rotate", "options": {}}]}, "'Rotate' is not a known step"),
        ({"preProcessors": [{"name": "GaussianBlur", "options": {"size": [3, 3]}}]}, "'size' is not an option of this step"),
        ({"preProcessors": [{"name": "CropOnMarkers", "options": {}}]}, "'relativePath' is required"),
        ({"fieldBlocks": _block(fieldLabels=["q5..2"])}, "the first number (5) must be smaller than the last (2)"),
        ({"fieldBlocks": _block(fieldLabels=["q1.2"])}, "'fieldLabels' must be a list of labels like q1 or q1..20"),
        ({"emptyValue": 0}, "'emptyValue' must be text"),
    ],
)
def test_template_problems_are_named(tmp_path, changes, message):
    assert message in _problem(tmp_path, **changes)


def test_a_missing_section_is_named(tmp_path):
    document = {key: value for key, value in BASE.items() if key != "fieldBlocks"}
    with pytest.raises(TemplateError, match="'fieldBlocks' is missing"):
        SheetTemplate(_write(tmp_path, document), default_settings())


def test_a_block_must_fit_on_the_page(tmp_path):
    # The block ends at x = 20 + 110 = 130: a page 131 wide holds it, 130 does not.
    assert _template(tmp_path, pageDimensions=[131, 400]).blocks
    assert "does not fit on the page" in _problem(tmp_path, pageDimensions=[130, 400])
    assert "does not fit on the page" in _problem(tmp_path, fieldBlocks=_block(fieldLabels=["q1..100"]))


def test_labels_are_never_shared(tmp_path):
    second = {"fieldType": "QTYPE_MCQ4", "origin": [160, 20], "bubblesGap": 30, "labelsGap": 30, "fieldLabels": ["q5"]}
    assert "another block already has: ['q5']" in _problem(tmp_path, fieldBlocks={**BASE["fieldBlocks"], "More": second})
    assert "repeats label(s) already listed: ['q3']" in _problem(tmp_path, fieldBlocks=_block(fieldLabels=["q1..3", "q3..5"]))
    assert "repeats label(s) already listed: ['q2']" in _problem(tmp_path, customLabels={"label1": ["q1..2", "q2..3"]})
    assert "shares labels with another custom label" in _problem(tmp_path, customLabels={"label1": ["q1..2"], "label2": ["q2..3"]})
    assert "refers to labels no field block has: ['qX', 'qY']" in _problem(tmp_path, customLabels={"Combined": ["qX", "qY"]})


def test_output_columns_and_joined_labels(tmp_path):
    assert "not found in the field blocks or custom labels: ['qX']" in _problem(tmp_path, outputColumns=["qX", "q1..5"])
    # Leaving labels out of the output columns is allowed (they are only warned about).
    assert _template(tmp_path, outputColumns=["q1..4"]).output_columns == ["q1", "q2", "q3", "q4"]
    joined = _template(tmp_path, customLabels={"roll": ["q1..3"]})
    assert joined.output_columns == ["q4", "q5", "roll"]
    answers = {"q1": "A", "q2": "B", "q3": "", "q4": "D", "q5": "AC"}
    assert joined.joined_answers(answers) == {"roll": "AB", "q4": "D", "q5": "AC"}


def test_bubble_positions_add_the_gaps_then_round(tmp_path):
    across = {"bubbleValues": ["A", "B", "C", "D"], "direction": "horizontal", "origin": [10, 20], "bubblesGap": 12.5, "labelsGap": 7.5, "fieldLabels": ["r1..3"]}
    down = {"fieldType": "QTYPE_INT", "origin": [200, 30], "bubblesGap": 10.5, "labelsGap": 15, "fieldLabels": ["d1..2"]}
    template = _template(tmp_path, fieldBlocks={"Across": across, "Down": down})
    rows = template.blocks[0].rows
    assert [bubble.x for bubble in rows[0]] == [10, 22, 35, 48]  # 22.5 and 47.5 round to the even neighbour
    assert [row[0].y for row in rows] == [20, 28, 35]
    assert [bubble.value for bubble in rows[2]] == ["A", "B", "C", "D"] and rows[2][0].label == "r3"
    digits = template.blocks[1].rows
    assert [bubble.y for bubble in digits[0][:4]] == [30, 40, 51, 62]
    assert [row[0].x for row in digits] == [200, 215]
    assert [bubble.value for bubble in digits[0]] == [str(digit) for digit in range(10)]


def test_whole_numbers_may_be_written_with_a_decimal_point(tmp_path):
    template = _template(tmp_path, pageDimensions=[300.0, 400.0], bubbleDimensions=[20.0, 20.0], fieldBlocks=_block(origin=[20.0, 20.0]))
    assert template.page_size == [300, 400] and template.bubble_size == [20, 20]
    assert all(isinstance(value, int) for value in template.page_size + template.bubble_size + template.blocks[0].origin)
    assert template.read(_sheet(filled={(0, 1)}))[0]["q1"] == "B"
    assert "must be two whole numbers" in _problem(tmp_path, pageDimensions=[300.5, 400])


def test_a_wrong_step_option_value_is_a_template_problem(tmp_path):
    (tmp_path / "omr_marker.jpg").write_bytes(cv2.imencode(".jpg", np.zeros((40, 40), np.uint8))[1].tobytes())
    for options in ({"marker_rescale_steps": "x"}, {"sheetToMarkerWidthRatio": 0}):
        step = {"name": "CropOnMarkers", "options": {"relativePath": "omr_marker.jpg", **options}}
        assert "an option has a wrong value" in _problem(tmp_path, preProcessors=[step])


def test_the_contact_region_must_be_on_the_page(tmp_path):
    good = {"region": {"x": 0, "y": 10, "width": 100, "height": 50}}
    assert _template(tmp_path, infoExtraction=good).info_extraction == good
    for region in ({"x": -5, "y": 10, "width": 100, "height": 50}, {"x": 0, "y": 10, "width": 0, "height": 50}, {"x": 0, "y": 10, "width": 100}):
        assert "'infoExtraction.region' needs" in _problem(tmp_path, infoExtraction={"region": region})


def test_a_marker_larger_than_every_corner_is_not_found_without_crashing(tmp_path):
    # 500 px tall without a sheet-to-marker ratio: even at the smallest size (40%) it is
    # taller than the top corner regions (164 px at the processing size).
    marker = np.full((500, 500), 255, np.uint8)
    cv2.rectangle(marker, (50, 50), (450, 450), 0, -1)
    cv2.imwrite(str(tmp_path / "omr_marker.jpg"), marker)
    template = _template(tmp_path, preProcessors=[{"name": "CropOnMarkers", "options": {"relativePath": "omr_marker.jpg"}}])
    assert template.straighten(np.full((1300, 1000), 255, np.uint8), "big marker") is None


# --- settings --------------------------------------------------------------


def test_settings_defaults_and_a_partial_config(tmp_path):
    assert load_settings() == default_settings()
    assert default_settings().threshold_params.MIN_JUMP == 15
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"threshold_params": {"MIN_JUMP": 20}}), encoding="utf-8-sig")
    settings = load_settings(config)
    assert settings.threshold_params.MIN_JUMP == 20
    assert settings.threshold_params.CONFIDENT_SURPLUS == 3
    assert settings.dimensions == default_settings().dimensions
    copied = settings.copy()
    copied.threshold_params.MIN_JUMP = 99
    assert settings.threshold_params.MIN_JUMP == 20


@pytest.mark.parametrize(
    "values, message",
    [
        ({"stroke_params": {"INNER_MARGIN_RATIO": 0.5}}, "'stroke_params.INNER_MARGIN_RATIO' must be at most 0.45"),
        ({"threshold_params": {"MIN_JUMPS": 20}}, "'threshold_params.MIN_JUMPS' is not a setting"),
        ({"threshold_params": {"MIN_JUMP": 12.5}}, "'threshold_params.MIN_JUMP' must be a whole number"),
        ({"threshold_params": {"MIN_GAP": 5}}, "'threshold_params.MIN_GAP' must be at least 10"),
        ({"threshold_params": {"PAGE_TYPE_FOR_THRESHOLD": "grey"}}, 'must be "white" or "black"'),
        ({"light_marks": {"enabled": "yes"}}, "'light_marks.enabled' must be true or false"),
        ({"colours": {}}, "'colours' is not a setting"),
    ],
)
def test_settings_problems_are_named(tmp_path, values, message):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(SettingsError) as error:
        load_settings(config)
    assert message in str(error.value)


def test_older_config_keys_are_accepted(tmp_path):
    config = tmp_path / "config.json"
    older = {
        "dimensions": {"display_width": 1000, "display_height": 1200},
        "threshold_params": {"GAMMA_LOW": 0.7, "JUMP_DELTA": 30},
        "alignment_params": {"auto_align": False},
        "outputs": {"show_image_level": 0, "save_image_level": 0, "filter_out_multimarked_files": False},
    }
    config.write_text(json.dumps(older), encoding="utf-8")
    assert load_settings(config).dimensions.processing_width == 666
    config.write_text("[]", encoding="utf-8")
    with pytest.raises(SettingsError, match="must contain a JSON object"):
        load_settings(config)
    config.write_text("{", encoding="utf-8")
    with pytest.raises(SettingsError, match="could not be read"):
        load_settings(config)


# --- reading ---------------------------------------------------------------


def _sheet(filled=(), slashed=()):
    """A white page with a printed ring per bubble of BASE; ``filled`` bubbles are
    blacked out, ``slashed`` ones get a thin pen stroke through the middle."""
    page = np.full((400, 300), 255, np.uint8)
    for question in range(5):
        for option in range(4):
            x, y = 20 + 30 * option, 20 + 30 * question
            cv2.circle(page, (x + 10, y + 10), 9, 120, 1)
            if (question, option) in filled:
                cv2.circle(page, (x + 10, y + 10), 8, 0, -1)
            if (question, option) in slashed:
                cv2.line(page, (x + 5, y + 15), (x + 15, y + 5), 40, 1)
    return page


def test_reading_filled_blank_double_and_thin_marks(tmp_path):
    template = _template(tmp_path)
    stats = {}
    page = _sheet(filled={(0, 1), (2, 0), (2, 2), (3, 3)}, slashed={(4, 2)})
    answers, multi_marked = template.read(page, stats)
    assert answers == {"q1": "B", "q2": "", "q3": "AC", "q4": "D", "q5": "C"}
    assert multi_marked
    assert stats["q1"][0] == 1 and stats["q1"][2:] == (False, False, False, False)
    assert stats["q2"][0] == 0 and stats["q2"][2:6] == (False, False, False, False)
    assert stats["q2"][6:] == (False, True)  # not decided; blank with every bubble alike (never unclear)
    assert stats["q3"][0] == 2
    assert stats["q5"][0] == 1 and stats["q5"][2] is True  # read by the centre-ink look
    assert all(stats[label][1] >= 0 for label in stats)


def test_a_blank_page_reads_blank_with_the_empty_value(tmp_path):
    answers, multi_marked = _template(tmp_path, emptyValue="-").read(_sheet())
    assert answers == {label: "-" for label in ("q1", "q2", "q3", "q4", "q5")}
    assert not multi_marked


def test_bubble_averages_equal_opencv_mean_exactly():
    """Integral images give bit-for-bit the averages cv2.mean gives (it multiplies
    by the reciprocal of the pixel count), including boxes cut off by the edge."""
    rng = np.random.default_rng(7)
    page = rng.integers(0, 256, (400, 300), dtype=np.uint8)
    totals = cv2.integral(page)
    dark = cv2.integral((page < 180).astype(np.uint8))
    xs = rng.integers(0, 295, 600)
    ys = rng.integers(0, 395, 600)
    for width, height in ((20, 20), (17, 23), (31, 9)):
        averages, ink = _measure_block(page, totals, dark, xs, ys, (width, height), 0.22)
        expected_averages, expected_ink = [], []
        for x, y in zip(xs, ys):
            crop = page[y : y + height, x : x + width]
            expected_averages.append(cv2.mean(crop)[0])
            h, w = crop.shape
            my, mx = max(1, int(round(h * 0.22))), max(1, int(round(w * 0.22)))
            centre = crop[my : h - my, mx : w - mx]
            expected_ink.append(np.count_nonzero(centre < 180) / centre.size if h > 2 * my and w > 2 * mx else 0.0)
        assert averages.tolist() == expected_averages
        assert ink.tolist() == expected_ink


# --- straightening -----------------------------------------------------------


def _main_template():
    return SheetTemplate(ROOT / "templates" / "main" / "template.json", load_settings(ROOT / "templates" / "config.json"))


def test_one_template_serves_many_threads_with_identical_results():
    template = _main_template()
    scans = [cv2.imread(str(ROOT / "inputs" / name), cv2.IMREAD_GRAYSCALE) for name in ("Input_1.jpeg", "Input_2.jpeg")]

    def read(scan):
        straightened = template.straighten(scan.copy(), "")
        stats = {}
        answers, multi_marked = template.read(straightened.page, stats)
        return straightened.page.tobytes(), straightened.matrix.tobytes(), straightened.marker_centres, answers, multi_marked, stats

    alone = [read(scan) for scan in scans]
    with ThreadPoolExecutor(max_workers=8) as pool:
        together = list(pool.map(read, scans * 8))
    assert together == alone * 8


def _marker_cases():
    cases = [(ROOT / "templates" / "main" / "template.json", ROOT / "inputs" / name) for name in ("Input_1.jpeg", "Input_2.jpeg")]
    for folder in ("community/UmarFarootAPS", "sample1", "sample5"):
        template = ROOT / "samples" / folder / "template.json"
        scans = sorted(path for path in template.parent.rglob("*") if path.suffix.lower() in (".jpg", ".jpeg", ".png") and "marker" not in path.name.lower())
        cases += [(template, scan) for scan in scans]
    return cases


def test_corner_search_chooses_what_a_whole_page_search_chooses():
    """The marker size is searched only in the corner regions (ADR-024 speed-up).
    On every bundled marker sheet it must pick the size a search of the whole
    page picks, and the same marker position in each corner."""
    checked = 0
    for template_path, scan_path in _marker_cases():
        config = template_path.parent / "config.json"
        settings = load_settings(config if config.exists() else None)
        template = SheetTemplate(template_path, settings)
        step = next(step for step in template.steps if isinstance(step, MarkerCrop))
        scan = cv2.imread(str(scan_path), cv2.IMREAD_GRAYSCALE)
        page = cv2.resize(scan, (settings.dimensions.processing_width, settings.dimensions.processing_height))
        for earlier in template.steps[: template.steps.index(step)]:
            page = earlier.apply(page, scan_path)[0]

        factor, _, hits, _ = step.best_size(page.copy())

        search = step.search_image(page.copy())
        whole_factor, whole_score, whole_marker = None, 0.0, None
        for size, marker in step.sizes:
            score = cv2.matchTemplate(search, marker, cv2.TM_CCOEFF_NORMED).max()
            if whole_score < score:
                whole_factor, whole_score, whole_marker = size, score, marker
        regions, offsets = step.corner_regions(search)
        whole_hits = []
        for region, (dx, dy) in zip(regions, offsets):
            scores = cv2.matchTemplate(region, whole_marker, cv2.TM_CCOEFF_NORMED)
            row, col = np.argwhere(scores == scores.max())[0]
            whole_hits.append((int(col) + dx, int(row) + dy))

        assert factor == whole_factor, scan_path.name
        assert [(x, y) for x, y, _ in hits] == whole_hits, scan_path.name
        checked += 1
    assert checked >= 6
