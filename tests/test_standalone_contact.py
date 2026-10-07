import csv
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.standalone_contact as standalone_contact
from src.contact_info import (
    CONTACT_INFO_COLUMNS,
    GeminiContactExtractor,
    blank_contact_info,
    normalize_contact_info,
)


def test_standalone_contact_creates_ordered_contact_csv_without_omr(
    monkeypatch, tmp_path
):
    root = Path(__file__).resolve().parents[1]
    input_dir = tmp_path / "Previous OMR Sheets"
    output_dir = tmp_path / "contact-output"
    input_dir.mkdir()
    shutil.copy2(root / "inputs" / "Input_2.jpeg", input_dir / "B.jpeg")
    shutil.copy2(root / "inputs" / "Input_1.jpeg", input_dir / "A.jpeg")
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-api-key")

    mocked = normalize_contact_info(
        {
            "parent_name": "Standalone Parent",
            "mobile_no": "0987654321",
            "email": "standalone@example.com",
            "whatsapp_username": "standalone_user",
            "uncertain_fields": [],
        }
    )
    monkeypatch.setattr(
        GeminiContactExtractor,
        "extract_safely",
        lambda _self, _crop: mocked,
    )

    def fake_access_export(csv_path):
        accdb_path = Path(csv_path).with_suffix(".accdb")
        accdb_path.touch()
        return SimpleNamespace(
            ok=True,
            accdb_path=accdb_path,
            warning_path=None,
            message="created",
        )

    monkeypatch.setattr(
        standalone_contact, "export_csv_to_access", fake_access_export
    )

    result = standalone_contact.run_standalone_contact_extraction(
        input_dir=input_dir,
        output_dir=output_dir,
        main_template_path=root / "templates" / "main" / "template.json",
        default_template_path=root / "templates" / "default" / "template.json",
        info_threads=2,
    )

    with Path(result["csv_path"]).open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))

    assert list(rows[0]) == ["FILENM", *CONTACT_INFO_COLUMNS]
    assert [Path(row["FILENM"]).name for row in rows] == ["A.jpeg", "B.jpeg"]
    assert len(rows) == 2
    assert all(
        [row[column] for column in CONTACT_INFO_COLUMNS] == mocked.as_row()
        for row in rows
    )
    assert Path(result["accdb_path"]).exists()


def test_standalone_contact_rejects_output_inside_input(monkeypatch, tmp_path):
    input_dir = tmp_path / "inputs"
    input_dir.mkdir()
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-api-key")

    try:
        standalone_contact.run_standalone_contact_extraction(
            input_dir=input_dir,
            output_dir=input_dir / "output",
            main_template_path=tmp_path / "main.json",
            default_template_path=tmp_path / "default.json",
        )
    except ValueError as exc:
        assert "inside the input directory" in str(exc)
    else:
        raise AssertionError("Expected output-inside-input validation to fail")


def test_standalone_contact_resumes_successes_and_retries_failed_and_missing(
    monkeypatch, tmp_path
):
    input_dir = tmp_path / "Previous Sheets"
    output_dir = tmp_path / "contact-output"
    input_dir.mkdir()
    output_dir.mkdir()
    (input_dir / "B.jpeg").touch()
    (input_dir / "A.jpeg").touch()
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-api-key")
    monkeypatch.setattr(standalone_contact, "SheetTemplate", lambda *_args: object())
    monkeypatch.setattr(
        standalone_contact,
        "_prepare_contact_crop",
        lambda file_path, _main, _default: (file_path.name, "Main"),
    )

    calls = {}

    def fake_extract(_self, crop):
        calls[crop] = calls.get(crop, 0) + 1
        if crop == "B.jpeg" and calls[crop] == 1:
            return blank_contact_info("temporary request failure")
        return normalize_contact_info(
            {
                "parent_name": f"Parent for {crop}",
                "mobile_no": "123",
                "email": "person@example.com",
                "whatsapp_username": "person",
                "uncertain_fields": [],
            }
        )

    monkeypatch.setattr(GeminiContactExtractor, "extract_safely", fake_extract)
    real_write_csv_atomic = standalone_contact._write_csv_atomic
    write_attempts = 0

    def fail_first_csv_write(csv_path, rows):
        nonlocal write_attempts
        write_attempts += 1
        if write_attempts == 1:
            raise OSError("simulated final CSV failure")
        return real_write_csv_atomic(csv_path, rows)

    monkeypatch.setattr(standalone_contact, "_write_csv_atomic", fail_first_csv_write)
    run_args = {
        "input_dir": input_dir,
        "output_dir": output_dir,
        "main_template_path": tmp_path / "main.json",
        "default_template_path": tmp_path / "default.json",
        "info_threads": 2,
        "skip_access_export": True,
    }

    with pytest.raises(OSError, match="simulated final CSV failure"):
        standalone_contact.run_standalone_contact_extraction(**run_args)

    checkpoint_path = output_dir / "Previous Sheets_Contact_Info.checkpoint.jsonl"
    assert checkpoint_path.exists()
    checkpoint_records = [
        json.loads(line)
        for line in checkpoint_path.read_text(encoding="utf-8").splitlines()
    ]
    statuses = {Path(row["FILENM"]).name: row["_status"] for row in checkpoint_records}
    assert statuses == {"A.jpeg": "success", "B.jpeg": "error"}

    # This sheet did not exist during the interrupted run and is therefore also
    # missing from its checkpoint.
    (input_dir / "C.jpeg").touch()
    result = standalone_contact.run_standalone_contact_extraction(**run_args)

    assert calls == {"A.jpeg": 1, "B.jpeg": 2, "C.jpeg": 1}
    with Path(result["csv_path"]).open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert [Path(row["FILENM"]).name for row in rows] == [
        "A.jpeg",
        "B.jpeg",
        "C.jpeg",
    ]
    assert [row["Parent_Name"] for row in rows] == [
        "Parent for A.jpeg",
        "Parent for B.jpeg",
        "Parent for C.jpeg",
    ]
    assert result["failed"] == 0
    assert not checkpoint_path.exists()


def test_checkpoint_preserves_an_explicit_success_with_all_blank_fields(tmp_path):
    image = tmp_path / "blank-form.jpeg"
    image.touch()
    checkpoint_path = tmp_path / "contact.checkpoint.jsonl"
    checkpoint_path.write_text(
        json.dumps(
            {
                "FILENM": str(image),
                **{column: "" for column in CONTACT_INFO_COLUMNS},
                "_status": "success",
                "_error": "",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    completed = standalone_contact._load_checkpoint_successes(
        checkpoint_path, [image]
    )

    assert completed == {
        0: {
            "FILENM": str(image),
            **{column: "" for column in CONTACT_INFO_COLUMNS},
        }
    }
