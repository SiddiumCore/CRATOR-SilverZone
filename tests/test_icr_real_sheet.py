"""Real-sheet validation: inputs/Input_{1,2}.jpeg aligned with the built-in Silverzone template.

Boxed ICR: the 'Date of examination' comb (DD-MM-YYYY, 8 boxes in three groups
separated by printed dashes) and the 'Class of the participant' box lie BELOW
the template's marker frame (page y 1808-1881 > page height 1760); the zones are
given in template page px exactly as a template would store them.

Free text (LocalTextReader): the four contact fields of the same sheets.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import cv2
import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.generic import geometry, icr  # noqa: E402

TEMPLATE = REPO / "templates" / "library" / "silverzone-olympiad" / "template.json"
INPUTS = REPO / "inputs"
DATE_ZONE = {"id": "z_date", "kind": "icr", "name": "Exam date", "rect": [713, 1845, 301, 36], "boxes": 8, "charset": "digits", "required": False}
CLASS_ZONE = {"id": "z_class", "kind": "icr", "name": "Class", "rect": [282, 1808, 60, 54], "boxes": 1, "charset": "digits", "required": False}
CONTACT = {  # page px rects of the handwritten contact boxes, charset per field
    "name": ((318, 1617, 465, 48), "name"),
    "mobile": ((918, 1617, 292, 48), "digits"),
    "email": ((127, 1677, 470, 50), "email"),
    "whatsapp": ((852, 1677, 358, 50), "alnum"),
}
TRUTH = {
    "Input_1.jpeg": {"name": "Kriti Singh", "mobile": "794812432", "email": "kritisingh98@gmail.com", "whatsapp": "kriti98"},
    "Input_2.jpeg": {"name": "ASHOK ATRI", "mobile": "3333333333", "email": "AshokAtri@gmail.com", "whatsapp": "mynameisashok"},
}


def _align(path: Path, tmp: Path):
    """Exactly the runner's sequence: compiled template snapshot, apply_preprocessors, original->page inverse."""
    from src.generic.fields import compile_template
    from src.generic.runner import build_tuning_config, load_template_document
    from src.template import Template

    document = compile_template(load_template_document(TEMPLATE))
    for item in TEMPLATE.parent.iterdir():
        if item.is_file() and item.name != TEMPLATE.name:
            shutil.copy2(item, tmp / item.name)
    snapshot = tmp / "template.json"
    snapshot.write_text(json.dumps(document), encoding="utf-8")
    template = Template(snapshot, build_tuning_config(TEMPLATE.parent, document, None))
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    context = {}
    aligned = template.image_instance_ops.apply_preprocessors(path, image, template, context)
    assert aligned is not None and "matrix" in context
    dims = [int(document["pageDimensions"][0]), int(document["pageDimensions"][1])]
    p2o = geometry.invert(geometry.original_to_page(context["matrix"], context["aligned_shape"], dims))
    assert p2o is not None
    return image, p2o, dims


@pytest.fixture(scope="module")
def sheets(tmp_path_factory):
    out = {}
    for name in TRUTH:
        tmp = tmp_path_factory.mktemp(name.split(".")[0])
        out[name] = _align(INPUTS / name, tmp)
    return out


def test_input1_date_of_examination(sheets):
    image, p2o, dims = sheets["Input_1.jpeg"]
    res = icr.BoxedIcr.load().read_zone(image, p2o, DATE_ZONE, dims)
    assert res["v"] == "12072026", res
    assert res["blank"] is False
    assert len(res["chars"]) == 8


def test_input1_class_box(sheets):
    image, p2o, dims = sheets["Input_1.jpeg"]
    res = icr.BoxedIcr.load().read_zone(image, p2o, CLASS_ZONE, dims)
    assert res["v"] == "1", res


def test_input1_date_groups_as_separate_zones(sheets):
    """The same comb split the way a template designer might draw it (DD / MM / YYYY)."""
    image, p2o, dims = sheets["Input_1.jpeg"]
    reader = icr.BoxedIcr.load()
    parts = []
    for rect, n in (([713, 1845, 69, 36], 2), ([793, 1845, 69, 36], 2), ([876, 1844, 138, 37], 4)):
        parts.append(reader.read_zone(image, p2o, dict(DATE_ZONE, rect=rect, boxes=n), dims)["v"])
    assert parts == ["12", "07", "2026"]


def test_input2_empty_boxes_are_blank(sheets):
    image, p2o, dims = sheets["Input_2.jpeg"]
    reader = icr.BoxedIcr.load()
    for zone in (DATE_ZONE, CLASS_ZONE):
        res = reader.read_zone(image, p2o, zone, dims)
        assert res["blank"] is True and res["v"] == "" and res["low"] is False, (zone["name"], res)


# ---------------------------------------------------------------------------
# free-text handwriting on the same sheets (out-of-process engine)
# ---------------------------------------------------------------------------


def _cer(pred: str, truth: str):
    a, b = pred.lower().replace(" ", ""), truth.lower().replace(" ", "")
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1], len(b)


def test_contact_fields_with_local_reader(sheets):
    from src.generic import handwriting_local as hw

    if not hw.available():
        pytest.skip("onnxruntime or the PP-OCR model is not installed")
    reader = hw.LocalTextReader.load()
    errors = chars = 0
    for name, truth in TRUTH.items():
        image, p2o, _ = sheets[name]
        keys = list(CONTACT)
        crops = [geometry.warp_page_rect(image, p2o, CONTACT[k][0], max_side=1600) for k in keys]
        results = reader.read(crops, [CONTACT[k][1] for k in keys])
        for key, res in zip(keys, results):
            e, n = _cer(res["text"], truth[key])
            errors += e
            chars += n
            assert res["blank"] is False
            if e:
                assert res["low"], (name, key, res)  # every wrong field is sent to review
            if key == "mobile":
                assert res["text"] == truth[key], res  # digits fields read exactly here
                assert res["text"].isdigit()
            if key == "email":
                assert "@" in res["text"] and res["text"] == res["text"].lower()
    # Measured: 5 errors / 99 chars (CER 5.1 %) with PP-OCRv6_small_rec. Hand-
    # writing is cursive on a phone photo; the bound leaves room for one or two
    # more errors from onnxruntime / OpenCV version differences, nothing more.
    assert errors / chars <= 0.08, (errors, chars)
