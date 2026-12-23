"""Do the first sheets of the scans folder look like the chosen template? Looked at in the background for the Process
screen before a run (src/generic/form_look.py; owner, 22 December 2026).

The screen asks (GET /api/batches/form) until the answer is there and simply stops asking when the folder or the template
is changed: a look nobody has asked about for ``ASKED_WITHIN`` seconds ends by itself, and so does every look when a run
starts. It asks again when the window comes back to the front and when a folder or template is chosen. An answer is kept
for ``KEPT`` seconds while its template and the folders and sheets that were looked at stay as they were.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.generic.sheet_list import changed

KEPT = 600.0  # seconds an answer is kept (while the folder and the template are unchanged)
KEPT_UNKNOWN = 60.0  # the same when there was nothing to say (a slow drive may answer next time)
ASKED_WITHIN = 5.0  # a look nobody asks about any more ends
SETTLED = 2.0  # scans still being copied in: the answer stands this long before the changed folder is looked at again
GIVEN_UP = 15.0  # a look held up inside Windows (a network drive that stopped answering): nothing is said
AT_ONCE = 2  # looks going on together (two windows)

Templates = Callable[[], List[Tuple[str, str, Path, bool]]]

UNKNOWN: Dict[str, Any] = {"verdict": "unknown", "looked": 0, "errors": 0, "noMarks": 0, "unsure": 0, "folders": []}


class _Look:
    def __init__(self, times: Dict[Path, Any], template: Any) -> None:
        self.times = times  # when the scans folder, and what was looked at in it, was last changed
        self.template = template
        self.begun = self.asked = time.monotonic()
        self.answer: Optional[Dict[str, Any]] = None
        self.ended: Optional[float] = None
        self.stopped = False

    def stop(self) -> bool:
        return self.stopped or time.monotonic() - self.asked > ASKED_WITHIN

    def run(self, scans: Path, template: Path, resource_config: Optional[Path], others: Templates) -> None:
        from src.generic.form_look import Stopped, look, name_templates
        from src.generic.run_hooks import skip_dir_for

        try:
            found = look(scans, template, resource_config, skip_dir_for(scans), self.stop)
            sheets = found.pop("sheets")
            self.times = {**found.pop("times", {}), **self.times}
            if found["verdict"] == "other":
                self.answer = dict(found, naming=True)  # said at once; the template they do look like may follow
                try:
                    found["named"] = name_templates(sheets, others(), resource_config, self.stop)
                except OSError:
                    pass  # the list of templates could not be read just now: none is named
            self.answer = found
        except Stopped:
            self.stopped = True
        except Exception:  # only advice: whatever is wrong with the folder or the template, the run says it
            self.answer = dict(UNKNOWN)
        finally:
            self.ended = time.monotonic()


class FormLooks:
    def __init__(self, resource_config: Callable[[], Optional[Path]]) -> None:
        self._resource_config = resource_config
        self._lock = threading.Lock()
        self._looks: Dict[Tuple[str, str], _Look] = {}

    def get(self, scans: Path, template_id: str, template: Path, others: Templates, templates_folder: Path) -> Dict[str, Any]:
        """``{"state": "looking"}``, or ``{"state": "done", "verdict", ...}`` (form_look.look; ``named``: the templates these
        sheets do look like, ``naming``: those are still being looked for, ask again). Starts a look when there is none.
        ``templates_folder``: the user's templates; one added or deleted there may be the one to name."""
        key = (os.path.normcase(os.path.abspath(str(scans))), template_id)
        # Files are asked about outside the lock: a network drive may take its time, and Start needs the lock.
        template_changed = (changed(template), changed(template.parent / "reference.jpg"), changed(templates_folder))
        folder_changed = {Path(scans): changed(scans)}
        with self._lock:
            kept = self._looks.get(key)
        scans_changed = kept is not None and any(changed(path) != when for path, when in kept.times.items())
        now = time.monotonic()
        with self._lock:
            for old in [name for name, item in self._looks.items() if item.stopped or self._old(item, now)]:
                self._looks.pop(old)
            found = self._looks.get(key)
            if found is not None and (found.template != template_changed or (
                    found is kept and scans_changed and found.ended is not None and now - found.ended > SETTLED)):
                found.stopped = True
                found = None
            if found is None:
                going = sum(1 for item in self._looks.values() if item.ended is None and now - item.begun < GIVEN_UP)
                if going >= AT_ONCE:
                    return {"state": "looking"}
                found = self._looks[key] = _Look(folder_changed, template_changed)
                threading.Thread(target=found.run, args=(Path(scans), Path(template), self._resource_config(), others),
                                 name="crator-form-look", daemon=True).start()
            found.asked = now
            answer = found.answer
            if answer is None:
                return {"state": "looking"} if now - found.begun < GIVEN_UP else dict(UNKNOWN, state="done")
            return dict(answer, state="done")

    @staticmethod
    def _old(item: _Look, now: float) -> bool:
        if item.ended is None:
            return now - item.begun > KEPT_UNKNOWN  # held up inside Windows: tried again then
        return now - item.ended > (KEPT if item.answer and item.answer["verdict"] != "unknown" else KEPT_UNKNOWN)

    def stop(self) -> None:
        """A run starts (or CRATOR closes): no look goes on beside it. The answers are kept."""
        with self._lock:
            for item in self._looks.values():
                if item.ended is None:
                    item.stopped = True

    def forget(self, scans: Path) -> None:
        """The scans of ``scans`` moved (ADR-057): what was seen in it, or in a folder holding it or in it, is dropped."""
        moved = os.path.normcase(os.path.abspath(str(scans)))
        with self._lock:
            for key, item in list(self._looks.items()):
                if key[0] == moved or key[0].startswith(moved + os.sep) or moved.startswith(key[0].rstrip("\\/") + os.sep):
                    item.stopped = True
                    self._looks.pop(key)
