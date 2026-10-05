"""Which reader reads each handwriting zone of a run: offline, AI or the template's own choice.

The Process screen offers one choice per run (``Offline | AI | Off``); the
template is never edited. This module turns that choice into the zones each
reader gets (standard library only, so the agent and the template library can
use it without loading the readers):

* ``local`` (Offline): every zone the offline reader can read. Zones set to
  "local" as they are, and zones set to "gemini" that hold ONE value (read as
  one box with text kind "text"). A zone that holds several values in one box
  (for example a contact band with Parent_Name, Mobile_No and Email) has no
  box per value, so the offline reader cannot split it: it is skipped and its
  columns stay blank.
* ``gemini`` (AI): every zone is read with AI, offline zones too (their values
  become the request's keys; a value's text kind becomes its hint).
* ``template``: each zone uses the engine set in the template (what runs did
  before the choice existed, and what API callers without the choice get).

``ai`` is accepted for ``gemini`` (the word the UI and the API use).
"""

from __future__ import annotations

import copy
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# The run choice as the Process screen and POST /session/{id}/run send it.
RUN_CHOICES = ("local", "ai", "off")
# The engines the handwriting worker accepts (main.py --hwEngine).
WORKER_ENGINES = ("template", "local", "gemini")

# A value's offline text kind, told to the AI reader as a hint when the value has none.
_KIND_HINTS = {
    "digits": "digits only",
    "email": "an e-mail address",
    "name": "a person's name",
    "alnum": "letters and digits only",
}


def handwriting_zones(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [zone for zone in (meta or {}).get("zones") or [] if zone.get("kind") == "handwriting"]


def zone_engine(zone: Dict[str, Any]) -> str:
    return "local" if zone.get("engine") == "local" else "gemini"


def zone_values(zone: Dict[str, Any]) -> List[str]:
    outputs = zone.get("outputs") or [{"name": zone.get("name", "")}]
    return [str(output.get("name") if isinstance(output, dict) else output) for output in outputs]


def readable_offline(zone: Dict[str, Any]) -> bool:
    """True when the offline reader can read the zone: an offline zone, or one value in one box."""
    if zone_engine(zone) == "local":
        return True
    return len(zone.get("outputs") or [None]) <= 1


def as_offline_zone(zone: Dict[str, Any]) -> Dict[str, Any]:
    """The zone as the offline reader reads it (an AI zone that holds one value: text kind "text")."""
    if zone_engine(zone) == "local":
        return copy.deepcopy(zone)
    result = copy.deepcopy(zone)
    output = (zone.get("outputs") or [{"name": zone.get("name", ""), "hint": ""}])[0]
    result["engine"] = "local"
    result["charset"] = "text"
    result["outputs"] = [{"name": output.get("name") or zone.get("name", ""), "hint": output.get("hint", "")}]
    return result


def _union(rects: Sequence[Sequence[float]]) -> List[int]:
    x0 = min(rect[0] for rect in rects)
    y0 = min(rect[1] for rect in rects)
    x1 = max(rect[0] + rect[2] for rect in rects)
    y1 = max(rect[1] + rect[3] for rect in rects)
    return [round(x0), round(y0), round(x1 - x0), round(y1 - y0)]


def as_ai_zone(zone: Dict[str, Any]) -> Dict[str, Any]:
    """The zone as the AI reader reads it: one image (covering every value's box) and one key per value."""
    if zone_engine(zone) == "gemini":
        return copy.deepcopy(zone)
    result = copy.deepcopy(zone)
    zone_kind = zone.get("charset") or "text"
    rects = [zone["rect"]] + [output["rect"] for output in zone.get("outputs") or [] if output.get("rect")]
    result["rect"] = _union(rects)
    outputs = []
    for output in zone.get("outputs") or [{"name": zone.get("name", "")}]:
        hint = str(output.get("hint") or "") or _KIND_HINTS.get(output.get("charset") or zone_kind, "")
        outputs.append({"name": output["name"], "hint": hint})
    result["engine"] = "gemini"
    result["outputs"] = outputs
    result.pop("charset", None)
    return result


def normalize_engine(engine: Optional[str]) -> str:
    """``template`` / ``local`` / ``gemini`` (``ai`` means gemini); anything else is an error."""
    value = str(engine or "template").strip().lower()
    if value == "ai":
        value = "gemini"
    if value not in WORKER_ENGINES:
        raise ValueError(f"Unknown handwriting engine '{engine}': use template, local or gemini")
    return value


def plan_zones(meta: Optional[Dict[str, Any]], engine: Optional[str] = "template") -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """``(ai_zones, offline_zones, skipped_zones)`` for one reading.

    ``meta`` is a normalised ``crator`` block (``compile_template``); the
    returned zones are copies, ready for the readers. Skipped zones are the
    template's own (unchanged) zones that this engine cannot read.
    """
    engine = normalize_engine(engine)
    ai: List[Dict[str, Any]] = []
    offline: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    for zone in handwriting_zones(meta):
        if engine == "gemini":
            ai.append(as_ai_zone(zone))
        elif engine == "local":
            if readable_offline(zone):
                offline.append(as_offline_zone(zone))
            else:
                skipped.append(copy.deepcopy(zone))
        elif zone_engine(zone) == "local":
            offline.append(copy.deepcopy(zone))
        else:
            ai.append(copy.deepcopy(zone))
    return ai, offline, skipped


def worker_engine(choice: Optional[str]) -> Optional[str]:
    """The worker engine for a run choice (``None`` for ``off``: nothing is read)."""
    value = str(choice or "").strip().lower()
    if value not in RUN_CHOICES:
        raise ValueError(f"Unknown handwriting choice '{choice}': use local, ai or off")
    return {"local": "local", "ai": "gemini", "off": None}[value]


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
        "aiOnly": [{"name": str(zone.get("name") or zone.get("id") or ""), "values": zone_values(zone)} for zone in ai_only],
    }


def run_record(meta: Optional[Dict[str, Any]], choice: str) -> Dict[str, Any]:
    """The handwriting part of a run summary: which reader ran and what it left blank.

    ``choice``: ``local``, ``ai``, ``off`` or ``template`` (an API caller
    that did not choose). ``offline`` / ``ai`` list the zones each reader read,
    ``skipped`` the zones left blank because the chosen reader cannot read them.
    """
    if choice == "off":
        return {"choice": "off", "offline": [], "ai": [], "skipped": []}
    engine = "template" if choice == "template" else worker_engine(choice)
    ai, offline, skipped = plan_zones(meta, engine)

    def names(items: List[Dict[str, Any]]) -> List[str]:
        return [str(zone.get("name") or zone.get("id") or "") for zone in items]

    return {
        "choice": choice,
        "offline": names(offline),
        "ai": names(ai),
        "skipped": [{"name": str(zone.get("name") or zone.get("id") or ""), "values": zone_values(zone)} for zone in skipped],
    }


def recorded_engine(summary: Optional[Dict[str, Any]]) -> str:
    """The worker engine a later reading of a finished run uses when the caller does not choose.

    Offline first, and AI only when it was chosen: a run read with AI keeps AI
    (Retry and Continue finish the same reading); a run read offline, or
    processed with handwriting off, reads offline, even when that reads
    nothing (boxes that hold several values need an explicit AI choice, never
    a silent paid fallback). Runs from before the choice existed, and API
    callers that did not choose, read as the template says (as they always did).
    """
    record = (summary or {}).get("handwriting") if isinstance(summary, dict) else None
    choice = record.get("choice") if isinstance(record, dict) else None
    if choice == "ai":
        return "gemini"
    if choice in ("local", "off"):
        return "local"
    return "template"


def record_in_summary(output_dir: Path, record: Dict[str, Any]) -> bool:
    """Write ``record`` as ``handwriting`` into ``<output>/.crator/run.json`` (atomically).

    Returns False when the run has no summary (a failed run) or it cannot be written.
    """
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
