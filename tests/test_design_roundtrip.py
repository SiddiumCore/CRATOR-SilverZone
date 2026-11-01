"""End-to-end: design -> compile -> vector PDF -> raster "scan" -> REAL engine -> exact values.

For every built-in preset (and the all-elements showcase):

1. compile the design and write the template folder (template.json + marker);
2. render a PDF with mail-merge rows (barcodes / QR / prefill exercised);
3. rasterize at 200 dpi (grayscale) with pypdfium2;
4. verify every bubble we are about to fill is PRINTED where the design says
   (ring detection on the raster, independent of the template);
5. simulate a student with dark solid marks (r = 0.42 d) at those centres,
   including blank questions and one multi-mark (read as both letters without a flag: Second mark
   "Decide" is the in-house edition's default, ADR-040);
6. save one clean scan and two "scanner" variants (rotation, 0.97 scale,
   translation, grey background, blur, noise, gamma, JPEG);
7. run ``src.generic.runner.GenericRun`` and compare ``sheets.jsonl`` with
   what was filled: every answer, ID, name, date, numeric value and code.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import pytest

from src.design import symbols
from src.design.compile import compile_design, write_template_folder
from src.design.layout import bubble_map, layout_design
from src.design.presets import PRESETS, showcase
from src.design.render import render_pdf_bytes, rasterize, serial_value
from src.generic.runner import GenericRun

DPI = 200.0
PX_PER_MM = DPI / 25.4
FILL_RATIO = 0.42
INK = 32

CASES = list(PRESETS) + ["showcase"]


def _design_for(case: str) -> Dict[str, Any]:
    if case == "showcase":
        # The local ICR reader module (src/generic/icr.py) is not part of this
        # checkout and the engine's JSON loader is not UTF-8 safe on Windows,
        # so the round trip uses the showcase without ICR and Devanagari text.
        return showcase(include_icr=False, unicode_text=False)
    return PRESETS[case][0]()


# ---------------------------------------------------------------------------
# Student simulation
# ---------------------------------------------------------------------------


def _random_name(rng: random.Random, letters: int) -> str:
    first = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(rng.randint(2, max(2, letters // 2 - 1))))
    room = letters - len(first) - 1
    if room < 2:
        return first
    last = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(rng.randint(2, min(room, 8))))
    return f"{first} {last}"


def _random_date(rng: random.Random, columns: List[Dict[str, Any]]) -> str:
    return "".join(rng.choice(sorted(column)) for column in columns)


def _plan_page(design: Dict[str, Any], rng: random.Random, row: Dict[str, str], page_index: int):
    """Return (marks [(cx, cy, d)], expected {column: value}, multi columns)."""
    bmap = bubble_map(design)
    lay = layout_design(design)
    prefill_target = {}
    for item in lay["elements"]:
        for var in item.variable:
            if var["t"] == "prefill":
                prefill_target[item.element["name"]] = var["column"]
    marks: List[Tuple[float, float, float]] = []
    expected: Dict[str, str] = {}
    multi: Dict[str, set] = {}
    multi_fields = {}
    for item in lay["elements"]:
        for field in item.fields:
            for column in field["columns"]:
                multi_fields[column] = field["multi"]

    single_columns = [c for c, info in bmap.items() if not info["joined"]]
    question_singles = [c for c in single_columns if not multi_fields[c] and len(bmap[c]["values"]) > 1]
    multi_target = rng.choice(question_singles) if question_singles else None

    for column, info in bmap.items():
        if info["joined"]:
            positions = info["positions"]
            kind = info["kind"]
            if column in prefill_target:
                value = row.get(prefill_target[column], "")
                if kind == "date":
                    from src.design.render import date_digits

                    digits = date_digits(value, "DDMMYYYY")
                    sep = info["literals"]
                    expected[column] = _join_with_literals(list(digits), sep)
                else:
                    expected[column] = value
                continue
            if kind == "id":
                chars = [rng.choice(sorted(p)) for p in positions]
                expected[column] = "".join(chars)
            elif kind == "alpha":
                name = _random_name(rng, len(positions))
                chars = [None if ch == " " else ch for ch in name] + [None] * (len(positions) - len(name))
                expected[column] = name
            elif kind == "date":
                chars = [rng.choice(sorted(p)) for p in positions]
                expected[column] = _join_with_literals(chars, info["literals"])
            elif kind == "numeric":
                has_sign = "+" in positions[0]
                digit_cols = len(positions) - (1 if has_sign else 0)
                decimal_at = int(next(iter(info["literals"]), digit_cols + (1 if has_sign else 0)))
                style = rng.choice(["full", "nosign", "blank", "intonly", "full"])
                if style == "blank":
                    chars = [None] * len(positions)
                else:
                    digits = [rng.choice("0123456789") for _ in range(digit_cols)]
                    sign = [rng.choice("+-")] if has_sign else []
                    if style == "nosign" and has_sign:
                        sign = [None]
                    chars = sign + digits
                    if style == "intonly":
                        chars = chars[:decimal_at] + [None] * (len(positions) - decimal_at)
                expected[column] = _join_numeric(chars, info["literals"])
            else:
                continue
            for index, ch in enumerate(chars):
                if ch is not None:
                    marks.append(positions[index][ch])
            continue

        values = info["values"]
        options = list(values)
        if multi_fields.get(column):
            chosen = [v for v in options if rng.random() < 0.3]
            expected[column] = "".join(chosen)
            marks.extend(values[v] for v in chosen)
            continue
        if column == multi_target:
            a, b = rng.sample(options, 2)
            multi[column] = {a, b}
            marks.append(values[a])
            marks.append(values[b])
            continue
        if rng.random() < 0.1:
            expected[column] = ""
            continue
        choice = rng.choice(options)
        expected[column] = choice
        marks.append(values[choice])
    # codes
    for item in lay["elements"]:
        el = item.element
        for zone in item.zones:
            if zone["kind"] in ("barcode", "qr"):
                source = el["source"]
                if source["type"] == "static":
                    value = source["value"]
                elif source["type"] == "serial":
                    value = serial_value(source, page_index)
                else:
                    value = row.get(source["column"], "")
                if zone["kind"] == "barcode":
                    value = symbols.expected_text(el["symbology"], value)
                expected[zone["name"]] = value
            elif zone["kind"] == "handwriting":
                expected[zone["name"]] = ""
            elif zone["kind"] == "image":
                expected[zone["name"]] = "<image>"
    return marks, expected, multi


def _join_with_literals(chars: List[Optional[str]], literals: Dict[str, str]) -> str:
    out = ""
    for index, ch in enumerate(chars):
        if str(index) in literals:
            out += literals[str(index)]
        out += ch or "?"
    return out


def _join_numeric(chars: List[Optional[str]], literals: Dict[str, str]) -> str:
    filled = [i for i, ch in enumerate(chars) if ch is not None]
    if not filled:
        return ""
    out = ""
    for index in range(filled[0], filled[-1] + 1):
        if str(index) in literals and index != filled[0]:
            out += literals[str(index)]
        out += chars[index] or "?"
    return out


# ---------------------------------------------------------------------------
# Raster helpers
# ---------------------------------------------------------------------------


def _ring_offset(gray: np.ndarray, cx: float, cy: float, d: float) -> Tuple[float, float]:
    """Offset (mm) of the printed bubble ring from the expected centre."""
    radius = d / 2.0 * PX_PER_MM
    size = int(np.ceil(radius * 2 + 8)) | 1
    template = np.full((size, size), 255, np.uint8)
    c = (size - 1) / 2.0
    cv2.circle(template, (int(round(c * 16)), int(round(c * 16))), int(round(radius * 16)), 0, 2, cv2.LINE_AA, 4)
    u, v = cx * PX_PER_MM - 0.5, cy * PX_PER_MM - 0.5
    search = int(round(0.8 * PX_PER_MM))
    x0 = int(round(u - c)) - search
    y0 = int(round(v - c)) - search
    window = gray[y0: y0 + size + 2 * search, x0: x0 + size + 2 * search]
    result = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
    _, _, _, loc = cv2.minMaxLoc(result)
    j, i = loc
    dx = dy = 0.0
    if 0 < i < result.shape[0] - 1 and 0 < j < result.shape[1] - 1:
        dx = 0.5 * (result[i, j - 1] - result[i, j + 1]) / (result[i, j - 1] - 2 * result[i, j] + result[i, j + 1] + 1e-12)
        dy = 0.5 * (result[i - 1, j] - result[i + 1, j]) / (result[i - 1, j] - 2 * result[i, j] + result[i + 1, j] + 1e-12)
    found_x = x0 + j + dx + c
    found_y = y0 + i + dy + c
    return (found_x - u) / PX_PER_MM, (found_y - v) / PX_PER_MM


def _fill(gray: np.ndarray, cx: float, cy: float, d: float) -> None:
    u, v = cx * PX_PER_MM - 0.5, cy * PX_PER_MM - 0.5
    radius = FILL_RATIO * d * PX_PER_MM
    cv2.circle(gray, (int(round(u * 16)), int(round(v * 16))), int(round(radius * 16)), INK, -1, cv2.LINE_AA, 4)


def _scan(gray: np.ndarray, seed: int, angle: float, scale: float, shift: Tuple[float, float], blur: float,
          noise: float, gamma: float = 1.0, background: int = 160) -> np.ndarray:
    rng = np.random.default_rng(seed)
    h, w = gray.shape
    pad_y, pad_x = int(h * 0.035), int(w * 0.04)
    canvas = np.full((h + 2 * pad_y, w + 2 * pad_x), background, np.uint8)
    canvas[pad_y: pad_y + h, pad_x: pad_x + w] = gray
    matrix = cv2.getRotationMatrix2D((canvas.shape[1] / 2.0, canvas.shape[0] / 2.0), angle, scale)
    matrix[:, 2] += shift
    out = cv2.warpAffine(canvas, matrix, (canvas.shape[1], canvas.shape[0]), flags=cv2.INTER_LINEAR,
                         borderValue=background)
    if blur:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    if gamma != 1.0:
        table = np.array([((i / 255.0) ** gamma) * 255 for i in range(256)]).clip(0, 255).astype(np.uint8)
        out = cv2.LUT(out, table)
    if noise:
        out = np.clip(out.astype(np.float32) + rng.normal(0, noise, out.shape), 0, 255).astype(np.uint8)
    return out


VARIANTS = [
    {"name": "clean", "scan": None, "quality": 92},
    {"name": "scan_a", "scan": dict(angle=1.2, scale=0.97, shift=(14.0, -9.0), blur=0.8, noise=4.0), "quality": 85},
    {"name": "scan_b", "scan": dict(angle=-0.7, scale=0.985, shift=(-11.0, 7.0), blur=1.0, noise=5.0, gamma=1.25,
                                    background=140), "quality": 78},
]


def _rows(case: str) -> List[Dict[str, str]]:
    return [
        {"Roll": "00412357" if case != "showcase" else "04123", "Name": "ASHA PATEL" if case != "showcase" else "ASHA",
         "DOB": "2009-03-07", "EAN": "590123412345"},
        {"Roll": "27093318" if case != "showcase" else "27093", "Name": "LI WEI", "DOB": "15/08/2010",
         "EAN": "400638133393"},
        {"Roll": "90000001" if case != "showcase" else "90001", "Name": "JOSE", "DOB": "31-12-2008",
         "EAN": "978020137962"},
    ]


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", CASES)
def test_roundtrip_exact(case: str, tmp_path: Path) -> None:
    design = _design_for(case)
    document = compile_design(design)
    template_path = write_template_folder(document, tmp_path / "template")
    rows = _rows(case)
    pdf = render_pdf_bytes(design, rows=rows)
    pages = rasterize(pdf, dpi=DPI, grayscale=True)
    assert len(pages) == len(rows)

    input_dir = tmp_path / "scans"
    input_dir.mkdir()
    expectations: Dict[str, Tuple[Dict[str, str], Dict[str, set]]] = {}
    worst = 0.0
    for index, (variant, page, row) in enumerate(zip(VARIANTS, pages, rows)):
        rng = random.Random(f"{case}-{index}")
        marks, expected, multi = _plan_page(design, rng, row, index)
        page = page.copy()
        for cx, cy, d in marks:
            dx, dy = _ring_offset(page, cx, cy, d)
            worst = max(worst, abs(dx), abs(dy))
            assert abs(dx) <= 0.2 and abs(dy) <= 0.2, f"{case}: bubble at ({cx:.2f}, {cy:.2f}) printed {dx:+.2f},{dy:+.2f} mm off"
        for cx, cy, d in marks:
            _fill(page, cx, cy, d)
        image = page if variant["scan"] is None else _scan(page, seed=index, **variant["scan"])
        name = f"{index + 1:02d}_{variant['name']}.jpg"
        cv2.imwrite(str(input_dir / name), image, [int(cv2.IMWRITE_JPEG_QUALITY), variant["quality"]])
        expectations[name] = (expected, multi)

    output_dir = tmp_path / "out"
    summary = GenericRun(input_dir, output_dir, template_path, num_threads=1, allow_processes=False,
                         resource_config=None, progress=lambda *_: None).run()
    assert summary["counts"]["total"] == len(rows)
    records = {}
    for line in (output_dir / ".crator" / "sheets.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        records[record["file"]] = record

    mismatches = []
    for name, (expected, multi) in expectations.items():
        record = records[name]
        assert record["status"] != "error", f"{case}/{name}: {record['issues']}"
        # Second mark Decide (the default) reads each sheet twice (ADR-044): the rules' answers are the
        # record's "ai" layer; the standard reading keeps both marks and flags them.
        layer = record.get("ai") or {}
        values = dict(record["values"], **(layer.get("values") or {}))
        issues = layer.get("issues", record["issues"])
        for column, value in expected.items():
            got = values.get(column)
            if value == "<image>":
                if not got or not got.endswith(".jpg"):
                    mismatches.append((name, column, value, got))
            elif got != value:
                mismatches.append((name, column, value, got))
        for column, marked in multi.items():
            codes = [issue["code"] for issue in issues if issue["col"] == column]
            assert codes == [], f"{case}/{name}: decided multi-mark in {column} flagged ({issues})"
            assert set(values.get(column, "")) == marked, f"{case}/{name}: {column} = {values.get(column)!r}"
            standard = [issue["code"] for issue in record["issues"] if issue["col"] == column]
            assert standard == ["multi"] and set(record["values"].get(column, "")) == marked, f"{case}/{name}: standard {column} {standard}"
        unexpected = [issue for issue in issues if issue["col"] not in multi]
        assert not unexpected, f"{case}/{name}: unexpected review issues {unexpected}"
        # every template column was checked
        assert set(values) <= set(expected) | set(multi), f"{case}: unchecked columns {set(values) - set(expected) - set(multi)}"
    assert not mismatches, f"{case}: {len(mismatches)} mismatches, e.g. {mismatches[:8]}"
    assert worst <= 0.2
