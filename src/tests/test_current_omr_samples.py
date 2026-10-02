from pathlib import Path

import cv2

from agent.app import CONTACT_PROGRESS_PATTERN
from src.entry import is_valid_crop
from src.template import Template
from src.utils.parsing import open_config_with_defaults


ROOT = Path(__file__).resolve().parents[2]


def _read_main_template_response(file_name):
    tuning_config = open_config_with_defaults(ROOT / "templates" / "config.json")
    template = Template(ROOT / "templates" / "main" / "template.json", tuning_config)
    image_path = ROOT / "inputs" / file_name
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)

    aligned = template.image_instance_ops.apply_preprocessors(
        image_path, image, template
    )
    response, _, multi_marked, _ = template.image_instance_ops.read_omr_response(
        template, aligned, file_name
    )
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
