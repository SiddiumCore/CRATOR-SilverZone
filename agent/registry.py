"""Recent result folders the local agent may read (review, evaluation, exports).

A results folder is "known" when CRATOR produced it in this profile or the user
explicitly opened it with the folder picker. API calls that read or modify a
run accept only known folders, so a page cannot ask the agent to read
arbitrary paths.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.generic.library import local_data_dir, user_data_dir
from src.generic.runstore import current_counts, has_run, read_summary

# Recent results the list keeps (a run whose AI batch is still waiting is never dropped: the owner
# processes many batches and waits for their AI answers on the Results screen).
MAX_ENTRIES = 200


def _waiting(folder: str) -> bool:
    try:
        from agent.ai_batches import active, read_state

        return active(read_state(Path(folder)))
    except Exception:
        return False


def _key(path: Path | str) -> str:
    return os.path.normcase(os.path.normpath(os.path.realpath(os.path.abspath(str(path)))))


class RunRegistry:
    def __init__(self, path: Optional[Path] = None) -> None:
        self.path = Path(path) if path else local_data_dir() / "recent_runs.json"
        if path is None and not self.path.exists():
            old = user_data_dir() / "recent_runs.json"
            if old != self.path and old.is_file():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with old.open("rb") as source, self.path.open("xb") as target:
                        shutil.copyfileobj(source, target)
                except FileExistsError:
                    pass  # Another agent copied it first; keep the local record.
        self._lock = threading.RLock()

    def _load(self) -> List[Dict[str, Any]]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return [item for item in payload if isinstance(item, dict) and item.get("dir")]
        except (OSError, ValueError, TypeError):
            return []

    def _save(self, entries: List[Dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._keep_damaged()
        # A temp name of its own: two agents sharing the folder never write the same temp file
        # (inspection U12, 24 Oct 2026).
        temp = self.path.with_name(f"{self.path.stem}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            kept = entries[:MAX_ENTRIES] + [item for item in entries[MAX_ENTRIES:] if _waiting(item["dir"])]
            temp.write_text(json.dumps(kept, indent=1, ensure_ascii=False), encoding="utf-8")
            # Windows refuses a replace while another agent reads the list at that instant: tried again briefly.
            for attempt in range(10):
                try:
                    os.replace(temp, self.path)
                    break
                except PermissionError:
                    if attempt == 9:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        finally:
            temp.unlink(missing_ok=True)

    def _keep_damaged(self) -> None:
        """A registry that cannot be read is kept as ``<name>.bad.json`` before it is replaced,
        instead of disappearing silently (inspection U12)."""
        try:
            json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError):
            try:
                os.replace(self.path, self.path.with_name(f"{self.path.stem}.bad.json"))
            except OSError:
                pass

    def add(self, output_dir: Path | str) -> None:
        key = _key(output_dir)
        with self._lock:
            entries = [item for item in self._load() if _key(item["dir"]) != key]
            entries.insert(0, {"dir": str(Path(output_dir).resolve()), "opened": time.time()})
            self._save(entries)

    def remove(self, output_dir: Path | str) -> None:
        key = _key(output_dir)
        with self._lock:
            self._save([item for item in self._load() if _key(item["dir"]) != key])

    def dirs(self) -> List[str]:
        """Every batch folder on the list (most recent first)."""
        with self._lock:
            return [str(item["dir"]) for item in self._load()]

    def is_known(self, output_dir: Path | str) -> bool:
        key = _key(output_dir)
        with self._lock:
            return any(_key(item["dir"]) == key for item in self._load())

    def list(self) -> List[Dict[str, Any]]:
        from agent.ai_batches import brief, read_state

        items = []
        with self._lock:
            entries = self._load()
        for entry in entries:
            folder = Path(entry["dir"])
            if not has_run(folder):
                continue
            try:
                summary = read_summary(folder)
            except Exception:
                continue
            evaluation = folder / ".crator" / "evaluation_result.json"
            items.append(
                {
                    "dir": str(folder),
                    "name": folder.name,
                    # The batch's own name, typed on the Process or Results screen ("" when none).
                    "label": str(summary.get("label") or ""),
                    "template": summary.get("templateName"),
                    "templateId": summary.get("templateId"),
                    "created": summary.get("created"),
                    "counts": current_counts(folder, summary),
                    "rate": summary.get("sheetsPerMinute"),
                    "inputDir": summary.get("inputDir"),
                    "evaluated": evaluation.is_file(),
                    # Its Google batch (AI at half price), waiting or finished; None when it has none.
                    "aiBatch": brief(read_state(folder)),
                }
            )
        return items
