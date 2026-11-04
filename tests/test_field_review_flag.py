"""A bubble field's "Flag for review" (``flagUnclear``; owner, 4 November 2026), and Unclear-mark sensitivity 8.

Turned off (a paper type the barcode also gives), the field is still read and written, but an unclear, light
or double mark there never sends a sheet to review. A required blank, an incomplete code and the expected
format are still checked, as for handwriting with "Flag unclear handwriting" off.
"""

from __future__ import annotations

from src.generic.assemble import assemble_values, flags_marks
from src.generic.fields import DEFAULT_LOW_CONFIDENCE_MARGIN, engine_labels, normalize_crator, normalize_field

PAGE = [1000, 1400]
QUESTIONS = {"id": "q", "kind": "mcq", "name": "Q", "origin": [100, 200], "bubble": [20, 20], "rows": 3, "cols": 4,
             "labels": ["Q1", "Q2", "Q3"], "colGap": 40, "rowGap": 40}
PAPER = {"id": "paper", "kind": "choice", "name": "Paper_Type", "origin": [600, 200], "bubble": [20, 20], "rows": 3,
         "cols": 2, "colGap": 40, "rowGap": 40, "axis": "cols", "values": ["A", "B", "C"], "role": "set",
         "join": {"column": "Paper_Type"}}
ROLL = {"id": "roll", "kind": "id", "name": "Roll", "origin": [100, 600], "bubble": [20, 20], "rows": 10, "cols": 3,
        "colGap": 30, "rowGap": 30, "pattern": r"^\d{3}$"}


def _meta(*fields, margin=None):
    meta = normalize_crator({"fields": list(fields), "zones": []}, PAGE)
    if margin is not None:
        meta["review"]["lowConfidenceMargin"] = margin
    return meta


def _codes(issues):
    return sorted((item["col"], item["code"]) for item in issues)


def test_stored_only_when_off():
    assert normalize_field(dict(QUESTIONS, flagUnclear=False))["flagUnclear"] is False
    for value in (True, None, "no", 0):
        assert "flagUnclear" not in normalize_field(dict(QUESTIONS, flagUnclear=value))
    assert "flagUnclear" not in normalize_field(QUESTIONS)
    assert flags_marks(QUESTIONS) and not flags_marks({"flagUnclear": False})


def test_questions_with_the_flag_off_are_read_but_not_flagged():
    stats = {
        "Q1": (2, 30.0, False),                     # a double mark
        "Q2": (1, 2.0, False),                      # an unclear mark
        "Q3": (1, 40.0, False, True),               # a light mark (Light marks above Standard)
    }
    response = {"Q1": "AB", "Q2": "C", "Q3": "D"}
    values, issues, _ = assemble_values(_meta(QUESTIONS), response, stats)
    assert _codes(issues) == [("Q1", "multi"), ("Q2", "low_conf"), ("Q3", "light_mark")]
    values, issues, _ = assemble_values(_meta(dict(QUESTIONS, flagUnclear=False)), response, stats)
    assert values == {"Q1": "AB", "Q2": "C", "Q3": "D"} and issues == []
    # "Flag when left blank" is its own setting and still applies.
    values, issues, _ = assemble_values(_meta(dict(QUESTIONS, flagUnclear=False, required=True)), {"Q1": "", "Q2": "C", "Q3": "D"},
                                        {"Q1": (0, 40.0, False), "Q2": (1, 2.0, False), "Q3": (1, 40.0, False)})
    assert _codes(issues) == [("Q1", "blank")]


def test_a_paper_type_with_the_flag_off():
    """The MBDL case: two letters, one per column; a double or unclear mark keeps its value but no flag."""
    labels = engine_labels(normalize_field(PAPER))
    assert len(labels) == 2
    double = {labels[0]: (2, 30.0, False), labels[1]: (1, 40.0, False)}
    unclear = {labels[0]: (1, 3.0, False), labels[1]: (1, 40.0, False)}
    for stats, response, value, code in (
        (double, {labels[0]: "BC", labels[1]: "B"}, "*B", "multi"),
        (unclear, {labels[0]: "B", labels[1]: "B"}, "BB", "low_conf"),
    ):
        values, issues, _ = assemble_values(_meta(PAPER), response, stats)
        assert values == {"Paper_Type": value} and _codes(issues) == [("Paper_Type", code)]
        values, issues, _ = assemble_values(_meta(dict(PAPER, flagUnclear=False)), response, stats)
        assert values == {"Paper_Type": value} and issues == []
    # Blank: not flagged unless required, as before.
    blank = {label: (0, 40.0, False) for label in labels}
    assert assemble_values(_meta(dict(PAPER, flagUnclear=False)), {}, blank)[1] == []
    assert _codes(assemble_values(_meta(dict(PAPER, flagUnclear=False, required=True)), {}, blank)[1]) == [("Paper_Type", "blank")]


def test_a_code_keeps_its_format_and_completeness_checks():
    labels = engine_labels(normalize_field(ROLL))
    meta = _meta(dict(ROLL, flagUnclear=False))
    # A blank position inside the number, and a value that is not three digits.
    stats = {labels[0]: (1, 3.0, False), labels[1]: (0, 40.0, False), labels[2]: (1, 40.0, False)}
    values, issues, _ = assemble_values(meta, {labels[0]: "1", labels[2]: "3"}, stats)
    assert values == {"Roll": "1?3"} and _codes(issues) == [("Roll", "incomplete"), ("Roll", "invalid")]


def test_unclear_mark_sensitivity_is_8_unless_the_template_says_otherwise():
    """Back to 8 the same day (10 flagged the blank questions of lightly marked sheets; owner: "yes")."""
    assert DEFAULT_LOW_CONFIDENCE_MARGIN == 8.0
    assert _meta(QUESTIONS)["review"]["lowConfidenceMargin"] == 8.0  # a new template stores it
    stats = {"Q1": (1, 9.0, False), "Q2": (1, 10.0, False), "Q3": (1, 7.9, False)}
    response = {"Q1": "A", "Q2": "B", "Q3": "C"}
    assert _codes(assemble_values(_meta(QUESTIONS), response, stats)[1]) == [("Q3", "low_conf")]
    without = _meta(QUESTIONS)
    without["review"].pop("lowConfidenceMargin")
    assert _codes(assemble_values(without, response, stats)[1]) == [("Q3", "low_conf")]
    # A saved template keeps its own value.
    assert _codes(assemble_values(_meta(QUESTIONS, margin=10.0), response, stats)[1]) == [("Q1", "low_conf"), ("Q3", "low_conf")]
