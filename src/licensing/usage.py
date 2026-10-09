"""Named numeric counters only. Recording never reads logs, paths or sheet values."""

import copy
import hashlib
import json
import math
import re
import statistics
import sys
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from .computer import computer_facts
from .store import atomic_json, read_json
from .telemetry import NUMBERS, SCHEMA, empty_value, validate_telemetry

GUIDE_CHAPTERS = frozenset(SCHEMA["properties"]["use"]["properties"]["guideChapters"]["items"]["enum"])
COUNTERS = {name: rule for name, rule in NUMBERS.items() if name.startswith(("use.", "health."))}
MEASUREMENTS = {"use.sheetsPerMinuteMedian", "health.startupMs", "health.peakMemoryMb", "health.daysOffline"}


def day_at(now):
    return datetime.fromtimestamp(now, timezone.utc).date().isoformat()


def _get(value, name):
    for part in name.split("."):
        value = value[part]
    return value


def _set(value, name, number):
    parts = name.split(".")
    for part in parts[:-1]:
        value = value[part]
    value[parts[-1]] = number


def fault_identity(error, location):
    """Class/function metadata only; never str(error), traceback text or co_filename."""
    kind = type(error).__name__
    if not isinstance(getattr(location, "__qualname__", None), str):
        location = getattr(type(location), "__call__", None)
    module = getattr(location, "__module__", "unknown")
    qualname = getattr(location, "__qualname__", "unknown")
    module = module if isinstance(module, str) else "unknown"
    function = qualname.replace(".<locals>", "").replace(".", "_") if isinstance(qualname, str) else "unknown"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", kind):
        kind = "Exception"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,119}", module):
        module = "unknown"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,79}", function):
        function = "unknown"
    digest = hashlib.sha256(f"{kind}:{module}.{function}".encode("ascii")).hexdigest()[:20].upper()
    return {"code": "E_" + digest, "type": kind, "module": module, "function": function, "count": 1}


@contextmanager
def file_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "usage.lock").open("a+b") as handle:
        if sys.platform == "win32":
            import msvcrt
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


class UsageRecorder:
    def __init__(self, folder, *, enabled, app, facts=computer_facts, now=time.time, monotonic=time.monotonic, schedule=True):
        self.folder = folder
        self.enabled, self.app, self.facts = enabled, app, facts
        self.now, self.monotonic = now, monotonic
        self._lock = threading.RLock()
        self._flush_lock = threading.Lock()
        self._pending = {}
        self._last_write = -math.inf
        self._timer = None
        self.schedule = schedule
        self._facts_by_day = {}

    def _invalid(self):
        if not getattr(sys, "frozen", False):
            raise ValueError("Unknown usage name or invalid numeric value")

    def count(self, name, amount=1):
        if name not in COUNTERS or name in MEASUREMENTS or type(amount) is not int or amount < 0:
            return self._invalid()
        self._record(("add", name, amount))

    def measure(self, name, value):
        if name not in MEASUREMENTS or type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            return self._invalid()
        self._record(("rate" if name == "use.sheetsPerMinuteMedian" else "max", name, value))

    def guide(self, chapter):
        if chapter not in GUIDE_CHAPTERS:
            return self._invalid()
        self._record(("guide", "use.guideChapters", chapter))

    def fault(self, error, location, *, crash=False):
        self._record(("fault", "health.crashes" if crash else "health.errors", fault_identity(error, location)))

    def _record(self, event):
        if not self.enabled():
            return
        with self._lock:
            self._pending.setdefault(day_at(self.now()), []).append(event)
            # All disk IO and hardware facts run off the operation's thread.
            self._schedule_locked()

    def _schedule_locked(self, minimum_delay=0):
        if self.schedule and self._timer is None:
            delay = max(minimum_delay, 30 - (self.monotonic() - self._last_write))
            self._timer = threading.Timer(delay, self._scheduled_flush)
            self._timer.daemon = True
            self._timer.start()

    def _scheduled_flush(self):
        with self._lock:
            self._timer = None
        try:
            self.flush()
        except Exception:
            pass
        finally:
            with self._lock:
                if self._pending and self.enabled():
                    self._schedule_locked(minimum_delay=1)

    def discard(self):
        with self._lock:
            self._pending.clear()
            if self._timer:
                self._timer.cancel()
                self._timer = None

    def _document(self, day):
        document = read_json(self.folder / f"{day}.json", limit=1024 * 1024)
        if (
            document and not validate_telemetry(document.get("report"), "report")
            and document["report"]["day"] == day
            and isinstance(document.get("rates"), list)
            and all(type(rate) in (int, float) and math.isfinite(rate) and 0 <= rate <= 100000 for rate in document["rates"])
        ):
            return document
        report = empty_value()
        if day not in self._facts_by_day:
            self._facts_by_day[day] = self.facts()
        report.update(day=day, app=dict(self.app), computer=copy.deepcopy(self._facts_by_day[day]))
        return {"report": report, "rates": []}

    def _merge(self, document, events):
        report = document["report"]
        for operation, name, value in events:
            if operation in ("add", "max"):
                rule = COUNTERS[name]
                number = _get(report, name) + value if operation == "add" else max(_get(report, name), value)
                number = min(rule["maximum"], number)
                _set(report, name, int(number) if rule["type"] == "integer" else number)
            elif operation == "rate":
                document["rates"].append(min(COUNTERS[name]["maximum"], value))
                _set(report, name, statistics.median(document["rates"]))
            elif operation == "guide":
                if value not in report["use"]["guideChapters"]:
                    report["use"]["guideChapters"].append(value)
            elif operation == "fault":
                faults = _get(report, name)
                existing = next((item for item in faults if item["code"] == value["code"]), None)
                if existing:
                    existing["count"] = min(100000000, existing["count"] + 1)
                elif len(faults) < 100:
                    faults.append(dict(value))
        if validate_telemetry(report, "report"):
            raise ValueError("Invalid local usage report")
        return document

    def flush(self, *, force=False):
        """Write pending counts: normally one day at most every 30 s; force writes every day now (on exit)."""
        acquired = self._flush_lock.acquire(timeout=5) if force else self._flush_lock.acquire(blocking=False)
        if not acquired:
            return False
        pending = {}
        wrote = False
        try:
            with self._lock:
                if not self.enabled():
                    self.discard()
                    return False
                if not self._pending or (not force and self.monotonic() - self._last_write < 30):
                    return False
            with file_lock(self.folder):
                self._trim()
                while True:
                    # Snapshot inside the file lock so a preview cannot replay events
                    # that a concurrent flush has already committed.
                    with self._lock:
                        if not self.enabled() or not self._pending:
                            break
                        day = min(self._pending)
                        pending = {day: self._pending.pop(day)}
                        self._last_write = self.monotonic()
                    oldest = (datetime.fromtimestamp(self.now(), timezone.utc).date() - timedelta(days=40)).isoformat()
                    for day, events in list(pending.items()):
                        if day < oldest or not self.enabled():
                            pending.pop(day)
                            continue
                        document = self._merge(self._document(day), events)
                        if self.enabled():
                            atomic_json(self.folder / f"{day}.json", document)
                            wrote = True
                        pending.pop(day)
                    if not force:
                        break
                with self._lock:
                    self._last_write = self.monotonic()
            return wrote
        except Exception:
            with self._lock:
                if self.enabled():
                    for day, events in pending.items():
                        self._pending[day] = events + self._pending.get(day, [])
            raise
        finally:
            self._flush_lock.release()

    def _trim(self):
        oldest = (datetime.fromtimestamp(self.now(), timezone.utc).date() - timedelta(days=40)).isoformat()
        for file in self.folder.glob("????-??-??.json"):
            if file.stem < oldest:
                file.unlink(missing_ok=True)
        with self._lock:
            for day in list(self._pending):
                if day < oldest:
                    self._pending.pop(day)
                    self._facts_by_day.pop(day, None)

    def preview(self, install):
        if not self.enabled():
            return {"install": install, "reports": []}
        today = day_at(self.now())
        oldest = (datetime.fromtimestamp(self.now(), timezone.utc).date() - timedelta(days=40)).isoformat()
        with file_lock(self.folder):
            with self._lock:
                pending = copy.deepcopy(self._pending)
            reports = []
            days = {file.stem for file in self.folder.glob("????-??-??.json")} | set(pending)
            for day in sorted(days):
                if day < oldest:
                    (self.folder / f"{day}.json").unlink(missing_ok=True)
                    with self._lock:
                        self._pending.pop(day, None)
                elif day < today:
                    document = self._merge(copy.deepcopy(self._document(day)), pending.get(day, []))
                    reports.append(document["report"])
            # 31 is a ceiling; the Worker also limits the UTF-8 body to 64 KiB.
            body = {"install": install, "reports": []}
            for report in reports[:31]:
                candidate = {"install": install, "reports": body["reports"] + [report]}
                if len(wire_bytes(candidate)) > 65536:
                    break
                body = candidate
            return body

    def send(self, client, install):
        if not self.enabled():
            return 0
        today = day_at(self.now())
        with file_lock(self.folder):
            marker = read_json(self.folder / "send.json") or {}
            if marker.get("day") == today:
                return 0
            atomic_json(self.folder / "send.json", {"day": today})
        body = self.preview(install)
        if not body["reports"] or not self.enabled():
            return 0
        # Counts for closed days cannot change in this process after this snapshot.
        try:
            response = client.post("telemetry", body)
        except Exception:
            return 0
        accepted = response.get("accepted")
        if response.get("ok") is not True or type(accepted) is not int or not 0 <= accepted <= len(body["reports"]):
            return 0
        with file_lock(self.folder):
            for report in body["reports"][:accepted]:
                day = report["day"]
                document = read_json(self.folder / f"{day}.json", limit=1024 * 1024)
                with self._lock:
                    pending = copy.deepcopy(self._pending.get(day, []))
                latest = self._merge(document, pending)["report"] if document else None
                if document and latest != report:
                    # Another process completed a late merge during the upload. Keep
                    # the newer cumulative snapshot so D1 can replace today's row.
                    continue
                (self.folder / f"{day}.json").unlink(missing_ok=True)
                with self._lock:
                    if self._pending.get(day, []) == pending:
                        self._pending.pop(day, None)
        return accepted


def wire_bytes(body):
    return json.dumps(body, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8")
