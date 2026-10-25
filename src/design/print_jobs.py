"""Mail-merge data, print planning and background print jobs.

* ``load_rows(path_or_bytes, filename)`` reads .csv / .xlsx into string rows,
  keeping leading zeros (roll numbers, phone numbers, PIN codes).
* ``plan_print(design, rows, copies, serial)`` counts pages and reports data
  problems before printing (missing columns, invalid EAN-13 digits, values that
  do not fit a prefilled grid, too much data for a barcode ...).
* ``PrintJob`` renders in a background thread with progress, cancel and an
  atomic output file (written to a temporary name, then ``os.replace``).
"""

from __future__ import annotations

import csv
import datetime as _dt
import io
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from src.design import symbols
from src.design.layout import PLACEHOLDER, layout_design
from src.design.model import DesignError, lint
from src.design.render import (
    BUILTIN_PLACEHOLDERS,
    PrintCancelled,
    _row_get,
    design_of,
    page_plan,
    prefill_chars,
    render_pdf,
    serial_value,
)

MAX_ROWS = 200000


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _clean_header(values: Sequence[Any]) -> List[str]:
    columns: List[str] = []
    seen: Dict[str, int] = {}
    for index, value in enumerate(values):
        name = re.sub(r"\s+", " ", str(value if value is not None else "")).strip() or f"Column{index + 1}"
        key = name.lower()
        if key in seen:
            seen[key] += 1
            name = f"{name}_{seen[key]}"
        else:
            seen[key] = 1
        columns.append(name)
    return columns


class DataRows(list):
    """The rows of a data list, with ``lines``: each row's number in the file (1 = the first row
    under the header, empty rows counted), so the print check names the rows the user sees in the
    file although empty rows are not printed (inspection D11, 24 Oct 2026)."""

    def __init__(self, rows=(), lines=None):
        super().__init__(rows)
        self.lines = list(lines) if lines is not None else None


def row_numbers(rows: Optional[Sequence[Any]]) -> List[int]:
    """1-based file row number of each data row (the position when the numbers are not known)."""
    lines = getattr(rows, "lines", None)
    count = len(rows or [])
    if isinstance(lines, list) and len(lines) == count and all(isinstance(n, int) for n in lines):
        return lines
    return list(range(1, count + 1))


def _rows_from_table(table: List[List[str]]) -> Tuple[List[str], List[Dict[str, str]]]:
    while table and not any(cell.strip() for cell in table[0]):
        table.pop(0)
    if not table:
        return [], []
    width = 0
    for raw in table:
        for index in range(len(raw) - 1, -1, -1):
            if raw[index].strip():
                width = max(width, index + 1)
                break
    header = (table[0] + [""] * width)[:width]
    columns = _clean_header(header)
    rows = DataRows(lines=[])
    for line, raw in enumerate(table[1:], start=1):
        if not any(cell.strip() for cell in raw):
            continue
        row = {column: (raw[index].strip() if index < len(raw) else "") for index, column in enumerate(columns)}
        rows.append(row)
        rows.lines.append(line)
        if len(rows) >= MAX_ROWS:
            break
    return columns, rows


def _read_csv(data: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    text = _decode(data)
    sample = text[:8192]
    delimiter = ","
    try:
        delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: sample.count(d) for d in (",", ";", "\t", "|")}
        delimiter = max(counts, key=counts.get) if any(counts.values()) else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    table = [[str(cell) for cell in row] for row in reader]
    return _rows_from_table(table)


def _excel_text(value: Any, number_format: str = "General") -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, _dt.datetime):
        if value.time() == _dt.time(0, 0):
            return value.date().isoformat()
        return value.isoformat(sep=" ")
    if isinstance(value, _dt.date):
        return value.isoformat()
    if isinstance(value, _dt.time):
        return value.isoformat()
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not value.is_integer():
            return repr(value) if len(repr(value)) < 18 else f"{value:.10g}"
        number = int(value)
        fmt = str(number_format or "")
        zeros = re.fullmatch(r"0+", fmt)
        if zeros and number >= 0:  # custom format like 000000 keeps leading zeros
            return str(number).zfill(len(fmt))
        return str(number)
    return str(value).strip()


def _read_xlsx(data: bytes) -> Tuple[List[str], List[Dict[str, str]]]:
    import openpyxl

    workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        sheet = workbook.active or workbook.worksheets[0]
        table: List[List[str]] = []
        for row in sheet.iter_rows():
            cells = []
            for cell in row:
                value = getattr(cell, "value", None)
                fmt = getattr(cell, "number_format", "General")
                cells.append(_excel_text(value, fmt))
            table.append(cells)
            if len(table) > MAX_ROWS + 1:
                break
    finally:
        workbook.close()
    return _rows_from_table(table)


def load_rows(source: Union[str, os.PathLike, bytes, bytearray, io.IOBase], filename: Optional[str] = None) -> Tuple[List[str], List[Dict[str, str]]]:
    """Read a .csv or .xlsx data list into ``(columns, rows)`` (all values strings).

    ``source`` is a path, raw bytes or a binary file object; pass ``filename``
    for bytes so the format can be detected. Leading zeros are kept (CSV
    values are never converted; Excel numbers with a 000000 format are padded).
    """
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
        name = filename or "data.csv"
    elif hasattr(source, "read"):
        data = source.read()
        name = filename or getattr(source, "name", "data.csv")
    else:
        path = Path(source)
        data = path.read_bytes()
        name = filename or path.name
    suffix = Path(str(name)).suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return _read_xlsx(data)
    if suffix == ".xls":
        raise ValueError("Old .xls files are not supported; save the list as .xlsx or .csv")
    if suffix in (".csv", ".txt", ".tsv", ""):
        if data[:2] == b"PK":
            return _read_xlsx(data)
        return _read_csv(data)
    raise ValueError(f"Unsupported data file '{name}'; use .csv or .xlsx")


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------


DUPLICATE_GROUPS = 10  # repeated barcode values listed one by one (FINDINGS F32)


class _Collector:
    def __init__(self) -> None:
        self.items: "OrderedDict[Tuple[str, Optional[str], str], Dict[str, Any]]" = OrderedDict()

    def add(self, level: str, element: Optional[str], message: str, row: Optional[int] = None, key: Optional[str] = None) -> None:
        # one entry per KIND of problem: the message with its quoted values removed
        group = (level, element, key or re.sub(r"'[^']*'", "''", message))
        entry = self.items.get(group)
        if entry is None:
            entry = {"level": level, "element": element, "message": message, "rows": [], "count": 0}
            self.items[group] = entry
        entry["count"] += 1
        if row is not None and len(entry["rows"]) < 20:
            entry["rows"].append(row)

    def result(self) -> List[Dict[str, Any]]:
        out = []
        for entry in self.items.values():
            item = dict(entry)
            if item["count"] > 1 and item["rows"]:
                item["message"] = f"{item['message']} ({item['count']} rows)"
            out.append(item)
        out.sort(key=lambda item: 0 if item["level"] == "error" else 1)
        return out


def plan_print(
    document_or_design: Dict[str, Any],
    rows: Optional[Sequence[Dict[str, Any]]] = None,
    copies: int = 1,
    serial: Any = None,
    columns: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Page count and data problems for a print run.

    Returns ``{"pages", "warnings": [{"level", "element", "message", "rows", "count"}],
    "columnsUsed": [...]}`` where ``rows`` are row numbers in the data file (1 = the first
    row under the header, empty rows counted; positions for plain lists).
    """
    design = design_of(document_or_design)
    lay = layout_design(design, normalized=True)
    plan = page_plan(rows, copies)
    pages = len(plan)
    numbers = row_numbers(rows)  # the rows as numbered in the file (inspection D11)
    out = _Collector()
    for issue in lint(design):
        if issue.get("code") == "marker_size":
            # New designs cannot save markers under 6 mm; sheets already designed with
            # them still print, so printed copies keep matching their template.
            out.add("warning", None, "Corner markers are smaller than 6 mm; they may be hard to find on poor scans")
        elif issue.get("code") == "marker_reach":
            out.add("warning", None, issue["message"])  # inspection D5: said before printing too
        elif issue["level"] == "error":
            out.add("error", issue["element"], f"Design problem: {issue['message']}")
    available = list(columns) if columns is not None else (list(rows[0].keys()) if rows else [])
    lower = {str(c).strip().lower() for c in available}
    used: List[str] = []

    def has_column(name: str) -> bool:
        return name.strip().lower() in lower

    for item in lay["elements"]:
        el = item.element
        for var in item.variable:
            kind = var["t"]
            if kind in ("barcode", "qr"):
                label = "Barcode" if kind == "barcode" else "QR code"
                source = var["source"]
                if source["type"] == "column":
                    column = source["column"]
                    used.append(column)
                    if not column:
                        out.add("error", el["id"], f"{label} '{el.get('name')}' has no data column selected")
                        continue
                    if not rows:
                        out.add("warning", el["id"], f"{label} '{el.get('name')}' reads column '{column}' but no data list is attached; it will be left blank")
                        continue
                    if not has_column(column):
                        out.add("error", el["id"], f"{label} '{el.get('name')}': column '{column}' is not in the data list")
                        continue
                    seen: Dict[str, int] = {}  # value -> its first row, -1 once that row is listed
                    repeated: Dict[str, int] = {}  # value -> order of its first repeat
                    for index, row in enumerate(rows):
                        value = _row_get(row, column) or ""
                        if not value:
                            out.add("warning", el["id"], f"{label} '{el.get('name')}': empty '{column}' value, the code will be left blank", numbers[index], key="empty")
                            continue
                        _check_code(out, el, var, value, numbers[index])
                        if value not in seen:
                            seen[value] = index
                            continue
                        # One warning per repeated value with all its rows; past DUPLICATE_GROUPS values (often the
                        # wrong column) one more warning gathers the rest.
                        order = repeated.setdefault(value, len(repeated))
                        if order < DUPLICATE_GROUPS:
                            key, message = f"duplicate:{value}", f"{label} '{el.get('name')}': value '{value}' appears more than once"
                        else:
                            key, message = "duplicate:more", f"{label} '{el.get('name')}': more values appear more than once"
                        if seen[value] >= 0:
                            out.add("warning", el["id"], message, numbers[seen[value]], key=key)
                            seen[value] = -1
                        out.add("warning", el["id"], message, numbers[index], key=key)
                elif source["type"] == "serial":
                    first = serial_value(source, 0, serial)
                    last = serial_value(source, max(0, pages - 1), serial)
                    digits = int((serial or {}).get("digits", source["digits"]) if isinstance(serial, dict) else source["digits"])
                    prefix = str((serial or {}).get("prefix", source["prefix"]) if isinstance(serial, dict) else source["prefix"])
                    if len(last) - len(prefix) > digits:
                        out.add("warning", el["id"], f"Serial numbers outgrow {digits} digits (last is {last})")
                    # A print-time step of 0 or below is allowed, but say what it prints (inspection D1).
                    if pages > 1 and last == first:
                        out.add("warning", el["id"], f"Every sheet gets the same serial number {first} (the serial step is 0)")
                    elif any(value[len(prefix):].startswith("-") for value in (first, last)):
                        out.add("warning", el["id"], f"Serial numbers go below zero (first is {first}, last is {last})")
                    _check_code(out, el, var, first, None)
                    if last != first:
                        _check_code(out, el, var, last, None)
                else:
                    _check_code(out, el, var, source["value"], None)
            elif kind == "prefill":
                column = var["column"]
                used.append(column)
                if not rows:
                    out.add("warning", el["id"], f"'{el.get('name')}' is prefilled from column '{column}' but no data list is attached; it will print empty")
                    continue
                if not has_column(column):
                    out.add("error", el["id"], f"'{el.get('name')}': prefill column '{column}' is not in the data list")
                    continue
                for index, row in enumerate(rows):
                    value = _row_get(row, column) or ""
                    if not value:
                        out.add("warning", el["id"], f"'{el.get('name')}': empty '{column}' value, the grid prints unfilled", numbers[index], key="empty")
                        continue
                    chars, problem = prefill_chars(var, value)
                    if problem:
                        out.add("error", el["id"], f"'{el.get('name')}': {problem}", numbers[index])
            elif kind == "vtext":
                for name in PLACEHOLDER.findall(var["template"]):
                    if name.strip().lower() in BUILTIN_PLACEHOLDERS:
                        continue
                    used.append(name)
                    if not rows:
                        out.add("warning", el["id"], f"Text placeholder {{{name}}} needs a data list; it prints empty", key=name)
                    elif not has_column(name):
                        out.add("warning", el["id"], f"Text placeholder {{{name}}} is not a column in the data list; it prints empty", key=name)
    if pages > 20000:
        out.add("warning", None, f"{pages} pages is a very large print job; consider splitting it")
    unique_used = list(OrderedDict.fromkeys(used))
    return {"pages": pages, "warnings": out.result(), "columnsUsed": unique_used}


def _check_code(out: _Collector, el: Dict[str, Any], var: Dict[str, Any], value: str, row: Optional[int]) -> None:
    if var["t"] == "barcode":
        problem = symbols.validate_value(var["symbology"], value)
        if problem:
            out.add("error", el["id"], f"Barcode '{el.get('name')}': {problem}", row)
            return
        modules = symbols.barcode_modules(var["symbology"], value)
        module = symbols.fit_module(var["symbology"], modules, var["w"], var.get("quiet", 3.0))
        if module < symbols.MIN_MODULE:
            out.add("error", el["id"], f"Barcode '{el.get('name')}': '{value}' is too long for a {var['w']:g} mm wide barcode", row, key="toolong")
    else:
        try:
            count = symbols.qr_module_count(value, var.get("level", "M"))
        except Exception:
            out.add("error", el["id"], f"QR code '{el.get('name')}': value is too long to encode", row, key="invalid")
            return
        if var["size"] / count < 0.3:
            out.add("warning", el["id"], f"QR code '{el.get('name')}': '{value[:24]}' makes very small modules; enlarge the code", row, key="small")


# ---------------------------------------------------------------------------
# Background print job
# ---------------------------------------------------------------------------


class PrintJob:
    """Render a print run in a background thread.

    ``status()`` -> ``{"state": "pending|running|done|cancelled|error", "done", "total",
    "percent", "path", "error", "seconds", "problems"}``. The output file only
    appears (atomically) when the job finishes successfully.
    """

    def __init__(
        self,
        document_or_design: Dict[str, Any],
        out_path: Union[str, os.PathLike],
        rows: Optional[Sequence[Dict[str, Any]]] = None,
        copies: int = 1,
        serial: Any = None,
        asset_dir: Optional[Union[str, os.PathLike]] = None,
        title: Optional[str] = None,
    ) -> None:
        self.document = document_or_design
        self.out_path = Path(out_path)
        self.rows = list(rows) if rows else None
        self.copies = max(1, int(copies or 1))
        self.serial = serial
        self.asset_dir = asset_dir
        self.title = title
        self.total = len(page_plan(self.rows, self.copies))
        self.done = 0
        self.state = "pending"
        self.error: Optional[str] = None
        self.problems: List[Dict[str, Any]] = []
        self.started_at: Optional[float] = None
        self.finished_at: Optional[float] = None
        self._cancel = threading.Event()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._temp: Optional[Path] = None

    # -- control ---------------------------------------------------------------

    def start(self) -> "PrintJob":
        with self._lock:
            if self._thread is not None:
                return self
            design_of(self.document)  # validate early, in the caller's thread
            self.state = "running"
            self.started_at = time.perf_counter()
            self._thread = threading.Thread(target=self._run, name="crator-print", daemon=True)
            self._thread.start()
        return self

    def cancel(self) -> None:
        self._cancel.set()

    def wait(self, timeout: Optional[float] = None) -> bool:
        if self._thread is None:
            return self.state in ("done", "cancelled", "error")
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def run(self) -> Dict[str, Any]:
        """Render synchronously in the current thread."""
        self.state = "running"
        self.started_at = time.perf_counter()
        self._run()
        return self.status()

    # -- state -------------------------------------------------------------------

    def status(self) -> Dict[str, Any]:
        with self._lock:
            elapsed = None
            if self.started_at is not None:
                elapsed = (self.finished_at or time.perf_counter()) - self.started_at
            return {
                "state": self.state,
                "done": self.done,
                "total": self.total,
                "percent": round(100.0 * self.done / self.total, 1) if self.total else 100.0,
                "path": str(self.out_path),
                "error": self.error,
                "seconds": round(elapsed, 3) if elapsed is not None else None,
                "problems": list(self.problems),
            }

    # -- worker --------------------------------------------------------------------

    def _progress(self, done: int, total: int) -> None:
        with self._lock:
            self.done = done
            self.total = total

    def _run(self) -> None:
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.out_path.with_name(f".{self.out_path.name}.{uuid.uuid4().hex[:8]}.part")
        self._temp = temp
        try:
            with open(temp, "wb") as handle:
                result = render_pdf(
                    self.document,
                    handle,
                    rows=self.rows,
                    copies=self.copies,
                    serial=self.serial,
                    progress=self._progress,
                    cancel=self._cancel.is_set,
                    asset_dir=self.asset_dir,
                    title=self.title,
                )
            if self._cancel.is_set():
                raise PrintCancelled()
            os.replace(temp, self.out_path)
            with self._lock:
                self.problems = result.get("problems", [])
                self.state = "done"
                self.done = self.total
        except PrintCancelled:
            with self._lock:
                self.state = "cancelled"
        except Exception as exc:  # report, never crash the host
            with self._lock:
                self.state = "error"
                self.error = str(exc)[:500]
        finally:
            if temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    pass
            with self._lock:
                self.finished_at = time.perf_counter()
