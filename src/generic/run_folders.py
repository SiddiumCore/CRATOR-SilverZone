"""Results folder names for "New dated folder for each run" (Process screen > Save results to).

Each run then writes to ``<chosen or default results folder>/<scans folder name> YYYY-MM-DD HH.MM``,
so earlier results are never replaced. Names are safe on Windows (no ``<>:"/\\|?*``,
no trailing dot or space) and unique: a second run in the same minute gets " (2)".
Standard library only.
"""

from __future__ import annotations

import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_NAME = 80  # characters kept from the scans folder name (Windows paths stay short)


def safe_folder_name(name: str, fallback: str = "Run") -> str:
    """A folder name Windows accepts, from any text (``fallback`` when nothing is left)."""
    text = _UNSAFE.sub("_", str(name or ""))
    text = " ".join(text.split())[:MAX_NAME]
    text = text.rstrip(" .")
    return text or fallback


def dated_folder_name(input_name: str, when: Optional[datetime] = None) -> str:
    """``"<scans folder name> YYYY-MM-DD HH.MM"`` (local time)."""
    stamp = (when or datetime.now()).strftime("%Y-%m-%d %H.%M")
    return f"{safe_folder_name(input_name)} {stamp}"


def _candidates(base: Path, name: str):
    yield base / name
    for index in range(2, 1000):
        yield base / f"{name} ({index})"


def next_free_folder(folder: Path) -> Path:
    """``<folder> (2)``, ``(3)`` ...: the first folder beside ``folder`` that does not exist yet (a new results
    folder offered instead of replacing the results ``folder`` holds; owner, 1 November 2026)."""
    folder = Path(folder)
    candidates = _candidates(folder.parent, folder.name)
    next(candidates)  # the folder itself
    for candidate in candidates:
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Too many results folders named '{folder.name}' in {folder.parent}")


def dated_run_folder(base: Path, input_name: str, when: Optional[datetime] = None) -> Path:
    """A results folder inside ``base`` that does not exist yet, named after the scans folder and the time."""
    base = Path(base)
    name = dated_folder_name(input_name, when)
    for candidate in _candidates(base, name):
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Too many results folders named '{name}' in {base}")


def create_dated_run_folder(base: Path, input_name: str, when: Optional[datetime] = None) -> Path:
    """Make and return the folder ``dated_run_folder`` names, atomically: two runs started in
    the same minute (two windows) never share a folder; the second gets " (2)"."""
    base = Path(base)
    name = dated_folder_name(input_name, when)
    for candidate in _candidates(base, name):
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            continue
    raise FileExistsError(f"Too many results folders named '{name}' in {base}")


def swap_record(output_dir: Path, staging: Path, final: Path, previous: Path, *, wait: float = 3600.0,
                waiting: Optional[Callable[[], None]] = None) -> None:
    """``swap_in_record`` under the batch's files lock, then its run.json lock (the one order: batch_lock, ADR-056).
    The files lock: never under a writer of the result files. The run.json lock (review R4-7): a writer of run.json
    (a name, a column order, the Intelligence switch, a handwriting record) that read the old record writes it over the
    new record's run.json otherwise (the old runId and counts, no resultName). ``waiting()``: told when either lock
    is held by someone else."""
    from src.generic.finish import files_lock
    from src.generic.runstore import summary_lock

    with files_lock(output_dir, wait=wait, waiting=waiting):
        with summary_lock(output_dir, wait=wait):
            swap_in_record(staging, final, previous)


class RecordNotSwapped(PermissionError):
    """A run's new record could not be put in place (a file of the batch's record held by another program past the
    swap's 30 s): its words say what the batch shows now and what to do."""


def not_swapped_words(staging: Path, final: Path, previous: Path) -> str:
    if final.exists():
        return ("The new reading could not be put in place: a file of the batch's record was held by another program "
                "(Windows refused to rename its .crator folder). The batch still shows its earlier reading: process it "
                f"again. The new reading is left in “{staging}” and is removed by the next run.")
    return ("The new reading could not be put in place, and the batch's earlier record could not be put back either: a "
            "file of it was held by another program. The earlier record is in "
            f"“{previous}”: rename that folder to .crator to see the earlier reading, or process the batch again. The "
            f"new reading is left in “{staging}”.")


def swap_in_record(staging: Path, final: Path, previous: Path, *, seconds: float = 30.0,
                   sleep: Callable[[float], None] = time.sleep,
                   clock: Callable[[], float] = time.monotonic) -> None:
    """Move a finished run record into place; the record it replaces becomes ``previous``.

    Windows refuses to rename a folder while a file inside it is open by a reader that
    did not allow deleting (the Results screen reading the last record, an antivirus or
    the search indexer). Such a hold lasts moments, so the swap is retried with a growing
    pause for up to ``seconds`` instead of failing a finished run after two seconds
    (inspection E3, 24 Oct 2026). Each attempt resumes where the last one stopped.
    """
    deadline = clock() + seconds
    pause = 0.1
    while True:
        try:
            if final.exists():
                if previous.exists():
                    shutil.rmtree(previous)
                final.rename(previous)
            staging.rename(final)
            return
        except OSError as error:
            if clock() + pause > deadline:
                # The new record could not go in: the batch's record it replaced is put back, never left without one
                # (the folder would show no results, and the next run would empty the new one).
                if not final.exists() and previous.exists():
                    try:
                        previous.rename(final)
                    except OSError:
                        pass
                raise RecordNotSwapped(getattr(error, "errno", None) or 13, not_swapped_words(staging, final, previous)) from error
            sleep(pause)
            pause = min(pause * 2, 2.0)
