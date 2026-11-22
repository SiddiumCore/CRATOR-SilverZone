"""JPG copies of sheets scanned upside down, made again upright (ADR-063).

A run's JPG copies are made beside the reading, about as fast as it, so a copy is usually made before its sheet is
read and nothing is known yet of how the sheet lies. The run's copy job therefore makes every copy as before, then
waits for the bubble reading to end and makes the copy of each sheet the reading found upside down again, turned
(``jpg_compressor.compress_image_file(turn=True)``: the same name, size and quality, put in place in one step). The
job stays "running" until then, so the scans move after the run (which waits for the copies) never starts before.

Only the run's own record counts (its ``runId``): a run stopped or failed before its record was put in place leaves
every copy as it was made. JPG copies made alone (Process, compress only) have no template and keep the scan's
orientation.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

MARK = b'"turned":1'  # how a record line written by record_sink.record_line says it


def turned_scans(record_dir: Path, run_id: Optional[str]) -> List[str]:
    """The scans the run's record (``<batch>/.crator``) marks as read upside down; [] when it has none or the record in
    place is not this run's. Only lines holding the mark are parsed (the record of 1 lakh sheets is ~350 MB)."""
    folder = Path(record_dir)
    try:
        summary = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if run_id is not None and summary.get("runId") != run_id:
        return []
    if not summary.get("turned"):
        return []
    found: List[str] = []
    try:
        with (folder / "sheets.jsonl").open("rb") as handle:
            for line in handle:
                if MARK not in line:
                    continue
                try:
                    row = json.loads(line.decode("utf-8"))
                except ValueError:
                    continue
                if row.get("turned") and row.get("path"):
                    found.append(str(row["path"]))
    except OSError:
        return []
    return found


def copies_to_turn(tasks: Sequence[Tuple[str, str]], turned: Iterable[str]) -> List[Tuple[str, str]]:
    """The ``(scan, copy)`` pairs of the copy job whose scan is one of ``turned`` (the same file: ``path_key``)."""
    from src.generic.runstore import path_key

    wanted = {path_key(path): path for path in turned}
    if not wanted:
        return []
    names = {os.path.normcase(Path(path).name) for path in wanted.values()}
    by_name: Dict[str, List[Tuple[str, str]]] = {}
    for source, dest in tasks:
        name = os.path.normcase(Path(source).name)
        if name in names:
            by_name.setdefault(name, []).append((source, dest))
    pairs: List[Tuple[str, str]] = []
    for key, path in wanted.items():
        for source, dest in by_name.get(os.path.normcase(Path(path).name), []):
            if path_key(source) == key:
                pairs.append((source, dest))
                break
    return pairs


def remake(pairs: Sequence[Tuple[str, str]], stop_event=None) -> Tuple[int, List[str]]:
    """Make the copies of ``pairs`` again, turned upright; ``(made, errors)``. A stop ends it between two copies."""
    from src.tools import jpg_compressor

    made, errors = 0, []
    for source, dest in pairs:
        if stop_event is not None and stop_event.is_set():
            break
        try:
            jpg_compressor.compress_image_file(source, dest, stop_event, turn=True)
            made += 1
        except InterruptedError:
            break
        except Exception as error:  # one copy that cannot be made again never stops the others
            errors.append(f"{Path(source).name}: the copy could not be made again upright ({error})")
    return made, errors
