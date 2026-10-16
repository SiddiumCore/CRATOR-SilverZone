"""Drawer units on synthetic sheets: zones, detection, grid fitting, kinds."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from src.drawer import DrawerError, NoBubblesFound, autodetect_page, detect_bubbles, fit_grid, propose_field, snap_zone
from src.drawer.bubbles import infer_kind
from src.drawer.codes import find_codes

zxingcpp = pytest.importorskip("zxingcpp")


def blank_page(width=1240, height=1760):
    return np.full((height, width, 3), 250, dtype=np.uint8)


def paste_code(page, text, fmt, x, y, scale):
    symbol = np.array(zxingcpp.create_barcode(text, fmt).to_image(scale=scale))
    if symbol.ndim == 3:
        symbol = cv2.cvtColor(symbol, cv2.COLOR_RGB2GRAY)
    h, w = symbol.shape
    page[y : y + h, x : x + w] = cv2.cvtColor(symbol, cv2.COLOR_GRAY2BGR)
    # Return the printed (dark) extent; the rendered image has a quiet zone.
    ys, xs = np.nonzero(symbol < 128)
    return x + int(xs.min()), y + int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def draw_grid(page, origin, rows, cols, row_gap, col_gap, radius, color=(40, 40, 40), thickness=2,
              filled=(), glyphs=None):
    centres = []
    for r in range(rows):
        for c in range(cols):
            cx = int(round(origin[0] + c * col_gap))
            cy = int(round(origin[1] + r * row_gap))
            if (r, c) in filled:
                cv2.circle(page, (cx, cy), radius, (30, 30, 30), -1)
            else:
                cv2.circle(page, (cx, cy), radius, color, thickness, cv2.LINE_AA)
                if glyphs is not None:
                    text = glyphs(r, c)
                    size, _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
                    cv2.putText(page, text, (cx - size[0] // 2, cy + size[1] // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                                color, 1, cv2.LINE_AA)
            centres.append((cx, cy))
    return centres


# ---------------------------------------------------------------------------
# Zones
# ---------------------------------------------------------------------------


def test_read_code_uses_the_zone_barcode_type():
    # FINDINGS F31: the Drawer's Read code sends the zone's Barcode type now; Code 39 Extended then reads its value.
    page = blank_page()
    x, y, w, h = paste_code(page, "Q+A-+X", zxingcpp.BarcodeFormat.Code39, 300, 300, 3)
    rect = [x - 30, y - 30, w + 60, h + 60]
    assert snap_zone(page, rect, "barcode")["value"] == "Q+A-+X"
    assert snap_zone(page, rect, "barcode", symbology="code39ext")["value"] == "Qa-x"


def test_qr_zone_found_and_snapped():
    page = blank_page()
    cv2.putText(page, "SCAN ME", (880, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    x, y, w, h = paste_code(page, "CRATOR-QR-0042", zxingcpp.BarcodeFormat.QRCode, 900, 120, 6)
    zones = find_codes(page)
    assert [(z["kind"], z["name"], z["value"]) for z in zones] == [("qr", "qr_1", "CRATOR-QR-0042")]
    snapped = snap_zone(page, [x - 35, y - 30, w + 70, h + 60], "qr")
    assert snapped["ok"] and snapped["value"] == "CRATOR-QR-0042"
    sx, sy, sw, sh = snapped["rect"]
    assert abs(sx - x) <= 12 and abs(sy - y) <= 12 and abs(sw - w) <= 24 and abs(sh - h) <= 24


def test_code128_snap_and_reading_order():
    page = blank_page()
    a = paste_code(page, "ROLL-2026-A", zxingcpp.BarcodeFormat.Code128, 700, 400, 3)
    b = paste_code(page, "ROLL-2026-B", zxingcpp.BarcodeFormat.Code128, 80, 400, 3)
    c = paste_code(page, "TOP", zxingcpp.BarcodeFormat.Code128, 500, 120, 3)
    zones = find_codes(page)
    assert [z["value"] for z in zones] == ["TOP", "ROLL-2026-B", "ROLL-2026-A"]
    assert [z["name"] for z in zones] == ["barcode_1", "barcode_2", "barcode_3"]
    assert all(z["symbology"] == "code128" for z in zones)
    x, y, w, h = a
    snapped = snap_zone(page, [x - 40, y - 30, w + 80, h + 60], "barcode")
    assert snapped["value"] == "ROLL-2026-A" and snapped["symbology"] == "code128"
    sx, sy, sw, sh = snapped["rect"]
    # Tight to the bars plus the quiet zone (10 modules = 30 px here).
    assert x - 40 <= sx <= x and x + w <= sx + sw <= x + w + 40
    assert y - 12 <= sy <= y and y + h <= sy + sh <= y + h + 12


def test_zone_without_a_readable_code_keeps_its_rectangle():
    """Nothing decoded (blurred code, blank area, a code only in the margin):
    the zone stays exactly as drawn instead of growing or moving."""
    page = blank_page()
    x, y, w, h = paste_code(page, "BLURRY-1", zxingcpp.BarcodeFormat.Code128, 300, 300, 2)
    region = page[y - 10 : y + h + 10, x - 10 : x + w + 10]
    page[y - 10 : y + h + 10, x - 10 : x + w + 10] = cv2.GaussianBlur(region, (0, 0), 6)
    cv2.putText(page, "SUBJECT CODE", (300, 640), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2)
    nx, ny, nw, nh = paste_code(page, "NEXT-DOOR", zxingcpp.BarcodeFormat.Code128, 300, 700, 3)
    cases = [
        ([x - 80, y - 60, w + 160, h + 120], "barcode"),  # undecodable symbol
        ([600, 1000, 300, 80], "barcode"),  # blank paper
        ([600, 1000, 120, 120], "qr"),
        ([280, 600, 520, 60], "barcode"),  # text; a readable code just below, in the margin only
    ]
    for rect, kind in cases:
        snapped = snap_zone(page, rect, kind)
        assert not snapped["ok"] and snapped["value"] == "", (rect, snapped)
        assert snapped["rect"] == rect, (rect, snapped["rect"])
    assert snap_zone(page, [nx - 20, ny - 10, nw + 40, nh + 20], "barcode")["value"] == "NEXT-DOOR"


@pytest.mark.parametrize("joined", [True, False])
def test_icr_boxes_counted(joined):
    page = blank_page()
    x0, y0, bw, bh, n = 300, 500, 44, 54, 8
    for k in range(n):
        x = x0 + k * (bw if joined else bw + 12)
        cv2.rectangle(page, (x, y0), (x + bw, y0 + bh), (30, 30, 30), 2)
        cv2.putText(page, str((k * 3) % 10), (x + 10, y0 + 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (60, 60, 160), 2)
    right = x0 + (n - 1) * (bw if joined else bw + 12) + bw
    snapped = snap_zone(page, [x0 - 30, y0 - 25, right - x0 + 60, bh + 50], "icr")
    assert snapped["ok"] and snapped["boxes"] == n
    sx, sy, sw, sh = snapped["rect"]
    assert abs(sx - x0) <= 5 and abs(sy - y0) <= 5
    assert abs(sx + sw - right) <= 5 and abs(sy + sh - (y0 + bh)) <= 5


def test_icr_single_box_keeps_its_printed_border():
    """One large write-in box with a name in it: a long stroke touching both
    borders (the 't') must not split it, and the zone never cuts into the
    printed border, however the rectangle was drawn."""
    page = blank_page()
    x0, y0, x1, y1 = 300, 600, 760, 648
    cv2.rectangle(page, (x0, y0), (x1, y1), (60, 60, 60), 3)
    cv2.putText(page, "Kriti Singh", (330, 638), cv2.FONT_HERSHEY_SCRIPT_SIMPLEX, 1.2, (40, 40, 120), 2)
    cv2.line(page, (420, y0 - 8), (423, y1 - 1), (40, 40, 120), 3)  # the 't', through the top border
    outer = (x0 - 1, y0 - 1, x1 + 2, y1 + 2)  # printed border, end exclusive
    tight = [x0 - 1, y0 - 1, x1 - x0 + 3, y1 - y0 + 3]
    inside = [x0 + 6, y0 + 6, x1 - x0 - 12, y1 - y0 - 12]
    loose = [x0 - 30, y0 - 25, x1 - x0 + 60, y1 - y0 + 50]
    for rect in (tight, inside, loose):
        snapped = snap_zone(page, rect, "icr")
        assert snapped["ok"] and snapped["boxes"] == 1, (rect, snapped)
        sx, sy, sw, sh = snapped["rect"]
        assert sx <= outer[0] and sy <= outer[1] and sx + sw >= outer[2] and sy + sh >= outer[3], (rect, snapped["rect"])
        assert sx >= outer[0] - 4 and sy >= outer[1] - 4 and sx + sw <= outer[2] + 4 and sy + sh <= outer[3] + 4, (rect, snapped["rect"])


def test_handwriting_and_image_zones_are_clamped():
    page = blank_page()
    assert snap_zone(page, [1200, 1700, 200, 200], "handwriting") == {"rect": [1200, 1700, 40, 60]}
    assert snap_zone(page, [-50, 10, 100, 40], "image") == {"rect": [0, 10, 50, 40]}
    with pytest.raises(DrawerError):
        snap_zone(page, [10, 10, 50, 50], "signature")
    with pytest.raises(DrawerError):
        snap_zone(page, [5000, 10, 50, 50], "barcode")


# ---------------------------------------------------------------------------
# Detection and grid fitting
# ---------------------------------------------------------------------------


def test_detect_bubbles_on_a_clean_grid():
    page = blank_page()
    truth = draw_grid(page, (200, 300), 5, 4, 50, 45, 14, filled={(1, 2), (3, 0)})
    found = detect_bubbles(page, [170, 270, 240, 290])
    assert len(found) == 20
    for cx, cy in truth:
        assert min(np.hypot(b["cx"] - cx, b["cy"] - cy) for b in found) <= 1.0
    filled = {(round(b["cx"]), round(b["cy"])) for b in found if b["filled"]}
    assert len(filled) == 2


def test_pink_bubbles_detected_on_colour_channel():
    page = blank_page()
    pink = (180, 105, 235)  # BGR, light in grayscale
    draw_grid(page, (300, 400), 6, 5, 40, 40, 12, color=pink, thickness=1)
    gray_level = cv2.cvtColor(np.uint8([[pink]]), cv2.COLOR_BGR2GRAY)[0, 0]
    assert gray_level > 140
    field = propose_field(page, [270, 370, 220, 260])
    assert (field["rows"], field["cols"]) == (6, 5)
    assert field["kind"] == "mcq" and field["values"] == ["A", "B", "C", "D", "E"]
    assert abs(field["rowGap"] - 40) < 0.5 and abs(field["colGap"] - 40) < 0.5


def test_fit_grid_handles_missing_rows_and_outliers():
    bubbles = []
    for r in range(8):
        for c in range(4):
            if (r, c) in {(2, 1), (5, 3)} or r == 4:  # a whole blank row inside
                continue
            bubbles.append({"cx": 100 + c * 48.3, "cy": 200 + r * 57.2, "w": 32, "h": 34, "score": 0.9})
    bubbles.append({"cx": 100 + 1.5 * 48.3, "cy": 200 + 1.5 * 57.2, "w": 32, "h": 34, "score": 0.4})  # stray
    fit = fit_grid(bubbles, rows=8, cols=4)
    assert (fit["rows"], fit["cols"]) == (8, 4)
    assert abs(fit["colGap"] - 48.3) < 0.05 and abs(fit["rowGap"] - 57.2) < 0.05
    assert [4, 0] in fit["missing"] and [2, 1] in fit["missing"]
    assert fit["residual_px"] < 0.1
    # Box: printed 32x34 grown by the auto margin, capped below the pitch.
    assert 32 < fit["bubble"][0] <= 47 and 34 < fit["bubble"][1] <= 48
    cx = fit["origin"][0] + fit["bubble"][0] / 2.0
    cy = fit["origin"][1] + fit["bubble"][1] / 2.0
    assert abs(cx - 100) <= 0.5 and abs(cy - 200) <= 0.5
    tight = fit_grid(bubbles, rows=8, cols=4, box="tight")
    assert tight["bubble"] == [32, 34]


def test_fit_grid_rows_hint_extends_into_the_rectangle():
    bubbles = [{"cx": 100 + c * 40, "cy": 100 + r * 40, "w": 20, "h": 20} for r in range(3) for c in range(2)]
    fit = fit_grid(bubbles, rect=[80, 80, 70, 230], rows=5)
    # Extended downwards (the room is below), first centre unchanged.
    assert fit["rows"] == 5
    assert abs(fit["origin"][1] + fit["bubble"][1] / 2.0 - 100) <= 0.5
    assert fit["centres"][-1][1] == pytest.approx(260, abs=0.5)


def test_no_bubbles_raises():
    page = blank_page()
    cv2.putText(page, "HELLO WORLD", (300, 500), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    with pytest.raises(NoBubblesFound):
        propose_field(page, [100, 900, 300, 200])


# ---------------------------------------------------------------------------
# Kinds
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "rows,cols,kind,axis",
    [
        (10, 4, "mcq", "rows"),
        (25, 5, "mcq", "rows"),
        (10, 7, "id", "cols"),
        (26, 12, "alpha", "cols"),
        (1, 1, "choice", "cols"),
        (3, 1, "choice", "cols"),
        (1, 3, "choice", "rows"),
        (12, 2, "truefalse", "rows"),
        (4, 10, "integer", "rows"),
    ],
)
def test_kind_inference(rows, cols, kind, axis):
    inferred_kind, inferred_axis, values = infer_kind(rows, cols)
    assert (inferred_kind, inferred_axis) == (kind, axis)
    options = cols if axis == "rows" else rows
    assert len(values) <= options


def test_printed_digits_make_an_id_grid():
    """10 rows x 4 cols is MCQ by shape; digits repeated along each ROW
    (0 0 0 0 / 1 1 1 1 ...) reveal a roll-number grid."""
    page = blank_page()
    draw_grid(page, (300, 300), 10, 4, 40, 40, 15, glyphs=lambda r, c: str(r))
    field = propose_field(page, [270, 270, 220, 430])
    assert (field["rows"], field["cols"]) == (10, 4)
    assert (field["kind"], field["axis"]) == ("id", "cols")
    assert field["values"] == [str(d) for d in range(10)] and field["join"] is not None

    page = blank_page()
    draw_grid(page, (300, 300), 10, 4, 40, 40, 15, glyphs=lambda r, c: "ABCD"[c])
    field = propose_field(page, [270, 270, 220, 430])
    assert (field["kind"], field["axis"]) == ("mcq", "rows")


def test_kind_override_and_start_label():
    page = blank_page()
    draw_grid(page, (300, 300), 4, 5, 40, 40, 14)
    field = propose_field(page, [270, 270, 230, 190], kind="matrix", start_label=7)
    assert field["kind"] == "matrix" and field["values"] == ["P", "Q", "R", "S", "T"] and field["multi"]
    assert field["labels"]["start"] == 7 and field["name"] == "Questions 7-10"


def test_autodetect_synthetic_page_numbering():
    page = blank_page()
    for k, x in enumerate((150, 450, 750)):
        draw_grid(page, (x, 400), 10, 4, 45, 40, 13)
    draw_grid(page, (150, 1100), 10, 4, 45, 40, 13)
    draw_grid(page, (1000, 300), 10, 6, 36, 36, 12, glyphs=lambda r, c: str(r))
    result = autodetect_page(page)
    kinds = sorted((f["kind"], f["rows"], f["cols"]) for f in result["fields"])
    assert kinds == [("id", 10, 6), ("mcq", 10, 4), ("mcq", 10, 4), ("mcq", 10, 4), ("mcq", 10, 4)]
    mcq = sorted((f for f in result["fields"] if f["kind"] == "mcq"), key=lambda f: f["labels"]["start"])
    # Column-major numbering: the left column band (x=150: top then bottom) first.
    assert [(f["origin"][0] // 100, f["labels"]["start"]) for f in mcq] == [(1, 1), (1, 11), (4, 21), (7, 31)]


def test_autodetect_designed_sheet_extras():
    """Designed sheets: the write-in boxes above a roll-number grid and the
    'WRONG' marking examples (tick, cross, dot in a circle) are not fields; a
    numeric answer keeps its +/- sign column."""
    page = blank_page()
    draw_grid(page, (150, 400), 10, 4, 45, 40, 13)
    draw_grid(page, (450, 400), 10, 4, 45, 40, 13)
    for c in range(6):  # roll number: one write-in box above each digit column
        cx = 820 + c * 36
        cv2.rectangle(page, (cx - 14, 222), (cx + 14, 262), (40, 40, 40), 2)
    draw_grid(page, (820, 300), 10, 6, 36, 36, 12, glyphs=lambda r, c: str(r))
    cv2.putText(page, "WRONG", (150, 1000), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 40, 40), 2)
    for cx in (270, 310, 350):
        cv2.circle(page, (cx, 992), 13, (40, 40, 40), 2, cv2.LINE_AA)
    cv2.polylines(page, [np.array([[264, 992], [268, 997], [276, 986]])], False, (30, 30, 30), 2)  # tick
    cv2.line(page, (305, 987), (315, 997), (30, 30, 30), 2)  # cross
    cv2.line(page, (315, 987), (305, 997), (30, 30, 30), 2)
    cv2.circle(page, (350, 992), 4, (30, 30, 30), -1)  # dot
    draw_grid(page, (700, 1100), 2, 1, 36, 36, 12, glyphs=lambda r, c: "+-"[r])  # numeric: sign column
    draw_grid(page, (736, 1100), 10, 4, 36, 36, 12, glyphs=lambda r, c: str(r))  # ... and four digits
    result = autodetect_page(page)
    kinds = sorted((f["kind"], f["rows"], f["cols"]) for f in result["fields"])
    assert kinds == [("id", 10, 6), ("mcq", 10, 4), ("mcq", 10, 4), ("numeric", 10, 5)]
    numeric = next(f for f in result["fields"] if f["kind"] == "numeric")
    assert numeric["values"] == [["+", "-"]] + [[str(d) for d in range(10)]] * 4
    assert numeric["axis"] == "cols" and numeric["join"] is not None
    assert abs(numeric["origin"][0] + numeric["bubble"][0] / 2.0 - 700) <= 1.5
