"""Before a run: do the first sheets of the scans folder look like the chosen template? (owner, 22 December 2026)

A sheet printed on another form is an error sheet (``form_check``), so a wrongly chosen template makes nearly a whole
batch errors. ``look`` says so before Start: it straightens and compares a few sheets exactly as the run will
(``SheetProcessor.align`` on the run's own copy of the template, with the marker size learned from the batch's first
sheets), so it never disagrees with the run about a sheet. It reads no answers, writes nothing in the scans folder and
opens one picture at a time.

The first sheet of the folder is looked at; when its print clearly fits, that is all. Otherwise four more are, spread
over the folder: one odd sheet says nothing (``_Folder.misfit``). With folders in the scans folder (bundles), each is
looked at so, up to ``FOLDERS`` of them: a batch may hold one bundle of another form. When none fits, the other
templates are tried on the same sheets, and one whose print clearly lines up with every one of them is named.

Measured on 23 December 2026 with what the run makes of each sheet, every sheet taken as a folder's first in turn: the
owner's 22 folders with his template (23,651 sheets) never warn. Of these folders and three of another form under a
wrong template (eight templates; 6,451 readings, a sample of each folder), 6,383 starts warn.
"""

from __future__ import annotations

import math
import tempfile
import time
from itertools import islice
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import cv2

from src.generic.sheet_list import ListingStopped, SkipDir, changed, folder_entries, sheets_in_order

SHEETS = 5  # looked at in one folder when its first sheet does not simply fit
ENOUGH = 3  # sheets that must have been looked at (or all of a smaller folder) before anything is said
NEARLY = 0.8  # of the sheets looked at must not fit: 4 of 5, 3 of 3. Fronts and backs in turn give 3 of 5 at most
SURE = 2  # of those are seen to be of another form (or nearly all are errors in the run): the others may only be pale
FOLDERS = 12  # folders in the scans folder that are looked at, spread over them
LISTED = 5000  # sheets of one folder the look is spread over (the names in a folder are always read all at once)
OTHER_FILES = 2  # a picture that cannot be opened is passed over for the next, this many times
SECONDS = 10.0  # then no more sheets are looked at (a slow network drive); what is known is said
NAMING_SECONDS = 8.0  # the same for trying the other templates
NAMING_SHEETS = 3  # sheets another template must fit, every one, to be named
NAMED = 3  # templates named at most (copies of one template fit alike)

# What the run makes of a sheet.
FITS, UNSURE, OTHER, NO_MARKS = "fits", "unsure", "other", "no marks"
ERRORS = (OTHER, NO_MARKS)

Stop = Callable[[], bool]


class Stopped(Exception):
    """Nobody waits for the look any more."""


class Checker:
    """What a run with one template makes of a scan: the run's own processor, without reading anything on the sheet."""

    def __init__(self, template_path: Path, resource_config: Optional[Path] = None) -> None:
        from src.generic.library import _LOCK
        from src.generic.runner import SheetProcessor, snapshot_template

        self._folder = tempfile.TemporaryDirectory(prefix="crator_look_")
        try:
            home = Path(self._folder.name)
            with _LOCK:  # a save of the template never finds its files open here
                snapshot = snapshot_template(template_path, home / "template")
            self.processor = SheetProcessor(str(snapshot), str(Path(template_path).parent),
                                            str(resource_config) if resource_config else None, str(home), str(home / "out"),
                                            read_zones=False, local_icr=False, save_zone_images=False)
            self.uses_markers = self.processor.uses_markers  # without corner markers no sheet is ever refused
            self.compares = self.processor.compares_print()
        except BaseException:
            self.close()
            raise

    def __enter__(self) -> "Checker":
        return self

    def __exit__(self, *_error: Any) -> None:
        self.close()

    def close(self) -> None:
        self._folder.cleanup()

    def judge(self, path: Path) -> Optional[str]:
        """FITS, UNSURE (read, but its print says nothing clear), OTHER or NO_MARKS (errors in the run); None: the picture
        cannot be opened."""
        try:
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if image is None:
                return None
            sheet, action, _detail = self.processor.align(image, path)
        except Exception:  # an error sheet in the run too, whatever the template: nothing about the form
            return None
        if sheet is None:
            return NO_MARKS
        if action == "flag":
            return OTHER
        return UNSURE if self.compares and sheet.orient is not None else FITS


def spread(count: int, places: int) -> List[int]:
    """At most ``places`` of ``count`` things, spread evenly, the first and the last among them."""
    if count <= places:
        return list(range(count))
    return [round(index * (count - 1) / (places - 1)) for index in range(places)]


def sheet_places(count: int) -> List[int]:
    """The sheets of a folder of ``count`` that are looked at, the first one first: spread over it, and by turns at an
    even and an odd place, so a folder of fronts and backs shows both."""
    places = spread(count, SHEETS)
    if count > 2 * SHEETS:
        places = [place - 1 if (place - index) % 2 else place for index, place in enumerate(places)]
    return places


class _Folder:
    """One folder of the scans folder and what its sheets came to."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.sheets = 0  # listed (0: only its first was needed)
        self.seen: List[Tuple[Path, str]] = []

    def count(self, *kinds: str) -> int:
        return sum(1 for _path, kind in self.seen if kind in kinds)

    def fits(self) -> bool:
        """Its first sheet, or more than one of the others, clearly shows the template's print."""
        return self.count(FITS) > (0 if len(self.seen) == 1 else SHEETS - math.ceil(NEARLY * SHEETS))

    def misfit(self) -> bool:
        """Nearly no sheet fits, and that is not only because they are hard to judge: sheets of the right form are read,
        however pale, with UNSURE at worst; OTHER takes the print of another form (form_check.py)."""
        if len(self.seen) < min(ENOUGH, max(1, self.sheets)) or self.count(OTHER, NO_MARKS, UNSURE) < NEARLY * len(self.seen):
            return False
        return self.count(OTHER) >= SURE or self.count(*ERRORS) >= NEARLY * len(self.seen)


def _look_in(name: str, sheets: Iterable[Path], judge: Callable[[Path], Optional[str]], out_of_time: Stop) -> _Folder:
    folder = _Folder(name)
    listing = iter(sheets)
    listed: List[Path] = []
    for path in islice(listing, 1 + OTHER_FILES):  # its first sheet (that can be opened)
        listed.append(path)
        found = judge(path)
        if found is not None:
            folder.seen.append((path, found))
            break
    if not listed or (folder.seen and folder.seen[0][1] == FITS):
        return folder
    looked = set(range(len(listed)))
    slow = False
    try:
        for path in islice(listing, LISTED - 1):
            listed.append(path)
    except ListingStopped:
        slow = True  # spread over what is listed; there may be more, so one or two sheets are never the whole folder
    folder.sheets = max(len(listed), ENOUGH if slow else 0)
    for place in sheet_places(len(listed))[1:]:
        for at in range(place, min(place + 1 + OTHER_FILES, len(listed))):
            if at in looked or out_of_time():
                continue
            looked.add(at)
            found = judge(listed[at])
            if found is not None:
                folder.seen.append((listed[at], found))
                break
        if folder.count(FITS) > SHEETS - math.ceil(NEARLY * SHEETS):
            break  # too many fit: nothing to say
    return folder


def look(scans: Path, template_path: Path, resource_config: Optional[Path] = None, skip_dir: Optional[SkipDir] = None,
         stop: Stop = lambda: False) -> Dict[str, Any]:
    """``{"verdict", "looked", "errors", "noMarks", "unsure", "folders", "sheets"}``. ``verdict``: "fits", "other" (no folder
    fits), "some" (``folders``, those of the scans folder that do not fit; the counts are theirs) or "unknown" (nothing to
    say: the template has no corner markers, no sheet could be judged, too little time ...). Of the sheets ``looked`` at,
    ``errors`` would be error sheets (``noMarks``: for want of the corner marks) and ``unsure`` would be read though
    their print hardly looks like the template's. ``sheets``: a few that do not fit, for ``name_templates``. ``times``: when
    the folders and sheets looked at were last changed; the answer holds as long as they are the same.
    ``stop()`` answering True ends it with ``Stopped``."""
    begun = time.monotonic()

    def out_of_time() -> bool:
        if stop():
            raise Stopped()
        return time.monotonic() - begun > SECONDS

    scans = Path(scans)
    times: Dict[Path, Optional[int]] = {}
    answer: Dict[str, Any] = {"verdict": "unknown", "looked": 0, "errors": 0, "noMarks": 0, "unsure": 0, "folders": [],
                              "sheets": [], "times": times}

    def judge(path: Path) -> Optional[str]:
        for item in (path, *path.parents):
            if item == scans:
                break
            times.setdefault(item, changed(item))
        return checker.judge(path)

    with Checker(template_path, resource_config) as checker:
        if not checker.uses_markers:
            return answer
        exclude = checker.processor.exclude
        try:
            top = folder_entries(scans, skip_dir, out_of_time)
            # As the run: the marker size of the first of the batch's first three sheets that shows it is tried first.
            checker.processor.learn_marker_hint(list(islice(sheets_in_order(scans, exclude, skip_dir, out_of_time, top), 3)))
        except ListingStopped:
            return answer
        loose = [entry for entry in top if not entry[1]]
        inside = [name for name, is_dir in top if is_dir]
        folders: List[_Folder] = []
        turns = ([("", loose)] if loose else []) + [(inside[index], None) for index in spread(len(inside), FOLDERS)]
        turns.sort(key=lambda turn: (turn[0] or loose[0][0]).lower())  # the batch's first sheet first
        for name, entries in turns:
            if out_of_time():
                break
            try:
                times[scans / name] = changed(scans / name)
                sheets = sheets_in_order(scans / name, exclude, skip_dir, out_of_time, entries)
                folders.append(_look_in(name, sheets, judge, out_of_time))
            except ListingStopped:
                break
        folders = [folder for folder in folders if folder.seen]
        if not folders:
            return answer
        misfits = [folder for folder in folders if folder.misfit()]
        counted = folders
        if not misfits:
            answer["verdict"] = "fits" if checker.compares and all(folder.fits() for folder in folders) else "unknown"
        elif not any(folder.fits() for folder in folders):
            answer["verdict"] = "other"
        else:
            answer["verdict"], answer["folders"], counted = "some", [folder.name for folder in misfits], misfits
        answer.update(looked=sum(len(folder.seen) for folder in counted), errors=sum(folder.count(*ERRORS) for folder in counted),
                      noMarks=sum(folder.count(NO_MARKS) for folder in counted), unsure=sum(folder.count(UNSURE) for folder in counted))
        if misfits:
            odd = [path for folder in misfits for path, kind in folder.seen if kind in ERRORS]
            answer["sheets"] = [odd[index] for index in spread(len(odd), NAMING_SHEETS)]
    return answer


def name_templates(sheets: Sequence[Path], templates: Iterable[Tuple[str, str, Path, bool]], resource_config: Optional[Path] = None,
                   stop: Stop = lambda: False) -> List[Dict[str, str]]:
    """``[{"id", "name"}]`` of ``templates`` (id, name, file, built in: those last) that every one of ``sheets`` clearly
    fits, at most ``NAMED``; built-in ones only when none of the user's own does.
    "Clearly": the sheet's print lines up with the template's picture the right way up and not turned (the upside-down
    test), as 10 of 6,451 real sheets of another form did by chance, never several of a folder; a template without
    corner markers or a usable picture is never named. Too little time to try them all: none is (another might fit)."""
    begun = time.monotonic()
    named: List[Dict[str, str]] = []
    if not sheets:
        return named
    for template_id, name, path, built_in in templates:
        if stop():
            raise Stopped()
        if built_in and named:
            break
        if time.monotonic() - begun > NAMING_SECONDS:
            return []
        try:
            with Checker(path, resource_config) as checker:
                if not checker.compares:
                    continue
                checker.processor.learn_marker_hint(sheets)
                if all(checker.judge(sheet) == FITS for sheet in sheets):
                    named.append({"id": template_id, "name": name})
        except Stopped:
            raise
        except Exception:  # a template that cannot be used is not named
            continue
        if len(named) == NAMED:
            break
    return named
