---
type: decision
status: accepted
platforms: [shared]
last_verified: 2026-12-22
tags: [crator, decision/adr, accuracy, omr, engine, edition]
---

# ADR-040: Second mark "Decide": the team's marking policy answers every question

- **Superseded in part on 22 December 2026 by [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]**: a
  crossed-out fill no longer counts beside a mark that is not crossed (table row D25, decision 4, the section of
  7 November); three or more marks at least half as dark no longer all count, the dark mark wins (the section of
  1 November); 0.67 replaces 0.70 for fills, solid ones too (decision 4; 0.75
  stays for drawn marks); a tick's tail is no answer. The rest stands.
- Status: accepted and in source on 27 October 2026 (in-house edition, [[Knowledge/CRATOR/05_Decisions/ADR-039 - In-house SilverZone Edition|ADR-039]]); revised the same day after the owner's real batches (EBSR002, EBSR125, RBSR018: every changed answer looked at, see Validation); waiting for the owner's own test before the first build.
- Date: 2026-10-27
- Platforms: shared engine; this edition is built for Windows only
- Builds on: [[Knowledge/CRATOR/05_Decisions/ADR-030 - Second Mark Setting|ADR-030]], [[Knowledge/CRATOR/05_Decisions/ADR-027 - Ink Inside the Printed Ring|ADR-027]]

## Context

Owner, 27 October 2026: "We know that we give option to the user, to which the crator cannot determine answers to,
like two bubbles marked at the same time, half a bubble marked and all. But now we will put another layer of
intelligence on this such that all the answers are decided for us by the program. Only the error sheet and the
absolutely bad sheets go to the people for human correction." The policy is his team's workbook
`OMR_Junior_Senior_Decision_Workbook_Final.xlsx` (repository root): "only see the final decision column in the first
sheet ... there is no differentiation between junior and senior ... ignore [the correct option]". Its 34 cases
(D01-D34, column H, pictures in column B) are the policy; the generated "Variant Matrix" sheet (1,394 rows, no team
overrides) is not. For a case the workbook does not cover the owner answered, 27 October 2026: a full fill beside a
small dot or a thin slash keeps **only the fill** (a tick still counts, as D17/D18). After the first real batches he
answered two more (27 October 2026): a fill beside a **circle or "C" curve drawn in another bubble** keeps only the fill
(about 25 such questions in EBSR002; students circle first and fill their final answer), and a **lone dot or pen touch**
inside a bubble counts however small, as D03 says ("Count every dot"; about a third of them in EBSR002 look
deliberate, the rest are pen touches or eraser dust that size and darkness cannot tell apart).

The team's decisions, read together:

| Situation | Decision | Cases |
|---|---|---|
| One bubble with any deliberate mark: full, light or partial fill, tick, slash, tiny dot, ring drawn around it, erasure residue | that option | D01-D04, D06-D08 |
| Cross on an empty bubble; tick plus cross | blank (cancelled) | D05, D10 |
| Fill (full, light, partial) with a cross or slash over it | that option | D09, D11-D13 |
| Two, three or four comparable marks (fills, ticks, rings, a scribble or line through both) | all of them (AB, ABC, ABCD) | D14, D17, D18, D20-D24, D27, D28 |
| Full fill beside a lighter fill; light fill beside erasure residue | the darker | D15, D16, D26, D32 |
| Fill beside a crossed bubble | the fill | D19 |
| Crossed fill beside a tick | both | D25 |
| Ink between bubbles (box, dot, arrow) | blank | D29, D30, D34 |
| Fill with a bar running into the next bubble | the fill | D33 |
| Arrow from one question to the next | each row read on its own | D31 |

## Decision

A fourth Second mark value, **Decide** (`review.secondMark: "decide"`), is the default of this edition
(`fields.DEFAULT_SECOND_MARK`; stored only when another value is chosen). It applies to the engine labels of every
single-answer field (`SINGLE_LABELS`, as ADR-030) **except a code's positions**: a joined field (roll number, paper
type, name, date) keeps the ordinary reading under Decide (`runner.build_tuning_config`), so two marks there are still
flagged for a person. On EBSR002 the policy's look read a handwritten "B" box above Paper Type option A as a second mark
(4 sheets flagged `*B` that the ordinary reader reads `BB`). A template saved earlier with another Second mark value
keeps it (the owner's "Testing it now" is saved on **Ignore it**; switch it to Decide in **How marks are read**).
`src/engine/decide.py`:

1. **Settled rows keep the ordinary reading** (identical answers, about 0.3 ms a page extra): a row is
   settled when either no option is marked and every option is *quiet*, or exactly one option is dark, at least 72% ink
   in its centre, and the others are quiet. *Quiet*: box average within 6 grey levels of the column's clean level,
   centre ink within 0.01 of it, centre-square mean within 3 and its third-darkest pixel within 30. The clean level is
   the column's third-cleanest bubble on the page; a column more than 8 levels darker than the block's others (every
   row marked, as Input_2 questions 11-20) uses the block's level.
2. **Every other row is decided from added ink.** Each option's window (1.6 outer ring radii) minus this page's
   median clean window of the same option (dilated a pixel), so the print, letters and scan level cancel. Ring geometry
   from the block's ring finder, tried once more on a softened crop of the block when it misses (it misses on
   olympiad-50 questions 31-40 at some sharpness levels), else box-based. **Shadows:** before the subtraction, a window
   whose paper (75th percentile of the print-free pixels within the collar) is darker than the reference's is
   brightened to match, at most 1.5 times (EBSR002's bottom rows under a scanner shadow or page curl read as ink 26-33
   deep in every option, `ABCD`, otherwise).
3. **Each option is classified** (`_classify`): none; *circle* (ink around 60% of the directions just outside the ring,
   nothing inside); *fill* (ink deeper than 0.28 ring radii over 12% of the bubble after closing 5-px gaps, or ink of
   30+ deeper than 0.4 radii: a light fill under a dark cross); *cancel* (the two strongest strokes cross near the
   centre with four inked arms, each at least 1.2 and together 2.6 radii long, slender (total length at least 6.5
   band widths), holding 85% of the ink, and both steeper than 30 degrees from horizontal (an upright X; a flat
   stroke belongs to a plus, hash or star); the meeting point is looked for up to 0.15 radii around where the two
   lines cross, because lines close in direction cross imprecisely). Then **stray lines** are taken out: a slender line
   (band at most 0.8 radii) whose ink, followed with 5-px gaps, down to half the mark's ink level and through printed
   rings and letters, runs to the window's edge at both ends (its own ink within 0.6 radii of each end) passes through
   the bubble's surroundings, a long stroke across rows or options or a fold; the rest is read again. A stroke fainter
   than a darkest tenth of 40 that hardly shades the bubble (mean under 12) is no mark (a fold, a faded line end).
   Else *stroke*: dot (needs a darkest tenth of at least 50: paper specks reach 48, faint pencil dots on harsh scans
   51), single line (one slender band holds 90% of the ink: a thick ring's band is 1.3-1.9 radii wide and is not a
   line), **tick** (two straight strokes at least 35 degrees apart holding 90% of the ink, meeting within 0.45 radii of
   an end of each, each at most 0.45 radii wide across, no enclosed hole, and not an arc: the ink keeps a mean 18% of
   its best circle's radius away from it; with the third stroke when the first two are one split arm), or drawn (loop,
   scribble, star, hash, circle or curve). Ink pieces that do not reach the bubble (printed letters above a block's
   first row, question numbers) and specks under 6 pixels are left out; a non-fill option's ink that crosses the
   midline towards a filled option is that fill's tail.
4. **The row's answer** (`_choose`): cancelled and empty options never count. With one mark left, it counts. With
   several: fills count when at least 70% as strong (mean added darkness inside the ring) as the strongest fill or
   solid (120+); a drawn mark that shades the bubble 85 or more (a loose scribble or narrow pencil fill that fails the
   fill test) is a fill too, but counts only when 75% as strong as the strongest (no solid exception). Beside a fill,
   **only a tick** also counts (darkest tenth at least 70 and 45% of the fill's darkness); dots, lines, circles,
   curves and loops do not. Without a fill, marks count when their darkest tenth reaches 45% of the darkest mark's.
   **Three or more real marks:** when three or more options hold a mark whose darkest tenth reaches **half** the row's
   darkest, all of those count as well, whatever their shape (owner, 1 November 2026; see Validation).
5. **No flags.** The answer goes out as the letters chosen (`AB` for two). `assemble.py` raises no *Multiple marks*,
   *Unclear mark*, *Light mark* or *Read from centre* for a decided label (stats index 6); a required field left blank
   still raises *Required but blank*. A code's positions are not decided (above): two marks there raise *Multiple
   marks* (`*`) and a doubtful mark *Unclear mark*, because a position holds one character.
6. **Light marks does not apply** to decided rows; the UI greys it out under Decide. A row without clean references
   (a single **Absent** bubble, a block whose every bubble is marked) is read by the ordinary reader, still marked
   decided, so without flags.

## Alternatives considered

- **Ignore it (ADR-030) plus "no flags".** Ignore it reads a tick beside a fill as nothing, a cross on an empty
  bubble as an answer, and flags two fills. Baseline on the bench below: 310 of 350 rows (Flag if strong 312,
  Always flag 286) against the workbook; Decide 547-548 of 550.
- **Absolute "faint" class for residue.** Real pencil crosses and loops (Input_2) are as light as residue after the
  2-2.6x upscale; residue is told apart by its peak (darkest tenth) instead.
- **Cross by "meeting in the middle of both strokes".** A zigzag's corners passed; replaced by four inked arms.
- **Cross by stroke length alone (1.5 radii).** Lost four of Input_2's nine real crosses (2.88-3.43 radii in total);
  replaced by total length 2.6, slenderness and the upright test.
- **Slenderness alone, or an "upright plus" rule.** Templates drawn on Input_1/Input_2 and skewed copies put real
  crosses at slenderness 6.6-7.0 and stars and hashes up to 6.9, so slenderness cannot separate them; Input_1's star
  at question 25 skewed by 5 degrees, its star at 28 on an enlarged canvas and Input_2's hash at 33 were cancelled.
  Every real cross has both strokes at least 46 degrees from horizontal, each of those marks a stroke within 30: the
  orientation rule separates them, and slenderness went back to 6.5 (6.0 cancels a star again).
- **Three inked arms, symmetry about the vertical.** A weak fourth arm cancelled zigzags (D27) and a star; symmetry
  added nothing once the orientation rule was in.
- **Pairs among the three strongest strokes.** A hash's weaker third stroke paired into an X (Input_2 question 40);
  only the two strongest are tested (the third replaces the second only when those two are parallel).

## Consequences and risks

- A large clear upright cross cancels; a small x drawn inside the bubble (Input_2 question 20), a cross with a tick
  drawn heavily over it (D10, 7-8 of 10 on the bench), a flat cross (a stroke within 30 degrees of horizontal) and
  about 2% of crosses on skewed scans (4 of about 200 readings) are read as marks instead. A cancel is decided only
  when the shape is clear, because cancelling a real answer is worse.
- Erasure residue beside a light fill is a fine line (D32, 9-10 of 10).
- Known limits on real sheets (EBSR002, after the fixes): a stray stroke that starts outside a bubble and ends inside it
  reads as a mark there (3 rows: it looks like a slash); ink between two rows (D31) can read in both; a loop with a
  tail beside a fill passes as a tick (1 row); a lone pen touch or eraser dust counts (the owner's choice); messy rows
  (a whole row hatched, arrows pointing at an answer) read every marked option. Two ticks joined by a line ending at a
  ring beside printed text (D28) lose one tick 3 times in 45.
- Speed (owner's EBSR002, `tools/bench_speed.py`, old code against new alternating, two rounds of best-of-2, PC free,
  27 October 2026): reading 14,200 / 19,270 / 20,240 to 11,990 / 17,200 / 17,760 sheets a minute at 8 / 18 / 24
  workers (-15.5 / -10.7 / -12.2%); whole command -13 / -8.6 / -9.5%. About 4 rows a page reach the policy's look on
  real sheets (synthetic ordinary sheets: none, 0.3 ms a page); its Python work holds the interpreter lock, so two
  threads per process share it. The owner accepted a slower read for this ("Try to maintain the speed, but if it
  reduces do this process no problem"). A template that does not fit the batch (every row unsettled: EBJR002 read
  with the senior template) reads about 3 times slower. The fast path's 72% matters: real pen fills measure 0.76-0.85
  centre ink, crosses at most 0.53, a heavy tick and cross up to 0.7.

## Invariants

- Ordinary rows (one solid fill, or nothing) read exactly as Flag if strong.
- Decide never raises a review flag on a single-answer bubble answer; errors and ID problems still go to people.
- Thresholds hold for every customer design; the second-mark examples (a designer sheet, not olympiad-50) read as the
  policy says under 12 scan variations.

## Validation (27 October 2026)

- **Owner's real batches** (template "Testing it now" with Second mark unset, 8 workers, `main.py --generic`, old code
  `d90a1ee` against new; counts only, every changed answer looked at on crops of the scans kept outside the
  repository). With **Flag if strong** and **Ignore it** the new code reads every sheet exactly as the old (0
  differences on 2,702 + 1,289 sheets). With **Decide**: EBSR002 (1,289) review 276 to 67 sheets, 105 answers changed
  on 78 sheets; EBSR125 (447) review 135 to 55, 54 answers; RBSR018 (543) review 64 to 18, 21 answers. The sheets
  still for review hold an unread barcode or a doubtful paper type, not an answer. The changed answers follow the
  workbook (erased and lighter fills dropped, crosses cancelled, ticks and two fills kept, rings beside fills dropped,
  shadows and strike-through lines blank) except the known limits above. The first version (before the fixes in the
  challenge note) changed 139 EBSR002 answers, about 35 of them wrongly.
- Bench (`tests/decide_cases.py`): all 34 cases plus X01-X09 (fill beside dot, slash, ring, arc, loop; shadow over an
  empty and a filled row; level and slanting strike-through lines) drawn on the olympiad-50 reference scan, pen or
  pencil per row, through the straightened-scan size; five seeds on normal, harsh and 2.5 px shifted scans: 2,986 of
  3,000 rows; ordinary fills and blanks all right.
- Skew and geometry: both scans straight and skewed by 2-6 degrees, read by the built-in template and by templates
  drawn on either scan: no mark cancelled or dropped, nothing extra read; 4 of about 200 cross readings read as `A`
  (`test_no_real_mark_is_cancelled_on_drawn_templates_or_skewed_scans`). The built-in template cannot align the
  enlarged-canvas copies at 6 degrees in any mode (alignment, not Decide). `tests/test_decide_policy.py` keeps 3 pages of each in the suite.
- Ordinary sheets: 80 pages (4,000 answers) identical to Flag if strong, no row sent to the policy.
- Real scans: `inputs/Input_2.jpeg` reads `DDCCBBAADD`, crosses 11-19 cancelled, 20 `A`, scribbles, hashes and loops
  as marks; `inputs/Input_1.jpeg` (stars, scribbles, double slashes) identical to the ordinary reader.
- Second-mark examples (designer sheet): two fills both, crossed fill both, half fill fill only, light pencil fill
  only, tick both, dot fill only; same under all 12 scan variations of `make_second_mark_examples.py`, and
  100 of 100 random seeds for every example at every level (`--check 100`, all 72 cells).
- Other geometry: templates drawn on Input_1 and on Input_2 (true page aspect, other boxes) read both scans exactly
  like the built-in (`tests/test_drawer_api.py`); five designer sheets, clean and two scanner variants, read every
  value exactly with the planted double fill as both letters (`tests/test_design_roundtrip.py`); a dot, a tick and a
  light pencil mark alone and a fill beside a dot read B, C, D, A on tight boxes and on the drawer's 1.44x boxes
  shifted 3 px (`tests/test_ring_inside.py`).

## Three or more marks (1 November 2026)

**Superseded by [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]**
(22 December 2026): a mark clearly lighter than the darkest does not count, however many there are; alike marks still all
count. `MANY_SHARE` is left for rows without a fill and very pale rows. What follows is the reasoning of 1 November.

Owner, testing 2.2.0 on a new batch (MBDL001, 2,727 sheets, olympiad-50): "one student filled all four bubbles in
squiggly way and CRATOR only took one as an answer". Confirmed: on MBDL0010079 questions 36-49 (pen squiggles and loops
in every option) and MBDL0011798 (pencil loops) 2.2.0 gave one or two letters, because beside a fill only fills of 70%
the strength count and a loop leaves most of the bubble white (45-65% of a solid fill). He asked that "a dark and a light
fill keep the dark" apply to two marked bubbles only: "if a single dot is on the third bubble then detect all".

Taken literally (any third mark), that changed 458 MBDL answers, most of them erase-and-refill rows (B filled and
erased, C filled and erased, D filled) that became `BCD`: the faint residue counts as a mark. On 53 MBDL rows judged by
eye: 2.2.0 right on 27, the literal rule 25, "three marks at least half as dark as the darkest" 46, the same with every
dot counted 48. Erasure residue measures 17-55% of the refilled answer's darkest tenth (nearly all at most 46%);
squiggles drawn in every option 50-97% (three loops drawn mostly outside the ring 27-49%). Shown the erasure rows and
EBSR002's pen fills with pen-rest dots in two other bubbles, the owner chose "only real marks" (at least half as dark)
and "only the fill" for the pen-rest dots (no exception for dots): `MANY_SHARE = 0.5` in `_choose`.

Effect against 2.2.0 (counts only; every changed answer on the validated batches looked at on crops kept outside the
repository): MBDL001@olympiad-50 62 answers of 15,028 decided rows; EBSR002 1, EBSR125 3, RBSR018 1 (dark pen dots or
an arc beside fills, three or more at half the fill's darkness or more); EBJR002 0. Bench: X10 (dark fill, a fill 55-65%
as dark and a dot) 57 of 60, X11 (a fill and a loop in every other option) 60, X12 (erase and refill) 60, X13 (pen fill
and pen-rest specks) 60; every other case reads exactly as before on the same 2,820 rows (2,783 right, 2.2.0 2,666).
Known limit: a loop drawn mostly outside its bubble may stay out of a row of squiggles (0079 questions 43, 46, 49 read
`ABC`); three faint marks in a row with nothing darker (a whole sheet in light pencil) all count.

## Crosses and doubt in the answer (4 November 2026)

Superseded in part by [[Knowledge/CRATOR/05_Decisions/ADR-047 - Doubt Written Into the Answer|ADR-047]]. A cross no longer cancels: it counts as a tick does (alone it is the answer;
beside a filled answer both letters are written, *BC*), and so does an X drawn over a circle or a scribble; a faint
cross (eraser residue) stays out. A mark the rules leave out though nearly as dark as their answer (`DOUBT_SHARE`) is
written with it and flagged, because the team reviews in its ERP, which finds a doubtful question by the number of
letters. Workbook cases D05 and D10 now read *A*, D19 *AB*. The third-mark rule (1 November) and the lone-mark rule
(erasure residue or a dot alone is the answer) are kept, by the owner's choice.

## No review: final answers (7 November 2026)

Superseded in part by [[Knowledge/CRATOR/05_Decisions/ADR-048 - Final Answers Without Review|ADR-048]], which replaces the section above: nobody reviews the answers any more, so the
rules give every question its final answer without flags. A cross beside another mark cancels its bubble again (the
workbook); a cross that is the question's only mark is the answer; a filled bubble with an X over it is a fill. A
mark the rules leave out though nearly as dark as the answer counts when its pencil lines are sharp and stays out
when they are smeared as an eraser leaves them (the smear test; pencil answers only). Workbook D19 reads *A* again.

"A filled bubble with an X over it is a fill" is superseded by [[Knowledge/CRATOR/05_Decisions/ADR-072 - Crossed Answers, the Dark Mark Wins, Tick Tails|ADR-072]]
(22 December 2026): beside a mark that is not crossed it does not count. D25 reads *B*.

## Related code and notes

`src/engine/decide.py`, `src/engine/marks.py` (`read_marks` hook), `src/generic/assemble.py`, `src/generic/fields.py`,
`src/generic/calibrate.py`, `src/engine/settings.py`, `src/tools/make_second_mark_examples.py`,
`web/src/components/SecondMark.tsx`, `ReadingSettings.tsx`, `second-mark/examples.json`, `tests/decide_cases.py`,
`tests/test_decide_policy.py`; Guide sections `drawer-second-mark`, `process-reading`;
[[Knowledge/CRATOR/06_Challenges/Decide Policy Challenges|Decide Policy Challenges]].
