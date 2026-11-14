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


_held = threading.local()  # the locks this thread holds: a writer inside a writer (run_finish -> write_result_files)


def _held_paths() -> set:
    if not hasattr(_held, "paths"):
        _held.paths = set()
    return _held.paths


# Windows locks a byte range: one byte far past the end of the (empty) file, so reading or copying the file never meets it.
_LOCK_AT = 0x7FFFFFF0


def _try_lock(handle) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(_LOCK_AT)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(handle) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(_LOCK_AT)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


def _open_lock(path: Path):
    new = not path.exists()
    handle = open(path, "a+b")
    if new and os.name == "nt":
        try:
            import ctypes

            ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x2)  # hidden: not one of the batch's files
        except Exception:
            pass
    return handle


@contextlib.contextmanager
def files_lock(output_dir: Path, wait: float = 0.0, waiting: Optional[Callable[[], None]] = None) -> Iterator[None]:
    """Hold the batch's result files (and its record's place) while they are written: an operating-system lock on
    ``<batch>/.crator.lock``, across threads, processes and CRATOR windows, released by the system when the holder ends
    (also killed). Raises ``FilesBusy`` when another writer holds it; with ``wait`` (seconds), waits that long first,
    calling ``waiting()`` now and then. A thread already holding it (a writer inside a writer) goes on."""
    path = Path(output_dir) / LOCK_FILE
    key = os.path.normcase(os.path.abspath(path))
    if key in _held_paths():
        yield
        return
    handle = _open_lock(path)
    try:
        deadline = time.monotonic() + max(0.0, wait)
        while not _try_lock(handle):
            if time.monotonic() >= deadline:
                raise FilesBusy()
            if waiting is not None:
                waiting()
            time.sleep(0.25)
        _held_paths().add(key)
        try:
            yield
        finally:
            _held_paths().discard(key)
            _unlock(handle)
    finally:
        handle.close()


def files_busy(output_dir: Path) -> bool:
    """Whether a writer holds the batch's result files now (``files_lock``). Never makes the lock file."""
    path = Path(output_dir) / LOCK_FILE
    if os.path.normcase(os.path.abspath(path)) in _held_paths():
        return True
    if not path.exists():
        return False
    try:
        with open(path, "a+b") as handle:
            if _try_lock(handle):
                _unlock(handle)
                return False
            return True
    except OSError:
        return False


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
                 formats: Sequence[str] = ()) -> None:
        self.output_dir = Path(output_dir)
        self.names = list(names)
        self.progress = progress
        self.state: Dict[str, Any] = {
            "state": "running", "step": None, "steps": self.names, "runId": run_id, "formats": list(formats),
            "started": datetime.now(timezone.utc).isoformat(), "pid": os.getpid(),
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
        self._save()

    def fail(self, error: BaseException) -> None:
        self.state.update(state="failed", ended=datetime.now(timezone.utc).isoformat(), error=failure_words(error))
        self._save()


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
            return f"Windows did not allow writing “{where}” (read-only, or held by another program): fix it, then click Save result files."
        return f"{error.strerror or error.__class__.__name__}: “{where}”."
    text = str(error).strip() or error.__class__.__name__
    return text[:400]


def write_finish_state(output_dir: Path, state: Dict[str, Any]) -> None:
    """``.crator/finish.json``, written whole then renamed (a reader never sees half of it)."""
    path = run_dir(output_dir) / FINISH_FILE
    temp = path.with_name(f"{FINISH_FILE}.{os.getpid()}.tmp")
    try:
        temp.write_bytes(json.dumps(state, indent=1, ensure_ascii=False).encode("utf-8"))
        os.replace(temp, path)
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass


def read_finish(output_dir: Path) -> Optional[Dict[str, Any]]:
    """The batch's last finish (None for a batch made before finishes were recorded, or none yet)."""
    try:
        state = json.loads((run_dir(output_dir) / FINISH_FILE).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else None
    except (OSError, ValueError):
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
    its process is gone: killed, or CRATOR closed), ``step``, ``error``, ``steps``. None: no finish recorded (a batch
    from before finishes were recorded)."""
    state = read_finish(output_dir)
    if state is None:
        return None
    answer = {key: state.get(key) for key in ("state", "step", "steps", "error", "started", "ended", "formats")}
    # Running only while its writer holds the files (files_lock); the lock is let go when the writer ends, even
    # killed, so this is not fooled by a process id used again.
    if answer["state"] == "running" and not files_busy(output_dir):
        answer["state"] = "interrupted"
    if answer.get("step") in STEP_WORDS:
        answer["stepWords"] = STEP_WORDS[answer["step"]]
    return answer


# ------------------------------------------------------------------ step 1: the handwriting read during the run


def keep_handwriting(stage_dir: Path, output_dir: Path) -> Dict[str, Any]:
    """Put what the handwriting reader of the run read into the batch's record: its ``handwriting.jsonl`` when it read
    every sheet, else the rows its checkpoint holds (a reading stopped part-way, ``handwriting.keep_partial_results``).
    Returns ``{"warnings", "handwritingFailed", "handwritingStoppedNote"}``, worded as the finished run shows them."""
    import shutil

    warnings: List[str] = []
    failed = 0
    stopped_note = False
    rows_path = Path(stage_dir) / "handwriting.jsonl"
    record = run_dir(output_dir)
    if rows_path.exists():
        shutil.copyfile(rows_path, record / "handwriting.jsonl")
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
) -> Dict[str, Any]:
    """``export.build_outputs``' work, one sheet at a time: the same files, the same answer (``written``: the paths,
    ``fileWarnings``, ``accessWarning``, ``counts``). A CSV another program holds keeps its old contents and, with
    ``keep_locked``, is reported instead of raised (inspection E4). ``FilesBusy`` when another writer holds the batch's
    files (``files_lock``): nothing is touched."""
    with files_lock(output_dir):
        written = _write_result_files(output_dir, formats, progress, keep_locked, steps)
        if steps is None:
            _record_written(output_dir, formats, written)
        return written


def _record_written(output_dir: Path, formats: Sequence[str], written: Dict[str, Any]) -> None:
    """Files written outside a finish (``build_outputs``): a finish that failed or stopped before is no longer what
    Results reports."""
    previous = read_finish(output_dir)
    if previous is None or previous.get("state") == "done":
        return
    now = datetime.now(timezone.utc).isoformat()
    write_finish_state(output_dir, {
        "state": "done", "step": None, "steps": ["files"], "runId": previous.get("runId"), "formats": list(formats),
        "started": now, "ended": now, "pid": os.getpid(), "written": written,
    })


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
    """The Access database from the CSV, as ``build_outputs`` made it; refused with the reason past Access's limits."""
    from src.generic.result_files import result_path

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
        from src.tools.access_export import export_csv_to_access

        accdb_path = result_path(output_dir, "accdb", summary)
        accdb_path.parent.mkdir(parents=True, exist_ok=True)
        # Named only when it is not beside the CSV (a shared batch's Access folder): an older batch's
        # database is made exactly as before.
        beside_csv = accdb_path == csv_path.with_suffix(".accdb")
        result = export_csv_to_access(str(csv_path)) if beside_csv else export_csv_to_access(str(csv_path), accdb_path=str(accdb_path))
        written["accdb"] = str(result.accdb_path) if result.ok else None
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
            progress("CRATOR_STAGE status=finishing message=Waiting: the result files of this batch are being written by "
                     "Save result files; they are written again after it")

    with files_lock(output_dir, wait=wait, waiting=waiting):
        return _run_finish(output_dir, formats, progress, handwriting_from, files, keep_locked, run_id)


def _run_finish(output_dir: Path, formats: Sequence[str], progress: Optional[Progress], handwriting_from: Optional[Path],
                files: bool, keep_locked: bool, run_id: Optional[str]) -> Dict[str, Any]:
    formats = [str(item).lower() for item in formats] if files else []
    names = (["handwriting"] if handwriting_from is not None else []) + ["check"] + (["files"] if files else [])
    if files and ("accdb" in formats or "access" in formats):
        names.append("access")
    steps = Steps(output_dir, names, progress, run_id=run_id, formats=formats)
    result: Dict[str, Any] = {"warnings": [], "handwritingFailed": 0, "handwritingStoppedNote": False}
    try:
        if handwriting_from is not None:
            steps.begin("handwriting")
            result.update(keep_handwriting(Path(handwriting_from), output_dir))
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
    return result
