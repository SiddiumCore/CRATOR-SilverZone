"""Example bubbles for the template setting "Light marks", read by the real engine.

The drawer's template settings and the test window show a row of example
marks, strongest to faintest, and which of them each Light marks level reads.
This tool makes those examples truthful:

1. renders a sheet with the sheet designer (the same code as printed CRATOR
   sheets: grey rings with the option letter inside),
2. draws one example mark per question like a real one (pencil graphite
   grain, ballpoint ink, light strokes, an erased mark, a smudge), then
   "scans" the page (slight rotation, blur, paper noise, JPEG),
3. reads the scan with the batch runner (SheetProcessor) once per level,
4. writes ``web/src/components/light-marks/<id>.webp`` (each example bubble
   cut from the scan the engine read) and ``examples.json`` (read or not, per
   level).

The files are written only when the table holds for 12 small changes to the
same scan (softer or sharper, other JPEG quality), so rendering differences
between computers cannot change it, and when each level reads a run of
examples from the strongest one (the screen marks "read up to here").

    python -m src.tools.make_light_mark_examples              write the files
    python -m src.tools.make_light_mark_examples --check 100  also report how
        often each example agrees on 100 other scans (other noise and placement)

tests/test_light_marks.py rebuilds the table in memory and compares it with
examples.json, so the screen can never claim what the engine does not do.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.engine.template_documents import write_template

OUT_DIR = ROOT / "web" / "src" / "components" / "light-marks"
LEVELS = ("standard", "sensitive", "very-sensitive")
DPI = 150.0
SEED = 2026
SWATCH_PX = 96  # shown at 48 px (2x for sharp screens)
OPTION = "B"

# (id, label, mark, strength): strongest to faintest. ``strength`` scales how
# dark the mark is (1 = a typical one). The faint ones are chosen inside their
# level's limits: on 100 other scans each agrees at least 98 times in 100.
EXAMPLES: List[Tuple[str, str, str, float]] = [
    ("pen-fill", "Pen fill", "pen_fill", 1.0),
    ("pencil-fill", "Pencil fill", "pencil_fill", 1.0),
    ("half-fill", "Half filled", "half_fill", 1.0),
    ("tick", "Tick", "tick", 1.0),
    ("cross", "Cross", "cross", 1.0),
    ("dot", "Small dot", "dot", 1.0),
    ("light-pencil", "Light pencil", "light_pencil", 1.0),
    ("thin-circle", "Thin pen circle", "thin_circle", 1.0),
    ("faint-scribble", "Faint scribble", "scribble", 1.0),
    ("fainter-scribble", "Very faint scribble", "scribble", 0.5),
    ("smudge", "Light smudge", "smudge", 0.62),
    ("erased", "Erased mark", "erased", 0.35),
    ("empty", "Empty bubble", "none", 1.0),
]


# ---------------------------------------------------------------------------
# Marks
# ---------------------------------------------------------------------------

SUPERSAMPLE = 4  # masks are drawn 4x larger and averaged down: fractional line widths


def _down(mask: np.ndarray) -> np.ndarray:
    height, width = mask.shape
    return cv2.resize(mask.astype(np.float32) / 255.0, (width // SUPERSAMPLE, height // SUPERSAMPLE), interpolation=cv2.INTER_AREA)


def _scaled(value: float) -> int:
    return int(round((value + 0.5) * SUPERSAMPLE - 0.5))


def _disc(size: int, cx: float, cy: float, radius: float) -> np.ndarray:
    mask = np.zeros((size * SUPERSAMPLE, size * SUPERSAMPLE), np.uint8)
    cv2.circle(mask, (_scaled(cx), _scaled(cy)), int(round(radius * SUPERSAMPLE)), 255, -1, cv2.LINE_AA)
    return _down(mask)


def _ring(size: int, cx: float, cy: float, radius: float, width: float) -> np.ndarray:
    mask = np.zeros((size * SUPERSAMPLE, size * SUPERSAMPLE), np.uint8)
    cv2.circle(mask, (_scaled(cx), _scaled(cy)), int(round(radius * SUPERSAMPLE)), 255, max(1, int(round(width * SUPERSAMPLE))), cv2.LINE_AA)
    return _down(mask)


def _line(size: int, points: Sequence[Tuple[float, float]], width: float) -> np.ndarray:
    mask = np.zeros((size * SUPERSAMPLE, size * SUPERSAMPLE), np.uint8)
    pts = np.array([[_scaled(x), _scaled(y)] for x, y in points], np.int32).reshape(-1, 1, 2)
    cv2.polylines(mask, [pts], False, 255, max(1, int(round(width * SUPERSAMPLE))), cv2.LINE_AA)
    return _down(mask)


def _grain(rng: np.random.Generator, size: int, sigma: float) -> np.ndarray:
    noise = cv2.GaussianBlur(rng.normal(0, 1, (size, size)).astype(np.float32), (0, 0), sigma)
    return noise / max(1e-6, float(noise.std()))


def mark_layer(mark: str, size: int, diameter: float, rng: np.random.Generator, strength: float) -> Tuple[np.ndarray, np.ndarray]:
    """``(alpha, ink)`` of a mark centred in a ``size`` px square (150 dpi).

    ``ink`` is the grey the mark leaves on white paper; it is multiplied onto
    the page, so ink over the printed ring makes it darker, as on paper.
    """
    centre = size / 2.0 - 0.5
    radius = diameter / 2.0
    px_mm = DPI / 25.4
    pen = 0.32 * px_mm  # ballpoint line, about 0.3 mm
    jx, jy = (float(v) * radius for v in rng.uniform(-0.06, 0.06, 2))
    cx, cy = centre + jx, centre + jy
    alpha = np.zeros((size, size), np.float32)
    ink = np.full((size, size), 255.0, np.float32)

    def paint(mask: np.ndarray, level: float, grain: float = 0.0, sigma: float = 0.8) -> None:
        nonlocal alpha, ink
        value = np.full((size, size), level, np.float32)
        if grain:
            value += grain * _grain(rng, size, sigma)
        value = np.clip(255.0 - (255.0 - value) * strength, 0, 255)
        ink = np.where(mask > alpha, value, ink)
        alpha = np.maximum(alpha, mask)

    if mark == "pen_fill":
        paint(_disc(size, cx, cy, radius * rng.uniform(0.84, 0.92)), 48, grain=9)
    elif mark == "pencil_fill":
        mask = _disc(size, cx, cy, radius * rng.uniform(0.86, 0.95))
        paint(mask * np.clip(0.93 + 0.07 * _grain(rng, size, 0.7), 0, 1), 78, grain=16)
    elif mark == "half_fill":
        mask = _disc(size, cx, cy, radius * 0.88)
        columns = np.arange(size, dtype=np.float32)[None, :]
        paint(mask * np.clip((cx - columns) / 1.5 + 0.5, 0, 1), 82, grain=15)
    elif mark == "tick":
        points = [(cx - 0.45 * radius, cy + 0.02 * radius), (cx - 0.12 * radius, cy + 0.40 * radius), (cx + 0.55 * radius, cy - 0.50 * radius)]
        paint(_line(size, points, pen), 60, grain=6)
    elif mark == "cross":
        first = _line(size, [(cx - 0.5 * radius, cy - 0.5 * radius), (cx + 0.5 * radius, cy + 0.5 * radius)], pen)
        second = _line(size, [(cx - 0.5 * radius, cy + 0.5 * radius), (cx + 0.5 * radius, cy - 0.5 * radius)], pen)
        paint(np.maximum(first, second), 60, grain=6)
    elif mark == "dot":
        paint(_disc(size, cx, cy, radius * 0.26), 55, grain=6)
    elif mark == "light_pencil":
        mask = _disc(size, cx, cy, radius * rng.uniform(0.80, 0.88))
        paint(mask * np.clip(0.75 + 0.35 * _grain(rng, size, 1.4), 0, 1), 168, grain=14)
    elif mark == "thin_circle":
        # A light ballpoint circle drawn inside the printed ring.
        paint(_ring(size, cx, cy, radius * 0.58, 0.24 * px_mm), 125, grain=8)
    elif mark == "scribble":
        points = []
        for index in range(7):
            x = cx + (-0.55 + 1.1 * index / 6) * radius
            y = cy + (0.45 if index % 2 else -0.45) * radius * float(rng.uniform(0.8, 1.0))
            points.append((x, y))
        paint(_line(size, points, 0.40 * px_mm), 205, grain=10)
    elif mark == "smudge":
        rows, columns = np.mgrid[0:size, 0:size].astype(np.float32)
        ox, oy = centre + 0.35 * radius, centre + 0.25 * radius
        blob = np.exp(-(((columns - ox) ** 2 + (rows - oy) ** 2) / (2 * (0.85 * radius) ** 2)))
        paint(blob.astype(np.float32), 218, grain=3, sigma=2.0)
    elif mark == "erased":
        mask = _disc(size, cx, cy, radius * 0.9)
        paint(mask * np.clip(0.6 + 0.4 * _grain(rng, size, 2.0), 0, 1), 226, grain=5, sigma=1.5)
        streak = _line(size, [(cx - 0.4 * radius, cy + 0.2 * radius), (cx + 0.35 * radius, cy - 0.25 * radius)], 0.3 * px_mm)
        paint(streak * 0.8, 212)
    elif mark != "none":
        raise ValueError(f"Unknown mark {mark!r}")
    return alpha, ink


def draw_mark(page: np.ndarray, cx_mm: float, cy_mm: float, d_mm: float, mark: str, strength: float, rng: np.random.Generator) -> None:
    px_mm = DPI / 25.4
    diameter = d_mm * px_mm
    size = int(math.ceil(diameter * 2.2)) | 1
    cx, cy = cx_mm * px_mm - 0.5, cy_mm * px_mm - 0.5
    x0, y0 = int(round(cx - size / 2.0 + 0.5)), int(round(cy - size / 2.0 + 0.5))
    alpha, ink = mark_layer(mark, size, diameter, rng, strength)
    # Sub-pixel position of the mark centre inside its square.
    shift = np.float32([[1, 0, cx - (x0 + size / 2.0 - 0.5)], [0, 1, cy - (y0 + size / 2.0 - 0.5)]])
    alpha = cv2.warpAffine(alpha, shift, (size, size), flags=cv2.INTER_LINEAR, borderValue=0)
    ink = cv2.warpAffine(ink, shift, (size, size), flags=cv2.INTER_LINEAR, borderValue=255)
    region = page[y0 : y0 + size, x0 : x0 + size].astype(np.float32)
    a = alpha[: region.shape[0], : region.shape[1]]
    k = ink[: region.shape[0], : region.shape[1]] / 255.0
    page[y0 : y0 + size, x0 : x0 + size] = np.clip(region * (1.0 - a * (1.0 - k)), 0, 255).astype(np.uint8)


def scan(page: np.ndarray, rng: np.random.Generator, blur: float = 0.7, quality: int = 86) -> np.ndarray:
    """A flatbed scan of the page: slightly turned and shifted, soft, noisy, JPEG."""
    height, width = page.shape
    pad_y, pad_x = int(height * 0.03), int(width * 0.035)
    canvas = np.full((height + 2 * pad_y, width + 2 * pad_x), 150, np.uint8)
    canvas[pad_y : pad_y + height, pad_x : pad_x + width] = page
    matrix = cv2.getRotationMatrix2D((canvas.shape[1] / 2.0, canvas.shape[0] / 2.0), float(rng.uniform(-1.2, 1.2)), 0.99)
    matrix[:, 2] += rng.uniform([-10, -8], [10, 8])
    out = cv2.warpAffine(canvas, matrix, (canvas.shape[1], canvas.shape[0]), flags=cv2.INTER_LINEAR, borderValue=150)
    out = cv2.GaussianBlur(out, (0, 0), blur)
    out = np.clip(out.astype(np.float32) + rng.normal(0, 3.5, out.shape), 0, 255).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("Could not encode the example scan")
    return cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)


# ---------------------------------------------------------------------------
# Sheet, reading
# ---------------------------------------------------------------------------


def example_design() -> Dict[str, Any]:
    """The built-in "Quick test" sheet with one short answer block (5 rows per column, no shaded rows)."""
    from src.design.presets import PRESETS

    design = PRESETS["designer-quick-test-50"][0]()
    for element in design["elements"]:
        if element.get("id") == "answers":
            element["questions"] = 15
            element["columns"] = 3
    return design


_PAGE_CACHE: Dict[str, Any] = {}


def _blank_page() -> Tuple[Dict[str, Any], np.ndarray]:
    if "page" not in _PAGE_CACHE:
        from src.design.render import rasterize, render_pdf_bytes

        design = example_design()
        _PAGE_CACHE["design"] = design
        _PAGE_CACHE["page"] = rasterize(render_pdf_bytes(design), dpi=DPI, grayscale=True)[0]
    return _PAGE_CACHE["design"], _PAGE_CACHE["page"].copy()


def render_scan(seed: int, blur: float = 0.7, quality: int = 86) -> Tuple[np.ndarray, Dict[str, Any], Dict[str, str]]:
    """``(scan, design, {example id: question column})`` for one sheet."""
    from src.design.layout import bubble_map

    design, page = _blank_page()
    columns = [f"Q{index + 1}" for index in range(len(EXAMPLES))]
    bubbles = bubble_map(design)
    rng = np.random.default_rng(seed)
    placed = {}
    for (example_id, _label, mark, strength), column in zip(EXAMPLES, columns):
        cx, cy, d = bubbles[column]["values"][OPTION]
        draw_mark(page, cx, cy, d, mark, strength, rng)
        placed[example_id] = column
    return scan(page, rng, blur, quality), design, placed


def read_levels(image: np.ndarray, design: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The batch runner's record of the scan at each Light marks level."""
    from src.design.compile import compile_design, write_marker
    from src.generic.runner import SheetProcessor, snapshot_template

    records = {}
    with tempfile.TemporaryDirectory(prefix="crator_light_marks_") as temp_name:
        temp = Path(temp_name)
        inputs = temp / "in"
        inputs.mkdir()
        sheet = inputs / "sheet.png"
        cv2.imwrite(str(sheet), image)
        for level in LEVELS:
            source = temp / level
            source.mkdir()
            document = compile_design(design, name="Light marks examples")
            # Light marks applies to the flagging Second mark modes, not to Decide (ADR-040).
            document["crator"].setdefault("review", {})["secondMark"] = "strong"
            if level != "standard":
                document["crator"]["review"]["lightMarks"] = level
            write_marker(source / "omr_marker.jpg")
            template_path = write_template(source, document, indent=None, ensure_ascii=True)
            snapshot = snapshot_template(template_path, temp / f"{level}-run")
            processor = SheetProcessor(
                str(snapshot), str(source), str(ROOT / "templates" / "config.json"), str(inputs), str(temp / "out"),
                False, False, False, False,
            )
            records[level] = processor.process(0, sheet)
            if records[level]["status"] == "error":
                raise RuntimeError(f"The example sheet could not be read: {records[level]['issues']}")
    return records


def build_table(seed: int = SEED, blur: float = 0.7, quality: int = 86) -> Tuple[Dict[str, Any], np.ndarray, Dict[str, Any], Dict[str, str], Dict[str, Dict[str, Any]]]:
    """The examples table for one scan, plus what is needed to cut the swatches."""
    image, design, placed = render_scan(seed, blur, quality)
    records = read_levels(image, design)
    examples = []
    for example_id, label, _mark, _strength in EXAMPLES:
        column = placed[example_id]
        read = {}
        for level in LEVELS:
            value = records[level]["values"].get(column, "")
            if value not in ("", OPTION):
                raise RuntimeError(f"{label}: the {level} reading gave {value!r}, not {OPTION} or blank")
            read[level] = value == OPTION
        examples.append({"id": example_id, "label": label, "read": read})
    table = {
        "about": "Made by src/tools/make_light_mark_examples.py from a scan the engine read; tests/test_light_marks.py checks it. Do not edit.",
        "levels": list(LEVELS),
        "examples": examples,
    }
    return table, image, design, placed, records


def check_order(table: Dict[str, Any]) -> List[str]:
    """Each level must read a run of examples from the strongest one (the screen marks "read up to here")."""
    problems = []
    for level in table["levels"]:
        flags = [example["read"][level] for example in table["examples"]]
        count = sum(flags)
        if flags != [True] * count + [False] * (len(flags) - count):
            problems.append(f"{level}: reads {[e['id'] for e in table['examples'] if e['read'][level]]}, not a run from the strongest")
    previous = 0
    for level in table["levels"]:
        count = sum(example["read"][level] for example in table["examples"])
        if count < previous:
            problems.append(f"{level} reads fewer examples than the level before it")
        previous = count
    return problems


def cut_swatches(image: np.ndarray, design: Dict[str, Any], placed: Dict[str, str], record: Dict[str, Any], out_dir: Path) -> None:
    """Each example bubble, cut from the scan the engine read (through the record's page -> scan transform)."""
    from src.design.compile import compile_design
    from src.generic import geometry
    from src.generic.fields import compile_template
    from src.generic.review import overlay_model

    meta = compile_template(compile_design(design, name="Light marks examples"))["crator"]
    page_to_scan = geometry.matrix_from_list(record["M"])
    boxes = {
        item["column"]: (bubble["x"], bubble["y"], field["bubble"][0])
        for field in overlay_model(meta)["fields"]
        for item in field["items"]
        for bubble in item["bubbles"]
        if bubble["value"] == OPTION
    }
    for example_id, column in placed.items():
        x, y, width = boxes[column]
        pad = 0.16 * width
        side = width + 2 * pad
        swatch_to_page = np.array([[side / SWATCH_PX, 0.0, x - pad], [0.0, side / SWATCH_PX, y - pad], [0.0, 0.0, 1.0]])
        crop = cv2.warpPerspective(
            image, page_to_scan @ swatch_to_page, (SWATCH_PX, SWATCH_PX),
            flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE,
        )
        ok, encoded = cv2.imencode(".webp", crop, [int(cv2.IMWRITE_WEBP_QUALITY), 82])
        if not ok:
            raise RuntimeError("Could not encode a swatch")
        (out_dir / f"{example_id}.webp").write_bytes(encoded.tobytes())


# Small changes to the same scan (softer or sharper, other JPEG quality): the
# table must not change, so rendering differences between computers cannot
# change it either.
PERTURBATIONS = [(blur, quality) for blur in (0.6, 0.65, 0.75, 0.8) for quality in (80, 86, 92)]


def differences(table: Dict[str, Any], other: Dict[str, Any]) -> List[str]:
    lines = []
    for mine, theirs in zip(table["examples"], other["examples"]):
        for level in LEVELS:
            if mine["read"][level] != theirs["read"][level]:
                lines.append(f"{mine['label']} at {level} is {'read' if theirs['read'][level] else 'not read'}")
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", type=int, default=0, help="also read this many other scans (other noise and placement) and report how often each example agrees")
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    table, image, design, placed, records = build_table(SEED)
    problems = check_order(table)
    for blur, quality in PERTURBATIONS:
        other, *_rest = build_table(SEED, blur, quality)
        problems += [f"blur {blur}, JPEG {quality}: {line}" for line in differences(table, other)]
    if problems:
        print("The examples are not stable enough:\n  " + "\n  ".join(problems))
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    cut_swatches(image, design, placed, records["standard"], args.out)
    (args.out / "examples.json").write_text(json.dumps(table, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    width = max(len(label) for _id, label, _mark, _strength in EXAMPLES)
    print(f"{'example':{width}s}  " + "  ".join(f"{level:>14s}" for level in LEVELS))
    for example in table["examples"]:
        print(f"{example['label']:{width}s}  " + "  ".join(f"{('read' if example['read'][level] else '-'):>14s}" for level in LEVELS))
    print(f"Unchanged under {len(PERTURBATIONS)} small changes to the scan.")
    if args.check:
        agree = {example["id"]: 0 for example in table["examples"]}
        for offset in range(1, args.check + 1):
            other, *_rest = build_table(SEED + offset)
            for mine, theirs in zip(table["examples"], other["examples"]):
                agree[mine["id"]] += int(mine["read"] == theirs["read"])
        print(f"Agreement on {args.check} other scans (other noise and placement):")
        for example in table["examples"]:
            print(f"  {example['label']:{width}s}  {agree[example['id']]}/{args.check}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
