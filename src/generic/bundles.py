"""A batch's name from its bundle folders (SilverZone; owner, 11 November 2026).

SilverZone forms bundles of answer sheets by subject. A bundle folder is named ``<subject letter>BDL<number>``:
``MBDL001`` is Mathematics (M), bundle (BDL) number 1. One input folder holds the bundles scanned together, of one
or more subjects and not always in sequence. The batch's result files are named after its bundles so the team can
see which bundles were done: by subject letter (alphabetical), then by bundle number, consecutive numbers as one
range, groups joined by ``_``:

    EBDL002 EBDL003 EBDL004 EBDL008 EBDL009 EBDL015 EBDL016 EBDL017 MBDL003 MBDL005 MBDL006 MBDL007
    -> E2-E4_E8-E9_E15-E17_M3_M5-M7

A folder that is not a bundle, or sheets lying directly in an input folder that has bundle folders, stop the batch
from being named: the owner chose that the run does not start until they are renamed or moved (``plan_batch``'s
``problem``). An input folder that is a bundle itself, with its sheets directly in it or in folders that are not
bundles ("Part 1"), is that one bundle (``EBDL002`` alone -> ``E2``).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# The subject's letter, "BDL", an optional space, hyphen or underscore, then the number, in any case: MBDL001,
# ebdl017, MBDL-7. Exactly the owner's scheme, so that no other folder ("Part 1", "Day 2", "Section 3", "M5",
# "MBDL005 (2)", "Rescan", "1. Input") is ever taken for a bundle and gives a batch a wrong name.
BUNDLE_NAME = re.compile(r"^([A-Za-z])BDL[ _-]?(\d{1,6})$", re.IGNORECASE)
# How many folder names a problem lists before "and N more".
NAMES_SHOWN = 3


def bundle_of(name: str) -> Optional[Tuple[str, int]]:
    """``(subject letter, bundle number)`` of a bundle folder's name (``MBDL005`` -> ``("M", 5)``), or None."""
    match = BUNDLE_NAME.match(str(name).strip())
    if not match:
        return None
    return match.group(1).upper(), int(match.group(2))


def batch_name(bundles: Sequence[Tuple[str, int]]) -> str:
    """``E2-E4_E8-E9_M3`` from ``(subject, number)`` pairs, in any order; a bundle given twice counts once."""
    numbers: Dict[str, set] = {}
    for subject, number in bundles:
        numbers.setdefault(subject.upper(), set()).add(int(number))
    parts: List[str] = []
    for subject in sorted(numbers):
        ordered = sorted(numbers[subject])
        start = previous = ordered[0]
        for number in ordered[1:] + [None]:
            if number is not None and number == previous + 1:
                previous = number
                continue
            parts.append(f"{subject}{start}" if start == previous else f"{subject}{start}-{subject}{previous}")
            if number is not None:
                start = previous = number
    return "_".join(parts)


def _listed(names: Sequence[str]) -> str:
    quoted = [f"\u201c{name}\u201d" for name in names[:NAMES_SHOWN]]
    more = len(names) - NAMES_SHOWN
    if more > 0:
        return ", ".join(quoted) + f" and {more} more"
    if len(quoted) == 1:
        return quoted[0]
    return ", ".join(quoted[:-1]) + " and " + quoted[-1]


@dataclass
class BatchPlan:
    """The batch an input folder makes: ``name`` (None when it cannot be named), its ``bundles``
    (``(folder, subject, number)``, folder "" for the input folder itself), and ``problem``, why not."""

    name: Optional[str]
    bundles: List[Tuple[str, str, int]] = field(default_factory=list)
    problem: Optional[str] = None
    sheets: int = 0

    def as_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "problem": self.problem,
            "sheets": self.sheets,
            "bundles": [{"folder": folder, "subject": subject, "number": number} for folder, subject, number in self.bundles],
        }


def plan_batch(input_dir: Path, sheets: Optional[Sequence[Path]] = None, chosen: Optional[Path] = None) -> BatchPlan:
    """The batch ``input_dir`` makes. ``sheets``: the scans a run would read (``runner.discover_sheets``,
    found here when not given); a sheet belongs to the bundle of its folder directly inside ``input_dir``.
    ``chosen``: the scans folder as the user chose it when ``input_dir`` is that folder resolved (a junction or a
    link named MBDL004 to a folder named otherwise): the batch is named after ``chosen``'s name, as the quick plan
    names it (review F8: one rule for both)."""
    input_dir = Path(input_dir)
    if sheets is None:
        from src.generic.runner import discover_sheets

        sheets = discover_sheets(input_dir)
    folders: Dict[str, int] = {}
    loose = 0
    prefix = os.path.join(str(input_dir), "")  # a sheet listed under it starts with it (no Path made: ADR-056)
    for sheet in sheets:
        text = str(sheet)
        if text.startswith(prefix):
            parts = text[len(prefix):].split(os.sep, 1)
        else:
            parts = Path(sheet).relative_to(input_dir).parts
        if len(parts) > 1:
            folders[parts[0]] = folders.get(parts[0], 0) + 1
        else:
            loose += 1
    return _plan(Path(chosen) if chosen is not None else input_dir, folders, loose, len(sheets))


def plan_batch_quick(input_dir: Path, skip_dir=None) -> BatchPlan:
    """``plan_batch`` without listing every sheet (ADR-056): the same name and the same problem, from the folders
    directly in ``input_dir`` that hold at least one sheet (each looked at until its first sheet) and the sheets lying
    in it. ``sheets`` is None (not counted); the run checks the plan again with every sheet when it starts."""
    from src.generic.sheet_list import has_sheet, top_level

    input_dir = Path(input_dir)
    try:
        names, loose = top_level(input_dir, skip_dir)
    except OSError as error:
        here = input_dir.name or str(input_dir)
        reason = getattr(error, "strerror", None) or error.__class__.__name__
        return BatchPlan(None, problem=f"“{here}” could not be read ({reason}). Check that this Windows account "
                                       "can open it, then choose it again.")
    # A folder in it that this account cannot read holds no sheet the run would read (os.walk leaves it out): left out
    # here too (has_sheet), as launch did, so a drive with "System Volume Information" is named as before.
    folders = {name: 1 for name in names if has_sheet(input_dir / name, skip_dir)}
    plan = _plan(input_dir, folders, loose, loose + len(folders))
    plan.sheets = None
    return plan


def _plan(input_dir: Path, folders: Dict[str, int], loose: int, total: int) -> BatchPlan:
    """The decision of ``plan_batch``: ``folders``, the folders directly in ``input_dir`` that hold sheets (with how
    many), ``loose`` the sheets lying in it, ``total`` every sheet."""
    here = input_dir.name or str(input_dir)
    if not total:
        return BatchPlan(None, problem=f"No sheet images (JPG, PNG, TIFF, BMP, WEBP) were found in \u201c{here}\u201d.")
    own = bundle_of(here)
    names = sorted(folders, key=lambda name: (name.casefold(), name))
    if not folders or (own is not None and not any(bundle_of(name) for name in names)):
        # The scans folder is the bundle itself: its sheets, and its folders (parts of it, "Part 1").
        if own is None:
            return BatchPlan(None, sheets=total, problem=(
                f"\u201c{here}\u201d is not a bundle folder, so the results cannot be named after its bundles. "
                "Put the sheets in a folder named after their bundle (for example MBDL001), or choose the folder "
                "that holds the bundle folders."))
        return BatchPlan(batch_name([own]), [("", own[0], own[1])], sheets=total)
    odd = [name for name in names if bundle_of(name) is None]
    if odd:
        what = "is not a bundle folder" if len(odd) == 1 else "are not bundle folders"
        return BatchPlan(None, sheets=total, problem=(
            f"{_listed(odd)} in \u201c{here}\u201d {what}: a bundle folder is named after its subject and number, "
            "for example MBDL001 or EBDL002. Rename or move it, then start again."))
    if loose:
        sheet_word = "sheet lies" if loose == 1 else "sheets lie"
        return BatchPlan(None, sheets=total, problem=(
            f"{loose} {sheet_word} directly in \u201c{here}\u201d, outside the bundle folders. Move "
            f"{'it' if loose == 1 else 'them'} into the bundle's folder, then start again."))
    bundles = [(name, *bundle_of(name)) for name in names]  # type: ignore[misc]
    return BatchPlan(batch_name([(subject, number) for _name, subject, number in bundles]), bundles, sheets=total)


def copies_layout(input_dir: Path, sheets: Optional[Sequence[Path]] = None) -> Dict[str, str]:
    """Where the JPG copies of ``input_dir`` go in Compressed Files (``jpg_compressor.get_compression_tasks``
    arguments): every copy ``under`` a folder of the scans folder's name when the scans folder is a bundle itself
    (its own sheets and its parts), else its sub-folders as they are, with the sheets lying in it ``loose_into`` a
    folder of its name."""
    input_dir = Path(input_dir)
    if sheets is None:
        from src.generic.run_hooks import skip_dir_for

        plan = plan_batch_quick(input_dir, skip_dir_for(input_dir))  # the bundles are known without every sheet
    else:
        plan = plan_batch(input_dir, sheets)
    name = input_dir.name
    if plan.bundles and plan.bundles[0][0] == "" and name:
        return {"under": name}
    return {"loose_into": name} if name else {}
