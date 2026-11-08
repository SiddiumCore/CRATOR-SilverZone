from pathlib import Path

import cv2

from agent.app import CONTACT_PROGRESS_PATTERN
from src.engine import SheetTemplate, load_settings
from src.generic.crop_check import is_valid_crop


ROOT = Path(__file__).resolve().parents[1]


def _read_main_template_response(file_name):
    tuning_config = load_settings(ROOT / "templates" / "config.json")
    template = SheetTemplate(ROOT / "templates" / "main" / "template.json", tuning_config)
    image_path = ROOT / "inputs" / file_name
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)

    aligned = template.straighten(image, image_path).page
    response, multi_marked = template.read(aligned)
    answers = {key: value for key, value in response.items() if key.startswith("F")}
    return aligned, answers, multi_marked


def test_current_marker_samples_keep_the_main_template_crop():
    for file_name in ("Input_1.jpeg", "Input_2.jpeg"):
        aligned, _, _ = _read_main_template_response(file_name)
        assert aligned is not None
        assert is_valid_crop(aligned)


def test_input_1_records_thin_marks_without_changing_normal_fills():
    _, answers, multi_marked = _read_main_template_response("Input_1.jpeg")

    assert len(answers) == 50
    assert all(answers.values())
    assert not multi_marked
    assert {
        "F025": answers["F025"],
        "F026": answers["F026"],
        "F027": answers["F027"],
        "F028": answers["F028"],
        "F029": answers["F029"],
        "F031": answers["F031"],
        "F032": answers["F032"],
        "F037": answers["F037"],
    } == {
        "F025": "A",
        "F026": "C",
        "F027": "B",
        "F028": "C",
        "F029": "B",
        "F031": "B",
        "F032": "C",
        "F037": "B",
    }


def test_input_2_records_cross_hash_and_light_loop_marks():
    _, answers, multi_marked = _read_main_template_response("Input_2.jpeg")
    expected_values = (
        "DDCCBBAADD"
        "AAAAAAAAAA"
        "ABCDABCDAB"
        "BBBBBCCCCC"
        "CCCCCCCCCC"
    )
    expected = {
        f"F{question:03d}": value
        for question, value in enumerate(expected_values, start=1)
    }

    assert answers == expected
    assert not multi_marked


def test_contact_progress_parser_accepts_plain_and_rich_wrapped_events():
    plain = (
        "CRATOR_CONTACT_PROGRESS processed=2 total=2 failed=0 "
        "status=success file=Input_1.jpeg"
    )
    wrapped = (
        "CRATOR_CONTACT_PROGRESS processed=1 total=2        entry.py:618\n"
        "                    failed=0 status=success file=Input_2.jpeg"
    )

    assert CONTACT_PROGRESS_PATTERN.search(plain).groups() == (
        "2",
        "2",
        "0",
        "success",
        "Input_1.jpeg",
    )
    assert CONTACT_PROGRESS_PATTERN.search(wrapped).groups() == (
        "1",
        "2",
        "0",
        "success",
        "Input_2.jpeg",
    )


def test_the_command_without_a_template_reads_like_the_app(tmp_path):
    """main.py without --template uses the app's default (built-in olympiad template)
    template: every value the earlier legacy command wrote, barcode codes included."""
    import csv
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "main.py", "-i", str(ROOT / "inputs"), "-o", str(tmp_path / "out"), "-t", "1"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    with open(tmp_path / "out" / "out.csv", encoding="utf-8-sig", newline="") as handle:
        rows = {row["File"]: row for row in csv.DictReader(handle)}
    assert sorted(rows) == ["Input_1.jpeg", "Input_2.jpeg"]
    first, second = rows["Input_1.jpeg"], rows["Input_2.jpeg"]
    assert (first["Subject S Code"], first["Paper Type"], first["Class S No"]) == ("S93400", "00AA", "001F04")
    assert (second["Subject S Code"], second["Paper Type"], second["Class S No"]) == ("", "", "")
    assert first["Status"] == second["Status"] == "OK"
    # Input_2 questions 11-19 hold a lone cross: the answer (owner, 4 November 2026), no flag (7 November 2026).
    assert [second[f"F{question:03d}"] for question in range(11, 20)] == ["A"] * 9
    assert first["Error"] == second["Error"] == "0"  # in-house edition (ADR-039)
    assert all(first[f"F{question:03d}"] for question in range(1, 51))
    # Last, the handwriting still flagged (in-house, owner 8 November 2026): no other column moves.
    assert list(first)[-10:] == ["Parent_Name", "Mobile_No", "Email", "Whatsapp_Username", "Error", "Status", "Review Notes", "Folder", "File Path", "Handwriting To Check"]
    assert first["Handwriting To Check"] == second["Handwriting To Check"] == ""
