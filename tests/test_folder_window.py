"""One folder window at a time, opened in front (owner, 10 November 2026: "No multiple open browser popups,
they keep opening after cutting, why is pop up happening in background").

The folder endpoints called the window from the event loop: the agent answered nothing while it was open,
and a second Browse click waited to open a second window when the first was closed. No real window is
opened here: PowerShell is replaced by a stand-in that "keeps the window open" until released.
"""

from __future__ import annotations

import os
import subprocess
import threading

import pytest
from fastapi.testclient import TestClient

from agent.folder_window import FOLDER_WINDOW_OPEN, FolderWindowOpen, OneFolderWindow

ORIGIN = {"Origin": "http://127.0.0.1:5757"}


def test_a_second_folder_window_is_refused_while_one_is_open():
    inside, release = threading.Event(), threading.Event()

    def picker(title):
        inside.set()
        release.wait(10)
        return "C:\\Scans"

    one = OneFolderWindow(picker)
    result = {}
    first = threading.Thread(target=lambda: result.setdefault("path", one("Choose")))
    first.start()
    assert inside.wait(5) and one.open
    with pytest.raises(FolderWindowOpen) as refused:
        one("Choose again")
    assert str(refused.value) == FOLDER_WINDOW_OPEN
    release.set()
    first.join(5)
    assert result["path"] == "C:\\Scans" and not one.open
    assert one("Later") == "C:\\Scans"  # free again once closed


def test_a_failed_folder_window_does_not_block_the_next():
    def broken(title):
        raise RuntimeError("PowerShell is required to open the folder picker.")

    one = OneFolderWindow(broken)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="PowerShell"):
            one("Choose")
    assert not one.open


@pytest.fixture()
def window(monkeypatch, tmp_path):
    """PowerShell's folder window, held open until ``window["release"]`` is set."""
    if os.name != "nt":
        pytest.skip("the Windows folder window")
    monkeypatch.setenv("CRATOR_USER_DATA", str(tmp_path / "userdata"))
    monkeypatch.setenv("CRATOR_DISABLE_UPDATER", "1")
    import agent.app

    state = {"opened": threading.Event(), "release": threading.Event(), "windows": 0, "scripts": []}
    real_run = subprocess.run

    def run(args, *rest, **kwargs):
        if isinstance(args, list) and args[:1] == ["powershell.exe"] and "-STA" in args:
            state["windows"] += 1
            state["scripts"].append(args[-1])
            state["opened"].set()
            state["release"].wait(20)
            return subprocess.CompletedProcess(args, 0, stdout="C:\\Scans\n", stderr="")
        return real_run(args, *rest, **kwargs)

    monkeypatch.setattr(agent.app.subprocess, "run", run)
    return state


@pytest.mark.parametrize("path,body", [("/api/pick/folder", {"title": "Choose the folder with scanned sheets"}),
                                       ("/api/runs/open", {"pick": True})])
def test_the_agent_answers_while_the_folder_window_is_open_and_opens_one(window, path, body):
    from agent.app import create_app

    with TestClient(create_app()) as client:
        first = {}
        thread = threading.Thread(target=lambda: first.setdefault("response", client.post(path, json=body, headers=ORIGIN)))
        thread.start()
        try:
            assert window["opened"].wait(10)
            assert client.get("/health").json()["status"] == "ok"  # not frozen while the window is open
            second = client.post("/api/pick/folder", json={"title": "Again"}, headers=ORIGIN)
            assert second.status_code == 409 and second.json()["detail"] == FOLDER_WINDOW_OPEN
            again = client.post("/api/runs/open", json={"pick": True}, headers=ORIGIN)
            assert again.status_code == 409
        finally:
            window["release"].set()
            thread.join(20)
        assert window["windows"] == 1  # one window, never a queued second one
        response = first["response"]
        if path == "/api/pick/folder":
            assert response.status_code == 200 and response.json()["path"] == "C:\\Scans"
        else:  # not a results folder: refused after the window closed
            assert response.status_code == 404
        # Free again once closed.
        window["release"].set()
        assert client.post("/api/pick/folder", json={"title": "Later"}, headers=ORIGIN).status_code == 200


def test_the_folder_window_opens_in_front_of_the_window_clicked_in(window):
    """The script CRATOR runs: an invisible always-on-top owner over the window the user clicked in."""
    from agent.app import WINDOWS_FOLDER_PICKER, create_app

    with TestClient(create_app()) as client:
        window["release"].set()
        assert client.post("/api/pick/folder", json={"title": "Choose"}, headers=ORIGIN).status_code == 200
    script = window["scripts"][0]
    assert script == WINDOWS_FOLDER_PICKER
    for needle in ("WS_EX_TOPMOST", "GetForegroundWindow()", "dialog.Show(owner)", "DestroyWindow(owner)"):
        assert needle in script
    assert "dialog.Show(IntPtr.Zero)" not in script
    # A PowerShell here-string expands $name and backticks: the C# must hold neither.
    csharp = script[script.index('@"'):script.index('"@')]
    assert "$" not in csharp and "`" not in csharp
