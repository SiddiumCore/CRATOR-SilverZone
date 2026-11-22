"""Wrong marker frames: synthetic geometry, print, and designer sheets only."""

from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.engine.sheet import Straightened
from src.generic import frame_check as frame


def _layout():
    image = np.full((600, 420), 255, np.uint8)
    for y in range(80, 540, 30):
        for x in range(60, 370, 50):
            cv2.circle(image, (x, y), 7, 0, 2)
    return image


def test_geometry_square_and_known_perspective():
    assert frame.frame_geometry([[0, 0], [100, 0], [100, 100], [0, 100]]) == (0, 0)
    angle, edge = frame.frame_geometry([[0, 0], [100, 0], [80, 100], [20, 100]])
    assert angle == pytest.approx(11.309932474020215, abs=1e-12)
    assert edge == pytest.approx(0.5108256237659907, abs=1e-12)


def test_geometry_order_independence_and_zero_edge():
    points = [[0, 0], [100, 0], [80, 100], [20, 100]]
    expected = frame.frame_geometry(points)
    for order in permutations(points):
        assert frame.frame_geometry(order) == expected
    angle, edge = frame.frame_geometry([[0, 0], [100, 0], [100, 0], [0, 100]])
    assert angle > frame.FRAME_ANGLE_LIMIT and edge > frame.FRAME_EDGE_LIMIT


def test_print_support_and_empty_reference():
    page = _layout()
    reference = frame.prepare_reference(page)
    assert reference is not None
    assert frame.print_support_1(page, reference) == pytest.approx(1)
    different = np.full_like(page, 255)
    cv2.putText(different, 'OTHER SHEET', (10, 300), cv2.FONT_HERSHEY_SIMPLEX, 1, 0, 3)
    assert frame.print_support_1(different, reference) < .15
    assert frame.prepare_reference(np.full_like(page, 255)) is None
    assert frame.prepare_reference(None) is None
    assert frame.prepare_reference(np.empty((0, 0), np.uint8)) is None


def test_sparse_reference_is_unusable(monkeypatch):
    ink = np.zeros((384, 384), bool)
    ink[20, 20:219] = True
    monkeypatch.setattr(frame, '_ink', lambda image: ink.copy())
    assert frame.prepare_reference(_layout()) is None
    ink[20, 219] = True
    assert frame.prepare_reference(_layout()) is not None


@pytest.mark.parametrize('score, expected', [(.379999, 'refuse'), (.38, 'flag'), (.589999, 'flag'), (.59, 'ok'), (1, 'ok')])
def test_decision_boundaries(monkeypatch, score, expected):
    sheet = Straightened(_layout(), np.eye(3), (600, 420),
                         marker_centres_original=[[0, 0], [100, 0], [80, 100], [20, 100]])
    reference = SimpleNamespace(get=lambda: frame.prepare_reference(_layout()))
    monkeypatch.setattr(frame, 'print_support_1', lambda *args: score)
    action, detail = frame.check_frame(sheet, reference)
    assert action == expected
    assert detail == {'refuse': frame.REFUSAL_DETAIL, 'flag': frame.FLAG_DETAIL, 'ok': ''}[action]


def test_geometry_boundaries_bypass_reference(monkeypatch):
    sheet = Straightened(_layout(), np.eye(3), (600, 420), marker_centres_original=[[0, 0]] * 4)
    monkeypatch.setattr(frame, 'frame_geometry', lambda points: (5.0, .08))
    def forbidden():
        pytest.fail('a usual frame loaded its reference')
    assert frame.check_frame(sheet, SimpleNamespace(get=forbidden)) == ('ok', '')
    sheet.marker_centres_original = None
    assert frame.check_frame(sheet, SimpleNamespace(get=forbidden)) == ('ok', '')


def test_no_reference_flags():
    sheet = Straightened(_layout(), np.eye(3), (600, 420), marker_centres_original=[[0, 0]] * 4)
    assert frame.check_frame(sheet, SimpleNamespace(get=lambda: None)) == ('flag', frame.NO_REFERENCE_DETAIL)


def test_reference_loaded_once_per_reader_across_threads(tmp_path, monkeypatch):
    path = tmp_path / 'reference.jpg'
    cv2.imwrite(str(path), _layout())
    real = cv2.imread
    opened = []
    def load(name, flags):
        opened.append(name)
        return real(name, flags)
    monkeypatch.setattr(cv2, 'imread', load)
    reader = frame.LazyReference(tmp_path, tmp_path)
    with ThreadPoolExecutor(max_workers=8) as pool:
        references = list(pool.map(lambda _: reader.get(), range(24)))
    assert len(opened) == 1
    assert references[0] is not None and all(item is references[0] for item in references)
    # A new reader (the next run, or the next template test in the agent) sees the picture as it is now.
    cv2.imwrite(str(path), np.full((600, 420), 255, np.uint8))
    assert reader.get() is references[0]
    assert frame.LazyReference(tmp_path, tmp_path).get() is None
    assert len(opened) == 2


def test_reference_snapshot_and_source_fallback(tmp_path):
    source, snapshot = tmp_path / 'source', tmp_path / 'snapshot'
    source.mkdir(); snapshot.mkdir()
    cv2.imwrite(str(source / 'reference.jpg'), _layout())
    assert frame.LazyReference(snapshot, source).get() is not None
    other = tmp_path / 'other'
    other.mkdir()
    cv2.imwrite(str(other / 'reference.jpg'), np.full((400, 400), 255, np.uint8))
    assert frame.LazyReference(other, source).get() is None
    broken = tmp_path / 'broken'
    broken.mkdir()
    (broken / 'reference.jpg').write_bytes(b'not a picture')
    assert frame.LazyReference(broken, source).get() is not None


@pytest.fixture()
def designer(tmp_path):
    from src.design.compile import compile_design, write_template_folder
    from src.design.presets import PRESETS
    from src.design.render import rasterize, render_pdf_bytes, render_reference

    design = PRESETS['designer-quick-test-50'][0]()
    document = compile_design(design)
    path = write_template_folder(document, tmp_path / 'template')
    cv2.imwrite(str(path.parent / 'reference.jpg'), render_reference(document))
    image = rasterize(render_pdf_bytes(design), dpi=120, grayscale=True)[0]
    return path, document, image


def _processor(designer, tmp_path):
    from src.generic.runner import SheetProcessor
    path, _, _ = designer
    return SheetProcessor(str(path), str(path.parent), None, str(tmp_path), str(tmp_path / 'out'), local_icr=False)


def _read(processor, tmp_path, image, name='scan.png'):
    path = tmp_path / name
    cv2.imwrite(str(path), image)
    return processor.process(0, path)


def _wrong_frame(image):
    image = image.copy()
    h, w = image.shape
    half = round(30 * w / 1241)
    centre = round(62 * w / 1241)
    cover = round(105 * w / 1241)
    marker = image[centre - half:centre + half, centre - half:centre + half].copy()
    # Cover the real printed marks, then paste the same square design at a skewed inner frame.
    for x in (0, w - cover):
        for y in (0, h - cover):
            image[y:y + cover, x:x + cover] = 255
    for x, y in ((.13, .06), (.87, .16), (.22, .93), (.86, .75)):
        cx, cy = round(x * w), round(y * h)
        image[cy - half:cy + half, cx - half:cx + half] = marker
    return image


def test_runner_straight_sheet_and_usual_batch_load_reference_once(designer, tmp_path, monkeypatch):
    # The upside-down test (ADR-063) compares every sheet with the picture: it is loaded once per reader and kept,
    # never once a sheet (before ADR-063 ordinary sheets never loaded it); the frame check itself is unchanged.
    real = cv2.imread
    loads = []
    def guard(name, *args, **kwargs):
        if Path(name).name == 'reference.jpg':
            loads.append(name)
        return real(name, *args, **kwargs)
    monkeypatch.setattr(cv2, 'imread', guard)
    processor = _processor(designer, tmp_path)
    for index in range(3):
        record = _read(processor, tmp_path, designer[2], f'straight-{index}.png')
        assert record['status'] != 'error'
        assert not any(i['code'] == 'frame_check' for i in record['issues'])
        assert 'turned' not in record and 'orient' not in record
    assert len(loads) == 1
    aligned = processor.template().straighten(designer[2])
    assert frame.frame_geometry(aligned.marker_centres_original)[0] < .1


def test_runner_genuine_eight_percent_projective_tilt(designer, tmp_path):
    image = designer[2]; h, w = image.shape; f = .08
    source = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
    target = np.float32([[f*(w-1), .5*f*(h-1)], [(1-f)*(w-1), f*(h-1)],
                         [(1-.25*f)*(w-1), (1-.5*f)*(h-1)], [.5*f*(w-1), (1-f)*(h-1)]])
    matrix = cv2.getPerspectiveTransform(source, target)
    assert np.linalg.norm(matrix[2, :2]) > 1e-10
    image = cv2.warpPerspective(image, matrix, (w, h), borderValue=255)
    # Scanner blur lets the existing marker search follow the differently scaled bullseyes.
    image = cv2.GaussianBlur(image, (0, 0), 3)
    record = _read(_processor(designer, tmp_path), tmp_path, image)
    assert record['status'] != 'error'


def test_runner_wrong_frame_refuses_and_hands_failure_to_handwriting(designer, tmp_path, monkeypatch):
    processor = _processor(designer, tmp_path)
    handed = []
    monkeypatch.setattr(processor, '_stage', lambda path, matrix=None: handed.append(matrix))
    record = _read(processor, tmp_path, _wrong_frame(designer[2]))
    assert record['status'] == 'error' and record['M'] is None
    assert all(v == '' for v in record['values'].values())
    assert record['issues'] == [{'col': '', 'code': 'no_markers',
                                 'msg': 'Alignment markers not found: ' + frame.REFUSAL_DETAIL}]
    assert handed == [None]


@pytest.mark.parametrize('legacy', (False, True))
def test_runner_wrong_frame_without_reference_flags_both_metadata_branches(designer, tmp_path, legacy):
    from src.engine.template_documents import write_template
    path, document, image = designer
    if legacy:
        document.pop('crator')
        write_template(path.parent, document)
    (path.parent / 'reference.jpg').unlink()
    record = _read(_processor(designer, tmp_path), tmp_path, _wrong_frame(image))
    # In-house edition (ADR-039): alignment unsure is an error; the read answers are kept for the reviewer.
    assert record['status'] == 'error' and record['M'] is not None
    assert {'col': '', 'code': 'frame_check', 'msg': 'Alignment unsure: ' + frame.NO_REFERENCE_DETAIL} in record['issues']


def test_template_without_marker_crop_is_never_checked(designer, tmp_path, monkeypatch):
    from src.engine.template_documents import write_template
    from src.generic import runner
    path, document, image = designer
    document['preProcessors'] = []
    write_template(path.parent, document)
    def forbidden(*args):
        pytest.fail('template without CropOnMarkers was checked')
    monkeypatch.setattr(runner, 'check_frame', forbidden)
    record = _read(_processor(designer, tmp_path), tmp_path, image)
    assert record['status'] != 'error'


def test_handwriting_aligner_refuses_wrong_frame_but_keeps_flagged_frame(designer, tmp_path):
    from src.generic.handwriting import _Aligner, HandwritingError
    path, document, image = designer
    scan = tmp_path / 'wrong.png'
    cv2.imwrite(str(scan), _wrong_frame(image))
    with pytest.raises(HandwritingError, match=frame.REFUSAL_DETAIL):
        _Aligner(path, path.parent, document, None).align(scan)
    (path.parent / 'reference.jpg').unlink()
    # A separate template location represents a different reading process/cache key.
    import shutil
    other = tmp_path / 'no-reference'
    shutil.copytree(path.parent, other)
    original, matrix = _Aligner(other / path.name, other, document, None).align(scan)
    assert original.shape == image.shape and matrix.shape == (3, 3)


def test_scan_centres_use_inverse_prefix_with_nonuniform_scale():
    from src.engine import default_settings
    from src.engine.sheet import SheetTemplate
    from src.engine.imaging import scaling_matrix
    settings = default_settings()
    prefix_step = np.float64([[1, .1, 8], [0, 1, 9], [.0001, 0, 1]])
    found = [[30., 40.], [300., 80.], [70., 500.], [280., 450.]]
    first = SimpleNamespace(apply=lambda page, source: (page, prefix_step, None))
    second = SimpleNamespace(apply=lambda page, source: (page, np.eye(3), found))
    template = SimpleNamespace(settings=settings, steps=[first, second])
    image = np.full((1000, 400), 255, np.uint8)
    result = SheetTemplate.straighten(template, image)
    prefix = prefix_step @ scaling_matrix(400, 1000, settings.dimensions.processing_width,
                                         settings.dimensions.processing_height)
    expected = cv2.perspectiveTransform(np.float32(found).reshape(1, -1, 2), np.linalg.inv(prefix))[0]
    assert result.marker_centres == found
    assert np.array_equal(np.asarray(result.marker_centres_original), frame.corners_in_order(expected))
