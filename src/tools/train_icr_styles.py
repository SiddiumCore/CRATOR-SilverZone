"""Extra handwriting styles for the digits model: handwriting fonts and procedurally drawn strokes.

Both produce MNIST-format glyphs (28x28 uint8, white ink on black, content fitted
in 20x20 and centred by mass), the format of the EMNIST/MNIST store the comb
renderer draws from (src/tools/train_icr.py).

The procedural strokes cover the writing styles the MNIST-trained model gets
wrong on real Indian answer sheets: the open "4" (written like a "y"/"u" and a
stem), the flagged "1" with or without a base, the barred and the plain "7", the
"9" with a straight or a curled stem, the flat-topped "3", the looped "2".
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

import cv2
import numpy as np

Point = Tuple[float, float]
Stroke = List[Point]


# ---------------------------------------------------------------------------
# MNIST normalisation
# ---------------------------------------------------------------------------


def to_mnist(img: np.ndarray) -> np.ndarray | None:
    """Ink image (float 0..1 or uint8, ink bright) -> 28x28 uint8 MNIST glyph."""
    a = img.astype(np.float32)
    if a.max() > 1.5:
        a /= 255.0
    ys, xs = np.nonzero(a > 0.08)
    if len(xs) < 4:
        return None
    a = a[ys.min(): ys.max() + 1, xs.min(): xs.max() + 1]
    h, w = a.shape
    s = 20.0 / max(h, w)
    nh, nw = max(1, int(round(h * s))), max(1, int(round(w * s)))
    a = cv2.resize(a, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    out = np.zeros((28, 28), np.float32)
    total = a.sum()
    if total <= 0:
        return None
    cy, cx = (np.indices(a.shape) * a).reshape(2, -1).sum(1) / total
    y0 = int(round(14 - cy))
    x0 = int(round(14 - cx))
    y0 = min(max(y0, 0), 28 - nh)
    x0 = min(max(x0, 0), 28 - nw)
    out[y0: y0 + nh, x0: x0 + nw] = a
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Procedural strokes
# ---------------------------------------------------------------------------


def _arc(cx: float, cy: float, rx: float, ry: float, a0: float, a1: float, n: int = 18) -> Stroke:
    """Points on an ellipse from angle a0 to a1 (degrees; 0 = right, 90 = down)."""
    return [(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a))) for a in np.linspace(a0, a1, n)]


def _bez(p0: Point, p1: Point, p2: Point, p3: Point, n: int = 16) -> Stroke:
    t = np.linspace(0, 1, n)[:, None]
    pts = ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * (t ** 2) * p2 + (t ** 3) * p3
    return [tuple(p) for p in pts]


def _line(*pts: Point) -> Stroke:
    return list(pts)


# Each variant returns strokes in a unit box (x right, y down), drawn roughly in [0.1, 0.9].
VARIANTS: Dict[str, List[Callable[[np.random.Generator], List[Stroke]]]] = {
    "0": [
        lambda r: [_arc(0.5, 0.5, 0.28 + r.uniform(-.05, .05), 0.42, -90, 275 + r.uniform(-10, 15), 30)],
        lambda r: [_arc(0.5, 0.5, 0.22, 0.44, -100, 262, 30)],
    ],
    "1": [
        lambda r: [_line((0.5, 0.06), (0.5 + r.uniform(-.06, .06), 0.94))],
        lambda r: [_line((0.28, 0.3 + r.uniform(-.06, .06)), (0.55, 0.06), (0.55, 0.94))],  # flag
        lambda r: [_line((0.3, 0.28), (0.55, 0.06), (0.55, 0.92)), _line((0.32, 0.93), (0.78, 0.93))],  # flag + base
        lambda r: [_bez((0.32, 0.22), (0.45, 0.14), (0.52, 0.08), (0.55, 0.06)) + _line((0.55, 0.06), (0.52, 0.94))],  # curved flag
    ],
    "2": [
        lambda r: [_arc(0.5, 0.32, 0.27, 0.24, 200, 360, 14) + _line((0.77, 0.34), (0.2, 0.92), (0.84, 0.92))],
        lambda r: [_arc(0.5, 0.3, 0.27, 0.22, 190, 380, 16) + _bez((0.74, 0.42), (0.5, 0.7), (0.2, 0.85), (0.24, 0.9))
                   + _arc(0.32, 0.86, 0.09, 0.07, 180, 330, 8) + _line((0.38, 0.88), (0.86, 0.9))],  # looped base
        lambda r: [_line((0.2, 0.12), (0.8, 0.12), (0.2, 0.9), (0.82, 0.9))],  # z-like
    ],
    "3": [
        lambda r: [_arc(0.48, 0.28, 0.26, 0.2, 200, 450, 18) + _arc(0.48, 0.7, 0.3, 0.24, -90, 160, 18)],
        lambda r: [_line((0.2, 0.08), (0.8, 0.08), (0.42, 0.44)) + _arc(0.48, 0.68, 0.3, 0.25, -80, 160, 18)],  # flat top
    ],
    "4": [
        lambda r: [_line((0.66, 0.94), (0.66, 0.06), (0.12, 0.66), (0.9, 0.66))],  # closed
        lambda r: [_line((0.22, 0.06), (0.2, 0.56), (0.86, 0.56)), _line((0.68, 0.08), (0.68 + r.uniform(-.04, .04), 0.95))],  # open
        lambda r: [_bez((0.2, 0.06), (0.16, 0.5), (0.4, 0.62), (0.78, 0.46)), _line((0.74, 0.06), (0.72, 0.95))],  # "u" + stem (Indian)
        lambda r: [_bez((0.24, 0.08), (0.2, 0.42), (0.36, 0.56), (0.62, 0.5)), _line((0.66, 0.06), (0.66, 0.6)) + _bez((0.66, 0.6), (0.66, 0.8), (0.6, 0.92), (0.5, 0.95))],  # "y"-like
        lambda r: [_line((0.22, 0.06), (0.22, 0.52), (0.82, 0.52)), _line((0.7, 0.06), (0.7, 0.94))],  # H-like
    ],
    "5": [
        lambda r: [_line((0.78, 0.07), (0.28, 0.07)), _line((0.28, 0.07), (0.25, 0.44)) + _arc(0.48, 0.66, 0.29, 0.26, -130, 150, 18)],
        lambda r: [_line((0.8, 0.08), (0.3, 0.08), (0.27, 0.46)) + _arc(0.48, 0.67, 0.28, 0.25, -125, 155, 18)],
        lambda r: [_line((0.3, 0.06), (0.27, 0.46)) + _arc(0.49, 0.67, 0.28, 0.25, -125, 155, 18), _line((0.3, 0.07), (0.82, 0.05))],
    ],
    "6": [
        lambda r: [_bez((0.72, 0.08), (0.38, 0.15), (0.2, 0.45), (0.22, 0.7)) + _arc(0.48, 0.7, 0.26, 0.23, 180, 540, 24)],
        lambda r: [_line((0.6, 0.06), (0.28, 0.6)) + _arc(0.48, 0.72, 0.25, 0.22, 200, 560, 24)],
    ],
    "7": [
        lambda r: [_line((0.16, 0.08), (0.84, 0.08), (0.42, 0.94))],
        lambda r: [_line((0.16, 0.08), (0.84, 0.08), (0.42, 0.94)), _line((0.38, 0.52), (0.8, 0.5))],  # barred
        lambda r: [_line((0.16, 0.18), (0.16, 0.08), (0.84, 0.08)) + _bez((0.84, 0.08), (0.62, 0.35), (0.5, 0.6), (0.48, 0.94))],  # tick + curve
        lambda r: [_line((0.18, 0.1), (0.82, 0.08)) + _bez((0.82, 0.08), (0.7, 0.4), (0.55, 0.65), (0.5, 0.94))],
    ],
    "8": [
        lambda r: [_arc(0.5, 0.28, 0.22, 0.2, 0, 360, 22), _arc(0.5, 0.7, 0.27, 0.23, 0, 360, 24)],
        lambda r: [_bez((0.7, 0.16), (0.3, -0.05), (0.15, 0.35), (0.5, 0.5)) + _bez((0.5, 0.5), (0.95, 0.68), (0.7, 1.02), (0.45, 0.94))
                   + _bez((0.45, 0.94), (0.15, 0.85), (0.3, 0.6), (0.5, 0.5)) + _bez((0.5, 0.5), (0.75, 0.35), (0.8, 0.2), (0.7, 0.16))],
    ],
    "9": [
        lambda r: [_arc(0.48, 0.3, 0.26, 0.22, 0, 360, 24), _line((0.74, 0.3), (0.72 + r.uniform(-.05, .03), 0.94))],  # straight stem
        lambda r: [_arc(0.48, 0.3, 0.26, 0.22, 0, 360, 24), _line((0.74, 0.3)) + _bez((0.74, 0.3), (0.74, 0.7), (0.62, 0.92), (0.36, 0.9))],  # curled
        lambda r: [_arc(0.46, 0.32, 0.24, 0.22, -30, 330, 24), _line((0.7, 0.2), (0.68, 0.95))],  # "q"-like
    ],
}


def procedural_glyph(digit: str, rng: np.random.Generator) -> np.ndarray | None:
    """One randomly styled stroke digit in MNIST format."""
    strokes = rng.choice(len(VARIANTS[digit]))
    lines = VARIANTS[digit][strokes](rng)
    size = 96
    canvas = np.zeros((size, size), np.float32)
    shear = rng.uniform(-0.28, 0.22)
    sx = rng.uniform(0.7, 1.15)
    sy = rng.uniform(0.85, 1.1)
    angle = math.radians(rng.uniform(-9, 9))
    ca, sa = math.cos(angle), math.sin(angle)
    thick = int(rng.integers(3, 10))
    # smooth wobble: each stroke shifted a little as a whole, plus a low-frequency warp after drawing
    for line in lines:
        pts = []
        ox, oy = rng.normal(0, 0.02), rng.normal(0, 0.02)
        for x, y in line:
            x, y = x + ox + rng.normal(0, 0.004), y + oy + rng.normal(0, 0.004)
            x = (x - 0.5) * sx + shear * (y - 0.5)
            y = (y - 0.5) * sy
            x, y = x * ca - y * sa, x * sa + y * ca
            pts.append((size * (0.5 + 0.8 * x), size * (0.5 + 0.8 * y)))
        arr = np.round(np.array(pts) * 16).astype(np.int32).reshape(-1, 1, 2)
        cv2.polylines(canvas, [arr], False, 1.0, thick, cv2.LINE_AA, 4)
    if rng.random() < 0.7:
        amp = rng.uniform(1.0, 4.0)
        grid = rng.normal(0, 1, (2, 3, 3)).astype(np.float32)
        dx = cv2.resize(grid[0], (size, size), interpolation=cv2.INTER_CUBIC) * amp
        dy = cv2.resize(grid[1], (size, size), interpolation=cv2.INTER_CUBIC) * amp
        gx, gy = np.meshgrid(np.arange(size, dtype=np.float32), np.arange(size, dtype=np.float32))
        canvas = cv2.remap(canvas, gx + dx, gy + dy, cv2.INTER_LINEAR, borderValue=0)
    if rng.random() < 0.3:  # uneven pressure
        mask = cv2.resize(rng.uniform(0.55, 1.0, (4, 4)).astype(np.float32), (size, size), interpolation=cv2.INTER_CUBIC)
        canvas *= mask
    return to_mnist(canvas)


# ---------------------------------------------------------------------------
# Handwriting fonts
# ---------------------------------------------------------------------------


class FontGlyphs:
    """Digits of TrueType handwriting fonts, rendered large and distorted like handwriting."""

    def __init__(self, folder: Path, digits: str = "0123456789") -> None:
        from PIL import Image, ImageDraw, ImageFont

        self.base: Dict[str, List[np.ndarray]] = {d: [] for d in digits}
        for path in sorted(Path(folder).glob("*.ttf")):
            try:
                font = ImageFont.truetype(str(path), 110)
            except Exception:
                continue
            for d in digits:
                img = Image.new("L", (180, 180), 0)
                ImageDraw.Draw(img).text((30, 10), d, fill=255, font=font)
                a = np.asarray(img, np.float32) / 255.0
                ys, xs = np.nonzero(a > 0.2)
                if len(xs) < 30:
                    continue  # the font has no visible glyph for this digit
                self.base[d].append(a[max(0, ys.min() - 4): ys.max() + 5, max(0, xs.min() - 4): xs.max() + 5])
        self.count = sum(len(v) for v in self.base.values())

    def glyph(self, digit: str, rng: np.random.Generator) -> np.ndarray | None:
        options = self.base[digit]
        if not options:
            return None
        a = options[int(rng.integers(len(options)))]
        h, w = a.shape
        # affine: slant, aspect, rotation
        shear = rng.uniform(-0.3, 0.25)
        sx = rng.uniform(0.75, 1.15)
        ang = math.radians(rng.uniform(-8, 8))
        M = np.array([[sx * math.cos(ang), -math.sin(ang) + shear, 0], [sx * math.sin(ang), math.cos(ang), 0]], np.float32)
        corners = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]], np.float32) @ M.T
        M[:, 2] = -corners.min(0) + 4
        size = (int(np.ptp(corners[:, 0])) + 8, int(np.ptp(corners[:, 1])) + 8)
        a = cv2.warpAffine(a, M, size, flags=cv2.INTER_LINEAR, borderValue=0)
        if rng.random() < 0.6:  # elastic wobble
            gh, gw = a.shape
            amp = rng.uniform(1.0, 3.5)
            grid = rng.normal(0, 1, (2, 4, 4)).astype(np.float32)
            dx = cv2.resize(grid[0], (gw, gh), interpolation=cv2.INTER_CUBIC) * amp
            dy = cv2.resize(grid[1], (gw, gh), interpolation=cv2.INTER_CUBIC) * amp
            gx, gy = np.meshgrid(np.arange(gw, dtype=np.float32), np.arange(gh, dtype=np.float32))
            a = cv2.remap(a, gx + dx, gy + dy, cv2.INTER_LINEAR, borderValue=0)
        if rng.random() < 0.7:  # ballpoint: the font's skeleton re-stroked with a pen
            from skimage.morphology import skeletonize

            skel = skeletonize(a > 0.45).astype(np.uint8) * 255
            pen = int(rng.integers(3, 9))
            a = cv2.dilate(skel, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (pen, pen))).astype(np.float32) / 255.0
            a = cv2.GaussianBlur(a, (0, 0), 0.8)
        return to_mnist(a)


def build(n_per_digit_fonts: int, n_per_digit_proc: int, font_dir: Path, seed: int = 7) -> Tuple[np.ndarray, np.ndarray, Dict[str, int]]:
    """Glyph arrays (N, 28, 28) and labels for both sources."""
    rng = np.random.default_rng(seed)
    fonts = FontGlyphs(font_dir)
    xs: List[np.ndarray] = []
    ys: List[int] = []
    for d in "0123456789":
        made = 0
        while made < n_per_digit_fonts and fonts.base[d]:
            g = fonts.glyph(d, rng)
            if g is not None:
                xs.append(g); ys.append(int(d)); made += 1
        made = 0
        while made < n_per_digit_proc:
            g = procedural_glyph(d, rng)
            if g is not None:
                xs.append(g); ys.append(int(d)); made += 1
    return np.stack(xs), np.array(ys, np.int64), {"fonts": fonts.count}


if __name__ == "__main__":
    import sys

    here = Path(__file__).parent
    rng = np.random.default_rng(1)
    fonts = FontGlyphs(here / "fonts")
    print("font glyphs:", fonts.count)
    rows = []
    for d in "0123456789":
        cells = [fonts.glyph(d, rng) for _ in range(12)] + [procedural_glyph(d, rng) for _ in range(12)]
        cells = [c if c is not None else np.zeros((28, 28), np.uint8) for c in cells]
        rows.append(np.hstack([np.pad(c, 1) for c in cells]))
    grid = 255 - np.vstack(rows)
    cv2.imwrite(str(here / "styles_preview.png"), cv2.resize(grid, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
