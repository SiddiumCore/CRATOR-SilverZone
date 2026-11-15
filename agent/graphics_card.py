"""Settings' panel "This computer's graphics card" (ADR-059 item 36).

* ``GET /api/graphics-card``: the diagnosis (``src/generic/hw_check.py``: what Windows lists, which card Automatic uses
  and why not the others, whether this copy has the graphics-card part; no card process, a fraction of a second) with
  the last check of that same card, in plain words, and whether a check may start now.
* ``POST /api/graphics-card/check``: "Check now", a job (``agent/jobs.py``) that runs the check in a worker process
  (``main.py --hwCheck``, headless like every worker) on the run's own card path, against the processor, with a time
  limit; its result and time are kept in the agent's data folder and shown until the next check.

Never while CRATOR reads sheets on this computer (a run, or a reading of handwriting from Results): refused with the
words ``READING_NOW``. And the other way round: a run or a reading that starts while a check runs stops the check first
(``stop_for_run``), so the card is the run's (the check's card process holds the card's named lock while it reads).
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from starlette.concurrency import run_in_threadpool

from src.generic import hw_card, hw_check

JOB_KIND = "graphics-check"
RESULT_FILE = "graphics_card.json"  # the last check: {"card": its name, "facts": what it found, with when}
WORK_FOLDER = "graphics-check"  # the worker's result and log while a check runs
# The card's start may take its full time, then three readings of the test sheets, and the processes' ends.
JOB_TIMEOUT = hw_card.START_TIMEOUT + 3 * hw_check.PASS_SECONDS + 60.0
STOP_WAIT = 20.0  # a run that stops a check waits at most this long for the check's processes to end
READING_NOW = "CRATOR is reading sheets on this computer: check the graphics card after that reading ends."
STOPPED = "The check was stopped: a reading started."


class Refused(Exception):
    pass


def reader_processes() -> int:
    """The reader processes a run uses on this computer once its bubbles are read (``cpu_budget``): the processor the
    card is compared with."""
    from agent.cpu_budget import calculate_cpu_budget, handwriting_processes_final

    budget = calculate_cpu_budget(gemini_enabled=False, jpg_enabled=False, offline_handwriting=True)
    return handwriting_processes_final(budget, budget.recommended_omr_threads)


class GraphicsCheck:
    def __init__(self, *, jobs, worker_command: Callable[[], List[str]], cwd: Path, popen_options: Dict[str, Any],
                 terminate: Callable[[Any], None], runs_active: Callable[[], bool], data_dir: Optional[Path] = None,
                 processes: Callable[[], int] = reader_processes) -> None:
        self._jobs = jobs
        self._worker_command = worker_command
        self._cwd = Path(cwd)
        self._popen_options = dict(popen_options)
        self._terminate = terminate
        self._runs_active = runs_active
        self._data_dir = data_dir
        self._processes = processes
        self._lock = threading.Lock()

    # -- where things are kept

    def data_dir(self) -> Path:
        if self._data_dir is not None:
            return Path(self._data_dir)
        from src.generic.library import local_data_dir

        return local_data_dir()

    def last(self) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads((self.data_dir() / RESULT_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and isinstance(data.get("facts"), dict) else None

    def _keep(self, card: str, facts: Dict[str, Any]) -> None:
        target = self.data_dir() / RESULT_FILE
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(f"{target.name}.{os.getpid()}.tmp")
            temp.write_bytes(json.dumps({"card": card, "facts": facts}, ensure_ascii=False).encode("utf-8"))
            os.replace(temp, target)
        except OSError:
            pass

    # -- the panel

    def reading_now(self) -> bool:
        """A run of this agent, or a reading of handwriting from Results, is going on."""
        if self._runs_active():
            return True
        return any(job["state"] in ("queued", "running") for job in self._jobs.list("handwriting"))

    def running(self) -> Optional[Dict[str, Any]]:
        jobs = [job for job in self._jobs.list(JOB_KIND) if job["state"] in ("queued", "running")]
        return jobs[0] if jobs else None

    def state(self, diagnosis: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """The panel: the diagnosis in words, with the last check when it was of the card Automatic uses now."""
        diagnosis = hw_check.diagnose() if diagnosis is None else diagnosis
        card = diagnosis.get("card")
        last = self.last()
        facts = None
        if diagnosis.get("package") and card and last and last.get("card") == card.get("name"):
            facts = last["facts"]
        return {**hw_check.describe(diagnosis, facts), "job": self.running(), "reading": self.reading_now()}

    # -- Check now

    def start(self) -> Dict[str, Any]:
        """Start Check now (or return the check already running); ``Refused`` while CRATOR reads sheets here."""
        with self._lock:
            running = self.running()
            if running is not None:
                return running
            if self.reading_now():
                raise Refused(READING_NOW)
            return self._jobs.start(JOB_KIND, self._work, label="Graphics card check")

    def stop_for_run(self) -> None:
        """A run or a reading starts: a check under way is stopped and its processes ended (waited for, at most
        STOP_WAIT), so the card's named lock is free for the run. Under the lock ``start`` holds from asking whether
        CRATOR reads to registering its job (WP-A's review): a check is either registered before, and stopped here, or
        asked after the run became active (it is before it calls this), and refused."""
        with self._lock:
            for job in self._jobs.list(JOB_KIND):
                if job["state"] not in ("queued", "running"):
                    continue
                try:
                    self._jobs.cancel(job["id"])
                except KeyError:
                    continue
                deadline = time.monotonic() + STOP_WAIT
                while time.monotonic() < deadline:
                    try:
                        if self._jobs.get(job["id"])["state"] not in ("queued", "running"):
                            break
                    except KeyError:
                        break
                    time.sleep(0.1)

    def _work(self, job) -> Dict[str, Any]:
        diagnosis = hw_check.diagnose()
        card = diagnosis.get("card")
        if not diagnosis.get("package") or card is None:
            return {**self.state(diagnosis), "job": None}  # nothing to start: the listing again (a driver installed?)
        folder = self.data_dir() / WORK_FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        result_path, log_path = folder / "result.json", folder / "check.log"
        result_path.unlink(missing_ok=True)
        command = self._worker_command() + ["--hwCheck", str(result_path), "--processes", str(self._processes())]
        env = os.environ.copy()
        for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):  # the check reads nothing with AI
            env.pop(name, None)
        if job.cancelled:
            return {"stopped": True, "summary": STOPPED}
        timed_out = False
        with log_path.open("wb") as log:
            process = subprocess.Popen(command, cwd=str(self._cwd), stdout=log, stderr=subprocess.STDOUT, env=env,
                                       **self._popen_options)
        self._jobs.attach_process(job.id, process, terminate=self._terminate)
        deadline = time.monotonic() + JOB_TIMEOUT
        job.message("Starting the check")
        while process.poll() is None:
            time.sleep(0.5)
            said = _last_said(log_path)
            if said:
                job.message(said)
            if job.cancelled:
                break
            if time.monotonic() > deadline:
                timed_out = True
                break
        if process.poll() is None:
            self._terminate(process)  # the worker and everything it started (the card and the reader processes)
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
        if job.cancelled:
            return {"stopped": True, "summary": STOPPED}
        try:
            facts = json.loads(result_path.read_text(encoding="utf-8"))
            if not isinstance(facts, dict):
                raise ValueError("not an object")
        except (OSError, ValueError):
            limit = f"{round(JOB_TIMEOUT / 60)} minutes" if JOB_TIMEOUT >= 120 else f"{round(JOB_TIMEOUT)} seconds"
            facts = ({"outcome": "timeout", "reason": f"the check did not finish within {limit}"} if timed_out
                     else {"outcome": "failed", "reason": "the check stopped with an error",
                           "detail": f"exit {process.returncode}: {_tail(log_path)}"[:240]})
        facts["when"] = hw_check.when_words()
        facts["at"] = time.time()
        name = facts.get("card") or card["name"]
        self._keep(name, facts)
        return {**self.state(), "job": None}


def _last_said(log_path: Path) -> str:
    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    lines = [line[len(hw_check.CHECK_LINE):].strip() for line in text.splitlines() if line.startswith(hw_check.CHECK_LINE)]
    return lines[-1] if lines and lines[-1] != "Done" else ""


def _tail(log_path: Path) -> str:
    try:
        lines = [line for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines() if line.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


def build_graphics_router(check: GraphicsCheck) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/graphics-card")
    async def graphics_card():
        """The panel's state: the diagnosis, the last check of this card, a check under way, whether one may start."""
        return await run_in_threadpool(check.state)

    @router.post("/graphics-card/check")
    async def graphics_card_check():
        """Check now (409 with the reason while CRATOR reads sheets on this computer)."""
        try:
            job = await run_in_threadpool(check.start)
        except Refused as refused:
            raise HTTPException(status_code=409, detail=str(refused)) from None
        return {"job": job}

    return router
