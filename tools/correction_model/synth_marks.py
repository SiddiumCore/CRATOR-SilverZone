"""Synthetic corrections on real clean sheets, for training (and, with other fonts and donors, the H2 hold-out).

A mark is drawn on the scan itself (the window's region of it, aligned to the scanner's 16 x 8 JPEG blocks), in page
units turned to scan pixels by the sheet's matrix, multiplied like ink; the region is then encoded again with the
scanner's own tables (4:2:2) and decoded as the app does (cv2), and the window is cut as the app does
(printed_check.page_crop). The label of each crop pixel: drawn ink that is visible (it changed the crop).
Kinds: strike, underline, circle, tick, cross, scribble, overwrite (font or real letter), word (font or real
handwriting), letter, stray line, curve, real marks from answer grids (fills, crosses), caret, box. Pens: blue / black
ballpoint, blue / black gel, red, green, violet, pencil (grain), light pencil.
Everything it writes stays in the work folder."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402
from src.generic import printed_check as pc  # noqa: E402

FONT_DIR = Path(r"C:\Windows\Fonts")
FONTS = {
    "train": ["BRADHITC.TTF", "FREESCPT.TTF", "LHANDW.TTF", "MISTRAL.TTF", "JUICE___.TTF", "Gabriola.ttf", "CHILLER.TTF",
              "SCRIPTBL.TTF"],
    "hold": ["comic.ttf", "VINERITC.TTF", "PRISTINA.TTF"],
}
# never used here: an earlier fonts (Inkfree, Segoe Print, Segoe Script), kept for the H1 hold-out
WORDS = ["Vorneck", "Zelbrin", "Quorath", "Mivendo", "Tralsik", "Ostrevi", "Klavmor", "Dunsepi", "Yarvolk", "Grivane",
         "Fendrok", "Plinzo", "Drevask", "Mortiva", "Habrozi", "Welmoth", "Zandrup", "Kobrast", "Lunevik", "Tesmora",
         "Brizolt", "Vandrex", "Ormelic", "Pathvo", "Selquin", "Ardemo", "Noxtel", "Rubiqen", "Jastrel", "Ewolmi"]
GLYPHS = list("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789abdefghkmnpqrstuy")

# Pens: ink colour at full strength (BGR, ranges), stroke width in scan px, strength, texture.
PENS = {
    "blue_ball": dict(lo=(70, 10, 15), hi=(150, 70, 80), width=(1.4, 3.4), alpha=(0.7, 1.0), tex="ball", p=0.24),
    "black_ball": dict(lo=(15, 15, 15), hi=(70, 60, 60), width=(1.4, 3.4), alpha=(0.7, 1.0), tex="ball", p=0.16),
    "gel_black": dict(lo=(0, 0, 0), hi=(30, 30, 30), width=(2.4, 4.8), alpha=(0.9, 1.0), tex="gel", p=0.08),
    "gel_blue": dict(lo=(110, 20, 0), hi=(190, 70, 50), width=(2.4, 4.8), alpha=(0.85, 1.0), tex="gel", p=0.08),
    "red": dict(lo=(30, 30, 170), hi=(90, 90, 235), width=(1.4, 3.8), alpha=(0.75, 1.0), tex="ball", p=0.12),
    "green": dict(lo=(50, 110, 20), hi=(110, 170, 80), width=(1.4, 3.4), alpha=(0.75, 1.0), tex="ball", p=0.03),
    "violet": dict(lo=(110, 20, 70), hi=(170, 70, 130), width=(1.4, 3.4), alpha=(0.75, 1.0), tex="ball", p=0.04),
    "pencil": dict(lo=(90, 90, 90), hi=(165, 165, 168), width=(1.6, 3.8), alpha=(0.6, 1.0), tex="pencil", p=0.20),
    "pencil_light": dict(lo=(160, 160, 160), hi=(200, 200, 204), width=(1.6, 3.8), alpha=(0.6, 1.0), tex="pencil", p=0.05),
}
PEN_NAMES = list(PENS)
PEN_P = np.array([PENS[k]["p"] for k in PEN_NAMES]) / sum(PENS[k]["p"] for k in PEN_NAMES)
KINDS = {
    "strike": 0.10, "underline": 0.06, "circle": 0.07, "tick": 0.08, "cross": 0.08, "scribble": 0.08,
    "overwrite_font": 0.04, "overwrite_real": 0.05, "word_font": 0.06, "word_real": 0.10, "letter_font": 0.04,
    "letter_real": 0.04, "stray_line": 0.06, "curve": 0.04, "mark_real": 0.06, "caret": 0.02, "box": 0.02,
}
KIND_NAMES = list(KINDS)
KIND_P = np.array([KINDS[k] for k in KIND_NAMES]) / sum(KINDS.values())
SS = 4


class Donors:
    def __init__(self, which):
        d = np.load(q.WORK / "data" / f"donors_{which}.npz", allow_pickle=True)
        self.patches, self.masks, self.papers, self.origin = d["patches"], d["masks"], d["papers"], d["origin"]
        self.boxes = np.where(self.origin == 1)[0]  # names, digits, signatures
        self.grid = np.where(self.origin == 0)[0]  # fills, crosses, ticks on the answer grid
        sizes = np.array([p.shape[0] for p in self.patches])
        self.small = np.where((self.origin == 1) & (sizes <= 34))[0]

    def piece(self, rng, pool):
        idx = pool[rng.integers(len(pool))]
        return self.patches[idx], self.masks[idx], self.papers[idx]


def font_path(rng, fonts):
    return str(FONT_DIR / fonts[rng.integers(len(fonts))])


class Sheet:
    """One clean sheet: the window's region of the scan (block aligned), its matrix, the scanner's tables."""

    def __init__(self, batch, name):
        self.batch, self.name = batch, name
        self.m = q.matrix(batch, name)
        scan = cv2.imread(str(q.BATCH_DIR[batch] / name), cv2.IMREAD_COLOR)
        self.qtables = Image.open(q.BATCH_DIR[batch] / name).quantization
        x, y, w, h = q.WINDOW
        corners = np.array([[x, y, 1], [x + w, y, 1], [x, y + h, 1], [x + w, y + h, 1]], float) @ self.m.T
        corners = corners[:, :2] / corners[:, 2:]
        x0 = max(0, int(corners[:, 0].min()) - 24) // 16 * 16
        y0 = max(0, int(corners[:, 1].min()) - 24) // 8 * 8
        x1 = min(scan.shape[1], int(corners[:, 0].max()) + 24)
        y1 = min(scan.shape[0], int(corners[:, 1].max()) + 24)
        self.origin = (x0, y0)
        self.region = scan[y0:y1, x0:x1].copy()
        self.single = self.region  # as scanned (one JPEG pass)
        shift = np.array([[1, 0, -x0], [0, 1, -y0], [0, 0, 1]], float)
        self.m_region = shift @ self.m  # page -> region pixels
        self.crop_single = pc.page_crop(self.region, self.m_region, q.WINDOW)
        self.words = print_words(self.crop_single)

    def to_region(self, pts):
        """crop coordinates (page units from the window's corner) -> region pixels."""
        pts = np.asarray(pts, float)
        page = pts + np.array([q.WINDOW[0], q.WINDOW[1]])
        h = np.c_[page, np.ones(len(page))] @ self.m_region.T
        return h[:, :2] / h[:, 2:3]

    def scale(self):
        return float(np.hypot(self.m_region[0, 0], self.m_region[1, 0])), float(np.hypot(self.m_region[0, 1], self.m_region[1, 1]))


def print_words(crop):
    """Per print box, the words printed on this sheet: [(x0, y0, x1, y1)] in crop coordinates."""
    b, g, r, sat = pc._channels(crop)
    hi = np.maximum(np.maximum(r, g), b)
    red = (r - np.maximum(g, b)) > pc.RED_EXCESS
    dark = (hi < 160) & ~red
    out = {}
    for field, rect in q.BOXES.items():
        x0, y0, x1, y1 = pc._box(q.rel(rect), dark.shape)
        words = [(x0 + a, y0 + c, x0 + bb, y0 + d) for a, bb, c, d, _f in pc.words(dark[y0:y1, x0:x1]) if (d - c) >= 6 and (bb - a) >= 3]
        if words:
            out[field] = words
    return out


class Canvas:
    """Ink strength (0..1) on the region, and its colour per mark (mixed in order: later marks on top)."""

    def __init__(self, sheet):
        self.sheet = sheet
        self.shape = sheet.region.shape[:2]
        self.layers = []  # (alpha array, x0, y0, colour BGR float or per-pixel transmittance)
        self.counting = []  # per layer: does it count as writing (a dot under the policy's size does not)
        self.counts = True

    # ---- primitives (crop coordinates, page units)
    def stroke(self, pts, width, pen, rng):
        sp = self.sheet.to_region(pts)
        hgt, wid = self.shape
        x0, y0 = np.floor(sp.min(axis=0) - width - 4).astype(int)
        x1, y1 = np.ceil(sp.max(axis=0) + width + 4).astype(int)
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(wid, x1), min(hgt, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        canvas = np.zeros(((y1 - y0) * SS, (x1 - x0) * SS), np.uint8)
        p = np.round((sp - [x0, y0]) * SS * 16).astype(np.int32)  # 4 fractional bits
        n = len(p)
        # pressure: the width changes slowly along the stroke
        widths = width * (1 + 0.25 * np.sin(np.linspace(0, rng.uniform(1, 6), max(2, n)) + rng.uniform(0, 6)))
        for i in range(n - 1):
            t = max(1, int(round(widths[i] * SS)))
            cv2.line(canvas, tuple(p[i]), tuple(p[i + 1]), 255, t, cv2.LINE_AA, 4)
        a = cv2.resize(canvas, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        self.layers.append((self._texture(a, pen, rng), x0, y0, pen_colour(pen, rng)))
        self.counting.append(self.counts)

    def text(self, text, x, y, height, angle, font, pen, rng, thin=0):
        """``text`` with its top-left at crop (x, y), ``height`` page units tall (the font's em), turned ``angle``."""
        sx, sy = self.sheet.scale()
        size = max(8, int(round(height * sy * SS * 1.3)))
        f = ImageFont.truetype(font, size)
        l, t, r, b = f.getbbox(text)
        if r - l < 2 or b - t < 2:
            return
        img = Image.new("L", (r - l + 8 * SS, b - t + 8 * SS), 0)
        ImageDraw.Draw(img).text((4 * SS - l, 4 * SS - t), text, font=f, fill=255)
        img = img.rotate(angle, resample=Image.BICUBIC, expand=True)
        arr = np.asarray(img)
        if thin:
            k = np.ones((3, 3), np.uint8)
            arr = cv2.erode(arr, k, iterations=thin) if thin > 0 else cv2.dilate(arr, k, iterations=-thin)
        w, h = arr.shape[1] // SS, arr.shape[0] // SS
        if w < 2 or h < 2:
            return
        a = cv2.resize(arr, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        X0, Y0 = np.round(self.sheet.to_region([[x, y]])[0]).astype(int)
        self._place(self._texture(a, pen, rng), X0, Y0, pen_colour(pen, rng))

    def real(self, piece, x, y, rng, scale=1.0, recolour=None):
        """A real piece of writing (scan pixels, its mask, its paper) with its top-left at crop (x, y)."""
        patch, mask, paper = piece
        trans = np.clip(patch.astype(np.float32) / np.maximum(paper.astype(np.float32), 120), 0, 1)
        trans[mask == 0] = 1.0
        if scale != 1.0:
            w, h = max(3, int(round(patch.shape[1] * scale))), max(3, int(round(patch.shape[0] * scale)))
            trans = cv2.resize(trans, (w, h), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        if rng.random() < 0.5:
            angle = rng.uniform(-8, 8)
            hgt, wid = trans.shape[:2]
            rot = cv2.getRotationMatrix2D((wid / 2, hgt / 2), angle, 1.0)
            trans = cv2.warpAffine(trans, rot, (wid, hgt), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(1, 1, 1))
        dark = 1.0 - trans.min(axis=2)
        X0, Y0 = np.round(self.sheet.to_region([[x, y]])[0]).astype(int)
        if recolour is not None:
            colour = pen_colour(recolour, rng)
            self._place(self._texture(np.clip(dark * rng.uniform(1.0, 1.3), 0, 1), recolour, rng), X0, Y0, colour)
        else:
            self._place(dark, X0, Y0, trans)

    def _place(self, a, X0, Y0, colour):
        hgt, wid = self.shape
        x0, y0 = max(0, X0), max(0, Y0)
        x1, y1 = min(wid, X0 + a.shape[1]), min(hgt, Y0 + a.shape[0])
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        sub = a[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        if isinstance(colour, np.ndarray) and colour.ndim == 3:
            colour = colour[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        self.layers.append((sub, x0, y0, colour))
        self.counting.append(self.counts)

    def _texture(self, a, pen, rng):
        spec = PENS[pen]
        a = a * rng.uniform(*spec["alpha"])
        if spec["tex"] == "pencil":
            grain = rng.random(a.shape).astype(np.float32)
            grain = cv2.GaussianBlur(grain, (0, 0), 0.6)
            grain = np.clip((grain - grain.mean()) * 3.0 + 0.8, 0.3, 1.0)
            a = a * grain
        elif spec["tex"] == "ball":
            skip = cv2.GaussianBlur(rng.random(a.shape).astype(np.float32), (0, 0), 3.0)
            skip = np.clip((skip - skip.mean()) * 6 + 0.95, 0.55, 1.0)
            a = a * skip
        return a

    def render(self, image):
        """Multiply every mark onto ``image`` (the region, uint8 BGR, in place); returns the total ink strength."""
        img = image.astype(np.float32)
        total = np.zeros(self.shape, np.float32)
        for (a, x0, y0, colour), counts in zip(self.layers, self.counting):
            h, w = a.shape
            part = img[y0:y0 + h, x0:x0 + w]
            if isinstance(colour, np.ndarray) and colour.ndim == 3:
                factor = np.clip(colour, 0, 1)  # a real piece: its own transmittance
            else:
                ink = np.asarray(colour, np.float32) / 255.0
                factor = 1.0 - a[..., None] * (1.0 - ink[None, None, :])
            img[y0:y0 + h, x0:x0 + w] = part * factor
            if counts:
                total[y0:y0 + h, x0:x0 + w] = np.maximum(total[y0:y0 + h, x0:x0 + w], a)
        image[:] = np.clip(np.round(img), 0, 255).astype(np.uint8)
        return total


def pen_colour(pen, rng):
    spec = PENS[pen]
    lo, hi = np.array(spec["lo"], float), np.array(spec["hi"], float)
    t = rng.random()
    c = lo + (hi - lo) * t + rng.uniform(-6, 6, 3)
    return np.clip(c, 0, 255)


def jitter_line(rng, p0, p1, n=10, amp=0.8, bow=0.0):
    pts = []
    nx, ny = -(p1[1] - p0[1]), (p1[0] - p0[0])
    norm = math.hypot(nx, ny) or 1.0
    nx, ny = nx / norm, ny / norm
    for k in range(n + 1):
        t = k / n
        b = bow * math.sin(math.pi * t)
        pts.append([p0[0] + (p1[0] - p0[0]) * t + nx * b + rng.normal(0, amp * 0.3), p0[1] + (p1[1] - p0[1]) * t + ny * b + rng.normal(0, amp)])
    return pts


def smooth_curve(rng, start, length, turns=2.0):
    pts = [np.array(start, float)]
    ang = rng.uniform(0, 2 * math.pi)
    step = 2.0
    curv = rng.normal(0, turns / max(1.0, length))
    for _ in range(int(length / step)):
        curv += rng.normal(0, 0.02)
        curv = float(np.clip(curv, -0.25, 0.25))
        ang += curv * step
        pts.append(pts[-1] + step * np.array([math.cos(ang), math.sin(ang)]))
    return pts


# --------------------------------------------------------------------------------------------- the marks

def pick_target(sheet, rng):
    """A print word (or a whole value) to mark: (x0, y0, x1, y1) in crop coordinates, its field; None: no print."""
    if not sheet.words:
        return None, None
    fields = list(sheet.words)
    field = fields[rng.integers(len(fields))]
    words = sheet.words[field]
    r = rng.random()
    if r < 0.45 or len(words) == 1:
        w = words[rng.integers(len(words))]
    elif r < 0.75:
        w = (min(b[0] for b in words), min(b[1] for b in words), max(b[2] for b in words), max(b[3] for b in words))
    else:  # one letter of a word
        w = words[rng.integers(len(words))]
        h = w[3] - w[1]
        cw = max(6, 0.7 * h)
        cx = w[0] + rng.uniform(0, max(1, w[2] - w[0] - cw))
        w = (cx, w[1], cx + cw, w[3])
    return tuple(float(v) for v in w), field


def anywhere(rng, margin=6):
    return rng.uniform(margin, q.WINDOW[2] - margin), rng.uniform(margin, q.WINDOW[3] - margin)


def add_mark(canvas, kind, rng, donors, fonts):
    """One mark of ``kind`` on ``canvas``; returns its description."""
    sheet = canvas.sheet
    pen = PEN_NAMES[rng.choice(len(PEN_NAMES), p=PEN_P)]
    width = rng.uniform(*PENS[pen]["width"])
    target, field = pick_target(sheet, rng)
    if target is None or rng.random() < 0.12:  # anywhere in the window (blank paper, labels, barcodes)
        cx, cy = anywhere(rng)
        h = rng.uniform(12, 26)
        target, field = (cx, cy, cx + rng.uniform(20, 120), cy + h), "anywhere"
    x0, y0, x1, y1 = target
    h = max(8.0, y1 - y0)
    if kind == "strike":
        yc = y0 + h * rng.uniform(0.25, 0.75)
        ov0, ov1 = rng.uniform(-4, 12), rng.uniform(-4, 12)
        slope = rng.normal(0, 0.04) * (x1 - x0)
        canvas.stroke(jitter_line(rng, (x0 - ov0, yc), (x1 + ov1, yc + slope), bow=rng.normal(0, 1.5)), width, pen, rng)
        if rng.random() < 0.2:
            canvas.stroke(jitter_line(rng, (x0 - ov0, yc + rng.uniform(3, 7)), (x1 + ov1, yc + slope + rng.uniform(3, 7))), width, pen, rng)
        if rng.random() < 0.1:  # wavy
            pts = [[x0 + (x1 - x0) * t / 30, yc + 3 * math.sin(t * rng.uniform(0.8, 1.6))] for t in range(31)]
            canvas.stroke(pts, width, pen, rng)
    elif kind == "underline":
        yy = y1 + rng.uniform(-1, 7)
        canvas.stroke(jitter_line(rng, (x0 - rng.uniform(-3, 8), yy), (x1 + rng.uniform(-3, 8), yy + rng.normal(0, 2)), bow=rng.normal(0, 1)), width, pen, rng)
    elif kind == "circle":
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2 + rng.uniform(1, 14), (y1 - y0) / 2 + rng.uniform(2, 12)
        start, span = rng.uniform(0, 2 * math.pi), rng.uniform(1.4, 2.3) * math.pi
        n = 48
        pts = [[cx + rx * math.cos(start + span * t / n) * (1 + rng.normal(0, 0.02)), cy + ry * math.sin(start + span * t / n) * (1 + rng.normal(0, 0.03))] for t in range(n + 1)]
        canvas.stroke(pts, width, pen, rng)
    elif kind == "tick":
        s = rng.uniform(0.5, 1.5) * h
        r = rng.random()
        bx = x1 + rng.uniform(3, 40) if r < 0.4 else (x0 + rng.uniform(0, max(1, x1 - x0 - s)) if r < 0.8 else x0 - s - rng.uniform(3, 30))
        by = y0 + h * rng.uniform(-0.3, 0.4)
        a = rng.uniform(0.25, 0.45)
        canvas.stroke([[bx, by + 0.55 * s], [bx + a * s, by + s], [bx + rng.uniform(0.8, 1.2) * s, by - rng.uniform(0, 0.4) * s]], width, pen, rng)
    elif kind == "cross":
        s = rng.uniform(0.5, 1.4) * h
        bx = x0 + rng.uniform(0, max(1, x1 - x0 - s)) if rng.random() < 0.7 else x1 + rng.uniform(3, 30)
        by = y0 + rng.uniform(-0.2, 0.3) * h
        canvas.stroke(jitter_line(rng, (bx, by), (bx + s * rng.uniform(0.8, 1.2), by + s), n=6), width, pen, rng)
        canvas.stroke(jitter_line(rng, (bx + s, by + rng.uniform(-2, 2)), (bx + rng.uniform(-2, 2), by + s), n=6), width, pen, rng)
    elif kind == "scribble":
        span = min(max(8.0, x1 - x0), rng.uniform(0.6, 3.0) * h)
        bx = x0 + rng.uniform(0, max(1, (x1 - x0) - span))
        n = int(rng.integers(3, 10))
        if rng.random() < 0.6:
            pts = [[bx + span * k / (2 * n) + rng.normal(0, 1), y0 + (rng.uniform(-0.1, 0.25) if k % 2 == 0 else rng.uniform(0.75, 1.1)) * h] for k in range(2 * n + 1)]
        else:  # loops
            pts = [[bx + span * t / 80 + 0.25 * h * math.cos(t * 0.6), y0 + 0.5 * h + 0.45 * h * math.sin(t * 0.6)] for t in range(81)]
        canvas.stroke(pts, width, pen, rng)
    elif kind in ("overwrite_font", "overwrite_real"):
        cw = 0.7 * h
        cx = x0 + rng.uniform(0, max(1.0, (x1 - x0) - cw))
        hh = rng.uniform(0.9, 1.5) * h
        if kind == "overwrite_font":
            canvas.text(GLYPHS[rng.integers(len(GLYPHS))], cx - 0.15 * hh, y0 - rng.uniform(0.1, 0.5) * hh, hh, rng.uniform(-8, 8), font_path(rng, fonts), pen, rng)
        else:
            piece = donors.piece(rng, donors.small)
            sc = hh / max(8, piece[0].shape[0])
            canvas.real(piece, cx, y0 - rng.uniform(0, 0.3) * hh, rng, scale=float(np.clip(sc, 0.4, 1.6)), recolour=None if rng.random() < 0.5 else pen)
    elif kind in ("word_font", "word_real"):
        r = rng.random()
        hh = rng.uniform(10, 34)
        if r < 0.35:
            px, py = x0 + rng.uniform(-10, 0.5 * max(1, x1 - x0)), y0 - hh * rng.uniform(1.0, 1.6)
        elif r < 0.65:
            px, py = x1 + rng.uniform(8, 80), y0 + rng.uniform(-0.6, 0.3) * hh
        elif r < 0.8:
            px, py = x0 + rng.uniform(-10, 30), y1 + rng.uniform(0, 12)
        else:
            px, py = anywhere(rng)
        if kind == "word_font":
            word = WORDS[rng.integers(len(WORDS))]
            word = word if rng.random() < 0.6 else (word.upper() if rng.random() < 0.5 else word[: int(rng.integers(2, 5))])
            canvas.text(word, px, py, hh, rng.uniform(-7, 7), font_path(rng, fonts), pen, rng, thin=int(rng.choice([0, 0, 1, -1])))
        else:
            piece = donors.piece(rng, donors.boxes)
            sc = hh / max(8, piece[0].shape[0])
            canvas.real(piece, px, py, rng, scale=float(np.clip(sc, 0.35, 1.5)), recolour=None if rng.random() < 0.55 else pen)
    elif kind in ("letter_font", "letter_real"):
        hh = rng.uniform(9, 20)
        r = rng.random()
        if r < 0.4:
            px, py = x1 + rng.uniform(4, 40), y0 + rng.uniform(-0.3, 0.6) * h
        elif r < 0.7:
            px, py = x0 + rng.uniform(0, max(1, x1 - x0)), y0 - hh * rng.uniform(0.9, 1.5)
        else:
            px, py = anywhere(rng)
        if kind == "letter_font":
            canvas.text(GLYPHS[rng.integers(len(GLYPHS))], px, py, hh, rng.uniform(-10, 10), font_path(rng, fonts), pen, rng)
        else:
            piece = donors.piece(rng, donors.small)
            canvas.real(piece, px, py, rng, scale=float(np.clip(hh / max(8, piece[0].shape[0]), 0.35, 1.3)), recolour=None if rng.random() < 0.5 else pen)
    elif kind == "stray_line":
        L = rng.uniform(10, 70)
        ang = rng.uniform(0, math.pi)
        if rng.random() < 0.5:
            bx, by = anywhere(rng)
        else:
            bx, by = rng.uniform(x0 - 20, x1 + 20), rng.uniform(y0 - 15, y1 + 10)
        canvas.stroke(jitter_line(rng, (bx, by), (bx + L * math.cos(ang), by + L * math.sin(ang)), n=6, amp=0.4, bow=rng.normal(0, 1.5)), width, pen, rng)
    elif kind == "curve":
        bx, by = (anywhere(rng) if rng.random() < 0.5 else (rng.uniform(x0, x1), rng.uniform(y0 - 10, y1 + 10)))
        canvas.stroke(smooth_curve(rng, (bx, by), rng.uniform(15, 140)), width, pen, rng)
    elif kind == "mark_real":
        piece = donors.piece(rng, donors.grid)
        sc = rng.uniform(0.5, 1.1)
        px = rng.uniform(x0 - 10, x1) if rng.random() < 0.7 else anywhere(rng)[0]
        py = rng.uniform(y0 - 15, y1 - 5) if rng.random() < 0.7 else anywhere(rng)[1]
        canvas.real(piece, px, py, rng, scale=sc, recolour=None if rng.random() < 0.5 else pen)
    elif kind == "caret":
        s = rng.uniform(8, 20)
        bx, by = rng.uniform(x0, x1), y1 + rng.uniform(-2, 8)
        canvas.stroke([[bx - s / 2, by + s * 0.8], [bx, by], [bx + s / 2, by + s * 0.8]], width, pen, rng)
        if rng.random() < 0.5:
            canvas.text(WORDS[rng.integers(len(WORDS))][:3], bx - 10, by - 2.2 * h, rng.uniform(12, 22), 0, font_path(rng, fonts), pen, rng)
    elif kind == "box":
        pad = rng.uniform(2, 8)
        pts = [[x0 - pad, y0 - pad], [x1 + pad, y0 - pad + rng.normal(0, 1)], [x1 + pad, y1 + pad], [x0 - pad, y1 + pad], [x0 - pad, y0 - pad]]
        pts = [[p[0] + rng.normal(0, 0.8), p[1] + rng.normal(0, 0.8)] for p in pts]
        canvas.stroke(pts, width, pen, rng)
    else:
        raise ValueError(kind)
    return {"kind": kind, "field": field, "pen": pen, "width": round(float(width), 2)}


def alpha_crop(strength, m_region, shape):
    x, y, w, h = q.WINDOW
    shift = np.array([[1.0, 0, x], [0, 1.0, y], [0, 0, 1]])
    return cv2.warpPerspective(strength, m_region @ shift, (shape[1], shape[0]), flags=cv2.WARP_INVERSE_MAP | cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def add_dot(canvas, rng):
    """A dot or speck under the policy's size (longest side under 9 px): drawn, never labelled writing."""
    pen = PEN_NAMES[rng.choice(len(PEN_NAMES), p=PEN_P)]
    target, _field = pick_target(canvas.sheet, rng)
    if target is None or rng.random() < 0.3:
        cx, cy = anywhere(rng)
    else:
        x0, y0, x1, y1 = target
        cx, cy = (x1 + rng.uniform(2, 30), y0 + rng.uniform(-0.2, 1.2) * (y1 - y0)) if rng.random() < 0.6 else (rng.uniform(x0, x1), rng.uniform(y0 - 8, y1 + 8))
    size = rng.uniform(0.3, 3.5)
    ang = rng.uniform(0, math.pi)
    canvas.counts = False
    canvas.stroke([[cx, cy], [cx + size * math.cos(ang), cy + size * math.sin(ang)]], rng.uniform(1.4, 3.6), pen, rng)
    canvas.counts = True


def make(sheet, rng, donors, fonts, n_marks, kinds=None, n_dots=0):
    """(crop marked, crop clean twin (re-encoded), label: visible drawn ink per crop pixel, marks)."""
    canvas = Canvas(sheet)
    descs = []
    for _ in range(n_marks):
        kind = KIND_NAMES[rng.choice(len(KIND_NAMES), p=KIND_P)] if kinds is None else kinds[rng.integers(len(kinds))]
        descs.append(add_mark(canvas, kind, rng, donors, fonts))
    for _ in range(n_dots):
        add_dot(canvas, rng)
    n_marks = n_marks + n_dots
    region = sheet.region.copy()
    strength = canvas.render(region) if canvas.layers else np.zeros(sheet.region.shape[:2], np.float32)
    marked = q.scanner_jpeg(region, sheet.qtables)
    twin = q.scanner_jpeg(sheet.region, sheet.qtables) if n_marks else marked
    crop = pc.page_crop(marked, sheet.m_region, q.WINDOW)
    clean = pc.page_crop(twin, sheet.m_region, q.WINDOW)
    a = alpha_crop(strength, sheet.m_region, crop.shape[:2]) if n_marks else np.zeros(crop.shape[:2], np.float32)
    db, dg, dr = cv2.split(cv2.absdiff(crop, clean))
    diff = cv2.max(cv2.max(db, dg), dr)
    label = (a > 0.15) & (diff >= 16)
    return crop, clean, label, descs
