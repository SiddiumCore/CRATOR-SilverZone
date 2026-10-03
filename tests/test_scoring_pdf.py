"""PDF reports: valid documents, edge cases, lazy matplotlib."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

from src.scoring.engine import evaluate
from src.scoring.report_pdf import write_analysis_pdf, write_student_reports_pdf

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def _dataset(students, questions=30, seed=5, names=None, identical=False):
    rng = np.random.default_rng(seed)
    columns = [f"Q{index + 1}" for index in range(questions)]
    meta = [{"column": column, "kind": "mcq", "options": list("ABCD"), "multi": False} for column in columns]
    key = rng.choice(list("ABCD"), questions)
    ability = rng.normal(size=students)
    sheets = []
    for index in range(students):
        if identical:
            picks = key
        else:
            right = rng.random(questions) < 1 / (1 + np.exp(-(ability[index] - rng.normal(size=questions))))
            picks = np.where(right, key, rng.choice(list("ABCD"), questions))
        values = dict(zip(columns, picks.tolist()))
        values.update({"Roll": f"R{index:04d}", "Name": (names or {}).get(index, f"Student {index}"),
                       "Set": "A"})
        sheets.append({"i": index, "file": f"s{index}.jpg", "rel": f"s{index}.jpg", "status": "ok", "issues": [],
                       "values": values})
    third = questions // 3
    config = {
        "name": "Mid-term examination",
        "sets": {"A": {"answers": dict(zip(columns, key.tolist()))}},
        "sections": [{"name": "Physics", "questions": columns[:third], "marks": {"correct": 4, "wrong": -1}},
                     {"name": "Chemistry", "questions": columns[third:2 * third], "marks": {"correct": 4, "wrong": -1}},
                     {"name": "Mathematics", "questions": columns[2 * third:], "marks": {"correct": 4, "wrong": -1}}],
        "grading": {"bands": [{"min": 75, "grade": "A"}, {"min": 50, "grade": "B"}, {"min": 0, "grade": "C"}]},
        "pass": {"percent": 33},
        "studentColumns": ["Roll", "Name"],
    }
    return evaluate(sheets, config, meta)


def _pages(path):
    document = pdfium.PdfDocument(str(path))
    try:
        return len(document)
    finally:
        document.close()


def _text(path, page=0):
    document = pdfium.PdfDocument(str(path))
    try:
        return document[page].get_textpage().get_text_range()
    finally:
        document.close()


def _assert_pdf(path):
    data = Path(path).read_bytes()
    assert data.startswith(b"%PDF") and data.rstrip().endswith(b"%%EOF")
    assert not list(Path(path).parent.glob("*.tmp-*"))


def test_analysis_pdf_is_a_valid_multi_page_report(tmp_path):
    result = _dataset(120)
    path = write_analysis_pdf(tmp_path / "analysis.pdf", result, {"templateName": "Class test", "evaluatedAt": "1 Oct"})
    _assert_pdf(path)
    pages = _pages(path)
    assert pages >= 6
    cover = _text(path, 0)
    assert "EVALUATION REPORT" in cover and "Mid-term examination" in cover and "Class test" in cover
    assert f"Page 1 of {pages}" in cover
    all_text = " ".join(_text(path, page) for page in range(pages))
    for heading in ("Score distribution", "Results overview", "Section performance", "Merit list",
                    "Questions to review", "Item analysis", "Answer choices by question", "Marking scheme",
                    "Appendix: all results"):
        assert heading in all_text, heading
    shorter = write_analysis_pdf(tmp_path / "short.pdf", result, {}, {"fullResults": False, "optionGrid": False})
    assert _pages(shorter) < pages


def test_student_reports_one_page_each(tmp_path):
    result = _dataset(15)
    path = write_student_reports_pdf(tmp_path / "students.pdf", result, {"templateName": "Class test"})
    _assert_pdf(path)
    assert _pages(path) == 15
    first = _text(path, 0)
    top = min(result["students"], key=lambda student: student["rank"])
    assert "STUDENT REPORT" in first and top["values"]["Name"] in first


def test_zero_students_gives_one_page_no_data_reports(tmp_path):
    result = _dataset(0)
    analysis = write_analysis_pdf(tmp_path / "none.pdf", result, {})
    students = write_student_reports_pdf(tmp_path / "none_students.pdf", result, {})
    assert _pages(analysis) == 1 and "No evaluated answer sheets" in _text(analysis)
    assert _pages(students) == 1 and "No evaluated students" in _text(students)


def test_single_student_and_identical_scores(tmp_path):
    one = write_analysis_pdf(tmp_path / "one.pdf", _dataset(1), {})
    _assert_pdf(one)
    assert "1 student was evaluated" in _text(one)
    same = _dataset(12, identical=True)
    assert same["summary"]["stats"]["sd"] == 0
    path = write_analysis_pdf(tmp_path / "same.pdf", same, {})
    _assert_pdf(path)
    assert "Every student scored" in _text(path)
    assert _pages(write_student_reports_pdf(tmp_path / "same_students.pdf", same, {})) == 12


def test_long_papers_long_names_and_non_latin_text(tmp_path):
    names = {0: "Venkata Subrahmanya Lakshmi Narasimha Swamy Chakravarthy Ramanujan Iyer", 1: "रमेश कुमार",
             2: "张伟", 3: "Zoë Ölçü-Øster"}
    result = _dataset(8, questions=240, names=names)
    analysis = write_analysis_pdf(tmp_path / "long.pdf", result, {})
    _assert_pdf(analysis)
    assert _pages(analysis) >= 8  # 240-row item table and option grid paginate
    students = write_student_reports_pdf(tmp_path / "long_students.pdf", result, {})
    assert _pages(students) == 16  # 240 answers need two pages per student


def test_optional_font_falls_back_when_missing(tmp_path):
    path = write_analysis_pdf(tmp_path / "font.pdf", _dataset(5), {}, {"fontPath": str(tmp_path / "missing.ttf")})
    _assert_pdf(path)


def test_report_modules_import_without_matplotlib():
    code = (
        "import sys; import src.scoring, src.scoring.report_pdf, src.scoring.excel_results, "
        "src.scoring.keys, src.scoring.pipeline; "
        "assert 'matplotlib' not in sys.modules, 'matplotlib imported at module import'"
    )
    completed = subprocess.run([sys.executable, "-c", code], cwd=REPOSITORY_ROOT, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr


def test_chart_rendering_never_loads_pyplot(tmp_path):
    code = (
        "import sys; from tests.test_scoring_pdf import _dataset; "
        "from src.scoring.report_pdf import write_analysis_pdf; "
        f"write_analysis_pdf(r'{tmp_path / 'p.pdf'}', _dataset(30), {{}}); "
        "assert 'matplotlib' in sys.modules; assert 'matplotlib.pyplot' not in sys.modules"
    )
    completed = subprocess.run([sys.executable, "-c", code], cwd=REPOSITORY_ROOT, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
