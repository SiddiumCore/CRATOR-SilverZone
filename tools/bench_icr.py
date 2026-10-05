"""Measure the boxed-handwriting (ICR) reader and its review rule on synthetic combs with known values.

Each "sheet" is a printed comb with handwritten digits, drawn like a scanned
answer sheet (pink comb print, ballpoint/pencil ink of one writer, slant, pen
width, scanner blur, noise, JPEG, a slightly misregistered template rectangle),
read by the production reader (src/generic/icr.py) exactly as a batch run
reads it. Because the values are known, the report says how often a correct
value is flagged for review and how often a wrong value is NOT flagged:

- zone / character accuracy, and how often every box border was located;
- flagged: share of values sent to review;
- correct flagged: correct values sent to review (the reviewer's wasted time);
- wrong NOT flagged: wrong values that are not flagged (silent errors), also
  per 1000 values.

Rules scored on the same reads: "old" (any character below 0.90, or a blank
box inside: the rule before the review reasons), "new" (the current rule,
src/generic/icr.py compose_result) and "new + format" (the zone's Expected
value set: Date: day, month, year for the date comb, Every box filled for the
mobile comb).

Comb types (geometry measured on the EBSR sheets): "mobile", 10 separated boxes
with narrow gaps; "date", 8 boxes in 2-2-4 groups with printed dashes between
the groups and D D M M Y Y Y Y labels underneath.

Handwriting sources, all held out from the ICR training data:

- fixture: the 400 EMNIST test digits in tests/test_icr_glyphs_data.py;
- mnist: the MNIST test split (10,000 digits), downloaded once into the ICR
  cache (``%TEMP%/crator_icr_cache``, as src/tools/train_icr.py does);
- fonts: handwriting-style Windows fonts (Segoe Print and Script, Ink Free,
  Lucida Handwriting, ...); used only to measure, never to train.

    python tools/bench_icr.py
    python tools/bench_icr.py --sheets 1000 --sources fixture,mnist,fonts --seed 202

Writes nothing; ~25 sheets per second on one core.
"""

from __future__ import annotations

import argparse
import calendar
import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
for _path in (str(REPO), str(REPO / "tests")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from src.generic import icr  # noqa: E402
from src.tools import train_icr  # noqa: E402  (pure numpy / cv2 helpers; no torch)

FONTS = ("segoepr", "segoeprb", "segoesc", "segoescb", "Inkfree", "comic", "comici", "LHANDW", "BRADHITC",
         "ITCKRIST", "TEMPSITC", "JUICE___", "VINERITC", "MISTRAL", "BRUSHSCI")
PINKS = ((140, 110, 205), (150, 120, 215), (125, 95, 195), (160, 140, 210))  # BGR, like the EBSR comb print
INKS = {"blue": (150, 70, 35), "black": (45, 45, 45), "pencil": (110, 110, 115), "darkblue": (110, 40, 20)}


# ---------------------------------------------------------------------------
# Handwriting sources
# ---------------------------------------------------------------------------


class Glyphs:
    """Digit images (white ink on black) from one source."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._fonts: Dict[Tuple[str, str], np.ndarray] = {}
        if source == "fixture":
            import test_icr_glyphs_data as fixture

            images, labels = fixture.load()
            self.by_digit = {d: [images[i] for i in range(len(labels)) if labels[i] == str(d)] for d in range(10)}
        elif source == "mnist":
            cache = train_icr.default_cache()
            x = train_icr.read_idx(train_icr.fetch(cache, "mnist/t10k-images-idx3-ubyte.gz"))
            y = train_icr.read_idx(train_icr.fetch(cache, "mnist/t10k-labels-idx1-ubyte.gz"))
            self.by_digit = {d: [x[i] for i in np.flatnonzero(y == d)] for d in range(10)}
        elif source == "fonts":
            self.fonts = [name for name in FONTS if self._font_path(name)]
            if not self.fonts:
                raise RuntimeError("no handwriting-style fonts found in C:/Windows/Fonts")
        else:
            raise ValueError(f"unknown source {source!r}")

    @staticmethod
    def _font_path(name: str) -> Optional[Path]:
        for ext in (".ttf", ".TTF"):
            path = Path("C:/Windows/Fonts") / (name + ext)
            if path.is_file():
                return path
        return None

    def writer_font(self, rng: np.random.Generator) -> str:
        return str(rng.choice(self.fonts)) if self.source == "fonts" else ""

    def digit(self, ch: str, rng: np.random.Generator, font: str = "") -> np.ndarray:
        if self.source != "fonts":
            pool = self.by_digit[int(ch)]
            return pool[int(rng.integers(len(pool)))]
        key = (font, ch)
        image = self._fonts.get(key)
        if image is None:
            from PIL import Image, ImageDraw, ImageFont

            canvas = Image.new("L", (110, 110), 0)
            ImageDraw.Draw(canvas).text((20, 5), ch, font=ImageFont.truetype(str(self._font_path(font)), 64), fill=255)
            image = np.array(canvas)
            self._fonts[key] = image
        return image


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def layouts(rng: np.random.Generator) -> Dict[str, Dict[str, Any]]:
    """The two EBSR combs in template page px (A4 at 150 dpi), with small print variations."""
    pink = tuple(float(v) for v in PINKS[int(rng.integers(len(PINKS)))])
    return {
        "mobile": {"boxes": 10, "box_w": rng.uniform(44, 47), "box_h": rng.uniform(43, 46), "gap": rng.uniform(4.5, 8),
                   "colour": pink, "thick": rng.uniform(1.3, 2.0)},
        "date": {"boxes": 8, "box_w": rng.uniform(31, 33.5), "box_h": rng.uniform(33.5, 36), "gap": rng.uniform(3.5, 5),
                 "groups": [2, 2, 4], "group_gap": rng.uniform(12, 16), "dash": True, "labels": "DDMMYYYY",
                 "colour": pink, "thick": rng.uniform(1.3, 2.0)},
    }


def random_writer(rng: np.random.Generator, glyphs: Glyphs) -> Dict[str, Any]:
    """One person's writing and one scan: kept for every box of a comb."""
    ink = INKS[str(rng.choice(["blue", "blue", "black", "pencil", "darkblue"]))]
    return {
        "font": glyphs.writer_font(rng),
        "paper": float(rng.uniform(235, 255)),
        "pen": float(rng.uniform(1.3, 2.6)),  # pen width in page px
        "slant": float(rng.uniform(-0.25, 0.25)),
        "pressure": float(rng.uniform(0.6, 1.0)),
        "ink": tuple(float(v) * rng.uniform(0.85, 1.15) for v in ink),
        "size": float(rng.uniform(0.55, 0.85)),  # character height / box height
        "jitter": float(rng.uniform(0.03, 0.09)),
        "baseline": float(rng.uniform(-0.06, 0.06)),
        "scale": float(rng.uniform(0.96, 1.08)),
        "angle": float(rng.uniform(-1.2, 1.2)),
        "blur": float(rng.uniform(0.3, 0.75)),
        "noise": float(rng.uniform(1.5, 4.0)),
        "jpeg": float(rng.uniform(70, 92)),
        "misreg": float(rng.uniform(0.5, 3.0)),
    }


def pen_glyph(image: np.ndarray, height: float, rng: np.random.Generator, writer: Dict[str, Any], pen: float) -> np.ndarray:
    """Warp a glyph (slant, rotation, elastic), reduce it to its centre line and redraw it with the writer's pen."""
    from skimage.morphology import skeletonize

    content = train_icr._glyph_content(image)
    ch, cw = content.shape
    src = np.pad(content, 6)
    scale = height / max(ch, 1)
    aspect = float(np.exp(rng.uniform(-0.12, 0.12)))
    angle = math.radians(rng.uniform(-6, 6))
    shear = writer["slant"] + rng.uniform(-0.08, 0.08)
    A = (np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
         @ np.array([[1, shear], [0, 1]]) @ np.diag([scale * aspect, scale / aspect]))
    h0, w0 = src.shape
    corners = np.array([[0, 0], [w0, 0], [0, h0], [w0, h0]], np.float64) - [w0 / 2, h0 / 2]
    mapped = corners @ A.T
    out_w = int(math.ceil(np.ptp(mapped[:, 0]))) + 4 + int(2 * pen)
    out_h = int(math.ceil(np.ptp(mapped[:, 1]))) + 4 + int(2 * pen)
    M = np.hstack([A, (np.array([out_w / 2, out_h / 2]) - A @ np.array([w0 / 2, h0 / 2]))[:, None]])
    warped = cv2.warpAffine(src.astype(np.float32), M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderValue=0)
    if rng.random() < 0.6:  # elastic jitter
        amp = rng.uniform(0.5, 1.6) * max(1.0, height / 40.0)
        grid = rng.normal(0, 1, (2, 4, 4)).astype(np.float32)
        dx = cv2.resize(grid[0], (out_w, out_h), interpolation=cv2.INTER_CUBIC) * amp
        dy = cv2.resize(grid[1], (out_w, out_h), interpolation=cv2.INTER_CUBIC) * amp
        gx, gy = np.meshgrid(np.arange(out_w, dtype=np.float32), np.arange(out_h, dtype=np.float32))
        warped = cv2.remap(warped, gx + dx, gy + dy, cv2.INTER_LINEAR, borderValue=0)
    skeleton = skeletonize(warped > 0.45).astype(np.uint8) * 255
    width = max(1, int(round(pen * rng.uniform(0.9, 1.1))))
    stroke = cv2.dilate(skeleton, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, width))).astype(np.float32) / 255.0
    stroke = cv2.GaussianBlur(stroke, (0, 0), 0.6 * max(1.0, pen / 3.0))
    pressure = cv2.resize(rng.uniform(writer["pressure"], 1.0, (3, 3)).astype(np.float32), (out_w, out_h), interpolation=cv2.INTER_CUBIC)
    return np.clip(stroke * 1.3, 0, 1) * np.clip(pressure, 0.3, 1.0)


def render_comb(value: str, layout: Dict[str, Any], rng: np.random.Generator, glyphs: Glyphs, writer: Dict[str, Any]):
    """Draw ``value`` (one digit per box, " " = blank box) in a printed comb and "scan" it.

    Returns ``(scan_gray, page_to_original, zone_rect)``: the grayscale scan the
    runner reads (colour JPEG decoded as grayscale), the 3x3 page -> scan
    transform and the template rectangle (page px) of the comb.
    """
    n = layout["boxes"]
    bw, bh, gap = layout["box_w"], layout["box_h"], layout["gap"]
    groups = layout.get("groups") or [n]
    xs: List[float] = []
    x = 0.0
    for size in groups:
        for j in range(size):
            xs.append(x)
            x += bw + (gap if j < size - 1 else 0.0)
        x += layout.get("group_gap", gap)
    total_w = xs[-1] + bw
    up = 3.0  # drawn at 3x, then reduced: anti-aliased print and ink
    margin = 2.2 * bh
    W, H = int(math.ceil((total_w + 2 * margin) * up)), int(math.ceil((bh + 2 * margin) * up))
    canvas = np.full((H, W, 3), writer["paper"], np.float32)
    colour = layout["colour"]
    t = max(1, int(round(layout["thick"] * up)))
    ox = oy = margin * up
    for k in range(n):
        x0, x1 = ox + xs[k] * up, ox + (xs[k] + bw) * up
        cv2.rectangle(canvas, (int(x0), int(oy)), (int(x1), int(oy + bh * up)), colour, t, cv2.LINE_AA)
        if layout.get("labels"):
            cv2.putText(canvas, layout["labels"][k], (int((x0 + x1) / 2 - 4 * up), int(oy + (bh + 13) * up)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.33 * up, colour, max(1, int(up * 0.8)), cv2.LINE_AA)
    if layout.get("dash"):
        done = 0
        for size in groups[:-1]:
            done += size
            xa, xb, yc = ox + (xs[done - 1] + bw) * up, ox + xs[done] * up, oy + bh * up / 2
            cv2.line(canvas, (int(xa + 0.25 * (xb - xa)), int(yc)), (int(xb - 0.25 * (xb - xa)), int(yc)), colour, t, cv2.LINE_AA)
    pen = writer["pen"] * up
    for k, ch in enumerate(value):
        if ch == " ":
            continue
        rel = writer["size"] * rng.uniform(0.9, 1.08)
        if rng.random() < 0.05:  # overshooting the box
            rel = rng.uniform(0.92, 1.1)
        alpha = pen_glyph(glyphs.digit(ch, rng, writer["font"]), rel * bh * up, rng, writer, pen)
        jitter = writer["jitter"] * (2.0 if rng.random() < 0.1 else 1.0)
        cx = ox + (xs[k] + bw / 2 + rng.uniform(-1, 1) * jitter * bw) * up
        cy = oy + (bh / 2 + rng.uniform(-1, 1) * jitter * bh + writer["baseline"] * bh) * up
        for c in range(3):
            train_icr._paste(canvas[:, :, c], alpha, cx, cy, writer["ink"][c])
    page = cv2.resize(canvas, (int(round(W / up)), int(round(H / up))), interpolation=cv2.INTER_AREA)
    s, angle = writer["scale"], math.radians(writer["angle"])
    hb, wb = page.shape[:2]
    A = np.array([[s * math.cos(angle), -s * math.sin(angle), 0], [s * math.sin(angle), s * math.cos(angle), 0], [0, 0, 1.0]])
    corners = np.array([[0, 0, 1], [wb, 0, 1], [0, hb, 1], [wb, hb, 1]], float) @ A.T
    A[0, 2], A[1, 2] = -corners[:, 0].min() + 3, -corners[:, 1].min() + 3
    size = (int(math.ceil(np.ptp(corners[:, 0]))) + 6, int(math.ceil(np.ptp(corners[:, 1]))) + 6)
    scan = cv2.warpPerspective(page, A, size, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    if writer["blur"] > 0.25:
        scan = cv2.GaussianBlur(scan, (0, 0), writer["blur"])
    scan = np.clip(scan + rng.normal(0, writer["noise"], scan.shape).astype(np.float32), 0, 255).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", scan, [int(cv2.IMWRITE_JPEG_QUALITY), int(writer["jpeg"])])
    gray = cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)  # what cv2.imread(..., IMREAD_GRAYSCALE) gives the runner
    j = writer["misreg"]
    rect = [margin + rng.uniform(-j, j), margin + rng.uniform(-j, j), total_w * (1 + rng.uniform(-0.01, 0.01)), bh * (1 + rng.uniform(-0.03, 0.03))]
    return gray, A, rect


def random_value(comb: str, rng: np.random.Generator) -> str:
    if comb == "mobile":
        return "".join(str(int(d)) for d in rng.integers(0, 10, 10))
    year = int(rng.integers(1995, 2027))
    month = int(rng.integers(1, 13))
    day = int(rng.integers(1, calendar.monthrange(year, month)[1] + 1))
    return f"{day:02d}{month:02d}{year:04d}"


# ---------------------------------------------------------------------------
# Reading and scoring
# ---------------------------------------------------------------------------

FORMATS = {"mobile": "full", "date": "date-dmy"}


def read(reader: icr.BoxedIcr, gray: np.ndarray, p2o: np.ndarray, rect: Sequence[float], boxes: int):
    """One extraction + forward, composed three ways: (old-rule flag, new result, new result with the format)."""
    crop, nominal = icr.crop_comb(gray, p2o, rect, boxes)
    cells, _, layout = icr.extract_glyphs(crop, boxes, nominal)
    present = [g is not None for g in cells]
    batch = [g for g in cells if g is not None]
    probs, disagree = reader.classify_votes(batch, "digits") if batch else (None, None)
    plain = icr.compose_result(probs, present, "digits", None, disagree)
    old_flag = bool(any(c["p"] < 0.90 for c in plain["chars"]))  # the rule before review reasons
    return old_flag, plain, layout.found == boxes, (probs, disagree), present


def bench(sources: Sequence[str], sheets: int, seed: int) -> Dict[Tuple[str, str], Dict[str, Any]]:
    reader = icr.BoxedIcr.load()
    stats: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for source in sources:
        glyphs = Glyphs(source)
        rng = np.random.default_rng(seed)
        for _ in range(sheets):
            combs = layouts(rng)
            for comb, layout in combs.items():
                writer = random_writer(rng, glyphs)
                value = random_value(comb, rng)
                gray, p2o, rect = render_comb(value, layout, rng, glyphs, writer)
                old_flag, plain, located, (probs, disagree), present = read(reader, gray, p2o, rect, layout["boxes"])
                formatted = icr.compose_result(probs, present, "digits", FORMATS[comb], disagree)
                st = stats.setdefault((comb, source), {"n": 0, "ok": 0, "chars": 0, "chars_ok": 0, "located": 0,
                                                      "flag": {"old": [0, 0, 0], "new": [0, 0, 0], "new + format": [0, 0, 0]}})
                ok = plain["v"] == value
                st["n"] += 1
                st["ok"] += ok
                st["located"] += located
                st["chars"] += len(value)
                st["chars_ok"] += sum(1 for k, ch in enumerate(value) if k < len(plain["v"]) and plain["v"][k] == ch)
                for rule, flagged in (("old", old_flag or "?" in plain["v"]), ("new", bool(plain["why"])), ("new + format", bool(formatted["why"]))):
                    counts = st["flag"][rule]  # [flagged, correct flagged, wrong not flagged]
                    counts[0] += flagged
                    counts[1] += ok and flagged
                    counts[2] += (not ok) and (not flagged)
    return stats


def report(stats: Dict[Tuple[str, str], Dict[str, Any]]) -> None:
    for (comb, source), st in sorted(stats.items()):
        n, ok = st["n"], st["ok"]
        print(f"{comb:6s} {source:8s} {n} values: zone accuracy {100 * ok / n:5.1f}%, characters {100 * st['chars_ok'] / st['chars']:5.2f}%, "
              f"every border located {100 * st['located'] / n:5.1f}%")
        for rule, (flagged, correct_flagged, silent) in st["flag"].items():
            print(f"    {rule:13s} flagged {100 * flagged / n:5.1f}% | correct flagged {100 * correct_flagged / max(1, ok):5.1f}% | "
                  f"wrong NOT flagged {100 * silent / max(1, n - ok):5.1f}% ({silent}/{n - ok}) = {1000 * silent / n:4.1f} per 1000")


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sheets", type=int, default=300, help="sheets per source (one mobile and one date comb each)")
    parser.add_argument("--sources", default="fixture,mnist,fonts", help="comma-separated: fixture, mnist, fonts")
    parser.add_argument("--seed", type=int, default=202)
    options = parser.parse_args(argv)
    cv2.setNumThreads(1)
    started = time.perf_counter()
    sources = []
    for source in [item.strip() for item in options.sources.split(",") if item.strip()]:
        try:
            Glyphs(source)
            sources.append(source)
        except Exception as exc:  # a source that cannot be prepared (offline, no fonts) is skipped
            print(f"skipping {source}: {exc}")
    report(bench(sources, options.sheets, options.seed))
    print(f"{time.perf_counter() - started:.0f} s")


if __name__ == "__main__":
    main()
