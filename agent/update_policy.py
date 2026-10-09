"""Per-user update preference and Windows IT policy; no network work here."""

import os
from pathlib import Path

from src.licensing.store import atomic_json, read_json

LAB_MESSAGE = "Updates are managed by your IT team."


def registry_disables_updates() -> bool:
    if os.name != "nt":
        return False
    import winreg

    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, r"Software\CRATOR", 0, winreg.KEY_READ | view) as key:
                    value, kind = winreg.QueryValueEx(key, "DisableUpdates")
                    if kind == winreg.REG_DWORD and value == 1:
                        return True
            except OSError:
                continue
    return False


class UpdatePolicy:
    def __init__(self, path: Path, registry_reader=None):
        self.path = path
        self._registry = registry_reader or registry_disables_updates
        self.disabled = bool((read_json(path) or {}).get("disableUpdates", False))

    def status(self) -> dict:
        policy = bool(self._registry())
        return {"updatesDisabled": self.disabled or policy, "updatePolicyOn": policy, "disableUpdates": self.disabled}

    def save(self, disabled: bool) -> dict:
        if type(disabled) is not bool:
            raise ValueError("Choose whether IT staff manage updates.")
        if self._registry() and not disabled:
            raise ValueError(LAB_MESSAGE)
        atomic_json(self.path, {"disableUpdates": disabled})
        self.disabled = disabled
        return self.status()
