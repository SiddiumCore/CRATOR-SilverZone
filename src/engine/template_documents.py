"""Template documents on disk, with an optional protection codec."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Optional, Protocol

from src.engine.labels import TemplateError

PLAIN_NAME = "template.json"
LOCKED_NAME = "template.locked"
# On Windows a file cannot be opened at the instant it is replaced, nor while another program holds it unshared, and a
# file a reader holds open cannot be replaced (PermissionError, gone in moments): tried again after each wait, as
# ``src.generic.patient_io`` does (a read, about 0.2 s; a save, about 9.5 s; the engine does not import src.generic).
_READ_WAITS = (0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1)
_WRITE_WAITS = _READ_WAITS + (0.25,) * 37


def _patiently(action, waits):
    for attempt in range(len(waits) + 1):
        try:
            return action()
        except PermissionError:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])


class TemplateLocked(TemplateError):
    def __init__(self) -> None:
        super().__init__("This template is protected and can only be opened by CRATOR on the PC where it was made.")


class TemplateCodec(Protocol):
    def encode(self, data: bytes) -> bytes: ...
    def decode(self, data: bytes) -> bytes: ...
    def protect_new(self) -> bool: ...


_codec: Optional[TemplateCodec] = None


def register_codec(codec: Optional[TemplateCodec]) -> None:
    global _codec
    _codec = codec


def registered_codec() -> Optional[TemplateCodec]:
    """The runner passes the same codec to its spawned worker processes."""
    return _codec


def template_file(folder_or_file: Path) -> Path:
    path = Path(folder_or_file)
    direct = not path.is_dir() and (path.is_file() or path.suffix.lower() in (".json", ".locked"))
    folder = path.parent if direct else path
    plain, locked = folder / PLAIN_NAME, folder / LOCKED_NAME
    forms = not direct or path.name in (PLAIN_NAME, LOCKED_NAME)
    if forms and plain.is_file() and locked.is_file():
        logging.getLogger(__name__).warning("Both template forms exist; using the more recently modified one (protected on a tie).")
        return plain if plain.stat().st_mtime_ns > locked.stat().st_mtime_ns else locked
    candidates = (path, locked if path.name == PLAIN_NAME else plain) if direct and forms else ((path,) if direct else (plain, locked))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(2, os.strerror(2), str(path if direct else plain))


def read_template_text(folder_or_file: Path, *, encoding: str = "utf-8-sig") -> str:
    """Also serves the legacy text editor, which preserves JSON whitespace."""
    path = template_file(folder_or_file)
    codec = _codec
    if path.suffix.lower() == ".locked" and codec is None:
        raise TemplateLocked()
    data = _patiently(path.read_bytes, _READ_WAITS)
    if path.suffix.lower() == ".locked":
        try:
            data = codec.decode(data)
            return data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
        except Exception:
            raise TemplateLocked() from None
    return data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")


def read_template(folder_or_file: Path) -> Dict[str, Any]:
    try:
        return json.loads(read_template_text(folder_or_file))
    except (ValueError, UnicodeError):
        if template_file(folder_or_file).suffix.lower() == ".locked":
            raise TemplateLocked() from None
        raise


def write_template(
    folder: Path,
    document: Dict[str, Any],
    protect: Optional[bool] = None,
    *,
    indent: Optional[int] = 2,
    ensure_ascii: bool = False,
    serialized: Optional[str] = None,
    newline: Optional[str] = None,
) -> Path:
    """Atomically write a document; formatting options retain existing writers' bytes."""
    codec = _codec
    folder = Path(folder)
    if protect is None:
        try:
            protected = template_file(folder).suffix.lower() == ".locked"
        except FileNotFoundError:
            if codec is None:
                from src.build_info import licensing_enforced

                if licensing_enforced():
                    from src.licensing.client import LicenceError

                    raise LicenceError("template_activation")
            protected = bool(codec and codec.protect_new())
    else:
        protected = protect
    if protected and codec is None:
        raise TemplateLocked()
    text = serialized if serialized is not None else json.dumps(document, indent=indent, ensure_ascii=ensure_ascii)
    if newline is None:
        text = text.replace("\n", os.linesep)
    elif newline not in ("", "\n"):
        text = text.replace("\n", newline)
    data = text.encode("utf-8")
    if protected:
        data = codec.encode(data)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name, other = (LOCKED_NAME, PLAIN_NAME) if protected else (PLAIN_NAME, LOCKED_NAME)
    target = folder / name
    fd, temp_name = tempfile.mkstemp(prefix=name + ".", suffix=".tmp", dir=folder)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        _patiently(lambda: os.replace(temp, target), _WRITE_WAITS)
        (folder / other).unlink(missing_ok=True)
    finally:
        temp.unlink(missing_ok=True)
    return target
