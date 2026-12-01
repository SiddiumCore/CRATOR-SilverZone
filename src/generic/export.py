"""Build the user-facing result files from a run record.

Always rebuilt from ``runstore.load_run`` so engine values, handwriting results
and reviewer edits are combined the same way everywhere. Files are written to
temporary names and atomically replaced, so a failure never leaves a
half-written CSV/XLSX next to a previous good one.
"""

from __future__ import annotations

import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.generic import result_layout
from src.generic.result_files import result_dir, result_path
from src.generic.runstore import intelligence_on, load_run, read_summary, write_current_counts

# The default order of CRATOR's own columns (File first, the rest after the template's columns). Since
# 10 November 2026 the Results screen's Column order can move them too: ``result_layout``.
LEAD_COLUMNS = ["File"]
# In-house edition (owner, 27 October 2026): after the template's columns, "Error" is 1 for a
# sheet that goes to people (unreadable, no markers, alignment unsure; status "error") and 0
# otherwise. An Error row leaves every bubble answer blank; codes and handwriting stay, so the
# sheet can still be identified. Once a reviewer verifies or edits it, it is no longer an error.
ERROR_COLUMN = "Error"
TRAIL_COLUMNS = ["Status", "Review Notes", "Folder", "File Path"]
# In-house edition (owner, 8 November 2026): nobody reviews the answers, so the team fixes only what is
# listed. Last by default (no other column moves), for a template with handwriting or boxed-character zones:
# the zone values of the sheet that are still flagged (unclear, possibly crossed out, not an e-mail address
# or mobile number), after AI when it was used, in the template's column order; blank when none.
CHECK_COLUMN = "Handwriting To Check"
STATUS_TEXT = {"ok": "OK", "review": "Needs review", "error": "Error"}
# The rows of an Excel worksheet, its header row included; the sheets after them go on in "Results (2)" (ADR-056).
XLSX_MAX_ROWS = 1_048_576


def _local_time(value: str) -> str:
    """ISO timestamp (UTC) -> '3 Oct 2026, 14:05' in local time; unchanged if unparseable."""
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(value)).astimezone().strftime("%d %b %Y, %H:%M").lstrip("0")
    except (TypeError, ValueError):
        return str(value or "")


def result_stem(output_dir: Path) -> str:
    name = Path(output_dir).resolve().name.strip() or "CRATOR-Results"
    return "".join(ch if ch not in '<>:"/\\|?*' else "_" for ch in name)


def column_titles(summary: Dict[str, Any]) -> Dict[str, str]:
    """The template columns' titles in the result files (``resultTitles``' columns: {name: title}; {} without any). A cell
    that names a column (Review Notes, Handwriting To Check) names it by its title there, as the header does (owner,
    1 December 2026: his ERP reads the titles); inside CRATOR (Results, the record) a column keeps its name."""
    return dict(result_layout.clean_titles(summary.get("resultTitles")).get("columns") or {})


def notes_for(sheet: Dict[str, Any], titles: Optional[Dict[str, str]] = None) -> str:
    """Review Notes: the sheet's issues, each "column: note", then the columns a reviewer edited; a column under its title
    in the files (``column_titles``), else its name."""
    from src.generic.assemble import OWN_COLUMN
    from src.generic.name_hint import NOTE_CODE, titled_note

    titles = titles or {}
    notes = []
    for item in sheet.get("issues", []):
        if item.get("code") in OWN_COLUMN:  # a note, not a problem: its own column says it (Correction)
            continue
        column = item.get("col") or ""
        message = str(item.get("msg"))
        if item.get("code") == NOTE_CODE and titles:  # a settled letter's note names two columns in its words
            message = titled_note(message, titles)
        notes.append(f"{titles.get(column, column)}: {message}" if column else message)
    if sheet.get("edited"):
        notes.append("Edited: " + ", ".join(titles.get(column, column) for column in sheet["edited"]))
    if sheet.get("verified"):
        notes.append("Verified by reviewer")
    return "; ".join(notes)


# A batch read both ways (Second mark "decide", in-house; owner, 4 November 2026): each result file
# holds one reading, one answer per cell; its status, notes and colours are of that reading too.
READINGS = {"intelligent": True, "standard": False}
READING_NAMES = {"intelligent": "Intelligent", "standard": "Standard"}


def reading_info(summary: Dict[str, Any], intelligent: bool) -> List[Tuple[str, Any]]:
    """The "Run info" line that says which reading a batch read both ways holds (none otherwise)."""
    if not summary.get("intelligenceColumns"):
        return []
    return [("Answers", "Intelligent: by the marking rules (Intelligence on)" if intelligent
             else "Standard reading (Intelligence off)")]


def zone_columns_to_check(summary: Dict[str, Any], columns: Sequence[str]) -> List[str]:
    """The run's handwriting and boxed-character columns, in the result files' order ([] without any)."""
    zones = set(summary.get("handwritingColumns") or [])
    return [column for column in columns if column in zones]


def to_check(sheet: Dict[str, Any], zone_columns: Sequence[str], titles: Optional[Dict[str, str]] = None) -> str:
    """The sheet's zone values that are still flagged, as the Handwriting To Check column lists them: each under its
    title in the files (``column_titles``), else its name."""
    flagged = {item.get("col") for item in sheet.get("issues", [])}
    titles = titles or {}
    return ", ".join(titles.get(column, column) for column in zone_columns if column in flagged)


def file_layout(summary: Dict[str, Any]) -> List[result_layout.Item]:
    """The result files' columns in order: the batch's saved layout (``run.json`` ``resultLayout``, from the
    Results screen's Column order or its template) over its columns, or the default order."""
    columns = list(summary.get("columns") or [])
    optional = {"check"} if zone_columns_to_check(summary, columns) else set()
    if has_correction(summary, columns):
        optional.add("correction")
    return result_layout.resolve(summary.get("resultLayout"), columns, optional)


def visible_layout(summary: Dict[str, Any]) -> List[result_layout.Item]:
    """The columns the result files write, in order: ``file_layout`` without the columns left out (``resultHidden``;
    owner, 14 November 2026). The one filter of every writer: ``table_rows`` (CSV, and Access, built from the CSV) and
    the Excel writer, which takes each column's role from this list, so the three files always match. A function of the
    batch record only (its columns, layout and left-out columns), never of its sheets: a writer that streams the rows
    calls it once and lays every row out with it."""
    return result_layout.visible(file_layout(summary), result_layout.clean_hidden(summary.get("resultHidden")))


def corrected_columns_of(summary: Dict[str, Any], columns: Sequence[str]) -> List[str]:
    """The batch's printed-details columns (src/generic/printed_check.py), in the result files' order: with any,
    the files have a Correction column."""
    printed = set(summary.get("printedColumns") or [])
    return [column for column in columns if column in printed]


def has_correction(summary: Dict[str, Any], columns: Sequence[str]) -> bool:
    """Whether the files have a Correction column: the batch's template has a correction window (ADR-064,
    ``correctionWindow``), or printed-details columns (a batch read before it)."""
    return bool(summary.get("correctionWindow")) or bool(corrected_columns_of(summary, columns))


def correction(sheet: Dict[str, Any]) -> str:
    """The Correction column: 1 for a sheet a student wrote on in the printed details (to check for a correction),
    0 otherwise, like Error (owner, 11 November 2026); blank for a sheet the check did not look at (a sheet that could
    not be aligned, the check failed: ``correction.sheet_state``; before ADR-064 also Handwriting Off), where 0 would
    say nothing was written (owner, 12 November 2026)."""
    if sheet.get("printedUnchecked"):
        return ""
    return "1" if any(item.get("code") == "pr_marked" for item in sheet.get("issues", [])) else "0"


def table_rows(summary: Dict[str, Any], sheets: Sequence[Dict[str, Any]], layout: Optional[Sequence[result_layout.Item]] = None) -> (List[str], List[List[str]]):
    """Header and rows of the result files, from ``sheets`` as ``runstore.load_run`` gives them: for a
    batch read both ways, the reading its Intelligence switch shows (or the one asked for). The columns
    follow ``file_layout``: by default File, the template's columns, Error, Status, Review Notes, Folder,
    File Path and, with handwriting or boxed-character zones, Handwriting To Check; each under its title
    (``resultTitles``). ``layout``: ``visible_layout(summary)``, given by a writer that calls this for one
    chunk of sheets after another (finish.write_result_files) so it is worked out once."""
    columns = list(summary.get("columns") or [])
    zone_columns = zone_columns_to_check(summary, columns)
    # Whether the files have Correction (the batch has a correction window), whichever columns are left out.
    printed = has_correction(summary, columns)
    layout = visible_layout(summary) if layout is None else list(layout)  # without the columns left out of the files
    # Handwriting To Check names only columns the files have (task master's ruling, 14 November 2026): a value left out
    # of the files cannot be checked there. Status and Review Notes describe the sheet and stay as they are.
    zone_columns = [column for column in zone_columns if column in set(item for item in layout if isinstance(item, str))]
    answers = set(columns if summary.get("answerColumns") is None else summary["answerColumns"])
    titles = column_titles(summary)  # the cells that name a column name it as the header does
    rows = []
    for sheet in sheets:
        values = sheet.get("values") or {}
        error = sheet.get("status") == "error"
        own = {
            "file": sheet.get("file", ""),
            "error": "1" if error else "0",
            "status": STATUS_TEXT.get(sheet.get("status", ""), sheet.get("status", "")),
            "notes": notes_for(sheet, titles),
            "folder": sheet.get("folder", ""),
            "path": sheet.get("path", ""),
            "check": to_check(sheet, zone_columns, titles) if zone_columns else "",
            "correction": correction(sheet) if printed else "",
        }
        row = []
        for item in layout:
            key = result_layout.fixed_key(item)
            if key:
                row.append(own[key])
            else:
                row.append("" if error and item in answers else str(values.get(item, "")))
        rows.append(row)
    # A column given another title on the Results screen or in the template has it in the files' header only.
    return result_layout.header(layout, result_layout.clean_titles(summary.get("resultTitles"))), rows


class LockedOutput(PermissionError):
    """A finished result file could not replace the old one, which another program has open.

    Raised only by the final replace; the old file is untouched and the new one is removed.
    A PermissionError, so callers that answer "close it and try again" keep working.
    """

    def __init__(self, path: Path, cause: OSError) -> None:
        super().__init__(cause.errno, cause.strerror, str(path))
        self.path = Path(path)

    @property
    def message(self) -> str:
        return (f"{self.path.name} is open in another program (Excel?), so it still has the previous results. "
                "Close it, then click Save result files on the Results screen.")


def _replace(temp: Path, path: Path) -> None:
    try:
        os.replace(temp, path)
    except PermissionError as exc:
        try:
            temp.unlink()
        except OSError:
            pass
        raise LockedOutput(path, exc) from exc


def write_csv(path: Path, header: Sequence[str], rows: Sequence[Sequence[str]]) -> Path:
    temp = path.with_name(path.name + ".tmp")
    # utf-8-sig keeps Excel from mangling non-ASCII names; all cells are text.
    with temp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
        writer.writerow(header)
        writer.writerows(rows)
    _replace(temp, path)
    return path


def write_xlsx(
    path: Path,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    summary: Dict[str, Any],
    sheets: Sequence[Dict[str, Any]],
    extra_info: Sequence[Tuple[str, Any]] = (),
) -> Path:
    import xlsxwriter

    temp = path.with_name(path.stem + ".tmp.xlsx")
    workbook = xlsxwriter.Workbook(
        str(temp),
        {"constant_memory": True, "strings_to_numbers": False, "strings_to_formulas": False, "strings_to_urls": False},
    )
    try:
        head = workbook.add_format({"bold": True, "bg_color": "#1F2937", "font_color": "#FFFFFF", "border": 1, "border_color": "#374151", "valign": "vcenter"})
        text = workbook.add_format({"num_format": "@"})
        review = workbook.add_format({"num_format": "@", "bg_color": "#FEF3C7"})
        error = workbook.add_format({"num_format": "@", "bg_color": "#FEE2E2"})
        flag = workbook.add_format({"num_format": "0", "align": "center"})
        flag_error = workbook.add_format({"num_format": "0", "align": "center", "bg_color": "#FEE2E2"})
        edited = workbook.add_format({"num_format": "@", "bg_color": "#DBEAFE"})
        # Correction 1: a sheet a student wrote on in the printed details (SilverZone, 11 November 2026), orange
        # beside yellow (needs review), red (error) and blue (edited).
        flag_correction = workbook.add_format({"num_format": "0", "align": "center", "bg_color": "#FED7AA"})
        worksheet = workbook.add_worksheet("Results")
        worksheet.freeze_panes(1, 1)
        worksheet.set_row(0, 20)
        for column_index, title in enumerate(header):
            worksheet.write_string(0, column_index, str(title), head)
        widths = [max(8, min(48, len(str(title)) + 2)) for title in header]
        # What each column is, by its place in the layout, never by its title: a template column may be
        # named "Error" or "Status" too, and CRATOR's columns may stand anywhere (Column order) or be left out.
        layout = visible_layout(summary)
        if len(layout) != len(header):  # a header made some other way: plain text cells
            layout = list(header)
            columns = set()
        else:
            columns = {item for item in layout if isinstance(item, str)}
        # ``rows`` and ``sheets`` may be streams read once (ADR-056); a worksheet that is full (Excel's row limit)
        # goes on in the next one, "Results (2)", with the same header.
        parts = [[worksheet, 0]]
        statuses: Dict[str, int] = {}
        row_index = 0
        for row, sheet in zip(rows, sheets):
            row_index += 1
            if row_index >= XLSX_MAX_ROWS:
                worksheet = workbook.add_worksheet(f"Results ({len(parts) + 1})")
                worksheet.freeze_panes(1, 1)
                worksheet.set_row(0, 20)
                for column_index, title in enumerate(header):
                    worksheet.write_string(0, column_index, str(title), head)
                parts.append([worksheet, 0])
                row_index = 1
            parts[-1][1] += 1
            statuses[sheet.get("status")] = statuses.get(sheet.get("status"), 0) + 1
            issue_columns = {item.get("col") for item in sheet.get("issues", [])}
            edited_columns = set(sheet.get("edited") or [])
            status = sheet.get("status")
            for column_index, value in enumerate(row):
                cell_format = text
                item = layout[column_index]
                key = result_layout.fixed_key(item)
                if key is None and item in columns:
                    if item in edited_columns:
                        cell_format = edited
                    elif item in issue_columns:
                        cell_format = error if status == "error" else review
                elif key == "error":  # Error: a number, for the ERP and filters
                    worksheet.write_number(row_index, column_index, int(value), flag_error if status == "error" else flag)
                    continue
                elif key == "correction":  # Correction: a number too, 1 orange; blank when not checked
                    if value == "":
                        worksheet.write_blank(row_index, column_index, None, flag)
                    else:
                        worksheet.write_number(row_index, column_index, int(value), flag_correction if value == "1" else flag)
                    continue
                elif key == "status":
                    cell_format = error if status == "error" else (review if status == "review" else text)
                elif key == "check" and value:
                    cell_format = error if status == "error" else review
                worksheet.write_string(row_index, column_index, str(value), cell_format)
                if row_index <= 200 and len(parts) == 1:
                    widths[column_index] = max(widths[column_index], min(60, len(str(value)) + 2))
        written = sum(count for _part, count in parts)
        for part, count in parts:
            for column_index, width in enumerate(widths):
                part.set_column(column_index, column_index, width)
            if count:
                part.autofilter(0, 0, count, len(header) - 1)

        info = workbook.add_worksheet("Run info")
        label = workbook.add_format({"bold": True})
        counts = summary.get("counts") or {}
        listed = isinstance(sheets, (list, tuple))  # a list is counted as before; a stream as it was written
        entries = [
            ("Template", summary.get("templateName", "")),
            ("Input folder", summary.get("inputDir", "")),
            ("Output folder", summary.get("outputDir", "")),
            ("Started", _local_time(summary.get("created", ""))),
            ("Sheets", counts.get("total", len(rows) if isinstance(rows, (list, tuple)) else written)),
            ("OK", sum(1 for sheet in sheets if sheet.get("status") == "ok") if listed else statuses.get("ok", 0)),
            ("Needs review", sum(1 for sheet in sheets if sheet.get("status") == "review") if listed else statuses.get("review", 0)),
            ("Errors", sum(1 for sheet in sheets if sheet.get("status") == "error") if listed else statuses.get("error", 0)),
            ("Processing speed (sheets/min)", summary.get("sheetsPerMinute", "")),
        ]
        if len(parts) > 1:
            first = XLSX_MAX_ROWS - 1
            entries.append(("Note", f"An Excel worksheet holds {first:,} sheets: sheets {first + 1:,} to {written:,} are on the "
                                    f"worksheet{'s' if len(parts) > 2 else ''} " + ", ".join(f"Results ({k})" for k in range(2, len(parts) + 1)) + "."))
        entries.extend(extra_info)
        for row_index, (name, value) in enumerate(entries):
            info.write_string(row_index, 0, name, label)
            info.write(row_index, 1, value)
        info.set_column(0, 0, 30)
        info.set_column(1, 1, 70)
    finally:
        from src.licensing.marks import mark_workbook

        mark_workbook(workbook)
        workbook.close()
    _replace(temp, path)
    return path


def _free_stem(
    output_dir: Path,
    base: str,
    extensions: Sequence[str] = ("csv", "xlsx"),
    summary: Optional[Dict[str, Any]] = None,
) -> str:
    """``base``, or ``base (2)`` and so on: a file name (no extension) no file of these types has yet, each
    in the folder the batch's files of its type go to (``result_files.result_dir``)."""
    folders = {ext: result_dir(output_dir, ext, summary) for ext in extensions}
    stem, counter = base, 2
    while any((folders[ext] / f"{stem}.{ext}").exists() for ext in extensions):
        stem = f"{base} ({counter})"
        counter += 1
    return stem


def selected_stem(output_dir: Path, count: int, now: Optional[datetime] = None, summary: Optional[Dict[str, Any]] = None) -> str:
    """File name (no extension) for an export of selected sheets; never reuses an existing name."""
    output_dir = Path(output_dir)
    moment = now or datetime.now()
    return _free_stem(output_dir, f"{result_stem(output_dir)} - {count} selected - {moment:%Y-%m-%d %H.%M.%S}", summary=summary)


def _type_folder(output_dir: Path, kind: str, summary: Optional[Dict[str, Any]]) -> Path:
    """The folder the batch's ``kind`` files go to, made when missing (a shared batch's CSV, Excel or Access)."""
    folder = result_dir(output_dir, kind, summary)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def export_selected(
    output_dir: Path,
    summary: Dict[str, Any],
    sheets: Sequence[Dict[str, Any]],
    run_total: Optional[int] = None,
) -> Dict[str, Any]:
    """CSV + Excel of just these sheets, saved next to the full results under a distinct name (a shared
    batch: in the output folder's CSV and Excel folders).

    ``sheets`` come from ``runstore.load_run`` (current values, with edits; a batch read both ways in
    the reading its Intelligence switch shows), in the order they should be written. The full result
    files are not touched.
    """
    output_dir = Path(output_dir)
    if not sheets:
        raise ValueError("No sheets to export.")
    header, rows = table_rows(summary, sheets)
    stem = selected_stem(output_dir, len(sheets), summary=summary)
    csv_path = write_csv(_type_folder(output_dir, "csv", summary) / f"{stem}.csv", header, rows)
    info = dict(summary)
    info["counts"] = {"total": len(sheets)}
    selection = f"{len(sheets)} of {run_total} sheets" if run_total else f"{len(sheets)} sheets"
    extra = [("Selection", selection), ("Exported", datetime.now().strftime("%d %b %Y, %H:%M").lstrip("0"))]
    extra += reading_info(summary, intelligence_on(summary))
    try:
        xlsx_path = write_xlsx(_type_folder(output_dir, "xlsx", summary) / f"{stem}.xlsx", header, rows, info, sheets, extra_info=extra)
    except BaseException:
        # Leave no half-finished pair behind (the CSV alone would look complete).
        csv_path.unlink(missing_ok=True)
        raise
    return {"csv": str(csv_path), "xlsx": str(xlsx_path), "name": stem, "count": len(sheets)}


def export_selected_stream(output_dir: Path, wanted: Sequence[int], run_total: Optional[int] = None) -> Dict[str, Any]:
    """``export_selected`` for the sheets numbered ``wanted``, one sheet at a time (overlay.iter_sheets, equal to load_run;
    ADR-056 stage 2): the same files, in run order, without the chosen sheets held in memory."""
    from src.generic import overlay
    from src.generic.finish import CHUNK, _lockstep

    output_dir = Path(output_dir)
    chosen = set(int(i) for i in wanted)
    if not chosen:
        raise ValueError("No sheets to export.")
    layers = overlay.Layers(output_dir)
    summary = layers.summary
    checks, _count = overlay.first_pass(output_dir, layers)
    header, _none = table_rows(summary, [])
    stem = selected_stem(output_dir, len(chosen), summary=summary)
    csv_path = _type_folder(output_dir, "csv", summary) / f"{stem}.csv"
    csv_temp = csv_path.with_name(csv_path.name + ".tmp")
    info = dict(summary)
    info["counts"] = {"total": len(chosen)}
    selection = f"{len(chosen)} of {run_total} sheets" if run_total else f"{len(chosen)} sheets"
    extra = [("Selection", selection), ("Exported", datetime.now().strftime("%d %b %Y, %H:%M").lstrip("0"))]
    extra += reading_info(summary, intelligence_on(summary))
    xlsx_path = None
    try:
        with csv_temp.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, quoting=csv.QUOTE_ALL)
            writer.writerow(header)

            def pairs():
                chunk: List[Dict[str, Any]] = []

                def flush():
                    _header, rows = table_rows(summary, chunk)
                    for row, sheet in zip(rows, chunk):
                        writer.writerow(row)
                        yield row, sheet

                for sheet in overlay.iter_sheets(output_dir, layers=layers, checks=checks):
                    if sheet.get("i") not in chosen:
                        continue
                    chunk.append(sheet)
                    if len(chunk) >= CHUNK:
                        yield from flush()
                        chunk = []
                if chunk:
                    yield from flush()

            rows_stream, sheets_stream = _lockstep(pairs())
            xlsx_path = write_xlsx(_type_folder(output_dir, "xlsx", summary) / f"{stem}.xlsx", header, rows_stream, info, sheets_stream, extra_info=extra)
        _replace(csv_temp, csv_path)
    except BaseException:
        # Leave no half-finished pair behind (the CSV alone would look complete).
        for path in (csv_temp, csv_path, xlsx_path):
            if path is not None:
                Path(path).unlink(missing_ok=True)
        raise
    return {"csv": str(csv_path), "xlsx": str(xlsx_path), "name": stem, "count": len(chosen)}


def export_readings(
    output_dir: Path,
    readings: Sequence[str],
    formats: Sequence[str] = ("xlsx", "csv"),
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """The whole batch in each chosen reading (Results, "Save readings"; owner, 4 November 2026): one
    file per reading and type, ``<batch> - Intelligent - <time>.xlsx``, ``<batch> - Standard - <time>.csv``,
    beside the result files (a shared batch: in the output folder's Excel and CSV folders), which are not
    touched. Only a batch read both ways has two readings.

    ``readings``: ``"intelligent"`` and/or ``"standard"``; ``formats``: ``"xlsx"`` and/or ``"csv"``.
    Returns ``{"files": [paths], "names": [stems]}``; nothing is left behind when one file fails.
    """
    output_dir = Path(output_dir)
    chosen = [name for name in READINGS if name in set(readings)]
    types = [kind for kind in ("xlsx", "csv") if kind in set(formats)]
    if not chosen:
        raise ValueError("Choose the answers to save: Intelligent, Standard or both.")
    if not types:
        raise ValueError("Choose the files to save: Excel, CSV or both.")
    if not read_summary(output_dir).get("intelligenceColumns"):
        raise ValueError("This batch has one reading: it was not read with Second mark Decide.")
    moment = now or datetime.now()
    exported_at = moment.strftime("%d %b %Y, %H:%M").lstrip("0")
    files: List[Path] = []
    names: List[str] = []
    temps: List[Path] = []
    try:
        for name in chosen:
            # One sheet at a time (overlay.iter_sheets, equal to load_run; ADR-056 stage 2): the CSV and the workbook of a
            # reading are written in one pass, never with the whole batch in memory.
            from src.generic import overlay
            from src.generic.finish import CHUNK, _lockstep

            layers = overlay.Layers(output_dir, READINGS[name])
            summary = layers.summary
            checks, _count = overlay.first_pass(output_dir, layers)
            header, _none = table_rows(summary, [])
            # The whole batch: named like its result files (E2_1928 - Intelligent - ...; a shared batch's total of sheets).
            from src.generic.result_files import result_name

            stem = _free_stem(output_dir, f"{result_name(output_dir, summary)} - {READING_NAMES[name]} - {moment:%Y-%m-%d %H.%M.%S}", summary=summary)
            names.append(stem)
            csv_path = _type_folder(output_dir, "csv", summary) / f"{stem}.csv" if "csv" in types else None
            csv_temp = csv_path.with_name(csv_path.name + ".tmp") if csv_path is not None else None
            if csv_temp is not None:
                temps.append(csv_temp)
            handle = csv_temp.open("w", encoding="utf-8-sig", newline="") if csv_temp is not None else None
            try:
                writer = csv.writer(handle, quoting=csv.QUOTE_ALL) if handle is not None else None
                if writer is not None:
                    writer.writerow(header)

                def pairs():
                    chunk: List[Dict[str, Any]] = []

                    def flush():
                        _header, rows = table_rows(summary, chunk)
                        for row, sheet in zip(rows, chunk):
                            if writer is not None:
                                writer.writerow(row)
                            yield row, sheet

                    for sheet in overlay.iter_sheets(output_dir, layers=layers, checks=checks):
                        chunk.append(sheet)
                        if len(chunk) >= CHUNK:
                            yield from flush()
                            chunk = []
                    if chunk:
                        yield from flush()

                xlsx_path = None
                if "xlsx" in types:
                    extra = [("Exported", exported_at)] + reading_info(summary, READINGS[name])
                    rows_stream, sheets_stream = _lockstep(pairs())
                    xlsx_path = write_xlsx(_type_folder(output_dir, "xlsx", summary) / f"{stem}.xlsx", header, rows_stream, summary, sheets_stream, extra_info=extra)
                else:
                    for _pair in pairs():
                        pass
            finally:
                if handle is not None:
                    handle.close()
            for kind in types:  # in the order asked, as before
                if kind == "csv":
                    _replace(csv_temp, csv_path)
                    files.append(csv_path)
                else:
                    files.append(xlsx_path)
    except BaseException:
        # All or nothing: a lone file of the set would look complete.
        for path in [*files, *temps]:
            Path(path).unlink(missing_ok=True)
        raise
    return {"files": [str(path) for path in files], "names": names}


def build_outputs(
    output_dir: Path,
    formats: Sequence[str] = ("csv", "xlsx"),
    progress: Optional[Callable[[str], None]] = None,
    keep_locked: bool = False,
    wait: float = 0.0,
    waiting: Optional[Callable[[], None]] = None,
) -> Dict[str, Any]:
    """Write the result files of a run record: beside it, or for a shared batch in the output folder's CSV,
    Excel and Access folders, each made when its type is written (``result_files``). ``wait``: seconds to wait for
    another writer of the batch's files (``waiting()`` told meanwhile; ``finish.FilesBusy`` after).

    ``keep_locked`` (end of a run): a result file another program has open keeps its
    previous contents and is reported in ``written["fileWarnings"]`` (also as a
    ``CRATOR_WARNING`` progress line) instead of failing a finished, recorded run
    (inspection E4, 24 Oct 2026). Without it the ``LockedOutput`` error is raised.

    Written one sheet at a time (``finish.write_result_files``, ADR-056): the same files, without holding the batch in
    memory.
    """
    from src.generic.finish import write_result_files

    return write_result_files(Path(output_dir), formats, progress, keep_locked=keep_locked, wait=wait, waiting=waiting)
