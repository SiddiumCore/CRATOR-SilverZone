"""The correction window: has a student written on the printed details of a sheet? (SilverZone, ADR-064)

The details the ERP prints on each sheet (school, names, class, section, serial, subject, paper type, the printed
codes) are not read any more (owner, 22 November 2026: "we only need the correction window"). A template marks
where they are printed with a zone of its own, ``kind: "correction"`` (fields.normalize_zone)::

    {"id": "z_printed", "kind": "correction", "name": "Printed details", "rect": [x, y, w, h],
     "printBoxes": [{"name": "School", "rect": [x, y, w, h]}, ...],   # where each detail is printed
     "ignore": [[x, y, w, h], ...]}                                # areas inside it not looked at

It has no column and is never read. Every sheet the bubble reading straightens is checked (``CorrectionCheck``, in
the bubble worker: runner.SheetProcessor), and its record row says so (``printedCheck``: ``marked``, ``clean`` or
``unchecked``); the result files' Correction column is 1, 0, or blank when the check could not run
(``sheet_state``). A printed-details zone of a template made before (``handwriting`` with ``printed: true``, ADR-055)
is the same window (``windows``): its values' boxes are its print boxes, it is never read and has no columns.

**The detector** is one function, ``correction_marks`` (with ``correction_prepare`` for the part that depends on the
template alone); every check of a sheet goes through it. It is the correction check of ADR-065
(``src/generic/correction_marks.py``: a learned print-versus-writing finder and a second stage that keeps corrections
only, the policy ``"corrections"``; its operating point is ``THRESHOLD`` in ``correction_stage2.py``). Its inputs, per
window: the window's crop of the scan (colour, one pixel per template unit), the print boxes and the areas not looked
at relative to that crop (the window's ``ignore`` and every other zone of the template that overlaps it, such as the
barcodes), and the template picture's crop of the window.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Tuple

if TYPE_CHECKING:  # numpy and OpenCV are loaded where a sheet is checked: the template model (fields) imports this module
    import numpy as np

KIND = "correction"
MARKED, CLEAN, UNCHECKED = "marked", "clean", "unchecked"
STATES = (MARKED, CLEAN, UNCHECKED)
# The record row's key (runner.SheetProcessor): the check's verdict on this sheet.
ROW_KEY = "printedCheck"
# The record row's key for the finder's own verdict (ADR-066): a mark of the size floor anywhere in a window (policy
# "P1", no second stage). Only such a sheet is sent to AI for its verdict; set whenever the check ran.
FLAG_KEY = "printedFlag"
# The handwriting row's key for AI's verdict on the sheet's window (ADR-066, ``ai_correction``): ``{"state": marked |
# clean, "kind": ...}``. Where it is, AI decided the sheet's Correction.
AI_KEY = "aiCorrection"


# ------------------------------------------------------------------------------------------------ the detector

# The policy the run uses (ADR-065): corrections only; "P1" (any mark of the size floor) is kept in the module.
POLICY = "corrections"


def correction_prepare(reference: Optional[np.ndarray], shape: Tuple[int, int], value_rects: Sequence[Sequence[float]]) -> Any:
    """What the detector takes from the template picture of a window, the same for every sheet (made once per window
    and crop size): ``correction_marks.prepare`` (ADR-065)."""
    from src.generic import correction_marks as detector

    return detector.prepare(reference, shape, value_rects)


def correction_marks(
    crop: np.ndarray,
    value_rects: Sequence[Sequence[float]],
    ignore_rects: Sequence[Sequence[float]] = (),
    reference: Optional[np.ndarray] = None,
    prepared: Any = None,
) -> Dict[str, Any]:
    """THE detector: writing on a window of one sheet, ``{"marked": bool, ...}``. ``crop``: the window (colour, one
    pixel per template unit, ``printed_check.page_crop``); ``value_rects``: the print boxes and ``ignore_rects``: the
    areas not looked at, both relative to the crop; ``reference``: the template picture's crop of the window;
    ``prepared``: ``correction_prepare(reference, crop's shape, value_rects)``, made once by the caller. The correction
    check of ADR-065, ``correction_marks.marks`` under ``POLICY`` (ADR-064: the accurate detector replaces the rules
    here, nowhere else); ``where`` (the marks that count, relative to the crop) is for the drawer's Test."""
    from src.generic import correction_marks as detector

    return detector.marks(crop, value_rects, ignore_rects, reference, prepared, policy=POLICY)


def correction_verdicts(
    crop: np.ndarray,
    value_rects: Sequence[Sequence[float]],
    ignore_rects: Sequence[Sequence[float]] = (),
    reference: Optional[np.ndarray] = None,
    prepared: Any = None,
) -> Tuple[bool, bool]:
    """(marked, flagged) of one window from ONE pass of the finder (ADR-066): ``marked`` is ``correction_marks``'s
    verdict (``POLICY``), ``flagged`` the same marks under "P1" (any mark of the size floor, no second stage), the
    finder's own verdict that sends the sheet to AI. The detector module's own pieces, in ``marks``' order (a test holds
    both equal to ``marks`` under either policy)."""
    from src.generic import correction_marks as detector

    shape = tuple(crop.shape[:2])
    if prepared is None or tuple(prepared.get("shape") or ()) != shape:
        prepared = detector.prepare(reference, shape, value_rects)
    if hasattr(detector, "candidates"):
        found, chance, ink = detector.candidates(crop, ignore_rects, prepared)
    else:
        chance, ink = detector.cell_chances(crop, ignore_rects, prepared)
        found = detector.found_marks(chance, ink, ignore_rects) + detector.colour_marks(crop, ignore_rects, prepared)
    flagged = any(detector.counts(mark, value_rects, "P1") for mark in found)
    if detector.POLICIES[POLICY].get("second_stage"):
        detector.score_marks(found, crop, ink, chance, value_rects)
    marked = any(detector.counts(mark, value_rects, POLICY) for mark in found)
    return marked, flagged


# ------------------------------------------------------------------------------------------------ the windows

def from_printed_zone(zone: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A printed-details zone of a template made before ADR-064 (``handwriting``, ``printed: true``, a box for each
    value) as a correction window: its values' boxes are its print boxes; ``legacy`` (it is checked against the
    template picture exactly as before). None for any other zone."""
    if not isinstance(zone, dict) or zone.get("kind") != "handwriting" or zone.get("printed") is not True:
        return None
    outputs = [output for output in zone.get("outputs") or [] if isinstance(output, dict)]
    if not outputs or any(output.get("rect") is None for output in outputs):
        return None
    window = {key: copy.deepcopy(zone[key]) for key in ("id", "name", "rect", "locked") if key in zone}
    window["kind"] = KIND
    window["printBoxes"] = [{"name": str(output.get("name") or ""), "rect": list(output["rect"])} for output in outputs]
    if zone.get("ignore"):
        window["ignore"] = copy.deepcopy(zone["ignore"])
    return window


def windows(meta: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The template's correction windows (copies): its ``correction`` zones and, read as windows, the printed-details
    zones of a template or run snapshot made before (``legacy``: True)."""
    found = []
    for zone in (meta or {}).get("zones") or []:
        if isinstance(zone, dict) and zone.get("kind") == KIND:
            found.append(copy.deepcopy(zone))
            continue
        legacy = from_printed_zone(zone)
        if legacy is not None:
            legacy["legacy"] = True
            found.append(legacy)
    return found


def has_window(meta: Optional[Dict[str, Any]]) -> bool:
    return bool(windows(meta))


def is_window(zone: Dict[str, Any]) -> bool:
    return zone.get("kind") == KIND or from_printed_zone(zone) is not None


# ------------------------------------------------------------------------------------------------ one sheet

def _overlaps(rect: Sequence[float], other: Sequence[float]) -> bool:
    x, y, w, h = rect
    ox, oy, ow, oh = other
    return x < ox + ow and ox < x + w and y < oy + oh and oy < y + h


class CorrectionCheck:
    """The template's windows and what the detector needs for them; ``state(scan, page_to_original)`` per sheet."""

    def __init__(self, meta: Optional[Dict[str, Any]], *folders: Path) -> None:
        meta = meta or {}
        self.windows = windows(meta)
        self.others = [zone for zone in meta.get("zones") or [] if isinstance(zone, dict) and not is_window(zone)]
        self.folders = [Path(folder) for folder in folders if folder]
        self.reference_name = str(meta.get("reference") or "reference.jpg")
        self.full = meta.get("referenceFull") if isinstance(meta.get("referenceFull"), dict) else None
        self._pictures: Dict[str, Optional[np.ndarray]] = {}
        self._parts: Dict[Tuple[int, Tuple[int, ...]], Any] = {}  # per window and crop size (threads may make one twice)
        self._references: Dict[int, Optional[np.ndarray]] = {}

    @classmethod
    def for_template(cls, meta: Optional[Dict[str, Any]], *folders: Path) -> Optional["CorrectionCheck"]:
        """None for a template without a window (no Correction column, nothing to check)."""
        return cls(meta, *folders) if has_window(meta) else None

    def _picture(self, name: str) -> Optional[np.ndarray]:
        import cv2

        if name not in self._pictures:
            image = None
            for folder in self.folders:
                path = folder / name
                if path.is_file():
                    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
                    if image is not None:
                        break
            self._pictures[name] = image
        return self._pictures[name]

    def reference(self, index: int) -> Optional[np.ndarray]:
        """The template picture's crop of window ``index``: the page picture (``reference.jpg``), white outside the
        page, as before ADR-064 for a legacy window; for a ``correction`` window the parts outside the page come
        from ``reference_full.jpg`` when the template has one (print right of the page, such as the black dot at the
        top right of the owner's sheets, is then print, not writing)."""
        if index in self._references:
            return self._references[index]
        import numpy as np

        from src.generic.printed_check import page_crop

        window = self.windows[index]
        page = self._picture(self.reference_name)
        crop = page_crop(page, np.eye(3), window["rect"]) if page is not None else None
        if crop is not None and not window.get("legacy") and self.full and self.full.get("file"):
            full = self._picture(str(self.full["file"]))
            if full is not None:
                fx, fy, fw, fh = [float(value) for value in self.full["rect"]]
                to_full = np.array([[full.shape[1] / fw, 0.0, -fx * full.shape[1] / fw],
                                    [0.0, full.shape[0] / fh, -fy * full.shape[0] / fh], [0.0, 0.0, 1.0]])
                wide = page_crop(full, to_full, window["rect"])
                x, y, w, h = window["rect"]
                rows = (np.arange(crop.shape[0]) * h / crop.shape[0] + y)
                cols = (np.arange(crop.shape[1]) * w / crop.shape[1] + x)
                outside = ((rows < 0) | (rows >= page.shape[0]))[:, None] | ((cols < 0) | (cols >= page.shape[1]))[None, :]
                crop = np.where(outside[..., None], wide, crop)
        self._references[index] = crop
        return crop

    def marked(self, image: np.ndarray, page_to_original: np.ndarray) -> List[str]:
        """The names of the windows written on, on one sheet (``image``: the scan in colour)."""
        return self.verdicts(image, page_to_original)[0]

    def verdicts(self, image: np.ndarray, page_to_original: np.ndarray) -> Tuple[List[str], bool]:
        """(the names of the windows written on, whether the finder found a mark of the size floor in any window: the
        sheet goes to AI, ADR-066) for one sheet, one finder pass a window (``correction_verdicts``)."""
        from src.generic.printed_check import page_crop

        found: List[str] = []
        flagged = False
        for index, window in enumerate(self.windows):
            x, y, _w, _h = window["rect"]
            crop = page_crop(image, page_to_original, window["rect"])
            inside = [other["rect"] for other in self.others if _overlaps(other["rect"], window["rect"])] + list(window.get("ignore") or [])
            ignore = [[r[0] - x, r[1] - y, r[2], r[3]] for r in inside]
            rects = [[box["rect"][0] - x, box["rect"][1] - y, box["rect"][2], box["rect"][3]] for box in window.get("printBoxes") or []]
            key = (index, tuple(crop.shape[:2]))
            if key not in self._parts:
                self._parts[key] = correction_prepare(self.reference(index), crop.shape[:2], rects)
            marked, any_mark = correction_verdicts(crop, rects, ignore, None, self._parts[key])
            flagged = flagged or any_mark
            if marked:
                found.append(str(window.get("name") or window.get("id") or ""))
        return found, flagged

    def state(self, scan: Path, page_to_original: Optional[np.ndarray]) -> Dict[str, Any]:
        """``{ROW_KEY: marked | clean | unchecked, FLAG_KEY: bool}`` for one straightened sheet (the scan opened again,
        in colour: the bubble reading reads it grey); ``FLAG_KEY`` only when the check ran (ADR-066). Never raises: a
        sheet the check fails on is ``unchecked``."""
        if page_to_original is None:
            return {ROW_KEY: UNCHECKED}
        import cv2
        import numpy as np

        try:
            image = cv2.imread(str(scan), cv2.IMREAD_COLOR)
            if image is None:
                return {ROW_KEY: UNCHECKED}
            marked, flagged = self.verdicts(image, np.asarray(page_to_original, dtype=np.float64))
            return {ROW_KEY: MARKED if marked else CLEAN, FLAG_KEY: bool(flagged)}
        except Exception:
            return {ROW_KEY: UNCHECKED}


# ------------------------------------------------------------------------------------------------ the Correction column

def sheet_state(row: Dict[str, Any], written: Optional[Dict[str, Any]], legacy_printed: Sequence[str], window: bool,
                values: Dict[str, Any]) -> Optional[str]:
    """What a sheet's Correction says: ``marked`` (1), ``clean`` (0), ``unchecked`` (blank) or None (the batch has no
    window: no Correction column). ``row``: its record row (``ROW_KEY`` from the bubble reading); a row without it was
    read before ADR-064: the handwriting reading's check decides, as it did (``legacy_printed``: the printed values of
    that batch's template; ``written``: the sheet's handwriting row; ``values``: the sheet's values)."""
    state = row.get(ROW_KEY)
    if state in STATES:
        decided = ai_state(row, written)  # ADR-066: AI's verdict on a sheet the finder sent to it, where it answered
        return decided if decided is not None else state
    if legacy_printed:
        from src.generic.runstore import printed_checked

        if not printed_checked(written, legacy_printed):
            return UNCHECKED
        return MARKED if any(column in values for column in (written or {}).get("marked") or []) else CLEAN
    return UNCHECKED if window else None


def value_columns(meta: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """``{detail: column}`` of the corrected values AI reads (ADR-068): the print boxes of the template's window sent to
    AI (``ai_correction.ai_window``) that name a column; {} when none does (then nothing is asked for values)."""
    from src.generic.ai_correction import ai_window

    window = ai_window(meta)
    found: Dict[str, str] = {}
    for box in (window or {}).get("printBoxes") or []:
        detail, column = box.get("detail"), box.get("column")
        if detail and column and detail not in found:
            found[str(detail)] = str(column)
    return found


# The issue of a corrected value AI could not read for sure (ADR-068): the column is named in Handwriting To Check.
UNCLEAR_CODE = "cr_unclear"


def show_values(sheet: Dict[str, Any], written: Optional[Dict[str, Any]], columns: Dict[str, str]) -> None:
    """Lay AI's corrected values over a sheet (in place; ``runstore.load_run`` and ``overlay.overlay_base`` alike), the
    one rule for every screen and file (ADR-068): only where AI's verdict made the sheet's Correction 1 (``ai_state``
    "marked"), each detail's value into its column, a detail AI could not read for sure as an issue of its column
    (Handwriting To Check names it). Anywhere else (no AI, no answer, AI said 0, the values not read) the columns stay
    blank. ``columns``: ``value_columns`` of the batch's template."""
    if not columns or ai_state(sheet, written) != MARKED:
        return
    answer = (written or {}).get(AI_KEY) or {}
    values = answer.get("values") if isinstance(answer.get("values"), dict) else {}
    unclear = answer.get("unclear") if isinstance(answer.get("unclear"), list) else []
    from src.generic.assemble import issue

    for detail, column in columns.items():
        if column not in sheet["values"]:
            continue
        if detail in values:
            sheet["values"][column] = str(values[detail])
        elif detail in unclear:
            sheet["issues"].append(issue(column, UNCLEAR_CODE))


def ai_state(row: Dict[str, Any], written: Optional[Dict[str, Any]]) -> Optional[str]:
    """AI's verdict on a sheet's window (``marked`` or ``clean``, ADR-066), or None when AI did not decide it: the sheet
    was not checked, the finder did not send it, or no answer of AI was laid over (no AI in the run, Google gave none).
    ``row``: its record row; ``written``: its handwriting row (``AI_KEY``, laid over by ``ai_batch.merge_answers``)."""
    if row.get(ROW_KEY) not in (MARKED, CLEAN) or row.get(FLAG_KEY) is not True:
        return None
    answer = (written or {}).get(AI_KEY)
    state = answer.get("state") if isinstance(answer, dict) else None
    return state if state in (MARKED, CLEAN) else None
