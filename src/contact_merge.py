"""Atomically combine independently produced OMR and Gemini contact results."""

from __future__ import annotations

import csv
import json
import os
import threading
import unicodedata
import uuid
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

from src.contact_info import CONTACT_INFO_COLUMNS
from src.tools.access_export import export_csv_to_access


def normalized_file_key(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    # macOS exposes some temporary and system paths through equivalent aliases
    # (notably /var and /private/var).  The independent OMR and Gemini processes
    # can therefore spell the same sheet differently.  Resolve filesystem links
    # before comparing while retaining the platform's normal case semantics.
    resolved = os.path.realpath(os.path.abspath(raw))
    return unicodedata.normalize("NFC", os.path.normcase(os.path.normpath(resolved)))


def _read_contact_rows(
    contact_csv: Path | None,
    checkpoint_path: Path | None,
) -> list[dict[str, str]]:
    if contact_csv and contact_csv.exists():
        with contact_csv.open("r", newline="", encoding="utf-8-sig") as handle:
            return [
                {key: str(value or "") for key, value in row.items()}
                for row in csv.DictReader(handle)
            ]
    rows: list[dict[str, str]] = []
    if checkpoint_path and checkpoint_path.exists():
        for line in checkpoint_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                rows.append({key: str(item or "") for key, item in value.items()})
    return rows


def _unique_contact_map(rows: Iterable[dict[str, str]]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        key = normalized_file_key(row.get("FILENM", ""))
        if not key:
            continue
        if key in result:
            raise ValueError(f"Duplicate Gemini FILENM encountered: {row.get('FILENM', '')}")
        result[key] = row
    return result


def merge_omr_and_contact_results(
    *,
    omr_csv: Path | str,
    output_csv: Path | str,
    contact_csv: Path | str | None = None,
    checkpoint_path: Path | str | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    def raise_if_cancelled() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("Combined result finalization was cancelled")

    raise_if_cancelled()
    omr_csv = Path(omr_csv).resolve()
    output_csv = Path(output_csv).resolve()
    contact_path = Path(contact_csv).resolve() if contact_csv else None
    checkpoint = Path(checkpoint_path).resolve() if checkpoint_path else None
    frame = pd.read_csv(omr_csv, dtype=str, keep_default_na=False)
    if "FILENM" not in frame.columns:
        raise ValueError("OMR CSV has no FILENM column")
    for column in CONTACT_INFO_COLUMNS:
        if column not in frame.columns:
            frame[column] = ""

    contact_rows = _read_contact_rows(contact_path, checkpoint)
    raise_if_cancelled()
    contact_map = _unique_contact_map(contact_rows)
    matched = 0
    for index, file_name in frame["FILENM"].items():
        contact = contact_map.get(normalized_file_key(file_name))
        if not contact:
            for column in CONTACT_INFO_COLUMNS:
                frame.at[index, column] = ""
            continue
        if any(str(contact.get(column, "")).strip() for column in CONTACT_INFO_COLUMNS):
            matched += 1
        for column in CONTACT_INFO_COLUMNS:
            frame.at[index, column] = contact.get(column, "")

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_csv.with_name(f".{output_csv.name}.{uuid.uuid4().hex}.tmp")
    try:
        raise_if_cancelled()
        frame.to_csv(temporary, index=False)
        raise_if_cancelled()
        os.replace(temporary, output_csv)
    finally:
        temporary.unlink(missing_ok=True)

    raise_if_cancelled()
    access_result = (
        export_csv_to_access(output_csv, cancel_event=cancel_event)
        if cancel_event is not None
        else export_csv_to_access(output_csv)
    )
    raise_if_cancelled()
    return {
        "csv_path": output_csv,
        "accdb_path": access_result.accdb_path if access_result.ok else None,
        "warning_path": access_result.warning_path,
        "rows": len(frame),
        "contacts_matched": matched,
        "contacts_missing": max(0, len(frame) - matched),
        "contact_rows_available": len(contact_rows),
    }
