"""Train / export / evaluate the boxed-character ICR models used by ``src/generic/icr.py``.

Reproducible end to end::

    python -m src.tools.train_icr --model digits  --out src/generic/models
    python -m src.tools.train_icr --model letters --out src/generic/models
    python -m src.tools.train_icr --model alnum   --out src/generic/models
    python -m src.tools.train_icr --model digits  --control-mnist   # clean MNIST-only benchmark run

Requirements (training machine only, never the packaged app): torch (CUDA used
when available), numpy, opencv-python, onnx (for torch.onnx export), plus the
light CRATOR imports pulled in by ``src`` (rich, dotmap, screeninfo). The
shipped models were trained with torch 2.9.1+cu130 on an RTX 4060 (~12 min per
model, CPU-bound on rendering with 20 worker processes). The product itself
only needs OpenCV (cv2.dnn) to run the exported ``.onnx`` files.

Data (downloaded on first use into ``--cache``, default ``%TEMP%/crator_icr_cache``
or ``$CRATOR_ICR_CACHE`` -- never into the repository):

* MNIST, torchvision's S3 mirror (``ossci-datasets.s3.amazonaws.com/mnist``).
* EMNIST ByClass, byte-for-byte IDX mirror ``huggingface.co/datasets/Heliosoph/EMNIST``.

Training glyphs are produced by rendering each handwritten sample into a
synthetic printed comb (contiguous or separated boxes, black or coloured
borders, faint guide lines, neighbour characters, overshoot over the border,
stroke-width change, slant/rotation, elastic jitter, scale, blur, noise, JPEG,
zone misregistration) and running the PRODUCTION segmentation + normalisation
(``src.generic.icr.extract_glyphs``) on it, so the network sees exactly the
residues (border fragments, cut strokes) it will see at run time.

Export: ``torch.onnx.export(dynamo=False, opset_version=13)``, ``torch.flatten``,
``model.eval()`` -- the combination cv2.dnn loads reliably.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.generic import icr  # noqa: E402  (pure numpy/cv2; no torch)

MNIST_URL = "https://ossci-datasets.s3.amazonaws.com/mnist/"
EMNIST_URL = "https://huggingface.co/datasets/Heliosoph/EMNIST/resolve/main/"
DATA_FILES = {  # file -> (base url, sha256)
    "mnist/train-images-idx3-ubyte.gz": (MNIST_URL, "440fcabf73cc546fa21475e81ea370265605f56be210a4024d2ca8f203523609"),
    "mnist/train-labels-idx1-ubyte.gz": (MNIST_URL, "3552534a0a558bbed6aed32b30c495cca23d567ec52cac8be1a0730e8010255c"),
    "mnist/t10k-images-idx3-ubyte.gz": (MNIST_URL, "8d422c7b0a1c1c79245a5bcf07fe86e33eeafee792b84584aec276f5a2dbc4e6"),
    "mnist/t10k-labels-idx1-ubyte.gz": (MNIST_URL, "f7ae60f92e00ec6debd23a6088c31dbd2371eca3ffa0defaefb259924204aec6"),
    "emnist/emnist-byclass-train-images-idx3-ubyte.gz": (EMNIST_URL, "9e21987f03a6eb8b870187e785883ddad96947299587908f1a7ec2ca0f4be5f0"),
    "emnist/emnist-byclass-train-labels-idx1-ubyte.gz": (EMNIST_URL, "f7ef403d48dc18a89dae0d83d11ee69cecb6e1c12c3a961d03712e495c02a8fa"),
    "emnist/emnist-byclass-test-images-idx3-ubyte.gz": (EMNIST_URL, "5ec835bd5d5b1a66378a132e727fef20fe994b3cc666899befcca5ac766f50cd"),
    "emnist/emnist-byclass-test-labels-idx1-ubyte.gz": (EMNIST_URL, "501e305eeeacb093b162592d80e8a2632040872360fa6d85cfcb2200d91ca92a"),
}
MODEL_SPECS = {
    "digits": {"classes": icr.DIGITS, "epochs": 24},
    "letters": {"classes": icr.LETTERS, "epochs": 30},
    "alnum": {"classes": icr.DIGITS + icr.LETTERS, "epochs": 24},
}


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


def default_cache() -> Path:
    return Path(os.environ.get("CRATOR_ICR_CACHE") or (Path(tempfile.gettempdir()) / "crator_icr_cache"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(cache: Path, name: str) -> Path:
    base, expected = DATA_FILES[name]
    target = cache / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".part")
        print(f"downloading {base + Path(name).name}", flush=True)
        urllib.request.urlretrieve(base + Path(name).name, tmp)
        os.replace(tmp, target)
    actual = _sha256(target)
    if actual != expected:
        raise RuntimeError(f"{target} sha256 {actual} != expected {expected}; delete it and retry")
    return target


def read_idx(path: Path) -> np.ndarray:
    raw = gzip.open(path).read()
    ndim = raw[3]
    dims = [int.from_bytes(raw[4 + 4 * i : 8 + 4 * i], "big") for i in range(ndim)]
    return np.frombuffer(raw, np.uint8, offset=4 + 4 * ndim).reshape(dims)


def load_arrays(cache: Path) -> Dict[str, np.ndarray]:
    """Decoded datasets, memoised as .npy in the cache (glyphs: white ink on black, upright)."""
    out: Dict[str, np.ndarray] = {}
    npy = cache / "npy"
    npy.mkdir(parents=True, exist_ok=True)
    names = {
        "mnist_train_x": ("mnist/train-images-idx3-ubyte.gz", False),
        "mnist_train_y": ("mnist/train-labels-idx1-ubyte.gz", False),
        "mnist_test_x": ("mnist/t10k-images-idx3-ubyte.gz", False),
        "mnist_test_y": ("mnist/t10k-labels-idx1-ubyte.gz", False),
        "emnist_train_x": ("emnist/emnist-byclass-train-images-idx3-ubyte.gz", True),
        "emnist_train_y": ("emnist/emnist-byclass-train-labels-idx1-ubyte.gz", False),
        "emnist_test_x": ("emnist/emnist-byclass-test-images-idx3-ubyte.gz", True),
        "emnist_test_y": ("emnist/emnist-byclass-test-labels-idx1-ubyte.gz", False),
    }
    for key, (name, transpose) in names.items():
        p = npy / f"{key}.npy"
        if not p.exists():
            arr = read_idx(fetch(cache, name))
            if transpose:  # EMNIST images are stored transposed
                arr = arr.transpose(0, 2, 1)
            np.save(p, np.ascontiguousarray(arr))
        out[key] = np.load(p, mmap_mode="r")
    return out


def build_split(arrays: Dict[str, np.ndarray], model: str, split: str, mnist: bool = True, emnist: bool = True) -> Tuple[np.ndarray, np.ndarray]:
    """Glyphs + labels (0..nc-1) for a model. EMNIST ByClass: 0-9 digits, 10-35 A-Z, 36-61 a-z."""
    xs, ys = [], []
    if emnist:
        x, y = arrays[f"emnist_{split}_x"], np.asarray(arrays[f"emnist_{split}_y"]).astype(np.int64)
        if model == "digits":
            sel = y < 10
            lab = y[sel]
        elif model == "letters":
            sel = (y >= 10) & (y < 36)
            lab = y[sel] - 10
        else:
            sel = y < 36
            lab = y[sel]
        xs.append(np.asarray(x[sel]))
        ys.append(lab)
    if mnist and model in ("digits", "alnum"):
        xs.append(np.asarray(arrays[f"mnist_{split}_x"]))
        ys.append(np.asarray(arrays[f"mnist_{split}_y"]).astype(np.int64))
    return np.concatenate(xs), np.concatenate(ys)


# ---------------------------------------------------------------------------
# Synthetic comb rendering (pure numpy / cv2, shared by training, evaluation and tests)
# ---------------------------------------------------------------------------


def _glyph_content(glyph: np.ndarray) -> Optional[np.ndarray]:
    """Tight crop of a white-on-black glyph as float 0..1 (None if empty)."""
    g = glyph.astype(np.float32) / 255.0
    ys, xs = np.nonzero(g > 0.15)
    if ys.size == 0:
        return None
    return g[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]


def _warp_glyph(
    content: np.ndarray, height: float, rng: np.random.Generator, strength: float = 1.0, min_stroke: float = 0.0, ink_effects: bool = True
) -> np.ndarray:
    """Scale to ``height`` px with rotation / slant / aspect / elastic jitter / stroke change.

    ``min_stroke``: pen width in px; a small glyph written with a normal pen
    gets proportionally thicker strokes (the source glyph's stroke scales with
    its height, a real pen does not).
    """
    ch, cw = content.shape
    pad = 6
    src = np.pad(content, pad)
    scale = height / max(ch, 1)
    aspect = float(np.exp(rng.uniform(-0.18, 0.18) * strength))
    angle = math.radians(rng.uniform(-12, 12) * strength)
    shear = rng.uniform(-0.28, 0.28) * strength
    sx, sy = scale * aspect, scale / aspect
    A = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]]) @ np.array([[1, shear], [0, 1]]) @ np.diag([sx, sy])
    h0, w0 = src.shape
    corners = np.array([[0, 0], [w0, 0], [0, h0], [w0, h0]], np.float64) - [w0 / 2, h0 / 2]
    mapped = corners @ A.T
    out_w = int(math.ceil(mapped[:, 0].max() - mapped[:, 0].min())) + 4
    out_h = int(math.ceil(mapped[:, 1].max() - mapped[:, 1].min())) + 4
    M = np.hstack([A, (np.array([out_w / 2, out_h / 2]) - A @ np.array([w0 / 2, h0 / 2]))[:, None]])
    warped = cv2.warpAffine(src, M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderValue=0)
    if rng.random() < 0.7 * strength and min(out_w, out_h) > 12:  # elastic-ish jitter
        amp = rng.uniform(0.5, 2.2) * max(1.0, height / 40.0)
        grid = rng.normal(0, 1, (2, 4, 4)).astype(np.float32)
        dx = cv2.resize(grid[0], (out_w, out_h), interpolation=cv2.INTER_CUBIC) * amp
        dy = cv2.resize(grid[1], (out_w, out_h), interpolation=cv2.INTER_CUBIC) * amp
        gx, gy = np.meshgrid(np.arange(out_w, dtype=np.float32), np.arange(out_h, dtype=np.float32))
        warped = cv2.remap(warped, gx + dx, gy + dy, cv2.INTER_LINEAR, borderValue=0)
    # stroke width: the 28px source stroke (~2.5px) scaled; thin or thicken it
    r = rng.random()
    k = max(1, int(round(height / 30.0)))
    if r < 0.22:
        warped = cv2.erode(warped, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k + 1, k + 1)))
    elif r < 0.55:
        warped = cv2.dilate(warped, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k + 1, k + 1)))
    elif r < 0.65:
        warped = cv2.dilate(warped, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1)))
    native = 0.125 * height  # EMNIST/MNIST stroke ~2.5 px of a 20 px glyph
    if min_stroke > native + 1 and rng.random() < 0.6:
        d = int(round(min_stroke - native)) | 1
        warped = cv2.dilate(warped, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d)))
    warped = np.clip(warped * rng.uniform(1.0, 1.6), 0, 1)
    if ink_effects and rng.random() < 0.45 * strength:  # ballpoint pressure changes / pen skips along the strokes
        field = cv2.resize(rng.uniform(0.45, 1.0, (3, 3)).astype(np.float32), (out_w, out_h), interpolation=cv2.INTER_CUBIC)
        warped = warped * np.clip(field, 0.4, 1.0)
    if ink_effects and rng.random() < 0.2 * strength:  # an ink blob where the pen rested
        ys, xs = np.nonzero(warped > 0.5)
        if ys.size:
            j = int(rng.integers(ys.size))
            rad = max(2, int(round(height * rng.uniform(0.05, 0.1))))
            cv2.circle(warped, (int(xs[j]), int(ys[j])), rad, 1.0, -1, cv2.LINE_AA)
    return warped


def _paste(canvas: np.ndarray, alpha: np.ndarray, cx: float, cy: float, ink: float) -> None:
    h, w = alpha.shape
    x0 = int(round(cx - w / 2))
    y0 = int(round(cy - h / 2))
    H, W = canvas.shape
    ax0, ay0 = max(0, -x0), max(0, -y0)
    ax1, ay1 = min(w, W - x0), min(h, H - y0)
    if ax1 <= ax0 or ay1 <= ay0:
        return
    region = canvas[y0 + ay0 : y0 + ay1, x0 + ax0 : x0 + ax1]
    a = alpha[ay0:ay1, ax0:ax1]
    region[:] = region * (1 - a) + ink * a


def _degrade(img: np.ndarray, rng: np.random.Generator, strength: float = 1.0) -> np.ndarray:
    """Scanner / phone degradations on a float image (0..255) -> uint8."""
    sigma = rng.uniform(0.0, 1.1) * strength
    if sigma > 0.25:
        img = cv2.GaussianBlur(img, (0, 0), sigma)
    if rng.random() < 0.6:
        img = img + rng.normal(0, rng.uniform(1, 7) * strength, img.shape).astype(np.float32)
    if rng.random() < 0.15:  # uneven illumination
        h, w = img.shape
        grad = np.linspace(rng.uniform(-25, 0), rng.uniform(0, 25), w, dtype=np.float32)[None, :]
        img = img + grad
    out = np.clip(img, 0, 255).astype(np.uint8)
    if rng.random() < 0.7:
        q = int(rng.uniform(30, 95))
        ok, enc = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), q])
        if ok:
            out = cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)
    return out


def render_strip(glyphs: Sequence[Optional[np.ndarray]], rng: np.random.Generator, strength: float = 1.0):
    """Render handwritten glyphs into a synthetic printed comb crop.

    Returns ``(gray_uint8, nominal_rect, drawn)``: ``nominal_rect`` is the
    (misregistered) comb rectangle a template would give, ``drawn[k]`` whether
    box k received a character.
    """
    n = len(glyphs)
    up = 2.0  # draw at 2x, downsample = anti-aliased "scan"
    box_h = rng.uniform(24, 64)
    box_w = box_h * rng.uniform(0.75, 1.3)
    separated = rng.random() < 0.45
    gap = box_w * rng.uniform(0.06, 0.6) if separated else 0.0
    pitch = box_w + gap
    margin = 0.7 * box_h
    W = int(math.ceil((2 * margin + n * pitch - gap) * up))
    H = int(math.ceil((2 * margin + box_h) * up))
    paper = rng.uniform(200, 255)
    canvas = np.full((H, W), paper, np.float32)
    boxes_visible = rng.random() > 0.07
    if rng.random() < 0.5:
        line_gray = rng.uniform(0, 95)
    else:
        line_gray = rng.uniform(110, min(225.0, paper - 25))
    thick = max(1, int(round(rng.choice([1, 1, 2, 2, 3]) * box_h / 40.0 * up)))
    if rng.random() < 0.6:
        ink = rng.uniform(0, 110)
    else:
        ink = rng.uniform(60, min(150.0, paper - 60))
    x_start = margin * up
    top = margin * up
    bottom = (margin + box_h) * up
    if boxes_visible:
        color = float(line_gray)
        for k in range(n):
            x0 = x_start + k * pitch * up
            x1 = x0 + box_w * up
            cv2.line(canvas, (int(round(x0)), int(round(top))), (int(round(x1)), int(round(top))), color, thick)
            cv2.line(canvas, (int(round(x0)), int(round(bottom))), (int(round(x1)), int(round(bottom))), color, thick)
            if rng.random() > 0.04:
                cv2.line(canvas, (int(round(x0)), int(round(top))), (int(round(x0)), int(round(bottom))), color, thick)
            if separated or k == n - 1:
                if rng.random() > 0.04:
                    cv2.line(canvas, (int(round(x1)), int(round(top))), (int(round(x1)), int(round(bottom))), color, thick)
        if separated and n > 1 and rng.random() < 0.3:  # printed dash between groups
            k = int(rng.integers(0, n - 1))
            xm = x_start + (k * pitch + box_w + gap / 2) * up
            cv2.line(canvas, (int(xm - gap * 0.25 * up), int((top + bottom) / 2)), (int(xm + gap * 0.25 * up), int((top + bottom) / 2)), color, thick)
    if rng.random() < 0.2:  # faint guide line inside the boxes
        gy = top + rng.uniform(0.3, 0.88) * (bottom - top)
        gcol = float(paper - rng.uniform(20, 70))
        if rng.random() < 0.5:
            cv2.line(canvas, (0, int(gy)), (W, int(gy)), gcol, max(1, int(up)))
        else:
            step = int(rng.uniform(4, 10) * up)
            for xx in range(0, W, 2 * step):
                cv2.line(canvas, (xx, int(gy)), (xx + step, int(gy)), gcol, max(1, int(up)))
    drawn = []
    pen = box_h * up * rng.uniform(0.04, 0.11)  # pen width, constant for the whole comb
    for k, glyph in enumerate(glyphs):
        content = None if glyph is None else _glyph_content(glyph)
        if content is None:
            drawn.append(False)
            continue
        r = rng.random()
        if r < 0.12:
            rel = rng.uniform(0.95, 1.2)  # overshooting the box
        elif r < 0.22:
            rel = rng.uniform(0.3, 0.5)  # small character in a tall box
        else:
            rel = rng.uniform(0.5, 0.95)
        alpha = _warp_glyph(content, rel * box_h * up, rng, strength, min_stroke=pen)
        off = 0.25 if rng.random() < 0.1 else 0.1
        cx = x_start + (k * pitch + box_w / 2 + rng.uniform(-off, off) * box_w) * up
        cy = top + (box_h / 2 + rng.uniform(-off, off) * box_h) * up
        _paste(canvas, alpha, cx, cy, ink)
        drawn.append(True)
    small = cv2.resize(canvas, (int(round(W / up)), int(round(H / up))), interpolation=cv2.INTER_AREA)
    # small global rotation / scale (residual misalignment after page alignment)
    if rng.random() < 0.6:
        h, w = small.shape
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rng.uniform(-1.5, 1.5) * strength, rng.uniform(0.97, 1.03))
        small = cv2.warpAffine(small, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    out = _degrade(small, rng, strength)
    sx = small.shape[1] / (W / up)
    sy = small.shape[0] / (H / up)
    # zone misregistration (template rect vs printed comb); smaller when the
    # boxes are invisible, since then nothing can correct it
    reg = (0.08 if boxes_visible else 0.03) * strength
    jx = rng.uniform(-reg, reg) * pitch
    jy = rng.uniform(-reg, reg) * box_h * 1.2
    ws = 1.0 + rng.uniform(-0.04, 0.04) * strength
    hs = 1.0 + rng.uniform(-0.06, 0.06) * strength
    nx0 = (margin + jx) * sx
    ny0 = (margin + jy) * sy
    nominal = (nx0, ny0, nx0 + (n * pitch - gap) * ws * sx, ny0 + box_h * hs * sy)
    truth = [((margin + k * pitch) * sx, margin * sy, (margin + k * pitch + box_w) * sx, (margin + box_h) * sy) for k in range(n)]
    render_strip.last_meta = {  # type: ignore[attr-defined]
        "visible": boxes_visible, "separated": separated, "line_gray": line_gray, "ink": ink, "paper": paper,
        "box_h": box_h * sy, "thick": thick / up, "truth": truth,
    }
    return out, nominal, drawn


def plain_glyph(glyph: np.ndarray) -> Optional[np.ndarray]:
    """Held-out normalisation of a dataset glyph through the production code (no box)."""
    content = _glyph_content(glyph)
    if content is None:
        return None
    h, w = content.shape
    scale = 48.0 / max(h, w)
    big = cv2.resize(content, (max(1, int(round(w * scale))), max(1, int(round(h * scale)))), interpolation=cv2.INTER_LINEAR)
    canvas = np.full((96, 96), 245.0, np.float32)
    _paste(canvas, np.clip(big, 0, 1), 48, 48, 20.0)
    gray = canvas.astype(np.uint8)
    glyphs, _, _ = icr.extract_glyphs(gray, 1, (8, 8, 88, 88))
    return glyphs[0]


def render_comb_page(
    glyphs: Sequence[Optional[np.ndarray]],
    rng: np.random.Generator,
    dpi_scale: float = 1.6,
    rotation_deg: float = 2.0,
    page_size=(1240, 1760),
    rect=(300, 800, 0, 52),
    contiguous: bool = True,
    line_gray: float = 60.0,
    angle_deg: Optional[float] = None,
):
    """A synthetic sheet with one printed comb, "scanned" through a homography.

    Returns ``(original_gray, page_to_original, zone_rect)``. The comb is drawn
    in template page px (``rect``: x, y, width (0 = auto), box height), then
    the page is mapped to an "original scan" by rotation + scale (+ a little
    perspective), blurred and JPEG-compressed like a ~200 dpi scan.
    """
    n = len(glyphs)
    bx, by, bw_total, bh = rect
    box_w = bh * 0.9
    gap = 0 if contiguous else box_w * 0.18
    if not bw_total:
        bw_total = n * box_w + (n - 1) * gap
    else:
        box_w = (bw_total - (n - 1) * gap) / n
    pw, ph = page_size
    s = dpi_scale
    ang = math.radians(angle_deg if angle_deg is not None else rng.uniform(-rotation_deg, rotation_deg))
    out_w, out_h = int(pw * s * 1.08), int(ph * s * 1.08)
    c, si = math.cos(ang), math.sin(ang)
    A = np.array([[s * c, -s * si, 0.0], [s * si, s * c, 0.0], [0.0, 0.0, 1.0]])
    A[0, 2] = out_w / 2 - (A[0, 0] * pw / 2 + A[0, 1] * ph / 2)
    A[1, 2] = out_h / 2 - (A[1, 0] * pw / 2 + A[1, 1] * ph / 2)
    persp = np.eye(3)
    persp[2, 0], persp[2, 1] = rng.uniform(-2e-6, 2e-6), rng.uniform(-2e-6, 2e-6)
    p2o = A @ persp
    # draw only a band of the page around the comb (fast), at original resolution
    paper = 240.0
    orig = np.full((out_h, out_w), paper, np.float32)
    up = 2.0  # draw the band at 2x original resolution, then warp into place
    band_x0, band_y0 = bx - 2 * bh, by - 2 * bh
    band_w, band_h = bw_total + 4 * bh, 5 * bh
    bs = s * up
    band = np.full((int(band_h * bs), int(band_w * bs)), paper, np.float32)
    t = max(1, int(round(1.3 * bs)))
    for k in range(n):
        x0 = (bx - band_x0 + k * (box_w + gap)) * bs
        x1 = x0 + box_w * bs
        y0 = (by - band_y0) * bs
        y1 = y0 + bh * bs
        cv2.rectangle(band, (int(x0), int(y0)), (int(x1), int(y1)), line_gray, t)
        g = glyphs[k]
        content = None if g is None else _glyph_content(g)
        if content is not None:
            alpha = _warp_glyph(content, rng.uniform(0.55, 0.85) * bh * bs, rng, 0.6, ink_effects=False)
            _paste(band, alpha, (x0 + x1) / 2 + rng.uniform(-0.06, 0.06) * box_w * bs, (y0 + y1) / 2 + rng.uniform(-0.06, 0.06) * bh * bs, 25.0)
    band_to_page = np.array([[1 / bs, 0, band_x0], [0, 1 / bs, band_y0], [0, 0, 1]])
    M = p2o @ band_to_page
    warped = cv2.warpPerspective(band, M, (out_w, out_h), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_CONSTANT, borderValue=-1)
    mask = warped >= 0
    orig[mask] = warped[mask]
    orig = cv2.GaussianBlur(orig, (0, 0), 0.6)
    orig = orig + rng.normal(0, 2.5, orig.shape).astype(np.float32)
    out = np.clip(orig, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode(".jpg", out, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    out = cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)
    return out, p2o, [bx, by, bw_total, bh]


# ---------------------------------------------------------------------------
# Training (torch imported lazily)
# ---------------------------------------------------------------------------


def _class_sampling_weights(labels: np.ndarray, nc: int, power: float = 0.35) -> np.ndarray:
    counts = np.bincount(labels, minlength=nc).astype(np.float64)
    target = counts ** power  # mild re-balancing of EMNIST's skewed class frequencies
    per_class = target / np.maximum(counts, 1)
    w = per_class[labels]
    return w / w.sum()


def _worker_loop(args):
    """Render ``count`` training glyphs (process-pool worker)."""
    seed, idx_chunk, store = args
    cv2.setNumThreads(1)
    rng = np.random.default_rng(seed)
    X = np.load(store["x"], mmap_mode="r")
    Y = np.load(store["y"], mmap_mode="r")
    out_x: List[np.ndarray] = []
    out_y: List[int] = []
    i = 0
    idx_chunk = list(idx_chunk)
    while i < len(idx_chunk):
        if rng.random() < 0.08:  # plain path (no box), as in the held-out normalisation
            j = idx_chunk[i]
            g = plain_glyph(_aug_plain(np.asarray(X[j]), rng))
            if g is not None:
                out_x.append(g)
                out_y.append(int(Y[j]))
            i += 1
            continue
        n = 3
        take = idx_chunk[i : i + n]
        i += n
        glyphs = []
        for j in take:
            glyphs.append(np.asarray(X[j]) if rng.random() < 0.9 else None)
        while len(glyphs) < n:
            glyphs.append(None)
        gray, nominal, drawn = render_strip(glyphs, rng)
        outs, _, _ = icr.extract_glyphs(gray, n, nominal)
        for k, j in enumerate(take):
            if drawn[k] and outs[k] is not None:
                out_x.append(outs[k])
                out_y.append(int(Y[j]))
    return np.stack(out_x) if out_x else np.zeros((0, 28, 28), np.uint8), np.array(out_y, np.int64)


def _aug_plain(glyph: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    content = _glyph_content(glyph)
    if content is None:
        return glyph
    warped = _warp_glyph(content, 40, rng, 0.8)
    return (np.clip(warped, 0, 1) * 255).astype(np.uint8)


def make_epoch(pool, store, n_samples: int, weights: np.ndarray, seed: int, workers: int) -> Tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(weights), size=n_samples, p=weights)
    chunks = np.array_split(idx, workers * 8)
    jobs = [(seed * 1000 + k, c, store) for k, c in enumerate(chunks)]
    xs, ys = [], []
    for x, y in pool.imap_unordered(_worker_loop, jobs):
        xs.append(x)
        ys.append(y)
    return np.concatenate(xs), np.concatenate(ys)


def build_net(nc: int):
    import torch.nn as nn

    def block(i, o):
        return [nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(inplace=True)]

    class SlimPF(nn.Module):
        """28x28 -> conv24 -> pool -> conv24, conv48 -> pool -> conv48 -> fc128 -> nc (343k params)."""

        def __init__(self, nc: int):
            super().__init__()
            self.f = nn.Sequential(*block(1, 24), nn.MaxPool2d(2), *block(24, 24), *block(24, 48), nn.MaxPool2d(2), *block(48, 48))
            self.fc1 = nn.Linear(48 * 49, 128)
            self.drop = nn.Dropout(0.25)
            self.fc2 = nn.Linear(128, nc)

        def forward(self, x):
            import torch

            x = torch.flatten(self.f(x), 1)
            return self.fc2(self.drop(torch.relu(self.fc1(x))))

    return SlimPF(nc)


def export_onnx(model, path: Path) -> None:
    import torch

    model.eval().cpu()
    torch.onnx.export(
        model,
        torch.zeros(1, 1, 28, 28),
        str(path),
        opset_version=13,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "N"}, "logits": {0: "N"}},
        do_constant_folding=True,
        dynamo=False,
    )


def cv2_predict(onnx_path: Path, glyphs: np.ndarray, batch: int = 512) -> np.ndarray:
    net = cv2.dnn.readNetFromONNX(str(onnx_path))
    probs = []
    for i in range(0, len(glyphs), batch):
        blob = glyphs[i : i + batch].astype(np.float32)[:, None] / 255.0
        net.setInput(blob)
        probs.append(icr._softmax(net.forward().reshape(len(blob), -1)))
    return np.concatenate(probs) if probs else np.zeros((0, 1), np.float32)


def normalise_set(x: np.ndarray, workers: int, pool) -> Tuple[np.ndarray, np.ndarray]:
    """plain_glyph over a whole array (parallel). Returns (glyphs, kept_index)."""
    chunks = np.array_split(np.arange(len(x)), workers * 4)
    res = pool.map(_plain_chunk, [(x[c[0] : c[-1] + 1] if len(c) else x[:0], c) for c in chunks])
    gs, ks = [], []
    for g, k in res:
        gs.append(g)
        ks.append(k)
    return np.concatenate(gs), np.concatenate(ks)


def _plain_chunk(args):
    cv2.setNumThreads(1)
    x, idx = args
    out, keep = [], []
    for g, j in zip(x, idx):
        n = plain_glyph(np.asarray(g))
        if n is not None:
            out.append(n)
            keep.append(j)
    return (np.stack(out) if out else np.zeros((0, 28, 28), np.uint8)), np.array(keep, np.int64)


def boxed_eval(onnx_dir: Path, model: str, x: np.ndarray, y: np.ndarray, sheets: int, seed: int = 1234) -> Dict[str, float]:
    """End-to-end synthetic boxed test: test glyphs in printed combs on warped/JPEG'd sheets via BoxedIcr.read_zone."""
    rng = np.random.default_rng(seed)
    classes = icr.CLASSES[model]
    reader = icr.BoxedIcr.load(onnx_dir)
    n_boxes = 10 if model == "digits" else 8
    total = correct = blanks = blank_ok = 0
    t_read = 0.0
    chars_read = 0
    for s in range(sheets):
        idx = rng.choice(len(x), size=n_boxes, replace=False)
        glyphs: List[Optional[np.ndarray]] = [np.asarray(x[i]) for i in idx]
        truth = [classes[int(y[i])] for i in idx]
        # one internal blank box on a third of the sheets
        if s % 3 == 0:
            b = int(rng.integers(1, n_boxes - 1))
            glyphs[b] = None
            truth[b] = None
        orig, p2o, zrect = render_comb_page(
            glyphs, rng, dpi_scale=float(rng.uniform(1.25, 2.2)), rotation_deg=3.0,
            contiguous=bool(s % 2 == 0), line_gray=float(rng.choice([40.0, 160.0])),
        )
        zone = {"id": "z", "kind": "icr", "name": "t", "rect": zrect, "boxes": n_boxes, "charset": model}
        t0 = time.perf_counter()
        res = reader.read_zone(orig, p2o, zone, [1240, 1760])
        t_read += time.perf_counter() - t0
        chars_read += n_boxes
        # align result chars to boxes (no leading/trailing blanks are rendered)
        out = list(res["v"])
        for k, tr in enumerate(truth):
            got = out[k] if k < len(out) else ""
            if tr is None:
                blanks += 1
                blank_ok += int(got in ("?", " "))
            else:
                total += 1
                correct += int(got == tr)
    return {
        "boxed_char_accuracy": correct / max(1, total),
        "boxed_blank_accuracy": blank_ok / max(1, blanks),
        "boxed_chars": total,
        "boxed_ms_per_char": 1000.0 * t_read / max(1, chars_read),
    }


def train(args) -> Dict[str, object]:
    import multiprocessing as mp

    import torch
    import torch.nn.functional as F

    spec = MODEL_SPECS[args.model]
    nc = len(spec["classes"])
    cache = Path(args.cache)
    arrays = load_arrays(cache)
    use_emnist = not args.control_mnist
    xtr, ytr = build_split(arrays, args.model, "train", mnist=True, emnist=use_emnist)
    tag = args.model + ("_mnistonly" if args.control_mnist else "")
    work = cache / "work" / tag
    work.mkdir(parents=True, exist_ok=True)
    store = {"x": str(work / "train_x.npy"), "y": str(work / "train_y.npy")}
    np.save(store["x"], xtr)
    np.save(store["y"], ytr)
    weights = _class_sampling_weights(ytr, nc)
    epochs = args.epochs or spec["epochs"]
    per_epoch = args.samples or min(len(xtr), 420_000)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(args.seed)
    print(f"[{tag}] train {len(xtr)} glyphs, {nc} classes, {epochs} epochs x {per_epoch}, device {device}", flush=True)
    net = build_net(nc).to(device)
    print(f"[{tag}] params {sum(p.numel() for p in net.parameters())}", flush=True)
    opt = torch.optim.AdamW(net.parameters(), lr=2e-3, weight_decay=5e-4)
    steps_per_epoch = math.ceil(per_epoch * 0.93 / args.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-3, total_steps=epochs * steps_per_epoch + 50, pct_start=0.15)
    ctx = mp.get_context("spawn")
    workers = args.workers
    t_start = time.time()
    with ctx.Pool(workers) as pool:
        data = make_epoch(pool, store, per_epoch, weights, args.seed * 100 + 0, workers)
        for ep in range(epochs):
            t0 = time.time()
            X, Y = data
            # render the next epoch in the background while the GPU trains on this one
            pending = None
            if ep + 1 < epochs:
                import threading

                holder: Dict[str, object] = {}

                def _gen(e=ep + 1, out=holder):
                    out["d"] = make_epoch(pool, store, per_epoch, weights, args.seed * 100 + e, workers)

                pending = threading.Thread(target=_gen)
                pending.start()
            net.train()
            perm = torch.randperm(len(X))
            Xt = torch.from_numpy(X)
            Yt = torch.from_numpy(Y)
            tot_loss = 0.0
            nb = 0
            for b in range(min(steps_per_epoch, len(X) // args.batch)):
                j = perm[b * args.batch : (b + 1) * args.batch]
                xb = Xt[j].to(device, non_blocking=True).float().unsqueeze(1) / 255.0
                yb = Yt[j].to(device, non_blocking=True)
                opt.zero_grad(set_to_none=True)
                loss = F.cross_entropy(net(xb), yb, label_smoothing=0.05)
                loss.backward()
                opt.step()
                sched.step()
                tot_loss += float(loss)
                nb += 1
            gen_wait = time.time()
            if pending is not None:
                pending.join()
                data = holder["d"]  # type: ignore[assignment]
            print(f"[{tag}] epoch {ep + 1}/{epochs} loss {tot_loss / max(1, nb):.4f} samples {len(X)} {time.time() - t0:.0f}s (waited {time.time() - gen_wait:.0f}s for data)", flush=True)
        train_seconds = time.time() - t_start

        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = icr.MODEL_FILES[args.model] if not args.control_mnist else f"control_{args.model}_mnistonly.onnx"
        onnx_path = (out_dir if not args.control_mnist else work) / fname
        torch.save(net.state_dict(), work / "state_dict.pt")
        export_onnx(net, onnx_path)

        # ---------------- evaluation ----------------
        metrics: Dict[str, object] = {"model": tag, "params": int(sum(p.numel() for p in net.parameters())), "epochs": epochs,
                                      "samples_per_epoch": per_epoch, "train_glyphs": int(len(xtr)), "train_seconds": round(train_seconds, 1)}
        evals = []
        if args.model in ("digits", "alnum"):
            mx = np.asarray(arrays["mnist_test_x"])
            my = np.asarray(arrays["mnist_test_y"]).astype(np.int64)
            evals += [("mnist_test", mx, my), ("mnist_test_sd1_half", mx[5000:], my[5000:])]
        if not args.control_mnist:
            ex, ey = build_split(arrays, args.model, "test", mnist=False, emnist=True)
            evals.append(("emnist_byclass_test", ex, ey))
        for name, x, y in evals:
            g, keep = normalise_set(x, workers, pool)
            p = cv2_predict(onnx_path, g)
            pred = p.argmax(1)
            acc = float((pred == y[keep]).mean())
            # glyphs the normaliser rejected (empty) count as errors
            acc_all = float((pred == y[keep]).sum()) / len(y)
            metrics[f"{name}_accuracy"] = round(acc_all, 5)
            metrics[f"{name}_n"] = int(len(y))
            low = p.max(1) < icr.LOW_CONFIDENCE
            metrics[f"{name}_flagged_low"] = round(float(low.mean()), 4)
            metrics[f"{name}_accuracy_unflagged"] = round(float((pred[~low] == y[keep][~low]).mean()), 5)
            print(f"[{tag}] {name}: accuracy {acc_all * 100:.2f}% (normalised {acc * 100:.2f}%), low-flag {low.mean() * 100:.2f}%, accuracy when not flagged {metrics[f'{name}_accuracy_unflagged'] * 100:.2f}%", flush=True)
            if name == "emnist_byclass_test" or (args.control_mnist and name == "mnist_test"):
                cls = icr.CLASSES[args.model]
                conf = {}
                for t_, p_ in zip(y[keep], pred):
                    if t_ != p_:
                        key = f"{cls[t_]}->{cls[p_]}"
                        conf[key] = conf.get(key, 0) + 1
                metrics[f"{name}_top_confusions"] = sorted(conf.items(), key=lambda kv: -kv[1])[:12]
        if not args.control_mnist:
            ex, ey = build_split(arrays, args.model, "test", mnist=False, emnist=True)
            metrics.update({k: (round(v, 5) if isinstance(v, float) else v) for k, v in boxed_eval(out_dir, args.model, ex, ey, args.boxed_sheets).items()})
            print(f"[{tag}] synthetic boxed sheets: char accuracy {metrics['boxed_char_accuracy'] * 100:.2f}% over {metrics['boxed_chars']} chars, blank accuracy {metrics['boxed_blank_accuracy'] * 100:.1f}%", flush=True)
        metrics["onnx"] = onnx_path.name
        metrics["onnx_bytes"] = onnx_path.stat().st_size
        metrics["onnx_sha256"] = _sha256(onnx_path)
        (work / "metrics.json").write_text(json.dumps(metrics, indent=2))
        if not args.control_mnist:
            (out_dir / f"{Path(fname).stem}.metrics.json").write_text(json.dumps(metrics, indent=2))
        print(json.dumps(metrics, indent=2), flush=True)
        return metrics


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", choices=sorted(MODEL_SPECS), required=True)
    parser.add_argument("--out", default=str(REPO / "src" / "generic" / "models"))
    parser.add_argument("--cache", default=str(default_cache()))
    parser.add_argument("--epochs", type=int, default=0)
    parser.add_argument("--samples", type=int, default=0, help="rendered training glyphs per epoch")
    parser.add_argument("--batch", type=int, default=512)
    parser.add_argument("--workers", type=int, default=max(2, (os.cpu_count() or 4) - 4))
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--boxed-sheets", type=int, default=1500)
    parser.add_argument("--control-mnist", action="store_true", help="train on MNIST only and report the clean MNIST test accuracy")
    parser.add_argument("--download-only", action="store_true")
    args = parser.parse_args(argv)
    if args.download_only:
        load_arrays(Path(args.cache))
        return
    train(args)


if __name__ == "__main__":
    main()
