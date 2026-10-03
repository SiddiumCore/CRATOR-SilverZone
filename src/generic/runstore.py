"""Read/modify a finished run record (``<output>/.crator``).

Layers, later wins::

    sheets.jsonl        engine values, issues, transforms (written by the runner)
    handwriting.jsonl   Gemini/local handwriting values (written by its worker)
    edits.json          reviewer corrections + verified flags (audit.jsonl logs each)

Every consumer (review UI, exports, evaluation) reads through ``load_run`` so
they always agree on the current values.
"""

from __future__ import annotations

import json
import os
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.generic.assemble import issue, sheet_status

RUN_DIR_NAME = ".crator"
_EDIT_LOCK = threading.Lock()


class RunNotFound(FileNotFoundError):
    pass


def run_dir(output_dir: Path) -> Path:
    return Path(output_dir) / RUN_DIR_NAME


def has_run(output_dir: Path) -> bool:
    folder = run_dir(output_dir)
    return (folder / "run.json").is_file() and (folder / "sheets.jsonl").is_file()


def path_key(path: object) -> str:
    """Stable identity for a sheet path (symlinks, case and Unicode normalised)."""
    raw = str(path or "").strip()
    if not raw:
        return ""
    resolved = os.path.realpath(os.path.abspath(raw))
    return unicodedata.normalize("NFC", os.path.normcase(os.path.normpath(resolved)))


def _read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.is_file():
        return rows
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def read_summary(output_dir: Path) -> Dict[str, Any]:
    path = run_dir(output_dir) / "run.json"
    if not path.is_file():
        raise RunNotFound(f"No CRATOR results were found in {output_dir}")
    return json.loads(path.read_text(encoding="utf-8"))


COUNTS_FILE = "counts.json"


def write_current_counts(output_dir: Path, sheets: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    """Persist the status counts after handwriting and edits are applied.

    ``run.json`` keeps the engine's counts at the end of the run; lists and the
    finished-run panel read this file instead so a sheet flagged later (unclear
    handwriting) or cleared by a reviewer is counted as it is now.
    """
    counts = {"total": 0, "ok": 0, "review": 0, "error": 0}
    for sheet in sheets:
        counts["total"] += 1
        counts[sheet.get("status", "ok")] = counts.get(sheet.get("status", "ok"), 0) + 1
    path = run_dir(output_dir) / COUNTS_FILE
    try:
        if not path.is_file() or json.loads(path.read_text(encoding="utf-8")) != counts:
            _write_json_atomic(path, counts)
    except (OSError, ValueError):
        pass
    return counts


def current_counts(output_dir: Path, summary: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Status counts as they are now (``counts.json``), else the engine's from ``run.json``."""
    base = dict(((summary if summary is not None else read_summary(output_dir)).get("counts")) or {})
    try:
        saved = json.loads((run_dir(output_dir) / COUNTS_FILE).read_text(encoding="utf-8"))
        if isinstance(saved, dict) and saved.get("total") == base.get("total", saved.get("total")):
            base.update({key: int(value) for key, value in saved.items() if isinstance(value, (int, float))})
    except (OSError, ValueError, TypeError):
        pass
    return base


def read_edits(output_dir: Path) -> Dict[str, Any]:
    path = run_dir(output_dir) / "edits.json"
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json_atomic(path: Path, payload: Any) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def load_template_meta(output_dir: Path) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    path = run_dir(output_dir) / "template" / "template.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    return document, document.get("crator")


def identity_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    if not meta:
        return []
    from src.generic.fields import role_columns

    return role_columns(meta, "identity")


_BASE_FILES = ("run.json", "sheets.jsonl", "handwriting.jsonl", "template/template.json")
_BASE_CACHE: Dict[str, Tuple[Any, ...]] = {}
_BASE_LOCK = threading.Lock()
_BASE_CACHE_SIZE = 3


def _base_signature(folder: Path) -> Tuple[Any, ...]:
    parts = []
    for name in _BASE_FILES:
        try:
            stat = (folder / name).stat()
            parts.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append((0, 0))
    return tuple(parts)


class _Handwriting:
    """Handwriting rows by sheet path; exact string match first, resolved path on a miss."""

    def __init__(self, rows: List[Dict[str, Any]]) -> None:
        self.exact = {str(row.get("path", "")): row for row in rows}
        self._resolved: Optional[Dict[str, Dict[str, Any]]] = None

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        if not self.exact:
            return None
        row = self.exact.get(path)
        if row is not None:
            return row
        if self._resolved is None:
            self._resolved = {path_key(key): value for key, value in self.exact.items()}
        return self._resolved.get(path_key(path))


def _base_layer(output_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]], _Handwriting, List[str]]:
    """Parsed engine + handwriting layers, cached until any of their files change.

    Callers must not mutate the cached rows; ``load_run`` copies what it changes.
    """
    folder = run_dir(output_dir)
    key = str(folder)
    signature = _base_signature(folder)
    with _BASE_LOCK:
        cached = _BASE_CACHE.get(key)
        if cached and cached[0] == signature:
            return cached[1], cached[2], cached[3], cached[4]
    summary = read_summary(output_dir)
    rows = _read_jsonl(folder / "sheets.jsonl")
    handwriting = _Handwriting(_read_jsonl(folder / "handwriting.jsonl"))
    try:
        _document, meta = load_template_meta(output_dir)
    except (OSError, json.JSONDecodeError):
        meta = None
    identity = identity_columns(meta)
    with _BASE_LOCK:
        _BASE_CACHE.pop(key, None)
        _BASE_CACHE[key] = (signature, summary, rows, handwriting, identity)
        while len(_BASE_CACHE) > _BASE_CACHE_SIZE:
            _BASE_CACHE.pop(next(iter(_BASE_CACHE)))
    return summary, rows, handwriting, identity


def load_run(output_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Return ``(summary, sheets)`` with every overlay applied.

    Each call returns fresh sheet dicts with their own ``values`` and ``issues``;
    the nested engine data (stats, zones, M, ...) is shared and read-only.
    """
    output_dir = Path(output_dir)
    base_summary, rows, handwriting, identity = _base_layer(output_dir)
    summary = dict(base_summary)
    edits = read_edits(output_dir)

    sheets: List[Dict[str, Any]] = []
    for row in rows:
        sheet = dict(row)
        sheet["values"] = dict(row.get("values") or {})
        sheet["issues"] = list(row.get("issues") or [])
        sheets.append(sheet)
        written = handwriting.get(str(sheet.get("path", "")))
        if written:
            for column, value in (written.get("values") or {}).items():
                if column in sheet["values"]:
                    sheet["values"][column] = str(value or "")
            if written.get("error"):
                sheet["hwError"] = str(written["error"])[:200]
            for column in written.get("uncertain") or []:
                if column in sheet["values"]:
                    sheet["issues"].append(issue(column, "icr_low"))
        sheet_edits = edits.get(sheet.get("rel") or sheet.get("path")) or {}
        edited_columns = set()
        for column, change in (sheet_edits.get("values") or {}).items():
            if column in sheet["values"]:
                sheet["values"][column] = str(change.get("v", ""))
                edited_columns.add(column)
        sheet["edited"] = sorted(edited_columns)
        sheet["verified"] = bool(sheet_edits.get("verified"))
        if edited_columns:
            sheet["issues"] = [item for item in sheet["issues"] if item.get("col") not in edited_columns]
        if sheet["verified"]:
            sheet["issues"] = []

    # Duplicate identity values are a batch-level issue.
    for column in identity:
        seen: Dict[str, List[Dict[str, Any]]] = {}
        for sheet in sheets:
            value = str(sheet["values"].get(column, "")).strip()
            if value and "?" not in value and "*" not in value:
                seen.setdefault(value, []).append(sheet)
        for value, group in seen.items():
            if len(group) > 1:
                for sheet in group:
                    if not sheet["verified"]:
                        others = [item["file"] for item in group if item is not sheet][:3]
                        sheet["issues"].append(issue(column, "duplicate", f"{value} also on {', '.join(others)}"))

    for sheet in sheets:
        was_error = sheet.get("status") == "error"
        resolved_error = was_error and (sheet["verified"] or bool(sheet["edited"]))
        if was_error and not resolved_error:
            # Keep the engine failure visible until a reviewer resolves it.
            if not any(item.get("code") in ("no_markers", "unreadable") for item in sheet["issues"]):
                sheet["issues"].insert(0, issue("", "no_markers"))
            sheet["status"] = "error"
        else:
            sheet["status"] = sheet_status(sheet["issues"])
    return summary, sheets


def save_edit(
    output_dir: Path,
    sheet_ref: str,
    values: Optional[Dict[str, str]] = None,
    verified: Optional[bool] = None,
    user: str = "reviewer",
) -> Dict[str, Any]:
    """Record a correction (and/or verified flag) for one sheet, with audit trail."""
    output_dir = Path(output_dir)
    folder = run_dir(output_dir)
    if not folder.is_dir():
        raise RunNotFound(f"No CRATOR results were found in {output_dir}")
    _summary, sheets = load_run(output_dir)
    current = next((sheet for sheet in sheets if sheet.get("rel") == sheet_ref or sheet.get("path") == sheet_ref), None)
    if current is None:
        raise KeyError(f"Sheet not found in this run: {sheet_ref}")
    key = current.get("rel") or current.get("path")
    now = datetime.now(timezone.utc).isoformat()
    with _EDIT_LOCK:
        edits = read_edits(output_dir)
        entry = edits.setdefault(key, {})
        entry_values = entry.setdefault("values", {})
        audit_rows = []
        for column, value in (values or {}).items():
            if column not in current["values"]:
                raise KeyError(f"Unknown column: {column}")
            new_value = str(value if value is not None else "").strip()
            old_value = str(current["values"].get(column, ""))
            if new_value == old_value and column not in entry_values:
                continue
            entry_values[column] = {"v": new_value, "at": now, "from": old_value, "by": user}
            audit_rows.append({"at": now, "sheet": key, "column": column, "from": old_value, "to": new_value, "by": user})
        if verified is not None:
            entry["verified"] = bool(verified)
            audit_rows.append({"at": now, "sheet": key, "verified": bool(verified), "by": user})
        if not entry_values:
            entry.pop("values", None)
        if not entry:
            edits.pop(key, None)
        _write_json_atomic(folder / "edits.json", edits)
        if audit_rows:
            with (folder / "audit.jsonl").open("a", encoding="utf-8") as handle:
                for row in audit_rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    _summary, sheets = load_run(output_dir)
    return next(sheet for sheet in sheets if (sheet.get("rel") or sheet.get("path")) == key)


def write_handwriting_results(output_dir: Path, rows: Iterable[Dict[str, Any]]) -> Path:
    """Persist handwriting values keyed by sheet path (used by the Gemini merge)."""
    folder = run_dir(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "handwriting.jsonl"
    temp = target.with_suffix(".jsonl.tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    os.replace(temp, target)
    return target
