"""Printed values read once (SilverZone, ADR-061): the prints of a reading and what the model read on them.

For each printed value set "The same print on many sheets: read it once" (and admitted, ``print_compare.admission``),
one library per reading (a stop, a continue and a re-read from Results each start with an empty one):

  * a sheet whose printed details the check finds written on: every printed value read by the model, nothing learned;
  * a box with no print: read as today, nothing learned;
  * otherwise the box is compared with the library's prints (``print_compare``: nothing added, nothing missing, no
    solid shape differences, nothing joined), newest first, among those of about its size and ink:
      - the same as an ESTABLISHED print: its reading is used, except on an audit (the first FIRST_AUDITS uses after it
        is established, then every AUDIT_EVERY-th): then the model reads the box, keeps its own reading for it, and the
        reading counts for the print;
      - the same as a print not established: read; the reading counts for the print;
      - the same as none: read; once the reading is back the box is compared again with the library as it is then
        (sheets read meanwhile may have brought its print) and becomes a new print if still none.
  * a print's reading is the most frequent model reading of the boxes that were the same as it; it is ESTABLISHED with
    CONFIRM such readings or more and SHARE of them, when not empty. The model reading a matched box otherwise than in
    a space retires the print at once (its boxes are read from then on and it is learned again from new boxes): a
    letter or digit is never put down to noise. Spaces only: counted; with UNSTABLE_READS readings or more and its
    reading under UNSTABLE_SHARE of them, the print is retired too.

Measured with these numbers on the owner's three batches (7,117 sheets, simulation against launch's readings): no value
reused with a letter or digit other than the model's own reading of the box except where the model misread the print
(a dropped first letter, "1" for "I"); the other changes give back a space the model dropped.

Only readings made on the processor teach: the layer runs only where the processor reads (ADR-059 item 35: no card
in the reading, or the card was dropped). A reading the graphics card gave in a batch the processor did not check
would neither make a print nor count for one (``learn(unchecked=True)``): a safety net, never reached while that holds;
the caller reads audits on the processor.

Thread-safe; the comparisons run outside the lock. A print keeps the box's prepared picture (``print_compare.kept``)
and its readings, in memory only."""

from __future__ import annotations

import threading
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

import numpy as np

from src.generic import print_compare

CONFIRM = 5
SHARE = 0.75
UNSTABLE_READS, UNSTABLE_SHARE = 8, 0.6
FIRST_AUDITS = 2
AUDIT_EVERY = 20
LIMIT = 400  # prints kept per value (the oldest used is let go)
SHORTLIST = 4  # prints compared per box
NEAR_PX, NEAR_INK = 6, 0.25  # a print's size within 6 px and strong ink within 25 % (+10 px) of the box's

REUSE, AUDIT, READ = "reuse", "audit", "read"


def space_free(text: str) -> str:
    return str(text or "").replace(" ", "")


class Print:
    """One print of a value: its picture and what the model read on boxes the same as it."""

    def __init__(self, ident: int, prepared: Dict[str, Any], text: str) -> None:
        self.ident = ident
        self.prepared = print_compare.kept(prepared)
        self.reads: Counter = Counter({text: 1})
        self.retired = False
        self.uses = 0
        self.audits = 0
        self.spaces = 0  # readings that differed from the print's reading in a space only
        self.since: Optional[int] = None  # uses when it was established
        x0, y0, x1, y1 = prepared["box"]
        self.size = (x1 - x0, y1 - y0, int(prepared["strong_px"]))
        self.signature = prepared.get("signature")

    def reading(self) -> Tuple[str, int, float]:
        text, count = self.reads.most_common(1)[0]
        return text, count, count / max(1, sum(self.reads.values()))

    def established(self) -> bool:
        text, count, share = self.reading()
        return not self.retired and text != "" and count >= CONFIRM and share >= SHARE


class PrintLibrary:
    """The prints of one reading, per value."""

    def __init__(self, columns: Iterable[str]) -> None:
        self._lock = threading.Lock()
        self.prints: Dict[str, List[Print]] = {str(c): [] for c in columns}
        self.counts: Dict[str, Counter] = {c: Counter() for c in self.prints}
        self._next = 0

    @property
    def columns(self) -> List[str]:
        return list(self.prints)

    # ------------------------------------------------------------------ finding a box's print

    def shortlist(self, column: str, prepared: Dict[str, Any]) -> List[Print]:
        """Prints of about the box's size and ink, the nearest shape signature first when there are many."""
        if prepared.get("box") is None:
            return []
        x0, y0, x1, y1 = prepared["box"]
        w, h, px = x1 - x0, y1 - y0, int(prepared["strong_px"])
        with self._lock:
            near = [p for p in self.prints.get(column, ()) if not p.retired and abs(p.size[0] - w) <= NEAR_PX
                    and abs(p.size[1] - h) <= NEAR_PX and abs(p.size[2] - px) <= NEAR_INK * max(px, 1) + 10]
        if len(near) > SHORTLIST and prepared.get("signature") is not None:
            signature = prepared["signature"]
            near.sort(key=lambda p: float(np.abs(p.signature - signature).sum()) if p.signature is not None else float("inf"))
        return near[:SHORTLIST]

    def match(self, column: str, prepared: Dict[str, Any], first_only: bool = False) -> Optional[Print]:
        """The print the box is the same as (compared outside the lock), or None. ``first_only``: only the first of the
        shortlist (the caller compares again with more when it is not)."""
        found_list = self.shortlist(column, prepared)
        # A box compared again (decide, then learn once its reading is back) gets the verdict it got for a print the first
        # time: a comparison is a function of the box and the print alone, and a print never changes (WP-F cap study).
        memo = prepared.setdefault(print_compare.SAME_MEMO, {})
        for candidate in found_list[:1] if first_only else found_list:
            verdict = memo.get(candidate.ident)
            if verdict is None:
                verdict = memo[candidate.ident] = print_compare.same_print(prepared, candidate.prepared)
            if verdict:
                with self._lock:
                    if candidate.retired:
                        continue
                    found = self.prints[column]
                    if candidate in found:  # newest used first
                        found.remove(candidate)
                        found.insert(0, candidate)
                return candidate
        return None

    # ------------------------------------------------------------------ deciding

    def plan(self, column: str, matched: Optional[Print]) -> Tuple[str, Optional[str]]:
        """``(REUSE, text)``, ``(AUDIT, None)`` or ``(READ, None)`` for a box the same as ``matched`` (or none)."""
        with self._lock:
            if matched is None or matched.retired or not matched.established():
                self.counts[column]["read"] += 1
                return READ, None
            matched.uses += 1
            nth = matched.uses - (matched.since or 0)
            if nth <= FIRST_AUDITS or nth % AUDIT_EVERY == 0:
                matched.audits += 1
                self.counts[column]["audit"] += 1
                return AUDIT, None
            self.counts[column]["reused"] += 1
            return REUSE, matched.reading()[0]

    def note(self, column: str, what: str) -> None:
        """Count a box not compared: ``marked`` (the check found writing) or ``blank`` (no print)."""
        with self._lock:
            self.counts[column][what] += 1

    # ------------------------------------------------------------------ learning

    def learn(self, column: str, prepared: Dict[str, Any], text: str, matched: Optional[Print], unchecked: bool = False,
              audited: bool = False) -> str:
        """The model's reading of a box came back (read, or audited): it counts for ``matched``, or for the print the
        box is the same as now, or makes a new print. ``unchecked``: the graphics card gave it in a batch the processor
        did not check: it teaches nothing (never reached under ADR-059 item 35; kept as the safety net). Returns what
        happened (for the counts)."""
        if unchecked:
            with self._lock:
                self.counts[column]["notTaughtByCard"] += 1
            return "ignored"
        if matched is None:
            matched = self.match(column, prepared)
        with self._lock:
            if matched is None or matched.retired:
                if prepared.get("box") is None:
                    return "nothing"
                self._next += 1
                found = self.prints[column]
                found.insert(0, Print(self._next, prepared, text))
                del found[LIMIT:]
                return "new"
            return self._count(column, matched, text, audited)

    def _count(self, column: str, p: Print, text: str, audited: bool) -> str:
        before = p.established()
        current = p.reading()[0]
        if text != current and space_free(text) != space_free(current):
            # A letter or digit read otherwise on a box the same as the print: never put down to noise.
            self._retire(column, p)
            self.counts[column]["retired_letters"] += 1
            if audited:
                self.counts[column]["audit_disagree"] += 1
            return "retired"
        p.reads[text] += 1
        if text != current:
            p.spaces += 1
            self.counts[column]["spaces"] += 1
        _text, _count, share = p.reading()
        if sum(p.reads.values()) >= UNSTABLE_READS and share < UNSTABLE_SHARE:
            self._retire(column, p)
            self.counts[column]["retired_unstable"] += 1
            return "retired"
        if not before and p.established():
            p.since = p.uses
            self.counts[column]["established"] += 1
        return "counted"

    def _retire(self, column: str, p: Print) -> None:
        p.retired = True
        found = self.prints[column]
        if p in found:
            found.remove(p)

    # ------------------------------------------------------------------ the record

    def summary(self) -> Dict[str, Dict[str, int]]:
        """Per value: boxes reused, audited, read, blank, marked; prints kept and established; prints retired."""
        with self._lock:
            out = {}
            for column, found in self.prints.items():
                counts = dict(self.counts[column])
                counts["prints"] = len(found)
                counts["establishedNow"] = sum(1 for p in found if p.established())
                out[column] = counts
            return out
