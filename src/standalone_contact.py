"""Standalone Gemini contact extraction without OMR bubble recognition."""

from __future__ import annotations

import csv
import json
import os
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import cv2

from src.contact_info import (
    CONTACT_INFO_COLUMNS,
    GeminiContactExtractor,
    blank_contact_info,
    crop_contact_region,
)
from src.engine import SheetTemplate
from src.engine.settings import default_settings, load_settings
from src.events import emit_machine_event
from src.generic.crop_check import is_valid_crop
from src.log import logger
from src.tools.access_export import export_csv_to_access
from src.utils.ai_rate import ALIGN_THREADS, clamp_at_once
from src.utils.macos_metadata import (
    is_macos_metadata_file_name,
    is_macos_system_directory_name,
)


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
STANDALONE_COLUMNS = ["FILENM", *CONTACT_INFO_COLUMNS]
CHECKPOINT_STATUS_FIELD = "_status"
CHECKPOINT_ERROR_FIELD = "_error"


def _path_key(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    resolved = os.path.realpath(os.path.abspath(raw))
    return unicodedata.normalize("NFC", os.path.normcase(os.path.normpath(resolved)))


def _find_images(input_dir: Path) -> list[Path]:
    images: list[Path] = []
    for root, dir_names, file_names in os.walk(input_dir):
        dir_names[:] = sorted(
            [
                name
                for name in dir_names
                if not is_macos_system_directory_name(name)
            ],
            key=lambda name: (name.casefold(), name),
        )
        root_path = Path(root)
        for file_name in sorted(
            file_names, key=lambda name: (name.casefold(), name)
        ):
            if is_macos_metadata_file_name(file_name):
                continue
            path = root_path / file_name
            if (
                path.is_file()
                and path.suffix.lower() in IMAGE_SUFFIXES
                and path.name.lower() != "omr_marker.jpg"
            ):
                images.append(path)
    return sorted(images, key=lambda path: (str(path).casefold(), str(path)))


def _checkpoint_values(record: Dict[str, Any]) -> Dict[str, str] | None:
    if any(column not in record for column in CONTACT_INFO_COLUMNS):
        return None

    values: Dict[str, str] = {}
    for column in CONTACT_INFO_COLUMNS:
        value = record[column]
        if value is None:
            values[column] = ""
        elif isinstance(value, (str, int, float, bool)):
            values[column] = str(value)
        else:
            return None
    return values


def _checkpoint_record_succeeded(
    record: Dict[str, Any], values: Dict[str, str]
) -> bool:
    status = record.get(CHECKPOINT_STATUS_FIELD, record.get("status"))
    error_is_recorded = CHECKPOINT_ERROR_FIELD in record or "error" in record
    error = record.get(CHECKPOINT_ERROR_FIELD, record.get("error", ""))
    if str(error or "").strip():
        return False
    if status is not None:
        return str(status).strip().casefold() in {
            "complete",
            "completed",
            "ok",
            "success",
        }
    if error_is_recorded:
        return True

    # Checkpoints produced before status metadata was added cannot distinguish a
    # successful all-blank form from a failed extraction (both were all blank).
    # Preserve useful legacy rows, but retry ambiguous all-blank legacy rows.
    return any(value.strip() for value in values.values())


def _load_checkpoint_successes(
    checkpoint_path: Path, images: list[Path]
) -> Dict[int, Dict[str, str]]:
    if not checkpoint_path.exists() or not checkpoint_path.is_file():
        return {}

    current_images = {
        _path_key(path): (index, path) for index, path in enumerate(images)
    }
    successful_by_key: Dict[str, Dict[str, str]] = {}
    try:
        lines = checkpoint_path.read_text(
            encoding="utf-8", errors="ignore"
        ).splitlines()
    except OSError as exc:
        logger.warning(f"Could not read contact checkpoint; starting fresh: {exc}")
        return {}

    for line in lines:
        try:
            record = json.loads(line)
        except (TypeError, json.JSONDecodeError):
            continue
        if not isinstance(record, dict):
            continue
        key = _path_key(record.get("FILENM", ""))
        if not key or key not in current_images:
            continue
        values = _checkpoint_values(record)
        if values is None:
            continue
        if _checkpoint_record_succeeded(record, values):
            _index, current_path = current_images[key]
            successful_by_key[key] = {"FILENM": str(current_path), **values}
        else:
            # JSONL is an append-only attempt log. The last valid attempt for a
            # sheet is authoritative, so a recorded failure must be retried.
            successful_by_key.pop(key, None)

    return {current_images[key][0]: row for key, row in successful_by_key.items()}


def _has_crop_on_markers(template: SheetTemplate) -> bool:
    return any(step["name"] == "CropOnMarkers" for step in template.document["preProcessors"])


def _safe_output_stem(input_dir: Path) -> str:
    name = input_dir.name.strip() or "CRATOR"
    # All characters below are invalid in Windows file names. Folder names cannot
    # normally contain them, but sanitizing keeps this helper safe for odd paths.
    for character in '<>:"/\\|?*':
        name = name.replace(character, "_")
    return f"{name}_Contact_Info"


def _load_tuning_config(input_dir: Path, main_template_path: Path):
    template_folder = main_template_path if main_template_path.is_dir() else main_template_path.parent
    candidates = [
        input_dir / "config.json",
        template_folder.parent / "config.json",
    ]
    for candidate in candidates:
        if candidate.exists():
            return load_settings(candidate)
    return default_settings()


def _prepare_contact_crop(
    file_path: Path,
    main_template: SheetTemplate,
    default_template: SheetTemplate,
) -> Tuple[object, str]:
    image = cv2.imread(str(file_path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise RuntimeError("Image could not be opened")

    original_image = image.copy()
    selected_template = main_template
    template_used = "Main"
    straightened = main_template.straighten(image, file_path)
    aligned = straightened.page if straightened is not None else None

    if (
        _has_crop_on_markers(main_template)
        and aligned is not None
        and not is_valid_crop(aligned)
    ):
        aligned = None

    if aligned is None:
        template_used = "Default"
        selected_template = default_template
        straightened = default_template.straighten(original_image, file_path)
        aligned = straightened.page if straightened is not None else None

    if aligned is None:
        raise RuntimeError("Neither marker nor no-marker preprocessing produced a sheet")

    return crop_contact_region(aligned, selected_template), template_used


def _write_csv_atomic(csv_path: Path, rows: Iterable[Dict[str, str]]) -> None:
    temp_path = csv_path.with_name(f".{csv_path.name}.tmp")
    try:
        with temp_path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=STANDALONE_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        temp_path.replace(csv_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def run_standalone_contact_extraction(
    input_dir: Path | str,
    output_dir: Path | str,
    main_template_path: Path | str,
    default_template_path: Path | str,
    info_threads: int = 8,
    skip_access_export: bool = False,
) -> Dict[str, object]:
    """Extract the four contact fields from sheet images and create CSV/Access.

    The output deliberately contains only ``FILENM`` plus the four contact fields,
    so it can be joined to a previous CRATOR result without changing that result.
    """

    input_dir = Path(input_dir).resolve()
    output_dir = Path(output_dir).resolve()
    main_template_path = Path(main_template_path).resolve()
    default_template_path = Path(default_template_path).resolve()

    if not input_dir.exists() or not input_dir.is_dir():
        raise FileNotFoundError(f"Given input directory does not exist: '{input_dir}'")
    output_is_inside_input = False
    try:
        output_dir.relative_to(input_dir)
        output_is_inside_input = True
    except ValueError:
        pass
    if output_is_inside_input:
        raise ValueError(
            "Output directory cannot be the input directory or inside the input directory."
        )

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Gemini API key is not configured")

    workers = clamp_at_once(info_threads)
    images = _find_images(input_dir)
    total = len(images)
    if total == 0:
        raise RuntimeError(f"No supported sheet images were found in '{input_dir}'")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_stem = _safe_output_stem(input_dir)
    checkpoint_path = output_dir / f"{output_stem}.checkpoint.jsonl"
    completed = _load_checkpoint_successes(checkpoint_path, images)
    resumed = len(completed)
    tuning_config = _load_tuning_config(input_dir, main_template_path)
    extractor = GeminiContactExtractor(api_key=api_key)
    worker_state = threading.local()
    progress_lock = threading.Lock()
    checkpoint_lock = threading.Lock()
    processed = resumed
    failures = 0

    def emit_progress(status: str, file_name: str = "") -> None:
        event = (
            f"CRATOR_CONTACT_PROGRESS processed={processed} total={total} "
            f"failed={failures} status={status}"
        )
        if file_name:
            event += f" file={file_name}"
        emit_machine_event(event)
        emit_machine_event(
            f"CRATOR_PROGRESS processed={processed} total={total} "
            f"status={status} file={file_name}"
        )

    def get_templates() -> Tuple[SheetTemplate, SheetTemplate]:
        templates = getattr(worker_state, "templates", None)
        if templates is None:
            templates = (
                SheetTemplate(main_template_path, tuning_config),
                SheetTemplate(default_template_path, tuning_config),
            )
            worker_state.templates = templates
        return templates

    def prepare(file_path: Path) -> Tuple[object, str]:
        main_template, default_template = get_templates()
        return _prepare_contact_crop(file_path, main_template, default_template)

    def process_image(index: int, file_path: Path):
        try:
            crop, template_used = align_pool.submit(prepare, file_path).result()
            result = extractor.extract_safely(crop)
            return index, file_path, result, template_used
        except Exception as exc:
            return index, file_path, blank_contact_info(str(exc)), ""

    logger.info(
        f"Standalone Gemini contact extraction: {total} images, {workers} request workers"
    )
    if resumed:
        logger.info(
            f"Resuming standalone contact extraction with {resumed} completed sheets"
        )
    emit_machine_event(
        "CRATOR_STAGE status=extracting_contact_info "
        "message=Reading contact information without OMR processing"
    )
    emit_progress("start")

    # Pages are aligned on at most ALIGN_THREADS threads (each holds a page and
    # two template copies); the request threads hold only the crop while they
    # wait for the AI.
    with ThreadPoolExecutor(
        max_workers=min(workers, ALIGN_THREADS), thread_name_prefix="crator-contact-align"
    ) as align_pool, ThreadPoolExecutor(
        max_workers=workers, thread_name_prefix="crator-contact-only"
    ) as executor:
        futures = {
            executor.submit(process_image, index, file_path): (index, file_path)
            for index, file_path in enumerate(images)
            if index not in completed
        }
        for future in as_completed(futures):
            index, file_path, result, _template_used = future.result()
            row = {"FILENM": str(file_path)}
            row.update(
                {
                    column: str(result.values.get(column, "") or "")
                    for column in CONTACT_INFO_COLUMNS
                }
            )
            completed[index] = row
            checkpoint_row = {
                **row,
                CHECKPOINT_STATUS_FIELD: "error" if result.error else "success",
                CHECKPOINT_ERROR_FIELD: str(result.error or ""),
            }
            # Keep every attempt durable. On an interrupted run, successful rows
            # are reused and missing/error rows are the only ones submitted again.
            with checkpoint_lock:
                with checkpoint_path.open("a", encoding="utf-8") as checkpoint:
                    checkpoint.write(
                        json.dumps(checkpoint_row, ensure_ascii=False) + "\n"
                    )
                    checkpoint.flush()
                    os.fsync(checkpoint.fileno())
            with progress_lock:
                processed += 1
                status = "error" if result.error else "success"
                if result.error:
                    failures += 1
                    logger.warning(
                        f"Contact extraction failed for {file_path.name}: {result.error}"
                    )
                emit_progress(status, file_path.name)

    rows = []
    for index in range(total):
        rows.append(completed[index])

    emit_machine_event("CRATOR_STAGE status=merging_csv message=Writing contact CSV")
    csv_path = output_dir / f"{output_stem}.csv"
    _write_csv_atomic(csv_path, rows)
    checkpoint_path.unlink(missing_ok=True)

    if skip_access_export:
        access_path = None
        warning_path = None
        emit_machine_event(
            "CRATOR_STAGE status=access_skipped message=Access export deferred"
        )
    else:
        emit_machine_event(
            "CRATOR_STAGE status=creating_access message=Creating Microsoft Access database"
        )
        access_result = export_csv_to_access(csv_path)
        access_path = access_result.accdb_path if access_result.ok else None
        warning_path = access_result.warning_path
        if access_result.ok:
            emit_machine_event(
                f"CRATOR_STAGE status=access_done message={access_result.accdb_path.name}"
            )
        else:
            logger.warning(f"Access export skipped: {access_result.message}")
            emit_machine_event(
                "CRATOR_STAGE status=access_warning "
                "message=CSV ready; Access export needs attention"
            )

    emit_machine_event("CRATOR_STAGE status=complete message=Contact output ready")
    return {
        "csv_path": csv_path,
        "accdb_path": access_path,
        "warning_path": warning_path,
        "checkpoint_path": None,
        "total": total,
        "failed": failures,
    }
