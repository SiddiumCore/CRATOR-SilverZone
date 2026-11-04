"""Synthetic sheets for the in-house marking policy (Second mark "Decide", src/engine/decide.py).

Each case of the team's decision workbook (OMR_Junior_Senior_Decision_Workbook_Final.xlsx,
sheet "Decision Review", D01-D34) is drawn on a question row of the built-in olympiad-50
template: its reference scan with every question bubble replaced by its block's clean median
bubble, so the print, paper and ring geometry are real. A page then goes through blur, a
shrink to the straightened-scan size (about 600 x 676, as inputs/Input_2.jpeg), noise and
JPEG; read_marks scales it back up exactly as it does a real straightened scan. Rows without
a case get one ordinary fill (or stay blank) so the page looks like a real answer sheet.
Variation (pen or pencil per row, darkness, stroke width, size, position) comes from a
seeded Random, so every run draws the same pages.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import cv2
import numpy as np

from src.engine import SheetTemplate
from src.generic.runner import build_tuning_config

ROOT = Path(__file__).resolve().parents[1]
TPATH = ROOT / "templates/library/olympiad-50/template.json"

# Team decisions (Final Decision column, sheet "Decision Review"); "" = blank.
# Owner, 4 November 2026: a cross counts (the workbook cancelled it): alone it is the answer (D05; D10, a tick
# crossed out), beside a filled answer both are written (D19: "BC", so the checking team sees it in its ERP).
EXPECTED = dict(D01="A", D02="A", D03="A", D04="A", D05="A", D06="A", D07="A", D08="A", D09="A", D10="A",
                D11="A", D12="A", D13="A", D14="AB", D15="A", D16="A", D17="AB", D18="AB", D19="AB",
                D20="AB", D21="AB", D22="AB", D23="ABC", D24="ABCD", D25="AB", D26="B", D27="AB",
                D28="AB", D29="", D30="", D31="", D32="B", D33="A", D34="")
# Owner's answers (27 Oct 2026): a full fill beside a small dot or a thin slash keeps only the fill
# (X01, X02); beside a circle, an arc or a small loop drawn in another bubble, too (X03, X04, X09).
# From the owner's real batches: a shadow over a row is no mark (X05, X06); a long line struck through
# the row is no answer (X07, X08). Owner, 1 November 2026: a dark and a lighter fill keep only the dark
# one when they are the only marks (D15, D16), but three marks at least half as dark as the darkest all
# count: a dot on a third bubble (X10), a loop drawn in every option beside a fill (X11, sheet MBDL0010079);
# erasure residue beside the refilled answer (X12) and pen-rest dots beside a pen fill (X13) do not.
EXTRA = dict(X01="A", X02="A", X03="A", X04="A", X05="", X06="B", X07="", X08="", X09="A", X10="ABC", X11="ABCD",
             X12="D", X13="C")


def load_template():
    document = json.loads(TPATH.read_text(encoding="utf-8"))
    return SheetTemplate(TPATH, build_tuning_config(TPATH.parent, document))


def clean_page(template):
    """The reference scan with every question bubble replaced by its block's clean median bubble."""
    from src.engine.imaging import scale_to

    page = scale_to(cv2.imread(str(TPATH.parent / "reference.jpg"), cv2.IMREAD_GRAYSCALE), *template.page_size).copy()
    for block in template.blocks:
        if not block.name.startswith("q"):
            continue
        w, h = block.bubble_size
        bubbles = [b for row in block.rows for b in row]
        crops = np.stack([page[b.y:b.y + h, b.x:b.x + w] for b in bubbles]).astype(np.float32)
        means = crops.reshape(len(bubbles), -1).mean(axis=1)
        clean = crops[means >= np.percentile(means, 60)]
        patch = np.median(clean, axis=0).astype(np.uint8)
        for b in bubbles:
            page[b.y:b.y + h, b.x:b.x + w] = patch
    return page


class Geo:
    """Bubble centres and radii of one question block (template page coordinates)."""

    def __init__(self, block, ring):
        self.block = block
        w, h = block.bubble_size
        self.w, self.h = w, h
        self.dx, self.dy = (ring.dx, ring.dy) if ring else (0.0, 0.0)
        self.r_out = ((ring.outer_rx + ring.outer_ry) / 2) if ring else 17.5
        self.r_in = ((ring.rx + ring.ry) / 2) if ring else 11.0

    def centre(self, row, option):
        b = self.block.rows[row][option]
        return (b.x + (self.w - 1) / 2 + self.dx, b.y + (self.h - 1) / 2 + self.dy)


ROW_PEN = [None]


def _ink(rng, pen=None):
    """Ink grey of the row's instrument (draw_case picks one per case: a student uses one pen or pencil)."""
    pen = (ROW_PEN[0] if ROW_PEN[0] is not None else rng.random() < 0.5) if pen is None else pen
    return (rng.randint(25, 70) if pen else rng.randint(70, 115)), pen


def _line(img, p, q, value, width):
    cv2.line(img, (int(round(p[0] * 8)), int(round(p[1] * 8))), (int(round(q[0] * 8)), int(round(q[1] * 8))),
             int(value), int(width), cv2.LINE_AA, shift=3)


def _poly(img, points, value, width):
    for p, q in zip(points, points[1:]):
        _line(img, p, q, value, width)


def full_fill(img, c, g, rng, value=None, scale=None):
    v = value if value is not None else _ink(rng)[0]
    s = scale if scale is not None else rng.uniform(0.95, 1.12)
    axes = (g.r_out * s * rng.uniform(0.95, 1.05), g.r_out * s * rng.uniform(0.95, 1.05))
    cv2.ellipse(img, (int(c[0] * 8), int(c[1] * 8)), (int(axes[0] * 8), int(axes[1] * 8)),
                rng.uniform(0, 180), 0, 360, int(v), -1, cv2.LINE_AA, shift=3)
    # Pencil texture: a few lighter streaks.
    for _ in range(rng.randint(0, 4)):
        a = rng.uniform(0, math.pi)
        o = rng.uniform(-0.6, 0.6) * g.r_out
        p = (c[0] + math.cos(a + math.pi / 2) * o - math.cos(a) * g.r_out * 0.7,
             c[1] + math.sin(a + math.pi / 2) * o - math.sin(a) * g.r_out * 0.7)
        q = (c[0] + math.cos(a + math.pi / 2) * o + math.cos(a) * g.r_out * 0.7,
             c[1] + math.sin(a + math.pi / 2) * o + math.sin(a) * g.r_out * 0.7)
        _line(img, p, q, min(255, v + rng.randint(15, 40)), 1)


def light_fill(img, c, g, rng):
    full_fill(img, c, g, rng, value=rng.randint(160, 195))


def partial_fill(img, c, g, rng):
    v = _ink(rng)[0]
    start = rng.uniform(0, 360)
    cv2.ellipse(img, (int(c[0] * 8), int(c[1] * 8)), (int(g.r_out * 8), int(g.r_out * 8)), 0,
                start, start + rng.uniform(160, 200), int(v), -1, cv2.LINE_AA, shift=3)


def tick(img, c, g, rng, value=None, width=None):
    v = value if value is not None else _ink(rng)[0]
    wd = width or rng.randint(2, 3)
    r = g.r_out * rng.uniform(0.8, 1.15)
    jx, jy = rng.uniform(-2, 2), rng.uniform(-2, 2)
    p0 = (c[0] - 0.65 * r + jx, c[1] - 0.05 * r + jy)
    p1 = (c[0] - 0.2 * r + jx, c[1] + 0.55 * r + jy)
    p2 = (c[0] + 0.75 * r + jx, c[1] - 0.75 * r + jy)
    _poly(img, [p0, p1, p2], v, wd)


def cross(img, c, g, rng, value=None, width=None, reach=None):
    """An X: two strokes crossing near the centre (diagonal or tall like a letter X)."""
    v = value if value is not None else _ink(rng)[0]
    wd = width or rng.randint(2, 3)
    tall = rng.random() < 0.5
    half = (rng.uniform(15, 25) if tall else rng.uniform(35, 50)) * math.pi / 180
    tilt = rng.uniform(-10, 10) * math.pi / 180
    r = g.r_out * (reach if reach is not None else rng.uniform(0.85, 1.3))
    ox, oy = rng.uniform(-2.5, 2.5), rng.uniform(-2.5, 2.5)
    for sign in (-1, 1):
        a = math.pi / 2 + sign * half + tilt
        p = (c[0] + ox + math.cos(a) * r, c[1] + oy + math.sin(a) * r)
        q = (c[0] + ox - math.cos(a) * r * rng.uniform(0.85, 1.1), c[1] + oy - math.sin(a) * r * rng.uniform(0.85, 1.1))
        _line(img, p, q, v, wd)


def slash(img, c, g, rng, value=None):
    v = value if value is not None else _ink(rng)[0]
    a = rng.uniform(30, 70) * math.pi / 180 * (1 if rng.random() < 0.5 else -1)
    r = g.r_out * rng.uniform(0.85, 1.2)
    o = rng.uniform(-2, 2)
    _line(img, (c[0] + math.cos(a) * r + o, c[1] - math.sin(a) * r), (c[0] - math.cos(a) * r + o, c[1] + math.sin(a) * r),
          v, rng.randint(2, 3))


def dot(img, c, g, rng, value=None, smallest=1.6):
    v = value if value is not None else _ink(rng)[0]
    rad = rng.uniform(smallest, 3.0)
    cv2.circle(img, (int((c[0] + rng.uniform(-3, 3)) * 8), int((c[1] + rng.uniform(-3, 3)) * 8)), int(rad * 8), int(v), -1,
               cv2.LINE_AA, shift=3)


def pen_rest(img, c, g, rng, value=None):
    """The pen's tip rested in the bubble: a speck about a pixel across (EBSR002)."""
    v = value if value is not None else _ink(rng)[0]
    cv2.circle(img, (int((c[0] + rng.uniform(-3, 3)) * 8), int((c[1] + rng.uniform(-3, 3)) * 8)), int(rng.uniform(0.8, 1.2) * 8),
               int(v), -1, cv2.LINE_AA, shift=3)


def ring_around(img, c, g, rng, value=None):
    v = value if value is not None else _ink(rng)[0]
    rad = g.r_out * rng.uniform(1.15, 1.35)
    cv2.ellipse(img, (int(c[0] * 8), int(c[1] * 8)), (int(rad * 8), int(rad * rng.uniform(0.9, 1.1) * 8)),
                rng.uniform(0, 180), rng.uniform(0, 30), rng.uniform(330, 380), int(v), rng.randint(2, 3), cv2.LINE_AA,
                shift=3)


def arc(img, c, g, rng, value=None):
    """A "C" drawn in the bubble: most of a circle, open on one side."""
    v = value if value is not None else _ink(rng)[0]
    rad = g.r_out * rng.uniform(0.6, 0.85)
    gap = rng.uniform(0, 360)
    cv2.ellipse(img, (int(c[0] * 8), int(c[1] * 8)), (int(rad * 8), int(rad * rng.uniform(0.9, 1.1) * 8)), 0,
                gap + rng.uniform(40, 70), gap + rng.uniform(290, 320), int(v), rng.randint(2, 3), cv2.LINE_AA, shift=3)


def loop(img, c, g, rng, value=None):
    """A small closed loop drawn inside the bubble."""
    v = value if value is not None else _ink(rng)[0]
    rad = g.r_out * rng.uniform(0.4, 0.6)
    cv2.ellipse(img, (int((c[0] + rng.uniform(-2, 2)) * 8), int((c[1] + rng.uniform(-2, 2)) * 8)),
                (int(rad * 8), int(rad * rng.uniform(0.85, 1.15) * 8)), rng.uniform(0, 180), 0, 360, int(v),
                rng.randint(2, 3), cv2.LINE_AA, shift=3)


def shadow(img, g, row, rng):
    """A scanner shadow over the row (paper and print 10-14% darker, soft top and bottom)."""
    A, D = g.centre(row, 0), g.centre(row, 3)
    x0, x1 = max(0, int(A[0] - 1.8 * g.r_out)), min(img.shape[1], int(D[0] + 1.8 * g.r_out))
    y0, y1 = max(0, int(A[1] - 1.5 * g.r_out)), min(img.shape[0], int(A[1] + 1.5 * g.r_out))
    ys = np.arange(y0, y1)
    ramp = np.clip(np.minimum(ys - y0, y1 - 1 - ys) / (0.4 * g.r_out), 0, 1)
    gain = 1 - (1 - rng.uniform(0.86, 0.9)) * ramp
    img[y0:y1, x0:x1] = (img[y0:y1, x0:x1].astype(np.float32) * gain[:, None]).astype(np.uint8)


def struck(img, g, row, rng, slope):
    """A long thin line across the whole row, from beyond A to beyond D (level or slanting)."""
    A, D = g.centre(row, 0), g.centre(row, 3)
    rise = rng.uniform(0.8, 1.4) * g.r_out * slope
    jitter = rng.uniform(-0.25, 0.25) * g.r_out
    _line(img, (A[0] - 2.2 * g.r_out, A[1] + rise + jitter), (D[0] + 2.2 * g.r_out, D[1] - rise + jitter),
          _ink(rng)[0], rng.randint(1, 2))


def erasure(img, c, g, rng, dense=False):
    """Erased pencil: a faint haze with patchy grey remnants, most of the bubble still near white."""
    haze = rng.randint(222, 236)
    cv2.circle(img, (int(c[0] * 8), int(c[1] * 8)), int(g.r_out * rng.uniform(0.85, 1.0) * 8), haze, -1, cv2.LINE_AA, shift=3)
    for _ in range(rng.randint(3, 6) if not dense else rng.randint(7, 11)):
        a, d = rng.uniform(0, 2 * math.pi), rng.uniform(0, g.r_out * 0.8)
        grey = rng.randint(195, 218) if not dense else rng.randint(180, 205)
        cv2.circle(img, (int((c[0] + math.cos(a) * d) * 8), int((c[1] + math.sin(a) * d) * 8)), int(rng.uniform(1.5, 3.5) * 8),
                   grey, -1, cv2.LINE_AA, shift=3)


def _keep_print(img, page, c, g):
    """Re-draw the printed ring on top where the mark is lighter than print (marks never lighten print)."""
    return np.minimum(img, page)


def draw_case(img, case, geo, row, rng, page_below=None):
    """Draw case ``case`` on question ``row`` of ``geo``'s block. Rows row and row+1 may be used (D31)."""
    A, B, C, D = (geo.centre(row, i) for i in range(4))
    g = geo
    ROW_PEN[0] = rng.random() < 0.5
    if case == "D01": light_fill(img, A, g, rng)
    elif case == "D02": partial_fill(img, A, g, rng)
    elif case == "D03": dot(img, A, g, rng)
    elif case == "D04": tick(img, A, g, rng)
    elif case == "D05": cross(img, A, g, rng)
    elif case == "D06": ring_around(img, A, g, rng)
    elif case == "D07": slash(img, A, g, rng)
    elif case == "D08": erasure(img, A, g, rng)
    elif case == "D09":
        full_fill(img, A, g, rng, value=rng.randint(50, 110)); cross(img, A, g, rng, value=rng.randint(10, 40))
    elif case == "D10":
        tick(img, A, g, rng); cross(img, A, g, rng)
    elif case == "D11":
        full_fill(img, A, g, rng, value=rng.randint(50, 110)); slash(img, A, g, rng, value=rng.randint(10, 40))
    elif case == "D12":
        light_fill(img, A, g, rng); cross(img, A, g, rng)
    elif case == "D13":
        partial_fill(img, A, g, rng); cross(img, A, g, rng)
    elif case == "D14": full_fill(img, A, g, rng); full_fill(img, B, g, rng)
    elif case in ("D15", "D16"): full_fill(img, A, g, rng); light_fill(img, B, g, rng)
    elif case in ("D17", "D18"): full_fill(img, A, g, rng); tick(img, B, g, rng)
    elif case == "D19": full_fill(img, A, g, rng); cross(img, B, g, rng)
    elif case == "D20":
        v = rng.randint(165, 190)
        full_fill(img, A, g, rng, value=v); full_fill(img, B, g, rng, value=v + rng.randint(-10, 10))
    elif case == "D21": tick(img, A, g, rng); tick(img, B, g, rng)
    elif case == "D22": ring_around(img, A, g, rng); ring_around(img, B, g, rng)
    elif case == "D23":
        for p in (A, B, C): full_fill(img, p, g, rng)
    elif case == "D24":
        for p in (A, B, C, D): full_fill(img, p, g, rng)
    elif case == "D25":
        full_fill(img, A, g, rng, value=rng.randint(50, 110)); cross(img, A, g, rng, value=rng.randint(10, 40)); tick(img, B, g, rng)
    elif case == "D26": erasure(img, A, g, rng); light_fill(img, B, g, rng)
    elif case == "D27":
        v, _ = _ink(rng)
        pts = []
        x0, x1 = A[0] - g.r_out * 1.1, B[0] + g.r_out * 1.1
        n = rng.randint(5, 7)
        for k in range(n + 1):
            pts.append((x0 + (x1 - x0) * k / n, A[1] + (g.r_out * 0.55 if k % 2 else -g.r_out * 0.55) + rng.uniform(-2, 2)))
        _poly(img, pts, v, rng.randint(2, 3))
    elif case == "D28":
        v, _ = _ink(rng)
        _poly(img, [(A[0] - g.r_out * 1.0, A[1] - g.r_out * 0.25), ((A[0] + B[0]) / 2, A[1] + g.r_out * 0.6),
                    (B[0] + g.r_out * 1.0, B[1] - g.r_out * 0.7)], v, rng.randint(2, 3))
    elif case == "D29":
        mx = (A[0] + B[0]) / 2
        half = (B[0] - A[0]) / 2 - g.r_out - 1.5
        cv2.rectangle(img, (int(mx - half), int(A[1] - 4)), (int(mx + half), int(A[1] + 4)), rng.randint(110, 150), -1)
    elif case == "D30":
        mx = (A[0] + B[0]) / 2
        cv2.circle(img, (int(mx * 8), int(A[1] * 8)), int(2.2 * 8), _ink(rng)[0], -1, cv2.LINE_AA, shift=3)
    elif case == "D31":
        nb = geo.centre(row + 1, 1)
        full_fill(img, nb, g, rng)
        v, _ = _ink(rng)
        top = (B[0], B[1] + g.r_out + 2.5)
        bottom = (nb[0], nb[1] - g.r_out - 1.5)
        _line(img, top, bottom, v, 2)
        _poly(img, [(bottom[0] - 3, bottom[1] - 4), bottom, (bottom[0] + 3, bottom[1] - 4)], v, 2)
    elif case == "D32": erasure(img, A, g, rng, dense=True); light_fill(img, B, g, rng)
    elif case == "D33":
        v, _ = _ink(rng)
        full_fill(img, A, g, rng, value=v)
        top, bottom = int((A[1] - 4.5) * 8), int((A[1] + 4.5) * 8)
        cv2.rectangle(img, (int(A[0] * 8), top), (int((B[0] - g.r_out * 0.35) * 8), bottom), int(v), -1, cv2.LINE_AA, shift=3)
    elif case == "D34":
        v, _ = _ink(rng)
        start = (A[0] + g.r_out + 1.0, A[1])
        end = (B[0] - g.r_out - 0.5, B[1])
        _line(img, start, end, v, 1)
        _poly(img, [(end[0] - 4, end[1] - 3), end, (end[0] - 4, end[1] + 3)], v, 1)
    elif case == "X01": full_fill(img, A, g, rng); dot(img, B, g, rng)
    elif case == "X02": full_fill(img, A, g, rng); slash(img, B, g, rng)
    elif case == "X03": full_fill(img, A, g, rng); ring_around(img, B, g, rng)
    elif case == "X04": full_fill(img, A, g, rng); arc(img, B, g, rng)
    elif case == "X05": shadow(img, g, row, rng)
    elif case == "X06": full_fill(img, B, g, rng); shadow(img, g, row, rng)
    elif case == "X07": struck(img, g, row, rng, slope=1 if rng.random() < 0.5 else -1)
    elif case == "X08": struck(img, g, row, rng, slope=0)
    elif case == "X09": full_fill(img, A, g, rng); loop(img, B, g, rng)
    elif case == "X10":
        v, _ = _ink(rng)
        full_fill(img, A, g, rng, value=v)
        full_fill(img, B, g, rng, value=round(255 - (255 - v) * rng.uniform(0.55, 0.65)))
        dot(img, C, g, rng, value=v, smallest=2.4)  # a smaller dot blurs to under half the fill's darkness
    elif case == "X11":
        v, _ = _ink(rng)
        full_fill(img, B, g, rng, value=v)
        for p in (A, C, D): loop(img, p, g, rng, value=v)
    elif case == "X12":
        erasure(img, B, g, rng, dense=True); erasure(img, C, g, rng); full_fill(img, D, g, rng)
    elif case == "X13":
        v = rng.randint(25, 70)
        full_fill(img, C, g, rng, value=v)
        for p in (A, D): pen_rest(img, p, g, rng, value=v)
    else:
        raise KeyError(case)


ROWS_USED = {"D31": 2}


def scan(page, rng, harsh=False):
    """Blur, shrink to the straightened-scan size (about 600 x 676), noise and JPEG.

    read_marks scales the result back up to the template page, exactly as a real
    straightened scan (inputs/Input_2.jpeg: 598 x 676) is read.
    """
    img = page.astype(np.float32)
    sigma = rng.uniform(0.6, 1.2) if not harsh else rng.uniform(1.0, 1.6)
    img = cv2.GaussianBlur(img, (0, 0), sigma)
    size = (rng.randint(585, 640), rng.randint(660, 720))
    img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
    img += np.random.default_rng(rng.randint(0, 2 ** 31)).normal(0, rng.uniform(1.0, 3.0), img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    quality = rng.randint(70, 92) if not harsh else rng.randint(50, 68)
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)


def shifted(page, rng, pixels=2.5):
    """A small residual misregistration after straightening."""
    m = np.float32([[1, 0, rng.uniform(-pixels, pixels)], [0, 1, rng.uniform(-pixels, pixels)]])
    return cv2.warpAffine(page, m, (page.shape[1], page.shape[0]), borderValue=245)


def block_geometry(template, clean):
    """Ring geometry of every question block, found on a lightly blurred copy as on a scan."""
    from src.engine import marks

    soft = cv2.GaussianBlur(clean, (0, 0), 1.5)
    rings = {}
    for b in template.blocks:
        if b.name.startswith("q"):
            bubbles = [x for r in b.rows for x in r]
            avgs = [float(soft[x.y:x.y + b.bubble_size[1], x.x:x.x + b.bubble_size[0]].mean()) for x in bubbles]
            rings[b.name] = Geo(b, marks.ring_inside(soft, bubbles, avgs, b.bubble_size))
    return rings


def build_pages(template, clean, cases, seed, harsh=False, shift=0.0, cases_per_block=4):
    """Yield (page, [(label, case, expected)]) with each case on its own row of a question block."""
    rng = random.Random(seed)
    blocks = [b for b in template.blocks if b.name.startswith("q")]
    rings = block_geometry(template, clean)
    queue = list(cases)
    while queue:
        img = clean.copy()
        placed = []
        used = {b.name: set() for b in blocks}
        # Ordinary answers on the rest of the sheet first.
        for b in blocks:
            free = list(range(10))
            rng.shuffle(free)
            chosen = []
            for row in free:
                if len(chosen) >= cases_per_block or not queue:
                    break
                case = queue[0]
                need = ROWS_USED.get(case, 1)
                if row + need > 10 or any(r in used[b.name] for r in range(row, row + need)):
                    continue
                if need == 2 and any(r in used[b.name] for r in (row - 1,)):
                    pass
                queue.pop(0)
                for r in range(row, row + need):
                    used[b.name].add(r)
                chosen.append((row, case))
            for row, case in chosen:
                draw_case(img, case, rings[b.name], row, rng)
                expected = EXPECTED.get(case, EXTRA.get(case))
                placed.append((b.rows[row][0].label, case, expected))
                if case == "D31":
                    placed.append((b.rows[row + 1][0].label, "D31+1", "B"))
            for row in range(10):
                if row in used[b.name]:
                    continue
                # Normal sheet: most rows get one clean fill, some stay blank.
                if rng.random() < 0.85:
                    option = rng.randrange(4)
                    full_fill(img, rings[b.name].centre(row, option), rings[b.name], rng)
                    placed.append((b.rows[row][0].label, "fill", "ABCD"[option]))
                else:
                    placed.append((b.rows[row][0].label, "blank", ""))
        img = np.minimum(img, clean)
        if shift:
            img = shifted(img, rng, shift)
        yield scan(img, rng, harsh), placed
