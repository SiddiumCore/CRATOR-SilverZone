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

from src.generic.runstore import load_run, write_current_counts

LEAD_COLUMNS = ["File"]
# In-house edition (owner, 27 October 2026): after the template's columns, "Error" is 1 for a
# sheet that goes to people (unreadable, no markers, alignment unsure; status "error") and 0
# otherwise. An Error row leaves every bubble answer blank; codes and handwriting stay, so the
# sheet can still be identified. Once a reviewer verifies or edits it, it is no longer an error.
ERROR_COLUMN = "Error"
TRAIL_COLUMNS = ["Status", "Review Notes", "Folder", "File Path"]
STATUS_TEXT = {"ok": "OK", "review": "Needs review", "error": "Error"}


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


def notes_for(sheet: Dict[str, Any]) -> str:
    notes = []
    for item in sheet.get("issues", []):
        column = item.get("col") or ""
        notes.append(f"{column}: {item.get('msg')}" if column else str(item.get("msg")))
    if sheet.get("edited"):
        notes.append("Edited: " + ", ".join(sheet["edited"]))
    if sheet.get("verified"):
        notes.append("Verified by reviewer")
    return "; ".join(notes)


# A question read both ways (in-house "intelligence"; owner, 1 November 2026): the cell holds the
# ordinary reading, then this mark, then the policy's answer ("AB|B", also "B|B"); blank in both, blank.
INTELLIGENCE_MARK = "|"


def table_rows(
    summary: Dict[str, Any], sheets: Sequence[Dict[str, Any]], intelligent: Optional[Sequence[Dict[str, Any]]] = None,
) -> (List[str], List[List[str]]):
    """Header and rows of the result files. ``sheets``: the ordinary reading (status, notes, colours);
    ``intelligent``: the same sheets in the policy's reading, whose answers follow INTELLIGENCE_MARK
    in the batch's ``intelligenceColumns``."""
    columns = list(summary.get("columns") or [])
    header = LEAD_COLUMNS + columns + [ERROR_COLUMN] + TRAIL_COLUMNS
    answers = set(columns if summary.get("answerColumns") is None else summary["answerColumns"])
    both = set(summary.get("intelligenceColumns") or []) if intelligent is not None else set()
    smart_by_index = {sheet.get("i"): sheet for sheet in intelligent or []}
    rows = []
    for sheet in sheets:
        values = sheet.get("values") or {}
        error = sheet.get("status") == "error"
        smart = (smart_by_index.get(sheet.get("i")) or {}).get("values") or {}

        def cell(column: str) -> str:
            if error and column in answers:
                return ""
            value = str(values.get(column, ""))
            if column not in both:
                return value
            other = str(smart.get(column, ""))
            return f"{value}{INTELLIGENCE_MARK}{other}" if value or other else ""

        rows.append(
            [sheet.get("file", "")]
            + [cell(column) for column in columns]
            + ["1" if error else "0"]
            + [
                STATUS_TEXT.get(sheet.get("status", ""), sheet.get("status", "")),
                notes_for(sheet),
                sheet.get("folder", ""),
                sheet.get("path", ""),
            ]
        )
    return header, rows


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
        worksheet = workbook.add_worksheet("Results")
        worksheet.freeze_panes(1, 1)
        worksheet.set_row(0, 20)
        for column_index, title in enumerate(header):
            worksheet.write_string(0, column_index, str(title), head)
        widths = [max(8, min(48, len(str(title)) + 2)) for title in header]
        columns = list(summary.get("columns") or [])
        column_offset = len(LEAD_COLUMNS)
        for row_index, (row, sheet) in enumerate(zip(rows, sheets), start=1):
            issue_columns = {item.get("col") for item in sheet.get("issues", [])}
            edited_columns = set(sheet.get("edited") or [])
            status = sheet.get("status")
            for column_index, value in enumerate(row):
                cell_format = text
                if column_offset <= column_index < column_offset + len(columns):
                    column = columns[column_index - column_offset]
                    if column in edited_columns:
                        cell_format = edited
                    elif column in issue_columns:
                        cell_format = error if status == "error" else review
                elif column_index == column_offset + len(columns):  # Error: a number, for the ERP and filters
                    worksheet.write_number(row_index, column_index, int(value), flag_error if status == "error" else flag)
                    continue
                elif column_index == len(header) - len(TRAIL_COLUMNS):
                    cell_format = error if status == "error" else (review if status == "review" else text)
                worksheet.write_string(row_index, column_index, str(value), cell_format)
                if row_index <= 200:
                    widths[column_index] = max(widths[column_index], min(60, len(str(value)) + 2))
        for column_index, width in enumerate(widths):
            worksheet.set_column(column_index, column_index, width)
        if rows:
            worksheet.autofilter(0, 0, len(rows), len(header) - 1)

        info = workbook.add_worksheet("Run info")
        label = workbook.add_format({"bold": True})
        counts = summary.get("counts") or {}
        entries = [
            ("Template", summary.get("templateName", "")),
            ("Input folder", summary.get("inputDir", "")),
            ("Output folder", summary.get("outputDir", "")),
            ("Started", _local_time(summary.get("created", ""))),
            ("Sheets", counts.get("total", len(rows))),
            ("OK", sum(1 for sheet in sheets if sheet.get("status") == "ok")),
            ("Needs review", sum(1 for sheet in sheets if sheet.get("status") == "review")),
            ("Errors", sum(1 for sheet in sheets if sheet.get("status") == "error")),
            ("Processing speed (sheets/min)", summary.get("sheetsPerMinute", "")),
        ]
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


def selected_stem(output_dir: Path, count: int, now: Optional[datetime] = None) -> str:
    """File name (no extension) for an export of selected sheets; never reuses an existing name."""
    output_dir = Path(output_dir)
    moment = now or datetime.now()
    base = f"{result_stem(output_dir)} - {count} selected - {moment:%Y-%m-%d %H.%M.%S}"
    stem, counter = base, 2
    while any((output_dir / f"{stem}.{ext}").exists() for ext in ("csv", "xlsx")):
        stem = f"{base} ({counter})"
        counter += 1
    return stem


def export_selected(
    output_dir: Path,
    summary: Dict[str, Any],
    sheets: Sequence[Dict[str, Any]],
    run_total: Optional[int] = None,
) -> Dict[str, Any]:
    """CSV + Excel of just these sheets, saved next to the full results under a distinct name.

    ``sheets`` come from ``runstore.load_run`` (current values, with edits), in
    the order they should be written. The full result files are not touched.
    """
    output_dir = Path(output_dir)
    if not sheets:
        raise ValueError("No sheets to export.")
    intelligent = None
    if summary.get("intelligenceColumns"):
        # Both readings, as in the full result files (status, notes and colours: the ordinary one).
        wanted = [sheet.get("i") for sheet in sheets]
        ordinary = {sheet["i"]: sheet for sheet in load_run(output_dir, intelligent=False)[1]}
        smart = {sheet["i"]: sheet for sheet in load_run(output_dir, intelligent=True)[1]}
        sheets = [ordinary[i] for i in wanted if i in ordinary]
        intelligent = [smart[i] for i in wanted if i in smart]
    header, rows = table_rows(summary, sheets, intelligent)
    stem = selected_stem(output_dir, len(sheets))
    csv_path = write_csv(output_dir / f"{stem}.csv", header, rows)
    info = dict(summary)
    info["counts"] = {"total": len(sheets)}
    selection = f"{len(sheets)} of {run_total} sheets" if run_total else f"{len(sheets)} sheets"
    extra = [("Selection", selection), ("Exported", datetime.now().strftime("%d %b %Y, %H:%M").lstrip("0"))]
    try:
        xlsx_path = write_xlsx(output_dir / f"{stem}.xlsx", header, rows, info, sheets, extra_info=extra)
    except BaseException:
        # Leave no half-finished pair behind (the CSV alone would look complete).
        csv_path.unlink(missing_ok=True)
        raise
    return {"csv": str(csv_path), "xlsx": str(xlsx_path), "name": stem, "count": len(sheets)}


def build_outputs(
    output_dir: Path,
    formats: Sequence[str] = ("csv", "xlsx"),
    progress: Optional[Callable[[str], None]] = None,
    keep_locked: bool = False,
) -> Dict[str, Any]:
    """Write the result files of a run record.

    ``keep_locked`` (end of a run): a result file another program has open keeps its
    previous contents and is reported in ``written["fileWarnings"]`` (also as a
    ``CRATOR_WARNING`` progress line) instead of failing a finished, recorded run
    (inspection E4, 24 Oct 2026). Without it the ``LockedOutput`` error is raised.
    """
    output_dir = Path(output_dir)
    summary, sheets = load_run(output_dir)
    shown = write_current_counts(output_dir, sheets)  # as the Results screen shows them (its Intelligence switch)
    intelligent = None
    if summary.get("intelligenceColumns"):
        # The files hold both readings; status, notes and colours follow the ordinary one.
        summary, sheets = load_run(output_dir, intelligent=False)
        intelligent = load_run(output_dir, intelligent=True)[1]
    header, rows = table_rows(summary, sheets, intelligent)
    stem = result_stem(output_dir)
    written: Dict[str, Any] = {}
    formats = [str(item).lower() for item in formats]

    def kept(error: LockedOutput) -> None:
        if not keep_locked:
            raise error
        written.setdefault("fileWarnings", []).append(error.message)
        if progress:
            progress("CRATOR_WARNING message=" + error.message)

    csv_path = output_dir / f"{stem}.csv"
    csv_current = True
    try:
        write_csv(csv_path, header, rows)
        written["csv"] = str(csv_path)
    except LockedOutput as error:
        csv_current = False
        kept(error)
    if "xlsx" in formats:
        if progress:
            progress("CRATOR_STAGE status=writing_excel message=Writing Excel workbook")
        try:
            written["xlsx"] = str(write_xlsx(output_dir / f"{stem}.xlsx", header, rows, summary, sheets))
        except LockedOutput as error:
            kept(error)
    if ("accdb" in formats or "access" in formats) and not csv_current:
        # The database is built from the CSV, which still holds the previous results.
        written["accdb"] = None
        written["accessWarning"] = "The CSV file is open in another program, so the database was not updated. Close it and save the result files again."
        if progress:
            progress("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
    elif "accdb" in formats or "access" in formats:
        if progress:
            progress("CRATOR_STAGE status=creating_access message=Creating Microsoft Access database")
        try:
            from src.tools.access_export import export_csv_to_access

            result = export_csv_to_access(str(csv_path))
            written["accdb"] = str(result.accdb_path) if result.ok else None
            if not result.ok:
                written["accessWarning"] = result.message
                if progress:
                    progress("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
            elif progress:
                progress("CRATOR_STAGE status=access_done message=Access database ready")
        except Exception as exc:  # Access is optional; CSV/XLSX already exist.
            written["accdb"] = None
            written["accessWarning"] = str(exc)[:300]
            if progress:
                progress("CRATOR_STAGE status=access_warning message=Access export needs installation or attention")
    written["counts"] = {key: shown.get(key, 0) for key in ("total", "ok", "review", "error")}
    return written
