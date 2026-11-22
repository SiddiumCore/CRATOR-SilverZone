"""The sheets the correction model is trained and measured on, from a configuration file (see README.md): the scan
folders, the template, the correction window, the page -> scan matrix of every sheet (align.py), the list of clean
sheets, the work folder. Nothing of the owner's is in this repository: the configuration names folders on his PC."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from src.generic import printed_check as pc  # noqa: E402

CONFIG_PATH = Path(os.environ.get("CORRECTION_CONFIG", "correction_config.json"))
CONFIG = json.loads(CONFIG_PATH.read_text(encoding="utf-8")) if CONFIG_PATH.is_file() else {}

WORK = Path(CONFIG.get("work", "correction_work"))  # donors, sets, models, results
TPL = Path(CONFIG.get("template", "template"))
H1 = Path(CONFIG["h1"]) if CONFIG.get("h1") else None  # an earlier synthetic set kept for hold-out (optional)
BATCHES = tuple(CONFIG.get("batches", {}))
BATCH_DIR = {name: Path(folder) for name, folder in CONFIG.get("batches", {}).items()}
# Round 3: a fresh set of batches (scans and WP-M's labels), used for training and the pooled cross-validation; its
# matrices are in the work folder like the others ("fresh_batches": {name: folder}, "fresh_labels": [CSV files of
# sheet labels], "fresh_design": the folder of the sample design, membership.csv and set_counts.json).
FRESH = tuple(CONFIG.get("fresh_batches", {}))
BATCH_DIR.update({name: Path(folder) for name, folder in CONFIG.get("fresh_batches", {}).items()})
FRESH_MATRICES = WORK / "data"
FRESH_DESIGN = Path(CONFIG.get("fresh_design", "fresh_design"))
FRESH_LABELS = [Path(v) for v in CONFIG.get("fresh_labels", [])]

# The correction window and its print boxes (page units) and the areas not looked at (its own and every other zone
# overlapping it, such as barcodes), as the template has them.
WINDOW = list(CONFIG.get("window", [0, 0, 1, 1]))
BOXES = {str(k): list(v) for k, v in CONFIG.get("print_boxes", {}).items()}
EXCLUDED = [list(r) for r in CONFIG.get("ignore", [])]
# The training's "barcodes visible" variant keeps only these of the ignore areas (indices into EXCLUDED).
ALWAYS_IGNORED = list(CONFIG.get("always_ignored", range(len(EXCLUDED))))


def rel(rect, origin=None):
    origin = origin or WINDOW
    return [rect[0] - origin[0], rect[1] - origin[1], rect[2], rect[3]]


VALUE_RECTS = [rel(r) for r in BOXES.values()]
IGNORE_RECTS = [rel(r) for r in EXCLUDED]


def always_ignored():
    return [IGNORE_RECTS[i] for i in ALWAYS_IGNORED]


@lru_cache(maxsize=1)
def reference_full():
    doc = json.loads((TPL / "template.json").read_text(encoding="utf-8"))
    full = cv2.imread(str(TPL / doc["crator"]["referenceFull"]["file"]), cv2.IMREAD_COLOR)
    fx, fy, fw, fh = doc["crator"]["referenceFull"]["rect"]
    sx, sy = full.shape[1] / fw, full.shape[0] / fh
    page_to_full = np.array([[sx, 0, -fx * sx], [0, sy, -fy * sy], [0, 0, 1]], dtype=np.float64)
    return full, page_to_full


@lru_cache(maxsize=1)
def check_reference() -> np.ndarray:
    """The template picture's crop of the window as the app makes it (src/generic/correction.py,
    CorrectionCheck.reference): the page picture, and outside the page the full picture."""
    doc = json.loads((TPL / "template.json").read_text(encoding="utf-8"))
    page = cv2.imread(str(TPL / doc["crator"].get("reference", "reference.jpg")), cv2.IMREAD_COLOR)
    crop = pc.page_crop(page, np.eye(3), WINDOW)
    full, to_full = reference_full()
    wide = pc.page_crop(full, to_full, WINDOW)
    x, y, w, h = WINDOW
    rows = np.arange(crop.shape[0]) * h / crop.shape[0] + y
    cols = np.arange(crop.shape[1]) * w / crop.shape[1] + x
    outside = ((rows < 0) | (rows >= page.shape[0]))[:, None] | ((cols < 0) | (cols >= page.shape[1]))[None, :]
    return np.where(outside[..., None], wide, crop)


_M = {}


def matrix(batch, name):
    if batch not in _M:
        _M[batch] = json.loads((WORK / "data" / f"matrices_{batch}.json").read_text(encoding="utf-8"))
    m = _M[batch].get(name)
    return None if not isinstance(m, list) else np.asarray(m, dtype=np.float64).reshape(3, 3)


@lru_cache(maxsize=None)
def _batch_index():
    found = {}
    for batch, folder in BATCH_DIR.items():
        for path in folder.iterdir():
            if path.suffix.lower() in (".jpg", ".jpeg", ".tif", ".tiff"):
                found.setdefault(path.name, batch)
    return found


def batch_of(name):
    return _batch_index()[name]


def scanner_jpeg(bgr, qtables) -> np.ndarray:
    """Encode like the scanner (its own tables, 4:2:2) and decode again (as cv2.imread would)."""
    pil = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    buf = BytesIO()
    pil.save(buf, format="JPEG", qtables=qtables, subsampling=1)
    return cv2.imdecode(np.frombuffer(buf.getvalue(), np.uint8), cv2.IMREAD_COLOR)


def h01(text: str) -> float:
    """A fixed pseudo-random number in [0, 1) for ``text`` (md5)."""
    return int.from_bytes(hashlib.md5(text.encode()).digest()[:8], "big") / 2 ** 64


@lru_cache(maxsize=1)
def split():
    """{"h1": the earlier set's source sheets, "clean_train" / "clean_hold": the clean sheets by a fixed hash (75 / 25),
    "aligned": every sheet with a matrix}. Clean: listed in the configuration's ``clean`` file (one name a line)."""
    h1 = []
    if H1 is not None and (H1 / "manifest.json").is_file():
        h1 = sorted({r["source"] for r in json.loads((H1 / "manifest.json").read_text(encoding="utf-8"))})
    clean = set((Path(CONFIG["clean"]).read_text(encoding="utf-8").split()) if CONFIG.get("clean") else [])
    out = {"h1": h1, "clean_train": [], "clean_hold": [], "aligned": []}
    for batch in BATCHES:
        mats = json.loads((WORK / "data" / f"matrices_{batch}.json").read_text(encoding="utf-8"))
        for name, m in sorted(mats.items()):
            if not isinstance(m, list):
                continue
            out["aligned"].append(name)
            if name in h1 or name not in clean:
                continue
            (out["clean_train"] if h01("wpq-split|" + name) < 0.75 else out["clean_hold"]).append(name)
    return out


def heavy_notice() -> bool:
    """One of the configuration's ``pause_while`` files exists (another job on the PC needs it quiet)."""
    return any(Path(path).exists() for path in CONFIG.get("pause_while", []))


def wait_quiet(poll=5.0):
    """Pause (no work) while a ``pause_while`` file exists; returns the seconds paused."""
    import time

    waited = 0.0
    while heavy_notice():
        time.sleep(poll)
        waited += poll
    return waited
