"""One folder window at a time (owner, 10 November 2026: "No multiple open browser popups, they keep opening
after cutting, why is pop up happening in background").

Every Browse click used to start its own folder window. It takes a few seconds to appear and, opened by
the agent in the background, Windows could put it behind the browser: the user clicked again, and closing
one window showed the next. Now a second request while one is open is refused (409) instead of opening
another, and the window opens in front (``agent.app.pick_folder_with_windows_dialog``).
"""

from __future__ import annotations

import threading
from typing import Callable

FOLDER_WINDOW_OPEN = "The folder window is already open. Choose a folder there, or close it first."


class FolderWindowOpen(RuntimeError):
    """A folder window is already open; no second one is started."""


class OneFolderWindow:
    """Runs a folder picker only while no other one is open."""

    def __init__(self, picker: Callable[[str], str]):
        self._picker = picker
        self._lock = threading.Lock()

    @property
    def open(self) -> bool:
        return self._lock.locked()

    def __call__(self, title: str) -> str:
        if not self._lock.acquire(blocking=False):
            raise FolderWindowOpen(FOLDER_WINDOW_OPEN)
        try:
            return self._picker(title)
        finally:
            self._lock.release()
