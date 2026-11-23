"""The end of a run: the batch's result files, written in named steps with progress (ADR-056).

The agent used to write the result files in its own process with every sheet in memory (``export.build_outputs``:
76 s and 3.4 GB for 1,09,080 sheets, with nothing on screen but "Writing result files"). The finish now runs as its own
process (``main.py --finish <batch folder>``, the same program as the bubble reader, so the installed CRATORRunner.exe
starts it too), holds one sheet at a time (``overlay.iter_sheets``) and says what it does:

    1. handwriting   keeping what the handwriting reader read (also when it was stopped part-way)
    2. check         the batch checks across sheets and the counts (a first pass over the sheets)
    3. files         the CSV and the Excel workbook, written in one pass, sheet by sheet
    4. access        the Access database, from the CSV

Each step is announced (``CRATOR_FINISH step=... index=... steps=... done=... total=...`` and a ``CRATOR_STAGE`` line in
words) and recorded in ``.crator/finish.json``: a finish that failed or was killed leaves which step it was at, and the
batch's record (written by the reader before) is untouched, so the batch opens in Results and Save result files writes
the files again. The files are exactly what ``build_outputs`` wrote before (it now calls ``write_result_files``).

One writer at a time (``files_lock``): the run's finish, Save result files, Save order, the Intelligence switch, a
second tab or a second CRATOR on the same batch all write its result files through ``write_result_files`` (or
``run_finish``), which hold an operating-system lock on the batch's ``.crator.lock`` (beside ``.crator``, a hidden empty
file) while they write; the bubble reader holds it too while it swaps a new record in (``runner._commit_run_dir``), so a
record is never replaced under a writer. Another writer is answered ``FilesBusy`` ("The result files of this batch are
being written; try again when that is done.") before it touches a file; the run's own finish and the record swap wait
for it instead. The system lets the lock go when its holder ends, also when it is killed, so a dead writer never blocks
the batch (its ``finish.json`` then reads "interrupted").
"""

from __future__ import annotations

import contextlib
import csv
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

from src.generic import overlay
from src.generic.runstore import run_dir, write_current_counts

FINISH_FILE = "finish.json"
# Beside the record, not in it: the record folder is swapped whole when the batch is processed again (a file held open
# inside it would stop the swap).
LOCK_FILE = ".crator.lock"
BUSY_WORDS = "The result files of this batch are being written; try again when that is done."
STEP_WORDS = {
    "handwriting": "Keeping the handwriting read",
    "check": "Checking the batch",
    "files": "Writing the result files",
    "access": "Writing the Access database",
}
CHUNK = 500  # sheets turned into rows at a time (export.table_rows)
# Access: a database holds at most 2 GB and a table 255 columns. Measured 14 November 2026: about 22 bytes a cell
# (17.5 MB for 10,000 sheets x 80 columns), so a batch is refused before the database is begun past MAX_ACCESS_BYTES.
ACCESS_BYTES_PER_CELL = 22
MAX_ACCESS_BYTES = int(1.8 * 1024 ** 3)
MAX_ACCESS_COLUMNS = 255

Progress = Callable[[str], None]


# ------------------------------------------------------------------ one writer of a batch's result files at a time


class FilesBusy(RuntimeError):
    """Another writer holds the batch's result files (``files_lock``)."""

    def __init__(self) -> None:
        super().__init__(BUSY_WORDS)


@contextlib.contextmanager
def files_lock(output_dir: Path, wait: float = 0.0, waiting: Optional[Callable[[], None]] = None) -> Iterator[None]:
    """Hold the batch's result files (and its record's place) while they are written: an operating-system lock on a
    byte of ``<batch>/.crator.lock`` (``batch_lock.FILES_AT``), across threads, processes and CRATOR windows, released by
    the system when the holder ends (also killed). Raises ``FilesBusy`` when another writer holds it; with ``wait``
    (seconds), waits that long first, calling ``waiting()`` now and then. A thread already holding it goes on."""
    from src.generic import batch_lock

    with batch_lock.hold(output_dir, batch_lock.FILES_AT, wait=wait, waiting=waiting, busy=FilesBusy):
        yield


# How long background work that must write handwriting.jsonl (a Read with AI's merge, its kept answers put in) waits for
# a writer of the batch's result files: as the run's own record swap (run_folders.swap_record), a files write at 1 lakh
# sheets (Excel, Access) takes minutes.
FILES_WRITER_WAIT = 3600.0


def files_busy(output_dir: Path) -> bool:
    """Whether a writer holds the batch's result files now (``files_lock``). Never makes the lock file."""
    from src.generic import batch_lock

    return batch_lock.held_elsewhere(output_dir, batch_lock.FILES_AT)


# ------------------------------------------------------------------ result files older than the record (review F1)

BEHIND_FILE = "files-behind.json"  # in the record: what the result files do not show yet
BEHIND_SHOWN = 6  # the latest changes named


def note_files_behind(output_dir: Path, what: str) -> None:
    """A change the batch's result files do not show yet (``what``, in words: "the Intelligence switch (now off)").
    Durable: written before the change is made, so a closed screen or a closed CRATOR never loses it; cleared only by
    a write of the files that began after it (``write_result_files``). Under run.json's lock (a leaf lock: nothing
    else is asked for while it is held). Never raises: a record that cannot take the note is left as it is."""
    from src.generic.patient_io import retried

    try:
        retried(_note_now, output_dir, [str(what)])
    except Exception as error:  # held past the waits; or a note that is not what it should be (WP-A's re-check, 3)
        if not isinstance(error, OSError):
            import logging

            logging.getLogger(__name__).warning("The files-behind note of %s could not be written (%r): kept in memory",
                                                output_dir, error)
        # Never dropped without a word: kept in this process and shown by Results (``files_behind``) until a write of
        # the files that began after this change is recorded done.
        with _UNSAVED_LOCK:
            when, names = _UNSAVED_NOTES.get(_note_key(output_dir), (time.time(), []))
            _UNSAVED_NOTES[_note_key(output_dir)] = (when, [name for name in names if name != what] + [str(what)])


def _note_now(output_dir: Path, whats: List[str], wait: float = 15.0) -> None:
    """Add ``whats`` to the batch's files-behind note, under run.json's lock (``wait``: how long to wait for it)."""
    from src.generic.patient_io import replace_patiently
    from src.generic.runstore import summary_lock

    path = run_dir(output_dir) / BEHIND_FILE
    with summary_lock(output_dir, wait=wait):  # short waits under it (a screen's request needs it)
        try:
            state = _read_behind(path, strict=True) or {"n": 0, "what": []}
        except OSError:
            # Not readable just now: never taken for no note, whose count started again would let a write that began
            # before this change clear it (the files said up to date without it). A count no write began with: only a
            # write that begins after this change clears the note.
            state = {"n": time.time_ns(), "what": []}
        names = [str(item) for item in state.get("what") or [] if str(item) not in whats] + [str(item) for item in whats]
        state = {"n": int(state.get("n") or 0) + 1, "what": names[-BEHIND_SHOWN:],
                 "since": state.get("since") or datetime.now(timezone.utc).isoformat()}
        temp = path.with_name(f"{BEHIND_FILE}.{os.getpid()}.{threading.get_ident()}.tmp")
        temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        try:
            replace_patiently(temp, path)  # refused while Results' summary reads the note: tried again
        except OSError:
            temp.unlink(missing_ok=True)
            raise


# Changes the files-behind note could not take (its file held past every wait), per batch: (since when, what). Shown by
# ``files_behind`` until finish.json says a write of the files began after them and ended done; each later look
# (``files_behind``) tries once to write them into the note, and drops them here once it did (WP-A's review, L2): only
# an agent closed within those seconds loses them.
_UNSAVED_NOTES: Dict[str, Tuple[float, List[str]]] = {}
_UNSAVED_LOCK = threading.Lock()


def _note_key(output_dir: Path) -> str:
    return os.path.normcase(os.path.abspath(str(output_dir)))


def _unsaved_note(output_dir: Path) -> Optional[Tuple[float, List[str]]]:
    """A note this process could not write and no later write of the files has covered (else dropped here)."""
    with _UNSAVED_LOCK:
        unsaved = _UNSAVED_NOTES.get(_note_key(output_dir))
    if unsaved is None:
        return None
    try:
        finished = read_finish(output_dir)
    except OSError:
        return unsaved
    try:
        began = datetime.fromisoformat(str((finished or {}).get("started"))).timestamp()
    except (TypeError, ValueError):
        began = 0.0
    if finished and finished.get("state") == "done" and began > unsaved[0]:
        with _UNSAVED_LOCK:
            _UNSAVED_NOTES.pop(_note_key(output_dir), None)
        return None
    try:  # once more into the note itself (it survives a restart then): a look of Results' never waits long for it
        _note_now(output_dir, unsaved[1], wait=0.5)
    except Exception:  # held; or a note that is not what it should be: still said from memory
        return unsaved
    with _UNSAVED_LOCK:
        if _UNSAVED_NOTES.get(_note_key(output_dir)) == unsaved:
            _UNSAVED_NOTES.pop(_note_key(output_dir), None)
    return None


def files_behind(output_dir: Path) -> Optional[Dict[str, Any]]:
    """What the result files do not show yet (``{"what": [...], "since"}``), or None when they show the record."""
    unsaved = _unsaved_note(output_dir)  # first: it may write a change it kept into the note
    state = _read_behind(run_dir(output_dir) / BEHIND_FILE)
    if unsaved is not None:  # a change the note could not take: still said
        what = [str(item) for item in (state or {}).get("what") or []]
        since = (state or {}).get("since") or datetime.fromtimestamp(unsaved[0], timezone.utc).isoformat()
        return {"what": [item for item in what if item not in unsaved[1]] + unsaved[1], "since": since}
    if not state or not state.get("what"):
        return None
    return {"what": list(state["what"]), "since": state.get("since")}


def _read_behind(path: Path, strict: bool = False) -> Optional[Dict[str, Any]]:
    """The note (None: none). An instant it cannot be opened is waited out; after that ``strict`` raises the error."""
    from src.generic.patient_io import read_bytes_patiently

    try:
        state = json.loads(read_bytes_patiently(path).decode("utf-8"))
        return state if isinstance(state, dict) else None
    except FileNotFoundError:
        return None
    except OSError:
        if strict:
            raise
        return None
    except ValueError:
        return None


def _behind_seen(output_dir: Path) -> int:
    """How many changes the files did not show when a write began (it shows them all when it ends)."""
    state = _read_behind(run_dir(output_dir) / BEHIND_FILE)
    return int((state or {}).get("n") or 0)


def _files_caught_up(output_dir: Path, seen: int) -> None:
    """A write that began when ``seen`` changes were noted has ended: it shows them, so the note goes, unless a change
    came while it wrote (that one is not in the files)."""
    from src.generic.runstore import summary_lock

    path = run_dir(output_dir) / BEHIND_FILE
    try:
        with summary_lock(output_dir):
            state = _read_behind(path, strict=True)  # not read just now: the note stays (never cleared unseen)
            if state is not None and int(state.get("n") or 0) == seen:
                path.unlink(missing_ok=True)
    except (OSError, TypeError, ValueError):  # held, or not a note: it stays (the files are written)
        pass


def indian(number: int) -> str:
    """1,09,080: numbers as the screen writes them (Indian grouping)."""
    text = str(int(number))
    sign = "-" if text.startswith("-") else ""
    text = text.lstrip("-")
    if len(text) <= 3:
        return sign + text
    head, tail = text[:-3], text[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups + [tail])


class Steps:
    """Announces the steps of a finish and records them in ``finish.json``."""

    def __init__(self, output_dir: Path, names: Sequence[str], progress: Optional[Progress], run_id: Optional[str] = None,
                 formats: Sequence[str] = (), carried: Optional[Dict[str, Any]] = None) -> None:
        self.output_dir = Path(output_dir)
        self.names = list(names)
        self.progress = progress
        self.state: Dict[str, Any] = {
            "state": "running", "step": None, "steps": self.names, "runId": run_id, "formats": list(formats),
            "started": datetime.now(timezone.utc).isoformat(), "pid": os.getpid(),
            # The run's handwriting (review F2): where its stage is, whether it is in the record, what was lost; kept
            # from finish to finish until the handwriting is in the record or read again.
            **{key: value for key, value in (carried or {}).items() if key in HANDWRITING_KEYS},
        }
        self.current: Optional[str] = None
        self._last = 0.0
        self._save()

    def _save(self) -> None:
        write_finish_state(self.output_dir, self.state)

    def _say(self, line: str) -> None:
        if self.progress is not None:
            self.progress(line)

    def begin(self, name: str, words: Optional[str] = None) -> None:
        self.current = name
        self.state["step"] = name
        self._save()
        index = self.names.index(name) + 1
        self._say(f"CRATOR_FINISH step={name} index={index} steps={len(self.names)} done=0 total=0")
        self._say(f"CRATOR_STAGE status=finishing message={words or STEP_WORDS[name]} (step {index} of {len(self.names)})")
        self._last = time.perf_counter()

    def count(self, done: int, total: int, words: str, force: bool = False) -> None:
        now = time.perf_counter()
        if not force and now - self._last < 0.25:
            return
        self._last = now
        index = self.names.index(self.current) + 1
        self._say(f"CRATOR_FINISH step={self.current} index={index} steps={len(self.names)} done={done} total={total}")
        of = f" of {indian(total)}" if total else ""
        self._say(f"CRATOR_STAGE status=finishing message={words}: {indian(done)}{of} sheets (step {index} of {len(self.names)})")

    def end(self, result: Dict[str, Any]) -> None:
        self.state.update(state="done", step=None, ended=datetime.now(timezone.utc).isoformat(), **result)
        try:
            self._save()
        except OSError:
            # The files ARE written: never a failure for that (review 3, F1); said in words instead (the run's end
            # reads it from the finish's lines when finish.json does not hold this finish).
            self._say("CRATOR_WARNING message=" + UNRECORDED_WORDS)

    def fail(self, error: BaseException) -> None:
        self.state.update(state="failed", ended=datetime.now(timezone.utc).isoformat(), error=failure_words(error))
        try:
            self._save()
        except OSError:
            pass  # the step's own error is what is raised and said; Results shows the finish as not ended


UNRECORDED_WORDS = ("The result files are written, but how they were written could not be recorded (another program "
                    "held the batch's .crator\\finish.json): Results may say this batch's files were not written "
                    "whole. They were; Save result files on the Results screen records it again.")


def failure_words(error: BaseException) -> str:
    """Why a step failed, in words (no traceback)."""
    from src.generic.export import LockedOutput

    if isinstance(error, LockedOutput):
        return error.message
    if isinstance(error, OSError) and getattr(error, "errno", None) == 28 or getattr(error, "winerror", None) in (39, 112):
        return "The disk is full: free some space, then click Save result files."
    if isinstance(error, OSError) and error.filename:
        where = Path(str(error.filename))
        if isinstance(error, FileExistsError) or getattr(error, "winerror", None) == 183:
            return (f"“{where.name}” in “{where.parent}” is a file where CRATOR puts a folder of that name: rename "
                    "or move it, then click Save result files.")
        if isinstance(error, PermissionError):
            # A refused read and a refused write look alike here: worded for both.
            return (f"Windows did not let CRATOR use “{where}” (read-only, or held by another program at that moment): "
                    "close what holds it, then click Save result files.")
        return f"{error.strerror or error.__class__.__name__}: “{where}”."
    text = str(error).strip() or error.__class__.__name__
    return text[:400]


def write_finish_state(output_dir: Path, state: Dict[str, Any]) -> None:
    """``.crator/finish.json``, written whole then renamed (a reader never sees half of it). Windows refuses the rename
    while a reader holds the file (the Results screen's look every 3 seconds): tried again (``patient_io.WRITE_WAITS``,
    about 9.5 s), then PermissionError: a finish's "done", or its record of the run's handwriting, is never lost unsaid."""
    from src.generic.patient_io import replace_patiently

    path = run_dir(output_dir) / FINISH_FILE
    temp = path.with_name(f"{FINISH_FILE}.{os.getpid()}.tmp")
    try:
        temp.write_bytes(json.dumps(state, indent=1, ensure_ascii=False).encode("utf-8"))
        replace_patiently(temp, path)
    except OSError as error:
        try:
            temp.unlink()
        except OSError:
            pass
        if isinstance(error, PermissionError):
            raise


def read_finish(output_dir: Path) -> Optional[Dict[str, Any]]:
    """The batch's last finish (None for a batch made before finishes were recorded, or none yet). A finish.json that is
    there and cannot be opened just now (being replaced, or held by another program) is waited for
    (``patient_io.READ_WAITS``), then PermissionError: never "no finish", which would drop the run's handwriting
    record, start its step again over a newer reading, or let its stage be deleted."""
    from src.generic.patient_io import read_bytes_patiently

    try:
        data = read_bytes_patiently(run_dir(output_dir) / FINISH_FILE)
    except FileNotFoundError:
        return None
    try:
        state = json.loads(data.decode("utf-8"))
        return state if isinstance(state, dict) else None
    except ValueError:
        return None


def pid_alive(pid: Any) -> bool:
    """Whether a process of this id is running (a finish that was killed left "running" in finish.json)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def finish_state(output_dir: Path) -> Optional[Dict[str, Any]]:
    """The batch's last finish for the Results screen: ``state`` done / running / failed / interrupted (it was running and
    its process is gone: killed, or CRATOR closed) / reading (the record is in place, the run still reads its
    handwriting; its finish comes after),
    ``step``, ``error``, ``steps``, ``handwritingLost`` (``{"rows"}``: the run's handwriting is not in the record and its
    stage is gone: read it again). None: no finish recorded (a batch from before finishes were recorded). A finish.json
    that cannot be read for this look (held past its waits): the answer given last for this batch, else None; never an
    error (the summary is asked every 3 s while a finish runs)."""
    key = _note_key(output_dir)
    try:
        state = read_finish(output_dir)
    except OSError:
        with _UNSAVED_LOCK:
            if key in _FINISH_SHOWN:
                return _FINISH_SHOWN[key]
        # A first look that cannot read it: "unknown" (the screen keeps asking), never "no finish" (WP-A's review, L1).
        return {"state": "unknown", "step": None, "steps": [], "error": None, "started": None, "ended": None,
                "formats": [], "handwritingLost": None}
    answer = _finish_answer(output_dir, state)
    with _UNSAVED_LOCK:
        _FINISH_SHOWN[key] = answer
    return answer


_FINISH_SHOWN: Dict[str, Optional[Dict[str, Any]]] = {}  # each batch's finish as Results was last told


def _finish_answer(output_dir: Path, state: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if state is None:
        return None
    answer = {key: state.get(key) for key in ("state", "step", "steps", "error", "started", "ended", "formats", "handwritingLost")}
    # Running only while its writer holds the files (files_lock); the lock is let go when the writer ends, even
    # killed, so this is not fooled by a process id used again.
    if answer["state"] == "running" and not files_busy(output_dir):
        answer["state"] = "interrupted"
    if answer["state"] == "pending":
        from src.generic.batch_lock import run_busy

        # The run put its record in place: its handwriting is still being read, or its finish writes the files (it
        # holds them); else its finish never began (CRATOR was closed): Save result files does it, handwriting first.
        if files_busy(output_dir):
            answer["state"] = "running"
        else:
            answer["state"] = "reading" if run_busy(output_dir) else "interrupted"
    if answer["state"] == "done" and pending_handwriting(output_dir, state) is not None:
        answer["state"] = "interrupted"  # files written meanwhile, but not the run's handwriting step (review F2)
        answer["step"] = "handwriting"
    if answer.get("step") in STEP_WORDS:
        answer["stepWords"] = STEP_WORDS[answer["step"]]
    return answer


# ------------------------------------------------------------------ step 1: the handwriting read during the run

# finish.json's record of the run's handwriting, carried from finish to finish (review F2): ``handwritingFrom`` the
# reader's stage folder, ``handwritingKept`` its rows are in the record, ``handwritingRows`` how many sheets it holds,
# ``handwritingLost`` (``{"rows"}``) the stage is gone before its rows were kept: read the handwriting again.
HANDWRITING_KEYS = ("handwritingFrom", "handwritingKept", "handwritingRows", "handwritingLost")
KEPT_STAGES = "handwriting-kept"  # where the agent keeps a stage whose rows are not in the record yet (local data)


def copy_whole(source: Path, target: Path) -> None:
    """``target`` becomes a copy of ``source`` whole, or stays as it was: written beside it, flushed to the disk, then
    moved into place."""
    import shutil

    temp = Path(target).with_name(f"{Path(target).name}.{os.getpid()}.copy.tmp")
    try:
        with Path(source).open("rb") as reading, temp.open("wb") as writing:
            shutil.copyfileobj(reading, writing, 1024 * 1024)
            writing.flush()
            os.fsync(writing.fileno())
        from src.generic.patient_io import replace_patiently

        replace_patiently(temp, target)  # refused while a reader holds it (the Results list reading it): tried again
    except BaseException:
        try:
            temp.unlink()
        except OSError:
            pass
        raise


def pending_handwriting(output_dir: Path, state: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """The run's handwriting not in the record yet (``{"from": stage, "rows"}``): its finish failed, was stopped or never
    began before the handwriting step ended. None when there is none."""
    state = read_finish(output_dir) if state is None else state
    if not state or not state.get("handwritingFrom") or state.get("handwritingKept"):
        return None
    return {"from": Path(str(state["handwritingFrom"])), "rows": state.get("handwritingRows")}


def stage_rows(stage_dir: Path) -> Optional[int]:
    """How many sheets a reader's stage holds handwriting of (its handwriting.jsonl, else its checkpoint without the rows
    a later line revoked: ADR-059), or None."""
    from src.generic.handwriting import CHECKPOINT_FILE, checkpoint_attempts

    if not (Path(stage_dir) / "handwriting.jsonl").is_file() and (Path(stage_dir) / CHECKPOINT_FILE).is_file():
        try:
            return len(checkpoint_attempts(Path(stage_dir) / CHECKPOINT_FILE, lambda row: None))
        except OSError:
            return None
    for name in ("handwriting.jsonl",):
        path = Path(stage_dir) / name
        if path.is_file():
            seen = set()
            try:
                with path.open("r", encoding="utf-8", errors="ignore") as handle:
                    for line in handle:
                        try:
                            row = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(row, dict) and row.get("path"):
                            seen.add(str(row["path"]))
            except OSError:
                return None
            return len(seen)
    return None


def keep_stage_until_kept(stage_dir: Path, output_dir: Path, keep_root: Path, run_id: Optional[str] = None) -> Optional[Path]:
    """At a run's end (the agent's watcher): the reader's stage is put away only once its rows are in the record. Else
    it is moved to ``keep_root/<runId>-<hex>`` (out of the window's working folder, which the next run of the window
    empties) and finish.json says where, with how many sheets it holds, so the next finish (Save result files, any
    files job) does the handwriting step from it; a finish.json that could not say so still finds it by the run's id
    (``kept_stages``). ``run_id``: the run's own (the agent's), so the name holds it even when finish.json is not read.
    Returns where the stage is kept, or None (nothing to keep)."""
    stage_dir = Path(stage_dir)
    if not stage_dir.is_dir():
        return None
    with files_lock(output_dir, wait=600):
        try:
            state, unread = read_finish(output_dir), None
        except OSError as error:  # not readable: the stage is kept all the same (the window's next run would empty it)
            state, unread = None, error
        if state is None:
            state = {"state": "pending", "step": "handwriting", "steps": ["handwriting"]}
        if state.get("handwritingKept"):
            return None
        import uuid

        keep_root = Path(keep_root)
        keep_root.mkdir(parents=True, exist_ok=True)
        kept = keep_root / f"{(run_id or state.get('runId') or 'run')}-{uuid.uuid4().hex[:8]}"
        from src.generic.patient_io import replace_patiently

        try:
            replace_patiently(stage_dir, kept)  # a file of the stage held for a moment (antivirus, the indexer): tried again
        except OSError:
            kept = stage_dir  # another drive: left where it is (the window's next run would empty it: said then)
        if unread is not None:
            # Never written over a finish.json not read: said, with where the run's handwriting is kept.
            raise OSError(f"The run's handwriting is kept in {kept}; finish.json could not be read to record it: {unread}")
        state["handwritingFrom"] = str(kept)
        state["handwritingRows"] = stage_rows(kept)
        write_finish_state(output_dir, state)
        return kept


READ_AGAIN_UNRECORDED = ("The handwriting just read is in the results. That it replaces the run's own reading could not "
                         "be recorded (another program held the batch's .crator\\finish.json): Results may still say the "
                         "run's handwriting was lost. It was not: this reading replaced it, and nothing needs reading again.")


def handwriting_read_again(output_dir: Path) -> Optional[str]:
    """A reading of the batch's handwriting from Results ended (its rows are the record's now): what was lost of the
    run's is no longer said, and a stage still waiting is let go (doing its step later would put its older rows over
    this reading's). Never raises after that reading (review 3, F1): returns the words to show when finish.json could
    not be read or written (None when all is recorded)."""
    import shutil

    def owed(state: Optional[Dict[str, Any]]) -> bool:
        return bool(state) and bool(state.get("handwritingLost") or pending_handwriting(output_dir, state) is not None)

    def settle() -> Optional[str]:
        try:
            if not owed(read_finish(output_dir)):
                return None  # nothing to settle: the files lock is not asked for (a writer may hold it for a long while)
            with files_lock(output_dir, wait=600):
                state = read_finish(output_dir)
                if not owed(state):
                    return None
                stage = Path(str(state.get("handwritingFrom") or ""))
                state.pop("handwritingLost", None)
                state["handwritingKept"] = True
                try:
                    write_finish_state(output_dir, state)
                except OSError:
                    # Not written (held past its waits): the stage still goes, so that its older rows are never put
                    # over this reading by the next finish.
                    if stage.name and stage.parent.name == KEPT_STAGES:
                        shutil.rmtree(stage, ignore_errors=True)
                    return READ_AGAIN_UNRECORDED
        except OSError:
            return READ_AGAIN_UNRECORDED
        if stage.name and stage.parent.name == KEPT_STAGES:
            shutil.rmtree(stage, ignore_errors=True)
        return None

    try:
        return settle()
    except Exception:  # the files lock past its wait (FilesBusy), a finish.json that is not one: the reading is in
        import logging

        logging.getLogger(__name__).exception("That a reading of %s replaced the run's handwriting could not be recorded",
                                              output_dir)
        return READ_AGAIN_UNRECORDED
    finally:
        # Whatever finish.json said or could take: every stage the agent kept for this run goes too (found by the run's
        # id, H1), so the next finish never puts its older rows over this newer reading (WP-A's re-check, point 1).
        _let_go_kept(output_dir)


LET_GO = ".let-go"  # in a kept stage that could not be removed after a newer reading: never taken by a finish


def _let_go_kept(output_dir: Path) -> None:
    """A newer reading of the batch is in the record: the stages kept for its run (``<runId>-*``) go; one that cannot
    be removed is marked (``LET_GO``) so that ``kept_stages`` never offers it. Never raises (after the reading)."""
    import logging
    import shutil

    try:
        stages = kept_stages(_run_id_of(output_dir, None))
    except Exception:  # run.json held past its waits, or not JSON (WP-A's re-check, 3): logged, never a failed reading
        logging.getLogger(__name__).warning("The run of %s could not be read to let its kept handwriting go", output_dir,
                                            exc_info=True)
        return
    for stage in stages:
        shutil.rmtree(stage, ignore_errors=True)
        if stage.exists():
            try:
                (stage / LET_GO).write_text("A newer reading of the batch replaced this stage's rows.", encoding="utf-8")
            except Exception:
                logging.getLogger(__name__).exception("A kept stage of %s could neither go nor be marked: %s", output_dir, stage)


def _pending_step(output_dir: Path, handwriting_from: Optional[Path], previous: Optional[Dict[str, Any]]) -> Tuple[Optional[Path], Optional[Dict[str, Any]]]:
    """The handwriting step a finish does: the run's own (``handwriting_from``), else the run's that is still not in the
    record (``pending_handwriting``: its finish failed, was stopped or never began) when its stage is there. Returns
    ``(stage, lost)``: ``lost`` (``{"rows"}``) when the stage is gone: never written as blanks taken for readings."""
    if handwriting_from is not None:
        return Path(handwriting_from), None
    pending = pending_handwriting(output_dir, previous)
    if pending is not None and pending["from"].is_dir():
        return pending["from"], None
    if not (previous or {}).get("handwritingKept"):
        # Its stage named nowhere, or gone from where it was named: one the agent kept for this run (<runId>-*), where
        # finish.json could not say so (WP-A's review, H1), is used before anything is said lost. More than one: said
        # with their folders, never guessed.
        found = kept_stages(_run_id_of(output_dir, previous))
        if len(found) == 1:
            return found[0], None
        if len(found) > 1:
            raise RuntimeError("The handwriting read in this run is kept in more than one folder: "
                               + "; ".join(str(item) for item in found) + ". Keep the right one there (move the others "
                               "away), then click Save result files.")
    if pending is None:
        return None, (previous or {}).get("handwritingLost")
    return None, {"rows": pending.get("rows")}


def _run_id_of(output_dir: Path, previous: Optional[Dict[str, Any]]) -> str:
    run_id = str((previous or {}).get("runId") or "")
    if not run_id:
        from src.generic.runstore import read_summary

        try:
            run_id = str(read_summary(output_dir).get("runId") or "")
        except FileNotFoundError:
            run_id = ""
    return run_id


def kept_stages(run_id: str) -> List[Path]:
    """The stages the agent kept for this run (``<local data>/handwriting-kept/<runId>-<8 hex>``), oldest first."""
    if not run_id:
        return []
    import re

    from src.generic.library import local_data_dir

    root = local_data_dir() / KEPT_STAGES
    pattern = re.compile(re.escape(run_id) + r"-[0-9a-f]{8}")
    try:
        found = [item for item in root.iterdir() if pattern.fullmatch(item.name) and item.is_dir() and not (item / LET_GO).exists()]
    except FileNotFoundError:
        return []
    return sorted(found, key=lambda item: item.stat().st_mtime_ns)


def _after_kept(output_dir: Path, stage: Path) -> None:
    """The run's handwriting is in the record: a stage the agent kept for it goes."""
    import shutil

    if Path(stage).parent.name == KEPT_STAGES:
        shutil.rmtree(stage, ignore_errors=True)


def keep_handwriting(stage_dir: Path, output_dir: Path) -> Dict[str, Any]:
    """Put what the handwriting reader of the run read into the batch's record: its ``handwriting.jsonl`` when it read
    every sheet, else the rows its checkpoint holds (a reading stopped part-way, ``handwriting.keep_partial_results``).
    Returns ``{"warnings", "handwritingFailed", "handwritingStoppedNote"}``, worded as the finished run shows them."""
    import shutil

    warnings: List[str] = []
    failed = 0
    stopped_note = False
    # The reader's handwriting.jsonl is whole or absent (WP-D's write_in_order moves a finished temporary file into
    # place); without it (the reader stopped or was killed before its end), its checkpoint's rows are kept.
    rows_path = Path(stage_dir) / "handwriting.jsonl"
    record = run_dir(output_dir)
    if rows_path.exists():
        # Copied whole or not at all (review F2): a full disk or a kill in the middle leaves the record as it was, and
        # the step is done again from the stage.
        copy_whole(rows_path, record / "handwriting.jsonl")
        try:
            with rows_path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    if line.strip() and json.loads(line).get("error"):
                        failed += 1
        except Exception:
            pass
    else:
        from src.generic.handwriting import keep_partial_results

        try:
            kept, failed = keep_partial_results(Path(stage_dir), record)
        except Exception:
            kept, failed = 0, 0
        if kept or failed:
            warnings.append(
                f"Handwriting reading stopped after {kept + failed} sheet(s); what was read is kept. "
                "Continue reading handwriting on the Results screen reads the rest."
            )
        else:
            warnings.append("Handwriting reading did not finish; its columns were left blank.")
        stopped_note = True
    return {"warnings": warnings, "handwritingFailed": failed, "handwritingStoppedNote": stopped_note}


# ------------------------------------------------------------------ steps 2-4: the result files


def _recorded_total(summary: Dict[str, Any]) -> int:
    """The batch's number of sheets as run.json records it (0 when it does not)."""
    try:
        return int((summary.get("counts") or {}).get("total") or 0)
    except (TypeError, ValueError):
        return 0


def _lockstep(source: Iterator[Tuple[List[str], Dict[str, Any]]]) -> Tuple[Iterator[List[str]], Iterator[Dict[str, Any]]]:
    """Two iterators over ``(row, sheet)`` pairs, read in turns (``zip(rows, sheets)`` in export.write_xlsx)."""
    waiting: List[Dict[str, Any]] = []

    def rows() -> Iterator[List[str]]:
        for row, sheet in source:
            waiting.append(sheet)
            yield row

    def sheets() -> Iterator[Dict[str, Any]]:
        while True:
            if not waiting:
                return
            yield waiting.pop(0)

    return rows(), sheets()


def access_problem(rows: int, columns: int) -> Optional[str]:
    """Why the Access database is not written for a batch this size (None: it is written)."""
    if columns > MAX_ACCESS_COLUMNS:
        return (f"Access tables hold at most {MAX_ACCESS_COLUMNS} columns and the result files have {columns}: the Access "
                "database was not written. The CSV and Excel files hold every column.")
    estimate = rows * columns * ACCESS_BYTES_PER_CELL
    if estimate > MAX_ACCESS_BYTES:
        return (f"An Access database holds at most 2 GB; {indian(rows)} sheets x {columns} columns would be about "
                f"{estimate / 1024 ** 3:.1f} GB, so it was not written. The CSV and Excel files hold every sheet.")
    return None


def write_result_files(
    output_dir: Path,
    formats: Sequence[str] = ("csv", "xlsx"),
    progress: Optional[Progress] = None,
    keep_locked: bool = False,
    steps: Optional[Steps] = None,
    wait: float = 0.0,
    waiting: Optional[Callable[[], None]] = None,
) -> Dict[str, Any]:
    """``export.build_outputs``' work, one sheet at a time: the same files, the same answer (``written``: the paths,
    ``fileWarnings``, ``accessWarning``, ``counts``). A CSV another program holds keeps its old contents and, with
    ``keep_locked``, is reported instead of raised (inspection E4). ``FilesBusy`` when another writer holds the batch's
    files (``files_lock``) past ``wait`` seconds (``waiting()`` told meanwhile): nothing is touched. Written whole,
    the files show every change noted before they began (``note_files_behind``): that note goes."""
    notes: List[str] = []
    with files_lock(output_dir, wait=wait, waiting=waiting):
        seen = _behind_seen(output_dir)
        from src.generic.batch_lock import run_busy

        if steps is None and not run_busy(output_dir):
            # Outside a finish (the Intelligence switch, a reading's files, a Google batch's): the run's handwriting
            # step a finish did not end is done first, from its stage (review F2). Not while the run still holds the
            # batch (its reader may still be reading; its own finish does the step).
            previous = read_finish(output_dir)
            stage, lost = _pending_step(output_dir, None, previous)
            if stage is not None:
                keep_handwriting(stage, output_dir)
                if _mark_kept(output_dir):
                    _after_kept(output_dir, stage)
                else:  # in the record, not recorded so: its stage stays (the next finish puts the same rows in again)
                    notes.append(KEPT_UNRECORDED)
            elif lost is not None and previous is not None and not previous.get("handwritingLost"):
                previous.pop("handwritingFrom", None)
                previous["handwritingLost"] = lost  # the stage is gone: said, not written as blank readings
                write_finish_state(output_dir, previous)
        written = _write_result_files(output_dir, formats, progress, keep_locked, steps)
        access = str(written.get("accessWarning") or "")
        if not written.get("fileWarnings") and (not access or access.startswith(("Access tables hold", "An Access database holds"))):
            _files_caught_up(output_dir, seen)  # a file another program held keeps its old contents: still behind
        if steps is None and not _record_written(output_dir, formats, written):
            notes.append(UNRECORDED_WORDS)
        if notes:  # bookkeeping after the work: said, never a failure of files that are written (review 3, F1)
            written["fileWarnings"] = list(written.get("fileWarnings") or []) + notes
        return written


def _record_written(output_dir: Path, formats: Sequence[str], written: Dict[str, Any]) -> bool:
    """Files written outside a finish (``build_outputs``): a finish that failed or stopped before is no longer what
    Results reports. After the files are written: never raises; False when finish.json could not be read or written."""
    try:
        previous = read_finish(output_dir)
        if previous is None or previous.get("state") == "done":
            return True
        now = datetime.now(timezone.utc).isoformat()
        write_finish_state(output_dir, {
            "state": "done", "step": None, "steps": ["files"], "runId": previous.get("runId"), "formats": list(formats),
            "started": now, "ended": now, "pid": os.getpid(), "written": written,
            # The run's handwriting stays said until it is in the record or read again (review F2).
            **{key: value for key, value in previous.items() if key in HANDWRITING_KEYS},
        })
    except OSError:
        return False
    return True


KEPT_UNRECORDED = ("The run's handwriting is in the results, but that it is could not be recorded (another program held "
                   "the batch's .crator\\finish.json): the next Save result files puts the same rows in again, which "
                   "changes nothing.")


def _mark_kept(output_dir: Path) -> bool:
    """The run's handwriting is in the record now (a pending step done outside a finish). After that step: never
    raises; False when finish.json could not be read or written."""
    try:
        state = read_finish(output_dir)
        if state is not None:
            state["handwritingKept"] = True
            state.pop("handwritingLost", None)
            write_finish_state(output_dir, state)
    except OSError:
        return False
    return True


def _write_result_files(output_dir: Path, formats: Sequence[str], progress: Optional[Progress], keep_locked: bool,
                        steps: Optional["Steps"]) -> Dict[str, Any]:
    from src.generic import export
    from src.generic.result_files import result_path

    output_dir = Path(output_dir)
    formats = [str(item).lower() for item in formats]
    layers = overlay.Layers(output_dir)
    summary = layers.summary
    say = progress

    if steps is not None:
        steps.begin("check")
        known = _recorded_total(summary)
        checks, total = overlay.first_pass(output_dir, layers, progress=lambda n: steps.count(n, known, STEP_WORDS["check"]))
        steps.count(total, total, STEP_WORDS["check"], force=True)
    else:
        checks, total = overlay.first_pass(output_dir, layers)
    # The columns the files write, worked out once for every chunk (export.visible_layout: the layout without the
    # columns left out, ADR-058); the Excel writer takes each column's role from the same list.
    layout = export.visible_layout(summary)
    header, _none = export.table_rows(summary, [], layout)
    written: Dict[str, Any] = {}
    statuses: List[str] = []

    def kept(error) -> None:
        if not keep_locked:
            raise error
        written.setdefault("fileWarnings", []).append(error.message)
        if say:
            say("CRATOR_WARNING message=" + error.message)

    excel = "xlsx" in formats
    words = "Writing the CSV and Excel files" if excel else "Writing the CSV file"
    if steps is not None:
        steps.begin("files", words)
    elif say and excel:
        say("CRATOR_STAGE status=writing_excel message=Writing Excel workbook")

    def pairs() -> Iterator[Tuple[List[str], Dict[str, Any]]]:
        chunk: List[Dict[str, Any]] = []

        def flush():
            _header, rows = export.table_rows(summary, chunk, layout)
            for row, sheet in zip(rows, chunk):
                writer.writerow(row)
                statuses.append(sheet.get("status", "ok"))
                yield row, sheet
            if steps is not None:
                steps.count(len(statuses), total, words)

        for sheet in overlay.iter_sheets(output_dir, layers=layers, checks=checks):
            chunk.append(sheet)
            if len(chunk) >= CHUNK:
                yield from flush()
                chunk = []
        if chunk:
            yield from flush()

    csv_path = result_path(output_dir, "csv", summary)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_temp = csv_path.with_name(csv_path.name + ".tmp")
    xlsx_path = result_path(output_dir, "xlsx", summary) if excel else None
    staged_xlsx = xlsx_path.with_name(xlsx_path.stem + ".finishing.xlsx") if xlsx_path is not None else None
    xlsx_locked = None
    try:
        # utf-8-sig keeps Excel from mangling non-ASCII names; all cells are text (export.write_csv).
        with csv_temp.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
            writer.writerow(header)
            if excel:
                xlsx_path.parent.mkdir(parents=True, exist_ok=True)
                rows, sheets = _lockstep(pairs())
                try:
                    export.write_xlsx(staged_xlsx, header, rows, summary, sheets,
                                      extra_info=export.reading_info(summary, export.intelligence_on(summary)))
                except export.LockedOutput as error:
                    # The workbook could not be written where it goes: reported below like a workbook held open; the
                    # CSV is still written whole.
                    cause = error.__cause__ if isinstance(error.__cause__, OSError) else PermissionError(error.errno, error.strerror)
                    xlsx_locked = export.LockedOutput(xlsx_path, cause)
                    for _pair in zip(rows, sheets):
                        pass
            else:
                for _pair in pairs():
                    pass
        if steps is not None:
            steps.count(len(statuses), total, words, force=True)
    except BaseException:
        unfinished = staged_xlsx.with_name(staged_xlsx.stem + ".tmp.xlsx") if staged_xlsx is not None else None
        for leftover in (csv_temp, staged_xlsx, unfinished):
            if leftover is not None:
                try:
                    leftover.unlink()
                except OSError:
                    pass
        raise
    shown = write_current_counts(output_dir, ({"status": status} for status in statuses))
    csv_current = True
    try:
        export._replace(csv_temp, csv_path)
        written["csv"] = str(csv_path)
    except export.LockedOutput as error:
        csv_current = False
        try:
            kept(error)
        except BaseException:
            if staged_xlsx is not None:
                staged_xlsx.unlink(missing_ok=True)
            raise
    if excel and xlsx_locked is not None:
        staged_xlsx.unlink(missing_ok=True)
        kept(xlsx_locked)
    elif excel:
        try:
            export._replace(staged_xlsx, xlsx_path)
            written["xlsx"] = str(xlsx_path)
        except export.LockedOutput as error:
            kept(error)
    if "accdb" in formats or "access" in formats:
        if steps is not None:
            steps.begin("access")
        _write_access(output_dir, summary, csv_path, csv_current, len(statuses), len(header), written, say)
    written["counts"] = {key: shown.get(key, 0) for key in ("total", "ok", "review", "error")}
    return written


def _write_access(output_dir: Path, summary: Dict[str, Any], csv_path: Path, csv_current: bool, rows: int, columns: int,
                  written: Dict[str, Any], say: Optional[Progress]) -> None:
    """The Access database (a Jet 4 ``.mdb``) from the CSV, as ``build_outputs`` made it; refused with the reason past
    Access's limits. Once it is written, the ``.accdb`` an earlier CRATOR wrote under the same name goes (it held the
    batch's previous results: the ``.mdb`` replaces it as a new ``.accdb`` replaced it before 23 November 2026)."""
    from src.generic.result_files import old_access_path, result_path

    if not csv_current:
        # The database is built from the CSV, which still holds the previous results.
        written["accdb"] = None
        written["accessWarning"] = "The CSV file is open in another program, so the database was not updated. Close it and save the result files again."
        if say:
            say("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
        return
    problem = access_problem(rows, columns)
    if problem:
        written["accdb"] = None
        written["accessWarning"] = problem
        if say:
            say("CRATOR_WARNING message=" + problem)
        return
    if say:
        say("CRATOR_STAGE status=creating_access message=Creating Microsoft Access database")
    try:
        from src.tools.access_export import ACCESS_SUFFIX, export_csv_to_access

        accdb_path = result_path(output_dir, "accdb", summary)
        accdb_path.parent.mkdir(parents=True, exist_ok=True)
        # Named only when it is not beside the CSV (a shared batch's Access folder): an older batch's
        # database is made exactly as before.
        beside_csv = accdb_path == csv_path.with_suffix(ACCESS_SUFFIX)
        result = export_csv_to_access(str(csv_path)) if beside_csv else export_csv_to_access(str(csv_path), accdb_path=str(accdb_path))
        written["accdb"] = str(result.accdb_path) if result.ok else None
        older = old_access_path(accdb_path)
        if result.ok and os.path.normcase(str(older)) != os.path.normcase(str(result.accdb_path)):
            try:
                older.unlink(missing_ok=True)
            except OSError:
                written.setdefault("fileWarnings", []).append(
                    f"The older Access file {older.name} could not be removed (it is open in another program or read-only), "
                    f"so it was left beside the new {Path(result.accdb_path).name}. Close it and save the result files again.")
        if not result.ok:
            written["accessWarning"] = result.message
            if say:
                say("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
        elif say:
            say("CRATOR_STAGE status=access_done message=Access database ready")
    except Exception as exc:  # Access is optional; CSV/XLSX already exist.
        written["accdb"] = None
        written["accessWarning"] = str(exc)[:300]
        if say:
            say("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")


# ------------------------------------------------------------------ the finish process


def run_finish(
    output_dir: Path,
    formats: Sequence[str] = ("csv", "xlsx"),
    progress: Optional[Progress] = None,
    handwriting_from: Optional[Path] = None,
    files: bool = True,
    keep_locked: bool = True,
    run_id: Optional[str] = None,
    wait: float = 0.0,
) -> Dict[str, Any]:
    """Finish a batch whose record is written: keep the run's handwriting (``handwriting_from``: the reader's stage
    folder), then the result files (``files``; False: only the counts, the files wait for a Google batch's answers).
    Returns what ``finish.json`` records: ``written``, ``warnings``, ``handwritingFailed``,
    ``handwritingStoppedNote``. A failure is recorded with its step, then raised.

    The batch's files are held for the whole finish (``files_lock``). Another writer holding them: ``FilesBusy`` and
    nothing is touched, not even ``finish.json``; with ``wait`` (the run's own finish) it waits that long first."""
    output_dir = Path(output_dir)

    said: List[bool] = []

    def waiting() -> None:
        if progress is not None and not said:
            said.append(True)
            progress("CRATOR_STAGE status=finishing message=Waiting: the result files of this batch are being written "
                     "(the run's finish, Save result files or another CRATOR window); they are written again after that")

    with files_lock(output_dir, wait=wait, waiting=waiting):
        return _run_finish(output_dir, formats, progress, handwriting_from, files, keep_locked, run_id)


def _run_finish(output_dir: Path, formats: Sequence[str], progress: Optional[Progress], handwriting_from: Optional[Path],
                files: bool, keep_locked: bool, run_id: Optional[str]) -> Dict[str, Any]:
    formats = [str(item).lower() for item in formats] if files else []
    previous = read_finish(output_dir)
    # The run's handwriting step, or one a finish before did not end (review F2): done again from its stage; a stage
    # that is gone is said ("handwritingLost"), never taken for blank readings.
    handwriting_from, lost = _pending_step(output_dir, handwriting_from, previous)
    names = (["handwriting"] if handwriting_from is not None else []) + ["check"] + (["files"] if files else [])
    if files and ("accdb" in formats or "access" in formats):
        names.append("access")
    carried = {key: value for key, value in (previous or {}).items() if key in HANDWRITING_KEYS}
    if handwriting_from is not None:
        carried.update(handwritingFrom=str(handwriting_from), handwritingKept=False)
    if lost is not None:
        carried["handwritingLost"] = lost  # said until the handwriting is read again (Results)
        carried.pop("handwritingFrom", None)
    steps = Steps(output_dir, names, progress, run_id=run_id or (previous or {}).get("runId"), formats=formats, carried=carried)
    result: Dict[str, Any] = {"warnings": [], "handwritingFailed": 0, "handwritingStoppedNote": False}
    try:
        if handwriting_from is not None:
            steps.begin("handwriting")
            result.update(keep_handwriting(Path(handwriting_from), output_dir))
            steps.state["handwritingKept"] = True  # in the record now: a later failure does not do it again
            steps.state.pop("handwritingLost", None)
            steps._save()
        if files:
            result["written"] = write_result_files(output_dir, formats, progress, keep_locked=keep_locked, steps=steps)
            result["warnings"] = list(result["warnings"]) + list(result["written"].get("fileWarnings") or [])
        else:
            steps.begin("check")
            layers = overlay.Layers(output_dir)
            known = _recorded_total(layers.summary)
            checks, total = overlay.first_pass(output_dir, layers, progress=lambda n: steps.count(n, known, STEP_WORDS["check"]))
            statuses = [sheet.get("status", "ok") for sheet in overlay.iter_sheets(output_dir, layers=layers, checks=checks)]
            write_current_counts(output_dir, ({"status": status} for status in statuses))
            result["written"] = {}
    except BaseException as error:
        steps.fail(error)
        raise
    steps.end(result)
    if handwriting_from is not None:
        _after_kept(output_dir, handwriting_from)
    return result
