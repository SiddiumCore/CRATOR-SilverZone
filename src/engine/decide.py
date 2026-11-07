"""Decide every answer by the in-house marking policy (Second mark "Decide").

The policy is the team's decision workbook (``OMR_Junior_Senior_Decision_Workbook_Final.xlsx``,
sheet "Decision Review", column "Final Decision"; Junior and Senior alike, the correct
option ignored), plus the owner's answers for cases it does not cover: a full fill beside
a small dot or a thin slash keeps only the fill (27 October 2026); a fill beside a circle or
arc drawn in another bubble keeps only the fill, and a lone dot counts however small
(27 October 2026, after the first real batches).

- Any deliberate mark inside one bubble selects it: a fill (full, light or partial), a
  tick, a slash, a dot, a loop, a scribble or star, a circle drawn around it, erasure residue.
- A cross (two strokes crossing in the middle, and little else) over an unfilled bubble or
  a tick cancels it. A cross over a fill does not: the fill still counts. A cross that is the
  question's only mark is its answer (owner, 4 November 2026: small children answer with an X).
- With marks in several bubbles every one counts (AB, ABC, ABCD), except: beside a fill
  only another fill (not clearly lighter: an erased or half-hearted answer is left out) and
  a tick count; and without a fill, a mark much fainter than the other is left out. Three or
  more marks at least half as dark as the row's darkest all count, whatever their shape: a
  squiggle or loop in every option is ABCD (owner, 1 November 2026); erasure residue and a
  pen-rest dot beside a solid fill stay out.
- A fill left out beside the answer though nearly as dark as it, or a drawn mark that dark
  beside an answer that is not a solid fill, counts when its pencil lines are sharp and stays
  out when they are smeared as an eraser leaves them (owner, 7 November 2026: nobody reviews
  the answers any more, so the rules give every question its final answer, without flags).
- Of two letters in pencil, a mark under 60% as dark as the other is left out (owner,
  8 November 2026); three or more marks keep the rule above.
- Ink between bubbles, a fill's tail or bar running into the next bubble, and a line that
  runs straight through the bubble's surroundings (a long stroke across rows or options)
  belong to no answer of their own. A shadow or curl over the paper is not a mark.

Rows the ordinary reader settles clearly (one solid fill with every other option clean,
or every option clean) keep its answer, so ordinary sheets read exactly as before and as
fast. Every other row is decided here from what the student added to this page's own
clean print: each option's window minus the median window of the same option in the
block's clean rows (the printed ring, letters and scan level cancel out), after the
window's paper is brought back to the reference's level (a shadow over a few rows).
"""

from __future__ import annotations

import math
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import cv2
import numpy as np

# A row is settled by the ordinary reader when every option it did not mark is "quiet": its
# box at most QUIET_DARKENING grey levels darker than the column's clean level, its centre
# ink at most QUIET_INK above the column's clean share, and in its centre square
# (CENTRE_MARGIN of the box left out on each side) the mean at most QUIET_CENTRE and the
# third-darkest pixel (a small dot; one noisy pixel cannot do it) at most QUIET_LOW darker.
# A column's clean level is its CLEAN_RANK-th lightest bubble on this page; a column more
# than COLUMN_GUARD grey levels darker (or COLUMN_INK_GUARD more centre ink) than the block's
# other columns has no clean bubble (every row marked) and uses the block's level instead.
QUIET_DARKENING = 6.0
QUIET_INK = 0.01
QUIET_CENTRE = 3.0
QUIET_LOW = 30.0
CENTRE_MARGIN = 0.25
CLEAN_RANK = 3
COLUMN_GUARD = 8.0
COLUMN_INK_GUARD = 0.03
CLEAN_GUARDS = np.array([COLUMN_GUARD, COLUMN_GUARD, COLUMN_GUARD, COLUMN_INK_GUARD])  # box, centre mean, centre low, ink
# The one marked option must be mostly ink in the middle: real pen fills measure 0.76-0.85 (the
# olympiad-50 reference scan, inputs/Input_2.jpeg), crosses at most 0.53 (a heavy tick and cross 0.7).
SOLID_CENTRE_INK = 0.72
MIN_REFERENCES = 3  # clean windows needed for a reference picture
# A window whose paper (PAPER_LEVEL percentile of the print-free pixels around the bubble, within the
# collar, those under PAPER_PRINT darkness of print in the reference) is darker than the reference's is
# brightened to match, at most MAX_GAIN: scanner shadows and page curl over the last rows read as ink
# 26-33 deep otherwise (the owner's EBSR002 scans; the faintest real erasure residue there peaks at 37).
# The percentile is paper while ink covers less than its share of those pixels (a fill covers about a
# quarter), and a shadow while less than the rest of them is outside it (a shadow over one row only).
PAPER_LEVEL = 75
PAPER_PRINT = 8.0
MAX_GAIN = 1.5

# Geometry, in units of the printed ring's outer radius.
WINDOW_RADIUS = 1.6
COLLAR_RADIUS = 1.45  # strokes are followed this far out (crosses run past the ring)
CORE_RADIUS = 0.85  # a mark must put ink inside this; ink only on the ring's outer edge is not a mark
CIRCLE_BAND = (1.12, 1.6)  # where a circle drawn around the bubble runs
NEIGHBOUR_RADIUS = 1.15  # neighbouring bubbles are left out of the collar this far from their centre
RING_RETRY_BLUR = 1.5  # when the block's ring is not found, look once more on a crop softened this much
FALLBACK_RING = (0.23, 0.37)  # inner and outer radius as a share of the box, when no ring is found at all

INK_FLOOR = 25  # least darkness above the print that counts as ink (scan noise stays below 15)
INK_SHARE_OF_PEAK = 0.45  # ...or this share of the mark's own darkest ink, whichever is more
MIN_CORE_PIXELS = 12  # a dot smaller than this is dust
MIN_PIECE = 6  # loose specks of ink smaller than this (scan noise) are dropped before the shape is read
# A fill is ink deep enough (distance to paper, in outer radii) over FILL_SHARE of the core: the
# mark's strokes with SCRIBBLE_GAP gaps closed (dense scribbles) at FILL_DEPTH, or all ink at
# least FILL_INK dark at AREA_DEPTH (a light fill under a dark cross; a bold pen line is never that deep).
SCRIBBLE_GAP = 5
FILL_DEPTH = 0.28
FILL_INK = 30
AREA_DEPTH = 0.4
FILL_SHARE = 0.12
CIRCLE_COVER = 0.6  # share of directions a drawn circle must cover

KEEP_FILL = 0.7  # a fill weaker than this share of the strongest fill is left out...
SOLID_FILL = 120.0  # ...unless it is a solid fill itself (two solid fills both count)
# A loose scribble or narrow pencil fill that shades the bubble at least SCRIBBLE_FILL (mean darkness
# inside the ring) fails the fill test but is a fill for the rules beside a fill, kept only when it
# shades at least SCRIBBLE_KEEP of the row's strongest mark (no solid-fill exception). Owner's scans: a
# narrow pencil fill 91 beside a fill 106 (both count); dense small rings, blobs and scribbled-out
# crosses 106-132 beside solid fills 151-219 (left out); a scribble 129 beside a dot (the dot is left out).
SCRIBBLE_FILL = 85.0
SCRIBBLE_KEEP = 0.75
# Marks are compared by their peak (the darkest tenth of their ink): a thin pencil line is
# blurred to a light median but keeps a dark core; erasure residue has no dark core.
STROKE_BESIDE_FILL = 0.45  # a tick beside a fill counts when its peak reaches this share of the fill's darkness
STROKE_FLOOR = 70.0  # ...and at least this (residue never does)
FAINT_SHARE = 0.45  # without a fill, a mark whose peak is below this share of the darkest peak is left out
# Three or more marks whose peak is at least MANY_SHARE of the row's darkest all count, whatever the
# rules above say (owner, 1 November 2026). MBDL001, 53 rows judged by eye: squiggles and loops drawn in
# every option measure 0.50-0.97 (three loops drawn mostly outside the ring 0.27-0.49); erasure residue
# beside the refilled answer 0.17-0.55, nearly all at most 0.46 (an eraser lifts most of the graphite);
# EBSR002 pen-rest dots beside a solid pen fill mostly under 0.6, which the owner wants left out.
MANY_SHARE = 0.5
# A fill the rules leave out beside the answer, or a drawn mark beside an answer that is not a solid fill, whose
# peak is at least DOUBT_SHARE of the answer's is doubtful (``_lighter``): an erased answer or a real lighter
# one (owner, 4 November 2026: "This cannot happen as this will cause problem", MBDL0010012 Q6 and Q12;
# MBDL0010344 Q16). Below 0.5 nearly all such marks are erasure residue. A loop, ring or arc beside a solid fill
# stays out (owner, 27 October 2026: fill only), however sharp its lines; beside a fainter answer a drawn mark must
# shade its bubble at least DRAWN_SHADE (MBDL001: the loop scribbles that were real answers 42-81; single arcs,
# curls, faint circles and smeared erasures 8-39).
DOUBT_SHARE = 0.6
DRAWN_SHADE = 40.0
# The smear test (``_sharp``, owner, 7 November 2026: no review, "make the smeared test"): a doubtful mark counts
# when SMEAR_EDGE * its edge / the answer's + SMEAR_MEAN * its mean ink / the answer's + SMEAR_CRISP * its crisp
# edge reaches SMEAR_LEVEL, and stays out otherwise. An eraser smears the pencil lines: their edges soften and
# the ink thins. Edge: the mean gradient around the mark's dark part (at least half its peak), per its peak;
# crisp edge: the 90th percentile of that gradient, per its peak (``_smear``). Fitted on 154 marks of MBDL001
# judged by eye (118 real second answers, 36 erased): 93% right leaving each mark out in turn, 94% fitted. On the
# 89 doubtful MBDL001 questions: 21 of 26 erasures left out, all 27 real lighter answers kept.
SMEAR_EDGE = 1.0
SMEAR_MEAN = 1.677
SMEAR_CRISP = 0.855
SMEAR_LEVEL = 3.437
# The smear test is for pencil. Beside an answer as dark as pen (peak at least PEN_PEAK) a doubtful mark stays out:
# pen cannot be erased, so it is a scribbled-out mark, a stray stroke or a blot (EBSR002 1086: A scribbled out in
# three questions; EBSR002 0686: a blot above the bubble). Pencil answers on MBDL001 peak at most 208; pen
# answers on EBSR002, EBSR125 and RBSR018 from 224.
PEN_PEAK = 215.0
# An answer of exactly two letters whose fainter mark peaks below PAIR_SHARE of the darker one's keeps only the darker
# (owner, 8 November 2026: "60% of the darkest"; MBDL0011819 Q15, a faint smudge kept beside a ring scribble). MBDL001
# Q1-25, every such answer looked at: 24 of 11,255 answered questions, the fainter mark an erasure, a stray stroke, a
# pen-rest dot or handwriting read as a tick in about 19, a real answer in none. Not with three or more letters (the
# owner's rule of 1 November counts every mark at least half as dark; students who scribble in every option) and not
# beside a pen-dark answer (a lighter pen tick is a real one).
PAIR_SHARE = 0.6

# Lines (pen strokes) in a mark, from a projection histogram over 45 directions.
LINE_ANGLE_STEP = 4  # degrees
LINE_BIN = 2.0  # pixels
LINE_GAP = 5.0  # a stroke's ink may break for this many pixels
# A cross that cancels: the two strongest strokes, at least CROSS_MIN_ANGLE apart, each at least
# CROSS_MIN_LENGTH and together at least CROSS_MIN_TOTAL long (an X spans most of the bubble),
# slender (their total length at least CROSS_SLENDER times their mean band width: a hash's merged
# strokes are wide), meeting within CROSS_CENTRE of the centre with four arms, holding
# CROSS_EXPLAINED of the ink (a star spreads over more lines), and neither stroke within CROSS_LEVEL
# degrees of horizontal (the policy's cross is an upright X; a flat stroke belongs to a plus, a hash
# or a star). Measured on inputs/Input_1.jpeg and Input_2.jpeg, straight and skewed up to 6 degrees,
# read by the built-in template and by templates drawn on either scan: pencil crosses have total
# 2.64-3.44, slenderness from about 6.6, every stroke at least 46 degrees from horizontal; hashes and
# stars reach slenderness 6.9 but each has a stroke at most 30 degrees from horizontal; at slenderness
# 6.0 a star's two main strokes would pass. About 2% of the skewed crosses still read as a mark.
CROSS_MIN_ANGLE = 24
CROSS_MIN_LENGTH = 1.2
CROSS_MIN_TOTAL = 2.6
CROSS_SLENDER = 6.5
CROSS_CENTRE = 0.55
# All four arms carry ink along CROSS_ARM_SHARE of the way from CROSS_ARM[0] to CROSS_ARM[1] outer radii
# from the meeting point (a tick, V or zigzag corner has two empty arms; a loop's arms only cross its
# ring). Two lines close in direction cross imprecisely, so the meeting point is looked for up to
# CROSS_SEARCH outer radii around their crossing (a template drawn on Input_1 put it 7 px low).
CROSS_ARM = (0.2, 0.65)
CROSS_ARM_SHARE = 0.7
CROSS_SEARCH = 0.15
CROSS_EXPLAINED = 0.85
CROSS_LEVEL = 30
LINE_SHARE = 0.9  # a single line holds this share of the ink...
LINE_WIDTH = 0.8  # ...in a band at most this many outer radii wide (a thick ring's band spans it: 1.3-1.9)
# A stroke fainter than FAINT_PEAK that hardly shades the bubble (mean darkness inside the ring under
# FAINT_STRENGTH) is a fold, a faded line end or shadow residue, not a mark (EBSR002: peaks 27-38,
# shading 3-11; the faintest erasure residue there peaks at 37 but shades 14-24).
FAINT_PEAK = 40.0
FAINT_STRENGTH = 12.0
DOT_SIZE = 0.6  # a dot fits in this many outer radii
DOT_PEAK = 50.0  # ...and is real ink: paper specks peaked at 40-48, the faintest pencil dot on harsh scans at 51
# A slender line (band at most LINE_WIDTH) whose ink runs on, with gaps of at most LINE_GAP, to within
# EDGE_SLACK pixels of the window's edge at both ends passes through the bubble's surroundings (a long
# stroke across rows or options, a fold): it is taken out before the rest is read. Its ink is followed
# down to CONTINUE_SHARE of the mark's ink level (at least CONTINUE_FLOOR), as pencil lines fade, and
# through printed rings and letters (print at least CONTINUE_FLOOR dark), where a line is no darker than
# the print it crosses; its own ink must come within PRINT_BRIDGE outer radii of each end (a ring's
# width, so print alone, a question number beside a stroke ending at the ring, does not carry it). A
# slash or tick drawn in the bubble ends on paper inside the window (synthetic slashes reach 1.3 outer
# radii, the window 1.6).
EDGE_SLACK = 2
CONTINUE_SHARE = 0.5
CONTINUE_FLOOR = 15.0
PRINT_BRIDGE = 0.6
# A tick: the two strongest strokes (each at most LINE_WIDTH wide), at least TICK_MIN_ANGLE apart,
# holding TICK_EXPLAINED of the ink, meet within TICK_CORNER outer radii of an end of each, enclose no
# hole of TICK_HOLE pixels (a loop, a scribble) and are not an arc (the ink's mean distance from its
# best circle at least TICK_STRAIGHT of that circle's radius). Measured on the owner's EBSR002 scans
# and the synthetic workbook cases: ticks 40-88 degrees, corners within 0.40, circle error 0.215-0.27;
# drawn "C" arcs that also look like a V have circle error 0.078-0.143.
TICK_MIN_ANGLE = 35
TICK_EXPLAINED = 0.9
TICK_CORNER = 0.45
TICK_HOLE = 6
TICK_STRAIGHT = 0.18
# Both strokes are pen lines: cut across every TICK_SLICE pixels along a stroke, its ink is at most
# TICK_STROKE outer radii wide (median cut). Ticks measure 0.20-0.36; a blurred erased ring 0.67 and a
# light scribble 0.52 next to a fill (EBSR002) are blobs that two wide bands happen to cover.
TICK_SLICE = 3.0
TICK_STROKE = 0.45


class Mark(NamedTuple):
    """What the student put in one bubble."""

    kind: str  # "none", "cancel" (a cross: the answer only when it is the question's only mark), "fill", "stroke" or "circle"
    shape: str  # strokes: "dot", "line", "tick" or "drawn"; others ""
    strength: float  # mean darkness above print inside the ring (how filled it is)
    darkness: float  # median darkness of the mark's ink above print
    peak: float  # the darkness of its darkest tenth


NONE = Mark("none", "", 0.0, 0.0, 0.0)


class _Line(NamedTuple):
    angle: float  # degrees
    index: int  # angle index in the projection table
    low: float  # band, as offsets along the normal
    high: float
    count: int  # ink pixels newly taken by this line
    start: float  # longest unbroken stretch along the line
    end: float


class _Geometry(NamedTuple):
    dx: float
    dy: float
    orx: float
    ory: float
    half: int
    interior: np.ndarray
    core: np.ndarray
    collar: np.ndarray
    band: np.ndarray
    angles: np.ndarray  # 10-degree direction bin of every window pixel
    unit: float  # mean outer radius in pixels
    yy: np.ndarray
    xx: np.ndarray


def _geometry(size: Sequence[int], ring) -> _Geometry:
    w, h = int(size[0]), int(size[1])
    if ring is not None and ring.outer_rx is not None:
        dx, dy, rx, ry, orx, ory = ring.dx, ring.dy, ring.rx, ring.ry, ring.outer_rx, ring.outer_ry
    else:
        inner, outer = FALLBACK_RING
        dx, dy, rx, ry, orx, ory = 0.0, 0.0, inner * w, inner * h, outer * w, outer * h
    half = int(math.ceil(WINDOW_RADIUS * max(orx, ory))) + 1
    yy, xx = np.mgrid[-half:half + 1, -half:half + 1].astype(np.float32)
    outer_distance = np.sqrt((xx / orx) ** 2 + (yy / ory) ** 2)
    return _Geometry(
        dx, dy, orx, ory, half,
        interior=(xx / rx) ** 2 + (yy / ry) ** 2 <= 1,
        core=outer_distance <= CORE_RADIUS,
        collar=outer_distance <= COLLAR_RADIUS,
        band=(outer_distance >= CIRCLE_BAND[0]) & (outer_distance <= CIRCLE_BAND[1]),
        angles=((np.degrees(np.arctan2(yy, xx)) % 360) // 10).astype(np.int32),
        unit=(orx + ory) / 2,
        yy=yy,
        xx=xx,
    )


def _window(image: np.ndarray, cx: float, cy: float, half: int) -> np.ndarray:
    x0, y0 = int(round(cx)) - half, int(round(cy)) - half
    size = 2 * half + 1
    rows, cols = image.shape[:2]
    if x0 >= 0 and y0 >= 0 and x0 + size <= cols and y0 + size <= rows:
        return image[y0:y0 + size, x0:x0 + size]
    crop = image[max(0, y0):max(0, y0 + size), max(0, x0):max(0, x0 + size)]
    if crop.size == 0:
        return np.full((size, size), 255, np.uint8)
    top, left = max(0, -y0), max(0, -x0)
    return cv2.copyMakeBorder(crop, top, size - crop.shape[0] - top, left, size - crop.shape[1] - left,
                              cv2.BORDER_REPLICATE)


def _box_means(integral: np.ndarray, top, left, bottom, right) -> np.ndarray:
    # Combined in the integral's own 32-bit type, as src/engine/marks.py _box_sums explains.
    sums = (integral[bottom, right] - integral[top, right] - integral[bottom, left] + integral[top, left]).astype(np.int64)
    area = np.maximum((bottom - top) * (right - left), 1)
    return sums / area


class _Strokes:
    """Straight strokes in a mark's ink, strongest first, from projections over 45 directions."""

    def __init__(self, points: np.ndarray, limit: int = 3):
        angles = np.deg2rad(np.arange(0, 180, LINE_ANGLE_STEP, dtype=np.float32))
        self.cos, self.sin = np.cos(angles), np.sin(angles)
        self.points = points
        self.offsets = points[:, :1] * self.cos + points[:, 1:] * self.sin  # every point, every direction
        self.lines: List[_Line] = []
        remaining = np.ones(len(points), bool)
        for _ in range(limit):
            if np.count_nonzero(remaining) < MIN_CORE_PIXELS:
                break
            line = self._strongest(remaining)
            if line is None:
                break
            self.lines.append(line)
            remaining &= ~self.member(line)

    def _strongest(self, remaining: np.ndarray) -> Optional[_Line]:
        offsets = self.offsets[remaining]
        bins = np.floor(offsets / LINE_BIN).astype(np.int64)
        low = int(bins.min())
        width = int(bins.max()) - low + 3
        count = len(self.cos)
        flat = (bins - low) + np.arange(count) * width
        histogram = np.bincount(flat.ravel(), minlength=count * width).reshape(count, width)
        banded = histogram + np.roll(histogram, 1, axis=1) + np.roll(histogram, -1, axis=1)
        a, b = np.unravel_index(int(np.argmax(banded)), banded.shape)
        profile, peak = histogram[a], histogram[a, b]
        lo = hi = b
        while lo > 0 and profile[lo - 1] * 2 >= peak:
            lo -= 1
        while hi < width - 1 and profile[hi + 1] * 2 >= peak:
            hi += 1
        band_low, band_high = (lo + low) * LINE_BIN - 1.0, (hi + low + 1) * LINE_BIN + 1.0
        taken = remaining & (self.offsets[:, a] >= band_low) & (self.offsets[:, a] <= band_high)
        if not taken.any():
            return None
        # Measured on every point of the band, so a stroke runs on through a crossing.
        band = (self.offsets[:, a] >= band_low) & (self.offsets[:, a] <= band_high)
        along = np.sort(-self.points[band, 0] * self.sin[a] + self.points[band, 1] * self.cos[a])
        breaks = np.flatnonzero(np.diff(along) > LINE_GAP)
        starts = np.concatenate(([0], breaks + 1))
        ends = np.concatenate((breaks, [along.size - 1]))
        longest = int(np.argmax(along[ends] - along[starts]))
        return _Line(float(a * LINE_ANGLE_STEP), int(a), band_low, band_high, int(taken.sum()),
                     float(along[starts[longest]]), float(along[ends[longest]]))

    def member(self, line: _Line) -> np.ndarray:
        return (self.offsets[:, line.index] >= line.low) & (self.offsets[:, line.index] <= line.high)

    def crossed(self, ink: np.ndarray, unit: float) -> bool:
        """The two strongest strokes cross near the centre with four arms and hold most of the ink (an X)."""
        if len(self.lines) < 2:
            return False
        first, second = self.lines[:2]
        if _apart(first, second) < CROSS_MIN_ANGLE and len(self.lines) > 2:
            # A tick's long arm can run beside one stroke of the cross; the cross's other stroke is next.
            second = self.lines[2]
        return (_crossing(first, second, ink, unit)
                and np.mean(self.member(first) | self.member(second)) >= CROSS_EXPLAINED)


def _apart(first: _Line, second: _Line) -> float:
    """Degrees between two lines' directions (0 to 90)."""
    difference = abs(first.angle - second.angle) % 180
    return min(difference, 180 - difference)


def _crossing(first: _Line, second: _Line, ink: np.ndarray, unit: float) -> bool:
    if _apart(first, second) < CROSS_MIN_ANGLE:
        return False
    lengths = (first.end - first.start, second.end - second.start)
    if min(lengths) < CROSS_MIN_LENGTH * unit or sum(lengths) < CROSS_MIN_TOTAL * unit:
        return False
    if sum(lengths) < CROSS_SLENDER * ((first.high - first.low) + (second.high - second.low)) / 2:
        return False
    # ``angle`` is the direction of each line's normal: near 90 for a level stroke.
    if any(abs(line.angle - 90) <= CROSS_LEVEL for line in (first, second)):
        return False
    t1, t2 = math.radians(first.angle), math.radians(second.angle)
    s1, s2 = (first.low + first.high) / 2, (second.low + second.high) / 2
    determinant = math.sin(t2 - t1)
    if abs(determinant) < 1e-6:
        return False
    x = (s1 * math.sin(t2) - s2 * math.sin(t1)) / determinant
    y = (math.cos(t1) * s2 - math.cos(t2) * s1) / determinant
    if math.hypot(x, y) > (CROSS_CENTRE + CROSS_SEARCH) * unit:
        return False
    # Walk out from a meeting point along both strokes, both ways (one-pixel slack for jagged lines).
    reach = cv2.dilate(ink.astype(np.uint8), np.ones((3, 3), np.uint8))
    half = (ink.shape[0] - 1) // 2
    steps = np.arange(CROSS_ARM[0] * unit, CROSS_ARM[1] * unit, 1.0)
    arms = [(-math.sin(angle) * sign, math.cos(angle) * sign) for angle in (t1, t2) for sign in (1, -1)]
    search = int(round(CROSS_SEARCH * unit))
    for dx in range(-search, search + 1):
        for dy in range(-search, search + 1):
            cx, cy = x + dx, y + dy
            if math.hypot(cx, cy) > CROSS_CENTRE * unit:
                continue
            shares = []  # how much of each arm carries ink
            for ax, ay in arms:
                px = np.rint(cx + steps * ax).astype(int) + half
                py = np.rint(cy + steps * ay).astype(int) + half
                inside = (px >= 0) & (py >= 0) & (px < ink.shape[1]) & (py < ink.shape[0])
                shares.append(float(np.mean(reach[py[inside], px[inside]])) if inside.any() else 0.0)
            if min(shares) >= CROSS_ARM_SHARE:
                return True
    return False


class PageDecider:
    """Decides the unsettled rows of one page; references are built once per block, when first needed."""

    def __init__(self, image: np.ndarray, totals: np.ndarray, ring_of, find_ring, measurements: Dict[int, tuple],
                 debug: Optional[list] = None):
        self.image = image
        self.totals = totals  # cv2.integral of ``image``
        self.ring_of = ring_of  # block -> RingInside or None (shared with the ink looks)
        self.find_ring = find_ring  # src.engine.marks.ring_inside
        self.measurements = measurements  # id(block) -> (bubbles, averages, centre ink)
        self.blocks: Dict[int, dict] = {}
        self.debug = debug

    # -- per block -------------------------------------------------------------
    def _block(self, block) -> dict:
        key = id(block)
        if key in self.blocks:
            return self.blocks[key]
        bubbles, averages, ink = self.measurements[key]
        w, h = (int(value) for value in block.bubble_size)
        mx, my = int(round(w * CENTRE_MARGIN)), int(round(h * CENTRE_MARGIN))
        rows, cols = self.image.shape[:2]
        xs = np.array([b.x for b in bubbles], dtype=np.int64)
        ys = np.array([b.y for b in bubbles], dtype=np.int64)
        centre = _box_means(self.totals, np.clip(ys + my, 0, rows), np.clip(xs + mx, 0, cols),
                            np.clip(ys + h - my, 0, rows), np.clip(xs + w - mx, 0, cols))
        side_x, side_y = w - 2 * mx, h - 2 * my
        top, left = ys + my, xs + mx
        if top.min() >= 0 and left.min() >= 0 and (top + side_y).max() <= rows and (left + side_x).max() <= cols:
            squares = np.lib.stride_tricks.sliding_window_view(self.image, (side_y, side_x))[top, left]
        else:
            squares = np.stack([_window(self.image, x + (side_x - 1) / 2, y + (side_y - 1) / 2,
                                        max(side_x, side_y) // 2) for x, y in zip(left, top)])
        low = np.partition(squares.reshape(len(bubbles), -1), 2, axis=1)[:, 2].astype(np.float64)
        width = max(len(row) for row in block.rows)
        measured = np.stack([np.asarray(averages, np.float64), np.asarray(ink, np.float64), centre, low])
        if all(len(row) == width for row in block.rows):
            level, centre_ink, centre_mean, centre_low = measured.reshape(4, len(block.rows), width)
        else:
            level, centre_ink, centre_mean, centre_low = (np.full((len(block.rows), width), np.nan) for _ in range(4))
            index = 0
            for r, row in enumerate(block.rows):
                for c in range(len(row)):
                    level[r, c], centre_ink[r, c], centre_mean[r, c], centre_low[r, c] = measured[:, index]
                    index += 1
        # Centre ink is cleaner when lower: it goes in negated, so every measure is cleaner when higher.
        clean, clean_mean, clean_low, clean_ink = _clean_levels(
            np.stack([level, centre_mean, centre_low, -centre_ink]), CLEAN_GUARDS) * np.array([1, 1, 1, -1])[:, None]
        quiet = ((clean[None, :] - level < QUIET_DARKENING)
                 & (centre_ink - clean_ink[None, :] <= QUIET_INK)
                 & (clean_mean[None, :] - centre_mean < QUIET_CENTRE)
                 & (clean_low[None, :] - centre_low < QUIET_LOW))
        # A block with too few clean bubbles (a one-question block, every row marked) can never be judged here.
        data = {"ink": centre_ink, "quiet": quiet, "references": {}, "geometry": None,
                "judged": int(np.count_nonzero(quiet)) >= MIN_REFERENCES}
        self.blocks[key] = data
        return data

    def _geometry(self, block, data) -> _Geometry:
        if data["geometry"] is None:
            data["geometry"] = _geometry(block.bubble_size, self.ring_of(block) or self._soft_ring(block))
        return data["geometry"]

    def _soft_ring(self, block):
        """The ring finder once more on a softened crop of this block: its outline profiles can
        miss on one sharpness and not another (olympiad-50 questions 31-40 at 1.0 but not 0.8 or 1.5)."""
        bubbles, averages, _ = self.measurements[id(block)]
        w, h = (int(value) for value in block.bubble_size)
        pad = 2 * max(w, h)
        rows, cols = self.image.shape[:2]
        x0, y0 = max(0, min(b.x for b in bubbles) - pad), max(0, min(b.y for b in bubbles) - pad)
        x1, y1 = min(cols, max(b.x for b in bubbles) + w + pad), min(rows, max(b.y for b in bubbles) + h + pad)
        soft = cv2.GaussianBlur(self.image[y0:y1, x0:x1], (0, 0), RING_RETRY_BLUR)
        shifted = [type(b)(b.x - x0, b.y - y0, b.label, b.value) for b in bubbles]
        return self.find_ring(soft, shifted, averages, block.bubble_size)

    @staticmethod
    def _centre(block, bubble, geometry: _Geometry) -> Tuple[float, float]:
        w, h = block.bubble_size
        return bubble.x + (w - 1) / 2 + geometry.dx, bubble.y + (h - 1) / 2 + geometry.dy

    def _reference(self, block, data, column: int, geometry: _Geometry):
        """This option's print darkness (median clean window, dilated a pixel), paper level, print-free
        pixels and their paper level, or None."""
        if column in data["references"]:
            return data["references"][column]
        quiet = data["quiet"]
        bubbles = [row[column] for r, row in enumerate(block.rows) if column < len(row) and quiet[r, column]]
        if len(bubbles) < MIN_REFERENCES:
            bubbles = [b for r, row in enumerate(block.rows) for c, b in enumerate(row) if quiet[r, c]]
        result = None
        if len(bubbles) >= MIN_REFERENCES:
            windows = np.stack([_window(self.image, *self._centre(block, b, geometry), geometry.half) for b in bubbles])
            reference = np.median(windows, axis=0).astype(np.float32)
            paper = _percentile(reference, 90)
            printed = cv2.dilate(np.maximum(paper - reference, 0), np.ones((3, 3), np.uint8))
            blank = (printed < PAPER_PRINT) & geometry.collar
            result = (printed, paper, blank, _paper_level(reference[blank]))
        data["references"][column] = result
        return result

    # -- per row ---------------------------------------------------------------
    def settled(self, block, row_index: int, dark_marks: Sequence[bool]) -> bool:
        """Whether the ordinary reader's answer stands: all options quiet, or one solid fill and the rest quiet."""
        data = self._block(block)
        if not data["judged"]:
            # Too few clean bubbles (an Absent bubble, a two-option stream): "quiet" compares a bubble with
            # itself there, so a filled one passed as blank. Such a row is read the usual way (4 November 2026).
            return False
        quiet = data["quiet"][row_index]
        marked = [i for i, mark in enumerate(dark_marks) if mark]
        if not marked:
            return bool(all(quiet[:len(dark_marks)]))
        if len(marked) != 1:
            return False
        only = marked[0]
        return bool(data["ink"][row_index, only] >= SOLID_CENTRE_INK
                    and all(quiet[i] for i in range(len(dark_marks)) if i != only))

    def decide(self, block, row_index: int) -> Optional[List[bool]]:
        """The policy's marks for one row, or None when this page has no clean references for it."""
        data = self._block(block)
        if not data["judged"]:
            return None
        geometry = self._geometry(block, data)
        row = block.rows[row_index]
        added, prints = [], []
        for column, bubble in enumerate(row):
            reference = self._reference(block, data, column, geometry)
            if reference is None:
                return None
            printed, paper, blank, blank_paper = reference
            window = _window(self.image, *self._centre(block, bubble, geometry), geometry.half).astype(np.float32)
            local = _paper_level(window[blank])
            if local < blank_paper:  # a shadow over this part of the page
                window *= min(MAX_GAIN, blank_paper / max(local, 1.0))
            added.append(np.maximum(np.maximum(paper - window, 0) - printed, 0))
            prints.append(printed)
        neighbours = self._neighbours(block, row_index)
        inks = [_ink(added[c], self._region(data, geometry, neighbours[c])) for c in range(len(row))]
        marks = [_classify(added[c], *inks[c], prints[c], geometry) for c in range(len(row))]
        strokes = [ink for ink, _, _ in inks]  # each mark's strokes as read (the smear test)
        # A fill's tail or bar running into another option is not that option's mark.
        fills = [c for c, mark in enumerate(marks) if mark.kind == "fill"]
        for c, mark in enumerate(marks):
            if mark.kind in ("none", "fill") or not fills:
                continue
            towards = [(row[f].x - row[c].x, row[f].y - row[c].y) for f in fills if f != c]
            ink, area = (_without_tails(mask, towards) for mask in inks[c][:2])
            if ink is not inks[c][0] or area is not inks[c][1]:
                marks[c] = _classify(added[c], ink, area, inks[c][2], prints[c], geometry)
                strokes[c] = ink
        chosen = _choose(marks)
        doubtful = _lighter(marks, chosen)
        if doubtful:
            # Compared with the row's strongest answer, so the scan's sharpness and the pencil cancel out.
            answer = max((c for c, keep in enumerate(chosen) if keep), key=lambda c: marks[c].strength)
            if marks[answer].peak < PEN_PEAK:
                reference = _smear(added[answer], strokes[answer], geometry)
                for c in doubtful:
                    chosen[c] = _sharp(_smear(added[c], strokes[c], geometry), reference)
        chosen = _pair(marks, chosen)
        if self.debug is not None:
            self.debug.append((row[0].label, marks, chosen))
        return chosen

    @staticmethod
    def _neighbours(block, row_index: int) -> List[List[Tuple[int, int]]]:
        """Offsets of the bubbles near each option of this row (they are left out of its collar)."""
        reach = 2 * WINDOW_RADIUS * max(block.bubble_size)
        row = block.rows[row_index]
        nearby = [b for r in range(max(0, row_index - 1), min(len(block.rows), row_index + 2)) for b in block.rows[r]]
        return [[(b.x - own.x, b.y - own.y) for b in nearby if b is not own
                 and abs(b.x - own.x) < reach and abs(b.y - own.y) < reach] for own in row]

    @staticmethod
    def _region(data: dict, geometry: _Geometry, neighbours) -> np.ndarray:
        """The collar without the nearby bubbles (the same for most rows of a block, so kept)."""
        regions = data.setdefault("regions", {})
        key = tuple(neighbours)
        if key not in regions:
            region = geometry.collar.copy()
            size = 2 * geometry.half + 1
            reach_x, reach_y = NEIGHBOUR_RADIUS * geometry.orx + 1, NEIGHBOUR_RADIUS * geometry.ory + 1
            for ox, oy in neighbours:
                # Only the patch the neighbour's disc can reach.
                x0, x1 = max(0, int(ox - reach_x) + geometry.half), min(size, int(ox + reach_x) + geometry.half + 2)
                y0, y1 = max(0, int(oy - reach_y) + geometry.half), min(size, int(oy + reach_y) + geometry.half + 2)
                if x0 < x1 and y0 < y1:
                    xx, yy = geometry.xx[y0:y1, x0:x1], geometry.yy[y0:y1, x0:x1]
                    region[y0:y1, x0:x1] &= ((xx - ox) / geometry.orx) ** 2 + ((yy - oy) / geometry.ory) ** 2 > NEIGHBOUR_RADIUS ** 2
            regions[key] = region
        return regions[key]


def _clean_levels(values: np.ndarray, guards: np.ndarray) -> np.ndarray:
    """Each measure's clean level per column (``values``: measure x row x column, higher is cleaner): the
    column's CLEAN_RANK-th cleanest bubble, or the block's usual level when the column is more than the
    measure's guard below it (every row marked)."""
    ordered = np.sort(values, axis=1)  # missing options (NaN, shorter rows) sort last
    present = np.count_nonzero(~np.isnan(values), axis=1)
    rank = np.minimum(CLEAN_RANK, present)
    measures, columns = np.indices(present.shape)
    levels = ordered[measures, present - rank, columns]
    usual = np.median(levels, axis=1, keepdims=True)
    return np.where(usual - levels > guards[:, None], usual, levels)


def _percentile(values: np.ndarray, percent: float) -> float:
    """np.percentile (linear) of some values, by partition rather than a full sort."""
    flat = values.ravel()
    position = (flat.size - 1) * percent / 100
    low = int(position)
    high = min(low + 1, flat.size - 1)
    part = np.partition(flat, (low, high))
    return float(part[low] + (part[high] - part[low]) * (position - low))


def _without_tails(ink: np.ndarray, towards: Sequence[Tuple[int, int]]) -> np.ndarray:
    """Remove ink pieces that cross the midline towards a filled option."""
    if not towards:
        return ink
    count, labels = cv2.connectedComponents(ink.astype(np.uint8), connectivity=8)
    if count <= 1:
        return ink
    half = (ink.shape[0] - 1) // 2
    yy, xx = np.mgrid[-half:half + 1, -half:half + 1]
    beyond = np.zeros(ink.shape, bool)
    for ox, oy in towards:
        beyond |= xx * ox + yy * oy >= (ox * ox + oy * oy) / 2
    tails = np.unique(labels[beyond & ink])
    tails = tails[tails > 0]
    if not tails.size:
        return ink
    return ink & ~np.isin(labels, tails)


def _ink(added: np.ndarray, region: np.ndarray) -> Tuple[np.ndarray, np.ndarray, float]:
    """The mark's strokes (relative to its own darkest ink), all its ink (for the fill test) and the
    strokes' ink level."""
    values = added[region]
    peak = _percentile(values, 99) if values.size else 0.0
    level = max(INK_FLOOR, INK_SHARE_OF_PEAK * peak)
    strokes = ((added >= level) & region).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(strokes, connectivity=8)
    specks = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] < MIN_PIECE) + 1
    if specks.size:
        strokes[np.isin(labels, specks)] = 0
    return strokes.astype(bool), (added >= FILL_INK) & region, level


def _paper_level(values: np.ndarray) -> float:
    """The PAPER_LEVEL percentile of some pixels (paper, when at least the lightest tenth is uninked)."""
    if not values.size:
        return 255.0
    k = min(values.size - 1, int(values.size * PAPER_LEVEL / 100))
    return float(np.partition(values.ravel(), k)[k])


def _through(line: _Line, added: np.ndarray, printed: np.ndarray, level: float, geometry: _Geometry) -> bool:
    """A slender line whose ink runs on to the window's edge at both ends (see EDGE_SLACK)."""
    if line.high - line.low > LINE_WIDTH * geometry.unit:
        return False
    angle = math.radians(line.angle)
    xx, yy = geometry.xx, geometry.yy
    offsets = xx * math.cos(angle) + yy * math.sin(angle)
    inked = added >= max(CONTINUE_FLOOR, CONTINUE_SHARE * level)
    band = (inked | (printed >= CONTINUE_FLOOR)) & (offsets >= line.low) & (offsets <= line.high)
    along = (-xx[band] * math.sin(angle) + yy[band] * math.cos(angle))
    if along.size < 2:
        return False
    order = np.argsort(along)
    along = along[order]
    breaks = np.flatnonzero(np.diff(along) > LINE_GAP)
    starts = np.concatenate(([0], breaks + 1))
    ends = np.concatenate((breaks, [along.size - 1]))
    # The stretch holding the line's own middle.
    middle = (line.start + line.end) / 2
    run = int(np.searchsorted(along[ends], middle))
    if run >= len(starts):
        return False
    edge = geometry.half - EDGE_SLACK
    xs, ys = xx[band][order], yy[band][order]
    first, last = starts[run], ends[run]
    if max(abs(xs[first]), abs(ys[first])) < edge or max(abs(xs[last]), abs(ys[last])) < edge:
        return False
    ink_along = along[first:last + 1][inked[band][order][first:last + 1]]
    bridge = PRINT_BRIDGE * geometry.unit
    return bool(ink_along.size and ink_along[0] - along[first] <= bridge and along[last] - ink_along[-1] <= bridge)


def _tick(strokes: _Strokes, ink: np.ndarray, points: np.ndarray, unit: float) -> bool:
    """Two straight strokes meeting at a corner near an end of each (a check mark; see TICK_*)."""
    if len(strokes.lines) < 2:
        return False
    first, second = strokes.lines[:2]
    explained = strokes.member(first) | strokes.member(second)
    if _apart(first, second) < TICK_MIN_ANGLE and len(strokes.lines) > 2:
        # A long arm can split into two close bands; the short arm is next (as for crosses).
        second = strokes.lines[2]
        explained |= strokes.member(second)
    if (_apart(first, second) < TICK_MIN_ANGLE
            or max(first.high - first.low, second.high - second.low) > LINE_WIDTH * unit
            or np.mean(explained) < TICK_EXPLAINED):
        return False
    t1, t2 = math.radians(first.angle), math.radians(second.angle)
    s1, s2 = (first.low + first.high) / 2, (second.low + second.high) / 2
    determinant = math.sin(t2 - t1)
    x = (s1 * math.sin(t2) - s2 * math.sin(t1)) / determinant
    y = (math.cos(t1) * s2 - math.cos(t2) * s1) / determinant
    for line, t in ((first, t1), (second, t2)):
        at = -x * math.sin(t) + y * math.cos(t)  # the corner's place along this stroke
        if min(abs(at - line.start), abs(at - line.end)) > TICK_CORNER * unit:
            return False
        member = points[strokes.member(line)]
        across = member[:, 0] * math.cos(t) + member[:, 1] * math.sin(t)
        slices = np.floor((-member[:, 0] * math.sin(t) + member[:, 1] * math.cos(t)) / TICK_SLICE).astype(np.int64)
        order = np.argsort(slices, kind="stable")
        slices, across = slices[order], across[order]
        firsts = np.flatnonzero(np.diff(slices, prepend=slices[0] - 1))
        sizes = np.diff(np.append(firsts, slices.size))
        widths = (np.maximum.reduceat(across, firsts) - np.minimum.reduceat(across, firsts))[sizes >= 2]
        if widths.size and float(np.median(widths)) > TICK_STROKE * unit:
            return False
    # No enclosed hole (paper that does not reach the window's edge).
    count, labels, stats, _ = cv2.connectedComponentsWithStats((~ink).astype(np.uint8), connectivity=4)
    last = ink.shape[0] - 1
    for index in range(1, count):
        left, top, width, height, size = stats[index]
        if size >= TICK_HOLE and left > 0 and top > 0 and left + width - 1 < last and top + height - 1 < last:
            return False
    # Not an arc: the ink keeps away from its best-fitting circle.
    x, y = points[:, 0] / unit, points[:, 1] / unit
    (d, e, f), *_ = np.linalg.lstsq(np.column_stack((x, y, np.ones_like(x))), -(x * x + y * y), rcond=None)
    cx, cy = -d / 2, -e / 2
    squared = cx * cx + cy * cy - f
    if squared <= 0:
        return True
    radius = math.sqrt(squared)
    return float(np.mean(np.abs(np.hypot(x - cx, y - cy) - radius))) >= TICK_STRAIGHT * radius


def _classify(added: np.ndarray, ink: np.ndarray, area: np.ndarray, level: float, printed: np.ndarray,
              geometry: _Geometry) -> Mark:
    core_pixels = int(np.count_nonzero(ink & geometry.core))
    if core_pixels < MIN_CORE_PIXELS:
        ring = ink & geometry.band
        if np.count_nonzero(ring):
            covered = np.zeros(36, bool)
            covered[np.unique(geometry.angles[ring])] = True
            if covered.mean() >= CIRCLE_COVER:
                values = added[ring]
                return Mark("circle", "", 0.0, _percentile(values, 50), _percentile(values, 90))
        return NONE
    # The mark is the ink that reaches into the bubble. Print around a block's first or last row
    # or beside its first column (letters, question numbers) is not in the reference; it stays apart.
    count, labels = cv2.connectedComponents(ink.astype(np.uint8), connectivity=8)
    if count > 2:
        inside = np.unique(labels[ink & geometry.core])
        ink = np.isin(labels, inside[inside > 0])
    values = added[ink & geometry.core]
    darkness, peak = _percentile(values, 50), _percentile(values, 90)
    strength = float(np.mean(added[geometry.interior]))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (SCRIBBLE_GAP, SCRIBBLE_GAP))
    closed = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
    for mask, depth in ((closed, FILL_DEPTH), (area.astype(np.uint8), AREA_DEPTH)):
        distance = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
        if np.mean(distance[geometry.core] >= depth * geometry.unit) >= FILL_SHARE:
            return Mark("fill", "", strength, darkness, peak)
    ys, xs = np.nonzero(ink)
    points = np.column_stack((xs - geometry.half, ys - geometry.half)).astype(np.float32)
    strokes = _Strokes(points)
    if strokes.crossed(ink, geometry.unit):
        return Mark("cancel", "", strength, darkness, peak)
    through = [line for line in strokes.lines if _through(line, added, printed, level, geometry)]
    if through:
        rest = ~np.any([strokes.member(line) for line in through], axis=0)
        remaining = np.zeros_like(ink)
        remaining[ys[rest], xs[rest]] = True
        return _classify(added, remaining, area, level, printed, geometry)
    if peak < FAINT_PEAK and strength < FAINT_STRENGTH:
        return NONE
    span = max(np.ptp(points[:, 0]), np.ptp(points[:, 1]))
    if span <= DOT_SIZE * geometry.unit:
        if peak < DOT_PEAK:
            return NONE
        shape = "dot"
    elif (strokes.lines and strokes.lines[0].count >= LINE_SHARE * len(points)
          and strokes.lines[0].high - strokes.lines[0].low <= LINE_WIDTH * geometry.unit):
        shape = "line"
    elif _tick(strokes, ink, points, geometry.unit):
        shape = "tick"
    else:
        shape = "drawn"
    return Mark("stroke", shape, strength, darkness, peak)


def _lighter(marks: Sequence[Mark], chosen: Sequence[bool]) -> List[int]:
    """The doubtful marks the rules left out beside their answer (DOUBT_SHARE): a fill, or a drawn mark beside an
    answer that is not a solid fill (MBDL0011819 Q15: a ring scribble beside a faint smudge read D)."""
    kept = [c for c, keep in enumerate(chosen) if keep]
    if not kept or len(marks) != len(chosen):
        return []
    top = max(marks[c].peak for c in kept)
    solid = any(marks[c].strength >= SOLID_FILL for c in kept)
    return [c for c, mark in enumerate(marks) if not chosen[c] and mark.peak >= DOUBT_SHARE * top
            and (mark.kind == "fill" or (mark.shape == "drawn" and not solid and mark.strength >= DRAWN_SHADE))]


def _pair(marks: Sequence[Mark], chosen: Sequence[bool]) -> List[bool]:
    """An answer of two letters in pencil without its fainter mark when that is under PAIR_SHARE as dark."""
    chosen = list(chosen)
    kept = [c for c, keep in enumerate(chosen) if keep]
    if len(kept) == 2:
        fainter, darker = sorted(kept, key=lambda c: marks[c].peak)
        if marks[darker].peak < PEN_PEAK and marks[fainter].peak < PAIR_SHARE * marks[darker].peak:
            chosen[fainter] = False
    return chosen


def _smear(added: np.ndarray, ink: np.ndarray, geometry: _Geometry) -> Optional[Tuple[float, float, float]]:
    """A mark's (mean ink, edge, crisp edge) for the smear test (see SMEAR_LEVEL), or None without enough ink."""
    inked = ink & geometry.core
    if np.count_nonzero(inked) < MIN_CORE_PIXELS:
        inked = ink
    if np.count_nonzero(inked) < MIN_CORE_PIXELS:
        return None
    values = added[inked]
    peak = float(np.percentile(values, 90))
    dark = ((added >= 0.5 * peak) & geometry.collar).astype(np.uint8)
    kernel = np.ones((3, 3), np.uint8)
    edge = (cv2.dilate(dark, kernel) > 0) & ~(cv2.erode(dark, kernel) > 0)
    if not edge.any():
        return None
    gradient = cv2.magnitude(cv2.Sobel(added, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(added, cv2.CV_32F, 0, 1, ksize=3))[edge]
    scale = max(peak, 1.0)
    return float(values.mean()), float(gradient.mean()) / scale, float(np.percentile(gradient, 90)) / scale


def _sharp(mark: Optional[Tuple[float, float, float]], answer: Optional[Tuple[float, float, float]]) -> bool:
    """Whether a doubtful mark's pencil lines are sharp (a real answer) rather than smeared (an erased one)."""
    if mark is None or answer is None or answer[1] <= 0:
        return False
    (mean, edge, crisp), (answer_mean, answer_edge, _) = mark, answer
    return (SMEAR_EDGE * edge / answer_edge + SMEAR_MEAN * mean / max(answer_mean, 1.0)
            + SMEAR_CRISP * crisp) >= SMEAR_LEVEL


def _choose(marks: Sequence[Mark]) -> List[bool]:
    """The rules' answer from a row's marks (see the module notes), before the doubtful ones are judged (``_sharp``)."""
    live = [c for c, mark in enumerate(marks) if mark.kind not in ("none", "cancel")]
    if not live:
        # A cross that is the question's only mark is its answer (owner, 4 November 2026); a faint one is residue.
        return [mark.kind == "cancel" and mark.peak >= STROKE_FLOOR for mark in marks]
    if len(live) > 1:
        top_peak = max(marks[c].peak for c in live)
        many = {c for c in live if marks[c].peak >= MANY_SHARE * top_peak}
        solid = [c for c in live if marks[c].kind == "fill"]
        scribbles = [c for c in live if marks[c].shape == "drawn" and marks[c].strength >= SCRIBBLE_FILL]
        fills = solid + scribbles
        if fills:
            top = max(marks[c].strength for c in fills)
            top_darkness = max(marks[c].darkness for c in fills)
            keep = {c for c in solid if marks[c].strength >= min(KEEP_FILL * top, SOLID_FILL)}
            keep |= {c for c in scribbles if marks[c].strength >= SCRIBBLE_KEEP * top}
            keep |= {c for c in live if marks[c].shape == "tick"
                     and marks[c].peak >= max(STROKE_FLOOR, STROKE_BESIDE_FILL * top_darkness)}
        else:
            keep = {c for c in live if marks[c].peak >= FAINT_SHARE * top_peak}
        if len(many) >= 3:
            keep |= many
        live = sorted(keep)
    return [c in live for c in range(len(marks))]
