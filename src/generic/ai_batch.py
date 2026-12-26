"""Google batch (half price): the handwriting boxes set to AI of every sheet, read by Gemini's Batch API.

Owner, 9 November 2026: "I really liked the Google's batch idea, it cuts the cost in half"; scan several
batches and wait on the Results screen for AI's answers. Choices he made that evening:

* every sheet sends every value of its boxes set to AI (only those boxes: a box set to Offline sends
  only its flagged values, as the unsure pass does; ``handwriting_plan.batch_columns``);
* a mobile number the offline reader was sure of that AI reads as another number keeps AI's reading,
  flagged with the offline reading (``handwriting.merge_ai_answer``);
* the result files are written when AI's answers are in (the agent, ``agent/ai_batches.py``);
* a sheet Google could not answer, and every sheet of a batch that failed or expired, is read at
  once with an ordinary request, at full price (``realtime_answers``).

This module holds what works on files: packing the requests (``prepare_batch``, run by the worker
as ``main.py --handwritingOnly --hwEngine ai-batch``), reading Google's answer file
(``read_answer_file``), reading failed sheets with ordinary requests (``realtime_answers``) and
laying the answers over the run's offline readings (``merge_answers``). Talking to Google is
``gemini_batch``; waiting, checking every two minutes and the order of the steps are the agent's.

Lessons from ZODO (its Provider Batch, read 9 November 2026), built in here: answers are matched by
key, never by order; a duplicate key keeps the first good answer; every request is checked for size
and a large batch is split into parts; the request files live in the run's own record folder (not a
temporary folder another run may clear); usage is counted on every answer line, failed ones too.

Files, in ``<results>/.crator/ai-batch/<id>/``::

    manifest.json         what was asked of each sheet (key -> path, scan fingerprint, values asked,
                          values flagged offline, JSON key -> value name), the parts, the model
    part-001.jsonl        the requests, one line a sheet: {"key": "s12", "request": {...}}
    part-001.answers.jsonl  Google's answer file, downloaded
"""

from __future__ import annotations

import copy
import json
import logging
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import datetime, timezone
from itertools import islice
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from src.generic.packed_parts import PackedParts, digest, part_name
from src.generic.sheet_files import SCAN_NOT_AVAILABLE, every_batch_kept, locations

log = logging.getLogger(__name__)

BATCH_FOLDER = "ai-batch"  # in a run's record folder (.crator)
MANIFEST_FILE = "manifest.json"
# A part is one Google batch job. One upload to Google runs at about 120 KB/s from the owner's PC while
# four at once reach about 400 KB/s (measured 9 November 2026: 1,000 sheets, 50 MB, took 6.5 minutes as
# one file), so a batch is cut into parts of at most 250 sheets (about 12 MB) that upload side by side.
# Google takes files of up to 2 GB, at most 100 batches at once and, on the lowest paid tier, 10 million
# tokens waiting per model (about 6,500 of the owner's sheets): a part always fits on its own.
# CRATOR_AI_BATCH_PART_SHEETS changes the size (support and tests).
PART_SHEETS = 250
PART_BYTES = 100 * 1024 * 1024
# A request larger than this is not sent in a batch (Google's own limit for one request is 20 MB):
# the sheet keeps its offline reading and is listed as not sent.
REQUEST_BYTES = 18 * 1024 * 1024
# US dollars per million tokens (Google's price page, 9 November 2026): a batch costs half.
PRICES = {"gemini-3.1-flash-lite": {"in": 0.25, "out": 1.50}}
BATCH_DISCOUNT = 0.5
# Rupees for a dollar in the costs the screens show (web/src/lib/aiBatch.ts INR_PER_USD: keep them equal). Google's bill
# in rupees ran about 5% higher (about Rs 99 a dollar on 8 December 2026): an estimate before a paid send is rounded up
# and said "about" (``about_rupees``, ADR-071).
INR_PER_USD = 94
# One request's tokens, for the estimate shown before a paid send (ADR-071): the office PC's Google batch of 8 December
# 2026 (90,780 sheets of the owner's contact box, 1,545 tokens in and 77 out a request), rounded up.
REQUEST_TOKENS = {"in": 1600, "out": 80}
# A batch that reads only some sheets (ADR-071: the sheets a finished batch could not read): their numbers, written in the
# batch's folder before it is packed: {"boxes": [sheet numbers], "windows": [sheet numbers]}.
ONLY_FILE = "only.json"


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat()


def batch_root(results_dir: Path) -> Path:
    from src.generic.runstore import run_dir

    return run_dir(Path(results_dir)) / BATCH_FOLDER


def sheet_key(sheet: Dict[str, Any]) -> str:
    """A sheet's key in a batch: its number in the run ("s12")."""
    return f"s{int(sheet['i'])}"


def answers_name(number: int) -> str:
    return f"part-{number:03d}.answers.jsonl"


def now_name(number: int) -> str:
    """The answers of a part's sheets read now (full price), saved as each arrives (earlier agents)."""
    return f"part-{number:03d}.now.jsonl"


# The answers of the sheets read now (full price), all parts together, saved as each arrives.
NOW_FILE = "now.jsonl"


def part_counts(merged: Dict[str, Any], keys: Iterable[str]) -> Dict[str, int]:
    """A part's share of ``merge_answers``' counts: sheets merged, values resolved, sheets skipped."""
    by_key = merged.get("byKey") or {}
    counts: Dict[str, Any] = {"sheets": 0, "values": 0, "skipped": 0}
    keys = list(keys)
    marked = set(merged.get("markedKeys") or [])
    if marked & set(keys) or any(str(key).endswith("c") and key in by_key for key in keys):
        counts["marked"] = len(marked & set(keys))  # a part of correction windows (ADR-066): AI said "marked"
        # ... the sheets whose values are asked next (ADR-068, ``pack_values``)
        counts["markedKeys"] = sorted(marked & set(keys))
    if any(str(key).endswith("v") and key in by_key for key in keys):  # a part of values requests (ADR-068)
        counts["none"] = len(set(merged.get("valuesNoneKeys") or []) & set(keys))  # none of the five corrected
        counts["unclear"] = len(set(merged.get("valuesUnclearKeys") or []) & set(keys))  # a detail not read for sure
    for key in keys:
        if key not in by_key:
            continue
        if by_key[key] < 0:
            counts["skipped"] += 1
        else:
            counts["sheets"] += 1
            counts["values"] += by_key[key]
    return counts


def replace_file(temp: Path, target: Path, attempts: Optional[int] = None) -> None:
    """Replace ``target`` with ``temp``. Windows refuses while another thread or program has ``target``
    open for reading at that instant (the Results screen reads the readings every few seconds while a batch
    runs): tried again (``patient_io``: about 9.5 s, about 1.4 s while holding a lock a screen needs; ``attempts``:
    that many tries instead); the temporary file is removed if it never works."""
    if attempts is None:
        from src.generic.patient_io import replace_patiently

        try:
            replace_patiently(temp, target)
        except PermissionError:
            Path(temp).unlink(missing_ok=True)
            raise
        return
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                Path(temp).unlink(missing_ok=True)
                raise
            time.sleep(0.05 * (attempt + 1))


def write_json(path: Path, payload: Any, durable: bool = False) -> None:
    """Write ``payload`` as JSON atomically (a temporary file of its own, then a replace). ``durable``: also after a power
    cut the file is the old one or the new one, never empty (flushed to the disk before it gets its name)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    with temp.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False, indent=1))
        if durable:
            handle.flush()
            os.fsync(handle.fileno())
    replace_file(temp, path)


def read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def cost_usd(model: str, tokens_in: int, tokens_out: int, batch: bool) -> float:
    price = PRICES.get(model) or PRICES["gemini-3.1-flash-lite"]
    total = (tokens_in * price["in"] + tokens_out * price["out"]) / 1_000_000
    return total * (BATCH_DISCOUNT if batch else 1.0)


def estimate_usd(requests: int, batch: bool, model: str = "") -> float:
    """About what ``requests`` AI requests cost (``REQUEST_TOKENS`` each), in a Google batch (half price) or at once."""
    count = max(0, int(requests))
    return cost_usd(model, count * REQUEST_TOKENS["in"], count * REQUEST_TOKENS["out"], batch)


def about_rupees(usd: float) -> int:
    """The rupees of a screen's "about Rs X" before a paid send: rounded UP to two significant figures (2,625 -> 2,700,
    47.3 -> 48), at least 1 (ADR-071: Google's bill in rupees runs a little higher than ``INR_PER_USD``)."""
    import math

    rupees = max(0.0, float(usd)) * INR_PER_USD
    if rupees <= 1:
        return 1
    step = 10 ** max(0, len(str(int(rupees))) - 2)
    return int(math.ceil(rupees / step - 1e-9) * step)


def spent_rupees(usd: float) -> int:
    """The rupees of a cost AI's answers already had (measured: rounded, not up)."""
    return int(round(max(0.0, float(usd)) * INR_PER_USD))


def read_only(batch_dir: Path) -> Optional[Dict[str, set]]:
    """The sheets a batch reads when it reads only some (``ONLY_FILE``): {"boxes": set, "windows": set}, or None (all)."""
    data = read_json(Path(batch_dir) / ONLY_FILE)
    if data is None:
        return None
    return {kind: {int(item) for item in data.get(kind) or []} for kind in ("boxes", "windows")}


def bounded_results(executor: ThreadPoolExecutor, work: Callable[[Any], Any], items: Iterable[Any], at_once: int) -> Iterator[Any]:
    """``work(item)`` of every item, each as it is done (as ``as_completed`` gives them), with at most ``at_once`` items
    handed over and not taken yet (ADR-074). Handing over all of them first kept every result until the last one was in:
    a packed request is about 50 KB, 14 GB at 2.8 lakh sheets. ``items`` may be a generator: it is asked for the next
    item only when there is room for it."""
    items = iter(items)
    waiting = {executor.submit(work, item) for item in islice(items, max(1, at_once))}
    while waiting:
        done, waiting = wait(waiting, return_when=FIRST_COMPLETED)
        while done:
            result = done.pop().result()
            waiting.update(executor.submit(work, item) for item in islice(items, 1))
            yield result


# --------------------------------------------------------------------------- packing (the worker)

# Sheets handed over to the packing threads and not written yet, for each thread: enough that no thread waits for the
# one that writes.
PACK_AHEAD = 4
# The byte of the batch folder's own lock file (``batch_lock.hold``) a packing holds until it ends. Nothing else is asked
# for while it is held.
PACK_AT = 0x7FFFFFB0


# Before the first sheet is packed the scans of this many sheets, spread through the batch, are looked for, and again after
# this many sheets in a row had no scan (then twice as many, and so on). When most of them are not where they should be,
# the packing stops and says where it looked (``ScansMissing``); a batch of fewer than ``SCANS_FEW`` is packed without
# the look, as before.
SCANS_LOOKED_AT = 200
SCANS_FEW = 20


# What Windows says of a file whose drive or network folder is not there at the moment (never of a file that is not there:
# 2 and 3): not ready, no such computer or share, the connection was lost, timed out or refused, no network, no sign-in.
OUT_OF_REACH = {21, 51, 53, 54, 55, 58, 59, 64, 65, 67, 71, 121, 1167, 1203, 1219, 1222, 1225, 1231, 1232, 1233, 1236, 1256, 1311, 1326}
# How long a packing waits for such a drive before it stops with words, looking again after each pause (the last repeated).
REACH_FOR = 60.0
REACH_PAUSES = (1.0, 3.0, 10.0)


class ScansMissing(RuntimeError):
    """The scans of the batch are not where they should be (a folder was moved or renamed), or cannot be reached (a drive
    or a network folder is not connected)."""


class _Scans:
    """The batch's scans where they are now (``Locations``), for the packing, which tells two things apart: a scan that is
    not there (None: its sheet is left out, as before) and one that cannot be reached at the moment, on a network folder
    or a drive that is away. The second is waited for (``REACH_FOR``) and then ends the packing with words
    (``ScansMissing``): its sheets are never left out, and what is packed is kept (ADR-074). Links are followed: the scan
    is the file a link leads to."""

    def __init__(self, where: Any, tell: Callable[[str], None]) -> None:
        self.where, self.tell = where, tell

    def place(self, sheet: Dict[str, Any]) -> Path:
        """Where the sheet's scan should be."""
        moved = self.where.moved_to(sheet) if self.where.moved_away(sheet["path"]) else None
        return moved or Path(str(sheet["path"]))

    def out_of_reach(self, sheet: Dict[str, Any]) -> Optional[str]:
        """What Windows says when the scan's place cannot be reached; "" when a file is there after all; None when it is
        simply not there."""
        try:
            os.stat(self.place(sheet))
            return ""
        except (OSError, ValueError) as error:
            if getattr(error, "winerror", None) in OUT_OF_REACH:
                return str(getattr(error, "strerror", "") or error)
        return None

    def find(self, sheet: Dict[str, Any]) -> Optional[Tuple[Path, str]]:
        until, pauses, again, waited = time.monotonic() + REACH_FOR, list(REACH_PAUSES), True, False
        while True:
            found = self.where.find(sheet)
            if found is not None:
                if waited:
                    self.tell("")  # not waiting any more
                return found
            said = self.out_of_reach(sheet)
            if said is None or (said == "" and not again):
                return None
            if said == "":  # a file is there: back since the look, or another file at the place (then not this sheet's)
                again = False
                continue
            folder = self.place(sheet).parent
            if time.monotonic() >= until:
                raise ScansMissing(f"The scans in {folder} cannot be reached ({said.rstrip('.')}). Connect that drive or network folder, "
                                   "then click Try again: what is packed already is kept.")
            self.tell(f"Waiting for the scans in {folder}: {said}")
            waited = True
            time.sleep(pauses.pop(0) if len(pauses) > 1 else pauses[0])

    def path(self, sheet: Dict[str, Any]) -> Path:
        found = self.find(sheet)
        return found[0] if found is not None else self.where.path(sheet)

    def picture(self, sheet: Dict[str, Any], scan: Path, flags: int) -> Any:
        """The scan's picture (``cv2.imread``'s, the same pixels), None when it cannot be opened. The file is read whole
        first: from one cut short, by a connection lost half way, OpenCV makes a page that is grey from there on, without
        an error, and that would be sent and paid for."""
        import cv2
        import numpy as np

        for _attempt in range(3):
            try:
                data = Path(scan).read_bytes()
            except OSError:
                found = self.find(sheet)  # moved between the look and the open, or out of reach: waited for, or the end
                if found is None:
                    return None
                scan = found[0]
                continue
            return cv2.imdecode(np.frombuffer(data, np.uint8), flags) if data else None
        return None


def _scans_there(where: Any, sheets: Sequence[Dict[str, Any]]) -> None:
    """Raise ``ScansMissing`` when more than half of the scans looked at (``SCANS_LOOKED_AT``) are not available. A packing
    whose scans had all left their folder went through 2.8 lakh sheets, about 2 a second, to pack none of them
    (26 December 2026, ADR-074). A few scans missing among many: packed without them, as before."""
    if len(sheets) < SCANS_FEW:
        return
    step = max(1.0, len(sheets) / SCANS_LOOKED_AT)
    sample = [sheets[int(number * step)] for number in range(min(len(sheets), SCANS_LOOKED_AT))]
    missing = [sheet for sheet in sample if where.find(sheet) is None]
    if len(missing) * 2 <= len(sample):
        return
    folders = [str(where.place(sheet).parent) for sheet in missing]
    try:
        folder = os.path.commonpath(folders)
    except ValueError:  # on more than one drive
        folder = folders[0]
    raise ScansMissing(f"The scans are not where they should be: {len(missing)} of {len(sample)} sheets looked at were not found. CRATOR looked in "
                       f"{folder}. Put the scans back there, or connect that drive, then click Try again: what is packed already is kept.")


def _out_of_memory(error: BaseException) -> bool:
    """Python's own, or OpenCV's (it raises its own error with this code): never a sheet's fault."""
    return isinstance(error, MemoryError) or getattr(error, "code", None) == -4


def _telling(every: float = 1.0) -> Callable[[str], None]:
    """Says what the packing does besides packing sheets, at most once every ``every`` seconds (the first at once):
    ``CRATOR_PACKING message=...`` in pack.log, which the agent shows as the batch's message (ADR-074)."""
    from src.generic.runner import emit

    last = [0.0]

    def tell(words: str) -> None:
        now = time.monotonic()
        if not words or not last[0] or now - last[0] >= every:
            last[0] = now
            emit(f"CRATOR_PACKING message={words}")

    return tell


def _sheets_to_pack(results_dir: Path, record_path: Optional[Path], zones: List[Dict[str, Any]], window: Optional[Dict[str, Any]],
                    only: Optional[Dict[str, set]], checks_only: bool, tell: Callable[[str], None]) -> Tuple[Dict[str, Any], List[Any], List[Any]]:
    """The run's summary, the sheets whose boxes are asked ``[(sheet, asked, flagged)]`` and the sheets whose correction
    window is (ADR-066), in run order. The record is read a sheet at a time (``overlay.iter_sheets``, equal to
    ``load_run``: ADR-056) and of each only what the packing needs is kept: its number, its paths, its scan's fingerprint
    and hash, and ``recorded``, how the run straightened it (``recorded_matrix``; none without ``record_path``). The whole
    record in memory was about 9 GB at 2.8 lakh sheets, and its matrices, read again, 5 GB more for a moment (ADR-074)."""
    from src.generic import ai_correction
    from src.generic.handwriting import recorded_matrices, recorded_matrix
    from src.generic.handwriting_plan import batch_columns, unsure_columns
    from src.generic.overlay import Layers, first_pass, iter_sheets
    from src.generic.runstore import path_key, run_dir

    layers = Layers(results_dir)
    total = int((layers.summary.get("counts") or {}).get("total") or 0)

    def looked(count: int) -> None:  # both passes over the record
        tell("Looking through the batch before packing: " + (f"{min(99, 50 * count // total)}%" if total else f"{count:,} sheets"))

    looked(0)
    across, first = first_pass(results_dir, layers, progress=looked)
    try:
        own_record = record_path is not None and os.path.samefile(record_path, run_dir(results_dir) / "sheets.jsonl")
    except OSError:
        own_record = False
    boxes: List[Tuple[Dict[str, Any], List[str], List[str]]] = []
    windows: List[Dict[str, Any]] = []
    for number, sheet in enumerate(iter_sheets(results_dir, layers=layers, checks=across), 1):
        looked(first + number)
        asked = batch_columns(sheet, zones) if not checks_only else set()
        if only is not None and asked and int(sheet["i"]) not in only["boxes"]:  # ADR-071: only what a finished batch could not read
            asked = set()
        check = window is not None and ai_correction.asked(sheet) and (only is None or int(sheet["i"]) in only["windows"])
        if not asked and not check:
            continue
        kept = {field: sheet[field] for field in ("i", "path", "rel", "scan", "sha256") if field in sheet}
        kept["recorded"] = recorded_matrix(sheet) if own_record else None
        if asked:
            boxes.append((kept, sorted(asked), sorted(unsure_columns(sheet, zones))))
        if check:
            windows.append(kept)
    if record_path is not None and not own_record:  # a record kept somewhere else: joined by the sheets' keys
        recorded = recorded_matrices(Path(record_path))
        for kept in [item[0] for item in boxes] + windows:
            kept["recorded"] = recorded.get(path_key(kept["path"]))
    return layers.summary, boxes, windows


def _recipe(run: str, template_path: Path, document: Dict[str, Any], resource_config: Optional[Path], zones: List[Dict[str, Any]],
            window: Optional[Dict[str, Any]], instructions: str) -> str:
    """A digest of everything every request of a packing shares: a packing cut short goes on only with the same one
    (``packed_parts``). The run, the version of CRATOR, the template with its pictures and the reading's settings, and a
    request of each kind made of a plain picture (the prompts, the answer form, the model's settings, the encoder)."""
    import numpy as np

    from agent.version import APP_VERSION
    from src.generic import ai_correction
    from src.generic.handwriting import GEMINI_MODEL, ZoneRequest, asked_zones
    from src.generic.handwriting_plan import zone_values

    picture = np.tile(np.arange(200, dtype=np.uint8), (60, 1))
    samples: List[Any] = []
    sheet_zones, _boxed = asked_zones(zones, [column for zone in zones for column in zone_values(zone)])
    if sheet_zones:
        samples.append(ZoneRequest(sheet_zones, instructions=instructions).request([picture] * len(sheet_zones)))
    if window is not None:
        samples.append(ai_correction.request(np.dstack([picture] * 3)))
    files = [Path(item) for item in Path(template_path).parent.iterdir()] + ([Path(resource_config)] if resource_config is not None else [])
    beside = sorted((path.name, digest(path.read_bytes())) for path in files if path.is_file())
    whole = [1, run, APP_VERSION, GEMINI_MODEL, document, beside, samples]
    return digest(json.dumps(whole, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8"))


def _made_from(entry: Dict[str, Any], recorded: Optional[Tuple[str, Any]]) -> str:
    """A digest of what one sheet's request is made from, besides the recipe: its entry (which sheet, the values asked, its
    scan's fingerprint now) and how the run straightened it."""
    data = json.dumps([entry, recorded[0] if recorded is not None else None], sort_keys=True).encode("utf-8")
    return digest(data + (recorded[1].tobytes() if recorded is not None else b""))


def prepare_batch(
    output_dir: Path,
    template_path: Path,
    document: Dict[str, Any],
    info_threads: int,
    resource_config: Optional[Path],
    record_path: Optional[Path],
    batch_dir: Path,
    demo_hashes: Optional[Dict[str, str]] = None,
    checks_only: bool = False,
) -> Dict[str, Any]:
    """Pack the requests of a Google batch for the processed run whose record folder is ``output_dir``.

    Every sheet with a value to ask (``batch_columns``) is cut as the unsure pass cuts it (the
    straightening the run recorded is reused for every unchanged scan) and becomes one request line;
    the manifest is written last, so a manifest means the parts are complete. Returns the manifest. Memory: what
    ``_sheets_to_pack`` keeps, the manifest, and ``PACK_AHEAD`` requests a thread, each let go once written (ADR-074).
    ``checks_only`` (ADR-068: a run that read its boxes with AI during the reading): only the correction windows.

    A packing of this batch that was cut short goes on (ADR-074): what it packed whole, and would be packed the same
    again, is kept (``packed_parts``). One packing of a batch at a time: another process's (a worker left behind by an
    agent that was killed) is waited for, then gone on from.
    """
    from src.generic import batch_lock

    from src.generic.runner import emit

    batch_dir = Path(batch_dir)
    batch_dir.mkdir(parents=True, exist_ok=True)
    tell = _telling()
    try:
        with every_batch_kept(), batch_lock.hold(batch_dir, PACK_AT, wait=float("inf"),
                                                 waiting=lambda: tell("Waiting for an earlier packing of this batch to end")):
            return _prepare_batch(Path(output_dir), Path(template_path), document, info_threads, resource_config, record_path, batch_dir,
                                  demo_hashes, checks_only, tell)
    except Exception as error:  # the agent shows it (Try again); the whole traceback follows in pack.log
        why = str(error) if isinstance(error, ScansMissing) else "The computer ran out of memory" if _out_of_memory(error) \
            else f"{type(error).__name__}: {error}"
        emit(f"CRATOR_PACKING error={' '.join(why.split())[:500]}")
        raise


def _prepare_batch(output_dir: Path, template_path: Path, document: Dict[str, Any], info_threads: int, resource_config: Optional[Path],
                   record_path: Optional[Path], batch_dir: Path, demo_hashes: Optional[Dict[str, str]], checks_only: bool,
                   tell: Callable[[str], None]) -> Dict[str, Any]:
    from src.generic import ai_correction
    from src.generic.correction import value_columns
    from src.generic.fields import email_columns, mobile_columns
    from src.generic.handwriting import GEMINI_MODEL, ai_instructions, snapshot_aligner
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.name_hint import hint_columns
    from src.generic.runner import emit
    from src.utils.ai_rate import ALIGN_THREADS, clamp_at_once

    (batch_dir / MANIFEST_FILE).unlink(missing_ok=True)  # first: a manifest means the parts are complete
    for stale in batch_dir.glob("part-*.answers.jsonl"):
        stale.unlink(missing_ok=True)
    meta = document.get("crator")
    zones = ai_unsure_zones(meta)
    instructions = ai_instructions(meta)
    window = ai_correction.ai_window(meta)  # ADR-066: the window of a sheet the finder sends goes to AI, a request of its own
    summary, selected, checks = _sheets_to_pack(output_dir.parent, record_path, zones, window, read_only(batch_dir), checks_only, tell)
    manifest: Dict[str, Any] = {
        "format": 1, "model": GEMINI_MODEL, "created": now_text(), "run": str(summary.get("created") or ""),
        "total": len(selected), "parts": [], "sheets": {}, "mobile": mobile_columns(meta), "notSent": 0,
    }
    if checks and value_columns(meta):
        # ADR-068: the sheets AI marks get a values request after their verdict (``pack_values``), for these columns.
        manifest["valueColumns"] = value_columns(meta)
    if checks_only:
        manifest["checksOnly"] = True
    if window is not None and not zones:
        manifest["windowsOnly"] = True  # ADR-070: a template with no box (the run panel and its words count windows)
    hints = hint_columns(meta)  # e-mail values another value may settle a letter of (ADR-062); kept only when set
    if hints:
        manifest["hints"] = hints
    manifest["email"] = email_columns(meta)  # AI's e-mail addresses are tidied when laid over (ADR-062)
    if checks:
        manifest["checks"] = len(checks)  # correction windows asked (ADR-066), in parts of their own
    try:
        part_sheets = max(1, int(os.environ.get("CRATOR_AI_BATCH_PART_SHEETS") or PART_SHEETS))
    except ValueError:
        part_sheets = PART_SHEETS
    where = _Scans(locations(output_dir.parent), tell)  # the scans where they are now (Processed_files after a move; ADR-057)
    scans = list({int(sheet["i"]): sheet for sheet in [item[0] for item in selected] + checks}.values())  # each sheet once
    tell("Looking for the scans before packing")
    _scans_there(where, scans)  # before anything packed earlier is looked at: it stays for the next try
    packed = PackedParts(batch_dir, _recipe(manifest["run"], template_path, document, resource_config, zones, window, instructions), part_sheets, PART_BYTES)
    aligner = snapshot_aligner(output_dir, template_path, document, resource_config) if selected or checks else None
    work = [_BoxRequests(selected, zones, instructions, aligner, where, demo_hashes)]
    if checks:  # in parts of their own after the contact box's
        work.append(_WindowRequests(checks, window, where, demo_hashes))
    workers = max(1, min(clamp_at_once(info_threads), ALIGN_THREADS))
    entries: Dict[str, Dict[str, Any]] = manifest["sheets"]
    failed = {requests.kind: 0 for requests in work}
    reasons: Dict[str, int] = {}  # why sheets were not packed: the first of each kind and the counts, in pack.log
    gone, look_at = 0, SCANS_LOOKED_AT  # sheets in a row whose scan is not available; the row at which all are looked at
    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crator-batch-pack") as executor:
            wanted: Dict[str, Tuple[str, Optional[str]]] = {}
            if demo_hashes is None:  # a demo's scans are proven by their bytes as each is packed: from the start
                for requests in work:
                    again = [item for item in requests.items if packed.recorded(requests.key(item))]
                    for number, (key, entry, _scan, made_from) in enumerate(bounded_results(executor, requests.look, again, PACK_AHEAD * workers), 1):
                        tell(f"Checking what was packed before: {number:,} of {len(again):,}")
                        if made_from:
                            entries[key], wanted[key] = entry, (made_from, requests.kind)
            packed.settle(wanted, tell)
            for key in wanted:
                if key in packed.kept:
                    entries[key]["part"] = packed.kept[key]
                else:
                    del entries[key]
            # The count is of sheets: one is packed when all its requests are (its boxes', its window's), so the bar
            # goes on while the windows are packed after the boxes, and starts from what an earlier packing left.
            left: Dict[int, int] = {}
            sheets = set()
            for requests in work:
                for item in requests.items:
                    number = int(requests.sheet(item)["i"])
                    sheets.add(number)
                    if requests.key(item) not in packed.kept:
                        left[number] = left.get(number, 0) + 1
            total = len(sheets)

            def told(status: str) -> None:
                emit(f"CRATOR_CONTACT_PROGRESS processed={total - len(left)} total={total} failed={sum(failed.values())} status={status}")

            tell("")  # the sheets are counted from here
            emit("CRATOR_STAGE status=extracting_contact_info message=Packing the sheets for Google")
            told("start")
            if not total:
                write_json(batch_dir / MANIFEST_FILE, manifest, durable=True)
                emit("CRATOR_STAGE status=complete message=Nothing to send to AI")
                return manifest
            for requests in work:
                rest = (item for item in requests.items if requests.key(item) not in packed.kept)
                for key, entry, line, made_from in bounded_results(executor, requests.build, rest, PACK_AHEAD * workers):
                    if line is None:
                        failed[requests.kind] += 1
                        reason = str(entry.get("error") or "")
                        reasons[reason] = reasons.get(reason, 0) + 1
                        if reasons[reason] == 1:
                            emit(f"CRATOR_PACKING notPacked={key} reason={reason}")
                        gone = gone + 1 if reason == SCAN_NOT_AVAILABLE[:200] else 0
                        if gone == look_at:  # a drive that went away, or one folder of many: then a longer row next time
                            _scans_there(where, scans)
                            look_at *= 2
                    else:
                        gone, look_at = 0, SCANS_LOOKED_AT
                        entry["part"] = packed.add(key, made_from, line, requests.kind)
                    entries[key] = entry
                    number = int(entry["i"])
                    left[number] -= 1
                    if not left[number]:
                        del left[number]
                    told("error" if line is None else "success")
    finally:
        packed.close()
        for reason, count in sorted(reasons.items()):
            emit(f"CRATOR_PACKING notPackedInAll={count} reason={reason}")
    manifest["parts"] = packed.parts
    manifest["notSent"] = failed[None]
    if checks:
        manifest["checksNotSent"] = failed[ai_correction.KIND]
    tell("Writing the list of the packed sheets")
    write_json(batch_dir / MANIFEST_FILE, manifest, durable=True)
    emit("CRATOR_STAGE status=complete message=Sheets packed for Google")
    return manifest


def _entry(sheet: Dict[str, Any], where: Any, **more: Any) -> Tuple[Dict[str, Any], Optional[Path]]:
    """A request's entry in the manifest, and its sheet's own picture now, never another file at its place (ADR-057).
    ``path`` stays where the sheet was read: its key."""
    found = where.find(sheet)
    entry = {"i": sheet["i"], "path": str(Path(str(sheet["path"]))), "rel": sheet.get("rel", ""), **more,
             "fingerprint": found[1] if found is not None else ""}
    if found is None:
        entry["error"] = SCAN_NOT_AVAILABLE[:200]
        return entry, None
    return entry, found[0]


def _unexpected(error: Exception) -> str:
    """The words of an error that was not foreseen, for the sheet's entry. Out of memory ends the packing instead: every
    sheet after it would be left out, and Try again goes on from what is packed; so do scans out of reach (``_Scans``)."""
    if _out_of_memory(error) or isinstance(error, ScansMissing):
        raise error
    return f"Unexpected failure while packing the sheet ({type(error).__name__})"


def _request_line(key: str, body: Dict[str, Any]) -> str:
    from src.generic.handwriting import HandwritingError

    line = json.dumps({"key": key, "request": body}, separators=(",", ":"), ensure_ascii=False)
    if len(line.encode("utf-8")) > REQUEST_BYTES:
        raise HandwritingError("The sheet's pictures are too large to send in a batch")
    return line


class _BoxRequests:
    """One request a sheet with a value to ask: its handwriting boxes. ``look`` says what a request would be made from
    (cheap: the scan is not opened), ``build`` makes it; both run in the packing's threads."""

    kind: Optional[str] = None  # the contact box's parts have none

    def __init__(self, items: List[Any], zones: List[Dict[str, Any]], instructions: str, aligner: Any, where: Any, demo_hashes: Optional[Dict[str, str]]) -> None:
        self.items, self.zones, self.instructions, self.aligner, self.where, self.demo_hashes = items, zones, instructions, aligner, where, demo_hashes
        self._plans: Dict[Tuple[str, ...], Any] = {}  # the values asked -> the zones cut, the request's plan, its boxed values

    @staticmethod
    def sheet(item: Any) -> Dict[str, Any]:
        return item[0]

    def key(self, item: Any) -> str:
        return sheet_key(item[0])

    def _plan(self, asked: List[str]) -> Any:
        from src.generic.handwriting import ZoneRequest, asked_zones

        found = self._plans.get(tuple(asked))
        if found is None:
            sheet_zones, boxed = asked_zones(self.zones, asked)
            found = self._plans[tuple(asked)] = (sheet_zones, ZoneRequest(sheet_zones, instructions=self.instructions), sorted(boxed))
        return found

    def look(self, item: Any, plan: bool = True) -> Tuple[str, Dict[str, Any], Optional[Path], str]:
        sheet, asked, flagged = item
        entry, scan = _entry(sheet, self.where, asked=asked, flagged=flagged)
        made_from = _made_from(entry, sheet["recorded"]) if scan is not None else ""
        if plan and made_from:
            entry.update(names=self._plan(asked)[1].key_to_name, boxed=self._plan(asked)[2])
        return self.key(item), entry, scan, made_from

    def build(self, item: Any) -> Tuple[str, Dict[str, Any], Optional[str], str]:
        from src.generic.handwriting import IMAGE_CHANGED, HandwritingError, _demo_image_matches

        key, entry, scan, made_from = self.look(item, plan=False)
        sheet = item[0]
        if scan is None:
            return key, entry, None, ""
        if self.demo_hashes is not None and not _demo_image_matches(Path(str(sheet["path"])), self.demo_hashes, scan):
            entry.update(error=IMAGE_CHANGED, imageChanged=True)
            return key, entry, None, ""
        try:
            sheet_zones, plan, boxed = self._plan(entry["asked"])
            saved = sheet["recorded"]
            if saved is not None and saved[0] == entry["fingerprint"]:
                import cv2

                image = self.where.picture(sheet, scan, cv2.IMREAD_GRAYSCALE)
                if image is None:
                    raise HandwritingError("Image could not be opened")
                crops = self.aligner.zone_crops(image, saved[1], sheet_zones)
            else:
                crops = self.aligner.crops(self.where.path(sheet), sheet_zones)
            line = _request_line(key, plan.request(crops))
            entry.update(names=plan.key_to_name, boxed=boxed)
            return key, entry, line, made_from
        except HandwritingError as exc:
            entry["error"] = str(exc)[:200]
        except Exception as exc:
            entry["error"] = _unexpected(exc)
        return key, entry, None, ""


class _WindowRequests:
    """The correction windows of the sheets the finder sent (ADR-066, ``ai_correction``): one request a sheet (key "s12c"),
    in parts of their own (``kind``: "correction") after the contact box's parts, which stay as they were. The window is
    cut from the scan in colour with the straightening the run recorded for that very scan; a sheet without it (its scan
    replaced since) is not sent and keeps the local check's Correction. ``look`` and ``build`` as ``_BoxRequests``'."""

    def __init__(self, items: List[Dict[str, Any]], window: Dict[str, Any], where: Any, demo_hashes: Optional[Dict[str, str]]) -> None:
        from src.generic import ai_correction

        self.items, self.window, self.where, self.demo_hashes = items, window, where, demo_hashes
        self.kind: Optional[str] = ai_correction.KIND

    @staticmethod
    def sheet(item: Dict[str, Any]) -> Dict[str, Any]:
        return item

    def key(self, item: Dict[str, Any]) -> str:
        from src.generic import ai_correction

        return ai_correction.request_key(sheet_key(item))

    def look(self, sheet: Dict[str, Any]) -> Tuple[str, Dict[str, Any], Optional[Path], str]:
        entry, scan = _entry(sheet, self.where, kind=self.kind)
        return self.key(sheet), entry, scan, _made_from(entry, sheet["recorded"]) if scan is not None else ""

    def build(self, sheet: Dict[str, Any]) -> Tuple[str, Dict[str, Any], Optional[str], str]:
        import cv2

        from src.generic import ai_correction
        from src.generic.handwriting import IMAGE_CHANGED, HandwritingError, _demo_image_matches

        key, entry, scan, made_from = self.look(sheet)
        if scan is None:
            return key, entry, None, ""
        if self.demo_hashes is not None and not _demo_image_matches(Path(str(sheet["path"])), self.demo_hashes, scan):
            entry["error"] = IMAGE_CHANGED  # the contact entry of the sheet marks it (mark_image_changed)
            return key, entry, None, ""
        saved = sheet["recorded"]
        if saved is None or saved[0] != entry["fingerprint"]:
            entry["error"] = "The straightening of this scan is not recorded: the local check's Correction stays"
            return key, entry, None, ""
        try:
            image = self.where.picture(sheet, scan, cv2.IMREAD_COLOR)
            if image is None:
                raise HandwritingError("Image could not be opened")
            return key, entry, _request_line(key, ai_correction.request(ai_correction.window_picture(image, saved[1], self.window))), made_from
        except HandwritingError as exc:
            entry["error"] = str(exc)[:200]
        except Exception as exc:
            entry["error"] = _unexpected(exc)
        return key, entry, None, ""


def pack_values(batch_dir: Path, manifest: Dict[str, Any], check_keys: Sequence[str], part_sheets: Optional[int] = None) -> List[Dict[str, Any]]:
    """The values requests (ADR-068) of the sheets whose window AI marked (``check_keys``: their verdict requests'
    keys, "s12c"): one request a sheet ("s12v"), made from its packed verdict request (``ai_correction.values_request_from``:
    the very same picture, never cut or encoded again), in new parts of their own (``kind``: "correction-values")
    appended to the manifest, which is written again (atomically). A sheet whose verdict request cannot be found, or
    whose values were packed before, is left out. Returns the new parts. Nothing when the batch asks for no values."""
    from src.generic import ai_correction

    if not manifest.get("valueColumns"):
        return []
    entries = manifest.setdefault("sheets", {})
    wanted = []
    for key in check_keys:
        values_key = ai_correction.values_key(key[: -len(ai_correction.KEY_END)])
        if values_key not in entries and (entries.get(key) or {}).get("kind") == ai_correction.KIND:
            wanted.append((key, values_key))
    if not wanted:
        return []
    bodies = request_bodies(batch_dir, manifest, [key for key, _values_key in wanted])
    if part_sheets is None:
        try:
            part_sheets = max(1, int(os.environ.get("CRATOR_AI_BATCH_PART_SHEETS") or PART_SHEETS))
        except ValueError:
            part_sheets = PART_SHEETS
    parts = manifest.setdefault("parts", [])
    new_parts: List[Dict[str, Any]] = []
    handle = None
    try:
        for key, values_key in wanted:
            body = bodies.get(key)
            if body is None:
                continue
            request = ai_correction.values_request_from(json.loads(body.decode("utf-8")))
            line = json.dumps({"key": values_key, "request": request}, separators=(",", ":"), ensure_ascii=False)
            size = len(line.encode("utf-8")) + 1
            current = new_parts[-1] if new_parts else None
            if current is None or current["sheets"] >= part_sheets or current["bytes"] + size > PART_BYTES:
                if handle is not None:
                    handle.close()
                number = len(parts) + 1
                current = {"part": number, "file": part_name(number), "sheets": 0, "bytes": 0, "kind": ai_correction.VALUES_KIND}
                parts.append(current)
                new_parts.append(current)
                handle = (Path(batch_dir) / current["file"]).open("w", encoding="utf-8", newline="\n")
            handle.write(line + "\n")
            current["sheets"] += 1
            current["bytes"] += size
            source = entries[key]
            entries[values_key] = {"i": source.get("i"), "path": source.get("path"), "rel": source.get("rel", ""),
                                   "kind": ai_correction.VALUES_KIND, "fingerprint": source.get("fingerprint", ""), "part": current["part"]}
    finally:
        if handle is not None:
            handle.close()
    manifest["values"] = int(manifest.get("values") or 0) + sum(part["sheets"] for part in new_parts)
    write_json(Path(batch_dir) / MANIFEST_FILE, manifest, durable=True)
    return new_parts


# --------------------------------------------------------------------------- Google's answers


def read_answer_file(path: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int]]:
    """Google's answer file of a batch: ``{key: {"envelope": response} | {"error": text}}`` and counts
    (``lines``, ``bad`` lines without a key or an answer, ``duplicates``). A duplicate key keeps the
    first good answer (ZODO let the last line win silently)."""
    answers: Dict[str, Dict[str, Any]] = {}
    counts = {"lines": 0, "bad": 0, "duplicates": 0}
    try:
        handle = Path(path).open("r", encoding="utf-8", errors="replace")
    except OSError:
        return answers, counts
    with handle:
        for raw in handle:
            raw = raw.strip()
            if not raw:
                continue
            counts["lines"] += 1
            try:
                line = json.loads(raw)
            except ValueError:
                counts["bad"] += 1
                continue
            entry = answer_entry(line)
            key = entry_key(line)
            if entry is None or not key:
                counts["bad"] += 1
                continue
            if key in answers:
                counts["duplicates"] += 1
                if "error" in answers[key] and "envelope" in entry:
                    answers[key] = entry
                continue
            answers[key] = entry
    return answers, counts


def entry_key(line: Any) -> str:
    """The key of an answer line: ``key`` (a file batch), or ``metadata.key`` (inlined answers)."""
    if not isinstance(line, dict):
        return ""
    key = line.get("key")
    metadata = line.get("metadata")
    if not key and isinstance(metadata, dict):
        key = metadata.get("key")
    return str(key or "").strip()


def answer_entry(line: Any) -> Optional[Dict[str, Any]]:
    """One answer line (or inlined response) as ``{"envelope": ...}`` or ``{"error": ...}``; None when it holds neither."""
    if not isinstance(line, dict):
        return None

    def failure(error: Any) -> Optional[Dict[str, Any]]:
        if isinstance(error, dict) and (error.get("message") or error.get("code")):
            code = error.get("code")
            message = str(error.get("message") or "").strip()
            return {"error": f"Google could not answer this sheet{f' ({code})' if code else ''}{': ' + message[:160] if message else ''}"}
        if isinstance(error, str) and error.strip():
            return {"error": f"Google could not answer this sheet: {error.strip()[:160]}"}
        return None

    found = failure(line.get("error"))
    if found:
        return found
    response = line.get("response")
    if isinstance(response, dict):
        return {"envelope": response}
    status = line.get("status")
    return failure(status) if isinstance(status, dict) else None


def write_inlined_answers(job: Dict[str, Any], path: Path) -> int:
    """A finished batch that returned its answers inside the job (``inlinedResponses``) instead of a
    file: they are written as an answer file. Returns how many."""
    from src.generic.gemini_batch import inlined_responses

    items = inlined_responses(job)
    temp = Path(path).with_suffix(".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for item in items:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    replace_file(temp, Path(path))
    return len(items)


def parse_answers(
    manifest: Dict[str, Any], keys: Iterable[str], answers: Dict[str, Dict[str, Any]],
) -> Tuple[Dict[str, Tuple[Dict[str, str], List[str]]], Dict[str, str], Dict[str, int]]:
    """For ``keys`` of the batch: the answers read (``{key: (values, unsure)}``), the keys not answered
    with why (``{key: text}``: no line, an error line, an answer with no or unreadable JSON) and the
    tokens of every answer line (``in``, ``out``)."""
    from src.generic.handwriting import HandwritingError, answer_usage, answer_values

    read: Dict[str, Tuple[Dict[str, str], List[str]]] = {}
    missing: Dict[str, str] = {}
    tokens = {"in": 0, "out": 0}
    for key in keys:
        entry = (manifest.get("sheets") or {}).get(key) or {}
        answer = answers.get(key)
        if answer is None:
            missing[key] = "Google's answers had no line for this sheet"
            continue
        if "error" in answer:
            missing[key] = str(answer["error"])
            continue
        usage = answer_usage(answer["envelope"])
        tokens["in"] += usage["in"]
        tokens["out"] += usage["out"]
        try:
            if entry.get("kind") == "correction":  # a correction window's verdict (ADR-066, ai_correction.KIND)
                from src.generic.ai_correction import parse

                read[key] = (parse(answer["envelope"]), [])
                continue
            if entry.get("kind") == "correction-values":  # its corrected values (ADR-068, ai_correction.VALUES_KIND)
                from src.generic.ai_correction import parse_values

                read[key] = (parse_values(answer["envelope"]), [])
                continue
            read[key] = answer_values(answer["envelope"], dict(entry.get("names") or {}))
        except HandwritingError as exc:
            missing[key] = str(exc)
    return read, missing, tokens


def part_keys(manifest: Dict[str, Any], number: int) -> List[str]:
    return [key for key, entry in (manifest.get("sheets") or {}).items() if entry.get("part") == number]


def request_bodies(batch_dir: Path, manifest: Dict[str, Any], keys: Iterable[str]) -> Dict[str, bytes]:
    """The request bodies of ``keys``, read back from the part files (one pass over each file)."""
    wanted = set(keys)
    found: Dict[str, bytes] = {}
    numbers = sorted({int((manifest.get("sheets") or {}).get(key, {}).get("part") or 0) for key in wanted} - {0})
    for number in numbers:
        path = Path(batch_dir) / part_name(number)
        try:
            handle = path.open("r", encoding="utf-8")
        except OSError:
            continue
        with handle:
            for raw in handle:
                if '"key":"' not in raw[:40]:
                    continue
                key = raw[8:raw.index('"', 8)] if raw.startswith('{"key":"') else ""
                if key not in wanted or key in found:
                    continue
                try:
                    line = json.loads(raw)
                except ValueError:
                    continue
                found[key] = json.dumps(line["request"], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return found


def realtime_answers(
    api_key: str,
    batch_dir: Path,
    manifest: Dict[str, Any],
    keys: Sequence[str],
    workers: int,
    stop: Optional[threading.Event] = None,
    progress: Optional[Callable[[int, int], None]] = None,
    answers_path: Optional[Path] = None,
) -> Dict[str, Dict[str, Any]]:
    """Read ``keys`` with ordinary requests now (full price): the same request each sheet had in the
    batch. Returns answer entries as ``read_answer_file`` does (an error entry when a request failed,
    or when ``stop`` was set before it was sent). ``answers_path``: each answer is appended there as it
    arrives, and a sheet already answered there (a reading stopped part-way) is not read again."""
    from src.generic.handwriting import HandwritingError, end_partial_line, post_generate

    answers: Dict[str, Dict[str, Any]] = {}
    if answers_path is not None:
        earlier, _counts = read_answer_file(Path(answers_path))
        asked = set(keys)
        answers.update({key: entry for key, entry in earlier.items() if key in asked})
    keys = [key for key in keys if key not in answers]
    model = str(manifest.get("model") or "")
    done = 0
    lock = threading.Lock()
    saved = None
    if answers_path is not None:
        Path(answers_path).touch()
        end_partial_line(Path(answers_path))
        saved = Path(answers_path).open("a", encoding="utf-8", newline="\n")

    def requests() -> Iterator[Tuple[str, Optional[bytes]]]:
        """The keys in order, each with its request body (None: not found; empty: stopped, not looked for), read from the
        part files ``PART_SHEETS`` at a time: a batch Google refused whole is 14 GB of them at 2.8 lakh sheets (ADR-074)."""
        for start in range(0, len(keys), PART_SHEETS):
            some = keys[start : start + PART_SHEETS]
            stopping = stop is not None and stop.is_set()
            bodies = {} if stopping else request_bodies(batch_dir, manifest, some)
            for key in some:
                yield key, b"" if stopping else bodies.get(key)

    def one(item: Tuple[str, Optional[bytes]]) -> Tuple[str, Dict[str, Any]]:
        key, body = item
        if body == b"" or (stop is not None and stop.is_set()):
            return key, {"error": "Stopped before this sheet was read"}
        if body is None:
            return key, {"error": "The request of this sheet was not found"}
        try:
            return key, {"envelope": json.loads(post_generate(api_key, model, body).decode("utf-8"))}
        except HandwritingError as exc:
            return key, {"error": str(exc)}
        except (UnicodeDecodeError, ValueError):
            return key, {"error": "The AI reader returned an unreadable answer"}

    try:
        with ThreadPoolExecutor(max_workers=max(1, int(workers)), thread_name_prefix="crator-batch-now") as executor:
            for key, entry in bounded_results(executor, one, requests(), 2 * max(1, int(workers))):
                with lock:
                    answers[key] = entry
                    stopped = entry.get("error") == "Stopped before this sheet was read"
                    if saved is not None and not stopped:
                        line = {"key": key, "response": entry["envelope"]} if "envelope" in entry else {"key": key, "error": {"message": entry["error"]}}
                        saved.write(json.dumps(line, ensure_ascii=False) + "\n")
                        saved.flush()
                    done += 1
                    if progress is not None:
                        progress(done, len(keys))
    finally:
        if saved is not None:
            saved.close()
    return answers


# --------------------------------------------------------------------------- merging


def _row_stream(path: Path):
    """``handwriting.read_rows`` a row at a time (the same rows: lines as ``str.splitlines`` cuts them, half-written ones
    left out), without the file's rows held together."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
    except FileNotFoundError:
        return
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(row, dict) and row.get("path"):
            yield row


def _sheet_states(results_dir: Path, wanted: set, whole_record: bool = False, key_of: Optional[Callable[[Any], str]] = None) -> Dict[str, Dict[str, Any]]:
    """The wanted sheets (by ``path_key``) as Results shows them now: verified, status, corrected columns. Streamed one
    sheet at a time (``overlay.iter_sheets``, equal to ``load_run``) so a batch of 1 lakh sheets is never held in the
    agent (ADR-056 stage 2); ``whole_record``: through ``load_run``, as before (the tests' oracle). ``key_of``: the
    merge's ``handwriting.SheetKeys`` (``path_key``, each path once)."""
    from src.generic.runstore import load_run, path_key

    key_of = key_of or path_key
    if whole_record:
        sheets: Any = load_run(Path(results_dir))[1]
    else:
        from src.generic.overlay import iter_sheets

        sheets = iter_sheets(Path(results_dir))
    current: Dict[str, Dict[str, Any]] = {}
    for sheet in sheets:
        key = key_of(sheet.get("path"))
        if key in wanted:  # a later sheet of the same place wins, as before
            # With what the scan resolver needs to prove the scan is the sheet's own (its path, recorded fingerprint,
            # place in the batch and bytes' hash: sheet_files.Locations.find, ADR-057 review F1).
            current[key] = {"verified": sheet.get("verified"), "status": sheet.get("status"), "edited": list(sheet.get("edited") or []),
                            **{field: sheet[field] for field in ("path", "scan", "rel", "sha256") if field in sheet}}
    return current


@every_batch_kept()  # a scan that is gone or changed asks the other batches' moves: each is read once a merge (ADR-074)
def merge_answers(results_dir: Path, manifest: Dict[str, Any], read: Dict[str, Tuple[Dict[str, str], List[str]]],
                  whole_record: bool = False) -> Dict[str, int]:
    """Lay AI's answers over the run's offline readings (``handwriting.jsonl``), as the unsure pass does
    (``handwriting.merge_ai_answer``), with what changed since the sheets were packed: a value
    corrected meanwhile is not replaced, a sheet verified (or that became an error) meanwhile and a
    scan replaced since are left as they are. Returns counts: ``sheets`` merged, ``values`` resolved,
    ``skipped`` (verified, changed or gone from the batch), ``scanAway`` (merged, among the others, while the sheet's scan
    could not be found or reached; only when there are any), and ``byKey`` (values resolved for each key, -1 when skipped;
    ``part_counts`` gives a part's share)."""
    from src.generic.ai_boxed import BoxedAiField
    from src.generic.handwriting import CHECKPOINT_FILE, FINAL_FILE, SheetKeys, end_partial_line, merge_ai_answer
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.runner import scan_fingerprint
    from src.generic.runstore import load_template_meta, run_dir

    path_key = SheetKeys()  # ``runstore.path_key``, each path resolved once: it was half of a merge's time (ADR-074)
    record = run_dir(Path(results_dir))
    final_path = record / FINAL_FILE
    wanted = {path_key(entry.get("path")) for key in read for entry in [(manifest.get("sheets") or {}).get(key)] if entry}
    # Only the answered sheets' rows are kept (the file is copied with them replaced below, a row at a time; ADR-056).
    by_path: Dict[str, Dict[str, Any]] = {}
    present: set = set()
    for row in _row_stream(final_path):
        key = path_key(row.get("path"))
        present.add(key)
        if key in wanted:
            by_path[key] = row
    current = _sheet_states(Path(results_dir), wanted, whole_record, path_key)
    try:
        meta = load_template_meta(Path(results_dir))[1]
    except (FileNotFoundError, ValueError):  # not readable just now is raised: paid answers are never laid as blanks
        meta = None
    zones = {str(zone.get("name")): zone for zone in ai_unsure_zones(meta) if zone.get("kind") == "icr"}
    mobile = list(manifest.get("mobile") or [])
    from src.generic.fields import email_columns

    # A batch packed before ADR-062 has no "email": its template's own e-mail values.
    emails = list(manifest["email"]) if isinstance(manifest.get("email"), list) else email_columns(meta)
    counts: Dict[str, Any] = {"sheets": 0, "values": 0, "skipped": 0, "byKey": {}}
    updates: Dict[str, Dict[str, Any]] = {}

    # A scan moved to Processed_files since it was packed is the same scan: its answers are kept (they were thrown
    # away when only the old place was looked at; ADR-057).
    where = locations(Path(results_dir))
    scans = _Scans(where, lambda words: None)
    away: Dict[str, float] = {}  # a folder out of reach: until when its scans are not looked for (a look can take Windows seconds)
    for key, (values, uncertain) in read.items():
        entry = (manifest.get("sheets") or {}).get(key)
        if not entry:
            continue
        pk = path_key(entry.get("path"))
        sheet = current.get(pk)
        if sheet is None or sheet.get("verified") or sheet.get("status") == "error":
            counts["skipped"] += 1
            counts["byKey"][key] = -1
            continue
        if away and time.monotonic() < away.get(str(scans.place(sheet).parent), 0.0):
            there = ""
        else:
            there = where.fingerprint(sheet)
            if not there and scans.out_of_reach(sheet):
                away[str(scans.place(sheet).parent)] = time.monotonic() + REACH_FOR
        if there != entry.get("fingerprint"):
            # No scan to be found or reached (moved away, a network folder that is not connected) is not another scan: the
            # answer belongs to the reading while the sheet's own row still has the scan that was packed. It was thrown
            # away, and paid for (ADR-074). Another scan there now, or a row read again since: left out, as before.
            if there or not sheet.get("scan") or sheet["scan"] != entry.get("fingerprint"):
                counts["skipped"] += 1
                counts["byKey"][key] = -1
                continue
            counts["scanAway"] = counts.get("scanAway", 0) + 1
        if entry.get("kind") == "correction":  # a correction window's verdict (ADR-066): kept on the sheet's row
            from src.generic.ai_correction import lay_over

            row = copy.deepcopy(updates.get(pk) or by_path.get(pk) or {"path": entry["path"], "rel": entry.get("rel", ""), "values": {},
                                                                     "uncertain": [], "crossed": [], "error": ""})
            lay_over(row, values)
            updates[pk] = row
            counts["checks"] = counts.get("checks", 0) + 1
            counts["byKey"][key] = 1
            if values.get("state") == "marked":
                counts.setdefault("markedKeys", []).append(key)
            continue
        if entry.get("kind") == "correction-values":  # its corrected values (ADR-068): beside AI's verdict on the row
            from src.generic.ai_correction import lay_values

            base = updates.get(pk) or by_path.get(pk)
            row = copy.deepcopy(base) if base is not None else None
            if row is None or not lay_values(row, values):  # no verdict "marked" there (any more): the values never go in
                counts["skipped"] += 1
                counts["byKey"][key] = -1
                continue
            updates[pk] = row
            counts["valueSheets"] = counts.get("valueSheets", 0) + 1
            counts["byKey"][key] = 1
            if not values.get("found"):
                counts.setdefault("valuesNoneKeys", []).append(key)
            if row["aiCorrection"].get("unclear"):  # as laid (the verdict's own details too)
                counts.setdefault("valuesUnclearKeys", []).append(key)
            continue
        edited = set(sheet.get("edited") or [])
        asked = [column for column in entry.get("asked") or [] if column not in edited]
        values = dict(values)
        boxed = [column for column in entry.get("boxed") or [] if column in asked]
        for column in boxed:
            zone = zones.get(column)
            values[column] = BoxedAiField.from_zone(zone).normalize(values.get(column)) if zone else ""
        base = updates.get(pk) or by_path.get(pk) or {"path": entry["path"], "rel": entry.get("rel", ""), "values": {}, "uncertain": [], "crossed": [], "error": ""}
        row = copy.deepcopy(base)
        resolved = merge_ai_answer(row, values, uncertain, asked, set(entry.get("flagged") or []), boxed, mobile, manifest.get("hints"), emails)
        updates[pk] = row
        counts["sheets"] += 1
        counts["values"] += len(resolved)
        counts["byKey"][key] = len(resolved)
    if counts.get("scanAway"):
        log.info("%d of %d answers of the AI batch were laid over sheets whose scan is not found or not reached just now (%s)",
                 counts["scanAway"], len(read), results_dir)
    if not updates:
        return counts
    temp = final_path.with_name(f"{final_path.name}.{os.getpid()}.batch.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in _row_stream(final_path):
            handle.write(json.dumps(updates.get(path_key(row.get("path")), row), ensure_ascii=False) + "\n")
        for key, row in updates.items():
            if key not in present:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    replace_file(temp, final_path)
    # A later Continue or Retry handwriting starts from the checkpoint's rows: they must hold AI's
    # answers too, or a sheet read again would fall back to its offline reading.
    checkpoint = record / CHECKPOINT_FILE
    if checkpoint.is_file():
        end_partial_line(checkpoint)
        with checkpoint.open("a", encoding="utf-8", newline="\n") as handle:
            for row in updates.values():
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return counts


def name_values_not_read(results_dir: Path, manifest: Dict[str, Any], marked_keys: Iterable[str]) -> int:
    """The sheets this batch's verdicts marked whose values request got no answer at all (Google failed it and the
    at-once read too, or the batch was cancelled between its two rounds; ADR-068 decision 10): their verdict's own details
    among the five are named unclear (``ai_correction.VALUES_NOT_READ``), through ``merge_answers`` with its skip rules
    (a sheet verified, an error or rescanned since is left as it is). A sheet whose values were read is left as it is.
    Nothing for a batch that asked for no values. Returns how many sheets got a detail named."""
    from src.generic.ai_correction import VALUES_KIND, VALUES_NOT_READ

    if not manifest.get("valueColumns"):
        return 0
    sheets = manifest.get("sheets") or {}
    entries = {f"{key}!": dict(sheets[key], kind=VALUES_KIND) for key in dict.fromkeys(marked_keys) if key in sheets}
    if not entries:
        return 0
    merged = merge_answers(results_dir, dict(manifest, sheets=entries), {key: (dict(VALUES_NOT_READ), []) for key in entries})
    return len(merged.get("valuesUnclearKeys") or [])


def mark_image_changed(results_dir: Path, manifest: Dict[str, Any]) -> int:
    """Sheets whose scan changed before they were packed (a demo batch): written as the unsure pass
    writes them (``imageChanged``, the review shows it). Returns how many."""
    from src.generic.handwriting import FINAL_FILE, read_rows
    from src.generic.runstore import path_key, run_dir

    changed = {path_key(entry.get("path")): entry for entry in (manifest.get("sheets") or {}).values() if entry.get("imageChanged")}
    if not changed:
        return 0
    final_path = run_dir(Path(results_dir)) / FINAL_FILE
    rows = read_rows(final_path)
    seen = set()
    for row in rows:
        entry = changed.get(path_key(row.get("path")))
        if entry is not None:
            row.update(error=entry.get("error") or "", imageChanged=True)
            seen.add(path_key(row.get("path")))
    for key, entry in changed.items():
        if key not in seen:
            rows.append({"path": entry["path"], "rel": entry.get("rel", ""), "values": {}, "uncertain": [], "crossed": [], "error": entry.get("error") or "", "imageChanged": True})
    temp = final_path.with_name(f"{final_path.name}.{os.getpid()}.batch.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    replace_file(temp, final_path)
    return len(changed)
