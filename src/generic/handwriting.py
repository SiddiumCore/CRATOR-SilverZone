"""Handwriting extraction for a template's handwriting zones (AI and offline).

Runs as its own process (``main.py --handwritingOnly``) so bubble reading never
waits for the network or for text recognition. Which reader reads which zone
comes from the run's choice (``--hwEngine``, see ``handwriting_plan``): offline,
AI, or each zone's own engine in the template. For each sheet it aligns the
page with the template once (in a run, the bubble workers have usually done
that already and left how in the stage folder: see "Sheets straightened by the
bubble workers" below), then

* AI zones (Gemini): cuts every zone from the ORIGINAL scan (sharp crops,
  minimal image bytes) and sends one request per sheet whose JSON schema has
  exactly the zone outputs as keys;
* offline zones: cuts one crop per value and reads it with the PP-OCR
  recogniser (``handwriting_local``) in a small pool of worker processes (one
  onnxruntime session per process, one thread each).

User-facing messages say "AI" (rows' ``error`` is shown on the Results screen);
only Settings and the guide name the provider.

Results are checkpointed per sheet so an interrupted run resumes without
re-paying for completed sheets.

Output (in ``output_dir``)::

    handwriting.jsonl              final rows {"path","rel","values","uncertain","error"}
    handwriting.checkpoint.jsonl   append-only attempt log (last attempt wins)
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import multiprocessing
import os
import random
import re
import threading
import time
import unicodedata
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import cv2
import numpy as np

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, registered_codec, template_file, write_template
from src.generic import geometry
from src.generic.fields import INSTRUCTIONS_LIMIT, compile_template, local_text_targets
from src.generic.runner import (
    build_tuning_config,
    discover_sheets,
    emit,
    load_template_document,
    scan_fingerprint,
    straighten_checked,
)
from src.generic.name_hint import settle as settle_letters
from src.generic.sheet_files import SCAN_NOT_AVAILABLE, every_batch_kept
from src.generic.value_checks import as_dash, keep_ai_reading, tidy_emails
from src.generic.zones import crop_zone
from src.utils.ai_rate import ALIGN_THREADS, clamp_at_once, wait_for_slot

GEMINI_MODEL = "gemini-3.1-flash-lite"
FINAL_FILE = "handwriting.jsonl"
CHECKPOINT_FILE = "handwriting.checkpoint.jsonl"
AI_UNSURE_RESULT_FILE = "handwriting.ai-unsure.result.json"
# The unsure-AI pass: AI sure a box is empty clears it when the offline reading is no longer than this
# (nothing, or a mark read as "i", "1" or "_"; owner, 1 November 2026). A longer reading keeps its flag.
AI_BLANK_OVER = 2
IMAGE_CHANGED = "The image changed after it was read; read it again in a new batch."


def _demo_image_matches(path, hashes, scan=None):
    """Whether the sheet read at ``path`` still has the bytes the demo counted: its scan where it is now (``scan``:
    Processed_files after a move, ADR-057), else at ``path``."""
    from src.generic.runner import image_sha256

    expected = hashes.get(_path_key(path))
    return bool(expected) and scan is not False and image_sha256(Path(scan or path)) == expected


MAX_ZONE_SIDE = 1400
LOCAL_MAX_SIDE = 1600  # offline crops: the size the recogniser was validated with

_PROMPT = """You are reading handwritten or typed entries on a scanned paper form.
Each image below is one labelled zone of the same sheet. Return the requested
values as JSON using exactly the given keys.

Rules:
- Read only what is written in the zones. Do not invent, infer, autocorrect or complete anything.
- Any zone may be left blank on purpose. A zone with no writing in it (only printed text, lines or
  boxes) is a normal answer, not a problem: return an empty string for its keys and do not list them
  in "uncertain_fields".
- A zone holding only a dash or a line drawn to mean "none" (-, _, a long or wavy line) is a normal answer
  too: return "-" for its keys and do not list them in "uncertain_fields".
- Return an empty string for writing you cannot read confidently, and list its key in "uncertain_fields".
- Preserve digits exactly, including leading zeros and a leading + sign.
- Ignore printed labels, instructions, box borders and guide lines.
- If writing is crossed out or overwritten, ignore the struck-through writing and give only the final replacement.
- List in "uncertain_fields" only the keys whose writing was hard to read.
- Where a key below has instructions in brackets, follow them for that key.
"""
# Owner, 1 November 2026: blank boxes came back as problems until a hint said "can be empty"; the
# rule above says it for every box. A dash for "none" is answered "-", as the offline reader reads it. The template's own instructions follow the rules, once a request.
_INSTRUCTIONS = "\nInstructions for this form (every zone):\n{text}\n"
# Two or more boxes are sent joined into one picture (see _joined_pictures): an
# image costs the same tokens whatever its size, so this costs about half
# (owner-approved test, 7 October 2026: 1,355 instead of about 3,700 input
# tokens a sheet, answers 1.8 s instead of 2.3 s, accuracy as good or better).
_JOINED_PROMPT = _PROMPT.replace(
    "Each image below is one labelled zone of the same sheet. Return the requested\nvalues as JSON using exactly the given keys.",
    "The image below holds several zones of the same sheet, stacked top to bottom. Each zone\n"
    "starts under a grey band titled ZONE 1, ZONE 2, ... Read each value only from its own zone.\n"
    "Return the requested values as JSON using exactly the given keys.",
)
assert _JOINED_PROMPT != _PROMPT
JOIN_BAND, JOIN_GAP = 30, 8  # the grey "ZONE n" band above each box, and the white gap around it
# A joined picture is never larger than one box may be on its own, so Gemini
# never has to shrink the writing more than it would for a single box.
JOIN_MAX_SIDE = MAX_ZONE_SIDE
JOIN_MAX_PIXELS = 1_000_000


class HandwritingError(RuntimeError):
    """A safe extraction failure (never contains the API key)."""


def ai_instructions(meta: Optional[Dict[str, Any]]) -> str:
    """The template's instructions for every box read with AI (``handwritingInstructions``), or ""."""
    return str((meta or {}).get("handwritingInstructions") or "").strip()[:INSTRUCTIONS_LIMIT]


def gemini_zones(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        zone
        for zone in (meta or {}).get("zones", [])
        if zone.get("kind") == "handwriting" and zone.get("engine", "gemini") == "gemini"
    ]


def local_zones(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        zone
        for zone in (meta or {}).get("zones", [])
        if zone.get("kind") == "handwriting" and zone.get("engine") == "local"
    ]


# The offline reader grows after the bubble reading only when at least this many sheets are left per added process.
GROW_MIN_SHEETS_PER_PROCESS = 8


def default_local_processes() -> int:
    """Offline reader processes when nothing else competes for the CPU."""
    override = os.environ.get("CRATOR_HW_PROCESSES", "").strip()
    if override.isdigit() and int(override) > 0:
        return min(16, int(override))
    return max(1, min(12, (os.cpu_count() or 2) - 2))


# -- offline reader (worker-process entry points, module level for "spawn") --

_LOCAL_READER = None


def _local_init(codec=None) -> None:
    global _LOCAL_READER
    from src.utils.power import keep_full_speed
    from src.engine.template_documents import register_codec

    register_codec(codec)

    keep_full_speed()  # Windows: not throttled onto the efficiency cores (src/utils/power.py)
    try:
        cv2.setNumThreads(1)
    except Exception:
        pass
    from src.generic.handwriting_local import LocalTextReader

    _LOCAL_READER = LocalTextReader.load()


def _local_read(crops: List[np.ndarray], charsets: List[str], scales: Optional[List[float]] = None,
                quiet: Optional[List[bool]] = None, skip: Optional[List[bool]] = None) -> List[Dict[str, Any]]:
    if _LOCAL_READER is None:
        _local_init(registered_codec())
    if skip is not None:  # ADR-061: crops the model does not read
        return _LOCAL_READER.read(crops, charsets, scales, quiet=quiet, skip=skip)  # type: ignore[union-attr]
    if quiet is None:
        return _LOCAL_READER.read(crops, charsets, scales)  # type: ignore[union-attr]
    return _LOCAL_READER.read(crops, charsets, scales, quiet=quiet)  # type: ignore[union-attr]


def crop_scales(crops: Sequence[np.ndarray], rects: Sequence[Sequence[float]]) -> List[float]:
    """Crop pixels per page pixel of each crop (``rects``: the page rectangles they were cut from)."""
    return [float(np.asarray(crop).shape[1]) / max(1.0, float(rect[2])) for crop, rect in zip(crops, rects)]


class LocalZoneReader:
    """Reads offline handwriting crops in ``processes`` spawned workers.

    ``processes == 0`` reads in this process (tests, tiny jobs); the reader is
    then shared by the sheet threads behind a lock (one onnxruntime session).
    """

    def __init__(self, zones: Sequence[Dict[str, Any]], processes: int, quiet_columns: Sequence[str] = (),
                 device: Optional[str] = None, pending: int = 0, on_device=None, hinted: Sequence[str] = ()) -> None:
        from src.generic.handwriting_local import available
        from src.generic.model_assets import validate_encrypted_models
        from src.generic.name_hint import reader_charsets

        validate_encrypted_models(group="ppocr")

        if not available():
            raise HandwritingError(
                "The offline handwriting reader is not installed (onnxruntime or the PP-OCR model is missing)"
            )
        self.targets = [target for zone in zones for target in local_text_targets(zone)]
        # ``hinted``: the e-mail values that take a hint (ADR-062): only their lines keep their doubtful letters.
        self.charsets = reader_charsets(self.targets, hinted)
        # Values whose unclear / crossed-out flags the caller drops (printed details): their text only (ADR-059).
        quiet = [target[0] in set(quiet_columns) for target in self.targets]
        self.quiet: Optional[List[bool]] = quiet if any(quiet) else None
        # Values set "Do not read this value" (ADR-061): cut and analysed as before, so that every other value's
        # lines are batched as before, but never read by the model; blank, never flagged.
        from src.generic.handwriting_plan import not_read_columns

        not_read = set(not_read_columns({"zones": list(zones)}))
        self.not_read_columns = [target[0] for target in self.targets if target[0] in not_read]
        self.not_read: Optional[List[bool]] = [target[0] in not_read for target in self.targets] if not_read else None
        self.processes = max(0, int(processes))
        # One pool, and a second one once the bubble reading of the same run is done (grow).
        self._pools: List[ProcessPoolExecutor] = []
        self._sizes: List[int] = []
        self._load: List[int] = []  # crops handed to each pool and not answered yet
        self._closed = False
        self._lock = threading.Lock()
        if self.processes > 0:
            self._add_pool(self.processes)
        else:
            _local_init(registered_codec())
        # ADR-059: the graphics card, when the run asks for it (device "auto") and it can read (src/generic/hw_card.py).
        self.card = None
        self.device = None
        if device is not None:
            from src.generic import hw_card

            setup, self.device = hw_card.decide(device, pending)
            if setup is not None and self._pools:
                self.card = hw_card.start_card(setup, self.device, prepare=self._card_prepare, read_groups=self._card_groups,
                                               on_change=on_device or (lambda _record: None), audit=self._card_audit,
                                               processes=lambda: self.processes)
            # Faster with the card, or not: measured in this run (hw_card.SpeedProbe, ADR-059 item 33).
            self.probe = hw_card.SpeedProbe(self.device, pending) if self.card is not None else None
            if on_device is not None:
                on_device(self.device)

    def _pool_submit(self, fn, *args) -> "Future[Any]":
        """``fn(*args)`` in the pool with the least work per process."""
        with self._lock:
            index = min(range(len(self._pools)), key=lambda i: self._load[i] / self._sizes[i])
            self._load[index] += 1
            future = self._pools[index].submit(fn, *args)

        def answered(_future: "Future[Any]", index: int = index) -> None:
            with self._lock:
                self._load[index] -= 1

        future.add_done_callback(answered)
        return future

    def _card_prepare(self, crops: List[np.ndarray], scales: List[float], skip: Optional[List[bool]] = None) -> "Future[Any]":
        from src.generic.hw_card import prepare_in_worker

        if skip is None:
            return self._pool_submit(prepare_in_worker, crops, self.charsets, scales, getattr(self, "quiet", None))
        return self._pool_submit(prepare_in_worker, crops, self.charsets, scales, getattr(self, "quiet", None), skip)

    def _skip(self, skip: Optional[Sequence[bool]]) -> Optional[List[bool]]:
        """The crops of one sheet the model does not read: the values set "Do not read" and the caller's ``skip``."""
        base = getattr(self, "not_read", None)
        if not skip and not base:
            return None
        combined = [bool((base[i] if base else False) or (skip[i] if skip else False)) for i in range(len(self.targets))]
        return combined if any(combined) else None

    def _card_groups(self, prep: Dict[str, Any], groups: List[Any]) -> "Future[Any]":
        from src.generic.hw_card import read_groups_in_worker

        lines = {i: prep["lines"][i] for _width, members in groups for i in members}
        charsets = {i: prep["charsets"][prep["owners"][i]] for i in lines}
        return self._pool_submit(read_groups_in_worker, lines, groups, charsets)

    def _card_audit(self, packed: np.ndarray, widths: List[int], rows: int, cols: Sequence[int]) -> "Future[Any]":
        from src.generic.hw_card import audit_in_worker

        return self._pool_submit(audit_in_worker, packed, widths, rows, cols)

    def _add_pool(self, size: int) -> None:
        self._pools.append(ProcessPoolExecutor(
            max_workers=size,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=_local_init,
            initargs=(registered_codec(),),
        ))
        self._sizes.append(size)
        self._load.append(0)

    def grow(self, total: int) -> int:
        """More reader processes, up to ``total`` in all (a second pool beside the first); returns how
        many were added. Used once the bubble reading of the same run is done and its CPU is free."""
        with self._lock:
            if self._closed or not self._pools or total <= self.processes:
                return 0
            added = total - self.processes
            self._add_pool(added)
            self.processes = total
            return added

    def crops(self, image: np.ndarray, page_to_original: np.ndarray) -> List[np.ndarray]:
        return offline_target_crops(image, page_to_original, self.targets)

    def route(self, waited: bool = False) -> str:
        """Where a new sheet is read (ADR-059 item 35, rule R), asked once per sheet before it is planned; its answer
        goes with the sheet to ``submit``: ``hw_card.ON_CARD`` (the card reads new sheets now) or ``ON_PROBE`` (a speed
        probe's stretch: read on the processor), both planned without printed values read once (the card is in use), or
        ``ON_PROCESSOR`` (no card in this reading, or it was dropped). An ON_CARD or ON_PROBE sheet counts for the probe:
        it is ended by ``submit`` (its reading back), or by ``release`` when it is never submitted."""
        from src.generic.hw_card import ON_CARD, ON_PROBE, ON_PROCESSOR

        card = getattr(self, "card", None)
        probe = getattr(self, "probe", None)
        if card is None or card.failed or probe is None:
            return ON_PROCESSOR
        # Every sheet handed out while the card reads counts for the probe; ``waited``: it had to wait for the bubble
        # reading's straightening (the reading was limited by its feed: ADR-059 item 33).
        return ON_PROBE if probe.route(waited) else ON_CARD

    def release(self, route: Optional[str]) -> None:
        """A sheet given a route counted by the probe and never submitted (it failed before): its end is the probe's too."""
        from src.generic.hw_card import ON_PROCESSOR

        probe = getattr(self, "probe", None)
        if route is not None and route != ON_PROCESSOR and probe is not None:
            probe.finished()

    def submit(self, crops: List[np.ndarray], skip: Optional[Sequence[bool]] = None, processor: bool = False,
               route: Optional[str] = None) -> "Future[List[Dict[str, Any]]]":
        """The rows of one sheet. ``skip[i]``: crop i is not read by the model (ADR-061; its row is a blank
        placeholder); the values set "Do not read" are always skipped. ``processor``: read on the processor even
        while the graphics card reads (ADR-061: a sheet with an audit). ``route``: the sheet's answer from ``route()``
        (asked here when not given). A sheet routed to the card whose card was dropped since is read whole on the
        processor, as it was planned (without printed values read once), like the sheets in flight at a drop."""
        from src.generic.hw_card import ON_PROBE, ON_PROCESSOR

        scales = crop_scales(crops, [target[1] for target in self.targets])
        skip = self._skip(skip)
        quiet = getattr(self, "quiet", None)
        extra = [quiet, skip] if skip is not None else ([quiet] if quiet else [])
        card = getattr(self, "card", None)
        beside = False  # ADR-059: read whole on the processor beside the card (the card has more than it can read)
        if route is None:
            route = self.route()
        counted = route != ON_PROCESSOR  # the probe counted this sheet: its end is the probe's too
        probe = getattr(self, "probe", None) if counted else None
        if counted and card is not None and not card.failed:
            if route == ON_PROBE:
                with self._lock:
                    self.device.sheetsProbe += 1
            elif processor:
                with self._lock:
                    self.device.sheetsAudit += 1
            else:
                from src.generic.hw_card import processor_beside, processor_slots

                # Asked outside our lock: the card holds its own while it hands sheets back to our pools.
                if processor_beside(card, getattr(self, "_beside", 0), self.processes):
                    with self._lock:
                        beside = getattr(self, "_beside", 0) < processor_slots(self.processes)
                        if beside:
                            self._beside = getattr(self, "_beside", 0) + 1
                            self.device.sheetsProcessor += 1
                if not beside:
                    return self._probed(card.submit(crops, scales) if skip is None else card.submit(crops, scales, skip))
        if self._pools:
            with self._lock:
                # The pool with the least work per process (a new pool, still starting, fills up first).
                index = min(range(len(self._pools)), key=lambda i: self._load[i] / self._sizes[i])
                self._load[index] += 1
                future = self._pools[index].submit(_local_read, crops, self.charsets, scales, *extra)

            def answered(_future: "Future[List[Dict[str, Any]]]", index: int = index, beside: bool = beside) -> None:
                with self._lock:
                    self._load[index] -= 1
                    if beside:
                        self._beside -= 1

            future.add_done_callback(answered)
            return self._probed(future) if probe is not None else future
        future: "Future[List[Dict[str, Any]]]" = Future()
        try:
            with self._lock:
                future.set_result(_local_read(crops, self.charsets, scales, *extra))
        except Exception as exc:
            future.set_exception(exc)
        return future

    def _probed(self, future: "Future[Any]") -> "Future[Any]":
        """A sheet handed out while the card reads: its end counts for the speed probe; once two probes in a row found
        this run slower with the card, the card is dropped (in its own thread: never inside a caller's lock)."""
        probe, card = self.probe, self.card

        def finished(_future: "Future[Any]") -> None:
            from src.generic import hw_card

            probe.finished()
            if probe.slower and hw_card.PROBE_ACT and not card.failed:
                threading.Thread(target=card._fail, args=(hw_card.SLOWER, probe.slower), name="crator-card-slower",
                                 daemon=True).start()

        future.add_done_callback(finished)
        return future

    def values(self, results: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, str], List[str], List[str]]:
        values: Dict[str, str] = {}
        uncertain: List[str] = []
        crossed: List[str] = []
        for (name, _, _), result in zip(self.targets, results):
            values[name] = _clean(result.get("text"))
            if result.get("low"):
                uncertain.append(name)
            if result.get("crossed"):
                crossed.append(name)
        return values, uncertain, crossed

    def close(self) -> None:
        if getattr(self, "card", None) is not None:
            self.card.close()  # first: its fallback reads in these pools
        with self._lock:
            self._closed = True
            pools, self._pools = self._pools, []
        for pool in pools:
            pool.shutdown(wait=True, cancel_futures=True)


def _json_key(name: str, used: set) -> str:
    base = re.sub(r"[^a-z0-9_]+", "_", unicodedata.normalize("NFKD", name).lower()).strip("_") or "value"
    if base[0].isdigit():
        base = f"v_{base}"
    key = base[:48]
    index = 2
    while key in used:
        key = f"{base[:44]}_{index}"
        index += 1
    used.add(key)
    return key


def build_request_plan(zones: Sequence[Dict[str, Any]], label: str = "Image") -> Tuple[Dict[str, str], Dict[str, Any], str]:
    """Return (json_key -> output name, response schema, zone description text).

    ``label`` names each zone in the text: "Image" (one picture per zone) or
    "ZONE" (zones joined into one picture under "ZONE n" bands).
    """
    used: set = set()
    key_to_name: Dict[str, str] = {}
    properties: Dict[str, Any] = {}
    lines = []
    for zone_index, zone in enumerate(zones, start=1):
        outputs = zone.get("outputs") or [{"name": zone["name"], "hint": ""}]
        described = []
        for output in outputs:
            key = _json_key(output["name"], used)
            key_to_name[key] = output["name"]
            properties[key] = {"type": "string"}
            hint = f" ({output['hint']})" if output.get("hint") else ""
            described.append(f'"{key}"{hint}')
        lines.append(f"{label} {zone_index} - zone '{zone['name']}': " + ", ".join(described))
    properties["uncertain_fields"] = {"type": "array", "items": {"type": "string"}}
    schema = {
        "type": "object",
        "properties": properties,
        "required": list(properties.keys()),
        "additionalProperties": False,
    }
    return key_to_name, schema, "\n".join(lines)


def _joined_groups(crops: Sequence[np.ndarray]) -> List[List[int]]:
    """Which boxes share a picture: in order, as many as fit in JOIN_MAX_SIDE x JOIN_MAX_PIXELS
    (a box that is larger on its own gets a picture of its own, as it would without joining)."""
    groups: List[List[int]] = []
    current: List[int] = []
    height = width = 0
    for index, crop in enumerate(crops):
        h, w = int(crop.shape[0]), int(crop.shape[1])
        new_height = (height or JOIN_GAP) + JOIN_BAND + h + JOIN_GAP
        new_width = max(width, w + 2 * JOIN_GAP)
        if current and (new_height > JOIN_MAX_SIDE or new_height * new_width > JOIN_MAX_PIXELS):
            groups.append(current)
            current = []
            new_height, new_width = JOIN_GAP + JOIN_BAND + h + JOIN_GAP, w + 2 * JOIN_GAP
        current.append(index)
        height, width = new_height, new_width
    if current:
        groups.append(current)
    return groups


def _joined_picture(crops: Sequence[np.ndarray], first_number: int) -> np.ndarray:
    """Boxes stacked top to bottom on white, each under a grey band "ZONE n"."""
    grays = [crop if crop.ndim == 2 else cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) for crop in crops]
    width = max(int(crop.shape[1]) for crop in grays) + 2 * JOIN_GAP
    height = JOIN_GAP + sum(JOIN_BAND + int(crop.shape[0]) + JOIN_GAP for crop in grays)
    canvas = np.full((height, width), 255, np.uint8)
    y = JOIN_GAP
    for number, crop in enumerate(grays, start=first_number):
        canvas[y:y + JOIN_BAND, JOIN_GAP:width - JOIN_GAP] = 205
        cv2.putText(canvas, f"ZONE {number}", (JOIN_GAP + 8, y + JOIN_BAND - 9), cv2.FONT_HERSHEY_SIMPLEX, 0.7, 40, 2, cv2.LINE_AA)
        y += JOIN_BAND
        canvas[y:y + crop.shape[0], JOIN_GAP:JOIN_GAP + crop.shape[1]] = crop
        y += int(crop.shape[0]) + JOIN_GAP
    return canvas


def _jpeg_part(image: np.ndarray) -> Dict[str, Any]:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        raise HandwritingError("Could not encode a zone image")
    return {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(encoded.tobytes()).decode("ascii")}}


def _clean(value: Any, limit: int = 320) -> str:
    if value is None:
        return ""
    text = " ".join(str(value).replace("\x00", "").split()).strip()
    return text[:limit]


def answer_values(envelope: Any, key_to_name: Dict[str, str]) -> Tuple[Dict[str, str], List[str]]:
    """The values and the unsure value names of one AI answer (a ``generateContent`` response, as a
    dict), for a request whose JSON keys map to value names as ``key_to_name``. The same for an
    ordinary request and a line of a Google batch's answers (``ai_batch``)."""
    # Why an answer has no text or no whole JSON (finishReason MAX_TOKENS, SAFETY, a blocked
    # prompt) is named in the error, so a failed sheet says what happened.
    reason = ""
    try:
        candidate = ((envelope.get("candidates") or [None])[0] or {}) if isinstance(envelope, dict) else {}
        reason = _clean(candidate.get("finishReason") or (envelope.get("promptFeedback") or {}).get("blockReason"), 40)
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(str(part.get("text", "")) for part in parts if isinstance(part, dict)).strip()
        if not text:
            raise HandwritingError(f"The AI reader returned no answer{f' ({reason})' if reason else ''}")
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:].strip()
        payload = json.loads(text)
    except (AttributeError, IndexError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        cut = reason and reason != "STOP"
        raise HandwritingError(f"The AI reader returned an unreadable answer{f' ({reason})' if cut else ''}") from exc
    if not isinstance(payload, dict):
        raise HandwritingError("The AI reader returned an unexpected answer")
    # A line drawn for "none" comes back as "—" or "– –"; it is written "-", as the offline reader writes it.
    values = {name: as_dash(_clean(payload.get(key))) for key, name in key_to_name.items()}
    uncertain = []
    for item in payload.get("uncertain_fields") or []:
        name = key_to_name.get(_clean(item, 60))
        if name:
            uncertain.append(name)
    return values, uncertain


def answer_usage(envelope: Any) -> Dict[str, int]:
    """Tokens of one AI answer (``usageMetadata``): ``in`` (the prompt and pictures) and ``out``
    (the answer, thinking included); zeros when the answer has none."""
    usage = envelope.get("usageMetadata") if isinstance(envelope, dict) else None
    usage = usage if isinstance(usage, dict) else {}

    def number(name: str) -> int:
        try:
            return max(0, int(usage.get(name) or 0))
        except (TypeError, ValueError):
            return 0

    return {"in": number("promptTokenCount"), "out": number("candidatesTokenCount") + number("thoughtsTokenCount")}


RETRYABLE_HTTP = {408, 429, 500, 502, 503, 504}


def post_generate(api_key: str, model: str, body: bytes, timeout_seconds: float = 45.0, max_retries: int = 2) -> bytes:
    """One ``generateContent`` request (retried on a busy or unreachable service); the answer's bytes.
    Errors are ``HandwritingError`` and never contain the key."""
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    for attempt in range(max_retries + 1):
        wait_for_slot()  # never more than AI_MAX_PER_MINUTE requests a minute (src/utils/ai_rate.py)
        request = Request(endpoint, data=body, method="POST", headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
        try:
            with urlopen(request, timeout=timeout_seconds) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in RETRYABLE_HTTP or attempt >= max_retries:
                raise HandwritingError(f"AI request failed with HTTP {exc.code}") from exc
        except (TimeoutError, URLError) as exc:
            if attempt >= max_retries:
                raise HandwritingError("AI request timed out or the AI service was unavailable") from exc
        time.sleep(min(8.0, 2.0 ** attempt) + random.uniform(0.0, 0.35))
    raise HandwritingError("AI reading failed")


class ZoneRequest:
    """What AI is asked about a sheet's zones: the request's JSON keys (``key_to_name``), its answer
    schema and its body (``request``); no key and no network (a Google batch builds its requests
    with it, ``ai_batch``)."""

    def __init__(self, zones: Sequence[Dict[str, Any]], model: str = GEMINI_MODEL, instructions: str = ""):
        self.model = model
        self.zones = list(zones)
        self.key_to_name, self.schema, self.zone_text = build_request_plan(self.zones)
        self.joined_text = build_request_plan(self.zones, label="ZONE")[2]
        text = str(instructions or "").strip()[:INSTRUCTIONS_LIMIT]
        self.instructions = _INSTRUCTIONS.format(text=text) if text else ""

    def _payload(self, crops: Sequence[np.ndarray]) -> bytes:
        return json.dumps(self.request(crops), separators=(",", ":")).encode("utf-8")

    def request(self, crops: Sequence[np.ndarray]) -> Dict[str, Any]:
        """The ``generateContent`` body for these crops (one per zone, in ``zones`` order)."""
        if len(crops) == 1:  # one box: one picture, as always
            parts: List[Dict[str, Any]] = [{"text": _PROMPT + self.instructions + "\nZones and keys:\n" + self.zone_text}, {"text": "Image 1:"}, _jpeg_part(crops[0])]
        else:  # several boxes: joined into as few pictures as fit (usually one)
            groups = _joined_groups(crops)
            prompt = _JOINED_PROMPT if len(groups) == 1 else _JOINED_PROMPT.replace(
                "The image below holds several zones of the same sheet, stacked top to bottom.",
                "The images below hold the zones of the same sheet, stacked top to bottom in each image.",
            )
            parts = [{"text": prompt + self.instructions + "\nZones and keys:\n" + self.joined_text}]
            for picture, group in enumerate(groups, start=1):
                parts.append({"text": f"Image {picture}:"})
                parts.append(_jpeg_part(_joined_picture([crops[i] for i in group], group[0] + 1)))
        return {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0,
                "maxOutputTokens": 128 + 96 * len(self.key_to_name),
                "responseMimeType": "application/json",
                "responseJsonSchema": self.schema,
            },
        }

    def parse(self, body: bytes) -> Tuple[Dict[str, str], List[str]]:
        try:
            envelope = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise HandwritingError("The AI reader returned an unreadable answer") from exc
        return answer_values(envelope, self.key_to_name)


class GeminiZoneExtractor(ZoneRequest):
    def __init__(self, api_key: str, zones: Sequence[Dict[str, Any]], model: str = GEMINI_MODEL, timeout_seconds: float = 45.0, max_retries: int = 2,
                 instructions: str = ""):
        api_key = (api_key or "").strip()
        if not api_key:
            raise HandwritingError("No AI key is set up")
        super().__init__(zones, model=model, instructions=instructions)
        self._api_key = api_key
        self.timeout_seconds = max(5.0, float(timeout_seconds))
        self.max_retries = max(0, int(max_retries))

    def extract(self, crops: Sequence[np.ndarray]) -> Tuple[Dict[str, str], List[str]]:
        return self.parse(post_generate(self._api_key, self.model, self._payload(crops), self.timeout_seconds, self.max_retries))


from src.generic.runstore import path_key as _path_key

KeyOf = Callable[[object], str]


class SheetKeys:
    """Each sheet's key in one reading, worked out once (ADR-056, addendum of 16 November 2026).

    The key is ``runstore.path_key``'s, character for character: records, checkpoints, stage files and corrections are
    joined by it. Working it out resolves the full path, about 0.2 ms a sheet on Windows; the reader used to do that
    three times for every sheet before it read the first one (about a minute at 1,09,080 sheets) and about seven
    times more while reading it and writing handwriting.jsonl. Kept by the path as written (``str(path)``, which is also
    the ``path`` of the sheet's rows), so a sheet's ``Path`` and its rows' paths find the same key; a path written
    another way (another letter case) is resolved once more and gives the same key. Thread-safe: two threads that ask
    for the same new path both resolve it and keep the same key."""

    def __init__(self) -> None:
        self._keys: Dict[str, str] = {}

    def __call__(self, path: object) -> str:
        raw = str(path or "")
        key = self._keys.get(raw)
        if key is None:
            key = self._keys[raw] = _path_key(raw)
        return key


def end_partial_line(path: Path) -> None:
    """A reading stopped while writing a row can leave half a line at the end
    of the checkpoint: start the next row on a new line, so it is not lost."""
    try:
        with path.open("rb+") as handle:
            if handle.seek(0, os.SEEK_END) == 0:
                return
            handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                handle.seek(0, os.SEEK_END)
                handle.write(b"\n")
    except FileNotFoundError:
        pass


def load_checkpoint(path: Path, key_of: Optional[KeyOf] = None) -> Dict[str, Dict[str, Any]]:
    """Last attempt per sheet wins; only error-free attempts count as done. ``key_of``: the reading's ``SheetKeys``
    (each row's key is then not worked out again for its sheet); ``path_key`` when not given."""
    key_of = key_of or _path_key
    latest: Dict[str, Dict[str, Any]] = {}
    if not path.is_file():
        return latest
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except (TypeError, json.JSONDecodeError):
            continue
        if isinstance(row, dict) and row.get("path"):
            latest[key_of(row["path"])] = row
        else:
            _drop_revoked(latest, row)
    return {key: row for key, row in latest.items() if not str(row.get("error") or "").strip()}


def checkpoint_attempts(path: Path, project: Callable[[Dict[str, Any]], Any] = lambda row: row) -> Dict[str, Any]:
    """Each sheet's last attempt in a reading's checkpoint as ``project(row)``, keyed by its path as written (failed
    attempts too), for the progress Results shows and the count of a kept stage. A row a later line revoked (ADR-059:
    the graphics card was caught giving wrong answers; its sheets are read again) is left out unless a row of that
    sheet came after it, as the reader's continue, the finish's keep and ``write_in_order`` leave it out. Only a
    checkpoint with such a line costs a resolved path a row."""
    from src.generic.hw_runloop import revoked_keys

    latest: Dict[str, Tuple[int, Any]] = {}
    revoked_at: Dict[str, int] = {}
    if not Path(path).is_file():
        return {}
    with Path(path).open("r", encoding="utf-8", errors="ignore") as handle:
        for seq, line in enumerate(handle):
            try:
                row = json.loads(line)
            except (TypeError, json.JSONDecodeError):
                continue  # a half-written last line
            if isinstance(row, dict) and row.get("path"):
                latest[str(row["path"])] = (seq, project(row))
            else:
                for key in revoked_keys(row) or ():
                    revoked_at[key] = seq
    if revoked_at:
        latest = {written: kept for written, kept in latest.items() if revoked_at.get(_path_key(written), -1) < kept[0]}
    return {written: kept[1] for written, kept in latest.items()}

def _drop_revoked(latest: Dict[str, Any], line: Any) -> None:
    """A checkpoint line that takes back earlier rows (a graphics card's wrong answer, ADR-059): drop them."""
    from src.generic.hw_runloop import revoked_keys

    for key in revoked_keys(line) or ():
        latest.pop(key, None)


def keep_partial_results(stage_dir: Path, run_dir: Path) -> Tuple[int, int]:
    """Keep what a reading stopped part-way had already read.

    The final ``handwriting.jsonl`` is only written after a full pass. When the
    reading stopped early (Stop handwriting only, a crash), the rows read so far
    exist only in the stage folder's checkpoint: write them into the run record
    as ``handwriting.jsonl`` (the values show in Results now) and copy the
    checkpoint beside it, so "Continue reading handwriting" resumes without
    reading, or paying Gemini for, those sheets again.

    Returns ``(read, failed)`` sheet counts; ``(0, 0)`` when nothing was read.
    """
    checkpoint = Path(stage_dir) / CHECKPOINT_FILE
    if not checkpoint.is_file():
        return 0, 0
    latest: Dict[str, Dict[str, Any]] = {}
    for line in checkpoint.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            row = json.loads(line)
        except (TypeError, json.JSONDecodeError):
            continue  # a half-written last line
        if isinstance(row, dict) and row.get("path"):
            latest[_path_key(row["path"])] = row
        else:
            _drop_revoked(latest, row)
    if not latest:
        return 0, 0
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    from src.generic.patient_io import replace_patiently

    # Written beside, then put in place (a reader never sees half a file; a replace refused while Results reads the
    # file is tried again, about 9.5 s).
    target = run_dir / CHECKPOINT_FILE
    copied = run_dir / (CHECKPOINT_FILE + ".tmp")
    copied.write_bytes(checkpoint.read_bytes())
    end_partial_line(copied)
    replace_patiently(copied, target)
    temp = run_dir / (FINAL_FILE + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in latest.values():
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())  # whole on the disk before it is the record's (the run's finish, review F2)
    replace_patiently(temp, run_dir / FINAL_FILE)
    failed = sum(1 for row in latest.values() if str(row.get("error") or "").strip())
    return len(latest) - failed, failed


def iter_rows(path: Path) -> Iterator[Dict[str, Any]]:
    """``read_rows`` a row at a time: the same rows (a line of the file is cut as ``str.splitlines`` cuts the whole
    text), without the file or its rows held in memory. The file is open until the last row is taken."""
    try:
        handle = Path(path).open("r", encoding="utf-8", errors="ignore")
    except FileNotFoundError:
        return
    with handle:
        for text in handle:
            for line in text.splitlines():
                try:
                    row = json.loads(line)
                except (TypeError, json.JSONDecodeError):
                    continue
                if isinstance(row, dict) and row.get("path"):
                    yield row


def read_rows(path: Path) -> List[Dict[str, Any]]:
    """Every row of a handwriting file in file order ([] when it is missing; a half-written line is skipped)."""
    return list(iter_rows(path))


def planned_columns(zones: Sequence[Dict[str, Any]]) -> set:
    """The output columns a reading of ``zones`` writes."""
    return {str(output.get("name")) for zone in zones for output in (zone.get("outputs") or [{"name": zone.get("name")}])}


def carried_values(final_path: Path, planned: set, key_of: Optional[KeyOf] = None) -> Dict[str, Dict[str, Any]]:
    """Per sheet, the values (and unclear flags) of the columns a reading does not read, from
    the run's ``handwriting.jsonl`` ({} when there is none or every column is read). ``key_of``: as ``load_checkpoint``;
    a row with nothing to carry needs its key only to drop an earlier row's values of the same sheet."""
    key_of = key_of or _path_key
    from src.generic.correction import AI_KEY

    carried: Dict[str, Dict[str, Any]] = {}
    for row in read_rows(final_path):
        values = {column: value for column, value in (row.get("values") or {}).items() if column not in planned}
        # AI's verdict on the sheet's correction window and its corrected values (ADR-066, ADR-068) are not handwriting:
        # no reading of the boxes makes them again, so a reading keeps them (before ADR-068 a reading of the batch's
        # handwriting again dropped AI's verdict, and the Correction fell back to the local check's).
        verdict = row.get(AI_KEY) if isinstance(row.get(AI_KEY), dict) else None
        if values or verdict:
            uncertain = [column for column in row.get("uncertain") or [] if column in values]
            crossed = [column for column in row.get("crossed") or [] if column in values]
            ai_boxed = [column for column in row.get("aiBoxed") or [] if column in values]
            disagree = {column: text for column, text in (row.get("disagree") or {}).items() if column in values}
            # A batch read before ADR-064: its printed values are not read again, nor is its check (ADR-055) made again.
            marked = [column for column in row.get("marked") or [] if column in values]
            carried[key_of(row["path"])] = {
                "values": values, "uncertain": uncertain, **({"crossed": crossed} if crossed else {}),
                **({"aiBoxed": ai_boxed} if ai_boxed else {}), **({"disagree": disagree} if disagree else {}),
                **({"marked": marked} if marked else {}), **({AI_KEY: copy.deepcopy(verdict)} if verdict else {}),
            }
        elif carried:
            carried.pop(key_of(row["path"]), None)
    return carried


def keep_earlier_values(run_dir: Path, earlier: Sequence[Dict[str, Any]]) -> int:
    """After reading every sheet again, a sheet whose new reading failed keeps its earlier values.

    ``earlier``: the rows from before the pass, oldest first (the last
    error-free row of a sheet counts). Where the new row in handwriting.jsonl
    has an error and the sheet had an error-free row before, that row is
    written back into handwriting.jsonl and appended to the checkpoint (so it
    stays the sheet's last attempt and is not read again). Returns how many
    sheets kept their earlier values.
    """
    run_dir = Path(run_dir)
    good: Dict[str, Dict[str, Any]] = {}
    for row in earlier:
        if row.get("path") and not str(row.get("error") or "").strip():
            good[_path_key(row["path"])] = row
    final_path = run_dir / FINAL_FILE
    if not good or not final_path.is_file():
        return 0
    rows: List[Dict[str, Any]] = []
    kept: List[Dict[str, Any]] = []
    for row in read_rows(final_path):
        previous = good.get(_path_key(row["path"])) if str(row.get("error") or "").strip() else None
        if previous is not None:
            row = previous
            kept.append(previous)
        rows.append(row)
    if not kept:
        return 0
    from src.generic.patient_io import replace_patiently

    temp = final_path.with_suffix(".jsonl.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    replace_patiently(temp, final_path)  # refused while Results reads handwriting.jsonl: tried again
    checkpoint = run_dir / CHECKPOINT_FILE
    end_partial_line(checkpoint)
    with checkpoint.open("a", encoding="utf-8", newline="\n") as handle:
        for row in kept:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(kept)


def ai_zone_crops(image: np.ndarray, page_to_original: np.ndarray, zones: Sequence[Dict[str, Any]], page_dimensions: Sequence[int]) -> List[np.ndarray]:
    """The pictures of the AI zones, cut from the original scan (one cut for every caller)."""
    from src.generic.icr import crop_comb

    return [
        crop_comb(image, page_to_original, zone["rect"], zone.get("boxes", 1))[0]
        if zone.get("kind") == "icr" else
        crop_zone(image, page_to_original, zone, page_dimensions, pad=0.02, max_side=MAX_ZONE_SIDE)
        for zone in zones
    ]


def offline_target_crops(image: np.ndarray, page_to_original: np.ndarray, targets: Sequence[Tuple[str, Any, str]]) -> List[np.ndarray]:
    """The pictures the offline reader reads, one per value (``local_text_targets``)."""
    return [geometry.warp_page_rect(image, page_to_original, rect, max_side=LOCAL_MAX_SIDE) for _, rect, _ in targets]


# -- Sheets straightened by the bubble workers -----------------------------------
#
# In a run with handwriting, the bubble workers straighten every sheet anyway;
# they leave how (the page -> scan matrix) in the stage folder, one small file
# per sheet, so this reader only opens the scan and cuts its boxes instead of
# straightening the sheet a second time. Measured 7 October 2026: straightening
# 84 ms a sheet, opening the scan 7.8 ms, cutting a box 0.5 ms; with the second
# straightening, an AI reading at 268 at once slowed the bubble reading by 46%
# (1,200 sheets, 24 workers). A sheet without a matrix (markers not found, a
# stopped or older bubble reader) is straightened here, as before. The boxes
# are cut from the same scan with the same matrix, so they are identical.

STAGE_DONE = ".done"  # written by the bubble reading once every sheet was handed over (also after a failure)
STAGE_FIRST_WAIT = 120.0  # seconds to wait for the first sheet
STAGE_IDLE_WAIT = 30.0  # seconds without a new sheet before the rest are straightened here


def stage_signature(page_dimensions: Sequence[int]) -> str:
    return json.dumps({"page": [int(v) for v in page_dimensions]})


def stage_file(folder: Path, path: object, key: Optional[str] = None) -> Path:
    """The stage file of a sheet, named after its key (``key``: the sheet's ``path_key`` when the caller has it)."""
    key = _path_key(path) if key is None else key
    return Path(folder) / (hashlib.sha1(key.encode("utf-8")).hexdigest()[:24] + ".json")


def write_stage(folder: Path, path: object, page_dimensions: Sequence[int], page_to_original: np.ndarray) -> None:
    """Bubble worker: leave how this sheet was straightened (written whole, then renamed).

    Full precision (JSON keeps every float exactly), so the boxes cut with it
    are the ones this reader would cut after straightening the sheet itself."""
    data = {"signature": stage_signature(page_dimensions), "M": [float(value) for value in np.asarray(page_to_original).reshape(-1)]}
    target = stage_file(folder, path)
    temp = target.with_name(f"{target.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temp, target)


def write_stage_failure(folder: Path, path: object) -> None:
    """Bubble worker: this sheet was not straightened (the reader tries itself and reports why)."""
    stage_file(folder, path).with_suffix(".fail").touch()


def mark_stage_done(folder: Path) -> None:
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / STAGE_DONE).write_text("done", encoding="utf-8")
    except OSError:
        pass


def recorded_matrix(row: Dict[str, Any]) -> Optional[Tuple[str, np.ndarray]]:
    """How the run straightened one sheet, from its record row: (the scan's fingerprint when it was processed, page ->
    scan matrix), or None (not straightened, or a record written before 7 October 2026, which has no fingerprint)."""
    values, scan = row.get("M"), row.get("scan")
    if not scan or not isinstance(values, list) or len(values) != 9:
        return None
    try:
        matrix = np.asarray(values, dtype=np.float64).reshape(3, 3)
    except (TypeError, ValueError):
        return None
    return (str(scan), matrix) if np.isfinite(matrix).all() else None


def recorded_matrices(sheets_path: Path, key_of: Optional[KeyOf] = None) -> Dict[str, Tuple[str, np.ndarray]]:
    """Reading a processed batch again (Results): path key -> (the scan's fingerprint
    when it was processed, page -> scan matrix), from the run record.

    The record keeps both for as long as the results folder exists; a sheet is
    reused only while its scan is unchanged (``scan_fingerprint``). Records
    written before 7 October 2026 have no fingerprint: those sheets are
    straightened again. ``key_of``: as ``load_checkpoint``. The record is read a row at a time and only these are
    kept: read whole, 2.8 lakh sheets took about 5 GB for a moment (ADR-074)."""
    key_of = key_of or _path_key
    saved: Dict[str, Tuple[str, np.ndarray]] = {}
    for row in iter_rows(sheets_path):
        found = recorded_matrix(row)
        if found is not None:
            saved[key_of(row["path"])] = found
    return saved


class StagedMatrices:
    """Handwriting reader: how the bubble workers straightened each sheet (files in ``folder``).

    One thread lists the folder every 50 ms; ``take`` waits for a sheet's file
    until the bubble reading is done (``STAGE_DONE``) or nothing new arrived
    for a while, then returns None and the caller straightens the sheet itself.
    """

    def __init__(self, folder: Path, page_dimensions: Sequence[int]) -> None:
        self.folder = Path(folder)
        self.signature = stage_signature(page_dimensions)
        self.used = 0
        self.fallback = 0
        self._cond = threading.Condition()
        self._names: set = set()
        self._finished = False
        self._closed = False
        self._done_seen = False
        self._started = time.monotonic()
        self._last_new: Optional[float] = None
        self._thread = threading.Thread(target=self._watch, name="crator-staged-sheets", daemon=True)
        self._thread.start()

    def _watch(self) -> None:
        while True:
            listed = time.monotonic()
            try:
                names = {entry.name for entry in os.scandir(self.folder)}
            except OSError:
                names = set()
            now = time.monotonic()
            with self._cond:
                if self._closed:
                    return
                new = names - self._names
                if new:
                    self._names |= new
                    self._last_new = now
                quiet = now - (self._last_new if self._last_new is not None else self._started)
                limit = STAGE_IDLE_WAIT if self._last_new is not None else STAGE_FIRST_WAIT
                self._done_seen = STAGE_DONE in names
                if self._done_seen or quiet > limit:
                    self._finished = True
                self._cond.notify_all()
                if self._finished:
                    return
            # Listing costs about 1 ms per 1,000 files (inspection P4): wait at least 20 times as long
            # as the listing took, so a folder with thousands of waiting sheets never keeps a core
            # busy; a folder of up to about 2,500 files is still listed every 50 ms.
            time.sleep(max(0.05, 20 * (now - listed)))

    def wait_done(self) -> bool:
        """Wait until the watch ends; True when the bubble reading said it is done (``STAGE_DONE``)."""
        with self._cond:
            while not self._finished and not self._closed:
                self._cond.wait(0.5)
            return self._done_seen

    def take(self, path: object, key: Optional[str] = None) -> Optional[np.ndarray]:
        """The page -> scan matrix of this sheet, or None (straighten it here). ``key``: the sheet's key, when known."""
        target = stage_file(self.folder, path, key)
        failed = target.with_suffix(".fail").name
        with self._cond:
            while target.name not in self._names and failed not in self._names and not self._finished:
                self._cond.wait(0.5)
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
            if data.get("signature") != self.signature:
                raise ValueError("straightened for another page size")
            matrix = np.asarray(data["M"], dtype=np.float64).reshape(3, 3)
            if not np.isfinite(matrix).all():
                raise ValueError("unusable matrix")
        except Exception:  # missing (no markers, not handed over) or unusable: straighten here
            with self._cond:
                self.fallback += 1
            return None
        try:
            target.unlink()
        except OSError:
            pass
        with self._cond:
            self.used += 1
        return matrix

    def close(self) -> None:
        with self._cond:
            self._closed = True
            done = self._done_seen or (self.folder / STAGE_DONE).exists()
        self._thread.join(timeout=1.0)
        if done:  # the bubble reading has finished: nothing more will arrive
            import shutil

            shutil.rmtree(self.folder, ignore_errors=True)


class _Aligner:
    """Straightens sheets before their zones are cut (one template shared by all threads)."""

    def __init__(self, snapshot_path: Path, template_dir: Path, document: Dict[str, Any], resource_config: Optional[Path]):
        self.snapshot_path = snapshot_path
        from src.generic.frame_check import LazyReference

        self._frame_reference = LazyReference(snapshot_path.parent, template_dir)
        self.config = build_tuning_config(template_dir, document, resource_config)
        self.page_dimensions = [int(document["pageDimensions"][0]), int(document["pageDimensions"][1])]
        self.meta = document.get("crator") or {}
        self.uses_markers = any(p.get("name") == "CropOnMarkers" for p in document.get("preProcessors", []))
        self.legacy = self.meta.get("validation") == "legacy"
        self._template = None
        self._lock = threading.Lock()

    def template(self):
        with self._lock:
            if self._template is None:
                from src.engine import SheetTemplate

                self._template = SheetTemplate(self.snapshot_path, self.config)
            return self._template

    def crops(self, path: Path, zones: Sequence[Dict[str, Any]]) -> List[np.ndarray]:
        image, page_to_original = self.align(path)
        return self.zone_crops(image, page_to_original, zones)

    def zone_crops(self, image: np.ndarray, page_to_original: np.ndarray, zones: Sequence[Dict[str, Any]]) -> List[np.ndarray]:
        return ai_zone_crops(image, page_to_original, zones, self.page_dimensions)

    def align(self, path: Path) -> Tuple[np.ndarray, np.ndarray]:
        """(original gray image, page -> original matrix) for one sheet."""
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise HandwritingError("Image could not be opened")
        straightened, action, detail = straighten_checked(
            self.template(), image, path, uses_markers=self.uses_markers, legacy=self.legacy,
            page_dimensions=self.page_dimensions, reference=self._frame_reference,
        )
        if straightened is None:
            raise HandwritingError("Alignment markers not found" + (": " + detail if action == "refuse" else ""))
        page_matrix = geometry.original_to_page(straightened.matrix, straightened.shape, self.page_dimensions)
        page_to_original = geometry.invert(page_matrix)
        if page_to_original is None:
            raise HandwritingError("Alignment failed")
        return image, page_to_original


def merge_ai_answer(
    row: Dict[str, Any],
    values: Dict[str, str],
    uncertain: Sequence[str],
    replace: Sequence[str],
    flagged: set,
    boxed: Sequence[str] = (),
    mobile: Sequence[str] = (),
    hints: Optional[Dict[str, str]] = None,
    emails: Sequence[str] = (),
) -> List[str]:
    """Lay AI's answer for one sheet over its offline row (in place); returns the columns resolved.

    ``replace``: the values AI was asked; ``flagged``: those the offline reader was unsure of
    (``handwriting_plan.unsure_columns``); ``boxed``: boxed-character fields among them; ``mobile``:
    the values that are mobile numbers (``fields.mobile_columns``). The same for the unsure-AI pass
    and a Google batch (``ai_batch``).

    * A value AI read replaces the offline reading (AI's own doubt keeps it flagged).
    * An empty answer keeps the offline reading and its flag (nothing is lost), unless AI is sure the
      box is empty and the offline reader read nothing or a mere mark in it (``AI_BLANK_OVER``
      characters): then it is blank, no longer flagged (a box drawn taller than its printed line
      stayed "unclear" after AI, owner 1 November 2026).
    * A value the offline reader was sure of, asked only because its box is set to AI, takes AI's
      reading like the others. When AI reads nothing in it, the offline reading stays; it is flagged
      if AI is unsure, or if the offline reader read more than a mark there: the two readers
      disagree, and that is never decided silently.
    * A mobile number the offline reader was sure of that AI reads as another number keeps AI's
      reading and is flagged with the offline reading in its note (``disagree``; owner, 9 November
      2026: on 1,000 MBDL001 sheets AI changed 13 sure numbers, 7 of them to a wrong one).
    * ``emails`` (``fields.email_columns``): AI's e-mail addresses tidied (``value_checks.tidy_email``), and ``hints``
      (``{e-mail column: lender}``, ``name_hint.hint_columns``): one doubtful letter of AI's e-mail may be settled by
      AI's reading of the lender, with the offline row's doubtful letters (``name_hint.settle``). A value changed so
      keeps AI's own reading in the row (``aiRead``): never silently (ADR-062).
    """
    answer = values
    values = tidy_emails(values, [column for column in emails if column in replace])
    values = settle_letters(row, values, uncertain, replace, hints)
    keep_ai_reading(row, answer, values, replace)
    replaced = [column for column in replace if str(values.get(column) or "").strip()]
    offline = row.get("values") or {}
    emptied = [
        column for column in replace
        if column in flagged and column not in replaced and column not in uncertain and column not in boxed
        and len(str(offline.get(column) or "").strip()) <= AI_BLANK_OVER
    ]
    doubted = [
        column for column in replace
        if column not in flagged and column not in replaced
        and (column in uncertain or len(str(offline.get(column) or "").strip()) > AI_BLANK_OVER)
    ]
    from src.generic.value_checks import mobile_digits

    disagree = dict(row.get("disagree") or {})
    for column in replaced:
        # The offline reading to compare with: the one a disagreement already keeps (the cell holds AI's
        # reading by then: the same answer laid over again, after a stop part-way, must not lose the flag).
        before = disagree.pop(column, None)
        reading = before if before is not None else offline.get(column)
        if column in mobile and column not in flagged and mobile_digits(reading) != mobile_digits(values[column]):
            disagree[column] = str(reading or "")
    for column in replaced:
        row.setdefault("values", {})[column] = values[column]
    for column in emptied:
        row.setdefault("values", {})[column] = ""
        disagree.pop(column, None)
    resolved = replaced + emptied
    if disagree:
        row["disagree"] = disagree
    else:
        row.pop("disagree", None)
    row["aiBoxed"] = sorted(set(row.get("aiBoxed") or []) | (set(replaced) & set(boxed)))
    old_uncertain = [column for column in row.get("uncertain") or [] if column not in resolved]
    row["uncertain"] = list(dict.fromkeys(old_uncertain + [column for column in replaced if column in uncertain] + doubted))
    row["crossed"] = [column for column in row.get("crossed") or [] if column not in resolved]
    return resolved


class PrintedCheck:
    """The printed-details zones of a template and what the check needs for them: the template's own picture
    (its print, ``crator.reference``) and the other zones inside each (src/generic/printed_check.py)."""

    def __init__(self, document: Dict[str, Any], template_dir: Path) -> None:
        from src.generic.handwriting_plan import printed_zone

        meta = document.get("crator") or {}
        self.zones = [copy.deepcopy(zone) for zone in meta.get("zones") or [] if printed_zone(zone)]
        self.others = [zone for zone in meta.get("zones") or [] if not printed_zone(zone)]
        self._parts: Dict[Tuple[int, Tuple[int, ...]], Any] = {}  # the template picture's part of the check, per zone
        self.reference: Optional[np.ndarray] = None
        if self.zones:
            name = str(meta.get("reference") or "reference.jpg")
            picture = Path(template_dir) / name
            if picture.is_file():
                self.reference = cv2.imread(str(picture), cv2.IMREAD_COLOR)

    def columns(self) -> List[str]:
        return [output["name"] for zone in self.zones for output in zone.get("outputs") or []]

    def labels(self) -> Dict[str, str]:
        return {output["name"]: output["label"] for zone in self.zones for output in zone.get("outputs") or [] if output.get("label")}

    def marked(self, path: Path, page_to_original: np.ndarray) -> List[str]:
        """The values of the zones a student wrote on, for one sheet (none when the scan cannot be opened)."""
        from src.generic.printed_check import marks, page_crop, template_part, value_rects_in

        image = cv2.imread(str(path), cv2.IMREAD_COLOR)
        if image is None or not self.zones:
            return []
        found: List[str] = []
        for index, zone in enumerate(self.zones):
            x, y, w, h = zone["rect"]
            crop = page_crop(image, page_to_original, zone["rect"])
            inside = [other["rect"] for other in self.others if _overlaps(other["rect"], zone["rect"])] + list(zone.get("ignore") or [])
            ignore = [[r[0] - x, r[1] - y, r[2], r[3]] for r in inside]
            rects = value_rects_in(zone, (x, y))
            key = (index, tuple(crop.shape[:2]))
            if key not in self._parts:  # the same for every sheet (ADR-059); threads may make it twice, never differently
                reference = page_crop(self.reference, np.eye(3), zone["rect"]) if self.reference is not None else None
                self._parts[key] = template_part(reference, crop.shape[:2], rects)
            if marks(crop, rects, ignore, None, self._parts[key])["marked"]:
                found.extend(output["name"] for output in zone.get("outputs") or [])
        return found


def _overlaps(rect: Sequence[float], other: Sequence[float]) -> bool:
    x, y, w, h = rect
    ox, oy, ow, oh = other
    return x < ox + ow and ox < x + w and y < oy + oh and oy < y + h


def snapshot_aligner(output_dir: Path, template_path: Path, document: Dict[str, Any], resource_config: Optional[Path]) -> "_Aligner":
    """An aligner for a reading of a processed batch, from a copy of its template beside the readings
    (``handwriting_template``), so a template edited meanwhile does not change how sheets are cut."""
    snapshot_dir = output_dir / "handwriting_template"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    for item in template_path.parent.iterdir():
        if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME, template_path.name) and item.stat().st_size <= 25 * 1024 * 1024:
            (snapshot_dir / item.name).write_bytes(item.read_bytes())
    snapshot_path = write_template(snapshot_dir, document, protect=True if template_path.name == LOCKED_NAME else None, indent=None)
    return _Aligner(snapshot_path, template_path.parent, document, resource_config)


def asked_zones(zones: Sequence[Dict[str, Any]], asked: Sequence[str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """The zones of a request that asks ``asked`` (each with only those values), and the boxed-character
    fields among them (``{column: BoxedAiField}``: asked as one value with the field's hint)."""
    from src.generic.ai_boxed import BoxedAiField

    sheet_zones: List[Dict[str, Any]] = []
    boxed: Dict[str, Any] = {}
    for zone in zones:
        target = copy.deepcopy(zone)
        outputs = zone.get("outputs") or [{"name": zone["name"]}]
        target["outputs"] = [output for output in outputs if output["name"] in asked]
        if not target["outputs"]:
            continue
        if zone.get("kind") == "icr":
            field = BoxedAiField.from_zone(zone)
            boxed[zone["name"]] = field
            target["outputs"] = [{"name": zone["name"], "hint": field.hint}]
        sheet_zones.append(target)
    return sheet_zones, boxed


def _run_ai_unsure_extraction(
    input_dir: Path,
    output_dir: Path,
    template_path: Path,
    document: Dict[str, Any],
    info_threads: int,
    resource_config: Optional[Path],
    extractor: Optional[GeminiZoneExtractor],
    record_path: Optional[Path],
    demo_hashes=None,
) -> Dict[str, Any]:
    """Explicitly ask AI about the sheets with flagged offline values.

    Every selected sheet is one request: every value of its handwriting boxes
    set to AI, and the flagged values of boxes set to Offline and of
    boxed-character fields (``handwriting_plan.asked_columns``); corrected
    columns are never asked. Boxed answers must also fit the offline field's
    value rules.
    """
    from src.generic.handwriting_plan import ai_unsure_zones, asked_columns, unsure_columns
    from src.generic.runstore import load_run

    from src.generic.fields import mobile_columns

    final_path = output_dir / FINAL_FILE
    from src.generic.patient_io import file_digest_hex

    try:
        started_from = file_digest_hex(final_path)  # before its rows are read: the file this merge starts from
    except OSError:
        started_from = ""
    rows = read_rows(final_path)
    zones = ai_unsure_zones(document.get("crator"))
    mobile = mobile_columns(document.get("crator"))
    from src.generic.name_hint import hint_columns

    from src.generic.handwriting_plan import not_read_columns

    hints = {column: lender for column, lender in hint_columns(document.get("crator")).items()
             if column not in set(not_read_columns(document.get("crator")))}  # ADR-062; never a value not read (ADR-061)
    from src.generic.fields import email_columns

    emails = email_columns(document.get("crator"))
    _summary, current_sheets = load_run(output_dir.parent)
    by_path = {_path_key(row.get("path")): row for row in rows}
    selected: List[Tuple[Dict[str, Any], List[str], set]] = []
    for sheet in current_sheets:
        flagged = unsure_columns(sheet, zones)
        replace = sorted(asked_columns(sheet, zones, flagged))
        row = by_path.get(_path_key(sheet.get("path")))
        if row is None:
            row = {"path": sheet["path"], "rel": sheet.get("rel", ""), "values": {}, "uncertain": [], "crossed": [], "error": ""}
        if replace:
            selected.append((row, replace, flagged))

    result_path = output_dir / AI_UNSURE_RESULT_FILE
    total = len(selected)
    if not zones or not total:
        result = {"sheetsRead": 0, "boxesReplaced": 0, "failed": 0, "when": datetime.now(timezone.utc).isoformat()}
        result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        emit("CRATOR_CONTACT_PROGRESS processed=0 total=0 failed=0 status=complete")
        return result
    aligner = snapshot_aligner(output_dir, template_path, document, resource_config)
    recorded = recorded_matrices(Path(record_path)) if record_path is not None else {}
    workers = clamp_at_once(info_threads)
    align_pool = ThreadPoolExecutor(max_workers=min(workers, ALIGN_THREADS), thread_name_prefix="crator-align")
    lock = threading.Lock()
    counters = {"processed": 0, "failed": 0, "sheets": 0, "boxes": 0, "boxesRead": 0}
    updates: Dict[str, Dict[str, Any]] = {}

    emit("CRATOR_STAGE status=extracting_contact_info message=Reading unsure handwriting with AI")
    emit(f"CRATOR_CONTACT_PROGRESS processed=0 total={total} failed=0 status=start")

    from src.generic.sheet_files import locations

    where = locations(output_dir.parent)  # the scans where they are now (Processed_files after a move; ADR-057)

    def prepare(path: Path, sheet_zones: List[Dict[str, Any]]) -> List[np.ndarray]:
        saved = recorded.get(_path_key(path))
        found = where.find(path)  # this sheet's own scan, never another file at its place (ADR-057)
        if found is None:
            if os.path.lexists(path):
                raise HandwritingError(SCAN_NOT_AVAILABLE)  # another file at its place: never read for it
            found = (path, "")  # nowhere: the reader says it cannot open it, as before (nothing else is opened)
        scan, as_read = found
        if saved is not None and saved[0] == as_read:
            image = cv2.imread(str(scan), cv2.IMREAD_GRAYSCALE)
            if image is None:
                raise HandwritingError("Image could not be opened")
            return aligner.zone_crops(image, saved[1], sheet_zones)
        return aligner.crops(scan, sheet_zones)

    from src.build_info import licensing_enforced

    count_reading = licensing_enforced()

    def work(item: Tuple[Dict[str, Any], List[str], set]) -> Tuple[Dict[str, Any], bool, int, int]:
        base, replace, flagged = item
        boxes_read = 0
        row = copy.deepcopy(base)
        if demo_hashes is not None and not _demo_image_matches(Path(row["path"]), demo_hashes, where.locate(row["path"]) or False):
            row.update(error=IMAGE_CHANGED, imageChanged=True)
            return row, False, 0, boxes_read
        try:
            sheet_zones, boxed = asked_zones(zones, replace)
            reader = extractor or GeminiZoneExtractor(os.environ.get("GEMINI_API_KEY", ""), sheet_zones, instructions=ai_instructions(document.get("crator")))
            crops = align_pool.submit(prepare, Path(str(base["path"])), sheet_zones).result()
            boxes_read = len(crops) if count_reading else 0
            values, uncertain = reader.extract(crops)
            for column, field in boxed.items():
                values[column] = field.normalize(values.get(column))
            resolved = merge_ai_answer(row, values, uncertain, replace, flagged, list(boxed), mobile, hints, emails)
            return row, True, len(resolved), boxes_read
        except Exception:
            return row, False, 0, boxes_read

    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crator-ai-unsure") as executor:
            futures = {executor.submit(work, item): item for item in selected}
            for future in as_completed(futures):
                row, ok, replaced, boxes_read = future.result()
                with lock:
                    updates[_path_key(row["path"])] = row
                    counters["boxesRead"] += boxes_read
                    counters["processed"] += 1
                    if ok:
                        counters["sheets"] += 1
                        counters["boxes"] += replaced
                    else:
                        counters["failed"] += 1
                    emit(
                        f"CRATOR_CONTACT_PROGRESS processed={counters['processed']} total={total} "
                        f"failed={counters['failed']} status={'success' if ok else 'error'}"
                    )
    finally:
        align_pool.shutdown(wait=True, cancel_futures=True)

    merged = [updates.get(_path_key(row["path"]), row) for row in rows]
    merged.extend(row for key, row in updates.items() if key not in by_path)
    temp = final_path.with_suffix(".jsonl.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in merged:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    from src.generic.finish import FILES_WRITER_WAIT, FilesBusy, files_lock
    from src.generic.patient_io import replace_patiently

    # AI's answers (paid) whole under a name of their own from here on, never only in a .tmp file the next pass writes
    # over: "<kept>.merging" while this merge waits for the batch's files lock (the agent makes it a kept answers file
    # when the merge is stopped), the kept answers file when they cannot go in (the job is told which: agent/api.py puts
    # it in place itself, or says what to do). The name carries the digest of the handwriting.jsonl this merge started
    # from: put in only over that very file, never over rows written since (WP-A's re-check, point 2).
    kept = final_path.with_name(f"{final_path.stem}.ai-answers-{datetime.now():%Y%m%d-%H%M%S}-{started_from or 'unread'}.jsonl")
    merging = kept.with_name(kept.name + ".merging")

    def kept_said() -> None:
        result_path.write_text(json.dumps({"keptAnswers": kept.name, "sheetsRead": counters["sheets"],
                                           "boxesReplaced": counters["boxes"], "failed": counters["failed"]}), encoding="utf-8")

    def keep_aside() -> None:
        os.replace(merging, kept)
        kept_said()

    told = []

    def waiting() -> None:
        if not told:
            told.append(True)
            emit("CRATOR_STAGE status=extracting_contact_info message=Waiting: the result files of this batch are being "
                 "written (the run's finish, Save result files or another CRATOR window); AI's answers go in after that")

    from src.generic import batch_lock

    # The merge's own lock (batch_lock.MERGE_AT) from before the .merging file exists until it is in or kept: the agent
    # adopts a .merging file only when no merge holds it (a merge that died, or was left behind by a closed agent).
    try:
        merge_lock = batch_lock.hold(output_dir.parent, batch_lock.MERGE_AT, wait=FILES_WRITER_WAIT, waiting=waiting,
                                     busy=FilesBusy)
        merge_lock.__enter__()
    except FilesBusy:
        os.replace(temp, kept)  # another merge of this batch past the wait: kept, put in by the guarded path
        kept_said()
        raise
    try:
        os.replace(temp, merging)
        try:
            # The check and the replace under the batch's files lock, which Save result files holds while it writes
            # handwriting.jsonl: nothing is written between them (WP-A's re-check of 0c27c16). MERGE, then FILES.
            with files_lock(output_dir.parent, wait=FILES_WRITER_WAIT, waiting=waiting):
                if (file_digest_hex(final_path) if started_from else "") != started_from:
                    # Written while AI read (Save result files putting the run's handwriting in): rows read before that
                    # never go over it (they would drop what it wrote). Kept aside; the job says so.
                    keep_aside()
                    raise RuntimeError("handwriting.jsonl was written again while AI read the unsure boxes: AI's answers are kept aside")
                replace_patiently(merging, final_path)  # refused while Results reads it: tried again (about 9.5 s)
        except (OSError, FilesBusy):
            keep_aside()  # still held, not readable for the check, or the files still being written past the wait
            raise
    finally:
        merge_lock.__exit__(None, None, None)
    result = {
        "sheetsRead": counters["sheets"], "boxesReplaced": counters["boxes"],
        "failed": counters["failed"], "when": datetime.now(timezone.utc).isoformat(),
    }
    if count_reading:
        result["boxesRead"] = counters["boxesRead"]
    result_path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    emit("CRATOR_STAGE status=complete message=Unsure handwriting AI reading finished")
    return result


FEED_WAIT = 0.02  # s: a sheet whose straightening took longer to arrive waited for the bubble reading (ADR-059 item 33)
READ_ONCE_THREADS_PER_READER = 2  # sheet threads a reader process with printed values read once (ADR-059 item 34)


def _reads_once(meta: Optional[Dict[str, Any]]) -> bool:
    """Whether the template sets any value "read it once" (ADR-061): the sheet threads it needs (the layer may still
    refuse a value; a thread too many costs nothing)."""
    from src.generic.print_reuse import read_once

    return any(read_once(output) for zone in (meta or {}).get("zones") or [] for output in zone.get("outputs") or [])


@every_batch_kept()  # each other batch's move is read once while this reading lasts, not once a sheet (ADR-074)
def run_handwriting_extraction(
    input_dir: Path,
    output_dir: Path,
    template_path: Path,
    info_threads: int = 8,
    resource_config: Optional[Path] = None,
    extractor: Optional[GeminiZoneExtractor] = None,
    local_processes: Optional[int] = None,
    engine: str = "template",
    crops_from: Optional[Path] = None,
    record_path: Optional[Path] = None,
    ticket_path: Optional[Path] = None,
    local_processes_after: Optional[int] = None,
    local_processes_final: Optional[int] = None,  # ADR-059: reader processes once the bubbles AND ``wait_for`` are done
    wait_for: Optional[Path] = None,
    device: Optional[str] = None,  # ADR-059: "auto" (the graphics card when it can read) or "off"; None: as before
    batch_dir: Optional[Path] = None,
    sheet_list: Optional[Path] = None,
    read_once: bool = True,  # ADR-061: printed values set "read it once" are (the Settings switch turns it off)
) -> Dict[str, Any]:
    """Read every handwriting zone of every sheet (see module docstring). ``sheet_list``: the sheets the agent listed
    when the run started (src/generic/sheet_list.py, ADR-056), read instead of listing the folder again.

    ``local_processes``: offline reader processes (None = default_local_processes(),
    0 = read in this process). ``engine``: ``template`` (each zone's own
    engine) or ``local`` (offline: every zone it can read; the others are left
    blank); see ``handwriting_plan``. A zone set to offline is never read with AI.
    ``crops_from``: the stage folder where the bubble workers of the same run
    leave how they straightened each sheet (``StagedMatrices``); this reader
    then only opens the scan and cuts the boxes. Sheets without one are
    straightened here. ``engine`` ``ai-batch`` packs a Google batch into ``batch_dir``
    instead of reading (``ai_batch.prepare_batch``). ``record_path``: reading a processed batch again, the
    run record (``sheets.jsonl``) whose saved straightening is reused for every
    scan unchanged since (``recorded_matrices``). ``local_processes_after``: with
    ``crops_from``, the offline reader processes in all once the bubble reading is
    done (its workers' share of the CPU is then free; owner, 1 November 2026: the
    handwriting finished long after the bubbles).
    """
    from src.build_info import licensing_enforced

    demo_hashes = None
    if licensing_enforced():
        from src.licensing.demo import DemoRunError, TICKET_COUNT_EXIT, TICKET_REQUIRED_EXIT, checked_ticket, require_batch, sheet_records
        from src.licensing.runtime import process_manager
        from src.licensing.store import read_json

        manager = process_manager()
        lease, fp, now = manager.batch_context()
        if lease["type"] == "demo":
            if record_path is not None:
                require_batch(manager, Path(record_path).parent.parent, handwriting=True)
                demo_hashes = {_path_key(row.get("path")): row.get("sha256") for row in sheet_records(Path(record_path).parent)}
            elif ticket_path is not None and crops_from is not None:
                permission = checked_ticket(read_json(Path(ticket_path)), lease, fp, now)
                if len(discover_sheets(Path(input_dir))) > permission["granted"]:
                    raise DemoRunError("demo_folder_changed", TICKET_COUNT_EXIT)
            else:
                raise DemoRunError("demo_ticket_required", TICKET_REQUIRED_EXIT)
    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()
    template_path = template_file(template_path).resolve()
    if not input_dir.is_dir() and record_path is None:  # a processed batch's scans may have moved (ADR-057)
        raise FileNotFoundError(f"Input folder does not exist: {input_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)

    document = compile_template(load_template_document(template_path))
    if engine == "ai-unsure":
        return _run_ai_unsure_extraction(
            input_dir, output_dir, template_path, document, info_threads,
            resource_config, extractor, record_path,
            demo_hashes,
        )
    if engine in ("ai-batch", "ai-batch-checks"):
        if batch_dir is None:
            raise ValueError("Packing a Google batch needs the batch folder (--aiBatchDir)")
        from src.generic.ai_batch import prepare_batch

        cv2.setNumThreads(1)  # as below: the sheets are packed side by side, each by one thread (ADR-074)
        # "ai-batch-checks" (ADR-068): only the correction windows (the run read its boxes with AI while reading).
        return prepare_batch(output_dir, template_path, document, info_threads, resource_config, record_path, Path(batch_dir), demo_hashes,
                             checks_only=engine == "ai-batch-checks")
    cv2.setNumThreads(1)  # this process's OpenCV work is many small pieces in many threads (ADR-059: 28 threads cost a core)
    from src.generic.handwriting_plan import not_read_columns, plan_zones

    zones, offline, skipped = plan_zones(document.get("crator"), engine)
    not_read = not_read_columns(document.get("crator"))  # ADR-061: never read (offline or AI), blank and marked
    from src.build_info import licensing_enforced

    reading_counts_enabled = licensing_enforced()
    if skipped:
        names = ", ".join(str(zone.get("name") or zone.get("id")) for zone in skipped)
        emit(f"CRATOR_STAGE status=extracting_contact_info message=Left blank (only AI can read them): {names}")
    final_path = output_dir / FINAL_FILE
    checkpoint_path = output_dir / CHECKPOINT_FILE
    if not zones and not offline:
        if not final_path.exists():  # never empty the values a run already has
            final_path.write_text("", encoding="utf-8")
        message = "No handwriting zone this reader can read" if skipped else "No handwriting zones in this template"
        emit(f"CRATOR_STAGE status=complete message={message}")
        return {"total": 0, "failed": 0}

    # Reading a run again with a reader that reads fewer boxes (offline after AI:
    # a box that holds several values is not read offline): the columns this
    # reading does not read keep the values the run has (written into each new
    # row, so the checkpoint keeps them for a later retry too).
    planned = planned_columns(zones + offline)
    # Each sheet's key, worked out once in this reading and kept (``SheetKeys``): a new reading works out none before
    # its first sheet is read, a reading that continues one works out each sheet's once before it (ADR-056 addendum).
    keys = SheetKeys()
    carried = carried_values(final_path, planned | set(not_read), keys)  # a value not read keeps no earlier value or flag

    if zones and extractor is None:
        extractor = GeminiZoneExtractor(os.environ.get("GEMINI_API_KEY", ""), zones, instructions=ai_instructions(document.get("crator")))

    snapshot_dir = output_dir / "handwriting_template"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    for item in template_path.parent.iterdir():
        if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME, template_path.name) and item.stat().st_size <= 25 * 1024 * 1024:
            (snapshot_dir / item.name).write_bytes(item.read_bytes())
    snapshot_path = write_template(snapshot_dir, document, protect=True if template_path.name == LOCKED_NAME else None, indent=None)
    aligner = _Aligner(snapshot_path, template_path.parent, document, resource_config)

    where = None
    if sheet_list is not None:
        from src.generic.sheet_list import drop_excluded, read_sheet_list

        sheets = drop_excluded(read_sheet_list(sheet_list), [snapshot_dir / "omr_marker.jpg"])
    elif record_path is not None and crops_from is None:
        # Reading a processed batch again (Results): the batch's own sheets from its record, at their place now
        # (Processed_files after a move). Listing the scans folder again read sheets of other batches (and paid AI for
        # them) and dropped this batch's rows of sheets no longer there (ADR-057).
        from src.generic.sheet_files import locations

        where = locations(Path(record_path).parent.parent)
        sheets = [Path(str(row["path"])) for row in read_rows(Path(record_path))]
    else:
        sheets = discover_sheets(input_dir, [snapshot_dir / "omr_marker.jpg"])
    if demo_hashes is not None:
        sheets = [path for path in sheets if keys(path) in demo_hashes]
    total = len(sheets)
    end_partial_line(checkpoint_path)
    done = load_checkpoint(checkpoint_path, keys)
    if demo_hashes is not None:
        for path in sheets:
            if not _demo_image_matches(path, demo_hashes, (where.locate(path) or False) if where is not None else None):
                done.pop(keys(path), None)
    workers = clamp_at_once(info_threads)
    local_reader: Optional[LocalZoneReader] = None
    reuse = None  # ADR-061: printed values read once (src/generic/print_reuse.py), set below
    refused: Dict[str, str] = {}  # ... and the values set so that are not, with why
    after = 0  # offline reader processes once the bubble reading is done (0: no more)
    final = 0  # ... and once the JPG copies are done too (ADR-059)
    # Nothing read before (a new reading, the usual case): every sheet is to read, and no key is needed yet. Else each
    # sheet's key is worked out here, once (a row's key read just above is not worked out again for its sheet).
    pending_count = sum(1 for path in sheets if keys(path) not in done) if done else total
    from src.generic.hw_runloop import Revocation

    revocation = Revocation()  # a card that gives a wrong answer: what it read unchecked is read again (ADR-059)
    if device is not None:
        from src.generic.hw_card import DEVICE_FILE

        (output_dir / DEVICE_FILE).unlink(missing_ok=True)  # what read an earlier reading is not this one's
    if offline and pending_count:
        processes = default_local_processes() if local_processes is None else max(0, int(local_processes))
        if pending_count < 4:
            processes = 0  # starting worker processes costs more than a few sheets
        from src.generic.handwriting_plan import printed_columns

        card_args = {}
        if device is not None:
            from src.generic.hw_card import device_line, write_device_file

            def device_changed(record) -> None:
                if getattr(record, "wrong", False):
                    revocation.card_wrong()  # first: the card's unchecked rows no longer count (ADR-059)
                emit(f"CRATOR_HW_DEVICE message={device_line(record)}")
                write_device_file(output_dir, record)

            card_args = {"device": device, "pending": pending_count, "on_device": device_changed}
        from src.generic.name_hint import hint_columns

        reader_args = dict(card_args)
        hinted_values = sorted(set(hint_columns(document.get("crator"))) - set(not_read))  # ADR-061: not a value not read
        if hinted_values:  # ADR-062: the e-mail values that take a hint, whose lines keep their doubtful letters
            reader_args["hinted"] = hinted_values
        local_reader = LocalZoneReader(offline, min(processes, pending_count), printed_columns(document.get("crator")), **reader_args)
        # Sheet threads only align and cut crops; keep enough of them to feed
        # every reader process, those added after the bubble reading too.
        after = int(local_processes_after or 0) if crops_from is not None and local_reader.processes else 0
        final = max(after, int(local_processes_final or 0)) if after else 0
        readers = max(local_reader.processes, after, final)
        workers = max(workers, min(24, readers + 2))
        if read_once and _reads_once(document.get("crator")):
            # ADR-061 / ADR-059 item 34: a sheet spends longer in its thread before a reader takes it (the printed-details
            # check, each box compared with the prints): READ_ONCE_THREADS_PER_READER threads a reader keep them fed
            # (measured, 16 readers: 18 threads 22.7 sheets a second, 32 threads 31.2). Whether the card reads or not.
            workers = max(workers, min(64, READ_ONCE_THREADS_PER_READER * readers + 2))
        if getattr(local_reader, "card", None) is not None:
            # The card batches lines across sheets: more sheets waiting on it at once, and some read beside it (hybrid).
            workers = max(workers, 64 + max(local_reader.processes, after, final))
    # Aligning holds a whole page and a template copy per thread, so it runs on
    # at most ALIGN_THREADS threads (src/utils/ai_rate.py); only the small crops
    # wait for an AI answer, however many requests are allowed at once.
    align_pool = ThreadPoolExecutor(max_workers=min(workers, ALIGN_THREADS), thread_name_prefix="crator-align")
    staged = StagedMatrices(Path(crops_from), aligner.page_dimensions) if crops_from is not None and pending_count else None
    grower: Optional[threading.Thread] = None
    recorded = recorded_matrices(Path(record_path), keys) if record_path is not None and pending_count else {}
    straightened = {"before": 0, "here": 0}  # sheets straightened by the bubble reading (now or when processed) / here
    lock = threading.Lock()
    counters = {"processed": 0, "failed": 0}
    results: Dict[str, Dict[str, Any]] = {}
    for path in (sheets if done else ()):  # the sheets read before (none in a new reading)
        key = keys(path)
        if key in done:
            results[key] = done[key]
            # The explicit AI pass can be newer than this ordinary-read checkpoint.
            # Boxed fields are outside this reader's plan: keep their current overlay.
            keep = carried.get(key) or {}
            ai_boxed = keep.get("aiBoxed") or []
            if ai_boxed:
                results[key]["values"].update({column: keep["values"][column] for column in ai_boxed})
                results[key]["aiBoxed"] = list(ai_boxed)
                results[key]["uncertain"] = [column for column in results[key].get("uncertain") or [] if column not in ai_boxed]
                results[key]["uncertain"].extend(column for column in keep["uncertain"] if column in ai_boxed)
            counters["processed"] += 1

    def progress(status: str, file_name: str = "") -> None:
        event = (
            f"CRATOR_CONTACT_PROGRESS processed={counters['processed']} total={total} "
            f"failed={counters['failed']} status={status}"
        )
        if file_name:
            event += f" file={file_name}"
        emit(event)

    engines = " and ".join(name for name, used in (("AI", zones), ("offline", offline)) if used)
    emit(f"CRATOR_STAGE status=extracting_contact_info message=Reading handwriting ({engines})")
    progress("start")

    def boxes(image: np.ndarray, page_to_original: np.ndarray) -> Tuple[List[np.ndarray], Optional[List[np.ndarray]], np.ndarray, Any]:
        local_crops = local_reader.crops(image, page_to_original) if local_reader else None
        page = image if reuse is not None else None  # ADR-061: its scanner streaks are found when a box needs them
        return (aligner.zone_crops(image, page_to_original, zones) if zones else []), local_crops, page_to_original, page

    def prepare(path: Path, page_to_original: Optional[np.ndarray] = None) -> Tuple[List[np.ndarray], Optional[List[np.ndarray]], np.ndarray, Any]:
        if page_to_original is None:
            return boxes(*aligner.align(path))
        # Straightened by the bubble reading: only open the scan (as align() does) and cut.
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise HandwritingError("Image could not be opened")
        return boxes(image, page_to_original)

    # Printed details (SilverZone; src/generic/printed_check.py): read offline like the other boxes, without the
    # offline reader's doubts about print (bold print set off its "unclear" and "crossed out" on every sheet checked)
    # and without their printed labels ("Parent:"). A sheet a student wrote on is marked: 1 in the Correction column of
    # the result files, for the team to check (owner, 11 November 2026: no AI).
    printed_check = PrintedCheck(document, template_path.parent)
    printed_names = set(printed_check.columns())
    printed_labels = printed_check.labels()
    if local_reader is not None and printed_names:
        from src.generic.print_reuse import PrintReuse

        reuse, refused = PrintReuse.for_reading(document.get("crator"), local_reader.targets, sorted(printed_names),
                                                printed_check.reference, enabled=read_once)
        if reuse is not None:
            emit(f"CRATOR_STAGE status=extracting_contact_info message=Printed values read once per print: {', '.join(reuse.columns)}")
            device_record = getattr(local_reader, "device", None)
            if device_record is not None and getattr(local_reader, "card", None) is not None:
                device_record.readOnce = True  # ADR-059 item 35: not while the card is in use (its line says so)
                from src.generic.hw_card import READ_ONCE_GAIN

                local_reader.probe.gain = READ_ONCE_GAIN  # the processor that would replace the card reads once (R2)
                device_changed(device_record)
    # E-mail values another value may settle a letter of: their doubtful letters are kept in the row (ADR-062). A value
    # set "Do not read" (ADR-061) has none: its hint is not taken.
    from src.generic.name_hint import hint_columns, offline_doubts

    hinted = set(hint_columns(document.get("crator"))) - set(not_read)
    from src.generic.fields import email_columns

    ai_emails = email_columns(document.get("crator"))
    from src.generic.hw_card import EVERY_VALUE_READ, ON_CARD, ON_PROCESSOR

    def work(path: Path) -> Dict[str, Any]:
        key = keys(path)  # in a new reading, worked out here, in the sheet's thread; kept for the loop below and the end
        try:
            relative = str(path.relative_to(input_dir)).replace("\\", "/")
        except ValueError:
            relative = path.name
        row: Dict[str, Any] = {"path": str(path), "rel": relative, "values": {}, "uncertain": [], "crossed": [], "error": ""}
        found = where.find(path) if where is not None else None  # this sheet's own scan now; ``path`` stays its key
        if where is not None and found is None:
            row.update(error=SCAN_NOT_AVAILABLE)
            return row
        if demo_hashes is not None and not _demo_image_matches(path, demo_hashes, found[0] if found else None):
            row.update(error=IMAGE_CHANGED, imageChanged=True)
            return row
        errors: List[str] = []
        scan = found[0] if found is not None else path
        try:
            fed_at = time.perf_counter()
            matrix = staged.take(path, key) if staged is not None else None
            waited = staged is not None and time.perf_counter() - fed_at > FEED_WAIT  # the bubble reading was behind
            if matrix is None and recorded:
                saved = recorded.get(key)
                if saved is not None and saved[0] == (found[1] if found is not None else scan_fingerprint(path)):  # the scan has not changed since
                    matrix = saved[1]
            with lock:
                straightened["before" if matrix is not None else "here"] += 1
            crops, local_crops, page_to_original, page = align_pool.submit(prepare, scan, matrix).result()
            if reading_counts_enabled:
                row["reading"] = {"offline": len(local_crops) if local_reader else 0, "ai": len(crops) if zones else 0}
            plan, early = None, None
            # ADR-059 item 35 (rule R, R2): where this sheet is read, asked once before it is planned; printed values are
            # read once only where the card is not in use (no card in the reading, or it was dropped).
            asks = getattr(local_reader, "route", None) if local_crops is not None else None  # LocalZoneReader's
            if asks is not None:
                route = asks(waited)
            elif local_crops is not None and getattr(local_reader, "card", None) is not None:
                route = ON_CARD  # fail closed: a reader with a card that cannot say where a sheet goes plans no layer
            else:
                route = None  # a stand-in reader without a card (tests): read where it reads
            routed = {"route": route} if asks is not None else {}
            try:
                if reuse is not None and local_crops is not None:
                    if route is not None and route != ON_PROCESSOR:  # the card is in use (it reads it, or a probe's stretch)
                        reuse.planned(False, why=EVERY_VALUE_READ)  # every value read: nothing compared, taught or given
                        device_record = getattr(local_reader, "device", None)
                        if device_record is not None:
                            with lock:
                                device_record.sheetsEveryValueRead += 1
                    else:
                        # ADR-061: the check first (a sheet written on is read whole), then each read-once box compared
                        # here, in this sheet's thread; the boxes given their print's reading are not read by the model.
                        try:
                            early = align_pool.submit(printed_check.marked, scan, page_to_original).result()
                        except Exception:
                            early = None
                        plan = reuse.decide(local_crops, page_to_original, None, early or [], early is not None, page=page)
                        reuse.planned(True)
                page = None  # the page is not kept while the sheet is read
                skip = plan.skip if plan is not None and plan.any_skipped() else None
                if local_reader is None:
                    local_future = None
                elif plan is not None and plan.processor:  # ADR-061: a sheet with an audit is read on the processor
                    local_future = local_reader.submit(local_crops, skip, processor=True, **routed)  # type: ignore[arg-type]
                elif skip is None:
                    local_future = local_reader.submit(local_crops, **routed)  # type: ignore[arg-type]
                else:
                    local_future = local_reader.submit(local_crops, skip, **routed)  # type: ignore[arg-type]
            except BaseException:
                if asks is not None:
                    local_reader.release(route)  # never submitted: its end is the probe's too
                raise
            if zones:
                try:
                    values, uncertain = extractor.extract(crops)  # type: ignore[union-attr]
                    tidied = tidy_emails(values, ai_emails)  # AI's e-mail addresses tidied, AI's own kept (ADR-062)
                    keep_ai_reading(row, values, tidied, list(values))
                    row["values"].update(tidied)
                    row["uncertain"].extend(uncertain)
                except HandwritingError as exc:
                    errors.append(str(exc))
            if local_future is not None:
                try:
                    readings = local_future.result()
                    revocation.note(key, readings)
                    values, uncertain, crossed = local_reader.values(readings)  # type: ignore[union-attr]
                    if printed_names:
                        from src.generic.printed_check import clean_printed

                        for column in printed_names & values.keys():
                            values[column] = clean_printed(values[column], printed_labels.get(column, ""))
                        uncertain = [column for column in uncertain if column not in printed_names]
                        crossed = [column for column in crossed if column not in printed_names]
                    row["values"].update(values)
                    row["uncertain"].extend(uncertain)
                    row["crossed"].extend(crossed)
                    doubts = offline_doubts(local_reader.targets, readings, hinted) if hinted else None  # ADR-062
                    if doubts:
                        row["doubts"] = doubts
                    if plan is not None:  # ADR-061: only readings equal to the processor's teach a print
                        reuse.learned(plan, values, getattr(readings, "card_unchecked_crops", ()))  # type: ignore[union-attr]
                        if plan.given:
                            row["values"].update(plan.given)
                            row["reused"] = sorted(plan.given)
                except Exception:
                    errors.append("The offline handwriting reader failed on this sheet")
            if printed_names:
                try:
                    marked = early if early is not None else align_pool.submit(printed_check.marked, scan, page_to_original).result()
                    if marked:
                        row["marked"] = marked
                except Exception:
                    from src.generic.printed_check import CHECK_FAILED

                    errors.append(CHECK_FAILED)
        except HandwritingError as exc:
            errors.append(str(exc))
        except Exception:
            errors.append("Unexpected handwriting extraction failure")
        row["error"] = "; ".join(errors)[:200]
        keep = carried.get(key)
        if not_read:  # ADR-061: blank because not read, not because empty (an earlier reading's value is not kept)
            row["values"].update({column: "" for column in not_read})
            row["notRead"] = list(not_read)
        if keep:
            for column, value in keep["values"].items():
                row["values"].setdefault(column, value)
            row["uncertain"].extend(column for column in keep["uncertain"] if column not in row["uncertain"])
            row["crossed"].extend(column for column in keep.get("crossed", []) if column not in row["crossed"])
            if keep.get("aiBoxed"):
                row["aiBoxed"] = keep["aiBoxed"]
            if keep.get("disagree"):
                row["disagree"] = keep["disagree"]
            if keep.get("marked") and not row.get("marked"):
                row["marked"] = keep["marked"]  # ADR-064: a batch read before it keeps its check's verdict
            if keep.get("aiCorrection") and "aiCorrection" not in row:
                row["aiCorrection"] = copy.deepcopy(keep["aiCorrection"])  # ADR-066/068: AI's verdict and values stay
        return row

    pending = [path for path in sheets if keys(path) not in results] if results else list(sheets)
    if staged is not None and local_reader is not None and max(after, final) > local_reader.processes:
        # Once the bubble reading is done, its workers' CPU reads handwriting too: a second pool of
        # reader processes, when enough sheets are left to repay starting them (about a second each).
        def grow_after_bubbles() -> None:
            if not staged.wait_done():
                return
            with lock:
                left = total - counters["processed"]
            if left >= GROW_MIN_SHEETS_PER_PROCESS * (after - local_reader.processes):
                added = local_reader.grow(after)
                if added:
                    emit(f"CRATOR_STAGE status=extracting_contact_info message=Bubbles done: {added} more offline readers")
            # ADR-059: once the JPG copies (``wait_for``) are done too, the reader takes the rest of the processors.
            while wait_for is not None and not Path(wait_for).exists():
                with lock:
                    if counters["processed"] >= total:
                        return
                time.sleep(1.0)
            with lock:
                left = total - counters["processed"]
            if final > local_reader.processes and left >= GROW_MIN_SHEETS_PER_PROCESS * (final - local_reader.processes):
                added = local_reader.grow(final)
                if added:
                    emit(f"CRATOR_STAGE status=extracting_contact_info message=Bubbles and JPG copies done: {added} more offline readers")

        grower = threading.Thread(target=grow_after_bubbles, name="crator-hw-grow", daemon=True)
        grower.start()
    from src.generic.hw_runloop import CheckpointWriter, completed_in_window

    device_saved = [time.monotonic()]

    def durable(row: Dict[str, Any]) -> None:
        """A sheet counts as read once its row is fsynced (src/generic/hw_runloop.py: one fsync for many rows)."""
        again = revocation.counted_before(keys(row["path"]))  # a sheet read again: counted once (its row's path: str(path))
        with lock:
            if not again:
                counters["processed"] += 1
                if row["error"]:
                    counters["failed"] += 1
            progress("error" if row["error"] else "success", Path(row["path"]).name)
        device = getattr(local_reader, "device", None)
        if device is not None and time.monotonic() - device_saved[0] >= 5.0:  # a stopped reading leaves its counts
            device_saved[0] = time.monotonic()
            from src.generic.hw_card import write_device_file

            write_device_file(output_dir, device)

    writer = CheckpointWriter(checkpoint_path, durable)
    revocation.writer = writer
    read_counts = {"offline": 0, "ai": 0}  # this reading's rows are not kept in memory: handwriting.jsonl is written from the checkpoint
    try:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="crator-handwriting") as executor:
            for path, future in completed_in_window(executor, work, pending, 4 * workers):
                row = future.result()
                if revocation.add(writer, path, keys(path), row):
                    for name in read_counts:
                        read_counts[name] += (row.get("reading") or {}).get(name, 0)
            if getattr(local_reader, "card", None) is not None:
                local_reader.card.close()  # no answer after this: a wrong one is known before the re-reads below
            held, revoked = revocation.again()  # the card gave a wrong answer: its unchecked sheets on the processor
            if held or revoked:
                local_reader.device.sheetsRevoked = len(held) + len(revoked)  # type: ignore[union-attr]
                emit(f"CRATOR_STAGE status=extracting_contact_info message=Reading again on the processor: {len(held) + len(revoked)} sheets")
                held_keys = {keys(path) for path in held}
                for path, future in completed_in_window(executor, work, held + revoked, 4 * workers):
                    row = future.result()
                    writer.add(row)
                    if keys(path) in held_keys:  # never written before: its reading counts now
                        for name in read_counts:
                            read_counts[name] += (row.get("reading") or {}).get(name, 0)
    finally:
        writer.close()
        align_pool.shutdown(wait=True, cancel_futures=True)
        if local_reader is not None:
            local_reader.close()
            if getattr(local_reader, "device", None) is not None:
                from src.generic.hw_card import checks_line, write_device_file

                write_device_file(output_dir, local_reader.device)  # with the counts of the whole reading
                if checks_line(local_reader.device):
                    emit(checks_line(local_reader.device))  # the log: checks, largest difference, over the watch level
        if staged is not None:
            staged.close()
        if staged is not None or recorded:
            emit(f"Handwriting sheets: {straightened['before']} straightened by the bubble reading, {straightened['here']} straightened here")

    from src.generic.hw_runloop import write_in_order

    # In the sheets' order: the rows read before this reading (``results``) and this reading's from the checkpoint.
    # Every sheet's key and every row's path are known by now (``keys``): nothing is resolved again here.
    write_in_order(final_path, (keys(path) for path in sheets), results, checkpoint_path, writer.start, keys)
    from src.generic.print_reuse import RECORD_FILE, write_record

    if reuse is not None or refused:
        write_record(output_dir, reuse, refused)
    else:
        (output_dir / RECORD_FILE).unlink(missing_ok=True)  # an earlier reading's is not this one's
    if reading_counts_enabled:
        from src.licensing.store import atomic_json

        atomic_json(output_dir / "reading-counts.json", dict(read_counts))
    emit("CRATOR_STAGE status=complete message=Handwriting extraction finished")
    return {"total": total, "failed": counters["failed"]}
