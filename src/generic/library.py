"""Template library: built-in (packaged, read-only) + user (per-user data dir).

Built-ins live in ``<resource root>/templates/library/<id>/`` and are replaced
by application updates. User templates live in the per-user data directory so
in-app updates never touch them:

    Windows  %APPDATA%\\CRATOR\\templates\\<id>\\
    macOS    ~/Library/Application Support/CRATOR/UserData/templates/<id>/
    other    ~/.local/share/CRATOR/templates/<id>/
    override CRATOR_USER_DATA=<dir>  (tests, portable installs)

Each template folder holds ``template.json`` (engine keys + ``crator`` block),
``omr_marker.jpg`` (when markers are used), optional ``reference.jpg`` (the
aligned sheet image shown in the drawer/review) and ``thumbnail.jpg``.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.generic.fields import (
    SCHEMA_VERSION,
    TemplateModelError,
    compile_template,
    import_legacy,
    output_columns,
    question_columns,
)

TEMPLATE_FILE = "template.json"
THUMBNAIL_FILE = "thumbnail.jpg"
REFERENCE_FILE = "reference.jpg"
MARKER_FILE = "omr_marker.jpg"
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ALLOWED_ASSET_SUFFIXES = {".jpg", ".jpeg", ".png", ".json", ".pdf", ".webp"}
MAX_IMPORT_BYTES = 60 * 1024 * 1024
_LOCK = threading.RLock()


def user_data_dir() -> Path:
    override = os.environ.get("CRATOR_USER_DATA", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "CRATOR"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "CRATOR" / "UserData"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "CRATOR"


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return (slug or "template")[:56]


class TemplateLibrary:
    def __init__(self, builtin_root: Path, user_root: Optional[Path] = None) -> None:
        self.builtin_root = Path(builtin_root)
        self.user_root = Path(user_root) if user_root else user_data_dir() / "templates"

    # -- locating -------------------------------------------------------------

    def _candidates(self, template_id: str) -> List[Path]:
        if not ID_PATTERN.match(str(template_id or "")):
            raise TemplateModelError(f"Invalid template id '{template_id}'")
        return [self.user_root / template_id, self.builtin_root / template_id]

    def folder(self, template_id: str) -> Path:
        for candidate in self._candidates(template_id):
            if (candidate / TEMPLATE_FILE).is_file():
                return candidate
        raise FileNotFoundError(f"Template '{template_id}' was not found")

    def is_builtin(self, template_id: str) -> bool:
        return self.folder(template_id).resolve().parent == self.builtin_root.resolve()

    def template_path(self, template_id: str) -> Path:
        return self.folder(template_id) / TEMPLATE_FILE

    # -- reading --------------------------------------------------------------

    def load(self, template_id: str) -> Dict[str, Any]:
        folder = self.folder(template_id)
        document = json.loads((folder / TEMPLATE_FILE).read_text(encoding="utf-8"))
        if "crator" not in document:
            document = import_legacy(document, name=template_id.replace("-", " ").title())
        document["crator"]["id"] = template_id
        document["crator"]["builtin"] = folder.resolve().parent == self.builtin_root.resolve()
        return document

    def summary(self, template_id: str) -> Dict[str, Any]:
        folder = self.folder(template_id)
        document = self.load(template_id)
        meta = document["crator"]
        try:
            compiled = compile_template(document)
            meta_compiled = compiled["crator"]
            questions = len(question_columns(meta_compiled))
            columns = output_columns(meta_compiled)
            problem = None
        except TemplateModelError as exc:
            questions, columns, problem = 0, [], str(exc)
        stat = (folder / TEMPLATE_FILE).stat()
        zones = meta.get("zones") or []
        return {
            "id": template_id,
            "name": meta.get("name") or template_id,
            "description": meta.get("description") or "",
            "builtin": bool(meta.get("builtin")),
            "source": meta.get("source") or "legacy",
            "updated": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            "pageDimensions": document.get("pageDimensions"),
            "questions": questions,
            "fields": len(meta.get("fields") or []),
            "zones": {kind: sum(1 for zone in zones if zone.get("kind") == kind) for kind in ("barcode", "qr", "icr", "handwriting", "image")},
            "columns": len(columns),
            "hasThumbnail": (folder / THUMBNAIL_FILE).is_file(),
            "hasReference": (folder / REFERENCE_FILE).is_file(),
            "usesMarkers": any(p.get("name") == "CropOnMarkers" for p in document.get("preProcessors") or []),
            "hasDesign": bool(meta.get("design")),
            "problem": problem,
        }

    def list(self) -> List[Dict[str, Any]]:
        seen = set()
        items = []
        for root in (self.user_root, self.builtin_root):
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if not (folder / TEMPLATE_FILE).is_file() or folder.name in seen:
                    continue
                if not ID_PATTERN.match(folder.name):
                    continue
                seen.add(folder.name)
                try:
                    items.append(self.summary(folder.name))
                except Exception as exc:  # a broken user file must not hide the rest
                    items.append({"id": folder.name, "name": folder.name, "problem": str(exc)[:300], "builtin": root == self.builtin_root})
        items.sort(key=lambda item: (not item.get("builtin", False), str(item.get("name", "")).lower()))
        return items

    # -- writing --------------------------------------------------------------

    def _new_id(self, name: str) -> str:
        base = slugify(name)
        candidate = base
        index = 2
        while (self.user_root / candidate).exists() or (self.builtin_root / candidate).exists():
            candidate = f"{base}-{index}"
            index += 1
        return candidate

    def save(
        self,
        document: Dict[str, Any],
        template_id: Optional[str] = None,
        assets: Optional[Dict[str, Path]] = None,
    ) -> Dict[str, Any]:
        """Validate, compile and store a user template. Returns its summary.

        ``assets`` maps file names (e.g. ``omr_marker.jpg``, ``reference.jpg``)
        to source files copied into the template folder before the engine
        validation runs, so a custom marker is in place when it is checked.
        """
        if not isinstance(document, dict) or "crator" not in document:
            raise TemplateModelError("Template must contain a 'crator' block")
        with _LOCK:
            if template_id:
                existing = None
                try:
                    existing = self.folder(template_id)
                except FileNotFoundError:
                    pass
                if existing is not None and existing.resolve().parent == self.builtin_root.resolve():
                    raise TemplateModelError("Built-in templates are read-only. Duplicate it to make changes.")
            else:
                template_id = self._new_id(document["crator"].get("name") or "template")
            compiled = compile_template(document)
            meta = compiled["crator"]
            meta["id"] = template_id
            meta.pop("builtin", None)
            meta["schema"] = SCHEMA_VERSION
            meta["updated"] = datetime.now(timezone.utc).isoformat()
            meta.setdefault("created", meta["updated"])
            folder = self.user_root / template_id
            folder.mkdir(parents=True, exist_ok=True)
            for name, source in (assets or {}).items():
                safe = Path(name).name
                if Path(safe).suffix.lower() not in ALLOWED_ASSET_SUFFIXES or not Path(source).is_file():
                    continue
                shutil.copyfile(source, folder / safe)
            self._ensure_marker(compiled, folder)
            temp = folder / (TEMPLATE_FILE + ".tmp")
            temp.write_text(json.dumps(compiled, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(temp, folder / TEMPLATE_FILE)
            # Validate with the real engine loader so a saved template always runs.
            self.validate_with_engine(template_id)
            try:
                from src.generic.thumbnails import render_thumbnail

                render_thumbnail(folder)
            except Exception:
                pass
        return self.summary(template_id)

    def _ensure_marker(self, document: Dict[str, Any], folder: Path) -> None:
        for processor in document.get("preProcessors") or []:
            if processor.get("name") != "CropOnMarkers":
                continue
            relative = (processor.get("options") or {}).get("relativePath") or MARKER_FILE
            target = folder / relative
            if target.exists():
                continue
            default_marker = self.builtin_root.parent / MARKER_FILE
            if default_marker.exists():
                shutil.copyfile(default_marker, target)

    def validate_with_engine(self, template_id: str) -> None:
        from dotmap import DotMap
        from copy import deepcopy

        from src.defaults import CONFIG_DEFAULTS
        from src.template import Template

        config = DotMap(deepcopy(CONFIG_DEFAULTS.toDict()), _dynamic=False)
        try:
            Template(self.template_path(template_id), config)
        except SystemExit as exc:
            raise TemplateModelError(f"Template could not be loaded (marker missing?): {exc}") from None
        except Exception as exc:
            raise TemplateModelError(f"Template could not be loaded: {exc}") from None

    def duplicate(self, template_id: str, name: Optional[str] = None) -> Dict[str, Any]:
        with _LOCK:
            source = self.folder(template_id)
            document = self.load(template_id)
            new_name = name or f"{document['crator'].get('name') or template_id} (copy)"
            new_id = self._new_id(new_name)
            target = self.user_root / new_id
            target.mkdir(parents=True, exist_ok=True)
            for item in source.iterdir():
                if item.is_file() and item.name != TEMPLATE_FILE:
                    shutil.copy2(item, target / item.name)
            document["crator"]["name"] = new_name
            document["crator"].pop("builtin", None)
            document["crator"].pop("created", None)
            if document["crator"].get("source") == "legacy":
                document["crator"]["source"] = "legacy"
            return self.save(document, new_id)

    def delete(self, template_id: str) -> None:
        with _LOCK:
            folder = self.folder(template_id)
            if folder.resolve().parent != self.user_root.resolve():
                raise TemplateModelError("Built-in templates cannot be deleted")
            shutil.rmtree(folder)

    def save_asset(self, template_id: str, name: str, data: bytes) -> Path:
        name = Path(name).name
        if Path(name).suffix.lower() not in ALLOWED_ASSET_SUFFIXES:
            raise TemplateModelError("Unsupported template asset type")
        folder = self.folder(template_id)
        if folder.resolve().parent != self.user_root.resolve():
            raise TemplateModelError("Built-in templates are read-only")
        target = folder / name
        temp = folder / (name + ".tmp")
        temp.write_bytes(data)
        os.replace(temp, target)
        return target

    # -- import / export ------------------------------------------------------

    def export_zip(self, template_id: str) -> bytes:
        folder = self.folder(template_id)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in sorted(folder.iterdir()):
                if item.is_file() and item.suffix.lower() in ALLOWED_ASSET_SUFFIXES:
                    archive.write(item, arcname=item.name)
        return buffer.getvalue()

    def import_file(self, filename: str, data: bytes) -> Dict[str, Any]:
        if len(data) > MAX_IMPORT_BYTES:
            raise TemplateModelError("Template file is too large")
        suffix = Path(filename).suffix.lower()
        with tempfile.TemporaryDirectory(prefix="crator_import_") as temp_name:
            temp = Path(temp_name)
            if suffix == ".zip":
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    for info in archive.infolist():
                        member = Path(info.filename)
                        if info.is_dir() or member.is_absolute() or ".." in member.parts:
                            continue
                        if member.suffix.lower() not in ALLOWED_ASSET_SUFFIXES or info.file_size > MAX_IMPORT_BYTES:
                            continue
                        (temp / member.name).write_bytes(archive.read(info))
            elif suffix == ".json":
                (temp / TEMPLATE_FILE).write_bytes(data)
            else:
                raise TemplateModelError("Import a CRATOR template .zip or a template.json file")
            template_file = temp / TEMPLATE_FILE
            if not template_file.is_file():
                raise TemplateModelError("The archive has no template.json")
            document = json.loads(template_file.read_text(encoding="utf-8"))
            if "crator" not in document:
                document = import_legacy(document, name=Path(filename).stem.replace("_", " ").title())
            document["crator"].pop("id", None)
            document["crator"].pop("builtin", None)
            new_id = self._new_id(document["crator"].get("name") or Path(filename).stem)
            folder = self.user_root / new_id
            folder.mkdir(parents=True, exist_ok=True)
            for item in temp.iterdir():
                if item.name != TEMPLATE_FILE:
                    shutil.copy2(item, folder / item.name)
            try:
                return self.save(document, new_id)
            except Exception:
                shutil.rmtree(folder, ignore_errors=True)
                raise
