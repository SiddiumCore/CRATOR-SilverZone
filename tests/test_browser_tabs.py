"""Browser tabs CRATOR opens by itself (owner, 10 November 2026: "No multiple open browser popups, they keep
opening after cutting, why is pop up happening in background").

One tab when CRATOR is started, once it answers; none for a start by an update (the tab that started the
update reloads itself); a second start while CRATOR starts (a double click) builds no second agent and
opens no second tab; a click on CRATOR while it runs still shows it. No real browser is opened.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

from agent import run_server
from agent.version import APP_ID

REPO = Path(__file__).resolve().parents[1]
# The real lock, taken before tests/conftest.py replaces it for every test (no_real_agent_lock).
REAL_CLAIM_AGENT = run_server.claim_agent


@pytest.fixture()
def start(monkeypatch, tmp_path):
    """run_server.main() with everything but the decisions replaced; returns what it did."""
    did = {"opened": [], "served": 0, "threads": []}
    monkeypatch.delenv("CRATOR_NO_BROWSER", raising=False)
    monkeypatch.setattr(run_server, "setup_environment", lambda: tmp_path)
    monkeypatch.setattr(run_server, "runtime_resource_root", lambda: tmp_path)
    monkeypatch.setattr(run_server, "is_packaged", lambda: True)
    import agent.update_resources

    monkeypatch.setattr(agent.update_resources, "start_cleanup", lambda root: None)
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui/index.html").write_text("<html></html>")

    class App:
        class state:
            browser = {"pending": False, "openedAt": None}

    did["app"] = App
    monkeypatch.setattr(run_server, "create_app", lambda: App)
    monkeypatch.setattr(run_server.uvicorn, "run", lambda *a, **k: did.__setitem__("served", did["served"] + 1))
    monkeypatch.setattr(run_server.webbrowser, "open", lambda url: did["opened"].append(url))
    monkeypatch.setattr(run_server.AgentConfig, "host", "127.0.0.1", raising=False)
    monkeypatch.setattr(run_server.AgentConfig, "port", 5757, raising=False)

    class Thread:
        def __init__(self, target, daemon):
            self.target = target
            did["threads"].append(self)

        def start(self):
            pass

    monkeypatch.setattr(run_server.threading, "Thread", Thread)

    def run(argv=("CRATOR.exe",), *, running=None, claimed=True, answered=None):
        monkeypatch.setattr(run_server.sys, "argv", list(argv))
        monkeypatch.setattr(run_server, "running_agent", lambda url: running)
        monkeypatch.setattr(run_server, "claim_agent", lambda port: claimed)
        monkeypatch.setattr(run_server, "wait_for_agent", lambda url, timeout, pid=None: answered)
        # The running agent's answer to "may this start open a tab" (POST /browser/claim) is tested below.
        monkeypatch.setattr(run_server, "claim_tab", lambda url, health, started_at: run_server.tab_wanted(health, started_at))
        run_server.main()
        return did

    return run


def health(pending=False, opened_at=None):
    return {"status": "ok", "appId": APP_ID, "browser": {"pending": pending, "openedAt": opened_at}}


def test_a_start_opens_one_tab_once_this_agent_answers(start):
    did = start(answered=health())
    assert did["served"] == 1 and did["opened"] == [] and len(did["threads"]) == 1
    assert did["app"].state.browser["pending"] is True  # /health tells a second start a tab is coming
    did["threads"][0].target()  # this agent answered
    assert did["opened"] == ["http://127.0.0.1:5757"]
    assert did["app"].state.browser["pending"] is False and did["app"].state.browser["openedAt"] > 0


def test_no_tab_when_this_agent_never_answers(start, monkeypatch):
    did = start(answered=None)  # lost the port, or did not start: it used to open a tab after 1.5 s anyway
    did["threads"][0].target()
    assert did["opened"] == [] and did["app"].state.browser == {"pending": False, "openedAt": None}


@pytest.mark.parametrize("argv", [
    ["CRATOR.exe", "--updated-from", "2.3.2"],
    ["CRATOR.exe", "--update-rollback"],
    ["CRATOR.exe", "--update-restart"],
])
def test_a_start_by_an_update_opens_no_tab(start, argv, caplog):
    with caplog.at_level("INFO", logger="agent.run_server"):
        did = start(argv)
    assert did["served"] == 1 and did["threads"] == [] and did["opened"] == []
    assert "started by an update; the open tab reloads itself" in caplog.text


def test_a_second_start_while_the_first_starts_builds_nothing_and_opens_no_tab(start):
    did = start(claimed=False, answered=health(pending=True))
    assert did["served"] == 0 and did["opened"] == [] and did["threads"] == []
    did = start(claimed=False, answered=health(opened_at=time.time()))  # the first opened its tab just now
    assert did["served"] == 0 and did["opened"] == []


def test_a_second_start_shows_crator_when_the_first_opened_no_tab(start):
    # The first was started by an update (no tab), or the user closed the tab long ago.
    did = start(claimed=False, answered=health())
    assert did["served"] == 0 and did["opened"] == ["http://127.0.0.1:5757"]


def test_a_click_on_crator_while_it_runs_shows_it_once(start):
    did = start(running=health(opened_at=time.time() - 3600))
    assert did["served"] == 0 and did["opened"] == ["http://127.0.0.1:5757"]


def test_a_double_click_opens_one_tab(start):
    # The second click of a double click finds CRATOR already up and its tab opened a moment ago.
    did = start(running=health(opened_at=time.time() - 2))
    assert did["served"] == 0 and did["opened"] == []
    did = start(running=health(pending=True))
    assert did["opened"] == []


def test_a_start_by_an_update_never_opens_a_tab_on_a_running_crator(start):
    did = start(["CRATOR.exe", "--update-rollback"], running=health(opened_at=time.time() - 3600))
    assert did["opened"] == []


@pytest.mark.parametrize("argv,no_browser,expected", [
    (["CRATOR.exe"], "", True),
    (["CRATOR.exe"], "1", False),
    (["CRATOR.exe", "--updated-from", "2.3.2"], "", False),
    (["CRATOR.exe", "--update-rollback"], "", False),
    (["CRATOR.exe", "--update-restart"], "", False),
])
def test_which_starts_may_open_a_tab(monkeypatch, argv, no_browser, expected):
    monkeypatch.setenv("CRATOR_NO_BROWSER", no_browser)
    assert run_server.opens_browser(argv) is expected


def test_health_says_which_agent_answers_and_its_tab(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    app = create_app()
    with TestClient(app) as client:
        body = client.get("/health").json()
        assert body["pid"] == os.getpid() and body["browser"] == {"pending": False, "openedAt": None}
        app.state.browser.update(pending=True)
        assert client.get("/health").json()["browser"]["pending"] is True


CLAIM = (
    "import sys; sys.path.insert(0, {repo!r}); from agent import run_server; "
    "print(run_server.claim_agent({port}))"
)


def _claim_elsewhere(port: int) -> str:
    """claim_agent in another process (another start of CRATOR), which then ends without letting go."""
    code = CLAIM.format(repo=str(REPO), port=port)
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    return result.stdout.strip().splitlines()[-1]


@pytest.mark.skipif(os.name != "nt", reason="the Windows one-agent mutex")
def test_one_agent_per_port_on_windows():
    import ctypes

    port = 20000 + uuid.uuid4().int % 20000  # never CRATOR's own port
    assert REAL_CLAIM_AGENT(port) is True
    handle = run_server._AGENT_MUTEX[-1]
    try:
        assert _claim_elsewhere(port) == "False"  # another start: the agent is this one
    finally:
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.ReleaseMutex.argtypes = kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.ReleaseMutex(handle)
        kernel32.CloseHandle(handle)
        run_server._AGENT_MUTEX.remove(handle)
    # Free again; and an agent that ended without letting go (a crash) does not block the next one.
    assert _claim_elsewhere(port) == "True"
    assert _claim_elsewhere(port) == "True"


def test_the_running_agent_decides_whether_a_click_opens_a_tab(monkeypatch, tmp_path):
    """Two clicks at the same moment open one tab: the agent answers yes once and counts it as opened."""
    from fastapi.testclient import TestClient

    from agent.app import create_app

    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    origin = {"Origin": "http://127.0.0.1:5757"}
    app = create_app()
    with TestClient(app) as client:
        assert client.post("/browser/claim", headers=origin).json() == {"open": True}
        assert client.post("/browser/claim", headers=origin).json() == {"open": False}  # the double click
        app.state.browser["openedAt"] = time.time() - 3600  # an hour later: a click shows CRATOR again
        assert client.post("/browser/claim", headers=origin).json() == {"open": True}
        app.state.browser.update(pending=True, openedAt=None)  # the agent is opening its own tab
        assert client.post("/browser/claim", headers=origin).json() == {"open": False}
        # A web page elsewhere may not ask (the agent's origin check).
        assert client.post("/browser/claim", headers={"Origin": "http://example.com"}).status_code == 403


def test_a_start_asks_the_running_agent_and_falls_back_to_its_health(monkeypatch):
    import json
    import urllib.error

    asked = []

    class Answer:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, _limit=-1):
            return self.body

    def ask(request, timeout):
        asked.append((request.full_url, request.get_method(), request.get_header("Origin")))
        return Answer(json.dumps({"open": False}).encode())

    monkeypatch.setattr(run_server, "open_loopback", ask)
    url = "http://127.0.0.1:5757"
    assert run_server.claim_tab(url, health(), time.time()) is False
    assert asked == [(url + "/browser/claim", "POST", url)]

    def unreachable(request, timeout):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr(run_server, "open_loopback", unreachable)
    assert run_server.claim_tab(url, health(), time.time()) is True
    assert run_server.claim_tab(url, health(opened_at=time.time()), time.time()) is False
