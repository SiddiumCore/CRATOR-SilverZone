"""Before processing into a folder that holds results, the Process screen says what it holds and offers a new
folder beside it (owner, 1 November 2026: two bundles processed into one folder replaced the first one's files)."""

from __future__ import annotations

from pathlib import Path

from src.generic.run_folders import next_free_folder
from tests.test_results_round3 import ORIGIN, _seed_run, client  # noqa: F401  (fixture)


def test_the_next_free_folder_beside_one(tmp_path):
    (tmp_path / "Exam").mkdir()
    assert next_free_folder(tmp_path / "Exam") == tmp_path / "Exam (2)"
    (tmp_path / "Exam (2)").mkdir()
    (tmp_path / "Exam (3)").write_text("a file of that name", encoding="utf-8")
    assert next_free_folder(tmp_path / "Exam") == tmp_path / "Exam (4)"


def test_peek_says_what_the_folder_holds_and_suggests_a_new_one(client, tmp_path):
    out = _seed_run(tmp_path, zones=())
    answer = client.get("/api/runs/peek", params={"dir": str(out)}).json()
    assert answer["exists"] is True and answer["sheets"] == 6
    assert Path(answer["inputDir"]) == tmp_path / "in" and answer["created"] == "2026-10-04T08:00:00+00:00"
    assert answer["templateName"] == "Seed" and Path(answer["suggestion"]) == out.parent / f"{out.name} (2)"
    assert answer["corrected"] == 0 and answer["verified"] == 0 and answer["graded"] is False


def test_peek_on_a_folder_without_results(client, tmp_path):
    (tmp_path / "empty").mkdir()
    assert client.get("/api/runs/peek", params={"dir": str(tmp_path / "empty")}).json() == {"exists": False}
    assert client.get("/api/runs/peek", params={"dir": "relative/path"}).json() == {"exists": False}
