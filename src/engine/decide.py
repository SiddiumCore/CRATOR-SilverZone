"""Decide every answer by the in-house marking policy (Second mark "Decide").

The policy is the team's decision workbook (``OMR_Junior_Senior_Decision_Workbook_Final.xlsx``,
sheet "Decision Review", column "Final Decision"; Junior and Senior alike, the correct
option ignored) with the owner's decisions since. Those of 22 December 2026 are the latest
and replace the earlier ones named below.

- Any deliberate mark inside one bubble selects it: a fill (full, light or partial), a
  tick, a slash, a dot, a loop, a scribble or star, a circle drawn around it, erasure
  residue. The question's only mark is its answer however light, small or crossed out
  (owner, 27 October and 4 November 2026: small children answer with an X).
- Crossed out (owner, 22 December 2026): a filled bubble crossed by an X, a star or a
  scribble whose lines stick out of it, by one line sticking out on both sides, or by a small
  X drawn right beside it, does not count beside another real mark that is not crossed. A
  pen's tail on one side is no cross, nor are the ends of the strokes a fill is made of, nor a
  student's own way of filling: when in doubt both fills count. A rest under half as dark as
  the crossed fill and a line running past are no answer beside it. When every mark is
  crossed, or only a speck stands beside the crossed one, all is read as if nothing were
  crossed. This replaces the workbook's "a cross over a fill still counts". A cross over an
  unfilled bubble or a tick cancels it beside any other mark, as before.
- The dark mark wins (owner, 22 December 2026): a mark clearly lighter than the row's
  darkest, under ``LIGHTER`` as filled, does not count, however many lighter ones there
  are. Marks alike all count: two full fills are AB, equal squiggles in every option ABCD.
  A small ring or blob beside a fill is measured over the whole bubble as well.
  This replaces "three or more marks at least half as dark as the darkest all count"
  (1 November 2026) and the former limits for fills (0.70 and 0.75, none for solid ones).
- Beside a fill only another fill or a tick counts, not a dot, a slash, a circle, an arc or
  a loop (owner, 27 October 2026). Without a fill, a mark much fainter or much smaller
  than the other is left out.
- Ticks (owner, 22 December 2026): a tick belongs to the bubble that holds its corner. Its
  tail never counts in another option of its row, nor in the row above or below. Specks,
  dots and small light dashes beside a tick, a fill or a drawn mark do not count; a tick
  beside a fill as dark as it does.
- Nobody reviews the answers (owner, 7 November 2026), so every question gets its final
  answer without flags. A mark nearly as dark as the answer that the rules left out counts
  when its pencil lines are sharp and stays out when an eraser smeared them. Of two
  letters in pencil, a mark under 60% as dark as the other is left out (8 November 2026).
- Ink between bubbles, a fill's tail or bar running into the next bubble, and a line that
  runs straight through the bubble's surroundings (a long stroke across rows or options)
  belong to no answer of their own. A shadow or curl over the paper is not a mark.

Rows the ordinary reader settles clearly (one solid fill with every other option clean,
or every option clean) keep its answer, so ordinary sheets read exactly as before and as
fast. Every other row is decided here from what the student added to this page's own
clean print: each option's window minus the median window of the same option in the
block's clean rows (the printed ring, letters and scan level cancel out), after the
window's paper is brought back to the reference's level (a shadow over a few rows). An option
the student marked in every row borrows the same option of another block (``_donor``). A block
of few rows (a paper type) is compared with a larger one on the page (``FEW_ROWS``, ``_like``).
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
# In a block with fewer than FEW_ROWS rows the third lightest bubble of a column can be a marked one, and marks then passed for
# clean print (the owner's Paper Type has two rows: A filled in one and C in the other read blank; 23 December 2026). There a
# column's clean level is its lightest bubble, and what the rows of an option have in common (the lightest of each pixel in
# the middle) shows whether that bubble is marked too. It is when most options are INK_FLOOR darker there than the lightest
# option, or when what all bubbles have in common is INK_FLOOR darker than the paper (fills are alike, letters printed in the
# bubbles differ from option to option). Such a block is compared with a like block of the page (``_like``: at least FEW_ROWS
# rows, the same options, bubbles of the same size within LIKE_SIZE), and without one its ordinary reading stands, as for a
# single question (Absent, a stream). A block that is clean enough uses the like block's levels too, the better measure, when
# an option shows the same print in both (within QUIET_CENTRE).
FEW_ROWS = 2 * CLEAN_RANK - 1  # from here on the third lightest bubble is no darker than the column's middle one
LIKE_SIZE = 0.1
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

# -- The dark mark wins (owner, 22 December 2026) --
# A mark counts beside a stronger one only when it is at least LIGHTER as filled: the mean darkness inside the printed ring
# (``Mark.strength``), which a small dark blot and a full light fill share fairly, not the darkest ink. The owner's own
# pictures put this limit between 65% (does not count) and 69% (counts). It is the limit between fills; for a mark that is
# not a fill see DRAWN_KEEP. Of 555 questions of the owner's batches 0.67 and 0.70 read 6 wrong and 0.64 reads 11. (Their
# right answers were labelled by two AI models from the pictures and settled by an examiner agent, also an AI; no person
# checked them.)
LIGHTER = 0.67
# The owner's 0.67 is about two filled bubbles. A mark that is not a fill counts beside one from DRAWN_KEEP, the limit it had
# before, or from LIGHTER when it shades the whole bubble as much too (``Mark.cover``): a small ring, a slim loop or a blob
# shades the middle alone (between the two limits the 8 that were no answers measure 0.36-0.61 over the whole bubble, the 4
# that were answers 0.71-0.90).
DRAWN_KEEP = 0.75
# "Alike marks all count": when every option holds an uncrossed mark, two of them at least LIGHTER alike and none under
# EVERY_OPTION of the strongest, the whole row counts, as a student who marks every option never presses evenly. In 13
# batches (about 10,500 sheets) every such row was on a sheet of a student who marks everything; clear single answers with
# something in every other option had a weakest mark of at most 0.53.
EVERY_OPTION = 0.55
# A solid fill (mean darkness inside the ring): beside one, loops and rings stay out (``_lighter``). A mark that fails the
# fill test is looked at for being crossed out when it is STRIKE_LEAST dark, or has SCRIBBLE_FILL ink in all: crossed squiggles
# and small crossed blots measure 113-174 or have ink 95; long-tailed ticks and zigzags, whose lines leave the bubble too, at
# most 93 and 76.
SOLID_FILL = 120.0
STRIKE_LEAST = 100.0
# A loose scribble or narrow pencil fill that shades the bubble at least SCRIBBLE_FILL fails the fill test but is a fill
# for the rules (the owner's scans: a narrow pencil fill 91 beside a fill 106). A fill under it is never left out as crossed
# (nor is it the real mark beside a crossed one when lines leave it): in the 827 answers of 13
# batches that the rule changes, the lightest crossed fill measures 103; a tick between two others' tails, a light
# squiggle on a sheet of squiggles and a smear of dirt 61-84.
SCRIBBLE_FILL = 85.0
# A thin pencil line is blurred to a light median but keeps a dark core; erasure residue has no dark core. A mark's peak
# (the darkest tenth of its ink) tells them apart: residue never reaches STROKE_FLOOR.
STROKE_FLOOR = 70.0
# A row whose darkest mark peaks under PALE holds only rubbed or very faint marks: read as before 22 December 2026.
PALE = 75.0
# A fill beside a stronger one is a rubbed-out remain, not an answer, when it is patchy (standard deviation inside the ring
# at least RUBBED[0] of its mean) and its edge is at most RUBBED[1] as sharp as the answer's. Pencil only. Few remains
# reach LIGHTER at all (MBDL0012704 Q4 does); real light fills are even and sharp.
RUBBED = (0.4, 0.7)
# A solid fill placed largely outside its circle is measured around its own middle instead (``_recentred``): one round
# piece of ink at least OFF_AREA of a bubble large (ink at least OFF_SOLID of its peak, thinner parts than OFF_DEPTH outer
# radii taken off), its middle OFF_CENTRE to one outer radius from the bubble's, holding OFF_WHOLE of the mark's ink (a
# scribble spreads further: IBDL0010037 Q2). One row in 13 batches (HBDL0070670 Q3).
OFF_CENTRE = 0.5
OFF_AREA = 0.45
OFF_SOLID = 0.6
OFF_DEPTH = 0.3
OFF_WHOLE = 0.95

# -- Crossed out (owner, 22 December 2026; ``_outline``, ``_struck``), lengths in outer radii --
# The fill's body is its ink (at INK_SHARE_OF_PEAK) with gaps and enclosed paper up to STRIKE_HOLE of a bubble closed (the
# loops of a careless fill are no lines: MBDL0011977 Q21) and everything thinner than STRIKE_ARMS[0] taken off. What sticks
# out of the body, down to STRIKE_INK of the mark's peak, is a line when it starts within ARM_ROOT pixels of it (nearer than
# the first is the body's blurred edge; further than the second is another mark); its directions from the body's middle are
# told apart at ARM_GAP degrees.
# CROSSED: two lines at least STRIKE_REACH long whose tips are STRIKE_OUT from the bubble's middle (past the printed ring; a
# line of STRIKE_LONG over a small blot need only reach STRIKE_NEAR), at least STRIKE_OPPOSITE degrees apart: an X, a star or
# one line drawn through. In pen also lines as thick as STRIKE_ARMS[1], and four such ends (followed down to END_INK) past
# STRIKE_NEAR. A pen's tail, or a tick of the wrist, leaves a fill on one side only (IBDL0080252 Q5). SPOILT: a body of SPRAWL
# bubbles, a scribble-out.
# Measured on 3,975 rows with two fills, about 1,600 of them with a crossed one: the values tried around each number (reach
# 0.24-0.33, out 1.0-1.2, 100-135 degrees) turn 0 to 11 rows and none reads more of them right. No person checked these
# answers: AI models looking at the pictures and an examiner agent settled 1,688 of them, and the 2,287 that no version read
# differently count as right.
STRIKE_ARMS = (0.5, 0.75)
STRIKE_INK = 0.3
STRIKE_HOLE = 0.25
STRIKE_REACH = 0.28
STRIKE_OUT = 1.1
STRIKE_LONG = 0.35
STRIKE_NEAR = 0.8
STRIKE_OPPOSITE = 120.0
SPRAWL = 1.9
ARM_GAP = 20.0
ARM_ROOT = (1.5, 3.5)
CROSSED, SPOILT = 2, 1
# Hatching is no cross (``_hatched``): a student who fills with strokes to and fro leaves their ends outside the bubble on both
# sides too (EBDL0040176 Q24). The ends then run along the strokes, within HATCH_ALONG degrees (in pencil, in pen), and the
# strokes one way (HATCH_GRAIN: 0 for ink without a direction, 1 for parallel lines): as in another fill of the row, at most
# HATCH_ALIKE degrees apart, or in pencil plainly by themselves (HATCH_PLAIN; an X in pencil over a fill has at most 0.35)
# in a body no larger than the bubble (a scribble-out is larger).
HATCH_ALONG = (45.0, 30.0)
HATCH_ALIKE = 30.0
HATCH_GRAIN = 0.25
HATCH_PLAIN = 0.4
# A cross in the same pen over a fill may show only short ends (``_short_ends``): three of END_REACH or two of STRIKE_REACH, tips
# END_OUT from the bubble's middle, END_SPREAD degrees apart, followed down to END_INK grey levels (a thin line beside solid
# ink is lighter than STRIKE_INK of it). A careless fill shows such ends as well, so they are only looked at among two or more
# fills not crossed yet, and only when they are not the student's way of filling: of up to OWN_FILLS of the sheet's single
# answers at most one in eight shows even two ends of END_REACH, and the ends are at least twice as long (``_depth``) as those
# of the row's cleanest fill. Only in pen: the mark, or half of those answers, peaks at PEN_PEAK (for two ends the answers) and
# the mark itself at END_PEN. Such a fill is SPOILT, not CROSSED.
END_REACH = 0.17
END_OUT = 0.9
END_SPREAD = 75.0
END_INK = 40.0
END_PEN = 205.0
OWN_FILLS = 16
# A crossed bubble filled again, larger, over its cross: a body of SPRAWL bubbles as round as REFILLED[0] of its hull and
# evenly dark (its lightest tenth at least REFILLED[1] of its peak). It counts beside a plainly crossed fill (HBDL0090629
# Q26), but not beside a clean one: some careful scribble-outs look the same.
REFILLED = (0.95, 0.7)
# A pen X inside a paler fill, nothing sticking out: in the bubble the ink's INNER_LEVELS percentiles (the X, the fill) are
# at least INNER_STEP apart and the first as dark as pen (INNER_PEN), and the ink above INNER_SHARES of the way between
# them is an upright X (as for an unfilled bubble, CROSS_*) at two of the three levels. Drawn cases only: no such mark, and
# no false one, was found in 13 batches.
INNER_LEVELS = (97, 40)
INNER_PEN = 200.0
INNER_STEP = 50.0
INNER_SHARES = (0.4, 0.55, 0.7)
# A small X drawn beside the fill, not over it (``_crosslets``), its middle CROSSLET_NEAR from the bubble's: points at least
# STRIKE_INK of the fill's peak dark from which four strokes leave at right places (two straight lines within CROSSLET_SLACK
# degrees) on two of the circles CROSSLET_ARMS, inked at least CROSSLET_INK of the middle: CROSSED. An X that touches the fill
# has one of its strokes in it, so there one of the circles CROSSLET_WIDE will do (straight within CROSSLET_TOUCH degrees, the
# fill without anything thinner than CROSSLET_BODY): SPOILT. The widest of them reaches past the fill's edge and counts only
# for ink joined to the fill, as a squiggle standing apart has such a point too (GBDL0071256 Q19). It belongs to the nearest
# marked bubble; a bubble that is its row's only mark has none, as nobody crosses out the only answer. It is looked for only
# where the print is known, inside the bubbles' windows (``_surroundings``): a ring round the letter or number printed beside a
# bubble meets it in four strokes as well (EBDL0060142, paper type). Above a block's first row it is looked for only as far as
# CROSSLET_HEAD, where the printed letters begin. Only in pen and only between two or more fills, none of them plainly
# crossed. A tick beside a fill has three strokes at most. Of 2,196 rows with two honest fills in pen none is misread (in
# pencil 5 were).
CROSSLET_NEAR = (0.9, 1.9)
CROSSLET_ARMS = (0.24, 0.3, 0.36)
CROSSLET_WIDE = (0.3, 0.36, 0.45)
CROSSLET_INK = 0.5
CROSSLET_SLACK = 40.0
CROSSLET_TOUCH = 30.0
CROSSLET_BODY = 1.0
CROSSLET_HEAD = 1.4
# What counts as the other, real mark beside a crossed one (``_real``): it peaks at CROSSED_SHARE of the crossed one (a
# rubbed-out rest is paler: EBDL0040177 Q13, MBDL0011343 Q1) or shades its bubble as a fill does. Dots do not, as a speck
# beside a crossed answer is where the pen rested (27 such rows in 13 batches, every one shading 2-6), unless solid: SOLID_DOT
# shading, LIGHTER as dark (GBDL0070356 Q29, a student who answers with small spots).
CROSSED_SHARE = 0.5
SOLID_DOT = 20.0

# -- Ticks (owner, 22 December 2026) --
# A tick beside a fill counts from TICK_BESIDE_FILL of the fill's peak (as before) when it is drawn full size: its ink at
# least TICK_DRAWN of its peak (nine of ten ticks in rows without a fill) and TICK_SHADE inside the ring. Smaller ones, the
# curls an eraser leaves, count from LIGHTER: in 13 batches none of the 20 small tick-shaped marks between the two shares
# was a tick.
TICK_BESIDE_FILL = 0.45
TICK_DRAWN = 0.135
TICK_SHADE = 12.0
# Without a fill in the row, a mark with less than SPECK_SHARE of the ink of the row's largest is a speck, dot or dash
# beside it and does not count (another tick always does).
SPECK_SHARE = 0.37
# A tick belongs to the bubble that holds its corner (``_corner``): the lowest point of the ink, within CORNER_REACH (across,
# down) of the bubble's middle, further off it is between two bubbles and belongs to neither; two strokes leave it upwards
# (at least CORNER_LEVEL degrees above level), CORNER_GAP degrees apart on one of the circles CORNER_ARMS or together
# CORNER_WIDTH wide.
CORNER_REACH = (0.85, 1.4)
CORNER_INSIDE = 1.05  # ...or the lowest ink inside this, where the tail of a tick below crosses the bubble (EBDL0071124 Q2)
CORNER_ARMS = (0.4, 0.55, 0.7)
CORNER_GAP = 15.0
CORNER_WIDTH = 0.5
CORNER_LEVEL = 15.0
# A mark's ink that leaves the bubble (beyond TAIL_RIM[0]; its direction from the ink within TAIL_RIM[1]) is followed along
# the stroke, TAIL_STEP pixels at a time and TAIL_SIDE to both sides, at most TAIL_LENGTH far. When it comes within
# TAIL_HOME of another bubble's corner, or TAIL_BODY of a fill, it is that mark's tail and taken out, TAIL_WIDTH to both
# sides; not when the line leads to this bubble's own corner or bends by more than TAIL_BEND inside the bubble (something
# drawn there: a zigzag over two options).
TAIL_RIM = (1.2, 0.6)
TAIL_HOME = 0.75
TAIL_BODY = 0.9
TAIL_WIDTH = 0.25
TAIL_SIDE = 0.35
TAIL_LENGTH = 9.0
TAIL_STEP = 1.5
TAIL_BEND = 0.35
# The tail of the tick below can run in line with the long arm of this bubble's own tick (EBDL0071126 Q49). What tells them
# from a tail alone is the short arm: ink that leaves the line inside the bubble, at least SIDE_ARM to the side.
SIDE_ARM = 0.5

# -- Lighter and doubtful marks --
FAINT_SHARE = 0.45  # without a fill, a mark whose peak is below this share of the darkest peak is left out
# Three or more marks whose peak is at least MANY_SHARE of the row's darkest were all counted from 1 November 2026. Since
# 22 December 2026 this holds only in rows without a fill (squiggles and loops in every option: 0.50-0.97 on MBDL001) and
# in PALE rows; beside a fill each must also be LIGHTER as filled.
MANY_SHARE = 0.5
# A mark LIGHTER as filled that the rules still left out beside the answer, or a drawn mark beside an answer that is not a
# solid fill, whose peak is at least DOUBT_SHARE of the answer's is doubtful (``_lighter``): an erased answer or a real one
# (owner, 4 November 2026: "This cannot happen as this will cause problem", MBDL0010012 Q6 and Q12; MBDL0010344 Q16). A
# loop, ring or arc beside a solid fill stays out (owner, 27 October 2026: fill only), however sharp its lines; beside a
# fainter answer a drawn mark must shade its bubble at least DRAWN_SHADE (MBDL001: the loop scribbles that were real
# answers 42-81; single arcs, curls, faint circles and smeared erasures 8-39).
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
    ink: float = 0.0  # strokes: all its ink, as darkness spread over one bubble's area (how much was drawn)
    cover: Optional[float] = None  # mean darkness above print over the whole bubble, the printed ring included


NONE = Mark("none", "", 0.0, 0.0, 0.0)


class _Row(NamedTuple):
    """One row as its bubbles' windows show it."""

    added: List[np.ndarray]  # darkness above print
    prints: List[np.ndarray]
    inks: List[Tuple[np.ndarray, np.ndarray, float]]  # strokes, all ink, ink level
    marks: List[Mark]
    strokes: List[np.ndarray]
    neighbours: List[List[Tuple[int, int]]]


class _Arm(NamedTuple):
    """A line that leaves a filled bubble's body (lengths in outer radii)."""

    at: float  # where its tip is, in degrees around the body's middle
    reach: float  # how far the tip is from the body
    out: float  # ...and from the bubble's middle
    way: float  # the direction it runs in, 0 to 180 degrees


class _Outline(NamedTuple):
    """A filled bubble's body and the lines that leave it (see STRIKE_ARMS)."""

    peak: float
    size: float  # the body, in bubbles
    body: np.ndarray
    lines: List[_Arm]
    thick: List[_Arm]  # in pen: the lines when thicker ones are left out of the body too
    ends: List[_Arm]  # the lines followed down to END_INK
    grain: Tuple[float, float]  # which way its strokes run (``_grain``)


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
    whole: np.ndarray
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
        whole=outer_distance <= 1,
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
                 debug: Optional[list] = None, siblings: Sequence = ()):
        self.image = image
        self.totals = totals  # cv2.integral of ``image``
        self.ring_of = ring_of  # block -> RingInside or None (shared with the ink looks)
        self.find_ring = find_ring  # src.engine.marks.ring_inside
        self.measurements = measurements  # id(block) -> (bubbles, averages, centre ink)
        self.siblings = list(siblings)  # the page's blocks (a column with no clean bubble borrows from one: ``_donor``)
        self.blocks: Dict[int, dict] = {}
        self.debug = debug
        self.own: Dict[tuple, Tuple[Optional[float], bool]] = {}  # option values -> how the student fills (``_own_fills``)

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
        values = np.stack([level, centre_mean, centre_low, -centre_ink])

        def cleanness(levels: np.ndarray) -> np.ndarray:
            clean, clean_mean, clean_low, clean_ink = levels * np.array([1, 1, 1, -1])[:, None]
            return ((clean[None, :] - level < QUIET_DARKENING)
                    & (centre_ink - clean_ink[None, :] <= QUIET_INK)
                    & (clean_mean[None, :] - centre_mean < QUIET_CENTRE)
                    & (clean_low[None, :] - centre_low < QUIET_LOW))

        few = len(block.rows) < FEW_ROWS
        levels = _clean_levels(values, CLEAN_GUARDS, 1 if few else CLEAN_RANK)
        quiet = cleanness(levels)
        # A block with too few clean bubbles (a one-question block, every row marked) can never be judged here...
        judged, like = int(np.count_nonzero(quiet)) >= MIN_REFERENCES, None
        if few:
            column = np.concatenate([np.arange(len(row)) for row in block.rows])
            common = np.stack([squares[column == c].max(axis=0) for c in range(width)])
            option = common.mean(axis=(1, 2))
            paper = _percentile(self.image[max(0, ys.min()):ys.max() + h, max(0, xs.min()):xs.max() + w], 90)
            if (2 * np.count_nonzero(option.max() - option >= INK_FLOOR) > width
                    or paper - common.max(axis=0).mean() >= INK_FLOOR):
                judged = False
            like = self._like(block) if len(block.rows) > 1 else None
            if like is not None:  # ...unless a like block shows its clean print
                lent = np.stack([self._block(other)["levels"][:, c] for other, c in like], axis=1)
                if not judged or np.any(lent[1] - option < QUIET_CENTRE):
                    levels = _clean_levels(values, CLEAN_GUARDS, 1, lent)
                    quiet, judged = cleanness(levels), True
                else:
                    like = None  # its print is another
        data = {"ink": centre_ink, "quiet": quiet, "level": levels[0], "levels": levels, "like": like, "references": {},
                "rows": {}, "geometry": None, "judged": judged}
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
        source, option = self._donor(block, data, column)
        quiet = self._block(source)["quiet"]
        bubbles = [row[option] for r, row in enumerate(source.rows) if option < len(row) and quiet[r, option]]
        if len(bubbles) < MIN_REFERENCES:
            source, quiet = block, data["quiet"]
            bubbles = [b for r, row in enumerate(block.rows) for c, b in enumerate(row) if quiet[r, c]]
        placed = geometry
        if len(bubbles) < MIN_REFERENCES and data["like"] is not None:
            source, option = data["like"][column]
            lender = self._block(source)
            quiet, placed = lender["quiet"], self._geometry(source, lender)
            bubbles = [row[option] for r, row in enumerate(source.rows) if option < len(row) and quiet[r, option]]
        result = None
        if len(bubbles) >= MIN_REFERENCES:
            windows = np.stack([_window(self.image, *self._centre(source, b, placed), geometry.half) for b in bubbles])
            reference = np.median(windows, axis=0).astype(np.float32)
            paper = _percentile(reference, 90)
            printed = cv2.dilate(np.maximum(paper - reference, 0), np.ones((3, 3), np.uint8))
            blank = (printed < PAPER_PRINT) & geometry.collar
            result = (printed, paper, blank, _paper_level(reference[blank]))
        data["references"][column] = result
        return result

    def _donor(self, block, data, column: int) -> tuple:
        """(block, option) whose clean bubbles stand for this option's print: its own, unless it has none (a student who
        marks this option in every row; see COLUMN_GUARD). Then the same option in another block of the same bubbles,
        or, when no block has it clean, the page's cleanest option."""
        least = data["level"][column] + COLUMN_GUARD
        found = []
        for other in self.siblings or [block]:
            if tuple(other.bubble_size) == tuple(block.bubble_size) and id(other) in self.measurements:
                candidate = self._block(other)
                if candidate["judged"]:
                    same = [b.value for b in other.rows[0]] == [b.value for b in block.rows[0]]
                    found += [(same and c == column, level, other, c) for c, level in enumerate(candidate["level"])
                              if level >= least]
        if not found:
            return block, column
        cleanest = max(level for _, level, _, _ in found)
        return max((item for item in found if item[1] > cleanest - COLUMN_GUARD), key=lambda item: item[:2])[2:]

    def _like(self, block) -> Optional[List[tuple]]:
        """For each option of a block of few rows, the (block, option) whose clean bubbles show the same print (see FEW_ROWS):
        the same option where a like block has it clean, else its cleanest one. None when the page has no like block."""
        options = {bubble.value for row in block.rows for bubble in row}
        found = []
        for other in self.siblings:
            if (len(other.rows) >= FEW_ROWS and id(other) in self.measurements
                    and all(abs(a - b) <= LIKE_SIZE * b for a, b in zip(other.bubble_size, block.bubble_size))
                    and options <= {bubble.value for bubble in other.rows[0]}):
                candidate = self._block(other)
                clean = np.count_nonzero(candidate["quiet"], axis=0) >= MIN_REFERENCES
                found += [(level, bubble.value, other, c)
                          for c, (level, bubble) in enumerate(zip(candidate["level"], other.rows[0])) if clean[c]]
        if not found:
            return None
        cleanest = max(level for level, _, _, _ in found)
        found = [item for item in found if item[0] > cleanest - COLUMN_GUARD]
        return [max(found, key=lambda item: (item[1] == bubble.value, item[0]))[2:] for bubble in max(block.rows, key=len)]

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
        read = self._row(block, row_index)
        if read is None:
            return None
        row = block.rows[row_index]
        marks, strokes = list(read.marks), list(read.strokes)
        fills = {c for c, mark in enumerate(marks)
                 if mark.strength >= SCRIBBLE_FILL and mark.kind != "cancel" and mark.shape != "tick"}
        ticks = [c for c, mark in enumerate(marks) if mark.shape == "tick"]
        for c, mark in enumerate(marks):
            if mark.kind in ("stroke", "cancel"):
                tail, own = self._foreign(block, row_index, c)
                if tail is not None:  # the tail of a tick or fill in another bubble
                    ink, area, level = read.inks[c]
                    strokes[c] = strokes[c] & ~tail
                    marks[c] = _classify(np.where(tail, 0, read.added[c]), strokes[c], area & ~tail, level, read.prints[c],
                                         geometry)
                # An X has no corner; beside other ticks one that has is a tick crossed by a tail.
                own = own or ticks and marks[c].kind == "cancel" and _corner(strokes[c], geometry) is not None
                other = marks[c].kind == "cancel" or marks[c].kind == "stroke" and marks[c].shape != "tick"
                if own and other and not fills - {c} and marks[c].peak >= PALE:
                    marks[c] = _as_tick(read.added[c], strokes[c], geometry)
        struck = [0] * len(marks)
        if sum(mark.kind != "none" for mark in marks) > 1:
            struck = self._crossed_out(block, row_index, marks, read)
            strongest = max(mark.strength for mark in marks)
            for c, mark in enumerate(marks):
                if mark.kind == "fill" and not struck[c] and mark.strength < LIGHTER * strongest:
                    marks[c] = _recentred(mark, read.added[c], self._open(data, geometry, read.neighbours[c]), geometry)
        passing = {c for c, mark in enumerate(marks) if any(struck) and mark.kind == "stroke" and mark.shape != "dot"
                   and len(_exits(strokes[c], geometry)) > 1 and _corner(strokes[c], geometry) is None}
        chosen = _choose(marks, struck, passing)
        doubtful = _lighter(marks, chosen, struck)
        kept = [c for c, keep in enumerate(chosen) if keep]
        if doubtful or len(kept) > 1:
            # Compared with the row's strongest answer, so the scan's sharpness and the pencil cancel out.
            answer = max(kept, key=lambda c: marks[c].strength)
            if marks[answer].peak < PEN_PEAK:
                reference = _smear(read.added[answer], strokes[answer], geometry)
                for c in doubtful:
                    chosen[c] = _sharp(_smear(read.added[c], strokes[c], geometry), reference)
                for c in kept:
                    if c != answer and marks[c].kind == "fill" and _rubbed(
                            read.added[c][geometry.interior], _smear(read.added[c], strokes[c], geometry), reference):
                        chosen[c] = False
        chosen = _pair(marks, chosen)
        if self.debug is not None:
            self.debug.append((row[0].label, marks, chosen))
        return chosen

    def _row(self, block, row_index: int) -> Optional[_Row]:
        """What each option of one row holds, each bubble looked at through its own window (kept: the rows above and
        below ask for it too, ``_foreign``)."""
        data = self._block(block)
        if row_index in data["rows"]:
            return data["rows"][row_index]
        geometry = self._geometry(block, data)
        row = block.rows[row_index]
        added, prints = [], []
        for column, bubble in enumerate(row):
            seen = self._added(block, data, bubble, column, geometry)
            if seen is None:
                data["rows"][row_index] = None
                return None
            added.append(seen[0])
            prints.append(seen[1])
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
                inks[c] = (ink, area, inks[c][2])
                strokes[c] = ink
        data["rows"][row_index] = _Row(added, prints, inks, marks, strokes, neighbours)
        return data["rows"][row_index]

    def _added(self, block, data, bubble, column: int, geometry: _Geometry) -> Optional[Tuple[np.ndarray, np.ndarray]]:
        """One bubble's window as (darkness above print, print), or None without a clean reference."""
        reference = self._reference(block, data, column, geometry)
        if reference is None:
            return None
        printed, paper, blank, blank_paper = reference
        window = _window(self.image, *self._centre(block, bubble, geometry), geometry.half).astype(np.float32)
        local = _paper_level(window[blank])
        if local < blank_paper:  # a shadow over this part of the page
            window *= min(MAX_GAIN, blank_paper / max(local, 1.0))
        return np.maximum(np.maximum(paper - window, 0) - printed, 0), printed

    def _foreign(self, block, row_index: int, column: int) -> Tuple[Optional[np.ndarray], bool]:
        """(The ink in one option's window that is the tail of a tick or fill in another bubble, or None; whether the mark is
        a tick of its own whose long arm ends at another bubble's mark).

        Every place where the mark leaves the bubble is followed outwards along the stroke (``_follow``); when that
        leads to the stroke's corner or to a fill in another bubble of this row, the row above or the row below, the
        stroke is followed back inwards and its ink is that bubble's, unless it leads to this bubble's own corner."""
        data = self._block(block)
        geometry = data["geometry"]
        unit = geometry.unit
        ink, _, level = data["rows"][row_index].inks[column]
        exits = _exits(ink, geometry)
        if not exits:
            return None, False
        bubble = block.rows[row_index][column]
        homes = []  # (x, y, how near a stroke must come) of the other bubbles' corners and fills, from this bubble's centre
        for r in range(max(0, row_index - 1), min(len(block.rows), row_index + 2)):
            read = self._row(block, r)
            for c, mark in enumerate(read.marks if read is not None else ()):
                if (r, c) == (row_index, column) or mark.kind == "none":
                    continue
                ox, oy = block.rows[r][c].x - bubble.x, block.rows[r][c].y - bubble.y
                if mark.kind == "fill" or mark.strength >= SCRIBBLE_FILL:
                    homes.append((ox, oy, TAIL_BODY * unit))
                else:
                    corner = _corner(read.inks[c][0], geometry)
                    if corner is not None:
                        homes.append((ox + corner[0], oy + corner[1], TAIL_HOME * unit))
        if not homes:
            return None, False
        own = _corner(ink, geometry)
        around = self._surroundings(block, row_index, column, geometry)
        threshold = max(CONTINUE_FLOOR, CONTINUE_SHARE * level)
        tail, reaches = np.zeros(ink.shape, np.uint8), False
        for start, (dx, dy) in exits:
            out = _follow(around, start, (dx, dy), threshold, unit)
            if not any(math.hypot(x - hx, y - hy) <= near for x, y in out for hx, hy, near in homes):
                continue
            back = _follow(around, start, (-dx, -dy), threshold, unit)
            if own is not None and any(math.hypot(x - own[0], y - own[1]) <= TAIL_HOME * unit for x, y in back):
                reaches = True
                continue  # this bubble's own tick: its long arm reaches the other bubble
            if _bend([(x, y) for x, y in back if math.hypot(x, y) <= unit]) > TAIL_BEND * unit:
                continue  # it turns inside the bubble: something drawn there, not a line on its way
            points = np.rint(np.array([start] + back, np.float32) + geometry.half).astype(np.int32).reshape(-1, 1, 2)
            if _side_arm(ink, points, geometry):
                reaches = True
                continue  # a tick of this bubble, its long arm in line with the tail of the tick below
            cv2.polylines(tail, [points], False, 1, max(1, int(round(2 * TAIL_WIDTH * unit))))
        return tail.astype(bool) if tail.any() else None, reaches

    def _crossed_out(self, block, row_index: int, marks: Sequence[Mark], read: _Row) -> List[int]:
        """How plainly each option of one row is crossed out, over the mark or beside it (0, SPOILT or CROSSED); only fills
        and heavy drawn marks are."""
        data = self._block(block)
        geometry = data["geometry"]
        lines = {}
        for c, mark in enumerate(marks):
            if mark.kind == "fill" or mark.kind == "stroke" and mark.shape != "tick" and (
                    mark.strength >= STRIKE_LEAST or mark.ink >= SCRIBBLE_FILL):
                lines[c] = _outline(read.added[c], self._open(data, geometry, read.neighbours[c]), geometry)
        struck = [0] * len(marks)
        strongest = max(mark.strength for mark in marks)
        for c, outline in lines.items():
            alike = [lines[o].grain for o in lines if o != c and marks[o].strength >= strongest / 2]
            struck[c] = _struck(outline, alike, read.added[c], geometry)
        left = [c for c in lines if not struck[c] and lines[c].ends]
        if left and sum(mark.kind == "fill" and not struck[c] for c, mark in enumerate(marks)) > 1:
            usual, tidy = self._own_fills(block)
            least = min(_depth(outline.ends) for c, outline in lines.items() if not struck[c])
            for c in left:
                ends, peak = lines[c].ends, lines[c].peak
                if (tidy and peak >= END_PEN and _depth(ends) >= 2 * least
                        and _short_ends(ends, max(peak, usual) >= PEN_PEAK, usual >= PEN_PEAK)):
                    struck[c] = SPOILT
        full = [c for c, mark in enumerate(marks) if mark.kind == "fill" and mark.strength >= LIGHTER * strongest]
        if len(full) > 1 and max(struck[c] for c in full) < CROSSED and max(marks[c].peak for c in full) >= PEN_PEAK:
            for c in full:
                struck[c] = max(struck[c], self._crosslet(block, row_index, c, marks[c].peak))
        return struck

    def _own_fills(self, block) -> Tuple[float, bool]:
        """How the student fills when nothing else is marked: (the median peak of up to OWN_FILLS single answers of this page;
        whether there are some and at most one in eight of them shows short ends on two sides)."""
        values = tuple(bubble.value for bubble in block.rows[0])
        if values not in self.own:
            peaks, ends = [], 0
            for other in [block] + [other for other in self.siblings if other is not block]:
                if (tuple(other.bubble_size) != tuple(block.bubble_size) or id(other) not in self.measurements
                        or tuple(bubble.value for bubble in other.rows[0]) != values or not self._block(other)["judged"]):
                    continue
                data = self._block(other)
                geometry = self._geometry(other, data)
                for r in np.flatnonzero(np.count_nonzero(~data["quiet"], axis=1) == 1):
                    c = int(np.flatnonzero(~data["quiet"][r])[0])
                    if len(peaks) >= OWN_FILLS or data["ink"][r, c] < SOLID_CENTRE_INK:
                        continue
                    added = self._added(other, data, other.rows[r][c], c, geometry)
                    if added is not None:
                        outline = _outline(added[0], self._open(data, geometry, self._neighbours(other, r)[c]), geometry)
                        peaks.append(outline.peak)
                        ends += _spread(_tips(outline.ends, END_REACH, END_OUT)) >= END_SPREAD
            self.own[values] = (float(np.median(peaks)) if peaks else 0.0, bool(peaks) and ends <= len(peaks) / 8)
        return self.own[values]

    def _crosslet(self, block, row_index: int, column: int, peak: float) -> int:
        """Whether a small cross is drawn beside a filled bubble, not over it, and nearer to it than to any other mark's
        bubble: CROSSED, SPOILT (it touches the fill) or 0 (see CROSSLET_NEAR)."""
        geometry = self._block(block)["geometry"]
        unit = geometry.unit
        around = self._surroundings(block, row_index, column, geometry)
        if row_index == 0:  # the printed letters over the block
            around[:max(0, (around.shape[0] - 1) // 2 - int(CROSSLET_HEAD * unit))] = 0
        bubble = block.rows[row_index][column]
        others = []  # the other bubbles near this one that the cross may belong to, from its centre
        for r in range(max(0, row_index - 1), min(len(block.rows), row_index + 2)):
            read = self._row(block, r)
            marked = [c for c, mark in enumerate(read.marks if read is not None else ()) if mark.kind != "none"]
            if len(marked) > 1:
                others += [(block.rows[r][c].x - bubble.x, block.rows[r][c].y - bubble.y)
                           for c in marked if (r, c) != (row_index, column)]
        for grade, found in zip((CROSSED, SPOILT), _crosslets(around, geometry, STRIKE_INK * peak)):
            if any(all(math.hypot(x - ox, y - oy) > math.hypot(x, y) for ox, oy in others) for x, y in found):
                return grade
        return 0

    def _surroundings(self, block, row_index: int, column: int, geometry: _Geometry) -> np.ndarray:
        """Darkness above print around one bubble as far as its neighbours' far sides: every pixel from the window of
        the bubble nearest to it, and plain darkness below the paper between windows. Beyond the outermost windows, where
        letters and numbers are printed that no window shows, there is nothing. Its middle is the bubble's centre."""
        cx, cy = self._centre(block, block.rows[row_index][column], geometry)
        around = {}
        for r in range(max(0, row_index - 1), min(len(block.rows), row_index + 2)):
            read = self._row(block, r)
            if read is not None:
                for c, bubble in enumerate(block.rows[r]):
                    x, y = self._centre(block, bubble, geometry)
                    around[int(round(x)) - int(round(cx)), int(round(y)) - int(round(cy))] = read.added[c]
        near = [at for at in around if max(abs(at[0]), abs(at[1])) <= TAIL_LENGTH * geometry.unit]
        half = max(max(abs(ox), abs(oy)) for ox, oy in near) + geometry.half
        page = _window(self.image, cx, cy, half).astype(np.float32)
        result = np.maximum(_percentile(page, 90) - page, 0)
        yy, xx = np.mgrid[-half:half + 1, -half:half + 1]
        nearest = np.full(result.shape, np.inf)
        for ox, oy in near:
            y0, x0 = oy + half - geometry.half, ox + half - geometry.half
            place = (slice(y0, y0 + 2 * geometry.half + 1), slice(x0, x0 + 2 * geometry.half + 1))
            distance = (xx[place] - ox) ** 2 + (yy[place] - oy) ** 2
            closer = distance < nearest[place]
            result[place][closer] = around[ox, oy][closer]
            nearest[place][closer] = distance[closer]
        known = np.zeros(result.shape, bool)
        left, top = np.min(near, axis=0) + half - geometry.half
        right, bottom = np.max(near, axis=0) + half + geometry.half + 1
        known[top:bottom, left:right] = True
        return np.where(known, result, 0)

    @staticmethod
    def _open(data: dict, geometry: _Geometry, neighbours) -> np.ndarray:
        """The whole window without the nearby bubbles (the arms of a cross run past the collar)."""
        kept = data.setdefault("open", {})
        key = tuple(neighbours)
        if key not in kept:
            free = np.ones(geometry.collar.shape, bool)
            for ox, oy in neighbours:
                free &= ((geometry.xx - ox) / geometry.orx) ** 2 + ((geometry.yy - oy) / geometry.ory) ** 2 > NEIGHBOUR_RADIUS ** 2
            kept[key] = free
        return kept[key]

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


def _clean_levels(values: np.ndarray, guards: np.ndarray, rank: int = CLEAN_RANK,
                  usual: Optional[np.ndarray] = None) -> np.ndarray:
    """Each measure's clean level per column (``values``: measure x row x column, higher is cleaner): the
    column's ``rank``-th cleanest bubble, or the ``usual`` level (measure x column; by default the middle of
    the block's columns) when the column is more than the measure's guard below it (every row marked)."""
    ordered = np.sort(values, axis=1)  # missing options (NaN, shorter rows) sort last
    present = np.count_nonzero(~np.isnan(values), axis=1)
    rank = np.minimum(rank, present)
    measures, columns = np.indices(present.shape)
    levels = ordered[measures, present - rank, columns]
    if usual is None:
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


def _disc(radius: float) -> np.ndarray:
    size = max(1, int(round(radius)))
    yy, xx = np.mgrid[-size:size + 1, -size:size + 1]
    return (xx * xx + yy * yy <= radius * radius + 0.5).astype(np.uint8)


def _bearings(angles: np.ndarray) -> List[np.ndarray]:
    """Groups of neighbouring directions (degrees), as index arrays."""
    order = np.argsort(angles)
    ordered = angles[order]
    groups = np.split(order, np.flatnonzero(np.diff(ordered) > ARM_GAP) + 1)
    if len(groups) > 1 and ordered[0] + 360 - ordered[-1] <= ARM_GAP:
        groups[0] = np.concatenate((groups.pop(), groups[0]))
    return groups


def _spread(bearings: Sequence[float]) -> float:
    """The widest angle between two of some directions (0 to 180)."""
    return max((180 - abs(180 - abs(a - b) % 360) for i, a in enumerate(bearings) for b in bearings[i + 1:]), default=0.0)


def _outline(added: np.ndarray, free: np.ndarray, geometry: _Geometry) -> _Outline:
    """A filled bubble's body and the lines that leave it (see STRIKE_ARMS)."""
    bubble = math.pi * geometry.orx * geometry.ory
    peak = _percentile(added[free & geometry.collar], 99)
    radius = np.hypot(geometry.xx / geometry.orx, geometry.yy / geometry.ory)
    solid = ((added >= max(INK_FLOOR, INK_SHARE_OF_PEAK * peak)) & free).astype(np.uint8)
    solid = cv2.morphologyEx(solid, cv2.MORPH_CLOSE, _disc(SCRIBBLE_GAP / 2)) > 0
    seen = []
    for level in (STRIKE_INK * peak, min(STRIKE_INK * peak, END_INK)):
        ink = (added >= max(INK_FLOOR, level)) & free
        seen.append((_closed(solid, ink, free, bubble), ink))
    body, lines = _arms(*seen[0], radius, STRIKE_ARMS[0], geometry)
    if not body.any():
        return _Outline(peak, 0.0, body, [], [], [], (0.0, 0.0))
    thick = _arms(*seen[0], radius, STRIKE_ARMS[1], geometry)[1] if peak >= PEN_PEAK else []
    ends = lines
    if STRIKE_INK * peak > END_INK:
        solid, ink = seen[1]
        # A smudge is as pale as a thin line but wide.
        smudge = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_OPEN, _disc(STRIKE_ARMS[0] * geometry.unit / 2)) > 0
        smudge &= cv2.dilate(body.astype(np.uint8), _disc(ARM_ROOT[1])) == 0
        ends = _arms(solid, ink & ~smudge, radius, STRIKE_ARMS[0], geometry)[1]
    return _Outline(peak, np.count_nonzero(body) / bubble, body, lines, thick, ends, _grain(added, body))


def _closed(solid: np.ndarray, ink: np.ndarray, free: np.ndarray, bubble: float) -> np.ndarray:
    """A mark's solid ink with the paper its lines enclose (holes up to STRIKE_HOLE of a bubble) filled in."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats((~(solid | ink)).astype(np.uint8), connectivity=4)
    open_ = np.concatenate((labels[0], labels[-1], labels[:, 0], labels[:, -1], labels[~free],
                            np.flatnonzero(stats[:, cv2.CC_STAT_AREA] > STRIKE_HOLE * bubble)))
    holes = (labels > 0) & ~np.isin(labels, np.unique(open_))
    if not holes.any():
        return solid.astype(np.uint8)
    rim = cv2.dilate(holes.astype(np.uint8), _disc(3)) > 0  # with the lines around them
    return (solid | holes | (rim & ink)).astype(np.uint8)


def _grain(added: np.ndarray, body: np.ndarray) -> Tuple[float, float]:
    """Which way a fill's strokes run: (how much they share one direction, 0 to 1; that direction in degrees)."""
    inner = cv2.erode(body.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    inner = inner if np.count_nonzero(inner) > MIN_CORE_PIXELS else body
    gx, gy = cv2.Sobel(added, cv2.CV_32F, 1, 0, ksize=3)[inner], cv2.Sobel(added, cv2.CV_32F, 0, 1, ksize=3)[inner]
    xx, yy, xy = float((gx * gx).sum()), float((gy * gy).sum()), float((gx * gy).sum())
    # Darkness changes across a stroke, so the stroke runs at right angles to it.
    return math.hypot(xx - yy, 2 * xy) / max(xx + yy, 1e-6), (math.degrees(math.atan2(2 * xy, xx - yy)) / 2 + 90) % 180


def _struck(outline: _Outline, others: Sequence[Tuple[float, float]], added: np.ndarray, geometry: _Geometry) -> int:
    """How plainly a filled bubble is crossed out: CROSSED (lines leave its body on opposite sides, or a pen X lies inside
    a paler fill), SPOILT (scribbled over far beyond the bubble) or 0. ``others``: the grain of the row's other fills."""
    if not outline.body.any():
        return 0
    if _inner_cross(added, geometry):
        return CROSSED
    four = outline.peak >= PEN_PEAK and len(_tips(outline.ends, STRIKE_REACH, STRIKE_NEAR)) >= 4
    if (_opposite(outline.lines) or _opposite(outline.thick) or four) and not _hatched(outline, others):
        # A bubble crossed and then filled again, larger and evenly, over the cross is less plainly crossed than another.
        return SPOILT if _refilled(added, outline, geometry) else CROSSED
    return SPOILT if outline.size >= SPRAWL else 0


def _hatched(outline: _Outline, others: Sequence[Tuple[float, float]]) -> bool:
    """Whether the lines that leave a fill are the ends of the strokes it is filled with (see HATCH_ALONG)."""
    grain, way = outline.grain
    along = HATCH_ALONG[outline.peak >= PEN_PEAK]
    if grain < HATCH_GRAIN or any(_turned(arm.way, way) > along for arm in outline.lines if arm.out >= 1):
        return False
    return (grain >= HATCH_PLAIN and outline.peak < PEN_PEAK and outline.size <= 1
            or any(other >= HATCH_GRAIN and _turned(at, way) <= HATCH_ALIKE for other, at in others))


def _turned(first: float, second: float) -> float:
    """Degrees between two undirected lines (0 to 90)."""
    return abs((first - second + 90) % 180 - 90)


def _arms(solid: np.ndarray, ink: np.ndarray, radius: np.ndarray, width: float,
          geometry: _Geometry) -> Tuple[np.ndarray, List[_Arm]]:
    """A filled bubble's body (``solid`` without anything thinner than ``width``) and the lines that leave it."""
    unit = geometry.unit
    _, labels = cv2.connectedComponents(cv2.morphologyEx(solid, cv2.MORPH_OPEN, _disc(width * unit / 2)))
    inside = np.unique(labels[geometry.core])
    body = np.isin(labels, inside[inside > 0])
    arms: List[_Arm] = []
    if not body.any():
        return body, arms
    cx, cy = float(geometry.xx[body].mean()), float(geometry.yy[body].mean())
    distance = cv2.distanceTransform((~body).astype(np.uint8), cv2.DIST_L2, 5)
    count, labels = cv2.connectedComponents((ink & (distance > ARM_ROOT[0])).astype(np.uint8), connectivity=8)
    for index in range(1, count):
        arm = labels == index
        reach = distance[arm]
        if reach.min() > ARM_ROOT[1] or reach.max() < END_REACH * unit:
            continue
        x, y = geometry.xx[arm], geometry.yy[arm]
        root = reach <= reach.min() + 1.5
        rx, ry = x[root], y[root]
        far = reach >= END_REACH * unit
        x, y, out, reach = x[far], y[far], radius[arm][far], reach[far]
        bearing = np.degrees(np.arctan2(y - cy, x - cx)) % 360
        for group in _bearings(bearing):
            tip = group[np.argmax(reach[group])]
            near = np.argsort(np.hypot(rx - x[tip], ry - y[tip]))[:4]
            way = math.degrees(math.atan2(y[tip] - ry[near].mean(), x[tip] - rx[near].mean())) % 180
            arms.append(_Arm(float(bearing[tip]), float(reach[tip]) / unit, float(out[tip]), way))
    return body, arms


def _tips(arms: Sequence[_Arm], reach: float, out: float) -> List[float]:
    """The directions of the lines that reach far enough from the body and from the bubble's middle."""
    return [arm.at for arm in arms if arm.reach >= reach
            and (arm.out >= out or arm.reach >= STRIKE_LONG and arm.out >= STRIKE_NEAR)]


def _opposite(arms: Sequence[_Arm]) -> bool:
    """Whether two lines stick out of the bubble on opposite sides."""
    return _spread(_tips(arms, STRIKE_REACH, STRIKE_OUT)) >= STRIKE_OPPOSITE


def _depth(arms: Sequence[_Arm]) -> float:
    """How far a fill's ends reach on two sides: the longest reach that two of them END_SPREAD apart have (0 without)."""
    return max((min(a.reach, b.reach) for a in arms for b in arms
                if min(a.out, b.out) >= STRIKE_NEAR and _spread((a.at, b.at)) >= END_SPREAD), default=0.0)


def _short_ends(arms: Sequence[_Arm], three: bool, two: bool) -> bool:
    """Whether a fill shows the short ends of a cross: three of them, or two longer ones (see END_REACH)."""
    short, long_ = _tips(arms, END_REACH, END_OUT), _tips(arms, STRIKE_REACH, END_OUT)
    return (three and len(short) >= 3 and _spread(short) >= END_SPREAD) or (two and _spread(long_) >= END_SPREAD)


def _refilled(added: np.ndarray, outline: _Outline, geometry: _Geometry) -> bool:
    """Whether a fill is a large, even, round blob (a scribble over a bubble is ragged or shows its lines; see REFILLED)."""
    if outline.size < SPRAWL:
        return False
    edges, _ = cv2.findContours(outline.body.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    edge = max(edges, key=cv2.contourArea)
    round_ = cv2.contourArea(edge) >= REFILLED[0] * cv2.contourArea(cv2.convexHull(edge))
    return bool(round_ and _percentile(added[outline.body], 10) >= REFILLED[1] * outline.peak)


def _inner_cross(added: np.ndarray, geometry: _Geometry) -> bool:
    """Whether a pen X lies inside a paler fill without sticking out (see INNER_LEVELS)."""
    values = added[geometry.core]
    dark, pale = _percentile(values, INNER_LEVELS[0]), _percentile(values, INNER_LEVELS[1])
    if dark < INNER_PEN or dark - pale < INNER_STEP:
        return False
    found = 0
    for share in INNER_SHARES:
        mask = (added >= pale + share * (dark - pale)) & geometry.collar
        _, labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
        inside = np.unique(labels[mask & geometry.core])
        mask = np.isin(labels, inside[inside > 0])
        ys, xs = np.nonzero(mask)
        points = np.column_stack((xs - geometry.half, ys - geometry.half)).astype(np.float32)
        found += len(points) >= MIN_CORE_PIXELS and _Strokes(points).crossed(mask, geometry.unit)
    return found >= 2


def _recentred(mark: Mark, added: np.ndarray, free: np.ndarray, geometry: _Geometry) -> Mark:
    """A solid fill placed largely outside its bubble, with its strength measured around its own middle (see OFF_CENTRE)."""
    solid = ((added >= OFF_SOLID * mark.peak) & free).astype(np.uint8)
    solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, _disc(OFF_DEPTH * geometry.unit))
    count, _, stats, middles = cv2.connectedComponentsWithStats(solid, connectivity=8)
    if count < 2:
        return mark
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    dx, dy = middles[largest] - geometry.half
    if (stats[largest, cv2.CC_STAT_AREA] < OFF_AREA * math.pi * geometry.orx * geometry.ory
            or not OFF_CENTRE * geometry.unit <= math.hypot(dx, dy) <= geometry.unit):
        return mark
    around = np.hypot((geometry.xx - dx) / geometry.orx, (geometry.yy - dy) / geometry.ory)
    ink = (added >= INK_SHARE_OF_PEAK * mark.peak) & free
    if np.count_nonzero(ink & (around <= NEIGHBOUR_RADIUS)) < OFF_WHOLE * np.count_nonzero(ink):
        return mark  # a scribble, not one fill
    own = np.roll(geometry.interior, (int(round(dy)), int(round(dx))), axis=(0, 1))
    return mark._replace(strength=max(mark.strength, float(np.mean(added[own]))))


def _crosslets(shade: np.ndarray, geometry: _Geometry, level: float) -> Tuple[np.ndarray, np.ndarray]:
    """The middles of small crosses in the picture around a filled bubble (x, y from its centre): those that stand free, and
    those that touch the fill (see CROSSLET_NEAR)."""
    unit, half = geometry.unit, (shade.shape[0] - 1) // 2
    ys, xs = np.nonzero(shade >= level)
    away = np.hypot(xs - half, ys - half)
    near = (away >= CROSSLET_NEAR[0] * unit) & (away <= CROSSLET_NEAR[1] * unit)
    xs, ys = xs[near].astype(np.float32), ys[near].astype(np.float32)
    if not xs.size:
        return np.empty((0, 2)), np.empty((0, 2))
    solid = (shade >= INK_SHARE_OF_PEAK / STRIKE_INK * level).astype(np.uint8)
    solid = cv2.morphologyEx(solid, cv2.MORPH_CLOSE, _disc(SCRIBBLE_GAP / 2))
    _, labels = cv2.connectedComponents(cv2.morphologyEx(solid, cv2.MORPH_OPEN, _disc(CROSSLET_BODY * unit / 2)))
    middle = labels[half - int(unit / 2):half + int(unit / 2) + 1, half - int(unit / 2):half + int(unit / 2) + 1]
    body = cv2.dilate(np.isin(labels, np.unique(middle[middle > 0])).astype(np.float32), np.ones((3, 3), np.uint8))
    ink = CROSSLET_INK * cv2.remap(cv2.blur(shade, (3, 3)), xs.reshape(1, -1), ys.reshape(1, -1), cv2.INTER_NEAREST).ravel()
    outside = body[ys.astype(int), xs.astype(int)] == 0
    free = sum(_four_ways(shade, xs, ys, radius * unit, ink, CROSSLET_SLACK).astype(int) for radius in CROSSLET_ARMS) >= 2
    seen = np.array([_four_ways(shade, xs, ys, radius * unit, ink, CROSSLET_TOUCH, body) for radius in CROSSLET_WIDE])
    _, pieces = cv2.connectedComponents((shade >= level).astype(np.uint8), connectivity=8)
    seen[-1] &= np.isin(pieces[ys.astype(int), xs.astype(int)], np.unique(pieces[body > 0]))
    touching = outside & seen.any(axis=0)
    points = np.column_stack((xs - half, ys - half))
    return points[free], points[touching]


def _four_ways(shade: np.ndarray, xs: np.ndarray, ys: np.ndarray, radius: float, ink: np.ndarray, slack: float,
               body: Optional[np.ndarray] = None) -> np.ndarray:
    """For each point whether four strokes cross the circle around it in two straight lines; one of them may be the fill's
    ``body``, which is wider than a stroke."""
    at = np.arange(0, 360, 10)
    px = xs[:, None] + radius * np.cos(np.radians(at), dtype=np.float32)
    py = ys[:, None] + radius * np.sin(np.radians(at), dtype=np.float32)
    inked = cv2.remap(shade, px, py, cv2.INTER_LINEAR) >= ink[:, None]
    filled = np.zeros(inked.shape, bool)
    if body is not None:
        filled = cv2.remap(body, px, py, cv2.INTER_NEAREST) > 0
        inked |= filled
    rises = inked & ~np.roll(inked, 1, axis=1)
    found = np.zeros(xs.size, bool)
    for index in np.flatnonzero(rises.sum(axis=1) == 4):
        starts = np.flatnonzero(rises[index])
        ends = np.flatnonzero(inked[index] & ~np.roll(inked[index], -1))
        if ends[0] < starts[0]:
            ends = np.roll(ends, -1)
        widths = (ends - starts) % at.size
        arms = (starts + widths / 2) * 10
        wide = [bool(filled[index][np.arange(start, start + width + 1) % at.size].any()) for start, width in zip(starts, widths)]
        gaps = np.diff(np.append(arms, arms[0] + 360))
        found[index] = sum(wide) <= 1 and gaps.min() >= CROSSLET_SLACK and all(
            abs(arms[i + 2] - arms[i] - 180) <= (max(slack, 5 * max(widths[i], widths[i + 2])) if wide[i] or wide[i + 2] else slack)
            for i in (0, 1))
    return found


def _corner(ink: np.ndarray, geometry: _Geometry) -> Optional[Tuple[float, float]]:
    """The corner of a tick in this bubble, from its centre: the lowest point of the mark's ink when two strokes leave it
    (a loop, letter or scribble has one too; a slash or a tail passing through has none), or None. When the ink's lowest
    point is none, the tail of a tick below may run through: then the lowest point inside the bubble is looked at."""
    _, labels = cv2.connectedComponents(ink.astype(np.uint8), connectivity=8)
    inside = np.unique(labels[ink & geometry.core])
    mark = np.isin(labels, inside[inside > 0])
    for part in (mark, mark & (np.hypot(geometry.xx / geometry.orx, geometry.yy / geometry.ory) <= CORNER_INSIDE)):
        found = _corner_of(part, geometry)
        if found is not None:
            return found
    return None


def _corner_of(mark: np.ndarray, geometry: _Geometry) -> Optional[Tuple[float, float]]:
    ys, xs = np.nonzero(mark)
    if not ys.size:
        return None
    lowest = xs[ys >= ys.max() - 1]
    if np.diff(np.unique(lowest)).max(initial=0) > CORNER_WIDTH * geometry.unit:
        return None  # two feet on one level: an X or a letter
    x, y = float(np.median(lowest)) - geometry.half, float(ys.max() - geometry.half)
    if abs(x) > CORNER_REACH[0] * geometry.orx or abs(y) > CORNER_REACH[1] * geometry.ory:
        return None
    distance = np.hypot(geometry.xx - x, geometry.yy - y)
    for radius in CORNER_ARMS:
        ring = mark & (np.abs(distance - radius * geometry.unit) <= 1.0)
        at = np.sort(np.degrees(np.arctan2(y - geometry.yy[ring], geometry.xx[ring] - x)))  # 90 is straight up
        if not at.size:
            continue
        arms = np.split(at, np.flatnonzero(np.diff(at) > CORNER_GAP) + 1)
        if len(arms) == 1:
            two = np.radians(at[-1] - at[0]) * radius >= CORNER_WIDTH  # two strokes close together
        else:
            two = sum(CORNER_LEVEL <= arm.mean() <= 180 - CORNER_LEVEL for arm in arms) >= 2
        if two:
            return x, y
    return None


def _side_arm(ink: np.ndarray, path: np.ndarray, geometry: _Geometry) -> bool:
    """Whether a stroke at least SIDE_ARM long leaves a line through the bubble sideways: the short arm of a tick."""
    away = np.ones(ink.shape, np.uint8)
    cv2.polylines(away, [path], False, 0, 1)
    away = cv2.distanceTransform(away, cv2.DIST_L2, 5)
    beside = ink & geometry.core & (away > TAIL_WIDTH * geometry.unit)
    _, labels = cv2.connectedComponents(beside.astype(np.uint8), connectivity=8)
    touching = np.unique(labels[(labels > 0) & (away <= TAIL_WIDTH * geometry.unit + 2)])
    return bool(touching.size and away[np.isin(labels, touching)].max() >= SIDE_ARM * geometry.unit)


def _as_tick(added: np.ndarray, ink: np.ndarray, geometry: _Geometry) -> Mark:
    """A mark known to be a tick (``_foreign``), however much another tick's tail hides its shape."""
    values = added[ink & geometry.core]
    return Mark("stroke", "tick", float(np.mean(added[geometry.interior])), _percentile(values, 50), _percentile(values, 90),
                float(added[ink].sum()) / (math.pi * geometry.orx * geometry.ory))


def _exits(ink: np.ndarray, geometry: _Geometry) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
    """Where a mark's ink leaves the bubble's surroundings: (point, direction outwards) for each place."""
    distance = np.hypot(geometry.xx / geometry.orx, geometry.yy / geometry.ory)
    rim = ink & (distance >= TAIL_RIM[0])
    if not rim.any():
        return []
    count, labels = cv2.connectedComponents(rim.astype(np.uint8), connectivity=8)
    found = []
    for index in range(1, count):
        place = labels == index
        if np.count_nonzero(place) < MIN_PIECE:
            continue
        x, y = float(geometry.xx[place].mean()), float(geometry.yy[place].mean())
        near = ink & (distance < TAIL_RIM[0]) & (np.hypot(geometry.xx - x, geometry.yy - y) <= TAIL_RIM[1] * geometry.unit)
        if not near.any():
            continue
        dx, dy = x - float(geometry.xx[near].mean()), y - float(geometry.yy[near].mean())
        length = math.hypot(dx, dy)
        if length > 0:
            found.append(((x, y), (dx / length, dy / length)))
    return found


def _follow(shade: np.ndarray, start: Tuple[float, float], direction: Tuple[float, float], level: float,
            unit: float) -> List[Tuple[float, float]]:
    """The points of a pen line from ``start`` on, TAIL_STEP pixels at a time, looking a little to both sides; it ends
    where the ink breaks for more than LINE_GAP pixels or widens to more than a pen line. ``shade`` is darkness above
    print, its middle the origin."""
    half = (shade.shape[0] - 1) // 2
    side = np.arange(-max(2, round(TAIL_SIDE * unit)), max(2, round(TAIL_SIDE * unit)) + 1)
    (x, y), (dx, dy) = start, direction
    points, trail, gap = [], [start], 0.0
    for _ in range(int(TAIL_LENGTH * unit / TAIL_STEP)):
        x, y = x + dx * TAIL_STEP, y + dy * TAIL_STEP
        px, py = np.rint(x - dy * side).astype(int) + half, np.rint(y + dx * side).astype(int) + half
        if min(px.min(), py.min()) < 0 or max(px.max(), py.max()) > 2 * half:
            break
        values = shade[py, px]
        inked = values >= level
        if inked.all():
            break  # a blob, not a line
        if not inked.any():
            gap += TAIL_STEP
            if gap > LINE_GAP:
                break
            continue
        runs = np.split(np.flatnonzero(inked), np.flatnonzero(np.diff(np.flatnonzero(inked)) > 1) + 1)
        run = min(runs, key=lambda found: np.min(np.abs(side[found])))  # the ink nearest the expected point
        offset = float(np.average(side[run], weights=values[run]))
        x, y, gap = x - dy * offset, y + dx * offset, 0.0
        points.append((x, y))
        trail.append((x, y))
        back = trail[-min(len(trail), 5)]
        length = math.hypot(x - back[0], y - back[1])
        if length > 0:
            dx, dy = (x - back[0]) / length, (y - back[1]) / length
    return points


def _bend(points: Sequence[Tuple[float, float]]) -> float:
    """How far a followed line strays from the straight line between its ends."""
    if len(points) < 3:
        return 0.0
    path = np.array(points)
    along = path[-1] - path[0]
    length = float(np.hypot(*along))
    if length < 1:
        return float(np.hypot(*(path - path[0]).T).max())
    return float(np.abs(along[0] * (path[:, 1] - path[0, 1]) - along[1] * (path[:, 0] - path[0, 0])).max()) / length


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
    strength, cover = float(np.mean(added[geometry.interior])), float(np.mean(added[geometry.whole]))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (SCRIBBLE_GAP, SCRIBBLE_GAP))
    closed = cv2.morphologyEx(ink.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
    for mask, depth in ((closed, FILL_DEPTH), (area.astype(np.uint8), AREA_DEPTH)):
        distance = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
        if np.mean(distance[geometry.core] >= depth * geometry.unit) >= FILL_SHARE:
            return Mark("fill", "", strength, darkness, peak, 0.0, cover)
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
    drawn = float(added[ink].sum()) / (math.pi * geometry.orx * geometry.ory)
    return Mark("stroke", shape, strength, darkness, peak, drawn, cover)


def _lighter(marks: Sequence[Mark], chosen: Sequence[bool], struck: Sequence[int] = ()) -> List[int]:
    """The doubtful marks the rules left out beside their answer (DOUBT_SHARE), though filled at least LIGHTER as much: a
    fill, or a drawn mark beside an answer that is not a solid fill."""
    kept = [c for c, keep in enumerate(chosen) if keep]
    if not kept or len(marks) != len(chosen):
        return []
    top = max(marks[c].peak for c in kept)
    strongest = max(marks[c].strength for c in kept)
    solid = strongest >= SOLID_FILL
    return [c for c, mark in enumerate(marks) if not chosen[c] and not (struck and struck[c])
            and mark.peak >= DOUBT_SHARE * top and (mark.strength >= LIGHTER * strongest or top < PALE)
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


def _rubbed(inside: np.ndarray, mark: Optional[Tuple[float, float, float]],
            answer: Optional[Tuple[float, float, float]]) -> bool:
    """Whether a fill beside a stronger one is partly rubbed out: patchy inside the ring and soft-edged (see RUBBED)."""
    if mark is None or answer is None or answer[1] <= 0:
        return False
    return float(inside.std()) >= RUBBED[0] * float(inside.mean()) and mark[1] <= RUBBED[1] * answer[1]


def _real(mark: Mark, crossed: Mark, grade: int) -> bool:
    """Whether a mark is a real answer beside a crossed-out one: a fill, a tick, something drawn or a solid dot, not a
    speck or a line running past; beside one that is only SPOILT it must also be filled as much (LIGHTER) or a full tick."""
    if mark.shape == "dot":
        return grade == CROSSED and mark.strength >= SOLID_DOT and mark.peak >= max(STROKE_FLOOR, LIGHTER * crossed.peak)
    drawn = mark.strength >= TICK_SHADE and max(mark.strength, mark.ink) >= DRAWN_SHADE
    return ((mark.kind == "fill" or mark.shape == "tick" or drawn)
            and mark.peak >= STROKE_FLOOR
            and (_full_tick(mark) or mark.peak >= CROSSED_SHARE * crossed.peak or mark.strength >= SCRIBBLE_FILL)
            and (_full_tick(mark) or grade == CROSSED or mark.strength >= LIGHTER * crossed.strength))


def _full_tick(mark: Mark) -> bool:
    """A tick drawn as large as the bubble, not a curl or crumb with two strokes (see TICK_DRAWN)."""
    return mark.shape == "tick" and mark.ink >= TICK_DRAWN * mark.peak


def _covers(mark: Mark, others: Sequence[Mark]) -> bool:
    """Whether a drawn mark shades the whole bubble at least LIGHTER as much as the fullest of the others."""
    covers = [other.cover for other in others if other.cover is not None]
    return mark.cover is None or not covers or mark.cover >= LIGHTER * max(covers)


def _choose(marks: Sequence[Mark], struck: Sequence[int] = (), passing: Sequence[int] = ()) -> List[bool]:
    """The rules' answer from a row's marks (see the module notes), before the doubtful ones are judged (``_sharp``).
    ``passing``: the options where only lines on their way elsewhere were found; they are no answer beside a crossed one."""
    live = [c for c, mark in enumerate(marks) if mark.kind not in ("none", "cancel")]
    if not live:
        # A cross that is the question's only mark is its answer (owner, 4 November 2026); a faint one is residue.
        return [mark.kind == "cancel" and mark.peak >= STROKE_FLOOR for mark in marks]
    if struck:
        # A bubble crossed out does not count beside another real mark that is not (or less plainly) crossed.
        for grade in (CROSSED, SPOILT):
            crossed = [c for c in live if struck[c] >= grade and not (
                marks[c].kind == "fill" and marks[c].strength < SCRIBBLE_FILL)]
            if crossed:
                darkest = max((marks[c] for c in crossed), key=lambda mark: mark.peak)
                if any(struck[c] < grade and c not in passing and _real(marks[c], darkest, grade) for c in live):
                    live = [c for c in live if c not in crossed]
    if len(live) > 1:
        top_peak = max(marks[c].peak for c in live)
        strongest = max(marks[c].strength for c in live)
        fills = [marks[c].strength for c in live if marks[c].kind == "fill"]
        fills = [c for c in live if marks[c].kind == "fill"
                 or marks[c].strength >= (SOLID_FILL if marks[c].shape == "tick" else min(fills + [SCRIBBLE_FILL]))]
        filled = {c for c in live if marks[c].strength >= LIGHTER * strongest}
        many = {c for c in live if marks[c].peak >= MANY_SHARE * top_peak}
        if fills:
            top_ink = max(marks[c].peak for c in fills)
            keep = {c for c in fills if c in filled and (marks[c].kind == "fill" or marks[c].strength >= DRAWN_KEEP * strongest
                                                         or _covers(marks[c], [marks[f] for f in fills]))}
            for c in live:
                if marks[c].shape == "tick" and marks[c].strength >= TICK_SHADE:
                    least = TICK_BESIDE_FILL if _full_tick(marks[c]) else LIGHTER
                    if marks[c].peak >= max(STROKE_FLOOR, least * top_ink):
                        keep.add(c)
            if len(many) >= 3:
                keep |= many & filled if top_peak >= PALE else many
            if len(live) == len(marks) > 2 and len(filled) > 1 and all(
                    mark.strength >= EVERY_OPTION * strongest for mark in marks):
                keep = set(live)
        else:
            keep = {c for c in live if marks[c].peak >= FAINT_SHARE * top_peak}
            drawn = max((marks[c] for c in live), key=lambda mark: mark.ink)
            specks = set()
            if drawn.shape != "dot":
                specks = {c for c in live if c not in filled and marks[c].kind == "stroke" and marks[c].shape != "tick"
                          and marks[c].ink < SPECK_SHARE * drawn.ink}
                if drawn.peak < PALE and not (drawn.peak >= DOT_PEAK and drawn.strength < DRAWN_SHADE / 2):
                    # Beside a very light mark only dots are specks, and only when it is no mere line.
                    specks = {c for c in specks if marks[c].shape == "dot" and drawn.shape == "drawn"}
            dots = {c for c in specks if marks[c].shape == "dot"}
            if len(many - dots) >= 3:
                keep = (keep | many) - dots
            else:
                keep -= specks
                if strongest >= DRAWN_SHADE and top_peak >= PALE:
                    keep = {c for c in keep if c in filled or marks[c].shape == "tick" or marks[c].peak >= LIGHTER * top_peak}
        live = sorted(keep)
    return [c in live for c in range(len(marks))]
