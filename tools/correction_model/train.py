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

PATCH = 224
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


def sample_inputs(crop, rng, barcodes_visible=None, ref=None):
    """The model's input for one crop with the training's variations: which areas are not looked at (the barcodes
    or not), the template picture shifted a few pixels, the print boxes' edges moved, sometimes no picture."""
    import cv2

    import sheets as q
    from src.generic import correction_marks as cm

    ref = q.check_reference() if ref is None else ref
    if barcodes_visible is None:
        barcodes_visible = rng.random() < 0.5
    ignore = q.always_ignored() if barcodes_visible else list(q.IGNORE_RECTS)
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
    """Per 4 x 4 cell: 1 (2+ visible drawn pixels), 0 (none), 255 (one, or not looked at)."""
    from src.generic.correction_marks import CELL, _box

    hgt, wid = shape4
    pad = np.zeros((hgt * CELL, wid * CELL), np.uint8)
    pad[:label.shape[0], :label.shape[1]] = label
    counts = pad.reshape(hgt, CELL, wid, CELL).sum(axis=(1, 3))
    out = np.where(counts >= 2, 1, np.where(counts == 0, 0, 255)).astype(np.uint8)
    for rect in ignore:
        x0, y0, x1, y1 = _box(rect, label.shape)
        out[y0 // CELL:-(-y1 // CELL), x0 // CELL:-(-x1 // CELL)] = 255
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
                if rng.random() < 0.35:
                    crop = streaks(crop, rng)
                if rng.random() < 0.08:  # a little blur / sharpening variety of scanners
                    crop = cv2.GaussianBlur(crop, (0, 0), rng.uniform(0.4, 0.7))
                ref = None
                if rng.random() < 0.4:
                    crop, ref = fixed_print_items(crop, q.check_reference(), rng, donors)
                x, ignore = sample_inputs(crop, rng, ref=ref)
                h4, w4 = x.shape[0] // 4, x.shape[1] // 4
                y = cell_labels(label, ignore, (h4, w4))
                # patch corners: around the marks, and anywhere
                corners = []
                if label.any():
                    n_, lab, st, _c = cv2.connectedComponentsWithStats(label.astype(np.uint8), 8)
                    for i in rng.permutation(np.arange(1, n_))[:3]:
                        bx, by, bw, bh = st[i, :4]
                        cx = bx + bw / 2 + rng.uniform(-60, 60)
                        cy = by + bh / 2 + rng.uniform(-60, 60)
                        corners.append((cx - PATCH / 2, cy - PATCH / 2))
                for hx, hy, hw, hh, _dark in [self.hard[name][i] for i in rng.permutation(len(self.hard.get(name, [])))[:2]]:
                    corners.append((hx + hw / 2 - PATCH / 2 + rng.uniform(-50, 50), hy + hh / 2 - PATCH / 2 + rng.uniform(-50, 50)))
                if rng.random() < 0.2:  # a corner of the window
                    corners.append((float(rng.choice([0, x.shape[1]])), float(rng.choice([0, x.shape[0]]))))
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
