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
from typing import Any, Callable, Dict, Iterable, List, Optional

from fastapi import APIRouter, HTTPException, Request

from src.generic import runstore, scan_moves
from src.generic.sheet_files import crator_folder_of, moved_with, path_text_key, read_bytes_patiently

log = logging.getLogger(__name__)

INDEX_FILE = "file_moves.json"
WAIT_POLL = 1.0
BUSY_RETRY = 30.0  # another process holds a batch's move: looked at again after this
SEEN_KEPT = 64  # the last state read of this many batches, for the screens while a state cannot be read
LIST_UNREAD = ("CRATOR cannot read its list of scans being moved just now (another program has it open). Start again "
               "in a moment.")
RECORD_UNREAD = ("The record of the moves of these scans cannot be read just now (another program has it open). Try "
                 "again in a moment.")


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
    """One truth: each batch's own move state (``scan_moves.read_state``: ``state.json``, or, when that was lost, the
    plan that cannot be). Every answer is read from it: a run or JPG copies refused, the plan's busy and left lines, the
    screens' "running", what goes on at start. "Busy" also needs someone at it: a job of this agent (also one waiting for
    the run's JPG copies) or another process holding the move's lock; a move whose state says "waiting" or "moving"
    with nobody at it (cut short, or one that could not even write its end) blocks nothing and is shown as stopped,
    with Try again. A state that could not be read at an instant (``unread``: on Windows a file being replaced, or held
    by another program) is moving while someone is at it, and decides nothing else: no "stopped", no run let in, no
    Try again written over it (review of 15 November 2026). The list of moves (``file_moves.json``, written durably)
    only says which batches to look at: a batch is put on it before its state says "waiting" and taken off after its
    state is final with nothing to try again; a list that cannot be read now is never read as empty.

    ``jobs``: the agent's JobManager (a move is a job of kind ``move``: the updater waits for it and a stop of
    CRATOR stops it between two files). ``invalidate``: forget a batch's cached readings (where its scans are).
    ``scans_changed``: forget what is known of a scans folder's contents (ADR-056's count of its sheets), told when a
    move from it starts and when it ends. ``known_batches``: the batches this agent knows (its Results list): a move
    of one of them not on the list (the list lost) still goes on at start. ``guard(batch, scans, action)``: run
    ``action`` (ask for a move from the screens) only while no run or JPG copies use the scans folder and the batch is
    not being processed again (the agent's own check, under its locks); raises ``HTTPException`` with the reason."""

    def __init__(self, *, jobs: Any, index_path: Path, invalidate: Callable[[Path], None] = lambda folder: None,
                 scans_changed: Callable[[Path], None] = lambda folder: None,
                 known_batches: Callable[[], Iterable[Any]] = lambda: ()) -> None:
        self.jobs = jobs
        self.index_path = Path(index_path)
        self.invalidate = invalidate
        self.scans_changed = scans_changed
        self.known_batches = known_batches
        self.guard: Optional[Callable[[Path, Path, Callable[[], Any]], Any]] = None
        self._lock = threading.RLock()
        self._seen: Dict[str, Dict[str, Any]] = {}
        # A run that ended "done" whose move could not even be recorded (the list of moves or the move's own record
        # could not be written): what the screens say about it, with the folders the run chose, until a move of it is
        # asked for. In memory: after a restart Results offers Move now for it (a batch never moved).
        self._not_moved: Dict[str, Dict[str, Any]] = {}

    # ------------------------------------------------------------ the list of moves not finished

    def _index(self) -> List[str]:
        """The batches whose moves are not over. A list that is there and cannot be read now (another program holds
        it) raises OSError: it is never taken for an empty one, which would let a run start beside a move, or drop
        the other moves from it when one is added."""
        with self._lock:
            try:
                data = read_bytes_patiently(self.index_path)
            except FileNotFoundError:
                return []
            try:
                items = json.loads(data.decode("utf-8"))
                return [str(item) for item in items if isinstance(item, str)]
            except (ValueError, TypeError):
                return []  # damaged (written durably, so only by the disk): the moves are found from their batches

    def _set_index(self, items: List[str]) -> None:
        """Written durably (flushed to disk, then a replace): after a power cut the list is the old one or the new."""
        with self._lock:
            unique: Dict[str, str] = {}
            for item in items:
                unique.setdefault(path_text_key(item), item)
            self.index_path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.index_path.with_name(f"{self.index_path.name}.{os.getpid()}.{uuid.uuid4().hex[:6]}.tmp")
            with open(temp, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(sorted(unique.values()), ensure_ascii=False))
                handle.flush()
                os.fsync(handle.fileno())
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

    def _settle(self, folder: Path, state: Optional[Dict[str, Any]]) -> None:
        """Off the list once nothing is left to do: a final state with no scan Try again could still move."""
        if not state or state.get("state") in ("off", "failed", "none") or (
                state.get("state") == "done" and not int(state.get("retryable") or 0)):
            try:
                self._drop(folder)
            except OSError:
                log.exception("%s could not be taken off the list of moves (it is looked at again at the next start)", folder)

    # ------------------------------------------------------------ asking for a move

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
        try:
            summary = runstore.read_summary(batch_dir)
        except OSError as exc:  # its record not readable (past the watcher's wait of about 10 s)
            return self._not_recorded(batch_dir, choice, exc)
        if not this_run(summary, run_id):
            log.warning("The record in %s is not this run's: its scans are not moved", batch_dir)
            return None
        # When the run began: when Start was pressed (the choice says), before the sheets were listed (ADR-056); else
        # what the record says (the reader's start, after the listing).
        started = choice.get("started")
        if not isinstance(started, (int, float)):
            started = run_id if isinstance(run_id, (int, float)) else _epoch(summary.get("created"))
        scans = Path(str(summary.get("inputDir") or scans_dir))
        try:
            # Listed before its state says "waiting" (the list holds every move not over). Work nobody watches: a list
            # held a moment is waited for (about 10 s), the list's lock let go between tries (screens need it).
            for attempt in range(40):
                try:
                    self._add(batch_dir)
                    break
                except PermissionError:
                    if attempt == 39:
                        raise
                    time.sleep(0.25)
            state = scan_moves.request_move(batch_dir, scans, choice.get("processed"), choice.get("errors"), str(summary.get("created") or ""), started)
        except OSError as exc:
            return self._not_recorded(batch_dir, choice, exc)
        self.start(batch_dir, wait_for)
        return state

    def _not_recorded(self, batch_dir: Path, choice: Dict[str, Any], exc: OSError) -> Dict[str, Any]:
        """A "done" run whose move could not be recorded: said on the run's finished panel and on Results (Try again
        moves the scans to the folders the run chose), never a silent "done" with the scans left behind."""
        words = ("The scans were not moved: CRATOR could not record their move (" + (
            "a file of the batch's record or of CRATOR's list of moves was held by another program"
            if isinstance(exc, PermissionError) else (exc.strerror or exc.__class__.__name__)) + "). Try again moves them.")
        log.warning("The move of %s's scans could not be recorded: %s", batch_dir, exc)
        with self._lock:
            self._not_moved[path_text_key(batch_dir)] = {"message": words, "processed": choice.get("processed"),
                                                         "errors": choice.get("errors")}
        return {"state": "failed", "message": words}

    def not_moved(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        """What a "done" run whose move could not be recorded left to say (and the folders it chose), or None."""
        with self._lock:
            return self._not_moved.get(path_text_key(batch_dir))

    def ask_again(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        """Try again: another pass of the batch's move (its state "waiting" again); the job is started by the caller."""
        if scan_moves.read_state(batch_dir) is None:
            return None
        self._add(batch_dir)  # listed before its state says "waiting" again
        return scan_moves.retry(batch_dir)

    def ask_now(self, batch_dir: Path, processed: Optional[str], errors: Optional[str]) -> Dict[str, Any]:
        """Move now: the move of a batch processed earlier (its record says where its scans were read)."""
        with self._lock:
            self._not_moved.pop(path_text_key(batch_dir), None)
        summary = runstore.read_summary(batch_dir)
        scans = Path(str(summary.get("inputDir") or ""))
        self._add(batch_dir)  # listed before its state says "waiting"
        return scan_moves.request_move(batch_dir, scans, processed, errors, str(summary.get("created") or ""), None)

    def retry(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        state = self.ask_again(batch_dir)
        if state is not None:
            self.start(batch_dir)
        return state

    def move_now(self, batch_dir: Path, processed: Optional[str], errors: Optional[str]) -> Dict[str, Any]:
        state = self.ask_now(batch_dir, processed, errors)
        self.start(batch_dir)
        return state

    def guarded(self, batch_dir: Path, scans: Path, action: Callable[[], Any]) -> Any:
        """``action`` under the agent's check (``guard``); without one, at once."""
        if self.guard is None:
            return action()
        return self.guard(Path(batch_dir), Path(scans), action)

    # ------------------------------------------------------------ running

    def start(self, batch_dir: Path, wait_for: Optional[Callable[[], bool]] = None) -> Optional[Dict[str, Any]]:
        """Run the batch's move as a job (one at a time per batch); None when one runs already. Whatever happens in
        it, the job ends with a final state that says why (``scan_moves`` ends its own; when even that fails, it is
        tried here) and blocks nothing afterwards."""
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
            except Exception as error:
                log.exception("The scans of %s could not be moved", batch_dir)
                state = scan_moves.end_cut_short(batch_dir, error) or {"state": "stopped"}
            finally:
                self._told_scans(batch_dir)
                self.invalidate(batch_dir)
            if state.get("state") == "busy" and not job.cancel_event.is_set():
                # Another CRATOR (one still closing) moves them: looked at again later.
                if not job.cancel_event.wait(BUSY_RETRY):
                    from src.generic.patient_io import in_background

                    # Work nobody watches: its reads wait for a file held a moment (about 10 s), never 0.2 s.
                    threading.Thread(target=in_background, args=(self.start, batch_dir), daemon=True).start()
            else:
                self._settle(batch_dir, state)  # kept while scans of it could still move: the Process screen says so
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
        """At start: every move not over goes on (a stop of CRATOR, a crash, an update or a power cut cut it short),
        also one the list lost: a known batch with a plan and no final state."""
        try:
            listed = self._index()
        except OSError:
            log.exception("The list of moves could not be read; the moves of the batches CRATOR knows still go on")
            listed = []
        candidates: Dict[str, Path] = {path_text_key(item): Path(item) for item in listed}
        try:
            for item in self.known_batches():
                folder = Path(str(item))
                if (scan_moves.moves_folder(folder) / scan_moves.PLAN_FILE).exists():
                    candidates.setdefault(path_text_key(folder), folder)
        except Exception:
            log.exception("The batches CRATOR knows could not be looked at for moves cut short")
        for folder in candidates.values():
            try:
                state = scan_moves.read_state(folder)
                # A state not read now (``unread``: held by another program, or another process is at the move) is
                # neither settled nor tried again: the job reads it when it can, or meets the other process's lock.
                if scan_moves.unfinished(state) or (state or {}).get("unread"):
                    self._add(folder)
                    if state.get("state") == "stopped" and not state.get("unread"):
                        scan_moves.retry(folder)
                    self.start(folder)
                else:
                    self._settle(folder, state)
            except Exception:
                log.exception("The move of %s could not be looked at; it is looked at again at the next start", folder)

    def wait_ended(self, batch_dir: Path, seconds: float) -> bool:
        """Wait up to ``seconds`` for the batch's move job to end (True when none runs)."""
        deadline = time.monotonic() + seconds
        while self.running(batch_dir):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)
        return True

    # ------------------------------------------------------------ what the screens ask

    def running(self, batch_dir: Path) -> bool:
        key = f"move:{path_text_key(batch_dir)}"
        return any(job.get("key") == key and job["state"] in ("queued", "running") for job in self.jobs.list("move"))

    def live(self, batch_dir: Path) -> bool:
        """Someone is at the batch's move now: a job of this agent, or another process holding its lock."""
        return self.running(batch_dir) or scan_moves.locked(batch_dir)

    def moving_now(self, batch_dir: Path, state: Optional[Dict[str, Any]] = None) -> bool:
        """Whether the batch's scans are being moved now: its state says waiting or moving, or could not be read now,
        and someone is at it (a job of this agent, or a process holding the move's lock)."""
        state = scan_moves.read_state(batch_dir) if state is None else state
        return (_moving(state) or bool(state and state.get("unread"))) and self.live(batch_dir)

    def _remember(self, key: str, state: Dict[str, Any]) -> None:
        with self._lock:
            self._seen.pop(key, None)
            self._seen[key] = state
            while len(self._seen) > SEEN_KEPT:
                self._seen.pop(next(iter(self._seen)))

    def brief(self, batch_dir: Path) -> Optional[Dict[str, Any]]:
        state = scan_moves.read_state(batch_dir)
        if not state:
            missed = self.not_moved(batch_dir)
            if missed:  # a "done" run whose move could not be recorded: shown as not moved, with Try again
                return {"state": "failed", "message": missed["message"], "total": 0, "moved": {}, "left": 0, "retryable": 1,
                        "running": False, "listFile": False}
            return None
        batch_key = path_text_key(batch_dir)
        unread = bool(state.get("unread"))
        live = (_moving(state) or unread) and self.live(batch_dir)
        if unread:
            # Not read at this instant (``scan_moves.read_state``): moving while someone is at it, with the counts
            # last read; else what was last read when that was final; else "cannot be read just now".
            with self._lock:
                seen = self._seen.get(batch_key)
            if live:
                state = dict(seen if seen and _moving(seen) else state, state="moving", message="")
            elif seen and not _moving(seen):
                state = seen
        else:
            self._remember(batch_key, state)
        keys = ("state", "message", "total", "moved", "left", "keptReasons", "keptSamples", "otherFiles", "renamed",
                "retryable", "foldersRemoved", "roots", "scans", "started", "finished")
        brief = {key: state.get(key) for key in keys}
        brief["running"] = bool(live)
        if _moving(state) and not live:
            # Asked for, and nobody at it (cut short, or a move that could not even write its end): shown as stopped,
            # with Try again; it blocks nothing.
            brief["state"] = "stopped"
            brief["message"] = brief.get("message") or ("The move was cut short (CRATOR stopped, or it could not go on). "
                                                        "What moved stays moved; Try again goes on.")
        brief["listFile"] = bool(state.get("listFile")) and Path(str(state.get("listFile"))).is_file()
        return brief

    def _same_scans(self, state: Dict[str, Any], scans: Path) -> bool:
        # Resolved: the move knows the scans folder as the run resolved it, the screen may give it another way.
        if not state.get("scans"):
            return False
        key = path_text_key(os.path.realpath(os.path.abspath(scans)))
        moving = path_text_key(os.path.realpath(os.path.abspath(str(state.get("scans") or ""))))
        return moving == key or moving.startswith(key.rstrip("\\/") + os.sep) or key.startswith(moving.rstrip("\\/") + os.sep)

    def busy_scans(self, scans: Path) -> Optional[str]:
        """Why a run (or JPG copies) cannot start on this scans folder now: the scans of a finished batch are being
        moved out of it (they would be read again). What could not be read now never lets one start: a list of moves
        not read refuses, a state not read is moving while someone is at it."""
        try:
            listed = self._index()
        except OSError:
            return LIST_UNREAD
        for item in listed:
            folder = Path(item)
            state = scan_moves.read_state(folder)
            if state and state.get("unread") and not state.get("scans"):
                try:
                    state = dict(state, scans=runstore.read_summary(folder).get("inputDir"))  # the scans its run read
                except Exception:
                    pass
            if not state or not self._same_scans(state, scans):
                continue
            if self.moving_now(folder, state):
                moved = state.get("moved") or {}
                done = int(moved.get("processed") or 0) + int(moved.get("errors") or 0)
                total = int(state.get("total") or 0)
                where = f" ({done:,} of {total:,})" if total else ""
                return (f"CRATOR is still moving the scans of batch {folder.name} out of this folder{where}. "
                        "Start again when that is done.")
        return None

    def left_behind(self, scans: Path) -> Optional[str]:
        """A warning before a run: scans of an earlier batch that could not be moved for a reason that may pass (open
        in another program, no permission ...) are still in this folder (a run now reads them again). Scans that stay
        for good (a link, a path too long, a scan changed since) are said once, on that batch's screens, not here."""
        try:
            listed = self._index()
        except OSError:
            return None  # a warning only: said at the next look
        for item in listed:
            folder = Path(item)
            state = scan_moves.read_state(folder)
            if not state or not self._same_scans(state, scans) or state.get("state") not in ("done", "stopped"):
                continue
            left = int(state.get("retryable") or 0)
            if left:
                return (f"{left:,} scan{'s' if left != 1 else ''} of batch {folder.name} could not be moved and "
                        f"{'are' if left != 1 else 'is'} still in this folder: a run now reads {'them' if left != 1 else 'it'} again. "
                        "Use Try again on the Results screen first.")
        return None

    def busy_batch(self, batch_dir: Path) -> Optional[str]:
        if self.moving_now(batch_dir):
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
    ``{dir, processedDir?, errorDir?}``: Try again (a move that left scans behind) or Move now (a batch never moved).
    ``POST /api/runs/moves/open`` ``{dir, which}``: Processed_files, Error_files or the list of files moved."""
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

    def moved_with_words(name: str) -> str:
        return (f"The scans of this batch were moved with batch {name} (both read the same scans): its pictures are found "
                "where that batch's move put them.")

    @router.get("/runs/moves")
    def moves_state(dir: str):
        folder = known(dir)
        summary = runstore.read_summary(folder)
        scans = Path(str(summary.get("inputDir") or ""))
        inside = crator_folder_of(scans) if str(scans) else None
        brief = moves.brief(folder)
        try:
            other, looked = (moved_with(folder, strict=True) if brief is None else None), True
            # A record that holds no proof of any scan (an older CRATOR): Move now is not offered, and the line says why.
            old = brief is None and other is None and scan_moves.unprovable(folder)
        except OSError:
            other, looked, old = None, False, False  # not read now: Move now is not offered on it (looked at again)
        return {
            "moves": brief,
            "off": f"The scanned sheets folder is inside “{inside.name}”, so its scans stay where they are." if inside else None,
            # Move now is offered for a batch never moved whose scans folder is still there, whose scans no other
            # batch's move took, and whose record can prove which file is each sheet's scan.
            "canMove": looked and not old and bool(str(scans)) and scans.is_dir() and inside is None and other is None,
            "movedWith": moved_with_words(other) if other else None,
            "noMove": scan_moves.OLD_RECORD if old else None,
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
        if moves.live(folder):
            raise HTTPException(status_code=409, detail="The scans of this batch are being moved now.")
        summary = runstore.read_summary(folder)
        scans = Path(str((state or {}).get("scans") or summary.get("inputDir") or ""))
        if state and state.get("state") != "failed":
            def action():
                asked = moves.ask_again(folder)
                if asked is not None:
                    moves.start(folder)
        else:
            if crator_folder_of(scans) is not None:
                raise HTTPException(status_code=400, detail="The scanned sheets folder is inside Processed_files or Error_files, so its scans stay where they are.")
            if not scans.is_dir():
                raise HTTPException(status_code=400, detail=f"The scanned sheets folder is not available: {scans}")
            try:
                other = moved_with(folder, strict=True)
                old = scan_moves.unprovable(folder)
            except OSError:
                raise HTTPException(status_code=409, detail=RECORD_UNREAD) from None
            if other:
                raise HTTPException(status_code=409, detail=moved_with_words(other))
            if old:
                raise HTTPException(status_code=400, detail=scan_moves.OLD_RECORD)
            chosen = moves.not_moved(folder) or {}  # Try again after a run's move that was not recorded: its folders
            processed = (str(body.get("processedDir") or chosen.get("processed") or "")).strip() or None
            errors = (str(body.get("errorDir") or chosen.get("errors") or "")).strip() or None
            from src.generic.result_files import output_root

            root = output_root(folder)
            problem = scan_moves.location_problem(scans, processed, errors, root if root != folder else None)
            if problem:
                raise HTTPException(status_code=400, detail=problem)

            def action():
                if state and state.get("state") == "failed":
                    # Asked again: a new plan (the earlier one could not be made).
                    (scan_moves.moves_folder(folder) / scan_moves.STATE_FILE).unlink(missing_ok=True)
                moves.ask_now(folder, processed, errors)
                moves.start(folder)
        # Never while a run reads that scans folder, JPG copies are made of it, or this batch is processed again
        # (its record is replaced then, and an open move record would stop that).
        moves.guarded(folder, scans, action)
        return {"moves": moves.brief(folder)}

    @router.post("/runs/moves/open")
    async def moves_open(request: Request):
        """Open the Processed_files or Error_files folder a batch's scans went to, or the list of the files moved
        (``{dir, which}``, which: processed, errors, list)."""
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Request body must be JSON.") from None
        folder = known(body.get("dir") if isinstance(body, dict) else None)
        which = str(body.get("which") or "")
        state = scan_moves.read_state(folder) or {}
        if state.get("unread"):
            raise HTTPException(status_code=409, detail=scan_moves.UNREAD_STATE)
        if which == "list":
            target = str(state.get("listFile") or "")
            if not target or not Path(target).is_file():
                raise HTTPException(status_code=404, detail="No file was moved besides the scans.")
        else:
            target = (state.get("roots") or {}).get({"processed": "processed", "errors": "errors"}.get(which, ""))
            if not target or not Path(target).is_dir():
                raise HTTPException(status_code=404, detail="That folder has not been made yet.")
        try:
            ctx.open_path(Path(target))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Could not open: {exc}") from None
        return {"ok": True, "path": str(target)}

    return router
