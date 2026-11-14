"""Offline handwriting read on the graphics card (DirectML), with every reading identical to the processor's (ADR-059).

The processor stays the reference. The card only runs the recogniser; everything else (cutting, blank / dash /
cross-out tests, resizing, decoding, the printed-details check) is done exactly as before by the reader processes.

* **One card process** (a child of the handwriting process) holds ONE DirectML session: two sessions in one process
  crashed the whole process on ONNX Runtime 1.23.0 (phase 1, ADR-059). A crash or a hang of the card process can
  never take the reading down: the coordinator notices and reads on the processor.
* **Batches across sheets.** A text line keeps the padded width production gives it (``batch_plan``: the lines of
  one sheet, batched by width); lines of that same width from any sheet go to the card together, at most
  ``BATCH_LINES`` lines and ``BATCH_COLUMNS`` columns (more overflowed the 8 GB card into system memory, 50 times
  slower without an error).
* **The near-tie guard.** A line is accepted from the card only when none of its decisions is closer than ``EPS``:
  the two best character groups of every frame, and every character probability against the 0.90 "unclear"
  threshold. Otherwise the line's own production batch is read again on the processor, exactly as production reads
  it, and that reading is used. On the owner's 448 sample sheets the card's probabilities differed from the
  processor's by at most 9.6e-4 (DirectML) against EPS / 2 = 5e-3.
* **Self-check and audit.** The first ``AUDIT_FIRST`` batches and every ``AUDIT_EVERY``-th after are also run on the
  processor inside the card process; a difference over ``AUDIT_LIMIT`` drops the card.
* **Watchdog.** A batch that does not come back in time, or a card that becomes ``SLOW_FACTOR`` times slower than it
  was (spilling into system memory), is dropped like a failed card.
* **Fallback.** On any error the card process is ended and every sheet not yet answered is read again on the
  processor from the lines the coordinator still holds: no sheet is lost, no reading changes.
* **One reading per card.** The card process takes a named lock for its card (``Local\\CRATOR-handwriting-card-…``);
  a second reading at the same time reads on the processor and says so.
"""

from __future__ import annotations

import ctypes
import json
import math
import multiprocessing
import os
import queue
import re
import sys
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

EPS = 0.01
AUDIT_FIRST = 8
AUDIT_EVERY = 50
AUDIT_LIMIT = EPS / 4
BATCH_LINES = 32
BATCH_COLUMNS = 20480
MAX_WAIT = 0.5  # seconds a line may wait for its batch to fill
IN_FLIGHT = 4  # batches sent to the card and not yet answered (one running, the next ones built, audits)
SELF_CHECKS = 8  # the first batches: the card's column output must be bit for bit its full output's columns
BESIDE_SHARE = 0.25  # of the reader processes kept for the card's preparation and re-reads (the hybrid)
SATURATED_LINES = 256  # lines waiting for the card (with all its batches taken) that make it "the limit"
# The hybrid's pace: sheets are read beside the card only while the card keeps its own speed. Each batch shape's quiet
# time is the median of its first QUIET_RUNS (after the first, which includes DirectML preparing the shape); every
# PACE_WINDOW batches the median of (time / quiet time) gives one more reader beside the card (<= CALM) or half as many
# (> BUSY). Measured on the test PC: 12 readers beside the card slowed it from 1.50 to 2.0 ms a line, more than they read.
QUIET_RUNS = 3
PACE_WINDOW = 40
CALM = 1.10
BUSY = 1.20
BESIDE_MOST = 32
START_TIMEOUT = 180.0
FIRST_SHAPE_TIMEOUT = 120.0  # DirectML prepares each new batch shape once
BATCH_TIMEOUT = 20.0
SLOW_FACTOR = 15.0  # this many times slower than the card's best: spilling into system memory
SLOW_STRIKES = 3
SLOW_MIN_SECONDS = 0.5  # a batch this quick is never "much slower" (a busy moment, not a card spilling)
MIN_SHEETS = 40  # fewer sheets than this: starting the card costs more than it saves
DEVICE_FILE = "handwriting.device.json"

PROVIDER = "DmlExecutionProvider"


# --------------------------------------------------------------------------------------------- choosing the card


def provider_available() -> bool:
    """True when this installation's ONNX Runtime has DirectML (``onnxruntime-directml``); plain ``onnxruntime`` has
    not, and then the processor reads, without an error."""
    try:
        import onnxruntime

        return PROVIDER in onnxruntime.get_available_providers()
    except Exception:
        return False


@dataclass
class DeviceRecord:
    """What read this batch's offline handwriting, for run.json and the Process screen."""

    used: str = "processor"  # "card" or "processor"
    name: str = ""
    reason: str = ""  # why the processor (plain words), or why the card was dropped
    detail: str = ""  # the card's own error text, for run.json only (never on screen)
    lines: int = 0
    linesReread: int = 0  # read again on the processor by the near-tie guard
    sheetsReread: int = 0  # whole sheets read on the processor after the card was dropped
    sheetsProcessor: int = 0  # whole sheets read by the reader processes beside the card while it was the limit
    besideMost: int = 0  # the most sheets the pace allowed beside the card at once
    largestDrift: float = 0.0  # largest difference seen by the self-check and the audits
    audits: int = 0
    dropped: bool = False
    cardSeconds: float = 0.0  # the card's own time on the batches (the rest of the wall time it waited for work)
    output: str = ""  # "columns" (the 96 columns the reader uses come back) or "full" (the whole output, as before)
    outputReason: str = ""  # why "full"

    def as_dict(self) -> Dict[str, Any]:
        out = {"used": self.used, "name": self.name, "reason": self.reason}
        if self.detail:
            out["detail"] = self.detail
        if self.used == "card" or self.dropped:
            out.update(lines=self.lines, linesReread=self.linesReread, sheetsReread=self.sheetsReread, sheetsProcessor=self.sheetsProcessor, besideMost=self.besideMost,
                       largestDrift=float(f"{self.largestDrift:.3g}"), audits=self.audits, dropped=self.dropped,
                       cardSeconds=round(self.cardSeconds, 1))
            if self.output:
                out["output"] = self.output
            if self.outputReason:
                out["outputReason"] = self.outputReason
        return out


def device_line(record: DeviceRecord) -> str:
    """The Process screen's line about where the handwriting is read (truthful at every moment)."""
    if record.used == "card" and not record.dropped:
        return f"Reading handwriting on the graphics card ({record.name})"
    if record.dropped:
        return f"The graphics card stopped ({record.reason}); reading continues on the processor"
    if record.reason:
        return f"Reading handwriting on the processor ({record.reason})"
    return "Reading handwriting on the processor"


def write_device_file(folder: Path, record: DeviceRecord) -> None:
    try:
        target = Path(folder) / DEVICE_FILE
        temp = target.with_name(target.name + f".{os.getpid()}.tmp")
        temp.write_bytes(json.dumps(record.as_dict(), ensure_ascii=False).encode("utf-8"))
        os.replace(temp, target)
    except OSError:
        pass


def read_device_file(folder: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads((Path(folder) / DEVICE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


HW_DEVICE_PATTERN = re.compile(r"CRATOR_HW_DEVICE message=([^\r\n]*)")  # the reader's line about where it reads


def hw_device_message(log_text: str) -> str:
    """The reader's latest line about where it reads (``CRATOR_HW_DEVICE``), for the Process screen; "" before any."""
    found = HW_DEVICE_PATTERN.findall(log_text or "")
    return found[-1].strip() if found else ""


def with_device(record: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """The run's handwriting record with what read it (``device``), when the reading left that behind."""
    device = read_device_file(folder)
    if device is None:
        return record
    return {**record, "device": device}


def record_device(results_folder: Path) -> bool:
    """Results' Read handwriting: ``device`` of the run's handwriting record in ``.crator/run.json`` becomes what read
    it this time (the reading left ``handwriting.device.json`` in ``.crator``). False when there is nothing to record."""
    from src.generic.handwriting_plan import record_in_summary
    from src.generic.runstore import summary_lock

    record_dir = Path(results_folder) / ".crator"
    if read_device_file(record_dir) is None:
        return False
    try:
        # Read, changed and written under run.json's lock (ADR-056 C11): a writer between the read and the write (the
        # files job's counts, a Google batch, the Intelligence switch) is never overwritten. The lock is the thread's
        # own inside record_in_summary.
        with summary_lock(Path(results_folder)):
            try:
                summary = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            record = summary.get("handwriting") if isinstance(summary, dict) else None
            if not isinstance(record, dict):
                return False
            return record_in_summary(Path(results_folder), with_device(record, record_dir))
    except OSError:  # the batch's folder is gone, or the lock was held too long
        return False


# --------------------------------------------------------------------------------------------- the card process


def _card_lock(luid: str):
    """The named lock that keeps one reading per card; None when another reading holds it."""
    if sys.platform != "win32" or not luid:
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    handle = kernel32.CreateMutexW(None, 0, f"Local\\CRATOR-handwriting-card-{luid}")
    if not handle:
        return True  # cannot tell: read on the card (two readings share it, each with its own session)
    state = kernel32.WaitForSingleObject(handle, 0)
    if state in (0, 0x80):  # WAIT_OBJECT_0, WAIT_ABANDONED (the previous holder died): ours
        return handle
    return None


def _above_normal() -> None:
    """This process above normal priority (Windows): it needs at most a core, and the card waits whenever it waits."""
    if sys.platform != "win32":
        return
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00008000)  # ABOVE_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def _session(source, providers, threads: int = 1, arena: bool = True):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.log_severity_level = 3
    options.enable_cpu_mem_arena = arena
    first = providers[0] if isinstance(providers[0], str) else providers[0][0]
    if first == PROVIDER:
        options.enable_mem_pattern = False  # DirectML's requirement
    return ort.InferenceSession(source, options, providers=providers)


def build_batch(packed: np.ndarray, widths: Sequence[int], rows: int) -> np.ndarray:
    """The float batch production builds (``recognise_lines``): each line normalised like PaddleOCR, zero beyond its
    width; ``rows`` >= len(widths) (the extra rows are zeros; their answers are ignored)."""
    gw = packed.shape[2]
    batch = np.zeros((rows, 3, packed.shape[1], gw), np.float32)
    for j, w in enumerate(widths):
        batch[j, :, :, :w] = (packed[j, :, :w].astype(np.float32) * (2.0 / 255.0) - 1.0)[None]
    return batch


def card_main(conn, setup: Dict[str, Any]) -> None:
    """The card process: answers ``("batch", id, packed, widths, rows, audit)`` with ``("done", id, cols, seconds, ref)``
    where ``cols`` are the model's probabilities for the reader's columns only (``setup["cols"]``) and ``ref`` the
    processor's for the same batch when ``audit``. Says ``ready`` (with the output it reads: "columns" or "full", and
    why not "columns"), ``busy`` (another reading has the card) or ``error`` once at the start, and ``output`` when
    the self-check moves it to the full output.

    The card reads the recogniser with its columns as a second output (``hw_columns``): only 96 columns cross back.
    The first ``SELF_CHECKS`` batches (real lines) are also read for the full output on the card, and the columns must
    be bit for bit its columns; otherwise, or when the card does not take that model, the full output is read (as
    before), and when the card cannot read at all the coordinator reads on the processor. Three threads keep the card
    busy: one receives and builds the next batches, this one runs the card, one runs the audits on the processor (the
    official model, as the reader processes read it)."""
    lock = None
    ready: "queue.Queue" = queue.Queue(maxsize=2)
    audits: "queue.Queue" = queue.Queue()
    send_lock = threading.Lock()

    def send(message) -> None:
        with send_lock:
            conn.send(message)

    try:
        from src.utils.power import keep_full_speed

        keep_full_speed()
        _above_normal()  # the card is the limit: its process must not wait behind the reader processes for a core
        lock = _card_lock(setup.get("luid", ""))
        if lock is None:
            conn.send(("busy", "the graphics card is in use by another reading"))
            return
        from src.generic.handwriting_local import model_source
        from src.generic.hw_columns import OUTPUT, with_columns

        source = model_source()
        model = bytes(source) if isinstance(source, (bytes, bytearray)) else Path(source).read_bytes()
        cols = np.asarray(setup["cols"], np.int64)
        providers = [(PROVIDER, {"device_id": int(setup.get("device_id", 0))})]
        output, why = "columns", ""
        try:
            card = _session(with_columns(model, cols), providers)
        except Exception as exc:  # the card (or this code) did not take the model with the column output
            output, why = "full", f"the graphics card did not take the column output ({type(exc).__name__})"
            card = _session(model, providers)
        card.disable_fallback()
        used = card.get_providers()
        if not used or used[0] != PROVIDER:  # ONNX Runtime fell back to the processor while creating the session
            conn.send(("error", "the graphics card could not be used"))
            return
        full = card.get_outputs()[0]
        if isinstance(full.shape[-1], int) and setup.get("classes") and full.shape[-1] != setup["classes"]:
            conn.send(("error", "the recogniser's classes do not match its dictionary"))
            return
        # The audits' processor session keeps no memory arena: a lakh-long reading held ~1 GB for one batch in 50.
        cpu = _session(model, ["CPUExecutionProvider"], arena=False)
        name = card.get_inputs()[0].name

        def receive() -> None:
            try:
                while True:
                    message = conn.recv()
                    if message[0] == "stop":
                        break
                    _kind, bid, packed, widths, rows, audit = message
                    ready.put((bid, build_batch(packed, widths, rows), len(widths), audit))
            except BaseException:
                pass
            ready.put(None)

        def audit_loop() -> None:
            try:
                while True:
                    item = audits.get()
                    if item is None:
                        return
                    bid, x, n, out, seconds = item
                    ref = np.ascontiguousarray(cpu.run(None, {name: x})[0][:n][:, :, cols])
                    send(("done", bid, out, seconds, ref))
            except Exception as exc:
                try:
                    send(("error", f"audit: {type(exc).__name__}: {exc}"[:240]))
                except Exception:
                    pass

        threads = [threading.Thread(target=receive, daemon=True), threading.Thread(target=audit_loop, daemon=True)]
        for thread in threads:
            thread.start()
        send(("ready", used[0], output, why))
        checks = 0
        while True:
            item = ready.get()
            if item is None:
                break
            bid, x, n, audit = item
            start = time.perf_counter()
            if output == "columns":
                out = card.run([OUTPUT], {name: x})[0][:n]
            else:
                out = card.run([full.name], {name: x})[0][:n][:, :, cols]
            seconds = time.perf_counter() - start
            out = np.ascontiguousarray(out)
            if output == "columns" and checks < SELF_CHECKS:
                checks += 1
                whole = np.ascontiguousarray(card.run([full.name], {name: x})[0][:n][:, :, cols])
                if not np.array_equal(whole, out):
                    output, why = "full", "the graphics card's column output was not its full output's columns"
                    send(("output", output, why))
                    out = whole
            if audit:
                audits.put((bid, x, n, out, seconds))
            else:
                send(("done", bid, out, seconds, None))
        audits.put(None)
        threads[1].join(timeout=30.0)
    except (EOFError, BrokenPipeError, ConnectionResetError, OSError):
        return
    except Exception as exc:  # anything the card or its driver throws: the coordinator reads on the processor
        try:
            send(("error", f"{type(exc).__name__}: {exc}"[:240]))
        except Exception:
            pass
    finally:
        if lock not in (None, True):
            try:
                ctypes.WinDLL("kernel32").ReleaseMutex(ctypes.c_void_p(lock))
            except Exception:
                pass


class ProcessLink:
    """The card process and the pipe to it."""

    def __init__(self, setup: Dict[str, Any], target: Callable = card_main):
        context = multiprocessing.get_context("spawn")
        self._conn, child = context.Pipe(duplex=True)
        self._process = context.Process(target=target, args=(child, setup), name="crator-handwriting-card", daemon=True)
        self._process.start()
        child.close()
        self._send_lock = threading.Lock()

    def send(self, message) -> None:
        with self._send_lock:
            self._conn.send(message)

    def poll(self, timeout: float) -> bool:
        return self._conn.poll(timeout)

    def recv(self):
        return self._conn.recv()

    def alive(self) -> bool:
        return self._process.is_alive()

    @property
    def pid(self) -> Optional[int]:
        return self._process.pid

    def kill(self) -> None:
        try:
            self._process.kill()
        except Exception:
            pass
        try:
            self._process.join(timeout=5.0)
        except Exception:
            pass
        try:
            self._conn.close()
        except Exception:
            pass

    def stop(self) -> None:
        try:
            self.send(("stop",))
        except Exception:
            pass
        self._process.join(timeout=5.0)
        if self._process.is_alive():
            self.kill()
        try:
            self._conn.close()
        except Exception:
            pass


# --------------------------------------------------------------------------------------------- the coordinator side


@dataclass(eq=False)  # one per sheet, kept in a set by identity
class _Sheet:
    future: Future
    prep: Dict[str, Any]
    line_group: List[int]
    results: List[Any]
    left: int
    cpu: Dict[int, Any] = field(default_factory=dict)
    rereads: set = field(default_factory=set)
    reread_done: set = field(default_factory=set)
    whole_cpu: bool = False
    done: bool = False


@dataclass
class _Batch:
    items: List[Tuple[_Sheet, int]]
    shape: Tuple[int, int]
    sent: float
    audit: bool


def batch_cap(width: int) -> int:
    return max(1, min(BATCH_LINES, BATCH_COLUMNS // max(1, width)))


def padded_rows(n: int, cap: int) -> int:
    """Batches of 1, 2, 4, ... lines (DirectML prepares each new shape once; a handful of shapes per width)."""
    return min(cap, 1 << max(0, math.ceil(math.log2(max(1, n)))))


class CardReader:
    """Reads prepared sheets' lines on the card (see the module docstring).

    ``prepare(crops, scales) -> Future[prep]`` and ``read_groups(prep_lines, groups, charsets) -> Future[{i: decoded}]``
    run in the reader processes; ``tables`` maps a charset to ``(positions, starts, table)`` for the card's columns;
    ``assemble(prep, decoded) -> rows`` is ``handwriting_local.assemble_rows``."""

    def __init__(self, *, setup: Dict[str, Any], tables: Dict[str, Any], prepare, read_groups, assemble, decode, near,
                 record: DeviceRecord, on_change: Callable[[DeviceRecord], None], link_factory=ProcessLink):
        self._setup = setup
        self._tables = tables
        self._prepare_in_worker = prepare
        self._read_groups = read_groups
        self._assemble = assemble
        self._decode = decode
        self._near = near
        self.record = record
        self._on_change = on_change
        self._link_factory = link_factory
        self._link = None
        self._lock = threading.RLock()
        self._wake = threading.Condition(self._lock)
        self._inbound: "queue.SimpleQueue" = queue.SimpleQueue()
        self._buckets: Dict[int, List[Tuple[_Sheet, int, float]]] = {}
        self._batches: Dict[int, _Batch] = {}
        self._sheets: set = set()
        self._next_batch = 0
        self._sent = 0
        self._best: Dict[Tuple[int, int], float] = {}  # each batch shape's fastest time on the card
        self._quiet: Dict[Tuple[int, int], List[float]] = {}  # each shape's first times (the hybrid's pace)
        self._paced: List[float] = []
        self.beside_allowed = 0  # sheets the reader processes may read beside the card at once (paced)
        self._strikes = 0
        self._shapes: set = set()
        self.failed = False
        self._closed = False
        self._threads: List[threading.Thread] = []

    # -- start / stop

    def start(self) -> bool:
        """Start the card process and wait until it is ready; False (and ``record`` says why) when it is not."""
        try:
            self._link = self._link_factory(self._setup)
        except Exception as exc:
            return self._refuse(f"the graphics card reader could not start ({type(exc).__name__})")
        deadline = time.monotonic() + START_TIMEOUT
        message = None
        while time.monotonic() < deadline:
            try:
                if self._link.poll(0.2):
                    message = self._link.recv()
                    break
            except (EOFError, OSError):
                break
            if not self._link.alive():
                break
        if not message or message[0] != "ready":
            self._link.kill()
            if message and message[0] == "busy":
                return self._refuse(str(message[1]))
            self.record.detail = str(message[1])[:240] if message and message[0] == "error" else ""
            return self._refuse("the graphics card could not be used" if message else "the graphics card reader did not start")
        self.record.used = "card"
        self.record.output = str(message[2]) if len(message) > 2 else "full"
        self.record.outputReason = str(message[3])[:240] if len(message) > 3 else ""
        for target, name in ((self._dispatch, "crator-card-send"), (self._receive, "crator-card-receive"), (self._watch, "crator-card-watch")):
            thread = threading.Thread(target=self._guarded, args=(target,), name=name, daemon=True)
            thread.start()
            self._threads.append(thread)
        return True

    def _guarded(self, loop) -> None:
        """Run one of the card reader's threads; an error in it drops the card (the sheets go to the processor), so
        a fault in this code can never leave a sheet waiting."""
        try:
            loop()
        except BaseException as exc:
            self._fail(f"the graphics card reader failed ({type(exc).__name__})")
            if loop is self._dispatch:  # the dispatcher also hands later sheets to the processor
                try:
                    self._drain_to_processor()
                except BaseException:
                    pass

    def _drain_to_processor(self) -> None:
        while True:
            with self._lock:
                if self._closed and not self._sheets:
                    return
                pending = []
                while True:
                    try:
                        pending.append(self._inbound.get_nowait())
                    except queue.Empty:
                        break
                for future, prep in pending:
                    self._whole_on_processor(self._register(future, prep))
                if self._closed:
                    return
                self._wake.wait(0.2)

    def _refuse(self, reason: str) -> bool:
        self.failed = True
        self.record.used, self.record.reason = "processor", reason
        return False

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._wake.notify_all()
        if self._link is not None and not self.failed:
            self._link.stop()
        for thread in self._threads:
            thread.join(timeout=5.0)

    # -- sheets in

    def saturated(self) -> bool:
        """The card is the limit: it has all the batches it takes at once and ``SATURATED_LINES`` more lines wait for
        it. A sheet read whole on the processor now (the hybrid, ``processor_beside``) does not slow the card."""
        with self._lock:
            if self.failed or self._closed or len(self._batches) < IN_FLIGHT:
                return False
            waiting = 0
            for items in self._buckets.values():
                waiting += len(items)
                if waiting >= SATURATED_LINES:
                    return True
        return False

    def submit(self, crops, scales) -> Future:
        """The rows of one sheet (as ``LocalTextReader.read``), read on the card while it works."""
        future: Future = Future()
        prepared = self._prepare_in_worker(crops, scales)

        def ready(done: Future) -> None:
            try:
                prep = done.result()
            except BaseException as exc:  # the reader process failed on this sheet
                future.set_exception(exc)
                return
            self._inbound.put((future, prep))
            with self._lock:
                self._wake.notify_all()

        prepared.add_done_callback(ready)
        return future

    def _register(self, future: Future, prep: Dict[str, Any]) -> Optional[_Sheet]:
        line_group = [0] * len(prep["lines"])
        for gi, (_width, members) in enumerate(prep["groups"]):
            for i in members:
                line_group[i] = gi
        sheet = _Sheet(future, prep, line_group, [None] * len(prep["lines"]), len(prep["lines"]))
        self._sheets.add(sheet)
        return sheet

    # -- the sender thread

    def _dispatch(self) -> None:
        while True:
            with self._lock:
                if self._closed and not self._sheets:
                    return
                if self.failed:
                    pending = []
                    while True:
                        try:
                            pending.append(self._inbound.get_nowait())
                        except queue.Empty:
                            break
                    for future, prep in pending:
                        self._whole_on_processor(self._register(future, prep))
                    if self._closed:
                        return
                    self._wake.wait(0.2)
                    continue
                while True:
                    try:
                        future, prep = self._inbound.get_nowait()
                    except queue.Empty:
                        break
                    sheet = self._register(future, prep)
                    if not prep["lines"]:
                        self._finish(sheet)
                        continue
                    now = time.monotonic()
                    for i in range(len(prep["lines"])):
                        width = prep["groups"][sheet.line_group[i]][0]
                        self._buckets.setdefault(width, []).append((sheet, i, now))
                batch = self._take_batch()
                if batch is None or len(self._batches) >= IN_FLIGHT:
                    if batch is not None:  # put it back: the card has enough to do
                        width, items = batch
                        self._buckets[width] = items + self._buckets.get(width, [])
                    self._wake.wait(0.05)
                    continue
            self._send(*batch)

    def _take_batch(self) -> Optional[Tuple[int, List[Tuple[_Sheet, int, float]]]]:
        """A full batch if there is one, else the bucket whose oldest line waited longest (once it waited MAX_WAIT)."""
        oldest_width, oldest = None, None
        now = time.monotonic()
        for width, items in self._buckets.items():
            if not items:
                continue
            cap = batch_cap(width)
            if len(items) >= cap:
                self._buckets[width] = items[cap:]
                return width, items[:cap]
            if oldest is None or items[0][2] < oldest:
                oldest_width, oldest = width, items[0][2]
        if oldest_width is not None and now - oldest >= MAX_WAIT:
            items = self._buckets.pop(oldest_width)
            return oldest_width, items
        return None

    def _send(self, width: int, items: List[Tuple[_Sheet, int, float]]) -> None:
        rows = padded_rows(len(items), batch_cap(width))
        packed = np.zeros((len(items), 48, width), np.uint8)
        widths = []
        for j, (sheet, i, _t) in enumerate(items):
            line = sheet.prep["lines"][i]
            packed[j, :, : line.shape[1]] = line
            widths.append(int(line.shape[1]))
        with self._lock:
            if self.failed:
                for sheet, _i, _t in items:
                    self._whole_on_processor(sheet)
                return
            bid = self._next_batch
            self._next_batch += 1
            audit = bid < AUDIT_FIRST or bid % AUDIT_EVERY == 0
            self._batches[bid] = _Batch([(s, i) for s, i, _t in items], (rows, width), time.monotonic(), audit)
        try:
            self._link.send(("batch", bid, packed, widths, rows, audit))
        except Exception:
            self._fail("the graphics card reader stopped")

    # -- the receiver thread

    def _receive(self) -> None:
        while True:
            try:
                if not self._link.poll(0.5):
                    with self._lock:
                        if self.failed or (self._closed and not self._sheets):
                            return
                    if not self._link.alive():
                        self._fail("the graphics card reader stopped")
                        return
                    continue
                message = self._link.recv()
            except (EOFError, OSError, BrokenPipeError):
                with self._lock:
                    if self._closed and not self._sheets:
                        return
                self._fail("the graphics card reader stopped")
                return
            if message[0] == "error":
                self._fail("the graphics card reported an error", str(message[1]))
                return
            if message[0] == "output":  # the self-check: the full output from now on
                with self._lock:
                    self.record.output, self.record.outputReason = str(message[1]), str(message[2])[:240]
                try:
                    self._on_change(self.record)
                except Exception:
                    pass
                continue
            if message[0] != "done":
                continue
            _kind, bid, cols, seconds, ref = message
            try:
                self._answer(bid, cols, seconds, ref)
            except Exception as exc:
                self._fail(f"an answer could not be used ({type(exc).__name__})")
                return

    def _answer(self, bid: int, cols: np.ndarray, seconds: float, ref: Optional[np.ndarray]) -> None:
        with self._lock:
            batch = self._batches.pop(bid, None)
            self._wake.notify_all()
            if batch is None or self.failed:
                return
            rows, width = batch.shape
            self.record.cardSeconds += max(0.0, float(seconds))
            if batch.shape in self._shapes and seconds > 0:  # a shape's first batch includes DirectML preparing it
                # Against the same shape's best: a small batch is always slower per column than a large one.
                best = self._best.get(batch.shape)
                if best is not None and seconds > max(SLOW_FACTOR * best, SLOW_MIN_SECONDS):
                    self._strikes += 1
                else:
                    self._strikes = 0
                self._best[batch.shape] = seconds if best is None else min(best, seconds)
                self._pace(batch.shape, float(seconds))
            self._shapes.add(batch.shape)
        if self._strikes >= SLOW_STRIKES:
            self._fail("the graphics card became much slower than it was")
            return
        if ref is not None:
            drift = 0.0
            for j, (sheet, i) in enumerate(batch.items):
                positions, starts, _table = self._tables[sheet.prep["charsets"][sheet.prep["owners"][i]]]
                drift = max(drift, float(np.abs(np.add.reduceat(cols[j][:, positions], starts, axis=1)
                                                - np.add.reduceat(ref[j][:, positions], starts, axis=1)).max()))
            with self._lock:
                self.record.audits += 1
                self.record.largestDrift = max(self.record.largestDrift, drift)
            if drift > AUDIT_LIMIT:
                self._fail("its results did not match the processor's closely enough")
                return
        rereads = []
        finished = []
        for j, (sheet, i) in enumerate(batch.items):
            positions, starts, table = self._tables[sheet.prep["charsets"][sheet.prep["owners"][i]]]
            merged = np.add.reduceat(cols[j][:, positions], starts, axis=1)
            text, probs = self._decode(merged, table)
            near = self._near(merged, probs, EPS)
            with self._lock:
                if sheet.done or sheet.whole_cpu:
                    continue
                sheet.results[i] = (text, probs)
                sheet.left -= 1
                self.record.lines += 1
                gi = sheet.line_group[i]
                if near and gi not in sheet.reread_done:
                    sheet.reread_done.add(gi)
                    sheet.rereads.add(gi)
                    self.record.linesReread += len(sheet.prep["groups"][gi][1])
                    rereads.append((sheet, gi))
                if sheet.left == 0 and not sheet.rereads:
                    finished.append(sheet)
        for sheet, gi in rereads:
            self._reread(sheet, [gi])
        for sheet in finished:
            self._finish(sheet)

    def _pace(self, shape: Tuple[int, int], seconds: float) -> None:
        """The hybrid's pace (under the lock): one more sheet read beside the card while the card keeps its speed, half
        as many when it slows down (the reader processes' work takes the processor time the card process needs)."""
        quiet = self._quiet.setdefault(shape, [])
        if len(quiet) < QUIET_RUNS:
            quiet.append(seconds)
            return
        self._paced.append(seconds / max(1e-6, sorted(quiet)[len(quiet) // 2]))
        if len(self._paced) < PACE_WINDOW:
            return
        ratio = sorted(self._paced)[len(self._paced) // 2]
        self._paced = []
        if ratio <= CALM:
            self.beside_allowed = min(BESIDE_MOST, self.beside_allowed + 1)
        elif ratio > BUSY:
            self.beside_allowed //= 2
        self.record.besideMost = max(self.record.besideMost, self.beside_allowed)

    # -- the processor's part

    def _reread(self, sheet: _Sheet, groups: List[int]) -> None:
        prep = sheet.prep
        wanted = [prep["groups"][gi] for gi in groups]
        try:
            future = self._read_groups(prep, wanted)
        except Exception as exc:
            self._settle(sheet, exc)
            return

        def back(done: Future) -> None:
            try:
                decoded = done.result()
            except BaseException as exc:
                self._settle(sheet, exc)
                return
            with self._lock:
                sheet.cpu.update(decoded)
                for gi in groups:
                    sheet.rereads.discard(gi)
                ready = (sheet.whole_cpu or sheet.left == 0) and not sheet.rereads and not sheet.done
            if ready:
                self._finish(sheet)

        future.add_done_callback(back)

    def _whole_on_processor(self, sheet: Optional[_Sheet]) -> None:
        if sheet is None or sheet.done or sheet.whole_cpu:
            return
        sheet.whole_cpu = True
        sheet.rereads = set(range(len(sheet.prep["groups"])))
        self.record.sheetsReread += 1
        if not sheet.prep["lines"]:
            sheet.rereads.clear()
            threading.Thread(target=self._finish, args=(sheet,), daemon=True).start()
            return
        self._reread(sheet, list(range(len(sheet.prep["groups"]))))

    def _finish(self, sheet: _Sheet) -> None:
        with self._lock:
            if sheet.done:
                return
            sheet.done = True
            self._sheets.discard(sheet)
            self._wake.notify_all()
        try:
            decoded = [sheet.cpu.get(i, result) for i, result in enumerate(sheet.results)]
            sheet.future.set_result(self._assemble(sheet.prep, decoded))
        except BaseException as exc:
            if not sheet.future.done():
                sheet.future.set_exception(exc)

    def _settle(self, sheet: _Sheet, exc: BaseException) -> None:
        with self._lock:
            if sheet.done:
                return
            sheet.done = True
            self._sheets.discard(sheet)
        if not sheet.future.done():
            sheet.future.set_exception(exc)

    # -- failure

    def _watch(self) -> None:
        while True:
            time.sleep(0.25)
            with self._lock:
                if self.failed or (self._closed and not self._sheets):
                    return
                now = time.monotonic()
                late = [
                    batch for batch in self._batches.values()
                    if now - batch.sent > (BATCH_TIMEOUT if batch.shape in self._shapes else FIRST_SHAPE_TIMEOUT)
                ]
            if late:
                self._fail("the graphics card stopped answering")
                return

    def _fail(self, reason: str, detail: str = "") -> None:
        """Drop the card for the rest of this reading: end its process, read every sheet not yet answered on the
        processor (from the lines held here), and say so."""
        with self._lock:
            if self.failed:
                return
            self.failed = True
            self.record.dropped = True
            self.record.reason = reason
            self.record.detail = detail[:240]
            unfinished = [sheet for sheet in self._sheets if not sheet.done]
            self._buckets.clear()
            self._batches.clear()
            self._wake.notify_all()
        if self._link is not None:
            self._link.kill()
        try:
            self._on_change(self.record)
        except Exception:
            pass
        with self._lock:
            for sheet in unfinished:
                self._whole_on_processor(sheet)


def processor_slots(processes: int) -> int:
    """Reader processes that may read whole sheets beside the card: all but a quarter (at least one), which stay free
    for the card's preparation and the guard's re-reads."""
    processes = max(0, int(processes))
    return max(0, processes - max(1, math.ceil(processes * BESIDE_SHARE)))


def processor_beside(card: "CardReader", beside: int, processes: int) -> bool:
    """The hybrid (ADR-059): while the card is the limit, the next sheet is read whole by a free reader process, as it
    is read without the card (the processor's reading is the reference: nothing changes). ``beside``: sheets read so
    already in progress."""
    allowed = min(processor_slots(processes), getattr(card, "beside_allowed", processes))
    return beside < allowed and card.saturated()


def decide(choice: str, pending: int) -> Tuple[Optional[Dict[str, Any]], DeviceRecord]:
    """Whether this reading tries the card: (the card process's setup or None, the record so far). ``choice``:
    "auto" (Settings: Automatic, the default) or "cpu" (Off). The reasons a card is not tried are said plainly; a
    computer without one, or an installation without DirectML, is not a fault."""
    record = DeviceRecord()
    if choice != "auto":
        record.reason = "turned off in Settings"
        return None, record
    if pending < MIN_SHEETS:
        return None, record  # starting the card costs more than it saves
    if not provider_available():
        return None, record  # plain onnxruntime: the processor, nothing to say
    from src.generic.hw_adapters import choose, list_adapters

    adapter, why = choose(list_adapters())
    if adapter is None:
        record.reason = why
        return None, record
    record.name = adapter.name
    return {"device_id": adapter.index, "luid": adapter.luid}, record


def start_card(setup: Dict[str, Any], record: DeviceRecord, *, prepare, read_groups, on_change,
               link_factory=None) -> Optional[CardReader]:
    """The card reader, started and checked (None, with ``record`` saying why, when it cannot read)."""
    from src.generic import handwriting_local as hl

    vocab = hl.vocabulary()
    cols = hl.card_columns(vocab)
    tables = charset_tables(cols, {charset: hl._charset_table(vocab, charset) for charset in hl.CHARSETS})
    card = CardReader(setup={**setup, "cols": cols, "classes": len(vocab)}, tables=tables, prepare=prepare,
                      read_groups=read_groups, assemble=hl.assemble_rows, decode=hl.decode_merged,
                      near=hl.near_decision, record=record, on_change=on_change, link_factory=link_factory or ProcessLink)
    return card if card.start() else None


def prepare_in_worker(crops, charsets, scales, quiet):
    """A reader process: a sheet made ready for the card (everything but the recogniser)."""
    from src.generic.handwriting_local import analyse_crops

    return analyse_crops(crops, charsets, scales, quiet, eager_empty=True)


def read_groups_in_worker(lines, groups, charsets):
    """A reader process: production batches read on the processor, exactly as production reads them."""
    from src.engine.template_documents import registered_codec
    from src.generic import handwriting as hw

    if hw._LOCAL_READER is None:
        hw._local_init(registered_codec())
    return hw._LOCAL_READER.read_groups(lines, groups, charsets)


def charset_tables(cols: Sequence[int], tables: Dict[str, Tuple[np.ndarray, np.ndarray, List[str]]]) -> Dict[str, Any]:
    """``{charset: (positions in the card's columns, group starts, table)}`` from the reader's charset tables."""
    where = {int(c): k for k, c in enumerate(cols)}
    out = {}
    for charset, table in tables.items():
        idx, grp, _outputs = table
        out[charset] = (np.asarray([where[int(i)] for i in idx], np.int64), np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]]), table)
    return out
