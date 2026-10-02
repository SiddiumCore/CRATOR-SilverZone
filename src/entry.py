"""

 CRATOR

 Author: Udayraj Deshmukh
 Github: https://github.com/Udayraj123

"""
import os
import sys
from csv import QUOTE_NONNUMERIC
from pathlib import Path
from time import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

import cv2
import numpy as np
import pandas as pd
from rich.table import Table

from src import constants
from src.contact_info import (
    CONTACT_INFO_COLUMNS,
    BoundedExecutor,
    GeminiContactExtractor,
    blank_contact_info,
    crop_contact_region,
)
from src.defaults import CONFIG_DEFAULTS
from src.evaluation import EvaluationConfig, evaluate_concatenated_response
from src.logger import console, logger
from src.template import Template
from src.utils.file import Paths, setup_dirs_for_paths, setup_outputs_for_template
from src.utils.image import ImageUtils
from src.utils.interaction import InteractionUtils, Stats
from src.utils.macos_metadata import (
    is_macos_metadata_file_name,
    is_macos_system_directory_name,
)
from src.utils.parsing import get_concatenated_response, open_config_with_defaults
from barcode_utils import read_barcode_data_from_file
from Delete_all_the_rest_except_result import main as Delete_rest
from csv_merge_auto import merge_csvs_automatically

# Load processors
STATS = Stats()


def processing_threads_for_diagnostics(
    num_threads, show_image_level, platform_name=None
):
    """Keep interactive OpenCV/Matplotlib diagnostics on the main thread.

    OpenCV's macOS window backend is not thread-safe.  Levels 2-6 display
    diagnostic windows, so allowing the normal thread pool at those levels can
    turn an otherwise valid sheet into an OpenCV processing error.  Ordinary
    level-0/1 processing retains the requested multiprocessing budget.
    """

    requested = max(1, int(num_threads or 1))
    active_platform = sys.platform if platform_name is None else platform_name
    return (
        1
        if active_platform == "darwin" and int(show_image_level or 0) >= 2
        else requested
    )


def emit_machine_event(event):
    """Write one unformatted, physical line for the local agent parser."""

    single_line = str(event).replace("\r", " ").replace("\n", " ")
    print(single_line, flush=True)


def _required_path(path_value, label):
    if not path_value:
        raise Exception(f"{label} path was not provided")
    path = Path(path_value)
    if not path.exists():
        raise Exception(f"{label} not found: {path}")
    return path


def _optional_path(path_value, label):
    if not path_value:
        return None
    return _required_path(path_value, label)


def _load_template(path_value, tuning_config, label):
    path = _optional_path(path_value, label)
    if not path:
        return None
    template = Template(path, tuning_config)
    logger.info(f"  {label}: {path}")
    return template


def _has_processor(template, processor_name):
    return any(pp.__class__.__name__ == processor_name for pp in template.pre_processors)


def _validate_default_template(main_template, default_template):
    if default_template is None:
        return
    if main_template.output_columns != default_template.output_columns:
        raise Exception(
            "Default template outputColumns must match the main template outputColumns exactly."
        )
    if _has_processor(default_template, "CropOnMarkers"):
        raise Exception("Default template must not use CropOnMarkers.")


def _template_label_from_args(args, template_path):
    label = args.get("template_name") or "Main"
    if label == "Main" and template_path:
        parent_name = Path(template_path).parent.name
        if parent_name and parent_name not in {".", "templates"}:
            return parent_name.replace("_", " ").replace("-", " ").title()
    return label


def is_valid_crop(image) -> bool:
    """
    Check if cropped image is valid (not blank, correct aspect ratio, skewed, etc.)
    
    This detects bad crops from CropOnMarkers when it finds false positive markers.
    
    Returns:
        True if image appears to be a valid OMR sheet crop
        False if image is blank, wrong size, wrong aspect ratio, or skewed
    """
    if image is None:
        return False
    
    height, width = image.shape[:2]
    
    # Check 1: Minimum size (at least 500x500)
    if height < 500 or width < 500:
        logger.debug(f"Invalid crop: too small ({width}x{height})")
        return False
    
    # Check 2: Aspect ratio (OMR sheets are ~1.4 ratio, allow 1.0-2.0)
    aspect_ratio = height / width
    if aspect_ratio < 1.0 or aspect_ratio > 2.0:
        logger.debug(f"Invalid crop: wrong aspect ratio ({aspect_ratio:.2f})")
        return False
    
    # Record overall brightness for diagnostics, but do not reject on brightness alone.
    # Valid OMR sheets can contain a large unprinted information area and therefore
    # have a mean above 240 (as Input_2.jpeg does after a correct marker crop).
    # Uniform/false crops are still rejected by the standard-deviation and edge
    # density checks below.
    mean_val = np.mean(image)
    logger.debug(f"Crop brightness mean={mean_val:.1f}")
    
    # Check 4: No content (std dev < 15 means uniform image - raised from 10)
    std_val = np.std(image)
    if std_val < 15:
        logger.debug(f"Invalid crop: no content (std={std_val:.1f})")
        return False
    
    # Check 5: Edge density - OMR sheets should have reasonable edge content
    # Use Canny edge detection to find edges
    edges = cv2.Canny(image, 50, 150)
    edge_density = np.sum(edges > 0) / (height * width)
    
    # Too few edges (< 1.5%) means blank or bad crop - raised from 1%
    if edge_density < 0.015:
        logger.debug(f"Invalid crop: too few edges (density={edge_density:.4f})")
        return False
    
    # Too many edges (> 18%) usually means noise or bad scan - lowered from 20%
    if edge_density > 0.18:
        logger.debug(f"Invalid crop: too many edges/noise (density={edge_density:.4f})")
        return False
    
    # Check 6: Content distribution - detect if content is concentrated in corners/edges
    # This catches skewed images where content is pushed to one side
    h_third = height // 3
    w_third = width // 3
    
    # Divide image into 9 regions (3x3 grid)
    regions = []
    for i in range(3):
        for j in range(3):
            region = image[i*h_third:(i+1)*h_third, j*w_third:(j+1)*w_third]
            region_mean = np.mean(region)
            regions.append(region_mean)
    
    # Check if center region is too empty compared to edges (skew indicator)
    center_mean = regions[4]  # Center region
    edge_means = [regions[i] for i in [0, 1, 2, 3, 5, 6, 7, 8]]  # All edges
    avg_edge_mean = np.mean(edge_means)
    
    # If center is much brighter (emptier) than edges, likely skewed (lowered from 50 to 40)
    if center_mean > avg_edge_mean + 40:
        logger.debug(f"Invalid crop: content concentrated at edges (center={center_mean:.1f}, edges={avg_edge_mean:.1f})")
        return False
    
    # Check 7: Detect extreme skew by checking if corners are too dark/bright
    corner_size = min(100, height // 10, width // 10)
    corners = [
        image[0:corner_size, 0:corner_size],  # Top-left
        image[0:corner_size, -corner_size:],  # Top-right
        image[-corner_size:, 0:corner_size],  # Bottom-left
        image[-corner_size:, -corner_size:]   # Bottom-right
    ]
    
    corner_means = [np.mean(corner) for corner in corners]
    corner_variance = np.std(corner_means)
    
    # If corners have very different brightness, likely bad crop/skew (lowered from 60 to 45)
    if corner_variance > 45:
        logger.debug(f"Invalid crop: corners have inconsistent brightness (variance={corner_variance:.1f})")
        return False
    
    # Check 8: Rotation/Skew Detection using Hough Line Transform
    # This is the most direct way to detect if the image content is rotated
    try:
        # Use edges we already computed
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=100, minLineLength=100, maxLineGap=10)
        
        if lines is not None and len(lines) > 5:  # Need at least 5 lines for reliable detection
            angles = []
            for line in lines:
                x1, y1, x2, y2 = line[0]
                # Calculate angle in degrees
                angle = np.degrees(np.arctan2(y2 - y1, x2 - x1))
                # Normalize to -90 to 90
                if angle > 90:
                    angle -= 180
                elif angle < -90:
                    angle += 180
                angles.append(angle)
            
            # Calculate median angle (more robust than mean)
            median_angle = np.median(angles)
            
            # OMR sheets should be mostly horizontal/vertical (within ±15 degrees)
            # If median angle is significantly off from 0° or 90°, it's rotated
            min_deviation = min(
                abs(median_angle),           # Deviation from horizontal (0°)
                abs(median_angle - 90),      # Deviation from vertical (90°)
                abs(median_angle + 90)       # Deviation from vertical (-90°)
            )
            
            if min_deviation > 15:  # More than 15° rotation
                logger.debug(f"Invalid crop: content is rotated (median angle={median_angle:.1f}°, deviation={min_deviation:.1f}°)")
                return False
            
            # Also check for high variance in angles (chaotic/skewed content)
            angle_std = np.std(angles)
            if angle_std > 35:  # Lines point in many different directions
                logger.debug(f"Invalid crop: inconsistent line angles (std={angle_std:.1f}°)")
                return False
    except Exception as e:
        logger.debug(f"Rotation detection failed (non-critical): {e}")
        # Don't reject on detection failure, continue with other checks
    
    # Check 9: More strict center/edge ratio check
    # Calculate ratio instead of absolute difference
    if avg_edge_mean > 0:
        center_edge_ratio = center_mean / avg_edge_mean
        # If center is 20% brighter than edges, likely bad crop
        if center_edge_ratio > 1.2:
            logger.debug(f"Invalid crop: center too bright vs edges (ratio={center_edge_ratio:.2f})")
            return False
    
    return True


def entry_point(input_dir, args, num_threads=4):
    if not os.path.exists(input_dir):
        raise Exception(f"Given input directory does not exist: '{input_dir}'")
    output_dir_candidate = Path(args["output_dir"]).resolve()
    try:
        output_dir_candidate.relative_to(Path(input_dir).resolve())
        raise Exception(
            "Output directory cannot be the input directory or inside the input directory. "
            "Pick a separate output folder."
        )
    except ValueError:
        pass
    curr_dir = input_dir

    # Current UI/CLI runs provide one explicit primary template plus a no-marker
    # fallback.  Keep the original recursive/local-template mode for callers
    # that intentionally omit both paths (including the upstream sample suite).
    template_path_value = args.get("template_path")
    if template_path_value:
        template_path = _required_path(template_path_value, "Main template")
        default_template_path = _required_path(
            args.get("template_path_default"), "Default template"
        )
        args["_template_path"] = template_path
        args["_template_default_path"] = default_template_path
        args["_template_label"] = _template_label_from_args(args, template_path)
        logger.info("Using single-template mode...")
        logger.info(f"  Template: {template_path}")
        logger.info(f"  Default template (no markers): {default_template_path}")
    else:
        args["_template_path"] = None
        args["_template_default_path"] = None
        args["_template_label"] = "Main"

    result = process_dir(input_dir, curr_dir, args, num_threads=num_threads)
    if args["setLayout"]:
        # Layout calibration is a read-only diagnostic.  It intentionally does
        # not create result rows, so there is nothing to merge or export after
        # the user closes the preview windows.
        emit_machine_event(
            "CRATOR_STAGE status=complete message=Layout calibration finished"
        )
        return result
    emit_machine_event(
        "CRATOR_STAGE status=merging_csv message=Merging result CSV files"
    )

    # 2) After processing, merge all CSVs from Results folders (recursive) into final output CSV
    output_dir = Path(args["output_dir"])

    # Find all Results directories recursively and check for CSV files
    # logger.info(f"Searching for Results folders in {output_dir} (recursive)")
    results_folders = []
    csv_count = 0
    for root, dirs, files in os.walk(output_dir):
        if "Results" in dirs:
            results_path = Path(root) / "Results"
            csv_files = list(results_path.glob("*.csv"))
            if csv_files:
                results_folders.append(results_path)
                csv_count += len(csv_files)
                # logger.info(f"Found Results folder with {len(csv_files)} CSV file(s): {results_path}")

    if results_folders:
        # logger.info(f"Found {len(results_folders)} Results folder(s) with {csv_count} total CSV file(s)")
        # logger.info(f"Merging all CSVs from {output_dir} (recursive)")
        try:
            # Pass output_dir itself - merge function will recursively find all CSV files!
            merge_csvs_automatically(
                input_dir=str(output_dir),
                output_dir=str(output_dir),
                export_access=not bool(args.get("skip_access_export")),
            )
            logger.info("CSV merge completed successfully")
        except FileNotFoundError as e:
            logger.error(f"CSV merge failed - no CSV files found: {e}")
            logger.error("Results folders found but merge failed. Check logs above.")
            import traceback
            logger.error(traceback.format_exc())
            raise  # Re-raise to prevent cleanup and alert user
        except ValueError as e:
            logger.error(f"CSV merge failed - all files empty: {e}")
            logger.error(f"Results folders: {[str(rf) for rf in results_folders]}")
            raise  # Re-raise to prevent cleanup and alert user
        except Exception as e:
            logger.error(f"CSV merge failed with unexpected error: {e}")
            logger.error(f"Results folders: {[str(rf) for rf in results_folders]}")
            import traceback
            logger.error(traceback.format_exc())
            raise  # Re-raise to prevent cleanup and alert user
    else:
        logger.warning(f"No Results folders with CSV files found in: {output_dir}")
        logger.warning("This may indicate:")
        logger.warning("  - No images were processed successfully")
        logger.warning("  - Processing failed before CSV creation")
        logger.warning("  - File handle/buffer flushing issues (AMD bug)")

    emit_machine_event(
        "CRATOR_STAGE status=cleaning_outputs message=Cleaning temporary output files"
    )
    # 3) Clean up intermediate folders (including Results) - this already works recursively
    # This only runs if merge succeeded (otherwise exception was raised above)
    # logger.info(f"Cleaning up intermediate folders in {output_dir} (recursive)")
    Delete_rest(str(output_dir))

    # 4) Delete template, config, and omr.jpg from parent folder only (not subfolders)
    # logger.info(f"Cleaning up top-level files in {output_dir}")
    files_to_delete = ["template.json", "config.json"]
    for file_name in files_to_delete:
        file_path = output_dir / file_name
        if file_path.exists():
            try:
                file_path.unlink()
                # logger.info(f"Deleted top-level file: {file_path}")
            except Exception as e:
                logger.warning(f"Error deleting {file_path}: {e}")

    # Delete omr_marker.jpg if it exists (auto-injected helper file)
    # Only delete this specific file to avoid deleting input images if input=output folder
    omr_marker_file = output_dir / "omr_marker.jpg"
    if omr_marker_file.exists():
        try:
            omr_marker_file.unlink()
            # logger.info(f"Deleted top-level JPG: {omr_marker_file}")
        except Exception as e:
            logger.warning(f"Error deleting {omr_marker_file}: {e}")

    emit_machine_event("CRATOR_STAGE status=complete message=Output ready")
    return result


def print_config_summary(
    curr_dir,
    omr_files,
    template,
    tuning_config,
    local_config_path,
    evaluation_config,
    args,
):
    logger.info("")
    table = Table(title="Current Configurations", show_header=False, show_lines=False)
    table.add_column("Key", style="cyan", no_wrap=True)
    table.add_column("Value", style="magenta")
    table.add_row("Directory Path", f"{curr_dir}")
    table.add_row("Count of Images", f"{len(omr_files)}")
    table.add_row("Set Layout Mode ", "ON" if args["setLayout"] else "OFF")
    table.add_row(
        "Markers Detection",
        "ON" if _has_processor(template, "CropOnMarkers") else "OFF",
    )
    table.add_row("Auto Alignment", f"{tuning_config.alignment_params.auto_align}")
    table.add_row(
        "Gemini Contact Extraction",
        "ON" if args.get("extract_contact_info") else "OFF",
    )
    table.add_row("Detected Template Path", f"{template}")
    if local_config_path:
        table.add_row("Detected Local Config", f"{local_config_path}")
    if evaluation_config:
        table.add_row("Detected Evaluation Config", f"{evaluation_config}")

    table.add_row(
        "Detected pre-processors",
        f"{[pp.__class__.__name__ for pp in template.pre_processors]}",
    )
    console.print(table, justify="center")


def process_dir(
    root_dir,
    curr_dir,
    args,
    template=None,
    tuning_config=CONFIG_DEFAULTS,
    evaluation_config=None,
    num_threads=4,
):
    # Update local tuning_config (in current recursion stack)
    local_config_path = curr_dir.joinpath(constants.CONFIG_FILENAME)
    if os.path.exists(local_config_path):
        tuning_config = open_config_with_defaults(local_config_path)
    if args.get("autoAlign"):
        tuning_config.alignment_params.auto_align = True

    # Update local template (in current recursion stack)
    local_template_path = curr_dir.joinpath(constants.TEMPLATE_FILENAME)
    local_template_exists = os.path.exists(local_template_path)
    if args.get("_template_path"):
        template = Template(args["_template_path"], tuning_config)
    elif local_template_exists:
        template = Template(
            local_template_path,
            tuning_config,
        )
    # Look for subdirectories for processing
    subdirs = [
        d
        for d in curr_dir.iterdir()
        if d.is_dir() and not is_macos_system_directory_name(d.name)
    ]

    output_dir = Path(args["output_dir"], curr_dir.relative_to(root_dir))
    paths = Paths(output_dir)

    # look for images in current dir to process
    exts = (
        "*.[pP][nN][gG]",
        "*.[jJ][pP][gG]",
        "*.[jJ][pP][eE][gG]",
        "*.[tT][iI][fF]",
        "*.[tT][iI][fF][fF]",
    )
    omr_files = sorted(
        f
        for ext in exts
        for f in curr_dir.glob(ext)
        if not is_macos_metadata_file_name(f.name)
    )

    # ALWAYS exclude omr_marker.jpg from input folder (used for alignment, not an OMR sheet)
    omr_files = [f for f in omr_files if f.name.lower() != "omr_marker.jpg"]

    # Exclude images (take union over all pre_processors)
    excluded_files = []
    if template:
        for pp in template.pre_processors:
            excluded_files.extend(Path(p) for p in pp.exclude_files())

    local_evaluation_path = curr_dir.joinpath(constants.EVALUATION_FILENAME)
    if not args["setLayout"] and os.path.exists(local_evaluation_path):
        if not local_template_exists:
            logger.warning(
                f"Found an evaluation file without a parent template file: {local_evaluation_path}"
            )
        evaluation_config = EvaluationConfig(
            curr_dir,
            local_evaluation_path,
            template,
            tuning_config,
        )

        excluded_files.extend(
            Path(exclude_file) for exclude_file in evaluation_config.get_exclude_files()
        )

    omr_files = [f for f in omr_files if f not in excluded_files]

    if omr_files:
        if not template:
            logger.error(
                f"Found images, but no template in the directory tree \
                of '{curr_dir}'. \nPlace {constants.TEMPLATE_FILENAME} in the \
                appropriate directory."
            )
            raise Exception(
                f"No template file found in the directory tree of {curr_dir}"
            )

        print_config_summary(
            curr_dir,
            omr_files,
            template,
            tuning_config,
            local_config_path,
            evaluation_config,
            args,
        )
        if args["setLayout"]:
            show_template_layouts(omr_files, template, tuning_config)
        else:
            setup_dirs_for_paths(paths)
            outputs_namespace = setup_outputs_for_template(paths, template)
            template_default = _load_template(
                args.get("_template_default_path"), tuning_config, "Default template"
            )
            _validate_default_template(template, template_default)
            
            process_files(
                omr_files,
                template,
                tuning_config,
                evaluation_config,
                outputs_namespace,
                num_threads=num_threads,
                template_default=template_default,
                template_label=args.get("_template_label", "Main"),
                extract_contact_info=bool(args.get("extract_contact_info")),
                info_threads=int(args.get("info_threads", 8)),
            )

    elif not subdirs:
        # Each subdirectory should have images or should be non-leaf
        logger.info(
            f"No valid images or sub-folders found in {curr_dir}.\
            Empty directories not allowed."
        )

    # recursively process sub-folders
    for d in subdirs:
        process_dir(
            root_dir,
            d,
            args,
            template,
            tuning_config,
            evaluation_config,
            num_threads=num_threads,
        )


def show_template_layouts(omr_files, template, tuning_config):
    for file_path in omr_files:
        file_name = file_path.name
        file_path_str = str(file_path)
        in_omr = cv2.imread(file_path_str, cv2.IMREAD_GRAYSCALE)
        in_omr = template.image_instance_ops.apply_preprocessors(
            file_path_str, in_omr, template
        )
        if in_omr is None:
            logger.warning(f"Preprocessing failed for {file_name}, skipping...")
            continue
        template_layout = template.image_instance_ops.draw_template_layout(
            in_omr, template, shifted=False, border=2
        )
        InteractionUtils.show(
            f"Template Layout: {file_name}", template_layout, 1, 1, config=tuning_config
        )


def process_files(
    omr_files,
    template,
    tuning_config,
    evaluation_config,
    outputs_namespace,
    num_threads=4,
    template_default=None,
    template_label="Main",
    extract_contact_info=False,
    info_threads=8,
):
    requested_threads = num_threads
    num_threads = processing_threads_for_diagnostics(
        num_threads,
        tuning_config.outputs.show_image_level,
    )
    if num_threads != requested_threads:
        logger.warning(
            "Interactive diagnostic display is enabled; using one OMR worker "
            "because macOS/OpenCV windows must run on the main thread."
        )

    start_time = int(time())
    files_counter = 0
    total_files = len(omr_files)
    STATS.files_moved = 0
    STATS.files_not_moved = 0

    # Thread-safe locks for shared resources
    csv_write_lock = threading.Lock()
    counter_lock = threading.Lock()
    stats_lock = threading.Lock()
    barcode_lock = threading.Lock()
    worker_state = threading.local()
    contact_executor = None
    contact_extractor = None
    contact_counter = 0
    contact_failures = 0
    contact_counter_lock = threading.Lock()

    def emit_contact_progress(processed, failed, status, file_name=None):
        """Emit a machine-readable event without Rich logger line wrapping."""
        event = (
            f"CRATOR_CONTACT_PROGRESS processed={processed} total={total_files} "
            f"failed={failed} status={status}"
        )
        if file_name:
            event += f" file={file_name}"
        emit_machine_event(event)

    if extract_contact_info:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if api_key:
            contact_extractor = GeminiContactExtractor(api_key=api_key)
            contact_executor = BoundedExecutor(max_workers=info_threads)
            logger.info(
                f"Gemini contact extraction enabled with {info_threads} request workers"
            )
        else:
            logger.warning(
                "Gemini contact extraction was requested but GEMINI_API_KEY is unavailable; "
                "contact columns will be blank"
            )
        emit_contact_progress(0, 0, "start")

    def get_worker_template(source_template):
        """Return a per-thread template instance to avoid shared mutable image state."""
        if source_template is None or num_threads <= 1:
            return source_template
        cache = getattr(worker_state, "template_cache", None)
        if cache is None:
            cache = {}
            worker_state.template_cache = cache
        key = str(source_template.path)
        if key not in cache:
            cache[key] = Template(Path(source_template.path), tuning_config)
        return cache[key]

    def log_progress(status, file_name=""):
        emit_machine_event(
            f"CRATOR_PROGRESS processed={files_counter} total={total_files} "
            f"status={status} file={file_name}"
        )

    def record_contact_progress(result, file_name, item_status=None):
        nonlocal contact_counter, contact_failures
        with contact_counter_lock:
            contact_counter += 1
            if result.error:
                contact_failures += 1
            completed = contact_counter
            failed = contact_failures
        if result.error:
            logger.warning(f"Contact extraction failed for {file_name}: {result.error}")
        emit_contact_progress(
            completed,
            failed,
            item_status or result.status,
            file_name=file_name,
        )

    def submit_contact_extraction(sheet_image, sheet_template, file_name):
        if not extract_contact_info or contact_executor is None or contact_extractor is None:
            return None
        try:
            contact_crop = crop_contact_region(sheet_image, sheet_template)
        except Exception as exc:
            logger.warning(f"Contact crop unavailable for {file_name}: {exc}")
            return None
        def extract_and_report():
            result = contact_extractor.extract_safely(contact_crop)
            record_contact_progress(result, file_name)
            return result

        return contact_executor.submit(extract_and_report)

    def resolve_contact_extraction(future, file_name):
        if not extract_contact_info:
            return blank_contact_info()

        if future is None:
            result = blank_contact_info("Contact crop or API key unavailable")
            record_contact_progress(result, file_name, item_status="skipped")
        else:
            try:
                result = future.result()
            except Exception:
                result = blank_contact_info("Unexpected contact worker failure")
                record_contact_progress(result, file_name)
        return result

    emit_machine_event(
        "CRATOR_STAGE status=processing_images message=Processing OMR images"
    )
    log_progress("start")

    def process_single_file(file_path, file_number):
        """Process a single OMR file (thread-safe function)"""
        file_name = file_path.name
        barcode_dict = {
            "File Name": str(file_path),
            "Subject S Code": "",
            "Paper Type": "",
            "Class S No": "",
            "Folder": file_path.parent.name,
        }
        contact_future = None

        def build_output_row(resp_array, template_used_value):
            return [
                barcode_dict.get("File Name", ""),
                *resp_array,
                barcode_dict.get("Subject S Code", ""),
                barcode_dict.get("Paper Type", ""),
                barcode_dict.get("Class S No", ""),
                barcode_dict.get("Folder", ""),
                template_used_value,
            ]

        try:
            in_omr = cv2.imread(str(file_path), cv2.IMREAD_GRAYSCALE)

            # logger.info("")
            # logger.info(
            #     f"({file_number}) Opening image: \t'{file_path}'\tResolution: {in_omr.shape}"
            # )

            # Read barcode data using already-loaded image array (thread-safe)
            barcode_dict = read_barcode_data_from_file(in_omr, str(file_path), barcode_lock=barcode_lock)

            # Use one main template for every sheet.
            template_to_use = template
            template_used = template_label

            template_to_use = get_worker_template(template_to_use)
            crop_on_markers_used = _has_processor(template_to_use, "CropOnMarkers")
            
            # Note: reset_all_save_img and append_save_img are not thread-safe
            # Skip these in multi-thread mode or protect with locks
            if num_threads == 1:
                template_to_use.image_instance_ops.reset_all_save_img()
                template_to_use.image_instance_ops.append_save_img(1, in_omr)

            # Keep original image in case the default template is needed.
            original_image = in_omr.copy()
            
            in_omr = template_to_use.image_instance_ops.apply_preprocessors(
                file_path, in_omr, template_to_use
            )

            # Check if crop is valid (not just if it returned something)
            # This catches bad crops from false positive marker detection
            if crop_on_markers_used and in_omr is not None and not is_valid_crop(in_omr):
                logger.warning(
                    f"Bad crop detected for {file_name} "
                    f"(size: {in_omr.shape[1]}x{in_omr.shape[0]}, "
                    f"mean: {np.mean(in_omr):.1f}, std: {np.std(in_omr):.1f}), "
                    f"trying default template"
                )
                in_omr = None  # Treat as failed to trigger default template

            # If marker preprocessing failed OR produced a bad crop, try the default template.
            if in_omr is None and template_default is not None:
                logger.info(f"Trying default template (no markers) for {file_name}...")
                default_template = get_worker_template(template_default)
                template_used = "Default"
                in_omr = default_template.image_instance_ops.apply_preprocessors(
                    file_path, original_image, default_template
                )
                if in_omr is not None:
                    template_to_use = default_template

            if in_omr is None:
                # Error OMR case
                err_line = build_output_row(outputs_namespace.empty_resp, template_used)
                return ("error", file_name, file_path, err_line, err_line, contact_future)

            contact_future = submit_contact_extraction(
                in_omr.copy(), template_to_use, file_name
            )

            # uniquify
            file_id = str(file_name)
            save_dir = outputs_namespace.paths.save_marked_dir
            (
                response_dict,
                final_marked,
                multi_marked,
                _,
            ) = template_to_use.image_instance_ops.read_omr_response(
                template_to_use, image=in_omr, name=file_id, save_dir=save_dir
            )

            # concatenate roll nos, set unmarked responses, etc
            omr_response = get_concatenated_response(response_dict, template_to_use)

            if (
                evaluation_config is None
                or not evaluation_config.get_should_explain_scoring()
            ):
                # logger.info(f"Read Response: \n{omr_response}")
                pass

            score = 0
            if evaluation_config is not None:
                score = evaluate_concatenated_response(
                    omr_response, evaluation_config, file_path, outputs_namespace.paths.evaluation_dir
                )
                logger.info(
                    f"(/{file_number}) Graded with score: {round(score, 2)}\t for file: '{file_id}'"
                )
            else:
                logger.info(f"(/{file_number}) Processed file: '{file_id}'")

            # Disable InteractionUtils.show in multi-thread mode (not thread-safe)
            if num_threads == 1 and tuning_config.outputs.show_image_level >= 2:
                InteractionUtils.show(
                    f"Final Marked Bubbles : '{file_id}'",
                    ImageUtils.resize_util_h(
                        final_marked, int(tuning_config.dimensions.display_height * 1.3)
                    ),
                    1,
                    1,
                    config=tuning_config,
                )

            # Build rows against the main/header template. This lets the default
            # template read the same logical columns without risking a CSV width mismatch.
            resp_array = [omr_response.get(col, "") for col in template.output_columns]

            if multi_marked == 0 or not tuning_config.outputs.filter_out_multimarked_files:
                # Success case - write to Results
                final_row = build_output_row(resp_array, template_used)
                return (
                    "success",
                    file_name,
                    file_path,
                    final_row,
                    None,
                    contact_future,
                )
            else:
                # Multi-marked case
                logger.info(f"[{file_number}] Found multi-marked file: '{file_id}'")
                mm_line = build_output_row(resp_array, template_used)
                return (
                    "multimarked",
                    file_name,
                    file_path,
                    mm_line,
                    mm_line,
                    contact_future,
                )

        except Exception as e:
            logger.error(f"Error processing {file_path}: {e}")
            import traceback
            logger.error(traceback.format_exc())
            err_line = build_output_row(outputs_namespace.empty_resp, template_label)
            return (
                "error",
                file_name,
                file_path,
                err_line,
                err_line,
                contact_future,
            )

    completed_records = []

    # Finish OMR work first while Gemini requests run independently. Rows are
    # finalized only after their own contact future is resolved, so completion
    # order can never attach one sheet's PII to another sheet.
    if num_threads > 1:
        logger.info(f"Processing {len(omr_files)} files with {num_threads} threads...")
        with ThreadPoolExecutor(max_workers=num_threads) as executor:
            future_to_file = {
                executor.submit(process_single_file, file_path, idx): (file_path, idx)
                for idx, file_path in enumerate(omr_files, start=1)
            }
            for future in as_completed(future_to_file):
                file_path, _idx = future_to_file[future]
                try:
                    record = future.result()
                    completed_records.append((_idx, record))
                    status, file_name = record[0], record[1]
                except Exception as exc:
                    logger.error(f"Failed to process {file_path}: {exc}")
                    status, file_name = "error", file_path.name
                with counter_lock:
                    files_counter += 1
                    current_counter = files_counter
                emit_machine_event(
                    f"CRATOR_PROGRESS processed={current_counter} total={total_files} "
                    f"status={status} file={file_name}"
                )
    else:
        logger.info(f"Processing {len(omr_files)} files in single-threaded mode...")
        for idx, file_path in enumerate(omr_files, start=1):
            record = process_single_file(file_path, idx)
            completed_records.append((idx, record))
            files_counter += 1
            log_progress(record[0], record[1])

    if extract_contact_info:
        emit_machine_event(
            "CRATOR_STAGE status=extracting_contact_info "
            "message=Finalizing Gemini contact information"
        )

    # Thread completion order varies by machine and image complexity.  Write
    # rows in the original sorted input order so 1-thread and N-thread exports
    # are byte-for-byte stable apart from timestamps outside the CSV.
    for _input_index, record in sorted(completed_records, key=lambda item: item[0]):
        status, file_name, file_path, results_data, error_data, contact_future = record
        contact_result = resolve_contact_extraction(contact_future, file_name)
        contact_row = contact_result.as_row()
        finalized_results = (
            [*results_data, *contact_row] if results_data is not None else None
        )
        finalized_error = [*error_data, *contact_row] if error_data is not None else None

        # A single writer keeps every CSV row atomic and preserves a stable width.
        with csv_write_lock:
            if status == "success" and finalized_results:
                outputs_namespace.OUTPUT_SET.append(
                    [file_name] + finalized_results[1:]
                )
                pd.DataFrame([finalized_results], dtype=str).to_csv(
                    outputs_namespace.files_obj["Results"],
                    mode="a",
                    quoting=QUOTE_NONNUMERIC,
                    header=False,
                    index=False,
                )
            elif status == "error" and finalized_error:
                outputs_namespace.OUTPUT_SET.append(
                    [
                        file_name,
                        *outputs_namespace.empty_resp,
                        *([""] * (5 + len(CONTACT_INFO_COLUMNS))),
                    ]
                )
                if finalized_results:
                    pd.DataFrame([finalized_results], dtype=str).to_csv(
                        outputs_namespace.files_obj["Results"],
                        mode="a",
                        quoting=QUOTE_NONNUMERIC,
                        header=False,
                        index=False,
                    )
                if check_and_move(
                    constants.ERROR_CODES.NO_MARKER_ERR,
                    file_path,
                    outputs_namespace.paths.errors_dir.joinpath(file_name),
                ):
                    pd.DataFrame(finalized_error, dtype=str).T.to_csv(
                        outputs_namespace.files_obj["Errors"],
                        mode="a",
                        quoting=QUOTE_NONNUMERIC,
                        header=False,
                        index=False,
                    )
            elif status == "multimarked" and finalized_error:
                if check_and_move(
                    constants.ERROR_CODES.MULTI_BUBBLE_WARN,
                    file_path,
                    outputs_namespace.paths.multi_marked_dir.joinpath(file_name),
                ):
                    pd.DataFrame(finalized_error, dtype=str).T.to_csv(
                        outputs_namespace.files_obj["MultiMarked"],
                        mode="a",
                        quoting=QUOTE_NONNUMERIC,
                        header=False,
                        index=False,
                    )

        with stats_lock:
            STATS.files_not_moved += 1

    if contact_executor is not None:
        contact_executor.shutdown(wait=True)

    # Flush/close any legacy file handles before recursive CSV merging.
    for file_key, file_obj in outputs_namespace.files_obj.items():
        if hasattr(file_obj, "close"):
            try:
                file_obj.flush()
                file_obj.close()
            except Exception as exc:
                logger.warning(f"Error closing file handle {file_key}: {exc}")

    print_stats(start_time, files_counter, tuning_config)


def check_and_move(error_code, file_path, filepath2):
    # Keep original input files in place. Earlier versions could move
    # files into Manual folders, but this distribution prioritizes no data loss.
    return True


def print_stats(start_time, files_counter, tuning_config):
    time_checking = max(1, round(time() - start_time, 2))
    log = logger.info
    log("")
    log(f"{'Total file(s) moved': <27}: {STATS.files_moved}")
    log(f"{'Total file(s) not moved': <27}: {STATS.files_not_moved}")
    log("--------------------------------")
    log(
        f"{'Total file(s) processed': <27}: {files_counter} ({'Sum Tallied!' if files_counter == (STATS.files_moved + STATS.files_not_moved) else 'Not Tallying!'})"
    )

    if tuning_config.outputs.show_image_level <= 0:
        log(
            f"\nFinished Checking {files_counter} file(s) in {round(time_checking, 1)} seconds i.e. ~{round(time_checking / 60, 1)} minute(s)."
        )
        log(
            f"{'OMR Processing Rate': <27}: \t ~ {round(time_checking / files_counter, 2)} seconds/OMR"
        )
        log(
            f"{'OMR Processing Speed': <27}: \t ~ {round((files_counter * 60) / time_checking, 2)} OMRs/minute"
        )
    else:
        log(f"\n{'Total script time': <27}: {time_checking} seconds")

    if tuning_config.outputs.show_image_level <= 1:
        log(
            "\nTip: To see some awesome visuals, open config.json and increase 'show_image_level'"
        )
