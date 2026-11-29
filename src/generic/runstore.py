"""Read/modify a finished run record (``<output>/.crator``).

Layers, later wins::

    sheets.jsonl        engine values, issues, transforms (written by the runner)
    handwriting.jsonl   Gemini/local handwriting values (written by its worker)
    edits.json          reviewer corrections + verified flags (audit.jsonl logs each)

Every consumer (review UI, exports, evaluation) reads through ``load_run`` so
they always agree on the current values.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional, Sequence, Tuple

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, read_template
from src.generic.assemble import INFORMATION, issue, sheet_status
from src.generic.correction import MARKED, UNCHECKED, ai_state, sheet_state, show_values
from src.generic.name_hint import notes as name_hint_notes
from src.generic.value_checks import form_issues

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


def _read_jsonl(path: Path, errors: str = "strict") -> List[Dict[str, Any]]:
    """Rows of a JSON-lines file; lines that are not JSON are skipped.

    ``errors="ignore"`` for a file another process may be appending to: a
    read can end inside a multi-byte character of the last, half-written line.
    """
    rows: List[Dict[str, Any]] = []
    if not path.is_file():
        return rows
    with path.open("r", encoding="utf-8", errors=errors) as handle:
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
    from src.generic.patient_io import read_bytes_patiently

    # An instant it is replaced (a name, the column order, the handwriting record) is waited out, never an error.
    return json.loads(read_bytes_patiently(path).decode("utf-8"))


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
    return write_counts(output_dir, counts)


def write_counts(output_dir: Path, counts: Dict[str, int]) -> Dict[str, int]:
    """``write_current_counts`` with the counts already made (the Results index has them without a pass over sheets)."""
    counts = {"total": 0, "ok": 0, "review": 0, "error": 0, **counts}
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


def _edits_bytes(output_dir: Path) -> Optional[bytes]:
    """edits.json's bytes (None: there is none). An instant it cannot be opened (Windows: while it is replaced, or while
    another program holds it) is waited out (``patient_io.READ_WAITS``); after that a PermissionError, never "no
    corrections": a correction saved from that read would drop every other one, result files would leave them out."""
    from src.generic.patient_io import read_bytes_patiently

    try:
        return read_bytes_patiently(run_dir(output_dir) / "edits.json")
    except FileNotFoundError:
        return None


def read_edits(output_dir: Path) -> Dict[str, Any]:
    data = _edits_bytes(output_dir)
    if data is None:
        return {}
    try:
        payload = json.loads(data.decode("utf-8"))
        return payload if isinstance(payload, dict) else {}
    except json.JSONDecodeError:
        return {}


def edits_bytes_digest(data: Optional[bytes]) -> int:
    """A digest of edits.json's bytes (0: no file): the Results index notices a file rewritten with the same size and
    time (a 2-second clock on a USB drive) by it (ADR-056 stage 2, review fixes)."""
    if data is None:
        return 0
    import hashlib

    return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "little", signed=True)


def edits_digest(edits: Dict[str, Any]) -> int:
    """The digest of the bytes ``_write_json_atomic`` writes for ``edits`` (text mode: its newlines)."""
    return edits_bytes_digest(json.dumps(edits, indent=1, ensure_ascii=False).replace("\n", os.linesep).encode("utf-8"))


def read_edits_digest(output_dir: Path) -> Tuple[Dict[str, Any], int]:
    """``read_edits`` and the digest of the very bytes it parsed (one read)."""
    data = _edits_bytes(output_dir)
    if data is None:
        return {}, 0
    try:
        payload = json.loads(data.decode("utf-8"))
    except json.JSONDecodeError:
        payload = {}
    return (payload if isinstance(payload, dict) else {}), edits_bytes_digest(data)


class ColumnOrderError(ValueError):
    """A column order that does not list each of the batch's columns exactly once."""


@contextlib.contextmanager
def summary_lock(output_dir: Path, wait: float = 15.0) -> Iterator[None]:
    """Every writer of a batch's ``run.json`` reads, changes and writes it while holding this lock (ADR-056 C11: the
    name, the column order, the Intelligence switch, the handwriting record, a demo's seal), across threads and
    processes, so two writers never overwrite each other's change. A lock byte of ``<batch>/.crator.lock``
    (``batch_lock.SUMMARY_AT``), let go by the system when its holder ends."""
    from src.generic import batch_lock

    def busy() -> BaseException:
        return TimeoutError("run.json is being written by another part of CRATOR; try again in a moment.")

    from src.generic.patient_io import holding

    with batch_lock.hold(output_dir, batch_lock.SUMMARY_AT, wait=wait, busy=busy), holding():  # short waits under it
        yield


def set_column_order(output_dir: Path, columns: Sequence[str]) -> List[str]:
    """Store a new order of the batch's result columns in run.json (the same columns, each once), so
    every result file written from now on lists them in that order (Results, "Column order"; owner,
    1 November 2026). ``columnsOrdered`` tells the review grid to show them in that order too."""
    with summary_lock(output_dir):
        summary = read_summary(output_dir)
        current = [str(column) for column in summary.get("columns") or []]
        ordered = [str(column) for column in columns]
        if len(set(ordered)) != len(ordered) or sorted(ordered) != sorted(current):
            raise ColumnOrderError("The new order must list each of this batch's columns once.")
        summary["columns"] = ordered
        summary["columnsOrdered"] = True
        _write_json_atomic(run_dir(output_dir) / "run.json", summary)
    return ordered


def has_check_column(summary: Dict[str, Any]) -> bool:
    """Whether the batch's result files have Handwriting To Check (handwriting or boxed-character columns).
    ``summary`` as ``load_run`` gives it: ``handwritingColumns`` comes from the template, not run.json."""
    zones = set(summary.get("handwritingColumns") or [])
    return any(column in zones for column in summary.get("columns") or [])


def optional_columns(summary: Dict[str, Any]) -> set:
    """CRATOR's optional result columns of a batch (``result_layout.OPTIONAL``): Handwriting To Check, and
    Correction for a template with printed details (``printedColumns``, from the template like
    ``handwritingColumns``)."""
    keys = {"check"} if has_check_column(summary) else set()
    printed = set(summary.get("printedColumns") or [])
    if any(column in printed for column in summary.get("columns") or []):
        keys.add("correction")
    return keys


def check_titles(raw: Any, columns: Sequence[str], keys: Sequence[str]) -> Dict[str, Dict[str, str]]:
    """New column titles as asked (``{"columns": {name: title}, "fixed": {key: title}}``), checked: every
    name one of ``columns`` and every key one of ``keys``; a title Access cannot take refused with the
    reason. A blank title gives the column its own name back. Returns the titles to store."""
    from src.generic import result_layout

    if raw is None:
        return {}
    if not isinstance(raw, dict) or any(part not in ("columns", "fixed") or not isinstance(value, dict) for part, value in raw.items()):
        raise ColumnOrderError('titles must be {"columns": {name: title}, "fixed": {key: title}}.')
    known = {"columns": set(str(column) for column in columns), "fixed": set(keys)}
    for part, titles in raw.items():
        for name, text in titles.items():
            if name not in known[part]:
                raise ColumnOrderError(f"This batch has no column {name!r} to rename.")
            if not isinstance(text, str):
                raise ColumnOrderError("A column title must be text.")
            problem = result_layout.title_problem(" ".join(text.split()))
            if problem:
                raise ColumnOrderError(problem)
    return result_layout.clean_titles(raw)


def set_result_layout(output_dir: Path, layout: Sequence[Any], titles: Any = None, hidden: Any = None) -> List[Any]:
    """Store the order of all the batch's result columns, CRATOR's own (File, Error, Status, Review Notes,
    Folder, File Path, Handwriting To Check) among the template's (owner, 10 November 2026: "reorder the file
    path column or the error column ... so that next time the csv or other files be in that order").
    ``layout``: each template column's name and ``{"fixed": key}`` for each of CRATOR's columns, each once
    (``result_layout``). ``columns`` becomes the template's columns in that order; the default order is
    stored as no layout. ``titles`` (owner, the same day: "also renamable"): new titles for the result
    files' header (``check_titles``), all of them (None keeps the ones the batch has). ``hidden`` (owner, 14
    November 2026): the columns left out of the files (``check_hidden``), all of them (None keeps the batch's).
    Returns the layout the result files now follow."""
    from src.generic import result_layout

    # The summary load_run gives (run.json with the template's columns), without reading a sheet (ADR-056 stage 2).
    from src.generic.overlay import Layers

    check = optional_columns(Layers(output_dir, handwriting=_Handwriting([]), edits={}).summary)
    cleaned = result_layout.clean_layout(list(layout or []))
    names = [item for item in cleaned if isinstance(item, str)]
    keys = [result_layout.fixed_key(item) for item in cleaned if not isinstance(item, str)]
    with _SUMMARY_LOCK, summary_lock(output_dir):
        summary = read_summary(output_dir)
        current = [str(column) for column in summary.get("columns") or []]
        if len(cleaned) != len(list(layout or [])) or sorted(names) != sorted(current) or sorted(keys) != sorted(result_layout.fixed_keys(check)):
            raise ColumnOrderError("The new order must list each of this batch's columns once.")
        kept_titles = check_titles(titles, current, keys) if titles is not None else result_layout.titles_for(summary.get("resultTitles"), current)
        clashes = result_layout.title_clashes(cleaned, kept_titles)
        if clashes:
            raise ColumnOrderError(f"Two columns would be called {clashes[0]!r}: give one of them another title.")
        kept_hidden = check_hidden(hidden, cleaned) if hidden is not None else result_layout.hidden_for(summary.get("resultHidden"), current)
        summary["columns"] = names
        summary["columnsOrdered"] = True
        if result_layout.is_default(cleaned, names, check):
            summary.pop("resultLayout", None)
        else:
            summary["resultLayout"] = cleaned
        if kept_titles:
            summary["resultTitles"] = kept_titles
        else:
            summary.pop("resultTitles", None)
        if kept_hidden:
            summary["resultHidden"] = kept_hidden
        else:
            summary.pop("resultHidden", None)
        _write_json_atomic(run_dir(output_dir) / "run.json", summary)
    return result_layout.resolve(summary.get("resultLayout"), names, check)


def check_hidden(raw: Any, layout: Sequence[Any]) -> Dict[str, List[str]]:
    """Columns to leave out of the result files as asked (``{"columns": [name], "fixed": [key]}``), checked: each one
    of ``layout``'s columns, and at least one column still written. Returns what to store ({} for none)."""
    from src.generic import result_layout

    if not isinstance(raw, dict) or any(part not in ("columns", "fixed") or not isinstance(value, list) for part, value in raw.items()):
        raise ColumnOrderError('hidden must be {"columns": [name, ...], "fixed": [key, ...]}.')
    names = {item for item in layout if isinstance(item, str)}
    keys = {result_layout.fixed_key(item) for item in layout if not isinstance(item, str)}
    for name in raw.get("columns") or []:
        if name not in names:
            raise ColumnOrderError(f"This batch has no column {name!r} to leave out.")
    for key in raw.get("fixed") or []:
        if key not in keys:
            raise ColumnOrderError(f"This batch has no column {key!r} to leave out.")
    hidden = result_layout.clean_hidden(raw)
    if not result_layout.visible(layout, hidden):
        raise ColumnOrderError("Keep at least one column in the result files.")
    return hidden


def _write_json_atomic(path: Path, payload: Any) -> None:
    # A temporary file of its own: the finish process and the agent both write counts.json (one temp file shared by two
    # writers could be emptied or replaced under the other).
    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    temp.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    from src.generic.patient_io import replace_patiently

    # Windows refuses the replace while a reader holds the file (a result file's writer reading edits.json, the
    # Results list's look at it): tried again (about 9.5 s), then the temporary file goes and the error is raised.
    try:
        replace_patiently(temp, path)
    except PermissionError:
        temp.unlink(missing_ok=True)
        raise


LABEL_LIMIT = 120
_SUMMARY_LOCK = threading.Lock()


def clean_label(label: Any) -> str:
    """A batch's name as typed, on one line, at most LABEL_LIMIT characters ("" for none)."""
    return " ".join(str(label or "").split())[:LABEL_LIMIT]


def set_label(output_dir: Path, label: Any) -> str:
    """Name a batch (owner, 9 November 2026: "give a name to the output in the results tab so that I can
    keep a tab on what's done"): stored in run.json as ``label``; "" removes it. The folder and the
    result files keep their names. Returns the name stored."""
    text = clean_label(label)
    with _SUMMARY_LOCK, summary_lock(output_dir):
        summary = read_summary(output_dir)
        if text:
            summary["label"] = text
        else:
            summary.pop("label", None)
        path = run_dir(output_dir) / "run.json"
        temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.label.tmp")
        temp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        for attempt in range(6):
            try:
                os.replace(temp, path)
                break
            except PermissionError:
                if attempt == 5:
                    temp.unlink(missing_ok=True)
                    raise
                import time

                time.sleep(0.1 * (attempt + 1))
    return text


def load_template_meta(output_dir: Path) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    document = read_template(run_dir(output_dir) / "template")
    return document, document.get("crator")


def identity_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    if not meta:
        return []
    from src.generic.fields import role_columns

    return role_columns(meta, "identity")


_BASE_FILES = ("run.json", "sheets.jsonl", "handwriting.jsonl", "template/" + PLAIN_NAME, "template/" + LOCKED_NAME)
_BASE_CACHE: Dict[str, Tuple[Any, ...]] = {}
_BASE_LOCK = threading.Lock()
_BASE_CACHE_SIZE = 3
# Only small batches are kept (review R4-8): a batch of more sheets is read again by the next load_run instead of being
# held (22 KB of parsed rows a sheet: 2.4 GB for 1,09,080). In the agent load_run is left only in Evaluate's grading run
# and Evaluate's previews of a single sheet given none; Results reads its index (ADR-056 stage 2).
_BASE_CACHE_ONE = 3_000  # sheets of one batch at most (the owner's bundles are 2,000 to 3,000 sheets)
_BASE_CACHE_SHEETS = 6_000  # sheets of all the batches kept


def _base_signature(folder: Path) -> Tuple[Any, ...]:
    parts = []
    for name in _BASE_FILES:
        try:
            stat = (folder / name).stat()
            parts.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            parts.append((0, 0))
    return tuple(parts)


def printed_checked(written: Optional[Dict[str, Any]], printed: Sequence[str]) -> bool:
    """Whether the printed-details check ran on a sheet (src/generic/printed_check.py): its handwriting was read
    (its row holds the printed values; a sheet that could not be aligned has none, and with Handwriting Off there is
    no row) and the check did not fail on it."""
    from src.generic.printed_check import CHECK_FAILED

    if not written or CHECK_FAILED in str(written.get("error") or ""):
        return False
    return any(column in (written.get("values") or {}) for column in printed)


class _Handwriting:
    """Handwriting rows by sheet path; exact string match first, resolved path on a miss."""

    def __init__(self, rows: List[Dict[str, Any]]) -> None:
        self.exact = {str(row.get("path", "")): row for row in rows}
        self._resolved: Optional[Dict[str, Dict[str, Any]]] = None
        self.quiet: set = set()  # columns read without flagging unclear handwriting
        self.checks: Dict[str, str] = {}  # columns whose form is checked: {column: kind} (value_checks)
        self.printed: List[str] = []  # printed-details columns (src/generic/printed_check.py)
        self.window = False  # the template has a correction window (ADR-064, src/generic/correction.py)
        self.corrected: Dict[str, str] = {}  # AI's corrected values: {detail: column} (ADR-068, correction.value_columns)
        self.all_matched = False  # every row is some sheet's exact path (bind): a miss is no row, never resolved

    def bind(self, sheet_paths: set) -> "_Handwriting":
        """Learn the batch's sheet paths. When every row is matched by one exactly, a sheet whose exact path has no row
        has none: its path is not resolved (a ``realpath`` per sheet without a row cost 55 s against 8 s for a batch
        of 1,09,080 sheets whose handwriting was stopped part-way; ADR-056)."""
        self.all_matched = all(key in sheet_paths for key in self.exact)
        return self

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        if not self.exact:
            return None
        row = self.exact.get(path)
        if row is not None:
            return row
        if self.all_matched:
            return None
        if self._resolved is None:
            self._resolved = {path_key(key): value for key, value in self.exact.items()}
        return self._resolved.get(path_key(path))


def _base_layer(output_dir: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]], _Handwriting, List[str], List[str]]:
    """Parsed engine + handwriting layers, cached until any of their files change.

    Callers must not mutate the cached rows; ``load_run`` copies what it changes.
    """
    folder = run_dir(output_dir)
    key = str(folder)
    signature = _base_signature(folder)
    with _BASE_LOCK:
        cached = _BASE_CACHE.get(key)
        if cached and cached[0] == signature:
            return cached[1], cached[2], cached[3], cached[4], cached[5]
        # A record that changed is let go before it is read again, not after: holding both doubled the memory of a
        # big batch (5.75 GB for 1,09,080 sheets when Results opened after the finish; ADR-056).
        _BASE_CACHE.pop(key, None)
    summary = read_summary(output_dir)
    rows = _read_jsonl(folder / "sheets.jsonl")
    handwriting = _Handwriting(_read_jsonl(folder / "handwriting.jsonl")).bind({str(row.get("path", "")) for row in rows})
    try:
        _document, meta = load_template_meta(output_dir)
    except (FileNotFoundError, json.JSONDecodeError):  # a refused read is raised: never kept as "no template"
        meta = None
    identity = identity_columns(meta)
    from src.generic.fields import answer_columns, checked_columns, quiet_columns, same_value_columns, zone_columns

    same = same_value_columns(meta)
    # The bubble answers an Error row leaves blank in the result files (src/generic/export.py).
    summary["answerColumns"] = answer_columns(meta) if meta else None
    # The handwriting and boxed-character columns: the result files list those still flagged (export.CHECK_COLUMN).
    # AI's corrected values of the window (ADR-068): {detail: column}; a value AI could not read is listed like an unclear
    # handwriting value.
    from src.generic.correction import has_window, value_columns

    corrected_columns = value_columns(meta)
    summary["handwritingColumns"] = [
        column for zone in (meta or {}).get("zones") or [] if zone.get("kind") in ("handwriting", "icr") for column in zone_columns(zone)
    ] + list(corrected_columns.values())
    # Printed details (src/generic/printed_check.py): the Correction column lists those a student corrected.
    from src.generic.handwriting_plan import printed_columns

    summary["printedColumns"] = printed_columns(meta)
    # A correction window (ADR-064): the files have a Correction column, from the bubble reading's check.
    summary["correctionWindow"] = has_window(meta)
    # Values set "Do not read" (ADR-061): blank on every sheet; Results says so instead of showing an empty value.
    from src.generic.handwriting_plan import not_read_columns

    summary["notReadColumns"] = not_read_columns(meta)

    # Columns whose zone reads handwriting without flagging unclear text.
    handwriting.quiet = quiet_columns(meta)
    handwriting.checks = checked_columns(meta)
    handwriting.printed = list(summary["printedColumns"])
    handwriting.window = bool(summary["correctionWindow"])
    handwriting.corrected = corrected_columns
    with _BASE_LOCK:
        _BASE_CACHE.pop(key, None)
        if len(rows) <= _BASE_CACHE_ONE:  # a large batch is never kept (review R4-8)
            _BASE_CACHE[key] = (signature, summary, rows, handwriting, identity, same)
        while len(_BASE_CACHE) > _BASE_CACHE_SIZE or sum(len(item[2]) for item in _BASE_CACHE.values()) > _BASE_CACHE_SHEETS:
            _BASE_CACHE.pop(next(iter(_BASE_CACHE)))
    return summary, rows, handwriting, identity, same


HANDWRITING_CHECKPOINT = "handwriting.checkpoint.jsonl"  # handwriting.CHECKPOINT_FILE


def handwriting_progress(output_dir: Path) -> Dict[str, Any]:
    """How far handwriting reading got, over the sheets the run itself read.

    Sheets with engine status "error" are left out: reading an unaligned sheet
    again cannot help. A sheet's state is its last attempt in
    handwriting.checkpoint.jsonl (a reading that stopped keeps its progress
    there: handwriting.jsonl is only written at the end of a pass), else its
    row in handwriting.jsonl. ``done``: read; ``failed``: the last attempt
    failed; ``missing``: not reached yet; ``unsaved``: read by a pass that
    stopped, so not in handwriting.jsonl (nor the results) yet. ``sheets``:
    rows in handwriting.jsonl (0 = no pass finished yet); ``updated``: when
    handwriting.jsonl was written (None without rows).
    """
    output_dir = Path(output_dir)
    _summary, rows, handwriting, _identity, _same = _base_layer(output_dir)
    checkpoint = run_dir(output_dir) / HANDWRITING_CHECKPOINT
    # Rows in file order, so the last attempt at a sheet wins. A running reading
    # may be appending a row right now (lenient decoding).
    # (a row a later line revoked, the graphics card caught wrong, is not an attempt: ADR-059)
    from src.generic.handwriting import checkpoint_attempts

    flags = checkpoint_attempts(checkpoint, lambda row: str(row.get("error") or ""))
    attempts = _Handwriting([{"path": written, "error": error} for written, error in flags.items()]).bind({str(row.get("path", "")) for row in rows}) if checkpoint.is_file() else None
    done = failed = missing = unsaved = 0
    for row in rows:
        if row.get("status") == "error":
            continue
        path = str(row.get("path", ""))
        written = handwriting.get(path)
        attempt = (attempts.get(path) if attempts is not None else None) or written
        if attempt is None:
            missing += 1
        elif str(attempt.get("error") or "").strip():
            failed += 1
        else:
            done += 1
            if written is None or str(written.get("error") or "").strip():
                unsaved += 1
    updated = None
    if handwriting.exact:
        try:
            updated = (run_dir(output_dir) / "handwriting.jsonl").stat().st_mtime
        except OSError:
            pass
    return {"sheets": len(handwriting.exact), "done": done, "failed": failed, "missing": missing, "unsaved": unsaved, "updated": updated}


def _merge_handwriting(values: Dict[str, Any], written: Optional[Dict[str, Any]]) -> None:
    """Lay handwriting results over the engine values (only columns the run has)."""
    if not written:
        return
    for column, value in (written.get("values") or {}).items():
        if column in values:
            values[column] = str(value or "")


def intelligence_on(summary: Dict[str, Any]) -> bool:
    """Whether the batch shows the intelligent reading (only a batch read with both has one)."""
    return bool(summary.get("intelligenceColumns")) and bool(summary.get("intelligenceOn"))


def set_intelligence(output_dir: Path, on: bool) -> bool:
    """The Results screen's Intelligence switch (in-house; owner, 1 November 2026): which reading
    of the questions Decide answers the review, the status and grading use. Stored in run.json."""
    with summary_lock(output_dir):
        summary = read_summary(output_dir)
        if not summary.get("intelligenceColumns"):
            raise ValueError("This batch was read before the intelligence switch: process it again to see both readings.")
        summary["intelligenceOn"] = bool(on)
        _write_json_atomic(run_dir(output_dir) / "run.json", summary)
    return bool(on)


def load_run(output_dir: Path, intelligent: Optional[bool] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Return ``(summary, sheets)`` with every overlay applied.

    Each call returns fresh sheet dicts with their own ``values`` and ``issues``;
    the nested engine data (stats, zones, M, ...) is shared and read-only.

    ``intelligent``: which reading of a batch read with both (Second mark "decide") to show: the
    policy's answers, issues and status (True) or the ordinary reading (False); by default the
    batch's Intelligence switch (``intelligence_on``). Handwriting, corrections, duplicate and
    same-value checks and the status are then worked out the same way on either reading, so a
    reviewer's correction stands in both.
    """
    output_dir = Path(output_dir)
    base_summary, rows, handwriting, identity, same = _base_layer(output_dir)
    summary = dict(base_summary)
    edits = read_edits(output_dir)
    smart = intelligence_on(summary) if intelligent is None else bool(intelligent) and bool(summary.get("intelligenceColumns"))

    sheets: List[Dict[str, Any]] = []
    for row in rows:
        sheet = dict(row)
        layer = sheet.pop("ai", None) if smart else None
        sheet.pop("ai", None)
        sheet["values"] = dict(row.get("values") or {})
        sheet["issues"] = list(row.get("issues") or [])
        if layer:
            sheet["values"].update(layer.get("values") or {})
            sheet["issues"] = list(layer.get("issues") or [])
            sheet["status"] = layer.get("status", sheet.get("status"))
            sheet["light"] = layer.get("light", sheet.get("light"))
        sheets.append(sheet)
        written = handwriting.get(str(sheet.get("path", "")))
        # Correction (ADR-064): the bubble reading's check, or for a batch read before it the handwriting reading's.
        correction = sheet_state(sheet, written, handwriting.printed, handwriting.window, sheet["values"])
        if written:
            _merge_handwriting(sheet["values"], written)
            # Validated AI boxed readings supersede the offline reader's reasons.
            # Keep other issues, then add any uncertainty reported by AI below.
            ai_boxed = set(written.get("aiBoxed") or []) & (written.get("values") or {}).keys()
            sheet["issues"] = [
                item for item in sheet["issues"]
                if not (item.get("col") in ai_boxed and item.get("code") in ("icr_low", "icr_date", "incomplete"))
            ]
            if written.get("error"):
                sheet["hwError"] = str(written["error"])[:200]
            if written.get("aiRead"):  # AI's own reading of a value laid over tidied or settled (ADR-062)
                sheet["aiRead"] = dict(written["aiRead"])
            # In the reader's order: a set's order changes from one process to the next, and so would the
            # flags and the Review Notes of the same batch.
            crossed = list(dict.fromkeys(written.get("crossed") or []))
            for column in written.get("uncertain") or []:
                if column in sheet["values"] and column not in handwriting.quiet and column not in crossed:
                    sheet["issues"].append(issue(column, "icr_low"))
            for column in crossed:
                if column in sheet["values"]:
                    sheet["issues"].append(issue(column, "hw_crossed"))
            # A mobile number AI read as another number than the offline reader was sure of (owner, 9 November 2026).
            for column, offline in (written.get("disagree") or {}).items():
                if column in sheet["values"] and column not in handwriting.quiet:
                    text = str(offline or "").strip()
                    sheet["issues"].append(issue(column, "hw_disagree", f"offline read {text[:60]}" if text else "offline read nothing"))
            show_values(sheet, written, handwriting.corrected)  # AI's corrected values (ADR-068)
            # Printed details a student wrote on: one note for the sheet (1 in the Correction column).
            if correction == MARKED:
                sheet["issues"].append(issue("", "pr_marked"))
            sheet["issues"].extend(name_hint_notes(written, sheet["values"]))  # a letter settled by another value (ADR-062)
        elif correction == MARKED:
            sheet["issues"].append(issue("", "pr_marked"))
        if correction == UNCHECKED:
            # Not checked (a sheet that could not be aligned, the check failed; before ADR-064 also Handwriting Off):
            # its Correction is blank, not 0, which would say nothing was written (owner, 12 November 2026).
            sheet["printedUnchecked"] = True
        elif ai_state(sheet, written) is not None:
            sheet["correctionBy"] = "ai"  # AI decided the sheet's Correction (ADR-066)
        if handwriting.checks:
            # An e-mail address or mobile number not in its form, whoever read it (owner, 8 November
            # 2026); a corrected value loses it below with the column's other issues.
            sheet["issues"].extend(form_issues(sheet["values"], handwriting.checks))
        sheet_edits = edits.get(sheet.get("rel") or sheet.get("path")) or {}
        edited_columns = set()
        for column, change in (sheet_edits.get("values") or {}).items():
            if column in sheet["values"]:
                sheet["values"][column] = str(change.get("v", ""))
                edited_columns.add(column)
        sheet["edited"] = sorted(edited_columns)
        sheet["verified"] = bool(sheet_edits.get("verified"))
        # A reviewer's value or verifying clears the problems, not the notes (assemble.INFORMATION): a sheet whose
        # printed details were written on keeps its 1 in the Correction column.
        if edited_columns:
            sheet["issues"] = [item for item in sheet["issues"] if item.get("col") not in edited_columns or item.get("code") in INFORMATION]
        if sheet["verified"]:
            sheet["issues"] = [item for item in sheet["issues"] if item.get("code") in INFORMATION]
        if written and written.get("imageChanged"):
            sheet["issues"].append(issue("", "image_changed"))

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

    apply_same_values(sheets, same)

    for sheet in sheets:
        was_error = sheet.get("status") == "error"
        resolved_error = was_error and (sheet["verified"] or bool(sheet["edited"]))
        if was_error and not resolved_error:
            # Keep the engine failure visible until a reviewer resolves it.
            if not any(item.get("code") in ("no_markers", "unreadable", "frame_check") for item in sheet["issues"]):
                sheet["issues"].insert(0, issue("", "no_markers"))
            sheet["status"] = "error"
        else:
            sheet["status"] = sheet_status(sheet["issues"])
    return summary, sheets


# A value that is the same on every sheet (an ICR zone set to "Same on every
# sheet": the exam date, a centre code) is checked against the batch: the most
# common value, when more than half of the sheets that have a complete value
# read it (a strict majority: a batch split evenly between two dates has no
# common value) and at least SAME_MIN_SHEETS sheets do.
SAME_MIN_SHEETS = 3


def apply_same_values(sheets: List[Dict[str, Any]], columns: Iterable[str]) -> Dict[str, Dict[str, Any]]:
    """Batch check of "Same on every sheet" columns (in place); returns ``{column: {value, count, of}}``.

    A sheet that reads the batch's common value loses its "Handwriting unclear"
    issue for that column: the value agrees with the other sheets, so a
    hesitant character read as the common one is right. A sheet that reads a
    different complete value gets "Differs from other sheets" (the reader may
    have misread it, or the student wrote another value: both are worth a
    look), also when the zone does not flag unclear handwriting: the author
    asked for this check. Sheets in error, verified sheets and reviewer-edited
    values are left alone; without a clear common value nothing changes.
    """
    found: Dict[str, Dict[str, Any]] = {}
    for column in columns:
        tally: Dict[str, int] = {}
        for sheet in sheets:
            if sheet.get("status") == "error":
                continue
            value = str(sheet["values"].get(column, "")).strip()
            if value and "?" not in value:
                tally[value] = tally.get(value, 0) + 1
        if not tally:
            continue
        common, count = max(tally.items(), key=lambda item: item[1])
        total = sum(tally.values())
        if count < SAME_MIN_SHEETS or 2 * count <= total:
            continue
        found[column] = {"value": common, "count": count, "of": total}
        for sheet in sheets:
            if sheet.get("status") == "error" or sheet.get("verified") or column in (sheet.get("edited") or []):
                continue
            value = str(sheet["values"].get(column, "")).strip()
            if value == common:
                sheet["issues"] = [item for item in sheet["issues"] if not (item.get("col") == column and item.get("code") == "icr_low")]
            elif value and "?" not in value:
                sheet["issues"].append(issue(column, "icr_differs", f"{value}; most sheets have {common}"))
    return found


# ------------------------------------------------------------------ edits
#
# One sheet (``save_edit``) and many sheets (``bulk_edit``, ``undo_bulk_edit``)
# share the helpers below, so validation, the edits.json entry format and the
# audit lines are identical. Current values are computed inside the edit lock
# from the cached engine/handwriting layer plus the freshly read edits.json,
# so a concurrent edit can never leave a stale "from" value or skip a change.

BULK_ACTIONS = ("verify", "unverify", "set", "revert")


def _sheet_key(sheet: Dict[str, Any]) -> str:
    return sheet.get("rel") or sheet.get("path")


class _BaseView:
    """Engine + handwriting values of a run (no edits), looked up by sheet reference."""

    def __init__(self, output_dir: Path) -> None:
        if not run_dir(output_dir).is_dir():
            raise RunNotFound(f"No CRATOR results were found in {output_dir}")
        _summary, self.rows, self.handwriting, _identity, _same = _base_layer(output_dir)
        self._by_ref: Optional[Dict[str, Dict[str, Any]]] = None

    def find(self, ref: object) -> Optional[Dict[str, Any]]:
        if self._by_ref is None:
            by_ref: Dict[str, Dict[str, Any]] = {}
            for row in self.rows:
                if row.get("path"):
                    by_ref.setdefault(str(row["path"]), row)
            for row in self.rows:  # a relative name wins over an equal absolute path
                if row.get("rel"):
                    by_ref[str(row["rel"])] = row
            self._by_ref = by_ref
        return self._by_ref.get(str(ref))

    def values(self, row: Dict[str, Any]) -> Dict[str, str]:
        values = dict(row.get("values") or {})
        _merge_handwriting(values, self.handwriting.get(str(row.get("path", ""))))
        return values


def _current_value(base_values: Dict[str, Any], entry: Dict[str, Any], column: str) -> str:
    """The value a reviewer sees: their correction if any, else the engine/handwriting value."""
    change = (entry.get("values") or {}).get(column)
    if change is not None and column in base_values:
        return str(change.get("v", ""))
    return str(base_values.get(column, ""))


def _audit(now: str, key: str, user: str, via: Optional[str], **fields: Any) -> Dict[str, Any]:
    row: Dict[str, Any] = {"at": now, "sheet": key}
    row.update(fields)
    row["by"] = user
    if via:
        row["via"] = via
    return row


def _record_values(entry: Dict[str, Any], base_values: Dict[str, Any], key: str, values: Dict[str, Any], now: str, user: str, via: Optional[str] = None) -> List[Dict[str, Any]]:
    """Validate and record value corrections on one entry; returns the audit lines.

    Raises ``KeyError`` for a column the run does not have. Setting the value a
    sheet already shows is a no-op (no entry change, no audit line).
    """
    audit_rows = []
    for column, value in values.items():
        column = str(column)
        if column not in base_values:
            raise KeyError(f"Unknown column: {column}")
        new_value = str(value if value is not None else "").strip()
        old_value = _current_value(base_values, entry, column)
        if new_value == old_value:
            continue
        entry.setdefault("values", {})[column] = {"v": new_value, "at": now, "from": old_value, "by": user}
        audit_rows.append(_audit(now, key, user, via, column=column, **{"from": old_value, "to": new_value}))
    return audit_rows


def _record_verified(entry: Dict[str, Any], key: str, verified: bool, now: str, user: str, via: Optional[str] = None) -> List[Dict[str, Any]]:
    verified = bool(verified)
    if bool(entry.get("verified")) == verified:
        return []
    if verified:
        entry["verified"] = True
    else:
        entry.pop("verified", None)
    return [_audit(now, key, user, via, verified=verified)]


def _clean_entry(entry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """An edits.json entry without empty parts ({} means: no reviewer work on the sheet)."""
    cleaned = dict(entry or {})
    if not cleaned.get("values"):
        cleaned.pop("values", None)
    if not cleaned.get("verified"):
        cleaned.pop("verified", None)
    return cleaned


def _store_entry(edits: Dict[str, Any], key: str, entry: Dict[str, Any]) -> bool:
    """Put an entry into the edits map; returns whether the sheet's record changed."""
    cleaned = _clean_entry(entry)
    changed = _clean_entry(edits.get(key)) != cleaned
    if cleaned:
        edits[key] = cleaned
    else:
        edits.pop(key, None)
    return changed


def _restore_entry(edits: Dict[str, Any], key: str, base_values: Dict[str, Any], target: Optional[Dict[str, Any]], now: str, user: str, via: str) -> Tuple[List[Dict[str, Any]], bool]:
    """Replace a sheet's entry with ``target`` (None removes it), auditing every difference."""
    current = edits.get(key) or {}
    target = copy.deepcopy(target) if target else {}
    current_values = current.get("values") or {}
    target_values = target.get("values") or {}
    audit_rows = []
    for column in dict.fromkeys(list(current_values) + list(target_values)):
        if column not in base_values:
            continue
        old_value = _current_value(base_values, current, column)
        new_value = _current_value(base_values, target, column)
        if old_value != new_value or (column in current_values) != (column in target_values):
            audit_rows.append(_audit(now, key, user, via, column=column, **{"from": old_value, "to": new_value}))
    if bool(current.get("verified")) != bool(target.get("verified")):
        audit_rows.append(_audit(now, key, user, via, verified=bool(target.get("verified"))))
    changed = _store_entry(edits, key, target)
    return audit_rows, changed


def _holding() -> Any:
    from src.generic.patient_io import holding

    return holding()


def _edits_stat(folder: Path) -> Optional[Tuple[int, int]]:
    try:
        stat = (folder / "edits.json").stat()
        return (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def _commit_edits(folder: Path, edits: Dict[str, Any], audit_rows: List[Dict[str, Any]]) -> Optional[Tuple[int, int]]:
    """The single write of edits.json (plus its audit lines); call with ``_EDIT_LOCK`` held. Once edits.json is written
    nothing raises: the correction IS saved (WP-A's review, H2)."""
    _write_json_atomic(folder / "edits.json", edits)
    if audit_rows:
        _append_audit(folder, audit_rows)
    return _edits_stat(folder)


AUDIT_FILE = "audit.jsonl"
AUDIT_WAITING = "audit.waiting.jsonl"  # audit lines audit.jsonl could not take yet (held), in order


# audit.waiting.jsonl files whose first bytes are in audit.jsonl already but could be neither deleted nor emptied
# (held): how far, so those lines are never copied in twice.
_AUDIT_COPIED: Dict[str, int] = {}


def _audit_copied(waiting: Path, copied_to: int) -> None:
    """The waiting lines are in audit.jsonl now: the side file goes; held, it is emptied in place; else how far it was
    copied is remembered (the next copy starts there)."""
    try:
        waiting.unlink(missing_ok=True)
        _AUDIT_COPIED.pop(str(waiting), None)
        return
    except OSError:
        pass
    try:
        with waiting.open("r+b") as handle:
            handle.truncate(0)
        _AUDIT_COPIED.pop(str(waiting), None)
    except OSError:
        _AUDIT_COPIED[str(waiting)] = copied_to


def _audit_chunks(rows: List[Dict[str, Any]]) -> Iterator[str]:
    for start in range(0, len(rows), 1000):  # the same lines, never one string of a lakh of them
        yield "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows[start:start + 1000])


def _append_audit(folder: Path, rows: List[Dict[str, Any]]) -> None:
    """The audit lines of a saved correction. audit.jsonl held (another program, for longer than the short waits under
    the corrections lock): the lines wait in ``audit.waiting.jsonl`` and go into audit.jsonl, in order, before the next
    lines it takes. Never raises (the correction is saved; the owner can do nothing about an audit line): the log says
    what happened."""
    import logging

    from src.generic.patient_io import open_patiently

    waiting = folder / AUDIT_WAITING
    try:
        copied_to = 0
        with open_patiently(folder / AUDIT_FILE, "a", encoding="utf-8") as handle:
            earlier = waiting.is_file()
            if earlier:
                with waiting.open("rb") as lines:
                    lines.seek(_AUDIT_COPIED.get(str(waiting), 0))  # what an earlier copy put in already: never twice
                    data = lines.read()
                    copied_to = lines.tell()
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:  # not what CRATOR wrote (WP-A's re-check, 3): copied with marks, and said
                    logging.getLogger(__name__).warning("%s held bytes that are not UTF-8: copied into %s with marks",
                                                        waiting, AUDIT_FILE)
                    text = data.decode("utf-8", errors="replace")
                handle.write(text.replace("\r\n", "\n"))  # the text handle writes its own line ends
            for chunk in _audit_chunks(rows):
                handle.write(chunk)
        if earlier:
            _audit_copied(waiting, copied_to)
        return
    except OSError as error:
        logging.getLogger(__name__).warning("%s could not take %d audit line(s) just now (%s): kept in %s, added later",
                                            folder / AUDIT_FILE, len(rows), error, AUDIT_WAITING)
    except Exception:  # never raises: the correction is saved (WP-A's re-check, 3)
        logging.getLogger(__name__).exception("The audit lines of a saved correction in %s could not be written", folder)
        return
    try:
        with waiting.open("a", encoding="utf-8") as handle:
            for chunk in _audit_chunks(rows):
                handle.write(chunk)
    except Exception:
        logging.getLogger(__name__).exception("The audit lines of a saved correction in %s could not be kept", folder)


def save_edit(
    output_dir: Path,
    sheet_ref: str,
    values: Optional[Dict[str, str]] = None,
    verified: Optional[bool] = None,
    user: str = "reviewer",
) -> Dict[str, Any]:
    """Record a correction (and/or verified flag) for one sheet, with audit trail."""
    return save_edit_and_reload(output_dir, sheet_ref, values=values, verified=verified, user=user)["sheet"]


def save_edit_and_reload(
    output_dir: Path,
    sheet_ref: str,
    values: Optional[Dict[str, str]] = None,
    verified: Optional[bool] = None,
    user: str = "reviewer",
    base: Any = None,
    reload: bool = True,
) -> Dict[str, Any]:
    """``save_edit`` that also returns the reloaded run (``reload``=False: no reload, the Results index updates the
    sheets it changed, ADR-056; ``base``: where the sheet's engine and handwriting values come from, by default the
    whole record through ``_BaseView``).

    Returns ``{"sheet", "summary", "sheets", "changed", "editsStat"}``; the run
    is reloaded inside the edit lock, so ``editsStat`` (mtime_ns, size of
    edits.json) describes exactly the file those sheets were built from.
    """
    output_dir = Path(output_dir)
    folder = run_dir(output_dir)
    base = base or _BaseView(output_dir)
    row = base.find(sheet_ref)
    if row is None:
        raise KeyError(f"Sheet not found in this run: {sheet_ref}")
    key = _sheet_key(row)
    base_values = base.values(row)
    now = datetime.now(timezone.utc).isoformat()
    with _EDIT_LOCK, _holding():  # the batch's corrections are a screen's: never a long wait under this lock
        before = _edits_stat(folder)  # edits.json as this correction found it (the Results index checks it was its own)
        edits, found_digest = read_edits_digest(output_dir)
        entry = copy.deepcopy(edits.get(key) or {})
        audit_rows = _record_values(entry, base_values, key, values or {}, now, user)
        if verified is not None:
            audit_rows += _record_verified(entry, key, verified, now, user)
        changed = _store_entry(edits, key, entry)
        stat = _commit_edits(folder, edits, audit_rows) if changed else _edits_stat(folder)
        if not reload:
            return {"sheet": None, "summary": None, "sheets": None, "changed": changed, "editsStat": stat, "edits": edits, "keys": [key],
                    "editsStatBefore": before, "editsHashBefore": found_digest, "editsHash": edits_digest(edits) if changed else found_digest}
        summary, sheets = load_run(output_dir)
    sheet = next(item for item in sheets if _sheet_key(item) == key)
    return {"sheet": sheet, "summary": summary, "sheets": sheets, "changed": changed, "editsStat": stat}


def bulk_edit(
    output_dir: Path,
    sheet_refs: Sequence[str],
    action: str,
    values: Optional[Dict[str, Any]] = None,
    user: str = "reviewer",
    base: Any = None,
    reload: bool = True,
) -> Dict[str, Any]:
    """Apply one action to many sheets with ONE write of edits.json (``base``, ``reload``: as ``save_edit_and_reload``).

    ``action`` is ``verify``, ``unverify``, ``set`` (``values`` = column ->
    value, validated exactly like ``save_edit``) or ``revert`` (drop every
    reviewer correction and verified flag). Each change gets its own audit line
    (``"via": "bulk"`` or ``"revert"``). Nothing is written when validation
    fails. Returns ``{"summary", "sheets", "matched", "changed", "keys",
    "before", "after", "editsStat"}``; ``before`` is the previous entry (or None)
    and ``after`` the entry this action wrote of each changed sheet, which
    ``undo_bulk_edit`` uses.
    """
    output_dir = Path(output_dir)
    folder = run_dir(output_dir)
    action = str(action or "").strip().lower()
    if action not in BULK_ACTIONS:
        raise ValueError(f"Unknown action '{action}'. Use one of: {', '.join(BULK_ACTIONS)}.")
    if action == "set" and (not isinstance(values, dict) or not values):
        raise ValueError("Choose a column and a value to set.")
    base = base or _BaseView(output_dir)
    targets: Dict[str, Dict[str, Any]] = {}
    for ref in sheet_refs:
        row = base.find(ref)
        if row is None:
            raise KeyError(f"Sheet not found in this run: {ref}")
        targets.setdefault(_sheet_key(row), row)
    if not targets:
        raise ValueError("No sheets were selected.")
    now = datetime.now(timezone.utc).isoformat()
    via = "revert" if action == "revert" else "bulk"
    with _EDIT_LOCK, _holding():  # the batch's corrections are a screen's: never a long wait under this lock
        found_stat = _edits_stat(folder)
        edits, found_digest = read_edits_digest(output_dir)
        audit_rows: List[Dict[str, Any]] = []
        before: Dict[str, Optional[Dict[str, Any]]] = {}
        after: Dict[str, Dict[str, Any]] = {}
        for key, row in targets.items():
            previous = edits.get(key)
            base_values = base.values(row)
            if action == "revert":
                sheet_audit, changed = _restore_entry(edits, key, base_values, None, now, user, via)
            else:
                entry = copy.deepcopy(previous) if previous else {}
                if action == "set":
                    sheet_audit = _record_values(entry, base_values, key, values, now, user, via)
                else:
                    sheet_audit = _record_verified(entry, key, action == "verify", now, user, via)
                changed = _store_entry(edits, key, entry)
            if changed:
                before[key] = previous  # replaced in ``edits``, never mutated
                after[key] = copy.deepcopy(edits.get(key) or {})
                audit_rows.extend(sheet_audit)
        stat = _commit_edits(folder, edits, audit_rows) if before else _edits_stat(folder)
        summary, sheets = load_run(output_dir) if reload else (None, None)
    return {
        "edits": edits,
        "editsStatBefore": found_stat,
        "editsHashBefore": found_digest,
        "editsHash": edits_digest(edits) if before else found_digest,
        "summary": summary,
        "sheets": sheets,
        "matched": len(targets),
        "changed": len(before),
        "keys": list(before),
        "before": before,
        "after": after,
        "editsStat": stat,
    }


def _undo_target(
    action: str,
    current: Dict[str, Any],
    previous: Dict[str, Any],
    columns: Sequence[str],
    written: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """What a sheet's entry becomes when a bulk action is undone.

    Only what that action touched is put back, so corrections made on the same
    sheets afterwards survive the undo: a value the action set (``written``, the
    entry it stored) comes back only while the cell still holds that write.
    """
    if action in ("verify", "unverify"):
        target = copy.deepcopy(current)
        if previous.get("verified"):
            target["verified"] = True
        else:
            target.pop("verified", None)
        return target
    if action == "set":
        target = copy.deepcopy(current)
        target_values = target.setdefault("values", {})
        previous_values = previous.get("values") or {}
        written_values = (written or {}).get("values") or {}
        for column in columns:
            if written is not None and target_values.get(column) != written_values.get(column):
                continue  # changed again since the bulk action: keep the newer correction
            if column in previous_values:
                target_values[column] = copy.deepcopy(previous_values[column])
            else:
                target_values.pop(column, None)
        return target
    # revert: the old entry comes back; anything corrected since then is kept.
    target = copy.deepcopy(previous)
    target_values = target.setdefault("values", {})
    for column, change in (current.get("values") or {}).items():
        target_values[column] = copy.deepcopy(change)
    if current.get("verified"):
        target["verified"] = True
    return target


def undo_bulk_edit(output_dir: Path, record: Dict[str, Any], user: str = "reviewer", base: Any = None, reload: bool = True) -> Dict[str, Any]:
    """Put back what one ``bulk_edit`` changed, with ONE write and an audit line per change.

    ``record`` is ``{"action", "before", "after", "columns"}`` from that
    ``bulk_edit`` call (``columns``: the columns a ``set`` changed; a record
    without ``after`` puts every such column back). Returns the same shape as
    ``bulk_edit`` (``before`` is empty: an undo cannot be undone).
    """
    output_dir = Path(output_dir)
    folder = run_dir(output_dir)
    action = str(record.get("action") or "")
    if action not in BULK_ACTIONS:
        raise ValueError("This change cannot be undone.")
    before: Dict[str, Optional[Dict[str, Any]]] = record.get("before") or {}
    after: Optional[Dict[str, Dict[str, Any]]] = record.get("after")
    columns = [str(column) for column in record.get("columns") or []]
    base = base or _BaseView(output_dir)
    now = datetime.now(timezone.utc).isoformat()
    with _EDIT_LOCK, _holding():  # the batch's corrections are a screen's: never a long wait under this lock
        found_stat = _edits_stat(folder)
        edits, found_digest = read_edits_digest(output_dir)
        audit_rows: List[Dict[str, Any]] = []
        changed_keys: List[str] = []
        for key, previous in before.items():
            row = base.find(key)
            if row is None:  # the sheet is no longer part of this run
                continue
            written = (after.get(key) or {}) if after is not None else None
            target = _undo_target(action, edits.get(key) or {}, previous or {}, columns, written)
            sheet_audit, changed = _restore_entry(edits, key, base.values(row), target, now, user, "undo")
            if changed:
                changed_keys.append(key)
                audit_rows.extend(sheet_audit)
        stat = _commit_edits(folder, edits, audit_rows) if changed_keys else _edits_stat(folder)
        summary, sheets = load_run(output_dir) if reload else (None, None)
    return {
        "edits": edits,
        "editsStatBefore": found_stat,
        "editsHashBefore": found_digest,
        "editsHash": edits_digest(edits) if changed_keys else found_digest,
        "summary": summary,
        "sheets": sheets,
        "matched": len(before),
        "changed": len(changed_keys),
        "keys": changed_keys,
        "before": {},
        "editsStat": stat,
    }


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
