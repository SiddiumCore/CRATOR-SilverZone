"""Performance guards: evaluation and the analysis report must stay fast."""

from __future__ import annotations

import time

import numpy as np

from src.scoring.engine import evaluate


def _batch(students, questions, seed=0):
    rng = np.random.default_rng(seed)
    columns = [f"Q{index + 1}" for index in range(questions)]
    meta = [{"column": column, "kind": "mcq", "options": list("ABCD"), "multi": False} for column in columns]
    key = rng.choice(list("ABCD"), questions)
    ability = rng.normal(size=(students, 1))
    right = rng.random((students, questions)) < 1 / (1 + np.exp(-(ability - rng.normal(size=questions))))
    responses = np.where(right, key, rng.choice(list("ABCD"), (students, questions)))
    responses = np.where(rng.random((students, questions)) < 0.04, "", responses)
    responses = np.where(rng.random((students, questions)) < 0.01, "AB", responses)
    sheets = [
        {"i": index, "file": f"s{index}.jpg", "rel": f"s{index}.jpg", "status": "ok", "issues": [],
         "values": {**dict(zip(columns, row)), "Roll": str(10000 + index), "Set": "A"}}
        for index, row in enumerate(responses.tolist())
    ]
    half = questions // 2
    config = {
        "setColumn": "Set",
        "sets": {"A": {"answers": dict(zip(columns, key.tolist()))}},
        "sections": [{"name": "One", "questions": columns[:half], "marks": {"correct": 4, "wrong": -1}},
                     {"name": "Two", "questions": columns[half:], "marks": {"correct": 4, "wrong": -1},
                      "attemptLimit": half - 5}],
        "grading": {"bands": [{"min": 60, "grade": "A"}, {"min": 0, "grade": "B"}]},
        "pass": {"percent": 33},
        "ranking": {"tieBreak": ["section:One", "fewerWrong"]},
        "studentColumns": ["Roll"],
    }
    return sheets, config, meta


def test_evaluate_2000_students_100_questions_under_5_seconds():
    sheets, config, meta = _batch(2000, 100)
    start = time.perf_counter()
    result = evaluate(sheets, config, meta)
    elapsed = time.perf_counter() - start
    assert len(result["students"]) == 2000
    assert result["summary"]["reliability"]["alpha"] is not None
    assert elapsed < 5.0, f"evaluate took {elapsed:.2f}s"


def test_analysis_pdf_2000_students_100_questions_under_30_seconds(tmp_path):
    from src.scoring.report_pdf import write_analysis_pdf

    sheets, config, meta = _batch(2000, 100, seed=1)
    result = evaluate(sheets, config, meta)
    start = time.perf_counter()
    write_analysis_pdf(tmp_path / "big.pdf", result, {})
    elapsed = time.perf_counter() - start
    assert elapsed < 30.0, f"analysis PDF took {elapsed:.2f}s"
