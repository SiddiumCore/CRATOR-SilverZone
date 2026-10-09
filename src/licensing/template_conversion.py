"""Backup, atomically write, verify, then remove: restartable paid conversion."""

import json
import os
import tempfile
from pathlib import Path

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, TemplateLocked


def _write_bytes(path, data):
    fd, name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def convert_templates(root: Path, codec) -> bool:
    complete = True
    if not Path(root).is_dir():
        return True
    for locked in sorted(Path(root).glob("*/" + LOCKED_NAME)):
        try:
            data = codec.decode(locked.read_bytes())
            expected = json.loads(data)
            backup = locked.with_name(LOCKED_NAME + ".bak")
            if not backup.exists():
                _write_bytes(backup, locked.read_bytes())
            plain = locked.with_name(PLAIN_NAME)
            _write_bytes(plain, data)
            # Read this exact file, even if a copied locked file has a future mtime.
            if json.loads(plain.read_bytes()) != expected:
                raise TemplateLocked()
            locked.unlink()
        except (OSError, ValueError):
            complete = False
    return complete
