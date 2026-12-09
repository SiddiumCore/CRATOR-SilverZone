"""What AI already did for a run, and the words of a paid send that would ask AI again (ADR-071).

8 December 2026, office PC: a bundle of 90,846 sheets was read offline and sent to Google in one batch (90,779 sheets
read, $28.32). Results still showed its unsure values with "Google batch" and "Read with AI" next to the error count,
so 6,930 unsure sheets were then read at once at the full price, and the whole run was sent to Google a second time
($27.93) until the prepaid credit ran out: about Rs 3,000 paid for answers the run already had. The owner: "anyone can
make this simple mistake ... It still said errors hai read with ai ... better communicate to the user". From now on:

* a run whose sheets have AI's answers says so on Results: when, for how many sheets, and the cost;
* a send that would ask AI again about sheets that already have its answers (a Google batch of the whole run, the unsure
  sheets at once, "Read the boxes set to AI with AI") is refused by the agent unless the request says ``resend: true``,
  and the screen asks first, with what AI already did, the count and the cost, Cancel the default;
* the sheets a finished batch could not read are offered on their own: they have no AI answer, so that is no re-send.

Error sheets (markers not found, alignment unsure, image not opened) are never sent to AI and never counted here: AI
cannot fix a scan problem (``handwriting_plan.batch_columns`` and ``unsure_columns`` leave them out).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from src.generic.ai_batch import about_rupees, estimate_usd, spent_rupees

# What a send asks AI again: a Google batch of the whole run, the unsure sheets at once, or every sheet's boxes set to AI
# read again ("Read the boxes set to AI with AI").
WHAT = ("batch", "unsure", "template")
RESEND_FIELD = "resend"


def local_time(text: Any) -> str:
    """"8 Dec 2026, 14:26" in this computer's time ("" when not a time)."""
    try:
        moment = datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return ""
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return f"{moment.day} {moment.strftime('%b %Y, %H:%M')}"


def answers_in(summary: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """What AI already did for the run (its run.json): ``batch`` (a Google batch, or a run's correction windows read at
    once: ``mode`` "now"), ``unsure`` (the unsure sheets read at once), ``reading`` (the boxes set to AI read with AI by a
    reading, while processing or from Results). Each: ``when``, ``sheets``, ``costUsd`` (``estimated`` when CRATOR did
    not record it: one request a sheet at the full price) and ``costInr``. None: AI has no answer in this run."""
    summary = summary if isinstance(summary, dict) else {}
    record = summary.get("handwriting") if isinstance(summary.get("handwriting"), dict) else {}
    done: Dict[str, Any] = {}
    batch = record.get("aiBatch")
    if isinstance(batch, dict):
        # The batches sent before this one (a confirmed re-send): their money was spent too. One that read nothing (cancelled
        # before any answer) is not named.
        earlier = [item for item in batch.get("earlier") or [] if isinstance(item, dict) and _read_any(item)]
        if _read_any(batch):
            done["batch"] = _batch_numbers(batch)
        elif earlier:
            # The latest batch, sent again, read nothing (cancelled before any answer, or no answer): the earlier batches'
            # answers are still in, and a send asks again about them (review of 9 December 2026).
            done["batch"] = {**_batch_numbers(earlier.pop()), "noAnswer": {"when": batch.get("when"), "cancelled": bool(batch.get("cancelled"))}}
        if "batch" in done and earlier:
            done["batch"]["earlier"] = [{key: _batch_numbers(item)[key] for key in ("when", "sheets", "windows", "costUsd", "costInr", "mode", "cancelled")}
                                        for item in earlier]
    unsure = record.get("aiUnsure")
    if isinstance(unsure, dict) and int(unsure.get("sheetsRead") or 0) > 0:
        sheets = int(unsure["sheetsRead"])
        cost = round(estimate_usd(sheets, batch=False), 4)
        done["unsure"] = {"when": unsure.get("when"), "sheets": sheets, "costUsd": cost, "costInr": about_rupees(cost), "estimated": True}
    if record.get("ai") and record.get("engine") not in (None, "local"):
        counts = summary.get("counts") if isinstance(summary.get("counts"), dict) else {}
        sheets = max(0, int(counts.get("total") or 0) - int(counts.get("error") or 0))
        cost = round(estimate_usd(sheets, batch=False), 4)
        done["reading"] = {"when": summary.get("finished") or summary.get("created"), "sheets": sheets, "boxes": list(record.get("ai") or []),
                           "costUsd": cost, "costInr": about_rupees(cost), "estimated": True}
    return done or None


def _read_any(batch: Dict[str, Any]) -> bool:
    """A batch record (run.json ``handwriting.aiBatch``, or one of its ``earlier``) that brought AI's answers."""
    return bool(int(batch.get("sheetsRead") or 0) or int(batch.get("correctionChecks") or 0))


def _batch_numbers(batch: Dict[str, Any]) -> Dict[str, Any]:
    cost = float(batch.get("costUsd") or 0.0)
    return {
        "when": batch.get("when"), "sheets": int(batch.get("sheetsRead") or 0), "windows": int(batch.get("correctionChecks") or 0),
        "values": int(batch.get("correctionValues") or 0), "failed": int(batch.get("failed") or 0),
        "readNow": int(batch.get("readNow") or 0), "costUsd": cost, "costInr": spent_rupees(cost),
        "mode": "now" if batch.get("mode") == "now" else "batch", "cancelled": bool(batch.get("cancelled")),
    }


def partly_answered(done: Dict[str, Any]) -> Optional[int]:
    """When every batch that read was cancelled part-way (and no reading read every sheet): at least how many sheets have
    AI's answers. None: the sheets a send would ask about already have them."""
    batch = done.get("batch")
    if not batch or done.get("reading"):
        return None
    batches = [batch, *(batch.get("earlier") or [])]
    if not all(item.get("cancelled") for item in batches):
        return None
    return max(int(item.get("sheets") or 0) or int(item.get("windows") or 0) for item in batches)


def _spent(batch: Dict[str, Any]) -> str:
    """"Rs 2,662"; "under Rs 1" for a cost above 0 that rounds to no rupee."""
    if not batch.get("costInr") and float(batch.get("costUsd") or 0.0) > 0:
        return "under ₹1"
    return f"₹{_n(batch.get('costInr') or 0)}"


def _n(count: int) -> str:
    return f"{int(count):,}"


def done_words(done: Dict[str, Any]) -> str:
    """What AI already did, in a sentence's parts: "a Google batch on 8 Dec 2026, 14:26 read 90,779 sheets (Rs 2,662)"."""
    parts: List[str] = []
    batch = done.get("batch")
    if batch:
        when = local_time(batch.get("when"))
        on = f" on {when}" if when else ""
        if batch.get("mode") == "now":
            parts.append(f"AI checked the correction windows of {_n(batch['windows'])} sheets{on} ({_spent(batch)})")
        elif not batch.get("sheets"):
            parts.append(f"a Google batch{on} checked {_n(batch['windows'])} correction windows ({_spent(batch)})")
        else:
            parts.append(f"a Google batch{on} read {_n(batch['sheets'])} sheets ({_spent(batch)})")
        for item in batch.get("earlier") or []:
            when = local_time(item.get("when"))
            on = f" on {when}" if when else ""
            if item.get("mode") == "now":
                parts.append(f"earlier, AI checked the correction windows of {_n(item['windows'])} sheets{on} ({_spent(item)})")
            elif not item.get("sheets"):
                parts.append(f"an earlier Google batch{on} checked {_n(item['windows'])} correction windows ({_spent(item)})")
            else:
                parts.append(f"an earlier Google batch{on} read {_n(item['sheets'])} sheets ({_spent(item)})")
        if batch.get("noAnswer"):
            when = local_time(batch["noAnswer"].get("when"))
            ending = "was cancelled before any answer" if batch["noAnswer"].get("cancelled") else "brought no answer"
            parts.append(f"the Google batch sent again{' on ' + when if when else ''} {ending}")
    unsure = done.get("unsure")
    if unsure:
        when = local_time(unsure.get("when"))
        parts.append(f"the unsure sheets were read at once{' on ' + when if when else ''}: {_n(unsure['sheets'])} sheets (about ₹{_n(unsure['costInr'])})")
    reading = done.get("reading")
    if reading:
        when = local_time(reading.get("when"))
        parts.append(f"the boxes set to AI were read with AI{' on ' + when if when else ''}: {_n(reading['sheets'])} sheets (about ₹{_n(reading['costInr'])})")
    return "; ".join(parts)


def refusal(done: Dict[str, Any], sheets: int, cost_inr: int, windows: int = 0, what: str = "batch") -> str:
    """The agent's answer to a re-send without ``resend: true`` (a stale screen, a script): why, how many sheets, what cost."""
    if sheets:
        sent = f"{_n(sheets)} sheet{'s' if sheets != 1 else ''}" + (f" and about {_n(windows)} correction windows" if windows else "")
    else:  # a corrections-only template (ADR-070): windows, no sheet of boxes
        sent = f"about {_n(windows)} correction windows"
    partly = partly_answered(done)  # after a batch cancelled part-way, only some of the sheets have AI's answers
    if partly is None or not (sheets or windows):
        have = "These sheets already have AI's answers"
    elif what == "unsure":
        have = f"The batch was cancelled after AI read {_n(partly)} sheets: those of these sheets it read already have AI's answers"
    else:
        have = f"{_n(min(partly, sheets or windows))} of these sheets already have AI's answers"
    return (f"Not sent. AI has already read this batch: {done_words(done)}. {have}; this would send "
            f"{sent} to AI again, about ₹{_n(cost_inr)}. To pay for that anyway, confirm it on the Results screen (a request "
            f"must say {RESEND_FIELD}: true).")
