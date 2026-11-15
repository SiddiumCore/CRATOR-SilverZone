"""Offline handwriting read on the graphics card (DirectML), with every reading identical to the processor's (ADR-059).

The processor stays the reference. The card only runs the recogniser; everything else (cutting, blank / dash /
cross-out tests, resizing, decoding, the printed-details check) is done exactly as before by the reader processes.

* **One card process** (a child of the handwriting process) holds ONE DirectML session: two sessions in one process
  crashed the whole process on ONNX Runtime 1.23.0 (phase 1, ADR-059). A crash or a hang of the card process can
  never take the reading down: the coordinator notices and reads on the processor.
* **Batches across sheets.** A text line keeps the padded width production gives it (``batch_plan``: the lines of
  one sheet, batched by width); lines of that same width from any sheet go to the card together, at most
  ``BATCH_LINES`` lines and ``BATCH_COLUMNS`` columns.
* **Every answer is checked as it comes** (``answer_problem``): the batch asked for, the shape and type expected,
  numbers only (no NaN, no infinity), probabilities in 0..1, every frame's probabilities over all classes summing to 1
  (the model's third output), the reader's columns not more than that. Anything else is a WRONG answer.
* **The near-tie guard.** A line is accepted from the card only when none of its decisions is closer than ``EPS``:
  the two best character groups of every frame, and every character probability against the 0.90 "unclear"
  threshold. Otherwise the line's own production batch is read again on the processor, exactly as production reads
  it, and that reading is used. Every comparison is written so that a value that is not a number fails safe.
* **Checks against the processor** (``audit``, run by a reader process on the same batch, decided after the card has
  answered, so the card cannot tell a checked batch from another): the first batch of every batch shape (rows x
  width: DirectML prepares and runs each shape with its own kernels) before any batch of that shape is used, then
  batches at random (``AUDIT_RATE``). A checked batch's values are used only once its check has passed. A difference
  over ``AUDIT_LIMIT`` is a WRONG answer; one over ``WATCH_DRIFT`` is counted and said (run.json, the log).
* **A wrong answer** drops the card and every sheet whose values came from the card without their own batch having
  been checked is read again on the processor (``wrong``; ``handwriting.run_handwriting_extraction`` revokes their rows
  in the checkpoint so the processor's row counts, also after a crash and a continue). A check under way when the card
  is dropped for another reason still counts (``close`` waits for it before the reading takes the sheets to read again).
* **Watchdog.** A batch not answered in time, or a card that becomes ``SLOW_FACTOR`` times slower on a batch shape than
  it was, is dropped like a failed card.
* **Faster, or dropped** (``SpeedProbe``, used by ``handwriting.LocalZoneReader``): now and then, for a few seconds,
  the run's new sheets are read on the processor alone; the sheets finished a second then are compared with those of
  the minute before, with the card. A run slower with the card than without it (twice in a row) goes on without it.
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
import random
import re
import sys
import threading
import time
from collections import deque
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

# The guard and the checks' limit move together (ADR-059 item 32, window 1). The checks bound the drift of CHECKED
# lines; the unchecked ones are about 20 times as many, so their largest drift lies about 2.9e-4 x ln(20) = 8.7e-4
# above the largest checked one (measured on one card): an additive gap. A decision can change only at a drift of
# EPS / 2, so the guard must cover what the limit lets through plus that gap, both scaled for a card drifting k times
# this one: kept up to k = AUDIT_LIMIT / 1.48e-3 = 3.4 (the largest checked drift seen in a reading), its largest
# unchecked drift is then 3.4 x (1.48e-3 + 8.7e-4) = 7.9e-3, under EPS / 2 = 8e-3 (thin by construction: beyond it the
# limit drops the card). The limit is twice the largest checked drift projected for 15 lakh sheets (2.5e-3): a healthy
# card of this kind is not dropped. WATCH_DRIFT (the old limit) only counts and says the checks above it.
EPS = 0.016
AUDIT_LIMIT = 0.005
WATCH_DRIFT = 0.0025
AUDIT_RATE = 0.05  # of the batches of an already checked shape, checked at random (the card cannot tell which)
BATCH_LINES = 32
BATCH_COLUMNS = 20480
FRAME_PIXELS = 8  # the recogniser gives one frame for every 8 pixels of a line's padded width
MASS_TOLERANCE = 1e-3  # a frame's probabilities over all classes sum to 1 within this (measured: 3e-5 at most)
VALUE_TOLERANCE = 1e-4
MAX_WAIT = 0.5  # seconds a line may wait for its batch to fill
IN_FLIGHT = 4  # batches sent to the card and not yet answered (one running, the next ones built)
SELF_CHECKS = 8  # the first batches: the card's column output must be bit for bit its full output's columns
BESIDE_SHARE = 0.25  # of the reader processes kept for the card's preparation, checks and re-reads (the hybrid)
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
BATCH_TIMEOUT = 20.0  # from sending a batch to the card's answer (the processor's check of it is not the card's time)
SLOW_FACTOR = 15.0  # this many times slower than the card's best on a batch shape: spilling into system memory
SLOW_STRIKES = 3
SLOW_MIN_SECONDS = 0.5  # a batch this quick is never "much slower" (a busy moment, not a card spilling)
CHECK_TIMEOUT = 300.0  # a check by a reader process not back by then: the card is dropped (its sheets read on the processor)
# Faster, or dropped (ADR-059 item 33, the last window, and its fed-run rules): is this run faster with the card than it
# would be without it? Measured in the run itself, with its template, threads and reader processes. The card's steady
# reading begins CARD_WARM s after its first sheet came back (a run fed by the bubble reading starts slowly: no dead time
# counts); after PROBE_WARMUP s of it, and only once its last PROBE_ON s (never before the steady start) hold
# PROBE_MIN_SHEETS sheets finished and the reading was not waiting for its feed (STARVED_SHARE), every new sheet goes
# to the reader processes alone (the card finishes what it holds; nothing on screen changes) for a settle (the sheets in
# flight turn over: 1.5 x in flight / rate, PROBE_SETTLE to PROBE_SETTLE_MAX) and a measurement (PROBE_SHEETS sheets at
# the card's rate, PROBE_MEASURE to PROBE_MEASURE_MAX s): at most 100 s in all, whatever happens. A due probe that cannot
# start yet is asked again PROBE_RETRY s later. Sheets finished a second over the measurement against the window before
# the probe, with the card. Slower with the card by more than PROBE_MARGIN twice in a row: dropped ("this run was slower
# with the card than without it"); the second probe follows PROBE_CONFIRM after a failed one. Passed: the next probe
# after PROBE_AGAIN, PROBE_LATER once the card is clearly faster (CLEARLY_FASTER). No verdict with fewer than
# PROBE_MIN_SHEETS sheets in a window, nor when fewer than PROBE_LEFT_FACTOR times the sheets in flight are left; and a
# probe that would find the card slower while the reading waited for its feed in either window (more than STARVED_SHARE
# of the sheets handed out had to wait for the bubble reading's straightening) gives no verdict either: both windows then
# show only how fast sheets arrive. No verdict is never a failure. The checks (every shape's first batch, 1 in 20, every
# answer's validation, the guard, revocation) do not depend on it.
PROBE_WARMUP = 60.0
PROBE_SETTLE = 3.0
PROBE_SETTLE_MAX = 60.0
PROBE_RETRY = 10.0
STARVED_SHARE = 0.1
PROBE_MEASURE = 8.0
PROBE_MEASURE_MAX = 40.0
PROBE_SHEETS = 200
PROBE_ON = 60.0
CARD_WARM = 30.0
PROBE_MARGIN = 0.05
PROBE_CONFIRM = 50.0
PROBE_AGAIN = 300.0
PROBE_LATER = 900.0
CLEARLY_FASTER = 1.3
PROBE_MIN_SHEETS = 50
PROBE_LEFT_FACTOR = 2
PROBE_ACT = True  # False: probes measured and recorded, the card never dropped for speed (measurements only)
SLOWER = "this run was slower with the card than without it"
# Printed values read once (ADR-061) only where the card is not in use (ADR-059 item 35, rule R as ruled again, R2):
# one question per new sheet, asked before it is planned (``handwriting.LocalZoneReader.route``), and its answer goes
# with the sheet to ``submit``. ON_CARD: the card reads it; ON_PROBE: a probe's stretch, read on the processor; both
# planned without the layer (every value read; nothing compared, audited, taught or given). ON_PROCESSOR: no card in
# this reading, or it was dropped: planned with the layer, as a processor run plans it.
ON_CARD, ON_PROBE, ON_PROCESSOR = "card", "probe", "processor"
EVERY_VALUE_READ = "the graphics card was in use"  # why a sheet was planned without the layer (the reuse record)
# A reading with values set "read it once": the processor run that would replace the card is faster than a probe's
# plain stretch shows, by this factor (the real processor run with the layer against the plain stretch, measured on
# 15 November, clean, faf0cbe: six 15.60 / 13.88 = 1.12, this PC 33.3 / 29.5 = 1.13). The probe compares the card's
# rate with the stretch's times it (SpeedProbe.gain); a reading without such values: 1.0.
READ_ONCE_GAIN = 1.13
# Fewer sheets than this are read on the processor: the card's start (5-6 s) and the check of every batch shape's
# first batch before use cost more than the card saves. Measured with 4 reader processes (review 2): 75 sheets 9.9 s on
# the card against 8.1 s on the processor, 150 sheets 13.3 s both, 300 sheets 21.1 s against 29.0 s.
MIN_SHEETS = 300
DEVICE_FILE = "handwriting.device.json"
DEVICES_FILE = "handwriting.devices.jsonl"  # in a batch's record: what each reading of it used (the run, each re-read)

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
    lines: int = 0  # lines whose values came from the card
    linesNear: int = 0  # of those, lines with a decision within EPS (the guard read them again on the processor)
    linesReread: int = 0  # lines read again on the processor by the guard: the near lines and their batch mates (lines
    # for the model only: a batch mate given by the caller, ADR-061, is read with them but not counted)
    sheetsReread: int = 0  # whole sheets read on the processor after the card was dropped
    sheetsRevoked: int = 0  # sheets read on the card and read again on the processor after a wrong answer
    sheetsProcessor: int = 0  # whole sheets read by the reader processes beside the card while it was the limit
    besideMost: int = 0  # the most sheets the pace allowed beside the card at once
    largestDrift: float = 0.0  # largest difference seen by the checks against the processor
    audits: int = 0  # batches checked against the processor
    auditsOverWatch: int = 0  # of those, checks whose difference was over WATCH_DRIFT (not wrong: watched)
    shapes: int = 0  # batch shapes the card read (each checked before its first use)
    auditSeconds: float = 0.0  # the reader processes' time on the checks
    sheetsAudit: int = 0  # whole sheets read on the processor for a printed value's audit (ADR-061)
    sheetsProbe: int = 0  # whole sheets read on the processor during the speed probes
    probes: List[Dict[str, Any]] = field(default_factory=list)  # each probe: rates with and without the card, verdict
    readOnce: bool = False  # the template reads printed values once (ADR-061): not while the card reads (item 35)
    sheetsEveryValueRead: int = 0  # sheets planned without it because the card read them (item 35)
    dropped: bool = False
    wrong: bool = False  # dropped for a wrong answer (its unchecked sheets were read again on the processor)
    cardSeconds: float = 0.0  # the card's own time on the batches (the rest of the wall time it waited for work)
    output: str = ""  # "columns" (the 96 columns the reader uses come back) or "full" (the whole output, as before)
    outputReason: str = ""  # why "full"

    def as_dict(self) -> Dict[str, Any]:
        out = {"used": self.used, "name": self.name, "reason": self.reason}
        if self.detail:
            out["detail"] = self.detail
        if self.used == "card" or self.dropped:
            out.update(lines=self.lines, linesNear=self.linesNear, linesReread=self.linesReread, sheetsReread=self.sheetsReread,
                       sheetsRevoked=self.sheetsRevoked, sheetsProcessor=self.sheetsProcessor, besideMost=self.besideMost,
                       largestDrift=float(f"{self.largestDrift:.3g}"), audits=self.audits,
                       auditsOverWatch=self.auditsOverWatch, shapes=self.shapes,
                       auditSeconds=round(self.auditSeconds, 1), sheetsAudit=self.sheetsAudit, sheetsProbe=self.sheetsProbe,
                       probes=list(self.probes), dropped=self.dropped, wrong=self.wrong, cardSeconds=round(self.cardSeconds, 1))
            if self.output:
                out["output"] = self.output
            if self.outputReason:
                out["outputReason"] = self.outputReason
            if self.readOnce:
                out.update(readOnce=True, sheetsEveryValueRead=self.sheetsEveryValueRead)
        return out


def device_line(record: DeviceRecord) -> str:
    """The Process screen's line about where the handwriting is read (truthful at every moment)."""
    if record.used == "card" and not record.dropped:
        if record.readOnce:  # item 35: with the card every value is read; without it, read once
            return (f"Reading handwriting on the graphics card ({record.name}); printed values are read on every sheet "
                    "while the card is in use")
        return f"Reading handwriting on the graphics card ({record.name})"
    if record.dropped and record.wrong:
        return (f"The graphics card gave a wrong answer ({record.reason}); what it read is read again on the processor, "
                "and reading continues on the processor")
    if record.dropped:
        return f"The graphics card stopped ({record.reason}); reading continues on the processor"
    if record.reason:
        return f"Reading handwriting on the processor ({record.reason})"
    return "Reading handwriting on the processor"


def checks_line(record: DeviceRecord) -> str:
    """The log's line about a reading's checks against the processor ("" when the card read nothing)."""
    if record.used != "card" and not record.dropped:
        return ""
    return (f"Handwriting checks against the processor: {record.audits} checks, largest difference "
            f"{record.largestDrift:.3g} (wrong over {AUDIT_LIMIT}), {record.auditsOverWatch} over the watch level {WATCH_DRIFT}")


def write_device_file(folder: Path, record: DeviceRecord) -> None:
    try:
        target = Path(folder) / DEVICE_FILE
        temp = target.with_name(target.name + f".{os.getpid()}.{threading.get_ident()}.tmp")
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


def _remember_reading(record_dir: Optional[Path], device: Dict[str, Any], reading: str) -> List[Dict[str, Any]]:
    """Append what this reading used to the batch's history (``DEVICES_FILE`` in its record) and return the history."""
    entry = {**device, "reading": reading, "when": time.strftime("%Y-%m-%d %H:%M:%S")}
    if record_dir is None:
        return [entry]
    history: List[Dict[str, Any]] = []
    path = Path(record_dir) / DEVICES_FILE
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                history.append(item)
    except OSError:
        pass
    history.append(entry)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return history


def with_device(record: Dict[str, Any], folder: Path, history: Optional[Path] = None, reading: str = "run") -> Dict[str, Any]:
    """The run's handwriting record with what read it: ``device`` (this reading) and ``devices`` (every reading of the
    batch, oldest first, when ``history`` names the batch's results folder), when the reading left that behind."""
    device = read_device_file(folder)
    if device is None:
        return record
    readings = _remember_reading(Path(history) / ".crator" if history is not None else None, device, reading)
    return {**record, "device": {**device, "reading": reading}, "devices": readings}


def record_device(results_folder: Path) -> bool:
    """Results' Read handwriting: the run's handwriting record in ``.crator/run.json`` gets this reading's ``device``
    and the batch's ``devices`` (the run's and each re-read's). False when there is nothing to record."""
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
            if not (record_dir / DEVICES_FILE).exists() and isinstance(record.get("device"), dict):
                _remember_reading(record_dir, record["device"], record["device"].get("reading") or "run")  # an older record's
            return record_in_summary(Path(results_folder), with_device(record, record_dir, history=Path(results_folder), reading="Results"))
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
    """The card process: answers ``("batch", id, packed, widths, rows)`` with ``("done", id, cols, mass, seconds)``:
    ``cols`` the model's probabilities for the reader's columns only (``setup["cols"]``), ``mass`` each frame's total
    probability over all classes. Says ``ready`` (with the output it reads: "columns" or "full", and why not
    "columns"), ``busy`` (another reading has the card) or ``error`` once at the start, and ``output`` when the
    self-check moves it to the full output. It is never told which batches the processor checks.

    The card reads the recogniser with the columns and the mass as two more outputs (``hw_columns``): only those cross
    back. The first ``SELF_CHECKS`` batches (real lines) are also read for the full output on the card, and the columns
    must be bit for bit its columns; otherwise, or when the card does not take that model, the full output is read
    (mass summed here), and when the card cannot read at all the coordinator reads on the processor. Two threads keep
    the card busy: one receives and builds the next batches, this one runs the card."""
    lock = None
    ready: "queue.Queue" = queue.Queue(maxsize=2)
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
        from src.generic.hw_columns import MASS, OUTPUT, with_columns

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
        name = card.get_inputs()[0].name

        def receive() -> None:
            try:
                while True:
                    message = conn.recv()
                    if message[0] == "stop":
                        break
                    _kind, bid, packed, widths, rows = message
                    ready.put((bid, build_batch(packed, widths, rows), len(widths)))
            except BaseException:
                pass
            ready.put(None)

        receiver = threading.Thread(target=receive, daemon=True)
        receiver.start()
        send(("ready", used[0], output, why))
        checks = 0
        while True:
            item = ready.get()
            if item is None:
                break
            bid, x, n = item
            start = time.perf_counter()
            if output == "columns":
                out, mass = card.run([OUTPUT, MASS], {name: x})
                out, mass = out[:n], mass[:n]
            else:
                whole = card.run([full.name], {name: x})[0][:n]
                out, mass = whole[:, :, cols], whole.sum(axis=2, dtype=np.float32)
            seconds = time.perf_counter() - start
            out, mass = np.ascontiguousarray(out), np.ascontiguousarray(mass)
            if output == "columns" and checks < SELF_CHECKS:
                checks += 1
                whole = card.run([full.name], {name: x})[0][:n]
                if not np.array_equal(np.ascontiguousarray(whole[:, :, cols]), out):
                    output, why = "full", "the graphics card's column output was not its full output's columns"
                    send(("output", output, why))
                    out, mass = np.ascontiguousarray(whole[:, :, cols]), np.ascontiguousarray(whole.sum(axis=2, dtype=np.float32))
            send(("done", bid, out, mass, seconds))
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


class CardRows(list):
    """A sheet's rows as ``LocalTextReader.read`` gives them; ``card_unchecked``: some value came from the card in a
    batch the processor did not check itself (read again on the processor if the card later gives a wrong answer);
    ``card_unchecked_crops``: the crops (values) with such a line, the others being equal to the processor's (read on
    it, or in a checked batch). A value read once learns only from the others (ADR-061)."""

    card_unchecked = False
    card_unchecked_crops: Tuple[int, ...] = ()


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
    unchecked: set = field(default_factory=set)  # lines whose values came from a batch not itself checked
    whole_cpu: bool = False
    done: bool = False


@dataclass
class _Batch:
    items: List[Tuple[_Sheet, int]]
    shape: Tuple[int, int]
    sent: float
    packed: Optional[np.ndarray] = None  # kept until answered: the processor checks the very same input
    widths: List[int] = field(default_factory=list)
    bid: int = -1


def lines_for_the_model(prep: Dict[str, Any]) -> List[int]:
    """The lines of a prepared sheet that go to the recogniser (on the card): all of them but those of crops the
    caller does not want read (``skip_lines``: a value set "Do not read", a printed value given by the caller; ADR-061).
    Those stay in ``prep["groups"]`` (production's batches), so a batch read again on the processor is production's."""
    skipped = set(prep.get("skip_lines") or ())
    return [i for i in range(len(prep["lines"])) if i not in skipped]


def batch_cap(width: int) -> int:
    return max(1, min(BATCH_LINES, BATCH_COLUMNS // max(1, width)))


def padded_rows(n: int, cap: int) -> int:
    """Batches of 1, 2, 4, ... lines (DirectML prepares each new shape once; a handful of shapes per width)."""
    return min(cap, 1 << max(0, math.ceil(math.log2(max(1, n)))))


def answer_problem(cols: Any, mass: Any, lines: int, width: int, columns: int) -> str:
    """Why a batch's answer from the card cannot be used ("" when it can): its shape and type, numbers only,
    probabilities in 0..1 that sum to 1 over all classes, the reader's columns not more than the whole."""
    frames = width // FRAME_PIXELS
    if not isinstance(cols, np.ndarray) or cols.dtype != np.float32 or cols.shape != (lines, frames, columns):
        return "its answer did not have the expected shape"
    if not isinstance(mass, np.ndarray) or mass.dtype != np.float32 or mass.shape != (lines, frames):
        return "its answer did not have the expected shape"
    if not (np.isfinite(cols).all() and np.isfinite(mass).all()):
        return "its answer held values that are not numbers"
    if not (cols.min(initial=0.0) >= -VALUE_TOLERANCE and cols.max(initial=0.0) <= 1.0 + VALUE_TOLERANCE):
        return "its answer held probabilities outside 0..1"
    if not (np.abs(mass - 1.0).max(initial=0.0) <= MASS_TOLERANCE):
        return "its probabilities did not sum to 1"
    if not (cols.sum(axis=2, dtype=np.float64) <= mass.astype(np.float64) + MASS_TOLERANCE).all():
        return "its answer did not add up"
    return ""


def audit_drift(cols: np.ndarray, ref: np.ndarray, positions_starts: Sequence[Tuple[np.ndarray, np.ndarray]]) -> float:
    """The largest difference between the card's and the processor's merged character groups over a batch's lines
    (NaN when either holds something that is not a number: the caller must treat that as over any limit)."""
    drift = 0.0
    for j, (positions, starts) in enumerate(positions_starts):
        a = np.add.reduceat(cols[j][:, positions], starts, axis=1)
        b = np.add.reduceat(ref[j][:, positions], starts, axis=1)
        d = float(np.abs(a - b).max(initial=0.0))
        if not math.isfinite(d):
            return float("nan")
        drift = max(drift, d)
    return drift


class CardReader:
    """Reads prepared sheets' lines on the card (see the module docstring).

    ``prepare(crops, scales) -> Future[prep]``, ``read_groups(prep_lines, groups, charsets) -> Future[{i: decoded}]`` and
    ``audit(packed, widths, rows) -> Future[(columns, seconds)]`` (the processor's columns for the very batch the card
    read, and its time) run in the reader processes; ``tables`` maps a charset to ``(positions, starts, table)`` for the
    card's columns; ``assemble(prep, decoded) -> rows`` is ``handwriting_local.assemble_rows``; ``processes()`` the
    number of reader processes."""

    def __init__(self, *, setup: Dict[str, Any], tables: Dict[str, Any], prepare, read_groups, assemble, decode, near,
                 record: DeviceRecord, on_change: Callable[[DeviceRecord], None], audit=None, processes=None,
                 link_factory=ProcessLink):
        self._setup = setup
        self._tables = tables
        self._columns = len(setup.get("cols") or [])
        self._prepare_in_worker = prepare
        self._read_groups = read_groups
        self._audit = audit
        self._processes = processes or (lambda: 1)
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
        self._best: Dict[Tuple[int, int], float] = {}  # each batch shape's fastest time on the card
        self._quiet: Dict[Tuple[int, int], List[float]] = {}  # each shape's first times (the hybrid's pace)
        self._paced: List[float] = []
        self.beside_allowed = 0  # sheets the reader processes may read beside the card at once (paced)
        self._strikes: Dict[Tuple[int, int], int] = {}  # each batch shape's slow batches in a row
        self._shapes: set = set()
        self._proven: set = set()  # batch shapes checked against the processor in this reading
        self._proving: set = set()  # shapes whose first check is under way
        self._held: Dict[Tuple[int, int], List[Tuple[_Batch, np.ndarray]]] = {}  # answers waiting for their shape's check
        self._random = random.Random(os.urandom(16))
        self._checks: Dict[int, float] = {}  # batches being checked by the processor, since when
        self._started = time.monotonic()
        self.failed = False
        self.wrong = False
        self._closed = False
        self._settled = False  # close() has waited for the checks under way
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
        self._started = time.monotonic()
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
        """Stop the card reader (again: nothing); after it no answer of the card is taken."""
        with self._lock:
            if self._closed and not self._threads:
                return
            self._closed = True
            self._wake.notify_all()
            threads, self._threads = self._threads, []
        if self._link is not None and not self.failed:
            self._link.stop()
        for thread in threads:
            thread.join(timeout=5.0)
        with self._lock:
            # A check under way when the card was dropped for another reason may still find it wrong: wait for it (up
            # to CHECK_TIMEOUT from its start), so that the reading knows before it takes the sheets to read again.
            # (A card not dropped has no check under way here: every checked batch's sheets wait for their check.)
            while self.failed and not self.wrong and self._checks:
                left = max(self._checks.values()) + CHECK_TIMEOUT - time.monotonic()
                if left <= 0:
                    break
                self._wake.wait(min(left, 0.5))
            self._settled = True  # from here no answer and no check changes anything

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

    def submit(self, crops, scales, skip=None) -> Future:
        """The rows of one sheet (as ``LocalTextReader.read``), read on the card while it works. ``skip``: crops not
        read by the model (ADR-061; their rows are blank placeholders)."""
        future: Future = Future()
        prepared = self._prepare_in_worker(crops, scales) if skip is None else self._prepare_in_worker(crops, scales, skip)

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
        # Lines the model does not read (ADR-061) are taken as given: blank, neither checked nor revoked.
        for_model = set(lines_for_the_model(prep))
        given = [None if i in for_model else ("", []) for i in range(len(prep["lines"]))]
        sheet = _Sheet(future, prep, line_group, given, len(for_model))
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
                    if sheet.left == 0:  # no line for the model (none at all, or none it reads: ADR-061)
                        self._finish(sheet)
                        continue
                    now = time.monotonic()
                    for i in lines_for_the_model(prep):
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
            self._batches[bid] = _Batch([(s, i) for s, i, _t in items], (rows, width), time.monotonic(), packed, widths, bid)
        try:
            self._link.send(("batch", bid, packed, widths, rows))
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
            if not isinstance(message, tuple) or not message:
                self._wrong("its answer could not be read")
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
            if message[0] != "done" or len(message) != 5:
                self._wrong("its answer could not be read")
                return
            _kind, bid, cols, mass, seconds = message
            try:
                self._answer(bid, cols, mass, seconds)
            except Exception as exc:
                self._fail(f"an answer could not be used ({type(exc).__name__})")
                return

    def _answer(self, bid: Any, cols: Any, mass: Any, seconds: Any) -> None:
        with self._lock:
            batch = self._batches.pop(bid, None) if isinstance(bid, int) else None
            self._wake.notify_all()
            if self.failed:
                return
        if batch is None:
            self._wrong("it answered a batch it was not given")
            return
        rows, width = batch.shape
        problem = answer_problem(cols, mass, len(batch.items), width, self._columns)
        if problem:
            self._wrong(problem)
            return
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            seconds = float("nan")
        if not (seconds >= 0.0) or not math.isfinite(seconds):
            self._wrong("its answer did not say its time")
            return
        slow = False
        with self._lock:
            self.record.cardSeconds += seconds
            if batch.shape in self._shapes and seconds > 0:  # a shape's first batch includes DirectML preparing it
                # Against the same shape's best: a small batch is always slower per column than a large one.
                # Strikes count per shape: a card spilling on its wide batches only is slow on those every time.
                best = self._best.get(batch.shape)
                if best is not None and seconds > max(SLOW_FACTOR * best, SLOW_MIN_SECONDS):
                    self._strikes[batch.shape] = self._strikes.get(batch.shape, 0) + 1
                else:
                    self._strikes[batch.shape] = 0
                self._best[batch.shape] = seconds if best is None else min(best, seconds)
                self._pace(batch.shape, seconds)
            self._shapes.add(batch.shape)
            self.record.shapes = len(self._shapes)
            slow = self._strikes.get(batch.shape, 0) >= SLOW_STRIKES
            shape = batch.shape
            check = held = False
            if self._audit is None:
                pass  # no processor to check with (some tests): nothing is held
            elif shape in self._proven:
                check = self._random.random() < AUDIT_RATE
            elif shape in self._proving:
                self._held.setdefault(shape, []).append((batch, cols))  # used once its shape's check has passed
                held = True
            else:
                self._proving.add(shape)
                check = True
        if slow:
            self._fail("the graphics card became much slower than it was")
            return
        if held:
            return
        if check:
            self._check(batch, cols)
        else:
            self._apply(batch, cols, checked=False)

    def _check(self, batch: _Batch, cols: np.ndarray) -> None:
        """The processor reads the same batch; the card's values are used only when they agree."""
        rows, _width = batch.shape
        with self._lock:
            self._checks[batch.bid] = time.monotonic()
        try:
            future = self._audit(batch.packed, batch.widths, rows)
        except Exception as exc:
            self._check_over(batch.bid)
            self._fail(f"the processor could not check the graphics card ({type(exc).__name__})")
            return

        def back(done: Future) -> None:
            try:
                try:
                    ref, cpu_seconds = done.result()
                except BaseException as exc:
                    self._fail(f"the processor could not check the graphics card ({type(exc).__name__})")
                    return
                try:
                    self._checked(batch, cols, ref, float(cpu_seconds))
                except Exception as exc:
                    self._fail(f"a check could not be used ({type(exc).__name__})")
            finally:
                self._check_over(batch.bid)  # after its verdict: close() waits for it

        future.add_done_callback(back)

    def _check_over(self, bid: int) -> None:
        with self._lock:
            self._checks.pop(bid, None)
            self._wake.notify_all()

    def _checked(self, batch: _Batch, cols: np.ndarray, ref: np.ndarray, cpu_seconds: float) -> None:
        rows, width = batch.shape
        if not isinstance(ref, np.ndarray) or ref.shape != cols.shape:
            self._fail("the processor's check did not have the expected shape")
            return
        positions = []
        for sheet, i in batch.items:
            p, s, _t = self._tables[sheet.prep["charsets"][sheet.prep["owners"][i]]]
            positions.append((p, s))
        drift = audit_drift(cols, ref, positions)
        with self._lock:
            if self._settled:
                return  # the reading has already taken the sheets to read again (close() waited for this check)
            late = self.failed  # dropped meanwhile for another reason: whether the card was right still counts
            self.record.audits += 1
            self.record.auditSeconds += max(0.0, cpu_seconds)
            if math.isfinite(drift):
                self.record.largestDrift = max(self.record.largestDrift, drift)
                if drift > WATCH_DRIFT:
                    self.record.auditsOverWatch += 1
        if not math.isfinite(drift):
            self._wrong("its results were not numbers where the processor's were")
            return
        if not (drift <= AUDIT_LIMIT):
            self._wrong("its results did not match the processor's closely enough")
            return
        if late:
            return
        with self._lock:
            if self.failed:
                return
            self._proven.add(batch.shape)
            self._proving.discard(batch.shape)
            released = self._held.pop(batch.shape, [])
        self._apply(batch, cols, checked=True)
        for held, held_cols in released:
            self._apply(held, held_cols, checked=False)

    def _apply(self, batch: _Batch, cols: np.ndarray, checked: bool) -> None:
        """The card's values for a batch's lines, through the guard."""
        rereads = []
        finished = []
        for j, (sheet, i) in enumerate(batch.items):
            positions, starts, table = self._tables[sheet.prep["charsets"][sheet.prep["owners"][i]]]
            merged = np.add.reduceat(cols[j][:, positions], starts, axis=1)
            text, probs = self._decode(merged, table)
            near = self._near(merged, probs, EPS)
            with self._lock:
                if sheet.done or sheet.whole_cpu or self.failed:
                    continue
                sheet.results[i] = (text, probs)
                sheet.left -= 1
                self.record.lines += 1
                if not checked:
                    sheet.unchecked.add(i)
                gi = sheet.line_group[i]
                if near:
                    self.record.linesNear += 1
                if near and gi not in sheet.reread_done:
                    sheet.reread_done.add(gi)
                    sheet.rereads.add(gi)
                    for_model = set(lines_for_the_model(sheet.prep))
                    self.record.linesReread += sum(1 for j in sheet.prep["groups"][gi][1] if j in for_model)
                    rereads.append((sheet, gi))
                if sheet.left == 0 and not sheet.rereads:
                    finished.append(sheet)
        batch.packed = None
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
        elif not (ratio <= BUSY):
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
        # Every batch that holds a line for the model, read whole as production reads it (ADR-061: batches of lines
        # the model does not read alone are not needed).
        for_model = set(lines_for_the_model(sheet.prep))
        sheet.rereads = {gi for gi, (_width, members) in enumerate(sheet.prep["groups"]) if any(i in for_model for i in members)}
        if not sheet.rereads:  # nothing to read again (every line given by the caller, ADR-061): not counted
            threading.Thread(target=self._finish, args=(sheet,), daemon=True).start()
            return
        self.record.sheetsReread += 1
        self._reread(sheet, sorted(sheet.rereads))

    def _finish(self, sheet: _Sheet) -> None:
        with self._lock:
            if sheet.done or sheet.rereads:
                # Re-reads under way finish the sheet when they are back: the guard's, or the whole sheet's when the
                # card was dropped after this finish was decided (another thread; the card's values must not be used
                # as if they were the processor's, and as checked).
                return
            sheet.done = True
            self._sheets.discard(sheet)
            self._wake.notify_all()
            lines = [] if sheet.whole_cpu else [i for i in sheet.unchecked if i not in sheet.cpu]
            unchecked = bool(lines)
        try:
            decoded = [sheet.cpu.get(i, result) for i, result in enumerate(sheet.results)]
            rows = CardRows(self._assemble(sheet.prep, decoded))
            rows.card_unchecked = unchecked
            rows.card_unchecked_crops = tuple(sorted({sheet.prep["owners"][i] for i in lines}))
            sheet.future.set_result(rows)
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
                unchecked = any(now - since > CHECK_TIMEOUT for since in self._checks.values())
            if late:
                self._fail("the graphics card stopped answering")
                return
            if unchecked:  # the sheets of a batch waiting for its check must not wait for ever
                self._fail("the processor's check of the graphics card did not come back")
                return

    def _wrong(self, reason: str, detail: str = "") -> None:
        """The card gave a wrong answer: drop it; what it read without its own batch checked is read again on the
        processor (the sheets still here at once, the finished ones by the reading: ``wrong``)."""
        with self._lock:
            if self.wrong or self._settled:
                return
            late = self.failed
            self.wrong = True
            self.record.wrong = True
            if late:  # a check under way when the card was dropped for another reason: the worse reason is said
                self.record.reason = reason
                self.record.detail = detail[:240]
        if not late:
            self._fail(reason, detail)
            return
        try:
            self._on_change(self.record)  # the reading reads what the card read unchecked again
        except Exception:
            pass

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
            self._held.clear()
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


class SpeedProbe:
    """Faster with the card, or not (ADR-059 item 33, with its fed-run rules; the constants' comment says how).
    ``handwriting.LocalZoneReader`` asks ``route(waited)`` for every sheet it hands out while the card reads (True: read
    this one on the processor, a probe is under way; ``waited``: the sheet had to wait for the bubble reading's
    straightening) and calls ``finished()`` when any sheet's reading is back; ``slower`` is set (the reason's measured
    detail) once two probes in a row found the run slower with the card. Each probe is written to ``record.probes``
    (why it started then, its windows and stretch, the rates, the factor, the feed's waits, the verdict). Thread-safe;
    ``clock`` is injectable (tests)."""

    def __init__(self, record: DeviceRecord, pending: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.record = record
        self._clock = clock
        self._lock = threading.Lock()
        self._started = clock()
        self._done: "deque[float]" = deque()  # when sheets finished (any path), the last few minutes
        self._routes: "deque[Tuple[float, bool]]" = deque()  # when sheets were handed out, and whether they waited
        self._left = int(pending)  # sheets not yet handed out
        self._in_flight = 0
        self._probe: Optional[float] = None  # a probe under way since
        self._settle = self._measure = 0.0  # this probe's lengths
        self._on_from = 0.0  # this probe's "with" window began
        self._steady: Optional[float] = None  # the card's steady reading began (CARD_WARM after its first sheet)
        self._card_since = self._started  # the card's own phase began again (a probe's end and its settle)
        self._next: Optional[float] = None  # the next probe is due (none before the first sheet is back)
        self._due = 0.0  # when it was due first (a due probe that cannot start yet is asked again PROBE_RETRY later)
        self._why = ""  # why it is due then
        self._waiting = ""  # why a due probe has not started yet
        self._failed = 0  # probes in a row that found the run slower with the card
        self.slower: Optional[str] = None
        self.gain = 1.0  # READ_ONCE_GAIN for a reading with values read once (set before its first sheet)

    def route(self, waited: bool = False) -> bool:
        """A sheet is handed out (``waited``: it waited for its straightening): True while a probe is under way (read it
        on the processor)."""
        with self._lock:
            now = self._clock()
            self._left -= 1
            self._in_flight += 1
            self._routes.append((now, bool(waited)))
            self._turn(now)
            if self._probe is None and self.slower is None and self._next is not None and now >= self._next:
                self._try_start(now)
            return self._probe is not None

    def finished(self) -> None:
        with self._lock:
            now = self._clock()
            self._in_flight -= 1
            self._done.append(now)
            if self._steady is None:  # the first sheet back: the card's steady reading begins CARD_WARM later
                self._steady = now + CARD_WARM
                self._next = self._due = self._steady + PROBE_WARMUP
                self._why = f"{PROBE_WARMUP:g} s of steady reading (from {CARD_WARM:g} s after the card's first sheet)"
            self._turn(now)

    def _waited_share(self, start: float, end: float) -> float:
        handed = [waited for t, waited in self._routes if start <= t < end]
        return sum(handed) / len(handed) if handed else 0.0

    def _try_start(self, now: float) -> None:
        """(Under the lock.) A due probe starts only with a steady "with" window of enough sheets and a fed reading."""
        if self._left < PROBE_LEFT_FACTOR * self._in_flight:
            self._next = float("inf")  # the end of the reading: no verdict any more
            return
        on_from = max(self._card_since, self._steady or now, now - PROBE_ON)
        sheets = sum(1 for t in self._done if t >= on_from)
        waited = self._waited_share(on_from, now)
        if sheets < PROBE_MIN_SHEETS or now - on_from < 2 * PROBE_SETTLE:
            self._waiting = f"fewer than {PROBE_MIN_SHEETS} sheets back in the card's window"
            self._next = now + PROBE_RETRY
            return
        if waited > STARVED_SHARE:
            self._waiting = "the reading was waiting for the bubble reading"
            self._next = now + PROBE_RETRY
            return
        rate = sheets / (now - on_from)
        self._settle = min(PROBE_SETTLE_MAX, max(PROBE_SETTLE, 1.5 * self._in_flight / rate))
        self._measure = min(PROBE_MEASURE_MAX, max(PROBE_MEASURE, PROBE_SHEETS / rate))
        self._on_from = on_from
        self._probe = now

    def _turn(self, now: float) -> None:
        """(Under the lock.) A probe that has run its time gives its verdict."""
        keep = now - 2 * (PROBE_ON + PROBE_MEASURE_MAX) - 60.0
        while self._done and self._done[0] < keep:
            self._done.popleft()
        while self._routes and self._routes[0][0] < keep:
            self._routes.popleft()
        if self._probe is None or now < self._probe + self._settle + self._measure:
            return
        start = self._probe
        on_from = self._on_from
        off_from, off_to = start + self._settle, start + self._settle + self._measure
        sheets_on = sum(1 for t in self._done if on_from <= t < start)
        sheets_off = sum(1 for t in self._done if off_from <= t < off_to)
        rate_on = sheets_on / (start - on_from) if start > on_from else 0.0
        rate_off = sheets_off / (off_to - off_from)
        waited_on, waited_off = self._waited_share(on_from, start), self._waited_share(start, off_to)
        without = rate_off * self.gain  # the processor run that would replace the card (READ_ONCE_GAIN, item 35)
        if sheets_on < PROBE_MIN_SHEETS or sheets_off < PROBE_MIN_SHEETS or start - on_from < 2 * PROBE_SETTLE:
            verdict = "no verdict"
        elif rate_on < (1.0 - PROBE_MARGIN) * without:
            if waited_on > STARVED_SHARE or waited_off > STARVED_SHARE:
                verdict = "no verdict: the reading waited for the bubble reading"  # the feed's rate, not the card's
            else:
                verdict = "slower with the card"
                self._failed += 1
        else:
            verdict = "faster with the card" if rate_on > (1.0 + PROBE_MARGIN) * without else "as fast with the card"
            self._failed = 0
        why = self._why + (f"; started {start - self._due:.0f} s later: {self._waiting}" if self._waiting and start > self._due else "")
        self.record.probes.append({"at": round(start - self._started, 1), "why": why, "withWindow": round(start - on_from, 1),
                                   "settle": round(self._settle, 1), "measure": round(self._measure, 1),
                                   "seconds": round(off_to - start, 1), "withCard": round(rate_on, 2), "without": round(rate_off, 2),
                                   "factor": self.gain, "sheetsWithCard": sheets_on, "sheetsWithout": sheets_off,
                                   "waitedWithCard": round(waited_on, 2), "waitedWithout": round(waited_off, 2), "verdict": verdict})
        self._probe = None
        self._waiting = ""
        self._card_since = now + self._settle
        if self._failed >= 2:
            corrected = f" ({rate_off:.1f} measured x {self.gain:g} for the values read once)" if self.gain != 1.0 else ""
            self.slower = (f"{rate_on:.1f} sheets a second with the card against {without:.1f} without it{corrected}, "
                           f"in two probes in a row")
            self._next = float("inf")
        elif self._failed:
            self._next = self._due = now + PROBE_CONFIRM
            self._why = f"{PROBE_CONFIRM:g} s after a probe that found the card slower"
        elif verdict == "faster with the card" and rate_on >= CLEARLY_FASTER * without:
            self._next = self._due = now + PROBE_LATER
            self._why = f"{PROBE_LATER / 60:g} min after a probe that found the card {CLEARLY_FASTER:g} times faster or more"
        else:
            self._next = self._due = now + PROBE_AGAIN
            self._why = f"{PROBE_AGAIN / 60:g} min after the last probe"


def processor_slots(processes: int) -> int:
    """Reader processes that may read whole sheets beside the card: all but a quarter (at least one), which stay free
    for the card's preparation, its checks and the guard's re-reads."""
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
    if not provider_available():
        return None, record  # plain onnxruntime: the processor, nothing to say
    from src.generic.hw_adapters import choose, list_adapters

    adapter, why = choose(list_adapters())
    if adapter is None:
        record.reason = why
        return None, record
    if pending < MIN_SHEETS:  # a re-read of a few sheets, a small batch: never waits for the card's start and checks
        record.reason = f"{pending} sheet{'s' if pending != 1 else ''}: the graphics card pays off from about {MIN_SHEETS} sheets"
        return None, record
    record.name = adapter.name
    return {"device_id": adapter.index, "luid": adapter.luid}, record


def start_card(setup: Dict[str, Any], record: DeviceRecord, *, prepare, read_groups, on_change, audit=None,
               processes=None, link_factory=None) -> Optional[CardReader]:
    """The card reader, started and checked (None, with ``record`` saying why, when it cannot read)."""
    from src.generic import handwriting_local as hl

    vocab = hl.vocabulary()
    cols = hl.card_columns(vocab)
    tables = charset_tables(cols, {charset: hl._charset_table(vocab, charset) for charset in hl.CHARSETS})
    checker = (lambda packed, widths, rows: audit(packed, widths, rows, cols)) if audit is not None else None
    card = CardReader(setup={**setup, "cols": cols, "classes": len(vocab)}, tables=tables, prepare=prepare,
                      read_groups=read_groups, assemble=hl.assemble_rows, decode=hl.decode_merged,
                      near=hl.near_decision, record=record, on_change=on_change, audit=checker, processes=processes,
                      link_factory=link_factory or ProcessLink)
    return card if card.start() else None


def prepare_in_worker(crops, charsets, scales, quiet, skip=None):
    """A reader process: a sheet made ready for the card (everything but the recogniser). ``skip``: crops the model
    does not read (ADR-061)."""
    from src.generic.handwriting_local import analyse_crops

    return analyse_crops(crops, charsets, scales, quiet, eager_empty=True, skip=skip)


def read_groups_in_worker(lines, groups, charsets):
    """A reader process: production batches read on the processor, exactly as production reads them."""
    from src.engine.template_documents import registered_codec
    from src.generic import handwriting as hw

    if hw._LOCAL_READER is None:
        hw._local_init(registered_codec())
    return hw._LOCAL_READER.read_groups(lines, groups, charsets)


def audit_in_worker(packed, widths, rows, cols):
    """A reader process: the processor's columns for the very batch the card read (the official model, the same
    input), and the time it took (the record's auditSeconds)."""
    from src.engine.template_documents import registered_codec
    from src.generic import handwriting as hw

    if hw._LOCAL_READER is None:
        hw._local_init(registered_codec())
    reader = hw._LOCAL_READER
    x = build_batch(packed, widths, rows)
    start = time.perf_counter()
    probs = reader.session.run(None, {reader.input_name: x})[0]
    seconds = time.perf_counter() - start
    return np.ascontiguousarray(probs[: len(widths)][:, :, np.asarray(cols, np.int64)]), seconds


def charset_tables(cols: Sequence[int], tables: Dict[str, Tuple[np.ndarray, np.ndarray, List[str]]]) -> Dict[str, Any]:
    """``{charset: (positions in the card's columns, group starts, table)}`` from the reader's charset tables."""
    where = {int(c): k for k, c in enumerate(cols)}
    out = {}
    for charset, table in tables.items():
        idx, grp, _outputs = table
        out[charset] = (np.asarray([where[int(i)] for i in idx], np.int64), np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]]), table)
    return out
