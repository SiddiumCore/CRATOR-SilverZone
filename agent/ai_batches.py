"""Google batches of processed runs: pack, send, check every two minutes, collect, merge, write the files.

Owner, 9 November 2026: "I want that CRATOR pings the google for batch results every two minutes for
each result and someone can manually ping too", "so that I can just scan multiple batches and wait in
the results page for the AI result to come". What the batch reads and how its answers are laid over
the offline readings is ``src/generic/ai_batch.py``; talking to Google is ``src/generic/gemini_batch.py``.

A run's batch lives in its record folder, ``.crator/ai-batch/``: ``state.json`` (this module's), a
``cancel`` mark while a cancel waits, and ``<id>/`` (the manifest, the request files, Google's
answers). The agent keeps a list of the runs whose batch is not finished (``ai_batches.json`` in the
local data folder), so it checks them again after a restart; it never cancels a batch because it
stops (ZODO cancelled its batch on Ctrl+C).

One writer: ``state.json`` is written only by the step that holds the run's lock (``RunLock``: one
agent, one thread at a time), and by ``start`` before any step exists. Check now and Cancel only
leave a signal (in memory, and the ``cancel`` mark on disk), so a click never writes an older copy
of the state over a step's newer one.

Steps of each part (one Google batch job), saved after each one so a stop at any point resumes
without paying twice:

``ready`` -> upload the request file -> ``uploaded`` -> name the job (saved first), create it ->
``submitted`` -> check every ``CHECK_EVERY`` seconds -> answered: download the answer file ->
``answered`` -> read it; sheets Google did not answer are read at once with ordinary requests (full
price, the owner's choice) -> ``merged``. A job that failed or expired is read the same way, every
sheet of it. Google refusing because its queue for the key is full (HTTP 429) is not a failure: the
part waits (``full``) and is sent at a later check. A job named but whose creation was never
confirmed (CRATOR stopped in between) is looked up by its name before a new one is created.

When every part is merged (or the batch was cancelled), the result files are written (the owner:
"write them when AI is in"), the run moves to the top of the Results list and its batch is done.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent.log_follow import LastMatch
from agent.worker_job import end_with_agent
from src.generic import ai_batch
from src.generic import gemini_batch
from src.generic.finish import note_files_behind
from src.generic.gemini_batch import GoogleError

log = logging.getLogger(__name__)

STATE_FILE = "state.json"
CANCEL_FILE = "cancel"
INDEX_FILE = "ai_batches.json"
CHECK_EVERY = 120.0  # the owner: every two minutes
# ... and faster while a part is new (owner, 9 November 2026: "can we make this process any faster?"):
# Google answered his parts of 250 sheets 1-4 minutes after they were sent.
CHECK_FAST = 30.0
FAST_FOR = 30 * 60.0
TICK = 3.0
UPLOAD_MAX_AGE = 40 * 3600.0  # Google deletes files after 48 hours: an older upload is sent again
UPLOADS_AT_ONCE = 4  # parts uploaded side by side (one upload runs at about a third of the line's speed)
LOCK_STALE = 20 * 60.0
# A batch whose state is one of these is finished: nothing more happens to it.
FINISHED = ("done", "cancelled", "nothing")
# Steps of a part that still wait for Google or for this agent: not sent yet (ready, uploaded), in flight
# (sending: upload and start; creating: start), at Google (submitted), answered (downloading, answered),
# read now (fallback); then merged or cancelled.
SENDING_STEPS = ("ready", "uploaded", "sending", "creating")
PART_OPEN = SENDING_STEPS + ("submitted", "downloading", "answered", "fallback")
WAITING_STEPS = ("ready", "uploaded", "submitted")
# AI's answers are in; another writer has the batch's result files: they are written after it (review F1).
WAITING_WORDS = "Waiting: the result files of this batch are being written elsewhere; they are written again after that"
ANSWERED_STEPS = ("downloading", "answered", "fallback", "merged")
QUEUE_FULL = "Google's queue for this AI key is full: the sheets are sent when there is room"
# What the packing worker says it does besides packing sheets (``ai_batch._telling``); nothing: it packs sheets.
PACKING_WORDS = re.compile(r"CRATOR_PACKING message=([^\r\n]*)[\r\n]")
PACKING_ERROR = re.compile(r"CRATOR_PACKING error=([^\r\n]*)[\r\n]")  # why it stopped (``ai_batch.prepare_batch``)
PACK_LOGS = 3  # logs of earlier packings of a batch that are kept (pack.1.log: the one before)
READ_AGAIN = 2.0  # seconds before a file of the batch that cannot be read just now is read again
STOP_WAIT = 10.0  # the agent stops: how long a packing may take to end its worker and let the run's lock go


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat()


def state_path(folder: Path) -> Path:
    return ai_batch.batch_root(folder) / STATE_FILE


def cancel_path(folder: Path) -> Path:
    return ai_batch.batch_root(folder) / CANCEL_FILE


def ai_batch_background(function: Any, *args: Any) -> Any:
    """An AI batch's own work (its loop, packing, checking): nobody watches its reads, which wait for a file held a
    moment (about 10 s, src/generic/patient_io.py) rather than fail a step."""
    from src.generic.patient_io import in_background

    return in_background(function, *args)


def read_state(folder: Path) -> Optional[Dict[str, Any]]:
    return ai_batch.read_json(state_path(folder))


UNREAD = object()  # a file that is there and could not be read within its waits


class StateUnread(OSError):
    """A batch's state or manifest that is there and could not be read just now: looked at again, never written over."""


def _json_now(path: Path) -> Any:
    """A JSON file as it is now: None (none, or not JSON), ``UNREAD`` (there, and not readable within its waits: a screen
    about 0.2 s, the batch's own work about 10 s, src/generic/patient_io.py), else the dict."""
    from src.generic.patient_io import read_bytes_patiently

    try:
        data = read_bytes_patiently(path)
    except FileNotFoundError:
        return None
    except OSError:
        return UNREAD
    try:
        value = json.loads(data.decode("utf-8"))
    except ValueError:
        # Written whole and flushed (``_save``, ``ai_batch.write_json``): only a disk that lost it, or CRATOR 2.8.0 or
        # before and a power cut, leaves such a file. Nothing in it can be used; the log says so.
        log.error("%s is damaged: %d bytes that are not JSON", path, len(data))
        return None
    return value if isinstance(value, dict) else None


def read_state_now(folder: Path) -> Any:
    """``read_state``, except that a state that cannot be read just now is ``UNREAD``: never "no AI batch"."""
    return _json_now(state_path(folder))


def active(state: Optional[Dict[str, Any]]) -> bool:
    return bool(state) and state.get("state") not in FINISHED


def at_once(state: Dict[str, Any]) -> bool:
    """Every request of the batch is read at once, at the full price, never sent to Google: a run's correction windows
    after a reading with AI (ADR-068, mode "now"), or the sheets a finished batch could not read (ADR-071, mode "failed")."""
    return state.get("mode") in ("now", "failed")


def failed_sheets(state: Optional[Dict[str, Any]]) -> Dict[str, List[int]]:
    """The sheets a finished (done) batch could not read with AI (ADR-071): ``boxes``, the sheet numbers whose boxes got no
    answer from Google nor at once; ``windows``, those whose correction window or its corrected values got none (the
    window is asked again, then its values). Empty for a batch that is not done (a cancelled one left them on purpose)."""
    boxes, windows = set(), set()
    if state and state.get("state") == "done":
        for part in state.get("parts") or []:
            for key in part.get("failed") or []:
                found = re.fullmatch(r"s(\d+)([cv]?)", str(key))
                if found:
                    (windows if found.group(2) else boxes).add(int(found.group(1)))
    return {"boxes": sorted(boxes), "windows": sorted(windows)}


def failed_read(state: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """What reading the sheets a finished batch could not read would send (ADR-071): how many sheets, and about what it
    costs at once (a box request a sheet; a window and its values request a sheet). None: there are none."""
    found = failed_sheets(state)
    sheets = len(set(found["boxes"]) | set(found["windows"]))
    if not sheets:
        return None
    usd = ai_batch.estimate_usd(len(found["boxes"]) + 2 * len(found["windows"]), batch=False)
    return {"sheets": sheets, "costUsd": round(usd, 4), "costInr": ai_batch.about_rupees(usd)}


def added_to_record(before: Dict[str, Any], state: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """The run's record of its batch (run.json ``handwriting.aiBatch``) after the sheets it could not read were read at
    once (ADR-071, mode "failed"): the same batch, its counts and cost grown; ``failed`` what is still not read;
    ``failedRead`` what this reading read and cost."""
    record = dict(before)
    for name, add in (("sheetsRead", result["sheets"]), ("valuesFromAi", result["values"]), ("readNow", result["now"])):
        record[name] = int(before.get(name) or 0) + int(add)
    only = state.get("only") or {}
    if only.get("boxes"):
        record["failed"] = int(result["failed"])
    record["costUsd"] = round(float(before.get("costUsd") or 0.0) + float(result["costUsd"]), 4)
    if "checks" in result:
        record["correctionChecks"] = int(before.get("correctionChecks") or 0) + int(result["checks"])
        record["correctionMarked"] = int(before.get("correctionMarked") or 0) + int(result.get("checksMarked", 0))
    if "valueSheets" in result:
        for name, field in (("correctionValues", "valueSheets"), ("correctionValuesNone", "valuesNone"), ("correctionValuesUnclear", "valuesUnclear")):
            record[name] = int(before.get(name) or 0) + int(result.get(field, 0))
    if only.get("windows"):  # the windows asked again: what is still not read is this reading's
        record.pop("correctionValuesNotRead", None)
        if result.get("valuesNotRead"):
            record["correctionValuesNotRead"] = result["valuesNotRead"]
    record["failedRead"] = {"id": state.get("id"), "when": now_text(), "boxes": len(only.get("boxes") or []),
                            "windows": len(only.get("windows") or []), "sheets": int(result["sheets"]),
                            "failed": int(result["failed"]), "costUsd": float(result["costUsd"])}
    return record


def brief(state: Optional[Dict[str, Any]], *, check_every: float = CHECK_EVERY, checking: bool = False, cancelling: bool = False) -> Optional[Dict[str, Any]]:
    """What the screens show of a batch (the Results list, the review screen, the Process screen)."""
    if not state:
        return None
    parts = state.get("parts") or []
    waiting = [part for part in parts if part.get("step") == "submitted"]
    google = sorted({str(part.get("google") or "") for part in waiting} - {""})
    # The correction windows' parts (ADR-066) and their values' (ADR-068) are counted apart: the sheets' stages are the
    # contact box's.
    sheet_parts = [part for part in parts if part.get("kind") not in ("correction", "correction-values")]
    check_parts = [part for part in parts if part.get("kind") == "correction"]
    value_parts = [part for part in parts if part.get("kind") == "correction-values"]

    def sheets_in(steps: Tuple[str, ...], among: Optional[List[Dict[str, Any]]] = None) -> int:
        return sum(int(part.get("sheets") or 0) for part in (sheet_parts if among is None else among) if part.get("step") in steps)

    def parts_in(steps: Tuple[str, ...]) -> int:
        return sum(1 for part in parts if part.get("step") in steps)

    # Where the batch's sheets are (owner, 9 November 2026: "how much is done and how much is left"): sent to
    # Google, read by Google (its count of the parts it is reading, plus the parts it has finished), and in
    # (laid over the readings).
    def read_in(among: List[Dict[str, Any]]) -> int:
        return (sum(min(int((part.get("googleCounts") or {}).get("done") or 0), int(part.get("sheets") or 0)) for part in among if part.get("step") == "submitted")
                + sheets_in(ANSWERED_STEPS, among))

    read = read_in(sheet_parts)
    stages = {
        "total": int(state.get("sheets") or 0), "sent": sheets_in(("submitted",) + ANSWERED_STEPS), "read": read,
        "in": sheets_in(("merged",)), "partsSent": parts_in(("submitted",) + ANSWERED_STEPS), "partsAtGoogle": len(waiting),
        "partsIn": parts_in(("merged",)), "partsToSend": parts_in(SENDING_STEPS),
    }
    if check_parts or state.get("checks"):
        stages["checks"] = {"total": int(state.get("checks") or 0), "sent": sheets_in(("submitted",) + ANSWERED_STEPS, check_parts),
                            "read": read_in(check_parts), "in": sheets_in(("merged",), check_parts)}
    if "values" in state:
        # The corrected values (ADR-068): asked once the windows' verdicts are in, for the sheets AI marked. "waiting":
        # windows whose verdicts are not in yet, so the values round may still grow.
        stages["values"] = {"total": int(state.get("values") or 0), "sent": sheets_in(("submitted",) + ANSWERED_STEPS, value_parts),
                            "read": read_in(value_parts), "in": sheets_in(("merged",), value_parts),
                            "waiting": any(part.get("step") != "merged" or not part.get("valuesPacked") for part in check_parts
                                           if part.get("step") != "cancelled")}
    last = max([float(part.get("lastChecked") or 0) for part in parts] + [float(state.get("lastChecked") or 0)])
    next_checks = [float(part.get("nextCheck") or 0) for part in parts if part.get("step") in WAITING_STEPS and part.get("nextCheck")]
    return {
        "id": state.get("id"),
        "state": state.get("state"),
        "message": state.get("message") or "",
        "created": state.get("created"),
        "sent": state.get("sent"),
        "finished": state.get("finished"),
        "origin": state.get("origin"),
        "sheets": int(state.get("sheets") or 0),
        "notSent": int(state.get("notSent") or 0),
        **({"checks": int(state.get("checks") or 0), "checksNotSent": int(state.get("checksNotSent") or 0)} if "checks" in state else {}),
        **({"values": int(state.get("values") or 0)} if "values" in state else {}),
        **({"mode": "now"} if state.get("mode") == "now" else {}),
        # ADR-071: a batch that read only the sheets the run's finished batch could not read, at once
        **({"mode": "failed"} if state.get("mode") == "failed" else {}),
        # ADR-071: a finished batch's sheets AI could not read (offered on their own on Results), and what reading them costs
        **({"failedRead": failed_read(state)} if failed_read(state) else {}),
        # ADR-070: a corrections-only template's batch: correction windows only, no sheet of boxes (the screens count windows)
        **({"windowsOnly": True} if state.get("windowsOnly") else {}),
        "parts": len(parts),
        "partsDone": sum(1 for part in parts if part.get("step") in ("merged", "cancelled")),
        "stages": stages,
        "packed": state.get("packed"),
        "progress": state.get("progress"),
        "google": google,
        "googleCounts": _sum_counts([part.get("googleCounts") or {} for part in waiting]),
        "full": any(part.get("full") for part in parts if part.get("step") in ("ready", "uploaded")),
        "lastChecked": last or None,
        "nextCheck": min(next_checks) if next_checks else None,
        "checkEvery": check_every,
        "checking": bool(checking),
        "result": state.get("result") or None,
        "filesWritten": bool(state.get("filesWritten")),
        "warnings": list(state.get("warnings") or []),
        "cancelRequested": bool(state.get("cancelRequested")) or bool(cancelling),
    }


def _sum_counts(items: List[Dict[str, int]]) -> Dict[str, int]:
    total: Dict[str, int] = {}
    for item in items:
        for name, value in item.items():
            try:
                total[name] = total.get(name, 0) + int(value)
            except (TypeError, ValueError):
                continue
    return total


def _reasons(missing: Dict[str, str]) -> Dict[str, int]:
    """How many sheets for each reason (the keys stay in the part; the screens show the reasons)."""
    counts: Dict[str, int] = {}
    for text in missing.values():
        counts[text] = counts.get(text, 0) + 1
    return counts


def _keep_log(log_path: Path) -> None:
    """``pack.log`` becomes ``pack.1.log``, that one ``pack.2.log``, and so on (``PACK_LOGS``): why a packing stopped was lost
    when Try again wrote its log over it (26 December 2026)."""
    logs = [log_path, *(log_path.with_name(f"pack.{number}.log") for number in range(1, PACK_LOGS + 1))]
    for newer, older in reversed(list(zip(logs, logs[1:]))):
        try:
            if newer.exists():
                ai_batch.replace_file(newer, older)
        except OSError:
            log.warning("%s could not be kept as %s", newer, older.name)


def _why_stopped(log_path: Path, code: Optional[int]) -> str:
    """Why the packing worker stopped, for the batch's message: its own words, else its log's last error line."""
    said = LastMatch(PACKING_ERROR).last(log_path)
    if said:
        return said[0]
    try:
        lines = log_path.read_bytes()[-4000:].decode("utf-8", errors="ignore").split("\n")
    except OSError:
        lines = []
    last = [line.strip() for line in lines if re.match(r"[\w.]+(Error|Exception|Interrupt)\b", line)]
    return last[-1][:300] if last else f"it ended with code {code}"


def _not_packed(manifest: Dict[str, Any]) -> Dict[str, int]:
    """How many requests were not packed, for each reason."""
    return _reasons({key: str(entry.get("error") or "") for key, entry in (manifest.get("sheets") or {}).items() if "part" not in entry})


class BatchBusy(RuntimeError):
    """The run cannot start a batch now (one is waiting, or its handwriting is being read)."""


class RunLock:
    """One agent and one thread at a time works on a run's batch (two CRATOR windows, a test agent
    beside the app): a lock file created exclusively, taken over when its holder stopped long ago.

    On Windows its holder also keeps the file open with a byte of it locked, which the system lets go when the holder ends
    in any way: the lock of an agent that was killed, or of a computer that was switched off, is taken over at once
    instead of after ``LOCK_STALE`` (a packing cut short stood still for 20 minutes; ADR-074), and the lock of one that
    is there but busy is never taken over. ``SYSTEM`` in the file says its holder did so (an earlier version did not)."""

    SYSTEM = "system"
    AT = 0x7FFFFFF0
    LETTING_GO = 1.0  # seconds a lock file that Windows is still deleting is waited for (``_create``)

    def __init__(self, folder: Path) -> None:
        self.path = ai_batch.batch_root(folder) / "lock"
        self.held = False
        self._handle: Any = None

    def _hold(self) -> bool:
        """Open the lock file and lock its byte (Windows): False when another holder has it."""
        if os.name != "nt":
            return True
        from src.generic.batch_lock import try_lock

        handle = open(self.path, "r+b")
        if not try_lock(handle, self.AT):
            handle.close()
            return False
        self._handle = handle
        handle.seek(0)
        handle.truncate()
        handle.write(f"{os.getpid()} {time.time():.0f} {self.SYSTEM}".encode("ascii"))
        handle.flush()
        return True

    def _left_behind(self) -> bool:
        """The holder is gone (its byte is free): the lock is this one's now."""
        try:
            if os.name != "nt" or self.path.read_text(encoding="ascii").split()[-1:] != [self.SYSTEM] or not self._hold():
                return False
        except (OSError, ValueError):
            return False
        self.touch()
        return True

    def _create(self, until: float) -> Optional[int]:
        """Create the lock file (``FileExistsError``: it is there). A file its holder has just removed is refused with
        ``PermissionError`` while another thread or program still has it open ("being deleted"): somebody is letting the
        lock go, so it is tried again until ``until``, then None: not taken this time, as a lock another one has."""
        while True:
            try:
                return os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except PermissionError:
                if time.monotonic() >= until:
                    log.warning("The lock %s cannot be made just now; it is tried again at the next round", self.path)
                    return None
                time.sleep(0.02)

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        until = time.monotonic() + self.LETTING_GO
        for _attempt in range(2):
            try:
                handle = self._create(until)
                if handle is None:
                    return False
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    stream.write(f"{os.getpid()} {time.time():.0f}")
                try:
                    self.held = self._hold()
                except OSError:  # another program has the new file open just now: its age alone speaks for it, as before
                    self.held = True
                return self.held
            except FileExistsError:
                if self._left_behind():
                    self.held = True
                    return True
                try:
                    age = time.time() - self.path.stat().st_mtime
                except OSError:
                    continue
                if age < LOCK_STALE:
                    return False
                try:
                    self.path.unlink()
                except OSError:
                    return False
        return False

    def touch(self) -> None:
        if self.held:
            try:
                os.utime(self.path, None)
            except OSError:
                pass

    def release(self) -> None:
        if self.held:
            if self._handle is not None:  # first: an open file cannot be removed on Windows
                self._handle.close()
                self._handle = None
            try:
                self.path.unlink()
            except OSError:
                pass  # another one took it over in between, and has it open
            self.held = False


class AiBatches:
    """The agent's Google batches. ``key``: () -> (AI key, source); ``build_outputs``: (folder, formats)
    -> what was written; ``on_written``: called with it (usage counts); ``registry``: the Results list;
    ``invalidate``: forget a run's cached readings; ``handwriting_busy``: folder -> True while a
    handwriting reading of it runs."""

    def __init__(
        self,
        *,
        key: Callable[[], Tuple[str, str]],
        worker_command: Callable[[], List[str]],
        project_root: Path,
        resource_config: Callable[[], Path],
        popen_options: Dict[str, Any],
        terminate: Callable[[Any], None],
        progress_pattern: "re.Pattern[str]",
        build_outputs: Callable[[Path, List[str]], Dict[str, Any]],
        on_written: Callable[[Dict[str, Any]], None],
        registry: Any,
        invalidate: Callable[[Path], None],
        handwriting_busy: Callable[[Path], bool],
        index_path: Path,
        check_every: Optional[float] = None,
        count: Callable[[str, int], None] = lambda name, value: None,
    ) -> None:
        self.key = key
        self.worker_command = worker_command
        self.project_root = Path(project_root)
        self.resource_config = resource_config
        self.popen_options = dict(popen_options or {})
        self.terminate = terminate
        self.progress_pattern = progress_pattern
        self.build_outputs = build_outputs
        self.on_written = on_written
        self.registry = registry
        self.invalidate = invalidate
        self.handwriting_busy = handwriting_busy
        self.index_path = Path(index_path)
        self._check_every = check_every
        self.count = count
        self._lock = threading.RLock()
        self._busy: set = set()  # runs a step is working on (in this agent)
        self._packing_now: set = set()  # runs whose sheets are being packed
        self._pack_open: set = set()  # ... until the run's lock is let go as well
        self._forced: set = set()  # Check now: the next step checks Google at once
        self._checking: set = set()  # ... and the screens say "Checking"
        self._packing: Dict[str, Any] = {}
        self._packing_words: Dict[str, str] = {}  # what the packing does while no sheet is packed yet, or after the last
        self._progress: Dict[str, Any] = {}
        self._shown: Dict[str, Any] = {}  # each batch's state as a screen was last told (kept while it cannot be read)
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="crator-ai-batch")

    @property
    def check_every(self) -> float:
        """Seconds between two checks of a batch at Google (the module's CHECK_EVERY unless given)."""
        return float(self._check_every if self._check_every is not None else CHECK_EVERY)

    # ------------------------------------------------------------------ the list of waiting runs

    def _index(self) -> List[str]:
        # Read and written under the same lock: on Windows a file being read cannot be replaced.
        from src.generic.patient_io import holding, read_bytes_patiently

        with self._lock, holding():  # the screens need this lock: short waits under it
            try:
                data = read_bytes_patiently(self.index_path)
            except FileNotFoundError:
                return []
            # Another error is raised (the loop says it and looks again): a list not read is never written back as
            # empty by _add_index / _drop_index, which would drop every other waiting batch.
            try:
                items = json.loads(data.decode("utf-8"))
                return [str(item) for item in items if isinstance(item, str)]
            except (ValueError, TypeError):
                return []

    def _set_index(self, items: List[str]) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        unique: Dict[str, str] = {}
        for item in items:
            unique.setdefault(os.path.normcase(item), item)
        temp = self.index_path.with_name(f"{self.index_path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
        temp.write_text(json.dumps(sorted(unique.values()), ensure_ascii=False), encoding="utf-8")
        ai_batch.replace_file(temp, self.index_path)  # another agent may be reading it

    def _add_index(self, folder: Path) -> None:
        with self._lock:
            self._set_index(self._index() + [str(folder)])

    def _drop_index(self, folder: Path) -> None:
        with self._lock:
            key = os.path.normcase(str(folder))
            self._set_index([item for item in self._index() if os.path.normcase(item) != key])

    def waiting_runs(self) -> List[Path]:
        return [Path(item) for item in self._index()]

    # ------------------------------------------------------------------ state

    def _save(self, folder: Path, state: Dict[str, Any]) -> None:
        state["updated"] = now_text()
        # Durable: a power cut never leaves an empty state, which would forget the batch and what it has at Google.
        ai_batch.write_json(state_path(folder), state, durable=True)

    def state(self, folder: Path) -> Optional[Dict[str, Any]]:
        name = str(folder)
        state = read_state_now(folder)
        if state is UNREAD:
            # Not read just now: the screen keeps what it showed last (never "no AI batch": its strip would stop).
            if name in self._shown:
                return self._shown[name]
            raise BatchBusy("This batch's AI batch cannot be read just now: try again in a moment.")
        if state and state.get("state") == "packing" and name in self._packing:
            state["packed"] = self._packing[name]
            state["message"] = self._packing_words.get(name) or state.get("message")
        if state and name in self._progress:
            state["progress"] = self._progress[name]
        shown = brief(state, check_every=self.check_every, checking=name in self._checking,
                      cancelling=active(state) and cancel_path(folder).exists())
        self._shown[name] = shown
        return shown

    def is_active(self, folder: Path) -> bool:
        """Whether the batch waits for Google. Not read just now: ``BatchBusy`` (never a reading at full price)."""
        state = read_state_now(folder)
        if state is UNREAD:
            raise BatchBusy("This batch's AI batch cannot be read just now: try again in a moment.")
        return active(state)

    # ------------------------------------------------------------------ the checking thread

    def start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=ai_batch_background, args=(self._loop,), name="crator-ai-batches", daemon=True)
        self._thread.start()

    def stop_thread(self) -> None:
        """The agent stops: the batches go on at Google and are checked again at the next start. A packing ends its worker
        and lets the run's lock go first (the next start goes on from what is packed)."""
        self._stop.set()
        self._wake.set()
        if self._pack_open:
            log.info("CRATOR closes: the packing of %d AI batch(es) stops; it goes on from what is packed at the next start", len(self._pack_open))
        deadline = time.monotonic() + STOP_WAIT
        while self._pack_open and time.monotonic() < deadline:
            time.sleep(0.05)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                for folder in self.waiting_runs():
                    self._schedule(folder)
            except Exception:
                log.exception("Checking the Google batches failed")
            self._wake.wait(TICK)  # read each time: tests shorten it
            self._wake.clear()

    def _schedule(self, folder: Path) -> None:
        from src.generic.patient_io import holding

        name = str(folder)
        with self._lock, holding():  # short waits under the lock: a state not read is looked at next round
            if name in self._busy or name in self._packing_now:
                return
            state = read_state_now(folder)
            if state is UNREAD:
                return  # looked at again next round: never dropped from the list for a read that failed
            if state is None or not active(state):
                self._forced.discard(name)
                self._checking.discard(name)
                self._drop_index(folder)
                return
            forced = name in self._forced
            if state.get("state") == "packing":
                # Packing cut short (the agent stopped) or to do again (Try again): nothing went to
                # Google yet. The run's lock tells whether another agent is packing it now.
                self._busy.add(name)
                self._forced.discard(name)
                self._pool.submit(ai_batch_background, self._repack, folder)
                return
            if state.get("state") == "error" and not forced:
                return
            if not forced and not self._due(state, folder):
                return
            self._busy.add(name)
            self._forced.discard(name)
        self._pool.submit(ai_batch_background, self._advance_safely, folder, forced)

    def _due(self, state: Dict[str, Any], folder: Path) -> bool:
        now = time.time()
        if cancel_path(folder).exists() or state.get("cancelRequested"):
            return True
        for part in state.get("parts") or []:
            step = part.get("step")
            if step in ("downloading", "answered", "fallback"):
                return True
            if step in WAITING_STEPS + ("sending", "creating") and now >= float(part.get("nextCheck") or 0):
                return True
        return not any(part.get("step") in PART_OPEN for part in state.get("parts") or [])

    def check(self, folder: Optional[Path] = None) -> int:
        """Check now (the screens' Check now / Try again): this run's batch, or every waiting batch.
        Only a signal: the step that runs next checks Google at once."""
        folders = [Path(folder)] if folder is not None else self.waiting_runs()
        count = 0
        for item in folders:
            state = read_state_now(item)
            if state is not UNREAD and not active(state):  # not read just now: still signalled
                continue
            with self._lock:
                self._forced.add(str(item))
                self._checking.add(str(item))
            self._add_index(item)
            count += 1
        self._wake.set()
        return count

    def _advance_safely(self, folder: Path, forced: bool) -> None:
        lock = RunLock(folder)
        try:
            if not lock.acquire():
                return
            self._advance(folder, lock, forced)
        except Exception as exc:
            log.exception("A Google batch step failed")
            state = read_state_now(folder)
            if isinstance(exc, (StateUnread, PermissionError)) or state is UNREAD:
                # A file not readable or writable just now (the state, a manifest, the AI key file): looked at again
                # next round, never an error written over the state.
                state = None
            if state and lock.held:
                state["errorFrom"] = state.get("state") if state.get("state") != "error" else state.get("errorFrom")
                state["state"] = "error"
                state["message"] = f"Something went wrong with the AI batch: {exc}"[:300]
                try:
                    self._save(folder, state)
                except OSError:
                    pass
        finally:
            lock.release()
            with self._lock:
                self._busy.discard(str(folder))
                if str(folder) not in self._forced:
                    self._checking.discard(str(folder))

    # ------------------------------------------------------------------ starting and packing

    def start(self, folder: Path, formats: List[str], info_threads: int, origin: str = "results", mode: str = "batch",
              windows_only: bool = False) -> Dict[str, Any]:
        """Pack the run's sheets for Google and send them (in the background); the batch's state. ``mode`` "now" (ADR-068:
        a run that read its boxes with AI while reading): only its correction windows, read at once at the full price
        (never sent as a Google batch), then their corrected values the same way. ``windows_only`` (ADR-070: a
        corrections-only template, no box): the batch holds correction windows only, and its state says so from the start.
        ``mode`` "failed" (ADR-071): only the sheets the run's finished batch could not read (``failed_sheets``), read at
        once; its answers are added to the run's record of that batch."""
        if mode not in ("batch", "now", "failed"):
            raise ValueError("mode must be batch, now or failed")
        from src.generic.patient_io import holding

        folder = Path(folder)
        name = str(folder)
        with self._lock, holding():  # the screens' list of waiting batches needs this lock: short waits under it
            current = read_state_now(folder)
            if current is UNREAD:
                raise BatchBusy("This batch's AI batch cannot be read just now: try again in a moment.")
            if name in self._busy or name in self._packing_now:
                raise BatchBusy("This batch's AI batch is busy: try again in a moment.")
            if active(current):
                if current.get("state") == "error":
                    raise BatchBusy("This batch's AI batch stopped with an error: click Try again, or cancel it first.")
                raise BatchBusy("This batch is already waiting for AI's answers from Google.")
            if self.handwriting_busy(folder):
                raise BatchBusy("This batch's handwriting is being read now: send it to AI when that is done.")
            only = failed_sheets(current) if mode == "failed" else None
            if only is not None and not (only["boxes"] or only["windows"]):
                raise BatchBusy("No sheet of this batch's last AI batch is left without AI's answer.")
            if current and current.get("id"):
                shutil.rmtree(ai_batch.batch_root(folder) / str(current["id"]), ignore_errors=True)  # the large request files go
            cancel_path(folder).unlink(missing_ok=True)
            state = {
                "format": 1, "id": uuid.uuid4().hex[:12], "state": "packing", "message": "Packing the sheets for Google",
                "created": now_text(), "origin": origin, "formats": list(formats), "infoThreads": int(info_threads),
                "sheets": 0, "parts": [], "result": {}, "filesWritten": False, "warnings": [], "packStarted": time.time(),
                **({"windowsOnly": True, "message": "Packing the correction windows for Google"} if windows_only else {}),
                **({"mode": "now", "message": "Packing the correction windows for AI"} if mode == "now" else {}),
                **({"mode": "failed", "message": "Packing the sheets AI could not read", "only": only} if only is not None else {}),
            }
            ai_batch.batch_root(folder).mkdir(parents=True, exist_ok=True)
            if only is not None:  # the packing reads only these sheets (ai_batch.prepare_batch)
                ai_batch.write_json(ai_batch.batch_root(folder) / state["id"] / ai_batch.ONLY_FILE, only)
            try:
                self._add_index(folder)  # listed before its state says "packing": a list not written never loses the batch
            except OSError:
                raise BatchBusy("The list of waiting AI batches cannot be written just now: try again in a moment.") from None
            self._save(folder, state)
            self._packing_now.add(name)
            self._pack_open.add(name)
            self._packing[name] = {"done": 0, "total": 0}
        threading.Thread(target=ai_batch_background, args=(self._pack_new, folder), name="crator-ai-batch-pack", daemon=True).start()
        return self.state(folder) or {}

    def _pack_new(self, folder: Path) -> None:
        name = str(folder)
        lock, begun = RunLock(folder), False
        try:
            if lock.acquire():
                begun = True
                self._pack(folder, lock)
        except OSError:
            log.exception("The packing of the AI batch of %s could not begin; it is tried again at the next round", folder)
        finally:
            lock.release()
            self._pack_open.discard(name)
            if not begun:
                # Another agent has the run, or its lock could not be taken: the next round packs it (``_repack``). Left
                # in ``_packing_now`` it would show "packing", with no worker, until CRATOR starts again.
                with self._lock:
                    self._packing_now.discard(name)
                    self._packing.pop(name, None)
                    self._packing_words.pop(name, None)

    def _repack(self, folder: Path) -> None:
        """Go on with a packing that failed (Try again) or that the agent's stop cut short: what is packed whole and
        still right is kept (``packed_parts``, ADR-074)."""
        name = str(folder)
        lock = RunLock(folder)
        try:
            if not lock.acquire():
                return  # another agent is packing it
            from src.generic.patient_io import holding

            with self._lock, holding():  # short waits under the lock the screens need
                state = read_state_now(folder)
                if state is UNREAD or not active(state) or state.get("state") != "packing" or name in self._packing_now:
                    return  # not read just now: looked at again next round
                words = "Packing the sheets for Google"
                if state.get("windowsOnly"):  # ADR-070: correction windows only
                    words = "Packing the correction windows for AI" if state.get("mode") == "now" else "Packing the correction windows for Google"
                if state.get("mode") == "failed":  # ADR-071: the sheets the finished batch could not read
                    words = "Packing the sheets AI could not read"
                state.update(message=words, packStarted=time.time(), parts=[])
                state.pop("errorFrom", None)
                self._save(folder, state)
                self._packing_now.add(name)
                self._pack_open.add(name)
                self._packing[name] = {"done": 0, "total": 0}
            self._pack(folder, lock)
        finally:
            lock.release()
            self._pack_open.discard(name)
            with self._lock:
                self._busy.discard(name)
                if name not in self._forced:
                    self._checking.discard(name)

    def _pack(self, folder: Path, lock: RunLock) -> None:
        """Pack the sheets (the worker), then make the parts; holds the run's ``lock`` throughout."""
        name = str(folder)
        record = folder / ".crator"
        try:
            from src.engine.template_documents import template_file
            from src.generic import runstore

            state = read_state_now(folder)
            if state is UNREAD or not state or not state.get("id"):
                raise StateUnread("This batch's AI batch cannot be read just now; it is packed when it can be.")
            batch_dir = ai_batch.batch_root(folder) / str(state.get("id"))
            batch_dir.mkdir(parents=True, exist_ok=True)
            log_path = batch_dir / "pack.log"
            summary = runstore.read_summary(folder)
            input_dir = Path(summary.get("inputDir") or "")
            if not input_dir.is_dir():
                raise RuntimeError(f"The original input folder is no longer available: {input_dir}")
            template_path = template_file(record / "template")
            now = state.get("mode") == "now"  # ADR-068: only the correction windows, read at once
            command = self.worker_command() + [
                "-i", str(input_dir), "--outputDir", str(record), "--template", str(template_path),
                "--handwritingOnly", "--hwEngine", "ai-batch-checks" if now else "ai-batch", "--aiBatchDir", str(batch_dir),
                "--infoThreads", str(int(state.get("infoThreads") or 8)),
                "--resourceConfig", str(self.resource_config()),
                "--hwRecord", str(record / "sheets.jsonl"),
            ]
            env = os.environ.copy()
            env.pop("GEMINI_API_KEY", None)  # packing never talks to Google
            cancelled = False
            _keep_log(log_path)
            # Only what was added to the log is read each time: it has a line a sheet (ADR-056's log_follow).
            counted, words = LastMatch(self.progress_pattern), LastMatch(PACKING_WORDS)
            with log_path.open("ab") as stream:
                process = subprocess.Popen(command, cwd=str(self.project_root), stdout=stream, stderr=subprocess.STDOUT, env=env, **self.popen_options)
                untie = end_with_agent(process)
                while process.poll() is None:
                    time.sleep(0.3)
                    lock.touch()
                    found = counted.last(log_path)
                    if found:
                        self._packing[name] = {"done": int(found[0]), "total": int(found[1])}
                    self._packing_words[name] = (words.last(log_path) or ("",))[0]
                    if cancel_path(folder).exists() or self._stop.is_set():
                        cancelled = True
                        self.terminate(process)
                        break
                if cancelled:
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        pass
                untie()
            if cancelled and self._stop.is_set() and not cancel_path(folder).exists():
                return  # the agent is stopping: packed again at the next start
            fresh = read_state_now(folder)
            if fresh is not UNREAD and fresh:
                state = fresh  # else the state read first: this agent holds the run's lock, nobody wrote it since
            if cancelled or cancel_path(folder).exists():
                self._finish(folder, state, cancelled=True)
                return
            if process.returncode != 0:
                raise RuntimeError(f"Packing the sheets for Google stopped: {_why_stopped(log_path, process.returncode)}")
            manifest = _json_now(batch_dir / ai_batch.MANIFEST_FILE)
            while manifest is UNREAD:  # held by another program: read again, never packed again (ADR-074)
                self._packing_words[name] = "The list of the packed sheets is open in another program; it is read again in a moment"
                lock.touch()
                if self._stop.wait(READ_AGAIN):
                    return
                if cancel_path(folder).exists():
                    self._finish(folder, state, cancelled=True)
                    return
                manifest = _json_now(batch_dir / ai_batch.MANIFEST_FILE)
            if manifest is None:
                raise RuntimeError("Packing the sheets for Google left no manifest.")
            ai_batch.mark_image_changed(folder, manifest)
            self.invalidate(folder)
            state.update(
                sheets=int(manifest.get("total") or 0) - int(manifest.get("notSent") or 0),
                notSent=int(manifest.get("notSent") or 0),
                parts=[self._new_part(part, manifest, at_once(state)) for part in manifest.get("parts") or []],
            )
            if manifest.get("checks"):  # correction windows sent to AI (ADR-066), counted apart from the sheets
                state["checks"] = int(manifest.get("checks") or 0) - int(manifest.get("checksNotSent") or 0)
                state["checksNotSent"] = int(manifest.get("checksNotSent") or 0)
            if manifest.get("valueColumns"):  # the corrected values of the sheets AI marks (ADR-068): asked after
                state["values"] = 0
            state.pop("notPacked", None)
            why = ""
            if state["notSent"] or state.get("checksNotSent"):
                state["notPacked"] = _not_packed(manifest)
                why = "; not packed: " + ", ".join(f"{count:,} ({reason.rstrip('.')})" for reason, count in sorted(state["notPacked"].items(), key=lambda item: -item[1])[:3])
            if not state["parts"]:
                state["message"] = ("No sheet has a value to read with AI" if not state["notSent"] else "No sheet could be packed for Google") \
                    if not (now or manifest.get("windowsOnly")) else "No correction window to check with AI"
                state["message"] += why
                self._finish(folder, state, nothing=True)
                return
            state["state"] = "reading" if at_once(state) else "sending"
            state["message"] = "Checking the correction windows with AI now" if now \
                else "Reading the sheets AI could not read, now" if state.get("mode") == "failed" \
                else "Sending the correction windows to Google" if state.get("windowsOnly") else "Sending the sheets to Google"
            state["message"] += why
            self._note_list(folder, state, manifest)
            self._save(folder, state)
        except Exception as exc:
            log.exception("Packing a Google batch failed")
            state = None if isinstance(exc, StateUnread) else read_state_now(folder)
            if state and state is not UNREAD:  # a state not read just now is never written over
                state.update(state="error", errorFrom="packing", message=str(exc)[:600])
                self._save(folder, state)
        finally:
            with self._lock:
                self._packing_now.discard(name)
                self._packing.pop(name, None)
                self._packing_words.pop(name, None)
            self._wake.set()

    @staticmethod
    def _new_part(part: Dict[str, Any], manifest: Dict[str, Any], now: bool) -> Dict[str, Any]:
        """A part of the manifest as the batch's state follows it: ready to send to Google, or (``now``, ADR-068) to read
        at once at the full price, every request of it (the at-once step that reads what Google did not answer)."""
        entry = {"part": part["part"], "file": part["file"], "sheets": part["sheets"], "bytes": part["bytes"], "step": "ready", "nextCheck": 0,
                 **({"kind": part["kind"]} if part.get("kind") else {})}
        if now:
            entry.update(step="fallback", fallback=sorted(ai_batch.part_keys(manifest, part["part"])), fallbackReasons={"read now": part["sheets"]})
        return entry

    @staticmethod
    def _list_stamp(folder: Path, state: Dict[str, Any]) -> Optional[List[int]]:
        try:
            stat = os.stat(ai_batch.batch_root(folder) / str(state.get("id")) / ai_batch.MANIFEST_FILE)
        except OSError:
            return None
        return [stat.st_mtime_ns, stat.st_size]

    def _note_list(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any]) -> None:
        """Keep in the state what a round that only sends and checks needs of the list of the packed sheets, with the
        list's own size and time: such a round (one every few seconds while a large batch is at Google) then leaves the
        list alone. It is 218 MB at 2.8 lakh sheets, 1.4 s and 1 GB for each reading (ADR-074)."""
        state["packedList"] = {"stamp": self._list_stamp(folder, state), "run": manifest.get("run"), "model": manifest.get("model"),
                               "valueColumns": bool(manifest.get("valueColumns"))}

    @staticmethod
    def _answers_in(state: Dict[str, Any], noted: Dict[str, Any]) -> bool:
        """Whether something is there to lay over the readings, to read now, or to ask next: the whole list is needed."""
        return any(part.get("step") in ("downloading", "answered", "fallback")
                   or (noted.get("valueColumns") and part.get("kind") == "correction" and part.get("step") == "merged" and not part.get("valuesPacked"))
                   for part in state.get("parts") or [])

    def _values_round(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any]) -> None:
        """The corrected values (ADR-068): for every part of correction windows whose verdicts are in, the sheets AI
        marked get a values request (``ai_batch.pack_values``: made from the packed verdict request, the same picture),
        in new parts sent like the others (read at once in a "now" batch). The batch is finished, and its files
        written, only when those are in too. Also puts in the state parts the manifest got but the state did not (a stop
        between the two writes). Nothing for a batch that asks for no values, or that is being cancelled."""
        if not manifest.get("valueColumns"):
            return
        now = at_once(state)
        parts = state.setdefault("parts", [])
        known = {int(part["part"]) for part in parts}
        missing = [part for part in manifest.get("parts") or [] if int(part["part"]) not in known and part.get("kind") == "correction-values"]
        changed = False
        for part in missing:
            parts.append(self._new_part(part, manifest, now))
            changed = True
        if state.get("cancelRequested"):
            if changed:
                self._save(folder, state)
            return
        done = [part for part in parts if part.get("kind") == "correction" and part.get("step") == "merged" and not part.get("valuesPacked")]
        if not done:
            if changed:
                self._save(folder, state)
            return
        marked: List[str] = []
        for part in done:
            marked += list((part.get("merged") or {}).get("markedKeys") or []) + list(((part.get("now") or {}).get("merged") or {}).get("markedKeys") or [])
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        new_parts = ai_batch.pack_values(batch_dir, manifest, sorted(set(marked)))
        for part in new_parts:
            parts.append(self._new_part(part, manifest, now))
        for part in done:
            part["valuesPacked"] = True
        state["values"] = int(manifest.get("values") or 0)
        self._note_list(folder, state, manifest)
        if new_parts:
            state["state"] = "reading" if now else "sending"
            state["message"] = (f"Reading the corrected values of {sum(p['sheets'] for p in new_parts):,} sheets with AI now" if now
                                else f"Sending the corrected values of {sum(p['sheets'] for p in new_parts):,} sheets to Google")
        self._save(folder, state)

    # ------------------------------------------------------------------ cancelling

    def cancel(self, folder: Path) -> Dict[str, Any]:
        """Stop the batch: parts not answered yet are cancelled at Google; answers already downloaded
        are still used, nothing is read at full price, and the result files are written with the
        rest as read offline. Only a mark (``cancel``): the next step does it."""
        state = read_state_now(folder)
        if state is UNREAD:
            raise BatchBusy("This batch's AI batch cannot be read just now: try again in a moment.")
        if not active(state):
            raise BatchBusy("This batch has no AI batch waiting.")
        cancel_path(folder).parent.mkdir(parents=True, exist_ok=True)
        cancel_path(folder).write_text(now_text(), encoding="utf-8")
        with self._lock:
            self._forced.add(str(folder))
        self._wake.set()
        return self.state(folder) or {}

    def supersede(self, folder: Path) -> None:
        """The run is processed again into the same folder: its waiting batch is cancelled at Google
        (best effort) and forgotten, without writing result files; its answers would belong to sheets
        that are no longer there. While a step works on it, a mark (``superseded``) makes the step do it."""
        state = read_state_now(folder)
        if state is not UNREAD and not active(state):
            return
        lock = RunLock(folder)
        if state is UNREAD or not lock.acquire():  # not read just now: the mark, which the next step reads
            (ai_batch.batch_root(folder) / "superseded").write_text(now_text(), encoding="utf-8")
            with self._lock:
                self._forced.add(str(folder))
            self._wake.set()
            return
        try:
            self._supersede_held(folder)
        finally:
            lock.release()

    def _supersede_held(self, folder: Path) -> None:
        state = read_state_now(folder)
        if state is UNREAD:  # not read just now: the mark, the next step does it
            (ai_batch.batch_root(folder) / "superseded").write_text(now_text(), encoding="utf-8")
            return
        if not active(state):
            return
        api_key = (self.key() or ("", ""))[0]
        for part in state.get("parts") or []:
            if part.get("job") and part.get("step") == "submitted" and api_key:
                try:
                    gemini_batch.cancel_batch(api_key, part["job"])
                except GoogleError:
                    pass
            if part.get("step") in PART_OPEN:
                part["step"] = "cancelled"
        state.update(state="cancelled", message="The batch was processed again: its AI batch was cancelled.", finished=now_text())
        self._save(folder, state)
        cancel_path(folder).unlink(missing_ok=True)
        (ai_batch.batch_root(folder) / "superseded").unlink(missing_ok=True)
        self._drop_index(folder)

    # ------------------------------------------------------------------ the steps

    def _advance(self, folder: Path, lock: RunLock, forced: bool) -> None:
        state = read_state_now(folder)
        if state is UNREAD:
            return  # looked at again next round: never dropped for a read that failed
        if state is None or not active(state):
            self._drop_index(folder)
            return
        if state.get("state") == "packing":
            return
        if (ai_batch.batch_root(folder) / "superseded").exists():
            self._supersede_held(folder)
            return
        if cancel_path(folder).exists() and not state.get("cancelRequested"):
            state["cancelRequested"] = True
            state["message"] = "Cancelling the AI batch"
        if state.get("state") == "error":
            if not forced and not state.get("cancelRequested"):
                return
            state["state"] = state.get("errorFrom") or "sending"
            state["message"] = "Trying again"
            if state["state"] == "packing" and not state.get("cancelRequested"):
                self._save(folder, state)
                with self._lock:
                    self._forced.add(str(folder))
                return  # packed again by the next round (_schedule -> _repack)
        list_path = ai_batch.batch_root(folder) / str(state.get("id")) / ai_batch.MANIFEST_FILE
        noted = state.get("packedList") or {}
        if noted.get("stamp") and noted["stamp"] == self._list_stamp(folder, state) and not self._answers_in(state, noted):
            manifest = noted
        else:
            manifest = _json_now(list_path)
            if isinstance(manifest, dict):
                self._note_list(folder, state, manifest)
        if manifest is UNREAD:
            return  # never "the packed sheets are missing" (packed again, sent again) for a read that failed
        if manifest is None:
            sent = [part for part in state.get("parts") or [] if part.get("attempt")]  # named, so perhaps at Google
            if state.get("cancelRequested"):
                self._cancel_parts(folder, state, (self.key() or ("", ""))[0])
                self._finish(folder, state, cancelled=True)
                return
            if sent:  # packed again they would be sent, and paid for, again
                state.update(state="error", errorFrom=state.get("state"), message=(
                    f"The list of the packed sheets is missing or damaged, and {len(sent)} of the {len(state['parts'])} parts were already sent to Google: "
                    "they are not sent again, so nothing is paid twice. Cancel this AI batch to go on with the offline readings."))
                self._save(folder, state)
                return
            state.update(state="error", errorFrom="packing", message="The AI batch's packed sheets are missing: click Try again to pack them again.")
            self._save(folder, state)
            return
        from src.generic import runstore

        if str(manifest.get("run") or "") != str(runstore.read_summary(folder).get("created") or ""):
            self._supersede_held(folder)
            return
        api_key = (self.key() or ("", ""))[0]
        if state.get("cancelRequested"):
            self._cancel_parts(folder, state, api_key)
        needs_google = any(part.get("step") in ("ready", "uploaded", "sending", "creating", "submitted", "fallback") for part in state.get("parts") or [])
        if needs_google and not api_key:
            state.update(state="error", errorFrom=state.get("state") if state.get("state") != "error" else state.get("errorFrom"),
                         message="No AI key is set up on this computer. Set up AI in Settings, then click Try again.")
            self._save(folder, state)
            return
        # Every step works on all the parts at once: the parts go up and start at Google side by side, are
        # checked side by side, and the answers of all the parts that are in are laid over the readings in one go.
        for step in (self._send_parts, self._check_parts, self._merge_parts):
            if state.get("state") == "error" or self._stop.is_set():
                break
            if manifest is noted and self._answers_in(state, noted):  # answers came in with this round's checks
                manifest = _json_now(list_path)
                if not isinstance(manifest, dict):
                    self._save(folder, state)
                    return  # not read just now, or lost: the next round begins with it, as above
            step(folder, state, manifest, api_key, lock, forced)
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        for part in state.get("parts") or []:
            # A part of windows whose marked sheets' values requests are not made yet keeps its file: they are made from it
            # (ADR-068, _values_round).
            waits = (part.get("kind") == "correction" and part.get("step") == "merged" and not part.get("valuesPacked")
                     and manifest.get("valueColumns") and not state.get("cancelRequested"))
            if part.get("step") in ("merged", "cancelled") and not waits:
                (batch_dir / part["file"]).unlink(missing_ok=True)  # the large request file is no longer needed
        state["lastChecked"] = time.time()
        if state.get("state") != "error" and not self._stop.is_set():
            open_parts = [part for part in state.get("parts") or [] if part.get("step") in PART_OPEN]
            if not open_parts:
                self._finish(folder, state, cancelled=bool(state.get("cancelRequested")))
                return
            to_send = [part for part in open_parts if part.get("step") in SENDING_STEPS]
            at_google = [part for part in open_parts if part.get("step") == "submitted"]
            if not to_send and at_google and len(at_google) == len(open_parts):
                state["state"] = "waiting"
                state.setdefault("sent", now_text())
                state["message"] = "Google is reading the sheets"
            elif any(part.get("full") for part in to_send):
                state["state"] = "sending"
                state["message"] = QUEUE_FULL
            elif to_send:
                state["state"] = "sending"
                if not any(part.get("lastError") for part in to_send):
                    state["message"] = f"{len(at_google)} of {len(state['parts'])} parts at Google; {len(to_send)} still to send"
            elif any(part.get("step") in ("answered", "fallback") for part in open_parts):
                state["state"] = "reading"
        self._save(folder, state)

    def _cancel_parts(self, folder: Path, state: Dict[str, Any], api_key: str) -> None:
        """Cancel what is not answered yet: at Google when there is a key (a job created just before
        cancelling is cancelled too); answers already downloaded are still laid over the readings, and
        no sheet is read at full price."""
        unsure = [part for part in state.get("parts") or [] if part.get("step") in ("sending", "creating") and part.get("displayName")]
        if unsure and api_key:
            try:
                found = gemini_batch.find_batches(api_key, [part["displayName"] for part in unsure])
            except GoogleError:
                found = {}
            for part in unsure:
                job = found.get(part["displayName"])
                if job is not None:
                    part["job"] = gemini_batch.batch_name(job)
                    part["step"] = "submitted"
        for part in state.get("parts") or []:
            if part.get("step") == "submitted" and part.get("job") and api_key:
                try:
                    gemini_batch.cancel_batch(api_key, part["job"])
                except GoogleError:
                    pass  # it may have finished meanwhile; its answers are not used
            if part.get("step") in SENDING_STEPS + ("submitted",):
                part["step"] = "cancelled"
                if api_key:
                    self._delete_remote(api_key, part.get("inputFile"))
            elif part.get("step") == "fallback":
                part["failed"] = sorted(part.get("fallback") or [])
                part["failedReasons"] = {"Cancelled before it was read now": len(part["failed"])} if part["failed"] else {}
                part["step"] = "merged"

    def _check_interval(self, part: Dict[str, Any]) -> float:
        """How long until a part at Google is checked again: every CHECK_FAST seconds while it is new (Google
        answered the owner's parts of 250 sheets in 1-4 minutes), every CHECK_EVERY seconds after FAST_FOR."""
        since = time.time() - float(part.get("submittedAt") or 0)
        return min(self.check_every, CHECK_FAST) if since < FAST_FOR else self.check_every

    def _send_parts(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """Upload the parts that are ready and start each at Google as soon as its upload is done, up to
        UPLOADS_AT_ONCE side by side (owner's batch of 2,726 sheets, 9 November 2026: the first parts were up
        at 45 s but waited until 130 s for the last ones). Each part is named and saved as ``sending`` (or
        ``creating`` when it is uploaded already) before anything is sent: a part whose answer never came
        (the connection dropped, CRATOR stopped) is looked up by its name at the next check, never created
        twice. Only this thread changes and saves the state; the workers only send."""
        if state.get("state") == "error" or state.get("cancelRequested"):
            return
        now = time.time()
        parts = state.get("parts") or []
        for part in parts:
            if part.get("step") == "uploaded" and now - float(part.get("uploaded") or 0) > UPLOAD_MAX_AGE:
                part["step"] = "ready"  # Google has deleted (or is about to delete) the request file
        todo = [part for part in parts if part.get("step") in ("ready", "uploaded") and (forced or now >= float(part.get("nextCheck") or 0))]
        if not todo:
            return
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        model = str(manifest.get("model"))
        for part in todo:
            part["attempt"] = int(part.get("attempt") or 0) + 1
            part["displayName"] = f"crator-{state['id']}-p{part['part']}-a{part['attempt']}"
            part["step"] = "sending" if part["step"] == "ready" else "creating"
        sending = sum(int(part["sheets"]) for part in todo)
        state["message"] = f"Sending {sending:,} correction window{'s' if sending != 1 else ''} to Google" if state.get("windowsOnly") \
            else f"Sending {sending:,} sheets to Google"  # ADR-070: a corrections-only batch's requests are windows
        self._save(folder, state)  # named before anything is sent: never created twice

        guard = threading.Lock()
        uploading = [part for part in todo if part["step"] == "sending"]
        total = sum(int(part.get("bytes") or 0) for part in uploading)
        sent: Dict[int, int] = {int(part["part"]): 0 for part in uploading}
        stage: Dict[int, str] = {int(part["part"]): ("uploading" if part["step"] == "sending" else "starting") for part in todo}

        def tell() -> None:
            self._progress[str(folder)] = {"what": "send", "done": sum(sent.values()), "total": total,
                                           "uploading": sum(1 for value in stage.values() if value == "uploading"),
                                           "starting": sum(1 for value in stage.values() if value == "starting")}

        def told(number: int) -> Callable[[int, int], None]:
            def progress(done: int, _size: int) -> None:
                with guard:
                    sent[number] = done
                    tell()
                lock.touch()
            return progress

        def send(part: Dict[str, Any]):
            number = int(part["part"])
            name = part.get("inputFile") if part["step"] == "creating" else None
            if not name:
                try:
                    name = gemini_batch.upload_file(api_key, batch_dir / part["file"], f"crator-{state['id']}-p{part['part']}", progress=told(number))
                except GoogleError as exc:
                    with guard:
                        stage.pop(number, None)
                        tell()
                    return part, None, None, "upload", exc
                with guard:
                    stage[number] = "starting"
                    tell()
            try:
                job = gemini_batch.create_batch(api_key, model, name, part["displayName"])
                return part, name, job, "", None
            except GoogleError as exc:
                return part, name, None, "create", exc
            finally:
                with guard:
                    stage.pop(number, None)
                    tell()

        with guard:
            tell()
        refused: Optional[GoogleError] = None
        full = unreachable = False
        try:
            with ThreadPoolExecutor(max_workers=min(UPLOADS_AT_ONCE, len(todo)), thread_name_prefix="crator-batch-send") as pool:
                for future in as_completed([pool.submit(ai_batch_background, send, part) for part in todo]):
                    part, name, job, where, error = future.result()
                    later = time.time() + self.check_every
                    if name and part.get("inputFile") != name:
                        part.update(inputFile=name, uploaded=time.time())
                    if job is not None:
                        job_name = gemini_batch.batch_name(job)
                        if job_name:
                            part.update(step="submitted", job=job_name, submitted=now_text(), submittedAt=time.time(), full=False,
                                        google=gemini_batch.job_state(job), lastChecked=time.time())
                            part["nextCheck"] = time.time() + self._check_interval(part)
                            part.pop("lastError", None)
                        else:  # created but not named in the answer: found by its name at the next check
                            part.update(step="creating", nextCheck=later, lastError="Google did not name the batch it created")
                    elif where == "upload":
                        part.update(step="ready", nextCheck=later, lastError=str(error))
                        if error.key_refused:
                            refused = error
                        elif error.unreachable:
                            unreachable = True
                    elif error.full:
                        part.update(step="uploaded", full=True, nextCheck=later, lastError=str(error))
                        full = True
                    elif error.gone and int(part.get("reuploads") or 0) < 2:
                        # Google no longer has the uploaded file (404 "Requested entity was not found"): upload it again.
                        part.update(step="ready", nextCheck=0, reuploads=int(part.get("reuploads") or 0) + 1, lastError=str(error))
                    elif error.key_refused:
                        part.update(step="uploaded", nextCheck=later, lastError=str(error))
                        refused = error
                    elif error.unreachable:
                        # The job may exist even though its answer was lost: looked up by its name at the next check.
                        part.update(step="creating", nextCheck=later, lastError=str(error))
                        unreachable = True
                    elif error.status in (400, 404):
                        # Google refused the batch itself: its sheets are read now (the owner's choice for failures).
                        part.update(step="answered", note=f"Google refused the batch: {error}", nextCheck=0)
                        (batch_dir / ai_batch.answers_name(part["part"])).unlink(missing_ok=True)
                    else:
                        part.update(step="uploaded", nextCheck=later, lastError=str(error))
                    self._save(folder, state)
        finally:
            self._progress.pop(str(folder), None)
        lock.touch()
        if refused is not None:
            state.update(state="error", errorFrom="sending",
                         message=f"Google refused the AI key ({refused}). Check the key in Settings, then click Try again.")
        elif full:
            state.update(state="sending", message=QUEUE_FULL)
        elif unreachable:
            state["message"] = "Google could not be reached; CRATOR tries again at the next check"
        self._save(folder, state)

    def _check_parts(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """Ask Google about the parts that are due, side by side; a part named but whose creation was never
        confirmed is looked up by its name; the answers of the parts that are finished are downloaded, side
        by side. Only this thread changes and saves the state."""
        now = time.time()
        parts = state.get("parts") or []
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])

        def due(part: Dict[str, Any]) -> bool:
            return forced or now >= float(part.get("nextCheck") or 0)

        unsure = [part for part in parts if part.get("step") in ("sending", "creating") and part.get("displayName") and due(part)]
        if unsure:
            try:
                found = gemini_batch.find_batches(api_key, [part["displayName"] for part in unsure])
            except GoogleError as exc:
                for part in unsure:
                    part.update(nextCheck=time.time() + self.check_every, lastError=str(exc))
                state["message"] = "Google could not be reached; CRATOR tries again at the next check"
                self._save(folder, state)
                unsure = []
                found = {}
            for part in unsure:
                job = found.get(part["displayName"])
                if job is not None:
                    part.update(step="submitted", job=gemini_batch.batch_name(job), submitted=now_text(), submittedAt=time.time(), full=False,
                                nextCheck=0)
                else:
                    part["step"] = "uploaded" if part.get("inputFile") else "ready"
                    part["nextCheck"] = 0  # not created: sent at the next round
            self._save(folder, state)
        waiting = [part for part in parts if part.get("step") == "submitted" and due(part)]
        if waiting:
            def ask(part: Dict[str, Any]):
                try:
                    return part, gemini_batch.get_batch(api_key, part["job"]), None
                except GoogleError as exc:
                    if exc.gone or (exc.status == 400 and "batch name" in str(exc).lower()):
                        return part, {"state": "FAILED", "error": {"message": "Google no longer has this batch"}}, None
                    return part, None, exc

            with ThreadPoolExecutor(max_workers=min(UPLOADS_AT_ONCE, len(waiting)), thread_name_prefix="crator-batch-check") as pool:
                answers = list(pool.map(lambda part: ai_batch_background(ask, part), waiting))  # background work: patient reads
            for part, job, error in answers:
                if error is not None:
                    part["nextCheck"] = time.time() + self._check_interval(part)
                    part["lastError"] = str(error)
                    if error.key_refused:
                        state.update(state="error", errorFrom="waiting",
                                     message=f"Google refused the AI key ({error}). Check the key in Settings, then click Try again.")
                    elif error.unreachable:
                        state["message"] = "Google could not be reached; CRATOR tries again at the next check"
                    continue
                part["lastChecked"] = time.time()
                part["checks"] = int(part.get("checks") or 0) + 1
                part["nextCheck"] = time.time() + self._check_interval(part)
                part.pop("lastError", None)
                google = gemini_batch.job_state(job)
                part["google"] = google
                part["googleCounts"] = gemini_batch.job_counts(job)
                if google not in gemini_batch.FINISHED_STATES:
                    continue
                part["googleEnded"] = now_text()
                output = gemini_batch.answer_file(job)
                answers_path = batch_dir / ai_batch.answers_name(part["part"])
                if google in ("SUCCEEDED", "PARTIALLY_SUCCEEDED") and output:
                    part.update(outputFile=output, step="downloading")
                elif google in ("SUCCEEDED", "PARTIALLY_SUCCEEDED") and gemini_batch.inlined_responses(job):
                    ai_batch.write_inlined_answers(job, answers_path)
                    part["step"] = "answered"
                else:
                    answers_path.unlink(missing_ok=True)
                    reason = gemini_batch.job_error(job)
                    part["note"] = {
                        "FAILED": "Google's batch failed", "EXPIRED": "Google's batch expired (48 hours)",
                        "CANCELLED": "Google's batch was cancelled",
                    }.get(google, f"Google's batch ended ({google})") + (f": {reason}" if reason else "")
                    part["step"] = "answered"
                if part["step"] == "answered":
                    self._delete_remote(api_key, part.get("inputFile"))
            self._save(folder, state)
        downloading = [part for part in parts if part.get("step") == "downloading"]
        if not downloading:
            return
        state["state"] = "reading"
        state["message"] = "Downloading AI's answers"
        self._save(folder, state)

        def fetch(part: Dict[str, Any]):
            try:
                gemini_batch.download_file(api_key, part["outputFile"], batch_dir / ai_batch.answers_name(part["part"]))
                return part, None
            except GoogleError as exc:
                return part, exc

        with ThreadPoolExecutor(max_workers=min(UPLOADS_AT_ONCE, len(downloading)), thread_name_prefix="crator-batch-fetch") as pool:
            fetched = list(pool.map(lambda part: ai_batch_background(fetch, part), downloading))  # background work
        for part, error in fetched:
            if error is None:
                part["step"] = "answered"
            elif error.gone:
                # Deleted at Google (it keeps them 48 hours): its sheets are read now instead.
                (batch_dir / ai_batch.answers_name(part["part"])).unlink(missing_ok=True)
                part.update(step="answered", note="Google had deleted the answers; the sheets were read now")
            else:
                part.update(nextCheck=time.time() + self.check_every, lastError=str(error))
                state["message"] = "Google could not be reached; CRATOR tries again at the next check"
                continue
            self._delete_remote(api_key, part.get("inputFile"))
        lock.touch()
        self._save(folder, state)

    def _merge_parts(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """``_merge_answered``, then the corrected values of the windows AI marked (ADR-068, ``_values_round``); a
        values round a stop left undone is made first."""
        self._values_round(folder, state, manifest)
        self._merge_answered(folder, state, manifest, api_key, lock, forced)
        if not self._stop.is_set():
            self._values_round(folder, state, manifest)

    def _merge_answered(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """Lay the answers of every part that is in over the readings in one go (one load and one write of
        the run, not one per part), then read at once, at the full price, the sheets Google did not answer,
        all parts together, and lay those over the readings in one go too."""
        parts = state.get("parts") or []
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        answered = [part for part in parts if part.get("step") == "answered"]
        if answered:
            state["state"] = "reading"
            state["message"] = "Laying AI's answers over the offline readings"
            self._save(folder, state)
            read_all: Dict[str, Any] = {}
            for part in answered:
                answers, file_counts = ai_batch.read_answer_file(batch_dir / ai_batch.answers_name(part["part"]))
                read, missing, tokens = ai_batch.parse_answers(manifest, ai_batch.part_keys(manifest, part["part"]), answers)
                part.update(tokens=tokens, fileCounts=file_counts, fallback=sorted(missing), fallbackReasons=_reasons(missing))
                read_all.update(read)
            self.invalidate(folder)
            note_files_behind(folder, "AI's answers of the Google batch")  # until the files show them (review F1)
            merged = ai_batch.merge_answers(folder, manifest, read_all)
            self.invalidate(folder)
            for part in answered:
                part["merged"] = ai_batch.part_counts(merged, ai_batch.part_keys(manifest, part["part"]))
                part["step"] = "fallback" if part.get("fallback") else "merged"
                if part.get("outputFile"):
                    self._delete_remote(api_key, part["outputFile"])
            lock.touch()
            self._save(folder, state)
        if state.get("cancelRequested"):
            for part in parts:
                if part.get("step") == "fallback":
                    part["failed"] = sorted(part.get("fallback") or [])
                    part["step"] = "merged"
            return
        later = [part for part in parts if part.get("step") == "fallback"]
        if not later or self._stop.is_set():
            return
        keys = [key for part in later for key in part.get("fallback") or []]
        state["state"] = "reading"
        if state.get("mode") == "now":  # ADR-068: a run's correction windows, then their values, read at once
            values = sum(1 for key in keys if str(key).endswith("v"))
            state["message"] = (f"Reading the corrected values of {values:,} sheet{'s' if values != 1 else ''} with AI now" if values
                                else f"Checking {len(keys):,} correction window{'s' if len(keys) != 1 else ''} with AI now")
        elif state.get("mode") == "failed":  # ADR-071: the sheets the finished batch could not read, at once
            state["message"] = f"Reading {len(keys):,} request{'s' if len(keys) != 1 else ''} of the sheets AI could not read, now (full price)"
        else:
            state["message"] = f"Reading {len(keys):,} sheet{'s' if len(keys) != 1 else ''} Google did not answer, now (full price)"
        self._save(folder, state)
        from src.utils.ai_rate import clamp_at_once

        def reading_now(done: int, total: int) -> None:
            self._progress[str(folder)] = {"what": "now", "done": done, "total": total}
            lock.touch()

        try:
            answers = ai_batch.realtime_answers(
                api_key, batch_dir, manifest, keys, clamp_at_once(int(state.get("infoThreads") or 8)), self._stop,
                progress=reading_now, answers_path=batch_dir / ai_batch.NOW_FILE,
            )
        finally:
            self._progress.pop(str(folder), None)
        if self._stop.is_set():
            return  # the agent is stopping: the answers so far are saved, the rest is read at the next start
        read_all = {}
        for part in later:
            read, missing, tokens = ai_batch.parse_answers(manifest, list(part.get("fallback") or []), answers)
            part.update(nowTokens=tokens, failed=sorted(missing), failedReasons=_reasons(missing))
            part["now"] = {"sheets": len(part.get("fallback") or []), "read": len(read)}
            read_all.update(read)
        self.invalidate(folder)
        note_files_behind(folder, "AI's answers of the Google batch")  # until the files show them (review F1)
        merged = ai_batch.merge_answers(folder, manifest, read_all)
        self.invalidate(folder)
        for part in later:
            part["now"]["merged"] = ai_batch.part_counts(merged, list(part.get("fallback") or []))
            part["step"] = "merged"
        lock.touch()
        self._save(folder, state)

    def _delete_remote(self, api_key: str, name: Optional[str]) -> None:
        if not name or not api_key:
            return
        try:
            gemini_batch.delete_file(api_key, name)
        except GoogleError:
            pass  # Google deletes it after 48 hours anyway

    # ------------------------------------------------------------------ finishing

    def _finish(self, folder: Path, state: Dict[str, Any], cancelled: bool = False, nothing: bool = False) -> None:
        """Every part merged (or the batch cancelled): count, write the result files, move the run up."""
        from src.generic import runstore
        from src.generic.ai_batch import cost_usd
        from src.generic.handwriting_plan import record_in_summary

        manifest = ai_batch.read_json(ai_batch.batch_root(folder) / str(state.get("id")) / ai_batch.MANIFEST_FILE) or {}
        model = str(manifest.get("model") or "")
        result = {"sheets": 0, "values": 0, "skipped": 0, "now": 0, "failed": 0, "notSent": int(state.get("notSent") or 0),
                  "tokens": {"batchIn": 0, "batchOut": 0, "nowIn": 0, "nowOut": 0}}
        # The sheets AI marked whose values request got no answer at all (Google and the at-once read failed it, or the
        # batch was cancelled between its rounds): the details AI's verdict named are named unclear (ADR-068 decision 10).
        marked = [key for part in state.get("parts") or [] if part.get("kind") == "correction"
                  for key in list((part.get("merged") or {}).get("markedKeys") or []) + list(((part.get("now") or {}).get("merged") or {}).get("markedKeys") or [])]
        if marked and manifest.get("valueColumns"):
            try:
                result["valuesNotRead"] = ai_batch.name_values_not_read(folder, manifest, marked)
                self.invalidate(folder)
            except Exception:  # the batch still ends and writes its files: the values' columns stay blank, nothing named
                log.exception("The sheets whose corrected values got no answer could not be named in %s", folder)
        notes = []
        for part in state.get("parts") or []:
            merged = part.get("merged") or {}
            now = part.get("now") or {}
            later = now.get("merged") or {}
            if part.get("kind") == "correction":  # correction windows (ADR-066): counted apart; their tokens below
                result["checks"] = result.get("checks", 0) + int(merged.get("sheets") or 0) + int(later.get("sheets") or 0)
                result["checksMarked"] = result.get("checksMarked", 0) + int(merged.get("marked") or 0) + int(later.get("marked") or 0)
                result["checksNow"] = result.get("checksNow", 0) + int(now.get("sheets") or 0)
                result["checksFailed"] = result.get("checksFailed", 0) + len(part.get("failed") or [])
                result["checksSkipped"] = result.get("checksSkipped", 0) + int(merged.get("skipped") or 0) + int(later.get("skipped") or 0)
                for name, field in (("batchIn", "tokens"), ("nowIn", "nowTokens")):
                    result["tokens"][name] += int((part.get(field) or {}).get("in") or 0)
                    result["tokens"][name.replace("In", "Out")] += int((part.get(field) or {}).get("out") or 0)
                continue
            if part.get("kind") == "correction-values":  # their corrected values (ADR-068): counted apart too
                result["valueSheets"] = result.get("valueSheets", 0) + int(merged.get("sheets") or 0) + int(later.get("sheets") or 0)
                # none of the five corrected (the correction is elsewhere): the task master's side information
                result["valuesNone"] = result.get("valuesNone", 0) + int(merged.get("none") or 0) + int(later.get("none") or 0)
                result["valuesUnclear"] = result.get("valuesUnclear", 0) + int(merged.get("unclear") or 0) + int(later.get("unclear") or 0)
                result["valuesNow"] = result.get("valuesNow", 0) + int(now.get("sheets") or 0)
                result["valuesFailed"] = result.get("valuesFailed", 0) + len(part.get("failed") or [])
                result["valuesSkipped"] = result.get("valuesSkipped", 0) + int(merged.get("skipped") or 0) + int(later.get("skipped") or 0)
                for name, field in (("batchIn", "tokens"), ("nowIn", "nowTokens")):
                    result["tokens"][name] += int((part.get(field) or {}).get("in") or 0)
                    result["tokens"][name.replace("In", "Out")] += int((part.get(field) or {}).get("out") or 0)
                continue
            result["sheets"] += int(merged.get("sheets") or 0) + int(later.get("sheets") or 0)
            result["values"] += int(merged.get("values") or 0) + int(later.get("values") or 0)
            result["skipped"] += int(merged.get("skipped") or 0) + int(later.get("skipped") or 0)
            result["now"] += int(now.get("sheets") or 0)
            result["failed"] += len(part.get("failed") or [])
            result["tokens"]["batchIn"] += int((part.get("tokens") or {}).get("in") or 0)
            result["tokens"]["batchOut"] += int((part.get("tokens") or {}).get("out") or 0)
            result["tokens"]["nowIn"] += int((part.get("nowTokens") or {}).get("in") or 0)
            result["tokens"]["nowOut"] += int((part.get("nowTokens") or {}).get("out") or 0)
            if part.get("note"):
                notes.append(str(part["note"]))
        tokens = result["tokens"]
        result["costUsd"] = round(cost_usd(model, tokens["batchIn"], tokens["batchOut"], True) + cost_usd(model, tokens["nowIn"], tokens["nowOut"], False), 4)
        result["notes"] = notes
        state["result"] = result
        state["state"] = "finishing"
        state["message"] = "Writing the result files"
        self._save(folder, state)
        warnings: List[str] = []
        try:
            summary = runstore.read_summary(folder)
            previous = summary.get("handwriting") if isinstance(summary.get("handwriting"), dict) else {}
            updated = dict(previous)
            before = previous.get("aiBatch") if isinstance(previous.get("aiBatch"), dict) else None
            if state.get("mode") == "failed" and before:
                updated["aiBatch"] = added_to_record(before, state, result)  # ADR-071: the same batch's sheets, read now
            else:
                updated["aiBatch"] = {
                    "id": state.get("id"), "sheetsRead": result["sheets"], "valuesFromAi": result["values"],
                    "readNow": result["now"], "failed": result["failed"], "costUsd": result["costUsd"],
                    "cancelled": cancelled, "when": now_text(),
                    **({"correctionChecks": result["checks"], "correctionMarked": result.get("checksMarked", 0)} if "checks" in result else {}),
                    **({"correctionValues": result["valueSheets"], "correctionValuesNone": result.get("valuesNone", 0),
                        "correctionValuesUnclear": result.get("valuesUnclear", 0)} if "valueSheets" in result else {}),
                    **({"correctionValuesNotRead": result["valuesNotRead"]} if result.get("valuesNotRead") else {}),
                    **({"mode": "now"} if state.get("mode") == "now" else {}),
                }
                if before:  # ADR-071: a batch sent again keeps what the earlier one read and cost (8 December lost it)
                    updated["aiBatch"]["earlier"] = list(before.get("earlier") or []) + [{k: v for k, v in before.items() if k != "earlier"}]
            record_in_summary(folder, updated)
            self.invalidate(folder)

            def waiting() -> None:
                if state.get("message") != WAITING_WORDS:
                    state["message"] = WAITING_WORDS
                    self._save(folder, state)

            written = self.build_outputs(folder, list(state.get("formats") or ["csv", "xlsx"]), waiting)
            warnings.extend(written.get("fileWarnings") or [])
            if written.get("accessWarning"):
                warnings.append(f"Access database was not created: {written['accessWarning']}")
            self.on_written(written)
            state["filesWritten"] = True
        except PermissionError as exc:
            warnings.append(f"A result file is open in another program (Excel?): close it and click Save result files. ({exc})")
        except Exception as exc:
            # AI's answers are in the record (paid for and kept): files that cannot be written never make the batch
            # look failed or read again (review F1); Results says what the files do not show (note_files_behind).
            log.exception("The result files of %s could not be written after its Google batch", folder)
            warnings.append(f"AI's answers are saved, but the result files were not written ({str(exc).strip() or exc.__class__.__name__}): "
                            "click Save result files to write them.")
        if result["sheets"]:
            self.count("use.readWithAiBatchSheets", int(result["sheets"]))
        try:
            self.registry.add(folder)
        except Exception:
            pass
        state["warnings"] = warnings
        state["state"] = "nothing" if nothing else ("cancelled" if cancelled else "done")
        state["finished"] = now_text()
        if cancelled:
            state["message"] = "The AI batch was cancelled; the result files hold what was read"
        elif not nothing:
            state["message"] = "AI's answers are in"
        self._save(folder, state)
        cancel_path(folder).unlink(missing_ok=True)
        self._drop_index(folder)
