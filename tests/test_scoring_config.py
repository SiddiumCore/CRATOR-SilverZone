"""Evaluation config model: answer syntax, normalisation, validation, defaults."""

from __future__ import annotations

import json

import pytest

from src.scoring.config import (
    KEY_ANY,
    KEY_BONUS,
    KEY_NUM,
    KEY_SET,
    AnswerSyntaxError,
    EvaluationConfigError,
    OptionSpace,
    default_config,
    normalize_config,
    parse_answer,
    scheme_summary,
    section_names,
    validate_config,
)

MCQ = {"column": "Q1", "kind": "mcq", "options": ["A", "B", "C", "D"], "multi": False}
NUMERIC = {"column": "N1", "kind": "numeric", "options": [], "multi": False}


def _meta(*columns, options="ABCD"):
    return [{"column": column, "kind": "mcq", "options": list(options), "multi": False} for column in columns]


# ---------------------------------------------------------------------------
# Answer syntax
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw, kind, options, display",
    [
        ("C", KEY_SET, {"C"}, "C"),
        ("c", KEY_SET, {"C"}, "C"),
        (" AC ", KEY_SET, {"A", "C"}, "AC"),
        ("CA", KEY_SET, {"A", "C"}, "AC"),
        ("A+C", KEY_SET, {"A", "C"}, "AC"),
        ("A, C", KEY_SET, {"A", "C"}, "AC"),
    ],
)
def test_option_answers_all_of(raw, kind, options, display):
    key = parse_answer(raw, MCQ)
    assert key.kind == kind
    assert key.options == frozenset(options)
    assert key.display == display == key.spec


@pytest.mark.parametrize("raw", ["A|C", "A/C", "A or C", ["A", "C"], ("C", "A")])
def test_option_answers_any_of(raw):
    key = parse_answer(raw, MCQ)
    assert key.kind == KEY_ANY
    assert set(key.alternatives) == {frozenset("A"), frozenset("C")}
    assert key.single_answer
    assert key.spec in ("A|C", "C|A")


def test_any_of_with_multi_option_alternative_is_not_single_answer():
    key = parse_answer("A|BC", MCQ)
    assert key.kind == KEY_ANY and not key.single_answer
    assert key.key_options == frozenset("ABC")


@pytest.mark.parametrize("raw", ["*", "BONUS", "bonus", "any"])
def test_bonus_answers(raw):
    key = parse_answer(raw, MCQ)
    assert key.kind == KEY_BONUS and key.spec == "*"


@pytest.mark.parametrize("raw", [None, "", "   ", [], ["", " "]])
def test_empty_answers_are_unkeyed(raw):
    assert parse_answer(raw, MCQ) is None


@pytest.mark.parametrize("raw", ["E", "AZ", "9", {"value": 1}, True])  # "2" is now option B
def test_invalid_option_answers_raise(raw):
    with pytest.raises(AnswerSyntaxError):
        parse_answer(raw, MCQ)


def test_multi_character_options_split_and_join():
    question = {"column": "S", "kind": "choice", "options": ["PCB", "PCM"], "multi": True}
    key = parse_answer("pcmpcb", question)
    assert key.options == frozenset({"PCB", "PCM"})
    assert key.spec == "PCB+PCM"
    assert parse_answer(key.spec, question).options == key.options


def test_option_space_backtracks_ambiguous_tokens():
    space = OptionSpace(["A", "AB", "BC"])
    assert space.split("ABC") == ("A", "BC")
    assert space.split("") == ()
    assert space.split("Z") is None


def test_integer_digit_question_accepts_numbers():
    question = {"column": "I1", "kind": "integer", "options": [str(d) for d in range(10)], "multi": False}
    assert parse_answer(7, question).options == frozenset({"7"})
    assert parse_answer(7.0, question).spec == "7"


@pytest.mark.parametrize(
    "raw, intervals, spec",
    [
        (2.5, ((2.5, 2.5),), {"value": 2.5, "tol": 0.0}),
        ("01", ((1.0, 1.0),), {"value": 1.0, "tol": 0.0}),
        ("+2", ((2.0, 2.0),), {"value": 2.0, "tol": 0.0}),
        ({"value": 2.5, "tol": 0.01}, ((2.49, 2.51),), {"value": 2.5, "tol": 0.01}),
        ("2.5 +- 0.01", ((2.49, 2.51),), {"value": 2.5, "tol": 0.01}),
        ("2.5 ± 0.01", ((2.49, 2.51),), {"value": 2.5, "tol": 0.01}),
        ({"range": [2.55, 2.45]}, ((2.45, 2.55),), {"range": [2.45, 2.55]}),
        ("2.45..2.55", ((2.45, 2.55),), {"range": [2.45, 2.55]}),
        ("2.45 to 2.55", ((2.45, 2.55),), {"range": [2.45, 2.55]}),
        ("-3", ((-3.0, -3.0),), {"value": -3.0, "tol": 0.0}),
    ],
)
def test_numeric_answers(raw, intervals, spec):
    key = parse_answer(raw, NUMERIC)
    assert key.kind == KEY_NUM
    assert [bound for pair in key.intervals for bound in pair] == pytest.approx(
        [bound for pair in intervals for bound in pair])
    if "value" in spec:
        assert key.spec == pytest.approx(spec)
    else:
        assert key.spec == spec


def test_numeric_alternatives():
    key = parse_answer("2|3", NUMERIC)
    assert key.intervals == ((2.0, 2.0), (3.0, 3.0))
    assert key.display == "2 | 3"
    assert parse_answer([{"value": 1}, {"range": [5, 6]}], NUMERIC).intervals == ((1.0, 1.0), (5.0, 6.0))


@pytest.mark.parametrize("raw", ["abc", {"value": "x"}, {"value": 1, "tol": -1}, {"range": [1]}])
def test_invalid_numeric_answers_raise(raw):
    with pytest.raises(AnswerSyntaxError):
        parse_answer(raw, NUMERIC)


# ---------------------------------------------------------------------------
# normalize_config
# ---------------------------------------------------------------------------


def test_defaults_when_empty():
    config = normalize_config({}, _meta("Q1", "Q2"))
    assert config["questions"] == ["Q1", "Q2"]
    assert config["sets"] == {"A": {"answers": {}, "map": {}}}
    assert config["marks"] == {"correct": 1.0, "wrong": 0.0, "blank": 0.0, "multi": "wrong"}
    assert config["ranking"] == {"method": "standard", "tieBreak": [], "groupBy": None}
    assert config["percentile"] == "nta"
    assert config["errorSheets"] == "exclude"
    assert config["pass"] == {"percent": None, "sectionMin": {}}
    assert config["totals"]["grace"] == {"mode": "none", "marks": 0.0}


def test_normalization_is_idempotent_and_json_safe():
    raw = {
        "name": "Unit Test 3",
        "questions": ["Q1", "Q2", "Q3", "N1"],
        "setColumn": "Set",
        "defaultSet": "a",
        "sets": {
            "A": {"answers": {"Q1": "c", "Q2": ["A", "C"], "Q3": "CA", "N1": "2.5+-0.1"}, "map": {}},
            "B": {"Q1": "*"},
        },
        "sections": [{"name": "P", "questions": ["Q1", "Q2"], "marks": {"correct": 4, "wrong": -1, "multi": "blank"},
                      "partial": "jee_advanced", "attemptLimit": 1, "cap": 6, "floor": 0}],
        "overrides": {"Q3": {"bonus": True, "weight": 2}},
        "grading": [{"min": 50, "grade": "B"}, {"min": 90, "grade": "A"}],
        "pass": 33,
        "ranking": "dense",
    }
    meta = _meta("Q1", "Q2", "Q3") + [dict(NUMERIC)]
    first = normalize_config(raw, meta)
    second = normalize_config(json.loads(json.dumps(first)), meta)
    assert first == second
    assert first["defaultSet"] == "A"
    assert first["sets"]["A"]["answers"] == {"Q1": "C", "Q2": "A|C", "Q3": "AC", "N1": {"value": 2.5, "tol": 0.1}}
    assert first["sets"]["B"]["answers"] == {"Q1": "*"}
    assert first["sections"][0]["marks"] == {"correct": 4.0, "wrong": -1.0, "blank": 0.0, "multi": "blank"}
    assert first["overrides"]["Q3"] == {"marks": None, "bonus": "all", "drop": False, "weight": 2.0}
    assert [band["grade"] for band in first["grading"]["bands"]] == ["A", "B"]
    assert first["pass"]["percent"] == 33
    assert first["ranking"]["method"] == "dense"


def test_recoverable_problems_become_warnings():
    warnings = []
    config = normalize_config(
        {
            "questions": ["Q1", "Q2", "ZZ"],
            "defaultSet": "X",
            "sets": {"A": {"answers": {"Q1": "E", "Q2": "B", "Q9": "A"}, "map": {"Q1": "Q7"}}},
            "sections": [{"name": "S", "questions": ["Q1", "ghost"]}, {"name": "T", "questions": ["Q1", "Q2"]}],
            "overrides": {"nope": {"drop": True}},
            "ranking": {"tieBreak": ["fewerWrong", "luck", "section:S"]},
            "marks": {"wrong": 1},
        },
        _meta("Q1", "Q2"),
        warnings,
    )
    text = " | ".join(warnings)
    assert config["questions"] == ["Q1", "Q2"]
    assert "'ZZ' is not a question" in text
    assert "Default set 'X' has no answer key" in text and config["defaultSet"] is None
    assert "Q1: 'E' is not a valid answer" in text
    assert "'Q9' is not a question in this template" in text
    assert "map entry Q1 -> Q7" in text
    assert "'ghost' is not a scored question" in text
    assert "Q1 is already in section 'S'" in text
    assert "Override for 'nope' ignored" in text
    assert "Unknown tie-break 'luck'" in text
    assert "wrong answer are positive" in text
    assert config["sets"]["A"]["answers"] == {"Q2": "B"}
    assert config["sections"][1]["questions"] == ["Q2"]
    assert config["ranking"]["tieBreak"] == ["fewerWrong", "section:S"]
    assert validate_config({"sets": {"A": {"answers": {"Q1": "E"}}}}, _meta("Q1"))


@pytest.mark.parametrize(
    "raw, message",
    [
        ([], "JSON object"),
        ({"version": 99}, "newer CRATOR"),
        ({"ranking": {"method": "olympic"}}, "Ranking method"),
        ({"percentile": "decile"}, "Percentile method"),
        ({"sections": [{"name": "A", "partial": "half"}]}, "partial"),
        ({"sections": [{"name": "A"}, {"name": "a"}]}, "used twice"),
        ({"sections": [{"name": "A", "attemptLimit": 0}]}, "attemptLimit"),
        ({"sections": [{"name": "A", "floor": 5, "cap": 1}]}, "floor"),
        ({"marks": {"correct": "lots"}}, "must be a number"),
        ({"marks": {"multi": "maybe"}}, "'multi'"),
        ({"pass": {"percent": 140}}, "between 0 and 100"),
        ({"totals": {"grace": {"mode": "uniform", "marks": -1}}}, "Grace marks"),
        ({"totals": {"floor": 10, "cap": 5}}, "floor is above"),
        ({"overrides": {"Q1": {"weight": -1}}}, "weight"),
        ({"overrides": {"Q1": {"bonus": "half"}}}, "bonus"),
        ({"sets": {"A": {}, "a": {}}}, "differ only by case"),
        ({"errorSheets": "drop"}, "errorSheets"),
    ],
)
def test_fatal_problems_raise(raw, message):
    with pytest.raises(EvaluationConfigError, match=message):
        normalize_config(raw, _meta("Q1"))


def test_questions_inferred_from_answers_without_meta():
    config = normalize_config({"sets": {"A": {"answers": {"X1": "B", "X2": "AC"}}}})
    assert config["questions"] == ["X1", "X2"]
    assert config["sets"]["A"]["answers"] == {"X1": "B", "X2": "AC"}


def test_section_names_include_implicit_general():
    config = normalize_config({"sections": [{"name": "General", "questions": ["Q1"]}]}, _meta("Q1", "Q2"))
    assert section_names(config) == ["General", "General 2"]
    assert section_names(normalize_config({}, _meta("Q1"))) == ["General"]


# ---------------------------------------------------------------------------
# default_config / scheme_summary
# ---------------------------------------------------------------------------


def _template_meta():
    return {
        "name": "Class test",
        "fields": [
            {"id": "roll", "kind": "id", "name": "Roll", "role": "identity", "rows": 10, "cols": 3, "axis": "cols",
             "values": [str(d) for d in range(10)], "join": {"column": "Roll"}},
            {"id": "q", "kind": "mcq", "name": "Questions", "role": "question", "rows": 3, "cols": 4, "axis": "rows",
             "values": ["A", "B", "C", "D"], "labels": {"prefix": "Q", "start": 1}},
            {"id": "num", "kind": "numeric", "name": "Answer", "role": "question", "rows": 10, "cols": 2,
             "axis": "cols", "values": [str(d) for d in range(10)], "join": {"column": "N1"}},
            {"id": "set", "kind": "choice", "name": "Set", "role": "set", "rows": 2, "cols": 1, "axis": "cols",
             "values": ["P", "Q"], "labels": ["Booklet"]},
            {"id": "sec", "kind": "choice", "name": "Section", "role": "info", "rows": 2, "cols": 1, "axis": "cols",
             "values": ["X", "Y"], "labels": ["Class"]},
        ],
        "zones": [{"id": "bc", "kind": "barcode", "name": "Barcode", "rect": [0, 0, 10, 10]},
                  {"id": "img", "kind": "image", "name": "Photo", "rect": [0, 0, 10, 10]}],
    }


def test_default_config_from_template():
    config = default_config(_template_meta())
    assert config["name"] == "Class test"
    assert config["questions"] == ["Q1", "Q2", "Q3", "N1"]
    assert config["setColumn"] == "Booklet"
    assert list(config["sets"]) == ["P"]
    # Lean defaults: identity (and name-like) columns; codes only when there is no identity field.
    assert config["studentColumns"] == ["Roll"]
    assert config["marks"]["correct"] == 1 and config["marks"]["wrong"] == 0
    assert default_config(None)["questions"] == []


def test_default_config_names_a_joined_paper_type_set_as_read():
    """A paper type marked once per column (A A, B B ...) reads as one value: the first set is AA, not A."""
    from src.generic.fields import set_values

    meta = _template_meta()
    meta["fields"][3] = {"id": "pt", "kind": "choice", "name": "Paper_Type", "role": "set", "rows": 4, "cols": 2, "axis": "cols",
                         "values": ["A", "B", "C", "D"], "join": {"column": "Paper_Type"}}
    assert set_values(meta["fields"][3]) == ["AA", "BB", "CC", "DD"]
    assert set_values(_template_meta()["fields"][3]) == ["P", "Q"]
    config = default_config(meta)
    assert config["setColumn"] == "Paper_Type"
    assert list(config["sets"]) == ["AA"]


def test_scheme_summary_is_readable():
    config = normalize_config(
        {
            "setColumn": "Set",
            "sections": [{"name": "Maths", "questions": ["Q1"], "marks": {"correct": 4, "wrong": -1},
                          "partial": "proportional", "attemptLimit": 1, "cap": 4}],
            "overrides": {"Q2": {"drop": True}, "Q3": {"bonus": "attempted", "weight": 2}},
            "totals": {"cap": 10, "grace": {"mode": "to_pass", "marks": 2}},
            "grading": {"bands": [{"min": 50, "grade": "P"}]},
            "pass": {"percent": 40, "sectionMin": {"Maths": 30}},
            "ranking": {"method": "fractional", "tieBreak": ["id"], "groupBy": "Class"},
            "percentile": "midrank",
            "errorSheets": "absent",
        },
        _meta("Q1", "Q2", "Q3"),
    )
    lines = dict(scheme_summary(config))
    assert "only the first 1 attempted" in lines["Section Maths (1 Q)"]
    assert "dropped" in lines["Question Q2"]
    assert "weight x2" in lines["Question Q3"]
    assert "up to 2 marks" in lines["Grace"]
    assert "Maths >= 30%" in lines["Pass mark"]
    assert lines["Ranking"].startswith("fractional")
    assert lines["Group ranks by"] == "Class"
    assert "mid-rank" in lines["Percentile"]
    assert "absent" in lines["Unreadable sheets"]
