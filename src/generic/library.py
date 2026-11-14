"""Template library: built-in (packaged, read-only) + user (per-user data dir).

Built-ins live in ``<resource root>/templates/library/<id>/`` and are replaced
by application updates. User templates live in the per-user data directory so
in-app updates never touch them:

    Windows  %APPDATA%\\CRATOR\\templates\\<id>\\
    macOS    ~/Library/Application Support/CRATOR/UserData/templates/<id>/
    other    ~/.local/share/CRATOR/templates/<id>/
    override CRATOR_USER_DATA=<dir>  (tests, portable installs)

PC-bound and bulky data uses ``local_data_dir()``: on Windows,
``%LOCALAPPDATA%\\CRATOR`` holds licences, update work, agent work, logs, cache
and recent runs. Templates, drafts, design assets, print data and settings
stay in the user folder above. ``CRATOR_LOCAL_DATA`` overrides the local
folder; otherwise ``CRATOR_USER_DATA`` overrides both. Other platforms use
the same folder for both kinds of data.

Each template folder holds ``template.json`` (engine keys + ``crator`` block),
``omr_marker.jpg`` (when markers are used), optional ``reference.jpg`` (the
aligned sheet image shown in the drawer/review) and ``thumbnail.jpg``.
"""

from __future__ import annotations

import hashlib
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
from typing import Any, Callable, Dict, List, Optional

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, TemplateLocked, read_template, template_file, write_template
from src.generic.fields import (
    SCHEMA_VERSION,
    TemplateModelError,
    compile_template,
    import_legacy,
    light_marks_level,
    output_columns,
    question_columns,
    second_mark,
)
from src.generic.handwriting_plan import readers_summary

TEMPLATE_FILE = PLAIN_NAME
THUMBNAIL_FILE = "thumbnail.jpg"
REFERENCE_FILE = "reference.jpg"
MARKER_FILE = "omr_marker.jpg"
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ALLOWED_ASSET_SUFFIXES = {".jpg", ".jpeg", ".png", ".json", ".pdf", ".webp"}
MAX_IMPORT_BYTES = 60 * 1024 * 1024
_LOCK = threading.RLock()


def _sandboxed() -> None:
    """Under the test suite (``tests/conftest.py`` sets CRATOR_TEST_SANDBOX for the session and every process it
    starts), falling back to the user's real folders is an error: a test lost its data-folder override and would write
    the live data of the CRATOR installed on that computer."""
    if os.environ.get("CRATOR_TEST_SANDBOX") == "1":
        raise RuntimeError("A test reached the real CRATOR data folders: CRATOR_USER_DATA / CRATOR_LOCAL_DATA are not set.")


def user_data_dir() -> Path:
    override = os.environ.get("CRATOR_USER_DATA", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    _sandboxed()
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "CRATOR"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "CRATOR" / "UserData"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "CRATOR"


def local_data_dir() -> Path:
    override = os.environ.get("CRATOR_LOCAL_DATA", "").strip() or os.environ.get("CRATOR_USER_DATA", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    _sandboxed()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "CRATOR"
    return user_data_dir()


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return (slug or "template")[:56]


BACKUPS_FOLDER = "template-backups"  # beside the templates folder: earlier versions of a template, kept by hand or by an import


def file_revision(path: Path) -> str:
    """A template file's revision: the start of the SHA-256 of its bytes. Any write changes it (a save from the drawer,
    the Results screen's Column order, the designer, a script), whatever it does to the file's time."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


class TemplateChanged(Exception):
    """The template was saved elsewhere since the copy being saved was read (owner, 14 November 2026: an Edit template
    tab opened before the Results screen saved a column order wrote its old copy over it). ``revision``: the one now."""

    def __init__(self, revision: str) -> None:
        super().__init__("This template was changed since it was opened (in another tab or on the Results screen).")
        self.revision = revision


class TemplateExists(Exception):
    """An imported template has the name of one already here (``existing``: its summary)."""

    def __init__(self, existing: Dict[str, Any]) -> None:
        super().__init__(f"A template named “{existing.get('name')}” already exists.")
        self.existing = existing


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
            if (candidate / PLAIN_NAME).is_file() or (candidate / LOCKED_NAME).is_file():
                return candidate
        raise FileNotFoundError(f"Template '{template_id}' was not found")

    def is_builtin(self, template_id: str) -> bool:
        return self.folder(template_id).resolve().parent == self.builtin_root.resolve()

    def template_path(self, template_id: str) -> Path:
        return template_file(self.folder(template_id))

    # -- reading --------------------------------------------------------------

    def load(self, template_id: str) -> Dict[str, Any]:
        folder = self.folder(template_id)
        # utf-8-sig: templates edited in Notepad and similar editors may start with a BOM.
        document = read_template(folder)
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
            meta_compiled = meta
            questions, columns, problem = 0, [], str(exc)
        stat = template_file(folder).stat()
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
            "handwritingEngines": {
                engine: sum(1 for zone in zones if zone.get("kind") == "handwriting" and (zone.get("engine") or "gemini") == engine)
                for engine in ("gemini", "local")
            },
            # What the Process screen's handwriting choice can read (handwriting_plan).
            "handwritingReaders": readers_summary(meta_compiled),
            # Character boxes of the ICR zones (one handwritten character each).
            "icrBoxes": sum(int(zone.get("boxes") or 1) for zone in zones if zone.get("kind") == "icr"),
            "columns": len(columns),
            "hasThumbnail": (folder / THUMBNAIL_FILE).is_file(),
            "hasReference": (folder / REFERENCE_FILE).is_file(),
            "usesMarkers": any(p.get("name") == "CropOnMarkers" for p in document.get("preProcessors") or []),
            "hasDesign": bool(meta.get("design")),
            "problem": problem,
            "lightMarks": light_marks_level(meta),
            "secondMark": second_mark(meta),
            # What a save checks it is writing over (``save``'s ``base_revision``).
            "revision": file_revision(template_file(folder)),
            **({"locked": True} if template_file(folder).name == LOCKED_NAME else {}),
        }

    def list(self) -> List[Dict[str, Any]]:
        seen = set()
        items = []
        for root in (self.user_root, self.builtin_root):
            if not root.is_dir():
                continue
            for folder in sorted(root.iterdir()):
                if not ((folder / PLAIN_NAME).is_file() or (folder / LOCKED_NAME).is_file()) or folder.name in seen:
                    continue
                if not ID_PATTERN.match(folder.name):
                    continue
                seen.add(folder.name)
                try:
                    items.append(self.summary(folder.name))
                except Exception as exc:  # a broken user file must not hide the rest
                    items.append({"id": folder.name, "name": folder.name, "problem": str(exc)[:300], "builtin": root == self.builtin_root,
                                  **({"locked": True} if isinstance(exc, TemplateLocked) else {})})
        items.sort(key=lambda item: (not item.get("builtin", False), str(item.get("name", "")).lower()))
        return items

    # -- writing --------------------------------------------------------------

    def unique_name(self, name: str, numbered: Optional[Callable[[int], str]] = None) -> str:
        """``name``, or ``name (2)``, ``name (3)``... when another template already uses it.

        ``numbered(n)`` gives the n-th candidate instead (n = 2, 3 ...).
        """
        base = str(name or "Template").strip() or "Template"
        taken = set()
        for root in (self.user_root, self.builtin_root):
            if not root.is_dir():
                continue
            for folder in root.iterdir():
                try:
                    meta = read_template(folder).get("crator") or {}
                except (OSError, ValueError, AttributeError):
                    continue
                taken.add(str(meta.get("name") or "").strip().lower())
        candidate, counter = base, 2
        while candidate.lower() in taken:
            candidate = numbered(counter) if numbered else f"{base} ({counter})"
            counter += 1
        return candidate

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
        base_revision: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate, compile and store a user template. Returns its summary.

        ``assets`` maps file names (e.g. ``omr_marker.jpg``, ``reference.jpg``)
        to source files copied into the template folder before the engine
        validation runs, so a custom marker is in place when it is checked.

        ``base_revision`` (the drawer, owner 14 November 2026): the revision of the template the document was read
        from. When the file has another revision now (saved elsewhere meanwhile), nothing is written and
        ``TemplateChanged`` says the revision it has; without it the save writes as before.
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
                if existing is not None and base_revision is not None:
                    current = file_revision(template_file(existing))
                    if current != base_revision:
                        raise TemplateChanged(current)
            else:
                # A new template never shares its name with an existing one.
                document = dict(document, crator=dict(document["crator"], name=self.unique_name(document["crator"].get("name") or "Template")))
                template_id = self._new_id(document["crator"].get("name") or "template")
            compiled = compile_template(document)
            meta = compiled["crator"]
            meta["id"] = template_id
            meta.pop("builtin", None)
            meta["schema"] = SCHEMA_VERSION
            meta["updated"] = datetime.now(timezone.utc).isoformat()
            folder = self.user_root / template_id
            if "created" not in meta:
                # A design saved again from the designer arrives without it: keep the date the
                # template was first saved (inspection D10, 24 Oct 2026).
                try:
                    previous = (read_template(folder).get("crator") or {}).get("created")
                except Exception:
                    previous = None
                if isinstance(previous, str) and previous:
                    meta["created"] = previous
            meta.setdefault("created", meta["updated"])
            created = not folder.exists()
            folder.mkdir(parents=True, exist_ok=True)
            # Keep the current files so a save that fails validation changes nothing.
            backups: Dict[str, Optional[bytes]] = {}

            def remember(path: Path) -> None:
                if path.name not in backups:
                    backups[path.name] = path.read_bytes() if path.is_file() else None

            for name, source in (assets or {}).items():
                safe = Path(name).name
                if safe in (PLAIN_NAME, LOCKED_NAME) or Path(safe).suffix.lower() not in ALLOWED_ASSET_SUFFIXES or not Path(source).is_file():
                    continue
                remember(folder / safe)
                shutil.copyfile(source, folder / safe)
            remember(folder / MARKER_FILE)
            self._ensure_marker(compiled, folder)
            remember(folder / PLAIN_NAME)
            remember(folder / LOCKED_NAME)
            # Validate with the real engine loader so a saved template always runs.
            try:
                write_template(folder, compiled)
                self.validate_with_engine(template_id)
            except Exception:
                if created:
                    shutil.rmtree(folder, ignore_errors=True)
                else:
                    for name, data in backups.items():
                        target = folder / name
                        if data is None:
                            target.unlink(missing_ok=True)
                        else:
                            target.write_bytes(data)
                raise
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
        from src.engine import SheetTemplate, default_settings

        try:
            SheetTemplate(self.template_path(template_id), default_settings())
        except TemplateLocked:
            raise
        except Exception as exc:
            raise TemplateModelError(f"Template could not be loaded: {exc}") from None

    def duplicate(self, template_id: str, name: Optional[str] = None) -> Dict[str, Any]:
        with _LOCK:
            source = self.folder(template_id)
            document = self.load(template_id)
            if name:
                new_name = self.unique_name(name)
            else:
                # "Exam (copy)", then "Exam (copy 2)" ...; a copy of a copy counts on from "Exam".
                original = str(document["crator"].get("name") or template_id).strip()
                stem = re.sub(r"\s*\(copy(?: \d+)?\)$", "", original) or original
                new_name = self.unique_name(f"{stem} (copy)", lambda counter: f"{stem} (copy {counter})")
            new_id = self._new_id(new_name)
            target = self.user_root / new_id
            target.mkdir(parents=True, exist_ok=True)
            for item in source.iterdir():
                if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME):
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
        if name in (PLAIN_NAME, LOCKED_NAME):
            raise TemplateModelError("Save the template itself through the editor, not as an asset")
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
        from src.build_info import licensing_enforced

        if licensing_enforced():
            from src.licensing.client import LicenceError
            from src.licensing.runtime import process_manager

            if process_manager().status()["type"] == "demo":
                raise LicenceError("template_export_demo")
        folder = self.folder(template_id)
        if template_file(folder).name == LOCKED_NAME:
            raise TemplateLocked()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in sorted(folder.iterdir()):
                if item.is_file() and item.suffix.lower() in ALLOWED_ASSET_SUFFIXES:
                    archive.write(item, arcname=item.name)
        return buffer.getvalue()

    def same_name(self, name: str) -> List[str]:
        """Ids of this user's own templates called ``name`` (letter case and outer spaces aside), that an import can
        replace: built-in and locked templates are never replaced."""
        wanted = str(name or "").strip().lower()
        found: List[str] = []
        if not wanted or not self.user_root.is_dir():
            return found
        for folder in sorted(self.user_root.iterdir()):
            if not ID_PATTERN.match(folder.name) or not (folder / PLAIN_NAME).is_file() or (folder / LOCKED_NAME).is_file():
                continue
            try:
                meta = read_template(folder).get("crator") or {}
            except (OSError, ValueError, AttributeError):
                continue
            if str(meta.get("name") or "").strip().lower() == wanted:
                found.append(folder.name)
        return found

    def backup(self, template_id: str, reason: str) -> Path:
        """A copy of a user template's folder in ``template-backups`` (beside the templates folder), named
        ``<id> <reason> (<date and time>)``."""
        source = self.folder(template_id)
        root = self.user_root.parent / BACKUPS_FOLDER
        root.mkdir(parents=True, exist_ok=True)
        base = f"{template_id} {reason} ({datetime.now():%d %b %Y %H.%M.%S})".replace(":", ".")
        target, counter = root / base, 2
        while target.exists():
            target = root / f"{base} ({counter})"
            counter += 1
        shutil.copytree(source, target)
        return target

    def _replace(self, template_id: str, document: Dict[str, Any], files: Path) -> Dict[str, Any]:
        """The imported template in place of ``template_id``, keeping its id (batches and the Process page keep
        pointing at it): the old folder goes to ``template-backups`` first and comes back if the new one does not
        save."""
        folder = self.folder(template_id)
        backup = self.backup(template_id, "before import")
        kept = {item.name: item.read_bytes() for item in folder.iterdir() if item.is_file()}
        try:
            for item in folder.iterdir():
                if item.is_file():
                    item.unlink()
            for item in files.iterdir():
                if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME):
                    shutil.copy2(item, folder / item.name)
            summary = self.save(document, template_id)
        except Exception:
            for item in folder.iterdir():
                if item.is_file():
                    item.unlink()
            for name, data in kept.items():
                (folder / name).write_bytes(data)
            raise
        summary["replaced"] = True
        summary["backup"] = str(backup)
        return summary

    def import_file(self, filename: str, data: bytes, on_existing: str = "keep", replace_id: Optional[str] = None) -> Dict[str, Any]:
        """Import a template file (.zip export, template.json, .locked). ``on_existing`` (owner, 14 November 2026: a
        template brought to the office PCs again should not become "Final_Template (2)"): ``"keep"`` (the default) adds
        it under a free name, as always; ``"ask"`` raises ``TemplateExists`` when one of the user's templates has its
        name; ``"replace"`` puts it in place of ``replace_id`` (which must have its name), keeping that id, with the
        previous version in ``template-backups``."""
        if on_existing not in ("keep", "ask", "replace"):
            raise TemplateModelError("on_existing must be keep, ask or replace")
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
                        if (member.suffix.lower() not in ALLOWED_ASSET_SUFFIXES and member.name != LOCKED_NAME) or info.file_size > MAX_IMPORT_BYTES:
                            continue
                        (temp / member.name).write_bytes(archive.read(info))
            elif suffix == ".json":
                (temp / TEMPLATE_FILE).write_bytes(data)
            elif suffix == ".locked":
                (temp / LOCKED_NAME).write_bytes(data)
            else:
                raise TemplateModelError("Import a CRATOR template .zip or a template.json file")
            try:
                imported_path = template_file(temp)
            except FileNotFoundError:
                raise TemplateModelError("The archive has no template.json")
            try:
                document = read_template(imported_path)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise TemplateModelError(f"template.json is not valid JSON ({exc.__class__.__name__}: line {getattr(exc, 'lineno', '?')}).") from None
            if not isinstance(document, dict):
                raise TemplateModelError("template.json must contain a JSON object, not a list or a value.")
            if "crator" not in document:
                stem = Path(filename).stem
                # An OMRChecker "template.json" is named after its folder/zip, not "Template".
                label = stem if stem.lower() != "template" else "Imported template"
                try:
                    document = import_legacy(document, name=label.replace("_", " ").title())
                except (TemplateModelError, KeyError, TypeError, ValueError, AttributeError) as exc:
                    raise TemplateModelError(f"This does not look like an OMR template ({exc}).") from None
            document["crator"].pop("id", None)
            document["crator"].pop("builtin", None)
            if on_existing != "keep":
                name = str(document["crator"].get("name") or Path(filename).stem).strip()
                same = self.same_name(name)
                if on_existing == "replace":
                    if not replace_id or replace_id not in same:
                        raise TemplateModelError(f"There is no template called “{name}” to replace: import it as a new template.")
                    document["crator"]["name"] = name
                    with _LOCK:
                        return self._replace(replace_id, document, temp)
                if same:
                    raise TemplateExists(self.summary(same[0]))
            document["crator"]["name"] = self.unique_name(document["crator"].get("name") or Path(filename).stem)
            new_id = self._new_id(document["crator"].get("name") or Path(filename).stem)
            folder = self.user_root / new_id
            folder.mkdir(parents=True, exist_ok=True)
            for item in temp.iterdir():
                if item.name not in (PLAIN_NAME, LOCKED_NAME):
                    shutil.copy2(item, folder / item.name)
            try:
                return self.save(document, new_id)
            except Exception:
                shutil.rmtree(folder, ignore_errors=True)
                raise
