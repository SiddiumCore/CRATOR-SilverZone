"""Which reader reads each handwriting zone of a run: each box's own engine, or offline only.

Each handwriting box is read the way it is set in the template (the side panel
of the drawer and the designer: Offline or AI). The Process screen offers one
choice per run, and the template is never edited. This module turns that
choice into the zones each reader gets (standard library only, so the agent
and the template library can use it without loading the readers).

Run choices (the Process screen, POST /session/{id}/run ``handwritingEngine``):

* ``template`` (As set in the template, the default): boxes set to Offline are
  read offline and boxes set to AI with AI. Without an AI key the run reads
  offline instead (``local`` below): a run never fails for lack of a key.
* ``local`` (Offline only): no AI this run. Boxes set to Offline as they are,
  and boxes set to AI that hold ONE value (read as one box, with the box's
  kind of text, "text" when it has none). A box set to AI that holds several
  values (for example a contact band with Parent_Name, Mobile_No and Email)
  is read offline when each value has its own box inside it (the offline
  reader reads each value's box; AI, later, the whole band). Without a box
  per value the offline reader cannot split it: it is skipped and its
  columns stay blank.
* ``off``: nothing is read.

``ai`` (the choice before round 5, which read every box with AI) is read as
``template``: no caller can make the run read a box set to Offline with AI.

Worker engines (main.py ``--hwEngine``): ``template`` and ``local``, as above,
plus ``ai-unsure`` for the explicit paid Results action and ``ai-batch``, which
packs a Google batch (``ai_batch``: every sheet's values of the boxes set to AI,
``batch_columns``; owner, 9 November 2026).  That last mode sends
the sheets with unresolved review flags on handwriting and boxed-character
fields, one request per sheet; it is never a run choice or fallback. A
handwriting value is flagged when unclear, possibly crossed out, or not in the
form its kind needs (``hw_format``: an e-mail address, a mobile number); AI is
sent the picture of its whole zone, so it also sees writing that ran past the
value's own box (owner, 8 November 2026). On a sheet sent, AI is asked every
value of the boxes set to AI, and only the flagged values of boxes set to
Offline and of boxed-character fields (``asked_columns``).
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# The run choice as the Process screen and POST /session/{id}/run send it.
RUN_CHOICES = ("template", "local", "off")
# The engines the handwriting worker accepts (main.py --hwEngine).
WORKER_ENGINES = ("template", "local", "ai-unsure", "ai-batch", "ai-batch-checks")
# Older callers: "ai" (and the worker's former "gemini") meant every box with AI;
# both now read each box as the template sets it.
_AS_TEMPLATE = ("ai", "gemini")


def handwriting_zones(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [zone for zone in (meta or {}).get("zones") or [] if zone.get("kind") == "handwriting"]


def zone_engine(zone: Dict[str, Any]) -> str:
    return "local" if zone.get("engine") == "local" else "gemini"


def zone_name(zone: Dict[str, Any]) -> str:
    return str(zone.get("name") or zone.get("id") or "")


def zone_values(zone: Dict[str, Any]) -> List[str]:
    outputs = zone.get("outputs") or [{"name": zone.get("name", "")}]
    return [str(output.get("name") if isinstance(output, dict) else output) for output in outputs]


def not_read(output: Any) -> bool:
    """A value set "Do not read this value" in the template (ADR-061): never read, by the offline reader or by AI."""
    return isinstance(output, dict) and output.get("doNotRead") is True


def not_read_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """The template's values set "Do not read this value", in zone order."""
    return [str(output.get("name")) for zone in handwriting_zones(meta) for output in zone.get("outputs") or [] if not_read(output)]


def without_not_read(zone: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A copy of the zone as AI may be asked about it: without its values set "Do not read" (None when that leaves
    nothing to ask). The offline reader keeps them: it cuts and analyses them so that the other values are batched as
    before, and does not read them (ADR-061)."""
    outputs = zone.get("outputs")
    if not outputs or not any(not_read(output) for output in outputs):
        return copy.deepcopy(zone)
    kept = [output for output in outputs if not not_read(output)]
    if not kept:
        return None
    result = copy.deepcopy(zone)
    result["outputs"] = copy.deepcopy(kept)
    return result


def ai_boxes(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The handwriting boxes set to AI in the template (a box whose every value is set "Do not read" is not one)."""
    return [zone for zone in handwriting_zones(meta) if zone_engine(zone) == "gemini" and without_not_read(zone) is not None]


def printed_zone(zone: Dict[str, Any]) -> bool:
    """A handwriting zone of printed details (``fields.normalize_zone``, src/generic/printed_check.py): read
    offline, never with AI; a sheet a student wrote on gets 1 in the Correction column."""
    return zone.get("kind") == "handwriting" and zone.get("printed") is True


def printed_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """The values of the template's printed-details zones, in zone order."""
    return [column for zone in handwriting_zones(meta) if printed_zone(zone) for column in zone_values(zone)]


def corrections_only(meta: Optional[Dict[str, Any]]) -> bool:
    """A template whose only AI work is its correction window (ADR-070, SilverZone; owner, 6 December 2026: Correction and
    the corrected values for sheets read long ago, nothing else read again): a window set "Check with AI"
    (``ai_correction.ai_window``) and no handwriting or boxed-character zone, so no value is ever asked of AI. With AI,
    its run sends the windows the check on this computer flags to AI, as a run of a template with boxes does."""
    if not meta or any(zone.get("kind") in ("handwriting", "icr") for zone in meta.get("zones") or []):
        return False
    from src.generic.ai_correction import ai_window

    return ai_window(meta) is not None


def ai_unsure_zones(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Candidate handwriting and boxed-character zones for an explicit AI pass (never printed details, never a value
    set "Do not read": its zone is not sent when it holds nothing else)."""
    zones = []
    for zone in (meta or {}).get("zones") or []:
        if zone.get("kind") not in ("handwriting", "icr") or printed_zone(zone):
            continue
        kept = without_not_read(zone) if zone.get("kind") == "handwriting" else copy.deepcopy(zone)
        if kept is not None:
            zones.append(kept)
    return zones


def unsure_columns(sheet: Dict[str, Any], zones: List[Dict[str, Any]]) -> set:
    """Flagged AI-readable columns, excluding review corrections and failed sheets."""
    if sheet.get("verified") or sheet.get("status") == "error":
        return set()
    eligible = {
        column: {"icr_low", "hw_crossed", "hw_format"} if zone.get("kind") == "handwriting" else {"icr_low"}
        for zone in zones for column in zone_values(zone)
    }
    edited = set(sheet.get("edited") or [])
    return {
        item.get("col") for item in sheet.get("issues") or []
        if item.get("col") not in edited and item.get("code") in eligible.get(item.get("col"), set())
    }


def asked_columns(sheet: Dict[str, Any], zones: List[Dict[str, Any]], flagged: Optional[set] = None) -> set:
    """The columns AI is asked about on a sheet sent with the unsure sheets (none when nothing is flagged).

    A sheet with a flagged value is one paid request, and its picture is most of the price, so AI is
    asked every value of its handwriting boxes set to AI in the template, not only the flagged ones;
    boxes set to Offline and boxed-character fields send only their flagged values, and a value
    corrected on Results is never asked (owner, 8 November 2026: "get all its values from AI"; on
    1,000 MBDL001 sheets, 56 silent errors fell to 36 for about ₹4.6 more). ``flagged``: the sheet's
    ``unsure_columns``, when the caller already has them.
    """
    flagged = unsure_columns(sheet, zones) if flagged is None else set(flagged)
    if not flagged:
        return set()
    edited = set(sheet.get("edited") or [])
    whole = {column for zone in zones if zone.get("kind") == "handwriting" and zone_engine(zone) == "gemini" for column in zone_values(zone)}
    return flagged | (whole - edited)


def batch_columns(sheet: Dict[str, Any], zones: List[Dict[str, Any]]) -> set:
    """The columns a Google batch asks AI on a sheet: every value of its handwriting boxes set to AI, on
    every sheet (owner, 9 November 2026: at half price, "the rest we can handle with AI by default"), and
    the flagged values of boxes set to Offline and of boxed-character fields, as the unsure pass asks
    them (``asked_columns``). A value corrected on Results, a verified sheet and a sheet that could not
    be read are never asked."""
    if sheet.get("verified") or sheet.get("status") == "error":
        return set()
    edited = set(sheet.get("edited") or [])
    whole = {column for zone in zones if zone.get("kind") == "handwriting" and zone_engine(zone) == "gemini" for column in zone_values(zone)}
    return unsure_columns(sheet, zones) | (whole - edited)


def value_boxes(zone: Dict[str, Any]) -> bool:
    """True when every value of a zone that holds several has its own box (``outputs[].rect``)."""
    outputs = [output for output in zone.get("outputs") or [] if isinstance(output, dict)]
    return len(outputs) > 1 and all(output.get("rect") for output in outputs)


def readable_offline(zone: Dict[str, Any]) -> bool:
    """True when the offline reader can read the zone: an offline zone, one value in one box, or
    several values each with its own box."""
    if zone_engine(zone) == "local":
        return True
    return len(zone.get("outputs") or [None]) <= 1 or value_boxes(zone)


def as_offline_zone(zone: Dict[str, Any]) -> Dict[str, Any]:
    """The zone as the offline reader reads it. A zone set to AI is read with its kind of text ("text"
    when it has none): one value in the whole box, or several each in its own box."""
    if zone_engine(zone) == "local":
        return copy.deepcopy(zone)
    result = copy.deepcopy(zone)
    result["engine"] = "local"
    result["charset"] = zone.get("charset") or "text"
    if value_boxes(zone):
        return result  # each value keeps its own box, kind and check
    output = (zone.get("outputs") or [{"name": zone.get("name", ""), "hint": ""}])[0]
    result["outputs"] = [{"name": output.get("name") or zone.get("name", ""), "hint": output.get("hint", "")}]
    if not_read(output):
        result["outputs"][0]["doNotRead"] = True  # ADR-061: cut and analysed, never read
    return result


def normalize_choice(choice: Optional[str]) -> str:
    """``template`` / ``local`` / ``off`` (``ai`` means template); anything else is an error."""
    value = str(choice or "").strip().lower()
    if value in _AS_TEMPLATE:
        value = "template"
    if value not in RUN_CHOICES:
        raise ValueError(f"Unknown handwriting choice '{choice}': use template, local or off")
    return value


def normalize_engine(engine: Optional[str]) -> str:
    """A worker engine (``ai`` and ``gemini`` mean template); anything else is an error."""
    value = str(engine or "template").strip().lower()
    if value in _AS_TEMPLATE:
        value = "template"
    if value not in WORKER_ENGINES:
        raise ValueError(f"Unknown handwriting engine '{engine}': use template, local, ai-unsure or ai-batch")
    return value


def plan_zones(meta: Optional[Dict[str, Any]], engine: Optional[str] = "template") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """``(ai_zones, offline_zones, skipped_zones)`` for one reading.

    ``meta`` is a normalised ``crator`` block (``compile_template``); the
    returned zones are copies, ready for the readers. ``template``: each box
    with its own engine. ``local``: every box the offline reader can read;
    skipped zones are the template's own (unchanged) zones it cannot read.
    A box set to Offline is never read with AI by the normal run engines.
    ``ai-unsure`` returns handwriting and boxed zones for its explicit review pass;
    per-sheet selection and flagged-value-only merging happen in handwriting.py.
    """
    engine = normalize_engine(engine)
    if engine in ("ai-unsure", "ai-batch"):
        return ai_unsure_zones(meta), [], []
    if engine == "ai-batch-checks":  # ADR-068: only the correction windows are packed, no box
        return [], [], []
    ai: List[Dict[str, Any]] = []
    offline: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for zone in handwriting_zones(meta):
        if zone_engine(zone) == "local":
            offline.append(copy.deepcopy(zone))
        elif engine == "template":
            asked = without_not_read(zone)  # ADR-061: a value set "Do not read" is never asked
            if asked is not None:
                ai.append(asked)
        elif readable_offline(zone):
            offline.append(as_offline_zone(zone))
        else:
            skipped.append(copy.deepcopy(zone))
    return ai, offline, skipped


def worker_engine(choice: Optional[str], ai_ready: bool) -> Optional[str]:
    """The worker engine for a run choice (``None`` for ``off``: nothing is read).

    ``ai_ready``: an AI key is set up. Without one, ``template`` reads offline
    (boxes set to AI that hold one value offline, the others left blank).
    """
    value = normalize_choice(choice)
    if value == "off":
        return None
    if value == "template" and ai_ready:
        return "template"
    return "local"


def readers_summary(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """What the Process screen needs to offer the choice for a template.

    ``offline``: zones the offline reader can read; ``aiOnly``: zones that
    only AI can read (several values in one box), with their values.
    """
    zones = handwriting_zones(meta)
    ai_only = [zone for zone in zones if not readable_offline(zone)]
    return {
        "zones": len(zones),
        "offline": len(zones) - len(ai_only),
        "aiOnly": [{"name": zone_name(zone), "values": zone_values(zone)} for zone in ai_only],
    }


def run_record(meta: Optional[Dict[str, Any]], choice: str, engine: Optional[str] = None) -> Dict[str, Any]:
    """The handwriting part of a run summary: what was chosen and what each reader read.

    ``choice``: ``template``, ``local`` or ``off`` (``ai`` is read as template).
    ``engine``: the worker engine that ran (``worker_engine``; by default
    ``template`` for template). ``offline`` / ``ai`` list the zones each
    reader read, ``skipped`` the zones left blank because only AI can read
    them, ``aiReadOffline`` the boxes set to AI that were read offline.
    ``noKey``: the choice was template but no AI key was set up, so the boxes
    set to AI were read offline or left blank.
    """
    choice = normalize_choice(choice)
    if choice == "off":
        return {"choice": "off", "engine": None, "offline": [], "ai": [], "skipped": [], "aiReadOffline": []}
    engine = normalize_engine(engine or choice)
    ai, offline, skipped = plan_zones(meta, engine)
    set_to_ai = {zone_name(zone) for zone in ai_boxes(meta)}
    record: Dict[str, Any] = {
        "choice": choice,
        "engine": engine,
        "offline": [zone_name(zone) for zone in offline],
        "ai": [zone_name(zone) for zone in ai],
        "skipped": [{"name": zone_name(zone), "values": zone_values(zone)} for zone in skipped],
        "aiReadOffline": [zone_name(zone) for zone in offline if zone_name(zone) in set_to_ai],
    }
    if choice == "template" and engine == "local" and set_to_ai:
        record["noKey"] = True
    return record


def _quoted(names: List[str]) -> str:
    return ", ".join(f"\u201c{name}\u201d" for name in names)


def run_note(record: Optional[Dict[str, Any]]) -> str:
    """One plain sentence on the boxes a run did not read as the template sets them ("" when it did)."""
    if not isinstance(record, dict):
        return ""
    skipped = [str(item.get("name") or "") for item in record.get("skipped") or [] if isinstance(item, dict)]
    if record.get("noKey"):
        clauses = []
        read_offline = [str(name) for name in record.get("aiReadOffline") or []]
        if read_offline:
            clauses.append(f"{_quoted(read_offline)} {'was' if len(read_offline) == 1 else 'were'} read offline")
        if skipped:
            hold = "it holds" if len(skipped) == 1 else "they hold"
            clauses.append(f"{_quoted(skipped)} {'was' if len(skipped) == 1 else 'were'} left blank ({hold} several values, which only AI can read)")
        return f"AI is not set up on this computer, so {' and '.join(clauses)}." if clauses else ""
    if len(skipped) == 1:
        return f"The handwriting box {_quoted(skipped)} was left blank: it holds several values, which only AI can read."
    if skipped:
        return f"{len(skipped)} handwriting boxes ({_quoted(skipped)}) were left blank: they hold several values, which only AI can read."
    return ""


def recorded_engine(summary: Optional[Dict[str, Any]]) -> str:
    """The worker engine a later reading of a finished run uses when the caller does not choose.

    The reader that ran: a run read as the template sets it keeps that
    (Retry and Continue finish the same reading); a run read offline (Offline
    only, Off, or As set in the template without an AI key) reads offline,
    even when that reads nothing (AI needs an explicit choice, never a silent
    paid fallback). Runs from before the choice existed, API callers that did
    not choose, and runs read with the former "AI" choice read as the template
    says.
    """
    record = (summary or {}).get("handwriting") if isinstance(summary, dict) else None
    choice = record.get("choice") if isinstance(record, dict) else None
    if choice in ("local", "off"):
        return "local"
    if choice == "template" and record.get("engine") == "local":
        return "local"
    return "template"


def record_in_summary(output_dir: Path, record: Dict[str, Any]) -> bool:
    """Write ``record`` as ``handwriting`` into ``<output>/.crator/run.json`` (atomically).

    Returns False when the run has no summary (a failed run) or it cannot be written. Read, changed and written under
    ``runstore.summary_lock`` (every writer of run.json does so: ADR-056 C11).
    """
    from src.generic.runstore import summary_lock

    try:
        with summary_lock(output_dir):
            return _record_in_summary(output_dir, record)
    except OSError:  # no such batch (its folder is gone), or the lock was held too long (TimeoutError)
        return False


def _record_in_summary(output_dir: Path, record: Dict[str, Any]) -> bool:
    path = Path(output_dir) / ".crator" / "run.json"
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(summary, dict):
        return False
    summary["handwriting"] = record
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        temp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        # Windows refuses to replace a file another reader has open at that instant: try again briefly.
        for attempt in range(5):
            try:
                os.replace(temp, path)
                return True
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.1 * (attempt + 1))
    except OSError:
        try:
            temp.unlink()
        except OSError:
            pass
        return False
    return True
