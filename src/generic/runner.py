"""High-throughput batch runner for CRATOR generic templates.

Pipeline per sheet (its own Template instance per thread):

    imread (grayscale) -> resize + marker alignment (transform tracked)
      -> bubble reading (unchanged core, no annotated image)
      -> barcode/QR/ICR zones cut from the ORIGINAL scan via the transform
      -> assemble values + review issues

Parallelism: Python's GIL caps a single process at roughly 12 useful
threads, so large batches use a pool of worker processes, each running a few
threads ("hybrid" plan). Nothing is serialized across workers during sheet
work. Each record is written as soon as it is read (record_sink.py) and the
record is put in sorted input order at the end, so every plan (1 thread,
N threads, P processes x T threads) produces identical files. If the process
pool cannot start, the run falls back to threads.
"""

from __future__ import annotations

import hashlib
import json
import math
import multiprocessing
import os
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import cv2
import numpy as np

from src.engine.template_documents import (
    LOCKED_NAME, PLAIN_NAME, TemplateCodec, read_template, register_codec, registered_codec, template_file, write_template,
)
from src.generic import geometry
from src.generic.assemble import assemble_values, issue, legacy_values, sheet_status
from src.generic.fields import compile_template, intelligence_columns, output_columns
from src.generic.form_check import check_form
from src.generic.frame_check import LazyReference, check_frame, confirms
from src.generic.record_sink import RecordSink
from src.generic.zones import read_code_zone

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
RUN_DIR_NAME = ".crator"
RUN_FORMAT_VERSION = 1
CHUNK_SIZE = 8
MIN_SHEETS_FOR_PROCESSES = 48
MAX_PROCESSES = 12
# Left in the handwriting stage folder by the agent when the reader is stopped (SheetProcessor._reader_stopped).
HW_STAGE_STOPPED = ".reader-stopped"


def emit(event: str) -> None:
    """One physical, unformatted line for the agent's progress parser."""
    print(str(event).replace("\r", " ").replace("\n", " "), flush=True)


# ---------------------------------------------------------------------------
# Discovery
# ---------------------------------------------------------------------------


def discover_sheets(input_dir: Path, exclude: Sequence[Path] = (), skip_dir: Optional[Callable[[Path], bool]] = None) -> List[Path]:
    """The sheets of a scans folder, in reading order (``sheet_list.list_sheets``: no file opened; ``skip_dir`` leaves
    folders out, ADR-056). Without a ``skip_dir`` the seam's rule for a scans folder applies (``run_hooks.skip_dir_for``:
    Processed_files / Error_files are left out, ADR-057), so every count agrees with what the run reads (the demo ticket's
    count, the agent's count, ``bundles.plan_batch`` without its sheets)."""
    from src.generic.sheet_list import list_sheets

    if skip_dir is None:
        from src.generic.run_hooks import skip_dir_for

        skip_dir = skip_dir_for(input_dir)
    return list_sheets(input_dir, exclude, skip_dir)


# ---------------------------------------------------------------------------
# Template + config preparation
# ---------------------------------------------------------------------------


def scan_fingerprint(path: object) -> str:
    """File size and modification time of a scan ("" when it cannot be read): it
    changes when the file is replaced or edited."""
    try:
        stat = os.stat(path)
    except OSError:
        return ""
    return f"{stat.st_size:x}-{stat.st_mtime_ns:x}"


def load_template_document(template_path: Path) -> Dict[str, Any]:
    return read_template(template_path)


_HASH_LOCAL = threading.local()


def image_sha256(path: Path) -> str:
    """Hash scan bytes separately from decoding, including readable error sheets."""
    digest = hashlib.sha256()
    buffer = getattr(_HASH_LOCAL, "buffer", None)
    if buffer is None:
        # Reuse one chunk per sheet-reading thread; allocating a megabyte twice
        # for every small scan costs more than hashing its content.
        buffer = memoryview(bytearray(1024 * 1024))
        _HASH_LOCAL.buffer = buffer
    try:
        with path.open("rb", buffering=0) as handle:
            while True:
                size = handle.readinto(buffer)
                if not size:
                    break
                digest.update(buffer[:size])
    except OSError:
        return ""
    return digest.hexdigest()


def processing_dimensions(document: Dict[str, Any]) -> Optional[List[int]]:
    processing = (document.get("crator") or {}).get("processing") or {}
    try:
        width = int(processing.get("width") or 0)
        height = int(processing.get("height") or 0)
    except (TypeError, ValueError):
        return None
    if width >= 200 and height >= 200:
        return [width, height]
    return None


# The disc a drawer template's bubbles are read on, as a share of the box: inside the printed line (the
# owner's batches: the line at 0.30-0.32 of the box, centred within 1.5 px; src/engine/marks.py).
DRAWER_DISC = 0.30


def build_tuning_config(template_dir: Path, document: Dict[str, Any], resource_config: Optional[Path] = None):
    """Batch tuning config: template config.json > resource config > defaults.

    The template's Light marks level (``crator.review.lightMarks``) decides
    the ``light_marks`` section: off for Standard, else that level's limits.
    Second mark applies only to the engine labels of single-answer fields.
    """
    from src.engine.settings import LIGHT_MARK_LEVELS, default_settings, load_settings
    from src.generic.fields import engine_labels, light_marks_level, second_mark

    candidates = [Path(template_dir) / "config.json"]
    if resource_config is not None:
        candidates.append(Path(resource_config))
    config = None
    for candidate in candidates:
        if candidate.exists():
            config = load_settings(candidate)
            break
    if config is None:
        config = default_settings()
    dims = processing_dimensions(document)
    if dims:
        config.dimensions.processing_width = dims[0]
        config.dimensions.processing_height = dims[1]
    level = light_marks_level(document.get("crator"))
    config.light_marks.enabled = level != "standard"
    for key, value in LIGHT_MARK_LEVELS.get(level, {}).items():
        config.light_marks[key] = value
    meta = document.get("crator") or {}
    # A drawer template's boxes are about 1.4x the printed circle (auto-detect's BOX_MARGIN): read inside the
    # circle (owner, 4 November 2026). Designer boxes are the circle itself; legacy templates keep their box.
    config.reading = {"DISC": DRAWER_DISC if meta.get("source") == "drawer" else 0.0}
    mode = second_mark(meta)
    config.second_mark = {
        "MODE": mode,
        # Decide answers questions; a code's positions (a joined roll number, paper type or date) keep
        # the ordinary reading, where two marks are flagged for a person.
        "SINGLE_LABELS": [
            label for field in meta.get("fields") or []
            if not field.get("multi") and not (mode == "decide" and field.get("join") is not None)
            for label in engine_labels(field)
        ],
    }
    return config


def snapshot_template(template_path: Path, destination: Path, *, protect: Optional[bool] = None) -> Path:
    """Copy the compiled template and its sibling assets into the run record."""
    template_path = template_file(template_path).resolve()
    source_dir = template_path.parent
    document = compile_template(load_template_document(template_path))
    destination.mkdir(parents=True, exist_ok=True)
    for item in source_dir.iterdir():
        if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME, template_path.name) and item.stat().st_size <= 25 * 1024 * 1024:
            shutil.copy2(item, destination / item.name)
    return write_template(destination, document, protect=True if template_path.name == LOCKED_NAME else protect)


# ---------------------------------------------------------------------------
# Crop validation
# ---------------------------------------------------------------------------


def _quad_is_plausible(centres: Optional[Sequence[Sequence[float]]]) -> bool:
    """Reject marker quadrilaterals that are badly skewed (false markers)."""
    if not centres or len(centres) != 4:
        return True
    from src.engine.imaging import corners_in_order

    ordered = corners_in_order(np.asarray(centres, dtype=np.float32))
    for index in range(4):
        previous_point = ordered[index - 1]
        point = ordered[index]
        next_point = ordered[(index + 1) % 4]
        first = previous_point - point
        second = next_point - point
        norms = float(np.linalg.norm(first) * np.linalg.norm(second))
        if norms <= 1e-6:
            return False
        cosine = float(np.dot(first, second)) / norms
        if abs(cosine) > math.cos(math.radians(62)):  # corner angle outside 62..118 degrees
            return False
    return True


def generic_crop_is_valid(
    image: np.ndarray,
    page_dimensions: Sequence[int],
    marker_centres: Optional[Sequence[Sequence[float]]] = None,
) -> bool:
    """Content-agnostic sanity check for a marker crop (any page orientation)."""
    if image is None or image.size == 0:
        return False
    height, width = image.shape[:2]
    if height < 64 or width < 64:
        return False
    expected = float(page_dimensions[1]) / float(page_dimensions[0])
    actual = float(height) / float(width)
    if not (expected * 0.7 <= actual <= expected * 1.43):
        return False
    if not _quad_is_plausible(marker_centres):
        return False
    return float(np.std(image)) >= 10.0


MARKER_REPAIRS = 4  # one per corner (MarkerCrop.repairs)


def straighten_checked(template, image: np.ndarray, source: object, *, uses_markers: bool, legacy: bool,
                       page_dimensions: Sequence[int], reference: LazyReference):
    """Straighten a sheet as every reader does: ``(sheet or None, frame action, detail)``: the frame
    (``_straighten_frame``), then the upside-down test against the template's picture (src/generic/orientation.py,
    ADR-063): a sheet scanned turned 180 degrees is straightened again from the scan turned, and its matrix takes
    the turn (``sheet.turned``), so it is read exactly as if it had been scanned upright."""
    from src.generic import orientation

    def frame(picture: np.ndarray, first: Optional[list] = None):
        return _straighten_frame(template, picture, source, uses_markers=uses_markers, legacy=legacy,
                                 page_dimensions=page_dimensions, reference=reference, first=first)

    prepared = reference.orientation() if hasattr(reference, "orientation") else None
    first: list = []
    found = frame(image, first)
    return orientation.settle(found, image, frame, prepared, first[0] if first else None)


def _straighten_frame(template, image: np.ndarray, source: object, *, uses_markers: bool, legacy: bool,
                      page_dimensions: Sequence[int], reference: LazyReference, first: Optional[list] = None):
    """Straighten a sheet as every reader does: ``(sheet or None, frame action, detail)``.

    A marker frame must pass the crop check (``is_valid_crop`` for a legacy template, else
    ``generic_crop_is_valid``) and the frame check (``check_frame``: ok, flag or refuse).
    When it fails or is only flagged, a corner may have matched a filled bubble instead of its
    marker: the marker step's repaired frames are tried in turn (``MarkerCrop.repairs``: one
    corner moved to a match as strong as the other three where they put it), and the first
    that passes both checks with "ok" and lines up with the template's print (``confirms``)
    is used; without one, a flagged frame is kept as it was. The print test is what keeps a
    template that does not fit the batch refused: the built-in olympiad template squared up
    on junior sheets, or a template drawn on another sheet design, while their print does
    not line up (owner's EBJR002 and MBDL001 batches, 1 November 2026). A template without
    a picture of its sheet gets no repairs.
    """
    def crop_valid(sheet) -> bool:
        if legacy:
            from src.generic.crop_check import is_valid_crop

            return is_valid_crop(sheet.page)
        return generic_crop_is_valid(sheet.page, page_dimensions, sheet.marker_centres)

    # One marker search per sheet: the repairs below reuse it (MarkerCrop.apply ``memo``).
    memo: Dict[int, Dict[str, Any]] = {}
    straightened = template.straighten(image, source, memo=memo)
    if first is not None and straightened is not None:
        first.append(straightened)  # the frame found, even when refused below (the upside-down test, ADR-063)
    if straightened is None or not uses_markers:
        return straightened, "ok", ""
    action, detail = "ok", ""
    if crop_valid(straightened):
        action, detail = check_frame(straightened, reference)
        if action == "ok":
            return straightened, action, detail
    for repair in range(1, MARKER_REPAIRS + 1):
        repaired = template.straighten(image, source, repair=repair, memo=memo)
        if repaired is None:
            break
        # The same three tests, cheapest first (the legacy crop check takes about 17 ms, the other
        # two under 1 ms and most repairs fail them): the answer is the same, found sooner.
        if check_frame(repaired, reference)[0] == "ok" and confirms(repaired, reference) and crop_valid(repaired):
            return repaired, "ok", ""
    if action == "flag":
        return straightened, action, detail
    return None, action, detail


# ---------------------------------------------------------------------------
# Per-sheet processing (shared by threads and worker processes)
# ---------------------------------------------------------------------------


class SheetProcessor:
    """Reads single sheets. Rebuilt from plain arguments inside each worker process."""

    def __init__(
        self,
        snapshot_path: str,
        template_source_dir: str,
        resource_config: Optional[str],
        input_dir: str,
        output_dir: str,
        read_zones: bool = True,
        local_icr: bool = True,
        save_zone_images: bool = True,
        profile: bool = False,
        hw_stage: Optional[str] = None,
        marker_hint: Optional[float] = None,
    ) -> None:
        self.args = (
            snapshot_path,
            template_source_dir,
            resource_config,
            input_dir,
            output_dir,
            read_zones,
            local_icr,
            save_zone_images,
            profile,
            hw_stage,
            marker_hint,
        )
        self.snapshot_path = Path(snapshot_path)
        self._frame_reference = LazyReference(self.snapshot_path.parent, Path(template_source_dir))
        self.input_dir = Path(input_dir)
        self.output_dir = Path(output_dir)
        self.read_zones = read_zones
        self.save_zone_images = save_zone_images
        self.profile = profile
        document = load_template_document(self.snapshot_path)
        self.meta = document.get("crator")
        self.page_dimensions = [int(document["pageDimensions"][0]), int(document["pageDimensions"][1])]
        self.tuning_config = build_tuning_config(Path(template_source_dir), document, resource_config and Path(resource_config))
        self.uses_markers = any(p.get("name") == "CropOnMarkers" for p in document.get("preProcessors", []))
        self.legacy_validation = bool(self.meta and self.meta.get("validation") == "legacy")
        zones = (self.meta or {}).get("zones", [])
        self.code_zones = [zone for zone in zones if zone["kind"] in ("barcode", "qr")]
        self.icr_zones = [zone for zone in zones if zone["kind"] == "icr"] if local_icr else []
        if self.icr_zones:
            from src.generic.model_assets import validate_encrypted_models

            validate_encrypted_models(group="icr")
        self.image_zones = [zone for zone in zones if zone["kind"] == "image"]
        # The correction window (ADR-064): every straightened sheet is checked here; its record row says the verdict.
        from src.generic.correction import CorrectionCheck

        self.correction = CorrectionCheck.for_template(self.meta, self.snapshot_path.parent, Path(template_source_dir))
        if self.correction is not None:  # its model (ADR-065), checked before any sheet is read
            from src.generic.model_assets import validate_encrypted_models

            validate_encrypted_models(group="correction")
        # A run with handwriting: leave how each sheet was straightened for the
        # handwriting reader, which then does not straighten it again
        # (src/generic/handwriting.py, "Sheets straightened by the bubble workers").
        self.hw_stage: Optional[Path] = None
        if hw_stage and any(zone["kind"] == "handwriting" for zone in zones):
            from src.generic.handwriting import write_stage, write_stage_failure

            self.hw_stage = Path(hw_stage)
            self.hw_stage.mkdir(parents=True, exist_ok=True)
            self._write_stage, self._write_stage_failure = write_stage, write_stage_failure
        self._local = threading.local()
        from src.engine import SheetTemplate

        # One template for every thread: straightening and reading keep no state between sheets.
        self._template = SheetTemplate(self.snapshot_path, self.tuning_config)
        self._template.set_marker_size_hint(marker_hint)
        self.exclude = [str(item) for item in self._template.excluded_files()]
        self.columns = output_columns(self.meta) if self.meta is not None else list(self._template.output_columns)
        # Second mark "decide": every sheet is read the ordinary way and by the policy (the in-house
        # "intelligence"; owner, 1 November 2026). ``values`` keep the ordinary reading, ``ai`` the
        # policy's answers of these columns with their own issues and status.
        self.intelligence = intelligence_columns(self.meta)
        self.raw_labels: List[str] = []
        if self.meta is not None:
            from src.generic.fields import engine_labels

            for field in self.meta.get("fields", []):
                if field.get("join") is not None:
                    self.raw_labels.extend(engine_labels(field))
            for group in self.meta.get("groups", []):
                self.raw_labels.extend(group["labels"])

    def template(self):
        return self._template

    def learn_marker_hint(self, sheets: Sequence[Path], tries: int = 3) -> Optional[float]:
        """The marker size of the first of ``sheets`` (in file order, at most ``tries``) that
        clearly shows its four markers; every later reading tries that size first (inspection
        P1). Learned from the batch itself, so the same batch always reads the same way."""
        if not self.uses_markers:
            return None
        for path in list(sheets)[:tries]:
            try:  # one bad file must never stop the batch: it is simply not used to learn the size
                image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
                factor = self._template.marker_size_hint(image) if image is not None else None
            except Exception:
                factor = None
            if factor is not None:
                self._template.set_marker_size_hint(factor)
                self.args = self.args[:-1] + (factor,)  # worker processes are rebuilt from args
                return factor
        return None

    def _icr(self):
        reader = getattr(self._local, "icr", None)
        if reader is None:
            from src.generic.icr import BoxedIcr

            reader = BoxedIcr.load()
            self._local.icr = reader
        return reader

    def _blank_values(self) -> Dict[str, str]:
        return {column: "" for column in self.columns}

    def _record(self, index: int, path: Path, **fields: Any) -> Dict[str, Any]:
        try:
            relative = str(path.relative_to(self.input_dir))
        except ValueError:
            relative = path.name
        # A hash prepared ahead of the readers is reused only while the file is unchanged.
        prepared = getattr(self._local, "image_hash", None)
        scan = scan_fingerprint(path)
        digest = prepared[0] if prepared is not None and prepared[1] == scan else image_sha256(path)
        record = {
            "i": index,
            "file": path.name,
            "rel": relative.replace("\\", "/"),
            "path": str(path),
            "folder": path.parent.name,
            "sha256": digest,
        }
        if scan:  # the scan as it was read: a later reading reuses M only while it is unchanged
            record["scan"] = scan
        record.update(fields)
        return record

    def _stage(self, path: Path, page_to_original: Optional[np.ndarray] = None) -> None:
        """Hand over how this sheet was straightened, or that it was not (never fails the sheet)."""
        if self.hw_stage is None or self._reader_stopped():
            return
        try:
            if page_to_original is not None:
                self._write_stage(self.hw_stage, path, self.page_dimensions, page_to_original)
                return
        except Exception:
            pass
        try:
            self._write_stage_failure(self.hw_stage, path)
        except Exception:
            pass

    def _reader_stopped(self) -> bool:
        """The handwriting reader was stopped ("Stop handwriting only": the agent leaves ``HW_STAGE_STOPPED`` in the
        stage folder): nothing reads what is handed over, so nothing more is (looked for once a second)."""
        now = time.monotonic()
        if now - getattr(self, "_stopped_checked", 0.0) < 1.0:
            return False
        self._stopped_checked = now
        if self.hw_stage is not None and (self.hw_stage / HW_STAGE_STOPPED).exists():
            self.hw_stage = None
            return True
        return False

    def align(self, image: np.ndarray, path: object):
        """``(sheet or None, frame action, detail)``: the scan straightened (``straighten_checked``) and its print compared
        with the template's (``check_form``). No sheet, or "flag": an error sheet. The look at the first sheets before
        a run (src/generic/form_look.py) asks this too, so the two never disagree about a sheet."""
        sheet, action, detail = straighten_checked(
            self._template, image, path, uses_markers=self.uses_markers, legacy=self.legacy_validation,
            page_dimensions=self.page_dimensions, reference=self._frame_reference,
        )
        if sheet is not None and self.uses_markers and action == "ok":
            # A square frame says nothing about the print: a sheet of another form is an error sheet too.
            action, detail = check_form(sheet, self._frame_reference, self._template)
        return sheet, action, detail

    def compares_print(self) -> bool:
        """Whether a sheet's print is compared with the template's at all: corner markers and a usable picture."""
        return self.uses_markers and self._frame_reference.orientation() is not None

    def process(self, index: int, path: Path, *, image_hash: Optional[Tuple[str, str]] = None) -> Dict[str, Any]:
        self._local.image_hash = image_hash
        try:
            return self._process(index, Path(path))
        except Exception as exc:  # one bad file must never stop the batch
            self._stage(Path(path))
            problems = [issue("", "unreadable", str(exc)[:200])]
            return self._record(index, Path(path), status="error", issues=problems, values=self._blank_values(), stats={}, zones={}, M=None)

    def _process(self, index: int, path: Path) -> Dict[str, Any]:
        timings: Dict[str, float] = {}
        started = time.perf_counter()
        template = self.template()
        image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if self.profile:
            timings["read"] = time.perf_counter() - started
        if image is None:
            self._stage(path)
            problems = [issue("", "unreadable")]
            return self._record(index, path, status="error", issues=problems, values=self._blank_values(), stats={}, zones={}, M=None)

        mark = time.perf_counter()
        straightened, frame_action, frame_detail = self.align(image, path)
        if self.profile:
            timings["align"] = time.perf_counter() - mark
        if straightened is None:
            self._stage(path)
            problems = [issue("", "no_markers", frame_detail if frame_action == "refuse" else "")]
            return self._record(
                index, path, status="error", issues=problems, values=self._blank_values(),
                stats={}, zones={}, M=None, size=[int(image.shape[1]), int(image.shape[0])],
            )

        mark = time.perf_counter()
        stats: Dict[str, Any] = {}
        response: Dict[str, str] = {}
        multi_marked = False
        normal = {"answers": {}, "stats": {}} if self.intelligence and template.blocks else None
        if template.blocks:
            response, multi_marked = template.read(straightened.page, stats, normal)
        if self.profile:
            timings["bubbles"] = time.perf_counter() - mark

        page_matrix = geometry.original_to_page(straightened.matrix, straightened.shape, self.page_dimensions)
        page_to_original = geometry.invert(page_matrix)
        if self.hw_stage is not None:
            self._stage(path, page_to_original)

        zone_results: Dict[str, Dict[str, Any]] = {}
        mark = time.perf_counter()
        if self.read_zones and page_to_original is not None:
            for zone in self.code_zones:
                zone_results[zone["id"]] = read_code_zone(image, page_to_original, zone, self.page_dimensions)
            if self.icr_zones:
                reader = self._icr()
                for zone in self.icr_zones:
                    zone_results[zone["id"]] = reader.read_zone(image, page_to_original, zone, self.page_dimensions)
            if self.save_zone_images:
                for zone in self.image_zones:
                    zone_results[zone["id"]] = self._save_zone_image(image, page_to_original, zone, path, index)
        if self.profile:
            timings["zones"] = time.perf_counter() - mark

        smart: Optional[Dict[str, Any]] = None
        if self.meta is not None and normal is not None:
            values, problems, light = assemble_values(self.meta, normal["answers"], normal["stats"], zone_results)
            smart_values, smart_problems, smart_light = assemble_values(self.meta, response, stats, zone_results)
            smart = {"values": {column: smart_values.get(column, "") for column in self.intelligence}, "issues": smart_problems, "light": smart_light}
            stats = normal["stats"]
            # A code's positions are read the same way in both readings.
            raw = {label: response.get(label, "") for label in self.raw_labels}
        elif self.meta is not None:
            values, problems, light = assemble_values(self.meta, response, stats, zone_results)
            # Joined grids (roll/name/date) and legacy groups only keep their
            # assembled value in ``values``; keep the per-column reads for the
            # review overlay and reviewer corrections.
            raw = {label: response.get(label, "") for label in self.raw_labels}
        else:
            values = legacy_values(template, response)
            problems = [issue("", "multi")] if multi_marked else []
            # A solid centre read in a one/two-option question is shown for checking here too (F23).
            problems += [issue(label, "centre_mark") for label, v in stats.items() if len(v) > 5 and v[5] and v[0]]
            light = []
            raw = {}
        if frame_action == "flag":
            problems.append(issue("", "frame_check", frame_detail))
            if smart is not None:
                smart["issues"].append(issue("", "frame_check", frame_detail))
        if smart is not None:
            smart["status"] = sheet_status(smart["issues"], error=frame_action == "flag")
        record = self._record(
            index,
            path,
            # In-house rule (owner, 27 October 2026): a sheet whose alignment is unsure is an error
            # like one without markers; its answers are kept here for the reviewer but not exported.
            status=sheet_status(problems, error=frame_action == "flag"),
            issues=problems,
            values=values,
            raw=raw,
            stats={label: [int(v[0]), float(v[1]), 1 if v[2] else 0] for label, v in stats.items()},
            zones={key: {k: v for k, v in result.items() if k in ("v", "fmt", "ok", "low")} for key, result in zone_results.items()},
            light=light,
            # Full precision: a later handwriting reading reuses it (src/generic/handwriting.py).
            M=geometry.matrix_to_list(page_to_original, digits=None),
            size=[int(image.shape[1]), int(image.shape[0])],
            **(self.correction.state(path, page_to_original) if self.correction is not None else {}),
        )
        if smart is not None:
            record["ai"] = smart
        if straightened.turned:
            record["turned"] = 1  # scanned upside down, read upright (ADR-063)
        elif straightened.orient is not None:
            record["orient"] = straightened.orient  # the upside-down test was not clear: read as scanned
        if self.profile:
            timings["total"] = time.perf_counter() - started
            record["t"] = {key: round(value * 1000, 2) for key, value in timings.items()}
        return record

    def _save_zone_image(self, image, page_to_original, zone, path: Path, index: int) -> Dict[str, Any]:
        from src.generic.zones import crop_zone

        crop = crop_zone(image, page_to_original, zone, self.page_dimensions, max_side=1200)
        folder = self.output_dir / "zone_images" / _safe_name(zone["name"])
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / f"{index + 1:06d}_{_safe_name(path.stem)}.jpg"
        cv2.imwrite(str(target), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return {"v": str(target.relative_to(self.output_dir)).replace("\\", "/"), "ok": True}


# -- worker-process entry points (module level so "spawn" can import them) ----

_WORKER_PROCESSOR: Optional[SheetProcessor] = None
_WORKER_POOL: Optional[ThreadPoolExecutor] = None


def _worker_init(
    processor_args: Tuple[Any, ...],
    threads: Union[int, Sequence[int]],
    codec: Optional[TemplateCodec] = None,
    slot: Optional[Any] = None,
) -> None:
    """Set up one worker process. ``threads`` is its thread count, or every process's share (``thread_shares``)
    with ``slot``, a shared counter that gives each process the next share as it starts."""
    global _WORKER_PROCESSOR, _WORKER_POOL
    from src.utils.power import keep_full_speed

    if not isinstance(threads, int):
        with slot.get_lock():
            index = slot.value
            slot.value += 1
        threads = threads[index] if index < len(threads) else min(threads)  # a replaced worker gets the smallest
    register_codec(codec)
    keep_full_speed()  # Windows: not throttled onto the efficiency cores (src/utils/power.py)
    try:
        cv2.setNumThreads(1)
    except Exception:
        pass
    _WORKER_PROCESSOR = SheetProcessor(*processor_args)
    _WORKER_POOL = ThreadPoolExecutor(max_workers=max(1, threads), thread_name_prefix="crator-omr")


def _worker_chunk(chunk: List[Tuple[int, str]]) -> List[Dict[str, Any]]:
    assert _WORKER_PROCESSOR is not None and _WORKER_POOL is not None
    prepared = [(index, Path(path), _prepare_image_hash(Path(path))) for index, path in chunk]
    return list(_WORKER_POOL.map(lambda item: _WORKER_PROCESSOR.process(item[0], item[1], image_hash=item[2]), prepared))


def _prepare_image_hash(path: Path) -> Tuple[str, str]:
    """Hash before threaded decoding, avoiding GIL contention with the OMR work."""
    return image_sha256(path), scan_fingerprint(path)


class _ImageHashAhead:
    """Prepare hashes in input order; readers take ready hashes without waiting."""

    def __init__(self, sheets: List[Path], only: Optional[Sequence[int]] = None) -> None:
        self._hashes: Dict[int, Tuple[str, str]] = {}
        self._lock = threading.Lock()
        self._stopped = threading.Event()
        items = list(enumerate(sheets)) if only is None else [(index, sheets[index]) for index in only]
        self._thread = threading.Thread(target=self._run, args=(items,), name="crator-hash", daemon=True)
        self._thread.start()

    def _run(self, items: List[Tuple[int, Path]]) -> None:
        for index, path in items:
            if self._stopped.is_set():
                break
            try:
                prepared = _prepare_image_hash(path)
            except Exception:  # prefetch is optional; the reader can hash this file itself
                continue
            with self._lock:
                if self._stopped.is_set():
                    break
                self._hashes[index] = prepared

    def take(self, index: int) -> Optional[Tuple[str, str]]:
        with self._lock:
            return self._hashes.pop(index, None)

    def stop(self) -> None:
        self._stopped.set()
        self._thread.join()
        self._hashes.clear()


def plan_parallelism(workers: int, total: int, override: Optional[str] = None) -> Tuple[int, int]:
    """Return ``(processes, threads)`` for a worker budget: ``threads`` in all, spread over the processes by
    ``thread_shares``, so an odd budget or one above ``2 * MAX_PROCESSES`` is used whole."""
    workers = max(1, int(workers))
    if override is not None and override.strip():
        try:
            forced = int(override)
        except ValueError:
            forced = -1
        if forced == 0 or forced == 1:
            return 1, workers
        if forced > 1:
            return forced, max(forced, workers)
    if workers < 4 or total < MIN_SHEETS_FOR_PROCESSES:
        return 1, workers
    return min(MAX_PROCESSES, max(2, workers // 2)), workers


def thread_shares(processes: int, threads: int) -> List[int]:
    """Threads of each worker process: ``threads`` in all (at least one each), the first ones one more."""
    base, extra = divmod(max(threads, processes), processes)
    return [base + 1] * extra + [base] * (processes - extra)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


class GenericRun:
    def __init__(
        self,
        input_dir: Path,
        output_dir: Path,
        template_path: Path,
        num_threads: int = 4,
        resource_config: Optional[Path] = None,
        read_zones: bool = True,
        local_icr: bool = True,
        save_zone_images: bool = True,
        progress: Callable[[str], None] = emit,
        profile: bool = False,
        allow_processes: bool = True,
        hw_stage: Optional[Path] = None,
        ticket_path: Optional[Path] = None,
        result_files: Optional[str] = None,
        sheet_list: Optional[Path] = None,
        run_id: Optional[str] = None,
    ) -> None:
        # The sheets to read, listed by the agent when the run started (sheet_list.write_sheet_list), and the
        # run's id for run.json (ADR-056); without them the scans folder is listed here and an id is made.
        self.sheet_list = Path(sheet_list) if sheet_list else None
        self.run_id = str(run_id or uuid.uuid4().hex)
        self.hw_stage = Path(hw_stage).resolve() if hw_stage else None
        # The handwriting reader's stage (``--hwStage`` is its "boxes" folder): its rows reach the record only in the
        # finish's first step, so the record says where they wait until then (review F2; set even when the reader stops).
        self.hw_stage_home = self.hw_stage.parent if self.hw_stage is not None else None
        self.ticket_path = ticket_path
        # "shared": the result files go to the output folder's CSV, Excel and Access folders, the record being
        # <output folder>/Batches/<batch> (SilverZone, 11 November 2026; src/generic/result_files.py).
        self.result_files = result_files or None
        self.demo_ticket = None
        self.demo_envelope = None
        self._demo_written = set()
        self.input_dir = Path(input_dir).resolve()
        self.output_dir = Path(output_dir).resolve()
        self.template_source = template_file(template_path).resolve()
        self.num_threads = max(1, int(num_threads or 1))
        self.resource_config = Path(resource_config) if resource_config else None
        self.read_zones = read_zones
        self.local_icr = local_icr
        self.save_zone_images = save_zone_images
        self.progress = progress
        self.profile = profile or os.environ.get("CRATOR_PROFILE") == "1"
        self.allow_processes = allow_processes
        # The record is built in a staging folder and swapped in only when the
        # run completes: a stopped or failed re-run never touches the previous
        # (possibly reviewed) results.
        self.final_dir = self.output_dir / RUN_DIR_NAME
        self.run_dir = self.output_dir / f"{RUN_DIR_NAME}.new"
        self.plan: Tuple[int, int] = (1, self.num_threads)

    def _prepare_run_dir(self) -> None:
        if self.run_dir.exists():
            shutil.rmtree(self.run_dir, ignore_errors=True)
        self.run_dir.mkdir(parents=True, exist_ok=True)

    def _commit_run_dir(self) -> None:
        """Swap the finished record in; the previous one becomes .crator.prev."""
        from .run_folders import swap_record

        said: List[bool] = []

        def waiting() -> None:
            if not said:
                said.append(True)
                # Every sheet is read: the Process screen says so, and its Stop asks once before throwing it away
                # (review F11; the stage "waiting_record" is what it looks for).
                self.progress("CRATOR_STAGE status=waiting_record message=Waiting: every sheet is read; the result files "
                              "of this batch are being written by Save result files, and this reading is put in place "
                              "after it. Stop now would throw this reading away")

        if self.hw_stage_home is not None:
            # The record goes in place with its handwriting still in the reader's stage: it says so, and where, so that
            # whatever finish comes next (the run's, or Save result files after CRATOR was closed meanwhile) does that
            # step first, and the handwriting is never lost without a word (review F2).
            from .finish import FINISH_FILE

            pending = {"state": "pending", "step": "handwriting", "steps": ["handwriting", "check", "files"],
                       "runId": self.run_id, "handwritingFrom": str(self.hw_stage_home), "handwritingKept": False,
                       "started": datetime.now(timezone.utc).isoformat()}
            (self.run_dir / FINISH_FILE).write_text(json.dumps(pending, indent=1, ensure_ascii=False), encoding="utf-8")
        # Never under a writer of the batch's result files (finish.files_lock, ADR-056): it is waited for; and under
        # run.json's lock (review R4-7: a writer of run.json never puts the old record's over the new one). A reader
        # (review screen, antivirus) may briefly hold a file open: retried (E3).
        from .run_folders import RecordNotSwapped

        def held() -> None:
            # A file of the batch's record is open (the Results list being built, a load of the batch): the swap waits
            # up to 3 minutes for it; the Process screen says so (the stage "waiting_record").
            self.progress("CRATOR_STAGE status=waiting_record message=Waiting: every sheet is read; a file of this batch's "
                          "earlier results is open (Results reading it, or another program). This reading is put in place "
                          "as soon as it is closed (up to 3 minutes). Stop now would throw this reading away")

        try:
            swap_record(self.output_dir, self.run_dir, self.final_dir, self.output_dir / f"{RUN_DIR_NAME}.prev", waiting=waiting,
                        held=held)
        except RecordNotSwapped as error:
            self.progress("CRATOR_WARNING message=" + error.strerror)  # said plainly on the run's end (the watcher reads it)
            raise
        self.run_dir = self.final_dir

    def _emit_progress(self, processed: int, total: int, record: Dict[str, Any]) -> None:
        self.progress(
            f"CRATOR_PROGRESS processed={processed} total={total} "
            f"status={record['status']} file={record['file']}"
        )

    def _journal_demo(self, record):
        if self.demo_ticket is not None and record["i"] not in self._demo_written:
            with (self.run_dir / "sheets.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
                handle.flush()
            self._demo_written.add(record["i"])

    def _run_threads(self, processor: SheetProcessor, sheets: List[Path], threads: int,
                     kept: Optional[Dict[int, Dict[str, Any]]] = None, sink: Optional[RecordSink] = None) -> List[Dict[str, Any]]:
        """Read ``sheets`` with threads. ``kept``: records already read (by worker processes that
        then failed); only the other sheets are read (inspection E5, 24 Oct 2026). ``sink``: each record
        goes there as it is read (ADR-056), and none is kept here ([] is returned); with a sink, sheets
        already in it are not read again."""
        total = len(sheets)
        results: List[Optional[Dict[str, Any]]] = [None] * total if sink is None else []
        for index, record in (kept or {}).items():
            if sink is None:
                results[index] = record
            elif index not in sink:
                sink.add(record)
        todo = [index for index in range(total) if (results[index] is None if sink is None else index not in sink)]
        processed = total - len(todo)
        last_emit = 0.0
        hashes = _ImageHashAhead(sheets) if len(todo) == total else _ImageHashAhead(sheets, todo)

        def read(index: int, path: Path) -> Dict[str, Any]:
            return processor.process(index, path, image_hash=hashes.take(index))

        def keep(index: int, record: Dict[str, Any]) -> None:
            if sink is None:
                results[index] = record
            else:
                sink.add(record)

        try:
            if threads <= 1:
                for index in todo:
                    path = sheets[index]
                    record = read(index, path)
                    keep(index, record)
                    if self.demo_ticket is not None:
                        self._journal_demo(record)
                    processed += 1
                    now = time.perf_counter()
                    if now - last_emit >= 0.2 or processed == total:
                        last_emit = now
                        self._emit_progress(processed, total, record)
            else:
                with ThreadPoolExecutor(max_workers=threads, thread_name_prefix="crator-omr") as executor:
                    try:
                        futures = {executor.submit(read, index, sheets[index]): index for index in todo}
                        for future in as_completed(futures):
                            index = futures[future]
                            record = future.result()
                            keep(index, record)
                            if self.demo_ticket is not None:
                                self._journal_demo(record)
                            processed += 1
                            now = time.perf_counter()
                            if now - last_emit >= 0.2 or processed == total:
                                last_emit = now
                                self._emit_progress(processed, total, record)
                    finally:  # also stop prefetch before the readers drain on cancellation
                        hashes._stopped.set()
        finally:
            hashes.stop()
        return [record for record in results if record is not None]

    def _run_processes(self, processor: SheetProcessor, sheets: List[Path], processes: int, threads: int,
                       sink: Optional[RecordSink] = None) -> List[Dict[str, Any]]:
        """Read ``sheets`` with worker processes; with a ``sink`` each record goes there as it comes back (what
        was read survives a failure of the pool there: E5) and [] is returned."""
        sink = sink if sink is not None else getattr(self, "_sink", None)
        total = len(sheets)
        items = [(index, str(path)) for index, path in enumerate(sheets)]
        chunks = [items[start : start + CHUNK_SIZE] for start in range(0, total, CHUNK_SIZE)]
        results: List[Optional[Dict[str, Any]]] = [None] * total if sink is None else []
        self._process_results = results if sink is None else None  # what was read survives a failure of the pool (E5)
        processed = 0
        last_emit = 0.0
        context = multiprocessing.get_context("spawn")
        shares = thread_shares(processes, threads)
        slot = context.Value("i", 0)
        if total >= MIN_SHEETS_FOR_PROCESSES:
            self.progress(f"CRATOR_STAGE status=processing_images message=Starting {processes} reading processes")
        with context.Pool(processes, initializer=_worker_init, initargs=(processor.args, shares, registered_codec(), slot)) as pool:
            for chunk_result in pool.imap_unordered(_worker_chunk, chunks):
                for record in chunk_result:
                    if sink is None:
                        results[record["i"]] = record
                    else:
                        sink.add(record)
                    if self.demo_ticket is not None:
                        self._journal_demo(record)
                processed += len(chunk_result)
                if processed == len(chunk_result):
                    self.progress("CRATOR_STAGE status=processing_images message=Processing OMR images")
                now = time.perf_counter()
                if now - last_emit >= 0.2 or processed == total:
                    last_emit = now
                    self._emit_progress(processed, total, chunk_result[-1])
        missing = [index for index in range(total) if (results[index] is None if sink is None else index not in sink)]
        for index in missing:  # defensive: re-read anything a worker dropped
            record = processor.process(index, sheets[index])
            if sink is None:
                results[index] = record
            else:
                sink.add(record)
            if self.demo_ticket is not None:
                self._journal_demo(record)
        return [record for record in results if record is not None]

    def run(self) -> Dict[str, Any]:
        try:
            return self._run()
        finally:
            if self.hw_stage is not None:  # the handwriting reader stops waiting for boxes (also after a failure)
                from src.generic.handwriting import mark_stage_done

                mark_stage_done(self.hw_stage)

    def _run(self) -> Dict[str, Any]:
        if not self.input_dir.is_dir():
            raise FileNotFoundError(f"Input folder does not exist: {self.input_dir}")
        if _is_same_or_inside(self.output_dir, self.input_dir):
            raise ValueError("Output folder cannot be the input folder or inside the input folder.")

        started_at = datetime.now(timezone.utc)
        from src.build_info import licensing_enforced

        if licensing_enforced():
            from src.licensing.demo import DemoRunError, TICKET_COUNT_EXIT, TICKET_REQUIRED_EXIT, checked_ticket, claim_ticket
            from src.licensing.runtime import process_manager
            from src.licensing.store import read_json

            manager = process_manager()
            lease, fp, now = manager.batch_context()
            if lease["type"] == "demo":
                if self.ticket_path is None:
                    raise DemoRunError("demo_ticket_required", TICKET_REQUIRED_EXIT)
                self.demo_envelope = read_json(self.ticket_path)
                self.demo_ticket = checked_ticket(self.demo_envelope, lease, fp, now)
                discovered = discover_sheets(self.input_dir)
                if len(discovered) > self.demo_ticket["granted"]:
                    raise DemoRunError("demo_folder_changed", TICKET_COUNT_EXIT)
                claim_ticket(self.demo_ticket, self.output_dir, manager._store.folder)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._prepare_run_dir()
        snapshot_path = snapshot_template(self.template_source, self.run_dir / "template")
        processor = SheetProcessor(
            str(snapshot_path),
            str(self.template_source.parent),
            str(self.resource_config) if self.resource_config else None,
            str(self.input_dir),
            str(self.output_dir),
            self.read_zones,
            self.local_icr,
            self.save_zone_images,
            self.profile,
            str(self.hw_stage) if self.hw_stage else None,
        )
        if self.sheet_list is not None:
            # The list the agent made when the run started (ADR-056): the scans folder is not listed again.
            from src.generic.sheet_list import drop_excluded, read_sheet_list

            sheets = drop_excluded(read_sheet_list(self.sheet_list), [Path(item) for item in processor.exclude])
        else:
            from src.generic.run_hooks import skip_dir_for

            sheets = discover_sheets(self.input_dir, [Path(item) for item in processor.exclude], skip_dir_for(self.input_dir))
        total = len(sheets)
        if self.demo_ticket is not None:
            if total > self.demo_ticket["granted"]:
                raise DemoRunError("demo_folder_changed", TICKET_COUNT_EXIT)
            from src.licensing.store import atomic_json

            demo = {k: self.demo_ticket[k] for k in ("runId", "ticketId", "granted")}
            atomic_json(self.run_dir / "ticket.json", self.demo_envelope)
            atomic_json(self.run_dir / "run.json", {
                "format": RUN_FORMAT_VERSION, "app": "CRATOR", "created": started_at.isoformat(),
                "inputDir": str(self.input_dir), "outputDir": str(self.output_dir),
                "templateSource": str(self.template_source),
                "templateName": processor.meta.get("name") or self.template_source.parent.name,
                "columns": processor.columns, "pageDimensions": processor.page_dimensions,
                "counts": {"total": 0}, "demo": demo,
                **({"resultFiles": self.result_files} if self.result_files else {}),
            })
            (self.run_dir / "sheets.jsonl").touch()
        emit("CRATOR_STAGE status=processing_images message=Processing OMR images")
        self.progress(f"CRATOR_PROGRESS processed=0 total={total} status=start file=")
        if total == 0:
            raise RuntimeError(f"No sheet images were found in '{self.input_dir}'")

        try:
            cv2.setNumThreads(1 if self.num_threads > 1 else 0)
        except Exception:
            pass
        processes, threads = plan_parallelism(
            self.num_threads, total, os.environ.get("CRATOR_RUNNER_PROCESSES")
        )
        if not self.allow_processes:
            processes, threads = 1, self.num_threads
        work_started = time.perf_counter()
        # Inspection P1 (validated 25 October 2026): the marker size the batch's first clear sheet
        # matches at is tried first on every sheet; inside the timed part, so the speed figure pays for it.
        processor.learn_marker_hint(sheets)
        # Each record is written as it is read; none is kept in memory (ADR-056). With both readings the batch
        # opens with Intelligence on: its counts are the policy's.
        sink = self._sink = RecordSink(self.run_dir, intelligence=bool(processor.intelligence))
        pooled = False
        if processes > 1:
            try:
                self._run_processes(processor, sheets, processes, threads)  # into self._sink
                pooled = True
            except Exception as exc:
                emit(f"CRATOR_STAGE status=processing_images message=Worker processes unavailable ({str(exc)[:120]}); continuing with threads")
                processes, threads = 1, self.num_threads
        if not pooled:
            # Sheets the worker processes already read are kept: a pool failure late in a big batch
            # no longer reads the whole batch a second time (inspection E5, 24 Oct 2026).
            received = getattr(self, "_process_results", None) or []
            kept = {record["i"]: record for record in received if record is not None}
            self._run_threads(processor, sheets, threads, kept or None, sink=sink)
        self.plan = (processes, threads)
        elapsed = time.perf_counter() - work_started
        # Every sheet is read; the record is written and put in place (a few seconds at a lakh): said, so the Process
        # screen's reading row does not look stuck at its last sheet (ADR-067).
        emit("CRATOR_STAGE status=saving_readings message=Saving the readings")

        counts = dict(sink.counts)
        turned, unsure = sink.orientation_counts()
        written = sink.write_ordered(self.run_dir / "sheets.jsonl")
        sink.close(remove=True)

        zones = (processor.meta or {}).get("zones", [])
        shares = thread_shares(processes, threads)
        summary = {
            "format": RUN_FORMAT_VERSION,
            "app": "CRATOR",
            "created": started_at.isoformat(),
            "finished": datetime.now(timezone.utc).isoformat(),
            "inputDir": str(self.input_dir),
            "outputDir": str(self.output_dir),
            "templateSource": str(self.template_source),
            "templateName": (processor.meta or {}).get("name") or self.template_source.parent.name,
            "templateId": (processor.meta or {}).get("id") or self.template_source.parent.name,
            "columns": processor.columns,
            "pageDimensions": processor.page_dimensions,
            "counts": {"total": written, **counts},
            # threadsPerProcess: the smallest share (some processes may have one more); threads: all of them.
            "workers": {"processes": processes, "threadsPerProcess": min(shares), "threads": sum(shares)},
            "seconds": round(elapsed, 3),
            "sheetsPerMinute": round(written * 60.0 / elapsed, 1) if elapsed > 0 else None,
            "handwritingZones": [zone["id"] for zone in zones if zone["kind"] == "handwriting"],
        }
        if turned:
            summary["turned"] = turned  # sheets scanned upside down and read upright (ADR-063)
        if unsure:
            summary["orientUnsure"] = unsure  # sheets the upside-down test could not decide: read as scanned
        layout = (processor.meta or {}).get("resultLayout")
        if layout:
            # The result files' columns, CRATOR's own among the template's, as saved on the Results
            # screen's Column order for the template (owner, 10 November 2026; src/generic/result_layout.py).
            summary["resultLayout"] = layout
        titles = (processor.meta or {}).get("resultTitles")
        if titles:
            summary["resultTitles"] = titles  # and the titles the template gives its columns in the files
        hidden = (processor.meta or {}).get("resultHidden")
        if hidden:
            summary["resultHidden"] = hidden  # and the columns it leaves out of the files
        if processor.intelligence:
            # Columns with both readings; the Results screen's Intelligence switch chooses which one
            # the review, the status, grading and the result files use (runstore.load_run). On at
            # first (owner, 4 November 2026; off before): the files hold the intelligent answers.
            summary["intelligenceColumns"] = list(processor.intelligence)
            summary["intelligenceOn"] = True
        if self.demo_ticket is not None:
            summary["demo"] = {k: self.demo_ticket[k] for k in ("runId", "ticketId", "granted")}
        if self.result_files:
            summary["resultFiles"] = self.result_files
            # The result files carry the batch's total of sheets, errors included: E2_1928 (owner, 14 November 2026).
            # Only the count: the name is the record folder's, so a copied or renamed batch folder writes its own files.
            summary["resultCount"] = written
        # Which run made this record (ADR-056): a batch processed again gets a new one.
        summary["runId"] = self.run_id
        (self.run_dir / "run.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        self._commit_run_dir()
        emit(
            f"CRATOR_SUMMARY total={written} ok={counts['ok']} review={counts['review']} "
            f"error={counts['error']} seconds={summary['seconds']} rate={summary['sheetsPerMinute']}"
        )
        return summary


def _is_same_or_inside(path: Path, parent: Path) -> bool:
    try:
        Path(path).resolve().relative_to(Path(parent).resolve())
        return True
    except ValueError:
        return False


def _safe_name(text: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in str(text))
    return cleaned.strip("_")[:80] or "item"


def run_generic(
    input_dir: Path,
    output_dir: Path,
    template_path: Path,
    num_threads: int = 4,
    resource_config: Optional[Path] = None,
    export_formats: Sequence[str] = ("csv", "xlsx"),
    skip_export: bool = False,
    hw_stage: Optional[Path] = None,
    ticket_path: Optional[Path] = None,
    result_files: Optional[str] = None,
    sheet_list: Optional[Path] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    runner = GenericRun(input_dir, output_dir, template_path, num_threads=num_threads, resource_config=resource_config,
                        hw_stage=hw_stage, ticket_path=ticket_path, result_files=result_files, sheet_list=sheet_list, run_id=run_id)
    summary = runner.run()
    if skip_export:
        # The agent writes the result files in its own finish process (ADR-056): nothing is ready yet.
        emit("CRATOR_STAGE status=sheets_read message=Sheets read")
        return summary
    from src.generic.finish import run_finish

    # A result file open in Excel keeps its old contents with a warning; the run stays done (E4).
    run_finish(Path(output_dir), formats=export_formats, progress=emit)
    emit("CRATOR_STAGE status=complete message=Output ready")
    return summary
