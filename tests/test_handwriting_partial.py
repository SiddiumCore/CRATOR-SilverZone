"""A handwriting reading stopped part-way keeps what it read (no re-reading, no second Gemini bill)."""

from __future__ import annotations

import json
from pathlib import Path

from src.generic.handwriting import CHECKPOINT_FILE, FINAL_FILE, keep_partial_results, load_checkpoint


def _row(path: str, name: str, error: str = "") -> str:
    return json.dumps({"path": path, "rel": Path(path).name, "values": {"Name": name}, "uncertain": [], "error": error})


def test_rows_read_before_a_stop_are_kept_with_their_checkpoint(tmp_path):
    stage, run = tmp_path / "stage", tmp_path / "out" / ".crator"
    stage.mkdir()
    lines = [
        _row(str(tmp_path / "a.jpg"), "ASHA RAO"),
        _row(str(tmp_path / "b.jpg"), "", error="Gemini request failed with HTTP 503"),
        _row(str(tmp_path / "b.jpg"), "LI WEI"),  # retried: the last attempt wins
        _row(str(tmp_path / "c.jpg"), "", error="Alignment markers not found"),
    ]
    # The worker was stopped while writing a fifth row.
    (stage / CHECKPOINT_FILE).write_text("\n".join(lines) + "\n" + '{"path": "half', encoding="utf-8")

    read, failed = keep_partial_results(stage, run)

    assert (read, failed) == (2, 1)
    rows = [json.loads(line) for line in (run / FINAL_FILE).read_text(encoding="utf-8").splitlines()]
    assert {row["rel"]: row["values"]["Name"] for row in rows} == {"a.jpg": "ASHA RAO", "b.jpg": "LI WEI", "c.jpg": ""}
    # The copied checkpoint resumes exactly where the reading stopped, and a row
    # appended by the next reading starts on its own line.
    done = load_checkpoint(run / CHECKPOINT_FILE)
    assert sorted(Path(row["path"]).name for row in done.values()) == ["a.jpg", "b.jpg"]
    assert (run / CHECKPOINT_FILE).read_bytes().endswith(b"\n")
    assert not (run / (FINAL_FILE + ".tmp")).exists()


def test_nothing_read_keeps_nothing(tmp_path):
    stage, run = tmp_path / "stage", tmp_path / "out" / ".crator"
    stage.mkdir()
    assert keep_partial_results(stage, run) == (0, 0)
    (stage / CHECKPOINT_FILE).write_text('{"path": "half', encoding="utf-8")
    assert keep_partial_results(stage, run) == (0, 0)
    assert not (run / FINAL_FILE).exists() and not (run / CHECKPOINT_FILE).exists()
