"""Atomic per-user storage; only a verified file grants scanning rights."""

import base64
import hashlib
import hmac
import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from .fingerprint import PARTS


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(canonical(value))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path: Path, limit: int = 65536) -> dict | None:
    try:
        if path.stat().st_size > limit:
            return None
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def protect_key(key: str, install: str) -> dict:
    if sys.platform == "win32":
        import win32crypt

        protected = win32crypt.CryptProtectData(key.encode("utf-8"), "CRATOR licence", None, None, None, 1)
        return {"method": "dpapi", "data": base64.b64encode(protected).decode("ascii")}
    if sys.platform == "darwin":
        # The command goes in on standard input: on the command line any process of the user could read the key
        # with ps while it runs (FINDINGS F3). `security` stays the item's owner, so app updates never re-ask.
        subprocess.run(
            ["security", "-i"], input=f"add-generic-password -U -s CRATOR/Licence -a {install} -w {key}\n",
            text=True, check=True, capture_output=True, timeout=10,
        )
        if unprotect_key({"method": "keychain"}, install) != key:  # `security -i` need not fail with a command
            raise OSError("The licence key could not be stored in the Keychain")
        return {"method": "keychain"}
    # Source/test platforms without DPAPI or Keychain use a plain key. These
    # platforms are not supported release targets; this is not encryption.
    return {"method": "plain", "data": key}


def unprotect_key(value: dict, install: str) -> str | None:
    try:
        if value.get("method") == "dpapi" and sys.platform == "win32":
            import win32crypt

            return win32crypt.CryptUnprotectData(base64.b64decode(value["data"], validate=True), None, None, None, 1)[1].decode("utf-8")
        if value.get("method") == "keychain" and sys.platform == "darwin":
            return subprocess.check_output(
                ["security", "find-generic-password", "-s", "CRATOR/Licence", "-a", install, "-w"],
                text=True, stderr=subprocess.DEVNULL, timeout=10,
            ).strip()
        if value.get("method") == "plain" and sys.platform not in ("win32", "darwin"):
            return value.get("data") if isinstance(value.get("data"), str) else None
    except Exception:
        pass  # Unreadable protected data counts as a missing key.
    return None


class LicenceStore:
    def __init__(self, root: Path | None = None):
        from src.generic.library import local_data_dir, user_data_dir

        self.templates = Path(root) / "templates" if root is not None else user_data_dir() / "templates"
        if root is None:
            root = local_data_dir()
        self.folder = Path(root) / "licence"
        self.state_authentic = False

    def read_lease(self) -> dict | None:
        return read_json(self.folder / "lease.json")

    def write_lease(self, envelope: dict) -> None:
        atomic_json(self.folder / "lease.json", envelope)

    def clear_lease(self) -> None:
        (self.folder / "lease.json").unlink(missing_ok=True)

    @staticmethod
    def _hmac(state: dict, fp: dict) -> str:
        material = {"fp": {p: fp.get(p, "") for p in PARTS}, "install": state["installId"]}
        key = hashlib.sha256(b"crator-state-v1|" + canonical(material)).digest()
        return hmac.new(key, canonical({k: v for k, v in state.items() if k != "hmac"}), hashlib.sha256).hexdigest()

    def load_state(self, fp: dict, issued: int = 0, previous: tuple | list = ()) -> dict:
        """The state, authentic when signed with ``fp`` or one of ``previous`` (older fingerprints of this PC:
        a Mac's disk part moved to the Data volume); the next ``write_state`` signs it with ``fp``."""
        # Pending reservations can cover all 10,000 demo scans as small batches.
        state = read_json(self.folder / "state.json", limit=128 * 1024 * 1024) or {}
        try:
            install = str(uuid.UUID(state["installId"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            install = str(uuid.uuid4())
        state["installId"] = install
        authentic = isinstance(state.get("hmac"), str) and any(
            hmac.compare_digest(state["hmac"], self._hmac(state, candidate)) for candidate in (fp, *previous))
        self.state_authentic = authentic and type(state.get("lastSeen")) is int and state["lastSeen"] >= 0
        if not authentic or type(state.get("lastSeen")) is not int or state["lastSeen"] < 0:
            state.pop("terms", None)
            state.pop("pendingTerms", None)
            state["lastSeen"] = issued
            state["pendingSeals"] = []
            for field in ("lastRenewAttempt", "nextRenewAttempt", "renewFailures"):
                state.pop(field, None)
        for field in ("lastRenewAttempt", "nextRenewAttempt", "renewFailures"):
            if field in state and (type(state[field]) is not int or state[field] < 0):
                state.pop(field)
        if not isinstance(state.get("pendingSeals"), list):
            state["pendingSeals"] = []
        state.setdefault("licenceKey", {})
        return state

    def write_state(self, state: dict, fp: dict) -> None:
        value = {k: v for k, v in state.items() if k != "hmac"}
        value["hmac"] = self._hmac(value, fp)
        atomic_json(self.folder / "state.json", value)
