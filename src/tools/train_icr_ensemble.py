"""Train the second digits model (``icr_digits_b.onnx``) and the class reader (``icr_class.onnx``).

Reproducible end to end (needs a CUDA-capable torch with onnx; the app's own
environment does not need them)::

    python -m src.tools.train_icr_ensemble fonts                  # once: OFL handwriting fonts
    python -m src.tools.train_icr_ensemble digits --out src/generic/models
    python -m src.tools.train_icr_ensemble class  --out src/generic/models

* ``digits``: the "Slim-PF" network of ``train_icr`` on the EMNIST/MNIST train
  splits plus handwriting-font digits and procedural stroke digits
  (``train_icr_styles``), every glyph rendered into a synthetic comb and cut out
  by the production segmenter, as for ``icr_digits.onnx``.
* ``class``: whole-box tokens for classes 1-12 (4, 04, 4th, IV, iv, barred
  Roman numerals, 4A, 4-B ...) drawn into one printed box and cut out by
  ``icr.segment_comb`` + ``icr.cell_ink``, normalised by ``icr.token_image``.

Fonts: Google Fonts handwriting families under the SIL Open Font Licence,
downloaded into the ICR cache; they are only rendered for training and are not
part of the app. No real answer sheet is used. See src/generic/models/MODELS.md.
"""

from __future__ import annotations

import argparse
import math
import multiprocessing as mp
import re
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.generic import icr  # noqa: E402
from src.tools import train_icr as T  # noqa: E402
from src.tools import train_icr_styles as styles  # noqa: E402

FONT_FAMILIES = (
    "Kalam|Caveat|Indie Flower|Patrick Hand|Shadows Into Light|Gochi Hand|Architects Daughter|Handlee|Coming Soon|"
    "Covered By Your Grace|Gaegu|Nanum Pen Script|Reenie Beanie|Rock Salt|Schoolbell|Short Stack|Sue Ellen Francisco|"
    "Swanky and Moo Moo|Waiting for the Sunrise|Zeyada|Homemade Apple|Just Another Hand|Kristi|La Belle Aurore|"
    "Loved by the King|Nothing You Could Do|Over the Rainbow|Permanent Marker|Rancho|Walter Turncoat|Neucha|"
    "Annie Use Your Telescope|Dawning of a New Day|Delius|Itim|Mali|Sriracha|Gamja Flower|Hi Melody|Poor Story|Yomogi|"
    "Klee One|Zen Kurenaido|Edu NSW ACT Foundation|Edu SA Beginner|Edu TAS Beginner|Edu VIC WA NT Beginner|"
    "Edu QLD Beginner|Playpen Sans|Shantell Sans|Caveat Brush|Comic Neue|Dekko|Amatic SC|Cedarville Cursive|Give You Glory|"
    "Gloria Hallelujah|Just Me Again Down Here|Kite One|Mansalva|Nanum Brush Script|Pangolin|Sedgwick Ave|"
    "Shadows Into Light Two|Grape Nuts|Oooh Baby|Nerko One|Fuzzy Bubbles|Patrick Hand SC|Delius Swash Caps|Long Cang|"
    "Liu Jian Mao Cao|Ma Shan Zheng|Zhi Mang Xing|Butterfly Kids|Sofadi One"
).split("|")


def font_dir(cache: Path) -> Path:
    return cache / "fonts"


def fetch_fonts(cache: Path) -> int:
    folder = font_dir(cache)
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    for family in FONT_FAMILIES:
        target = folder / (family.replace(" ", "_") + ".ttf")
        if target.is_file():
            count += 1
            continue
        url = "https://fonts.googleapis.com/css2?family=" + family.replace(" ", "+")
        try:
            css = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/4.0"}), timeout=20).read().decode()
            ttf = re.search(r"url\((https://[^)]+\.ttf)\)", css)
            if ttf:
                target.write_bytes(urllib.request.urlopen(ttf.group(1), timeout=30).read())
                count += 1
        except Exception as exc:  # a family that cannot be fetched is skipped
            print(f"font {family}: {str(exc)[:80]}", flush=True)
    return count


# ---------------------------------------------------------------------------
# Class tokens
# ---------------------------------------------------------------------------

ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X", 11: "XI", 12: "XII"}
SUFFIX = {1: "st", 2: "nd", 3: "rd"}
LETTER_LABEL = {ch: 10 + i for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}
LETTER_LABEL.update({ch: 36 + i for i, ch in enumerate("abcdefghijklmnopqrstuvwxyz")})


class Sources:
    """Glyph pools: EMNIST/MNIST by label, font glyphs, procedural digits."""

    def __init__(self, cache: Path) -> None:
        arrays = T.load_arrays(cache)
        ex, ey = np.asarray(arrays["emnist_train_x"]), np.asarray(arrays["emnist_train_y"]).astype(np.int64)
        mx, my = np.asarray(arrays["mnist_train_x"]), np.asarray(arrays["mnist_train_y"]).astype(np.int64)
        self.by_label = {}
        for lab in list(range(10)) + list(LETTER_LABEL.values()):
            pool = [ex[np.flatnonzero(ey == lab)]]
            if lab < 10:
                pool.append(mx[my == lab])
            self.by_label[lab] = np.concatenate(pool)
        self.fonts = styles.FontGlyphs(font_dir(cache), digits="0123456789IVXivxthsndrABCDEF-")

    def char(self, ch: str, rng: np.random.Generator) -> Optional[np.ndarray]:
        r = rng.random()
        if ch == "-":
            w = int(rng.integers(8, 16))
            img = np.zeros((6, w + 4), np.float32)
            cv2.line(img, (2, 3), (w + 1, 3 + int(rng.integers(-1, 2))), 1.0, int(rng.integers(1, 3)))
            return img
        if ch.isdigit():
            if r < 0.55:
                pool = self.by_label[int(ch)]
                g = pool[int(rng.integers(len(pool)))]
            elif r < 0.8:
                g = self.fonts.glyph(ch, rng)
            else:
                g = styles.procedural_glyph(ch, rng)
        else:
            if ch in "IVXivx" and r < 0.35:
                return None  # drawn by roman_strokes instead
            if r < 0.6 and ch in LETTER_LABEL and len(self.by_label[LETTER_LABEL[ch]]):
                pool = self.by_label[LETTER_LABEL[ch]]
                g = pool[int(rng.integers(len(pool)))]
            else:
                g = self.fonts.glyph(ch, rng)
        if g is None:
            return None
        return T._glyph_content(np.asarray(g))


def roman_strokes(numeral: str, rng: np.random.Generator, serif: bool) -> np.ndarray:
    """A Roman numeral drawn as strokes; with serif bars above and below (the "III" of a printed form)."""
    h = 40
    unit = {"I": 10, "V": 22, "X": 22}
    lower = rng.random() < 0.25
    widths = [unit[c] for c in numeral]
    gap = int(rng.integers(2, 7))
    W = sum(widths) + gap * (len(widths) - 1) + 16
    img = np.zeros((h + 16, W), np.float32)
    x = 8
    top, bot = 8, 8 + h
    th = int(rng.integers(2, 5))
    for c, w in zip(numeral, widths):
        def j() -> float:
            return rng.uniform(-1.5, 1.5)
        t = top + (h * 0.35 if lower else 0)
        if c == "I":
            cx = x + w / 2
            cv2.line(img, (int(cx + j()), int(t)), (int(cx + j()), bot), 1.0, th, cv2.LINE_AA)
            if lower:
                cv2.circle(img, (int(cx), int(t - 6)), max(1, th - 1), 1.0, -1)
        elif c == "V":
            cv2.line(img, (int(x + j()), int(t)), (int(x + w / 2 + j()), bot), 1.0, th, cv2.LINE_AA)
            cv2.line(img, (int(x + w / 2 + j()), bot), (int(x + w + j()), int(t)), 1.0, th, cv2.LINE_AA)
        else:
            cv2.line(img, (int(x + j()), int(t)), (int(x + w + j()), bot), 1.0, th, cv2.LINE_AA)
            cv2.line(img, (int(x + w + j()), int(t)), (int(x + j()), bot), 1.0, th, cv2.LINE_AA)
        x += w + gap
    if serif:
        y0 = top - int(rng.integers(0, 3))
        y1 = bot + int(rng.integers(0, 3))
        x0, x1 = 4 + int(rng.integers(0, 4)), W - 4 - int(rng.integers(0, 4))
        cv2.line(img, (x0, y0), (x1, y0 + int(rng.integers(-1, 2))), 1.0, th, cv2.LINE_AA)
        cv2.line(img, (x0, y1), (x1, y1 + int(rng.integers(-1, 2))), 1.0, th, cv2.LINE_AA)
    gh, gw = img.shape
    grid = rng.normal(0, 1, (2, 3, 4)).astype(np.float32)
    dx = cv2.resize(grid[0], (gw, gh), interpolation=cv2.INTER_CUBIC) * rng.uniform(0.5, 2.0)
    dy = cv2.resize(grid[1], (gw, gh), interpolation=cv2.INTER_CUBIC) * rng.uniform(0.5, 2.0)
    gx, gy = np.meshgrid(np.arange(gw, dtype=np.float32), np.arange(gh, dtype=np.float32))
    img = cv2.remap(img, gx + dx, gy + dy, cv2.INTER_LINEAR, borderValue=0)
    shear = rng.uniform(-0.25, 0.2)
    img = cv2.warpAffine(img, np.array([[1, shear, -shear * gh / 2], [0, 1, 0]], np.float32), (gw, gh), borderValue=0)
    return T._glyph_content((np.clip(img, 0, 1) * 255).astype(np.uint8))


def compose(parts: Sequence[Tuple[np.ndarray, float, float]], rng: np.random.Generator) -> np.ndarray:
    """Lay out (char image, relative height, raise) side by side; float 0..1 ink."""
    base = 40.0
    imgs = []
    for img, rel, lift in parts:
        h, w = img.shape
        s = base * rel / max(1, h)
        imgs.append((cv2.resize(img, (max(1, int(round(w * s))), max(1, int(round(h * s)))), interpolation=cv2.INTER_AREA), lift))
    H = int(base * 1.6) + 10
    W = sum(im.shape[1] for im, _ in imgs) + 6 * len(imgs) + 10
    canvas = np.zeros((H, W), np.float32)
    x = 5
    baseline = H - 6
    for im, lift in imgs:
        h, w = im.shape
        y1 = int(baseline - lift * base) + int(rng.integers(-2, 3))
        y0 = max(0, y1 - h)
        rows = min(h, H - y0)
        canvas[y0:y0 + rows, x:x + w] = np.maximum(canvas[y0:y0 + rows, x:x + w], im[:rows])
        x += w + int(rng.integers(0, 7))
    return canvas


def class_token(value: int, rng: np.random.Generator, src: Sources) -> Optional[np.ndarray]:
    kind = rng.choice(["arabic", "zeros", "ordinal", "section", "roman", "roman_sfx"], p=[0.38, 0.06, 0.18, 0.08, 0.24, 0.06])
    parts: List[Tuple[np.ndarray, float, float]] = []

    def add(ch: str, rel: float = 1.0, lift: float = 0.0) -> bool:
        g = src.char(ch, rng)
        if g is None:
            return False
        parts.append((g, rel * rng.uniform(0.9, 1.1), lift))
        return True

    if kind in ("arabic", "zeros", "ordinal", "section"):
        text = str(value)
        if kind == "zeros":
            text = ("00" if rng.random() < 0.5 else "0") + text
        for ch in text:
            if not add(ch):
                return None
        if kind == "ordinal":
            sfx = SUFFIX.get(value if value < 4 else 0, "th") if rng.random() < 0.8 else "th"
            sup = rng.random() < 0.7
            for ch in sfx:
                if not add(ch, 0.5 if sup else 0.7, 0.55 if sup else 0.0):
                    return None
        if kind == "section":
            if rng.random() < 0.4:
                add("-", 0.3, 0.35)
            if not add("ABCDEF"[int(rng.integers(0, 6))], 0.85):
                return None
    else:
        numeral = ROMAN[value]
        if rng.random() < 0.45:
            parts.append((roman_strokes(numeral, rng, serif=rng.random() < 0.5), 1.0, 0.0))
        else:
            lowercase = rng.random() < 0.3
            for ch in numeral:
                if not add(ch.lower() if lowercase else ch):
                    parts.append((roman_strokes(ch, rng, serif=False), 1.0, 0.0))
        if kind == "roman_sfx":
            for ch in "th":
                if not add(ch, 0.5, 0.55):
                    return None
    return compose(parts, rng) if parts else None


def render_box(token: np.ndarray, rng: np.random.Generator):
    """The token in one printed (plain or shaded) box, 'scanned' as train_icr.render_strip does."""
    up = 2.0
    box_h = rng.uniform(26, 64)
    box_w = box_h * rng.uniform(0.9, 1.6)
    margin = 0.7 * box_h
    W, H = int(math.ceil((2 * margin + box_w) * up)), int(math.ceil((2 * margin + box_h) * up))
    paper = rng.uniform(200, 255)
    canvas = np.full((H, W), paper, np.float32)
    line_gray = rng.uniform(0, 95) if rng.random() < 0.5 else rng.uniform(110, min(225.0, paper - 25))
    thick = max(1, int(round(rng.choice([1, 1, 2, 2, 3]) * box_h / 40.0 * up)))
    x0, y0 = margin * up, margin * up
    x1, y1 = x0 + box_w * up, y0 + box_h * up
    if rng.random() > 0.05:
        cv2.rectangle(canvas, (int(x0), int(y0)), (int(x1), int(y1)), float(line_gray), thick)
    if rng.random() < 0.25:
        canvas[int(y0) + thick:int(y1) - thick, int(x0) + thick:int(x1) - thick] -= rng.uniform(8, 25)
    ink = rng.uniform(0, 110) if rng.random() < 0.6 else rng.uniform(60, min(150.0, paper - 60))
    th, tw = token.shape
    s = min(rng.uniform(0.55, 0.95) * box_h * up / th, rng.uniform(0.75, 1.05) * box_w * up / tw)
    alpha = T._warp_glyph(token, th * s, rng, 0.6, min_stroke=box_h * up * rng.uniform(0.04, 0.11))
    cx = (x0 + x1) / 2 + rng.uniform(-0.1, 0.1) * box_w * up
    cy = (y0 + y1) / 2 + rng.uniform(-0.1, 0.1) * box_h * up
    T._paste(canvas, alpha, cx, cy, ink)
    small = cv2.resize(canvas, (int(round(W / up)), int(round(H / up))), interpolation=cv2.INTER_AREA)
    out = T._degrade(small, rng, 1.0)
    sx, sy = small.shape[1] / (W / up), small.shape[0] / (H / up)
    jx, jy = rng.uniform(-0.08, 0.08) * box_w, rng.uniform(-0.08, 0.08) * box_h
    return out, ((margin + jx) * sx, (margin + jy) * sy, (margin + jx + box_w) * sx, (margin + jy + box_h) * sy)


def class_sample(value: int, rng: np.random.Generator, src: Sources) -> Optional[np.ndarray]:
    token = class_token(value, rng, src)
    if token is None or token.size == 0:
        return None
    gray, nominal = render_box(np.clip(token, 0, 1).astype(np.float32), rng)
    layout = icr.segment_comb(gray, 1, nominal)
    soft, _ratio = icr.cell_ink(gray, layout, layout.cells[0])
    return None if soft is None else icr.token_image(soft)


_SOURCES: Optional[Sources] = None


def _class_worker(args):
    seed, count, cache = args
    global _SOURCES
    cv2.setNumThreads(1)
    if _SOURCES is None:
        _SOURCES = Sources(Path(cache))
    rng = np.random.default_rng(seed)
    xs, ys = [], []
    while len(xs) < count:
        value = int(rng.integers(1, 13))
        img = class_sample(value, rng, _SOURCES)
        if img is not None:
            xs.append(img)
            ys.append(value - 1)
    return np.stack(xs), np.array(ys, np.int64)


# ---------------------------------------------------------------------------
# Networks and training
# ---------------------------------------------------------------------------


def build_class_net(nc: int = 12):
    import torch
    import torch.nn as nn

    def block(i, o):
        return [nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True)]

    class ClassNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.f = nn.Sequential(*block(1, 32), nn.MaxPool2d(2), *block(32, 48), *block(48, 48), nn.MaxPool2d(2),
                                   *block(48, 64), nn.MaxPool2d(2), *block(64, 96), nn.MaxPool2d(2))
            self.fc1 = nn.Linear(96 * 2 * 4, 128)
            self.drop = nn.Dropout(0.3)
            self.fc2 = nn.Linear(128, nc)

        def forward(self, x):
            x = torch.flatten(self.f(x), 1)
            return self.fc2(self.drop(torch.relu(self.fc1(x))))

    return ClassNet()


def _fit(net, batches, epochs: int, steps: int, smoothing: float, log):
    """Train ``net`` on ``batches(epoch) -> (X uint8 N x H x W, Y)``, the next epoch rendered in the background."""
    import torch
    import torch.nn.functional as F

    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=5e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-3, total_steps=epochs * steps + 200, pct_start=0.15)
    device = next(net.parameters()).device
    data = batches(0)
    for ep in range(epochs):
        holder = {}
        thread = None
        if ep + 1 < epochs:
            thread = threading.Thread(target=lambda e=ep + 1: holder.update(d=batches(e)))
            thread.start()
        X, Y = data
        xt, yt = torch.from_numpy(X).float().div_(255).unsqueeze(1), torch.from_numpy(Y)
        perm = torch.randperm(len(xt))
        net.train()
        total = 0.0
        for k in range(0, len(perm) - 511, 512):
            idx = perm[k:k + 512]
            loss = F.cross_entropy(net(xt[idx].to(device)), yt[idx].to(device), label_smoothing=smoothing)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if sched.last_epoch < sched.total_steps - 1:
                sched.step()
            total += loss.item()
        log(ep, total / max(1, len(perm) // 512))
        if thread is not None:
            thread.join()
            data = holder["d"]


def _export(net, shape, path: Path) -> None:
    import torch

    net.eval().cpu()
    torch.onnx.export(net, torch.zeros(1, 1, *shape), str(path), input_names=["input"], output_names=["logits"],
                      dynamic_axes={"input": {0: "n"}, "logits": {0: "n"}}, opset_version=13, dynamo=False)
    print("saved", path, flush=True)


def train_digits(args) -> None:
    import torch

    cache = Path(args.cache)
    arrays = T.load_arrays(cache)
    xr, yr = T.build_split(arrays, "digits", "train")
    xs, ys, _info = styles.build(8000, 8000, font_dir(cache), seed=args.seed)
    X = np.concatenate([np.asarray(xr), xs]).astype(np.uint8)
    Y = np.concatenate([np.asarray(yr), ys]).astype(np.int64)
    work = cache / "work" / "digits_b"
    work.mkdir(parents=True, exist_ok=True)
    store = {"x": str(work / "x.npy"), "y": str(work / "y.npy")}
    np.save(store["x"], X)
    np.save(store["y"], Y)
    weights = np.zeros(len(Y))
    for lo, hi, share in ((0, len(xr), 0.58), (len(xr), len(Y), 0.42)):
        weights[lo:hi] = T._class_sampling_weights(Y[lo:hi], 10, power=0.0) * share
    weights /= weights.sum()
    torch.manual_seed(args.seed)
    net = T.build_net(10).to("cuda" if torch.cuda.is_available() else "cpu")
    per_epoch = 420_000
    with mp.get_context("spawn").Pool(args.workers) as pool:
        _fit(net, lambda e: T.make_epoch(pool, store, per_epoch, weights, args.seed * 100 + e, args.workers),
             args.epochs or 16, math.ceil(per_epoch * 0.93 / 512), 0.02,
             lambda ep, loss: print(f"digits epoch {ep + 1} loss {loss:.4f}", flush=True))
    _export(net, (28, 28), Path(args.out) / "icr_digits_b.onnx")


def train_class(args) -> None:
    import torch

    torch.manual_seed(args.seed)
    net = build_class_net().to("cuda" if torch.cuda.is_available() else "cpu")
    per_epoch = 160_000
    with mp.get_context("spawn").Pool(args.workers) as pool:
        def batches(e):
            chunks = [(args.seed * 10_000 + e * 1000 + k, per_epoch // (args.workers * 4), str(args.cache)) for k in range(args.workers * 4)]
            parts = list(pool.imap_unordered(_class_worker, chunks))
            return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])

        _fit(net, batches, args.epochs or 14, math.ceil(per_epoch / 512), 0.02,
             lambda ep, loss: print(f"class epoch {ep + 1} loss {loss:.4f}", flush=True))
    _export(net, icr.TOKEN_SIZE, Path(args.out) / "icr_class.onnx")


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("what", choices=("fonts", "digits", "class"))
    parser.add_argument("--out", default=str(REPO / "src" / "generic" / "models"))
    parser.add_argument("--cache", default=str(T.default_cache()))
    parser.add_argument("--epochs", type=int, default=0)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--seed", type=int, default=11)
    args = parser.parse_args(argv)
    started = time.time()
    if args.what == "fonts":
        print(f"{fetch_fonts(Path(args.cache))} font families in {font_dir(Path(args.cache))}")
    elif args.what == "digits":
        train_digits(args)
    else:
        train_class(args)
    print(f"{time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    mp.freeze_support()
    main()
