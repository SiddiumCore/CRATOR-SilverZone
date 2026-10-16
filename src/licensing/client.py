"""Small, TLS-verified JSON client. No student data is accepted here."""

import json
import platform
import sys
import urllib.error
import urllib.request

from agent.version import APP_VERSION
from src.build_info import BUILD_ID

from .config import api_base
from .messages import message

SERVER_ERRORS = {
    "bad_request", "key_format", "key_not_found", "key_paused", "key_revoked",
    "key_expired", "no_seats", "release_first", "no_moves_left", "not_activated", "not_allowed",
    "demo_used_on_pc", "demo_busy", "demo_ended", "no_scans_left", "count_too_large",
    "ticket_not_found", "ticket_mismatch", "seal_mismatch", "rate_limited",
    "payload_too_large", "server_error",
}


class LicenceError(Exception):
    def __init__(self, code: str, retry_after: int | None = None, details: dict | None = None):
        self.code = code
        self.retryAfter = retry_after
        self.details = details or {}
        super().__init__(message(code.removeprefix("licence_"), self.details.get("updatesUntil")))


class OfflineError(LicenceError):
    def __init__(self):
        super().__init__("offline")


def app_info() -> dict:
    return {"version": APP_VERSION, "build": BUILD_ID, "platform": "mac-arm64" if sys.platform == "darwin" else "win-x64"}


def os_info() -> dict:
    if sys.platform == "darwin":
        # macOS: platform.version() is the ~100-character Darwin kernel banner, longer than the 40 characters
        # the licence server accepts (every activation failed); send the macOS version and build instead.
        import subprocess

        try:
            build = subprocess.run(["/usr/bin/sw_vers", "-buildVersion"], capture_output=True, text=True,
                                   timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            build = ""
        return {"name": "macos", "version": (platform.mac_ver()[0] or platform.release())[:40],
                "build": (build or platform.release())[:40]}
    return {"name": "windows", "version": platform.release(), "build": platform.version()}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # Never forward a customer's key to a redirect target.


class LicenceClient:
    def post(self, route: str, body: dict) -> dict:
        base = api_base()
        if not base:
            raise LicenceError("not_connected")
        if route == "telemetry":
            from .usage import wire_bytes

            data = wire_bytes(body)
        else:
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        request = urllib.request.Request(
            base.rstrip("/") + "/v1/" + route,
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": f"CRATOR/{APP_VERSION}"},
            method="POST",
        )
        try:
            with urllib.request.build_opener(_NoRedirect).open(request, timeout=10) as response:
                raw = response.read(65537)
                if len(raw) > 65536:
                    raise LicenceError("server_error")
                value = json.loads(raw)
                if not isinstance(value, dict):
                    raise LicenceError("server_error")
                return value
        except urllib.error.HTTPError as error:
            try:
                data = json.loads(error.read(65536))
                code = data.get("error", "server_error")
                if not isinstance(code, str) or code not in SERVER_ERRORS:
                    code = "server_error"
                retry = data.get("retryAfter")
                details = {k: data[k] for k in ("movesLeft", "seats", "scansLeft") if type(data.get(k)) is int and data[k] >= 0}
            except (ValueError, AttributeError):
                code, retry, details = "server_error", None, {}
            raise LicenceError(code, retry if type(retry) is int else None, details) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise OfflineError() from None
        except (ValueError, UnicodeError):
            raise LicenceError("server_error") from None
