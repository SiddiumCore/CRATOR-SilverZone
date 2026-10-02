import json
import threading
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from src.contact_info import CONTACT_INFO_COLUMNS
from src.contact_merge import merge_omr_and_contact_results, normalized_file_key


def test_partial_checkpoint_keeps_successes_and_blanks_missing(tmp_path, monkeypatch):
    first = tmp_path / "one.jpeg"
    second = tmp_path / "two.jpeg"
    omr_csv = tmp_path / "omr.csv"
    output_csv = tmp_path / "final" / "result.csv"
    checkpoint = tmp_path / "contact.checkpoint.jsonl"
    pd.DataFrame([
        {"FILENM": str(first), "Score": "7", **{column: "old" for column in CONTACT_INFO_COLUMNS}},
        {"FILENM": str(second), "Score": "8", **{column: "old" for column in CONTACT_INFO_COLUMNS}},
    ]).to_csv(omr_csv, index=False)
    checkpoint.write_text(json.dumps({
        "FILENM": str(first),
        "Parent_Name": "A Parent",
        "Mobile_No": "123",
        "Email": "a@example.com",
        "Whatsapp_Username": "a-user",
    }) + "\n", encoding="utf-8")
    monkeypatch.setattr(
        "src.contact_merge.export_csv_to_access",
        lambda _path: SimpleNamespace(ok=False, accdb_path=None, warning_path=None),
    )

    result = merge_omr_and_contact_results(
        omr_csv=omr_csv,
        output_csv=output_csv,
        checkpoint_path=checkpoint,
    )

    final = pd.read_csv(output_csv, dtype=str, keep_default_na=False)
    assert final.loc[0, "Parent_Name"] == "A Parent"
    assert final.loc[1, "Parent_Name"] == ""
    assert final.loc[1, "Mobile_No"] == ""
    assert list(final["Score"]) == ["7", "8"]
    assert result["contacts_matched"] == 1
    assert result["contacts_missing"] == 1


def test_normalized_file_key_resolves_symlink_equivalent_paths(tmp_path):
    real_dir = tmp_path / "private" / "var" / "sheets"
    real_dir.mkdir(parents=True)
    image = real_dir / "Input_1.jpeg"
    image.touch()
    alias = tmp_path / "var"
    try:
        alias.symlink_to(tmp_path / "private" / "var", target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Directory symlinks are unavailable for this Windows account: {exc}")

    assert normalized_file_key(alias / "sheets" / image.name) == normalized_file_key(image)


def test_cancelled_merge_preserves_existing_output(tmp_path, monkeypatch):
    omr_csv = tmp_path / "omr.csv"
    output_csv = tmp_path / "result.csv"
    pd.DataFrame([{"FILENM": str(tmp_path / "sheet.jpeg"), "Score": "7"}]).to_csv(
        omr_csv, index=False
    )
    output_csv.write_text("known-good output\n", encoding="utf-8")
    cancel_event = threading.Event()
    cancel_event.set()
    access_called = False

    def fail_if_called(*_args, **_kwargs):
        nonlocal access_called
        access_called = True
        raise AssertionError("Access export must not start after cancellation")

    monkeypatch.setattr("src.contact_merge.export_csv_to_access", fail_if_called)

    with pytest.raises(InterruptedError, match="cancelled"):
        merge_omr_and_contact_results(
            omr_csv=omr_csv,
            output_csv=output_csv,
            cancel_event=cancel_event,
        )

    assert output_csv.read_text(encoding="utf-8") == "known-good output\n"
    assert access_called is False
    assert not list(tmp_path.glob(".result.csv.*.tmp"))
