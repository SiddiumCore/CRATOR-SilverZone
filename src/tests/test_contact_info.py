import json
import csv
from types import SimpleNamespace
from pathlib import Path

import cv2
import numpy as np

import src.contact_info as contact_info
from src.contact_info import (
    BoundedExecutor,
    CONTACT_INFO_COLUMNS,
    GEMINI_CONTACT_MODEL,
    GeminiContactExtractor,
    crop_contact_region,
    normalize_contact_info,
)
from src.entry import process_files
from src.template import Template
from src.utils.file import Paths, setup_dirs_for_paths, setup_outputs_for_template
from src.utils.parsing import open_config_with_defaults


def test_normalize_contact_info_preserves_string_values():
    result = normalize_contact_info(
        {
            "parent_name": "  Asha   Rao ",
            "mobile_no": " 09876 543210 ",
            "email": " asha@example.com ",
            "whatsapp_username": "@asha_rao",
            "uncertain_fields": ["email", "unknown", 123],
        }
    )

    assert result.as_row() == [
        "Asha Rao",
        "09876 543210",
        "asha@example.com",
        "@asha_rao",
    ]
    assert result.uncertain_fields == ("email",)
    assert result.status == "success"


def test_printed_at_symbol_is_not_treated_as_username():
    result = normalize_contact_info(
        {
            "parent_name": "",
            "mobile_no": "",
            "email": "",
            "whatsapp_username": "@",
            "uncertain_fields": [],
        }
    )
    assert result.values["Whatsapp_Username"] == ""


def test_crop_contact_region_uses_normalized_template_coordinates():
    image = np.arange(50 * 100, dtype=np.uint8).reshape((50, 100))
    template = SimpleNamespace(
        page_dimensions=[200, 100],
        info_extraction={
            "region": {"x": 20, "y": 30, "width": 120, "height": 40}
        },
    )

    crop = crop_contact_region(image, template)

    assert crop.shape == (40, 120)
    assert crop.size > 0


def test_main_template_markers_align_the_current_sheet_and_include_contact_band():
    root = Path(__file__).resolve().parents[2]
    tuning_config = open_config_with_defaults(root / "templates" / "config.json")
    template = Template(root / "templates" / "main" / "template.json", tuning_config)
    image_path = root / "inputs" / "Input_1.jpeg"
    image = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)

    aligned = template.image_instance_ops.apply_preprocessors(
        image_path, image, template
    )
    crop = crop_contact_region(aligned, template)

    assert aligned is not None
    assert crop.shape == (210, 1210)
    assert crop.mean() > 100


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return self._body


def test_gemini_request_uses_stable_model_header_key_and_structured_json(monkeypatch):
    captured = {}
    response_object = {
        "parent_name": "Parent",
        "mobile_no": "+919876543210",
        "email": "p@example.com",
        "whatsapp_username": "parent_user",
        "uncertain_fields": [],
    }

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["headers"] = dict(request.header_items())
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return _FakeResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": json.dumps(response_object)}]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr(contact_info, "urlopen", fake_urlopen)
    extractor = GeminiContactExtractor("test-secret-api-key", timeout_seconds=9)
    crop = np.full((80, 400), 255, dtype=np.uint8)

    result = extractor.extract(crop)

    assert result.as_row() == [
        "Parent",
        "+919876543210",
        "p@example.com",
        "parent_user",
    ]
    assert GEMINI_CONTACT_MODEL in captured["url"]
    assert "test-secret-api-key" not in captured["url"]
    assert captured["headers"]["X-goog-api-key"] == "test-secret-api-key"
    assert captured["payload"]["generationConfig"]["responseMimeType"] == "application/json"
    assert captured["payload"]["generationConfig"]["responseJsonSchema"]["required"]


def test_extract_safely_returns_all_blank_columns_on_failure(monkeypatch):
    def fail_urlopen(*_args, **_kwargs):
        raise TimeoutError("offline")

    monkeypatch.setattr(contact_info, "urlopen", fail_urlopen)
    monkeypatch.setattr(contact_info.time, "sleep", lambda _seconds: None)
    extractor = GeminiContactExtractor("test-secret-api-key", max_retries=1)

    result = extractor.extract_safely(np.full((10, 10), 255, dtype=np.uint8))

    assert result.as_row() == [""] * len(CONTACT_INFO_COLUMNS)
    assert result.status == "error"
    assert "key" not in result.error.lower()


def test_bounded_executor_futures_keep_their_own_sheet_result():
    executor = BoundedExecutor(max_workers=3, max_pending=6)
    try:
        futures = {
            name: executor.submit(lambda value=name: value)
            for name in ("sheet-c", "sheet-a", "sheet-b")
        }
        assert {name: future.result() for name, future in futures.items()} == {
            "sheet-c": "sheet-c",
            "sheet-a": "sheet-a",
            "sheet-b": "sheet-b",
        }
    finally:
        executor.shutdown()


def test_process_files_appends_mocked_contact_values_to_the_correct_row(
    monkeypatch, tmp_path
):
    root = Path(__file__).resolve().parents[2]
    tuning_config = open_config_with_defaults(root / "templates" / "config.json")
    template = Template(root / "templates" / "default" / "template.json", tuning_config)
    paths = Paths(tmp_path)
    setup_dirs_for_paths(paths)
    outputs = setup_outputs_for_template(paths, template)
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-api-key")
    mocked = normalize_contact_info(
        {
            "parent_name": "Correct Parent",
            "mobile_no": "0123456789",
            "email": "correct@example.com",
            "whatsapp_username": "correct_user",
            "uncertain_fields": [],
        }
    )
    monkeypatch.setattr(
        GeminiContactExtractor, "extract_safely", lambda _self, _crop: mocked
    )

    process_files(
        [root / "inputs" / "Input_1.jpeg"],
        template,
        tuning_config,
        evaluation_config=None,
        outputs_namespace=outputs,
        num_threads=2,
        template_default=None,
        template_label="Default",
        extract_contact_info=True,
        info_threads=3,
    )

    with open(outputs.files_obj["Results"], newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert [rows[0][column] for column in CONTACT_INFO_COLUMNS] == mocked.as_row()
