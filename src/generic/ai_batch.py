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
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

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


def part_name(number: int) -> str:
    return f"part-{number:03d}.jsonl"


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


def write_json(path: Path, payload: Any) -> None:
    """Write ``payload`` as JSON atomically (a temporary file of its own, then a replace)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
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


# --------------------------------------------------------------------------- packing (the worker)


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
    the manifest is written last, so a manifest means the parts are complete. Returns the manifest.
    ``checks_only`` (ADR-068: a run that read its boxes with AI during the reading): only the correction windows.
    """
    from src.generic.fields import mobile_columns
    from src.generic.handwriting import (
        GEMINI_MODEL, IMAGE_CHANGED, HandwritingError, ZoneRequest, _demo_image_matches, ai_instructions,
        asked_zones, recorded_matrices, snapshot_aligner,
    )
    from src.generic.sheet_files import SCAN_NOT_AVAILABLE
    from src.generic.handwriting_plan import ai_unsure_zones, batch_columns, unsure_columns
    from src.generic.runner import emit, scan_fingerprint
    from src.generic.runstore import load_run, path_key
    from src.utils.ai_rate import ALIGN_THREADS, clamp_at_once

    output_dir = Path(output_dir)
    batch_dir = Path(batch_dir)
    batch_dir.mkdir(parents=True, exist_ok=True)
    for stale in list(batch_dir.glob("part-*.jsonl")) + [batch_dir / MANIFEST_FILE]:
        stale.unlink(missing_ok=True)  # an earlier packing of this batch that stopped part-way
    meta = document.get("crator")
    zones = ai_unsure_zones(meta)
    instructions = ai_instructions(meta)
    summary, sheets = load_run(output_dir.parent)
    selected = []
    for sheet in sheets:
        asked = batch_columns(sheet, zones) if not checks_only else set()
        if asked:
            selected.append((sheet, sorted(asked), sorted(unsure_columns(sheet, zones))))
    from src.generic import ai_correction
    from src.generic.correction import value_columns

    window = ai_correction.ai_window(meta)  # ADR-066: the window of a sheet the finder sends goes to AI, a request of its own
    checks = [sheet for sheet in sheets if ai_correction.asked(sheet)] if window is not None else []
    only = read_only(batch_dir)
    if only is not None:  # ADR-071: only the sheets a finished batch could not read (their boxes, their windows)
        selected = [item for item in selected if int(item[0]["i"]) in only["boxes"]]
        checks = [sheet for sheet in checks if int(sheet["i"]) in only["windows"]]
    total = len(selected)
    manifest: Dict[str, Any] = {
        "format": 1, "model": GEMINI_MODEL, "created": now_text(), "run": str(summary.get("created") or ""),
        "total": total, "parts": [], "sheets": {}, "mobile": mobile_columns(meta), "notSent": 0,
    }
    if checks and value_columns(meta):
        # ADR-068: the sheets AI marks get a values request after their verdict (``pack_values``), for these columns.
        manifest["valueColumns"] = value_columns(meta)
    if checks_only:
        manifest["checksOnly"] = True
    if window is not None and not zones:
        manifest["windowsOnly"] = True  # ADR-070: a template with no box (the run panel and its words count windows)
    from src.generic.name_hint import hint_columns

    hints = hint_columns(meta)  # e-mail values another value may settle a letter of (ADR-062); kept only when set
    if hints:
        manifest["hints"] = hints
    from src.generic.fields import email_columns

    manifest["email"] = email_columns(meta)  # AI's e-mail addresses are tidied when laid over (ADR-062)
    if checks:
        manifest["checks"] = len(checks)  # correction windows asked (ADR-066), in parts of their own
    emit("CRATOR_STAGE status=extracting_contact_info message=Packing the sheets for Google")
    emit(f"CRATOR_CONTACT_PROGRESS processed=0 total={total} failed=0 status=start")
    if not total and not checks:
        write_json(batch_dir / MANIFEST_FILE, manifest)
        emit("CRATOR_STAGE status=complete message=Nothing to send to AI")
        return manifest

    aligner = snapshot_aligner(output_dir, Path(template_path), document, resource_config)
    recorded = recorded_matrices(Path(record_path)) if record_path is not None else {}
    workers = max(1, min(clamp_at_once(info_threads), ALIGN_THREADS))
    from src.generic.sheet_files import locations

    where = locations(output_dir.parent)  # the scans where they are now (Processed_files after a move; ADR-057)

    def build(item: Tuple[Dict[str, Any], List[str], List[str]]) -> Tuple[str, Dict[str, Any], Optional[str]]:
        sheet, asked, flagged = item
        key = sheet_key(sheet)
        path = Path(str(sheet["path"]))  # the sheet's key (where it was read)
        found = where.find(sheet)  # its own picture now, never another file at its place (ADR-057)
        scan = found[0] if found is not None else None
        entry: Dict[str, Any] = {
            "i": sheet["i"], "path": str(path), "rel": sheet.get("rel", ""), "asked": asked, "flagged": flagged,
            "fingerprint": found[1] if found is not None else "",
        }
        if scan is None:
            entry["error"] = SCAN_NOT_AVAILABLE[:200]
            return key, entry, None
        if demo_hashes is not None and not _demo_image_matches(path, demo_hashes, scan):
            entry.update(error=IMAGE_CHANGED, imageChanged=True)
            return key, entry, None
        try:
            sheet_zones, boxed = asked_zones(zones, asked)
            plan = ZoneRequest(sheet_zones, instructions=instructions)
            saved = recorded.get(path_key(path))
            if saved is not None and saved[0] == entry["fingerprint"]:
                import cv2

                image = cv2.imread(str(scan), cv2.IMREAD_GRAYSCALE)
                if image is None:
                    image = cv2.imread(str(where.path(sheet)), cv2.IMREAD_GRAYSCALE)  # moved between the look and the open
                if image is None:
                    raise HandwritingError("Image could not be opened")
                crops = aligner.zone_crops(image, saved[1], sheet_zones)
            else:
                crops = aligner.crops(where.path(sheet), sheet_zones)
            line = json.dumps({"key": key, "request": plan.request(crops)}, separators=(",", ":"), ensure_ascii=False)
            if len(line.encode("utf-8")) > REQUEST_BYTES:
                raise HandwritingError("The sheet's pictures are too large to send in a batch")
            entry["names"] = plan.key_to_name
            entry["boxed"] = sorted(boxed)
            return key, entry, line
        except HandwritingError as exc:
            entry["error"] = str(exc)[:200]
        except Exception:
            entry["error"] = "Unexpected failure while packing the sheet"
        return key, entry, None

    parts: List[Dict[str, Any]] = []
    handle = None
    done = failed = 0
    try:
        part_sheets = max(1, int(os.environ.get("CRATOR_AI_BATCH_PART_SHEETS") or PART_SHEETS))
    except ValueError:
        part_sheets = PART_SHEETS
    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crator-batch-pack") as executor:
            futures = [executor.submit(build, item) for item in selected]
            for future in as_completed(futures):
                key, entry, line = future.result()
                done += 1
                if line is None:
                    failed += 1
                else:
                    size = len(line.encode("utf-8")) + 1
                    current = parts[-1] if parts else None
                    if current is None or current["sheets"] >= part_sheets or current["bytes"] + size > PART_BYTES:
                        if handle is not None:
                            handle.close()
                        current = {"part": len(parts) + 1, "file": part_name(len(parts) + 1), "sheets": 0, "bytes": 0}
                        parts.append(current)
                        handle = (batch_dir / current["file"]).open("w", encoding="utf-8", newline="\n")
                    handle.write(line + "\n")
                    current["sheets"] += 1
                    current["bytes"] += size
                    entry["part"] = current["part"]
                manifest["sheets"][key] = entry
                emit(f"CRATOR_CONTACT_PROGRESS processed={done} total={total} failed={failed} status={'error' if line is None else 'success'}")
    finally:
        if handle is not None:
            handle.close()
    if checks:
        manifest["checksNotSent"] = _pack_checks(checks, window, recorded, where, demo_hashes, workers, batch_dir, parts, manifest, part_sheets)
    manifest["parts"] = parts
    manifest["notSent"] = failed
    write_json(batch_dir / MANIFEST_FILE, manifest)
    emit("CRATOR_STAGE status=complete message=Sheets packed for Google")
    return manifest


def _pack_checks(checks: List[Dict[str, Any]], window: Dict[str, Any], recorded: Dict[str, Any], where: Any, demo_hashes: Optional[Dict[str, str]],
                 workers: int, batch_dir: Path, parts: List[Dict[str, Any]], manifest: Dict[str, Any], part_sheets: int) -> int:
    """The correction windows of the sheets the finder sent (ADR-066, ``ai_correction``): one request a sheet (key
    "s12c"), in parts of their own (``kind``: "correction") after the contact box's parts, which stay as they were. The
    window is cut from the scan in colour with the straightening the run recorded for that very scan; a sheet without
    it (its scan replaced since) is not sent and keeps the local check's Correction. Returns how many were not sent."""
    import cv2

    from src.generic import ai_correction
    from src.generic.handwriting import IMAGE_CHANGED, HandwritingError, _demo_image_matches
    from src.generic.runstore import path_key
    from src.generic.sheet_files import SCAN_NOT_AVAILABLE

    def build(sheet: Dict[str, Any]) -> Tuple[str, Dict[str, Any], Optional[str]]:
        key = ai_correction.request_key(sheet_key(sheet))
        path = Path(str(sheet["path"]))
        found = where.find(sheet)
        scan = found[0] if found is not None else None
        entry: Dict[str, Any] = {"i": sheet["i"], "path": str(path), "rel": sheet.get("rel", ""), "kind": ai_correction.KIND,
                                 "fingerprint": found[1] if found is not None else ""}
        if scan is None:
            entry["error"] = SCAN_NOT_AVAILABLE[:200]
            return key, entry, None
        if demo_hashes is not None and not _demo_image_matches(path, demo_hashes, scan):
            entry["error"] = IMAGE_CHANGED  # the contact entry of the sheet marks it (mark_image_changed)
            return key, entry, None
        saved = recorded.get(path_key(path))
        if saved is None or saved[0] != entry["fingerprint"]:
            entry["error"] = "The straightening of this scan is not recorded: the local check's Correction stays"
            return key, entry, None
        try:
            image = cv2.imread(str(scan), cv2.IMREAD_COLOR)
            if image is None:
                raise HandwritingError("Image could not be opened")
            body = ai_correction.request(ai_correction.window_picture(image, saved[1], window))
            line = json.dumps({"key": key, "request": body}, separators=(",", ":"), ensure_ascii=False)
            if len(line.encode("utf-8")) > REQUEST_BYTES:
                raise HandwritingError("The sheet's pictures are too large to send in a batch")
            return key, entry, line
        except HandwritingError as exc:
            entry["error"] = str(exc)[:200]
        except Exception:
            entry["error"] = "Unexpected failure while packing the sheet"
        return key, entry, None

    failed = 0
    handle = None
    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crator-batch-check") as executor:
            for future in as_completed([executor.submit(build, sheet) for sheet in checks]):
                key, entry, line = future.result()
                if line is None:
                    failed += 1
                else:
                    size = len(line.encode("utf-8")) + 1
                    current = parts[-1] if parts and parts[-1].get("kind") == ai_correction.KIND else None
                    if current is None or current["sheets"] >= part_sheets or current["bytes"] + size > PART_BYTES:
                        if handle is not None:
                            handle.close()
                        current = {"part": len(parts) + 1, "file": part_name(len(parts) + 1), "sheets": 0, "bytes": 0, "kind": ai_correction.KIND}
                        parts.append(current)
                        handle = (batch_dir / current["file"]).open("w", encoding="utf-8", newline="\n")
                    handle.write(line + "\n")
                    current["sheets"] += 1
                    current["bytes"] += size
                    entry["part"] = current["part"]
                manifest["sheets"][key] = entry
    finally:
        if handle is not None:
            handle.close()
    return failed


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
    write_json(Path(batch_dir) / MANIFEST_FILE, manifest)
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
        answers.update({key: entry for key, entry in earlier.items() if key in set(keys)})
    keys = [key for key in keys if key not in answers]
    bodies = request_bodies(batch_dir, manifest, keys)
    model = str(manifest.get("model") or "")
    done = 0
    lock = threading.Lock()
    saved = None
    if answers_path is not None:
        Path(answers_path).touch()
        end_partial_line(Path(answers_path))
        saved = Path(answers_path).open("a", encoding="utf-8", newline="\n")

    def one(key: str) -> Tuple[str, Dict[str, Any]]:
        if stop is not None and stop.is_set():
            return key, {"error": "Stopped before this sheet was read"}
        body = bodies.get(key)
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
            for future in as_completed([executor.submit(one, key) for key in keys]):
                key, entry = future.result()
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


def _sheet_states(results_dir: Path, wanted: set, whole_record: bool = False) -> Dict[str, Dict[str, Any]]:
    """The wanted sheets (by ``path_key``) as Results shows them now: verified, status, corrected columns. Streamed one
    sheet at a time (``overlay.iter_sheets``, equal to ``load_run``) so a batch of 1 lakh sheets is never held in the
    agent (ADR-056 stage 2); ``whole_record``: through ``load_run``, as before (the tests' oracle)."""
    from src.generic.runstore import load_run, path_key

    if whole_record:
        sheets: Any = load_run(Path(results_dir))[1]
    else:
        from src.generic.overlay import iter_sheets

        sheets = iter_sheets(Path(results_dir))
    current: Dict[str, Dict[str, Any]] = {}
    for sheet in sheets:
        key = path_key(sheet.get("path"))
        if key in wanted:  # a later sheet of the same place wins, as before
            # With what the scan resolver needs to prove the scan is the sheet's own (its path, recorded fingerprint,
            # place in the batch and bytes' hash: sheet_files.Locations.find, ADR-057 review F1).
            current[key] = {"verified": sheet.get("verified"), "status": sheet.get("status"), "edited": list(sheet.get("edited") or []),
                            **{field: sheet[field] for field in ("path", "scan", "rel", "sha256") if field in sheet}}
    return current


def merge_answers(results_dir: Path, manifest: Dict[str, Any], read: Dict[str, Tuple[Dict[str, str], List[str]]],
                  whole_record: bool = False) -> Dict[str, int]:
    """Lay AI's answers over the run's offline readings (``handwriting.jsonl``), as the unsure pass does
    (``handwriting.merge_ai_answer``), with what changed since the sheets were packed: a value
    corrected meanwhile is not replaced, a sheet verified (or that became an error) meanwhile and a
    scan replaced since are left as they are. Returns counts: ``sheets`` merged, ``values`` resolved,
    ``skipped`` (verified, changed or gone), and ``byKey`` (values resolved for each key, -1 when skipped;
    ``part_counts`` gives a part's share)."""
    from src.generic.ai_boxed import BoxedAiField
    from src.generic.handwriting import CHECKPOINT_FILE, FINAL_FILE, end_partial_line, merge_ai_answer, read_rows
    from src.generic.handwriting_plan import ai_unsure_zones
    from src.generic.runner import scan_fingerprint
    from src.generic.runstore import load_template_meta, path_key, run_dir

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
    current = _sheet_states(Path(results_dir), wanted, whole_record)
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
    from src.generic.sheet_files import locations

    # A scan moved to Processed_files since it was packed is the same scan: its answers are kept (they were thrown
    # away when only the old place was looked at; ADR-057).
    where = locations(Path(results_dir))
    for key, (values, uncertain) in read.items():
        entry = (manifest.get("sheets") or {}).get(key)
        if not entry:
            continue
        pk = path_key(entry.get("path"))
        sheet = current.get(pk)
        if sheet is None or sheet.get("verified") or sheet.get("status") == "error" or where.fingerprint(sheet) != entry.get("fingerprint"):
            counts["skipped"] += 1
            counts["byKey"][key] = -1
            continue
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
