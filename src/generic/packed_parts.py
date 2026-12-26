"""The parts of a Google batch as they are packed, and what lets a packing that was cut short go on (ADR-074).

A packing of 2.8 lakh sheets takes hours. It used to start again from its first sheet after any stop (CRATOR closed, the
computer restarted, an error and Try again): every part was deleted. Now each request line written to a part is followed
by one line in ``packed.jsonl`` (``RECORD_FILE``) that says what the request was made from and what the line is:

    {"recipe": "..."}                       everything all requests share (template, prompts, model, run, version)
    ["s12", "<made from>", "<the line>"]    digests: this sheet's own inputs, and the bytes of its line in the part

Nothing in it is believed on its own. ``settle`` reads the part files: a line stays only when the record says those very
bytes were made, whole, from what the sheet's request would be made from now. Whatever else is in the parts goes (a line cut
short, a line whose record was not written, zeros a power cut left, a sheet verified or corrected since, one whose scan
changed), and that sheet is packed again. So a stop at any instant never puts a sheet in twice or leaves one out.
Another recipe, or no record (a packing by 2.8.0 or before): from the start, as before.

A finished part is flushed to the disk, with its records, before the next one is begun, and so is what was kept: a power
cut costs at most the part being filled, and the manifest, written last, never names a line it can still take away.

Only a request that was packed is recorded: a sheet that failed (its scan not available, any error) is tried again.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from src.generic.patient_io import open_patiently, read_bytes_patiently, replace_patiently

RECORD_FILE = "packed.jsonl"
PART_NAME = re.compile(r"part-(\d+)\.jsonl")
LINE_START = b'{"key":"'


def part_name(number: int) -> str:
    return f"part-{number:03d}.jsonl"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:32]


def write_durably(path: Path, data: bytes) -> None:
    """The whole file or the earlier one, also after a power cut: a temporary file flushed to the disk, then a replace."""
    temp = Path(path).with_name(f"{Path(path).name}.{os.getpid()}.tmp")
    with temp.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    replace_patiently(temp, path)


def _key(line: bytes) -> str:
    end = line.find(b'"', len(LINE_START)) if line.startswith(LINE_START) else -1
    return line[len(LINE_START) : end].decode("utf-8", errors="replace") if end > 0 else ""


class PackedParts:
    """The part files of one packing (``parts``: the manifest's list). ``settle`` first, then ``add`` each line, then
    ``close``. One thread uses it."""

    def __init__(self, folder: Path, recipe: str, part_sheets: int, part_bytes: int) -> None:
        self.folder = Path(folder)
        self.recipe = recipe
        self.part_sheets, self.part_bytes = part_sheets, part_bytes
        self.parts: List[Dict[str, Any]] = []
        self.kept: Dict[str, int] = {}  # what an earlier packing left and ``settle`` kept: key -> its part
        self._facts = self._read_record()
        self._last: Dict[Optional[str], Dict[str, Any]] = {}  # the part of each kind that lines are added to
        self._part: Any = None  # the open part file ...
        self._number = 0  # ... and its number
        self._record: Any = None

    def _read_record(self) -> Dict[str, Tuple[str, str]]:
        try:
            lines = read_bytes_patiently(self.folder / RECORD_FILE).split(b"\n")
        except FileNotFoundError:
            return {}
        facts: Dict[str, Tuple[str, str]] = {}
        for number, line in enumerate(lines):
            try:
                item = json.loads(line)
            except ValueError:  # cut short, or zeros: not a record of anything
                item = None
            if number == 0:
                if not isinstance(item, dict) or item.get("recipe") != self.recipe:
                    return {}
            elif isinstance(item, list) and len(item) == 3:
                facts[str(item[0])] = (str(item[1]), str(item[2]))  # packed again since: the later one
        return facts

    def recorded(self, key: str) -> bool:
        """Whether an earlier packing recorded this request (only then is it worth asking what it would be made from)."""
        return key in self._facts

    def settle(self, wanted: Dict[str, Tuple[str, Optional[str]]], tell: Callable[[str], None] = lambda words: None) -> None:
        """Keep, in the part files an earlier packing left, exactly the lines this one would write again: ``wanted`` gives
        each request's (made from, kind of part). The parts are numbered from 1 again, without a gap."""
        for stale in self.folder.glob("*.tmp"):
            stale.unlink(missing_ok=True)
        if not self._facts:  # the record goes first: parts without one are never kept
            (self.folder / RECORD_FILE).unlink(missing_ok=True)
        files = sorted((int(match.group(1)), path) for path in self.folder.glob("part-*.jsonl") for match in [PART_NAME.fullmatch(path.name)] if match)
        for count, (_number, path) in enumerate(files, 1):
            if not self._facts:
                path.unlink()
                continue
            tell(f"Checking what was packed before: part {count:,} of {len(files):,}")
            with open_patiently(path, "r+b") as handle:
                lines = handle.read().split(b"\n")
                os.fsync(handle.fileno())  # written by a process that may have been killed: on the disk from here on
            rest = lines.pop()  # after the last line's end: nothing, or a line cut short
            good, kind = [], None
            for line in lines:
                key = _key(line)
                made_from, of_kind = wanted.get(key, ("", None))
                if not made_from or key in self.kept or self._facts.get(key) != (made_from, digest(line)) or (good and of_kind != kind):
                    continue
                kind = of_kind
                good.append(line)
                self.kept[key] = len(self.parts) + 1
            if not good:
                path.unlink()
                continue
            if rest or len(good) != len(lines):
                write_durably(path, b"\n".join(good) + b"\n")
            part = self._new_part(kind)
            part.update(sheets=len(good), bytes=sum(len(line) + 1 for line in good))
            if path.name != part["file"]:
                replace_patiently(path, self.folder / part["file"])
        facts = [json.dumps([key, *self._facts[key]]) for key in self.kept]
        write_durably(self.folder / RECORD_FILE, "".join(line + "\n" for line in [json.dumps({"recipe": self.recipe}), *facts]).encode("utf-8"))
        self._facts = {}
        self._record = (self.folder / RECORD_FILE).open("ab")

    def _new_part(self, kind: Optional[str]) -> Dict[str, Any]:
        number = len(self.parts) + 1
        part = {"part": number, "file": part_name(number), "sheets": 0, "bytes": 0, **({"kind": kind} if kind else {})}
        self.parts.append(part)
        self._last[kind] = part
        return part

    def add(self, key: str, made_from: str, line: str, kind: Optional[str] = None) -> int:
        """Write a request line to the last part of its kind (a new one when that is full); the number of its part. The
        line first, then its record: a stop between the two leaves a line without a record, which is not kept."""
        data = line.encode("utf-8")
        part = self._last.get(kind)
        if part is None or part["sheets"] >= self.part_sheets or part["bytes"] + len(data) + 1 > self.part_bytes:
            part = self._new_part(kind)
        if self._number != part["part"]:
            self._close_part()
            self._part, self._number = (self.folder / part["file"]).open("ab"), part["part"]
        self._part.write(data + b"\n")
        self._part.flush()
        self._record.write(json.dumps([key, made_from, digest(data)]).encode("utf-8") + b"\n")
        self._record.flush()
        part["sheets"] += 1
        part["bytes"] += len(data) + 1
        return part["part"]

    def _close_part(self) -> None:
        handle, self._part, self._number = self._part, None, 0
        if handle is not None:
            with handle:
                handle.flush()
                os.fsync(handle.fileno())
            self._record.flush()
            os.fsync(self._record.fileno())

    def close(self) -> None:
        """Every part is on the disk."""
        try:
            self._close_part()
        finally:
            if self._record is not None:
                self._record.close()
                self._record = None
