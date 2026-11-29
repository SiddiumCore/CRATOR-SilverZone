"""A batch's sheets with every layer applied, one sheet at a time (ADR-056).

``runstore.load_run`` builds every sheet of a batch in memory at once (3.4 GB for 1,09,080 sheets, measured 14 November
2026). This module gives the same sheets, equal key for key, while holding one at a time:

- ``overlay_sheet(row, layers)``: ONE sheet's current values, issues and flags from its record row, its handwriting row
  and its corrections (the per-sheet part of ``load_run``). The finish writes the result files with it; the Results
  index (ADR-056 stage 2) is built with the same function.
- ``BatchChecks``: what depends on the other sheets (a value read on two sheets, "Same on every sheet" values) and the
  final status, learned in a first pass over the overlaid sheets and applied in the second.
- ``iter_sheets(output_dir)``: both passes over ``sheets.jsonl``; yields every sheet in run order, each equal to
  ``load_run(output_dir)[1][k]`` (tests/test_overlay.py keeps ``load_run`` as the oracle).

The handwriting rows are kept as their JSON text and read when a sheet asks for its row.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from src.generic.assemble import INFORMATION, issue, sheet_status
from src.generic.correction import MARKED, UNCHECKED, ai_state, has_window, sheet_state, show_values, value_columns
from src.generic.name_hint import notes as name_hint_notes
from src.generic.runstore import (
    _merge_handwriting,
    identity_columns,
    intelligence_on,
    load_template_meta,
    path_key,
    read_edits,
    read_summary,
    run_dir,
    SAME_MIN_SHEETS,
)
from src.generic.value_checks import form_issues

__all__ = ["Layers", "HandwritingRows", "overlay_sheet", "overlay_base", "apply_edits", "BatchChecks", "first_pass", "sheet_rows", "iter_sheets"]


def _lines(path: Path, errors: str = "strict") -> Iterator[Tuple[str, Dict[str, Any]]]:
    """``(text, row)`` of every JSON line of a file, as ``runstore._read_jsonl`` reads it (blank and broken lines skipped)."""
    if not path.is_file():
        return
    with path.open("r", encoding="utf-8", errors=errors) as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield line, json.loads(line)
            except json.JSONDecodeError:
                continue


def sheet_rows(output_dir: Path) -> Iterator[Dict[str, Any]]:
    """The batch's record rows (``sheets.jsonl``), one at a time, in run order."""
    for _text, row in _lines(run_dir(output_dir) / "sheets.jsonl"):
        yield row


class HandwritingRows:
    """Handwriting rows by sheet path, as ``runstore._Handwriting`` finds them (the exact path first, the resolved path
    on a miss), kept as text. A sheet whose exact path has no row has none unless some row was not matched by any
    sheet's exact path: only then are paths resolved (``realpath``), so a batch whose handwriting was stopped part-way
    costs no file system call for each sheet without a row."""

    def __init__(self, path: Path, errors: str = "strict") -> None:
        self.exact: Dict[str, str] = {}
        for text, row in _lines(path, errors):
            self.exact[str(row.get("path", ""))] = text
        self.fallback = False  # set when a row is not matched exactly by any sheet (see ``bind``)
        self._resolved: Optional[Dict[str, str]] = None

    def bind(self, sheet_paths: set) -> bool:
        """Learn the batch's sheet paths: True when every row is matched by one exactly (no path is ever resolved)."""
        self.fallback = any(key not in sheet_paths for key in self.exact)
        return not self.fallback

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        if not self.exact:
            return None
        text = self.exact.get(path)
        if text is None:
            if not self.fallback:
                return None
            if self._resolved is None:
                self._resolved = {path_key(key): value for key, value in self.exact.items()}
            text = self._resolved.get(path_key(path))
            if text is None:
                return None
        return json.loads(text)


class Layers:
    """What every sheet's overlay needs, read once: the summary as ``load_run`` gives it, the handwriting rows, the
    corrections, and the template's lists (identity columns, "Same on every sheet" columns, quiet, checked and printed
    columns)."""

    def __init__(self, output_dir: Path, intelligent: Optional[bool] = None, handwriting: Any = None, edits: Optional[Dict[str, Any]] = None) -> None:
        """``handwriting`` / ``edits``: given by the caller (the Results index reads one sheet's rows by their place)
        instead of read whole here."""
        output_dir = Path(output_dir)
        self.output_dir = output_dir
        folder = run_dir(output_dir)
        summary = read_summary(output_dir)
        try:
            _document, meta = load_template_meta(output_dir)
        except (FileNotFoundError, json.JSONDecodeError):  # a refused read is raised: never files without its columns
            meta = None
        from src.generic.fields import answer_columns, checked_columns, quiet_columns, same_value_columns, zone_columns
        from src.generic.handwriting_plan import printed_columns

        self.identity = identity_columns(meta)
        self.same = same_value_columns(meta)
        summary["answerColumns"] = answer_columns(meta) if meta else None
        self.corrected = value_columns(meta)  # AI's corrected values (ADR-068): as runstore.load_run's
        summary["handwritingColumns"] = [
            column for zone in (meta or {}).get("zones") or [] if zone.get("kind") in ("handwriting", "icr") for column in zone_columns(zone)
        ] + list(self.corrected.values())
        summary["printedColumns"] = printed_columns(meta)
        summary["correctionWindow"] = has_window(meta)  # ADR-064: as runstore.load_run's summary
        from src.generic.handwriting_plan import not_read_columns

        summary["notReadColumns"] = not_read_columns(meta)  # ADR-061: as runstore.load_run's summary
        self.summary = summary
        self.meta = meta
        self.quiet = quiet_columns(meta)
        self.checks = checked_columns(meta)
        self.printed = list(summary["printedColumns"])
        self.window = bool(summary["correctionWindow"])
        self.handwriting = HandwritingRows(folder / "handwriting.jsonl") if handwriting is None else handwriting
        self.edits = read_edits(output_dir) if edits is None else edits
        self.smart = intelligence_on(summary) if intelligent is None else bool(intelligent) and bool(summary.get("intelligenceColumns"))


def overlay_sheet(row: Dict[str, Any], layers: Layers) -> Dict[str, Any]:
    """One sheet with its own layers applied: the reading shown (Intelligence), handwriting, form checks, corrections,
    verified. Not yet: what depends on other sheets and the final status (``BatchChecks``)."""
    sheet = overlay_base(row, layers)
    return apply_edits(sheet, layers.edits.get(sheet.get("rel") or sheet.get("path")) or {})


IMAGE_CHANGED = "_imageChanged"  # overlay_base's mark for apply_edits: the scan changed since it was read


def overlay_base(row: Dict[str, Any], layers: Layers) -> Dict[str, Any]:
    """``overlay_sheet`` before the corrections: the reading shown, handwriting and form checks (the Results index keeps
    this part, so a correction needs no record line: ``apply_edits``). Carries ``IMAGE_CHANGED`` for ``apply_edits``."""
    sheet = dict(row)
    layer = sheet.pop("ai", None) if layers.smart else None
    sheet.pop("ai", None)
    sheet["values"] = dict(row.get("values") or {})
    sheet["issues"] = list(row.get("issues") or [])
    if layer:
        sheet["values"].update(layer.get("values") or {})
        sheet["issues"] = list(layer.get("issues") or [])
        sheet["status"] = layer.get("status", sheet.get("status"))
        sheet["light"] = layer.get("light", sheet.get("light"))
    written = layers.handwriting.get(str(sheet.get("path", "")))
    correction = sheet_state(sheet, written, layers.printed, layers.window, sheet["values"])  # ADR-064
    if written:
        _merge_handwriting(sheet["values"], written)
        # Validated AI boxed readings supersede the offline reader's reasons.
        ai_boxed = set(written.get("aiBoxed") or []) & (written.get("values") or {}).keys()
        sheet["issues"] = [
            item for item in sheet["issues"]
            if not (item.get("col") in ai_boxed and item.get("code") in ("icr_low", "icr_date", "incomplete"))
        ]
        if written.get("error"):
            sheet["hwError"] = str(written["error"])[:200]
        if written.get("aiRead"):  # AI's own reading of a value laid over tidied or settled (ADR-062)
            sheet["aiRead"] = dict(written["aiRead"])
        crossed = list(dict.fromkeys(written.get("crossed") or []))
        for column in written.get("uncertain") or []:
            if column in sheet["values"] and column not in layers.quiet and column not in crossed:
                sheet["issues"].append(issue(column, "icr_low"))
        for column in crossed:
            if column in sheet["values"]:
                sheet["issues"].append(issue(column, "hw_crossed"))
        for column, offline in (written.get("disagree") or {}).items():
            if column in sheet["values"] and column not in layers.quiet:
                text = str(offline or "").strip()
                sheet["issues"].append(issue(column, "hw_disagree", f"offline read {text[:60]}" if text else "offline read nothing"))
        show_values(sheet, written, layers.corrected)  # AI's corrected values (ADR-068): as runstore.load_run
        if correction == MARKED:
            sheet["issues"].append(issue("", "pr_marked"))
        sheet["issues"].extend(name_hint_notes(written, sheet["values"]))  # a letter settled by another value (ADR-062)
    elif correction == MARKED:
        sheet["issues"].append(issue("", "pr_marked"))
    if correction == UNCHECKED:
        sheet["printedUnchecked"] = True
    elif ai_state(sheet, written) is not None:
        sheet["correctionBy"] = "ai"  # AI decided the sheet's Correction (ADR-066)
    if layers.checks:
        sheet["issues"].extend(form_issues(sheet["values"], layers.checks))
    if written and written.get("imageChanged"):
        sheet[IMAGE_CHANGED] = True
    return sheet


def apply_edits(sheet: Dict[str, Any], sheet_edits: Dict[str, Any]) -> Dict[str, Any]:
    """The corrections and verified mark of one sheet laid over ``overlay_base`` (in place; returns the sheet)."""
    image_changed = sheet.pop(IMAGE_CHANGED, False)
    edited_columns = set()
    for column, change in (sheet_edits.get("values") or {}).items():
        if column in sheet["values"]:
            sheet["values"][column] = str(change.get("v", ""))
            edited_columns.add(column)
    sheet["edited"] = sorted(edited_columns)
    sheet["verified"] = bool(sheet_edits.get("verified"))
    if edited_columns:
        sheet["issues"] = [item for item in sheet["issues"] if item.get("col") not in edited_columns or item.get("code") in INFORMATION]
    if sheet["verified"]:
        sheet["issues"] = [item for item in sheet["issues"] if item.get("code") in INFORMATION]
    if image_changed:
        sheet["issues"].append(issue("", "image_changed"))
    return sheet


class BatchChecks:
    """The checks across sheets, as ``load_run`` makes them after every sheet's own layers: a value read on more than
    one sheet (identity columns: "duplicate"), the "Same on every sheet" columns (``apply_same_values``), then the
    final status. ``observe`` every overlaid sheet in run order, then ``apply`` to each in the second pass."""

    def __init__(self, layers: Layers) -> None:
        self.identity = list(layers.identity)
        self.same = list(layers.same)
        # Per identity column: value -> [sheets with it, (index, file) of its first four in run order].
        self._groups: Dict[str, Dict[str, list]] = {column: {} for column in self.identity}
        # Per "Same on every sheet" column: value -> count over sheets not in error, in first-seen order.
        self._tally: Dict[str, Dict[str, int]] = {column: {} for column in self.same}
        self.common: Dict[str, str] = {}
        self.found: Dict[str, Dict[str, Any]] = {}

    def observe(self, sheet: Dict[str, Any]) -> None:
        for column in self.identity:
            value = str(sheet["values"].get(column, "")).strip()
            if value and "?" not in value and "*" not in value:
                group = self._groups[column].setdefault(value, [0, []])
                group[0] += 1
                if len(group[1]) < 4:
                    group[1].append((sheet.get("i"), sheet.get("file")))
        if sheet.get("status") == "error":
            return
        for column in self.same:
            value = str(sheet["values"].get(column, "")).strip()
            if value and "?" not in value:
                tally = self._tally[column]
                tally[value] = tally.get(value, 0) + 1

    def close(self) -> None:
        """After the first pass: each "Same on every sheet" column's common value, as ``apply_same_values`` finds it."""
        for column in self.same:
            tally = self._tally[column]
            if not tally:
                continue
            common, count = max(tally.items(), key=lambda item: item[1])
            total = sum(tally.values())
            if count < SAME_MIN_SHEETS or 2 * count <= total:
                continue
            self.common[column] = common
            self.found[column] = {"value": common, "count": count, "of": total}

    def apply(self, sheet: Dict[str, Any]) -> Dict[str, Any]:
        for column in self.identity:
            value = str(sheet["values"].get(column, "")).strip()
            if not value or "?" in value or "*" in value:
                continue
            group = self._groups[column].get(value)
            if group is None or group[0] <= 1 or sheet["verified"]:
                continue
            others = [file for index, file in group[1] if index != sheet.get("i")][:3]
            sheet["issues"].append(issue(column, "duplicate", f"{value} also on {', '.join(others)}"))
        for column in self.same:
            common = self.common.get(column)
            if common is None:
                continue
            if sheet.get("status") == "error" or sheet.get("verified") or column in (sheet.get("edited") or []):
                continue
            value = str(sheet["values"].get(column, "")).strip()
            if value == common:
                sheet["issues"] = [item for item in sheet["issues"] if not (item.get("col") == column and item.get("code") == "icr_low")]
            elif value and "?" not in value:
                sheet["issues"].append(issue(column, "icr_differs", f"{value}; most sheets have {common}"))
        was_error = sheet.get("status") == "error"
        resolved_error = was_error and (sheet["verified"] or bool(sheet["edited"]))
        if was_error and not resolved_error:
            if not any(item.get("code") in ("no_markers", "unreadable", "frame_check") for item in sheet["issues"]):
                sheet["issues"].insert(0, issue("", "no_markers"))
            sheet["status"] = "error"
        else:
            sheet["status"] = sheet_status(sheet["issues"])
        return sheet


def first_pass(output_dir: Path, layers: Layers, progress=None) -> Tuple[BatchChecks, int]:
    """Learn the batch checks (and the number of sheets). The handwriting rows are matched by exact path; when a row is
    matched by no sheet, the pass is made again with resolved paths (``HandwritingRows``), as ``load_run`` matches."""
    for attempt in (0, 1):
        checks = BatchChecks(layers)
        paths = set()
        count = 0
        for row in sheet_rows(output_dir):
            paths.add(str(row.get("path", "")))
            checks.observe(overlay_sheet(row, layers))
            count += 1
            if progress is not None:
                progress(count)
        if attempt == 0 and not layers.handwriting.bind(paths):
            continue  # a row no sheet names exactly: match by resolved path, again
        checks.close()
        return checks, count
    raise AssertionError("unreachable")


def iter_sheets(output_dir: Path, intelligent: Optional[bool] = None, layers: Optional[Layers] = None,
                checks: Optional[BatchChecks] = None) -> Iterator[Dict[str, Any]]:
    """Every sheet of the batch, overlaid and checked, in run order: equal to ``runstore.load_run(output_dir)[1]``."""
    layers = layers or Layers(output_dir, intelligent)
    if checks is None:
        checks, _count = first_pass(output_dir, layers)
    for row in sheet_rows(output_dir):
        yield checks.apply(overlay_sheet(row, layers))
