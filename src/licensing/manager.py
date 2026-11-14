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
from .update_entitlement import installed_update_reason

ALL_FEATURES = {"evaluateAny": True, "exportTemplates": True, "watermark": False, "ai": True}
PERMANENT_SEAL_ERRORS = {
    "not_allowed", "ticket_not_found", "ticket_mismatch", "seal_mismatch", "key_revoked", "key_not_found",
}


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
    if (
        not isinstance(fp, dict)
        or any(not isinstance(fp.get(p), str) or (fp[p] and not re.fullmatch("[0-9a-f]{32}", fp[p])) for p in PARTS)
        or not any(fp.values())
    ):
        raise LicenceVerificationError("bad_payload")
    if not isinstance(data.get("features"), dict) or not isinstance(data.get("licensee"), str) or type(data.get("offline")) is not bool:
        raise LicenceVerificationError("bad_payload")
    if any(type(data["features"].get(f)) is not bool for f in ALL_FEATURES):
        raise LicenceVerificationError("bad_payload")
    if data["expires"] < data["issued"]:
        raise LicenceVerificationError("bad_payload")
    if data["type"] == "demo":
        demo = data.get("demo")
        if (
            not isinstance(demo, dict)
            or any(type(demo.get(f)) is not int or demo[f] < 0 for f in ("endsAt", "scansLeft"))
            or type(demo.get("vm")) is not bool
        ):
            raise LicenceVerificationError("bad_payload")
    blocked = data.get("blockedVersions", [])
    if not isinstance(blocked, list) or len(blocked) > 256 or any(
        not isinstance(version, str) or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version)
        for version in blocked
    ):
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
        self._wake = threading.Event()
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
        self.usage = None
        self.integrity = None
        self._usage_started = time.perf_counter()
        self._usage_state = None
        self._usage_start_recorded = False
        self._usage_startup_ms = None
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
        self._wake.set()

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
                # A state signed with a previous fingerprint is re-signed by _save_clock below.
                self._state = self._store.load_state(self._fp["fp"], issued, self._fp.get("previous", ()))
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
            from .runtime import configure

            configure(self)
            self._convert_templates()

    def _background(self) -> None:
        self.load_local()
        self._usage_startup_ms = (time.perf_counter() - self._usage_started) * 1000
        self._record_usage_start()
        self.retry_pending_seals(force=True)
        while not self._stop.is_set():
            self.retry_pending_seals()
            if self.renewal_needed():
                try:
                    self.refresh(automatic=True)
                except LicenceError:
                    pass
            if self.usage and self.statistics_enabled():
                try:
                    from .computer import peak_memory_mb

                    self.usage.measure("health.peakMemoryMb", peak_memory_mb())
                    if self._network_offline:
                        last = self._lease["serverTime"]
                        self.usage.measure("health.daysOffline", max(0, (int(self._now()) - last) // DAY))
                    else:
                        self.usage.send(self._client, self._state["installId"])
                except Exception:
                    pass  # Optional statistics never stop licence renewal.
            self._wake.wait(60)
            self._wake.clear()

    def _record_usage_start(self):
        if self.usage and self.statistics_enabled() and not self._usage_start_recorded:
            self.usage.count("use.appStarts")
            self.usage.measure("health.startupMs", self._usage_startup_ms or 0)
            self._usage_start_recorded = True

    def _save_clock(self, force=False) -> None:
        if self._state is None or self._fp is None:
            return
        now = int(self._now())
        if force or now - self._saved_at >= 60:
            self._state["lastSeen"] = max(now, self._state["lastSeen"])
            self._store.write_state(self._state, self._fp["fp"])
            self._saved_at = now

    def _reason(self, lease: dict, last_seen: int | None = None) -> str | None:
        if lease["status"] != "active":
            return lease["status"]
        if not matches(lease["fp"], self._fp["fp"]):
            return "wrong_pc"
        pc_clock = int(self._now())
        # Undated paid grants tolerate a reset clock or missing clock anchor,
        # but older short grants must still respect their own signed expiry.
        if lease["type"] == "paid" and lease.get("validUntil") is None:
            return "expired" if pc_clock >= lease["expires"] else None
        now, clock_reason = effective_now(pc_clock, self._state["lastSeen"] if last_seen is None else last_seen, lease["issued"])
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
            data = {
                "state": "dev", "reason": None, "enforced": self.enforced, "type": None,
                "licensee": None, "keyHint": None, "seats": None, "offline": False,
                "leaseExpires": None, "renewDue": None, "validUntil": None, "updatesUntil": None,
                "demo": None, "features": dict(ALL_FEATURES), "installId": None,
                "checkedAt": int(self._now()), "movesLeft": None, "pcsUsed": None, "siteBase": site_base(),
            }
            if not self.enforced:
                return data
            if self.integrity is not None:
                data["integrity"] = self.integrity.state
                if self.integrity.state == "tampered":
                    return {**data, "state": "readonly", "reason": "tampered", "features": {}}
            if not self._ready.is_set():
                return {**data, "state": "checking", "reason": "checking", "features": {}}
            try:
                self._save_clock()
            except OSError:
                pass  # The current signed rights still work on a read-only disk.
            data.update(installId=self._state["installId"] if self._state else None, keyHint=self._key[-5:] if self._key else None)
            if self._lease is None:
                return {
                    **data, "state": "readonly" if self._bad else "unlicensed",
                    "reason": "bad_lease" if self._bad else ("not_connected" if not api_base() else None),
                    "features": {},
                }
            lease = self._lease
            reason = self._reason(lease) or installed_update_reason(lease)
            data.update({
                k: lease.get(k)
                for k in ("type", "licensee", "seats", "offline", "validUntil", "updatesUntil", "demo", "features")
            })
            data.update(pcsUsed=lease.get("seatsUsed"), movesLeft=lease.get("movesLeft"))
            from .legal import needs_acceptance

            data.update(termsRequired=needs_acceptance(self._state), statistics=self.statistics_enabled(),
                        institution=(self._state.get("terms") or {}).get("institution", ""))
            data["blockedVersions"] = list(lease.get("blockedVersions", []))
            data.update(
                state="readonly" if reason else ("demo" if lease["type"] == "demo" else "licensed"),
                reason=reason, leaseExpires=lease["expires"],
                renewDue=None if lease["type"] == "paid" or lease["offline"] else lease["issued"] + 23 * DAY,
            )
            balance = self._state.get("demoBalance") or {}
            if lease["type"] == "demo" and balance.get("keyId") == lease["keyId"] and balance.get("pcId") == lease["pcId"]:
                data["demo"] = {**lease["demo"], "scansLeft": balance["scansLeft"]}
                # A later ticket can reflect a refund received by another
                # process, even when this cached lease still says zero.
                reason = self._reason({**lease, "demo": data["demo"]})
                data.update(state="readonly" if reason else "demo", reason=reason)
            usage_state = "tampered" if data["reason"] == "bad_lease" else data["state"]
            if self.usage and usage_state != self._usage_state:
                self.usage.count("health.licenceStateChanges." + usage_state)
                self._usage_state = usage_state
            return data

    def can_scan(self) -> tuple[bool, str | None]:
        if self.integrity is not None:
            self.integrity.require_ok()
        status = self.status()
        if self.enforced and status.get("termsRequired") and status["state"] in ("demo", "licensed"):
            return False, "terms_required"
        return (
            status["state"] in ("dev", "demo", "licensed"),
            status["reason"] or ("unlicensed" if status["state"] == "unlicensed" else None),
        )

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
            if self._state.get("pendingTerms"):
                value["terms"] = self._state["pendingTerms"]
        return value

    def _accept(self, envelope: dict, key: str | None = None, *, imported=False, renewing=False, terms=None) -> None:
        try:
            lease = checked_lease(envelope)
        except LicenceVerificationError:
            raise LicenceError("bad_lease") from None
        with self._lock:
            if not matches(lease["fp"], self._fp["fp"]):
                raise LicenceError("wrong_pc")
            if renewing and (self._lease is None or lease["keyId"] != self._lease["keyId"] or lease["pcId"] != self._lease["pcId"]):
                raise LicenceError("bad_lease")
            if imported and self._lease and (
                lease["issued"] < self._lease["issued"]
                or (self._clock_untrusted and lease["issued"] == self._lease["issued"])
            ):
                # A replayed older file cannot erase the newer signed clock
                # anchor, even for another key. Untrusted state also needs a
                # newer file; fresh server responses can correct signed time.
                raise LicenceError("expired" if lease["expires"] <= self._lease["issued"] else "bad_lease")
            state = dict(self._state)
            if terms is not None and (not renewing or state.get("pendingTerms") in (None, terms)):
                state["terms"] = terms
                state.pop("pendingTerms", None)
            state.pop("demoBalance", None)
            was_licensed = self._lease is not None and self._lease["type"] == "paid" and self._reason(self._lease) is None
            if lease["type"] == "demo" or not was_licensed:
                state.pop("templatesConverted", None)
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
            from .runtime import configure

            configure(self)
            self._convert_templates()
            self._record_usage_start()

    def _convert_templates(self):
        if self.status()["state"] != "licensed" or self._state.get("templatesConverted"):
            return
        from src.engine.template_documents import registered_codec
        from .template_conversion import convert_templates

        if convert_templates(self._store.templates, registered_codec()):
            self._state["templatesConverted"] = True
            self._store.write_state(self._state, self._fp["fp"])

    def batch_context(self):
        """Existing demo work remains usable after its days/scans run out."""
        self.load_local()
        with self._lock:
            lease = self._lease
            reason = self.status()["reason"]
            if lease is None or reason not in (None, "demo_ended", "demo_used_up", "expired"):
                raise LicenceError("licence_" + (reason or "unlicensed"))
            if lease["type"] == "paid" and reason:
                raise LicenceError("licence_" + reason)
            now, _ = effective_now(int(self._now()), self._state["lastSeen"], lease["issued"])
            return lease, self._fp["fp"], now

    def demo_ticket(self, count: int, run_id: str) -> dict | None:
        if not self.enforced or self.status()["type"] != "demo":
            return None
        self._ensure_ready()
        with self._operation:
            lease, fp, now = self.batch_context()
            if not self._key:
                raise LicenceError("not_activated")
            try:
                response = self._client.post("demo/ticket", {**self._common(self._key, online=False), "runId": run_id, "count": count})
            except LicenceError as error:
                if error.code in ("offline", "not_connected"):
                    raise LicenceError("demo_offline") from None
                if error.code in ("no_scans_left", "count_too_large"):
                    remaining = error.details.get("scansLeft", self.status()["demo"]["scansLeft"])
                    raise LicenceError("demo_not_enough", details={"count": count, "scansLeft": remaining}) from None
                raise
            from .demo import checked_ticket

            envelope = response.get("ticket")
            try:
                ticket = checked_ticket(envelope, lease, fp, now, run_id=run_id)
                if ticket["granted"] != count or type(ticket.get("scansLeft")) is not int or ticket["scansLeft"] < 0:
                    raise LicenceError("demo_ticket_invalid")
            except LicenceError:
                # The server has already reserved the scans: give them back, and say so when
                # the only problem is this PC's clock (inspection Lc2, 24 Oct 2026).
                if self._return_unused_ticket(envelope, lease, fp, run_id, count):
                    raise LicenceError("demo_clock_ahead") from None
                raise
            with self._lock:
                observe_signed_time(self._state, ticket)
                self._state["demoBalance"] = {"keyId": lease["keyId"], "pcId": lease["pcId"], "scansLeft": ticket["scansLeft"]}
                self._state.setdefault("preparedDemo", {})[ticket["ticketId"]] = {
                    "lease": self._raw, "credential": protect_key(self._key, self._state["installId"]),
                    "install": self._state["installId"], "fp": fp,
                }
                self._store.write_state(self._state, fp)
            return envelope

    def _return_unused_ticket(self, envelope, lease, fp, run_id: str, count: int) -> bool:
        """Queue a seal with nothing used for a ticket this PC received but will not use.

        The server reserved ``granted`` scans when it issued the ticket and returns
        ``granted - used`` when the ticket is sealed; an unsealed ticket is never refunded.
        Only a ticket signed by the server for this PC and run is sealed. Returns True when
        the ticket is valid apart from its time, which means this PC's clock is ahead of the
        server's (a ticket is valid for six hours from the server time it carries).
        """
        from .demo import checked_ticket, sheet_digest

        try:
            ticket = checked_ticket(envelope, lease, fp, 0, run_id=run_id, allow_expired=True)
        except LicenceError:
            return False  # not a ticket for this run: nothing was reserved for it here
        try:
            saved = {
                "install": self._state["installId"], "fp": fp, "ticketId": ticket["ticketId"], "runId": run_id,
                "used": 0, "digest": sheet_digest([]), "output": "", "lease": self._raw,
                "credential": protect_key(self._key, self._state["installId"]), "nextAttempt": 0, "failures": 0,
            }
            with self._lock:
                pending = self._state.setdefault("pendingSeals", [])
                if not any(item.get("ticketId") == ticket["ticketId"] for item in pending):
                    pending.append(saved)
                    self._store.write_state(self._state, fp)
            self.start()
            self._wake.set()
        except (OSError, KeyError, ValueError, TypeError):
            return False
        return ticket["granted"] == count and type(ticket.get("scansLeft")) is int and ticket["scansLeft"] >= 0

    def finish_demo(self, output_dir: Path, envelope: dict):
        """Persist the request before returning; contacting the server is background work."""
        from .demo import checked_ticket, sheet_digest, sheet_records
        from .store import atomic_json, read_json

        from .envelope import verify

        identity = verify(envelope, "ticket")
        prepared = self._state.get("preparedDemo", {}).get(identity["ticketId"])
        if prepared is None:
            raise LicenceError("demo_ticket_invalid")
        lease, fp = checked_lease(prepared["lease"]), self._fp["fp"]
        now, _ = effective_now(int(self._now()), self._state["lastSeen"], lease["issued"])
        ticket = checked_ticket(envelope, lease, fp, now, allow_expired=True)
        output = Path(output_dir).resolve()
        record = output / ".crator"
        staging = output / ".crator.new"
        summary = read_json(staging / "run.json") or {}
        if (summary.get("demo") or {}).get("runId") == ticket["runId"]:
            journal = staging / "sheets.jsonl"
            if journal.is_file():
                data = journal.read_bytes()
                if data and not data.endswith(b"\n"):
                    # A terminated writer can leave half of its final record.
                    journal.write_bytes(data[:data.rfind(b"\n") + 1])
            from src.generic.run_folders import swap_record

            # Retried while a reader holds a file of the old record open (inspection E3); under the files lock and
            # run.json's lock, in that order, as every record swap (review R4-7, batch_lock).
            swap_record(output, staging, record, output / ".crator.prev")
        summary = read_json(record / "run.json") or {}
        is_this_run = (summary.get("demo") or {}).get("runId") == ticket["runId"]
        records = sheet_records(record) if is_this_run else []
        if is_this_run:
            counts = {"total": len(records), "ok": 0, "review": 0, "error": 0}
            for row in records:
                counts[row.get("status", "error")] = counts.get(row.get("status", "error"), 0) + 1
            if summary.get("counts") != counts:
                from src.generic.runstore import summary_lock

                with summary_lock(output):  # every writer of run.json (ADR-056 C11)
                    summary = read_json(record / "run.json") or {}
                    summary["counts"] = counts
                    atomic_json(record / "run.json", summary)
        digest = sheet_digest(records)
        if len(records) > ticket["granted"]:
            raise LicenceError("demo_batch_invalid")
        saved = {
            "install": prepared["install"], "fp": prepared["fp"], "ticketId": ticket["ticketId"],
            "runId": ticket["runId"], "used": len(records), "digest": digest,
        }
        saved.update(output=str(output), lease=prepared["lease"], credential=prepared["credential"], nextAttempt=0, failures=0)
        with self._lock:
            pending = self._state.setdefault("pendingSeals", [])
            if not any(item.get("ticketId") == ticket["ticketId"] for item in pending):
                pending.append(saved)
                self._store.write_state(self._state, fp)
            if is_this_run:
                atomic_json(record / "seal.pending.json", {"runId": ticket["runId"], "ticketId": ticket["ticketId"]})
        self.start()
        self._wake.set()

    def retry_pending_seals(self, *, force=False):
        if not self.enforced or not self._ready.is_set() or self._state is None:
            return
        from .store import atomic_json, read_json

        with self._operation:
            for pending in list(self._state.get("pendingSeals", [])):
                if not force and int(self._now()) < pending.get("nextAttempt", 0):
                    continue
                try:
                    lease = checked_lease(pending["lease"])
                    if not matches(lease["fp"], self._fp["fp"]):
                        raise LicenceError("wrong_pc")
                    key = unprotect_key(pending["credential"], pending["install"])
                    if not key:
                        raise LicenceError("not_activated")
                    body = {k: pending[k] for k in ("install", "fp", "ticketId", "runId", "used", "digest")}
                    response = self._client.post("demo/seal", {**body, "key": key})
                    # Validate the signed answer against the persisted request, even if
                    # the folder has been moved/edited or a newer run replaced it.
                    from .envelope import verify

                    seal = verify(response.get("seal"), "seal")
                    if any(seal.get(k) != v for k, v in {
                        "pcId": lease["pcId"], "keyId": lease["keyId"],
                        **{k: body[k] for k in ("ticketId", "runId", "used", "digest")},
                    }.items()):
                        raise LicenceError("demo_batch_invalid")
                    if type(seal.get("serverTime")) is not int:
                        raise LicenceError("demo_batch_invalid")
                    record = Path(pending["output"]) / ".crator"
                    summary = read_json(record / "run.json") or {}
                    if (summary.get("demo") or {}).get("runId") == pending["runId"]:
                        atomic_json(record / "seal.json", response["seal"])
                        (record / "seal.pending.json").unlink(missing_ok=True)
                    with self._lock:
                        observe_signed_time(self._state, seal)
                        self._state["pendingSeals"].remove(pending)
                        self._state.get("preparedDemo", {}).pop(pending["ticketId"], None)
                        self._store.write_state(self._state, self._fp["fp"])
                    # Get the authoritative balance, including returned unused scans.
                    if self._key == key and self._lease and self._lease["type"] == "demo":
                        renewal_body = self._common(key)
                        renewal = self._client.post("renew", renewal_body)
                        self._accept(renewal.get("lease"), renewing=True, terms=renewal_body.get("terms"))
                except (LicenceError, LicenceVerificationError, OSError, KeyError, ValueError, TypeError) as error:
                    with self._lock:
                        if pending not in self._state["pendingSeals"]:
                            continue  # the seal was saved; only the balance refresh failed
                        if isinstance(error, LicenceError) and error.code in PERMANENT_SEAL_ERRORS:
                            record = Path(pending["output"]) / ".crator"
                            summary = read_json(record / "run.json") or {}
                            demo = summary.get("demo") or {}
                            if isinstance(demo, dict) and all(
                                demo.get(field) == pending[field] for field in ("runId", "ticketId")
                            ):
                                try:
                                    atomic_json(record / "seal.failed.json", {
                                        "runId": pending["runId"], "ticketId": pending["ticketId"], "code": error.code,
                                    })
                                    (record / "seal.pending.json").unlink(missing_ok=True)
                                except OSError:
                                    pass  # a read-only/moved folder must not keep retrying a permanent refusal
                            self._state["pendingSeals"].remove(pending)
                            self._state.get("preparedDemo", {}).pop(pending["ticketId"], None)
                            try:
                                self._store.write_state(self._state, self._fp["fp"])
                            except OSError:
                                pass
                            continue
                        pending["failures"] = pending.get("failures", 0) + 1
                        pending["nextAttempt"] = int(self._now()) + min(DAY, 60 * 2 ** min(10, pending["failures"] - 1))
                        try:
                            self._store.write_state(self._state, self._fp["fp"])
                        except OSError:
                            pass

    def start_demo(self, terms=None, contact=None) -> dict:
        if not self.enforced:
            return self.status()
        if not api_base():
            raise LicenceError("not_connected")
        from .contact import checked_contact
        from .legal import current_terms

        terms = current_terms(terms)
        contact = checked_contact(contact)
        self._ensure_ready()
        with self._operation:
            body = {**self._common(""), "terms": terms, "contact": contact}
            body.pop("key")
            response = self._client.post("demo/start", body)
            try:
                key = normalize_key(response.get("key"))
            except (ValueError, TypeError):
                raise LicenceError("server_error") from None
            self._accept(response.get("lease"), key, terms=terms)
            self._last_attempt = int(self._now())
            self._next_attempt = self._failures = 0
            return self.status()

    def activate(self, key: str, move=False, terms=None) -> dict:
        if not self.enforced:
            return self.status()
        try:
            key = normalize_key(key)
        except ValueError:
            raise LicenceError("key_format") from None
        if not api_base():
            raise LicenceError("not_connected")
        if terms is not None:
            from .legal import current_terms

            terms = current_terms(terms)
        self._ensure_ready()
        with self._operation:
            body = {**self._common(key), "move": move}
            body.pop("terms", None)
            if terms is not None:
                body["terms"] = terms
            response = self._client.post("activate", body)
            self._accept(response.get("lease"), key, terms=terms)
            self._last_attempt = int(self._now())
            self._next_attempt = self._failures = 0
            return self.status()

    def deactivate(self) -> dict:
        if not self.enforced:
            return self.status()
        self._ensure_ready()
        with self._operation:
            if not self._key and not (self._lease and self._lease["offline"]):
                raise LicenceError("not_activated")
            response = self._client.post("deactivate", self._credential_body(online=False))
            if response.get("ok") is not True:
                raise LicenceError("server_error")
            with self._lock:
                if self.usage:
                    self.usage.count("health.licenceStateChanges.unlicensed")
                self._store.clear_lease()
                self._state["licenceKey"] = {}
                self._store.write_state(self._state, self._fp["fp"])
                self._raw = self._lease = self._key = None
                self._bad = False
            from .runtime import configure

            configure(self)
            return {**self.status(), "movesLeft": response.get("movesLeft")}

    def _credential_body(self, online=True) -> dict:
        body = self._common(self._key, online=online)
        if self._lease and self._lease["offline"]:
            body.pop("key", None)
            body["lease"] = self._raw
        return body

    def renewal_needed(self) -> bool:
        with self._lock:
            if not self.enforced or not self._ready.is_set() or not self._lease or not (self._key or self._lease["offline"]):
                return False
            now = int(self._now())
            effective, _ = effective_now(now, self._state["lastSeen"], self._lease["issued"])
            lifetime = self._lease["type"] == "paid" and self._lease.get("validUntil") is None
            behind = lifetime and now < self._lease["serverTime"] - DAY
            if behind and self._last_attempt is not None and self._last_attempt > now + DAY:
                # A reset CMOS clock must not defer online owner changes for years.
                # Start one fresh attempt, then retain the usual daily/backoff cadence.
                self._last_attempt, self._next_attempt = None, 0
            clock_check = behind and (self._last_attempt is None or self._failures > 0 or now >= self._last_attempt + DAY)
            # Untrusted local state blocks scanning until a fresh signed answer: ask now, not a day later.
            due = clock_check or self._clock_untrusted or bool(self._state.get("pendingTerms")) or effective >= self._lease["issued"] + DAY
            return due and now >= self._next_attempt and (self._last_attempt is None or now >= self._last_attempt + 3600)

    def refresh(self, *, automatic=False) -> dict:
        if not self.enforced:
            return self.status()
        self._ensure_ready()
        with self._operation:
            if automatic and not self.renewal_needed():
                return self.status()
            if not self._key and not (self._lease and self._lease["offline"]):
                raise LicenceError("not_activated")
            self._last_attempt = int(self._now())
            self._next_attempt = self._last_attempt + 3600
            self._remember_renewal()
            try:
                body = self._credential_body()
                response = self._client.post("renew", body)
                self._accept(response.get("lease"), renewing=True, terms=body.get("terms"))
            except LicenceError as error:
                self._failures += 1
                self._network_offline = error.code in ("offline", "not_connected")
                self._next_attempt = self._last_attempt + max(
                    3600, min(DAY, 3600 * 2 ** min(5, self._failures - 1)), error.retryAfter or 0,
                )
                self._remember_renewal()
                raise
            self._failures = 0
            self._next_attempt = self._last_attempt + 3600
            self._remember_renewal()
            return self.status()

    def statistics_enabled(self):
        # Snapshot references keep optional recorder IO out of the rights lock.
        state, lease = self._state, self._lease
        return bool(self.enforced and state and lease and (
            lease["type"] == "demo" or state.get("statistics", True) is True
        ))

    def set_statistics(self, enabled):
        if not self.enforced:
            return {"enabled": False, "required": False}
        self._ensure_ready()
        with self._lock:
            if type(enabled) is not bool or not self._lease or self._lease["type"] != "paid":
                raise LicenceError("statistics_required" if self._lease and self._lease["type"] == "demo" else "not_allowed")
            self._state["statistics"] = enabled
            self._store.write_state(self._state, self._fp["fp"])
            if not enabled and self.usage:
                self.usage.discard()
                from .usage import file_lock

                with file_lock(self.usage.folder):
                    for file in self.usage.folder.glob("????-??-??.json"):
                        file.unlink(missing_ok=True)
        return {"enabled": enabled, "required": False}

    def accept_terms(self, terms):
        if not self.enforced:
            return self.status()
        from .legal import current_terms

        terms = current_terms(terms)
        self._ensure_ready()
        with self._lock:
            self._state.update(terms=terms, pendingTerms=terms)
            self._store.write_state(self._state, self._fp["fp"])
        self._wake.set()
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

    def offline_request(self, key: str | None = None, terms=None) -> dict:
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
        payload = {
            "key": key, "fp": self._fp["fp"], "install": self._state["installId"],
            "nonce": secrets.token_urlsafe(24), "app": app_info(),
        }
        if terms is not None:
            from .legal import current_terms

            payload["terms"] = current_terms(terms)
            self.accept_terms(payload["terms"])
        return {"available": True, "url": site.rstrip("/") + "/activate#" + b64url(canonical(payload))}
