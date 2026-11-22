"""Has anybody corrected the printed details of a sheet? The correction check (SilverZone, ADR-065).

The ERP prints each sheet's details (school, names, class, section, serial, subject, paper type, codes). They are not
read; the owner wants one answer per sheet, Correction 1 or 0 (owner, 22 November 2026: "if there are any correction
on the names or school name or anything for that matter, our program should be able to inform in the Excel in the
correction column"; later: "I don't want to give the team so many sheets just to check and find nothing").

**What counts** (``POLICY`` = "corrections", the default): handwritten letters or digits anywhere in the window (a
value written beside, above, below or in place of a printed detail, or a note); a line drawn through printed text
roughly along its line that crosses at least two characters or most of a short value, or an X over a value; letters
written over printed ones or a printed character inked out; a circle or box round a printed detail. Not a
correction: a tick, an underline alone, a stray line, dot or scratch (also one touching a single letter steeply, or
starting or ending at a letter), smudges, folds, bleed-through, scanner streaks and borders, faint traces that are
not letters, print taken for writing. "P1" (kept): any pen or pencil mark of the size floor. Both policies keep only
marks whose longest side is at least ``MIN_EXTENT`` pixels (1.5 mm) holding at least ``MIN_INK`` ink pixels. Red ink
is never ignored (teachers correct in red; the sheet's own red labels are print, known from the template's picture).

**How it is found.** A small learned finder (``models/correction_marks.onnx``, about 13,000 weights, onnxruntime on
the CPU, one thread) gives every 4 x 4 pixel cell of the window the chance that it holds writing rather than print,
paper or scanner noise. Its inputs: the window's crop (colour, one pixel per template unit), each channel as ink
against the sheet's own paper, and the template picture's fixed print (its red labels, "Parent:", the dot at the top
right) where the template's own sheet has no variable print. The cells it calls writing are grouped into marks, a
coloured-ink backstop adds red, blue, violet and green ink. Areas not looked at (``ignore_rects``: other zones of the
template, such as barcodes) are seen too (``ZONES_SEEN``), but a mark counts only by its part outside them: writing
lying wholly in them never counts, a circle round a value running into one is measured whole. Each mark of the size
floor is measured (size, stroke, shape, a tick's V, ink against the print beside it, where it lies against this
sheet's printed text, the print boxes and the window's edges: ``mark_features``). Under "corrections" a second stage
(boosted trees, the generated module ``correction_stage2``, with its operating rule and threshold) decides from those
features whether the mark is a correction.

The finder and the second stage were fitted on the owner's own scans (clean windows with synthetic marks; his sheets
labelled mark by mark, of three batches and a fresh set of eight), which stay on his PC: nothing of them is in this
repository (ADR-065). The answer depends on the sheet alone: no state is kept between sheets, and the same sheet
gives the same answer in any batch, in any order.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

Rect = Sequence[float]

MODEL_NAME = "correction_marks.onnx"
# The segmenter's cell: one logit per CELL x CELL pixels of its input (two stride-2 steps). It looks at the window at
# 1 / FINDER_SCALE of its resolution (a cell is FINDER_SCALE x CELL pixels of the crop: four times less to compute,
# ADR-065 round 3); its chances are spread back over CELL x CELL cells of the crop, where marks are grouped and
# measured on the crop's own pixels.
CELL = 4
FINDER_SCALE = 2
# The policy (owner, 22 November 2026): a mark of about 1.5 mm or more counts. The scans are 150 dpi, so 1.5 mm is
# 8.9 pixels: a mark's longest side must be at least MIN_EXTENT pixels, and it must hold at least MIN_INK ink pixels
# (a pen stroke 1.5 mm long and about 3 px wide; the "25 px" of the old check's smallest dark piece, printed_check).
MIN_EXTENT = 9
MIN_INK = 25
# WHAT COUNTS, as one setting (ADR-065). "corrections" (the owner, 22 November 2026, late: "if there are any
# corrections either in name, class, section or anything, our program should catch it ... I don't want to give the
# team so many sheets just to check and find nothing"): a mark counts when it is of the policy's size AND the second
# stage takes it for a correction (see the module's docstring: handwriting, a line along printed text through two or
# more characters, letters over printed ones, a circle round a detail; not a tick, an underline alone, a stray stroke
# even touching a letter, a smudge, a streak, faint traces). "P1": any mark of 1.5 mm or more (the afternoon's policy).
POLICIES: Dict[str, Dict[str, Any]] = {
    "corrections": {"min_extent": MIN_EXTENT, "min_ink": MIN_INK, "second_stage": True},
    "P1": {"min_extent": MIN_EXTENT, "min_ink": MIN_INK, "second_stage": False},
}
POLICY = "corrections"
# A crop pixel is ink when some channel is at least this much darker than the sheet's paper (share of the paper's
# level): faint pencil (grey ~200 on paper ~240) is 0.17.
INK_SHARE = 0.12
# The areas not looked at (``ignore_rects``: other zones of the template inside the window, e.g. its barcodes):
# with ZONES_SEEN the finder sees them too and a mark counts by its part outside them (``candidates``), so that a
# circle round a value running into a barcode is measured whole; writing lying wholly in them never counts.
ZONES_SEEN = True
# A cell is writing when the segmenter's chance is at least this (calibrated on the training marks, ADR-065).
CELL_CHANCE = 0.5
# Cells of one mark: writing cells at most JOIN_CELLS apart up or down and JOIN_ALONG apart sideways (a pencil stroke
# breaks up; a black line through black print is seen only between the letters, its pieces along the line are one mark).
JOIN_CELLS = 1
JOIN_ALONG = 3
# Coloured ink the segmenter is backed up by (never ignore red: owner, 12 November 2026): red ink where the template's
# picture has no print of any colour (its red labels widened by PRINT_GROW px: sheets sit a few pixels apart), and
# blue, violet or green ink, anywhere away from this sheet's black ink (whose edges scan with a coloured fringe);
# today's limits (printed_check). A coloured mark counts by the same size rule, measured on its coloured pixels
# (at least COLOUR_MIN_INK of them: a pen line's core is coloured, its edges are not).
RED_EXCESS = 40
BLUE_EXCESS, BLUE_OVER_GREEN, GREEN_EXCESS, GREEN_OVER_BLUE = 30, 10, 25, 10
PEN_SATURATION = 35
BLACK_MAX, BLACK_SATURATION, NEAR_BLACK = 95, 40, 2
PRINT_GROW = 6
PRINT_MAX = 200
COLOUR_MIN_INK = 20
# The paper's level: this percentile of each channel over every fourth row and column of the crop.
PAPER_PERCENTILE = 90
# This sheet's printed text (for the second stage): ink at least TEXT_INK / 255 darker than the paper inside the print
# boxes, outside the cells taken for writing.
TEXT_INK = 128
PAPER_FLOOR = 120.0


def _box(rect: Rect, shape: Tuple[int, int]) -> Tuple[int, int, int, int]:
    x, y, w, h = [float(v) for v in rect]
    x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
    x1, y1 = min(shape[1], int(round(x + w))), min(shape[0], int(round(y + h)))
    return x0, y0, max(x0, x1), max(y0, y1)


def _padded(shape: Tuple[int, int]) -> Tuple[int, int]:
    return -(-shape[0] // CELL) * CELL, -(-shape[1] // CELL) * CELL


def _channels(image: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The first three channels (B, G, R) as separate images (``cv2.extractChannel``: cheaper than ``cv2.split``)."""
    return cv2.extractChannel(image, 0), cv2.extractChannel(image, 1), cv2.extractChannel(image, 2)


def _small(shape: Tuple[int, int]) -> Tuple[int, int]:
    """The finder's input size (rows, columns) for a crop of ``shape``, before padding to whole cells."""
    return -(-int(shape[0]) // FINDER_SCALE), -(-int(shape[1]) // FINDER_SCALE)


def _scaled_box(rect: Rect, shape: Tuple[int, int]) -> Tuple[int, int, int, int]:
    """``_box`` of a crop rectangle at the finder's scale (``shape``: the finder's input size), widened to whole pixels."""
    x0, y0, x1, y1 = _box(rect, (shape[0] * FINDER_SCALE, shape[1] * FINDER_SCALE))
    return x0 // FINDER_SCALE, y0 // FINDER_SCALE, -(-x1 // FINDER_SCALE), -(-y1 // FINDER_SCALE)


# ------------------------------------------------------------------------------------------------ the model

_SESSION: Dict[str, Any] = {}
_SESSION_LOCK = threading.Lock()


def model_path(model_dir=None):
    from src.generic.model_assets import models_root

    return (Path(model_dir) if model_dir else models_root()) / MODEL_NAME


def available(model_dir=None) -> bool:
    """The segmenter's file is there (plain from the source, encrypted in a release)."""
    from src.generic.model_assets import model_present

    return model_present(model_path(model_dir))


def load_session(model_dir=None):
    """A new onnxruntime session of the segmenter (one intra-op thread), decrypted in memory in a release."""
    import onnxruntime as ort

    from src.generic.model_assets import encrypted_path, load_model_bytes

    path = model_path(model_dir)
    source = load_model_bytes(path, relative_name=MODEL_NAME) if encrypted_path(path).is_file() else str(path)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1  # one thread, no waiting threads spinning: the run has many workers side by side
    options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL  # (twice as fast as "basic")
    options.add_session_config_entry("session.intra_op.allow_spinning", "0")
    options.add_session_config_entry("session.inter_op.allow_spinning", "0")
    options.log_severity_level = 3
    return ort.InferenceSession(source, options, providers=["CPUExecutionProvider"])


def session():
    """The segmenter's session, made once per process (``run`` is thread-safe: the bubble worker's threads share it)."""
    found = _SESSION.get("session")
    if found is not None:
        return found
    with _SESSION_LOCK:
        if "session" not in _SESSION:
            _SESSION["session"] = load_session()
        return _SESSION["session"]


# ------------------------------------------------------------------------------------------------ the inputs

def _paper(image: np.ndarray) -> np.ndarray:
    """The paper's level of each channel: its PAPER_PERCENTILE over every fourth row and column (at least
    PAPER_FLOOR)."""
    sub = image[::4, ::4]
    levels = []
    for channel in range(image.shape[2]):
        cumulative = np.cumsum(np.bincount(sub[:, :, channel].ravel(), minlength=256))
        levels.append(int(np.searchsorted(cumulative, PAPER_PERCENTILE / 100.0 * cumulative[-1])))
    return np.maximum(np.asarray(levels, np.float32), PAPER_FLOOR)


def _ink_table(paper: np.ndarray) -> np.ndarray:
    """For each channel, a pixel's value -> its ink (0..255: 255 x the share it is darker than the paper)."""
    values = np.arange(256, dtype=np.float32)[:, None]
    table = np.clip(1.0 - values / paper[None, :], 0.0, 1.0) * 255.0
    return np.round(table).astype(np.uint8).reshape(256, 1, len(paper))


def prepare(reference: Optional[np.ndarray], shape: Tuple[int, int], value_rects: Sequence[Rect]) -> Dict[str, Any]:
    """What the check takes from the template alone (made once per window and crop size): the template picture's
    fixed print as ink at the finder's scale (``fixed``: 0..255, padded to whole cells), left out inside the print boxes (there the picture
    shows its own sheet's values, not this sheet's), and its blank paper (``paper``: where it has no print of any
    colour, widened; None without a picture)."""
    rows, cols = int(shape[0]), int(shape[1])
    small = _small((rows, cols))
    fixed = np.zeros(_padded(small), np.uint8)
    if reference is not None and getattr(reference, "size", 0):
        ref = reference if reference.ndim == 3 else cv2.cvtColor(reference, cv2.COLOR_GRAY2BGR)
        ref = np.ascontiguousarray(ref[:, :, :3])
        if ref.shape[:2] != (rows, cols):
            ref = cv2.resize(ref, (cols, rows), interpolation=cv2.INTER_AREA)
        b, g, r = cv2.split(ref)
        low = cv2.min(cv2.min(b, g), r)
        paper = float(max(PAPER_FLOOR, _paper(ref).max()))
        table = _ink_table(np.asarray([paper], np.float32)).reshape(256)
        full = table[low]
        for rect in value_rects:
            x0, y0, x1, y1 = _box(rect, (rows, cols))
            full[y0:y1, x0:x1] = 0
        fixed[:small[0], :small[1]] = cv2.resize(full, (small[1], small[0]), interpolation=cv2.INTER_AREA)
        hi = cv2.max(cv2.max(b, g), r)
        red_print = (r.astype(np.int16) - cv2.max(g, b).astype(np.int16)) > RED_EXCESS
        any_print = ((hi < PRINT_MAX) | red_print).astype(np.uint8)
        grown = cv2.dilate(any_print, np.ones((2 * PRINT_GROW + 1,) * 2, np.uint8)) > 0
        return {"shape": (rows, cols), "fixed": fixed, "paper": ~grown}
    return {"shape": (rows, cols), "fixed": fixed, "paper": None}


def model_input(crop: np.ndarray, ignore_rects: Sequence[Rect], prepared: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(the segmenter's input ``1 x H x W x 4`` uint8 at 1 / FINDER_SCALE of the crop: the crop's ink per channel
    (B, G, R), then the fixed print; the crop's ink ``rows x cols`` uint8 at full resolution: its darkest channel's).
    Ink: 255 x the share a pixel is darker than the sheet's own paper, channel by channel. Areas not looked at are
    paper. H and W are padded to whole cells."""
    image = crop if crop.ndim == 3 else cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
    image = np.ascontiguousarray(image[:, :, :3])
    rows, cols = image.shape[:2]
    ink3 = cv2.LUT(image, _ink_table(_paper(image)))
    for rect in ignore_rects:
        x0, y0, x1, y1 = _box(rect, (rows, cols))
        ink3[y0:y1, x0:x1] = 0
    small = _small((rows, cols))
    hgt, wid = _padded(small)
    x = np.zeros((1, hgt, wid, 4), np.uint8)
    x[0, :small[0], :small[1], :3] = cv2.resize(ink3, (small[1], small[0]), interpolation=cv2.INTER_AREA)
    x[0, :, :, 3] = prepared["fixed"]
    for rect in ignore_rects:
        x0, y0, x1, y1 = _scaled_box(rect, small)
        x[0, y0:y1, x0:x1, 3] = 0
    b, g, r = _channels(ink3)
    return x, cv2.max(cv2.max(b, g), r)


# ------------------------------------------------------------------------------------------------ the check

def cell_chances(crop: np.ndarray, ignore_rects: Sequence[Rect], prepared: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(each cell's chance of writing, the crop's ink): the segmenter's answer for one crop."""
    x, ink = model_input(crop, ignore_rects, prepared)
    logit = session().run(None, {"x": x})[0][0, 0]
    chance = 1.0 / (1.0 + np.exp(-logit))
    if FINDER_SCALE > 1:  # the finder's cells spread over the crop's cells, smoothly (linear: a mark's edge is finer)
        rows, cols = _padded(ink.shape)
        hgt, wid = chance.shape
        chance = cv2.resize(chance.astype(np.float32), (wid * FINDER_SCALE, hgt * FINDER_SCALE), interpolation=cv2.INTER_LINEAR)
        chance = chance[:rows // CELL, :cols // CELL]
    return chance, ink


def found_marks(chance: np.ndarray, ink: np.ndarray, ignore_rects: Sequence[Rect] = (), threshold: float = CELL_CHANCE) -> List[Dict[str, Any]]:
    """The marks in a crop: writing cells grouped (JOIN_CELLS / JOIN_ALONG), each measured on the crop's ink:
    ``{"rect": [x, y, w, h], "ink": pixels, "extent": longest side, "counts": bool}``."""
    rows, cols = ink.shape
    writing = chance >= threshold
    for rect in ignore_rects:
        x0, y0, x1, y1 = _box(rect, (rows, cols))
        writing[y0 // CELL:-(-y1 // CELL), x0 // CELL:-(-x1 // CELL)] = False
    if not writing.any():
        return []
    joined = cv2.dilate(writing.astype(np.uint8), np.ones((2 * JOIN_CELLS + 1, 2 * JOIN_ALONG + 1), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    labels = np.where(writing, labels, 0)
    inked = ink >= int(round(255 * INK_SHARE))
    hgt, wid = _padded((rows, cols))
    padded_ink = np.zeros((hgt, wid), bool)
    padded_ink[:rows, :cols] = inked
    # each cell's ink, and which mark it belongs to
    marks: List[Dict[str, Any]] = []
    for index in range(1, count):
        x, y, w, h = [int(v) for v in stats[index, :4]]
        cells = labels[y:y + h, x:x + w] == index
        if not cells.any():
            continue
        block = padded_ink[y * CELL:(y + h) * CELL, x * CELL:(x + w) * CELL] & np.repeat(np.repeat(cells, CELL, axis=0), CELL, axis=1)
        total = int(block.sum())
        if not total:
            continue
        ys, xs = np.nonzero(block)
        bx0, by0 = x * CELL + int(xs.min()), y * CELL + int(ys.min())
        bw, bh = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
        extent = max(bw, bh)
        chances = chance[y:y + h, x:x + w][cells]
        marks.append({"rect": [bx0, by0, bw, bh], "ink": total, "extent": extent,
                      "counts": total >= MIN_INK and extent >= MIN_EXTENT,
                      "pixels": (x * CELL, y * CELL, block), "peak": float(chances.max()), "mean": float(chances.mean())})
    return marks


def colour_marks(crop: np.ndarray, ignore_rects: Sequence[Rect], prepared: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Coloured writing the segmenter is backed up by: red where the template's picture has no print (only with a
    picture: without it the sheet's red labels cannot be told from a red pen), blue / violet / green anywhere, both
    away from this sheet's black ink. Each mark: ``{"rect", "ink", "extent", "counts"}`` as ``found_marks``."""
    image = crop if crop.ndim == 3 else cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
    b, g, r = _channels(image)
    hi = cv2.max(cv2.max(b, g), r)
    saturated = cv2.subtract(hi, cv2.min(cv2.min(b, g), r)) > PEN_SATURATION
    # (uint8 differences saturate at 0: "b - r > 30" is "subtract(b, r) > 30")
    pen = (cv2.subtract(b, r) > BLUE_EXCESS) & (cv2.subtract(b, g) > BLUE_OVER_GREEN) & saturated
    pen |= (cv2.subtract(g, r) > GREEN_EXCESS) & (cv2.subtract(g, b) > GREEN_OVER_BLUE) & saturated
    if prepared.get("paper") is not None:
        pen |= (cv2.subtract(r, cv2.max(g, b)) > RED_EXCESS) & prepared["paper"]
    if not pen.any():
        return []
    black = ((hi < BLACK_MAX) & ~(cv2.subtract(hi, cv2.min(cv2.min(b, g), r)) >= BLACK_SATURATION)).astype(np.uint8)
    pen &= ~(cv2.dilate(black, np.ones((2 * NEAR_BLACK + 1,) * 2, np.uint8)) > 0)
    for rect in ignore_rects:
        x0, y0, x1, y1 = _box(rect, pen.shape)
        pen[y0:y1, x0:x1] = False
    if not pen.any():
        return []
    joined = cv2.dilate(pen.astype(np.uint8), np.ones((2 * JOIN_CELLS + 1,) * 2, np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    found: List[Dict[str, Any]] = []
    for index in range(1, count):
        x, y, w, h = [int(v) for v in stats[index, :4]]
        part = (labels[y:y + h, x:x + w] == index) & pen[y:y + h, x:x + w]
        total = int(part.sum())
        if total < COLOUR_MIN_INK:
            continue
        ys, xs = np.nonzero(part)
        bw, bh = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
        found.append({"rect": [x + int(xs.min()), y + int(ys.min()), bw, bh], "ink": total, "extent": max(bw, bh),
                      "counts": max(bw, bh) >= MIN_EXTENT, "colour": True, "pixels": (x, y, part), "peak": 1.0, "mean": 1.0})
    return found


def _outside_part(mark: Dict[str, Any], ignore: np.ndarray) -> Tuple[int, int]:
    """(ink pixels, longest side) of the part of ``mark`` outside the areas not looked at (``ignore``: a mask)."""
    ox, oy, block = mark["pixels"]
    rows, cols = ignore.shape
    bh, bw = min(block.shape[0], rows - oy), min(block.shape[1], cols - ox)
    part = block[:bh, :bw] & ~ignore[oy:oy + bh, ox:ox + bw]
    if not part.any():
        return 0, 0
    ys, xs = np.nonzero(part)
    return int(len(xs)), int(max(xs.max() - xs.min() + 1, ys.max() - ys.min() + 1))


def candidates(crop: np.ndarray, ignore_rects: Sequence[Rect], prepared: Dict[str, Any],
               threshold: float = CELL_CHANCE) -> Tuple[List[Dict[str, Any]], np.ndarray, np.ndarray]:
    """(the marks of a crop: ``found_marks`` and ``colour_marks``; each cell's chance; the crop's ink). With
    ``ZONES_SEEN`` the finder looks into the areas not looked at too (a barcode's bars are print to it), and a mark
    counts by its part outside them: a mark lying in them is dropped, a mark reaching into one from outside (a circle
    round the paper type running into its barcode) is measured whole when its outside part alone is of the size
    floor."""
    if not ZONES_SEEN or not ignore_rects:
        chance, ink = cell_chances(crop, ignore_rects, prepared)
        return found_marks(chance, ink, ignore_rects, threshold) + colour_marks(crop, ignore_rects, prepared), chance, ink
    chance, ink = cell_chances(crop, (), prepared)
    found = found_marks(chance, ink, (), threshold) + colour_marks(crop, (), prepared)
    rows, cols = ink.shape
    ignore = np.zeros((rows, cols), bool)
    for rect in ignore_rects:
        x0, y0, x1, y1 = _box(rect, (rows, cols))
        ignore[y0:y1, x0:x1] = True
    kept = []
    for mark in found:
        x, y, w, h = mark["rect"]
        if not ignore[y:y + h, x:x + w].any():
            kept.append(mark)
            continue
        n, extent = _outside_part(mark, ignore)
        if extent >= MIN_EXTENT and n >= (COLOUR_MIN_INK if mark.get("colour") else MIN_INK):
            kept.append(mark)
    return kept, chance, ink


def counts(mark: Dict[str, Any], value_rects: Sequence[Rect] = (), policy: Optional[str] = None) -> bool:
    """Does ``mark`` (``found_marks`` / ``colour_marks``) count under ``policy`` (default POLICY)? Its size, and for
    the "corrections" policy the second stage's verdict (``mark["score"]``, from ``score_marks``)."""
    rule = POLICIES[policy or POLICY]
    if not mark.get("counts") or mark["extent"] < rule["min_extent"]:
        return False
    if not mark.get("colour") and mark["ink"] < rule["min_ink"]:
        return False
    if rule.get("second_stage"):
        return mark.get("score", 0.0) >= second_stage()["threshold"]
    return True


# ------------------------------------------------------------------------------------------------ the second stage

FEATURES = ("log_extent", "log_ink", "log_width", "log_height", "stroke", "spread", "log_turn", "pieces", "holes",
            "fill", "darkness", "coloured", "on_text", "text_core", "text_below", "text_above", "text_near",
            "text_inside", "peak", "mean", "angle", "elongation", "rel_height", "text_gap", "strong", "corners",
            "hu1", "hu2", "hu3", "hu4", "hu5", "hu6", "hu7", "letters_touched", "contact", "letters_both_sides",
            "chars_through", "ends_at_text", "row_cover", "row_chars", "edge_gap", "edge_run", "box_gap",
            "ink_vs_text", "stroke_vs_text", "low_x", "slope_left", "slope_right", "v_fit")
# Window edges and print boxes in the features: gaps are capped (px), a mark within EDGE_NEAR px of an edge is "at" it.
EDGE_GAP_MAX, EDGE_NEAR, BOX_GAP_MAX = 40.0, 6, 60.0
# The second stage: small gradient-boosted tree models over the mark's features (FEATURES order) whose chances are
# averaged, fitted on synthetic marks labelled by the owner's definition, marks of his scans looked at by eye and
# WP-L's blind labels of his sheets (tools/correction_model, ADR-065); their data is the generated module
# correction_stage2, with the threshold (a mark is a correction at that averaged chance or more).
SECOND_STAGE: Dict[str, Any] = {}


def second_stage() -> Dict[str, Any]:
    if not SECOND_STAGE:
        from src.generic import correction_stage2 as data

        if tuple(data.FEATURES) != FEATURES:
            raise RuntimeError("correction_stage2 was fitted on other features")
        SECOND_STAGE.update(models=data.MODELS, threshold=data.THRESHOLD)
    return SECOND_STAGE


def text_mask(ink: np.ndarray, chance: np.ndarray, value_rects: Sequence[Rect], threshold: float = CELL_CHANCE) -> np.ndarray:
    """This sheet's printed text: strong ink (TEXT_INK) inside the print boxes, outside the cells taken for writing."""
    rows, cols = ink.shape
    text = np.zeros((rows, cols), bool)
    for rect in value_rects:
        x0, y0, x1, y1 = _box(rect, (rows, cols))
        text[y0:y1, x0:x1] = ink[y0:y1, x0:x1] >= TEXT_INK
    writing = np.repeat(np.repeat(chance >= threshold, CELL, axis=0), CELL, axis=1)[:rows, :cols]
    return text & ~writing


def mark_features(mark: Dict[str, Any], ink: np.ndarray, text: np.ndarray, coloured: np.ndarray,
                  value_rects: Sequence[Rect] = ()) -> np.ndarray:
    """The second stage's features of one mark (FEATURES): its size and shape (stroke width, spread across its main
    direction, path length over extent, pieces, enclosed holes, fill), its ink (darkness, colour, against the print
    next to it), where it lies against this sheet's printed text (on it, through the middle of its line, below, above,
    near, enclosing it), against the print boxes (``value_rects``) and against the window's edges."""
    ox, oy, block = mark["pixels"]
    ys, xs = np.nonzero(block)
    n = len(xs)
    f = dict.fromkeys(FEATURES, 0.0)
    if n < 3:
        return np.zeros(len(FEATURES), np.float32)
    ys = ys + oy
    xs = xs + ox
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
    w, h = x1 - x0, y1 - y0
    m = np.zeros((h + 2, w + 2), np.uint8)
    m[ys - y0 + 1, xs - x0 + 1] = 1
    dist = cv2.distanceTransform(m, cv2.DIST_L2, 3)
    stroke = max(1.0, 2.0 * float(np.median(dist[m > 0])))
    coords = np.stack([xs, ys], axis=1).astype(np.float32)
    coords -= coords.mean(axis=0)
    eig = np.linalg.eigvalsh(np.cov(coords.T) + np.eye(2) * 1e-3)
    pieces, _ = cv2.connectedComponents(m, connectivity=8)
    contours, hierarchy = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    holes = 0
    if hierarchy is not None:
        holes = sum(1 for c, hr in zip(contours, hierarchy[0]) if hr[3] >= 0 and cv2.contourArea(c) >= 4)
    rows, cols = ink.shape
    f["log_extent"] = np.log1p(max(w, h))
    f["log_ink"] = np.log1p(n)
    f["log_width"] = np.log1p(w)
    f["log_height"] = np.log1p(h)
    f["stroke"] = stroke
    f["spread"] = float(np.sqrt(max(0.0, eig[0])))
    f["log_turn"] = np.log((n / stroke) / max(w, h))
    f["pieces"] = float(min(pieces - 1, 8))
    f["holes"] = float(min(holes, 6))
    f["fill"] = n / float(w * h)
    f["darkness"] = float(ink[ys, xs].mean()) / 255.0
    f["coloured"] = float(coloured[ys, xs].mean())
    # against the printed text
    near = text[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2]
    f["on_text"] = float(near.mean()) if near.size else 0.0
    zx0, zy0, zx1, zy1 = max(0, x0 - 12), max(0, y0 - 24), min(cols, x1 + 12), min(rows, y1 + 24)
    ty, tx = np.nonzero(text[zy0:zy1, zx0:zx1])
    if len(ty) >= 8:
        top, bottom = np.percentile(ty + zy0, 10), np.percentile(ty + zy0, 90)
        band = max(2.0, bottom - top)
        f["text_core"] = float(((ys >= top + 0.2 * band) & (ys <= bottom - 0.2 * band)).mean())
        f["text_below"] = float((ys > bottom + 1).mean())
        f["text_above"] = float((ys < top - 1).mean())
        f["text_near"] = 1.0
        inner = text[y0 + h // 5:y1 - h // 5, x0 + w // 5:x1 - w // 5]
        f["text_inside"] = float(inner.mean()) if inner.size else 0.0
        band_h = max(2.0, bottom - top)
        f["rel_height"] = h / band_h
        free = np.ones((zy1 - zy0, zx1 - zx0), np.uint8)
        free[ty, tx] = 0
        gap = cv2.distanceTransform(free, cv2.DIST_L2, 3)
        inside = (ys >= zy0) & (ys < zy1) & (xs >= zx0) & (xs < zx1)
        f["text_gap"] = float(min(30.0, gap[ys[inside] - zy0, xs[inside] - zx0].min())) if inside.any() else 30.0
    else:
        f["text_gap"] = 30.0
    f["peak"] = float(mark.get("peak", 1.0))
    f["mean"] = float(mark.get("mean", 1.0))
    vals, vecs = np.linalg.eigh(np.cov(coords.T) + np.eye(2) * 1e-3)
    major = vecs[:, 1]
    f["angle"] = float(np.degrees(np.arctan2(abs(major[1]), abs(major[0]) + 1e-9)))
    f["elongation"] = float(np.sqrt(vals[1] / max(vals[0], 1e-3)))
    f["strong"] = float((ink[ys, xs] >= TEXT_INK).mean())
    # shape: corners of its outlines per 20 px of outline, and the seven Hu moments (log scale)
    outline = sum(cv2.arcLength(c, True) for c in contours)
    corners = sum(len(cv2.approxPolyDP(c, 2.0, True)) for c in contours)
    f["corners"] = corners / max(1.0, outline / 20.0)
    hu = cv2.HuMoments(cv2.moments(m, binaryImage=True)).ravel()
    for i in range(7):
        f[f"hu{i + 1}"] = float(-np.sign(hu[i]) * np.log10(abs(hu[i]) + 1e-12))
    # crossing printed characters: the printed letters (pieces of this sheet's text) the mark touches (its pixels
    # widened 2 px), its pixels next to print per pixel of its length, and letters touched on both its ends' sides
    gx0, gy0, gx1, gy1 = max(0, x0 - 3), max(0, y0 - 3), min(cols, x1 + 3), min(rows, y1 + 3)
    near_text = text[gy0:gy1, gx0:gx1].astype(np.uint8)
    if near_text.any():
        own = np.zeros(near_text.shape, np.uint8)
        own[ys - gy0, xs - gx0] = 1
        grown = cv2.dilate(own, np.ones((5, 5), np.uint8))
        count, labels = cv2.connectedComponents(near_text, connectivity=8)
        touched = np.unique(labels[(grown > 0) & (near_text > 0)])
        touched = touched[touched > 0]
        f["letters_touched"] = float(min(len(touched), 12))
        f["contact"] = float(((grown > 0) & (near_text > 0)).sum()) / max(1.0, n / stroke)
        if len(touched):
            mid = (x0 + x1) / 2.0 - gx0
            cx = [np.nonzero(labels == t)[1].mean() for t in touched[:12]]
            f["letters_both_sides"] = float(min(sum(c < mid for c in cx), sum(c >= mid for c in cx)))
        # through a character: the mark has ink beyond the character on both sides at the character's height (a
        # line passing through it), not only reaching it
        count, labels, stats, _ = cv2.connectedComponentsWithStats(near_text, connectivity=8)
        lx, ly = xs - gx0, ys - gy0
        through = 0
        for t in touched[:12]:
            cx0, cy0, cw, ch = [int(v) for v in stats[t, :4]]
            band = (ly >= cy0 - 3) & (ly <= cy0 + ch + 3)
            if band.any() and (lx[band] < cx0 - 1).any() and (lx[band] > cx0 + cw).any():
                through += 1
        f["chars_through"] = float(through)
        # the mark's two ends along its main direction: next to print (a stroke starting or ending at a letter)
        proj = (xs - xs.mean()) * major[0] + (ys - ys.mean()) * major[1]
        ends = 0
        for i in (int(np.argmin(proj)), int(np.argmax(proj))):
            ex, ey = xs[i] - gx0, ys[i] - gy0
            if near_text[max(0, ey - 3):ey + 4, max(0, ex - 3):ex + 4].any():
                ends += 1
        f["ends_at_text"] = float(ends)
        # the printed row it lies on: its characters at the mark's height and the share of their width the mark spans
        wx0, wx1 = max(0, x0 - 240), min(cols, x1 + 240)
        wide = text[max(0, y0 - 3):min(rows, y1 + 3), wx0:wx1].astype(np.uint8)
        wcount, _wl, wstats, _ = cv2.connectedComponentsWithStats(wide, connectivity=8)
        tall = np.nonzero(wstats[1:, cv2.CC_STAT_HEIGHT] >= 6)[0] + 1
        if len(tall):
            # the row: characters chained to the ones under the mark by gaps under 20 px
            lefts = wstats[tall, cv2.CC_STAT_LEFT] + wx0
            rights = lefts + wstats[tall, cv2.CC_STAT_WIDTH]
            order = np.argsort(lefts)
            lefts, rights = lefts[order], rights[order]
            groups, cur = [], [0]
            for i in range(1, len(lefts)):
                if lefts[i] - rights[cur[-1]] <= 20:
                    cur.append(i)
                else:
                    groups.append(cur)
                    cur = [i]
            groups.append(cur)
            hit = [g for g in groups if rights[g].max() >= x0 and lefts[g].min() <= x1]
            if hit:
                g = max(hit, key=lambda g: min(x1, rights[g].max()) - max(x0, lefts[g].min()))
                rx0, rx1 = lefts[g].min(), rights[g].max()
                f["row_cover"] = float(max(0, min(x1, rx1) - max(x0, rx0))) / max(1.0, float(rx1 - rx0))
                f["row_chars"] = float(min(len(g), 20))
    # a tick's V: the mark's centre line (each column's mean height) falls to its lowest point and rises again,
    # steeper on the right; where that point lies across the mark, the two arms' slopes (rise per run; positive is
    # downwards), and how well two straight arms fit it (mean distance per height of the mark)
    cols_x = np.arange(x0, x1)
    counts_c = np.bincount(xs - x0, minlength=w).astype(np.float64)
    sums_c = np.bincount(xs - x0, weights=ys.astype(np.float64), minlength=w)
    have = counts_c > 0
    if have.sum() >= 6:
        cx = cols_x[have].astype(np.float64)
        cy = sums_c[have] / counts_c[have]
        k = int(np.argmax(cy))
        f["low_x"] = (cx[k] - x0) / max(1.0, float(w))
        resid = 0.0
        for part_x, part_y, key in ((cx[:k + 1], cy[:k + 1], "slope_left"), (cx[k:], cy[k:], "slope_right")):
            if len(part_x) >= 3:
                a, c = np.polyfit(part_x, part_y, 1)
                f[key] = float(np.clip(a, -8.0, 8.0))
                resid += float(np.abs(part_y - (a * part_x + c)).sum())
        f["v_fit"] = resid / len(cx) / max(1.0, float(h))
    # the window's edges: the gap to the nearest one and, at an edge, the share of that edge the mark runs along
    # (a scanner border, the paper's edge or its shadow runs along a whole edge; writing rarely does)
    gaps = (x0, y0, cols - x1, rows - y1)
    side = int(np.argmin(gaps))
    f["edge_gap"] = float(min(EDGE_GAP_MAX, gaps[side]))
    if gaps[side] <= EDGE_NEAR:
        f["edge_run"] = (h / float(rows)) if side in (0, 2) else (w / float(cols))
    # the print boxes: the gap to the nearest (0 when it overlaps one)
    if value_rects:
        best = BOX_GAP_MAX
        for rect in value_rects:
            bx0, by0, bx1, by1 = _box(rect, (rows, cols))
            dx = max(bx0 - x1, x0 - bx1, 0)
            dy = max(by0 - y1, y0 - by1, 0)
            best = min(best, float(np.hypot(dx, dy)))
        f["box_gap"] = best
    else:
        f["box_gap"] = BOX_GAP_MAX
    # its ink and stroke against the print next to it (pen against a laser printer's toner)
    zx0, zy0, zx1, zy1 = max(0, x0 - 40), max(0, y0 - 20), min(cols, x1 + 40), min(rows, y1 + 20)
    zone = text[zy0:zy1, zx0:zx1]
    if int(zone.sum()) >= 20:
        f["ink_vs_text"] = f["darkness"] / max(1e-3, float(ink[zy0:zy1, zx0:zx1][zone].mean()) / 255.0)
        zt = np.pad(zone.astype(np.uint8), 1)
        td = cv2.distanceTransform(zt, cv2.DIST_L2, 3)
        f["stroke_vs_text"] = stroke / max(1.0, 2.0 * float(np.median(td[zt > 0])))
    return np.asarray([f[k] for k in FEATURES], np.float32)


def correction_score(features: np.ndarray) -> float:
    """The second stage's chance that a mark is a correction: each model's trees summed, a logistic of the sum,
    the models' chances averaged."""
    models = second_stage()["models"]
    total = 0.0
    for model in models:
        logit = float(model["base"])
        for nodes in model["trees"]:
            k = 0
            while nodes[k][0] >= 0:
                k = nodes[k][2] if features[nodes[k][0]] <= nodes[k][1] else nodes[k][3]
            logit += model["rate"] * nodes[k][4]
        total += 1.0 / (1.0 + float(np.exp(-logit)))
    return total / len(models)


def coloured_mask(crop: np.ndarray) -> np.ndarray:
    """Pixels with colour (saturation over PEN_SATURATION): blue, red, green, violet ink."""
    image = crop if crop.ndim == 3 else cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
    b, g, r = _channels(image)
    hi = cv2.max(cv2.max(b, g), r)
    return cv2.subtract(hi, cv2.min(cv2.min(b, g), r)) > PEN_SATURATION


def score_marks(found: List[Dict[str, Any]], crop: np.ndarray, ink: np.ndarray, chance: np.ndarray,
                value_rects: Sequence[Rect]) -> None:
    """Give every mark of the policy's size its second-stage features and score (in place)."""
    sized = [mark for mark in found if mark.get("counts")]
    if not sized:
        return
    text = text_mask(ink, chance, value_rects)
    coloured = coloured_mask(crop)
    for mark in sized:
        mark["features"] = mark_features(mark, ink, text, coloured, value_rects)
        mark["score"] = correction_score(mark["features"])


def marks(
    crop: np.ndarray,
    value_rects: Sequence[Rect],
    ignore_rects: Sequence[Rect] = (),
    reference: Optional[np.ndarray] = None,
    prepared: Optional[Dict[str, Any]] = None,
    policy: Optional[str] = None,
) -> Dict[str, Any]:
    """Writing on a correction window of one sheet: ``{"marked": bool, "pen": pixels, "dark": pixels, "where":
    [[x, y, w, h], ...]}`` (the marks that count, relative to the crop; ``pen``: their coloured or grey ink pixels,
    ``dark``: their black ones).

    ``crop``: the window (colour, one pixel per template unit); ``value_rects``: the print boxes and
    ``ignore_rects``: the areas not looked at, both relative to the crop; ``reference``: the template picture's crop
    of the window; ``prepared``: ``prepare(reference, crop's shape, value_rects)``, made once by the caller (the
    reference is then not needed); ``policy``: what counts (POLICIES; default POLICY)."""
    shape = tuple(crop.shape[:2])
    if prepared is None or tuple(prepared.get("shape") or ()) != shape:
        prepared = prepare(reference, shape, value_rects)
    found, chance, ink = candidates(crop, ignore_rects, prepared)
    if POLICIES[policy or POLICY].get("second_stage"):
        score_marks(found, crop, ink, chance, value_rects)
    counted = [mark for mark in found if counts(mark, value_rects, policy)]
    pen = dark = 0
    if counted:
        image = crop if crop.ndim == 3 else cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
        b, g, r = _channels(image)
        hi = cv2.max(cv2.max(b, g), r)
        for mark in counted:
            x, y, w, h = mark["rect"]
            part = ink[y:y + h, x:x + w] >= int(round(255 * INK_SHARE))
            black = part & (hi[y:y + h, x:x + w] < 110)
            dark += int(black.sum())
            pen += int(part.sum() - black.sum())
    return {"marked": bool(counted), "pen": pen, "dark": dark, "where": [mark["rect"] for mark in counted]}
