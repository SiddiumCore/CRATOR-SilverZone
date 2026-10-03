"""Design document validation, defaults, bounds and lint rules."""

from __future__ import annotations

import time

import pytest

from src.design.layout import TITLE_H, WRITE_GAP, WRITE_H, layout_json
from src.design.model import (
    DesignError,
    element_bounds,
    lint,
    marker_clear_zones,
    marker_frame,
    normalize_design,
    page_size,
)
from src.design.presets import PRESETS, showcase


def _design(*elements, **page):
    return {"page": {"size": "A4", **page}, "elements": list(elements)}


def _levels(issues, element=None, contains=""):
    return [i["level"] for i in issues if (element is None or i["element"] == element) and contains in i["message"]]


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------


def test_defaults_are_filled():
    design = normalize_design({"elements": [{"type": "mcq"}, {"type": "id", "x": 20, "y": 30}]})
    assert design["version"] == 1
    assert design["page"]["size"] == "A4" and page_size(design) == (210.0, 297.0)
    assert design["page"]["margin"] == 6
    assert design["markers"] == {"size": 9.0, "inset": 6.0}
    assert design["theme"]["ink"] == "#1F2937" and design["theme"]["accent"] == "#D7263D"
    assert design["theme"]["bubbleLabels"] == "inside" and design["theme"]["font"] == "Helvetica"
    mcq, roll = design["elements"]
    assert mcq["id"] == "e1" and roll["id"] == "e2"
    assert mcq["questions"] == 20 and mcq["options"] == ["A", "B", "C", "D"] and mcq["start"] == 1
    assert (mcq["bubble"], mcq["pitch"], mcq["row"]) == (5.0, 7.0, 7.5)
    assert mcq["columns"] == 1 and mcq["numbering"] is True and mcq["multi"] is False
    assert mcq["role"] == "question" and mcq["prefix"] == "Q"
    assert roll["name"] == "Roll" and roll["digits"] == 6 and roll["writeIn"] is True and roll["prefill"] is None


def test_presets_of_mcq_types():
    design = normalize_design({"elements": [{"type": "truefalse"}, {"type": "integer"}]})
    assert design["elements"][0]["options"] == ["T", "F"]
    assert design["elements"][1]["options"] == [str(d) for d in range(10)]


def test_normalize_is_idempotent():
    once = normalize_design(PRESETS["designer-jee-pattern"][0]())
    assert normalize_design(once) == once


@pytest.mark.parametrize("size,orientation,expected", [
    ("A4", "portrait", (210.0, 297.0)),
    ("A4", "landscape", (297.0, 210.0)),
    ("Letter", "portrait", (215.9, 279.4)),
    ("Legal", "landscape", (355.6, 215.9)),
    ("A5", "portrait", (148.0, 210.0)),
])
def test_page_presets(size, orientation, expected):
    design = normalize_design({"page": {"size": size, "orientation": orientation}})
    assert page_size(design) == pytest.approx(expected)


def test_custom_page_and_marker_frame():
    design = normalize_design({"page": {"size": "custom", "width": 180, "height": 250}, "markers": {"size": 8, "inset": 5}})
    assert page_size(design) == (180.0, 250.0)
    assert marker_frame(design) == (9.0, 9.0, 171.0, 241.0)
    assert marker_frame(normalize_design({})) == (10.5, 10.5, 199.5, 286.5)
    zones = marker_clear_zones(normalize_design({}))
    assert zones[0] == (3.0, 3.0, 15.0, 15.0)


@pytest.mark.parametrize("element,needle", [
    ({"type": "nope"}, "unknown type"),
    ({"type": "mcq", "x": "left"}, "x must be a number"),
    ({"type": "mcq", "options": []}, "at least 1"),
    ({"type": "mcq", "options": ["A", "A"]}, "duplicates"),
    ({"type": "mcq", "questions": 0}, "questions"),
    ({"type": "mcq", "optionHeaders": ["x"]}, "optionHeaders"),
    ({"type": "date", "format": "DDXX"}, "date format"),
    ({"type": "text", "color": "red"}, "colour"),
    ({"type": "barcode", "symbology": "pdf417"}, "symbology"),
    ({"type": "barcode", "source": {"type": "magic"}}, "source type"),
    ({"type": "choice", "orientation": "diagonal"}, "orientation"),
    ({"type": "numeric", "before": 0, "after": 0}, "digit column"),
])
def test_invalid_elements_raise(element, needle):
    with pytest.raises(DesignError) as info:
        normalize_design({"elements": [element]})
    assert needle in str(info.value)


def test_duplicate_ids_and_bad_page_raise():
    with pytest.raises(DesignError):
        normalize_design({"elements": [{"id": "a", "type": "text"}, {"id": "a", "type": "box"}]})
    with pytest.raises(DesignError):
        normalize_design({"page": {"size": "B5"}})
    with pytest.raises(DesignError):
        normalize_design({"page": {"orientation": "sideways"}})
    with pytest.raises(DesignError):
        normalize_design("not a design")


# ---------------------------------------------------------------------------
# Bounds
# ---------------------------------------------------------------------------


def test_bounds_include_title_and_write_in_boxes():
    base = {"type": "id", "x": 20, "y": 40, "digits": 6, "writeIn": False, "title": ""}
    plain = element_bounds(base)
    titled = element_bounds({**base, "title": "ROLL NUMBER"})
    boxed = element_bounds({**base, "writeIn": True})
    assert plain[0] == 20 and plain[1] == 40
    assert titled[3] - plain[3] == pytest.approx(TITLE_H)
    assert boxed[3] - plain[3] == pytest.approx(WRITE_H + WRITE_GAP)
    # 6 columns at 6 mm pitch plus frame padding
    assert plain[2] == pytest.approx(6 * 6.0 + 2 * 2.2)


def test_bounds_of_codes_and_lines():
    assert element_bounds({"type": "barcode", "x": 10, "y": 20, "w": 50, "h": 15}) == (10, 20, 50, 15)
    titled = element_bounds({"type": "barcode", "x": 10, "y": 20, "w": 50, "h": 15, "title": "ID"})
    assert titled[3] == pytest.approx(15 + TITLE_H + 0.6)
    assert element_bounds({"type": "qr", "x": 0, "y": 0, "size": 20, "quiet": 3})[2:] == (26, 26)
    x, y, w, h = element_bounds({"type": "line", "x": 50, "y": 10, "x2": 20, "y2": 10, "width": 0.4})
    assert (x, w) == pytest.approx((19.8, 30.4))


def test_layout_json_is_serialisable():
    import json

    data = layout_json(showcase())
    text = json.dumps(data)
    assert '"bubbles"' in text and data["page"]["width"] == 210.0
    assert len(data["markers"]) == 4


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("preset", ["designer-quick-test-50", "designer-jee-pattern", "designer-survey-20"])
def test_polished_presets_lint_clean(preset):
    assert lint(PRESETS[preset][0]()) == []


def test_dense_preset_only_has_spacing_warnings():
    issues = lint(PRESETS["designer-standard-exam-100"][0]())
    assert issues and all(i["level"] == "warning" and "tight" in i["message"] for i in issues)


def test_overlaps():
    a = {"id": "a", "type": "mcq", "x": 30, "y": 40, "questions": 5}
    b = {"id": "b", "type": "mcq", "x": 40, "y": 50, "questions": 5, "start": 6}
    issues = lint(_design(a, b))
    assert "error" in _levels(issues, "b", "Overlaps")
    t1 = {"id": "t1", "type": "text", "x": 30, "y": 150, "w": 40, "h": 8}
    t2 = {"id": "t2", "type": "text", "x": 50, "y": 152, "w": 40, "h": 8}
    assert _levels(lint(_design(t1, t2)), "t2", "Overlaps") == ["warning"]
    frame = {"id": "f", "type": "box", "x": 25, "y": 35, "w": 100, "h": 80}
    assert not _levels(lint(_design(a, frame)), contains="Overlaps")


def test_margins_page_edge_and_markers():
    near_edge = {"id": "t", "type": "text", "x": 30, "y": 292, "w": 40, "h": 3}
    assert _levels(lint(_design(near_edge)), "t", "printable margin") == ["warning"]
    off_page = {"id": "t", "type": "text", "x": 190, "y": 100, "w": 40, "h": 5}
    assert _levels(lint(_design(off_page)), "t", "beyond the page") == ["error"]
    on_marker = {"id": "t", "type": "text", "x": 12, "y": 12, "w": 30, "h": 5}
    assert _levels(lint(_design(on_marker)), "t", "corner marker") == ["error"]
    header_bubbles = {"id": "m", "type": "choice", "x": 60, "y": 4, "frame": False}
    assert "error" in _levels(lint(_design(header_bubbles)), "m", "between the four markers")


def test_bubble_size_and_spacing():
    def mcq(**kw):
        return _design({"id": "m", "type": "mcq", "x": 30, "y": 40, "questions": 4, **kw})

    assert _levels(lint(mcq(bubble=3.0, pitch=5.0, row=5.0)), "m", "small") == ["warning"]
    assert _levels(lint(mcq(bubble=2.2, pitch=5.0, row=5.0)), "m", "too small") == ["error"]
    assert _levels(lint(mcq(bubble=5.0, pitch=6.0, row=7.5)), "m", "tight") == ["warning"]
    assert _levels(lint(mcq(bubble=5.0, pitch=5.3, row=7.5)), "m", "touching") == ["error"]
    assert lint(mcq(bubble=5.0, pitch=6.5, row=6.5)) == []


def test_barcode_rules():
    def code(**kw):
        return _design({"id": "c", "type": "barcode", "x": 40, "y": 60, "w": 60, "h": 15,
                        "source": {"type": "static", "value": "12345678"}, **kw})

    assert lint(code()) == []
    assert _levels(lint(code(quiet=2.0)), "c", "Quiet zone") == ["warning"]
    assert _levels(lint(code(h=9.0)), "c", "tall") == ["warning"]
    assert _levels(lint(code(h=6.0)), "c", "tall") == ["error"]
    long_value = {"type": "static", "value": "X" * 60}
    assert _levels(lint(code(source=long_value, w=40)), "c", "too narrow") == ["error"]
    bad_ean = {"type": "static", "value": "5901234123458"}
    assert "error" in _levels(lint(code(symbology="ean13", source=bad_ean)), "c", "check digit")
    assert _levels(lint(code(symbology="code39", source={"type": "static", "value": "abc_1"})), "c", "Code 39") == ["error"]


def test_qr_quiet_zone_rule():
    qr = {"id": "q", "type": "qr", "x": 40, "y": 60, "size": 14, "quiet": 1.0,
          "source": {"type": "static", "value": "HELLO"}}
    assert _levels(lint(_design(qr)), "q", "quiet zone") == ["warning"]


def test_fonts_duplicates_and_question_count():
    small = {"id": "t", "type": "text", "x": 30, "y": 40, "w": 50, "h": 6, "fontSize": 5}
    assert _levels(lint(_design(small)), "t", "Font size") == ["warning"]
    r1 = {"id": "r1", "type": "id", "x": 20, "y": 30}
    r2 = {"id": "r2", "type": "id", "x": 120, "y": 30}
    assert "error" in _levels(lint(_design(r1, r2)), "r2", "Output column 'Roll'")
    m1 = {"id": "m1", "type": "mcq", "x": 20, "y": 120, "questions": 5}
    m2 = {"id": "m2", "type": "mcq", "x": 120, "y": 120, "questions": 5, "start": 3}
    assert "error" in _levels(lint(_design(m1, m2)), "m2", "Q3")
    big = {"id": "big", "type": "mcq", "x": 12, "y": 25, "questions": 300, "columns": 6, "bubble": 2.6,
           "pitch": 4.2, "row": 4.0, "blockGap": 2, "header": False, "frame": False, "zebra": False}
    assert "300 questions" in " ".join(i["message"] for i in lint(_design(big)))
    dotted = {"id": "d", "type": "id", "x": 20, "y": 30, "name": "Roll.No"}
    assert "error" in _levels(lint(_design(dotted)), "d", "must not contain '.'")


def test_engine_text_warning():
    text = {"id": "t", "type": "text", "x": 30, "y": 40, "w": 60, "h": 8, "text": "नमस्ते"}
    assert _levels(lint(_design(text)), "t", "cannot load") == ["warning"]
    latin = {"id": "t", "type": "text", "x": 30, "y": 40, "w": 60, "h": 8, "text": "Café · naïve"}
    assert not _levels(lint(_design(latin)), "t", "cannot load")


def test_schema_lists_every_default():
    import json

    from src.design.model import ELEMENT_TYPES, schema

    data = schema()
    json.dumps(data)
    assert set(data["elements"]) == set(ELEMENT_TYPES)
    assert data["page"]["size"] == "A4" and data["markers"]["size"] == 9.0
    assert "code128" in data["enums"]["symbology"] and data["pageSizes"]["Letter"] == [215.9, 279.4]


def test_lint_never_raises():
    assert lint({"elements": [{"type": "bogus"}]})[0]["level"] == "error"
    assert lint("garbage")[0]["level"] == "error"


def test_lint_is_fast():
    design = PRESETS["designer-standard-exam-100"][0]()
    lint(design)
    started = time.perf_counter()
    for _ in range(10):
        lint(design)
    per_call = (time.perf_counter() - started) / 10
    assert per_call < 0.05, f"lint took {per_call * 1000:.1f} ms"
