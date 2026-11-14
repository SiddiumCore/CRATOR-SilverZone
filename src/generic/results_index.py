"""The Results index: a batch's sheets as Results shows them, kept on this computer's disk (ADR-056, stage 2).

``runstore.load_run`` builds every sheet of a batch in memory (3.3 GB and 13-14 s for 1,09,080 sheets) and Results used
to do that for every request after a change. This index holds what Results asks for, one row a sheet, in a SQLite file:

- each sheet's place in its record (``sheets.jsonl``: byte offset, length and a hash of the line; the same for its
  ``handwriting.jsonl`` row), so the sheet viewer reads one line and checks it is the line it expects;
- the sheet with its own layers applied (``overlay.overlay_sheet``: reading shown, handwriting, form checks,
  corrections, verified) and then the checks across sheets (``overlay.BatchChecks``: a value read on two sheets,
  "Same on every sheet"), which the result files are written with too; the final status, issue codes, values, a search
  string and the number of unsure handwriting boxes;
- the duplicate groups and the "same" tallies, so a correction updates only the sheets it can change.

It is derived data and never the only copy of anything: ``sheets.jsonl``, ``handwriting.jsonl``, ``edits.json``,
``run.json`` and the template copy stay the record. The index is rebuilt from them whenever it is missing, damaged,
from an older schema, or the record changed under it (a batch processed again, the Intelligence switch, the template);
a new ``handwriting.jsonl`` or ``edits.json`` (another tab, another PC, a crash between a write and the update) is
folded in for the sheets whose rows changed. Every answer is equal to the old ``load_run`` path's (tests keep that
path as the oracle).

It lives on this computer (``<local data>/results-index/<hash>.sqlite``), not in the batch folder: SQLite's locking is
not safe on network shares, a USB drive can go mid-write, two PCs may open one batch, and a batch folder must stay as
its record left it. The file is named by a hash of the batch's folder (no name or path in it).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import threading
import time
import zlib
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from src.generic import overlay
from src.generic.runstore import SAME_MIN_SHEETS, path_key, read_edits, read_summary, run_dir

SCHEMA = 3
INDEX_FOLDER = "results-index"
KEEP_BYTES = 3 * 1024 ** 3  # index files kept on this computer, the oldest let go first
CHUNK = 2000  # rows written at a time while building
LAYER_FILES = ("sheets.jsonl", "handwriting.jsonl", "edits.json", "run.json", "template/template.json", "template/template.locked")

Progress = Callable[[int, int], None]


class Stale(Exception):
    """The record changed under the index (a line read by its offset is not the line expected): rebuild or refresh."""


class Cancelled(Exception):
    """A build was asked to stop (the screen that waited for it was left)."""


# ------------------------------------------------------------------ where

def index_root() -> Path:
    from src.generic.library import local_data_dir

    return local_data_dir() / INDEX_FOLDER


def batch_key(output_dir: Path) -> str:
    """The index file's name for a batch: a hash of its resolved folder (never its name or path)."""
    folder = os.path.normcase(str(Path(output_dir).resolve()))
    return hashlib.sha256(("crator-results-index|" + folder).encode("utf-8")).hexdigest()[:40]


def index_path(output_dir: Path, root: Optional[Path] = None) -> Path:
    return (root or index_root()) / f"{batch_key(output_dir)}.sqlite"


def drop_index(output_dir: Path, root: Optional[Path] = None) -> None:
    """A batch forgotten or processed again: its index goes (it is rebuilt when the batch is opened)."""
    base = index_path(output_dir, root)
    for path in (base, base.with_name(base.name + "-journal")):
        try:
            path.unlink()
        except OSError:
            pass


def prune(root: Optional[Path] = None, keep_bytes: int = KEEP_BYTES, keep: Iterable[Path] = ()) -> None:
    """Index files past ``keep_bytes`` in all, the least recently used first (never one in ``keep``)."""
    root = root or index_root()
    try:
        files = [(path, path.stat()) for path in root.glob("*.sqlite")]
    except OSError:
        return
    total = sum(stat.st_size for _path, stat in files)
    held = {os.path.normcase(str(path)) for path in keep}
    for path, stat in sorted(files, key=lambda item: item[1].st_mtime):
        if total <= keep_bytes:
            break
        if os.path.normcase(str(path)) in held:
            continue
        try:
            path.unlink()
            total -= stat.st_size
        except OSError:
            pass


# ------------------------------------------------------------------ helpers

def _hash(data: bytes) -> int:
    return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "little", signed=True)


def _pack(value: Any) -> bytes:
    return zlib.compress(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 1)


def _unpack(blob: bytes) -> Any:
    return json.loads(zlib.decompress(blob).decode("utf-8"))


def _entry_hash(entry: Optional[Dict[str, Any]]) -> int:
    if not entry:
        return 0
    return _hash(json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8"))


def _stat(path: Path) -> Optional[List[int]]:
    try:
        stat = path.stat()
        return [stat.st_mtime_ns, stat.st_size]
    except OSError:
        return None


def record_signature(output_dir: Path) -> Dict[str, Any]:
    folder = run_dir(output_dir)
    return {name: _stat(folder / name) for name in LAYER_FILES}


def _lines_with_offsets(path: Path, errors: str = "strict") -> Iterator[Tuple[int, int, int, Dict[str, Any], bytes]]:
    """``(offset, length, hash, row, raw)`` of every JSON line, as ``runstore._read_jsonl`` reads them (blank and broken
    lines skipped)."""
    if not path.is_file():
        return
    offset = 0
    with path.open("rb") as handle:
        for raw in handle:
            start = offset
            offset += len(raw)
            text = raw.decode("utf-8", errors).strip()
            if not text:
                continue
            try:
                row = json.loads(text)
            except json.JSONDecodeError:
                continue
            yield start, len(raw), _hash(raw), row, raw


def _read_at(path: Path, offset: int, length: int, expected: int) -> Dict[str, Any]:
    """The line at ``offset``, checked against its hash: anything else (a file replaced or rewritten since) is Stale."""
    try:
        with path.open("rb") as handle:
            handle.seek(offset)
            raw = handle.read(length)
    except OSError as exc:
        raise Stale(f"{path.name} could not be read: {exc}") from None
    if len(raw) != length or _hash(raw) != expected:
        raise Stale(f"{path.name} changed")
    return json.loads(raw.decode("utf-8").strip())


def search_columns(meta: Optional[Dict[str, Any]]) -> List[str]:
    """The columns Results' search looks in besides the file name (api.select_sheets): identity fields, then code zones."""
    from src.generic.fields import role_columns

    identity = role_columns(meta, "identity") if meta else []
    if meta:
        for zone in meta.get("zones") or []:
            if zone.get("kind") in ("barcode", "qr", "icr") and zone.get("name") not in identity:
                identity.append(zone.get("name"))
    return identity


def search_text(sheet: Dict[str, Any], columns: Sequence[str]) -> str:
    """One string holding each searched value lower-cased, apart (a search never spans two values: \\x00 between)."""
    values = sheet.get("values") or {}
    return "\x00".join([str(sheet.get("file", "")).lower()] + [str(values.get(column, "")).lower() for column in columns])


def compact(sheet: Dict[str, Any]) -> Dict[str, Any]:
    """What the list and the checks across sheets need of a sheet."""
    out = {key: sheet.get(key) for key in ("i", "file", "rel", "folder", "path", "status", "issues", "values", "edited", "verified")}
    if sheet.get("printedUnchecked"):
        out["printedUnchecked"] = True
    if "hwError" in sheet:
        out["hwError"] = sheet["hwError"]
    return out


# ------------------------------------------------------------------ handwriting rows by offset

class OffsetHandwriting:
    """``overlay.HandwritingRows`` with each row's place in ``handwriting.jsonl``: the same rows found for the same
    paths (the exact path; the resolved one only when some row is matched by no sheet's exact path)."""

    def __init__(self, path: Path, keep_rows: bool = True) -> None:
        self.path = path
        self.exact: Dict[str, Tuple[int, int, int, bool, Optional[Dict[str, Any]]]] = {}
        for offset, length, digest, row, raw in _lines_with_offsets(path):
            self.exact[str(row.get("path", ""))] = (offset, length, digest, bool(str(row.get("error") or "").strip()), raw if keep_rows else None)
        self.fallback = False
        self._resolved: Optional[Dict[str, Tuple[int, int, int, bool, Optional[Dict[str, Any]]]]] = None

    def bind(self, sheet_paths: Set[str]) -> bool:
        self.fallback = any(key not in sheet_paths for key in self.exact)
        return not self.fallback

    def place(self, path: str):
        if not self.exact:
            return None
        found = self.exact.get(path)
        if found is None:
            if not self.fallback:
                return None
            if self._resolved is None:
                self._resolved = {path_key(key): value for key, value in self.exact.items()}
            found = self._resolved.get(path_key(path))
        return found

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        found = self.place(path)
        if found is None:
            return None
        raw = found[4]
        if raw is None:
            return _read_at(self.path, found[0], found[1], found[2])
        return json.loads(raw.decode("utf-8").strip())


class _IndexHandwriting:
    """A sheet's handwriting row, from the place the index keeps for it (checked when read)."""

    def __init__(self, path: Path, places: Dict[str, Tuple[int, int, int]]) -> None:
        self.path = path
        self.places = places

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        place = self.places.get(path)
        if not place or place[0] is None:
            return None
        return _read_at(self.path, place[0], place[1], place[2])


# ------------------------------------------------------------------ checks across sheets from the index

class _Groups(dict):
    """``BatchChecks._groups[column]`` answered from the index: value -> [sheets with it, (i, file) of its first four]."""

    def __init__(self, conn: sqlite3.Connection, column: str) -> None:
        super().__init__()
        self.conn = conn
        self.column = column

    def get(self, value, default=None):  # noqa: D401
        if value in self:
            return dict.get(self, value)
        count = self.conn.execute("SELECT count(*) FROM ident WHERE col=? AND value=?", (self.column, value)).fetchone()[0]
        if not count:
            self[value] = None
            return default
        first = [tuple(row) for row in self.conn.execute("SELECT i, file FROM ident WHERE col=? AND value=? ORDER BY i LIMIT 4", (self.column, value))]
        group = [count, first]
        self[value] = group
        return group


class _IndexChecks(overlay.BatchChecks):
    def __init__(self, conn: sqlite3.Connection, identity: Sequence[str], same: Sequence[str], common: Dict[str, str]) -> None:
        self.identity = list(identity)
        self.same = list(same)
        self._groups = {column: _Groups(conn, column) for column in self.identity}
        self._tally = {}
        self.common = dict(common)
        self.found = {}


def _commons(conn: sqlite3.Connection, same: Sequence[str]) -> Dict[str, str]:
    """``BatchChecks.close``: each "Same on every sheet" column's common value (strict majority, at least 3 sheets; on a
    tie the value seen first)."""
    common: Dict[str, str] = {}
    for column in same:
        top = conn.execute(
            "SELECT value, count(*) AS c, min(i) AS m FROM same WHERE col=? GROUP BY value ORDER BY c DESC, m ASC LIMIT 1", (column,)
        ).fetchone()
        if top is None:
            continue
        total = conn.execute("SELECT count(*) FROM same WHERE col=?", (column,)).fetchone()[0]
        if top[1] < SAME_MIN_SHEETS or 2 * top[1] <= total:
            continue
        common[column] = top[0]
    return common


def _observed(pre: Dict[str, Any], identity: Sequence[str], same: Sequence[str]):
    """What ``BatchChecks.observe`` counts of a sheet: its identity values and its "same" values."""
    ident = []
    for column in identity:
        value = str(pre["values"].get(column, "")).strip()
        if value and "?" not in value and "*" not in value:
            ident.append((column, value, pre["i"], pre.get("file")))
    tally = []
    if pre.get("status") != "error":
        for column in same:
            value = str(pre["values"].get(column, "")).strip()
            if value and "?" not in value:
                tally.append((column, value, pre["i"]))
    return ident, tally


# ------------------------------------------------------------------ the index file

_SCHEMA_SQL = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE sheets(
    i INTEGER PRIMARY KEY, key TEXT, rel TEXT, path TEXT, file TEXT, folder TEXT, base_status TEXT,
    b_off INTEGER, b_len INTEGER, b_hash INTEGER, h_off INTEGER, h_len INTEGER, h_hash INTEGER, h_err INTEGER,
    ed_hash INTEGER, pre BLOB, status TEXT, reviewed INTEGER, final BLOB, search TEXT, unsure INTEGER, m TEXT);
CREATE TABLE issues(code TEXT, i INTEGER, PRIMARY KEY(code, i)) WITHOUT ROWID;
CREATE TABLE ident(col TEXT, value TEXT, i INTEGER, file TEXT, PRIMARY KEY(col, value, i)) WITHOUT ROWID;
CREATE TABLE same(col TEXT, value TEXT, i INTEGER, PRIMARY KEY(col, value, i)) WITHOUT ROWID;
"""
_INDEXES_SQL = """
CREATE INDEX sheets_status ON sheets(status, i);
CREATE INDEX sheets_key ON sheets(key);
CREATE INDEX sheets_rel ON sheets(rel);
CREATE INDEX sheets_path ON sheets(path);
CREATE INDEX issues_i ON issues(i);
CREATE INDEX ident_i ON ident(i);
CREATE INDEX same_i ON same(i);
"""


def connect(path: Any) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False, isolation_level=None)
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA cache_size=-16000")
    return conn


def _meta_get(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def _meta_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, json.dumps(value)))


class Batch:
    """What the index needs to know of the batch besides its rows: the layers' settings, read once per run.json and
    template (cheap: no sheet is read)."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = Path(output_dir)
        self.folder = run_dir(output_dir)
        empty = _IndexHandwriting(self.folder / "handwriting.jsonl", {})
        self.layers = overlay.Layers(self.output_dir, handwriting=empty, edits={})
        self.summary = self.layers.summary
        self.meta = self.layers.meta
        self.identity = self.layers.identity
        self.same = self.layers.same
        self.smart = self.layers.smart
        self.search_columns = search_columns(self.meta)
        from src.engine.template_documents import TemplateLocked
        from src.generic.runstore import load_template_meta

        try:
            self.document = load_template_meta(self.output_dir)[0]
        except TemplateLocked:
            raise
        except Exception:
            self.document = {}
        from src.generic.handwriting_plan import ai_unsure_zones

        self.unsure_zones = ai_unsure_zones(self.meta)

    def finalize(self, final: Dict[str, Any]) -> Tuple[str, int, bytes, str, int, List[str]]:
        from src.generic.handwriting_plan import unsure_columns

        codes = sorted({item.get("code", "") for item in final.get("issues") or []})
        reviewed = 1 if (final.get("edited") or final.get("verified")) else 0
        unsure = len(unsure_columns(final, self.unsure_zones)) if self.unsure_zones else 0
        return final["status"], reviewed, _pack(compact(final)), search_text(final, self.search_columns), unsure, codes


def build(output_dir: Path, target: Path, progress: Optional[Progress] = None, stop: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
    """Build the index of a batch into ``target`` (a new file, or ":memory:"-like connection path), in two passes:
    each sheet with its own layers (``sheets.jsonl`` read once), then the checks across sheets from what was written.
    Returns the meta it recorded. Raises ``Cancelled`` when ``stop()`` answers True (the file is then incomplete and
    must be deleted by the caller)."""
    output_dir = Path(output_dir)
    folder = run_dir(output_dir)
    signature = record_signature(output_dir)
    batch = Batch(output_dir)
    edits = read_edits(output_dir)
    handwriting = OffsetHandwriting(folder / "handwriting.jsonl")
    layers = overlay.Layers(output_dir, handwriting=handwriting, edits=edits)
    summary = read_summary(output_dir)
    total_known = int((summary.get("counts") or {}).get("total") or 0)
    conn = target if isinstance(target, sqlite3.Connection) else connect(target)
    if not isinstance(target, sqlite3.Connection):
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
    try:
        conn.executescript(_SCHEMA_SQL)
        sheets_path = folder / "sheets.jsonl"
        for attempt in (0, 1):
            conn.execute("BEGIN")
            conn.execute("DELETE FROM sheets")
            conn.execute("DELETE FROM ident")
            conn.execute("DELETE FROM same")
            checks = overlay.BatchChecks(layers)
            paths: Set[str] = set()
            rows: List[tuple] = []
            ident_rows: List[tuple] = []
            same_rows: List[tuple] = []
            count = 0
            for offset, length, digest, row, _raw in _lines_with_offsets(sheets_path):
                path = str(row.get("path", ""))
                paths.add(path)
                pre = overlay.overlay_sheet(row, layers)
                checks.observe(pre)
                place = handwriting.place(path)
                key = row.get("rel") or row.get("path")
                rows.append((
                    pre["i"], key, row.get("rel"), path, row.get("file"), row.get("folder"), row.get("status"),
                    offset, length, digest,
                    place[0] if place else None, place[1] if place else None, place[2] if place else None, (1 if place[3] else 0) if place else None,
                    _entry_hash(edits.get(key)), _pack(compact(pre)),
                    json.dumps(row.get("M")) if row.get("M") is not None else None,
                ))
                ident, tally = _observed(pre, batch.identity, batch.same)
                ident_rows.extend(ident)
                same_rows.extend(tally)
                count += 1
                if len(rows) >= CHUNK:
                    _flush_pass_one(conn, rows, ident_rows, same_rows)
                    if progress:
                        progress(count, max(total_known, count) * 2)
                    if stop and stop():
                        conn.execute("ROLLBACK")
                        raise Cancelled()
            _flush_pass_one(conn, rows, ident_rows, same_rows)
            if attempt == 0 and not handwriting.bind(paths):
                conn.execute("ROLLBACK")  # a row no sheet names exactly: match by resolved path, again
                continue
            break
        checks.close()
        common = dict(checks.common)
        widths: Dict[str, int] = {}
        sizers: Dict[str, Tuple[int, int]] = {}
        done = 0
        updates: List[tuple] = []
        issue_rows: List[tuple] = []
        for i, blob in _iter_pre(conn):
            final = checks.apply(_unpack(blob))
            status, reviewed, packed, search, unsure, codes = batch.finalize(final)
            updates.append((status, reviewed, packed, search, unsure, i))
            issue_rows.extend((code, i) for code in codes)
            _note_widths(final, widths, sizers)
            done += 1
            if len(updates) >= CHUNK:
                _flush_pass_two(conn, updates, issue_rows)
                if progress:
                    progress(count + done, count * 2)
                if stop and stop():
                    conn.execute("ROLLBACK")
                    raise Cancelled()
        _flush_pass_two(conn, updates, issue_rows)
        for statement in _INDEXES_SQL.strip().split(";"):
            if statement.strip():
                conn.execute(statement)
        meta = {
            "schema": SCHEMA, "batch": os.path.normcase(str(output_dir.resolve())), "runId": summary.get("runId"),
            "signature": signature, "smart": batch.smart, "common": common, "total": count, "version": 1,
            "widths": widths, "sizers": sizers, "hwRows": len(handwriting.exact), "hwFallback": handwriting.fallback,
            "built": time.time(), "complete": True,
        }
        for key, value in meta.items():
            _meta_set(conn, key, value)
        conn.execute("COMMIT")
        if progress:
            progress(count * 2, count * 2)
        return meta
    finally:
        if not isinstance(target, sqlite3.Connection):
            conn.close()


def _iter_pre(conn: sqlite3.Connection) -> Iterator[Tuple[int, bytes]]:
    last = -1
    while True:
        rows = conn.execute("SELECT i, pre FROM sheets WHERE i>? ORDER BY i LIMIT 5000", (last,)).fetchall()
        if not rows:
            return
        yield from rows
        last = rows[-1][0]


def _flush_pass_one(conn: sqlite3.Connection, rows: List[tuple], ident_rows: List[tuple], same_rows: List[tuple]) -> None:
    if rows:
        conn.executemany(
            "INSERT INTO sheets(i, key, rel, path, file, folder, base_status, b_off, b_len, b_hash, h_off, h_len, h_hash, h_err, ed_hash, pre, m)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    if ident_rows:
        conn.executemany("INSERT OR REPLACE INTO ident(col, value, i, file) VALUES(?,?,?,?)", ident_rows)
    if same_rows:
        conn.executemany("INSERT OR REPLACE INTO same(col, value, i) VALUES(?,?,?)", same_rows)
    rows.clear()
    ident_rows.clear()
    same_rows.clear()


def _flush_pass_two(conn: sqlite3.Connection, updates: List[tuple], issue_rows: List[tuple]) -> None:
    if updates:
        conn.executemany("UPDATE sheets SET status=?, reviewed=?, final=?, search=?, unsure=? WHERE i=?", updates)
    if issue_rows:
        conn.executemany("INSERT OR REPLACE INTO issues(code, i) VALUES(?,?)", issue_rows)
    updates.clear()
    issue_rows.clear()


def _note_widths(final: Dict[str, Any], widths: Dict[str, int], sizers: Dict[str, Tuple[int, int]]) -> None:
    """The whole batch's longest value of each column, and per kind of status cell the sheet with the most issues: the
    screen draws them in invisible rows so columns keep their widths whichever rows are fetched (C3)."""
    for column, value in (final.get("values") or {}).items():
        length = len(str(value))
        if length > widths.get(column, -1):
            widths[column] = length
    issues = final.get("issues") or []
    reasons = not final.get("verified") and final.get("status") != "ok" and len(issues) > 0
    kind = "verified" if final.get("verified") else (f"reasons-{final.get('status')}" if reasons else f"badge-{final.get('status')}")
    size = len(issues) if reasons else 0
    best = sizers.get(kind)
    if best is None or size > best[1]:
        sizers[kind] = (final["i"], size)


# ------------------------------------------------------------------ reading and updating an index that is current

class Index:
    """An open, complete index of one batch. Not thread-safe by itself: the agent holds one lock per batch."""

    def __init__(self, output_dir: Path, conn: sqlite3.Connection) -> None:
        self.output_dir = Path(output_dir)
        self.folder = run_dir(output_dir)
        self.conn = conn
        self._batch: Optional[Batch] = None
        self._batch_mark: Any = None

    # -- state
    def meta(self, key: str, default: Any = None) -> Any:
        return _meta_get(self.conn, key, default)

    @property
    def version(self) -> int:
        return int(self.meta("version", 0) or 0)

    def batch(self) -> Batch:
        mark = (_stat(self.folder / "run.json"), _stat(self.folder / "template/template.json"), _stat(self.folder / "template/template.locked"))
        if self._batch is None or self._batch_mark != mark:
            self._batch = Batch(self.output_dir)
            self._batch_mark = mark
        return self._batch

    def check(self) -> str:
        """What the record's files say about this index: "current", "edits" (edits.json changed), "handwriting"
        (handwriting.jsonl changed), "run" (only run.json changed and not what the sheets show), or "rebuild"."""
        try:
            if self.meta("schema") != SCHEMA or not self.meta("complete"):
                return "rebuild"
            stored = self.meta("signature") or {}
        except sqlite3.DatabaseError:
            return "rebuild"
        now = record_signature(self.output_dir)
        if now == stored:
            return "current"
        for name in ("sheets.jsonl", "template/template.json", "template/template.locked"):
            if now.get(name) != stored.get(name):
                return "rebuild"
        if now.get("run.json") != stored.get("run.json"):
            summary = read_summary(self.output_dir)
            from src.generic.runstore import intelligence_on

            if intelligence_on(summary) != bool(self.meta("smart")) or summary.get("runId") != self.meta("runId"):
                return "rebuild"
        if now.get("handwriting.jsonl") != stored.get("handwriting.jsonl"):
            return "handwriting"
        if now.get("edits.json") != stored.get("edits.json"):
            return "edits"
        return "run"

    def _set_signature(self, **parts: Any) -> None:
        stored = dict(self.meta("signature") or {})
        stored.update(parts)
        _meta_set(self.conn, "signature", stored)

    def bump(self) -> int:
        version = self.version + 1
        _meta_set(self.conn, "version", version)
        return version

    # -- rows
    def base_row(self, i: int) -> Dict[str, Any]:
        found = self.conn.execute("SELECT b_off, b_len, b_hash FROM sheets WHERE i=?", (int(i),)).fetchone()
        if found is None:
            raise KeyError(i)
        row = _read_at(self.folder / "sheets.jsonl", found[0], found[1], found[2])
        if row.get("i") != int(i):
            raise Stale("sheets.jsonl changed")
        return row

    def has(self, i: int) -> bool:
        return self.conn.execute("SELECT 1 FROM sheets WHERE i=?", (int(i),)).fetchone() is not None

    def by_ref(self, ref: str) -> Optional[int]:
        """``runstore._BaseView.find``: a sheet by its ``rel`` (wins) or its ``path``."""
        found = self.conn.execute("SELECT i FROM sheets WHERE rel=? ORDER BY i LIMIT 1", (str(ref),)).fetchone()
        if found is None:
            found = self.conn.execute("SELECT i FROM sheets WHERE path=? ORDER BY i LIMIT 1", (str(ref),)).fetchone()
        return found[0] if found else None

    def refs(self, items: Sequence[int]) -> List[str]:
        """Each sheet's edits key (its `rel`, else its `path`), in the order asked."""
        found: Dict[int, str] = {}
        numbers = [int(i) for i in items]
        for start in range(0, len(numbers), 500):
            part = numbers[start:start + 500]
            for i, rel, path in self.conn.execute(f"SELECT i, rel, path FROM sheets WHERE i IN ({','.join('?' * len(part))})", part):
                found[i] = rel or path
        return [found[i] for i in numbers]

    def handwriting_row(self, path: str) -> Optional[Dict[str, Any]]:
        """The handwriting row the index found for this sheet path (read by its place, checked)."""
        found = self.conn.execute("SELECT h_off, h_len, h_hash FROM sheets WHERE path=? ORDER BY i LIMIT 1", (path,)).fetchone()
        if not found or found[0] is None:
            return None
        return _read_at(self.folder / "handwriting.jsonl", found[0], found[1], found[2])

    def handwriting_places(self, paths: Iterable[str]) -> Dict[str, Tuple[int, int, int]]:
        places = {}
        for path in set(paths):
            found = self.conn.execute("SELECT h_off, h_len, h_hash FROM sheets WHERE path=? ORDER BY i LIMIT 1", (path,)).fetchone()
            places[path] = tuple(found) if found else (None, None, None)
        return places

    def layers(self, paths: Iterable[str], edits: Optional[Dict[str, Any]] = None) -> overlay.Layers:
        batch = self.batch()
        layers = copy.copy(batch.layers)
        layers.handwriting = _IndexHandwriting(self.folder / "handwriting.jsonl", self.handwriting_places(paths))
        layers.edits = read_edits(self.output_dir) if edits is None else edits
        return layers

    def checks(self) -> _IndexChecks:
        batch = self.batch()
        return _IndexChecks(self.conn, batch.identity, batch.same, self.meta("common") or {})

    def full_sheet(self, i: int) -> Dict[str, Any]:
        """Sheet ``i`` exactly as ``load_run`` gives it (engine data included): its line, its own layers, then the
        checks across sheets as the index holds them."""
        row = self.base_row(i)
        layers = self.layers([str(row.get("path", ""))])
        return self.checks().apply(overlay.overlay_sheet(row, layers))

    def final(self, i: int) -> Dict[str, Any]:
        found = self.conn.execute("SELECT final FROM sheets WHERE i=?", (int(i),)).fetchone()
        if found is None:
            raise KeyError(i)
        return _unpack(found[0])

    def base_values(self, i: int) -> Tuple[Dict[str, Any], str, Dict[str, Any]]:
        """``runstore._BaseView``'s view of a sheet: its row, its edits key, its engine + handwriting values."""
        row = self.base_row(i)
        values = dict(row.get("values") or {})
        written = self.layers([str(row.get("path", ""))]).handwriting.get(str(row.get("path", "")))
        from src.generic.runstore import _merge_handwriting

        _merge_handwriting(values, written)
        return row, (row.get("rel") or row.get("path")), values

    # -- filters
    def _where(self, status: str = "", issue: str = "", q: str = "") -> Tuple[str, List[Any]]:
        clauses: List[str] = []
        args: List[Any] = []
        wanted_status = [item for item in str(status or "").split(",") if item]
        wanted_issue = [item for item in str(issue or "").split(",") if item]
        needle = str(q or "").strip().lower()
        if wanted_status:
            clauses.append(f"status IN ({','.join('?' * len(wanted_status))})")
            args.extend(wanted_status)
        if wanted_issue:
            part = f"EXISTS (SELECT 1 FROM issues WHERE issues.i=sheets.i AND code IN ({','.join('?' * len(wanted_issue))}))"
            args.extend(wanted_issue)
            if "edited" in wanted_issue:
                part = f"({part} OR reviewed=1)"
            clauses.append(part)
        if needle:
            clauses.append("instr(search, ?) > 0")
            args.append(needle)
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", args

    def count(self, status: str = "", issue: str = "", q: str = "") -> int:
        where, args = self._where(status, issue, q)
        return self.conn.execute(f"SELECT count(*) FROM sheets{where}", args).fetchone()[0]

    def page(self, status: str = "", issue: str = "", q: str = "", offset: int = 0, limit: int = 200) -> List[Dict[str, Any]]:
        where, args = self._where(status, issue, q)
        rows = self.conn.execute(f"SELECT final FROM sheets{where} ORDER BY i LIMIT ? OFFSET ?", args + [int(limit), int(offset)]).fetchall()
        return [_unpack(row[0]) for row in rows]

    def ids(self, status: str = "", issue: str = "", q: str = "", offset: int = 0, limit: int = -1) -> List[int]:
        where, args = self._where(status, issue, q)
        return [row[0] for row in self.conn.execute(f"SELECT i FROM sheets{where} ORDER BY i LIMIT ? OFFSET ?", args + [int(limit), int(offset)])]

    def files(self, items: Sequence[int]) -> List[str]:
        out = []
        for i in items:
            found = self.conn.execute("SELECT file FROM sheets WHERE i=?", (int(i),)).fetchone()
            out.append((found[0] or "") if found else "")
        return out

    def position(self, i: int, status: str = "", issue: str = "", q: str = "") -> int:
        """Where sheet ``i`` is in the list (0-based), or -1 when it is not in it."""
        where, args = self._where(status, issue, q)
        joined = (where + " AND " if where else " WHERE ")
        if not self.conn.execute(f"SELECT 1 FROM sheets{joined}i=?", args + [int(i)]).fetchone():
            return -1
        return self.conn.execute(f"SELECT count(*) FROM sheets{joined}i<?", args + [int(i)]).fetchone()[0]

    def matching(self, items: Sequence[int], status: str = "", issue: str = "", q: str = "") -> List[int]:
        """Those of ``items`` still in the list."""
        where, args = self._where(status, issue, q)
        joined = (where + " AND " if where else " WHERE ")
        keep = []
        for start in range(0, len(items), 500):
            part = [int(item) for item in items[start:start + 500]]
            found = {row[0] for row in self.conn.execute(f"SELECT i FROM sheets{joined}i IN ({','.join('?' * len(part))})", args + part)}
            keep.extend(item for item in part if item in found)
        return keep

    def stats(self) -> Dict[str, Any]:
        """``api.status_stats`` over every sheet."""
        status_counts = {"ok": 0, "review": 0, "error": 0}
        for status, count in self.conn.execute("SELECT status, count(*) FROM sheets GROUP BY status"):
            status_counts[status] = status_counts.get(status, 0) + count
        issue_counts = {code: count for code, count in self.conn.execute("SELECT code, count(*) FROM issues GROUP BY code")}
        reviewed = self.conn.execute("SELECT coalesce(sum(reviewed), 0) FROM sheets").fetchone()[0]
        return {"statusCounts": status_counts, "issueCounts": issue_counts, "reviewedCount": int(reviewed)}

    def any_sheet(self, test: Callable[[Dict[str, Any]], Any]) -> bool:
        """Whether ``test`` holds for some sheet as Results shows it (streamed from the index, stopping at the first)."""
        last = -1
        while True:
            rows = self.conn.execute("SELECT i, final FROM sheets WHERE i>? ORDER BY i LIMIT 2000", (last,)).fetchall()
            if not rows:
                return False
            for _i, blob in rows:
                if test(_unpack(blob)):
                    return True
            last = rows[-1][0]

    def statuses(self) -> Iterator[Dict[str, str]]:
        for (status,) in self.conn.execute("SELECT status FROM sheets ORDER BY i"):
            yield {"status": status}

    def unsure(self) -> Tuple[int, int]:
        boxes, sheets = self.conn.execute("SELECT coalesce(sum(unsure), 0), coalesce(sum(unsure > 0), 0) FROM sheets").fetchone()
        return int(boxes), int(sheets)

    def total(self) -> int:
        return self.conn.execute("SELECT count(*) FROM sheets").fetchone()[0]

    def handwriting_rows(self) -> Iterator[Tuple[str, str, Optional[int], Optional[int]]]:
        """``(path, engine status, row present, row failed)`` of each sheet, for ``handwriting_progress``."""
        for path, base_status, h_off, h_err in self.conn.execute("SELECT path, base_status, h_off, h_err FROM sheets ORDER BY i"):
            yield path, base_status, h_off, h_err

    # -- updates
    def refresh(self, changed: Iterable[int], edits: Optional[Dict[str, Any]] = None, progress: Optional[Progress] = None,
                handwriting: Optional[Dict[int, Tuple[Optional[int], Optional[int], Optional[int], Optional[int]]]] = None,
                rows: Optional[Dict[int, Dict[str, Any]]] = None) -> int:
        """Recompute the sheets in ``changed`` (their record line, handwriting row or correction changed) and every sheet
        whose checks across sheets they can change (the duplicate groups they leave and join; every sheet of a "same"
        column whose common value moved). ``handwriting``: new handwriting places by sheet. One transaction; returns
        the new version."""
        changed = sorted({int(i) for i in changed})
        batch = self.batch()
        edits = read_edits(self.output_dir) if edits is None else edits
        conn = self.conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            if handwriting:
                conn.executemany("UPDATE sheets SET h_off=?, h_len=?, h_hash=?, h_err=? WHERE i=?",
                                 [(*place, i) for i, place in handwriting.items()])
            old_common = dict(self.meta("common") or {})
            touched_groups: Set[Tuple[str, str]] = set()
            new_pre: Dict[int, Dict[str, Any]] = {}
            rows_by_i: Dict[int, Dict[str, Any]] = {}
            for i in changed:
                rows_by_i[i] = (rows or {}).get(i) or self.base_row(i)
            layers = self.layers([str(row.get("path", "")) for row in rows_by_i.values()], edits)
            done = 0
            for i in changed:
                row = rows_by_i[i]
                key = row.get("rel") or row.get("path")
                pre = overlay.overlay_sheet(row, layers)
                new_pre[i] = pre
                for col, value in conn.execute("SELECT col, value FROM ident WHERE i=?", (i,)):
                    touched_groups.add((col, value))
                conn.execute("DELETE FROM ident WHERE i=?", (i,))
                conn.execute("DELETE FROM same WHERE i=?", (i,))
                ident, tally = _observed(pre, batch.identity, batch.same)
                for col, value, _i, _file in ident:
                    touched_groups.add((col, value))
                conn.executemany("INSERT OR REPLACE INTO ident(col, value, i, file) VALUES(?,?,?,?)", ident)
                conn.executemany("INSERT OR REPLACE INTO same(col, value, i) VALUES(?,?,?)", tally)
                conn.execute("UPDATE sheets SET pre=?, ed_hash=? WHERE i=?", (_pack(compact(pre)), _entry_hash(edits.get(key)), i))
                done += 1
                if progress and done % 500 == 0:
                    progress(done, len(changed) * 2)
            common = _commons(conn, batch.same)
            affected: Set[int] = set(changed)
            for col, value in touched_groups:
                affected.update(row[0] for row in conn.execute("SELECT i FROM ident WHERE col=? AND value=?", (col, value)))
            for column in batch.same:
                if common.get(column) != old_common.get(column):
                    affected.update(row[0] for row in conn.execute("SELECT i FROM same WHERE col=?", (column,)))
            _meta_set(conn, "common", common)
            checks = _IndexChecks(conn, batch.identity, batch.same, common)
            widths = dict(self.meta("widths") or {})
            sizers = dict(self.meta("sizers") or {})
            done = 0
            ordered = sorted(affected)
            for start in range(0, len(ordered), 500):
                part = ordered[start:start + 500]
                stored = {}
                missing = [i for i in part if i not in new_pre]
                if missing:
                    for i, blob in conn.execute(f"SELECT i, pre FROM sheets WHERE i IN ({','.join('?' * len(missing))})", missing):
                        stored[i] = _unpack(blob)
                for i in part:
                    pre = new_pre.get(i) or stored.get(i)
                    if pre is None:
                        continue
                    final = checks.apply(pre)  # pre: unpacked or just made, used once
                    status, reviewed, packed, search, unsure, codes = batch.finalize(final)
                    conn.execute("UPDATE sheets SET status=?, reviewed=?, final=?, search=?, unsure=? WHERE i=?", (status, reviewed, packed, search, unsure, i))
                    conn.execute("DELETE FROM issues WHERE i=?", (i,))
                    conn.executemany("INSERT OR REPLACE INTO issues(code, i) VALUES(?,?)", [(code, i) for code in codes])
                    _note_widths(final, widths, sizers)
                    done += 1
                if progress:
                    progress(len(changed) + done * len(changed) // max(1, len(ordered)), len(changed) * 2)
            _meta_set(conn, "widths", widths)
            _meta_set(conn, "sizers", sizers)
            version = self.version + 1
            _meta_set(conn, "version", version)
            conn.execute("COMMIT")
            return version
        except BaseException:
            conn.execute("ROLLBACK")
            raise

    def fold_in_edits(self, progress: Optional[Progress] = None) -> int:
        """``edits.json`` changed outside this index's own updates: the sheets whose entry changed are recomputed."""
        stat = _stat(self.folder / "edits.json")
        edits = read_edits(self.output_dir)
        changed = [i for i, key, stored in self.conn.execute("SELECT i, key, ed_hash FROM sheets") if _entry_hash(edits.get(key)) != (stored or 0)]
        version = self.refresh(changed, edits, progress) if changed else self.version
        self.conn.execute("BEGIN IMMEDIATE")
        self._set_signature(**{"edits.json": stat})
        self.conn.execute("COMMIT")
        return version

    def fold_in_handwriting(self, progress: Optional[Progress] = None) -> int:
        """``handwriting.jsonl`` was written again (a reading from Results, a Google batch part, the finish keeping the
        run's reading): each sheet's row found again as ``load_run`` finds it; the sheets whose row changed are
        recomputed."""
        stat = _stat(self.folder / "handwriting.jsonl")
        handwriting = OffsetHandwriting(self.folder / "handwriting.jsonl", keep_rows=False)
        sheets = self.conn.execute("SELECT i, path, h_off, h_len, h_hash, h_err FROM sheets").fetchall()
        handwriting.bind({row[1] for row in sheets})
        moved: Dict[int, Tuple[Optional[int], Optional[int], Optional[int], Optional[int]]] = {}
        changed: List[int] = []
        for i, path, h_off, h_len, h_hash, h_err in sheets:
            place = handwriting.place(path)
            new = (place[0], place[1], place[2], 1 if place[3] else 0) if place else (None, None, None, None)
            if new != (h_off, h_len, h_hash, h_err):
                moved[i] = new
                if (place[2] if place else None) != h_hash:
                    changed.append(i)
        self.conn.execute("BEGIN IMMEDIATE")
        if moved and not changed:
            self.conn.executemany("UPDATE sheets SET h_off=?, h_len=?, h_hash=?, h_err=? WHERE i=?", [(*place, i) for i, place in moved.items()])
        _meta_set(self.conn, "hwRows", len(handwriting.exact))
        _meta_set(self.conn, "hwFallback", handwriting.fallback)
        self.conn.execute("COMMIT")
        version = self.refresh(changed, None, progress, handwriting=moved) if changed else self.version
        self.conn.execute("BEGIN IMMEDIATE")
        self._set_signature(**{"handwriting.jsonl": stat})
        self.conn.execute("COMMIT")
        return version

    def note_run_json(self) -> None:
        """run.json changed in a way the sheets do not show (a name, the column order, the handwriting record)."""
        self.conn.execute("BEGIN IMMEDIATE")
        self._set_signature(**{"run.json": _stat(self.folder / "run.json")})
        self.bump()
        self.conn.execute("COMMIT")


# ------------------------------------------------------------------ corrections through the index

class IndexBase:
    """``runstore._BaseView`` answered from the index: a sheet by its ``rel`` (last wins) or ``path`` (first wins), its
    engine and handwriting values; one record line read, never the whole record."""

    def __init__(self, index: "Index") -> None:
        self.index = index
        self.found: Dict[str, int] = {}  # edits key -> sheet
        self.rows: Dict[int, Dict[str, Any]] = {}  # sheet -> its record line, read once

    def find(self, ref: object) -> Optional[Dict[str, Any]]:
        conn = self.index.conn
        hit = conn.execute("SELECT i FROM sheets WHERE rel=? ORDER BY i DESC LIMIT 1", (str(ref),)).fetchone()
        if hit is None:
            hit = conn.execute("SELECT i FROM sheets WHERE path=? ORDER BY i LIMIT 1", (str(ref),)).fetchone()
        if hit is None:
            return None
        row = self.rows.get(hit[0])
        if row is None:
            row = self.rows[hit[0]] = self.index.base_row(hit[0])
        self.found[row.get("rel") or row.get("path")] = hit[0]
        return row

    def values(self, row: Dict[str, Any]) -> Dict[str, Any]:
        from src.generic.runstore import _merge_handwriting

        values = dict(row.get("values") or {})
        _merge_handwriting(values, self.index.handwriting_row(str(row.get("path", ""))))
        return values


def _changed_sheets(base: IndexBase, keys: Iterable[str]) -> List[int]:
    return sorted({base.found[key] for key in keys if key in base.found})


def edit(index: "Index", i: int, values: Optional[Dict[str, Any]] = None, verified: Optional[bool] = None) -> Dict[str, Any]:
    """One sheet's correction (``runstore.save_edit``: the same edits.json entry and audit line), then the index updated
    for that sheet and the sheets whose duplicate or "same" checks it changes."""
    from src.generic import runstore

    base = IndexBase(index)
    ref = index.refs([i])[0]
    result = runstore.save_edit_and_reload(index.output_dir, ref, values=values, verified=verified, base=base, reload=False)
    if result["changed"]:
        index.refresh([i], result["edits"], rows=base.rows)
    _note_edits(index, result)
    return {"changed": result["changed"], "sheet": index.final(i)}


def bulk(index: "Index", items: Sequence[int], action: str, values: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    from src.generic import runstore

    base = IndexBase(index)
    result = runstore.bulk_edit(index.output_dir, index.refs(items), action, values or None, base=base, reload=False)
    if result["changed"]:
        index.refresh(_changed_sheets(base, result["keys"]), result["edits"], rows=base.rows)
    _note_edits(index, result)
    return result


def undo(index: "Index", record: Dict[str, Any]) -> Dict[str, Any]:
    from src.generic import runstore

    base = IndexBase(index)
    result = runstore.undo_bulk_edit(index.output_dir, record, base=base, reload=False)
    if result["changed"]:
        index.refresh(_changed_sheets(base, result["keys"]), result["edits"], rows=base.rows)
    _note_edits(index, result)
    return result


def _note_edits(index: "Index", result: Dict[str, Any]) -> None:
    """The index matches edits.json as this correction wrote it. When the file was not as the index knew it before the
    correction (another PC or process wrote it meanwhile), every sheet whose entry changed is folded in; a write by
    someone else after this one is folded in when it is seen."""
    stored = (index.meta("signature") or {}).get("edits.json")
    found = result.get("editsStatBefore")
    if found is not None and stored != list(found):
        index.fold_in_edits()
        return
    stat = result.get("editsStat")
    index.conn.execute("BEGIN IMMEDIATE")
    index._set_signature(**{"edits.json": list(stat) if stat else None})
    index.conn.execute("COMMIT")


# ------------------------------------------------------------------ answers shaped as Results asks

def sheet_public(sheet: Dict[str, Any], columns: Optional[List[str]] = None) -> Dict[str, Any]:
    """A sheet in every list answer (was ``api.sheet_public``)."""
    values = sheet.get("values") or {}
    return {
        "i": sheet["i"],
        "file": sheet.get("file"),
        "rel": sheet.get("rel"),
        "folder": sheet.get("folder"),
        "status": sheet.get("status"),
        "issues": sheet.get("issues", []),
        "edited": sheet.get("edited", []),
        "verified": sheet.get("verified", False),
        "values": values if columns is None else {column: values.get(column, "") for column in columns},
        # Printed details not checked on this sheet: its Correction is blank (export.correction). Always sent, so a
        # sheet read later (handwriting read on Results) loses it on screen.
        "printedUnchecked": bool(sheet.get("printedUnchecked")),
    }


def summary_of(index: "Index") -> Dict[str, Any]:
    """The summary ``load_run`` gives: run.json with the template's answer, handwriting and printed columns."""
    return dict(index.batch().summary)


def _jsonl_stream(path: Path) -> Iterator[Dict[str, Any]]:
    """`runstore._read_jsonl(path, errors="ignore")` a row at a time."""
    if not path.is_file():
        return
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def handwriting_progress(index: "Index") -> Dict[str, Any]:
    """``runstore.handwriting_progress`` from the index: each sheet's engine status and whether its handwriting row is
    there and failed, plus the checkpoint of a reading that stopped part-way (read whole: it changes while a reading
    runs, and only then)."""
    from src.generic.runstore import HANDWRITING_CHECKPOINT, _Handwriting, _read_jsonl

    rows = list(index.handwriting_rows())
    checkpoint = index.folder / HANDWRITING_CHECKPOINT
    # Each attempt kept as its failed flag only (the last attempt at a path wins), not as the whole row.
    from src.generic.handwriting import checkpoint_attempts

    # A row a later line revoked (the graphics card caught wrong, ADR-059) is not an attempt: its sheet is still to read.
    flags = checkpoint_attempts(checkpoint, lambda row: "x" if str(row.get("error") or "").strip() else "")
    attempts = _Handwriting([{"path": written, "error": flag} for written, flag in flags.items()]).bind({row[0] for row in rows}) if checkpoint.is_file() else None
    done = failed = missing = unsaved = 0
    for path, base_status, h_off, h_err in rows:
        if base_status == "error":
            continue
        written_present = h_off is not None
        attempt = attempts.get(path) if attempts is not None else None
        if attempt is not None:
            attempt_failed = bool(str(attempt.get("error") or "").strip())
        elif written_present:
            attempt_failed = bool(h_err)
        else:
            missing += 1
            continue
        if attempt_failed:
            failed += 1
        else:
            done += 1
            if not written_present or h_err:
                unsaved += 1
    rows_count = int(index.meta("hwRows", 0) or 0)
    updated = None
    if rows_count:
        try:
            updated = (index.folder / "handwriting.jsonl").stat().st_mtime
        except OSError:
            pass
    return {"sheets": rows_count, "done": done, "failed": failed, "missing": missing, "unsaved": unsaved, "updated": updated}

# ------------------------------------------------------------------ the sheets for Evaluate's previews

class IndexSheets:
    """The batch's sheets as Evaluate's checked-sheet previews use them (``checked_sheets.render_student`` /
    ``header_preview``), without the batch held in memory: by position, the whole sheet as ``load_run`` gives it (read
    from its record line); iterated, each sheet's file, place, values, status, issues and alignment (``M``) from the
    index. A scan moved after the run (ADR-057) carries ``scanAt``, as ``checked_sheets.located_sheets`` adds it."""

    located = True  # checked_sheets.located_sheets: the scans' new places are already on the sheets

    def __init__(self, index: "Index") -> None:
        from src.generic.sheet_files import locations

        self.index = index
        self.count = index.total()
        self._where = locations(index.output_dir)
        self._moved = self._where.has_moves()

    def _located(self, sheet: Dict[str, Any]) -> Dict[str, Any]:
        if self._moved and not sheet.get("scanAt"):
            target = self._where.moved_to(sheet)
            if target is not None:
                sheet["scanAt"] = str(target)
        return sheet

    def __len__(self) -> int:
        return self.count

    def __getitem__(self, position):
        if isinstance(position, slice):
            return [self[k] for k in range(*position.indices(self.count))]
        position = int(position)
        if position < 0:
            position += self.count
        if not 0 <= position < self.count:
            raise IndexError(position)
        found = self.index.conn.execute("SELECT i FROM sheets ORDER BY i LIMIT 1 OFFSET ?", (position,)).fetchone()
        return self._located(self.index.full_sheet(found[0]))

    def __iter__(self) -> Iterator[Dict[str, Any]]:
        last = -1
        while True:
            rows = self.index.conn.execute("SELECT i, final, m FROM sheets WHERE i>? ORDER BY i LIMIT 2000", (last,)).fetchall()
            if not rows:
                return
            for i, blob, matrix in rows:
                sheet = _unpack(blob)
                if matrix is not None:
                    sheet["M"] = json.loads(matrix)
                yield self._located(sheet)
            last = rows[-1][0]
