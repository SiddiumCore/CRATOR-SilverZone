---
type: challenge
status: current
platforms: [shared]
last_verified: 2026-10-27
tags: [crator, challenge, omr, accuracy, edition]
---

# Challenge — Deciding every answer by the team's policy

- Status: solved in source (27 October 2026); real-batch check pending the owner's go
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

## Rejected approaches and why

See ADR-040 "Alternatives considered": Ignore it plus no flags (310/350), absolute faint class, middle-of-stroke
crossing, length-only crossing (lost 4 real crosses), pairs among three strokes (cancelled a hash).

## Final solution

`src/engine/decide.py`: settled rows keep the ordinary reading; other rows are classified from ink added to the page's
own clean print and decided by `_choose` (ADR-040).

## Why it is safe

- Ordinary rows never reach the decider: identical answers on 4,000 synthetic answers and on both real scans' plain
  rows; the cost there is about 0.3 ms a page.
- Synthetic fills are more solid than real ones (centre ink 0.99 against 0.76-0.85 on real pen fills): a fast-path
  limit tuned on synthetic fills (0.8) would have sent most real rows to the 2 ms slow path. Check speed limits on
  real scans.
- A cancel needs a clear, large, slender X; anything doubtful counts as a mark.
- Without clean references the ordinary reader answers (never a guess from an empty reference).

## Regression tests and evidence

`tests/test_decide_policy.py` (every workbook case on three scan kinds, ordinary sheets identical, Input_2 and Input_1,
assembly without flags, Error column), `tests/test_second_mark.py` (examples table including Decide).

## Do-not-regress rule

Before changing a threshold in `decide.py`, run the bench on normal, harsh and shifted scans (10 pages each), both
real scans and the second-mark examples, and look at every changed row. Never tune on one sheet design only; when
unsure, a mark should count rather than cancel.

## Related code, ADRs, and release

[[Knowledge/CRATOR/05_Decisions/ADR-040 - Decide Marking Policy|ADR-040]],
[[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]],
[[Knowledge/CRATOR/06_Challenges/OMR Detection Challenges|OMR Detection Challenges]].
