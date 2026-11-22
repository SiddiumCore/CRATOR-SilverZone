"""Review/test helpers: aligned sheet images, overlay geometry, quick template tests.

The review screen never re-runs OMR: each sheet record carries the 3x3
page->original transform, so the aligned page is re-rendered on demand from
the original scan (sharp, any zoom level) and overlays are drawn from the
template geometry.
"""

from __future__ import annotations

import base64
import json
import shutil
import tempfile
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import cv2
import numpy as np

from src.engine.template_documents import LOCKED_NAME, PLAIN_NAME, read_template, write_template
from src.generic import geometry
from src.generic.fields import (
    DEFAULT_LOW_CONFIDENCE_MARGIN, compile_template, engine_labels, field_values, join_column, light_marks_level, second_mark,
    zone_columns,
)


def encode_jpeg(image: np.ndarray, quality: int = 85) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Could not encode image")
    return encoded.tobytes()


def view_extent(meta: Optional[Dict[str, Any]], page_dimensions: Sequence[int], pad: float = 16.0) -> List[int]:
    """Page-px rectangle a review shows: the marker frame plus every zone.

    Zones are cut from the original scan and may lie outside the frame (contact
    boxes below the bottom markers); the review must show them to be checked.
    Never beyond fields.ZONE_MARGIN of the page on any side.
    """
    from src.generic.fields import ZONE_MARGIN

    width, height = float(page_dimensions[0]), float(page_dimensions[1])
    x0, y0, x1, y1 = 0.0, 0.0, width, height
    for zone in (meta or {}).get("zones") or []:
        rects = [zone.get("rect")] + [output.get("rect") for output in zone.get("outputs") or [] if isinstance(output, dict)]
        for rect in rects:
            if not rect or len(rect) != 4:
                continue
            left, top = float(rect[0]), float(rect[1])
            right, bottom = left + float(rect[2]), top + float(rect[3])
            # Grow only on a side where the zone really lies outside the frame.
            if left < 0:
                x0 = min(x0, left - pad)
            if top < 0:
                y0 = min(y0, top - pad)
            if right > width:
                x1 = max(x1, right + pad)
            if bottom > height:
                y1 = max(y1, bottom + pad)
    mx, my = ZONE_MARGIN * width, ZONE_MARGIN * height
    x0, y0 = int(np.floor(max(x0, -mx))), int(np.floor(max(y0, -my)))
    x1, y1 = int(np.ceil(min(x1, width + mx))), int(np.ceil(min(y1, height + my)))
    return [x0, y0, x1 - x0, y1 - y0]


def sheet_image(record: Dict[str, Any], page_dimensions: Sequence[int], width: int = 1240, aligned: bool = True, extent: Optional[Sequence[float]] = None) -> np.ndarray:
    """Aligned page (template frame, or ``extent`` around it) for a sheet, or the original if unaligned."""
    image = cv2.imread(str(record["path"]), cv2.IMREAD_COLOR)
    if image is None:
        raise FileNotFoundError(f"Sheet image is missing or unreadable: {record['path']}")
    width = max(200, min(4000, int(width)))
    matrix = geometry.matrix_from_list(record.get("M"))
    if aligned and matrix is not None:
        if extent is not None and [int(v) for v in extent] != [0, 0, int(page_dimensions[0]), int(page_dimensions[1])]:
            return geometry.aligned_region_image(image, matrix, extent, width=width)
        return geometry.aligned_page_image(image, matrix, page_dimensions, width=width)
    height = max(1, int(round(image.shape[0] * width / float(image.shape[1]))))
    return cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)


def overlay_model(meta: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Bubble rectangles per engine label plus zone rectangles (page pixels)."""
    if not meta:
        return {"fields": [], "zones": []}
    fields = []
    for field in meta.get("fields", []):
        labels = engine_labels(field)
        values = field_values(field)
        joined = field.get("join") is not None
        column = join_column(field) if joined else None
        ox, oy = field["origin"]
        bw, bh = field["bubble"]
        rows_axis = field["axis"] == "rows"
        items = []
        for index, (label, options) in enumerate(zip(labels, values)):
            bubbles = []
            for position, value in enumerate(options):
                if rows_axis:
                    x = ox + position * field["colGap"]
                    y = oy + index * field["rowGap"]
                else:
                    x = ox + index * field["colGap"]
                    y = oy + position * field["rowGap"]
                bubbles.append({"value": value, "x": round(x, 2), "y": round(y, 2)})
            items.append({"label": label, "column": column or label, "bubbles": bubbles})
        x0 = ox
        y0 = oy
        x1 = ox + field["colGap"] * (field["cols"] - 1) + bw
        y1 = oy + field["rowGap"] * (field["rows"] - 1) + bh
        fields.append(
            {
                "id": field["id"],
                "name": field["name"],
                "kind": field["kind"],
                "role": field.get("role"),
                "multi": bool(field.get("multi")),
                "joined": joined,
                "column": column,
                "bubble": [bw, bh],
                "rect": [x0, y0, x1 - x0, y1 - y0],
                "items": items,
            }
        )
    from src.generic.correction import is_window

    # ``printed``: a correction window (ADR-064; a printed-details zone before), drawn as a problem on a sheet a
    # student wrote on (its note, pr_marked, is the sheet's, not one of its values').
    zones = [
        {"id": zone["id"], "kind": zone["kind"], "name": zone["name"], "rect": zone["rect"], "columns": zone_columns(zone),
         **({"printed": True} if is_window(zone) else {})}
        for zone in meta.get("zones", [])
    ]
    return {"fields": fields, "zones": zones}


def marked_by_label(record: Dict[str, Any], meta: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """Engine label -> marked value string (as read, before reviewer edits)."""
    marked: Dict[str, str] = {}
    raw = record.get("raw") or {}
    values = record.get("values") or {}
    for field in (meta or {}).get("fields", []):
        for label in engine_labels(field):
            if label in raw:
                marked[label] = str(raw[label])
            elif label in values:
                marked[label] = str(values[label])
    return marked


# ---------------------------------------------------------------------------
# Quick test of a (possibly unsaved) template on a few sheets
# ---------------------------------------------------------------------------


def _write_temp_template(document: Dict[str, Any], asset_dir: Optional[Path], temp_dir: Path, marker_bytes: Optional[bytes]) -> Path:
    compiled = compile_template(document)
    if asset_dir and Path(asset_dir).is_dir():
        for item in Path(asset_dir).iterdir():
            if item.is_file() and item.name not in (PLAIN_NAME, LOCKED_NAME) and item.stat().st_size <= 25 * 1024 * 1024:
                shutil.copy2(item, temp_dir / item.name)
    if marker_bytes:
        (temp_dir / "omr_marker.jpg").write_bytes(marker_bytes)
    # A disposable test draft is not a saved user template; tests remain
    # available while the app is waiting for activation.
    return write_template(temp_dir, compiled, protect=False, indent=None)


_TEST_READER: Any = None
_TEST_READER_LOCK = threading.Lock()
# AI answers of sample sheets, so re-testing the same sheets (a calibration change re-tests
# at once) never pays for them again: (sheet, file size and time, the zones read) -> answer.
_AI_TEST_CACHE: "OrderedDict[str, Any]" = OrderedDict()
_AI_TEST_CACHE_SIZE = 96
_AI_TEST_LOCK = threading.Lock()


def _set_values(record: Dict[str, Any], values: Dict[str, str], uncertain: Sequence[str], quiet: set, crossed: Sequence[str] = ()) -> None:
    from src.generic.assemble import issue

    record["_hwRead"] = True  # its status is worked out again (read_test_handwriting)
    record.setdefault("values", {}).update(values)
    issues = record.setdefault("issues", [])
    for name in uncertain:
        if name in values and name not in quiet and name not in crossed:
            issues.append(issue(name, "icr_low"))
    for name in crossed:
        if name in values:
            issues.append(issue(name, "hw_crossed"))


def _read_offline_handwriting(records: List[Dict[str, Any]], zones: Sequence[Dict[str, Any]], quiet: set,
                              printed: Optional[Dict[str, str]] = None) -> None:
    """Fill offline handwriting values into test records (the batch run reads
    them in the handwriting process; a test of a few sheets reads them here).
    ``printed``: the printed-details values and their printed labels, read as a
    run reads them (handwriting.run_handwriting_extraction): the label left out, and none of
    the offline reader's doubts about print (bold print looks crossed out to it)."""
    if not zones:
        return
    printed = printed or {}
    from src.generic import handwriting_local
    from src.generic.fields import local_text_targets

    if not handwriting_local.available():
        return
    global _TEST_READER
    targets = [target for zone in zones for target in local_text_targets(zone)]
    with _TEST_READER_LOCK:
        if _TEST_READER is None:
            _TEST_READER = handwriting_local.LocalTextReader.load()
        for record in records:
            matrix = geometry.matrix_from_list(record.get("M"))
            image = cv2.imread(str(record["path"]), cv2.IMREAD_GRAYSCALE) if matrix is not None else None
            if image is None:
                continue
            crops = [geometry.warp_page_rect(image, matrix, rect, max_side=1600) for _, rect, _ in targets]
            scales = [crop.shape[1] / max(1.0, float(rect[2])) for crop, (_, rect, _) in zip(crops, targets)]
            results = _TEST_READER.read(crops, [target[2] for target in targets], scales)
            values = {name: str(result.get("text") or "") for (name, _, _), result in zip(targets, results)}
            uncertain = [name for (name, _, _), result in zip(targets, results) if result.get("low")]
            crossed = [name for (name, _, _), result in zip(targets, results) if result.get("crossed")]
            if printed:
                from src.generic.printed_check import clean_printed

                for name in printed.keys() & values.keys():
                    values[name] = clean_printed(values[name], printed[name])
                uncertain = [name for name in uncertain if name not in printed]
                crossed = [name for name in crossed if name not in printed]
            _set_values(record, values, uncertain, quiet, crossed)


def _ai_cache_key(path: Path, zones: Sequence[Dict[str, Any]], matrix: Any, offset: Sequence[int] = (0, 0)) -> Optional[str]:
    """The sheet (and its file), how it is aligned, and the zones as the template has them:
    a calibration offset (``offset``, which moves every zone) does not count, so moving the
    boxes while calibrating reuses the answers; changing a zone or the alignment does not."""
    from src.generic.runstore import path_key

    try:
        stat = Path(path).stat()
    except OSError:
        return None
    dx, dy = (int(value) for value in offset)
    plan = [
        {"rect": [zone["rect"][0] - dx, zone["rect"][1] - dy, zone["rect"][2], zone["rect"][3]], "outputs": zone.get("outputs")}
        for zone in zones
    ]
    aligned = [round(float(value), 3 if index % 3 != 2 else 0) for index, value in enumerate(np.asarray(matrix, dtype=float).ravel()[:6])]
    return json.dumps([path_key(path), stat.st_size, stat.st_mtime_ns, aligned, plan], sort_keys=True)


def _read_ai_handwriting(records: List[Dict[str, Any]], zones: Sequence[Dict[str, Any]], page: Sequence[int], quiet: set, api_key: str, extractor: Any = None, offset: Sequence[int] = (0, 0),
                         instructions: str = "", emails: Sequence[str] = ()) -> Dict[str, Any]:
    """Read the AI zones of the sample sheets (one request per sheet; answers are kept for
    re-tests). Returns ``{"failed": sheets the AI could not read, "error": the first reason}``."""
    from concurrent.futures import ThreadPoolExecutor

    from src.generic.handwriting import MAX_ZONE_SIDE, GeminiZoneExtractor, HandwritingError
    from src.generic.zones import crop_zone

    outcome: Dict[str, Any] = {"failed": 0, "error": None}
    if not zones:
        return outcome
    if extractor is None:
        extractor = GeminiZoneExtractor(api_key, zones, instructions=instructions)

    def read(record: Dict[str, Any]) -> None:
        matrix = geometry.matrix_from_list(record.get("M"))
        if matrix is None:
            return  # a sheet that could not be aligned: no request
        key = _ai_cache_key(Path(record["path"]), zones, matrix, offset)
        with _AI_TEST_LOCK:
            cached = _AI_TEST_CACHE.get(key) if key else None
            if cached is not None:
                _AI_TEST_CACHE.move_to_end(key)  # type: ignore[arg-type]
        if cached is None:
            image = cv2.imread(str(record["path"]), cv2.IMREAD_GRAYSCALE)
            if image is None:
                return
            try:
                crops = [crop_zone(image, matrix, zone, page, pad=0.02, max_side=MAX_ZONE_SIDE) for zone in zones]
                cached = extractor.extract(crops)
            except Exception as exc:  # a dropped connection or a bad crop on one sheet never fails the test
                reason = str(exc)[:200] if isinstance(exc, HandwritingError) else "AI reading failed on this sheet"
                record["hwError"] = reason
                with _AI_TEST_LOCK:
                    outcome["failed"] += 1
                    outcome["error"] = outcome["error"] or reason
                return
            if key:
                with _AI_TEST_LOCK:
                    _AI_TEST_CACHE[key] = cached
                    while len(_AI_TEST_CACHE) > _AI_TEST_CACHE_SIZE:
                        _AI_TEST_CACHE.popitem(last=False)
        values, uncertain = cached
        from src.generic.value_checks import keep_ai_reading, tidy_emails

        tidied = tidy_emails(values, emails)  # AI's e-mail addresses tidied as a run tidies them (ADR-062)
        keep_ai_reading(record, values, tidied, list(values))
        _set_values(record, tidied, list(uncertain), quiet)

    with ThreadPoolExecutor(max_workers=min(6, max(1, len(records))), thread_name_prefix="crator-test-ai") as executor:
        list(executor.map(read, records))
    return outcome


def _mark_printed(records: List[Dict[str, Any]], meta: Optional[Dict[str, Any]], template_dir: Path) -> None:
    """The printed-details check on the sample sheets, as a run makes it (handwriting.PrintedCheck): a sheet a
    student wrote on gets the run's note, ``pr_marked`` (a run gives it 1 in the Correction column). Only with the
    template's own picture: without its print, the print itself would count as writing."""
    from src.generic.assemble import issue
    from src.generic.handwriting import PrintedCheck

    check = PrintedCheck({"crator": meta or {}}, template_dir)
    if not check.zones or check.reference is None:
        return
    for record in records:
        matrix = geometry.matrix_from_list(record.get("M"))
        if matrix is None:
            continue
        try:
            marked = check.marked(Path(record["path"]), matrix)
        except Exception:  # a run says "could not be checked" on such a sheet; a test leaves it out
            continue
        if marked:
            record.setdefault("issues", []).append(issue("", "pr_marked"))


def read_test_handwriting(records: List[Dict[str, Any]], meta: Optional[Dict[str, Any]], page: Sequence[int], engine: Optional[str] = None, api_key: str = "", extractor: Any = None, offset: Sequence[int] = (0, 0),
                          template_dir: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Read the handwriting of the sample sheets as a run with this choice would (handwriting_plan).

    ``engine``: the Process screen's choice, ``template`` (each box as set in
    the template: the boxes set to AI with AI, only with ``api_key``; without
    one they are read offline as a run would), ``local`` (Offline only; also
    when not given: a test never uses AI unless asked) or ``off``. ``ai`` is
    read as ``template``. ``offset``: the calibration offset the zones were
    moved by (AI answers are kept across it). ``template_dir``: the template's
    folder (its picture), for the printed-details check (``_mark_printed``).
    Returns what the test window says about it, or None without handwriting boxes.
    """
    from src.generic.assemble import sheet_status
    from src.generic.fields import checked_columns, quiet_columns
    from src.generic.value_checks import form_issues
    from src.generic.handwriting_plan import ai_boxes, handwriting_zones, normalize_choice, plan_zones, printed_zone, worker_engine, zone_name

    if not handwriting_zones(meta):
        return None
    try:
        choice = normalize_choice(engine or "local")
    except ValueError:
        choice = "local"
    info: Dict[str, Any] = {"reader": choice, "offline": [], "ai": [], "skipped": [], "aiReadOffline": [], "failed": 0, "error": None, "noKey": False}
    if choice == "off":
        return info
    plan = worker_engine(choice, ai_ready=bool(api_key or extractor))
    ai_zones, offline_zones, skipped = plan_zones(meta, plan)
    names = lambda zones: [zone_name(zone) for zone in zones]  # noqa: E731
    set_to_ai = set(names(ai_boxes(meta)))
    info["skipped"] = names(skipped)
    # As set in the template without an AI key: the boxes set to AI are read offline (or left blank), as a run reads them.
    info["noKey"] = choice == "template" and plan == "local" and bool(set_to_ai)
    info["offline"], info["ai"] = names(offline_zones), names(ai_zones)
    info["aiReadOffline"] = [name for name in info["offline"] if name in set_to_ai]
    quiet = quiet_columns(meta)
    printed = {output["name"]: str(output.get("label") or "")
               for zone in handwriting_zones(meta) if printed_zone(zone) for output in zone.get("outputs") or []}
    _read_offline_handwriting(records, offline_zones, quiet, printed)
    if ai_zones:
        from src.generic.handwriting import ai_instructions

        from src.generic.fields import email_columns

        info.update(_read_ai_handwriting(records, ai_zones, page, quiet, api_key, extractor, offset, ai_instructions(meta), email_columns(meta)))
    if printed and template_dir is not None:
        _mark_printed(records, meta, Path(template_dir))
    checks = checked_columns(meta)
    for record in records:
        read = record.pop("_hwRead", False)
        if read and checks:
            # An e-mail address or mobile number not in its form, as a batch flags it (runstore.load_run).
            record.setdefault("issues", []).extend(form_issues(record.get("values") or {}, checks))
        if read and record.get("status") != "error":
            record["status"] = sheet_status(record.get("issues") or [])
    return info


def test_template_on_sheets(
    document: Dict[str, Any],
    sheet_paths: Sequence[Path],
    asset_dir: Optional[Path] = None,
    marker_bytes: Optional[bytes] = None,
    resource_config: Optional[Path] = None,
    image_width: int = 1100,
    include_images: bool = True,
    handwriting_engine: Optional[str] = None,
    api_key: str = "",
    calibration_offset: Sequence[int] = (0, 0),
) -> Dict[str, Any]:
    """Read up to a handful of sheets in-process; returns records + images.

    Used by the Test tab: the operator sees exactly what the batch run will
    read (same SheetProcessor code path) before processing thousands.
    ``handwriting_engine`` / ``api_key``: see ``read_test_handwriting``.
    """
    from concurrent.futures import ThreadPoolExecutor

    from src.generic.runner import SheetProcessor

    paths = [Path(path) for path in sheet_paths][:12]
    with tempfile.TemporaryDirectory(prefix="crator_test_") as temp_name:
        temp_dir = Path(temp_name)
        template_path = _write_temp_template(document, asset_dir, temp_dir, marker_bytes)
        base = paths[0].parent if paths else temp_dir
        processor = SheetProcessor(
            str(template_path),
            str(temp_dir),
            str(resource_config) if resource_config else None,
            str(base),
            str(temp_dir / "out"),
            True,
            True,
            False,
            True,
        )
        with ThreadPoolExecutor(max_workers=min(6, max(1, len(paths)))) as executor:
            records = list(executor.map(lambda item: processor.process(item[0], item[1]), enumerate(paths)))
        compiled = read_template(template_path)
    # A Decide template is tested as it reads by its rules (the in-house Intelligence switch is a Results
    # screen choice; the test shows what the template's Second mark setting gives, as before).
    for record in records:
        layer = record.pop("ai", None)
        if layer:
            record["values"] = dict(record.get("values") or {}, **(layer.get("values") or {}))
            record["issues"] = list(layer.get("issues") or [])
            record["status"] = layer.get("status", record.get("status"))
            record["light"] = layer.get("light", record.get("light"))
    for record in records:
        # The correction window (ADR-064): checked by the bubble reading, whatever the handwriting choice; a sheet
        # written on gets the run's note (1 in the Correction column of a run).
        if record.get("printedCheck") == "marked":
            from src.generic.assemble import issue

            record.setdefault("issues", []).append(issue("", "pr_marked"))
    meta = compiled.get("crator")
    page = compiled["pageDimensions"]
    handwriting = read_test_handwriting(records, meta, page, handwriting_engine, api_key, offset=calibration_offset,
                                        template_dir=Path(asset_dir) if asset_dir else None)
    extent = view_extent(meta, page)
    # Same detail per page pixel when the view reaches past the frame.
    extent_width = int(round(image_width * extent[2] / float(page[0])))
    results = []
    for record in records:
        entry = {
            "file": record["file"],
            "path": record["path"],
            "status": record["status"],
            "issues": record.get("issues", []),
            "values": record.get("values", {}),
            "marked": marked_by_label(record, meta),
            "stats": record.get("stats", {}),
            "zones": record.get("zones", {}),
            "timing": record.get("t", {}),
            "aligned": record.get("M") is not None,
        }
        if record.get("hwError"):
            entry["hwError"] = record["hwError"]
        if include_images:
            try:
                image = sheet_image(record, page, width=extent_width, aligned=True, extent=extent)
                entry["image"] = "data:image/jpeg;base64," + base64.b64encode(encode_jpeg(image, 82)).decode("ascii")
                entry["imageSize"] = [int(image.shape[1]), int(image.shape[0])]
            except Exception as exc:
                entry["imageError"] = str(exc)[:200]
        results.append(entry)
    return {
        "pageDimensions": page,
        "extent": extent,
        "columns": processor.columns,
        "overlay": overlay_model(meta),
        "lowConfidenceMargin": float(((meta or {}).get("review") or {}).get("lowConfidenceMargin", DEFAULT_LOW_CONFIDENCE_MARGIN)),
        "lightMarks": light_marks_level(meta),
        "secondMark": second_mark(meta),
        "sheets": results,
        # How the handwriting was read (None without handwriting boxes).
        "handwriting": handwriting,
    }
