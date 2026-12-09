"""The Results index: a batch's sheets as Results shows them, kept on this computer's disk (ADR-056, stage 2).

``runstore.load_run`` builds every sheet of a batch in memory (3.3 GB and 13-14 s for 1,09,080 sheets) and Results used
to do that for every request after a change. This index holds what Results asks for, one row a sheet, in a SQLite file:

- each sheet's place in its record (``sheets.jsonl``: byte offset, length and a hash of the line; the same for its
  ``handwriting.jsonl`` row), so the sheet viewer reads one line and checks it is the line it expects;
- the sheet with its own layers before the corrections (``overlay.overlay_base``: reading shown, handwriting, form
  checks), so a correction or a bulk action recomputes a sheet without reading its record line
  (``overlay.apply_edits``), and the sheet as Results shows it after the checks across sheets (``overlay.BatchChecks``:
  a value read on two sheets, "Same on every sheet"), which the result files are written with too; the final status,
  issue codes, values, a search string and the number of unsure handwriting boxes;
- the duplicate groups and the "same" tallies, so a correction updates only the sheets it can change.

It is derived data and never the only copy of anything: ``sheets.jsonl``, ``handwriting.jsonl``, ``edits.json``,
``run.json`` and the template copy stay the record. The index is rebuilt from them whenever it is missing, damaged,
from an older schema, or the record changed under it (a batch processed again, the Intelligence switch, the template);
a new ``handwriting.jsonl`` or ``edits.json`` (another tab, another PC, a crash between a write and the update) is
folded in for the sheets whose rows changed. ``edits.json`` is known by its time and size and by a digest of its bytes,
checked now and then, so a file another PC rewrote with the same size within the drive's clock is still seen. Every
answer is equal to the old ``load_run`` path's (tests keep that path as the oracle).

It lives on this computer (``<local data>/results-index/<hash>.<stamp>.sqlite``), not in the batch folder: SQLite's
locking is not safe on network shares, a USB drive can go mid-write, two PCs may open one batch, and a batch folder must
stay as its record left it. The file is named by a hash of the batch's folder (no name or path in it).
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import time
import zlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from src.generic import overlay
from src.generic.runstore import SAME_MIN_SHEETS, path_key, read_edits, read_edits_digest, read_summary, run_dir
from src.generic.patient_io import open_patiently, read_bytes_patiently

SCHEMA = 5
INDEX_FOLDER = "results-index"
KEEP_BYTES = 3 * 1024 ** 3  # index files kept on this computer (leftovers included), the oldest let go first
CHUNK = 2000  # rows written (and record lines read) at a time
PART = 500  # sheet numbers in one SQL list
SYNC_LIMIT = 2000  # a correction or bulk action changing more sheets than this updates the list in the background
CONTENT_CHECK_S = 60.0  # edits.json's bytes are compared with their digest at most this often (and on the first use)
LAYER_FILES = ("sheets.jsonl", "handwriting.jsonl", "edits.json", "run.json", "template/template.json", "template/template.locked")

Progress = Callable[[int, int], None]


class Stale(Exception):
    """The record changed under the index (a line read by its offset is not the line expected): rebuild or refresh."""


class Cancelled(Exception):
    """A build was asked to stop (the screen that waited for it was left)."""


class RecordUnreadable(Exception):
    """The batch's record could not be read (its drive or network folder is not there): not this computer's disk."""


class ListChanged(Exception):
    """A request named the list it was resolved against (its version) and the list is no longer that one."""


class Saved(Exception):
    """A correction or bulk action IS in edits.json, but the index could not be updated with it (``cause``): the
    caller reports it saved and the index is folded in or built again."""

    def __init__(self, result: Dict[str, Any], cause: BaseException) -> None:
        super().__init__(str(cause))
        self.result = result
        self.cause = cause


def db_error_kind(exc: BaseException) -> str:
    """What a SQLite error says: "busy" (another connection holds the file a moment), "disk" (this computer's disk is
    full, read-only or failing), or "damaged" (the file is not a sound index: built again)."""
    text = str(exc).lower()
    if "locked" in text or "busy" in text:
        return "busy"
    if any(word in text for word in ("full", "readonly", "read-only", "i/o error", "unable to open", "out of memory", "no space")):
        return "disk"
    return "damaged"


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


SIDE_FILES = ("-journal", "-wal", "-shm")  # what SQLite keeps beside an index file


def index_files(path: Path) -> List[Path]:
    """An index file and the files SQLite keeps beside it."""
    return [path] + [path.with_name(path.name + suffix) for suffix in SIDE_FILES]


def _unlink(path: Path) -> bool:
    try:
        path.unlink()
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def drop_index(output_dir: Path, root: Optional[Path] = None) -> None:
    """A batch forgotten or processed again: its index files go (it is rebuilt when the batch is opened)."""
    root = root or index_root()
    key = batch_key(output_dir)
    try:
        found = list(root.glob(f"{key}*"))
    except OSError:
        return
    for path in found:
        _unlink(path)


def _leftover(path: Path, keep: Set[str]) -> bool:
    """A half-built file (``.building``) or a journal / WAL file whose index is gone, that nobody in this process uses."""
    if os.path.normcase(str(path)) in keep:
        return False
    if path.name.endswith(".building"):
        return True
    for suffix in SIDE_FILES:
        if path.name.endswith(suffix):
            return not path.with_name(path.name[: -len(suffix)]).exists()
    return False


def prune(root: Optional[Path] = None, keep_bytes: int = KEEP_BYTES, keep: Iterable[Path] = ()) -> None:
    """Leftovers first (half-built files, journals of indexes that are gone), then index files past ``keep_bytes`` in
    all, the least recently used first (never one in ``keep``). Every file of the folder counts against the cap. A file
    another program holds open is not removed (Windows refuses), and an index goes with its journal."""
    root = root or index_root()
    held = {os.path.normcase(str(item)) for path in keep for item in index_files(Path(path))}
    try:
        files = [(path, path.stat()) for path in root.iterdir() if path.is_file()]
    except OSError:
        return
    alive = []
    for path, stat in files:
        if _leftover(path, held) and _unlink(path):
            continue
        alive.append((path, stat))
    total = sum(stat.st_size for _path, stat in alive)
    for path, stat in sorted(alive, key=lambda item: item[1].st_mtime):
        if total <= keep_bytes:
            break
        if not path.name.endswith(".sqlite") or os.path.normcase(str(path)) in held:
            continue
        sides = index_files(path)[1:]
        size = stat.st_size + sum(side.stat().st_size for side in sides if side.exists())
        if _unlink(path):
            for side in sides:
                _unlink(side)
            total -= size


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


COARSE_CLOCK_NS = 10_000_000  # a file time that is a whole number of 10 ms: a drive whose clock could hide a rewrite


def coarse_clock(stat: Optional[Sequence[int]]) -> bool:
    """Whether a file's time looks like one from a drive with a coarse clock (FAT32: 2 s, exFAT: 10 ms, some NAS), on
    which a file rewritten with the same size within that time keeps its time and size. NTFS keeps 100 ns: there a
    rewrite always shows in the time."""
    return bool(stat) and stat[0] % COARSE_CLOCK_NS == 0


def file_digest(path: Path) -> int:
    """A digest of a file's bytes (0: no file), the one ``OffsetHandwriting`` takes while it reads the file."""
    hasher = hashlib.blake2b(digest_size=8)
    try:
        with open_patiently(path) as handle:  # an instant it is replaced is waited out, never "changed" nor an error
            for block in iter(lambda: handle.read(1 << 20), b""):
                hasher.update(block)
    except FileNotFoundError:
        return 0
    return int.from_bytes(hasher.digest(), "little", signed=True)


def edits_file_digest(output_dir: Path) -> int:
    """The digest of edits.json's bytes as they are now (0: no file)."""
    from src.generic.runstore import edits_bytes_digest

    try:
        return edits_bytes_digest(read_bytes_patiently(run_dir(output_dir) / "edits.json"))
    except FileNotFoundError:
        return 0


def _parts(items: Sequence[int], size: int = PART) -> Iterator[List[int]]:
    for start in range(0, len(items), size):
        yield [int(item) for item in items[start:start + size]]


def _marks(count: int) -> str:
    return ",".join("?" * count)


def _lines_with_offsets(path: Path, errors: str = "strict", hasher: Any = None) -> Iterator[Tuple[int, int, int, Dict[str, Any], bytes]]:
    """``(offset, length, hash, row, raw)`` of every JSON line, as ``runstore._read_jsonl`` reads them (blank and broken
    lines skipped). ``hasher``: given every byte of the file as it is read."""
    if not path.is_file():
        return
    offset = 0
    with open_patiently(path) as handle:
        for raw in handle:
            if hasher is not None:
                hasher.update(raw)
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
        # An instant the file is replaced is waited out: a line not read is never taken for a record that changed
        # (that answer has the whole list built again).
        with open_patiently(path) as handle:
            handle.seek(offset)
            raw = handle.read(length)
    except OSError as exc:
        raise Stale(f"{path.name} could not be read: {exc}") from None
    if len(raw) != length or _hash(raw) != expected:
        raise Stale(f"{path.name} changed")
    return json.loads(raw.decode("utf-8").strip())


def _read_many(path: Path, places: Dict[Any, Tuple[int, int, int]], parse: bool = True) -> Dict[Any, Any]:
    """Several lines by their places, with ONE short opening of the file (in file order), each checked like
    ``_read_at`` (``parse`` False: the lines' bytes). The file is never held open longer than this read: a writer
    replacing it is never refused."""
    out: Dict[Any, Any] = {}
    if not places:
        return out
    try:
        with open_patiently(path) as handle:
            for key, (offset, length, expected) in sorted(places.items(), key=lambda item: item[1][0]):
                handle.seek(offset)
                raw = handle.read(length)
                if len(raw) != length or _hash(raw) != expected:
                    raise Stale(f"{path.name} changed")
                out[key] = json.loads(raw.decode("utf-8").strip()) if parse else raw
    except OSError as exc:
        raise Stale(f"{path.name} could not be read: {exc}") from None
    return out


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


def compact_base(base: Dict[str, Any]) -> Dict[str, Any]:
    """``compact`` of ``overlay.overlay_base`` (no corrections yet), with its mark for ``overlay.apply_edits``."""
    out = compact(base)
    if base.get(overlay.IMAGE_CHANGED):
        out[overlay.IMAGE_CHANGED] = True
    return out


def _extra(row: Dict[str, Any]) -> Optional[str]:
    """What Evaluate's checked sheets need of a record line besides the list's values (``checked_sheets.build_spec``)."""
    found = {key: row[key] for key in ("raw", "size") if key in row}
    return json.dumps(found, ensure_ascii=False) if found else None


# ------------------------------------------------------------------ handwriting rows by offset

class OffsetHandwriting:
    """``overlay.HandwritingRows`` with each row's place in ``handwriting.jsonl``: the same rows found for the same
    paths (the exact path; the resolved one only when some row is matched by no sheet's exact path). Only the places
    are kept; rows are read by their place (``prefetch`` reads those of a chunk of sheets with one opening of the file),
    so a batch whose every sheet has a handwriting row is never held whole."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.exact: Dict[str, Tuple[int, int, int, bool]] = {}
        hasher = hashlib.blake2b(digest_size=8)
        for offset, length, digest, row, _raw in _lines_with_offsets(path, hasher=hasher):
            self.exact[str(row.get("path", ""))] = (offset, length, digest, bool(str(row.get("error") or "").strip()))
        # The digest of the file's bytes as read (``file_digest``): a rewrite a coarse clock hides is still seen.
        self.digest = int.from_bytes(hasher.digest(), "little", signed=True) if path.is_file() else 0
        self.fallback = False
        self._resolved: Optional[Dict[str, Tuple[int, int, int, bool]]] = None
        self._cache: Dict[Tuple[int, int, int], bytes] = {}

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

    def prefetch(self, paths: Iterable[str]) -> None:
        """Read the rows of these sheet paths now (one opening of the file); ``get`` answers from them."""
        places = {}
        for path in paths:
            found = self.place(path)
            if found is not None:
                places[found[:3]] = found[:3]
        self._cache = {}
        self._cache = _read_many(self.path, places, parse=False)  # bytes: a chunk of big rows stays small

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        found = self.place(path)
        if found is None:
            return None
        raw = self._cache.get(found[:3])
        if raw is not None:
            return json.loads(raw.decode("utf-8").strip())
        return _read_at(self.path, found[0], found[1], found[2])


class _IndexHandwriting:
    """A sheet's handwriting row, from the place the index keeps for it (checked when read)."""

    def __init__(self, path: Path, places: Dict[str, Tuple[int, int, int]], rows: Optional[Dict[str, Dict[str, Any]]] = None) -> None:
        self.path = path
        self.places = places
        self.rows = rows or {}

    def get(self, path: str) -> Optional[Dict[str, Any]]:
        if path in self.rows:
            return copy.deepcopy(self.rows[path])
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
    ed_hash INTEGER, status TEXT, reviewed INTEGER, final BLOB, search TEXT, unsure INTEGER, m TEXT, x TEXT);
CREATE TABLE bases(i INTEGER PRIMARY KEY, key TEXT, base BLOB);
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
CREATE INDEX sheets_reviewed ON sheets(reviewed);
CREATE INDEX sheets_unsure ON sheets(unsure);
CREATE INDEX sheets_hw ON sheets(i, path, base_status, h_off, h_err);
"""


def connect(path: Any) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False, isolation_level=None)
    if str(path) != ":memory:":
        # WAL: a reader is never blocked by an update in the background (a correction is written beside a reading being
        # folded in, from the list as last committed); the WAL file is cut back after a big update.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA journal_size_limit=67108864")
    conn.execute("PRAGMA synchronous=FULL")  # an update is on the disk when it is committed (a power cut keeps it whole)
    conn.execute("PRAGMA cache_size=-16000")
    return conn


def _meta_get(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def _meta_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", (key, json.dumps(value)))


def _rollback(conn: sqlite3.Connection) -> None:
    """Undo a transaction that failed, if SQLite has not already (it ends one by itself on a full disk): never an error
    of its own over the real one."""
    if conn.in_transaction:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass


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
        except OSError as exc:
            if not isinstance(exc, FileNotFoundError):
                raise  # not readable just now: never kept for this record as a template without its page
            self.document = {}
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


def _sheet_key(row: Dict[str, Any]) -> str:
    return row.get("rel") or row.get("path")


def build(output_dir: Path, target: Any, progress: Optional[Progress] = None, stop: Optional[Callable[[], bool]] = None) -> Dict[str, Any]:
    """Build the index of a batch into ``target`` (a new file, or a ":memory:" connection), in two passes: each sheet
    with its own layers (``sheets.jsonl`` read once; handwriting rows read a chunk at a time by their places), then the
    checks across sheets from what was written. Returns the meta it recorded. Raises ``Cancelled`` when ``stop()``
    answers True (the file is then incomplete and must be deleted by the caller) and ``RecordUnreadable`` when the
    record cannot be read. Memory: the handwriting rows' places and the batch's sheet paths, never its rows."""
    output_dir = Path(output_dir)
    try:
        return _build(output_dir, target, progress, stop)
    except OSError as exc:  # SQLite never raises OSError: this is the record (a share that dropped, a USB drive gone)
        raise RecordUnreadable(f"{exc}") from exc


def _build(output_dir: Path, target: Any, progress: Optional[Progress], stop: Optional[Callable[[], bool]]) -> Dict[str, Any]:
    folder = run_dir(output_dir)
    signature = record_signature(output_dir)
    batch = Batch(output_dir)
    edits, digest = read_edits_digest(output_dir)
    handwriting = OffsetHandwriting(folder / "handwriting.jsonl")
    layers = overlay.Layers(output_dir, handwriting=handwriting, edits=edits)
    summary = read_summary(output_dir)
    total_known = int((summary.get("counts") or {}).get("total") or 0)
    conn = target if isinstance(target, sqlite3.Connection) else connect(target)
    if not isinstance(target, sqlite3.Connection):
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")  # the caller makes the finished file durable before it is used
    try:
        conn.executescript(_SCHEMA_SQL)
        sheets_path = folder / "sheets.jsonl"
        for attempt in (0, 1):
            conn.execute("BEGIN")
            conn.execute("DELETE FROM sheets")
            conn.execute("DELETE FROM bases")
            conn.execute("DELETE FROM ident")
            conn.execute("DELETE FROM same")
            checks = overlay.BatchChecks(layers)
            paths: Set[str] = set()
            count = 0
            pending: List[Tuple[int, int, int, Dict[str, Any]]] = []

            def flush() -> None:
                handwriting.prefetch(str(row.get("path", "")) for _o, _l, _d, row in pending)
                rows, base_rows, ident_rows, same_rows = [], [], [], []
                for offset, length, line_digest, row in pending:
                    path = str(row.get("path", ""))
                    base = overlay.overlay_base(row, layers)
                    packed = _pack(compact_base(base))  # before apply_edits changes the dicts it shares
                    key = _sheet_key(row)
                    pre = overlay.apply_edits(base, edits.get(key) or {})
                    checks.observe(pre)
                    place = handwriting.place(path)
                    rows.append((
                        pre["i"], key, row.get("rel"), path, row.get("file"), row.get("folder"), row.get("status"),
                        offset, length, line_digest,
                        place[0] if place else None, place[1] if place else None, place[2] if place else None, (1 if place[3] else 0) if place else None,
                        _entry_hash(edits.get(key)),
                        json.dumps(row.get("M")) if row.get("M") is not None else None, _extra(row),
                    ))
                    base_rows.append((pre["i"], key, packed))
                    ident, tally = _observed(pre, batch.identity, batch.same)
                    ident_rows.extend(ident)
                    same_rows.extend(tally)
                pending.clear()
                _flush_pass_one(conn, rows, base_rows, ident_rows, same_rows)

            for offset, length, line_digest, row, _raw in _lines_with_offsets(sheets_path):
                paths.add(str(row.get("path", "")))
                pending.append((offset, length, line_digest, row))
                count += 1
                if len(pending) >= CHUNK:
                    flush()
                    if progress:
                        progress(count, max(total_known, count) * 2)
                    if stop and stop():
                        _rollback(conn)
                        raise Cancelled()
            flush()
            if attempt == 0 and not handwriting.bind(paths):
                _rollback(conn)  # a row no sheet names exactly: match by resolved path, again
                continue
            break
        checks.close()
        common = dict(checks.common)
        widths: Dict[str, int] = {}
        sizers: Dict[str, Tuple[int, int]] = {}
        done = 0
        updates: List[tuple] = []
        issue_rows: List[tuple] = []
        for i, key, blob in _iter_base(conn):
            final = checks.apply(overlay.apply_edits(_unpack(blob), edits.get(key) or {}))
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
                    _rollback(conn)
                    raise Cancelled()
        _flush_pass_two(conn, updates, issue_rows)
        for statement in _INDEXES_SQL.strip().split(";"):
            if statement.strip():
                conn.execute(statement)
        meta = {
            "schema": SCHEMA, "batch": os.path.normcase(str(output_dir.resolve())), "runId": summary.get("runId"),
            "signature": signature, "editsHash": digest, "hwHash": handwriting.digest, "smart": batch.smart, "common": common, "total": count, "version": 1,
            "widths": widths, "sizers": sizers, "hwRows": len(handwriting.exact), "hwFallback": handwriting.fallback,
            "built": time.time(), "complete": True,
        }
        for key, value in meta.items():
            _meta_set(conn, key, value)
        conn.execute("COMMIT")
        if progress:
            progress(count * 2, count * 2)
        return meta
    except BaseException:
        _rollback(conn)
        raise
    finally:
        if not isinstance(target, sqlite3.Connection):
            conn.close()


def make_durable(path: Path) -> None:
    """A finished index file written without syncs is put on the disk before it is renamed into place (a power cut
    never leaves a complete-looking index with pages missing)."""
    with open(path, "rb+") as handle:
        os.fsync(handle.fileno())


def _iter_base(conn: sqlite3.Connection) -> Iterator[Tuple[int, str, bytes]]:
    last = -1
    while True:
        rows = conn.execute("SELECT i, key, base FROM bases WHERE i>? ORDER BY i LIMIT 5000", (last,)).fetchall()
        if not rows:
            return
        yield from rows
        last = rows[-1][0]


def _flush_pass_one(conn: sqlite3.Connection, rows: List[tuple], base_rows: List[tuple], ident_rows: List[tuple], same_rows: List[tuple]) -> None:
    if rows:
        conn.executemany(
            "INSERT INTO sheets(i, key, rel, path, file, folder, base_status, b_off, b_len, b_hash, h_off, h_len, h_hash, h_err, ed_hash, m, x)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    if base_rows:
        conn.executemany("INSERT INTO bases(i, key, base) VALUES(?,?,?)", base_rows)
    if ident_rows:
        conn.executemany("INSERT OR REPLACE INTO ident(col, value, i, file) VALUES(?,?,?,?)", ident_rows)
    if same_rows:
        conn.executemany("INSERT OR REPLACE INTO same(col, value, i) VALUES(?,?,?)", same_rows)
    rows.clear()
    base_rows.clear()
    ident_rows.clear()
    same_rows.clear()


def _flush_pass_two(conn: sqlite3.Connection, updates: List[tuple], issue_rows: List[tuple]) -> None:
    if updates:
        conn.executemany("UPDATE sheets SET status=?, reviewed=?, final=?, search=?, unsure=? WHERE i=?", updates)
    if issue_rows:
        conn.executemany("INSERT OR REPLACE INTO issues(code, i) VALUES(?,?)", issue_rows)
    updates.clear()
    issue_rows.clear()


def _note_widths(final: Dict[str, Any], widths: Dict[str, int], sizers: Dict[str, Tuple[int, int]], values: bool = True) -> None:
    """The whole batch's longest value of each column, and per kind of status cell the sheet with the most issues: the
    screen draws them in invisible rows so columns keep their widths whichever rows are fetched (C3). ``values`` False:
    the sheet's values did not change (only its widths' part is skipped)."""
    if values:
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
        self._content_checked: Optional[float] = None  # when edits.json's bytes were last compared with the digest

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
        """What the record's files say about this index: "current", "edits" (edits.json changed: its time, size or, on
        the first look and at most every minute, its bytes), "handwriting" (handwriting.jsonl changed), "run" (only
        run.json changed and not what the sheets show), or "rebuild"."""
        try:
            if self.meta("schema") != SCHEMA or not self.meta("complete"):
                return "rebuild"
            stored = self.meta("signature") or {}
        except sqlite3.DatabaseError:
            return "rebuild"
        now = record_signature(self.output_dir)
        if now == stored:
            if self._content_due():
                if edits_file_digest(self.output_dir) != self.meta("editsHash"):
                    return "edits"
                # handwriting.jsonl (up to 100 MB at 1 lakh) by its bytes only where a coarse clock could hide a rewrite
                if coarse_clock(now.get("handwriting.jsonl")) and file_digest(self.folder / "handwriting.jsonl") != self.meta("hwHash"):
                    return "handwriting"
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

    def _content_due(self) -> bool:
        due = self._content_checked is None or time.monotonic() - self._content_checked > CONTENT_CHECK_S
        if due:
            self._content_checked = time.monotonic()
        return due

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

    def base_rows(self, items: Sequence[int]) -> Dict[int, Dict[str, Any]]:
        """Several record lines by their places (one opening of sheets.jsonl), each checked."""
        places = {}
        for part in _parts(list(items)):
            for i, offset, length, digest in self.conn.execute(f"SELECT i, b_off, b_len, b_hash FROM sheets WHERE i IN ({_marks(len(part))})", part):
                places[i] = (offset, length, digest)
        rows = _read_many(self.folder / "sheets.jsonl", places)
        for i, row in rows.items():
            if row.get("i") != i:
                raise Stale("sheets.jsonl changed")
        return rows

    def has(self, i: int) -> bool:
        return self.conn.execute("SELECT 1 FROM sheets WHERE i=?", (int(i),)).fetchone() is not None

    def missing(self, items: Sequence[int]) -> int:
        """How many of these sheet numbers the batch does not have."""
        found = 0
        unique = list(dict.fromkeys(int(item) for item in items))
        for part in _parts(unique):
            found += self.conn.execute(f"SELECT count(*) FROM sheets WHERE i IN ({_marks(len(part))})", part).fetchone()[0]
        return len(unique) - found

    def by_ref(self, ref: str) -> Optional[int]:
        """``runstore._BaseView.find``: a sheet by its ``rel`` (wins) or its ``path``."""
        found = self.conn.execute("SELECT i FROM sheets WHERE rel=? ORDER BY i LIMIT 1", (str(ref),)).fetchone()
        if found is None:
            found = self.conn.execute("SELECT i FROM sheets WHERE path=? ORDER BY i LIMIT 1", (str(ref),)).fetchone()
        return found[0] if found else None

    def by_file(self, wanted: str) -> Optional[int]:
        """The first sheet whose file name is ``wanted`` (already lower-cased by ``str.lower``), compared as Python folds
        case (SQLite's lower() folds ASCII only)."""
        last = -1
        while True:
            rows = self.conn.execute("SELECT i, file FROM sheets WHERE i>? ORDER BY i LIMIT 5000", (last,)).fetchall()
            if not rows:
                return None
            for i, file in rows:
                if str(file if file is not None else "").lower() == wanted:
                    return i
            last = rows[-1][0]

    def refs(self, items: Sequence[int]) -> List[str]:
        """Each sheet's edits key (its `rel`, else its `path`), in the order asked."""
        found: Dict[int, str] = {}
        numbers = [int(i) for i in items]
        for part in _parts(numbers):
            for i, rel, path in self.conn.execute(f"SELECT i, rel, path FROM sheets WHERE i IN ({_marks(len(part))})", part):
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

    def layers(self, paths: Iterable[str], edits: Optional[Dict[str, Any]] = None, rows: Optional[Dict[str, Dict[str, Any]]] = None) -> overlay.Layers:
        batch = self.batch()
        layers = copy.copy(batch.layers)
        layers.handwriting = _IndexHandwriting(self.folder / "handwriting.jsonl", self.handwriting_places(paths) if rows is None else {}, rows)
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
            clauses.append(f"status IN ({_marks(len(wanted_status))})")
            args.extend(wanted_status)
        if wanted_issue:
            # A membership test, never a join: each sheet once, whatever SQLite does with EXISTS (3.51.0 listed a sheet
            # once per matching code).
            part = f"i IN (SELECT i FROM issues WHERE code IN ({_marks(len(wanted_issue))}))"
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
        found: Dict[int, str] = {}
        numbers = [int(i) for i in items]
        for part in _parts(numbers):
            for i, file in self.conn.execute(f"SELECT i, file FROM sheets WHERE i IN ({_marks(len(part))})", part):
                found[i] = file or ""
        return [found.get(i, "") for i in numbers]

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
        for part in _parts(list(items)):
            found = {row[0] for row in self.conn.execute(f"SELECT i FROM sheets{joined}i IN ({_marks(len(part))})", args + part)}
            keep.extend(item for item in part if item in found)
        return keep

    def stats(self) -> Dict[str, Any]:
        """``api.status_stats`` over every sheet."""
        status_counts = {"ok": 0, "review": 0, "error": 0}
        for status, count in self.conn.execute("SELECT status, count(*) FROM sheets GROUP BY status"):
            status_counts[status] = status_counts.get(status, 0) + count
        issue_counts = {code: count for code, count in self.conn.execute("SELECT code, count(*) FROM issues GROUP BY code")}
        # by their small indexes, never a pass over the sheets' rows (1 s and more on a cold disk at 1 lakh)
        reviewed = self.conn.execute("SELECT count(*) FROM sheets WHERE reviewed=1").fetchone()[0]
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

    def count_sheets(self, test: Callable[[Dict[str, Any]], Any]) -> int:
        """How many sheets ``test`` holds for, as Results shows them (streamed from the index; ADR-071: the sheets a send
        to AI would ask, counted before it is confirmed)."""
        last, found = -1, 0
        while True:
            rows = self.conn.execute("SELECT i, final FROM sheets WHERE i>? ORDER BY i LIMIT 2000", (last,)).fetchall()
            if not rows:
                return found
            found += sum(1 for _i, blob in rows if test(_unpack(blob)))
            last = rows[-1][0]

    def counts(self, stats: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
        """``runstore.write_current_counts``'s counts (counts.json) from the status counts, not from every sheet."""
        status_counts = (stats or self.stats())["statusCounts"]
        return {"total": sum(status_counts.values()), **status_counts}

    def statuses(self) -> Iterator[Dict[str, str]]:
        for (status,) in self.conn.execute("SELECT status FROM sheets ORDER BY i"):
            yield {"status": status}

    def unsure(self) -> Tuple[int, int]:
        boxes, sheets = self.conn.execute("SELECT coalesce(sum(unsure), 0), count(*) FROM sheets WHERE unsure > 0").fetchone()
        return int(boxes), int(sheets)

    def total(self) -> int:
        return self.conn.execute("SELECT count(*) FROM sheets").fetchone()[0]

    def handwriting_rows(self) -> Iterator[Tuple[str, str, Optional[int], Optional[int]]]:
        """``(path, engine status, row present, row failed)`` of each sheet, for ``handwriting_progress``."""
        for path, base_status, h_off, h_err in self.conn.execute("SELECT path, base_status, h_off, h_err FROM sheets INDEXED BY sheets_hw ORDER BY i"):
            yield path, base_status, h_off, h_err

    # -- updates
    def refresh(self, changed: Iterable[int], edits: Optional[Dict[str, Any]] = None, progress: Optional[Progress] = None,
                handwriting: Optional[Dict[int, Tuple[Optional[int], Optional[int], Optional[int], Optional[int]]]] = None,
                rebase: bool = False) -> int:
        """Recompute the sheets in ``changed`` (their correction changed; with ``rebase`` their handwriting row too, so
        their own layers are made again from their record lines) and every sheet whose checks across sheets they can
        change (the duplicate groups they leave and join; every sheet of a "same" column whose common value moved).
        ``handwriting``: new handwriting places by sheet. A chunk of sheets at a time (memory stays flat), in one
        transaction; with no checks across sheets in the template, one pass. Returns the new version."""
        changed = sorted({int(i) for i in changed})
        batch = self.batch()
        edits = read_edits(self.output_dir) if edits is None else edits
        conn = self.conn
        total = max(1, len(changed))
        across = bool(batch.identity or batch.same)
        conn.execute("BEGIN IMMEDIATE")
        try:
            if handwriting:
                conn.executemany("UPDATE sheets SET h_off=?, h_len=?, h_hash=?, h_err=? WHERE i=?",
                                 [(*place, i) for i, place in handwriting.items()])
            old_common = dict(self.meta("common") or {})
            widths = dict(self.meta("widths") or {})
            sizers = dict(self.meta("sizers") or {})
            checks = _IndexChecks(conn, batch.identity, batch.same, old_common)
            if across:
                conn.execute("CREATE TEMP TABLE IF NOT EXISTS touched(col TEXT, value TEXT, PRIMARY KEY(col, value)) WITHOUT ROWID")
                conn.execute("DELETE FROM touched")
            done = 0
            for start in range(0, len(changed), CHUNK):
                chunk = changed[start:start + CHUNK]
                pres: Dict[int, Tuple[str, Dict[str, Any]]] = {}
                if rebase:
                    rows = self.base_rows(chunk)
                    paths = [str(row.get("path", "")) for row in rows.values()]
                    places = self.handwriting_places(paths)
                    found = _read_many(self.folder / "handwriting.jsonl", {path: place for path, place in places.items() if place[0] is not None})
                    layers = self.layers(paths, edits, rows=found)
                    base_rows = []
                    for i in chunk:
                        base = overlay.overlay_base(rows[i], layers)
                        key = _sheet_key(rows[i])
                        base_rows.append((_pack(compact_base(base)), key, i))
                        pres[i] = (key, overlay.apply_edits(base, edits.get(key) or {}))
                    conn.executemany("UPDATE bases SET base=?, key=? WHERE i=?", base_rows)
                else:
                    for part in _parts(chunk):
                        for i, key, blob in conn.execute(f"SELECT i, key, base FROM bases WHERE i IN ({_marks(len(part))})", part):
                            pres[i] = (key, overlay.apply_edits(_unpack(blob), edits.get(key) or {}))
                if across:
                    for part in _parts(chunk):
                        conn.executemany("INSERT OR IGNORE INTO touched(col, value) VALUES(?, ?)",
                                         conn.execute(f"SELECT col, value FROM ident WHERE i IN ({_marks(len(part))})", part).fetchall())
                        conn.execute(f"DELETE FROM ident WHERE i IN ({_marks(len(part))})", part)
                        conn.execute(f"DELETE FROM same WHERE i IN ({_marks(len(part))})", part)
                    ident_rows: List[tuple] = []
                    same_rows: List[tuple] = []
                    for i in chunk:
                        if i in pres:
                            ident, tally = _observed(pres[i][1], batch.identity, batch.same)
                            ident_rows.extend(ident)
                            same_rows.extend(tally)
                    conn.executemany("INSERT OR IGNORE INTO touched(col, value) VALUES(?, ?)", [(col, value) for col, value, _i, _f in ident_rows])
                    conn.executemany("INSERT OR REPLACE INTO ident(col, value, i, file) VALUES(?,?,?,?)", ident_rows)
                    conn.executemany("INSERT OR REPLACE INTO same(col, value, i) VALUES(?,?,?)", same_rows)
                    conn.executemany("UPDATE sheets SET ed_hash=? WHERE i=?", [(_entry_hash(edits.get(pres[i][0])), i) for i in chunk if i in pres])
                else:
                    # No checks across sheets: each sheet's answer from its own layers, written once.
                    self._write_finals(conn, batch, checks, [(i, pres[i][1], _entry_hash(edits.get(pres[i][0])), rebase or "values" in (edits.get(pres[i][0]) or {}))
                                                             for i in chunk if i in pres], widths, sizers)
                done += len(chunk)
                if progress:
                    progress(done if across else done * 2, total * 2)
            if across:
                common = _commons(conn, batch.same)
                affected: Set[int] = set(changed)
                affected.update(row[0] for row in conn.execute("SELECT DISTINCT ident.i FROM ident JOIN touched USING(col, value)"))
                for column in batch.same:
                    if common.get(column) != old_common.get(column):
                        affected.update(row[0] for row in conn.execute("SELECT i FROM same WHERE col=?", (column,)))
                _meta_set(conn, "common", common)
                checks = _IndexChecks(conn, batch.identity, batch.same, common)
                changed_set = set(changed)
                ordered = sorted(affected)
                done = 0
                for start in range(0, len(ordered), CHUNK):
                    chunk = ordered[start:start + CHUNK]
                    items = []
                    for part in _parts(chunk):
                        for i, key, blob in conn.execute(f"SELECT i, key, base FROM bases WHERE i IN ({_marks(len(part))})", part).fetchall():
                            entry = edits.get(key) or {}
                            items.append((i, overlay.apply_edits(_unpack(blob), entry), None,
                                          i in changed_set and (rebase or "values" in entry)))
                    self._write_finals(conn, batch, checks, items, widths, sizers)
                    done += len(chunk)
                    if progress:
                        progress(total + done * total // max(1, len(ordered)), total * 2)
                conn.execute("DELETE FROM touched")
            _meta_set(conn, "widths", widths)
            _meta_set(conn, "sizers", sizers)
            version = self.version + 1
            _meta_set(conn, "version", version)
            conn.execute("COMMIT")
            return version
        except BaseException:
            _rollback(conn)
            raise

    @staticmethod
    def _write_finals(conn: sqlite3.Connection, batch: Batch, checks: "_IndexChecks", items: List[tuple],
                      widths: Dict[str, int], sizers: Dict[str, Tuple[int, int]]) -> None:
        """Sheets' answers after the checks across sheets: ``(i, pre, ed_hash (None: kept), its values may be new)``."""
        updates, kept, issue_rows, numbers = [], [], [], []
        for i, pre, ed_hash, new_values in items:
            final = checks.apply(pre)
            status, reviewed, packed, search, unsure, codes = batch.finalize(final)
            if ed_hash is None:
                kept.append((status, reviewed, packed, search, unsure, i))
            else:
                updates.append((status, reviewed, packed, search, unsure, ed_hash, i))
            issue_rows.extend((code, i) for code in codes)
            numbers.append(i)
            _note_widths(final, widths, sizers, values=new_values)
        for part in _parts(numbers):
            conn.execute(f"DELETE FROM issues WHERE i IN ({_marks(len(part))})", part)
        if updates:
            conn.executemany("UPDATE sheets SET status=?, reviewed=?, final=?, search=?, unsure=?, ed_hash=? WHERE i=?", updates)
        if kept:
            conn.executemany("UPDATE sheets SET status=?, reviewed=?, final=?, search=?, unsure=? WHERE i=?", kept)
        if issue_rows:
            conn.executemany("INSERT OR REPLACE INTO issues(code, i) VALUES(?,?)", issue_rows)

    def pending_edits(self) -> Tuple[List[int], Dict[str, Any], Optional[List[int]], int]:
        """The sheets whose correction in edits.json is not the one the index holds: ``(sheets, edits, stat, digest)``
        (the time and size taken before the bytes are read: a file replaced meanwhile is seen again next time)."""
        stat = _stat(self.folder / "edits.json")
        edits, digest = read_edits_digest(self.output_dir)
        changed = [i for i, key, stored in self.conn.execute("SELECT i, key, ed_hash FROM sheets") if _entry_hash(edits.get(key)) != (stored or 0)]
        return changed, edits, stat, digest

    def fold_in_edits(self, progress: Optional[Progress] = None) -> int:
        """``edits.json`` changed outside this index's own updates: the sheets whose entry changed are recomputed."""
        changed, edits, stat, digest = self.pending_edits()
        version = self.refresh(changed, edits, progress) if changed else self.version
        self.adopt_edits(stat, digest)
        return version

    def adopt_edits(self, stat: Optional[Sequence[int]], digest: int) -> None:
        """The index holds edits.json as it was with this time and size and these bytes."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self._set_signature(**{"edits.json": list(stat) if stat else None})
            _meta_set(self.conn, "editsHash", digest)
            self.conn.execute("COMMIT")
        except BaseException:
            _rollback(self.conn)
            raise
        self._content_checked = time.monotonic()

    def fold_in_handwriting(self, progress: Optional[Progress] = None,
                            on_places: Optional[Callable[["OffsetHandwriting"], None]] = None) -> int:
        """``handwriting.jsonl`` was written again (a reading from Results, a Google batch part, the finish keeping the
        run's reading): each sheet's row found again as ``load_run`` finds it; the sheets whose row changed are
        recomputed from their record lines (a chunk at a time). ``on_places``: told the rows' new places as soon as they
        are found (a correction meanwhile is written beside this work with them)."""
        stat = _stat(self.folder / "handwriting.jsonl")
        handwriting = OffsetHandwriting(self.folder / "handwriting.jsonl")
        sheets = self.conn.execute("SELECT i, path, h_off, h_len, h_hash, h_err FROM sheets").fetchall()
        handwriting.bind({row[1] for row in sheets})
        if on_places is not None:
            on_places(handwriting)
        moved: Dict[int, Tuple[Optional[int], Optional[int], Optional[int], Optional[int]]] = {}
        changed: List[int] = []
        for i, path, h_off, h_len, h_hash, h_err in sheets:
            place = handwriting.place(path)
            new = (place[0], place[1], place[2], 1 if place[3] else 0) if place else (None, None, None, None)
            if new != (h_off, h_len, h_hash, h_err):
                moved[i] = new
                if (place[2] if place else None) != h_hash:
                    changed.append(i)
        del sheets
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if moved and not changed:
                self.conn.executemany("UPDATE sheets SET h_off=?, h_len=?, h_hash=?, h_err=? WHERE i=?", [(*place, i) for i, place in moved.items()])
            _meta_set(self.conn, "hwRows", len(handwriting.exact))
            _meta_set(self.conn, "hwFallback", handwriting.fallback)
            self.conn.execute("COMMIT")
        except BaseException:
            _rollback(self.conn)
            raise
        version = self.refresh(changed, None, progress, handwriting=moved, rebase=True) if changed else self.version
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self._set_signature(**{"handwriting.jsonl": stat})
            _meta_set(self.conn, "hwHash", handwriting.digest)
            self.conn.execute("COMMIT")
        except BaseException:
            _rollback(self.conn)
            raise
        return version

    def note_run_json(self) -> None:
        """run.json changed in a way the sheets do not show (a name, the column order, the handwriting record)."""
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            self._set_signature(**{"run.json": _stat(self.folder / "run.json")})
            self.bump()
            self.conn.execute("COMMIT")
        except BaseException:
            _rollback(self.conn)
            raise


# ------------------------------------------------------------------ corrections through the index

class _LazyValues(Mapping):
    """A sheet's engine + handwriting values (``runstore._BaseView.values``), read from its record line only when a
    correction asks for one: verifying a lakh of sheets reads no line at all."""

    def __init__(self, base: "IndexBase", i: int) -> None:
        self._base = base
        self._i = i
        self._values: Optional[Dict[str, Any]] = None

    def _load(self) -> Dict[str, Any]:
        if self._values is None:
            self._values = self._base.load_values(self._i)
        return self._values

    def __getitem__(self, key):
        return self._load()[key]

    def __iter__(self):
        return iter(self._load())

    def __len__(self) -> int:
        return len(self._load())

    def __contains__(self, key) -> bool:
        return key in self._load()


class _Row:
    """A sheet as ``find`` gives it to runstore: its number and keys (small: a bulk action of a lakh of sheets holds one
    for each)."""

    __slots__ = ("i", "rel", "path")

    def __init__(self, i: int, rel: Optional[str], path: Optional[str]) -> None:
        self.i, self.rel, self.path = i, rel, path

    def get(self, key: str, default: Any = None) -> Any:
        value = getattr(self, key, None) if key in ("i", "rel", "path") else None
        return default if value is None else value

    def __getitem__(self, key: str) -> Any:
        if key not in ("i", "rel", "path"):
            raise KeyError(key)
        return getattr(self, key)


class IndexBase:
    """``runstore._BaseView`` answered from the index: a sheet by its ``rel`` (last wins) or ``path`` (first wins), its
    engine and handwriting values. ``find`` gives the sheet's number and keys only; values are read when asked, a chunk
    of the sheets named at a time (in the order they were named), with one opening of the record per chunk. Small for
    a lakh of sheets: one number a name, the sheets' keys only for those found by their path."""

    def __init__(self, index: "Index", refs: Sequence[str] = (), places: Optional["OffsetHandwriting"] = None) -> None:
        self.index = index
        self._places = places  # the handwriting rows' places when the index does not hold them yet (a reading being folded in)
        self.found: Dict[str, int] = {}  # edits key -> sheet, for sheets found by their path (by rel: the name is the key)
        self._by_ref: Dict[str, Optional[int]] = {}
        self._by_path: Set[str] = set()
        self._values: Dict[int, Dict[str, Any]] = {}
        self._names = list(dict.fromkeys(str(ref) for ref in refs))
        self._resolve(self._names)
        self._order: Optional[List[int]] = None  # made when values are first asked for (a correction of values)
        self._where: Dict[int, int] = {}

    def _resolve(self, names: List[str]) -> None:
        """The sheets these refs name, as ``find`` would (a query a part, not two a sheet): a ``rel`` (the last sheet with
        it), else a ``path`` (the first)."""
        conn = self.index.conn
        for start in range(0, len(names), PART):
            chunk = names[start:start + PART]
            for rel, last in conn.execute(f"SELECT rel, max(i) FROM sheets WHERE rel IN ({_marks(len(chunk))}) GROUP BY rel", chunk):
                self._by_ref[rel] = last
        rest = [name for name in names if name not in self._by_ref]
        for start in range(0, len(rest), PART):
            chunk = rest[start:start + PART]
            for path, first in conn.execute(f"SELECT path, min(i) FROM sheets WHERE path IN ({_marks(len(chunk))}) GROUP BY path", chunk):
                self._by_ref[path] = first
                self._by_path.add(path)
        for name in names:
            self._by_ref.setdefault(name, None)

    def find(self, ref: object) -> Optional[_Row]:
        ref = str(ref)
        if ref not in self._by_ref:
            conn = self.index.conn
            found = conn.execute("SELECT i FROM sheets WHERE rel=? ORDER BY i DESC LIMIT 1", (ref,)).fetchone()
            if found is None:
                found = conn.execute("SELECT i FROM sheets WHERE path=? ORDER BY i LIMIT 1", (ref,)).fetchone()
                if found is not None:
                    self._by_path.add(ref)
            self._by_ref[ref] = found[0] if found else None
        hit = self._by_ref[ref]
        if hit is None:
            return None
        if ref not in self._by_path:
            return _Row(hit, ref, None)  # found by its rel: the rel is its key
        rel, path = self.index.conn.execute("SELECT rel, path FROM sheets WHERE i=?", (hit,)).fetchone()
        self.found[rel or path] = hit
        return _Row(hit, rel, path)

    def number(self, key: str) -> Optional[int]:
        """The sheet a key returned by runstore names (``found`` for those found by their path)."""
        if key in self.found:
            return self.found[key]
        return self._by_ref.get(key) if key not in self._by_path else None

    def values(self, row: Dict[str, Any]) -> Mapping:
        return _LazyValues(self, int(row["i"]))

    def load_values(self, i: int) -> Dict[str, Any]:
        if i not in self._values:
            if self._order is None:
                self._order = list(dict.fromkeys(n for n in (self._by_ref.get(name) for name in self._names) if n is not None))
                self._where = {number: k for k, number in enumerate(self._order)}
            at = self._where.get(i)
            wanted = self._order[at:at + CHUNK] if at is not None else [i]
            wanted = [n for n in wanted if n not in self._values] or [i]
            self._values = {}  # one chunk held at a time
            rows = self.index.base_rows(wanted)
            paths = {str(row.get("path", "")) for row in rows.values()}
            if self._places is not None:
                places = {}
                for path in paths:
                    found = self._places.place(path)
                    places[path] = tuple(found[:3]) if found else (None, None, None)
            else:
                places = self.index.handwriting_places(paths)
            written = _read_many(self.index.folder / "handwriting.jsonl", {path: place for path, place in places.items() if place[0] is not None})
            from src.generic.runstore import _merge_handwriting

            for number, row in rows.items():
                values = dict(row.get("values") or {})
                _merge_handwriting(values, written.get(str(row.get("path", ""))))
                self._values[number] = values
        return self._values[i]


def _changed_sheets(base: IndexBase, keys: Iterable[str]) -> List[int]:
    return sorted({number for number in (base.number(key) for key in keys) if number is not None})


def edit(index: "Index", i: int, values: Optional[Dict[str, Any]] = None, verified: Optional[bool] = None) -> Dict[str, Any]:
    """One sheet's correction (``runstore.save_edit``: the same edits.json entry and audit line), then the index updated
    for that sheet and the sheets whose duplicate or "same" checks it changes. Once edits.json is written, a failure to
    update the index raises ``Saved`` (the correction is saved; the index is folded in or built again)."""
    from src.generic import runstore

    ref = index.refs([i])[0]
    base = IndexBase(index, [ref])
    result = runstore.save_edit_and_reload(index.output_dir, ref, values=values, verified=verified, base=base, reload=False)
    try:
        after_write(index, result, [i] if result["changed"] else [])
        result["sheet"] = index.final(i)
    except Exception as exc:
        raise Saved(result, exc) from exc
    return {"changed": result["changed"], "sheet": result["sheet"]}


def bulk(index: "Index", items: Sequence[int], action: str, values: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Many sheets at once (``runstore.bulk_edit``: one write of edits.json). More than ``SYNC_LIMIT`` changed sheets:
    ``result["deferred"]`` and the caller updates the list in the background."""
    from src.generic import runstore

    refs = index.refs(items)
    base = IndexBase(index, refs)
    result = runstore.bulk_edit(index.output_dir, refs, action, values or None, base=base, reload=False)
    _settle(index, result, _changed_sheets(base, result["keys"]))
    return result


def undo(index: "Index", record: Dict[str, Any]) -> Dict[str, Any]:
    from src.generic import runstore

    base = IndexBase(index, list(record.get("before") or {}))
    result = runstore.undo_bulk_edit(index.output_dir, record, base=base, reload=False)
    _settle(index, result, _changed_sheets(base, result["keys"]))
    return result


def _settle(index: "Index", result: Dict[str, Any], changed: List[int]) -> None:
    result["deferred"] = False
    try:
        if len(changed) > SYNC_LIMIT:
            result["deferred"] = True  # edits.json is written; the list is folded in by the caller in the background
            return
        after_write(index, result, changed)
    except Exception as exc:
        raise Saved(result, exc) from exc
    finally:
        result.pop("edits", None)  # the whole edits.json, not needed past here (a lakh of entries)


def edit_beside(index: "Index", i: int, values: Optional[Dict[str, Any]] = None, verified: Optional[bool] = None,
                places: Optional[OffsetHandwriting] = None) -> Dict[str, Any]:
    """While the list is updated in the background (a reading or a bulk action folded in): the correction is written to
    edits.json at once, the same entry and audit line as ``edit`` (its values read from its record line and its
    handwriting row as they are now: ``places``, the reading's new rows); the index is not touched, and folds the
    correction in after the work (it sees edits.json changed)."""
    from src.generic import runstore

    ref = index.refs([i])[0]
    return runstore.save_edit_and_reload(index.output_dir, ref, values=values, verified=verified,
                                         base=IndexBase(index, [ref], places=places), reload=False)


def bulk_beside(index: "Index", items: Sequence[int], action: str, values: Optional[Dict[str, Any]] = None,
                places: Optional[OffsetHandwriting] = None) -> Dict[str, Any]:
    """``bulk`` beside work in the background (as ``edit_beside``): written now, folded in after (``deferred``)."""
    from src.generic import runstore

    refs = index.refs(items)
    result = runstore.bulk_edit(index.output_dir, refs, action, values or None, base=IndexBase(index, refs, places=places), reload=False)
    result["deferred"] = True
    return result


def undo_beside(index: "Index", record: Dict[str, Any], places: Optional[OffsetHandwriting] = None) -> Dict[str, Any]:
    from src.generic import runstore

    result = runstore.undo_bulk_edit(index.output_dir, record, base=IndexBase(index, list(record.get("before") or {}), places=places), reload=False)
    result["deferred"] = True
    return result


def after_write(index: "Index", result: Dict[str, Any], changed: List[int]) -> None:
    """The index after this agent wrote edits.json. It adopts the file it wrote only when the file it read was the one
    the index held (by the digest of its bytes, never by its time and size alone); otherwise another writer's changes
    are folded in too, every sheet compared."""
    stored = index.meta("editsHash")
    if result.get("editsHashBefore") is None or stored is None or result["editsHashBefore"] != stored:
        index.fold_in_edits()
        return
    if changed:
        index.refresh(changed, result["edits"])
    stat = result.get("editsStat")
    index.adopt_edits(list(stat) if stat else None, result["editsHash"])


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
    from src.generic.runstore import HANDWRITING_CHECKPOINT, _Handwriting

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
    from its record line); iterated, each sheet's file, place, values, status, issues, alignment (``M``) and what
    ``checked_sheets.build_spec`` reads besides (``raw``, ``size``) from the index. Each carries ``scanFrom`` (its
    batch), as ``checked_sheets.located_sheets`` adds it: ``scan_file`` then finds the sheet's own scan where it is now,
    never another file at its planned place (ADR-057 review F1)."""

    located = True  # checked_sheets.located_sheets: scanFrom is already on the sheets

    def __init__(self, index: "Index") -> None:
        self.index = index
        self.count = index.total()
        self._batch = str(index.output_dir)

    def _located(self, sheet: Dict[str, Any]) -> Dict[str, Any]:
        if not sheet.get("scanAt"):
            sheet["scanFrom"] = self._batch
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
            rows = self.index.conn.execute("SELECT i, final, m, x FROM sheets WHERE i>? ORDER BY i LIMIT 2000", (last,)).fetchall()
            if not rows:
                return
            for i, blob, matrix, extra in rows:
                sheet = _unpack(blob)
                if matrix is not None:
                    sheet["M"] = json.loads(matrix)
                if extra is not None:
                    sheet.update(json.loads(extra))
                yield self._located(sheet)
            last = rows[-1][0]
