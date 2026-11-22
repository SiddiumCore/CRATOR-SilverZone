"""Train the correction segmenter on synthetic marks drawn on real clean sheets (training pool only; never the H1 /
H2 hold-out sheets, donors or fonts). Usage: train.py <out name> [steps]. Everything it writes stays in the work folder."""
from __future__ import annotations

import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, IterableDataset

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sheets as q  # noqa: E402  (the work folder: data never sits in the repository)

S = int(os.environ.get("CORRECTION_SCALE", "1"))  # the finder's scale (correction_marks.FINDER_SCALE): its input is 1 / S of the crop
PATCH = 224 if S == 1 else 160  # patch side in the finder's input pixels (the half-scale window is 192 high)
BORDER = 6  # cells at the patch's edge left out of the loss (their context is cut)
SEED = 20261122


def val_names():
    import sheets as q

    pool = q.split()["clean_train"]
    return sorted(n for n in pool if q.h01("wpq-val|" + n) < 0.04)


def train_names():
    import sheets as q

    val = set(val_names())
    return [n for n in q.split()["clean_train"] if n not in val]


PRINT_FONTS = [str(Path("C:/Windows/Fonts") / n) for n in ("arial.ttf", "arialbd.ttf", "times.ttf", "calibri.ttf", "verdana.ttf")]


def fixed_print_items(crop, ref, rng, donors):
    """Teach "what the template's picture has is print": 1-4 items (a real piece of ink made dark or red, a disc, a
    line, a box, a printed word) put on the crop AND on the template's picture at the same place (+-2 px). Returns
    new (crop, ref)."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont

    import synth_marks as gen

    crop = crop.copy()
    ref = ref.copy()
    hgt, wid = crop.shape[:2]
    for _ in range(int(rng.integers(1, 5))):
        kind = rng.choice(["piece", "disc", "line", "box", "word"], p=[0.3, 0.15, 0.2, 0.1, 0.25])
        colour = np.array([(25, 25, 25), (70, 70, 225), (110, 110, 110), (150, 60, 30)][rng.choice(4, p=[0.5, 0.3, 0.1, 0.1])], np.float32)
        layer = np.zeros((hgt, wid), np.float32)
        x, y = int(rng.integers(0, wid - 20)), int(rng.integers(0, hgt - 10))
        if kind == "piece":
            patch, mask, paper = donors.piece(rng, donors.boxes if rng.random() < 0.6 else donors.grid)
            dark = 1.0 - np.clip(patch.astype(np.float32) / np.maximum(paper.astype(np.float32), 120), 0, 1).min(axis=2)
            dark[mask == 0] = 0
            dark = np.clip(dark * 1.3, 0, 1)
            h, w = dark.shape
            h, w = min(h, hgt - y), min(w, wid - x)
            layer[y:y + h, x:x + w] = dark[:h, :w]
        elif kind == "disc":
            r = int(rng.integers(3, 13))
            cv2.circle(layer, (x, y), r, 1.0, -1, cv2.LINE_AA)
        elif kind == "line":
            L = int(rng.integers(15, 300))
            t = int(rng.integers(1, 4))
            if rng.random() < 0.6:
                cv2.line(layer, (x, y), (min(wid - 1, x + L), y), 1.0, t, cv2.LINE_AA)
            else:
                cv2.line(layer, (x, y), (x, min(hgt - 1, y + L // 3)), 1.0, t, cv2.LINE_AA)
        elif kind == "box":
            cv2.rectangle(layer, (x, y), (min(wid - 1, x + int(rng.integers(20, 200))), min(hgt - 1, y + int(rng.integers(15, 60)))), 1.0, int(rng.integers(1, 3)))
        else:
            word = gen.WORDS[rng.integers(len(gen.WORDS))]
            word = word.upper() if rng.random() < 0.6 else word
            size = int(rng.integers(10, 26))
            cw, ch = min(wid - x, size * len(word)), min(hgt - y, int(size * 1.5))
            img = Image.new("L", (max(1, cw), max(1, ch)), 0)
            ImageDraw.Draw(img).text((0, 0), word, font=ImageFont.truetype(PRINT_FONTS[rng.integers(len(PRINT_FONTS))], size), fill=255)
            layer[y:y + ch, x:x + cw] = np.asarray(img, np.float32)[:ch, :cw] / 255.0
        ink = colour / 255.0
        bx, by, bw, bh = cv2.boundingRect((layer > 0).astype(np.uint8))
        if bw == 0 or bh == 0:
            continue
        x0, y0, x1, y1 = max(0, bx - 3), max(0, by - 3), min(wid, bx + bw + 3), min(hgt, by + bh + 3)
        part = layer[y0:y1, x0:x1]
        crop[y0:y1, x0:x1] = np.clip(crop[y0:y1, x0:x1].astype(np.float32) * (1.0 - part[..., None] * (1.0 - ink)), 0, 255).astype(np.uint8)
        dx, dy = int(rng.integers(-2, 3)), int(rng.integers(-2, 3))
        moved = cv2.warpAffine(part, np.float32([[1, 0, dx], [0, 1, dy]]), (x1 - x0, y1 - y0))
        ref[y0:y1, x0:x1] = np.clip(ref[y0:y1, x0:x1].astype(np.float32) * (1.0 - moved[..., None] * (1.0 - ink)), 0, 255).astype(np.uint8)
    return crop, ref


def streaks(crop, rng):
    """1-3 scanner streaks: faint lines down the whole window, 1-2 px wide, grey or slightly coloured (real scans
    have them, often across print; they are not writing)."""
    crop = crop.astype(np.float32)
    for _ in range(int(rng.integers(1, 4))):
        x = int(rng.integers(0, crop.shape[1] - 2))
        w = int(rng.integers(1, 3))
        depth = rng.uniform(5, 45) / 255.0
        tint = 1.0 - depth * np.clip(1.0 + rng.normal(0, 0.15, 3), 0.6, 1.4)
        start = 0 if rng.random() < 0.8 else int(rng.integers(0, crop.shape[0] // 2))
        crop[start:, x:x + w] *= tint.astype(np.float32)
    return np.clip(crop, 0, 255).astype(np.uint8)


def margin_artefacts(crop, rng):
    """v6: what a scan can show at the window's edges and is not writing: a dark scanner border or the scanner lid
    beyond the paper's edge (a band along a whole edge, slightly slanted, soft or ragged), a punch hole (cut by the
    edge or not), a paper edge shadow (a grey band with a dark line). 1-2 edges. Returns (crop, mask of the pixels
    changed)."""
    out = crop.astype(np.float32)
    h, w = out.shape[:2]
    changed = np.zeros((h, w), bool)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for side in rng.choice(4, size=int(rng.integers(1, 3)), replace=False, p=[0.4, 0.15, 0.2, 0.25]):  # right, left, top, bottom
        along = yy if side in (0, 1) else xx
        size_along = h if side in (0, 1) else w
        if side == 0:  # distance from the chosen edge
            dist = (w - 1) - xx
        elif side == 1:
            dist = xx.copy()
        elif side == 2:
            dist = yy.copy()
        else:
            dist = (h - 1) - yy
        kind = rng.choice(["band", "lid", "hole", "shadow"], p=[0.35, 0.2, 0.25, 0.2])
        if kind in ("band", "lid", "shadow"):
            width = rng.uniform(3, 45)
            slope = rng.uniform(-4, 4) / max(1, size_along)
            edge = width + slope * (along - size_along / 2)
            if kind == "lid":  # ragged paper edge
                edge = edge + np.interp(along, np.linspace(0, size_along, 12), rng.normal(0, 1.5, 12))
            inside = np.clip((edge - dist) / rng.uniform(0.6, 3.0), 0, 1)  # 1 in the band, soft border
            if kind == "band":
                factor = 1.0 - inside * rng.uniform(0.35, 0.9)
                out *= factor[..., None]
            elif kind == "lid":
                value = rng.uniform(0, 70)
                out = out * (1 - inside[..., None]) + value * inside[..., None]
            else:
                grey = rng.uniform(150, 215) / 255.0
                out *= (1.0 - inside * (1.0 - grey))[..., None]
                line = np.clip(1.0 - np.abs(dist - edge) / rng.uniform(0.7, 2.0), 0, 1)
                out *= (1.0 - line * rng.uniform(0.4, 0.8))[..., None]
                inside = np.maximum(inside, line)
            changed |= inside > 0.05
        else:
            r = rng.uniform(9, 22)
            off = rng.uniform(-r * 0.6, 30)  # the centre's distance from the edge (negative: cut by it)
            pos = rng.uniform(r, size_along - r)
            if side == 0:
                cx, cy = w - 1 - off, pos
            elif side == 1:
                cx, cy = off, pos
            elif side == 2:
                cx, cy = pos, off
            else:
                cx, cy = pos, h - 1 - off
            d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
            disc = np.clip(r - d + 0.5, 0, 1)
            value = rng.uniform(15, 90) if rng.random() < 0.8 else rng.uniform(200, 250)
            ring = np.clip(1.0 - np.abs(d - r) / 1.5, 0, 1) * rng.uniform(0.2, 0.6)
            out = out * (1 - disc[..., None]) + value * disc[..., None]
            out *= (1.0 - ring * (1 - disc))[..., None]
            changed |= (disc > 0.05) | (ring > 0.05)
    return np.clip(out, 0, 255).astype(np.uint8), changed


def jpeg_again(crop, rng):
    """v6: the scan saved again by another encoder: standard tables, quality 45-95, 4:2:0 or 4:4:4."""
    import cv2

    params = [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(45, 96))]
    if rng.random() < 0.6:
        params += [cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420]
    ok, buf = cv2.imencode(".jpg", crop, params)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR) if ok else crop


def resampled(crop, rng):
    """v6: a scan of another resolution brought to the template's: down by 0.6-0.95 and up again, or up x2 and down."""
    import cv2

    h, w = crop.shape[:2]
    if rng.random() < 0.8:
        s = rng.uniform(0.6, 0.95)
        small = cv2.resize(crop, (max(2, int(round(w * s))), max(2, int(round(h * s)))), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR if rng.random() < 0.5 else cv2.INTER_CUBIC)
    big = cv2.resize(crop, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
    return cv2.resize(big, (w, h), interpolation=cv2.INTER_LINEAR)


V6 = os.environ.get("CORRECTION_V6", "") == "1"
V7 = os.environ.get("CORRECTION_V7", "") == "1"


def shift_print(sheet, rng):
    """v7: the black print offset against the red labels and the template's picture (a printer feeding the sheet a
    little off): the dark, unsaturated ink of the print boxes moved by a few pixels, all boxes together or each row on
    its own; the red labels stay. Done on the scan's region before any mark is drawn; the sheet's crop and printed
    words are made again from it."""
    import cv2

    import synth_marks as gen
    import sheets as q
    from src.generic import printed_check as pc

    region = sheet.region.astype(np.float32)
    hgt, wid = region.shape[:2]
    b, g, r = region[..., 0], region[..., 1], region[..., 2]
    hi = np.maximum(np.maximum(b, g), r)
    red = (r - np.maximum(g, b)) > pc.RED_EXCESS
    paper = np.median(region[hi >= np.percentile(hi, 60)], axis=0)
    sx, sy = sheet.scale()
    together = rng.random() < 0.6
    gdx, gdy = rng.uniform(-10, 10), rng.uniform(-14, 14)
    out = region.copy()
    for rect in q.BOXES.values():
        x, y, w, h = q.rel(rect)
        pts = sheet.to_region([[x - 4, y - 4], [x + w + 4, y + h + 4]])
        x0, y0 = int(max(0, pts[0, 0])), int(max(0, pts[0, 1]))
        x1, y1 = int(min(wid, pts[1, 0])), int(min(hgt, pts[1, 1]))
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        part = region[y0:y1, x0:x1]
        dark = ((hi[y0:y1, x0:x1] < 170) & ~red[y0:y1, x0:x1]).astype(np.uint8)
        if not dark.any():
            continue
        mask = cv2.dilate(dark, np.ones((5, 5), np.uint8)) > 0
        layer = np.where(mask[..., None], np.clip(part / np.maximum(paper, 1), 0, 1), 1.0).astype(np.float32)
        dx, dy = (gdx, gdy) if together else (rng.uniform(-8, 8), rng.uniform(-10, 10))
        moved = cv2.warpAffine(layer, np.float32([[1, 0, dx * sx], [0, 1, dy * sy]]), (x1 - x0, y1 - y0),
                               flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(1.0, 1.0, 1.0))
        base = np.where(mask[..., None], paper[None, None, :], out[y0:y1, x0:x1])
        out[y0:y1, x0:x1] = base * moved
    sheet.region = np.clip(out, 0, 255).astype(np.uint8)
    sheet.single = sheet.region
    sheet.crop_single = pc.page_crop(sheet.region, sheet.m_region, q.WINDOW)
    sheet.words = gen.print_words(sheet.crop_single)


def fresh_clean_names():
    """v7: the fresh set's sheets WP-M labelled clean (N-nothing), JPG batches only (their JPEG tables are copied)."""
    import csv

    import sheets as q

    out = []
    for path in q.FRESH_LABELS:
        for r in csv.DictReader(open(path, newline="", encoding="utf-8-sig")):
            if r["label"].strip() == "N-nothing" and r["file"].lower().endswith(".jpg") and q.matrix(r["batch"], r["file"]) is not None:
                out.append(r["file"])
    return sorted(set(out))


def sample_inputs(crop, rng, barcodes_visible=None, ref=None):
    """The model's input for one crop with the training's variations: which areas are not looked at (the barcodes
    or not), the template picture shifted a few pixels, the print boxes' edges moved, sometimes no picture."""
    import cv2

    from src.generic import correction_marks as cm
    import sheets as q

    assert cm.FINDER_SCALE == S, "CORRECTION_SCALE must be the draft module's FINDER_SCALE"
    ref = q.check_reference() if ref is None else ref
    if barcodes_visible is None:
        barcodes_visible = rng.random() < (0.7 if V7 else 0.5)  # round 3: the module sees the barcodes (ZONES_SEEN)
    ignore = (q.always_ignored() if not V7 else []) if barcodes_visible else list(q.IGNORE_RECTS)
    dx, dy = int(rng.integers(-4, 5)), int(rng.integers(-4, 5))
    if dx or dy:
        ref = cv2.warpAffine(ref, np.float32([[1, 0, dx], [0, 1, dy]]), (ref.shape[1], ref.shape[0]), borderMode=cv2.BORDER_REPLICATE)
    boxes = []
    for r in q.VALUE_RECTS:
        g = rng.uniform(-3, 10, 4) if rng.random() < 0.5 else np.zeros(4)
        boxes.append([r[0] - g[0], r[1] - g[1], r[2] + g[0] + g[2], r[3] + g[1] + g[3]])
    prepared = cm.prepare(None if rng.random() < 0.03 else ref, crop.shape[:2], boxes)
    x, _ink = cm.model_input(crop, ignore, prepared)
    return x[0], ignore  # H x W x 4 uint8


def cell_labels(label, ignore, shape4):
    """Per finder cell (CELL x CELL pixels of its input, FINDER_SCALE x that of the crop): 1 (2+ visible drawn
    pixels), 0 (none), 255 (one, or not looked at)."""
    from src.generic import correction_marks as cmd
    from src.generic.correction_marks import _box

    blk = cmd.CELL * cmd.FINDER_SCALE
    hgt, wid = shape4
    pad = np.zeros((hgt * blk, wid * blk), np.uint8)
    h, w = min(label.shape[0], hgt * blk), min(label.shape[1], wid * blk)
    pad[:h, :w] = label[:h, :w]
    counts = pad.reshape(hgt, blk, wid, blk).sum(axis=(1, 3))
    out = np.where(counts >= 2, 1, np.where(counts == 0, 0, 255)).astype(np.uint8)
    for rect in ignore:
        x0, y0, x1, y1 = _box(rect, label.shape)
        out[y0 // blk:-(-y1 // blk), x0 // blk:-(-x1 // blk)] = 255
    return out


class Stream(IterableDataset):
    def __init__(self, names, seed, fonts="train", donors="train", hard=None):
        self.names, self.seed, self.fonts, self.donors = names, seed, fonts, donors
        self.hard = hard or {}  # sheet -> marks on print a model took for writing (hard negatives)

    def __iter__(self):
        import cv2

        cv2.setNumThreads(1)
        import synth_marks as gen
        import sheets as q

        info = torch.utils.data.get_worker_info()
        wid = info.id if info else 0
        rng = np.random.default_rng(self.seed + 1000 * wid)
        donors = gen.Donors(self.donors)
        fonts = gen.FONTS[self.fonts]
        hard_names = sorted(self.hard)
        while True:
            q.wait_quiet()
            if hard_names and rng.random() < 0.3:
                name = hard_names[rng.integers(len(hard_names))]
            else:
                name = self.names[rng.integers(len(self.names))]
            try:
                sheet = gen.Sheet(q.batch_of(name), name)
                if V7 and rng.random() < 0.25:
                    shift_print(sheet, rng)
            except Exception:  # noqa: BLE001
                continue
            for _ in range(3):
                r = rng.random()
                if r < 0.08:
                    crop, label = sheet.crop_single, np.zeros(sheet.crop_single.shape[:2], bool)
                else:
                    n = 0 if r < 0.2 else int(rng.choice([1, 1, 2, 2, 3, 4]))
                    dots = int(rng.integers(1, 4)) if rng.random() < 0.2 else 0
                    crop, _clean, label, _d = gen.make(sheet, rng, donors, fonts, n, n_dots=dots)
                if rng.random() < (0.45 if V6 else 0.35):
                    crop = streaks(crop, rng)
                if rng.random() < 0.08:  # a little blur / sharpening variety of scanners
                    crop = cv2.GaussianBlur(crop, (0, 0), rng.uniform(0.4, 0.7))
                ref = None
                if rng.random() < 0.4:
                    crop, ref = fixed_print_items(crop, q.check_reference(), rng, donors)
                art = None
                if V6:
                    if rng.random() < 0.3:
                        crop, art = margin_artefacts(crop, rng)
                    if rng.random() < 0.3:
                        crop = jpeg_again(crop, rng)
                    if rng.random() < 0.3:
                        crop = resampled(crop, rng)
                x, ignore = sample_inputs(crop, rng, ref=ref)
                h4, w4 = x.shape[0] // 4, x.shape[1] // 4
                y = cell_labels(label, ignore, (h4, w4))
                blk = 4 * S
                if art is not None and label.any():  # drawn ink under an artefact: neither writing nor not
                    hid = np.zeros((h4 * blk, w4 * blk), bool)
                    both = art & label
                    hh_, ww_ = min(both.shape[0], h4 * blk), min(both.shape[1], w4 * blk)
                    hid[:hh_, :ww_] = both[:hh_, :ww_]
                    y[hid.reshape(h4, blk, w4, blk).any(axis=(1, 3))] = 255
                if art is not None and rng.random() < 0.7:  # look at the edges more often
                    ys, xs = np.nonzero(art[::8, ::8])
                    if len(xs):
                        i = int(rng.integers(len(xs)))
                        label_corner = (xs[i] * 8 / S - PATCH / 2 + rng.uniform(-40, 40) / S, ys[i] * 8 / S - PATCH / 2 + rng.uniform(-40, 40) / S)
                    else:
                        label_corner = None
                else:
                    label_corner = None
                # patch corners (in the finder's input pixels): around the marks, and anywhere
                corners = []
                if label.any():
                    n_, lab, st, _c = cv2.connectedComponentsWithStats(label.astype(np.uint8), 8)
                    for i in rng.permutation(np.arange(1, n_))[:3]:
                        bx, by, bw, bh = st[i, :4]
                        cx = (bx + bw / 2 + rng.uniform(-60, 60)) / S
                        cy = (by + bh / 2 + rng.uniform(-60, 60)) / S
                        corners.append((cx - PATCH / 2, cy - PATCH / 2))
                for hx, hy, hw, hh, _dark in [self.hard[name][i] for i in rng.permutation(len(self.hard.get(name, [])))[:2]]:
                    corners.append(((hx + hw / 2 + rng.uniform(-50, 50)) / S - PATCH / 2, (hy + hh / 2 + rng.uniform(-50, 50)) / S - PATCH / 2))
                if rng.random() < 0.2:  # a corner of the window
                    corners.append((float(rng.choice([0, x.shape[1]])), float(rng.choice([0, x.shape[0]]))))
                if label_corner is not None:
                    corners.append(label_corner)
                for _k in range(2):
                    corners.append((rng.uniform(-40, x.shape[1] - PATCH + 40), rng.uniform(-40, x.shape[0] - PATCH + 40)))
                for cx, cy in corners:
                    px = int(np.clip(round(cx / 4) * 4, 0, x.shape[1] - PATCH))
                    py = int(np.clip(round(cy / 4) * 4, 0, x.shape[0] - PATCH))
                    xp = x[py:py + PATCH, px:px + PATCH]
                    yp = y[py // 4:(py + PATCH) // 4, px // 4:(px + PATCH) // 4].copy()
                    # the patch's own edges have less context than inference has, unless they are the window's
                    # edges (beyond them inference sees paper too)
                    if py > 0:
                        yp[:BORDER] = 255
                    if py + PATCH < x.shape[0]:
                        yp[-BORDER:] = 255
                    if px > 0:
                        yp[:, :BORDER] = 255
                    if px + PATCH < x.shape[1]:
                        yp[:, -BORDER:] = 255
                    if xp.shape[0] != PATCH or xp.shape[1] != PATCH:
                        continue
                    yield torch.from_numpy(np.ascontiguousarray(xp)), torch.from_numpy(yp)


def main():
    import sheets as q
    from net import Net, export

    out = sys.argv[1]
    steps = int(sys.argv[2]) if len(sys.argv) > 2 else 12000
    cfg = json.loads(os.environ.get("CORRECTION_NET", '{"c": 32, "half": 24, "fine": true}'))
    torch.manual_seed(SEED)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = Net(**cfg).to(dev)
    if os.environ.get("CORRECTION_INIT"):  # go on from an earlier model
        model.load_state_dict(torch.load(q.WORK / os.environ["CORRECTION_INIT"], map_location=dev))
    names = train_names()
    if os.environ.get("CORRECTION_SUSPECT"):  # sheets a model found writing on off the print: left out (likely real marks)
        suspect = set(json.loads((q.WORK / "data" / os.environ["CORRECTION_SUSPECT"]).read_text(encoding="utf-8")))
        names = [n for n in names if n not in suspect]
        print(f"training pool: {len(names)} sheets ({len(suspect)} suspect left out)", flush=True)
    if V7:  # the fresh set's clean sheets join the pool, as often as the old batches' together (by repetition)
        fresh = fresh_clean_names()
        names = names + fresh * max(1, len(names) // max(1, 2 * len(fresh)))
        print(f"training pool with {len(fresh)} fresh clean sheets: {len(names)} entries", flush=True)
    hard = json.loads((q.WORK / "data" / os.environ["CORRECTION_HARD"]).read_text(encoding="utf-8")) if os.environ.get("CORRECTION_HARD") else {}
    hard = {k: v for k, v in hard.items() if k in set(names)}
    workers = int(os.environ.get("CORRECTION_WORKERS", "6"))
    loader = DataLoader(Stream(names, SEED, hard=hard), batch_size=32, num_workers=workers, persistent_workers=True, prefetch_factor=4)
    opt = torch.optim.AdamW(model.parameters(), lr=float(os.environ.get("CORRECTION_LR", "3e-3")), weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 300) * 0.5 * (1 + math.cos(math.pi * min(1.0, s / steps))))
    pos_weight = torch.tensor(float(os.environ.get("CORRECTION_POSW", "2.0")), device=dev)
    started = time.perf_counter()
    model.train()
    seen = 0
    run_loss = 0.0
    log = open(q.WORK / f"train_{out}.log", "a", encoding="utf-8")
    for step, (xb, yb) in enumerate(loader):
        if step >= steps:
            break
        if step % 20 == 0 and q.heavy_notice():  # another engineer times: pause cleanly (workers block when full)
            torch.save(model.state_dict(), q.WORK / f"model_{out}.pt")
            log.write(f"step {step}: paused for HEAVY.soon / HEAVY.lock" + chr(10)); log.flush()
            waited = q.wait_quiet()
            log.write(f"step {step}: resumed after {waited:.0f} s" + chr(10)); log.flush()
        xb = xb.to(dev).permute(0, 3, 1, 2).float()
        yb = yb.to(dev)
        logit = model(xb)[:, 0]
        valid = yb != 255
        target = (yb == 1).float()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(logit[valid], target[valid], pos_weight=pos_weight)
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()
        seen += xb.shape[0]
        run_loss = 0.98 * run_loss + 0.02 * float(loss) if step else float(loss)
        if step % 200 == 0:
            msg = f"step {step} loss {run_loss:.4f} lr {sched.get_last_lr()[0]:.5f} {seen / (time.perf_counter() - started):.0f} patches/s"
            print(msg, flush=True)
            log.write(msg + "\n"); log.flush()
        if step and step % 3000 == 0:
            torch.save(model.state_dict(), q.WORK / f"model_{out}.pt")
    torch.save(model.state_dict(), q.WORK / f"model_{out}.pt")
    m2 = Net(**cfg)
    m2.load_state_dict(torch.load(q.WORK / f"model_{out}.pt", map_location="cpu"))
    export(m2, q.WORK / f"model_{out}.onnx")
    msg = f"done {steps} steps in {time.perf_counter() - started:.0f} s -> model_{out}.onnx"
    print(msg)
    log.write(msg + "\n")


if __name__ == "__main__":
    main()
