from pathlib import Path

from fastapi.testclient import TestClient

from agent.app import (
    RECENT_LOG_MAX_LINES,
    bounded_labeled_log_lines,
    create_app,
    read_recent_text_lines,
)
from agent.config import AgentConfig


def test_recent_text_lines_returns_only_the_requested_tail(tmp_path):
    log_path = tmp_path / "run.log"
    log_path.write_bytes(
        b"first\nsecond\nthird\ninvalid-\xff\nfifth\n"
    )

    lines = read_recent_text_lines(log_path, 3)

    assert lines == ["third", "invalid-\ufffd", "fifth"]


def test_recent_text_lines_handles_missing_and_empty_files(tmp_path):
    assert read_recent_text_lines(tmp_path / "missing.log", 20) == []

    empty_path = tmp_path / "empty.log"
    empty_path.write_text("", encoding="utf-8")
    assert read_recent_text_lines(empty_path, 20) == []


def test_recent_text_lines_clamps_large_requests(tmp_path):
    log_path = tmp_path / "run.log"
    log_path.write_text(
        "\n".join(f"line-{index}" for index in range(RECENT_LOG_MAX_LINES + 25)),
        encoding="utf-8",
    )

    lines = read_recent_text_lines(log_path, RECENT_LOG_MAX_LINES + 500)

    assert len(lines) == RECENT_LOG_MAX_LINES
    assert lines[0] == "line-25"
    assert lines[-1] == f"line-{RECENT_LOG_MAX_LINES + 24}"


def test_bounded_labeled_lines_shares_the_limit_across_sources():
    lines = bounded_labeled_log_lines(
        [
            ("OMR", [f"omr-{index}" for index in range(8)]),
            ("Gemini", ["gemini-1", "gemini-2"]),
            ("JPG", ["jpg-1"]),
        ],
        5,
    )

    assert lines == [
        "[OMR] omr-6",
        "[OMR] omr-7",
        "[Gemini] gemini-1",
        "[Gemini] gemini-2",
        "[JPG] jpg-1",
    ]


def test_recent_logs_endpoint_returns_a_bounded_labeled_snapshot(monkeypatch, tmp_path):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        working_dir = Path(client.get(f"/session/{session_id}").json()["workingDir"])
        (working_dir / "run.log").write_text(
            "\n".join(f"omr-{index}" for index in range(8)),
            encoding="utf-8",
        )
        (working_dir / "contact_run.log").write_text(
            "\n".join(f"gemini-{index}" for index in range(8)),
            encoding="utf-8",
        )

        response = client.get(f"/session/{session_id}/logs/tail?limit=6")
        missing = client.get("/session/not-a-session/logs/tail?limit=6")

    assert response.status_code == 200
    assert response.json() == {
        "lines": [
            "[OMR] omr-5",
            "[OMR] omr-6",
            "[OMR] omr-7",
            "[Handwriting] gemini-5",
            "[Handwriting] gemini-6",
            "[Handwriting] gemini-7",
        ],
        "limit": 6,
    }
    assert missing.status_code == 404


def test_recent_logs_endpoint_never_exceeds_the_twenty_line_contract(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(AgentConfig, "base_work_dir", tmp_path / "work")

    with TestClient(create_app()) as client:
        session_id = client.post("/session").json()["sessionId"]
        working_dir = Path(client.get(f"/session/{session_id}").json()["workingDir"])
        (working_dir / "run.log").write_text(
            "\n".join(f"omr-{index}" for index in range(50)),
            encoding="utf-8",
        )

        response = client.get(f"/session/{session_id}/logs/tail?limit=500")

    assert response.status_code == 200
    assert response.json()["limit"] == 20
    assert len(response.json()["lines"]) == 20
