"""Is a printed value's box the same print as a box already read, with nothing written on it? (SilverZone, ADR-061)

Works on the grey picture of the box the offline reader reads (one pixel per template unit on 150 dpi scans).

``prepare(gray)``: the box's ink against its own paper: ``any`` (darker than paper by ANY_DARK or more: print, pen of
any colour, pencil, red pen), ``strong`` (by STRONG_DARK: the print's core), ``norm`` (darkness from 0, paper, to 1,
the print's own ink), the print's bounding box and a small shape signature (to rank candidates; it never decides).

``compare(new, stored)`` places the stored print on the new box (a whole-box search, then each piece of PIECE
columns of a long line within +-3 px, to a fraction of a pixel) and measures five differences, each in pixels:
  * extra:   ink in the new box more than TOL px from the stored print's ink, in pieces of SPECK px or more, anywhere in
             the box (also where the stored picture does not reach after the shift);
  * missing: the stored print's core not within TOL px of any ink in the new box (whitener, a sticker, a cut print);
  * darker / lighter: where the two differ by more than SHAPE_T of the print's darkness in a solid patch (one that
             survives an opening with a 2 x 2 square, SPECK px or more): a character changed (a 6 against an 8);
  * joined:  pieces of the stored print that one piece of ink in the new box covers together: a mark closing the gap
             between two characters or two words (measured: a pale stroke across a 2-3 px gap made the model read an
             "I" as "!" or drop a space, while every other difference stayed under the tolerance).
``same(difference)``: all five are 0. Measured on the owner's three batches (7,117 sheets): no two different prints of
class, section, serial, school code or subject called the same; in 200,432 tampered boxes of those four values (the
harm measure, ADR-061) a box called the same, on a sheet the check found not written on, was never read otherwise
than its print in a letter or a digit, and 5 subject boxes were read
otherwise in a space only: the known limit, a hairline traced exactly on a letter's edge, which two scans of one print
differ by too (tests/test_print_compare.py, "known limit").

Scanner streaks are not ink: a column ``page_streaks`` finds darker than its neighbours down the whole page (a pencil
mark does not run down the page), as dark as the box shows it above and below the print; a thin column of ink paler
than grey 190 over 40 % of the box's rows; outside the print's reading area also an upright line over 85 % of the box's
height (the reader drops it). Only their faint pixels are left out; anything as dark as the print still counts.

``admission(name, kind, reference)``: whether a value may be read once at all (names never; a print with letters
under LETTER_MIN px only as a line of WORDS_MIN words or more: the owner's two codes are refused, LETTER_MIN below).

numpy / OpenCV only."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence, Tuple

import cv2
import numpy as np

ANY_DARK = 60  # darker than paper by this much is ink (grey 195 on white: paler than the printed check's pencil, 190)
STRONG_DARK = 100
TOL = 1
SPECK = 3
SHAPE_T = 0.45
PIECE = 160
MARGIN = 3
READ_PAD_X, READ_PAD_Y = 16, 8  # the reader widens a line it cuts by max(6, 0.6 x its height): ~13 px here
STREAK_W, STREAK_ROWS, STREAK_DARK = 2, 0.4, 65
JOIN_SHARE, JOIN_MIN = 0.3, 6
# The page's scanner streaks: a column darker than the mean of its three neighbours on each side by STREAK_EXCESS or
# more on at least STREAK_SHARE of the page's rows where those neighbours are paper (STREAK_PAPER_ROWS rows or more).
STREAK_EXCESS, STREAK_SHARE, STREAK_PAPER_ROWS = 3.0, 0.5, 300
# In a box, a page streak's pixels are those no darker than the streak above and below the print (STREAK_OUT_ROWS rows
# or more of it) by more than STREAK_TOL: a pen or pencil mark on the streak is darker and still counts.
STREAK_TOL, STREAK_OUT_ROWS = 15, 6
KEYS = ("extra", "missing", "darker", "lighter", "joined")


def paper_level(gray: np.ndarray) -> float:
    sample = gray[::2, ::2] if gray.size > 20000 else gray
    cum = np.cumsum(np.bincount(sample.ravel(), minlength=256))
    return float(np.searchsorted(cum, max(1, int(0.85 * cum[-1]))))


def prepare(gray: np.ndarray, streaks: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """A box made ready for comparing. ``streaks``: the box's columns on a scanner streak (``crop_streaks``)."""
    g = np.asarray(gray)
    if g.ndim == 3:
        g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
    paper = paper_level(g)
    dark = np.clip(paper - g.astype(np.float32), 0, 255)
    any_ink = (dark >= ANY_DARK).astype(np.uint8)
    strong = (dark >= STRONG_DARK).astype(np.uint8)
    level = float(np.percentile(dark[strong > 0], 90)) if strong.any() else 255.0
    norm = np.clip(dark / max(level, 120.0), 0, 1).astype(np.float32)
    out: Dict[str, Any] = {"paper": paper, "any": any_ink, "strong": strong, "norm": norm, "dark": dark.astype(np.uint8),
                           "box": None, "strong_px": 0, "streaks": None}
    if streaks is not None and len(streaks) == g.shape[1] and np.any(streaks):
        out["streaks"] = np.asarray(streaks, bool)
    n, _lab, st, _ = cv2.connectedComponentsWithStats(strong, 8)
    keep = [k for k in range(1, n) if st[k, 4] >= 4]
    if keep:
        x0 = min(int(st[k, 0]) for k in keep)
        y0 = min(int(st[k, 1]) for k in keep)
        x1 = max(int(st[k, 0] + st[k, 2]) for k in keep)
        y1 = max(int(st[k, 1] + st[k, 3]) for k in keep)
        out["box"] = (x0, y0, x1, y1)
        out["strong_px"] = int(strong.sum())
        out["signature"] = cv2.resize(strong[y0:y1, x0:x1].astype(np.float32), (32, 8), interpolation=cv2.INTER_AREA).ravel()
    return out


def with_streaks(prepared: Dict[str, Any], streaks: Optional[np.ndarray]) -> Dict[str, Any]:
    """``prepare(gray, streaks)`` for a box already made ready without them (``prepared = prepare(gray)``): the same
    dict, its streak columns set by ``prepare``'s own rule (nothing else in it depends on them). The parts of a
    comparison that depend on the box alone (``_new_part``) do not depend on its streaks either: they are shared; the
    verdicts remembered for it (``SAME_MEMO``) are not, a verdict with the streaks may differ."""
    out = dict(prepared)
    out.pop(SAME_MEMO, None)
    out["streaks"] = None
    if streaks is not None and len(streaks) == prepared["any"].shape[1] and np.any(streaks):
        out["streaks"] = np.asarray(streaks, bool)
    return out


# Kept in a box's own dict while it is compared (one sheet's box, in one sheet's thread): what the comparisons with it
# share, made once (NEW_PARTS), and the verdicts already given for it per print (SAME_MEMO, print_library.match). They go
# with the box when its sheet is done, never with a stored print (``kept``): bounded by one box's comparisons.
NEW_PARTS, SAME_MEMO = "_parts", "_same"


def kept(prepared: Dict[str, Any]) -> Dict[str, Any]:
    """What a stored print keeps (no page context: its streaks are not needed once stored; nor what its comparisons as a
    new box shared or remembered)."""
    return {k: v for k, v in prepared.items() if k not in ("streaks", NEW_PARTS, SAME_MEMO)}


def _new_part(new: Dict[str, Any], name: str, make) -> Any:
    """A part of a comparison that depends on the new box alone, made at its first comparison and used by the others."""
    parts = new.get(NEW_PARTS)
    if parts is None:
        parts = new[NEW_PARTS] = {}
    got = parts.get(name)
    if got is None:
        got = parts[name] = make()
    return got


# -------------------------------------------------------------------------------------------------- placing

def _subpixel(res: np.ndarray, loc) -> Tuple[float, float]:
    x, y = loc
    fx = fy = 0.0
    if 0 < x < res.shape[1] - 1:
        a, b, c = res[y, x - 1], res[y, x], res[y, x + 1]
        d = a - 2 * b + c
        fx = float(np.clip(0.5 * (a - c) / d, -0.5, 0.5)) if d < 0 else 0.0
    if 0 < y < res.shape[0] - 1:
        a, b, c = res[y - 1, x], res[y, x], res[y + 1, x]
        d = a - 2 * b + c
        fy = float(np.clip(0.5 * (a - c) / d, -0.5, 0.5)) if d < 0 else 0.0
    return fx, fy


def _match(hay: np.ndarray, tmpl: np.ndarray, pad_y: int, pad_x: int):
    hay_p = cv2.copyMakeBorder(hay, pad_y, pad_y, pad_x, pad_x, cv2.BORDER_CONSTANT, value=0)
    if hay_p.shape[0] < tmpl.shape[0] or hay_p.shape[1] < tmpl.shape[1] or tmpl.size == 0:
        return None
    res = cv2.matchTemplate(hay_p, tmpl, cv2.TM_CCORR_NORMED)
    _mn, score, _ml, loc = cv2.minMaxLoc(res)
    fx, fy = _subpixel(res, loc)
    return loc[0] - pad_x + fx, loc[1] - pad_y + fy, float(score)


def _warp(img: np.ndarray, dx: float, dy: float, shape, interp=cv2.INTER_LINEAR) -> np.ndarray:
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(img, m, (shape[1], shape[0]), flags=interp, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def place(new: Dict[str, Any], ex: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Shifts (per piece of PIECE columns of the new box) that put the stored print on the new one's."""
    if ex["box"] is None or new["box"] is None:
        return None
    x0, y0, x1, y1 = ex["box"]
    H, W = ex["norm"].shape
    tx0, ty0, tx1, ty1 = max(0, x0 - MARGIN), max(0, y0 - MARGIN), min(W, x1 + MARGIN), min(H, y1 + MARGIN)
    tmpl = ex["norm"][ty0:ty1, tx0:tx1]
    long_line = x1 - x0 > 2 * PIECE
    if long_line:  # found at half size; each piece is then placed at full size (+-3 px)
        half = lambda im: cv2.resize(im, (max(1, im.shape[1] // 2), max(1, im.shape[0] // 2)), interpolation=cv2.INTER_AREA)
        got = _match(half(new["norm"]), half(tmpl), min(6, (ty1 - ty0) // 4), min(16, (tx1 - tx0) // 8))
        if got is not None:
            got = (2 * got[0], 2 * got[1], got[2])
    else:
        got = _match(new["norm"], tmpl, min(12, (ty1 - ty0) // 2), min(32, (tx1 - tx0) // 4))
    if got is None:
        return None
    gx, gy, score = got[0] - tx0, got[1] - ty0, got[2]
    shifts = [(0, new["norm"].shape[1], gx, gy)]
    if long_line:
        shifts = []
        for px in range(tx0, tx1, PIECE):
            pe = min(tx1, px + PIECE)
            if pe - px < 40:
                if shifts:
                    a, _b, sx, sy = shifts[-1]
                    shifts[-1] = (a, int(round(pe + gx)) + 1, sx, sy)
                continue
            t2 = ex["norm"][ty0:ty1, px:pe]
            if t2.max() <= 0:
                continue
            nx0 = int(np.floor(px + gx)) - 3
            ny0 = int(np.floor(ty0 + gy)) - 3
            region = np.zeros((t2.shape[0] + 6, t2.shape[1] + 6), np.float32)
            sy0, sx0 = max(0, ny0), max(0, nx0)
            sy1, sx1 = min(new["norm"].shape[0], ny0 + region.shape[0]), min(new["norm"].shape[1], nx0 + region.shape[1])
            if sy1 > sy0 and sx1 > sx0:
                region[sy0 - ny0:sy1 - ny0, sx0 - nx0:sx1 - nx0] = new["norm"][sy0:sy1, sx0:sx1]
            res = cv2.matchTemplate(region, t2, cv2.TM_CCORR_NORMED)
            _mn, _sc, _ml, loc = cv2.minMaxLoc(res)
            fx, fy = _subpixel(res, loc)
            sx = nx0 + loc[0] + fx - px
            sy = ny0 + loc[1] + fy - ty0
            a = 0 if not shifts else shifts[-1][1]
            shifts.append((a, int(round(pe + sx)), sx, sy))
        if not shifts:
            shifts = [(0, new["norm"].shape[1], gx, gy)]
        shifts[-1] = (shifts[-1][0], new["norm"].shape[1], shifts[-1][2], shifts[-1][3])
    return {"shifts": shifts, "score": score, "dx": gx, "dy": gy}


# -------------------------------------------------------------------------------------------------- comparing

def _pieces(mask: np.ndarray) -> int:
    if not mask.any():
        return 0
    n, _lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    areas = st[1:, 4]
    return int(areas[areas >= SPECK].sum())


def _joined(new_any: np.ndarray, ex_any: np.ndarray) -> int:
    n_ex, ex_lab, ex_st, _ = cv2.connectedComponentsWithStats(ex_any.astype(np.uint8), 8)
    if n_ex <= 2:
        return 0
    _n_new, new_lab = cv2.connectedComponents(new_any.astype(np.uint8), 8)
    both = (ex_lab > 0) & (new_lab > 0)
    if not both.any():
        return 0
    # The (new piece, stored piece) pairs and their pixels: one integer key per pair (new * n_ex + stored), the same
    # pairs in the same order as a row-wise unique of the pairs, without its structured view (WP-F cap study).
    keys = new_lab[both].astype(np.int64) * n_ex + ex_lab[both]
    uniq, counts = np.unique(keys, return_counts=True)
    areas = ex_st[:, cv2.CC_STAT_AREA]
    el = uniq % n_ex
    ok = (areas[el] >= JOIN_MIN) & (counts >= JOIN_SHARE * areas[el])
    if not ok.any():
        return 0
    _nl, per_new = np.unique(uniq[ok] // n_ex, return_counts=True)
    return int((per_new[per_new > 1] - 1).sum())


def _page_streak_pixels(new: Dict[str, Any], print_rows: Tuple[int, int]) -> np.ndarray:
    """The pixels of the page's own streaks (``page_streaks``) in a box: in each column on a streak (and the one each
    side), the faint ink no darker than the streak itself, as the box shows it above and below the print (its median
    there, plus STREAK_TOL). A mark on the streak is darker than the streak: it still counts. A column darker there
    than STREAK_DARK (a printed line down the page, not a streak) leaves nothing out."""
    page = np.asarray(new["streaks"], bool)
    cols = np.flatnonzero(np.convolve(page.astype(np.int8), np.ones(3, np.int8), mode="same") > 0)
    dark = new["dark"]
    out = np.zeros(dark.shape, np.uint8)
    rows = np.ones(dark.shape[0], bool)
    rows[max(0, print_rows[0] - 2):max(0, print_rows[1] + 2)] = False
    if not cols.size or rows.sum() < STREAK_OUT_ROWS:
        return out
    level = np.median(dark[rows][:, cols].astype(np.float32), axis=0)
    cols, level = cols[level <= STREAK_DARK], level[level <= STREAK_DARK]  # a faint streak only (not a printed line)
    if not cols.size:
        return out
    faint = (new["any"][:, cols] > 0) & (new["strong"][:, cols] == 0) & (dark[:, cols] <= (level + STREAK_TOL)[None, :])
    out[:, cols] = faint.astype(np.uint8)
    return out


def _upright_streaks(new: Dict[str, Any]) -> np.ndarray:
    """The box's upright lines of ink (85 % of its height or more), widened by a column each side (the new box alone)."""
    H = new["norm"].shape[0]
    upright = cv2.morphologyEx(new["any"], cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(12, int(0.85 * H)))))
    return cv2.dilate(upright, np.ones((1, 3), np.uint8))


def _faint_streaks(new: Dict[str, Any]) -> np.ndarray:
    """The faint ink of the box's narrow faint columns (a streak STREAK_W columns wide or less; the new box alone)."""
    Wd = new["norm"].shape[1]
    faint = (new["any"] > 0) & (new["dark"] < STREAK_DARK)
    cols = np.flatnonzero(faint.mean(axis=0) >= STREAK_ROWS)
    keep = np.zeros(Wd, bool)
    if cols.size:
        for run in np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1):
            if run.size <= STREAK_W:
                keep[max(0, run[0] - 1):min(Wd, run[-1] + 2)] = True
    return (keep[None, :] & (new["any"] > 0) & (new["strong"] == 0)).astype(np.uint8)


def compare(new: Dict[str, Any], ex: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The five differences (pixels) between a new box and a stored print; None when either holds no print."""
    return _differences(new, ex, early=False)


def same_print(new: Dict[str, Any], ex: Dict[str, Any]) -> bool:
    """``same(compare(new, ex))``, answered as soon as one difference is not 0 (the later ones are not measured: the
    answer cannot change; WP-F cap study)."""
    return same(_differences(new, ex, early=True))


def _differences(new: Dict[str, Any], ex: Dict[str, Any], early: bool) -> Optional[Dict[str, Any]]:
    """``compare``; ``early``: None as soon as a difference is not 0."""
    pl = place(new, ex)
    if pl is None:
        return None
    shape = new["norm"].shape
    H, Wd = shape
    ex_norm = np.zeros(shape, np.float32)
    ex_any = np.zeros(shape, np.uint8)
    ex_strong = np.zeros(shape, np.uint8)
    covered = np.zeros(shape, np.uint8)
    ones = np.ones(ex["norm"].shape, np.uint8)
    for a, b, sx, sy in pl["shifts"]:
        a, b = max(0, a), min(Wd, b)
        if b <= a:
            continue
        part = (H, b - a)
        ex_norm[:, a:b] = _warp(ex["norm"], sx - a, sy, part)
        ix, iy = int(round(sx)), int(round(sy))
        ex_any[:, a:b] = _warp(ex["any"], ix - a, iy, part, cv2.INTER_NEAREST)
        ex_strong[:, a:b] = _warp(ex["strong"], ix - a, iy, part, cv2.INTER_NEAREST)
        covered[:, a:b] = _warp(ones, ix - a, iy, part, cv2.INTER_NEAREST)
    x0, y0, x1, y1 = ex["box"]
    area = np.zeros(shape, np.uint8)
    ax0, ax1 = max(0, int(np.floor(x0 + pl["dx"])) - READ_PAD_X), min(Wd, int(np.ceil(x1 + pl["dx"])) + READ_PAD_X)
    ay0, ay1 = max(0, int(np.floor(y0 + pl["dy"])) - READ_PAD_Y), min(H, int(np.ceil(y1 + pl["dy"])) + READ_PAD_Y)
    area[ay0:ay1, ax0:ax1] = 1
    # Scanner streaks (only their faint pixels; anything as dark as the print still counts).
    streak = _new_part(new, "upright", lambda: _upright_streaks(new)) & (1 - area)
    streak = streak | _new_part(new, "faint", lambda: _faint_streaks(new))
    if new.get("streaks") is not None:
        streak = streak | _page_streak_pixels(new, (int(np.floor(y0 + pl["dy"])), int(np.ceil(y1 + pl["dy"]))))
    k = np.ones((2 * TOL + 1, 2 * TOL + 1), np.uint8)
    extra = ((new["any"] & (1 - cv2.dilate(ex_any, k))) | (new["any"] & (1 - covered))) & (1 - streak)
    out = {"extra": _pieces(extra)}
    if early and out["extra"]:
        return None
    missing = ex_strong & (1 - _new_part(new, "any_tol", lambda: cv2.dilate(new["any"], k)))
    out["missing"] = _pieces(missing)
    if early and out["missing"]:
        return None
    inner = cv2.erode(covered, np.ones((3, 3), np.uint8)) & (1 - cv2.dilate(streak, np.ones((1, 3), np.uint8)))
    sd = _new_part(new, "blur", lambda: cv2.GaussianBlur(new["norm"], (3, 3), 0.6)) - cv2.GaussianBlur(ex_norm, (3, 3), 0.6)
    sq = np.ones((2, 2), np.uint8)
    darker = cv2.morphologyEx(((sd > SHAPE_T) & (inner > 0)).astype(np.uint8), cv2.MORPH_OPEN, sq)
    out["darker"] = _pieces(darker)
    if early and out["darker"]:
        return None
    lighter = cv2.morphologyEx(((sd < -SHAPE_T) & (inner > 0)).astype(np.uint8), cv2.MORPH_OPEN, sq)
    out["lighter"] = _pieces(lighter)
    if early and out["lighter"]:
        return None
    out["joined"] = _joined(new["any"] & (1 - streak), ex_any)
    out.update(dx=round(float(pl["dx"]), 2), dy=round(float(pl["dy"]), 2))
    return out


def same(difference: Optional[Dict[str, Any]]) -> bool:
    return difference is not None and all(difference[key] == 0 for key in KEYS)


# -------------------------------------------------------------------------------------------------- scanner streaks

def page_streaks(page: np.ndarray) -> np.ndarray:
    """Columns of a grey scan darker than their neighbours down the whole page (a scanner's streak): per column, on
    the rows where the three columns each side are paper, the share of rows where it is darker by STREAK_EXCESS."""
    g = np.asarray(page, np.float32)
    if g.ndim == 3:
        g = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
    total = cv2.boxFilter(g, -1, (7, 1), normalize=False, borderType=cv2.BORDER_REPLICATE)
    neighbours = (total - g) / 6.0
    paper = paper_level(g.astype(np.uint8))
    paper_rows = neighbours >= paper - 12.0
    darker = paper_rows & (neighbours - g >= STREAK_EXCESS)
    counted = paper_rows.sum(axis=0)
    share = np.divide(darker.sum(axis=0), np.maximum(counted, 1))
    return (counted >= STREAK_PAPER_ROWS) & (share >= STREAK_SHARE)


def crop_streaks(streaks: np.ndarray, page_to_original: np.ndarray, rect: Sequence[float], width: int) -> np.ndarray:
    """The columns of a box's picture (``width`` px, cut from page rectangle ``rect``) that lie on a page streak."""
    x, y, w, h = [float(v) for v in rect]
    xs = x + (np.arange(width) + 0.5) * (w / max(1, width))
    pts = np.stack([xs, np.full(width, y + h / 2.0), np.ones(width)])
    scan = np.asarray(page_to_original, float) @ pts
    sx = np.floor(scan[0] / scan[2]).astype(int)  # the scan column the box column's middle falls in
    out = np.zeros(width, bool)
    inside = (sx >= 0) & (sx < len(streaks))
    out[inside] = np.asarray(streaks, bool)[sx[inside]]
    return out


# -------------------------------------------------------------------------------------------------- which values

# A print whose characters are this tall (px, the median height of its pieces of print in the template's picture) or
# taller shows a one-character change as a solid patch the comparison sees: on the owner's sheets the class, section and
# serial (34 px) differ from their nearest other print by 17 px or more, while the school code and the class / section /
# serial code (20-21 px, bold digits) show a 6 against an 8 as 4 px the comparison cannot see from a re-scan's rims.
LETTER_MIN = 30
# A smaller print is allowed only as a line of this many words or more (a title, as the subject): different titles
# differ in whole words. A short code differs from another in one character.
WORDS_MIN = 3
WORD_GAP = 8  # px of paper between two words of the print


def letters(reference: np.ndarray) -> Dict[str, Any]:
    """The print in the template's picture of a box: ``{"height": median letter height or None, "words": n}``."""
    g = np.asarray(reference)
    if g.ndim == 3:
        g = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY)
    p = prepare(g)
    if p["box"] is None:
        return {"height": None, "words": 0}
    n, _lab, st, _ = cv2.connectedComponentsWithStats(p["strong"], 8)
    heights = [int(st[k, 3]) for k in range(1, n) if st[k, 4] >= 8 and st[k, 3] >= 5]
    height = float(np.median(heights)) if heights else None
    cols = np.flatnonzero(p["strong"].any(axis=0))
    # A space between words is wide against the letters (the owner's subject: 9-13 px at 22 px letters, letters 3-5 px
    # apart); a narrow letter's own margins (a "1") are not a space.
    gap = max(WORD_GAP, 0.4 * height) if height else WORD_GAP
    words = 1 + int(((np.diff(cols) - 1) >= gap).sum()) if cols.size else 0
    return {"height": height, "words": words}


def admission(name: str, kind: str, reference: Optional[np.ndarray]) -> Dict[str, Any]:
    """May a printed value be read once and reused (ADR-061)? ``{"ok", "reason", "height", "words"}``. Names never
    (they differ from sheet to sheet); a box whose template picture shows no print never; otherwise when its letters
    are LETTER_MIN px tall or more, or it is a line of WORDS_MIN words or more."""
    if kind == "name" or "name" in str(name).casefold():
        return {"ok": False, "reason": "Names differ from sheet to sheet: they are always read.", "height": None, "words": 0}
    if reference is None or not np.asarray(reference).size:
        return {"ok": False, "reason": "The template has no picture of this box to compare prints with.", "height": None, "words": 0}
    found = letters(reference)
    if found["height"] is None:
        return {"ok": False, "reason": "The template's picture shows no print in this box.", **found}
    if found["height"] >= LETTER_MIN or found["words"] >= WORDS_MIN:
        return {"ok": True, "reason": "", **found}
    return {"ok": False, "reason": (f"Its print is too small ({found['height']:.0f} px letters) for CRATOR to tell one character "
                                    f"from another reliably: it is always read."), **found}
