"""Make the Home hero's answer sheet with CRATOR's own sheet designer, then fill it like a student would.

    python website/make_hero_sheet.py

Writes the filled sheet (WebP, three widths) to website/assets/ and every position the hero
animation needs to website/src/hero-sheet.json. All data is made up: no real student, school or
organisation. The handwriting uses Kalam (Indian Type Foundry, SIL OFL 1.1), drawn into the image
at build time only; no font file ships to visitors.
"""

import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.design.layout import WRITE_H, layout_design  # noqa: E402
from src.design.render import render_page_png  # noqa: E402
from src.design.model import normalize_design, element_bounds  # noqa: E402

ASSETS = ROOT / "website/assets"
LAYOUT = ROOT / "website/src/hero-sheet.json"
FONT = ROOT / "website/source-assets/kalam/Kalam-Regular.ttf"
PAGE_W_MM = 210.0
RENDER_W = 2400
SCALE = RENDER_W / PAGE_W_MM
INK = (24, 27, 33)

ROLL = "24115307"
SHEET_NO = "40817236"
SET = "B"
KEY = "CADBBACDDABCCBADBCDAADCBBDACCABDDBCAACBD"
WRONG = {7: "A", 18: "D", 31: "D"}  # question number -> the student's wrong option
CHANGED = 23  # the student erased B and marked C: CRATOR flags two marks for the teacher to check
ERASED = "B"
ERASED_STRENGTH = 0.65


def design():
    theme = {"ink": "#1F2937", "accent": "#D7263D", "bubbleLabels": "inside", "font": "Helvetica"}
    elements = [
        {"id": "title", "type": "text", "x": 18.0, "y": 6.6, "w": 112.0, "h": 8.6,
         "text": "UNIT TEST  ·  MATHEMATICS", "fontSize": 15, "bold": True, "valign": "middle"},
        {"id": "subtitle", "type": "text", "x": 18.0, "y": 15.4, "w": 112.0, "h": 5.0,
         "text": "Class 10  ·  40 questions  ·  use a black ball-point pen", "fontSize": 8.2,
         "color": "#4B5563", "valign": "middle"},
        {"id": "barcode", "type": "barcode", "x": 142.0, "y": 8.5, "w": 49.0, "h": 13.0, "name": "Sheet_No",
         "symbology": "code128", "source": {"type": "static", "value": SHEET_NO}, "humanReadable": True,
         "quiet": 3.0},
        {"id": "rule", "type": "line", "x": 12.0, "y": 25.0, "x2": 198.0, "y2": 25.0, "width": 0.5,
         "color": "#D7263D"},
        {"id": "roll", "type": "id", "x": 18.0, "y": 33.0, "title": "ROLL NUMBER", "name": "Roll", "digits": 8,
         "bubble": 4.4, "pitch": 6.3, "row": 5.6, "writeIn": True},
        {"id": "set", "type": "choice", "x": 82.0, "y": 33.0, "title": "SET", "name": "Set",
         "options": ["A", "B", "C", "D"], "orientation": "vertical", "bubble": 4.8, "pitch": 7.0, "row": 7.4,
         "role": "set"},
        {"id": "instr", "type": "instructions", "x": 106.0, "y": 29.0, "w": 92.0, "h": 34.0,
         "title": "INSTRUCTIONS", "fontSize": 8.6, "fill": "#F8FAFC", "markingGuide": False,
         "text": "Write your roll number in the boxes, then darken the matching circle below each box.\n"
                 "Darken one circle per question completely.\n"
                 "Do not tick, cross or partly fill a circle.\n"
                 "Do not fold, staple or tear this sheet."},
        {"id": "answers", "type": "mcq", "x": 12.0, "y": 107.0, "title": "ANSWERS", "questions": 40, "start": 1,
         "options": ["A", "B", "C", "D"], "columns": 4, "bubble": 5.0, "pitch": 7.4, "row": 7.0,
         "blockGap": 9.0},
    ]
    document = normalize_design({"version": 1, "name": "Unit test", "page": {"size": "A4", "orientation": "portrait", "margin": 6},
            "markers": {"size": 9, "inset": 6}, "theme": theme, "elements": elements})
    answers = next(el for el in document['elements'] if el['id'] == 'answers')
    answers['blockGap'] += (186 - element_bounds(answers, document)[2]) / 3
    return normalize_design(document)


def px(value):
    return value * SCALE


def bubble_centres(field):
    """(value, cx, cy, d) for every bubble of an MCQ question or ID column, in mm."""
    if field.get("positions"):
        for column in field["positions"]:
            for value, (cx, cy, d) in column.items():
                yield value, cx, cy, d
        return
    values = field["values"][0] if isinstance(field["values"][0], list) else field["values"]
    for index, value in enumerate(values):
        if field["cols"] > 1:
            yield value, field["cx0"] + index * field["colPitch"], field["cy0"], field["d"]
        else:
            yield value, field["cx0"], field["cy0"] + index * field["rowPitch"], field["d"]


def pen_mark(image, cx, cy, d, rng, strength=1.0, coverage=1.0):
    """A ball-point fill: slightly irregular, slightly over the ring, with ink texture."""
    size = int(d * 1.6)
    layer = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(layer)
    radius = d * 0.43
    points = []
    for step in range(48):
        angle = 2 * math.pi * step / 48
        wobble = radius * (1 + rng.uniform(-0.05, 0.07))
        points.append((size / 2 + wobble * math.cos(angle) * 1.04, size / 2 + wobble * math.sin(angle)))
    draw.polygon(points, fill=255)
    if coverage < 1.0:  # a light mark that covers only part of the circle
        draw.rectangle((0, 0, size, size * (1 - coverage)), fill=0)
    noise = np.asarray(layer, dtype=np.float32) / 255.0
    grain = np.random.default_rng(rng.randrange(1 << 30)).normal(0.94, 0.12, noise.shape)
    noise *= np.clip(grain, 0.6, 1.0) * strength
    alpha = Image.fromarray((noise * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9))
    ink = Image.new("RGB", (size, size), INK)
    image.paste(ink, (int(cx - size / 2), int(cy - size / 2)), alpha)


def handwrite(image, digit, box, rng, font):
    x, y, w, h = box
    size = int(h * 1.02)
    tile = Image.new("L", (size * 2, size * 2), 0)
    ImageDraw.Draw(tile).text((size * 0.55, size * 0.18), digit, font=font, fill=255)
    tile = tile.rotate(rng.uniform(-6, 5), resample=Image.BICUBIC, center=(size, size))
    bbox = tile.getbbox()
    tile = tile.crop(bbox)
    left = int(x + (w - tile.width) / 2 + rng.uniform(-w * 0.06, w * 0.06))
    top = int(y + (h - tile.height) / 2 + rng.uniform(-h * 0.05, h * 0.03))
    image.paste(Image.new("RGB", tile.size, INK), (left, top), tile.filter(ImageFilter.GaussianBlur(0.35)))


def crops(sheet, out):
    """Close-ups of the same sheet for the 'reads the whole sheet' tiles: ring positions inside each, with 1 where
    the ring marks something CRATOR asks the teacher to check."""
    def save(name, box, rings=(), rects=()):
        x0, y0, x1, y1 = (int(v) for v in box)
        crop = sheet.crop((x0, y0, x1, y1))
        crop.save(ASSETS / f"read-{name}.webp", quality=86, method=6)
        return {"file": f"read-{name}.webp", "width": crop.width, "height": crop.height,
                "rings": [[round(x - x0, 1), round(y - y0, 1), round(r, 1), int(check)] for x, y, r, check in rings],
                "rects": [[round(x - x0, 1), round(y - y0, 1), round(w, 1), round(h, 1)] for x, y, w, h in rects]}

    bx, by, bw, bh = out["barcode"]
    boxes = out["rollBoxes"]
    first, last = boxes[0], boxes[-1]
    around = [a for a in out["answers"] if 21 <= a["q"] <= 25]
    radius = around[0]["c"][2]
    pitch = 7.4 * SCALE
    xa = min(a["c"][0] - "ABCD".index(a["option"]) * pitch for a in around)
    return {
        "barcode": save("barcode", (bx - 40, by - 34, bx + bw + 22, by + bh + 34), rects=[(bx, by, bw, bh)]),
        "roll": save("roll", (first[0] - 28, first[1] - 24, last[0] + last[2] + 28, first[1] + first[3] + 14),
                     rects=[tuple(b) for b in boxes]),
        "marks": save("marks", (xa - pitch * 1.3, around[0]["c"][1] - radius * 2.4, xa + pitch * 3 + radius * 2.6,
                                around[-1]["c"][1] + radius * 1.7),
                     rings=[(*a["c"], a["check"]) for a in around] + [(*a["erased"], True) for a in around if "erased" in a]),
        "checkQ": next(a["q"] for a in around if a["check"]),
    }


def register(sheet, crops):
    """Record the generated images in the build's image manifest."""
    path = ASSETS / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["hero-sheet"] = {
        "source": "website/make_hero_sheet.py (CRATOR sheet designer, synthetic marks)", "crop": None,
        "variants": [{"file": f"hero-sheet-{w}.webp", "width": w, "height": round(sheet.height * w / sheet.width)}
                     for w in (720, 1080, 1560)],
    }
    for name in ("barcode", "roll", "marks"):
        crop = crops[name]
        manifest[f"read-{name}"] = {
            "source": "website/make_hero_sheet.py (crop of the hero sheet)", "crop": None,
            "variants": [{"file": crop["file"], "width": crop["width"], "height": crop["height"]}],
        }
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\r\n")  # tracked as CRLF


def main():
    rng = random.Random(20261009)
    document = design()
    lay = layout_design(document)
    page = render_page_png(document, width=RENDER_W, preview=True, placeholders=False)
    image = Image.fromarray(page[:, :, ::-1].copy())
    font = ImageFont.truetype(str(FONT), 96)
    out = {"roll": ROLL, "sheetNo": SHEET_NO, "set": SET, "answers": [], "rollBoxes": [], "rollMarks": []}

    for item in lay["elements"]:
        el = item.element
        if el["type"] == "barcode":
            x, y, w, h = item.zones[0]["rect"]
            out["barcode"] = [px(x), px(y), px(w), px(h)]
        if el["type"] == "id":
            boxes = [s for s in item.shapes if s["t"] == "rect" and s.get("fill") == "#FFFFFF"
                     and abs(s["h"] - WRITE_H) < 1e-6]
            for index, shape in enumerate(boxes):
                box = (px(shape["x"]), px(shape["y"]), px(shape["w"]), px(shape["h"]))
                handwrite(image, ROLL[index], box, rng, font)
                out["rollBoxes"].append([round(v, 1) for v in box])
            for index, column in enumerate(item.fields[0]["positions"]):
                cx, cy, d = column[ROLL[index]]
                pen_mark(image, px(cx), px(cy), px(d), rng)
                out["rollMarks"].append([round(px(cx), 1), round(px(cy), 1), round(px(d) / 2, 1)])
        if el["type"] == "choice":
            for value, cx, cy, d in bubble_centres(item.fields[0]):
                if value == SET:
                    pen_mark(image, px(cx), px(cy), px(d), rng)
                    out["setMark"] = [round(px(cx), 1), round(px(cy), 1), round(px(d) / 2, 1)]
        if el["type"] == "mcq":
            # One field per block: rows are questions, columns are the options.
            for field in item.fields:
                for row in range(field["rows"]):
                    number = field["labels"]["start"] + row
                    chosen = WRONG.get(number, KEY[number - 1])
                    option = field["values"].index(chosen)
                    cx = field["cx0"] + option * field["colPitch"]
                    cy = field["cy0"] + row * field["rowPitch"]
                    pen_mark(image, px(cx), px(cy), px(field["d"]), rng)
                    answer = {"q": number, "option": chosen, "correct": chosen == KEY[number - 1],
                              "check": number == CHANGED,
                              "c": [round(px(cx), 1), round(px(cy), 1), round(px(field["d"]) / 2, 1)]}
                    if number == CHANGED:  # the erased first choice: grey and uneven, but still visible
                        ex = field["cx0"] + field["values"].index(ERASED) * field["colPitch"]
                        pen_mark(image, px(ex), px(cy), px(field["d"]), rng, strength=ERASED_STRENGTH)
                        answer["erased"] = [round(px(ex), 1), round(px(cy), 1), round(px(field["d"]) / 2, 1)]
                    out["answers"].append(answer)
            out["answers"].sort(key=lambda answer: answer["q"])
            ys = [a["c"][1] for a in out["answers"]]
            out["answersBand"] = [min(ys), max(ys)]

    # The whole filled page (all four markers) for recording the drawer's auto-detect; not published.
    runtime = ROOT / "website/.test-runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(runtime / "hero-full.jpg", quality=92)

    # Crop: the page's top markers down to just below the answers.
    top, bottom = int(px(3.0)), int(px(out["answersBand"][1] / SCALE + 8.0))
    left, right = int(px(3.0)), int(px(PAGE_W_MM - 3.0))
    sheet = image.crop((left, top, right, bottom))

    def shift(values, has_size=True):
        x, y = values[0] - left, values[1] - top
        return [round(x, 1), round(y, 1)] + [round(v, 1) for v in values[2:]] if has_size else [x, y]

    out["barcode"] = shift(out["barcode"])
    out["rollBoxes"] = [shift(b) for b in out["rollBoxes"]]
    out["rollMarks"] = [shift(m) for m in out["rollMarks"]]
    out["setMark"] = shift(out["setMark"])
    for answer in out["answers"]:
        answer["c"] = shift(answer["c"])
        if "erased" in answer:
            answer["erased"] = shift(answer["erased"])
    out["answersBand"] = [round(out["answersBand"][0] - top, 1), round(out["answersBand"][1] - top, 1)]
    out["width"], out["height"] = sheet.size
    out["score"] = sum(1 for a in out["answers"] if a["correct"])
    out["total"] = len(KEY)

    out["crops"] = crops(sheet, out)
    for width in (720, 1080, 1560):
        height = round(sheet.height * width / sheet.width)
        sheet.resize((width, height), Image.LANCZOS).save(ASSETS / f"hero-sheet-{width}.webp", quality=84,
                                                          method=6)
    LAYOUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    register(sheet, out["crops"])
    print(f"Sheet {sheet.size}; score {out['score']}/{out['total']}; roll {ROLL}; layout -> {LAYOUT}")


if __name__ == "__main__":
    main()
