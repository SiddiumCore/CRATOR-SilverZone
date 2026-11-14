"""The agent's moves of processed scans to Processed_files / Error_files (SilverZone; owner, 14 November 2026;
ADR-057). The move itself is ``src/generic/scan_moves.py``; this module starts it after a run, keeps the list of moves
not finished (``file_moves.json`` in the local data folder, so a move cut short by a stop, a crash or an update goes on
when CRATOR starts again), tells the screens how far it is, and refuses work on a scans folder while its scans move.

One call ends a run: ``FileMoves.after_run``, set as ADR-056's ``agent/run_end.py`` hook, the run's last act (after the
finish process and the batch's registration). It is the only place a run's end is wired to.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request

from src.generic import runstore, scan_moves
from src.generic.sheet_files import crator_folder_of, path_text_key

log = logging.getLogger(__name__)

INDEX_FILE = "file_moves.json"
WAIT_POLL = 1.0
BUSY_RETRY = 30.0  # another process holds a batch's move: looked at again after this


def _epoch(text: Any) -> Optional[float]:
    try:
        return datetime.fromisoformat(str(text)).timestamp()
    except (TypeError, ValueError):
        return None


def this_run(summary: Dict[str, Any], run_id: Any) -> bool:
    """Whether a batch's record is the one the run that just ended committed. ``run_id``: the run's ``runId`` (WP-A's
    run.json gains one), or, until then, when the run started (epoch seconds): the record must not be older."""
    if run_id is None:
        return False
    if isinstance(run_id, str):
        return str(summary.get("runId") or "") == run_id
    made = _epoch(summary.get("created"))
    return made is not None and made >= float(run_id) - 5.0


def _moving(state: Optional[Dict[str, Any]]) -> bool:
    """Whether a batch's move is not over yet, by its own state (``moves/state.json``): asked for and waiting, or moving
    (here, or in another CRATOR)."""
    return bool(state) and state.get("state") in ("waiting", "moving")


class FileMoves:
    """One truth: each batch's own move state (``<batch>/.crator/moves/state.json``, written by ``scan_moves``). Every
    answer (a run or JPG copies refused, the plan's busy and left lines, the screens' "running", what goes on at start)
    is read from it. The list of moves (``file_moves.json``) only says which batches to look at: a batch is put on it
    before its state says "waiting" and taken off after its state is final, so it holds every move not over, and for a
    moment perhaps one that is (never read as busy; dropped at the next start, or kept while scans were left behind).

    ``jobs``: the agent's JobManager (a move is a job of kind ``move``: the updater waits for it and a stop of
    CRATOR stops it between two files). ``invalidate``: forget a batch's cached readings (where its scans are).
    ``scans_changed``: forget what is known of a scans folder's contents (ADR-056's count of its sheets), told when a
    move from it starts and when it ends."""

    def __init__(self, *, jobs: Any, index_path: Path, invalidate: Callable[[Path], None] = lambda folder: None,
                 scans_changed: Callable[[Path], None] = lambda folder: None) -> None:
        self.jobs = jobs
        self.index_path = Path(index_path)
        self.invalidate = invalidate
        self.scans_changed = scans_changed
        self._lock = threading.RLock()

    # ------------------------------------------------------------ the list of moves not finished

    def _index(self) -> List[str]:
        with self._lock:
            try:
                items = json.loads(self.index_path.read_text(encoding="utf-8"))
                return [str(item) for item in items if isinstance(item, str)]
            except (OSError, ValueError, TypeError):
                return []

    def _set_index(self, items: List[str]) -> None:
        with self._lock:
            unique: Dict[str, str] = {}
            for item in items:
                unique.setdefault(path_text_key(item), item)
            self.index_path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.index_path.with_name(f"{self.index_path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
            temp.write_text(json.dumps(sorted(unique.values()), ensure_ascii=False), encoding="utf-8")
            for attempt in range(10):
                try:
                    os.replace(temp, self.index_path)
                    return
                except PermissionError:
                    if attempt == 9:
                        temp.unlink(missing_ok=True)
                        raise
                    time.sleep(0.05 * (attempt + 1))

    def _add(self, folder: Path) -> None:
        with self._lock:
            self._set_index(self._index() + [str(folder)])

    def _drop(self, folder: Path) -> None:
        with self._lock:
            key = path_text_key(folder)
            self._set_index([item for item in self._index() if path_text_key(item) != key])

    # ------------------------------------------------------------ starting

    def after_run(self, batch_dir: Path, run_id: Any, scans_dir: Path, choice: Optional[Dict[str, Any]], outcome: str,
                  wait_for: Optional[Callable[[], bool]] = None) -> Optional[Dict[str, Any]]:
        """The end of a run (the one seam a run's end calls; WP-A's finish calls it the same way): when it ended
        "done" with the switch on, ask for its move and start it once ``wait_for()`` says the run's other readers of
        the scans (its JPG copies) are done. A stopped or failed run moves nothing (task master's ruling 3); a record
        that is not this run's is never moved (``run_id``: see ``this_run``)."""
        if not choice or not choice.get("on") or outcome != "done":
            return None
        batch_dir = Path(batch_dir)
        if not runstore.has_run(batch_dir):
            return None
        summary = runstore.read_summary(batch_dir)
        if not this_run(summary, run_id):
            log.warning("The record in %s is not this run's: its scans are not moved", batch_dir)
            return None
        # When the run began: when Start was pressed (the choice says), before the sheets were listed (ADR-056); else
        # what the record says (the reader's start, after the listing).
        started = choice.get("started")
        if not isinstance(started, (int, float)):
            started = run_id if isinstance(run_id, (int, float)) else _epoch(summary.get("created"))
        scans = Path(str(summary.get("inputDir") or scans_dir))
        self._add(batch_dir)  # listed before its state says "waiting" (the list holds every move not over)
        state = scan_moves.request_move(batch_dir, scans, choice.get("processed"), choice.get("errors"), str(summary.get("created") or ""), started)
        self.start(batch_dir, wait_for)
        return state

    def start(self, batch_dir: Path, wait_for: Optional[Callable[[], bool]] = None) -> Optional[Dict[str, Any]]:
        """Run the batch's move as a job (one at a time per batch); None when one runs already."""
        batch_dir = Path(batch_dir)

        def work(job):
            while wait_for is not None and not wait_for():
                if job.cancel_event.wait(WAIT_POLL):
                    return {"state": "waiting"}
            total = {"n": 0}

            def told(state: Dict[str, Any]) -> None:
                moved = state.get("moved") or {}
                done = int(moved.get("processed") or 0) + int(moved.get("errors") or 0)
                total["n"] = int(state.get("total") or total["n"])
                job.progress(done, total["n"], "Moving the scans")

            self._told_scans(batch_dir)
            try:
                state = scan_moves.Mover(batch_dir, stop=job.cancel_event, on_state=told).run()
            finally:
                self._told_scans(batch_dir)
            self.invalidate(batch_dir)
            if state.get("state") in ("off", "failed", "none") or (state.get("state") == "done" and not state.get("left")):
                self._drop(batch_dir)  # kept while scans of it are left behind: the Process screen says so
            elif state.get("state") == "busy" and not job.cancel_event.is_set():
                # Another CRATOR (one still closing) moves them: looked at again later.
                if not job.cancel_event.wait(BUSY_RETRY):
                    threading.Thread(target=self.start, args=(batch_dir,), daemon=True).start()
            return state

        def begin() -> Dict[str, Any]:
            return self.jobs.start("move", work, label=f"Moving the scans of {batch_dir.name}", key=f"move:{path_text_key(batch_dir)}")

        try:
            return begin()
        except RuntimeError:
            # One job per batch. A job whose move is over may still be ending: a move asked for again waits for it.
            if _moving(scan_moves.read_state(batch_dir)) and self.wait_ended(batch_dir, 5.0):
                try:
                    return begin()
                except RuntimeError:
                    pass
            return None

    def _told_scans(self, batch_dir: Path) -> None:
        scans = str((scan_moves.read_state(batch_dir) or {}).get("scans") or "")
        if scans:
            try:
                self.scans_changed(Path(scans))
            except Exception:
                log.exception("The count of %s could not be dropped", scans)

    def resume(self) -> None:
        """At start: every move not finished goes on (a stop of CRATOR, a crash, an update cut it short)."""
        for item in self._index():
            folder = Path(item)
            state = scan_moves.read_state(folder)
            if scan_moves.unfinished(state):
                if state.get("state") == "stopped":
                    scan_moves.retry(folder)
                self.start(folder)
            elif not (state and state.get("state") == "done" and state.get("left")):
                self._drop(folder)

    def retry(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        if scan_moves.read_state(batch_dir) is None:
            return None
        self._add(batch_dir)  # listed before its state says "waiting" again
        state = scan_moves.retry(batch_dir)
        if state is None:
            return None
        self.start(batch_dir)
        return state

    def move_now(self, batch_dir: Path, processed: Optional[str], errors: Optional[str]) -> Dict[str, Any]:
        """Move the scans of a batch processed earlier (Results, Move now): its record says where they were read."""
        summary = runstore.read_summary(batch_dir)
        scans = Path(str(summary.get("inputDir") or ""))
        self._add(batch_dir)  # listed before its state says "waiting"
        state = scan_moves.request_move(batch_dir, scans, processed, errors, str(summary.get("created") or ""), None)
        self.start(batch_dir)
        return state

    # ------------------------------------------------------------ what the screens ask

    def running(self, batch_dir: Path) -> bool:
        key = f"move:{path_text_key(batch_dir)}"
        return any(job.get("key") == key and job["state"] in ("queued", "running") for job in self.jobs.list("move"))

    def wait_ended(self, batch_dir: Path, seconds: float) -> bool:
        """Wait up to ``seconds`` for the batch's move job to end (True when none runs)."""
        deadline = time.monotonic() + seconds
        while self.running(batch_dir):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)
        return True

    def brief(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        state = scan_moves.read_state(batch_dir)
        if not state:
            return None
        keys = ("state", "message", "total", "moved", "left", "keptReasons", "keptSamples", "otherFiles", "renamed",
                "foldersRemoved", "roots", "scans", "started", "finished")
        brief = {key: state.get(key) for key in keys}
        # From the state, as every answer here: a job still ending after its state said "done" is not running.
        brief["running"] = bool(_moving(state) and (self.running(batch_dir) or scan_moves.locked(batch_dir)))
        return brief

    def _same_scans(self, state: Dict[str, Any], scans: Path) -> bool:
        # Resolved: the move knows the scans folder as the run resolved it, the screen may give it another way.
        if not state.get("scans"):
            return False
        key = path_text_key(os.path.realpath(os.path.abspath(scans)))
        moving = path_text_key(os.path.realpath(os.path.abspath(str(state.get("scans") or ""))))
        return moving == key or moving.startswith(key.rstrip("\\/") + os.sep) or key.startswith(moving.rstrip("\\/") + os.sep)

    def busy_scans(self, scans: Path) -> Optional[str]:
        """Why a run (or JPG copies) cannot start on this scans folder now: the scans of a finished batch are still
        being moved out of it (they would be read again)."""
        for item in self._index():
            folder = Path(item)
            state = scan_moves.read_state(folder)
            if not state or not self._same_scans(state, scans):
                continue
            if _moving(state):
                moved = state.get("moved") or {}
                done = int(moved.get("processed") or 0) + int(moved.get("errors") or 0)
                total = int(state.get("total") or 0)
                where = f" ({done:,} of {total:,})" if total else ""
                return (f"CRATOR is still moving the scans of batch {folder.name} out of this folder{where}. "
                        "Start again when that is done.")
        return None

    def left_behind(self, scans: Path) -> Optional[str]:
        """A warning before a run: scans of an earlier batch that could not be moved are still in this folder (a
        run now reads them again, into the new batch)."""
        for item in self._index():
            folder = Path(item)
            state = scan_moves.read_state(folder)
            if not state or not self._same_scans(state, scans) or state.get("state") not in ("done", "stopped"):
                continue
            left = int(state.get("left") or 0)
            if left:
                return (f"{left:,} scan{'s' if left != 1 else ''} of batch {folder.name} could not be moved and "
                        f"{'are' if left != 1 else 'is'} still in this folder: a run now reads {'them' if left != 1 else 'it'} again. "
                        "Use Try again on the Results screen first.")
        return None

    def busy_batch(self, batch_dir: Path) -> Optional[str]:
        state = scan_moves.read_state(batch_dir)
        if _moving(state):
            return f"The scans of batch {Path(batch_dir).name} are still being moved. Start again when that is done."
        return None


def move_choice(on: Any, processed: Optional[str], errors: Optional[str]) -> Optional[Dict[str, Any]]:
    """The run request's choice: None when the switch is off (or not sent by an older screen)."""
    if not on or str(on).strip().lower() in ("0", "false", "off", "no"):
        return None
    return {"on": True, "processed": (processed or "").strip() or None, "errors": (errors or "").strip() or None}


def choice_problem(scans: Path, choice: Optional[Dict[str, Any]], output_root: Optional[Path]) -> Optional[str]:
    """Why the run cannot start with this choice (None: it can, or nothing will move)."""
    if not choice or crator_folder_of(scans) is not None:
        return None
    return scan_moves.location_problem(scans, choice.get("processed"), choice.get("errors"), output_root)


def build_moves_router(ctx: Any, moves: FileMoves) -> APIRouter:
    """``GET /api/runs/moves?dir=``: where a batch's scans are being moved, or None. ``POST /api/runs/moves/retry``
    ``{dir, processedDir?, errorDir?}``: Try again (a move that left scans behind) or Move now (a batch never moved)."""
    router = APIRouter(prefix="/api")

    def known(folder: Optional[str]) -> Path:
        if not folder:
            raise HTTPException(status_code=400, detail="No results folder was given.")
        path = Path(folder).expanduser()
        if not ctx.registry.is_known(path):
            raise HTTPException(status_code=403, detail="This results folder is not known to CRATOR. Open it from the Results screen first.")
        if not runstore.has_run(path):
            raise HTTPException(status_code=404, detail="No CRATOR results were found in this folder.")
        return path.resolve()

    @router.get("/runs/moves")
    def moves_state(dir: str):
        folder = known(dir)
        summary = runstore.read_summary(folder)
        scans = Path(str(summary.get("inputDir") or ""))
        inside = crator_folder_of(scans) if str(scans) else None
        return {
            "moves": moves.brief(folder),
            "off": f"The scanned sheets folder is inside “{inside.name}”, so its scans stay where they are." if inside else None,
            # Move now is offered for a batch never moved whose scans folder is still there.
            "canMove": bool(str(scans)) and scans.is_dir() and inside is None,
        }

    @router.post("/runs/moves/retry")
    async def moves_retry(request: Request):
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Request body must be JSON.") from None
        if not isinstance(body, dict):
            raise HTTPException(status_code=400, detail="Request body must be a JSON object.")
        folder = known(body.get("dir"))
        state = scan_moves.read_state(folder)
        if not _moving(state):
            moves.wait_ended(folder, 5.0)  # a move just over: its job is still ending (one job per batch)
        if moves.running(folder) or scan_moves.locked(folder):
            raise HTTPException(status_code=409, detail="The scans of this batch are being moved now.")
        if state and state.get("state") != "failed":
            moves.retry(folder)
        else:
            summary = runstore.read_summary(folder)
            scans = Path(str(summary.get("inputDir") or ""))
            if crator_folder_of(scans) is not None:
                raise HTTPException(status_code=400, detail="The scanned sheets folder is inside Processed_files or Error_files, so its scans stay where they are.")
            if not scans.is_dir():
                raise HTTPException(status_code=400, detail=f"The scanned sheets folder is not available: {scans}")
            if state and state.get("state") == "failed":
                # Asked again: a new plan (the earlier one could not be made).
                (scan_moves.moves_folder(folder) / scan_moves.STATE_FILE).unlink(missing_ok=True)
            processed = (str(body.get("processedDir") or "")).strip() or None
            errors = (str(body.get("errorDir") or "")).strip() or None
            from src.generic.result_files import output_root

            root = output_root(folder)
            problem = scan_moves.location_problem(scans, processed, errors, root if root != folder else None)
            if problem:
                raise HTTPException(status_code=400, detail=problem)
            moves.move_now(folder, processed, errors)
        return {"moves": moves.brief(folder)}

    @router.post("/runs/moves/open")
    async def moves_open(request: Request):
        """Open the Processed_files or Error_files folder a batch's scans went to (``{dir, which}``)."""
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Request body must be JSON.") from None
        folder = known(body.get("dir") if isinstance(body, dict) else None)
        which = str(body.get("which") or "")
        state = scan_moves.read_state(folder) or {}
        target = (state.get("roots") or {}).get({"processed": "processed", "errors": "errors"}.get(which, ""))
        if not target or not Path(target).is_dir():
            raise HTTPException(status_code=404, detail="That folder has not been made yet.")
        try:
            ctx.open_path(Path(target))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    return router
