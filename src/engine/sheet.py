"""A sheet template as the engine uses it: page size, field blocks with their
bubble grid, output columns, and the straightening steps.

The file format is CRATOR's ``template.json`` (``pageDimensions``,
``bubbleDimensions``, ``fieldBlocks``, ``preProcessors``, ``customLabels``,
``outputColumns``, ``emptyValue``; CRATOR templates add a ``crator`` block that
``src.generic.fields.compile_template`` turns into these keys).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from src.engine.labels import FIELD_TYPES, LABEL_PATTERN, TemplateError, expand_labels, sorted_columns
from src.engine.settings import Settings
from src.log import logger


@dataclass(frozen=True)
class Bubble:
    x: int
    y: int
    label: str
    value: str


@dataclass
class Block:
    """A group of fields laid out on a regular grid (one field = one row of bubbles)."""

    name: str
    origin: List[int]
    bubble_size: List[int]  # [width, height]
    empty_value: str
    rows: List[List[Bubble]] = field(default_factory=list)
    size: List[int] = field(default_factory=list)  # [width, height] of the whole block

    @property
    def labels(self) -> List[str]:
        return [row[0].label for row in self.rows]


@dataclass
class Straightened:
    """The result of straightening one scan."""

    page: np.ndarray  # the straightened page (processing scale)
    matrix: np.ndarray  # 3x3: original scan pixels -> page pixels
    source_shape: Tuple[int, int]  # (rows, cols) of the original scan
    marker_centres: Optional[List[List[float]]] = None  # corner markers found, page pixels
    marker_centres_original: Optional[List[List[float]]] = None  # same markers, original scan pixels
    turned: bool = False  # scanned upside down: read from the scan turned, the turn folded into ``matrix`` (ADR-063)
    orient: Optional[List[float]] = None  # [upright, turned] scores when the upside-down test was not clear (ADR-063)

    @property
    def shape(self) -> Tuple[int, int]:
        return tuple(self.page.shape[:2])  # type: ignore[return-value]


def _layout_block(name: str, spec: Dict[str, Any], default_bubble: Sequence[float], default_empty: str) -> Block:
    """Expand a field block into its bubbles.

    Options run along the block's direction (down for "vertical", across for
    "horizontal") every ``bubblesGap`` pixels; the next field starts
    ``labelsGap`` further the other way. Positions are added up one step at
    a time from the origin and rounded at the end, so templates always give
    the same pixels.
    """
    if spec.get("fieldType") is not None:
        spec = {**spec, **FIELD_TYPES[spec["fieldType"]]}
    values = [str(value) for value in spec["bubbleValues"]]
    vertical = spec.get("direction", "vertical") == "vertical"
    along, across = (1, 0) if vertical else (0, 1)
    bubble = list(spec.get("bubbleDimensions") or default_bubble)
    labels = expand_labels(f"Field block '{name}'", spec["fieldLabels"])
    if not labels or not values:
        raise TemplateError(f"Field block '{name}' needs at least one label and one option")
    origin = [int(value) for value in spec["origin"]]  # whole numbers (666.0 is allowed)
    options_span = int(spec["bubblesGap"] * (len(values) - 1) + bubble[along])
    fields_span = int(spec["labelsGap"] * (len(labels) - 1) + bubble[across])
    block = Block(
        name=name,
        origin=origin,
        bubble_size=bubble,
        empty_value=spec.get("emptyValue", default_empty),
        size=[fields_span, options_span] if vertical else [options_span, fields_span],
    )
    start = [float(origin[0]), float(origin[1])]
    for label in labels:
        point = list(start)
        row = []
        for value in values:
            row.append(Bubble(round(point[0]), round(point[1]), label, value))
            point[along] += spec["bubblesGap"]
        block.rows.append(row)
        start[across] += spec["labelsGap"]
    return block


def _check_document(document: Dict[str, Any], path: Path) -> List[str]:
    """What is wrong with a template document (empty when it is usable)."""
    from src.engine.steps import STEPS

    problems: List[str] = []

    def number(value: Any, whole: bool) -> bool:
        # Whole numbers may be written 666 or 666.0, as JSON allows.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return float(value).is_integer() if whole else True

    def pair(value: Any, where: str, integers: bool = True) -> None:
        if not (isinstance(value, list) and len(value) == 2 and all(number(v, integers) and v >= 0 for v in value)):
            problems.append(f"{where} must be two {'whole ' if integers else ''}numbers, 0 or more")

    known = {"bubbleDimensions", "pageDimensions", "preProcessors", "fieldBlocks", "customLabels", "outputColumns", "emptyValue", "infoExtraction", "crator"}
    for key in ("bubbleDimensions", "pageDimensions", "preProcessors", "fieldBlocks"):
        if key not in document:
            problems.append(f"'{key}' is missing")
    for key in document:
        if key not in known:
            problems.append(f"'{key}' is not a template setting (check the spelling and camelCase)")
    if "bubbleDimensions" in document:
        pair(document["bubbleDimensions"], "'bubbleDimensions'")
    if "pageDimensions" in document:
        pair(document["pageDimensions"], "'pageDimensions'")
    if not isinstance(document.get("emptyValue", ""), str):
        problems.append("'emptyValue' must be text")
    steps = document.get("preProcessors", [])
    if not isinstance(steps, list):
        problems.append("'preProcessors' must be a list")
        steps = []
    for index, step in enumerate(steps):
        if not isinstance(step, dict) or "name" not in step or "options" not in step:
            problems.append(f"preProcessors[{index}] needs a 'name' and 'options'")
            continue
        if step["name"] not in STEPS:
            problems.append(f"preProcessors[{index}]: '{step['name']}' is not a known step ({', '.join(sorted(STEPS))})")
            continue
        options = step["options"]
        if not isinstance(options, dict):
            problems.append(f"preProcessors.{step['name']}.options must be an object")
            continue
        allowed = STEPS[step["name"]].OPTIONS
        for key in options:
            if key not in allowed:
                problems.append(f"preProcessors.{step['name']}: '{key}' is not an option of this step")
        for key in STEPS[step["name"]].REQUIRED:
            if key not in options:
                problems.append(f"preProcessors.{step['name']}: '{key}' is required")
    blocks = document.get("fieldBlocks", {})
    if not isinstance(blocks, dict):
        problems.append("'fieldBlocks' must be an object")
        blocks = {}
    for name, block in blocks.items():
        where = f"fieldBlocks.{name}"
        if not isinstance(block, dict):
            problems.append(f"{where} must be an object")
            continue
        for key in ("origin", "bubblesGap", "labelsGap", "fieldLabels"):
            if key not in block:
                problems.append(f"{where}: '{key}' is missing")
        has_type = "fieldType" in block
        has_custom = "bubbleValues" in block and "direction" in block
        if has_type == has_custom:
            problems.append(f"{where} needs either 'fieldType' or both 'bubbleValues' and 'direction'")
        if has_type and block["fieldType"] not in FIELD_TYPES:
            problems.append(f"{where}: unknown fieldType '{block['fieldType']}'")
        if "direction" in block and block["direction"] not in ("horizontal", "vertical"):
            problems.append(f"{where}: 'direction' must be horizontal or vertical")
        if "origin" in block:
            pair(block["origin"], f"{where}.origin")
        if "bubbleDimensions" in block:
            pair(block["bubbleDimensions"], f"{where}.bubbleDimensions", integers=False)
        for gap in ("bubblesGap", "labelsGap"):
            if gap in block and (not isinstance(block[gap], (int, float)) or isinstance(block[gap], bool) or block[gap] < 0):
                problems.append(f"{where}: '{gap}' must be a number, 0 or more")
        if "bubbleValues" in block and not (isinstance(block["bubbleValues"], list) and all(isinstance(v, str) for v in block["bubbleValues"])):
            problems.append(f"{where}: 'bubbleValues' must be a list of texts")
        if "emptyValue" in block and not isinstance(block["emptyValue"], str):
            problems.append(f"{where}: 'emptyValue' must be text")
        if "fieldLabels" in block and not _labels_ok(block["fieldLabels"]):
            problems.append(f"{where}: 'fieldLabels' must be a list of labels like q1 or q1..20")
    custom = document.get("customLabels", {})
    if not isinstance(custom, dict) or not all(_labels_ok(specs) for specs in custom.values()):
        problems.append("'customLabels' must map each name to a list of labels")
    if not _labels_ok(document.get("outputColumns", [])):
        problems.append("'outputColumns' must be a list of labels")
    extraction = document.get("infoExtraction")
    if extraction is not None:
        region = extraction.get("region") if isinstance(extraction, dict) else None
        lowest = {"x": 0, "y": 0, "width": 1, "height": 1}
        if not isinstance(region, dict) or not all(number(region.get(k), True) and region[k] >= low for k, low in lowest.items()):
            problems.append("'infoExtraction.region' needs whole-number x and y (0 or more) and width and height (1 or more)")
    return problems


def _labels_ok(specs: Any) -> bool:
    return isinstance(specs, list) and all(isinstance(spec, str) and LABEL_PATTERN.match(spec) for spec in specs)


class SheetTemplate:
    """Loads a template.json and reads sheets with it.

    One instance can be shared by threads: straightening and reading keep no
    state between sheets.
    """

    def __init__(self, path: Path, settings: Settings) -> None:
        from src.engine.steps import STEPS

        self.path = Path(path)
        self.settings = settings
        try:
            from src.engine.template_documents import TemplateLocked, read_template, template_file

            self.path = template_file(self.path)
            document = read_template(self.path)
        except TemplateLocked:
            raise
        except (OSError, ValueError) as exc:
            raise TemplateError(f"The template {self.path} could not be read: {exc}") from None
        if not isinstance(document, dict):
            raise TemplateError(f"The template {self.path} must contain a JSON object")
        document = {"preProcessors": [], "emptyValue": "", "customLabels": {}, "outputColumns": [], **document}
        problems = _check_document(document, self.path)
        if problems:
            raise TemplateError(f"The template {self.path} cannot be used: " + "; ".join(problems))
        self.document = document
        self.page_size: List[int] = [int(value) for value in document["pageDimensions"]]
        self.bubble_size: List[int] = [int(value) for value in document["bubbleDimensions"]]
        self.empty_value: str = document["emptyValue"]
        self.info_extraction: Dict[str, Any] = document.get("infoExtraction") or {}
        self.steps = []
        for step in document["preProcessors"]:
            try:
                self.steps.append(STEPS[step["name"]](step["options"], self.path.parent, settings))
            except TemplateError:
                raise
            except (TypeError, ValueError, ZeroDivisionError) as exc:
                raise TemplateError(f"The template {self.path} cannot be used: preProcessors.{step['name']}: an option has a wrong value ({exc})") from None

        self.blocks: List[Block] = []
        self.labels: List[str] = []
        for name, spec in document["fieldBlocks"].items():
            block = _layout_block(name, spec, self.bubble_size, self.empty_value)
            repeated = set(self.labels).intersection(block.labels)
            if repeated:
                raise TemplateError(f"Field block '{name}' uses label(s) another block already has: {sorted(repeated)}")
            width, height = self.page_size
            x, y = block.origin
            if x < 0 or y < 0 or x + block.size[0] >= width or y + block.size[1] >= height:
                raise TemplateError(
                    f"Field block '{name}' (origin {block.origin}, size {block.size}) does not fit on the page ({self.page_size})"
                )
            self.blocks.append(block)
            self.labels.extend(block.labels)

        known = set(self.labels)
        self.joined: Dict[str, List[str]] = {}  # customLabels: column -> labels joined into it
        used: set = set()
        for column, specs in document["customLabels"].items():
            parts = expand_labels(f"Custom label '{column}'", specs)
            missing = sorted(set(parts) - known)
            if missing:
                raise TemplateError(f"Custom label '{column}' refers to labels no field block has: {missing}")
            if used.intersection(parts):
                raise TemplateError(f"Custom label '{column}' shares labels with another custom label")
            used.update(parts)
            self.joined[column] = parts
        self.plain_labels: List[str] = [label for label in self.labels if label not in used]

        columns = expand_labels("Output columns", document["outputColumns"])
        if not columns:
            columns = sorted_columns(self.plain_labels + list(self.joined))
        unknown = sorted(set(columns) - known - set(self.joined))
        if unknown:
            raise TemplateError(f"Output columns not found in the field blocks or custom labels: {unknown}")
        uncovered = sorted(set(self.plain_labels + list(self.joined)) - set(columns))
        if uncovered:
            logger.warning(f"Some labels are not in the output columns: {uncovered}")
        self.output_columns: List[str] = columns

    def __str__(self) -> str:
        return str(self.path)

    def excluded_files(self) -> List[Path]:
        """Files of the template folder that are not sheets (marker, reference image)."""
        files: List[Path] = []
        for step in self.steps:
            files.extend(step.excluded_files())
        return files

    def straighten(self, image: np.ndarray, source: object = "", repair: int = 0,
                   memo: Optional[Dict[int, Dict[str, Any]]] = None) -> Optional[Straightened]:
        """Resize a grey scan to the processing size and run the template's steps.

        Returns None when a step cannot find what it needs (markers, page edges).
        ``repair`` (1, 2, ...) asks the marker step for its next repaired frame
        (``MarkerCrop.repairs``); None when it has no more.
        ``memo``: one dict per sheet, passed to every call for the same ``image``
        (``straighten_checked``); the marker step keeps its search there, so a repair
        does not search again, and a sheet without repairs returns at once.
        """
        import cv2

        from src.engine.imaging import corners_in_order, scale_to, scaling_matrix
        from src.engine.steps import MarkerCrop

        if repair and memo is not None:
            for step in self.steps:
                if isinstance(step, MarkerCrop):
                    options = step.repair_options(memo.get(id(step)))
                    if options is not None and repair > len(options):
                        return None
        rows, cols = image.shape[:2]
        width = self.settings.dimensions.processing_width
        height = self.settings.dimensions.processing_height
        page = scale_to(image, width, height)
        matrix = scaling_matrix(cols, rows, width, height)
        centres = None
        centres_original = None
        for step in self.steps:
            if isinstance(step, MarkerCrop) and (repair or memo is not None):
                outcome = step.apply(page, source, repair=repair, memo=None if memo is None else memo.setdefault(id(step), {}))
            else:
                outcome = step.apply(page, source)
            if outcome is None:
                return None
            page, transform, found = outcome
            if found:
                # The prefix can stretch x and y differently; angles must be measured on the scan.
                points = corners_in_order(np.asarray(found, dtype=np.float32))
                centres_original = cv2.perspectiveTransform(
                    points.reshape(1, -1, 2), np.linalg.inv(matrix),
                ).reshape(-1, 2).tolist()
            if transform is not None:
                matrix = np.asarray(transform, dtype=np.float64) @ matrix
            centres = found or centres
        return Straightened(page=page, matrix=matrix, source_shape=(rows, cols), marker_centres=centres,
                            marker_centres_original=centres_original)

    def marker_size_hint(self, image: np.ndarray) -> Optional[float]:
        """The marker size this scan clearly matches at (all four corners, with
        ``MarkerCrop.HINT_MARGIN``), found by the full search; None when the template
        has no marker step or the scan does not clearly show its four markers."""
        from src.engine.imaging import scale_to
        from src.engine.steps import MarkerCrop

        page = scale_to(image, self.settings.dimensions.processing_width, self.settings.dimensions.processing_height)
        for step in self.steps:
            if isinstance(step, MarkerCrop):
                return step.clear_size(page)
            outcome = step.apply(page, "")
            if outcome is None:
                return None
            page = outcome[0]
        return None

    def set_marker_size_hint(self, factor: Optional[float]) -> None:
        """Give every marker step the batch's usual marker size (before threads start reading)."""
        from src.engine.steps import MarkerCrop

        for step in self.steps:
            if isinstance(step, MarkerCrop):
                step.size_hint = factor

    def read(self, page: np.ndarray, field_stats: Optional[Dict[str, tuple]] = None, normal: Optional[Dict[str, Dict]] = None) -> Tuple[Dict[str, str], bool]:
        """Read every field on a straightened page: ``(answers, any_field_multi_marked)``.

        ``field_stats`` (optional) receives per label ``(marks found, margin to
        the threshold, centre-ink look used, Light marks look used, unsure,
        solid-centre look used)``. ``normal`` (optional, Second mark "decide"):
        receives the ordinary ("Flag if strong") reading too (``read_marks``).
        """
        from src.engine.marks import read_marks

        return read_marks(self, page, field_stats, normal=normal)

    def draw_layout(self, page: np.ndarray) -> np.ndarray:
        """The page at template size with each block outlined and each bubble boxed (a preview)."""
        import cv2

        from src.engine.imaging import scale_to

        canvas = scale_to(page, self.page_size[0], self.page_size[1]).copy()
        for block in self.blocks:
            x, y = block.origin
            cv2.rectangle(canvas, (int(x), int(y)), (int(x + block.size[0]), int(y + block.size[1])), 50, 3)
            width, height = block.bubble_size
            inset_x, inset_y = width / 10, height / 10
            for row in block.rows:
                for bubble in row:
                    cv2.rectangle(
                        canvas,
                        (int(bubble.x + inset_x), int(bubble.y + inset_y)),
                        (int(bubble.x + width - inset_x), int(bubble.y + height - inset_y)),
                        130,
                        2,
                    )
        return canvas

    def joined_answers(self, answers: Dict[str, str]) -> Dict[str, str]:
        """Answers with each custom label's parts joined into one value."""
        result = {column: "".join(answers[label] for label in parts) for column, parts in self.joined.items()}
        for label in self.plain_labels:
            result[label] = answers[label]
        return result
