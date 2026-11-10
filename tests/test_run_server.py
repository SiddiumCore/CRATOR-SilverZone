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

    def fake_open(url, timeout):
        calls.append((url, timeout))
        return _Response(payload, status=status)

    monkeypatch.setattr(run_server, "open_loopback", fake_open)

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is expected
    assert calls == [("http://127.0.0.1:5757/health", 0.7)]


def test_existing_agent_probe_rejects_malformed_health_json(monkeypatch):
    monkeypatch.setattr(
        run_server,
        "open_loopback",
        lambda *_args, **_kwargs: _Response(b"not-json"),
    )

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is False


def test_existing_agent_probe_handles_an_unreachable_port(monkeypatch):
    def unavailable(*_args, **_kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(run_server, "open_loopback", unavailable)

    assert run_server.existing_agent_is_running("http://127.0.0.1:5757") is False


def test_smoke_start_does_not_open_a_browser(monkeypatch, tmp_path):
    monkeypatch.setenv("CRATOR_NO_BROWSER", "1")
    monkeypatch.setattr(run_server.sys, "argv", ["CRATOR.exe"])
    monkeypatch.setattr(run_server, "setup_environment", lambda: tmp_path)
    monkeypatch.setattr(run_server, "running_agent", lambda url: {"status": "ok", "appId": APP_ID})
    opened = []
    monkeypatch.setattr(run_server.webbrowser, "open", lambda url: opened.append(url))
    run_server.main()
    assert opened == []


def test_logging_setup_keeps_loggers_made_at_import(monkeypatch, tmp_path):
    # FINDINGS F16: dictConfig switched off uvicorn.error and CRATOR's own "crator" engine log.
    from src.runtime_paths import RuntimePaths

    seen = []
    monkeypatch.setenv("CRATOR_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setattr(run_server.logging.config, "dictConfig", seen.append)
    run_server.setup_environment(paths=RuntimePaths(packaged=False, payload=tmp_path))
    assert seen and seen[0]["disable_existing_loggers"] is False


@pytest.mark.parametrize("ui,no_browser,expected", [
    (True, "1", "UI available at http://127.0.0.1:5757 (browser not opened: CRATOR_NO_BROWSER=1)"),
    (False, "1", "UI not found. Agent API available at http://127.0.0.1:5757"),
    (True, "", "UI available. Opening browser to http://127.0.0.1:5757"),
])
def test_start_log_says_why_no_browser_opened(monkeypatch, tmp_path, caplog, ui, no_browser, expected):
    # FINDINGS F17: with CRATOR_NO_BROWSER=1 the log said "UI not found" although the UI was there.
    monkeypatch.setenv("CRATOR_NO_BROWSER", no_browser)
    monkeypatch.setattr(run_server.sys, "argv", ["CRATOR.exe"])
    monkeypatch.setattr(run_server, "setup_environment", lambda: tmp_path)
    monkeypatch.setattr(run_server, "running_agent", lambda url: None)
    monkeypatch.setattr(run_server, "claim_agent", lambda port: True)
    monkeypatch.setattr(run_server, "is_packaged", lambda: True)
    import agent.update_resources

    monkeypatch.setattr(agent.update_resources, "start_cleanup", lambda root: None)
    monkeypatch.setattr(run_server, "runtime_resource_root", lambda: tmp_path)
    monkeypatch.setattr(run_server, "create_app", lambda: object())
    monkeypatch.setattr(run_server.uvicorn, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(run_server.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: None})())
    monkeypatch.setattr(run_server.AgentConfig, "host", "127.0.0.1", raising=False)
    monkeypatch.setattr(run_server.AgentConfig, "port", 5757, raising=False)
    if ui:
        (tmp_path / "ui").mkdir()
        (tmp_path / "ui/index.html").write_text("<html></html>")
    with caplog.at_level("INFO", logger="agent.run_server"):
        run_server.main()
    assert expected in caplog.text


@pytest.mark.parametrize("port", [18796, 18797])
def test_smoke_port_is_loopback_and_added_to_allowed_origins(monkeypatch, port):
    import runpy
    from pathlib import Path

    monkeypatch.setenv("CRATOR_AGENT_PORT", str(port))
    config = runpy.run_path(str(Path(run_server.__file__).with_name("config.py")))["AgentConfig"]
    assert config.host == "127.0.0.1" and config.port == port
    assert f"http://127.0.0.1:{port}" in config.allowed_origins


@pytest.mark.parametrize("port", [0, 80, 65536])
def test_smoke_port_rejects_out_of_range_values(monkeypatch, port):
    import runpy
    from pathlib import Path

    monkeypatch.setenv("CRATOR_AGENT_PORT", str(port))
    with pytest.raises(ValueError, match="between 1024 and 65535"):
        runpy.run_path(str(Path(run_server.__file__).with_name("config.py")))


def test_loopback_probe_ignores_the_proxy_settings(monkeypatch):
    # Inspection 24 Oct 2026, U1: urllib sent 127.0.0.1 to a configured proxy (the Windows
    # "<local>" bypass covers only names without a dot), so the update helper's health check
    # never succeeded and every in-app update rolled back on PCs behind a proxy.
    import http.server
    import threading
    import urllib.request

    from agent.updater import open_loopback

    class Health(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"status": "ok", "appId": APP_ID}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Health)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        # A proxy that answers nothing (the discard port), like a school proxy that cannot
        # reach this computer's loopback address.
        for name in ("HTTP_PROXY", "http_proxy"):
            monkeypatch.setenv(name, "http://127.0.0.1:9")
        for name in ("NO_PROXY", "no_proxy"):
            monkeypatch.delenv(name, raising=False)
        with pytest.raises(OSError):
            # A fresh default opener reads the proxy settings now, as urlopen does.
            urllib.request.build_opener().open(url + "/health", timeout=2)
        with open_loopback(url + "/health", timeout=2) as response:
            assert json.loads(response.read())["status"] == "ok"
        assert run_server.existing_agent_is_running(url) is True
    finally:
        server.shutdown()
        server.server_close()
