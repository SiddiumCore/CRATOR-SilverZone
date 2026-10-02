from __future__ import annotations

import csv
import threading
from pathlib import Path

from src.tools import access_export


def _write_csv(path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["ID"])
        writer.writerow(["001F04"])


def test_failed_atomic_replace_preserves_existing_database_and_cleans_temp(
    tmp_path, monkeypatch
):
    csv_path = tmp_path / "results.csv"
    accdb_path = tmp_path / "results.accdb"
    _write_csv(csv_path)
    accdb_path.write_bytes(b"known-good database")

    def create_temp_database(**kwargs):
        kwargs["temp_accdb_path"].write_bytes(b"new database")
        return 1

    def fail_replace(source, destination):
        assert Path(source).parent == accdb_path.parent
        assert Path(destination) == accdb_path
        assert Path(source).read_bytes() == b"new database"
        raise OSError("simulated atomic replacement failure")

    monkeypatch.setattr(access_export, "_create_access_database", create_temp_database)
    monkeypatch.setattr(access_export.os, "replace", fail_replace)

    result = access_export.export_csv_to_access(csv_path, accdb_path)

    assert result.ok is False
    assert result.message == "simulated atomic replacement failure"
    assert accdb_path.read_bytes() == b"known-good database"
    assert not list(tmp_path.glob(".results.*.tmp.accdb"))
    assert result.warning_path == tmp_path / "results_ACCESS_EXPORT_WARNING.txt"
    warning = result.warning_path.read_text(encoding="utf-8")
    assert "simulated atomic replacement failure" in warning
    assert f"CSV output: {csv_path}" in warning
    assert f"Expected Access output: {accdb_path}" in warning


def test_cancelled_export_preserves_existing_database_and_cleans_temp(
    tmp_path, monkeypatch
):
    csv_path = tmp_path / "results.csv"
    accdb_path = tmp_path / "results.accdb"
    _write_csv(csv_path)
    accdb_path.write_bytes(b"known-good database")
    cancel_event = threading.Event()

    def create_then_cancel(**kwargs):
        kwargs["temp_accdb_path"].write_bytes(b"incomplete replacement")
        kwargs["cancel_event"].set()
        return 1

    monkeypatch.setattr(access_export, "_create_access_database", create_then_cancel)

    try:
        access_export.export_csv_to_access(
            csv_path,
            accdb_path,
            cancel_event=cancel_event,
        )
    except InterruptedError:
        pass
    else:
        raise AssertionError("cancelled Access export must interrupt finalization")

    assert accdb_path.read_bytes() == b"known-good database"
    assert not list(tmp_path.glob(".results.*.tmp.accdb"))
    assert not (tmp_path / "results_ACCESS_EXPORT_WARNING.txt").exists()
