"""One thread-safe licence manager per application, shared by all its routes."""

import json
import re
import secrets
import subprocess
import threading
import time
from pathlib import Path

from src.build_info import licensing_enforced

from .client import LicenceClient, LicenceError, app_info, os_info
from .clock import DAY, effective_now, observe_signed_time
from .config import api_base, site_base
from .envelope import LicenceVerificationError, b64url, verify
from .fingerprint import PARTS, fingerprint, matches
from .key_format import normalize_key
from .store import LicenceStore, canonical, protect_key, unprotect_key

ALL_FEATURES = {"evaluateAny": True, "exportTemplates": True, "watermark": False, "ai": True}


def checked_lease(envelope: dict) -> dict:
    data = verify(envelope)
    for field in ("issued", "expires", "serverTime", "seats"):
        if type(data.get(field)) is not int or data[field] < 0:
            raise LicenceVerificationError("bad_payload")
    for field in ("validUntil", "updatesUntil"):
        if data.get(field) is not None and (type(data[field]) is not int or data[field] < 0):
            raise LicenceVerificationError("bad_payload")
    for field in ("seatsUsed", "movesLeft"):
        if data.get(field) is not None and (type(data[field]) is not int or data[field] < 0):
            raise LicenceVerificationError("bad_payload")
    if data.get("type") not in ("demo", "paid") or data.get("status") not in ("active", "paused", "revoked"):
        raise LicenceVerificationError("bad_payload")
    if any(not isinstance(data.get(f), str) or not data[f] for f in ("keyId", "pcId", "install")) or data["seats"] < 1:
        raise LicenceVerificationError("bad_payload")
    fp = data.get("fp")
    if not isinstance(fp, dict) or any(not isinstance(fp.get(p), str) or (fp[p] and not re.fullmatch("[0-9a-f]{32}", fp[p])) for p in PARTS) or not any(fp.values()):
        raise LicenceVerificationError("bad_payload")
    if not isinstance(data.get("features"), dict) or not isinstance(data.get("licensee"), str) or type(data.get("offline")) is not bool:
        raise LicenceVerificationError("bad_payload")
    if any(type(data["features"].get(f)) is not bool for f in ALL_FEATURES):
        raise LicenceVerificationError("bad_payload")
    if data["expires"] < data["issued"]:
        raise LicenceVerificationError("bad_payload")
    if data["type"] == "demo":
        demo = data.get("demo")
        if not isinstance(demo, dict) or any(type(demo.get(f)) is not int or demo[f] < 0 for f in ("endsAt", "scansLeft")) or type(demo.get("vm")) is not bool:
            raise LicenceVerificationError("bad_payload")
    return data


class LicenceManager:
    def __init__(self, root: Path | None = None, *, enforced: bool | None = None, now=time.time, collect=fingerprint):
        self.enforced = licensing_enforced() if enforced is None else enforced
        self._lock = threading.RLock()
        self._operation = threading.Lock()
        self._initialise_lock = threading.Lock()
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._now, self._collect = now, collect
        self._store = LicenceStore(root) if self.enforced else None
        self._raw = self._store.read_lease() if self._store else None
        self._lease = None
        self._bad = False
        self._clock_untrusted = False
        self._state = None
        self._fp = None
        self._key = None
        self._client = LicenceClient()
        self._saved_at = 0
        self._last_attempt = None
        self._next_attempt = 0
        self._failures = 0
        self._network_offline = False
        if not self.enforced:
            self._ready.set()

    def start(self) -> None:
        if not self.enforced:
            return
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._background, name="crator-licence", daemon=True)
                self._thread.start()

    def close(self) -> None:
        self._stop.set()

    def load_local(self) -> None:
        """Runner's synchronous local check. This never makes a network call."""
        if not self.enforced or self._ready.is_set():
            return
        with self._initialise_lock:
            if self._ready.is_set():
                return
            try:
                self._fp = self._collect()
                if self._raw:
                    try:
                        self._lease = checked_lease(self._raw)
                    except LicenceVerificationError:
                        self._bad = True
                issued = self._lease["issued"] if self._lease else 0
                self._state = self._store.load_state(self._fp["fp"], issued)
                self._clock_untrusted = bool(self._lease) and (not self._store.state_authentic or bool(self._state.get("clockUntrusted")))
                if self._clock_untrusted:
                    self._state["clockUntrusted"] = True
                self._key = unprotect_key(self._state.get("licenceKey", {}), self._state["installId"])
                self._last_attempt = self._state.get("lastRenewAttempt")
                self._next_attempt = self._state.get("nextRenewAttempt", 0)
                self._failures = self._state.get("renewFailures", 0)
                if self._lease:
                    self._state["lastSeen"] = max(self._state["lastSeen"], self._lease["serverTime"])
                self._save_clock(force=True)
            except Exception:
                # Native identifiers or corrupt files must never take down CRATOR.
                self._bad = True
                self._lease = None
            finally:
                self._ready.set()

    def _background(self) -> None:
        self.load_local()
        while not self._stop.is_set():
            if self.renewal_needed():
                try:
                    self.refresh(automatic=True)
                except LicenceError:
                    pass
            self._stop.wait(60)

    def _save_clock(self, force=False) -> None:
        if self._state is None or self._fp is None:
            return
        now = int(self._now())
        if force or now - self._saved_at >= 60:
            self._state["lastSeen"] = max(now, self._state["lastSeen"])
            self._store.write_state(self._state, self._fp["fp"])
            self._saved_at = now

    def _reason(self, lease: dict, last_seen: int | None = None) -> str | None:
        now, clock_reason = effective_now(int(self._now()), self._state["lastSeen"] if last_seen is None else last_seen, lease["issued"])
        if lease["status"] != "active":
            return lease["status"]
        if not matches(lease["fp"], self._fp["fp"]):
            return "wrong_pc"
        if clock_reason:
            return clock_reason
        if last_seen is None and self._clock_untrusted:
            return "bad_lease"
        if lease["type"] == "demo":
            if now >= lease["demo"]["endsAt"]:
                return "demo_ended"
            if lease["demo"]["scansLeft"] <= 0:
                return "demo_used_up"
        if now >= lease["expires"] or (lease.get("validUntil") is not None and now >= lease["validUntil"]):
            return "expired"
        return None

    def status(self) -> dict:
        with self._lock:
            data = {"state": "dev", "reason": None, "enforced": self.enforced, "type": None, "licensee": None, "keyHint": None, "seats": None, "offline": False, "leaseExpires": None, "renewDue": None, "validUntil": None, "updatesUntil": None, "demo": None, "features": dict(ALL_FEATURES), "installId": None, "checkedAt": int(self._now()), "movesLeft": None, "pcsUsed": None, "siteBase": site_base()}
            if not self.enforced:
                return data
            if not self._ready.is_set():
                return {**data, "state": "checking", "reason": "checking", "features": {}}
            try:
                self._save_clock()
            except OSError:
                pass  # The current signed rights still work on a read-only disk.
            data.update(installId=self._state["installId"] if self._state else None, keyHint=self._key[-5:] if self._key else None)
            if self._lease is None:
                return {**data, "state": "readonly" if self._bad else "unlicensed", "reason": "bad_lease" if self._bad else ("not_connected" if not api_base() else None), "features": {}}
            lease = self._lease
            reason = self._reason(lease)
            data.update({k: lease.get(k) for k in ("type", "licensee", "seats", "offline", "validUntil", "updatesUntil", "demo", "features")})
            data.update(pcsUsed=lease.get("seatsUsed"), movesLeft=lease.get("movesLeft"))
            data.update(state="readonly" if reason else ("demo" if lease["type"] == "demo" else "licensed"), reason=reason, leaseExpires=lease["expires"], renewDue=None if lease["offline"] else lease["issued"] + 23 * DAY)
            return data

    def can_scan(self) -> tuple[bool, str | None]:
        status = self.status()
        return status["state"] in ("dev", "demo", "licensed"), status["reason"] or ("unlicensed" if status["state"] == "unlicensed" else None)

    def features(self) -> dict:
        return dict(self.status()["features"])

    def _ensure_ready(self) -> None:
        if not self.enforced:
            raise LicenceError("disabled")
        self.start()
        if not self._ready.wait(10) or self._state is None or self._fp is None:
            raise LicenceError("checking")

    def _common(self, key: str, online=True) -> dict:
        value = {"key": key, "install": self._state["installId"], "fp": self._fp["fp"]}
        if online:
            value.update(vm=self._fp["vm"], app=app_info(), os=os_info())
        return value

    def _accept(self, envelope: dict, key: str | None = None, *, imported=False, renewing=False) -> None:
        try:
            lease = checked_lease(envelope)
        except LicenceVerificationError:
            raise LicenceError("bad_lease") from None
        with self._lock:
            if not matches(lease["fp"], self._fp["fp"]):
                raise LicenceError("wrong_pc")
            if renewing and (self._lease is None or lease["keyId"] != self._lease["keyId"]):
                raise LicenceError("bad_lease")
            if imported and self._lease and (lease["issued"] < self._lease["issued"] or (self._clock_untrusted and lease["issued"] == self._lease["issued"])):
                # A replayed older file cannot erase the newer signed clock
                # anchor, even for another key. Untrusted state also needs a
                # newer file; fresh server responses can correct signed time.
                raise LicenceError("expired" if lease["expires"] <= self._lease["issued"] else "bad_lease")
            state = dict(self._state)
            observe_signed_time(state, lease)
            state.pop("clockUntrusted", None)
            reason = self._reason(lease, state["lastSeen"])
            # Wrong-PC data never replaces a usable file. Signed renewals may
            # pause/revoke rights; imported files must be currently usable.
            if reason == "wrong_pc" or (imported and reason):
                raise LicenceError(reason)
            if key is not None:
                try:
                    state["licenceKey"] = protect_key(key, state["installId"])
                except Exception:
                    raise LicenceError("server_error") from None
            elif self._lease is None or lease["keyId"] != self._lease["keyId"]:
                state["licenceKey"] = {}
            try:
                self._store.write_state(state, self._fp["fp"])
                self._store.write_lease(envelope)
            except (OSError, subprocess.SubprocessError):
                raise LicenceError("server_error") from None
            self._state, self._raw, self._lease = state, envelope, lease
            self._key = key if key is not None else unprotect_key(state["licenceKey"], state["installId"])
            self._bad = False
            self._clock_untrusted = False
            self._network_offline = False
            self._saved_at = int(self._now())

    def activate(self, key: str, move=False) -> dict:
        if not self.enforced:
            return self.status()
        try:
            key = normalize_key(key)
        except ValueError:
            raise LicenceError("key_format") from None
        if not api_base():
            raise LicenceError("not_connected")
        self._ensure_ready()
        with self._operation:
            response = self._client.post("activate", {**self._common(key), "move": move})
            self._accept(response.get("lease"), key)
            self._last_attempt = int(self._now())
            self._next_attempt = self._failures = 0
            return self.status()

    def deactivate(self) -> dict:
        if not self.enforced:
            return self.status()
        self._ensure_ready()
        with self._operation:
            if not self._key:
                raise LicenceError("not_activated")
            response = self._client.post("deactivate", self._common(self._key, online=False))
            if response.get("ok") is not True:
                raise LicenceError("server_error")
            with self._lock:
                self._store.clear_lease()
                self._state["licenceKey"] = {}
                self._store.write_state(self._state, self._fp["fp"])
                self._raw = self._lease = self._key = None
                self._bad = False
            return {**self.status(), "movesLeft": response.get("movesLeft")}

    def renewal_needed(self) -> bool:
        with self._lock:
            if not self.enforced or not self._ready.is_set() or not self._lease or self._lease["offline"] or not self._key:
                return False
            now = int(self._now())
            effective, _ = effective_now(now, self._state["lastSeen"], self._lease["issued"])
            # Untrusted local state blocks scanning until a fresh signed answer: ask now, not a day later.
            due = self._clock_untrusted or effective >= self._lease["issued"] + DAY
            return due and now >= self._next_attempt and (self._last_attempt is None or now >= self._last_attempt + 3600)

    def refresh(self, *, automatic=False) -> dict:
        if not self.enforced:
            return self.status()
        self._ensure_ready()
        with self._operation:
            if automatic and not self.renewal_needed():
                return self.status()
            if self._lease and self._lease["offline"]:
                return self.status()
            if not self._key:
                raise LicenceError("not_activated")
            self._last_attempt = int(self._now())
            self._next_attempt = self._last_attempt + 3600
            self._remember_renewal()
            try:
                response = self._client.post("renew", self._common(self._key))
                self._accept(response.get("lease"), renewing=True)
            except LicenceError as error:
                self._failures += 1
                self._network_offline = error.code == "offline"
                self._next_attempt = self._last_attempt + max(3600, min(DAY, 3600 * 2 ** min(5, self._failures - 1)), error.retryAfter or 0)
                self._remember_renewal()
                raise
            self._failures = 0
            self._next_attempt = self._last_attempt + 3600
            self._remember_renewal()
            return self.status()

    def _remember_renewal(self) -> None:
        with self._lock:
            self._state.update(lastRenewAttempt=self._last_attempt, nextRenewAttempt=self._next_attempt, renewFailures=self._failures)
            try:
                self._store.write_state(self._state, self._fp["fp"])
            except OSError:
                pass  # In-memory backoff still protects a read-only installation.

    def load_licence_file(self, content: bytes) -> dict:
        if not self.enforced:
            return self.status()
        if len(content) > 65536:
            raise LicenceError("payload_too_large")
        self._ensure_ready()
        try:
            data = json.loads(content)
        except (ValueError, UnicodeError):
            raise LicenceError("bad_lease") from None
        with self._operation:
            self._accept(data.get("lease", data) if isinstance(data, dict) else data, imported=True)
        return self.status()

    def offline_request(self, key: str | None = None) -> dict:
        if not self.enforced:
            return {"available": False, "url": None}
        self._ensure_ready()
        site = site_base()
        if not site:
            return {"available": False, "url": None}
        try:
            key = normalize_key(key if key is not None else self._key)
        except ValueError:
            raise LicenceError("key_format") from None
        payload = {"key": key, "fp": self._fp["fp"], "install": self._state["installId"], "nonce": secrets.token_urlsafe(24), "app": app_info()}
        return {"available": True, "url": site.rstrip("/") + "/activate#" + b64url(canonical(payload))}
