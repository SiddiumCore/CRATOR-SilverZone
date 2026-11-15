"""Printed values read once in a reading (SilverZone, ADR-061): what handwriting.py asks of the library per sheet.

A printed value is read once and reused only when all of these hold:
  * the template sets it "The same print on many sheets: read it once" (``readOnce``), it is a value of a printed-
    details zone (the check that finds writing on the sheet covers it), it is not set "Do not read", and its print is
    admitted (``print_compare.admission``: names never; small print only as a line of words);
  * the Settings switch for it is on (the reading is given ``enabled``);
  * on the sheet: the printed-details check ran and found no writing in the value's zone, and the box is the same as an
    established print (``print_library``).

Per sheet (``decide``, in the sheet's thread, never the main thread): the page's scanner streaks, each box made ready
and compared with the library; the boxes reused are skipped by the model (``skip``, ADR-061 step 1: every other value
reads exactly as without them) and given their print's reading. Once the readings are back (``learned``) the boxes the
model read count for their print or become new prints, when their reading is equal to the processor's (not a value the
graphics card gave in a batch the processor did not check: ``card_unchecked_crops``). A sheet with an audit is read on
the processor (``SheetPlan.processor``), so every audit counts."""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from src.generic import print_compare
from src.generic.print_library import AUDIT, REUSE, PrintLibrary

RECORD_FILE = "handwriting.reuse.json"


def read_once(output: Any) -> bool:
    """A value set "The same print on many sheets: read it once" in the template (ADR-061)."""
    return isinstance(output, dict) and output.get("readOnce") is True


@dataclass
class SheetPlan:
    """One sheet's decisions: the crops the model skips, the values given, the boxes to learn from once read."""

    skip: List[bool]
    given: Dict[str, str] = field(default_factory=dict)
    pending: List[Tuple[str, Dict[str, Any], Any, bool]] = field(default_factory=list)

    def any_skipped(self) -> bool:
        return any(self.skip)

    @property
    def processor(self) -> bool:
        """The sheet holds an audit: it is read on the processor (an audit the card read unchecked would teach
        nothing)."""
        return any(audited for _column, _prepared, _matched, audited in self.pending)


class PrintReuse:
    """The read-once values of one reading and their library (a new one per reading: a stop, a continue and a re-read
    from Results each start empty)."""

    def __init__(self, targets: Sequence[Tuple[str, Any, str]], columns: Sequence[str]) -> None:
        index = {target[0]: i for i, target in enumerate(targets)}
        self.columns = [column for column in columns if column in index]
        self.index = {column: index[column] for column in self.columns}
        self.rects = {column: targets[index[column]][1] for column in self.columns}
        self.count = len(targets)
        self.library = PrintLibrary(self.columns)
        self._lock = threading.Lock()
        self.sheets_audited = 0  # sheets read on the processor for an audit
        # ADR-059 item 35 (rule R): sheets planned with the layer (of them in a speed probe's stretch) and without it, why
        self.sheets_with = 0
        self.sheets_with_in_probes = 0
        self.sheets_without: Dict[str, int] = {}

    @classmethod
    def for_reading(cls, meta: Optional[Dict[str, Any]], targets: Sequence[Tuple[str, Any, str]], printed: Sequence[str],
                    reference: Optional[np.ndarray], enabled: bool = True) -> Tuple[Optional["PrintReuse"], Dict[str, str]]:
        """``(the layer or None, {value: why it is not read once})`` for a template's offline targets. ``printed``: the
        values the printed-details check covers; ``reference``: the template's picture (page geometry)."""
        from src.generic.handwriting_plan import not_read
        from src.generic.printed_check import page_crop

        refused: Dict[str, str] = {}
        ticked = [output for zone in (meta or {}).get("zones") or [] for output in zone.get("outputs") or [] if read_once(output)]
        kinds = {target[0]: target[2] for target in targets}
        rects = {target[0]: target[1] for target in targets}
        columns: List[str] = []
        for output in ticked:
            name = str(output.get("name"))
            if not enabled:
                refused[name] = "Reading printed values once is switched off in Settings."
            elif not_read(output):
                refused[name] = "This value is set not to be read."
            elif name not in printed or name not in rects:
                refused[name] = "Only a printed detail read offline, which the printed-details check covers, can be read once."
            else:
                box = page_crop(reference, np.eye(3), rects[name]) if reference is not None else None
                verdict = print_compare.admission(name, kinds.get(name, "text"), box)
                if verdict["ok"]:
                    columns.append(name)
                else:
                    refused[name] = verdict["reason"]
        return (cls(targets, columns) if columns else None), refused

    # ------------------------------------------------------------------ per sheet

    def page(self, image: np.ndarray) -> np.ndarray:
        """The page's scanner streaks (grey page, the scan's own geometry)."""
        return print_compare.page_streaks(image)

    def decide(self, crops: Sequence[np.ndarray], page_to_original: np.ndarray, streaks: Optional[np.ndarray],
               marked: Sequence[str], checked: bool = True, page: Optional[np.ndarray] = None) -> SheetPlan:
        """The sheet's decisions. ``marked``: the values the printed-details check found written on (read, nothing
        learned); ``checked``: False when the check could not run (nothing reused, nothing learned). ``streaks``: the
        page's streak map; or ``page`` (the grey page) and it is made only for a box that is not the same as the first
        print of its shortlist without it (the same decisions: the map only leaves pixels out, so a box the same
        without it is the same with it; 18 ms a page saved where every box matches at once)."""
        plan = SheetPlan(skip=[False] * self.count)
        lib = self.library
        sheet_streaks = [streaks]

        def prepared_with_streaks(column: str, crop: np.ndarray, base: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
            if sheet_streaks[0] is None and page is not None:
                sheet_streaks[0] = self.page(page)
            lines = None
            if sheet_streaks[0] is not None:
                lines = print_compare.crop_streaks(sheet_streaks[0], page_to_original, self.rects[column], np.asarray(crop).shape[1])
            if base is not None:  # the box made ready once; only its streak columns are added (prepare's own rule)
                return print_compare.with_streaks(base, lines)
            return print_compare.prepare(crop, lines)

        for column in self.columns:
            i = self.index[column]
            if not checked or column in marked:
                lib.note(column, "marked")
                continue
            crop = crops[i]
            matched = None
            if streaks is None and page is not None:
                prepared = print_compare.prepare(crop)
                if prepared["box"] is not None:
                    matched = lib.match(column, prepared, first_only=True)
                    if matched is None:
                        prepared = prepared_with_streaks(column, crop, prepared)
                        matched = lib.match(column, prepared)
            else:
                prepared = prepared_with_streaks(column, crop)
                if prepared["box"] is not None:
                    matched = lib.match(column, prepared)
            if prepared["box"] is None:
                lib.note(column, "blank")
                continue
            how, text = lib.plan(column, matched)
            if how == REUSE:
                plan.skip[i] = True
                plan.given[column] = str(text)
            else:
                plan.pending.append((column, prepared, matched, how == AUDIT))
        if plan.processor:
            with self._lock:
                self.sheets_audited += 1
        return plan

    def planned(self, with_layer: bool, in_probe: bool = False, why: str = "") -> None:
        """Count a sheet (ADR-059 item 35): planned with the layer (``decide``; ``in_probe``: in a speed probe's
        stretch), or without it and why (the graphics card read it: every value read, nothing compared or learned)."""
        with self._lock:
            if with_layer:
                self.sheets_with += 1
                self.sheets_with_in_probes += int(in_probe)
            else:
                self.sheets_without[why] = self.sheets_without.get(why, 0) + 1

    def learned(self, plan: SheetPlan, values: Dict[str, Any], unchecked_crops: Iterable[int] = ()) -> None:
        """The model's readings of the sheet came back: the boxes it read count for their prints (or become new ones),
        except those the graphics card gave unchecked (``unchecked_crops``, crop indices: ``hw_card.CardRows``)."""
        unchecked = set(unchecked_crops)
        for column, prepared, matched, audited in plan.pending:
            self.library.learn(column, prepared, str(values.get(column, "") or ""), matched, self.index[column] in unchecked, audited)

    def summary(self) -> Dict[str, Any]:
        with self._lock:
            sheets = {"withReadOnce": self.sheets_with, "withReadOnceInProbes": self.sheets_with_in_probes,
                      "withoutReadOnce": dict(self.sheets_without)}
        return {"values": self.library.summary(), "sheetsAuditedOnProcessor": self.sheets_audited, "sheets": sheets}


def admission_of(reference: np.ndarray, values: Sequence[Any]) -> List[Dict[str, Any]]:
    """The drawer's question (``/api/drawer/read-once``): for each value ``{name, rect, charset}`` of a printed-details
    zone, ``{name, ok, reason}``: whether it may be read once (``print_compare.admission`` on the template's picture of
    its box), and why not."""
    from src.generic.printed_check import page_crop

    out: List[Dict[str, Any]] = []
    for value in values:
        if not isinstance(value, dict):
            continue
        name = str(value.get("name") or "")
        rect = value.get("rect")
        if not (isinstance(rect, (list, tuple)) and len(rect) == 4):
            out.append({"name": name, "ok": False, "reason": "Draw this value's own box first."})
            continue
        try:
            box = page_crop(reference, np.eye(3), [float(v) for v in rect])
        except (TypeError, ValueError):
            box = None
        verdict = print_compare.admission(name, str(value.get("charset") or "text"), box)
        out.append({"name": name, "ok": bool(verdict["ok"]), "reason": str(verdict["reason"])})
    return out


def read_record(folder: Path) -> Optional[Dict[str, Any]]:
    """The reading's ``handwriting.reuse.json`` in ``folder``, or None."""
    try:
        record = json.loads((Path(folder) / RECORD_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def with_read_once(record: Dict[str, Any], folder: Path) -> Dict[str, Any]:
    """The run's handwriting record (run.json) with what the reading read once (``readOnce``, from ``folder``'s
    ``handwriting.reuse.json``); without one, the record as it is, without an earlier reading's ``readOnce``."""
    found = read_record(folder)
    out = {key: value for key, value in record.items() if key != "readOnce"}
    if found is not None:
        out["readOnce"] = {key: found.get(key) for key in ("readOnce", "sheetsAuditedOnProcessor", "sheets", "refused") if key in found}
    return out


def record_read_once(results_folder: Path) -> bool:
    """Results' Read handwriting: run.json's handwriting record gets this reading's ``readOnce`` (or loses an earlier
    reading's), read, changed and written under run.json's lock (``runstore.summary_lock``, ADR-056). False when there
    is no record to change."""
    from src.generic.handwriting_plan import record_in_summary
    from src.generic.runstore import summary_lock

    record_dir = Path(results_folder) / ".crator"
    try:
        with summary_lock(Path(results_folder)):
            try:
                summary = json.loads((record_dir / "run.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return False
            record = summary.get("handwriting") if isinstance(summary, dict) else None
            if not isinstance(record, dict):
                return False
            updated = with_read_once(record, record_dir)
            if updated == record:
                return True
            return record_in_summary(Path(results_folder), updated)
    except OSError:  # the batch's folder is gone, or the lock was held too long
        return False


def write_record(output_dir: Path, reuse: Optional[PrintReuse], refused: Dict[str, str]) -> Path:
    """What reading printed values once did in this reading (per value: boxes reused, audited, read, blank, written
    on; prints kept and established; prints retired, and why), the sheets planned with it and without it, and why
    (ADR-059 item 35: "the graphics card read these"), and the values set so that were not read once, with why:
    ``handwriting.reuse.json`` beside ``handwriting.jsonl``. Counts only."""
    summary = reuse.summary() if reuse is not None else {"values": {}, "sheetsAuditedOnProcessor": 0}
    record = {"version": 1, "readOnce": summary["values"], "sheetsAuditedOnProcessor": summary["sheetsAuditedOnProcessor"],
              "refused": dict(refused)}
    if "sheets" in summary:
        record["sheets"] = summary["sheets"]
    path = Path(output_dir) / RECORD_FILE
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(temp, path)
    return path
