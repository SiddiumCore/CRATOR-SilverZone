"""Packaging boundary and writable runtime paths; source behavior stays local."""

import os
import sys
from pathlib import Path


def is_packaged() -> bool:
    return bool(getattr(sys, "frozen", False) or "__compiled__" in globals())


def payload_root() -> Path:
    return Path(sys.executable).resolve().parent if is_packaged() else Path(__file__).resolve().parents[1]


def resource_root() -> Path:
    # Source runs only: a packaged app (Windows or Mac 2.0) reads its own signed payload (FINDINGS F5).
    override = os.environ.get("CRATOR_RESOURCE_ROOT", "").strip()
    if override and not is_packaged():
        return Path(override).expanduser().resolve()
    if not is_packaged():
        return payload_root()
    internal = payload_root() / "CRATOR_Files"
    if internal.is_dir():
        return internal
    bundle = getattr(sys, "_MEIPASS", None)
    return Path(bundle) if bundle else payload_root()


def runner_path() -> Path:
    name = "CRATORRunner.exe" if os.name == "nt" else "CRATORRunner"
    sibling = payload_root() / name
    return sibling if sibling.is_file() else resource_root() / name


class RuntimePaths:
    """Explicit seams let tests use a fake payload without changing sys.frozen."""

    def __init__(self, *, packaged=None, payload=None, resources=None, user_data=None, local_data=None):
        self.packaged = is_packaged() if packaged is None else packaged
        self.payload = Path(payload) if payload is not None else payload_root()
        self.resources = Path(resources) if resources is not None else resource_root()
        self._user_data = Path(user_data) if user_data is not None else None
        if local_data is None:
            local_data = user_data  # Like CRATOR_USER_DATA, a user-data seam covers both folders.
        self._local_data = Path(local_data) if local_data is not None else None

    @property
    def user_data(self) -> Path:
        if self._user_data is None:
            from src.generic.library import user_data_dir

            self._user_data = user_data_dir()
        return self._user_data

    @property
    def local_data(self) -> Path:
        if self._local_data is None:
            from src.generic.library import local_data_dir

            self._local_data = local_data_dir()
        return self._local_data

    @property
    def work_dir(self) -> Path:
        return self.local_data / "agent_work" if self.packaged else Path("./agent_work").resolve()

    @property
    def log_dir(self) -> Path:
        if self.packaged and sys.platform == "darwin":
            override = os.environ.get("CRATOR_LOG_DIR", "").strip()
            return Path(override) if override else Path.home() / "Library/Logs/CRATOR"
        if self.packaged:
            return self.local_data / "logs"
        override = os.environ.get("CRATOR_LOG_DIR", "").strip()
        return Path(override).expanduser().resolve() if override else self.payload / "agent"

    def prepare(self) -> None:
        if self.packaged and sys.platform != "darwin":
            cache = self.local_data / "cache" / "matplotlib"
            cache.mkdir(parents=True, exist_ok=True)
            os.environ["MPLCONFIGDIR"] = str(cache)

    def gemini_settings(self) -> Path:
        if not self.packaged or sys.platform == "darwin":
            return self.resources / "gemini_config.json"
        target = self.user_data / "settings" / "gemini_config.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            return target
        old = self.resources / "gemini_config.json"
        # Read only an installed old payload, never the developer's live config.
        repository = Path(__file__).resolve().parents[1]
        if not is_packaged() and old.resolve() == repository / "gemini_config.json":
            raise ValueError("Settings migration needs an installed payload")
        content = old.read_bytes() if old.is_file() else b'{"gemini_api_key": ""}\n'
        try:
            with target.open("xb") as handle:
                handle.write(content)
        except FileExistsError:
            pass
        return target
