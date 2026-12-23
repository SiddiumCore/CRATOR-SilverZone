---
type: challenge
status: current
platforms: [shared]
last_verified: 2026-12-23
tags: [crator, challenge, omr, accuracy, edition]
---

# Challenge — Deciding every answer by the team's policy

- Status: solved in source (27 October 2026); revised after the owner's real batches the same day (causes 13-19) on 1 November 2026 (cause 20) and on 22 December 2026 (causes 21-30, new marking rules)
- Platforms: shared engine
- First seen / resolved: 27 October 2026

## Symptom and impact

The in-house edition must answer every question by the team's workbook without review
([[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]]). The ordinary reader and the three
Second mark modes disagree with the workbook on crosses (read as answers), ticks beside fills (ignored), two or four
fills (flagged, or ABCD read as two letters when every option is dark) and pen beside pencil fills.

## Root causes found on the way

1. **The reading page is an upscale.** A straightened scan is about 600 x 676 px; `read_marks` scales it to the
   template's 1240 x 1760 (2.1x across, 2.6x down). Pen strokes become 4-8 px wide inside a clear ring interior of
   only about 11 px radius: a cross covers 50-75% of that interior, like a light fill. Opening/"thin versus thick"
   tests on the interior fail. Shapes must be read over the whole bubble and its collar. A bench that skips the
   downscale is optimistic; `tests/decide_cases.py` goes through it.
2. **Crosses, hashes, stars and zigzags all contain crossing lines.** Real pencil crosses (inputs/Input_2.jpeg
   questions 11-19) are thin and long (two strokes 2.88-3.43 ring radii in total, slenderness 7.8-11.2); real hashes
   (31-40) merge into a blob with stubs (total 2.61-3.05, slenderness 5.5, or upright like a plus); stars
   (inputs/Input_1.jpeg) spread their ink over three or more lines (two strokes hold at most 0.83 of it); zigzag
   corners meet at stroke ends (two arms, not four).
3. **A projection line's extent runs on through other strokes.** Measuring a stroke on the points left after removing
   the first stroke breaks it at the crossing; measuring on every point makes a zigzag corner look like the middle of
   a stroke. Final: extent on every point of the band, plus four inked arms from the meeting point.
4. **Relative thresholds hide light fills under dark crosses.** The stroke mask's threshold follows the mark's darkest
   ink, so a dark X over a light fill hid the fill. The fill test has its own absolute mask (30), at a greater depth
   (0.4 radii) so a bold pen line never passes it.
5. **Erasure residue is as light as real pencil strokes** after the upscale (medians 30-60). An absolute "faint"
   class dropped real crosses and loops; the mark's peak (darkest tenth) separates residue (40-60) from strokes (90+).
6. **The column's clean level can be a marked level.** In Input_2 every row of column A (questions 11-20) is crossed,
   so its third-lightest bubble is crossed; such a column (more than 8 levels darker than the block's others) uses the
   block's level.
7. **A tiny light dot does not move a bubble's averages.** The settled test also looks at the centre square's
   third-darkest pixel (a single noisy pixel cannot pass it).
8. **Print around a block's edges is not in the reference.** The column letters above the first row and question
   numbers beside column A differ per row; ink pieces that do not reach the bubble are left out of the shape.
9. **Two lines close in direction cross imprecisely.** A tall cross (strokes about 50 degrees apart) read through a
   template drawn on Input_1 put the computed meeting point 7 px low, so one arm ran off its stroke; the meeting point
   is searched within 0.15 ring radii.
10. **Stars and hashes are as slender as crosses on other geometry.** Drawn templates and skewed copies put real crosses
   at slenderness 6.6-7.0 and Input_1's stars and Input_2's hashes up to 6.9. What separates them is orientation:
   every real cross stroke is at least 46 degrees from horizontal, each star or hash has a stroke within 30. Rule: no
   cancel when a stroke is within 30 degrees of horizontal; slenderness 6.5.
11. **Paper specks look like faint dots.** On Input_1's enlarged-canvas copy, specks (darkest tenth 40-48) beside a
   faint double slash read as two more answers (BCD). A dot needs a darkest tenth of 50 (faintest real pencil dot on
   harsh synthetic scans: 51).
12. **The ring finder's outline profiles are sharpness-sensitive** (olympiad-50 questions 31-40 found at 0.8 and 1.5 px
   blur, not 1.0). The decider retries once on a softened crop of the block.

Found on the owner's real batches (EBSR002, EBSR125, RBSR018; 27 October 2026). The first Decide version changed 139
answers on EBSR002; every one was looked at on crops of the real scans: about 55 followed the workbook, about 35 were
wrong, about 25 were a case the workbook does not cover (a fill beside a drawn circle, which the owner then decided:
fill only), the rest messy sheets.

13. **Synthetic sheets have no shadows, folds or stray lines.** Real scans do: a scanner shadow or page curl over the
   last rows read as ink 26-33 deep in every option (`ABCD` on a blank question), long pencil lines across the answer
   area (a student striking out unused questions) read as an answer in every row they cross, and folds as thin lines.
   Fixes: the window's paper brought to the reference's level (75th percentile of print-free pixels within the
   collar; a 90th percentile over the whole window was fooled by a shadow over one row only), slender lines whose ink
   runs to the window's edge at both ends taken out, and faint strokes that hardly shade the bubble ignored.
14. **Print hides a line where it crosses a ring.** `added` subtracts the print, so a line crossing a printed ring or
   letter breaks there and seemed to end before the edge (shifted synthetic pages). The line is followed through print,
   but its own ink must come within 0.6 radii of each end: a stroke ending at the ring beside a printed question number
   (D28) would otherwise be carried to the edge by the number.
15. **A thick ring is a "line".** A projection band grows while the profile stays above half its peak; across a thick
   drawn ring that is the whole ring (band 1.3-1.9 radii), holding 90% of the ink. A line now needs a band of at most
   0.8 radii.
16. **"Drawn" was too broad beside a fill.** Circles, "C" curves, loops, erased rings and scribbled-out crosses beside a
   fill all counted as drawn marks. A tick is now its own shape (two straight thin strokes meeting at a corner, no
   hole, not an arc); beside a fill only another fill and a tick count. Arcs that also look like a V are told apart by
   the circle fit (mean error 0.078-0.143 of the radius against 0.215-0.27 for ticks); erased rings and light scribbles
   by stroke width across (0.52-0.67 against at most 0.36).
17. **Some fills fail the fill test.** A loose scribble or a narrow pencil fill shades the bubble 91-129 but leaves gaps.
   It counts as a fill when it shades 85 or more, but only at 75% of the strongest mark: at 85 with the solid-fill
   exception, dense small rings and scribbled-out crosses (106-132) beside solid fills counted.
18. **A code is not an answer.** The Paper Type box has a handwritten letter right above option A; the policy's look took
   it for a second mark (`*B` instead of `BB`). Roll number, paper type, name and date positions keep the ordinary
   reading under Decide.
19. **Dots and pen touches cannot be told apart** by size, darkness or position at this resolution (deliberate centre
   dots 13-32 px, darkest tenth 55-132; touches and dust 13-36 px, 52-97). The owner chose "count every dot" (D03).

Found on the owner's MBDL001 batch (2,727 sheets, olympiad-50; 1 November 2026):

20. **Squiggles in every option read as one letter.** "Beside a fill, only fills of 70% the strength" drops loops: a loop
   leaves most of the bubble white, 45-65% of a solid fill (MBDL0010079 questions 36-49: `B`, `D`, `AD` for four
   squiggles). The owner asked that three or more marks all count. Counting **any** third mark turned erase-and-refill
   rows into `BCD` (458 answers changed, most of them residue): residue is a mark by the workbook (D08) and by the 2.2.0
   classifier. Absolute floors did not separate them either: erased pencil fills peak 30-100, light pencil loops
   50-100 (MBDL0011798). What does is the share of the row's darkest mark: an eraser lifts most of the graphite, so the
   residue stays under about half the refilled answer (17-55%, nearly all at most 46%), while squiggles in every
   option are 50-97%. Rule: three or more marks at least half as dark as the row's darkest all count (ADR-040;
   replaced on 22 December 2026, cause 22).

Found with the owner's rules of 22 December 2026 ([[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]), on all 22 of his batches:

21. **A crossed fill was never looked at for a cross.** The fill test comes first in `_classify`, so an X over a fill was a
    fill. The cross test for empty bubbles cannot be used on it: inside a fill the lines cannot be seen. What can be seen is
    what sticks out of the fill's body. Both ends must stick out, on opposite sides: a pen's tail does so on one side only.
22. **The darkest ink is not how filled a mark is.** A thin ring drawn round every option is as dark as the fill, so an
    outlined row read ABCD. The mean darkness inside the ring tells a ring from a fill, and a light fill from a full one.
23. **A tick is bigger than its bubble.** Its tail ends in the next option or in the row above or below. A mark is now
    followed out of the bubble along its stroke; when it leads to another tick's corner or to a fill it is that mark's tail.
24. **An option marked in every row has no clean print of its own.** Its reference picture held the marks, so they
    cancelled. It borrows the same option's clean print from another block of the page (`_donor`).
25. **A light fill and a rubbed answer look alike at two thirds.** Patchiness and soft edges tell most of them apart; an
    evenly rubbed one still passes. Known limit.
26. **A cross that only touches the bubble's edge leaves nothing to see outside it.** Drawn X marks in pen reaching the edge are
    never seen, at 1.1 ring radii about half, at 1.2 always. Known limit, said in the Guide.
27. **Honest filling leaves the bubble on both sides too.** Hatching to and fro, and loops drawn round and round, end outside
    the bubble, so the first version dropped real second answers. AI reviewers who judged every changed answer, not knowing which was new, found it; the
    drawn cases had only neat fills. The ends of hatching run along its strokes, and a careless student's other answers show
    the same short ends: neither is a cross. When in doubt both count.
28. **A dropped fill can hand the answer to rubbish.** When the crossed fill goes, an erased rest or a passing line became the
    answer, a wrong letter in place of a right one. What stands beside a crossed fill must itself be a real mark (at least half
    as dark, not running past), or the crossed fill stays.
29. **Print that no window shows counts as ink.** The page's clean print is known only inside the bubbles' windows. The search for
    a small X beside a fill looked further out, where the row's letter or number is printed: a pen ring round it met it in four
    strokes, like an X. The search now ends with the outermost windows. Its widest circle, meant for an X stuck to the fill, also
    took a squiggle standing apart; it now counts only for joined ink. Some squiggles still pass for an X. Known limit.
30. **A block of two rows has no third lightest bubble.** The clean level of a column is its third lightest bubble, or its darkest
    when it has fewer than three. In the Paper Type block that can be a filled one, and the value came out blank or as the wrong
    letter (2.6.3 and 2.7.0). **Solved in 2.8.0**: in blocks of fewer than five rows the lightest bubble is the clean level, and
    the clean print is checked against the questions' (ADR-072, "Correction: blocks of few rows"). 69 values on 54 of 23,651 sheets
    change, 44 of them were blank: 50 right, 4 wrong, 15 that nobody can decide.

## Rejected approaches and why

See ADR-040 "Alternatives considered": Ignore it plus no flags (310/350), absolute faint class, middle-of-stroke
crossing, length-only crossing (lost 4 real crosses), pairs among three strokes (cancelled a hash).

## Final solution

`src/engine/decide.py`: settled rows keep the ordinary reading; other rows are classified from ink added to the page's
own clean print and decided by `_choose` (ADR-040).

## Why it is safe

- Ordinary rows never reach the decider: identical answers on 4,000 synthetic answers and on both real scans' plain
  rows; the cost there is about 0.3 ms a page. Real sheets send about 4 rows a page to it: reading 11-16% slower on
  EBSR002 (ADR-040), which the owner accepted.
- With Flag if strong or Ignore it the new code reads the owner's 3,991 sheet reads exactly as before.
- Synthetic fills are more solid than real ones (centre ink 0.99 against 0.76-0.85 on real pen fills): a fast-path
  limit tuned on synthetic fills (0.8) would have sent most real rows to the 2 ms slow path. Check speed limits on
  real scans.
- A cancel (a cross over an empty bubble) needs a clear, large, slender X; anything doubtful counts as a mark. Since
  22 December 2026 a crossed **fill** beside a mark about as filled is also left out on less certain signs (ADR-072).
- Without clean references the ordinary reader answers (never a guess from an empty reference).

## Regression tests and evidence

`tests/test_decide_policy.py` (every workbook case on three scan kinds, ordinary sheets identical, Input_2 and Input_1,
assembly without flags, Error column), `tests/test_second_mark.py` (examples table including Decide).

## Do-not-regress rule

Before changing a threshold in `decide.py`, run the bench on normal, harsh and shifted scans (10 pages each), both
real scans and the second-mark examples, and look at every changed row. Never tune on one sheet design only; when
unsure, a mark should count rather than cancel, but a mark clearly lighter than the darkest should not (ADR-072). Then run the owner's real batches old against new through
`main.py --generic` and look at every changed answer on crops of the scans (bubble rows only, kept outside the
repository and deleted afterwards): synthetic sheets miss shadows, folds, stray lines and real pens.

## Related code, ADRs, and release

[[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]],
[[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]],
[[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]],
[[Knowledge/CRATOR/06_Challenges/OMR Detection Challenges|OMR Detection Challenges]].
