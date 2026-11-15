"""Background jobs for the local agent (exports, evaluation reports, printing).

Long work runs off the request thread so the API stays responsive. A job
function receives a ``JobContext`` to report progress and to notice cancel
requests; whatever it returns becomes the job ``result``.
"""

from __future__ import annotations

import subprocess
import threading
import time
import traceback
import uuid
from typing import Any, Callable, Dict, List, Optional


class JobCancelled(Exception):
    pass


class JobContext:
    def __init__(self, job: Dict[str, Any], lock: threading.Lock) -> None:
        self._job = job
        self._lock = lock
        self.cancel_event = threading.Event()

    @property
    def id(self) -> str:
        return self._job["id"]

    def progress(self, done: int, total: int, message: str = "") -> None:
        with self._lock:
            self._job["progress"] = {"done": int(done), "total": int(total)}
            if message:
                self._job["message"] = message

    def message(self, text: str) -> None:
        with self._lock:
            self._job["message"] = text

    def check(self) -> None:
        if self.cancel_event.is_set():
            raise JobCancelled()

    @property
    def cancelled(self) -> bool:
        return self.cancel_event.is_set()


class JobManager:
    def __init__(self, keep: int = 80) -> None:
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._contexts: Dict[str, JobContext] = {}
        self._processes: Dict[str, subprocess.Popen] = {}
        self._terminators: Dict[str, Callable[[subprocess.Popen], None]] = {}
        self._lock = threading.Lock()
        self._keep = keep

    def start(self, kind: str, function: Callable[[JobContext], Any], label: str = "", key: Optional[str] = None) -> Dict[str, Any]:
        with self._lock:
            if key:
                for job in self._jobs.values():
                    if job.get("key") == key and job["state"] in ("queued", "running"):
                        activity = {"evaluate": "Grading", "print": "Printing", "handwriting": "Handwriting reading"}.get(kind, kind.capitalize())
                        raise RuntimeError(f"{activity} is already running for this item. Wait for it to finish or cancel it.")
            job_id = uuid.uuid4().hex[:12]
            job = {
                "id": job_id,
                "kind": kind,
                "label": label,
                "key": key,
                "state": "running",
                "progress": {"done": 0, "total": 0},
                "message": "",
                "result": None,
                "error": None,
                "started": time.time(),
                "finished": None,
            }
            context = JobContext(job, self._lock)
            self._jobs[job_id] = job
            self._contexts[job_id] = context
            self._trim()

        def runner() -> None:
            from src.generic.patient_io import in_background

            try:
                result = in_background(function, context)  # nobody waits on a job's reads: a file held a moment is waited for
                with self._lock:
                    job["result"] = result
                    job["state"] = "cancelled" if context.cancelled else "done"
            except JobCancelled:
                with self._lock:
                    job["state"] = "cancelled"
            except Exception as exc:
                from src.licensing import metrics

                metrics.fault(exc, function)
                with self._lock:
                    job["state"] = "error"
                    job["error"] = str(exc)[:600] or exc.__class__.__name__
                    job["trace"] = traceback.format_exc()[-2000:]
            finally:
                with self._lock:
                    job["finished"] = time.time()
                    self._processes.pop(job_id, None)
                    self._terminators.pop(job_id, None)

        threading.Thread(target=runner, name=f"crator-job-{kind}", daemon=True).start()
        return self.get(job_id)

    def attach_process(self, job_id: str, process: subprocess.Popen, terminate: Optional[Callable[[subprocess.Popen], None]] = None) -> None:
        """Stop ``process`` when the job is cancelled; ``terminate`` stops it instead of
        ``process.terminate()`` (a worker with child processes needs its whole tree stopped)."""
        with self._lock:
            self._processes[job_id] = process
            if terminate is not None:
                self._terminators[job_id] = terminate

    def get(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(job_id)
            return {key: value for key, value in job.items() if key != "trace"}

    def list(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {key: value for key, value in job.items() if key != "trace"}
                for job in self._jobs.values()
                if kind is None or job["kind"] == kind
            ]

    def cancel(self, job_id: str) -> Dict[str, Any]:
        with self._lock:
            context = self._contexts.get(job_id)
            process = self._processes.get(job_id)
            terminate = self._terminators.get(job_id)
        if context is None:
            raise KeyError(job_id)
        context.cancel_event.set()
        if process is not None and process.poll() is None:
            try:
                if terminate is not None:
                    terminate(process)
                else:
                    process.terminate()
            except Exception:
                pass
        return self.get(job_id)

    def active(self) -> bool:
        with self._lock:
            return any(job["state"] in ("queued", "running") for job in self._jobs.values())

    def cancel_all(self) -> None:
        with self._lock:
            ids = [job_id for job_id, job in self._jobs.items() if job["state"] in ("queued", "running")]
        for job_id in ids:
            try:
                self.cancel(job_id)
            except KeyError:
                pass

    def _trim(self) -> None:
        if len(self._jobs) <= self._keep:
            return
        finished = sorted(
            (job for job in self._jobs.values() if job["state"] not in ("queued", "running")),
            key=lambda job: job["started"],
        )
        for job in finished[: len(self._jobs) - self._keep]:
            self._jobs.pop(job["id"], None)
            self._contexts.pop(job["id"], None)
