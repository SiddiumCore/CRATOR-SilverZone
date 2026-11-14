"""Is a printed box the same print as one already read, with nothing written on it? (src/generic/print_compare.py,
ADR-061). Invented prints only, rendered at the sizes of the owner's sheets (150 dpi, one pixel per template unit) and
"re-scanned" (a shift of a fraction of a pixel and a few pixels, blur, noise, paper and ink a little lighter or darker).

The comparison must call every re-scan of a print the same, and call different: another print one character apart,
and every change a person makes, in every ink (black, blue and red pen, light red, pencil, faint pencil), among them the
shapes that once got through (a pale stroke from one character into the next across a 2-3 px gap)."""

from __future__ import annotations

import numpy as np
import cv2
import pytest

from src.generic import print_compare as pc

INKS = {"black": 40, "blue": 75, "red": 98, "light_red": 170, "pencil": 150, "faint_pencil": 180}
# (ink paler than grey 195 on white is not ink to the comparison: the printed check's pencil starts at grey 190, and a
# scan's blur makes a thin line paler still)
BIG = dict(font=cv2.FONT_HERSHEY_DUPLEX, scale=1.25, thick=3, size=(60, 120))  # 34 px digits (class, serial)
TITLE = dict(font=cv2.FONT_HERSHEY_SIMPLEX, scale=0.75, thick=2, size=(42, 760))  # a line of words, 22 px letters
CODE = dict(font=cv2.FONT_HERSHEY_DUPLEX, scale=0.7, thick=2, size=(46, 170))  # small bold code, 20 px digits


def render(text: str, style: dict, x: int = 8, y: int = None) -> np.ndarray:
    """Printed text, letter by letter with at least 3 px of paper between letters (as on the owner's sheets: the
    narrowest tenth of the gaps in his subject line is 3 px; OpenCV's own spacing lets letters touch)."""
    h, w = style["size"]
    img = np.full((h, w), 255, np.uint8)
    (_tw, th), _ = cv2.getTextSize(text or "X", style["font"], style["scale"], style["thick"])
    y = y if y is not None else (h + th) // 2
    for ch in text:
        (cw, _ch), _ = cv2.getTextSize(ch, style["font"], style["scale"], style["thick"])
        if ch != " ":
            cv2.putText(img, ch, (x, y), style["font"], style["scale"], 20, style["thick"], cv2.LINE_AA)
        x += cw + 3
    return img


def rescan(img: np.ndarray, seed: int, move: int = 6) -> np.ndarray:
    """The same paper scanned again: moved by a few pixels and a fraction, blurred, noisy, a little lighter or darker."""
    rng = np.random.default_rng(seed)
    dx, dy = rng.uniform(-move, move), rng.uniform(-move / 3, move / 3)
    m = np.float32([[1, 0, dx], [0, 1, dy]])
    out = cv2.warpAffine(img.astype(np.float32), m, (img.shape[1], img.shape[0]), flags=cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    out = cv2.GaussianBlur(out, (3, 3), rng.uniform(0.4, 0.8))
    out = 255 - (255 - out) * rng.uniform(0.9, 1.05) - rng.uniform(0, 6)  # ink weight and paper a little different
    out = out + rng.normal(0, 2.5, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8)


def same(a: np.ndarray, b: np.ndarray, streaks=None) -> bool:
    return pc.same(pc.compare(pc.prepare(a, streaks), pc.prepare(b)))


def pieces(img: np.ndarray):
    """The print's pieces (characters) left to right: (x0, y0, x1, y1)."""
    strong = ((255 - img.astype(np.int16)) >= 100).astype(np.uint8)
    n, _l, st, _ = cv2.connectedComponentsWithStats(strong, 8)
    return sorted((int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, a in st[1:n] if a >= 8)


# ---------------------------------------------------------------------------------------------- the same print


@pytest.mark.parametrize("text, style", [("006", BIG), ("A", BIG), ("12", BIG),
                                         ("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)])
def test_every_rescan_of_a_print_is_the_same_print(text, style):
    paper = render(text, style)
    stored = rescan(paper, 1)
    for seed in range(2, 22):
        assert same(rescan(paper, seed), stored), seed


def test_a_box_without_print_is_never_the_same():
    blank = np.full((60, 120), 250, np.uint8)
    assert pc.compare(pc.prepare(blank), pc.prepare(rescan(render("006", BIG), 1))) is None
    assert not pc.same(None)


# ---------------------------------------------------------------------------------------------- other prints


@pytest.mark.parametrize("a, b", [("006", "008"), ("001", "007"), ("003", "008"), ("005", "006"), ("009", "008"),
                                  ("10", "16"), ("A", "B"), ("C", "G"), ("E", "F"), ("O", "Q"), ("P", "R")])
def test_one_character_apart_is_never_the_same_in_large_print(a, b):
    stored = rescan(render(a, BIG), 1)
    for seed in range(2, 8):
        assert not same(rescan(render(b, BIG), seed), stored), (a, b, seed)


@pytest.mark.parametrize("b", ["ZOLVIC-BRANDEL OLYMPIAD OF TESTIMG", "ZOLVIC-BRANDEL OLYMPIAD OF TRIALS",
                               "ZOLVIC-BRANDLE OLYMPIAD OF TESTING", "QUARVEN-BRANDEL OLYMPIAD OF TESTING"])
def test_another_title_is_never_the_same(b):
    stored = rescan(render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE), 1)
    for seed in range(2, 6):
        assert not same(rescan(render(b, TITLE), seed), stored), (b, seed)


# ---------------------------------------------------------------------------------------------- what a person does


def _changes(img: np.ndarray, ink: int):
    """Every change, drawn on the print: (name, picture)."""
    p = pc.prepare(img)
    x0, y0, x1, y1 = p["box"]
    h = y1 - y0
    out = []
    # A pen line is 2-3 px wide at 150 dpi, a pencil line 2-3 px; 1 px only for the dark inks (a pale 1 px line is paler
    # than paper's own noise after a scan, and the reader does not see it either).
    widths = (1, 2, 3, 5) if ink <= 100 else (2, 3, 5)
    several = len(pieces(img)) > 1  # on a single letter a slant or a wave runs along the letter's own stroke
    for t in widths:
        for frac in (0.35, 0.5, 0.65):
            yy = int(y0 + frac * h)
            a = img.copy(); cv2.line(a, (max(0, x0 - 6), yy), (x1 + 6, yy), ink, t); out.append((f"strike {t}px at {frac}", a))
        if several:
            a = img.copy(); cv2.line(a, (max(0, x0 - 6), y1), (x1 + 6, y0), ink, t); out.append((f"slant {t}px", a))
    if several:
        pts = np.array([[x0 - 6 + k, int(y0 + h / 2 + (h / 4) * np.sin(k / 9.0))] for k in range(0, x1 - x0 + 12, 3)], np.int32)
        a = img.copy(); cv2.polylines(a, [pts], False, ink, 2); out.append(("wavy", a))
    for (cx0, cy0, cx1, cy1) in pieces(img)[:3]:
        for length in (4, 6, 8, 10):
            a = img.copy(); cv2.line(a, (cx1 - 1, cy0 + (cy1 - cy0) * 2 // 3), (cx1 - 1 + length - 1, cy0 + (cy1 - cy0) * 2 // 3), ink, 2)
            out.append((f"stroke {length}px", a))
        a = img.copy(); cv2.rectangle(a, (cx0 + 1, max(0, cy0 - 5)), (cx0 + 4, max(0, cy0 - 2)), ink, -1); out.append(("dot", a))
        a = img.copy(); cv2.ellipse(a, ((cx0 + cx1) // 2, (cy0 + cy1) // 2), ((cx1 - cx0) // 2 + 4, (cy1 - cy0) // 2 + 3), 0, 0, 360, ink, 2)
        out.append(("circle", a))
    a = img.copy(); cv2.polylines(a, [np.array([[x1 - 10, y0 + h // 2], [x1 - 5, y1], [x1 + 8, y0]], np.int32)], False, ink, 2); out.append(("tick", a))
    if img.shape[1] - x1 > 50:
        a = img.copy(); cv2.putText(a, "NEW", (x1 + 6, y1), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.6, ink, 2, cv2.LINE_AA); out.append(("written beside", a))
    a = img.copy(); cv2.putText(a, "QUARVEN", (x0 + (x1 - x0) // 4, y0 + int(0.8 * h)), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 0.7, ink, 2, cv2.LINE_AA)
    out.append(("written across", a))
    return out


def _no_ink_changes(img: np.ndarray):
    p = pc.prepare(img)
    x0, y0, x1, y1 = p["box"]
    paper = int(p["paper"])
    cs = pieces(img)
    out = []
    a = img.copy(); cv2.rectangle(a, (x0 - 2, y0 - 2), (x1 + 2, y1 + 2), paper, -1); out.append(("whitener all", a))
    a = img.copy(); cv2.rectangle(a, cs[0][:2], cs[0][2:], paper, -1); out.append(("whitener one character", a))
    sticker = img.copy(); cv2.rectangle(sticker, (x0 - 2, y0 - 2), (x1 + 2, y1 + 2), 252, -1)
    cv2.putText(sticker, "QUARVEN", (x0, y1), cv2.FONT_HERSHEY_DUPLEX, 0.6, 20, 2, cv2.LINE_AA); out.append(("sticker", sticker))
    return out


@pytest.mark.parametrize("ink", sorted(INKS))
@pytest.mark.parametrize("text, style", [("006", BIG), ("A", BIG), ("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)])
def test_every_change_a_person_makes_is_seen_in_every_ink(text, style, ink):
    paper = render(text, style)
    stored = rescan(paper, 1)
    missed = [name for name, changed in _changes(paper, INKS[ink]) if same(rescan(changed, 7), stored)]
    assert not missed, missed


@pytest.mark.parametrize("text, style", [("006", BIG), ("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)])
def test_whitener_and_stickers_are_seen(text, style):
    paper = render(text, style)
    stored = rescan(paper, 1)
    missed = [name for name, changed in _no_ink_changes(paper) if same(rescan(changed, 9), stored)]
    assert not missed, missed


@pytest.mark.parametrize("ink", sorted(INKS))
def test_a_stroke_bridging_two_characters_across_a_narrow_gap_is_seen(ink):
    """The 17 harmful boxes of the harm measure: a pale stroke from a hyphen or a word's last letter into the next
    character across a 2-3 px gap made the model read an "I" as "!" or drop a space."""
    paper = render("ZOLVIC-INDRAL OLYMPIAD", TITLE)
    stored = rescan(paper, 1)
    cs = pieces(paper)
    gaps = [(a, b) for a, b in zip(cs, cs[1:]) if 1 <= b[0] - a[2] <= 4]
    assert gaps  # the print has characters 1-4 px apart
    for length in (6, 8, 10):
        for a, b in gaps[:6]:
            changed = paper.copy()
            yy = a[1] + (a[3] - a[1]) * 2 // 3
            cv2.line(changed, (a[2] - 2, yy), (a[2] - 2 + length, yy), INKS[ink], 2)
            assert not same(rescan(changed, 11), stored), (ink, length, a, b)


# ---------------------------------------------------------------------------------------------- the known limit


def _letter(img: np.ndarray, k: int):
    """The k-th piece of strong print, left to right, in a scanned box: (x0, y0, x1, y1)."""
    strong = ((255 - img.astype(np.int16)) >= 100).astype(np.uint8)
    n, _l, st, _ = cv2.connectedComponentsWithStats(strong, 8)
    return sorted((int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, a in st[1:n] if a >= 8)[k]


@pytest.mark.parametrize("ink", ["black", "red", "pencil"])
def test_known_limit_a_hairline_traced_exactly_on_a_letters_edge_is_not_seen_two_px_away_it_is(ink):
    """KNOWN LIMIT (ADR-061; task master's ruling of 14 November 2026), written down so that nobody "fixes" it by
    weakening something else. A 1 px line drawn exactly on the edge of a printed letter's stem, over the letter's
    height, changes no letter and lies inside what two scans of the same print differ by: the comparison calls it the
    same print (EXPECTED: same). On the owner's sheets such a line made the model drop a space on 5 boxes of 835; the
    reused text is the print's own. The limit is that narrow: the same line 2 px or more from the stem is seen
    (EXPECTED: different), in every ink. If this test ever fails on its first half, the comparison has changed what it
    sees along a letter's edge: measure the subject's reuse on real re-scans before accepting it."""
    paper = render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)
    stored = rescan(paper, 1)
    for seed in range(2, 14):
        scanned = rescan(paper, seed)
        x0, y0, _x1, y1 = _letter(scanned, 2)  # the "L" of the first word: an upright stem on its left
        on_edge, away = scanned.copy(), scanned.copy()
        cv2.line(on_edge, (x0, y0), (x0, y1 - 1), INKS[ink], 1)
        assert same(on_edge, stored), (ink, seed)  # the known limit
        for gap in (2, 3):
            cv2.line(away, (x0 - gap, y0), (x0 - gap, y1 - 1), INKS[ink], 1)
            assert not same(away, stored), (ink, seed, gap)
            away = scanned.copy()


# ---------------------------------------------------------------------------------------------- scanner streaks


def _page_with_streak(column: int, rows: slice, darker: int) -> np.ndarray:
    rng = np.random.default_rng(3)
    page = np.clip(rng.normal(246, 2.0, (1000, 400)), 0, 255)
    page[rows, column] -= darker
    return np.clip(page, 0, 255).astype(np.uint8)


def test_a_streak_down_the_page_is_found_and_a_short_line_is_not():
    assert np.flatnonzero(pc.page_streaks(_page_with_streak(120, slice(0, 1000), 8))).tolist() == [120]
    assert not pc.page_streaks(_page_with_streak(120, slice(400, 460), 60)).any()


def _streaked(paper: np.ndarray, col: int, darker: float, width: int = 3) -> np.ndarray:
    """A re-scan with a streak ``width`` columns wide down the box (darker by ``darker``), float."""
    out = rescan(paper, 4).astype(np.float32)
    out[:, col - width // 2:col - width // 2 + width] -= darker
    return np.clip(out, 0, 255)


def _marks(paper: np.ndarray, col: int, width: int = 3) -> np.ndarray:
    marks = np.zeros(paper.shape[1], bool)
    marks[col - width // 2:col - width // 2 + width] = True
    return marks


def test_a_scanner_streak_through_the_print_is_not_ink_but_a_pencil_line_is():
    paper = render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)
    stored = rescan(paper, 1)
    col = 300
    streaked = _streaked(paper, col, 62).astype(np.uint8)  # three streaks side by side, about grey 184
    assert same(streaked, stored, streaks=_marks(paper, col))  # the page shows them above and below the box
    assert not same(streaked, stored)  # without the page: too wide for a streak of the box alone, so it counts
    pencil = rescan(paper, 4)
    cv2.line(pencil, (col, 2), (col, paper.shape[0] - 3), INKS["pencil"], 1)
    assert not same(pencil, stored, streaks=np.zeros(paper.shape[1], bool))


@pytest.mark.parametrize("streak", [12, 62])
@pytest.mark.parametrize("ink", ["light_red", "pencil", "faint_pencil"])
@pytest.mark.parametrize("mark", ["dot", "stroke", "upright"])
def test_a_pale_mark_on_a_scanner_streak_is_still_seen(ink, mark, streak):
    """The page's streaks are left out only as dark as the box shows them above and below the print: ink on a streak
    (ink darkens what is under it) is darker and counts, also within the streak's own columns (here three streaks side
    by side, a light and a dark one)."""
    paper = render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE)
    stored = rescan(paper, 1)
    col = 300
    streaked = _streaked(paper, col, streak)
    marks = _marks(paper, col)
    assert same(streaked.astype(np.uint8), stored, streaks=marks)
    drawn = np.full(paper.shape, 255, np.uint8)
    top, bottom = [p for p in pieces(paper) if p[0] <= col + 8 and p[2] >= col - 8][0][1::2]
    if mark == "dot":
        cv2.rectangle(drawn, (col - 1, top - 6), (col + 1, top - 4), INKS[ink], -1)
    elif mark == "stroke":
        cv2.line(drawn, (col - 1, top - 5), (col + 2, top - 5), INKS[ink], 2)
    else:
        cv2.line(drawn, (col, top), (col, bottom), INKS[ink], 1)
    marked = (streaked * (drawn.astype(np.float32) / 255.0)).astype(np.uint8)
    assert not same(marked, stored, streaks=marks), (ink, mark)


def test_crop_streaks_maps_the_page_columns_into_the_box():
    streaks = np.zeros(400, bool)
    streaks[130] = True
    got = pc.crop_streaks(streaks, np.eye(3), [100, 50, 80, 20], 80)
    assert np.flatnonzero(got).tolist() == [30]


# ---------------------------------------------------------------------------------------------- which values


def test_only_large_print_or_a_line_of_words_may_be_read_once():
    assert pc.admission("Class_Printed", "text", render("006", BIG))["ok"]
    small = pc.admission("Code_Printed", "text", render("M26875", CODE))
    assert not small["ok"] and "too small" in small["reason"]
    assert pc.admission("Subject_Printed", "text", render("ZOLVIC-BRANDEL OLYMPIAD OF TESTING", TITLE))["ok"]
    assert not pc.admission("Participant_Name_Printed", "text", render("ZOLVIC BRANDEL", BIG))["ok"]
    assert not pc.admission("Anything", "name", render("006", BIG))["ok"]
    assert not pc.admission("Class_Printed", "text", np.full((60, 120), 250, np.uint8))["ok"]
    assert not pc.admission("Class_Printed", "text", None)["ok"]
