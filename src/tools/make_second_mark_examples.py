"""Second mark pictures cut from the synthetic scan the real engine reads.

The table shows two candidate marks; Ignore's crossing protection applies
only when the default reads both. A single default mark keeps its value and
flags, including fills that spill outside the ring or have a pen tail.
The table must agree on 12 small scan variants and flag a run from the
first example on. --check 100 additionally requires 98/100 per cell.

Three pairs show the owner's rules of 22 December 2026 (ADR-072) under Decide:
a crossed-out fill beside a clean one, a clearly lighter fill (and one only a
little lighter, which still counts) and a tick whose tail runs into the next
bubble.
"""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

import cv2
import numpy as np

from src.tools.make_light_mark_examples import (
    DPI, LEVELS, PERTURBATIONS, ROOT, SEED, draw_mark, example_design, scan,
)

MODES = ("decide", "ignore", "strong", "always")
OUT_DIR = ROOT / "web" / "src" / "components" / "second-mark"
EXAMPLES = [
    ("two-fills", "Two pen fills", "pen_fill", 1.0),
    # 0.85 as filled: under Decide a second fill counts from 0.67 (decide.LIGHTER).
    ("lighter-fill", "Pen fill + slightly lighter fill", "pen_fill", 0.85),
    ("crossed-fill", "Pen fill + crossed-out fill", "crossed_fill", 1.0),
    # The first mark is the tick itself; its long arm ends inside the second bubble.
    ("tick-tail", "Tick with a tail in the next bubble", "tick_tail", 1.0),
    # Keep this example on the default's two-mark side of the threshold;
    # Ignore must preserve any default single-mark Unclear flag. At 1.35,
    # both default options are stable while the lighter fill stays below 62%.
    ("half-fill", "Pen fill + half-filled bubble", "half_fill", 1.35),
    ("light-pencil", "Pen fill + light pencil fill", "light_pencil", 1.0),
    ("tick", "Pen fill + tick", "tick", 1.0),
    ("dot", "Pen fill + small dot", "dot", 1.0),
]
_PAGE = None


def draw_pair(page, first, second, mark, strength, rng):
    """The answer in the first bubble and the second mark in the next one."""
    if mark != "tick_tail":
        draw_mark(page, *first, "pen_fill", 1.0, rng)
        draw_second(page, second, mark, strength, rng)
        return
    (x, y, diameter), (end_x, end_y, _) = ([value * DPI / 25.4 for value in bubble] for bubble in (first, second))
    radius = diameter / 2
    points = [(x - 0.55 * radius, y - 0.05 * radius), (x - 0.12 * radius, y + 0.5 * radius),
              (end_x + 0.35 * radius, end_y - 0.55 * radius)]
    cv2.polylines(page, [np.array([[round(px * 8), round(py * 8)] for px, py in points], np.int32)], False, 60, 2,
                  cv2.LINE_AA, shift=3)


def draw_second(page, bubble, mark, strength, rng):
    """Include a cancelled fill whose X extends beyond the printed ring."""
    if mark != "crossed_fill":
        draw_mark(page, *bubble, mark, strength, rng)
        return
    draw_mark(page, *bubble, "pen_fill", strength, rng)
    cx, cy, diameter = (value * DPI / 25.4 for value in bubble)
    arm = diameter * 0.48
    for slope in (-1, 1):
        cv2.line(
            page, (round(cx - arm), round(cy - slope * arm)),
            (round(cx + arm), round(cy + slope * arm)), 30, max(2, round(diameter * 0.10)), cv2.LINE_AA,
        )


def render_scan(seed=SEED, blur=0.7, quality=86):
    from src.design.layout import bubble_map

    global _PAGE
    if _PAGE is None:
        from src.design.render import rasterize, render_pdf_bytes

        design = example_design()
        for element in design["elements"]:
            if element.get("id") == "answers":
                element.update(questions=30, columns=2)
        _PAGE = design, rasterize(render_pdf_bytes(design), dpi=DPI, grayscale=True)[0]
    design, blank = _PAGE
    page = blank.copy()
    mapping = bubble_map(design)
    rng = np.random.default_rng(seed)
    placed = {}
    for index, (example_id, _label, mark, strength) in enumerate(EXAMPLES):
        column = f"Q{index + 1}"
        draw_pair(page, mapping[column]["values"]["B"], mapping[column]["values"]["C"], mark, strength, rng)
        placed[example_id] = column
    return scan(page, rng, blur, quality), design, placed


def read_settings(image, design):
    from src.design.compile import compile_design, write_marker
    from src.engine.marks import read_marks
    from src.engine.settings import LIGHT_MARK_LEVELS
    from src.generic.assemble import assemble_values
    from src.generic import geometry
    from src.generic.runner import SheetProcessor

    records = {}
    with tempfile.TemporaryDirectory(prefix="crator_second_mark_") as temp_name:
        temp = Path(temp_name)
        sheet = temp / "sheet.png"
        cv2.imwrite(str(sheet), image)
        document = compile_design(design, name="Second mark examples")
        write_marker(temp / "omr_marker.jpg")
        path = temp / "template.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        processor = SheetProcessor(
            str(path), str(temp), str(ROOT / "templates" / "config.json"),
            str(temp), str(temp / "unused"), False, False, False, False,
        )
        template = processor.template()
        straight = template.straighten(image, sheet)
        if straight is None:
            raise RuntimeError("The example sheet could not be aligned")
        # The settings change only bubble reading: use the same real
        # alignment, then the normal reader and result assembly for each.
        matrix = geometry.invert(geometry.original_to_page(straight.matrix, straight.shape, template.page_size))
        for mode in MODES:
            records[mode] = {}
            for level in LEVELS:
                template.settings.light_marks = dict(LIGHT_MARK_LEVELS.get(level, {}), enabled=level != "standard")
                template.settings.second_mark = {
                    "MODE": mode, "SINGLE_LABELS": [row[0].label for block in template.blocks for row in block.rows],
                }
                stats = {}
                answers, _ = read_marks(template, straight.page, stats)
                meta = dict(document["crator"], review={"lightMarks": level, "secondMark": mode})
                values, issues, _ = assemble_values(meta, answers, stats)
                records[mode][level] = {"values": values, "issues": issues, "M": geometry.matrix_to_list(matrix)}
    return records


def build_table(seed=SEED, blur=0.7, quality=86):
    image, design, placed = render_scan(seed, blur, quality)
    records = read_settings(image, design)
    examples = []
    for example_id, label, _mark, _strength in EXAMPLES:
        column = placed[example_id]
        outcomes = {}
        for mode in MODES:
            outcomes[mode] = {}
            for level in LEVELS:
                record = records[mode][level]
                value = record["values"][column]
                codes = [i["code"] for i in record["issues"] if i["col"] == column]
                if mode == "ignore":
                    default = records["strong"][level]
                    default_value = default["values"][column]
                    default_codes = [i["code"] for i in default["issues"] if i["col"] == column]
                    if len(default_value) == 1 and (value, codes) != (default_value, default_codes):
                        raise RuntimeError(f"{label}/{level}: Ignore changed a single default mark")
                if mode == "decide":
                    # Decide never flags: it counts the first mark alone, or both (BC).
                    if codes or value not in ("B", "BC"):
                        raise RuntimeError(f"{label} at decide/{level}: unexpected {value!r}, {codes}")
                    outcome = "one" if value == "B" else "both"
                elif value == "BC" and codes == ["multi"] or value in ("B", "C") and codes == ["low_conf"]:
                    outcome = "flagged"
                elif value == "B" and not codes:
                    outcome = "one"
                else:
                    raise RuntimeError(f"{label} at {mode}/{level}: unexpected {value!r}, {codes}")
                outcomes[mode][level] = outcome
        examples.append({"id": example_id, "label": label, "outcomes": outcomes})
    table = {
        "about": "Made by src/tools/make_second_mark_examples.py from a scan the engine read; tests/test_second_mark.py checks it.",
        "levels": list(LEVELS), "values": list(MODES), "examples": examples,
    }
    return table, image, design, placed, records


def check_order(table):
    problems = []
    for mode in MODES:
        if mode == "decide":  # follows the marking policy, not the darkness order
            continue
        for level in LEVELS:
            flags = [e["outcomes"][mode][level] != "one" for e in table["examples"]]
            count = sum(flags)
            if flags != [True] * count + [False] * (len(flags) - count):
                problems.append(f"{mode}/{level}: flagged examples do not run from the first")
    return problems


def differences(table, other):
    return [
        f"{mine['label']} at {mode}/{level}: {theirs['outcomes'][mode][level]}"
        for mine, theirs in zip(table["examples"], other["examples"])
        for mode in MODES for level in LEVELS
        if mine["outcomes"][mode][level] != theirs["outcomes"][mode][level]
    ]


def cut_swatches(image, design, placed, record, out_dir):
    from src.design.compile import compile_design
    from src.generic import geometry
    from src.generic.fields import compile_template
    from src.generic.review import overlay_model

    meta = compile_template(compile_design(design, name="Second mark examples"))["crator"]
    matrix = geometry.matrix_from_list(record["M"])
    rows = {
        item["column"]: (item["bubbles"], field["bubble"])
        for field in overlay_model(meta)["fields"] for item in field["items"]
    }
    for example_id, column in placed.items():
        bubbles, size = rows[column]
        b, c = [bubble for bubble in bubbles if bubble["value"] in ("B", "C")]
        gap = c["x"] - b["x"]
        cx, cy = b["x"] + size[0] / 2, b["y"] + size[1] / 2
        swatch_to_page = np.array([
            [gap / 68, 0, cx - gap / 2], [0, gap / 68, cy - gap / 2], [0, 0, 1],
        ])
        crop = cv2.warpPerspective(
            image, matrix @ swatch_to_page, (136, 68),
            flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE,
        )
        ok, encoded = cv2.imencode(".webp", crop, [cv2.IMWRITE_WEBP_QUALITY, 82])
        if not ok:
            raise RuntimeError("Could not encode a second mark picture")
        (out_dir / f"{example_id}.webp").write_bytes(encoded.tobytes())


def main():
    cv2.setNumThreads(1)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=int, default=0)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    table, image, design, placed, records = build_table()
    problems = check_order(table)
    for blur, quality in PERTURBATIONS:
        other, *_ = build_table(SEED, blur, quality)
        problems.extend(f"blur {blur}, JPEG {quality}: {d}" for d in differences(table, other))
    agreement = {(e["id"], mode, level): 0 for e in table["examples"] for mode in MODES for level in LEVELS}
    for offset in range(1, args.check + 1):
        other, *_ = build_table(SEED + offset)
        for mine, theirs in zip(table["examples"], other["examples"]):
            for mode in MODES:
                for level in LEVELS:
                    agreement[mine["id"], mode, level] += mine["outcomes"][mode][level] == theirs["outcomes"][mode][level]
    if args.check:
        for (example_id, mode, level), count in agreement.items():
            print(f"{example_id}/{mode}/{level}: {count}/{args.check}", flush=True)
            if count / args.check < 0.98:
                problems.append(f"{example_id}/{mode}/{level}: only {count}/{args.check} agreement")
    if problems:
        print("The examples are not stable enough:\n  " + "\n  ".join(problems))
        return 1
    args.out.mkdir(parents=True, exist_ok=True)
    cut_swatches(image, design, placed, records["strong"]["standard"], args.out)
    (args.out / "examples.json").write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(table["examples"], indent=2))
    print(f"Unchanged under {len(PERTURBATIONS)} small changes to the scan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
