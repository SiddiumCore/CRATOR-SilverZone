"""Writing a batch's result files again, as a job with progress (ADR-056).

Results' Save result files, a Column order saved, the Intelligence switch: each rewrites the batch's result files. Done
inside the request, that held the screen for the whole write (43-50 s of Excel at 1,09,080 sheets) with nothing to show.
``start_finish_job`` runs the finish process instead (``main.py --finish``, src/generic/finish.py: the same files, one
sheet at a time, in steps) as an agent job: GET /api/jobs/{id} shows its step and how many sheets are written
("Writing the CSV and Excel files: 54,000 of 1,09,080 sheets"), Cancel stops it, and its record (finish.json) says which
step failed and why.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

from agent.log_follow import LastMatch

FINISH_LINE = re.compile(r"CRATOR_FINISH step=(\S+) index=(\d+) steps=(\d+) done=(\d+) total=(\d+)")
STAGE_LINE = re.compile(r"CRATOR_STAGE status=finishing message=([^\r\n]*)")


WAIT_FOR_FILES = 3600  # seconds a job after a change waits for another writer of the batch's files (review F1)


def finish_command(worker_command: Sequence[str], folder: Path, formats: Sequence[str], wait: float = 0) -> List[str]:
    command = list(worker_command) + ["--finish", "--outputDir", str(folder), "--formats", ",".join(formats)]
    return command + (["--waitForFiles", str(int(wait))] if wait else [])


def start_finish_job(ctx: Any, jobs: Any, folder: Path, formats: Sequence[str], label: str = "",
                     done: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None, wait: bool = False) -> Dict[str, Any]:
    """Start writing ``folder``'s result files of ``formats`` as a "files" job. One writer of a batch's files at a time
    (finish.files_lock): ``FilesBusy`` (a RuntimeError) when the run's finish, another job or another CRATOR window is
    writing them; RuntimeError when a job of this batch is running. ``done(written)`` is called with what was written
    and its answer becomes the job's result. ``ctx``: the agent's context (worker_command, project_root,
    worker_popen_options, terminate_tree).

    ``wait`` (a change the record already holds: the Intelligence switch, a column order; review F1): never refused
    for another writer: the job waits for it ("Waiting: the result files of this batch are being written ...") and
    then writes. None when a job of this batch is already writing them: it may not show the change, which stays
    noted (``finish.note_files_behind``), and the caller says so."""
    from src.generic.finish import FilesBusy, files_busy

    folder = Path(folder)
    formats = [str(item).lower() for item in formats] or ["csv"]
    if not wait and files_busy(folder):
        raise FilesBusy()
    if wait:
        key = f"files:{folder.resolve()}"
        if any(job.get("key") == key and job["state"] in ("queued", "running") for job in jobs.list("files")):
            return None

    def work(job) -> Dict[str, Any]:
        from src.generic.finish import BUSY_WORDS, read_finish

        # Each job its own log: a job that loses the files to another writer never touches the winner's.
        log_path = folder / ".crator" / f"finish-{job.id}.log"
        env = os.environ.copy()
        env.pop("GEMINI_API_KEY", None)
        env.pop("GOOGLE_API_KEY", None)
        env["PYTHONIOENCODING"] = "utf-8"
        steps, words = LastMatch(FINISH_LINE), LastMatch(STAGE_LINE)
        job.message("Starting to write the result files")
        with log_path.open("wb") as log:
            process = subprocess.Popen(finish_command(ctx.worker_command(), folder, formats, WAIT_FOR_FILES if wait else 0),
                                       cwd=str(ctx.project_root), stdout=log, stderr=subprocess.STDOUT, env=env,
                                       **(getattr(ctx, "worker_popen_options", {}) or {}))
            jobs.attach_process(job.id, process, terminate=ctx.terminate_tree)
            while process.poll() is None:
                time.sleep(0.3)
                step, said = steps.last(log_path), words.last(log_path)
                if step is not None:
                    job.progress(int(step[3]), int(step[4]), said[0] if said else "")
                elif said:
                    job.message(said[0])  # "Waiting: the result files of this batch are being written ..."
                if job.cancelled:
                    ctx.terminate_tree(process)
                    break
        if job.cancelled:
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                pass
            return {"cancelled": True}
        if process.returncode == 42:  # main.FINISH_BUSY_EXIT: another writer held the files; nothing was touched
            raise RuntimeError(BUSY_WORDS)
        try:
            state = read_finish(folder) or {}
        except OSError:  # held by another program past its waits: the exit code says how the finish ended
            state = {}
        if process.returncode != 0:
            raise RuntimeError(state.get("error") or "The result files could not be written.")
        try:
            log_path.unlink()  # kept only when the files could not be written
        except OSError:
            pass
        written = dict(state.get("written") or {})
        if state.get("state") != "done":  # finish.json does not hold this finish (not written, or not read): said
            from src.generic.finish import UNRECORDED_WORDS

            written["fileWarnings"] = list(written.get("fileWarnings") or []) + [UNRECORDED_WORDS]
        return done(written) if done is not None else {"files": written}

    return jobs.start("files", work, label=label or f"Result files of {folder.name}", key=f"files:{folder.resolve()}")
