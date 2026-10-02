import json
import urllib.error

import pytest

from agent import run_server
from agent.version import APP_ID


class _Response:
    def __init__(self, payload, status=200):
        self.status = status
        self._body = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload).encode("utf-8")
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, _limit=-1):
        return self._body


@pytest.mark.parametrize(
    ("payload", "status", "expected"),
    [
        ({"status": "ok", "appId": APP_ID}, 200, True),
        ({"status": "ok", "appId": "another-local-app"}, 200, False),
        ({"status": "starting", "appId": APP_ID}, 200, False),
        ([{"status": "ok", "appId": APP_ID}], 200, False),
        ({"status": "ok", "appId": APP_ID}, 503, False),
    ],
)
def test_existing_agent_probe_requires_a_healthy_crator_identity(
    monkeypatch, payload, status, expected
):
    calls = []

    def fake_urlopen(url, timeout):
        calls.append((url, timeout))
        return _Response(payload, status=status)

    monkeypatch.setattr(run_server.urllib.request, "urlopen", fake_urlopen)

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is expected
    assert calls == [("http://127.0.0.1:5757/health", 0.7)]


def test_existing_agent_probe_rejects_malformed_health_json(monkeypatch):
    monkeypatch.setattr(
        run_server.urllib.request,
        "urlopen",
        lambda *_args, **_kwargs: _Response(b"not-json"),
    )

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is False


def test_existing_agent_probe_handles_an_unreachable_port(monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(run_server.urllib.request, "urlopen", unavailable)

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is False
