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

from src.generic import ai_batch
from src.generic import gemini_batch
from src.generic.gemini_batch import GoogleError

log = logging.getLogger(__name__)

STATE_FILE = "state.json"
CANCEL_FILE = "cancel"
INDEX_FILE = "ai_batches.json"
CHECK_EVERY = 120.0  # the owner: every two minutes
TICK = 3.0
UPLOAD_MAX_AGE = 40 * 3600.0  # Google deletes files after 48 hours: an older upload is sent again
UPLOADS_AT_ONCE = 4  # parts uploaded side by side (one upload runs at about a third of the line's speed)
LOCK_STALE = 20 * 60.0
# A batch whose state is one of these is finished: nothing more happens to it.
FINISHED = ("done", "cancelled", "nothing")
# Steps of a part that still wait for Google or for this agent.
PART_OPEN = ("ready", "uploaded", "creating", "submitted", "answered", "fallback")
WAITING_STEPS = ("ready", "uploaded", "submitted")
QUEUE_FULL = "Google's queue for this AI key is full: the sheets are sent when there is room"


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat()


def state_path(folder: Path) -> Path:
    return ai_batch.batch_root(folder) / STATE_FILE


def cancel_path(folder: Path) -> Path:
    return ai_batch.batch_root(folder) / CANCEL_FILE


def read_state(folder: Path) -> Optional[Dict[str, Any]]:
    return ai_batch.read_json(state_path(folder))


def active(state: Optional[Dict[str, Any]]) -> bool:
    return bool(state) and state.get("state") not in FINISHED


def brief(state: Optional[Dict[str, Any]], *, check_every: float = CHECK_EVERY, checking: bool = False, cancelling: bool = False) -> Optional[Dict[str, Any]]:
    """What the screens show of a batch (the Results list, the review screen, the Process screen)."""
    if not state:
        return None
    parts = state.get("parts") or []
    waiting = [part for part in parts if part.get("step") == "submitted"]
    google = sorted({str(part.get("google") or "") for part in waiting} - {""})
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
        "parts": len(parts),
        "partsDone": sum(1 for part in parts if part.get("step") in ("merged", "cancelled")),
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


class BatchBusy(RuntimeError):
    """The run cannot start a batch now (one is waiting, or its handwriting is being read)."""


class RunLock:
    """One agent and one thread at a time works on a run's batch (two CRATOR windows, a test agent
    beside the app): a lock file created exclusively, taken over when its holder stopped long ago."""

    def __init__(self, folder: Path) -> None:
        self.path = ai_batch.batch_root(folder) / "lock"
        self.held = False

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _attempt in range(2):
            try:
                handle = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                with os.fdopen(handle, "w", encoding="utf-8") as stream:
                    stream.write(f"{os.getpid()} {time.time():.0f}")
                self.held = True
                return True
            except FileExistsError:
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
            try:
                self.path.unlink()
            except OSError:
                pass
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
        self._forced: set = set()  # Check now: the next step checks Google at once
        self._checking: set = set()  # ... and the screens say "Checking"
        self._packing: Dict[str, Any] = {}
        self._progress: Dict[str, Any] = {}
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
        try:
            items = json.loads(self.index_path.read_text(encoding="utf-8"))
            return [str(item) for item in items if isinstance(item, str)]
        except (OSError, ValueError, TypeError):
            return []

    def _set_index(self, items: List[str]) -> None:
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        unique: Dict[str, str] = {}
        for item in items:
            unique.setdefault(os.path.normcase(item), item)
        temp = self.index_path.with_name(f"{self.index_path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
        temp.write_text(json.dumps(sorted(unique.values()), ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.index_path)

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
        ai_batch.write_json(state_path(folder), state)

    def state(self, folder: Path) -> Optional[Dict[str, Any]]:
        name = str(folder)
        state = read_state(folder)
        if state and state.get("state") == "packing" and name in self._packing:
            state["packed"] = self._packing[name]
        if state and name in self._progress:
            state["progress"] = self._progress[name]
        return brief(state, check_every=self.check_every, checking=name in self._checking,
                     cancelling=active(state) and cancel_path(folder).exists())

    def is_active(self, folder: Path) -> bool:
        return active(read_state(folder))

    # ------------------------------------------------------------------ the checking thread

    def start_thread(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="crator-ai-batches", daemon=True)
        self._thread.start()

    def stop_thread(self) -> None:
        """The agent stops: the batches go on at Google and are checked again at the next start."""
        self._stop.set()
        self._wake.set()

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
        name = str(folder)
        with self._lock:
            if name in self._busy or name in self._packing_now:
                return
            state = read_state(folder)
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
                self._pool.submit(self._repack, folder)
                return
            if state.get("state") == "error" and not forced:
                return
            if not forced and not self._due(state, folder):
                return
            self._busy.add(name)
            self._forced.discard(name)
        self._pool.submit(self._advance_safely, folder, forced)

    def _due(self, state: Dict[str, Any], folder: Path) -> bool:
        now = time.time()
        if cancel_path(folder).exists() or state.get("cancelRequested"):
            return True
        for part in state.get("parts") or []:
            step = part.get("step")
            if step in ("answered", "fallback", "creating"):
                return True
            if step in WAITING_STEPS and now >= float(part.get("nextCheck") or 0):
                return True
        return not any(part.get("step") in PART_OPEN for part in state.get("parts") or [])

    def check(self, folder: Optional[Path] = None) -> int:
        """Check now (the screens' Check now / Try again): this run's batch, or every waiting batch.
        Only a signal: the step that runs next checks Google at once."""
        folders = [Path(folder)] if folder is not None else self.waiting_runs()
        count = 0
        for item in folders:
            if not active(read_state(item)):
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
            state = read_state(folder) or {}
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

    def start(self, folder: Path, formats: List[str], info_threads: int, origin: str = "results") -> Dict[str, Any]:
        """Pack the run's sheets for Google and send them (in the background); the batch's state."""
        folder = Path(folder)
        name = str(folder)
        with self._lock:
            current = read_state(folder)
            if name in self._busy or name in self._packing_now:
                raise BatchBusy("This batch's AI batch is busy: try again in a moment.")
            if active(current):
                if current.get("state") == "error":
                    raise BatchBusy("This batch's AI batch stopped with an error: click Try again, or cancel it first.")
                raise BatchBusy("This batch is already waiting for AI's answers from Google.")
            if self.handwriting_busy(folder):
                raise BatchBusy("This batch's handwriting is being read now: send it to AI when that is done.")
            if current and current.get("id"):
                shutil.rmtree(ai_batch.batch_root(folder) / str(current["id"]), ignore_errors=True)  # the large request files go
            cancel_path(folder).unlink(missing_ok=True)
            state = {
                "format": 1, "id": uuid.uuid4().hex[:12], "state": "packing", "message": "Packing the sheets for Google",
                "created": now_text(), "origin": origin, "formats": list(formats), "infoThreads": int(info_threads),
                "sheets": 0, "parts": [], "result": {}, "filesWritten": False, "warnings": [], "packStarted": time.time(),
            }
            ai_batch.batch_root(folder).mkdir(parents=True, exist_ok=True)
            self._save(folder, state)
            self._add_index(folder)
            self._packing_now.add(name)
            self._packing[name] = {"done": 0, "total": 0}
        threading.Thread(target=self._pack_new, args=(folder,), name="crator-ai-batch-pack", daemon=True).start()
        return self.state(folder) or {}

    def _pack_new(self, folder: Path) -> None:
        lock = RunLock(folder)
        try:
            if not lock.acquire():
                with self._lock:
                    self._packing_now.discard(str(folder))
                return  # another agent has the run (it packs it at its next round)
            self._pack(folder, lock)
        finally:
            lock.release()

    def _repack(self, folder: Path) -> None:
        """Pack again: a packing that failed (Try again) or that the agent's stop cut short."""
        name = str(folder)
        lock = RunLock(folder)
        try:
            if not lock.acquire():
                return  # another agent is packing it
            with self._lock:
                state = read_state(folder)
                if not active(state) or state.get("state") != "packing" or name in self._packing_now:
                    return
                state.update(message="Packing the sheets for Google", packStarted=time.time(), parts=[])
                state.pop("errorFrom", None)
                self._save(folder, state)
                self._packing_now.add(name)
                self._packing[name] = {"done": 0, "total": 0}
            self._pack(folder, lock)
        finally:
            lock.release()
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

            state = read_state(folder) or {}
            batch_dir = ai_batch.batch_root(folder) / str(state.get("id"))
            batch_dir.mkdir(parents=True, exist_ok=True)
            log_path = batch_dir / "pack.log"
            summary = runstore.read_summary(folder)
            input_dir = Path(summary.get("inputDir") or "")
            if not input_dir.is_dir():
                raise RuntimeError(f"The original input folder is no longer available: {input_dir}")
            template_path = template_file(record / "template")
            command = self.worker_command() + [
                "-i", str(input_dir), "--outputDir", str(record), "--template", str(template_path),
                "--handwritingOnly", "--hwEngine", "ai-batch", "--aiBatchDir", str(batch_dir),
                "--infoThreads", str(int(state.get("infoThreads") or 8)),
                "--resourceConfig", str(self.resource_config()),
                "--hwRecord", str(record / "sheets.jsonl"),
            ]
            env = os.environ.copy()
            env.pop("GEMINI_API_KEY", None)  # packing never talks to Google
            cancelled = False
            with log_path.open("wb") as stream:
                process = subprocess.Popen(command, cwd=str(self.project_root), stdout=stream, stderr=subprocess.STDOUT, env=env, **self.popen_options)
                while process.poll() is None:
                    time.sleep(0.3)
                    lock.touch()
                    text = log_path.read_text(encoding="utf-8", errors="ignore") if log_path.exists() else ""
                    found = self.progress_pattern.findall(text)
                    if found:
                        self._packing[name] = {"done": int(found[-1][0]), "total": int(found[-1][1])}
                    if cancel_path(folder).exists() or self._stop.is_set():
                        cancelled = True
                        self.terminate(process)
                        break
                if cancelled:
                    try:
                        process.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        pass
            if cancelled and self._stop.is_set() and not cancel_path(folder).exists():
                return  # the agent is stopping: packed again at the next start
            state = read_state(folder) or {}
            if cancelled or cancel_path(folder).exists():
                self._finish(folder, state, cancelled=True)
                return
            if process.returncode != 0:
                raise RuntimeError("Packing the sheets for Google stopped with an error (see pack.log in .crator/ai-batch).")
            manifest = ai_batch.read_json(batch_dir / ai_batch.MANIFEST_FILE)
            if manifest is None:
                raise RuntimeError("Packing the sheets for Google left no manifest.")
            ai_batch.mark_image_changed(folder, manifest)
            self.invalidate(folder)
            state.update(
                sheets=int(manifest.get("total") or 0) - int(manifest.get("notSent") or 0),
                notSent=int(manifest.get("notSent") or 0),
                parts=[
                    {"part": part["part"], "file": part["file"], "sheets": part["sheets"], "bytes": part["bytes"], "step": "ready", "nextCheck": 0}
                    for part in manifest.get("parts") or []
                ],
            )
            if not state["parts"]:
                state["message"] = "No sheet has a value to read with AI" if not state["notSent"] else "No sheet could be packed for Google"
                self._finish(folder, state, nothing=True)
                return
            state["state"] = "sending"
            state["message"] = "Sending the sheets to Google"
            self._save(folder, state)
        except Exception as exc:
            log.exception("Packing a Google batch failed")
            state = read_state(folder) or {}
            if state:
                state.update(state="error", errorFrom="packing", message=str(exc)[:300])
                self._save(folder, state)
        finally:
            with self._lock:
                self._packing_now.discard(name)
                self._packing.pop(name, None)
            self._wake.set()

    # ------------------------------------------------------------------ cancelling

    def cancel(self, folder: Path) -> Dict[str, Any]:
        """Stop the batch: parts not answered yet are cancelled at Google; answers already downloaded
        are still used, nothing is read at full price, and the result files are written with the
        rest as read offline. Only a mark (``cancel``): the next step does it."""
        state = read_state(folder)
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
        state = read_state(folder)
        if not active(state):
            return
        lock = RunLock(folder)
        if not lock.acquire():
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
        state = read_state(folder)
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
        state = read_state(folder)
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
        manifest = ai_batch.read_json(ai_batch.batch_root(folder) / str(state.get("id")) / ai_batch.MANIFEST_FILE)
        if manifest is None:
            if state.get("cancelRequested"):
                self._finish(folder, state, cancelled=True)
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
        needs_google = any(part.get("step") in ("ready", "uploaded", "creating", "submitted", "fallback") for part in state.get("parts") or [])
        if needs_google and not api_key:
            state.update(state="error", errorFrom=state.get("state") if state.get("state") != "error" else state.get("errorFrom"),
                         message="No AI key is set up on this computer. Set up AI in Settings, then click Try again.")
            self._save(folder, state)
            return
        self._upload_parts(folder, state, api_key, lock, forced)
        self._create_parts(folder, state, manifest, api_key, lock, forced)
        for part in state.get("parts") or []:
            if state.get("state") == "error" or self._stop.is_set():
                break
            self._advance_part(folder, state, manifest, part, api_key, lock, forced)
        state["lastChecked"] = time.time()
        if state.get("state") != "error" and not self._stop.is_set():
            open_parts = [part for part in state.get("parts") or [] if part.get("step") in PART_OPEN]
            if not open_parts:
                self._finish(folder, state, cancelled=bool(state.get("cancelRequested")))
                return
            if all(part.get("step") == "submitted" for part in open_parts):
                state["state"] = "waiting"
                state.setdefault("sent", now_text())
                state["message"] = "Google is reading the sheets"
            elif any(part.get("full") for part in open_parts):
                state["state"] = "sending"
                state["message"] = QUEUE_FULL
        self._save(folder, state)

    def _cancel_parts(self, folder: Path, state: Dict[str, Any], api_key: str) -> None:
        """Cancel what is not answered yet: at Google when there is a key (a job created just before
        cancelling is cancelled too); answers already downloaded are still laid over the readings, and
        no sheet is read at full price."""
        for part in state.get("parts") or []:
            if part.get("step") == "creating" and api_key and part.get("displayName"):
                try:
                    found = gemini_batch.find_batch(api_key, part["displayName"])
                    if found is not None:
                        part["job"] = gemini_batch.batch_name(found)
                        part["step"] = "submitted"
                except GoogleError:
                    pass
            if part.get("step") == "submitted" and part.get("job") and api_key:
                try:
                    gemini_batch.cancel_batch(api_key, part["job"])
                except GoogleError:
                    pass  # it may have finished meanwhile; its answers are not used
            if part.get("step") in ("ready", "uploaded", "creating", "submitted"):
                part["step"] = "cancelled"
                if api_key:
                    self._delete_remote(api_key, part.get("inputFile"))
            elif part.get("step") == "fallback":
                part["failed"] = sorted(part.get("fallback") or [])
                part["failedReasons"] = {"Cancelled before it was read now": len(part["failed"])} if part["failed"] else {}
                part["step"] = "merged"

    def _upload_parts(self, folder: Path, state: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """Upload the parts that are ready, up to UPLOADS_AT_ONCE side by side. Only this thread changes
        and saves the state; the uploads only send bytes and tell their progress."""
        if state.get("state") == "error" or state.get("cancelRequested"):
            return
        now = time.time()
        parts = state.get("parts") or []
        for part in parts:
            if part.get("step") == "uploaded" and now - float(part.get("uploaded") or 0) > UPLOAD_MAX_AGE:
                part["step"] = "ready"  # Google has deleted (or is about to delete) the request file
        ready = [part for part in parts if part.get("step") == "ready" and (forced or now >= float(part.get("nextCheck") or 0))]
        if not ready:
            return
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        total = sum(int(part.get("bytes") or 0) for part in ready)
        sent: Dict[int, int] = {int(part["part"]): 0 for part in ready}
        guard = threading.Lock()

        def told(number: int) -> Callable[[int, int], None]:
            def progress(done: int, _size: int) -> None:
                with guard:
                    sent[number] = done
                    self._progress[str(folder)] = {"what": "upload", "part": 0, "done": sum(sent.values()), "total": total}
                lock.touch()
            return progress

        def upload(part: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[str], Optional[GoogleError]]:
            try:
                name = gemini_batch.upload_file(api_key, batch_dir / part["file"], f"crator-{state['id']}-p{part['part']}", progress=told(int(part["part"])))
                return part, name, None
            except GoogleError as exc:
                return part, None, exc

        state["message"] = f"Uploading the sheets to Google ({sum(int(part['sheets']) for part in ready)} sheets)"
        self._save(folder, state)
        refused: Optional[GoogleError] = None
        unreachable = False
        try:
            with ThreadPoolExecutor(max_workers=min(UPLOADS_AT_ONCE, len(ready)), thread_name_prefix="crator-batch-upload") as pool:
                for future in as_completed([pool.submit(upload, part) for part in ready]):
                    part, name, error = future.result()
                    if name:
                        part.update(inputFile=name, uploaded=time.time(), step="uploaded", nextCheck=0)
                        part.pop("lastError", None)
                    else:
                        part.update(nextCheck=time.time() + self.check_every, lastError=str(error))
                        if error is not None and error.key_refused:
                            refused = error
                        elif error is not None and error.unreachable:
                            unreachable = True
                    self._save(folder, state)
        finally:
            self._progress.pop(str(folder), None)
        lock.touch()
        if refused is not None:
            state.update(state="error", errorFrom="sending",
                         message=f"Google refused the AI key ({refused}). Check the key in Settings, then click Try again.")
            self._save(folder, state)
        elif unreachable:
            state["message"] = "Google could not be reached; CRATOR tries again at the next check"
            self._save(folder, state)

    def _create_parts(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], api_key: str, lock: RunLock, forced: bool) -> None:
        """Create the Google jobs of the uploaded parts, side by side (each takes Google about 12-24 s). Each part
        is named and saved as ``creating`` first: a creation whose answer never came (the connection dropped, CRATOR
        stopped) is looked up by its name at the next check instead of being created, and paid, twice."""
        if state.get("state") == "error" or state.get("cancelRequested"):
            return
        now = time.time()
        todo = [part for part in state.get("parts") or [] if part.get("step") == "uploaded" and (forced or now >= float(part.get("nextCheck") or 0))]
        if not todo:
            return
        for part in todo:
            part["attempt"] = int(part.get("attempt") or 0) + 1
            part["displayName"] = f"crator-{state['id']}-p{part['part']}-a{part['attempt']}"
            part["step"] = "creating"
        state["message"] = "Starting the batch at Google"
        self._save(folder, state)  # named before it is created: never created twice

        def create(part: Dict[str, Any]) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]], Optional[GoogleError]]:
            try:
                return part, gemini_batch.create_batch(api_key, str(manifest.get("model")), part["inputFile"], part["displayName"]), None
            except GoogleError as exc:
                return part, None, exc

        refused: Optional[GoogleError] = None
        full = unreachable = False
        with ThreadPoolExecutor(max_workers=min(UPLOADS_AT_ONCE, len(todo)), thread_name_prefix="crator-batch-create") as pool:
            for future in as_completed([pool.submit(create, part) for part in todo]):
                part, job, error = future.result()
                later = time.time() + self.check_every
                if job is not None:
                    name = gemini_batch.batch_name(job)
                    if name:
                        part.update(step="submitted", job=name, submitted=now_text(), full=False, google=gemini_batch.job_state(job),
                                    nextCheck=later, lastChecked=time.time())
                        part.pop("lastError", None)
                    else:  # created but not named in the answer: found by its name at the next check
                        part.update(nextCheck=later, lastError="Google did not name the batch it created")
                elif error is not None and error.full:
                    part.update(step="uploaded", full=True, nextCheck=later, lastError=str(error))
                    full = True
                elif error is not None and error.gone and int(part.get("reuploads") or 0) < 2:
                    # Google no longer has the uploaded file (404 "Requested entity was not found"): upload it again.
                    part.update(step="ready", nextCheck=0, reuploads=int(part.get("reuploads") or 0) + 1, lastError=str(error))
                elif error is not None and error.key_refused:
                    part.update(step="uploaded", nextCheck=later, lastError=str(error))
                    refused = error
                elif error is not None and error.unreachable:
                    # The job may exist even though its answer was lost: stays "creating", looked up at the next check.
                    part.update(nextCheck=later, lastError=str(error))
                    unreachable = True
                elif error is not None and error.status in (400, 404):
                    # Google refused the batch itself: its sheets are read now (the owner's choice for failures).
                    part.update(step="answered", note=f"Google refused the batch: {error}", nextCheck=0)
                    (ai_batch.batch_root(folder) / str(state["id"]) / ai_batch.answers_name(part["part"])).unlink(missing_ok=True)
                else:
                    part.update(step="uploaded", nextCheck=later, lastError=str(error))
                self._save(folder, state)
        lock.touch()
        if refused is not None:
            state.update(state="error", errorFrom="sending",
                         message=f"Google refused the AI key ({refused}). Check the key in Settings, then click Try again.")
        elif full:
            state.update(state="sending", message=QUEUE_FULL)
        elif unreachable:
            state["message"] = "Google could not be reached; CRATOR tries again at the next check"
        self._save(folder, state)

    def _advance_part(self, folder: Path, state: Dict[str, Any], manifest: Dict[str, Any], part: Dict[str, Any], api_key: str,
                      lock: RunLock, forced: bool) -> None:
        batch_dir = ai_batch.batch_root(folder) / str(state["id"])
        now = time.time()

        def due() -> bool:
            return forced or now >= float(part.get("nextCheck") or 0)

        try:
            if part.get("step") == "ready":
                return  # uploaded by _upload_parts (side by side), at this check or a later one
            if part.get("step") == "creating":
                # Named, but its creation was never confirmed (the connection dropped, CRATOR stopped): adopt the
                # job if Google has it (looked up at the next check, so Google lists it by then).
                if not due():
                    return
                found = gemini_batch.find_batch(api_key, part["displayName"])
                if found is not None:
                    part.update(step="submitted", job=gemini_batch.batch_name(found), submitted=now_text(), full=False,
                                nextCheck=time.time() + self.check_every)
                    self._save(folder, state)
                    return
                part["step"] = "uploaded"
            if part.get("step") == "uploaded":
                return  # created by _create_parts (side by side), at this check or a later one
            if part.get("step") == "submitted":
                if not due():
                    return
                try:
                    job = gemini_batch.get_batch(api_key, part["job"])
                except GoogleError as exc:
                    if not (exc.gone or (exc.status == 400 and "batch name" in str(exc).lower())):
                        raise
                    job = {"state": "FAILED", "error": {"message": "Google no longer has this batch"}}
                part["lastChecked"] = time.time()
                part["checks"] = int(part.get("checks") or 0) + 1
                part["nextCheck"] = time.time() + self.check_every
                part.pop("lastError", None)
                google = gemini_batch.job_state(job)
                part["google"] = google
                part["googleCounts"] = gemini_batch.job_counts(job)
                if google not in gemini_batch.FINISHED_STATES:
                    self._save(folder, state)
                    return
                part["googleEnded"] = now_text()
                answers_path = batch_dir / ai_batch.answers_name(part["part"])
                output = gemini_batch.answer_file(job)
                if google in ("SUCCEEDED", "PARTIALLY_SUCCEEDED") and output:
                    part["outputFile"] = output
                    state["state"] = "reading"
                    state["message"] = "Downloading AI's answers"
                    self._save(folder, state)
                    try:
                        gemini_batch.download_file(api_key, output, answers_path)
                    except GoogleError as exc:
                        if not exc.gone:
                            raise
                        answers_path.unlink(missing_ok=True)  # deleted at Google (48 hours): read now instead
                        part["note"] = "Google had deleted the answers; the sheets were read now"
                elif google in ("SUCCEEDED", "PARTIALLY_SUCCEEDED") and gemini_batch.inlined_responses(job):
                    ai_batch.write_inlined_answers(job, answers_path)
                else:
                    answers_path.unlink(missing_ok=True)
                    reason = gemini_batch.job_error(job)
                    part["note"] = {
                        "FAILED": "Google's batch failed", "EXPIRED": "Google's batch expired (48 hours)",
                        "CANCELLED": "Google's batch was cancelled",
                    }.get(google, f"Google's batch ended ({google})") + (f": {reason}" if reason else "")
                part["step"] = "answered"
                self._save(folder, state)
                self._delete_remote(api_key, part.get("inputFile"))
            if part.get("step") == "answered":
                answers_path = batch_dir / ai_batch.answers_name(part["part"])
                answers, file_counts = ai_batch.read_answer_file(answers_path)
                keys = ai_batch.part_keys(manifest, part["part"])
                read, missing, tokens = ai_batch.parse_answers(manifest, keys, answers)
                part["tokens"] = tokens
                part["fileCounts"] = file_counts
                state["state"] = "reading"
                state["message"] = "Laying AI's answers over the offline readings"
                self.invalidate(folder)
                merged = ai_batch.merge_answers(folder, manifest, read)
                self.invalidate(folder)
                part["merged"] = merged
                part["fallback"] = sorted(missing)
                part["fallbackReasons"] = _reasons(missing)
                part["step"] = "fallback" if missing else "merged"
                self._save(folder, state)
                if part.get("outputFile"):
                    self._delete_remote(api_key, part["outputFile"])
            if part.get("step") == "fallback" and state.get("cancelRequested"):
                part["failed"] = sorted(part.get("fallback") or [])
                part["step"] = "merged"
            if part.get("step") == "fallback":
                keys = list(part.get("fallback") or [])
                state["state"] = "reading"
                state["message"] = f"Reading {len(keys)} sheet{'s' if len(keys) != 1 else ''} Google did not answer, now (full price)"
                self._save(folder, state)
                from src.utils.ai_rate import clamp_at_once

                def reading_now(done: int, total: int) -> None:
                    self._progress[str(folder)] = {"what": "now", "part": part["part"], "done": done, "total": total}
                    lock.touch()

                try:
                    answers = ai_batch.realtime_answers(
                        api_key, batch_dir, manifest, keys, clamp_at_once(int(state.get("infoThreads") or 8)), self._stop,
                        progress=reading_now, answers_path=batch_dir / ai_batch.now_name(part["part"]),
                    )
                finally:
                    self._progress.pop(str(folder), None)
                if self._stop.is_set():
                    return  # the agent is stopping: the answers so far are saved, the rest is read at the next start
                read, missing, tokens = ai_batch.parse_answers(manifest, keys, answers)
                self.invalidate(folder)
                merged = ai_batch.merge_answers(folder, manifest, read)
                self.invalidate(folder)
                part["nowTokens"] = tokens
                part["now"] = {"sheets": len(keys), "read": len(read), "merged": merged}
                part["failed"] = sorted(missing)
                part["failedReasons"] = _reasons(missing)
                part["step"] = "merged"
                self._save(folder, state)
            if part.get("step") == "merged":
                (batch_dir / part["file"]).unlink(missing_ok=True)  # the large request file is no longer needed
        except GoogleError as exc:
            part["nextCheck"] = time.time() + self.check_every
            if exc.key_refused:
                state.update(state="error", errorFrom=state.get("state") if state.get("state") != "error" else "sending",
                             message=f"Google refused the AI key ({exc}). Check the key in Settings, then click Try again.")
            elif exc.unreachable or exc.full:
                part["lastError"] = str(exc)
                state["message"] = "Google could not be reached; CRATOR tries again at the next check" if exc.unreachable else str(exc)
            elif part.get("step") in ("uploaded", "ready", "creating") and exc.status in (400, 404):
                # Google refused the batch itself: its sheets are read now (the owner's choice for failures).
                part.update(step="answered", note=f"Google refused the batch: {exc}")
                (batch_dir / ai_batch.answers_name(part["part"])).unlink(missing_ok=True)
                self._save(folder, state)
                self._advance_part(folder, state, manifest, part, api_key, lock, forced)
                return
            else:
                part["lastError"] = str(exc)
                state["message"] = str(exc)[:300]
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
        notes = []
        for part in state.get("parts") or []:
            merged = part.get("merged") or {}
            now = part.get("now") or {}
            later = now.get("merged") or {}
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
            updated["aiBatch"] = {
                "id": state.get("id"), "sheetsRead": result["sheets"], "valuesFromAi": result["values"],
                "readNow": result["now"], "failed": result["failed"], "costUsd": result["costUsd"],
                "cancelled": cancelled, "when": now_text(),
            }
            record_in_summary(folder, updated)
            self.invalidate(folder)
            written = self.build_outputs(folder, list(state.get("formats") or ["csv", "xlsx"]))
            warnings.extend(written.get("fileWarnings") or [])
            if written.get("accessWarning"):
                warnings.append(f"Access database was not created: {written['accessWarning']}")
            self.on_written(written)
            state["filesWritten"] = True
        except PermissionError as exc:
            warnings.append(f"A result file is open in another program (Excel?): close it and click Save result files. ({exc})")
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
